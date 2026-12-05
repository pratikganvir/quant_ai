"""FastAPI app for the strategy desk."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, quote

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from quant.dashboard.catalog import get_strategy, load_catalog, repo_root
from quant.dashboard.desk import Desk, DeskError, month_end_prices
from quant.dashboard.views import build_page, index_cards
from quant.research.sticky_leader_schedule import IST

_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(_DIR / "templates"))
templates.env.filters["money"] = lambda value: "—" if value is None else _money(float(value))
templates.env.filters["qty"] = lambda value: "—" if value is None else _qty(float(value))
templates.env.filters["pct"] = lambda value: "—" if value is None else f"{float(value):.1%}"


def create_app(root: Path | None = None, desk_path: Path | None = None) -> FastAPI:
    app = FastAPI(title="Strategy desk")
    app.state.root = root
    app.state.desk_path = desk_path
    app.mount("/static", StaticFiles(directory=str(_DIR / "static")), name="static")

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request) -> HTMLResponse:
        strategies = load_catalog(_root(request))
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "groups": index_cards(strategies),
                "count": len(strategies),
            },
        )

    @app.get("/strategies/{strategy_id}", response_class=HTMLResponse)
    def strategy_page(
        request: Request,
        strategy_id: str,
        page: int = Query(1, ge=1),
        source: str = "",
    ) -> HTMLResponse:
        strategy = get_strategy(strategy_id, _root(request))
        if strategy is None:
            raise HTTPException(status_code=404, detail="Strategy not found")
        view = build_page(strategy, page=page, source=source)
        return templates.TemplateResponse(request, "strategy.html", {"view": view})

    @app.get("/scanners", response_class=HTMLResponse)
    def scanners_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "scanners.html",
            {"scanners": _desk(request).scanners(), "error": request.query_params.get("error", "")},
        )

    @app.get("/scanners/{scanner_id}", response_class=HTMLResponse)
    def scanner_page(request: Request, scanner_id: str) -> HTMLResponse:
        desk = _desk(request)
        try:
            scanner = desk.scanner(scanner_id)
            runs = desk.runs(scanner_id)
        except DeskError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return templates.TemplateResponse(
            request,
            "scanner.html",
            {
                "scanner": scanner,
                "runs": runs,
                "error": request.query_params.get("error", ""),
            },
        )

    @app.post("/scanners/{scanner_id}/enabled")
    async def set_enabled(request: Request, scanner_id: str) -> RedirectResponse:
        form = await _form(request)
        enabled = form.get("enabled") == "1"
        try:
            _desk(request).set_enabled(scanner_id, enabled)
        except DeskError as exc:
            return _back(f"/scanners/{scanner_id}", str(exc))
        return RedirectResponse(f"/scanners/{scanner_id}", status_code=303)

    @app.post("/scanners/{scanner_id}/run")
    async def run_scanner(request: Request, scanner_id: str) -> RedirectResponse:
        root = _root(request)
        try:
            panel = _panel(root)
            run_id = _desk(request).run_scanner(scanner_id, panel)
        except DeskError as exc:
            return _back(f"/scanners/{scanner_id}", str(exc))
        return RedirectResponse(f"/scanners/{scanner_id}/runs/{run_id}", status_code=303)

    @app.get("/scanners/{scanner_id}/runs/{run_id}", response_class=HTMLResponse)
    def run_page(request: Request, scanner_id: str, run_id: int) -> HTMLResponse:
        desk = _desk(request)
        try:
            scanner = desk.scanner(scanner_id)
            run = desk.run(run_id)
        except DeskError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if run.scanner_id != scanner_id:
            raise HTTPException(status_code=404, detail="Run not found")
        return templates.TemplateResponse(
            request,
            "run.html",
            {
                "scanner": scanner,
                "run": run,
                "today": datetime.now(IST).date().isoformat(),
                "error": request.query_params.get("error", ""),
            },
        )

    @app.post("/orders/{order_id}/fill")
    async def record_fill(request: Request, order_id: int) -> RedirectResponse:
        form = await _form(request)
        back = _order_back(form)
        try:
            quantity = float(form.get("quantity", ""))
        except ValueError:
            return _back(back, "Quantity has to be a number.")
        price_text = form.get("price", "")
        price = None
        if price_text != "":
            try:
                price = float(price_text)
            except ValueError:
                return _back(back, "Price has to be a number.")
        try:
            run_id = _desk(request).record_fill(order_id, quantity, price, form.get("traded_on", ""))
        except DeskError as exc:
            return _back(back, str(exc))
        scanner_id = form.get("scanner_id", "")
        return RedirectResponse(f"/scanners/{scanner_id}/runs/{run_id}", status_code=303)

    @app.post("/orders/{order_id}/skip")
    async def skip_order(request: Request, order_id: int) -> RedirectResponse:
        form = await _form(request)
        back = _order_back(form)
        try:
            run_id = _desk(request).skip_order(order_id)
        except DeskError as exc:
            return _back(back, str(exc))
        scanner_id = form.get("scanner_id", "")
        return RedirectResponse(f"/scanners/{scanner_id}/runs/{run_id}", status_code=303)

    @app.get("/portfolio", response_class=HTMLResponse)
    def portfolio_page(request: Request) -> HTMLResponse:
        root = _root(request)
        catalog = load_catalog(root)
        titles = {strategy.id: strategy.title for strategy in catalog}
        desk = _desk(request)
        view = desk.portfolio(month_end_prices(root / "data" / "cache" / "full_universe_monthly.parquet"), titles)
        joined = {sleeve.strategy_id for sleeve in view.sleeves}
        available = [strategy for strategy in catalog if strategy.id not in joined]
        return templates.TemplateResponse(
            request,
            "portfolio.html",
            {
                "view": view,
                "available": available,
                "error": request.query_params.get("error", ""),
            },
        )

    @app.post("/portfolio/join")
    async def join_strategy(request: Request) -> RedirectResponse:
        form = await _form(request)
        strategy_id = form.get("strategy_id", "")
        if get_strategy(strategy_id, _root(request)) is None:
            return _back("/portfolio", "Strategy not found.")
        try:
            cash = float(form.get("cash", ""))
        except ValueError:
            return _back("/portfolio", "Cash has to be a number.")
        try:
            _desk(request).join(strategy_id, cash)
        except DeskError as exc:
            return _back("/portfolio", str(exc))
        return RedirectResponse("/portfolio", status_code=303)

    return app


def _root(request: Request) -> Path:
    return (request.app.state.root or repo_root()).resolve()


def _desk(request: Request) -> Desk:
    path = request.app.state.desk_path
    if path is None:
        path = _root(request) / "data" / "desk.sqlite"
    return Desk(path)


def _panel(root: Path) -> pd.DataFrame:
    path = root / "data" / "cache" / "full_universe_monthly.parquet"
    if not path.is_file():
        raise DeskError(f"Monthly panel not found: {path}")
    frame = pd.read_parquet(path)
    frame["Date"] = pd.to_datetime(frame["Date"])
    return frame


async def _form(request: Request) -> dict[str, str]:
    raw = (await request.body()).decode()
    parsed = parse_qs(raw, keep_blank_values=True)
    return {key: values[-1] for key, values in parsed.items()}


def _back(url: str, error: str) -> RedirectResponse:
    return RedirectResponse(f"{url}?error={quote(error)}", status_code=303)


def _order_back(form: dict[str, str]) -> str:
    scanner_id = form.get("scanner_id", "")
    run_id = form.get("run_id", "")
    if scanner_id and run_id:
        return f"/scanners/{scanner_id}/runs/{run_id}"
    if scanner_id:
        return f"/scanners/{scanner_id}"
    return "/scanners"


def _money(value: float) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}₹{abs(value):,.2f}"


def _qty(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return f"{value:,.0f}"
    text = f"{value:,.4f}".rstrip("0").rstrip(".")
    return text

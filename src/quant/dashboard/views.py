"""Turn a catalog entry into overview metrics, analysis tables, and trade pages."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from html import escape
from pathlib import Path

from quant.dashboard.catalog import FAMILY_ORDER, Document, Strategy
from quant.dashboard.portfolio import build_books

PAGE_SIZE = 50
_MAX_TABLE_ROWS = 40
_MAX_EXTRA_TABLES = 12
_TRADE_KEYS = {"signal", "entry", "exit", "pnl", "symbol", "entry_date", "signal_date"}
_PERCENT_KEYS = {
    "cagr",
    "ret",
    "avg_month",
    "win_months",
    "win_rate",
    "trade_win_rate",
    "trade_median",
    "trade_mean",
    "avg_turnover",
    "time_long",
    "time_short",
    "time_flat",
    "cost_per_year",
    "up",
    "pct",
}
_DRAWDOWN_KEYS = {"max_dd", "dd", "max_drawdown", "p50dd", "p05dd", "train_dd", "val_dd", "test_dd", "full_dd"}
_COUNT_KEYS = {
    "n",
    "months",
    "sessions",
    "eligible",
    "robust",
    "year",
    "n_trades",
    "n_paths",
    "block_months",
    "seed",
    "bucket",
    "dte",
    "qty",
}


@dataclass(frozen=True)
class Metric:
    label: str
    value: str
    tone: str = ""


@dataclass(frozen=True)
class Table:
    title: str
    columns: list[str]
    rows: list[list[str]]
    note: str = ""


@dataclass(frozen=True)
class Chart:
    title: str
    svg: str


@dataclass(frozen=True)
class ReportView:
    name: str
    blurb: str
    metrics: list[Metric]
    charts: list[Chart]
    tables: list[Table]


@dataclass(frozen=True)
class TradeTable:
    source: str
    columns: list[str]
    rows: list[list[str]]
    page: int
    pages: int
    total: int


@dataclass(frozen=True)
class Card:
    strategy: Strategy
    metrics: list[Metric]
    marks: list[str]


@dataclass(frozen=True)
class StrategyPage:
    strategy: Strategy
    metrics: list[Metric]
    verdict: str
    rules: list[tuple[str, str]]
    execution: list[tuple[str, str]]
    narratives: list[tuple[str, str]]
    reports: list[ReportView]
    trades: list[TradeTable]
    portfolio: list[dict]


def build_page(strategy: Strategy, *, page: int = 1, source: str = "") -> StrategyPage:
    payloads = [_load_json(doc) for doc in strategy.documents if doc.kind == "data"]
    payloads = [(doc, payload) for doc, payload in payloads if isinstance(payload, dict)]
    primary = _primary_payload(strategy, payloads)
    verdict = ""
    for _, payload in _primary_first(strategy, payloads):
        verdict = _verdict(payload)
        if verdict:
            break
    return StrategyPage(
        strategy=strategy,
        metrics=_metrics_from(primary) if primary else [],
        verdict=verdict,
        rules=[(doc.name, render_markdown(_read(doc.path))) for doc in strategy.documents if doc.kind == "rules"],
        execution=[
            (doc.name, render_markdown(_read(doc.path))) for doc in strategy.documents if doc.kind == "execution"
        ],
        narratives=[
            (doc.name, render_markdown(_read(doc.path))) for doc in strategy.documents if doc.kind == "narrative"
        ],
        reports=[_report_view(doc, payload) for doc, payload in payloads],
        trades=_trade_tables(strategy, payloads, page=page, source=source),
        portfolio=build_books(_raw_trade_sources(strategy, payloads)),
    )


def index_cards(strategies: list[Strategy]) -> list[tuple[str, list[Card]]]:
    cards = [_card(strategy) for strategy in strategies]
    grouped: list[tuple[str, list[Card]]] = []
    for family in FAMILY_ORDER:
        items = [card for card in cards if card.strategy.family == family]
        if items:
            grouped.append((family, items))
    return grouped


def _card(strategy: Strategy) -> Card:
    payloads = [_load_json(doc) for doc in strategy.documents if doc.kind == "data"]
    loaded = [(doc, payload) for doc, payload in payloads if isinstance(payload, dict)]
    primary = _primary_payload(strategy, loaded)
    marks: list[str] = []
    if any(doc.kind == "rules" for doc in strategy.documents):
        marks.append("Rules")
    if any(doc.kind == "execution" for doc in strategy.documents):
        marks.append("Execution")
    if loaded or any(doc.kind == "narrative" for doc in strategy.documents):
        marks.append("Analysis")
    has_sheet = any(doc.kind == "trades" for doc in strategy.documents)
    has_rows = any(_find_trade_lists(payload) for _, payload in loaded)
    if has_sheet or has_rows:
        marks.append("Trades")
    return Card(strategy, _metrics_from(primary) if primary else [], marks)


def headline_metrics(strategy: Strategy) -> list[Metric]:
    payloads = [_load_json(doc) for doc in strategy.documents if doc.kind == "data"]
    loaded = [(doc, payload) for doc, payload in payloads if isinstance(payload, dict)]
    primary = _primary_payload(strategy, loaded)
    if primary is None:
        return []
    return _metrics_from(primary)


def render_markdown(text: str) -> str:
    import markdown

    return markdown.markdown(
        text,
        extensions=["tables", "fenced_code", "sane_lists"],
    )


def slice_page(rows: list, page: int, size: int = PAGE_SIZE) -> tuple[int, int, list]:
    total_pages = max(1, math.ceil(len(rows) / size)) if rows else 1
    current = min(max(page, 1), total_pages)
    start = (current - 1) * size
    return current, total_pages, rows[start : start + size]


def _report_view(doc: Document, payload: dict) -> ReportView:
    charts: list[Chart] = []
    tables: list[Table] = []
    consumed: set[str] = set()

    walk = payload.get("walk_forward")
    if isinstance(walk, list) and walk:
        table, chart = _series_table(f"Walk forward · {doc.name}", walk)
        if table is not None:
            tables.append(table)
            consumed.add("walk_forward")
        if chart is not None:
            charts.append(chart)

    for title, windows in _window_blocks(payload):
        table, chart = _windows_table(f"{title} · {doc.name}", windows)
        if table is not None:
            tables.append(table)
        if chart is not None:
            charts.append(chart)
    if isinstance(payload.get("windows"), dict):
        consumed.add("windows")

    folds = payload.get("folds")
    if isinstance(folds, list) and folds:
        fold_table = _fold_table(f"Walk-forward folds · {doc.name}", folds)
        if fold_table is not None:
            tables.append(fold_table)
            consumed.add("folds")

    years = payload.get("years")
    if isinstance(years, list) and years:
        year_table, year_chart = _years(doc.name, years)
        if year_table is not None:
            tables.append(year_table)
            consumed.add("years")
        if year_chart is not None:
            charts.append(year_chart)

    for key, value in payload.items():
        if not key.startswith("monte_carlo") or not isinstance(value, dict):
            continue
        tables.extend(_monte_carlo(key, doc.name, value))
        consumed.add(key)

    if "trades" in payload:
        consumed.add("trades")
    consumed.update({"verdict", "rule", "note"})
    tables.extend(_extra_tables(doc.name, payload, consumed))

    blurb = ""
    for key in ("rule", "note"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            blurb = " ".join(value.split())
            break
    return ReportView(
        name=doc.name,
        blurb=blurb,
        metrics=_metrics_from(payload),
        charts=charts,
        tables=tables,
    )


def _metrics_from(payload: dict) -> list[Metric]:
    block = _headline_block(payload)
    if block is None:
        return []
    metrics: list[Metric] = []
    cagr = _first(block, "cagr")
    if cagr is not None:
        metrics.append(Metric("CAGR", _format_number("cagr", cagr), "up" if cagr >= 0 else "down"))
    drawdown = _first(block, "max_dd", "dd", "max_drawdown")
    if drawdown is not None:
        metrics.append(Metric("Max drawdown", _format_number("max_dd", drawdown), "down"))
    multiple = _first(block, "multiple", "end_multiple", "final_multiple")
    if multiple is not None:
        metrics.append(Metric("Multiple", _format_number("multiple", multiple)))
    return metrics


def _headline_block(payload: dict) -> dict | None:
    candidates: list[dict] = []
    full = payload.get("full")
    if isinstance(full, dict):
        candidates.append(full)
    summary = payload.get("summary")
    if isinstance(summary, dict):
        net = summary.get("net")
        if isinstance(net, dict):
            candidates.append(net)
    buy_hold = payload.get("buy_hold")
    if isinstance(buy_hold, dict):
        candidates.append(buy_hold)
    stitched = payload.get("stitched_oos_from_2011")
    if isinstance(stitched, dict):
        candidates.append(stitched)
    candidates.append(payload)
    for block in candidates:
        if _first(block, "cagr") is not None:
            return block
    return None


def _verdict(payload: dict) -> str:
    verdict = payload.get("verdict")
    if isinstance(verdict, str) and verdict.strip():
        return " ".join(verdict.split())
    if "accepted" in payload and isinstance(payload.get("accepted"), bool):
        return "Accepted" if payload["accepted"] else "Not accepted"
    return ""


def _series_table(title: str, rows: list) -> tuple[Table | None, Chart | None]:
    sample = next((row for row in rows if isinstance(row, dict)), None)
    if sample is None:
        return None, None
    series = [
        key
        for key, value in sample.items()
        if isinstance(value, dict) and any(metric in value for metric in ("cagr", "max_dd", "dd"))
    ]
    if not series:
        return None, None
    table_rows: list[list[str]] = []
    labels: list[str] = []
    chart_series: dict[str, list[float]] = {key: [] for key in series}
    for row in rows:
        if not isinstance(row, dict):
            continue
        label = str(row.get("window") or row.get("name") or "")
        labels.append(label)
        for key in series:
            block = row.get(key) if isinstance(row.get(key), dict) else {}
            cagr = _first(block, "cagr")
            chart_series[key].append(float(cagr) if isinstance(cagr, (int, float)) else 0.0)
            table_rows.append(
                [
                    label,
                    _label(key),
                    _format_number("cagr", cagr),
                    _format_number("max_dd", _first(block, "max_dd", "dd", "max_drawdown")),
                    _format_number("multiple", _first(block, "end_multiple", "multiple", "final_multiple")),
                ]
            )
    chart = _grouped_bars(title, labels, {_label(key): values for key, values in chart_series.items()})
    return (
        Table(title, ["Window", "Book", "CAGR", "Max drawdown", "Multiple"], table_rows),
        chart,
    )


def _window_blocks(payload: dict) -> list[tuple[str, dict]]:
    found: list[tuple[str, dict]] = []
    windows = payload.get("windows")
    if isinstance(windows, dict):
        found.append(("Windows", windows))
    summary = payload.get("summary")
    if isinstance(summary, dict) and isinstance(summary.get("windows"), dict):
        found.append(("Windows", summary["windows"]))
    return found


def _windows_table(title: str, windows: dict) -> tuple[Table | None, Chart | None]:
    rows: list[list[str]] = []
    labels: list[str] = []
    values: list[float] = []
    nested = False
    for name, block in windows.items():
        if not isinstance(block, dict):
            continue
        books = {key: value for key, value in block.items() if isinstance(value, dict) and _first(value, "cagr") is not None}
        if books and _first(block, "cagr") is None:
            nested = True
            for book, stats in books.items():
                cagr = _first(stats, "cagr")
                rows.append(
                    [
                        str(name),
                        _label(book),
                        _format_number("cagr", cagr),
                        _format_number("max_dd", _first(stats, "max_dd", "dd", "max_drawdown")),
                        _format_number("multiple", _first(stats, "multiple", "end_multiple", "final_multiple")),
                    ]
                )
                if not labels or labels[-1] != str(name):
                    labels.append(str(name))
                    values.append(float(cagr) if isinstance(cagr, (int, float)) else 0.0)
            continue
        cagr = _first(block, "cagr")
        if cagr is None and not any(isinstance(value, (int, float)) for value in block.values()):
            continue
        rows.append(
            [
                str(name),
                _format_number("cagr", cagr),
                _format_number("max_dd", _first(block, "max_dd", "dd", "max_drawdown")),
                _format_number("multiple", _first(block, "multiple", "end_multiple", "final_multiple")),
                _format_number("months", block.get("months")),
            ]
        )
        labels.append(str(name))
        values.append(float(cagr) if isinstance(cagr, (int, float)) else 0.0)
    if not rows:
        return None, None
    if nested:
        table = Table(title, ["Window", "Book", "CAGR", "Max drawdown", "Multiple"], rows)
        chart = None
    else:
        table = Table(title, ["Window", "CAGR", "Max drawdown", "Multiple", "Months"], rows)
        chart = _bar_chart(title, labels, values)
    return table, chart


def _fold_table(title: str, folds: list) -> Table | None:
    sample = next((row for row in folds if isinstance(row, dict)), None)
    if sample is None:
        return None
    train = sample.get("train")
    test = sample.get("test")
    if not isinstance(train, dict) or not isinstance(test, dict):
        return None
    if "pnl" not in train and "cagr" not in train:
        return None
    rows = []
    for fold in folds:
        if not isinstance(fold, dict):
            continue
        train_block = fold.get("train") if isinstance(fold.get("train"), dict) else {}
        test_block = fold.get("test") if isinstance(fold.get("test"), dict) else {}
        metric = "pnl" if "pnl" in train_block or "pnl" in test_block else "cagr"
        rows.append(
            [
                str(fold.get("test_month") or fold.get("window") or ""),
                _format_number(metric, train_block.get(metric)),
                _format_number(metric, test_block.get(metric)),
                _clip(str(fold.get("rule") or ""), 180),
            ]
        )
    metric_label = "P&L" if metric == "pnl" else "CAGR"
    return Table(title, ["Test window", f"Train {metric_label}", f"Test {metric_label}", "Rule"], rows)


def _years(name: str, years: list) -> tuple[Table | None, Chart | None]:
    rows = []
    labels = []
    values = []
    for item in years:
        if not isinstance(item, dict) or "year" not in item:
            continue
        ret = item.get("ret")
        rows.append(
            [
                _format_number("year", item.get("year")),
                str(item.get("mark") or ""),
                _format_number("ret", ret),
                _format_number("multiple", item.get("multiple")) if "multiple" in item else "—",
            ]
        )
        labels.append(str(item.get("year")))
        values.append(float(ret) if isinstance(ret, (int, float)) else 0.0)
    if not rows:
        return None, None
    title = f"Yearly returns · {name}"
    return Table(title, ["Year", "Mark", "Return", "Multiple"], rows), _bar_chart(title, labels, values)


def _monte_carlo(key: str, name: str, block: dict) -> list[Table]:
    rest = key.removeprefix("monte_carlo").lstrip("_")
    title = "Monte Carlo" + (f" · {_label(rest)}" if rest else "") + f" · {name}"
    nested = {item_key: value for item_key, value in block.items() if isinstance(value, dict)}
    scalars = {item_key: value for item_key, value in block.items() if not isinstance(value, (dict, list))}
    tables: list[Table] = []
    if scalars and nested:
        tables.append(_kv_table(title, scalars))
    if nested:
        for item_key, value in nested.items():
            tables.append(_kv_table(f"{title} — {_label(item_key)}", value))
        return tables
    tables.append(_kv_table(title, block))
    return tables


def _kv_table(title: str, block: dict) -> Table:
    rows = []
    for key, value in block.items():
        if isinstance(value, (dict, list)):
            continue
        rows.append([_label(str(key)), _format_number(str(key), value)])
    return Table(title, ["Stat", "Value"], rows)


def _extra_tables(name: str, payload: dict, consumed: set[str]) -> list[Table]:
    tables: list[Table] = []
    scalars: list[tuple[str, object]] = []
    for key, value in payload.items():
        if key in consumed or key.startswith("monte_carlo"):
            continue
        if isinstance(value, (dict, list)):
            rendered = _present(f"{_label(key)} · {name}", key, value)
            tables.extend(rendered)
        elif value is not None:
            scalars.append((key, value))
        if len(tables) >= _MAX_EXTRA_TABLES:
            break
    if scalars:
        tables.insert(0, _kv_table(f"Details · {name}", dict(scalars)))
    return tables[: _MAX_EXTRA_TABLES + 1]


def _present(title: str, key: str, value: object) -> list[Table]:
    if isinstance(value, list):
        if value and all(isinstance(item, dict) for item in value[:3]):
            return [_records_table(title, value)]
        if not value:
            return []
        shown = value[:20]
        rows = [[_scalar(item)] for item in shown]
        note = f"{len(value)} values" if len(value) > len(shown) else ""
        return [Table(title, [_label(key)], rows, note)]
    if not isinstance(value, dict):
        return []
    scalar_items = {item_key: item for item_key, item in value.items() if not isinstance(item, (dict, list))}
    nested = {item_key: item for item_key, item in value.items() if isinstance(item, (dict, list))}
    tables: list[Table] = []
    if scalar_items:
        tables.append(_kv_table(title, scalar_items))
    # One more level, so a book of windows still shows up, without walking the whole tree.
    for item_key, item in list(nested.items())[:6]:
        if item_key == "trades":
            continue
        child = f"{title} — {_label(item_key)}"
        if isinstance(item, dict) and all(not isinstance(inner, (dict, list)) for inner in item.values()):
            tables.append(_kv_table(child, item))
        elif isinstance(item, list) and item and all(isinstance(row, dict) for row in item[:3]):
            tables.append(_records_table(child, item))
        elif isinstance(item, dict):
            inner_scalars = {k: v for k, v in item.items() if not isinstance(v, (dict, list))}
            if inner_scalars:
                tables.append(_kv_table(child, inner_scalars))
    return tables


def _records_table(title: str, records: list) -> Table:
    columns: list[str] = []
    for record in records[:_MAX_TABLE_ROWS]:
        if not isinstance(record, dict):
            continue
        for key in record:
            if key not in columns and not isinstance(record[key], (dict, list)):
                columns.append(key)
            elif key not in columns:
                columns.append(key)
        if len(columns) >= 18:
            break
    columns = columns[:18]
    rows = []
    for record in records[:_MAX_TABLE_ROWS]:
        if not isinstance(record, dict):
            continue
        rows.append([_cell(key, record.get(key)) for key in columns])
    note = ""
    if len(records) > _MAX_TABLE_ROWS:
        note = f"Showing {_MAX_TABLE_ROWS} of {len(records)} rows"
    return Table(title, [_label(column) for column in columns], rows, note)


def _cell(key: str, value: object) -> str:
    if isinstance(value, dict):
        parts = [
            f"{_label(item_key)} {_format_number(item_key, item)}"
            for item_key, item in value.items()
            if isinstance(item, (int, float, str)) and not isinstance(item, bool)
        ]
        return ", ".join(parts[:6]) or "—"
    if isinstance(value, list):
        if len(value) > 4:
            return f"{len(value)} items"
        return ", ".join(_scalar(item) for item in value)
    return _format_number(key, value)


def _raw_trade_sources(strategy: Strategy, payloads: list[tuple[Document, dict]]) -> list[tuple[str, list[dict]]]:
    sources: list[tuple[str, list[dict]]] = []
    for doc in strategy.documents:
        if doc.kind != "trades":
            continue
        records = _read_sheet_records(doc.path)
        if records:
            sources.append((doc.name, records, doc.path))
    for doc, payload in payloads:
        for label, records in _find_trade_lists(payload):
            if records:
                sources.append((f"{doc.name} · {label}" if label else doc.name, records, None))
    return sources


def _read_sheet_records(path: Path) -> list[dict]:
    import pandas as pd

    try:
        frame = pd.read_excel(path)
    except (OSError, ValueError, ImportError):
        return []
    frame = frame.where(pd.notna(frame), None)
    return frame.to_dict(orient="records")


def _trade_tables(
    strategy: Strategy,
    payloads: list[tuple[Document, dict]],
    *,
    page: int,
    source: str,
) -> list[TradeTable]:
    found: list[tuple[str, list[str], list[list[str]]]] = []
    for doc in strategy.documents:
        if doc.kind != "trades":
            continue
        columns, rows = _read_sheet(doc.path)
        if columns:
            found.append((doc.name, columns, rows))
    for doc, payload in payloads:
        for label, records in _find_trade_lists(payload):
            columns, rows = _records_to_rows(records)
            if columns:
                found.append((f"{doc.name} · {label}" if label else doc.name, columns, rows))
    active = source or (found[0][0] if found else "")
    tables = []
    for name, columns, rows in found:
        current, pages, sliced = slice_page(rows, page if name == active else 1)
        tables.append(TradeTable(name, columns, sliced, current, pages, len(rows)))
    return tables


def _find_trade_lists(payload: dict) -> list[tuple[str, list[dict]]]:
    found: list[tuple[str, list[dict]]] = []

    def take(label: str, value: object) -> None:
        if isinstance(value, list) and _looks_like_trades(value):
            found.append((label, [row for row in value if isinstance(row, dict)]))
        elif isinstance(value, dict) and value and all(isinstance(item, list) for item in value.values()):
            for book, rows in value.items():
                if _looks_like_trades(rows):
                    tagged = []
                    for row in rows:
                        if isinstance(row, dict):
                            tagged.append({"book": book, **row})
                    found.append((str(book), tagged))

    if "trades" in payload:
        take("", payload.get("trades"))
    for key, value in payload.items():
        if key == "trades" or not isinstance(value, dict) or "trades" not in value:
            continue
        take(str(key), value.get("trades"))
    return found


def _looks_like_trades(value: object) -> bool:
    if not isinstance(value, list) or not value:
        return False
    sample = [row for row in value[:3] if isinstance(row, dict)]
    if not sample:
        return False
    keys: set[str] = set()
    for row in sample:
        keys.update(row)
    return bool(keys & _TRADE_KEYS)


def _records_to_rows(records: list[dict]) -> tuple[list[str], list[list[str]]]:
    columns: list[str] = []
    for record in records:
        for key in record:
            if key not in columns:
                columns.append(key)
    rows = [[_trade_cell(record.get(column)) for column in columns] for record in records]
    return [_label(column) for column in columns], rows


def _read_sheet(path: Path) -> tuple[list[str], list[list[str]]]:
    import pandas as pd

    try:
        frame = pd.read_excel(path)
    except (OSError, ValueError, ImportError):
        return [], []
    columns = [str(column) for column in frame.columns]
    rows = []
    for record in frame.itertuples(index=False):
        rows.append([_trade_cell(value) for value in record])
    return columns, rows


def _trade_cell(value: object) -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and math.isnan(value):
        return "—"
    if hasattr(value, "strftime"):
        try:
            return value.strftime("%Y-%m-%d")
        except (TypeError, ValueError):
            return str(value)
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        if abs(value - round(value)) < 1e-9 and abs(value) < 1e15:
            return f"{int(round(value)):,}"
        return f"{value:,.2f}"
    return str(value)


def _primary_payload(strategy: Strategy, payloads: list[tuple[Document, dict]]) -> dict | None:
    if not payloads:
        return None
    exact = [payload for doc, payload in payloads if doc.path.stem == strategy.id]
    if exact:
        return exact[0]
    return min(payloads, key=lambda item: (len(item[0].path.stem), item[0].name))[1]


def _primary_first(strategy: Strategy, payloads: list[tuple[Document, dict]]) -> list[tuple[Document, dict]]:
    return sorted(payloads, key=lambda item: (item[0].path.stem != strategy.id, len(item[0].path.stem), item[0].name))


def _load_json(doc: Document) -> tuple[Document, dict | None]:
    try:
        payload = json.loads(doc.path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return doc, None
    if not isinstance(payload, dict):
        return doc, None
    return doc, payload


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _first(block: dict, *keys: str):
    for key in keys:
        value = block.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
    return None


def _label(key: str) -> str:
    names = {
        "cagr": "CAGR",
        "max_dd": "Max drawdown",
        "dd": "Drawdown",
        "max_drawdown": "Max drawdown",
        "end_multiple": "Multiple",
        "final_multiple": "Multiple",
        "multiple": "Multiple",
        "pnl": "P&L",
        "pf": "Profit factor",
        "p05": "5th percentile",
        "p50": "Median",
        "p95": "95th percentile",
        "p05_multiple": "5th percentile multiple",
        "p50_multiple": "Median multiple",
        "p95_multiple": "95th percentile multiple",
        "p50_max_dd": "Median max drawdown",
        "p05_max_dd": "5th percentile max drawdown",
        "p_dd_past_50": "Chance of a 50% decline",
        "p_finish_up": "Chance of finishing up",
        "actual_multiple_pctile": "Actual multiple percentile",
        "nifty": "Nifty",
        "equal_weight": "Equal weight",
    }
    if key in names:
        return names[key]
    return key.replace("_", " ").capitalize()


def _format_number(key: str, value: object) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, str):
        return value
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return _scalar(value)
    if isinstance(value, float) and math.isnan(value):
        return "—"
    key_l = key.lower()
    if key_l in _COUNT_KEYS or key_l.endswith("_n"):
        return f"{int(round(value)):,}"
    if "bps" in key_l:
        return f"{value:,.1f} bps"
    if (
        key_l.startswith("p_")
        or key_l.endswith("_rate")
        or key_l.endswith("_pctile")
        or key_l.endswith("_percentile")
        or key_l.endswith("_share")
        or key_l.endswith("_cagr")
        or key_l in _PERCENT_KEYS
    ):
        return f"{value * 100:.1f}%"
    if key_l in _DRAWDOWN_KEYS or key_l.endswith("dd") or "drawdown" in key_l:
        return f"{value * 100:.1f}%"
    if "multiple" in key_l or key_l in {"p05", "p50", "p95"}:
        return f"{value:,.2f}×"
    if key_l in {"sharpe", "full_sharpe", "profit_factor", "pf"}:
        return f"{value:.2f}"
    if "inr" in key_l or key_l in {"pnl", "total", "ex_best", "worst", "gross_win"}:
        return f"{value:,.2f}"
    if isinstance(value, int) or (isinstance(value, float) and abs(value - round(value)) < 1e-9 and abs(value) >= 100):
        return f"{int(round(value)):,}"
    if abs(value) >= 1000:
        return f"{value:,.2f}"
    if abs(value) >= 10:
        return f"{value:,.2f}"
    return f"{value:.4f}".rstrip("0").rstrip(".")


def _scalar(value: object) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return _format_number("", value)
    return str(value)


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _bar_chart(title: str, labels: list[str], values: list[float]) -> Chart | None:
    if not values or not any(values):
        return None
    return Chart(title, _bars_svg(title, labels, {"Return": values}))


def _grouped_bars(title: str, labels: list[str], series: dict[str, list[float]]) -> Chart | None:
    if not labels or not series:
        return None
    if not any(value for values in series.values() for value in values):
        return None
    return Chart(title, _bars_svg(title, labels, series))


def _bars_svg(title: str, labels: list[str], series: dict[str, list[float]]) -> str:
    width = 760
    height = 220
    pad_l, pad_r, pad_t, pad_b = 44, 12, 28, 42
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    flat = [value for values in series.values() for value in values]
    max_abs = max(abs(value) for value in flat) or 1.0
    has_negative = any(value < 0 for value in flat)
    if has_negative:
        zero_y = pad_t + plot_h / 2
        scale = (plot_h / 2) / max_abs
    else:
        zero_y = pad_t + plot_h
        scale = plot_h / max_abs
    names = list(series)
    group_count = max(len(labels), 1)
    group_w = plot_w / group_count
    bar_w = max(2.0, min(18.0, (group_w * 0.7) / max(len(names), 1)))
    colors = ["#1f6b4a", "#8a5a2a", "#3d5a80", "#6b3f69"]
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img">',
        f"<title>{escape(title)}</title>",
        f'<line x1="{pad_l}" y1="{zero_y:.1f}" x2="{width - pad_r}" y2="{zero_y:.1f}" stroke="#d9d2c5"/>',
    ]
    for index, label in enumerate(labels):
        offset = pad_l + index * group_w + (group_w - bar_w * len(names)) / 2
        for series_index, name in enumerate(names):
            values = series[name]
            value = values[index] if index < len(values) else 0.0
            bar_h = abs(value) * scale
            y = zero_y - bar_h if value >= 0 else zero_y
            color = colors[series_index % len(colors)]
            if value < 0 and len(names) == 1:
                color = "#9a3b2f"
            x = offset + series_index * bar_w
            parts.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(bar_w - 2, 1):.1f}" height="{bar_h:.1f}" fill="{color}">'
                f"<title>{escape(label)} {escape(name)}: {value * 100:.1f}%</title></rect>"
            )
        if group_count <= 18:
            parts.append(
                f'<text x="{pad_l + index * group_w + group_w / 2:.1f}" y="{height - 16}" '
                f'text-anchor="middle" font-size="11" fill="#5c564c">{escape(label)}</text>'
            )
    if len(names) > 1:
        legend_x = pad_l
        for series_index, name in enumerate(names):
            color = colors[series_index % len(colors)]
            parts.append(f'<rect x="{legend_x}" y="8" width="10" height="10" fill="{color}"/>')
            parts.append(
                f'<text x="{legend_x + 14}" y="17" font-size="11" fill="#3f3a33">{escape(name)}</text>'
            )
            legend_x += 14 + len(name) * 6.4 + 16
    parts.append("</svg>")
    return "".join(parts)

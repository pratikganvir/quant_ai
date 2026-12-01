"""Bearer token required on HTTP MCP and REST routes."""

from __future__ import annotations

from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from quant.mcp_auth import McpTokenMiddleware, presented_token, tokens_equal


def _app() -> Starlette:
    async def health(_request):
        return PlainTextResponse("up")

    async def mcp(_request):
        return PlainTextResponse("mcp")

    async def bars(_request):
        return PlainTextResponse("bars")

    app = Starlette(
        routes=[
            Route("/health", health),
            Route("/mcp", mcp, methods=["GET", "POST"]),
            Route("/api/daily/{symbol}", bars),
        ]
    )
    app.add_middleware(McpTokenMiddleware, token="secret-token")
    return app


def test_tokens_equal_ignores_length_difference():
    assert tokens_equal(b"secret-token", b"secret-token")
    assert not tokens_equal(b"secret-token", b"nope")
    assert not tokens_equal(b"short", b"secret-token")


def test_presented_token_bearer_and_api_key():
    bearer = presented_token({"headers": [(b"authorization", b"Bearer secret-token")]})
    assert bearer == b"secret-token"
    api_key = presented_token({"headers": [(b"x-api-key", b"secret-token")]})
    assert api_key == b"secret-token"
    assert presented_token({"headers": []}) is None
    assert presented_token({"headers": [(b"authorization", b"Basic abc")]}) == b""


def test_health_is_public_and_data_routes_require_token():
    client = TestClient(_app())
    assert client.get("/health").status_code == 200
    denied = client.get("/api/daily/RELIANCE")
    assert denied.status_code == 401
    assert denied.json()["error"] == "unauthorized"
    assert client.post("/mcp").status_code == 401

    headers = {"Authorization": "Bearer secret-token"}
    assert client.get("/api/daily/RELIANCE", headers=headers).status_code == 200
    assert client.post("/mcp", headers=headers).text == "mcp"
    assert client.get("/api/daily/RELIANCE", headers={"X-API-Key": "secret-token"}).text == "bars"
    assert client.get("/mcp", headers={"Authorization": "Bearer wrong"}).status_code == 401

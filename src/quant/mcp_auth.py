"""Bearer-token gate for the HTTP and SSE MCP server, including REST routes.

Stdio stays local: there is no request header to check. Network listeners require
``QUANT_MCP_TOKEN`` unless the process is started with ``--insecure``.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from typing import Any

import quant.config  # noqa: F401  # load repo .env into the environment

PUBLIC_PATHS = frozenset({"/health"})


def mcp_api_token() -> str | None:
    raw = os.getenv("QUANT_MCP_TOKEN", "").strip()
    return raw or None


def tokens_equal(presented: bytes, expected: bytes) -> bool:
    """Compare tokens without leaking the expected length through an early return."""
    return hmac.compare_digest(hashlib.sha256(presented).digest(), hashlib.sha256(expected).digest())


def presented_token(scope: dict[str, Any]) -> bytes | None:
    """Token from ``Authorization: Bearer`` or ``X-API-Key``. Missing header returns None."""
    auth: bytes | None = None
    api_key: bytes | None = None
    for key, value in scope.get("headers") or []:
        lowered = key.lower()
        if lowered == b"authorization":
            auth = value
        elif lowered == b"x-api-key":
            api_key = value
    if auth is not None:
        prefix = b"bearer "
        if auth[: len(prefix)].lower() == prefix:
            token = auth[len(prefix) :].strip()
            return token or b""
        return b""
    if api_key is not None:
        return api_key.strip()
    return None


class McpTokenMiddleware:
    """Reject every HTTP route except ``/health`` when the shared token does not match."""

    def __init__(self, app: Any, token: str) -> None:
        if not token or not str(token).strip():
            raise ValueError("MCP token is empty")
        self.app = app
        self._token = str(token).strip().encode()

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path") or ""
        if path in PUBLIC_PATHS:
            await self.app(scope, receive, send)
            return
        presented = presented_token(scope)
        if presented is not None and tokens_equal(presented, self._token):
            await self.app(scope, receive, send)
            return
        body = b'{"error":"unauthorized","error_description":"Bearer token required"}'
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"www-authenticate", b'Bearer realm="quant-mcp"'),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

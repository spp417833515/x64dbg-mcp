"""用户层·入口安全 · ASGI 中间件:Bearer 令牌鉴权(Claude Code 原生支持)。

局域网部署:控制端 .mcp.json 用 headers.Authorization=Bearer <token> 连接。
注:令牌走明文 HTTP,仅适合可信局域网;不可信网络请叠加 TLS。
"""
from __future__ import annotations

import hmac

from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class TokenMiddleware:
    def __init__(self, app: ASGIApp, token: str) -> None:
        self.app = app
        self._expected = f"Bearer {token}"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":  # 未知 scope(如 websocket)→ 失败关闭
            return
        headers = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        provided = headers.get("authorization", "")
        if not hmac.compare_digest(provided, self._expected):
            await PlainTextResponse("unauthorized", status_code=401)(scope, receive, send)
            return
        await self.app(scope, receive, send)

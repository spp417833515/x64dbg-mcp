from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from agent.server.security import TokenMiddleware

TOKEN = "test-token-1234567890"


async def _ok(_req):
    return PlainTextResponse("ok")


def _client():
    inner = Starlette(routes=[Route("/mcp", _ok, methods=["POST", "GET"])])
    return TestClient(TokenMiddleware(inner, token=TOKEN))


def test_no_token_rejected():
    assert _client().post("/mcp").status_code == 401


def test_wrong_token_rejected():
    r = _client().post("/mcp", headers={"authorization": "Bearer nope"})
    assert r.status_code == 401


def test_right_token_accepted():
    r = _client().post("/mcp", headers={"authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 200 and r.text == "ok"

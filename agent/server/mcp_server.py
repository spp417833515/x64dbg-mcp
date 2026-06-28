"""用户层·入口 · FastMCP 工具装配 + Streamable HTTP ASGI 应用 + 签名中间件。

工具一行转发到业务层 Orchestrator(全部 async,阻塞调用在业务层卸出事件循环)。
本层只做边界校验(地址/大小解析、base64 编解码),不含业务判断、不直接调适配器。
会话式调试:attach/spawn → hook/read/write/modules/resolve → stream_events → teardown。
"""
from __future__ import annotations

import base64

from mcp.server.fastmcp import FastMCP, Image

from ..service.orchestrator import Orchestrator
from .security import TokenMiddleware

_MAX_READ = 16 * 1024 * 1024  # 单次读内存上限 16MB


def _addr(s: str) -> int:
    v = int(s, 0)  # 支持 0x 十六进制或十进制
    if not 0 <= v < 2 ** 64:
        raise ValueError(f"地址超范围: {s}")
    return v


def build_mcp(orch: Orchestrator | None = None) -> FastMCP:
    orch = orch or Orchestrator()
    mcp = FastMCP("remote-behavior-agent")

    # —— 进程级 ——
    @mcp.tool()
    async def launch(path: str, argv: list[str] | None = None) -> dict:
        """在目标机启动进程,返回 pid。"""
        return {"pid": await orch.launch(path, argv)}

    @mcp.tool()
    async def screenshot(max_width: int = 1600) -> Image:
        """截目标机主屏(缩放+JPEG),返回 MCP 图片内容(headless 黑屏会显式报错)。"""
        return Image(data=await orch.screenshot(max_width), format="jpeg")

    @mcp.tool()
    async def list_processes() -> list:
        """枚举目标机进程。"""
        return [{"pid": p.pid, "name": p.name} for p in await orch.enumerate_processes()]

    # —— 打开/关闭调试会话 ——
    @mcp.tool()
    async def attach(pid: int) -> dict:
        """attach 到已运行进程,返回 session_id。"""
        return {"session_id": await orch.attach(pid)}

    @mcp.tool()
    async def spawn(path: str, argv: list[str] | None = None) -> dict:
        """挂起启动目标(未放行),返回 session_id;装好断点后调 resume。"""
        return {"session_id": await orch.spawn(path, argv)}

    @mcp.tool()
    async def resume(session_id: str) -> dict:
        """放行挂起的进程。"""
        await orch.resume(session_id)
        return {"ok": True}

    @mcp.tool()
    async def teardown(session_id: str) -> dict:
        """结束会话:卸载脚本 + detach。"""
        await orch.teardown(session_id)
        return {"ok": True}

    # —— 断点(hook 式:命中抓现场,不暂停)——
    @mcp.tool()
    async def hook_api(session_id: str, api: str,
                       buf_arg: int | None = None, len_arg: int | None = None) -> dict:
        """在导出函数(按名,如 CreateFileW)下断;符号不存在会同步报错。
        可选 buf_arg/len_arg 指定"第几个参数是缓冲指针/长度"以 dump 命中时的缓冲。"""
        return {"hook": await orch.hook_api(session_id, api, buf_arg, len_arg)}

    @mcp.tool()
    async def hook_addr(session_id: str, addr: str,
                        buf_arg: int | None = None, len_arg: int | None = None) -> dict:
        """在指定地址(如 0x7ff...)下断。"""
        return {"hook": await orch.hook_addr(session_id, _addr(addr), buf_arg, len_arg)}

    @mcp.tool()
    async def stream_events(session_id: str, max_events: int = 50, timeout_ms: int = 2000) -> list:
        """长轮询拉取该会话的断点命中事件(到 max_events 或超时返回)。"""
        return await orch.drain_events(session_id, max_events, timeout_ms / 1000)

    # —— 内存 / 模块 / 符号 ——
    @mcp.tool()
    async def read_mem(session_id: str, addr: str, size: int) -> str:
        """读内存,返回 base64。addr 支持 0x 十六进制或十进制。"""
        if not 0 < size <= _MAX_READ:
            raise ValueError(f"size 超范围 (1..{_MAX_READ})")
        return base64.b64encode(await orch.read_mem(session_id, _addr(addr), size)).decode()

    @mcp.tool()
    async def write_mem(session_id: str, addr: str, data_b64: str) -> dict:
        """写内存(data 为 base64),返回写入字节数。"""
        return {"written": await orch.write_mem(session_id, _addr(addr), base64.b64decode(data_b64))}

    @mcp.tool()
    async def modules(session_id: str) -> list:
        """枚举目标进程已加载模块(name/base/size/path)。"""
        return await orch.modules(session_id)

    @mcp.tool()
    async def resolve(session_id: str, symbol: str) -> dict:
        """解析导出符号地址(如 CreateFileW),返回 0x 地址或 null。"""
        return {"addr": await orch.resolve(session_id, symbol)}

    return mcp


def build_app(token: str, orch: Orchestrator | None = None):
    """HTTP(Streamable)+ Bearer 令牌:局域网远程目标机用。"""
    app = build_mcp(orch).streamable_http_app()
    return TokenMiddleware(app, token=token)

"""业务层 · 调试会话编排 + 会话注册表 + 能力探测选后端。唯一持业务状态层。

会话生命周期:open(attach/spawn) → 操作(hook/read/write/modules/resolve) → 事件流 → teardown。
阻塞型 frida 调用一律 asyncio.to_thread 卸出事件循环 + wait_for 超时,单个卡死的目标不冻结 agent。
命中事件:后端线程 sink → call_soon_threadsafe 投递到有界 asyncio.Queue(满则丢弃并计数)。
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from ..adapters import app, screen
from ..adapters.debug_base import DebugBackend, Session
from ..adapters.debug_frida import FridaBackend
from ..logic.events import to_hook_event


class UnknownSession(KeyError):
    """业务错误转译:会话不存在。"""


class CapabilityUnsupported(RuntimeError):
    """业务错误转译:所选后端不支持该能力(不 fallback)。"""


@dataclass
class SessionMeta:
    session: Session
    created: float = field(default_factory=time.time)
    queue: asyncio.Queue | None = None
    dropped: int = 0
    drain_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class Orchestrator:
    def __init__(self, backend: DebugBackend | None = None,
                 rpc_timeout: float = 30.0, max_queue: int = 10000) -> None:
        self._backend = backend or FridaBackend()
        self._sessions: dict[str, SessionMeta] = {}
        self._rpc_timeout = rpc_timeout
        self._max_queue = max_queue

    def _be(self, verb: str) -> DebugBackend:
        if verb not in self._backend.capabilities():
            raise CapabilityUnsupported(f"后端 {self._backend.name} 不支持: {verb}")
        return self._backend

    async def _call(self, verb: str, fn, *args):
        """能力探测 + 卸出事件循环执行阻塞 frida 调用 + 超时(防卡死目标冻结 agent)。"""
        self._be(verb)
        return await asyncio.wait_for(asyncio.to_thread(fn, *args), self._rpc_timeout)

    # —— 无会话:进程级 ——
    async def launch(self, path: str, argv: list[str] | None = None) -> int:
        return await asyncio.to_thread(app.launch, path, argv)

    async def screenshot(self, max_width: int = 1600) -> bytes:
        return await asyncio.to_thread(screen.shot, max_width)

    async def enumerate_processes(self):
        return await self._call("enumerate", self._backend.enumerate_processes)

    # —— 打开调试会话 ——
    async def attach(self, pid: int) -> str:
        session = await self._call("attach", self._backend.attach, pid)
        return self._register(session)

    async def spawn(self, path: str, argv: list[str] | None = None) -> str:
        session = await self._call("spawn", self._backend.spawn, path, argv or [])
        return self._register(session)

    async def resume(self, sid: str) -> None:
        await self._call("resume", self._backend.resume, self._get(sid).session)

    # —— 会话内操作 ——
    async def hook_api(self, sid: str, api: str, buf_arg=None, len_arg=None) -> str:
        return await self._call("hook", self._backend.hook, self._get(sid).session, api, buf_arg, len_arg)

    async def hook_addr(self, sid: str, addr: int, buf_arg=None, len_arg=None) -> str:
        return await self._call("hook_addr", self._backend.hook_addr, self._get(sid).session, addr, buf_arg, len_arg)

    async def read_mem(self, sid: str, addr: int, size: int) -> bytes:
        return await self._call("read_mem", self._backend.read_mem, self._get(sid).session, addr, size)

    async def write_mem(self, sid: str, addr: int, data: bytes) -> int:
        return await self._call("write_mem", self._backend.write_mem, self._get(sid).session, addr, data)

    async def modules(self, sid: str) -> list[dict]:
        return await self._call("modules", self._backend.modules, self._get(sid).session)

    async def resolve(self, sid: str, symbol: str) -> str | None:
        return await self._call("resolve", self._backend.resolve, self._get(sid).session, symbol)

    async def drain_events(self, sid: str, max_events: int = 50, timeout_s: float = 2.0) -> list[dict]:
        meta = self._get(sid)
        async with meta.drain_lock:  # 同一会话串行消费,避免并发 drain 瓜分事件
            out: list[dict] = []
            while len(out) < max_events:
                try:
                    out.append(await asyncio.wait_for(meta.queue.get(), timeout_s))
                except asyncio.TimeoutError:
                    break
            if meta.dropped:
                out.append({"note": f"dropped {meta.dropped} events (queue full)"})
                meta.dropped = 0
            return out

    async def teardown(self, sid: str) -> None:
        meta = self._get(sid)
        await asyncio.to_thread(self._backend.teardown, meta.session)  # 先释放后端资源
        self._sessions.pop(sid, None)  # 成功后再摘登记,避免 desync/泄漏

    # —— 内部 ——
    def _register(self, session: Session) -> str:
        loop = asyncio.get_running_loop()
        meta = SessionMeta(session, queue=asyncio.Queue(maxsize=self._max_queue))
        self._sessions[session.id] = meta

        def sink(payload, data, ts):  # 后端线程调用 → 安全转交事件循环
            ev = to_hook_event(payload, session.id, ts, data).to_dict()
            loop.call_soon_threadsafe(self._offer, meta, ev)

        self._backend.set_sink(session, sink)
        return session.id

    def _offer(self, meta: SessionMeta, ev: dict) -> None:
        try:
            meta.queue.put_nowait(ev)
        except asyncio.QueueFull:
            meta.dropped += 1  # 背压:丢弃并计数,drain 时上报,绝不无界增长

    def _get(self, sid: str) -> SessionMeta:
        if sid not in self._sessions:
            raise UnknownSession(sid)
        return self._sessions[sid]

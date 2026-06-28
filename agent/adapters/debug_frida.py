"""用户层·适配器 · 基于 Frida 的跨平台调试后端。

agent 运行在目标机本地,用 frida.get_local_device();"远程"由上层 MCP 网络层负责。
本类只持 Frida 资源句柄;业务状态(会话归属/事件队列)住业务层 Orchestrator。

调试模型:Frida 是"插桩式调试"——在函数/地址下断,命中时抓现场(参数/调用栈/可选缓冲)
并继续执行(非暂停)。真·暂停单步断点属 x64dbg/GDB 原生后端(后续接入)。

事件投递:hook 脚本命中 → on_message(frida 线程)→ 调用 set_sink 注册的回调,
回调内由业务层做"线程→事件循环"安全转交(不阻塞、不占线程池)。
内存/模块/符号:用每会话一个常驻 rpc 脚本(attach 时 load 一次),复用 exports。
"""
from __future__ import annotations

import re
import shutil
import time
from dataclasses import dataclass, field
from uuid import uuid4

from .debug_base import EventSink, ExportNotFound, ProcInfo, Session

try:
    import frida
except ImportError:  # 缺失则在实例化时显式报错,绝不静默降级
    frida = None

_API_RE = re.compile(r"\A[A-Za-z0-9_]{1,128}\Z")  # \Z 不匹配尾随换行;fullmatch 双锚

# 每会话一个常驻 rpc 脚本:read 返回 ArrayBuffer(frida 直接给 bytes),不用慢的整数数组。
_RPC_JS = """
rpc.exports = {
    read(a, s) { const b = ptr(a).readByteArray(s); if (b === null) throw new Error('unreadable@' + a); return b; },
    write(a, bytes) { ptr(a).writeByteArray(bytes); return bytes.length; },
    mods() { return Process.enumerateModules().map(m => ({name: m.name, base: m.base.toString(), size: m.size, path: m.path})); },
    resolve(n) { const x = Module.findGlobalExportByName(n); return x ? x.toString() : null; }
};
"""


def _hook_js(target_js: str, label: str, buf_arg: int | None, len_arg: int | None) -> str:
    """构造命中脚本(单一信源:按名/按址共用同一抓现场体;缓冲 dump 可选且失败显式回传)。"""
    if buf_arg is not None and len_arg is not None:
        dump = (
            f"try {{ const n = args[{len_arg}].toInt32(); "
            f"if (n > 0 && n < 65536) {{ buf = args[{buf_arg}].readByteArray(n); }} }} "
            f"catch (e) {{ ev.dump_error = '' + e; }}"
        )
    else:
        dump = ""
    return f"""
const addr = {target_js};
send({{status: 'hooked', api: '{label}'}});
Interceptor.attach(addr, {{
    onEnter(args) {{
        const ev = {{api: '{label}', tid: Process.getCurrentThreadId(), args: []}};
        for (let i = 0; i < 4; i++) {{
            try {{ ev.args.push(args[i].toString()); }} catch (e) {{ ev.args.push(null); }}
        }}
        try {{ ev.backtrace = Thread.backtrace(this.context, Backtracer.ACCURATE).slice(0, 8).map(a => a.toString()); }} catch (e) {{}}
        let buf = null;
        {dump}
        send(ev, buf);
    }}
}});
"""


@dataclass
class _Handle:
    fsession: object
    rpc: object
    scripts: list = field(default_factory=list)
    sink: EventSink | None = None


class FridaBackend:
    name = "frida"

    def __init__(self) -> None:
        if frida is None:
            raise RuntimeError("frida 未安装:请 `pip install frida frida-tools`")
        self._device = frida.get_local_device()
        self._handles: dict[str, _Handle] = {}

    def capabilities(self) -> set[str]:
        return {"enumerate", "spawn", "attach", "resume", "hook", "hook_addr",
                "read_mem", "write_mem", "modules", "resolve"}

    def enumerate_processes(self) -> list[ProcInfo]:
        return [ProcInfo(p.pid, p.name) for p in self._device.enumerate_processes()]

    def _attach(self, pid: int) -> Session:
        fsession = self._device.attach(pid)
        rpc = fsession.create_script(_RPC_JS)
        rpc.load()  # 常驻 rpc,后续 read/write/mods/resolve 复用
        sid = uuid4().hex[:12]
        self._handles[sid] = _Handle(fsession=fsession, rpc=rpc)
        return Session(id=sid, pid=pid, backend=self.name)

    def spawn(self, path: str, argv: list[str]) -> Session:
        resolved = shutil.which(path) or path  # frida.spawn 不解析 PATH,先补上
        pid = self._device.spawn([resolved, *(argv or [])])  # 挂起
        return self._attach(pid)  # 已 attach,未 resume

    def attach(self, pid: int) -> Session:
        return self._attach(pid)

    def resume(self, session: Session) -> None:
        self._device.resume(session.pid)

    def set_sink(self, session: Session, sink: EventSink) -> None:
        self._handles[session.id].sink = sink

    def _on_message(self, sid: str):
        def on_message(message, data):
            h = self._handles.get(sid)
            if h is None or h.sink is None:
                return
            if message.get("type") == "send":
                h.sink(message.get("payload", {}), data, time.time())
            elif message.get("type") == "error":
                h.sink({"error": message.get("description", "script_error")}, None, time.time())
        return on_message

    def _load(self, session: Session, source: str) -> None:
        h = self._handles[session.id]
        script = h.fsession.create_script(source)
        script.on("message", self._on_message(session.id))
        script.load()
        h.scripts.append(script)

    # —— 断点(hook 式:命中抓现场,不暂停)——
    def hook(self, session: Session, api: str,
             buf_arg: int | None = None, len_arg: int | None = None) -> str:
        if not _API_RE.fullmatch(api):
            raise ValueError(f"非法 API 名 {api!r}(仅允许 1..128 个字母数字下划线)")
        addr = self.resolve(session, api)
        if addr is None:  # 下断前同步确认,不把"装断点失败"推迟到事件流
            raise ExportNotFound(api)
        self._load(session, _hook_js(f"ptr('{addr}')", api, buf_arg, len_arg))
        return f"{session.id}:{api}@{addr}"

    def hook_addr(self, session: Session, addr: int,
                  buf_arg: int | None = None, len_arg: int | None = None) -> str:
        h = hex(addr)
        self._load(session, _hook_js(f"ptr('{h}')", h, buf_arg, len_arg))
        return f"{session.id}:{h}"

    # —— 内存 / 模块 / 符号(常驻 rpc 复用)——
    def read_mem(self, session: Session, addr: int, size: int) -> bytes:
        return self._handles[session.id].rpc.exports_sync.read(str(addr), size)

    def write_mem(self, session: Session, addr: int, data: bytes) -> int:
        return self._handles[session.id].rpc.exports_sync.write(str(addr), list(data))

    def modules(self, session: Session) -> list[dict]:
        return self._handles[session.id].rpc.exports_sync.mods()

    def resolve(self, session: Session, symbol: str) -> str | None:
        return self._handles[session.id].rpc.exports_sync.resolve(symbol)

    def teardown(self, session: Session) -> None:
        h = self._handles.pop(session.id, None)
        if h is None:
            return
        for script in [*h.scripts, h.rpc]:
            try:
                script.unload()
            except frida.InvalidOperationError:  # 已失效,幂等清理
                pass
        try:
            h.fsession.detach()
        except frida.InvalidOperationError:
            pass

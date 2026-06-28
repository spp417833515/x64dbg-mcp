"""用户层·适配器接口 · DebugBackend 协议 + 数据契约。纯定义,无 IO。

后端通过 capabilities() 声明支持的 verb;业务层按"能力"而非"平台"选用,缺能力显式拒绝。
事件模型:命中事件由后端在其内部线程经 set_sink 注册的回调主动投递(回调内做线程→事件循环
的安全转交),不再用阻塞队列轮询。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol, runtime_checkable

# 命中回调:(payload 字典, 可选二进制缓冲, 时间戳),在后端内部线程被调用
EventSink = Callable[[dict, "bytes | None", float], None]


class ExportNotFound(LookupError):
    """符号在目标进程中找不到(下断点前同步判定,不推迟到事件流)。"""


@dataclass
class Session:
    id: str
    pid: int
    backend: str


@dataclass
class ProcInfo:
    pid: int
    name: str


@runtime_checkable
class DebugBackend(Protocol):
    name: str

    def capabilities(self) -> set[str]: ...

    def enumerate_processes(self) -> list[ProcInfo]: ...

    def spawn(self, path: str, argv: list[str]) -> Session: ...
    """挂起启动并 attach,但不 resume(留给 resume() 在装好断点后放行)。"""

    def attach(self, pid: int) -> Session: ...

    def resume(self, session: Session) -> None: ...

    def set_sink(self, session: Session, sink: EventSink) -> None: ...
    """注册命中事件回调(后端线程调用)。"""

    def hook(self, session: Session, api: str,
             buf_arg: int | None = None, len_arg: int | None = None) -> str: ...
    """在导出函数(按名)下断;符号不存在抛 ExportNotFound。
    可选 buf_arg/len_arg 指定"该参数是缓冲指针/长度"以 dump 缓冲。"""

    def hook_addr(self, session: Session, addr: int,
                  buf_arg: int | None = None, len_arg: int | None = None) -> str: ...

    def read_mem(self, session: Session, addr: int, size: int) -> bytes: ...

    def write_mem(self, session: Session, addr: int, data: bytes) -> int: ...

    def modules(self, session: Session) -> list[dict]: ...

    def resolve(self, session: Session, symbol: str) -> str | None: ...

    def teardown(self, session: Session) -> None: ...

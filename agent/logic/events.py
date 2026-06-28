"""逻辑层 · 纯函数 · Frida 原始消息 → 结构化 HookEvent。"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .decode import hexdump


@dataclass
class HookEvent:
    session_id: str
    ts: float
    api: str
    tid: int | None = None
    args: list = field(default_factory=list)
    backtrace: list = field(default_factory=list)
    data_len: int = 0
    data_preview: str | None = None
    note: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def to_hook_event(
    payload: dict, session_id: str, ts: float, data: bytes | None = None
) -> HookEvent:
    """把 Frida send() 的 payload(+可选二进制 data)规整为 HookEvent。"""
    return HookEvent(
        session_id=session_id,
        ts=ts,
        api=payload.get("api", "?"),
        tid=payload.get("tid"),
        args=list(payload.get("args", [])),
        backtrace=list(payload.get("backtrace", [])),
        data_len=len(data) if data else 0,
        data_preview=hexdump(data) if data else None,
        note=payload.get("status") or payload.get("error"),
    )

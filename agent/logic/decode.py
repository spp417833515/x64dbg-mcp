"""逻辑层 · 纯函数 · 字节缓冲解码与文本检索。"""
from __future__ import annotations


def hexdump(data: bytes, width: int = 16, max_bytes: int = 256) -> str:
    """把字节缓冲渲染成 hex+ascii 视图(截断到 max_bytes)。"""
    out: list[str] = []
    view = data[:max_bytes]
    for off in range(0, len(view), width):
        chunk = view[off:off + width]
        hexs = " ".join(f"{b:02x}" for b in chunk)
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        out.append(f"{off:08x}  {hexs:<{width * 3}}  {text}")
    if len(data) > max_bytes:
        out.append(f"... (+{len(data) - max_bytes} bytes)")
    return "\n".join(out)


def contains_text(data: bytes, needle: str) -> bool:
    """在缓冲中查找文本(同时尝试 utf-8 与 utf-16-le 宽字符)。"""
    if not needle:
        return False
    return needle.encode("utf-8") in data or needle.encode("utf-16-le") in data


def printable_strings(data: bytes, min_len: int = 4) -> list[str]:
    """抽取连续可打印 ascii 串。"""
    res: list[str] = []
    cur: list[str] = []
    for b in data:
        if 32 <= b < 127:
            cur.append(chr(b))
        else:
            if len(cur) >= min_len:
                res.append("".join(cur))
            cur = []
    if len(cur) >= min_len:
        res.append("".join(cur))
    return res

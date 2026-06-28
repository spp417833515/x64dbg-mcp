"""逻辑层 · 纯函数 · 截图非空白判定(防 headless 黑屏当成功)。"""
from __future__ import annotations


def is_blank(rgb: bytes, threshold: int = 8, step: int = 997) -> bool:
    """采样像素;取值极差小于阈值 → 近乎纯色/全黑 → 判为空白。"""
    if not rgb:
        return True
    sample = rgb[::step] or rgb[:1]
    return (max(sample) - min(sample)) < threshold

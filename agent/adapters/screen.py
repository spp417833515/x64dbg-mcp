"""用户层·适配器 · 屏幕截图(mss + Pillow 缩放/压缩)。需目标机有活动桌面会话。

为避免大图撑爆 MCP 结果,默认缩放到 max_width 并编码为 JPEG;由上层包成 MCP 图片内容返回。
"""
from __future__ import annotations

from io import BytesIO

from ..logic.imgcheck import is_blank

try:
    import mss
    from PIL import Image
except ImportError:
    mss = None


class ScreenBlankError(RuntimeError):
    """截图近乎纯色/全黑:多半是 headless / 无活动桌面会话。"""


def shot(max_width: int = 1600, quality: int = 75) -> bytes:
    """截主屏 → (按需)缩放 → JPEG 字节。"""
    if mss is None:
        raise RuntimeError("依赖缺失:请 `pip install mss pillow`")
    with mss.mss() as sct:
        raw = sct.grab(sct.monitors[0])
        if is_blank(bytes(raw.rgb)):
            raise ScreenBlankError("截图近乎纯色/全黑:目标机可能无活动桌面会话(headless)")
        im = Image.frombytes("RGB", raw.size, raw.rgb)
    if im.width > max_width:
        im = im.resize((max_width, round(im.height * max_width / im.width)))
    buf = BytesIO()
    im.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()

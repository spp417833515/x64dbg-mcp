"""用户层·适配器 · 普通启动进程(非挂起)。挂起启动见 DebugBackend.spawn。"""
from __future__ import annotations

import subprocess


def launch(path: str, argv: list[str] | None = None) -> int:
    proc = subprocess.Popen([path, *(argv or [])])
    return proc.pid

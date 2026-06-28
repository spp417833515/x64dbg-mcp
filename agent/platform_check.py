"""用户层·工具 · 启动权限自检(读 OS 状态)。缺权限显式报告,不降级。"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass


@dataclass
class CheckReport:
    ok: bool
    lines: list[str]

    def text(self) -> str:
        return "\n".join(self.lines)


def run_self_check() -> CheckReport:
    sysname = platform.system()
    lines = [f"[自检] 平台={sysname} python={platform.python_version()}"]
    ok = True

    try:
        import frida  # noqa: F401

        lines.append("  [OK] frida 可导入")
    except ImportError:
        ok = False
        lines.append("  [X] frida 缺失 → pip install frida frida-tools")

    if sysname == "Linux":
        ok = _check_ptrace(lines) and ok
    elif sysname == "Windows":
        _check_admin_win(lines)
    elif sysname == "Darwin":
        _check_sip(lines)

    return CheckReport(ok, lines)


def _check_ptrace(lines: list[str]) -> bool:
    try:
        v = open("/proc/sys/kernel/yama/ptrace_scope").read().strip()
    except OSError:
        lines.append("  ? 无法读 ptrace_scope")
        return True
    if v == "0" or os.geteuid() == 0:
        lines.append(f"  [OK] ptrace_scope={v} 可 attach")
        return True
    lines.append(
        f"  [X] ptrace_scope={v} → sudo sysctl -w kernel.yama.ptrace_scope=0(或以 root 运行)"
    )
    return False


def _check_admin_win(lines: list[str]) -> None:
    import ctypes

    admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    lines.append("  [OK] 管理员权限" if admin else "  ! 非管理员:attach 部分进程会失败,建议以管理员运行")


def _check_sip(lines: list[str]) -> None:
    csr = shutil.which("csrutil")
    status = ""
    if csr:
        status = subprocess.run(
            [csr, "status"], capture_output=True, text=True, timeout=5
        ).stdout.strip()
    lines.append(f"  ! macOS SIP: {status or '未知'} —— 注入系统/受保护程序需关 SIP")

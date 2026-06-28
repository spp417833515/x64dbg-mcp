"""用户层·入口 · 启动 agent。

两种传输:
- stdio:本机直连(Claude Code spawn 本进程),无需令牌 —— 本机安装最简。
- http :Streamable HTTP + Bearer 令牌 —— 局域网远程目标机用(每台跑一个,控制端按 IP 连)。
"""
from __future__ import annotations

import argparse
import os
import sys

from .platform_check import run_self_check

_LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def _run_stdio() -> None:
    from .server.mcp_server import build_mcp

    # 自检走 stderr —— stdout 是 JSON-RPC 通道,绝不能污染
    print(run_self_check().text(), file=sys.stderr)
    build_mcp().run(transport="stdio")


def _run_http(args: argparse.Namespace) -> None:
    import uvicorn

    from .server.mcp_server import build_app

    if args.host not in _LOOPBACK and not args.allow_remote:
        sys.exit("拒绝:绑非回环地址(局域网暴露)需显式 --allow-remote")

    token = args.token or os.environ.get("RBA_TOKEN", "")
    if len(token) < 16:
        sys.exit("缺令牌:用 --token 或环境变量 RBA_TOKEN 设置 >=16 字符的强令牌")

    report = run_self_check()
    print(report.text())
    if not report.ok:
        sys.exit("启动自检未通过(见上),修复后重试。不降级运行。")

    app = build_app(token=token)
    uvicorn.run(app, host=args.host, port=args.port)


def main() -> None:
    ap = argparse.ArgumentParser("remote-behavior-agent")
    ap.add_argument("--transport", choices=["stdio", "http"], default="http")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--token", default="", help="Bearer 令牌(也可用环境变量 RBA_TOKEN)")
    ap.add_argument("--allow-remote", action="store_true", help="允许绑非回环地址(局域网暴露)")
    args = ap.parse_args()

    if args.transport == "stdio":
        _run_stdio()
    else:
        _run_http(args)


if __name__ == "__main__":
    main()

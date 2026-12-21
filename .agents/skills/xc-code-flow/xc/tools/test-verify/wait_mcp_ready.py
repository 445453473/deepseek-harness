# -*- coding: utf-8 -*-
"""
6-test-verify client lane 前置:等待 CocosMCP 工具就绪(wait_mcp_ready.py)

cocoscli open 之后 CocosMCP 扩展加载需要时间(几十秒),立即跑 compile 会
因 run_script_diagnostics 工具未注册而失败。本脚本轮询 MCP /health 直到
可访问,再额外等待让扩展工具注册完成。

整体流程:
  main()
    ├─ 读 MCP 端口(client/settings/mcp-server.json,默认 3001)
    ├─ 轮询 http://127.0.0.1:<port>/health(最多 90s,每 3s 一次)
    ├─ health 可访问 → 额外等待 15s 让 CocosMCP 工具注册
    └─ 返回 0(就绪)/ 1(超时)

用法:
  py -3 xc/tools/test-verify/wait_mcp_ready.py --dir <client_code_root>
  py -3 xc/tools/test-verify/wait_mcp_ready.py --dir ... --timeout 120 --extra-wait 20
"""
import argparse
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def read_mcp_port(project_path):
    """从 client/settings/mcp-server.json 读 MCP 端口,默认 3001。"""
    mcp_json = os.path.join(project_path, "settings", "mcp-server.json")
    if not os.path.isfile(mcp_json):
        return 3001
    try:
        with open(mcp_json, encoding="utf-8") as f:
            cfg = json.load(f)
        return cfg.get("port", 3001)
    except Exception:
        return 3001


def http_ok(url, timeout=5):
    """探活 HTTP 端点。"""
    try:
        req = urllib.request.Request(url, method="GET")
        urllib.request.urlopen(req, timeout=timeout)
        return True
    except Exception:
        return False


def main():
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(
        description="等待 CocosMCP 工具就绪(轮询 /health + 额外等待)"
    )
    parser.add_argument("--dir", required=True,
                        help="Cocos 工程根目录(读 settings/mcp-server.json)")
    parser.add_argument("--timeout", type=int, default=90,
                        help="轮询 /health 超时秒数(默认 90)")
    parser.add_argument("--extra-wait", type=int, default=15,
                        help="health 可访问后额外等待秒数让工具注册(默认 15)")
    args = parser.parse_args()

    if not os.path.isdir(args.dir):
        print("[失败] 工程目录不存在: %s" % args.dir, file=sys.stderr)
        return 1

    port = read_mcp_port(args.dir)
    url = "http://127.0.0.1:%d/health" % port

    print("[wait] 轮询 MCP health %s(最多 %ds,每 3s 一次)" % (url, args.timeout))
    start = time.time()
    while time.time() - start < args.timeout:
        if http_ok(url):
            elapsed = time.time() - start
            print("[ok] MCP health 可访问(%.0fs)" % elapsed)
            # health 过了之后额外等待扩展工具注册(run_script_diagnostics 等)
            print("[wait] 额外等待 %ds 让 CocosMCP 工具注册" % args.extra_wait)
            time.sleep(args.extra_wait)
            print("[完成] CocosMCP 工具应已就绪,可跑 compile")
            return 0
        time.sleep(3)

    print("[超时] MCP health 在 %ds 内不可访问" % args.timeout, file=sys.stderr)
    print("[提示] 确认 CocosCreator 已打开(cocoscli open <dir>)", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

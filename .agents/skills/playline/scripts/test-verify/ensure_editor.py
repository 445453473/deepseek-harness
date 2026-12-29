# -*- coding: utf-8 -*-
"""复用已打开的 CocosCreator：只探活，不杀进程、不重启。

优先顺序：
  1. 读 ~/.cocoscli/projects.json 里该工程注册的 MCP 端口
  2. 轮询 /health；ready=true 直接成功（attach 模式）
  3. 未就绪且允许 open：仅拉起一次 `cocoscli open <dir>`，再轮询
  4. 仍不就绪：退出 1，提示用户手动保持/打开编辑器（绝不 close）
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


def _load_projects() -> list:
    path = Path.home() / ".cocoscli" / "projects.json"
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data.get("projects") or []


def _norm(path: str) -> str:
    try:
        return str(Path(path).resolve()).lower()
    except OSError:
        return str(path).lower()


def resolve_port(project_dir: str) -> int:
    target = _norm(project_dir)
    for item in _load_projects():
        if _norm(str(item.get("dir") or "")) == target:
            return int(item.get("port") or 0)
    return 0


def probe(port: int, timeout: float = 2.0) -> tuple[bool, str]:
    url = "http://127.0.0.1:%d/health" % port
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)
    ready = bool(data.get("ready")) and bool(
        (data.get("detail") or {}).get("sceneReady", True))
    return ready, json.dumps(data, ensure_ascii=False)


def wait_ready(port: int, seconds: int) -> tuple[bool, str]:
    deadline = time.time() + seconds
    last = ""
    while time.time() < deadline:
        ok, detail = probe(port)
        if ok:
            return True, detail
        last = detail
        time.sleep(3)
    return False, last


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="复用已打开的 CocosCreator（只探活，不重启）")
    ap.add_argument("--dir", required=True, help="Cocos 工程根（用 cocoscli list 里的真实路径）")
    ap.add_argument("--port", type=int, default=0, help="MCP 端口（缺省读 projects.json）")
    ap.add_argument("--wait", type=int, default=120, help="探活最长等待秒数")
    ap.add_argument("--no-open", action="store_true", help="未就绪时不主动 open，仅提示")
    args = ap.parse_args(argv)

    port = args.port or resolve_port(args.dir)
    if not port:
        print("[ERR] 该工程未在 ~/.cocoscli/projects.json 注册，请先 cocoscli init", file=sys.stderr)
        return 2

    ok, detail = probe(port)
    if ok:
        print("[attach] 已连上编辑器 MCP :%d（复用，未重启）" % port)
        return 0

    print("[wait] 编辑器 MCP :%d 未就绪，等待 %ds（不杀进程）..." % (port, args.wait))
    ok, detail = wait_ready(port, args.wait)
    if ok:
        print("[attach] 编辑器已就绪 :%d（复用，未重启）" % port)
        return 0

    if args.no_open:
        print("[停] 编辑器仍未就绪：请手动打开工程并保持编辑器运行。last=%s" % detail,
              file=sys.stderr)
        return 1

    print("[open] 仅拉起一次：cocoscli open %s" % args.dir)
    exe = "cocoscli.cmd" if os.name == "nt" else "cocoscli"
    subprocess.run([exe, "open", args.dir], check=False)
    ok, detail = wait_ready(port, args.wait)
    if ok:
        print("[attach] 编辑器已就绪 :%d" % port)
        return 0
    print("[停] 编辑器仍未就绪，请手动处理（不自动重启）。last=%s" % detail, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

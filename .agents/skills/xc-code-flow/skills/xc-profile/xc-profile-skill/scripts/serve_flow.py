# -*- coding: utf-8 -*-
"""xc-flow 本机网页。只监听 127.0.0.1，后台调用 xc-flow-driver。"""

from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from flow_console import Console, ConsoleError

PAGE = Path(common.TEMPLATES_DIR) / "flow-console.html"
JOBS = Path(common.REPO_ROOT) / workspace_root() / "xtemp" / "flow-console" / "jobs"
DRIVER = Path(common.REPO_ROOT) / ".opencode" / "xc-flow-driver"


def make_console() -> Console:
    role = os.environ.get("XC_FLOW_ROLE", "").strip()
    return Console(Path(common.REPO_ROOT), JOBS, DRIVER, role=role)


def make_handler(console: Console):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _send(self, code: int, body, content_type: str) -> None:
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _json(self, code: int, payload) -> None:
            self._send(code, json.dumps(payload, ensure_ascii=False), "application/json; charset=utf-8")

        def _error(self, code: int, message: str) -> None:
            self._json(code, {"error": message})

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or "0")
            if length < 0 or length > 4096:
                raise ConsoleError("请求体过大")
            raw = self.rfile.read(length) if length else b"{}"
            try:
                data = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError as exc:
                raise ConsoleError("请求不是 JSON") from exc
            if not isinstance(data, dict):
                raise ConsoleError("请求不是对象")
            return data

        def _log(self, message: str) -> None:
            print(message, flush=True)

        def do_GET(self):
            try:
                self._get()
            except ConsoleError as exc:
                self._error(400, str(exc))
            except Exception as exc:
                self._log("GET %s 失败: %s" % (self.path, exc))
                self._error(500, str(exc) or "请求失败")

        def do_POST(self):
            self._log("POST %s" % self.path)
            try:
                self._post()
            except ConsoleError as exc:
                self._log("POST %s 失败: %s" % (self.path, exc))
                self._error(400, str(exc))
            except Exception as exc:
                self._log("POST %s 失败: %s" % (self.path, exc))
                self._error(500, str(exc) or "请求失败")

        def _get(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            if path == "/":
                if not PAGE.is_file():
                    self._error(500, "页面模板缺失")
                    return
                self._send(200, PAGE.read_text(encoding="utf-8"), "text/html; charset=utf-8")
                return
            if path == "/api/meta":
                self._json(200, console.meta())
                return
            if path == "/api/jobs":
                self._json(200, {"jobs": console.list_jobs()})
                return
            job_id, rest = _split_job(path)
            if job_id and rest == "":
                self._json(200, console.status(job_id))
                return
            if job_id and rest == "/conversation":
                query = parse_qs(parsed.query)
                file_name = (query.get("file") or [""])[0]
                agent_name = (query.get("agent") or [""])[0]
                self._json(200, console.conversation(job_id, file_name, agent_name))
                return
            self._error(404, "没有这个地址")

        def _post(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/start":
                body = self._read_json()
                job_id = console.start(
                    body.get("from", 0),
                    body.get("to", 6),
                    str(body.get("lane") or "three"),
                    str(body.get("model") or ""),
                    str(body.get("module") or ""),
                )
                self._json(200, {"id": job_id})
                return
            job_id, rest = _split_job(parsed.path)
            if job_id and rest == "/resume":
                console.resume(job_id)
                self._json(200, {"id": job_id, "ok": True})
                return
            if job_id and rest == "/stop":
                console.stop(job_id)
                self._json(200, {"id": job_id, "ok": True})
                return
            self._error(404, "没有这个地址")

    return Handler


def _split_job(path: str) -> tuple[str, str]:
    prefix = "/api/jobs/"
    if not path.startswith(prefix):
        return "", ""
    rest = path[len(prefix) :]
    if "/" not in rest:
        return rest, ""
    job_id, tail = rest.split("/", 1)
    return job_id, "/" + tail


def serve(port: int, open_browser: bool) -> None:
    console = make_console()
    try:
        console.meta()
    except ConsoleError as exc:
        print("[错误] %s" % exc, file=sys.stderr)
        return 1
    if not console.meta().get("driver"):
        print("[错误] 找不到 xc-flow-driver", file=sys.stderr)
        return 1
    host = os.environ.get("XC_FLOW_HOST", "127.0.0.1").strip() or "127.0.0.1"
    server = ThreadingHTTPServer((host, port), make_handler(console))
    shown = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = "http://%s:%s/" % (shown, server.server_address[1])
    print("[完成] xc-flow 控制台 %s" % url, flush=True)
    if console.role == "web":
        print("[说明] 容器里只有网页。OpenCode 由本机 host_runner.py 启动，任务目录 %s" % JOBS, flush=True)
    else:
        print("[说明] 一键启动调用 xc-flow-driver，进度和对话来自任务目录 %s" % JOBS, flush=True)
    if open_browser:
        import webbrowser

        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[完成] 已停止")
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="xc-flow 本机控制台")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args(argv)
    if args.port < 1 or args.port > 65535:
        print("[错误] 端口不合法", file=sys.stderr)
        return 1
    return int(serve(args.port, not args.no_open) or 0)


if __name__ == "__main__":
    sys.exit(main())

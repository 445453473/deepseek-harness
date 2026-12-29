#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-ci-run-docker-build
# @layer: tool
# @stage: land-source
# @profile: -
# @purpose: Docker 编译入口：调 compile_server.py，并把轮次/退出码落到 compile_rounds.jsonl
# @owners: 6-code-analyze-compile-skill
"""Docker 编译轮次记录器；与 tool-ci-run-build.py 的 exe 路径并列。"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
import sys as _xc_sys
_COMMON_BOOT = ROOT / "scripts" / "common"
if str(_COMMON_BOOT) not in _xc_sys.path:
    _xc_sys.path.insert(0, str(_COMMON_BOOT))
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402
COMPILE_SERVER = ROOT / "scripts" / "test-verify" / "compile_server.py"
ERROR_RE = re.compile(r"(?m)^(.+?:\d+:\d+):\s*(?:error|fatal error):\s*(.+)$")

_COMMON = ROOT / "scripts" / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import profile_data, project_profile  # noqa: E402


def clean_stale_build(code_root: Path) -> list[str]:
    """宿主 build/ 会随 context 进镜像，CMakeCache 与容器内源码路径冲突；编译前清掉。"""
    removed: list[str] = []
    cache = code_root / "build" / "CMakeCache.txt"
    if not cache.is_file():
        return removed
    for target in (cache, code_root / "build" / "CMakeFiles"):
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.is_file():
            target.unlink(missing_ok=True)
        removed.append(target.as_posix())
    return removed



def read_max_rounds() -> int:
    cfg = Path(__file__).resolve().parents[1] / "references" / "yaml" / "compile.yaml"
    if not cfg.is_file():
        return 20
    m = re.search(r"max_rounds:\s*(\d+)", cfg.read_text(encoding="utf-8", errors="replace"))
    return int(m.group(1)) if m else 20


def first_error(log: str) -> tuple[str, str]:
    m = ERROR_RE.search(log)
    return ((m.group(1).strip(), m.group(2).strip()) if m else ("", ""))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--game-id", default="")
    ap.add_argument("--up", action="store_true", help="编译后启动 Docker 服务")
    ap.add_argument("--reason", default="")
    ap.add_argument("--change", default="")
    ap.add_argument("--gate-check", action="store_true")
    ap.add_argument("--new-wave", action="store_true")
    ap.add_argument(
        "--context-stage",
        default="land-source",
        choices=("land-source", "replay-table", "accept-build"),
        help="构建上下文与 runtime 落点；so-prep 传 replay-table",
    )
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir).resolve()
    stage = str(args.context_stage).strip() or "land-source"
    runtime = module_dir / stage / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    if args.new_wave:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for name in ("compile_rounds.jsonl", "generation_waves.jsonl"):
            old = runtime / name
            if old.is_file():
                old.rename(runtime / ("%s.bak-%s" % (name, stamp)))
        (runtime / "current_wave.json").write_text(json.dumps({"id": stamp}) + "\n", encoding="utf-8")
    wave_id = "default"
    wave_file = runtime / "current_wave.json"
    if wave_file.is_file():
        try:
            wave_id = json.loads(wave_file.read_text(encoding="utf-8")).get("id") or "default"
        except json.JSONDecodeError:
            pass

    max_rounds = read_max_rounds()
    if not args.gate_check and args.round > max_rounds:
        print("[HUMAN-INTERVENTION] round=%d > max_rounds=%d" % (args.round, max_rounds))
        return 2
    if not COMPILE_SERVER.is_file():
        raise SystemExit("[ERR] 缺 compile_server.py: %s" % COMPILE_SERVER)

    data = profile_data(ROOT, project_profile(ROOT))
    code_root_raw = str(data.get("code_root") or "").strip()
    if code_root_raw:
        cleaned = clean_stale_build(resolve_workspace_path(code_root_raw))
        if cleaned:
            print("[clean] stale build cache: %s" % ", ".join(cleaned))

    cmd = [sys.executable, str(COMPILE_SERVER), "--module-dir", str(module_dir)]
    if args.game_id:
        cmd.extend(["--game-id", args.game_id])
    if code_root_raw:
        # 与 so-prep / accept-build 同一源码根（xcodeDev），不再隐式编基线
        cmd.extend(["--server-code-root", str(resolve_workspace_path(code_root_raw))])
        cmd.extend(["--context-stage", stage, "--export-so"])
    if args.up:
        cmd.append("--up")
    proc = subprocess.run(cmd, cwd=str(workspace_root()), capture_output=True, text=True, errors="replace")
    log = (proc.stdout or "") + "\n" + (proc.stderr or "")
    first, code = first_error(log)
    rounds = runtime / "build_rounds"
    rounds.mkdir(parents=True, exist_ok=True)
    log_path = rounds / ("round-%d-docker.log" % args.round)
    log_path.write_text(log, encoding="utf-8")
    rec = {
        "ts": time.time(),
        "wave": wave_id,
        "round": args.round,
        "mode": "docker",
        "exit": proc.returncode,
        "first_error": first,
        "error_code": code,
        "log": log_path.as_posix(),
        "reason": args.reason,
        "change": args.change,
        "up": bool(args.up),
    }
    if not args.gate_check:
        for name in ("compile_rounds.jsonl", "generation_waves.jsonl"):
            with (runtime / name).open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if proc.returncode != 0:
            import importlib.util
            build_path = Path(__file__).with_name("tool-ci-run-build.py")
            spec = importlib.util.spec_from_file_location("tool_ci_run_build", build_path)
            build_mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(build_mod)
            build_mod.record_compile_rework(module_dir, args.round, proc.returncode, first or args.reason)
    print("round=%d mode=docker exit=%d error=%s" % (args.round, proc.returncode, first or "-"))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())

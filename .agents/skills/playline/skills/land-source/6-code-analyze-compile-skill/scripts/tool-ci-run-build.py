#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-ci-run-build
# @layer: tool
# @stage: land-source
# @profile: -
# @purpose: 跑一轮 MSBuild 并把轮次 / 退出码 / 首个 error 签名落到 compile_rounds.jsonl
# @owners: 6-code-analyze-compile-skill
"""编译轮次记录器：只跑编译并记账，不改代码。

配置名不写死：由 profile.layout.game_dir 推导 `Debug_<game_dir>_server`
（game_dir 为 src/ 下玩法目录名）。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

_COMMON = next(
    (p / "scripts" / "common" for p in Path(__file__).resolve().parents
     if (p / "scripts" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import layout_path  # noqa: E402

ERROR_RE = re.compile(r"^(.+?\(\d+,\d+\)): error ([A-Z]+\d+):", re.M)


def read_ownership(module_dir: Path) -> dict:
    for rel in ("land-source/runtime/code_ownership.yaml", "contract/runtime/code_ownership.yaml"):
        path = module_dir / rel
        if not path.is_file():
            continue
        try:
            import yaml  # 局部导入：无 yaml 时不影响只跑编译
            return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
        except (OSError, ValueError):
            continue
    return {}


def owner_of(error_path: str, own: dict) -> str:
    """把首个 error 文件按 src_dir 归一，返回 writable / readonly / unknown。"""
    if not error_path or not own:
        return "unknown"
    src = Path(str(own.get("src_dir") or "")).resolve()
    raw = Path(error_path)
    try:
        rel = str(raw.resolve().relative_to(src)).replace("\\", "/")
    except (OSError, ValueError):
        rel = str(error_path).replace("\\", "/")
    for kind in ("writable", "readonly"):
        for prefix in own.get(kind) or []:
            prefix = str(prefix).strip().rstrip("/")
            if prefix and (rel == prefix or rel.startswith(prefix + "/")):
                return kind
    return "unknown"


def write_upstream_blocked(runtime: Path, rec: dict, own: dict, error_path: str) -> None:
    lines = [
        "# 编译升级（上游共享层阻断）",
        "",
        "- 阶段：land-source / 6-code-analyze-compile",
        "- 轮次：%s / %s" % (rec.get("round"), effective_max_rounds(own)),
        "- exit：%s" % rec.get("exit"),
        "- 首个 error：`%s`（%s）" % (error_path, rec.get("error_code") or "-"),
        "- owner：%s（%s）" % (owner_of(error_path, own), "code_ownership.yaml"),
        "- 日志：`%s`" % rec.get("log"),
        "",
        "## 处置",
        "- 错误落在只读路径（系列/框架），按 `upstream_blocked` 停止；不进入修复轮次，不改共享层、不补桩、不改闸门。",
        "- 由对应 owner 修复基线后，重跑 `land-source --local-compile`。",
    ]
    (runtime / "compile_escalation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_max_rounds() -> int:
    cfg = Path(__file__).resolve().parents[1] / "references" / "yaml" / "compile.yaml"
    if not cfg.is_file():
        return 20
    m = re.search(r"max_rounds:\s*(\d+)", cfg.read_text(encoding="utf-8", errors="replace"))
    return int(m.group(1)) if m else 20


def effective_max_rounds(own: dict | None = None) -> int:
    """编译上限以 compile.yaml 为准。已写出的 code_ownership 若仍是旧的 10，不把本轮卡死在旧值。"""
    yaml_rounds = read_max_rounds()
    try:
        own_rounds = int(((own or {}).get("limits") or {}).get("compile_rounds") or 0)
    except (TypeError, ValueError):
        own_rounds = 0
    return max(own_rounds, yaml_rounds)
def _toolchain_cache() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "playline" / "toolchain.json"


def _cache_read(key: str) -> str:
    path = _toolchain_cache()
    if not path.is_file():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    value = str((data or {}).get(key) or "").strip()
    return value if value and Path(value).is_file() else ""


def _cache_write(key: str, value: str) -> None:
    path = _toolchain_cache()
    data = {}
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError):
            data = {}
    data[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _vswhere_paths() -> list[Path]:
    roots = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")]
    out = []
    for root in roots:
        if root:
            p = Path(root) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
            if p.is_file():
                out.append(p)
    return out


def _discover_msbuild() -> str:
    env = os.environ.get("MSBUILD")
    if env and Path(env).is_file():
        return env
    for vswhere in _vswhere_paths():
        try:
            proc = subprocess.run(
                [str(vswhere), "-latest", "-products", "*",
                 "-requires", "Microsoft.Component.MSBuild",
                 "-find", r"MSBuild\**\Bin\MSBuild.exe"],
                capture_output=True, text=True, errors="replace", timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        for line in (proc.stdout or "").splitlines():
            candidate = line.strip()
            if candidate and Path(candidate).is_file():
                return candidate
    found = shutil.which("MSBuild.exe") or shutil.which("MSBuild")
    return found or ""


def find_msbuild(explicit: str, refresh: bool = False) -> str:
    if explicit:
        return explicit
    if not refresh:
        cached = _cache_read("msbuild")
        if cached:
            return cached
    found = _discover_msbuild()
    if found:
        _cache_write("msbuild", found)
        return found
    raise SystemExit("[ERR] 未找到 MSBuild：请安装 VS/Build Tools，或用 --msbuild / MSBUILD 指定")


def maybe_regen_project(code_root: Path, mode: str = "auto") -> bool:
    """编译前按磁盘实际文件重生成 VS 工程（避免 vcxproj 与新增/删除源文件不同源）。"""
    regen = code_root / "tool" / "simulator" / "manage_simulator_project.py"
    if mode != "auto" or not regen.is_file():
        return False
    subprocess.run(
        [sys.executable, str(regen)],
        cwd=str(code_root),
        capture_output=True,
        text=True,
        errors="replace",
    )
    return True


def _stage_run_id(module_dir: Path) -> str:
    for name in ("land-source.server.start.json", "land-source.start.json"):
        path = module_dir / "runtime" / "stage_runs" / name
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        run_id = str(data.get("run_id") or "").strip()
        if run_id:
            return run_id
    return ""


def record_compile_rework(module_dir: Path, round_no: int, exit_code: int, detail: str) -> None:
    """编译非 0 时写入已有 rework_events.jsonl。缺 run_id 只打印，不改变编译退出码。"""
    if exit_code == 0:
        return
    run_id = _stage_run_id(module_dir)
    script = (_COMMON / "tool-common-rework-event.py") if _COMMON else None
    if not run_id or script is None or not script.is_file():
        print("[rework] 编译失败未写入 rework_events（缺 run_id 或记账脚本）", flush=True)
        return
    proc = subprocess.run(
        [sys.executable, str(script),
         "--module", module_dir.name, "--stage", "4", "--kind", "gate",
         "--name", "compile", "--owner", "compile", "--run-id", run_id,
         "--status", "fail", "--phase", "trigger",
         "--detail", "round=%s exit=%s %s" % (round_no, exit_code, detail or ""),
         "--report", "land-source/runtime/compile_rounds.jsonl"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0:
        print("[rework] %s" % ((proc.stderr or proc.stdout or "").strip()[-300:]), flush=True)


def first_error(log: str) -> tuple[str, str]:
    m = ERROR_RE.search(log)
    if not m:
        return "", ""
    return m.group(1).strip(), m.group(2)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--msbuild", default="")
    ap.add_argument("--refresh-msbuild-cache", action="store_true")
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--reason", default="", help="本轮失败理由；成功轮可留空")
    ap.add_argument("--change", default="", help="本轮改动点")
    ap.add_argument("--regen-project", choices=("auto", "off"), default="auto")
    ap.add_argument("--gate-check", action="store_true", help="闸门复检：不计入 max_rounds，不写轮次记录")
    ap.add_argument("--new-wave", action="store_true", help="归档旧轮次记录，从新一波开始计数")
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir).resolve()
    runtime = module_dir / "land-source" / "runtime"
    if args.new_wave:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for name in ("compile_rounds.jsonl", "generation_waves.jsonl"):
            old = runtime / name
            if old.is_file():
                old.rename(runtime / ("%s.bak-%s" % (name, stamp)))
        rounds_dir = runtime / "build_rounds"
        if rounds_dir.is_dir():
            rounds_dir.rename(runtime / ("build_rounds.bak-%s" % stamp))
        waves_md = module_dir / "land-source" / "reports" / "generation_waves.md"
        if waves_md.is_file():
            waves_md.rename(waves_md.with_name("generation_waves.bak-%s.md" % stamp))
        (runtime / "current_wave.json").write_text(json.dumps({"id": stamp}) + "\n", encoding="utf-8")

    wave_id = "default"
    wave_file = runtime / "current_wave.json"
    if wave_file.is_file():
        try:
            wave_id = json.loads(wave_file.read_text(encoding="utf-8")).get("id") or "default"
        except json.JSONDecodeError:
            wave_id = "default"

    own = read_ownership(module_dir)
    max_rounds = effective_max_rounds(own)
    if not args.gate_check and args.round > max_rounds:
        print("[HUMAN-INTERVENTION] round=%d > max_rounds=%d" % (args.round, max_rounds))
        return 2

    code_root = Path(args.code_root).resolve()
    maybe_regen_project(code_root, args.regen_project)
    sln = code_root / "proj_win32" / "simulator" / "simulator.sln"
    if not sln.is_file():
        raise SystemExit("[ERR] 缺 sln: %s" % sln)
    msbuild = find_msbuild(args.msbuild, refresh=args.refresh_msbuild_cache)
    game_dir = layout_path(Path(args.code_root).resolve(), "game_dir",
                           series=args.series, game=args.game)
    config = "Debug_%s" % (game_dir.name if game_dir is not None else "%s_server" % args.game)
    cmd = [msbuild, str(sln), "/p:Configuration=%s" % config,
           "/p:Platform=x64", "/m", "/v:m", "/nologo"]
    proc = subprocess.run(cmd, cwd=str(code_root), capture_output=True, text=True, errors="replace")
    log = (proc.stdout or "") + "\n" + (proc.stderr or "")
    first, code = first_error(log)

    rounds = runtime / "build_rounds"
    rounds.mkdir(parents=True, exist_ok=True)
    log_path = rounds / ("round-%d.log" % args.round)
    log_path.write_text(log, encoding="utf-8")
    rec = {"ts": time.time(), "wave": wave_id, "round": args.round, "exit": proc.returncode,
           "first_error": first, "error_code": code, "log": log_path.as_posix(),
           "reason": args.reason, "change": args.change}
    blocked = False
    if proc.returncode != 0 and first:
        rec["owner"] = owner_of(first, own)
        if rec["owner"] == "readonly":
            blocked = True
            rec["status"] = "upstream_blocked"
            write_upstream_blocked(runtime, rec, own, first)
    if not args.gate_check:
        with (runtime / "compile_rounds.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        with (runtime / "generation_waves.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if proc.returncode != 0:
            record_compile_rework(module_dir, args.round, proc.returncode, first or args.reason)
    if blocked:
        print("[UPSTREAM-BLOCKED] owner=readonly file=%s rounds_used=%d（不进入修复轮次）"
              % (first, args.round))
        return 4
    print("round=%d exit=%d error=%s" % (args.round, proc.returncode, first or "-"))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())

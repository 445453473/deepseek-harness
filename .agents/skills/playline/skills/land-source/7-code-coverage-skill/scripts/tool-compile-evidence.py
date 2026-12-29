#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""编译证据：最新轮次成功且当前游戏产物晚于源码，或有 compile waiver。

exe 路径不写死：配置名由 profile.layout.game_dir 推导 `Debug_<game_dir>_server`，
再拼 `proj_win32/simulator/x64/<config>/simulator.exe`。

用法：
  py -3 skills/land-source/7-code-coverage-skill/scripts/tool-compile-evidence.py \
    --code-root <code_root> --series <logic_series> --game <logic_game> \
    --module-dir run/<module> --out <report> [--gate]

默认只报告；--gate 时不满足 exit 1。
waiver：只认 <module-dir>/land-source/runtime/waivers.yaml（scope=compile，支持 expires）；
每项必须写 id / reason（≥8 字，禁占位）/ scope(capability|proto|compile|all)。
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import yaml
from pathlib import Path

_COMMON = next(
    (x / 'scripts' / 'common' for x in Path(__file__).resolve().parents
     if (x / 'scripts' / 'common').is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import layout_path, profile_data, repo_root  # noqa: E402
from bootstrap import resolve_workspace_path  # noqa: E402
import waivers as waiver_lib  # noqa: E402


def series_dir(root: Path, series: str) -> Path:
    return layout_path(root, "series_dir", series=series) or (root / "src")


def latest_mtime(root: Path, patterns: list[str]) -> float:
    latest = 0.0
    for pat in patterns:
        for p in root.rglob(pat):
            if p.is_file():
                latest = max(latest, p.stat().st_mtime)
    return latest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args(argv)

    root = Path(args.code_root)
    src = series_dir(root, args.series)
    latest_src = latest_mtime(src, ["*.cpp", "*.h"]) if src.is_dir() else 0.0
    latest_so = 0.0
    game_dir = layout_path(root, "game_dir", series=args.series, game=args.game)
    win = root / "proj_win32" / "simulator" / "x64" / (
        "Debug_%s" % (game_dir.name if game_dir is not None else "%s_server" % args.game))
    runtime = Path(args.module_dir) / "land-source" / "runtime"
    legacy = [p for p in (runtime / "compile_waiver.yaml", runtime / "contract_waiver.yaml") if p.is_file()]
    entries, waiver_problems = waiver_lib.load(runtime / "waivers.yaml")
    change_path = Path(args.module_dir).parent / "change.yaml"
    local_compile = True
    try:
        data = yaml.safe_load(change_path.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict):
            data = {}
        if "local_compile" in data:
            local_compile = data.get("local_compile") is not False
    except (OSError, yaml.YAMLError):
        data = {}
        local_compile = True
    env_compile = str(os.environ.get("XC_LOCAL_COMPILE") or "").strip().lower()
    if env_compile in ("1", "true", "yes"):
        local_compile = True
    elif env_compile in ("0", "false", "no"):
        local_compile = False
    rounds = runtime / "compile_rounds.jsonl"
    compile_attempted = rounds.is_file() and rounds.stat().st_size > 0
    last_round = None
    if compile_attempted:
        try:
            records = [line for line in rounds.read_text(encoding="utf-8").splitlines() if line.strip()]
            last_round = json.loads(records[-1]) if records else None
        except (OSError, ValueError):
            last_round = None

    game_id = str((data.get("game_info") or {}).get("game_id") or "").strip()
    if game_id and all(c.isalnum() or c in "_-" for c in game_id):
        so_dirs = [root / "out" / "so"]
        local_root = str(profile_data().get("test_client_root") or "").strip()
        if local_root:
            local = Path(local_root)
            if not local.is_absolute():
                local = resolve_workspace_path(str(local))
            so_dirs.append(local / "so" / "compiled" / game_id)
        for so in so_dirs:
            if so.is_dir():
                latest_so = max(latest_so, latest_mtime(so, ["lib%s-*-Logic*.so" % game_id]))
    if win.is_dir() and isinstance(last_round, dict) and last_round.get("mode") != "docker":
        latest_so = max(latest_so, latest_mtime(win, ["simulator.exe"]))

    reasons: list[str] = []
    waiver_note = "no"
    skipped = False
    requested = local_compile or (runtime / "compile_requested").is_file() or env_compile in ("1", "true", "yes")
    if legacy:
        reasons.extend("旧 waiver 文件不再生效：%s" % p.name for p in legacy)
        waiver_note = "invalid"
    elif entries:
        active, invalid, _ = waiver_lib.select(entries, "compile")
        if active:
            waiver_note = "yes(%s)" % sorted(active)[0]
        else:
            reasons.extend(waiver_problems or invalid or ["waiver 不适用 compile scope"])
            waiver_note = "invalid"
    elif not requested and not compile_attempted:
        skipped = True
    else:
        if not isinstance(last_round, dict) or type(last_round.get("exit")) is not int or last_round["exit"] != 0:
            reasons.append("缺少成功的最新编译轮次")
        if latest_so == 0:
            reasons.append("缺当前游戏编译产物（game_id=%s）" % game_id)
        elif latest_so < latest_src:
            reasons.append("编译产物早于源码 (artifact=%.0f src=%.0f)" % (latest_so, latest_src))

    lines = ["# compile evidence", ""]
    lines.append("- latest source: %s" % latest_src)
    lines.append("- latest so: %s" % latest_so)
    lines.append("- waiver: %s" % waiver_note)
    if skipped:
        lines.append("- skip: local_compile disabled and no compile attempt")
    lines += ["- " + r for r in reasons] or (["- ok"] if not skipped else [])
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("[%s] compile evidence reasons=%d%s -> %s" % (
        "FAIL" if reasons else ("SKIP" if skipped else "OK"), len(reasons),
        " (local_compile disabled)" if skipped else "", out))
    return (1 if reasons else 0) if args.gate else 0


if __name__ == "__main__":
    raise SystemExit(main())

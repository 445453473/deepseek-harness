# -*- coding: utf-8 -*-
"""汇总本模块生成波次指标：编译、返工、随机回归。只读产物，不改代码。"""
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
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import argparse
import json
import sys
from pathlib import Path


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        return {}


def build(module_dir: Path, random_path: Path | None = None) -> dict:
    compile_rows = _read_jsonl(module_dir / "land-source" / "runtime" / "compile_rounds.jsonl")
    wave_id = "default"
    wave_file = module_dir / "land-source" / "runtime" / "current_wave.json"
    if wave_file.is_file():
        try:
            wave_id = json.loads(wave_file.read_text(encoding="utf-8", errors="replace")).get("id") or "default"
        except json.JSONDecodeError:
            wave_id = "default"
    if wave_id != "default":
        compile_rows = [r for r in compile_rows if r.get("wave") == wave_id]
    rework_rows = _read_jsonl(module_dir / "runtime" / "rework_events.jsonl")
    random_report = _read_json(random_path) if random_path else {}
    if not random_report:
        random_report = _read_json(module_dir / "land-source" / "runtime" / "random_loop.json")
    if not random_report:
        random_report = _read_json(module_dir / "land-source" / "runtime" / "random_regression.json")

    attempts = len(compile_rows)
    fails = sum(1 for r in compile_rows if int(r.get("exit", 0)) != 0)
    first_green = next((r.get("round") for r in compile_rows if int(r.get("exit", 0)) == 0), None)
    rounds = random_report.get("rounds") or []
    random_total = len(rounds)
    random_ok = sum(1 for r in rounds if r.get("ok"))
    return {
        "wave": wave_id,
        "compile_attempts": attempts,
        "compile_fails": fails,
        "compile_fail_rate": round(fails / attempts, 4) if attempts else 0,
        "first_green_round": first_green,
        "rework_events": len(rework_rows),
        "rework_by_stage": {s: sum(1 for r in rework_rows if str(r.get("stage")) == s)
                            for s in sorted({str(r.get("stage")) for r in rework_rows})},
        "random_total": random_total,
        "random_ok": random_ok,
        "random_pass_rate": round(random_ok / random_total, 4) if random_total else 0,
        "random_seed": random_report.get("seed"),
    }


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", required=True)
    ap.add_argument("--report", default="")
    ap.add_argument("--random-report", default="", help="run_random_loop 生成的 json")
    args = ap.parse_args(argv)

    root = Path(__file__).resolve().parents[2]
    module_dir = workspace_root() / "run" / args.module
    if not module_dir.is_dir():
        print("FAIL module 不存在: %s" % module_dir.as_posix())
        return 2
    random_path = Path(args.random_report) if args.random_report else None
    data = build(module_dir, random_path)
    out = Path(args.report) if args.report else module_dir / "runtime" / "wave_metrics.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 生成波次指标", "",
        "| 指标 | 数值 |", "| --- | --- |",
        "| 波次 | %s |" % data["wave"],
        "| 编译尝试 | %d |" % data["compile_attempts"],
        "| 编译失败 | %d |" % data["compile_fails"],
        "| 编译失败率 | %.1f%% |" % (data["compile_fail_rate"] * 100),
        "| 首次绿灯轮次 | %s |" % (data["first_green_round"] if data["first_green_round"] is not None else "-"),
        "| 返工事件 | %d |" % data["rework_events"],
        "| 随机回归 | %d/%d |" % (data["random_ok"], data["random_total"]),
        "| 随机回归通过率 | %.1f%% |" % (data["random_pass_rate"] * 100),
        "| 随机种子 | %s |" % (data["random_seed"] if data["random_seed"] is not None else "-"),
    ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (module_dir / "runtime" / "wave_metrics.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("OK wave-metrics -> %s" % out.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

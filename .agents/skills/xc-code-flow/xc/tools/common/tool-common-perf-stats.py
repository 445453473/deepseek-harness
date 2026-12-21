#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一性能统计：把本轮可得的耗时 / 返工 / 编译轮次 / Token 汇总到一个文件。

只做统计，不参与阶段闸门、不改业务产物。默认写 runtime/perf_stats.json，
records[] 按 label 幂等更新，供后续“同需求、同模型、同环境”对照。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
from datetime import datetime
from pathlib import Path

import yaml


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _read_jsonl(path: Path) -> list[dict]:
    rows = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return rows
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def _sha(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ""


def _sec(start, end):
    try:
        return round(float(end) - float(start), 3)
    except (TypeError, ValueError):
        return None


def _resolve_module_dir(raw: str, module: str) -> Path:
    if raw:
        p = Path(raw)
    elif module:
        p = Path("xtemp") / module
    else:
        raise SystemExit("FAIL 需要 --module 或 --module-dir")
    return p.resolve() if p.is_absolute() else (Path.cwd() / p).resolve()


def _collect_stage_times(module_dir: Path, stage_filter: str, step_filter: str = "") -> dict:
    timer = _read_json(module_dir / "runtime" / "pipeline_timer.json")
    stages = timer.get("stages") or {}
    steps = timer.get("steps") or {}
    selected = stages.get(str(stage_filter)) or {} if stage_filter else {}
    finished = bool(selected.get("start") and selected.get("end")) if stage_filter else bool(timer.get("finished"))
    out = {"stages": {}, "steps": {}, "finished": finished}
    for stage, row in stages.items():
        if stage_filter and str(stage) != str(stage_filter):
            continue
        sec = _sec((row or {}).get("start"), (row or {}).get("end"))
        if sec is not None:
            out["stages"][str(stage)] = sec
    for key, row in steps.items():
        if stage_filter and not str(key).startswith(str(stage_filter) + "/"):
            continue
        if step_filter and str(key).split("/", 1)[-1] != step_filter:
            continue
        sec = _sec((row or {}).get("start"), (row or {}).get("end"))
        if sec is not None:
            out["steps"][str(key)] = sec
    return out


def _collect_rework(module_dir: Path, stage_filter: str, step_filter: str = "") -> dict:
    rows = _read_jsonl(module_dir / "runtime" / "rework_events.jsonl")
    if stage_filter:
        rows = [r for r in rows if str(r.get("stage")) == str(stage_filter)]
    if step_filter:
        rows = [r for r in rows if str(r.get("step") or "") == step_filter]
    by_stage = {}
    for r in rows:
        key = str(r.get("stage"))
        by_stage[key] = by_stage.get(key, 0) + 1
    return {
        "status": "actual" if rows else "unavailable",
        "events": len(rows),
        "by_stage": by_stage,
        "reason": "" if rows else "无 rework_events.jsonl 记录",
    }


def _collect_compile(module_dir: Path) -> dict:
    rows = _read_jsonl(module_dir / "4-code" / "runtime" / "compile_rounds.jsonl")
    if not rows:
        return {"status": "n/a", "attempts": 0, "fails": 0, "first_green": None,
                "reason": "未进入 4-code 编译或未产生 compile_rounds.jsonl"}
    fails = sum(1 for r in rows if int(r.get("exit", 0)) != 0)
    first_green = next((r.get("round") for r in rows if int(r.get("exit", 0)) == 0), None)
    return {"status": "actual", "attempts": len(rows), "fails": fails,
            "first_green": first_green, "reason": ""}


def _collect_tokens(module_dir: Path, run_id: str, token_input, token_output, token_cache) -> dict:
    if token_input is not None or token_output is not None or token_cache is not None:
        return {"status": "actual", "input": token_input, "output": token_output,
                "cache_read": token_cache, "source": "cli"}
    if run_id:
        metrics = _read_json(module_dir / "runtime" / "agent_metrics.json")
        rows = [r for r in (metrics.get("records") or []) if r.get("run_id") == run_id]
        if rows:
            def add(key, legacy):
                vals = [(r.get("tokens") or {}).get(key) if isinstance(r.get("tokens"), dict) else r.get(legacy) for r in rows]
                return sum(vals) if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals) else None
            values = {"input": add("input", "inputTokens"), "output": add("output", "outputTokens"),
                      "cache_read": add("cache_read", "cacheReadTokens")}
            return {"status": "actual" if values["input"] is not None and values["output"] is not None else "unavailable",
                    **values, "source": "runtime/agent_metrics.json#%s" % run_id}
    return {"status": "unavailable", "input": None, "output": None, "cache_read": None,
            "reason": "task 子 Agent 无 usage；可用 --token-input/--token-output 或 --run-id 补"}


def _collect_inputs(module_dir: Path, change: dict, stage: str = "") -> dict:
    inputs = {"phase": str(change.get("phase") or ""), "artifact_hashes": {}}
    stage_dir = {"1": "1-spec", "2": "2-arch", "3": "3-design", "4": "4-code", "5": "5-test-rule", "6": "6-test-verify"}.get(stage, stage)
    start = _read_json(module_dir / "runtime" / "stage_runs" / (stage_dir + ".start.json")) if stage_dir else {}
    inputs["start_phase"] = str(start.get("phase") or "")
    inputs["start_artifact_hashes"] = start.get("inputs_snapshot") or {}
    paths = (["%s/runtime/run_manifest.yaml" % stage_dir] if stage_dir else []) + ["1-spec/runtime/run_manifest.yaml", "runtime/run_manifest.yaml"]
    for rel in paths:
        p = module_dir / rel
        if p.is_file():
            try:
                doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
                inputs["spec_hash"] = str((doc.get("inputs") or {}).get("spec_hash") or "")
                inputs["artifact_hashes"] = {k: v.get("sha256") if isinstance(v, dict) else v
                                             for k, v in (doc.get("artifacts") or {}).items()}
                break
            except (OSError, yaml.YAMLError):
                continue
    return inputs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--label", default="")
    ap.add_argument("--stage", default="")
    ap.add_argument("--step", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("--run-id", default="")
    ap.add_argument("--token-input", type=int, default=None)
    ap.add_argument("--token-output", type=int, default=None)
    ap.add_argument("--token-cache", type=int, default=None)
    ap.add_argument("--result", choices=["success", "failed", "aborted", "partial", "unknown"], default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    module_dir = _resolve_module_dir(args.module_dir, args.module)
    change_path = module_dir.parent / "change.yaml"
    try:
        change = yaml.safe_load(change_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        change = {}
    module = args.module or str(((change.get("game_info") or {}).get("game_id")) or module_dir.name)
    project = change.get("project_info") or {}
    game_info = change.get("game_info") or {}
    label = args.label or ((args.run_id + (":" + args.step if args.step else ""))
                           if args.run_id else ("run-" + datetime.now().strftime("%Y%m%d-%H%M%S")))

    model = args.model
    model_source = "cli" if model else ""
    if not model:
        try:
            cfg = yaml.safe_load(Path("opencode.json").read_text(encoding="utf-8")) or {}
            model = str(cfg.get("model") or "")
            model_source = "opencode.json(default)"
        except (OSError, yaml.YAMLError):
            model = ""

    stage_filter = args.stage
    stage_times = _collect_stage_times(module_dir, stage_filter, args.step)
    rework = _collect_rework(module_dir, stage_filter, args.step)
    compile_info = _collect_compile(module_dir)
    tokens = _collect_tokens(module_dir, args.run_id, args.token_input, args.token_output, args.token_cache)
    inputs = _collect_inputs(module_dir, change, stage_filter)

    timer_finished = bool(stage_times.get("finished"))
    stage_times.pop("finished", None)
    result = args.result or ("partial" if not timer_finished else "unknown")
    record = {
        "label": label,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "module": module,
        "profile": str(change.get("project_profile") or ""),
        "game": str(game_info.get("logic_game") or ""),
        "stage": stage_filter or "all",
        "step": args.step,
        "result": result,
        "note": args.note,
        "timer_finished": timer_finished,
        "model": {"status": "actual" if model_source == "cli" else ("config" if model else "unavailable"),
                  "value": model, "source": model_source},
        "env": {
            "os": os.name,
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "code_root": str(project.get("server_code_root") or ""),
        },
        "time": {"status": "actual" if stage_times["stages"] or stage_times["steps"] else "unavailable",
                 **stage_times},
        "rework": rework,
        "compile": compile_info,
        "tokens": tokens,
        "inputs": inputs,
        "baseline_status": "partial" if (tokens["status"] != "actual" or rework["status"] != "actual" or result != "success"
                                           or not timer_finished or not inputs.get("spec_hash") or not inputs.get("artifact_hashes")
                                           or not inputs.get("start_phase") or not inputs.get("start_artifact_hashes")) else "complete",
    }

    out = Path(args.out) if args.out else (module_dir / "runtime" / "perf_stats.json")
    if not out.is_absolute():
        out = Path.cwd() / out
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = _read_json(out) or {"version": 1, "module": module, "records": []}
    records = [r for r in (doc.get("records") or []) if r.get("label") != label]
    records.append(record)
    doc = {"version": 1, "module": module,
           "updated_at": datetime.now().isoformat(timespec="seconds"),
           "records": records}
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(out)
    print("[OK] perf_stats label=%s -> %s (baseline_status=%s)" % (label, out, record["baseline_status"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

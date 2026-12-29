#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Phase 5 历史数据分析 — P50/P95/Avg 统计 + 分组比较

读取 run/profiler-usage-result/runs.jsonl，按 flow_type 分组统计：
- P50/P95/Avg for duration_ms, tokens, reasoning_ms, tool_count, llm_steps
- 每组 run 数、最近运行时间
- 跨组比较（哪个 Flow 最慢 / token 最重）

用法:
  py -3 phase5\\analyze.py                   # 打印统计表
  py -3 phase5\\analyze.py --html            # 生成 history.html
  py -3 phase5\\analyze.py --flow test.verify # 只看某个 flow_type
"""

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

import json
import os
import sys
import statistics
from pathlib import Path
from datetime import datetime, timezone, timedelta

# 北京时间 UTC+8
_BJT = timezone(timedelta(hours=8))

REPO = Path(__file__).resolve().parents[2]  # profiler-usage/ -> tools/ -> xc/ -> 技能包
RUNS_FILE = workspace_root() / "run" / "profiler-usage-result" / "runs.jsonl"
TOOLS_DIR = Path(__file__).resolve().parent


def load_runs():
    """加载 runs.jsonl"""
    if not RUNS_FILE.exists():
        return []
    runs = []
    with open(RUNS_FILE, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                runs.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return runs


def percentile(data, p):
    """计算百分位数（p=50 → P50, p=95 → P95）"""
    if not data:
        return 0
    s = sorted(data)
    k = (len(s) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(s) - 1)
    if f == c:
        return s[f]
    return s[f] + (s[c] - s[f]) * (k - f)


def fmt_ms(ms):
    if not ms:
        return "-"
    if ms < 60000:
        return f"{ms/1000:.1f}s"
    return f"{ms/60000:.1f}m"


def fmt_tokens(t):
    if not t:
        return "0"
    if t >= 1000000:
        return f"{t/1000000:.1f}M"
    if t >= 1000:
        return f"{t/1000:.1f}K"
    return str(t)


def compute_stats(runs):
    """计算一组 runs 的统计"""
    if not runs:
        return None
    durations = [r.get("duration_ms", 0) for r in runs]
    tokens_list = [sum(r.get("tokens", {}).values()) for r in runs]
    reasoning = [r.get("reasoning_ms", 0) for r in runs]
    tools = [r.get("tool_count", 0) for r in runs]
    steps = [r.get("llm_steps", 0) for r in runs]

    return {
        "count": len(runs),
        "duration_p50": percentile(durations, 50),
        "duration_p95": percentile(durations, 95),
        "duration_avg": statistics.mean(durations) if durations else 0,
        "tokens_p50": percentile(tokens_list, 50),
        "tokens_avg": statistics.mean(tokens_list) if tokens_list else 0,
        "reasoning_p50": percentile(reasoning, 50),
        "reasoning_avg": statistics.mean(reasoning) if reasoning else 0,
        "tool_avg": statistics.mean(tools) if tools else 0,
        "step_avg": statistics.mean(steps) if steps else 0,
        "last_ts": max(r.get("ts", 0) for r in runs),
    }


def print_table(all_stats, total_runs):
    """打印统计表"""
    print(f"\n{'='*100}")
    print(f"XFlow Agent Profiler — Historical Analytics")
    print(f"Total runs: {total_runs}  |  Generated: {datetime.now(tz=_BJT).strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*100}\n")

    if not all_stats:
        print("No runs found. Run some slash commands first.")
        return

    # 按运行次数排序
    sorted_stats = sorted(all_stats.items(), key=lambda x: x[1]["count"], reverse=True)

    # 表头
    print(f"{'flow_type':20s} {'runs':>5s} {'P50':>7s} {'P95':>7s} {'Avg':>7s} {'P50':>8s} {'Avg':>8s} {'Avg':>6s} {'Avg':>6s} {'last':>12s}")
    print(f"{'':20s} {'':5s} {'dur':>7s} {'dur':>7s} {'dur':>7s} {'tokens':>8s} {'tokens':>8s} {'tools':>6s} {'steps':>6s} {'run':>12s}")
    print("-" * 100)

    for flow_type, s in sorted_stats:
        ft = flow_type or "unknown"
        last_dt = datetime.fromtimestamp(s["last_ts"] / 1000, tz=_BJT)
        last_str = last_dt.strftime("%m-%d %H:%M")
        print(f"{ft:20s} {s['count']:5d} {fmt_ms(s['duration_p50']):>7s} {fmt_ms(s['duration_p95']):>7s} {fmt_ms(s['duration_avg']):>7s} {fmt_tokens(s['tokens_p50']):>8s} {fmt_tokens(s['tokens_avg']):>8s} {s['tool_avg']:6.1f} {s['step_avg']:6.1f} {last_str:>12s}")

    print()

    # 详细分项
    for flow_type, s in sorted_stats[:3]:  # top 3
        runs = all_stats.get(flow_type, {}).get("runs", [])
        if not runs:
            continue
        print(f"\n--- {flow_type} (最近 {min(5, len(runs))} 次) ---")
        recent = sorted(runs, key=lambda r: r.get("ts", 0), reverse=True)[:5]
        print(f"  {'trace_id':40s} {'status':10s} {'dur':>7s} {'tokens':>8s} {'reasoning':>9s} {'tools':>5s}")
        for r in recent:
            tid = r.get("trace_id", "?")
            st = r.get("status", "?")
            dur = r.get("duration_ms", 0)
            tok = sum(r.get("tokens", {}).values())
            rms = r.get("reasoning_ms", 0)
            tc = r.get("tool_count", 0)
            print(f"  {tid:40s} {st:10s} {fmt_ms(dur):>7s} {fmt_tokens(tok):>8s} {fmt_ms(rms):>9s} {tc:5d}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Phase 5 Historical Analytics")
    parser.add_argument("--html", action="store_true", help="Generate history.html")
    parser.add_argument("--flow", type=str, default=None, help="Filter by flow_type")
    args = parser.parse_args()

    runs = load_runs()
    if not runs:
        print("[INFO] No runs.jsonl found or empty. Run some slash commands first.")
        return

    if args.flow:
        runs = [r for r in runs if r.get("flow_type") == args.flow]

    # 按 flow_type 分组
    groups = {}
    for r in runs:
        ft = r.get("flow_type") or "unknown"
        if ft not in groups:
            groups[ft] = []
        groups[ft].append(r)

    # 计算统计
    all_stats = {}
    for ft, group_runs in groups.items():
        s = compute_stats(group_runs)
        s["runs"] = group_runs
        all_stats[ft] = s

    print_table(all_stats, len(runs))

    if args.html:
        import subprocess
        script = str(TOOLS_DIR / "history_html.py")
        print(f"\n[INFO] Generating history.html ...")
        subprocess.run([sys.executable, script, str(RUNS_FILE)], check=False)


if __name__ == "__main__":
    main()

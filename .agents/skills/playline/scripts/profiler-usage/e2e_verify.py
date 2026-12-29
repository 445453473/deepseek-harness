#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
端到端验证 — 一键检查 trace 全链路

用法（重启 dsh + 跑完命令后）:
  py -3 .xflow\\xc\\tools\\profiler-usage\\e2e_verify.py

流程:
  1. 找到最新 trace 目录
  2. rebuild.py 重建 trace.json/summary.json
  3. validate.py 16 项验收
  4. generate_trace_html.py 生成 trace.html
  5. 打印 span + session + token 概要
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
import subprocess
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent  # scripts/profiler-usage/
REPO = TOOLS_DIR.parent.parent.parent  # profiler-usage/ -> tools/ -> xc/ -> 技能包
TRACES_BASE = workspace_root() / "run" / "profiler-usage-result"


def find_latest_trace():
    if not TRACES_BASE.exists():
        return None
    dirs = sorted(TRACES_BASE.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
    for d in dirs:
        if (d / "events.jsonl").exists():
            return d
    return None


def run_script(name, args):
    script = str(TOOLS_DIR / name)
    print(f"  py -3 {name} ...")
    r = subprocess.run([sys.executable, script] + args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout)
    if r.returncode != 0 and r.stderr:
        print(f"  [STDERR] {r.stderr[:500]}")
    return r.returncode == 0


def print_summary(trace_dir):
    print(f"\n[4/4] === 追踪概要 ===")
    tj = trace_dir / "trace.json"
    if tj.exists():
        with open(tj, "r", encoding="utf-8") as f:
            t = json.load(f)
        print(f"\n  追踪ID: {t.get('trace_id')}")
        print(f"  状态: {t.get('status')}")
        print(f"  流程类型: {t.get('flow_type', 'unknown')}")
        print(f"  命令: {t.get('command')}")
        time = t.get("time", {})
        print(f"  时长: {time.get('duration_ms', 0) / 1000:.1f}秒")
        totals = t.get("totals", {})
        print(f"  LLM步骤: {totals.get('llm_steps')}")
        print(f"  推理: {totals.get('reasoning_ms', 0) / 1000:.1f}秒")
        print(f"  工具: {totals.get('tool_count')}")
        tokens = totals.get("tokens", {})
        total_t = sum(tokens.values())
        print(f"  Token: {total_t:,} 总计")
        for k, v in tokens.items():
            if v:
                print(f"    {k}: {v:,}")
        spans = t.get("spans", [])
        print(f"\n  Span: {len(spans)} 个")
        for s in spans[:5]:
            dur = ((s.get("end") or 0) - s.get("start", 0)) / 1000
            print(f"    {s.get('name'):40s} 组={s.get('group'):20s} 时长={dur:.1f}秒 工具={s.get('tool_calls')} 推理={s.get('reasoning_ms')}毫秒")
        if len(spans) > 5:
            print(f"    ... 还有 {len(spans) - 5} 个")
        span_groups = t.get("span_groups", [])
        print(f"\n  Span分组: {len(span_groups)} 组")
        for g in span_groups:
            print(f"    {g.get('group'):30s} span数={g.get('span_count')} 总时长={g.get('wall_ms', 0)/1000:.1f}秒")
        sessions = t.get("sessions", [])
        print(f"\n  会话: {len(sessions)} 个")
        for s in sessions:
            s_tokens = s.get("tokens", {})
            s_total = sum(s_tokens.values()) if isinstance(s_tokens, dict) else 0
            print(f"    会话=...{str(s.get('sessionId', s.get('session_id', '?')))[-20:]} 角色={s.get('role')} 步骤={s.get('llmSteps', s.get('llm_steps'))} Token={s_total:,}")
    th = trace_dir / "trace.html"
    if th.exists():
        print(f"\n  trace.html: {th.stat().st_size:,} 字节")
    print(f"\n  报告目录: {trace_dir}")
    print(f"\n  打开 HTML:")
    print(f"    py -3 scripts/profiler-usage/generate_trace_html.py {trace_dir}")


def main():
    if not TRACES_BASE.exists():
        print("[错误] 报告目录不存在")
        sys.exit(1)
    latest = find_latest_trace()
    if not latest:
        print("[错误] 未找到包含 events.jsonl 的报告目录")
        sys.exit(1)
    print(f"=== 端到端验证 ===")
    print(f"最新报告: {latest.name}")
    print(f"events.jsonl: {(latest / 'events.jsonl').stat().st_size:,} 字节\n")
    print("[1/4] rebuild ...")
    run_script("rebuild.py", [str(latest / "events.jsonl")])
    print("[2/4] validate ...")
    run_script("validate.py", [str(latest)])
    print("[3/4] generate_trace_html ...")
    run_script("generate_trace_html.py", [str(latest), "--no-open"])
    print_summary(latest)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Phase 1.5 数据验收 — 独立从 events.jsonl 计算指标，与 trace.json 对账
用法: py -3 phase1\\validate.py <trace_dir>
其中 trace_dir 是 xtemp/profiler-usage-result/<traceId>/ 目录
"""

import json
import sys
import os
from pathlib import Path
from collections import defaultdict


def load_jsonl(path):
    events = []
    with open(path, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as e:
                print(f"  [WARN] line {lineno} JSON parse fail: {e}")
    return events


def load_json(path):
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_event(raw_str):
    """把 event 字段（stringified JSON）解析回 dict"""
    if not raw_str:
        return {}
    if isinstance(raw_str, dict):
        return raw_str
    try:
        return json.loads(raw_str)
    except json.JSONDecodeError:
        # 可能被截断
        return {"_truncated": True}


def validate(trace_dir):
    events_path = os.path.join(trace_dir, "events.jsonl")
    trace_path = os.path.join(trace_dir, "trace.json")
    summary_path = os.path.join(trace_dir, "summary.json")

    print(f"=== Phase 1.5 数据验收 ===")
    print(f"trace_dir: {trace_dir}")
    print()

    # 加载数据
    all_events = load_jsonl(events_path)
    trace = load_json(trace_path)
    summary = load_json(summary_path)

    if not all_events:
        print("[FAIL] events.jsonl 为空或不存在")
        return False

    if not trace:
        print("[FAIL] trace.json 不存在（先跑 rebuild.py）")
        return False

    # 如果有 trace.finalized，只统计到 finalize 为止（后续事件属于下一个 trace）
    finalize_seq = None
    for ev in all_events:
        if ev.get("source") == "trace" and ev.get("type") == "trace.finalized":
            finalize_seq = ev.get("seq")
            break
    if finalize_seq:
        events = [ev for ev in all_events if ev.get("seq", 0) <= finalize_seq]
        print(f"events.jsonl: {len(all_events)} 条（截取到 finalize seq={finalize_seq}: {len(events)} 条）")
    else:
        events = all_events
        print(f"events.jsonl: {len(events)} 条（无 finalize）")
    print(f"trace.json status: {trace.get('status')}")
    print()

    results = []
    all_pass = True

    def check(name, passed, detail=""):
        nonlocal all_pass
        status = "[PASS]" if passed else "[FAIL]"
        if not passed:
            all_pass = False
        results.append(f"  {status} {name}: {detail}")
        print(f"  {status} {name}: {detail}")

    # === 1. Wall duration 偏差 < 1% ===
    first_ts = events[0].get("observed_at", 0)
    last_ts = events[-1].get("observed_at", 0)
    # 如果有 trace.finalized，以 finalize 时刻为 wall end（后续事件属于下一个 trace）
    finalize_ts = None
    for ev in events:
        if ev.get("source") == "trace" and ev.get("type") == "trace.finalized":
            finalize_ts = ev.get("observed_at", 0)
            break
    wall_end = finalize_ts if finalize_ts else last_ts
    wall_actual = wall_end - first_ts
    wall_trace = trace.get("time", {}).get("duration_ms", 0)
    if wall_trace > 0:
        diff = abs(wall_actual - wall_trace) / wall_trace
        check("Wall duration 偏差 < 1%", diff < 0.01,
              f"actual={wall_actual}ms trace={wall_trace}ms 偏差={diff*100:.2f}%{' (finalize@'+str(finalize_ts)+')' if finalize_ts else ''}")
    else:
        check("Wall duration 偏差 < 1%", False, "trace duration_ms=0")

    # === 2. Tool count = session.tool.success/failed 的唯一 callID 数 ===
    tool_finished = set()
    for ev in events:
        if ev.get("source") != "event":
            continue
        if ev.get("event_type") not in ("session.tool.success", "session.tool.failed"):
            continue
        data = parse_event(ev.get("event")).get("data", {})
        if data.get("id"):
            tool_finished.add(data.get("id"))
    trace_tool_count = trace.get("totals", {}).get("tool_count", 0)
    check("Tool count = unique finished callIDs",
          len(tool_finished) == trace_tool_count,
          f"events(unique callIDs)={len(tool_finished)} trace={trace_tool_count}")

    # === 3. Token totals = session.step.ended/failed 的 tokens 之和 ===
    step_finish_tokens = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}
    seen_message_ids = set()
    for ev in events:
        if ev.get("source") != "event":
            continue
        if ev.get("event_type") not in ("session.step.ended", "session.step.failed"):
            continue
        data = parse_event(ev.get("event")).get("data", {})
        mid = data.get("assistantMessageID", "")
        # 去重：同一 assistantMessageID 只计一次
        if mid in seen_message_ids:
            continue
        seen_message_ids.add(mid)
        tokens = data.get("tokens", {})
        if isinstance(tokens, dict):
            step_finish_tokens["input"] += tokens.get("input", 0)
            step_finish_tokens["output"] += tokens.get("output", 0)
            step_finish_tokens["reasoning"] += tokens.get("reasoning", 0)
            cache = tokens.get("cache", {})
            if isinstance(cache, dict):
                step_finish_tokens["cache_read"] += cache.get("read", 0)
                step_finish_tokens["cache_write"] += cache.get("write", 0)
    trace_tokens = trace.get("totals", {}).get("tokens", {})
    for key in ["input", "output", "reasoning", "cache_read", "cache_write"]:
        ev_val = step_finish_tokens[key]
        tr_val = trace_tokens.get(key, 0)
        check(f"Token {key} 一致", ev_val == tr_val, f"events={ev_val} trace={tr_val}")

    # === 4. Reasoning 不重复计算（同一 messageID+ordinal 只计一次）===
    reasoning_parts = {}
    for ev in events:
        if ev.get("source") != "event":
            continue
        event_type = ev.get("event_type", "")
        if event_type not in ("session.reasoning.started", "session.reasoning.ended"):
            continue
        parsed = parse_event(ev.get("event"))
        data = parsed.get("data", {})
        key = (data.get("assistantMessageID"), data.get("ordinal"))
        at = parsed.get("created") if isinstance(parsed.get("created"), (int, float)) else ev.get("observed_at")
        if key not in reasoning_parts:
            reasoning_parts[key] = {"start": None, "end": None}
        if event_type == "session.reasoning.started":
            reasoning_parts[key]["start"] = at
        else:
            reasoning_parts[key]["end"] = at
    reasoning_ms_calc = sum(
        (p["end"] - p["start"]) for p in reasoning_parts.values()
        if p["start"] and p["end"]
    )
    reasoning_ms_trace = trace.get("totals", {}).get("reasoning_ms", 0)
    check("Reasoning ms 一致（去重后）",
          reasoning_ms_calc == reasoning_ms_trace,
          f"events={reasoning_ms_calc}ms trace={reasoning_ms_trace}ms unique_parts={len(reasoning_parts)}")

    # === 5. 同一 callID 只有一个最终 ToolRecord ===
    tool_keys = [t.get("key", "") for t in trace.get("tools", [])]
    call_ids_in_keys = []
    for k in tool_keys:
        # key format: sessionID:messageID:callID
        parts = k.split(":")
        if len(parts) >= 3:
            call_ids_in_keys.append(parts[-1])
    dup_call_ids = [cid for cid in call_ids_in_keys if call_ids_in_keys.count(cid) > 1]
    check("同一 callID 只有一个 ToolRecord",
          len(dup_call_ids) == 0,
          f"duplicates={set(dup_call_ids) if dup_call_ids else 'none'}")

    # === 6. 每条 Trace 只有一个 session ===
    session_ids = set()
    for ev in events:
        if ev.get("source") == "event":
            parsed = parse_event(ev.get("event"))
            sid = parsed.get("data", {}).get("sessionID")
            if sid:
                session_ids.add(sid)
        elif ev.get("source") == "trace" and ev.get("session_id"):
            session_ids.add(ev.get("session_id"))
    check("每条 Trace 只有一个 session",
          len(session_ids) == 1,
          f"sessions={session_ids}")

    # === 7. events.jsonl 存在且非空 ===
    check("events.jsonl 存在且非空", len(events) > 0, f"{len(events)} 条")

    # === 8. rebuild 一致性 ===
    if summary and summary.get("_rebuild"):
        # 如果 summary 是 rebuild 产出的，检查与 trace.json 一致
        trace_totals = trace.get("totals", {})
        summary_totals = summary.get("totals", {})
        match = all(trace_totals.get(k) == summary_totals.get(k) for k in
                     ["llm_steps", "reasoning_ms", "tool_count", "tool_ms", "cost"])
        check("rebuild trace.json/summary.json 一致",
              match,
              f"trace_totals={trace_totals} summary_totals={summary_totals}")
    else:
        check("rebuild 一致性", True, "summary 非 rebuild 产出（live reconcile），跳过")

    # === 9. schema_version 一致 ===
    ev_schema = None
    for ev in events:
        if ev.get("source") == "trace" and ev.get("type") == "trace.started":
            ev_schema = ev.get("schema_version")
            break
    trace_schema = trace.get("schema_version")
    check("schema_version 一致",
          ev_schema == trace_schema,
          f"events={ev_schema} trace={trace_schema}")

    # === 10. tokens 字段不被误 REDACT ===
    # 只检查 step-finish 的 tokens 字段值是否为 [REDACTED]，不误报 "tokens" 作为普通词出现
    redacted_in_tokens = False
    for ev in events:
        if ev.get("source") != "event":
            continue
        raw = ev.get("event", "")
        if isinstance(raw, str) and '"tokens":"[REDACTED]"' in raw:
            redacted_in_tokens = True
            break
    check("tokens 字段不被误 REDACT", not redacted_in_tokens,
          "step-finish tokens 被 redact" if redacted_in_tokens else "无误杀")

    # === 11. source_time 提取率（排除 delta，delta 本就无 source_time）===
    non_delta_events = [ev for ev in events if ev.get("source") == "event" and not str(ev.get("event_type", "")).endswith(".delta")]
    with_source = sum(1 for ev in non_delta_events if ev.get("source_time") is not None)
    rate = with_source / len(non_delta_events) * 100 if non_delta_events else 0
    check("source_time 提取率合理（非 delta）",
          rate > 50,  # 非 delta 事件应大多有 source_time（step-start 除外）
          f"有 source_time: {with_source}/{len(non_delta_events)} ({rate:.1f}%)")

    # === 12. LLM step 数 ===
    step_starts = set()
    step_finishes = set()
    for ev in events:
        if ev.get("source") != "event":
            continue
        event_type = ev.get("event_type", "")
        if event_type not in ("session.step.started", "session.step.ended", "session.step.failed"):
            continue
        data = parse_event(ev.get("event")).get("data", {})
        mid = data.get("assistantMessageID")
        if event_type == "session.step.started":
            step_starts.add(mid)
        else:
            step_finishes.add(mid)
    trace_steps = trace.get("totals", {}).get("llm_steps", 0)
    check("LLM step 数一致",
          len(step_starts) == trace_steps,
          f"step-started(unique)={len(step_starts)} step-ended(unique)={len(step_finishes)} trace={trace_steps}")

    print()
    print(f"=== 验收结果: {'全部通过' if all_pass else '有失败项'} ===")
    return all_pass


def main():
    if len(sys.argv) < 2:
        print("用法: py -3 validate.py <trace_dir>")
        print("例: py -3 validate.py .xflow\\xc\\xtemp\\profiler-usage-result\\xflow_xxx")
        sys.exit(1)

    trace_dir = sys.argv[1]
    if not os.path.isdir(trace_dir):
        print(f"[ERROR] {trace_dir} 不是目录")
        sys.exit(1)

    passed = validate(trace_dir)
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()

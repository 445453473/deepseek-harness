#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
flow-profiler rebuild — 从 events.jsonl 重建 trace.json / summary.json
用法: py -3 phase1\\rebuild.py <events.jsonl 路径>
用途: collector 崩溃/未 reconcile 时的崩溃恢复
"""

import json
import sys
import os
from pathlib import Path

SCHEMA_VERSION = 1
PROFILER_VERSION = "1.0.0-phase6"


def derive_flow_type(command):
    """Phase 4: 从 command 名派生 flow_type"""
    if not command:
        return "unknown"
    c = command.lower()
    if c.startswith("0") or "init-env" in c:
        return "init"
    if "spec-check" in c:
        return "spec.check"
    if "1-spec" in c or "spec-clarify" in c or c.startswith("1"):
        return "spec.clarify"
    if "2-arch" in c or "2-design-arch" in c or "design-arch" in c or c.startswith("2"):
        return "design.arch"
    if "3-design" in c or "design-detail" in c or c.startswith("3"):
        return "design.detail"
    if "5-test-rule" in c or "test-rule" in c or c.startswith("5"):
        return "test.rule"
    if "4-code" in c or "code-implement" in c or "xf-implement" in c or c.startswith("4"):
        return "code.implement"
    if "6-test-verify" in c or "test-verify" in c or c.startswith("6"):
        return "test.verify"
    if "principle" in c:
        return "principle.check"
    if "completeness" in c:
        return "completeness.check"
    return "unknown"


def aggregate_span_groups(spans):
    groups = {}
    for s in spans:
        g = s.get("group", "default")
        if g not in groups:
            groups[g] = {"group": g, "span_count": 0, "wall_ms": 0, "reasoning_ms": 0, "tool_calls": 0,
                         "tokens": {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0}, "cost": 0}
        agg = groups[g]
        agg["span_count"] += 1
        agg["wall_ms"] += (s.get("end", 0) or 0) - s.get("start", 0)
        agg["reasoning_ms"] += s.get("reasoning_ms", 0)
        agg["tool_calls"] += s.get("tool_calls", 0)
        t = s.get("tokens", {})
        for k in ["input", "output", "reasoning", "cache_read", "cache_write"]:
            agg["tokens"][k] += t.get(k, 0)
        agg["cost"] += s.get("cost", 0)
    return list(groups.values())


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
                print(f"[WARN] line {lineno} JSON parse fail: {e}")
    return events


def parts_of_event(event_type, data, at, state):
    """2.x 事件合成 part，与插件侧 partsOfEvent 保持同形；state 记录起始时间与工具名。"""
    mid = data.get("assistantMessageID")
    parts = []
    if event_type == "session.step.started":
        state["stepStart"][f"step:{mid}"] = at
        parts.append({"id": f"step:{mid}", "messageID": mid, "type": "step-start"})
    elif event_type in ("session.step.ended", "session.step.failed"):
        state["stepStart"].pop(f"step:{mid}", None)
        parts.append({"id": f"step:{mid}", "messageID": mid, "type": "step-finish",
                      "tokens": data.get("tokens"), "cost": data.get("cost"), "reason": data.get("finish")})
    elif event_type == "session.reasoning.started":
        state["reasonStart"][f"reason:{mid}:{data.get('ordinal')}"] = at
        parts.append({"id": f"reason:{mid}:{data.get('ordinal')}", "messageID": mid,
                      "type": "reasoning", "time": {"start": at}})
    elif event_type == "session.reasoning.ended":
        key = f"reason:{mid}:{data.get('ordinal')}"
        start = state["reasonStart"].pop(key, at)
        parts.append({"id": key, "messageID": mid,
                      "type": "reasoning", "time": {"start": start, "end": max(start, at)}})
    elif event_type == "session.tool.input.started":
        state["toolName"][data.get("id")] = data.get("name")
    elif event_type == "session.tool.called":
        state["toolStart"][data.get("id")] = at
        parts.append({"id": data.get("id"), "callID": data.get("id"), "messageID": mid,
                      "type": "tool", "tool": state["toolName"].get(data.get("id")),
                      "state": {"status": "running", "input": data.get("input"),
                                "time": {"start": at}}})
    elif event_type in ("session.tool.success", "session.tool.failed"):
        failed = event_type == "session.tool.failed"
        content = data.get("content")
        output = "\n".join(p.get("text", "") for p in content if isinstance(p, dict)) if isinstance(content, list) else None
        start = state["toolStart"].pop(data.get("id"), at)
        tool = state["toolName"].pop(data.get("id"), None)
        parts.append({"id": data.get("id"), "callID": data.get("id"), "messageID": mid,
                      "type": "tool", "tool": tool, "state": {
                          "status": "error" if failed else "completed",
                          "input": data.get("input"),
                          "output": None if failed else output,
                          "error": data.get("error") if failed else None,
                          "metadata": data.get("metadata"),
                          "time": {"start": start, "end": max(start, at)}}})
    return parts


def rebuild(events):
    ctx = {
        "traceId": "?",
        "sessionId": "?",
        "messageId": None,
        "command": None,
        "args": None,
        "agent": None,
        "model": None,
        "startTime": 0,
        "endTime": 0,
        "status": "completed",
        "seq": 0,
        "partsById": {},
        "pendingTools": {},
        "toolsByKey": {},
        "modelsUsed": set(),
        "llmSteps": [],
        "tokens": {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0},
        "cost": 0,
        "toolCount": 0,
        "reasoningMs": 0,
        "toolMs": 0,
        "retryCount": 0,
        "compactionCount": 0,
        "spans": [],
        "currentSpan": None,
        "pendingReasoningMs": 0,
        # Phase 3: per-session aggregation
        "sessions": {},
        "childSessionIds": set(),
    }

    def get_or_create_session(sid):
        if not sid:
            return None
        if sid not in ctx["sessions"]:
            role = "main" if sid == ctx["sessionId"] else "child"
            ctx["sessions"][sid] = {
                "sessionId": sid,
                "role": role,
                "title": None,
                "isIdle": False,
                "tokens": {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0},
                "cost": 0,
                "toolCount": 0,
                "reasoningMs": 0,
                "toolMs": 0,
                "llmSteps": 0,
            }
        return ctx["sessions"][sid]

    finalized = False
    part_state = {"stepStart": {}, "reasonStart": {}, "toolName": {}, "toolStart": {}}
    for ev in events:
        source = ev.get("source", "")
        seq = ev.get("seq", 0)

        # trace.finalized — 停止处理（后续事件属于下一个 trace）
        if source == "trace" and ev.get("type") == "trace.finalized":
            ctx["status"] = ev.get("status", "completed")
            ctx["endTime"] = ev.get("observed_at", 0)
            finalized = True
            continue

        # finalize 后的事件跳过（属于下一个 trace）
        if finalized:
            continue

        # trace.started header
        if source == "trace" and ev.get("type") == "trace.started":
            ctx["traceId"] = ev.get("trace_id", "?")
            ctx["sessionId"] = ev.get("session_id", "?")
            ctx["startTime"] = ev.get("observed_at", 0)
            continue

        # trace.message_bound
        if source == "trace" and ev.get("type") == "trace.message_bound":
            if not ctx["messageId"]:
                ctx["messageId"] = ev.get("message_id")
            continue

        # Phase 3: session.child_registered
        if source == "trace" and ev.get("type") == "session.child_registered":
            child_sid = ev.get("child_session_id")
            parent_sid = ev.get("parent_session_id")
            if child_sid:
                ctx["childSessionIds"].add(child_sid)
                sess = get_or_create_session(child_sid)
                if sess:
                    sess["role"] = "child"
                    sess["parentSessionId"] = parent_sid
                    sess["title"] = ev.get("title")
            continue

        # Phase 3: finalize_pending
        if source == "trace" and ev.get("type") == "finalize_pending":
            continue  # informational only

        # span.opened / span.closed (Phase 2)
        if source == "trace" and ev.get("type") == "span.opened":
            # close current span if any
            if ctx["currentSpan"]:
                cs = ctx["currentSpan"]
                cs["end"] = ev.get("start", 0)
                cs["reasoning_ms"] += ctx["pendingReasoningMs"]
                ctx["pendingReasoningMs"] = 0
                ctx["spans"].append(cs)
            ctx["currentSpan"] = {
                "name": ev.get("span", "unknown"),
                "group": ev.get("group", "default"),
                "start": ev.get("start", 0),
                "end": None,
                "tool_calls": 0,
                "reasoning_ms": 0,
                "tokens": {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0},
                "cost": 0,
            }
            continue
        if source == "trace" and ev.get("type") == "span.closed":
            if ctx["currentSpan"]:
                cs = ctx["currentSpan"]
                cs["end"] = ev.get("end", 0)
                cs["reasoning_ms"] = ev.get("reasoning_ms", cs["reasoning_ms"])
                cs["tool_calls"] = ev.get("tool_calls", cs["tool_calls"])
                ctx["spans"].append(cs)
                ctx["currentSpan"] = None
            continue

        # hook events
        if source == "hook":
            htype = ev.get("type", "")
            if htype == "prompt":
                if ev.get("agent"):
                    ctx["agent"] = ev.get("agent")
                if ev.get("command"):
                    ctx["command"] = ev.get("command")
            elif htype == "tool.before":
                sid = ctx["sessionId"]
                call_id = ev.get("call_id")
                pre_key = f"{sid}:{call_id}"
                ctx["pendingTools"][pre_key] = {
                    "tool": ev.get("tool"),
                    "call_id": call_id,
                    "message_id": None,
                    "time": {"before_observed": ev.get("observed_at")},
                }
            continue

        # event stream
        if source != "event":
            continue

        event_type = ev.get("event_type", "")
        event_raw = ev.get("event", "")

        try:
            parsed = json.loads(event_raw) if isinstance(event_raw, str) else event_raw
        except json.JSONDecodeError:
            parsed = {}

        props = parsed.get("data", {})
        sid = props.get("sessionID", ctx["sessionId"])
        if sid and ctx["sessionId"] == "?":
            ctx["sessionId"] = sid

        # Phase 3: ensure session exists in sessions map
        cur_sess = get_or_create_session(sid)

        # Phase 3: detect child session from session.created
        if event_type == "session.created":
            parent = props.get("parentID")
            if parent:
                ctx["childSessionIds"].add(sid)
                if cur_sess:
                    cur_sess["role"] = "child"
                    cur_sess["parentSessionId"] = parent
                    cur_sess["title"] = props.get("title")

        # Phase 3: mark session idle
        if event_type == "session.idle":
            if cur_sess:
                cur_sess["isIdle"] = True
            if sid == ctx["sessionId"]:
                ctx["status"] = "completed"
                ctx["endTime"] = ev.get("observed_at", 0)
        elif event_type == "session.status":
            st = props.get("status", {})
            if st.get("type") == "idle":
                if cur_sess:
                    cur_sess["isIdle"] = True
                if sid == ctx["sessionId"]:
                    ctx["status"] = "completed"
                    ctx["endTime"] = ev.get("observed_at", 0)
        elif event_type == "session.execution.succeeded":
            if sid == ctx["sessionId"]:
                ctx["status"] = "completed"
                ctx["endTime"] = ev.get("observed_at", 0)

        if event_type == "session.step.started":
            m = props.get("model") or {}
            if m.get("providerID") and m.get("id"):
                ctx["modelsUsed"].add(f"{m.get('providerID')}/{m.get('id')}")
                if not ctx["model"]:
                    ctx["model"] = {"providerID": m.get("providerID"), "modelID": m.get("id")}
            if props.get("agent"):
                ctx["agent"] = props.get("agent")

        at = parsed.get("created") if isinstance(parsed.get("created"), (int, float)) else ev.get("observed_at", 0)
        for part in parts_of_event(event_type, props, at, part_state):
            ptype = part.get("type", "")
            pk = f"{sid}:{part.get('messageID')}:{part.get('id')}"
            ctx["partsById"][pk] = part

            if ptype == "step-start":
                ctx["llmSteps"].append({
                    "step_index": len(ctx["llmSteps"]) + 1,
                    "part_id": part.get("id"),
                    "message_id": part.get("messageID"),
                    "start_observed": ev.get("observed_at", 0),
                })
                if cur_sess:
                    cur_sess["llmSteps"] += 1
            elif ptype == "step-finish":
                step = ctx["llmSteps"][-1] if ctx["llmSteps"] else None
                if step:
                    step["end_observed"] = ev.get("observed_at", 0)
                    step["reason"] = part.get("reason")
                    step["tokens"] = part.get("tokens")
                    step["cost"] = part.get("cost")
                tokens = part.get("tokens")
                if isinstance(tokens, dict):
                    ctx["tokens"]["input"] += tokens.get("input", 0)
                    ctx["tokens"]["output"] += tokens.get("output", 0)
                    ctx["tokens"]["reasoning"] += tokens.get("reasoning", 0)
                    ctx["tokens"]["cache_read"] += tokens.get("cache", {}).get("read", 0) if isinstance(tokens.get("cache"), dict) else 0
                    ctx["tokens"]["cache_write"] += tokens.get("cache", {}).get("write", 0) if isinstance(tokens.get("cache"), dict) else 0
                ctx["cost"] += part.get("cost", 0) if isinstance(part.get("cost"), (int, float)) else 0
                # Phase 3: per-session tokens
                if cur_sess and isinstance(tokens, dict):
                    cur_sess["tokens"]["input"] += tokens.get("input", 0)
                    cur_sess["tokens"]["output"] += tokens.get("output", 0)
                    cur_sess["tokens"]["reasoning"] += tokens.get("reasoning", 0)
                    cur_sess["tokens"]["cache_read"] += tokens.get("cache", {}).get("read", 0) if isinstance(tokens.get("cache"), dict) else 0
                    cur_sess["tokens"]["cache_write"] += tokens.get("cache", {}).get("write", 0) if isinstance(tokens.get("cache"), dict) else 0
                    cur_sess["cost"] += part.get("cost", 0) if isinstance(part.get("cost"), (int, float)) else 0
            elif ptype == "reasoning":
                t = part.get("time", {})
                if t.get("start") and t.get("end"):
                    ms = t["end"] - t["start"]
                    ctx["reasoningMs"] += ms
                    if cur_sess:
                        cur_sess["reasoningMs"] += ms
            elif ptype == "tool":
                state = part.get("state", {})
                mid = part.get("messageID")
                call_id = part.get("callID")
                if mid and call_id:
                    pre = f"{sid}:{call_id}"
                    pending = ctx["pendingTools"].pop(pre, None)
                    fk = f"{sid}:{mid}:{call_id}"
                    if pending:
                        merged = {**pending, **part}
                    else:
                        merged = part
                    ctx["toolsByKey"][fk] = merged
                    if state.get("status") in ("completed", "error"):
                        t = state.get("time", {})
                        if t.get("start") and t.get("end"):
                            ms = t["end"] - t["start"]
                            ctx["toolMs"] += ms
                            if cur_sess:
                                cur_sess["toolMs"] += ms
                        ctx["toolCount"] += 1
                        if cur_sess:
                            cur_sess["toolCount"] += 1

        if event_type == "session.execution.failed":
            if sid == ctx["sessionId"]:
                ctx["status"] = "failed"
                ctx["endTime"] = ev.get("observed_at", 0)

    if not ctx["endTime"]:
        ctx["endTime"] = events[-1].get("observed_at", 0) if events else 0

    # 关闭未关闭的 open span
    if ctx["currentSpan"]:
        cs = ctx["currentSpan"]
        cs["end"] = ctx["endTime"]
        ctx["spans"].append(cs)
        ctx["currentSpan"] = None

    return ctx


def write_trace_json(ctx, out_dir):
    trace = {
        "trace_id": ctx["traceId"],
        "schema_version": SCHEMA_VERSION,
        "status": ctx["status"],
        "flow_type": derive_flow_type(ctx.get("command")),
        "session_id": ctx["sessionId"],
        "message_id": ctx["messageId"],
        "command": ctx["command"],
        "arguments": ctx["args"],
        "agent": ctx["agent"],
        "time": {
            "start": ctx["startTime"],
            "end": ctx["endTime"],
            "duration_ms": ctx["endTime"] - ctx["startTime"] if ctx["endTime"] and ctx["startTime"] else 0,
        },
        "totals": {
            "llm_steps": len(ctx["llmSteps"]),
            "reasoning_ms": ctx["reasoningMs"],
            "tool_count": ctx["toolCount"],
            "tool_ms": ctx["toolMs"],
            "tokens": ctx["tokens"],
            "cost": ctx["cost"],
            "retry_count": ctx["retryCount"],
            "compaction_count": ctx["compactionCount"],
        },
        "environment": {
            "profiler_version": PROFILER_VERSION,
            "root_model": ctx["model"],
            "models_used": [
                {"provider": m.split("/")[0], "model": "/".join(m.split("/")[1:])}
                for m in ctx["modelsUsed"]
            ],
        },
        "llm_steps": ctx["llmSteps"],
        "parts": [{"key": k, "part": v} for k, v in ctx["partsById"].items()],
        "tools": [{"key": k, "tool": v} for k, v in ctx["toolsByKey"].items()],
        "spans": ctx["spans"],
        "span_groups": aggregate_span_groups(ctx["spans"]),
        "sessions": list(ctx["sessions"].values()),
        "_rebuild": True,
    }
    out_path = os.path.join(out_dir, "trace.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(trace, f, indent=2, ensure_ascii=False)
    print(f"[OK] {out_path}")


def write_summary_json(ctx, out_dir):
    summary = {
        "trace_id": ctx["traceId"],
        "schema_version": SCHEMA_VERSION,
        "status": ctx["status"],
        "flow_type": derive_flow_type(ctx.get("command")),
        "command": ctx.get("command"),
        "duration_ms": ctx["endTime"] - ctx["startTime"] if ctx["endTime"] and ctx["startTime"] else 0,
        "totals": {
            "llm_steps": len(ctx["llmSteps"]),
            "reasoning_ms": ctx["reasoningMs"],
            "tool_count": ctx["toolCount"],
            "tool_ms": ctx["toolMs"],
            "tokens": ctx["tokens"],
            "cost": ctx["cost"],
        },
        "environment": {
            "profiler_version": PROFILER_VERSION,
            "root_model": ctx["model"],
            "models_used": list(ctx["modelsUsed"]),
        },
        "span_count": len(ctx["spans"]),
        "span_groups": [{"group": g["group"], "span_count": g["span_count"], "wall_ms": g["wall_ms"]} for g in aggregate_span_groups(ctx["spans"])],
        "session_count": len(ctx["sessions"]),
        "sessions": [{"session_id": s["sessionId"], "role": s["role"], "title": s.get("title"),
                       "is_idle": s["isIdle"], "llm_steps": s["llmSteps"], "tokens": s["tokens"],
                       "cost": s["cost"], "tool_count": s["toolCount"], "reasoning_ms": s["reasoningMs"]}
                      for s in ctx["sessions"].values()],
        "_rebuild": True,
    }
    out_path = os.path.join(out_dir, "summary.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(f"[OK] {out_path}")


def main():
    if len(sys.argv) < 2:
        print("用法: py -3 rebuild.py <events.jsonl 路径>")
        sys.exit(1)

    events_path = sys.argv[1]
    if not os.path.exists(events_path):
        print(f"[ERROR] {events_path} 不存在")
        sys.exit(1)

    events = load_jsonl(events_path)
    print(f"[INFO] 加载 {len(events)} 条事件")

    ctx = rebuild(events)
    print(f"[INFO] traceId={ctx['traceId']} sessionId={ctx['sessionId']} status={ctx['status']}")
    print(f"[INFO] llm_steps={len(ctx['llmSteps'])} tools={ctx['toolCount']} tokens={ctx['tokens']}")

    out_dir = os.path.dirname(events_path)
    write_trace_json(ctx, out_dir)
    write_summary_json(ctx, out_dir)
    print(f"[DONE] rebuild 完成")


if __name__ == "__main__":
    main()

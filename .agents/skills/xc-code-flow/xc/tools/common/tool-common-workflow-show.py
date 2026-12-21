# -*- coding: utf-8 -*-
"""查看 workflow 子 Agent 明细（不需要进 TUI）。

用法：
  py -3 tool-common-workflow-show.py                 # 最新一轮
  py -3 tool-common-workflow-show.py --run <runId>
  py -3 tool-common-workflow-show.py --label play    # 看该 Agent 的结果
  py -3 tool-common-workflow-show.py --label play --prompt   # 连 prompt

数据源：.opencode-workflows/runs/<runId>.json + journal/<runId>.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import flow_log



def _utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


_utf8_stdio()


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir() or (parent / "opencode.json").is_file():
            return parent
    return here.parents[3]


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


def fmt_sec(ms) -> str:
    if not ms:
        return "-"
    total = int(ms / 1000)
    if total < 60:
        return "%ds" % total
    m, s = divmod(total, 60)
    if m < 60:
        return "%dm%02ds" % (m, s)
    h, m = divmod(m, 60)
    return "%dh%02dm" % (h, m)


def observed_activity(module_dir: Path, pipeline_id: str, agents: list[dict]) -> dict:
    """只返回明确会话的最近可观测事件，不推断是否卡住。"""
    rows, errors = flow_log.read_events(module_dir, pipeline_id)
    if errors:
        raise ValueError("日志存在损坏：" + "; ".join(errors))
    sessions = {a.get("sessionId") for a in agents if a.get("sessionId")}
    result = {}
    for row in rows:
        sid = row.get("session_id")
        if sid in sessions and row.get("event") in ("tool.started", "tool.finished", "tool.result",
                                                      "llm.started", "llm.finished", "session.error"):
            result[sid] = {key: row.get(key) for key in ("time", "event", "tool", "status")}
    return result


def workflow_agents(run: dict, journal: dict) -> list[dict]:
    if isinstance(run.get("agents"), list):
        return run["agents"]
    return [{"label": item.get("label"), "sessionId": item.get("sessionId"), "status": "unknown"}
            for item in (journal.get("entries") or {}).values() if isinstance(item, dict)]


def task_details(agents: list[dict], journal: dict, activity: dict) -> list[dict]:
    """只转写运行快照和 journal 中已有的任务事实。"""
    entries = journal.get("entries") or {}
    result = []
    for agent in agents:
        entry = entries.get(agent.get("id")) or {}
        if not entry:
            matches = [value for value in entries.values() if isinstance(value, dict)
                       and value.get("sessionId") and value.get("sessionId") == agent.get("sessionId")]
            entry = matches[0] if len(matches) == 1 else {}
        result.append({"label": agent.get("label") or entry.get("label"),
                       "status": agent.get("status") or entry.get("status") or "unknown",
                       "duration_ms": agent.get("durationMs") if agent.get("durationMs") is not None else entry.get("durationMs"),
                       "attempt": agent.get("attempt") or entry.get("attempt"),
                       "session_id": agent.get("sessionId") or entry.get("sessionId"),
                       "error": agent.get("error") or entry.get("error"),
                       "result": entry.get("result") if "result" in entry else agent.get("outputPreview"),
                       "activity": activity.get(agent.get("sessionId") or entry.get("sessionId"))})
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="")
    ap.add_argument("--label", default="")
    ap.add_argument("--prompt", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--failures", action="store_true", help="只看失败/异常 Agent")
    ap.add_argument("--summary", action="store_true", help="只输出一行汇总 + 异常清单")
    ap.add_argument("--wait", action="store_true", help="等该 run 结束再输出")
    ap.add_argument("--timeout", type=int, default=1800, help="--wait 超时秒数")
    ap.add_argument("--activity", action="store_true", help="显示明确会话最近观测事件；须指定模块和流程")
    ap.add_argument("--details", action="store_true", help="逐项显示任务状态、耗时、返回与错误")
    ap.add_argument("--module-dir", default="", help="日志模块目录")
    ap.add_argument("--pipeline-id", default="", help="日志流程 ID")
    args = ap.parse_args()

    root = repo_root()
    runs_dir = root / ".opencode-workflows" / "runs"
    journal_dir = root / ".opencode-workflows" / "journal"
    if not runs_dir.is_dir():
        print("没有 .opencode-workflows/runs", file=sys.stderr)
        return 2

    if args.run:
        run_id = args.run
    else:
        files = sorted(runs_dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not files:
            print("没有 run 记录", file=sys.stderr)
            return 2
        run_id = files[0].stem

    run_path = runs_dir / (run_id + ".json")
    if not run_path.is_file():
        alt = journal_dir / (run_id + ".json")
        if alt.is_file():
            run_path = alt
        else:
            print("找不到 run：%s" % run_id, file=sys.stderr)
            return 2
    if args.wait:
        import time
        deadline = time.time() + max(1, args.timeout)
        while time.time() < deadline:
            cur = load(run_path)
            if cur.get("status") not in (None, "running"):
                break
            time.sleep(3)
    run = load(run_path)
    journal = load(journal_dir / (run_id + ".json"))
    if run_path.parent == journal_dir:
        run = {}
    module_dir = os.environ.get("XC_FLOW_MODULE_DIR", "").strip()
    pipeline_id = os.environ.get("XC_FLOW_PIPELINE_ID", "").strip()
    if args.run and module_dir and pipeline_id:
        try:
            flow_log.sync_workflow(Path(module_dir), pipeline_id, run_id, root / ".opencode-workflows")
        except (OSError, ValueError) as exc:
            print("[WARN] Workflow 日志未关联: %s" % exc, file=sys.stderr)
    entries = journal.get("entries") or {}
    agents = workflow_agents(run, journal)
    activity = {}
    if args.activity:
        module_dir = args.module_dir or os.environ.get("XC_FLOW_MODULE_DIR", "")
        pipeline_id = args.pipeline_id or os.environ.get("XC_FLOW_PIPELINE_ID", "")
        if not module_dir or not pipeline_id:
            print("[ERR] --activity 需要 --module-dir 和 --pipeline-id", file=sys.stderr)
            return 2
        try:
            activity = observed_activity(Path(module_dir), pipeline_id, agents)
        except (OSError, ValueError) as exc:
            print("[WARN] 最近活动未采集: %s" % exc, file=sys.stderr)
            return 2

    if args.details:
        for item in task_details(agents, journal, activity):
            print("任务：%s | 状态：%s | 耗时：%s | 次数：%s | 会话：%s" % (
                item["label"] or "未知", item["status"], fmt_sec(item["duration_ms"]),
                item["attempt"] if item["attempt"] is not None else "未知", item["session_id"] or "未采集"))
            if item["error"]:
                print("  错误：%s" % item["error"])
            if item["result"] is not None:
                value = item["result"]
                print("  返回：%s" % (value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)))
            else:
                print("  返回：未采集")
            if args.activity:
                last = item["activity"]
                print("  最近观测：%s" % ("%s %s %s" % (last.get("time"), last.get("event"), last.get("tool") or "") if last else "未采集"))
        return 1 if run.get("status") == "failed" or any(item["status"] in ("failed", "error", "aborted", "timeout") for item in task_details(agents, journal, activity)) else 0

    if args.summary:
        if not run:
            print("run=%s status=unknown（运行快照不可用，以下为 journal 记录）" % run_id)
            if args.activity:
                for agent in agents:
                    last = activity.get(agent.get("sessionId"))
                    print("  %s 最近观测: %s" % (agent.get("label"),
                          "%s %s %s" % (last.get("time"), last.get("event"), last.get("tool") or "") if last else "未采集"))
            return 0
        failed_agents = [a for a in agents if a.get("status") not in ("ok", "running")]
        running = [a for a in agents if a.get("status") == "running"]
        print("run=%s name=%s status=%s ok=%s failed=%s running=%s" % (
            run_id, run.get("name"), run.get("status"),
            run.get("completed"), run.get("failed"), run.get("running"),
        ))
        for a in failed_agents:
            print("FAIL %s: %s" % (a.get("label"), a.get("error") or a.get("status")))
        for a in running:
            print("RUN  %s: %s" % (a.get("label"), a.get("sessionId")))
            if args.activity:
                last = activity.get(a.get("sessionId"))
                print("     最近观测: %s" % ("%s %s %s" % (last.get("time"), last.get("event"), last.get("tool") or "") if last else "未采集"))
        return 1 if (run.get("status") == "failed" or failed_agents) else 0

    if args.label:
        node = next((a for a in agents if str(a.get("label")) == args.label), None)
        key = next((k for k, v in entries.items() if str(v.get("label")) == args.label), None)
        if node is None and key is None:
            print("该 run 没有 label=%s 的记录" % args.label, file=sys.stderr)
            return 1
        node = node or {}
        rec = entries.get(key or "", {})
        print("label: %s" % (node.get("label") or rec.get("label")))
        print("status: %s  duration: %s  usage: %s" % (
            node.get("status") or rec.get("status") or "ok",
            fmt_sec(node.get("durationMs") or rec.get("durationMs")),
            json.dumps(rec.get("usage") or {}, ensure_ascii=False),
        ))
        if node.get("error"):
            print("error: %s" % node.get("error"))
        print("session: %s" % (node.get("sessionId") or rec.get("sessionId")))
        print("--- result ---")
        print(rec.get("result") or "(no result)")
        if args.prompt:
            print("--- prompt ---")
            print(rec.get("prompt") or "")
        return 0

    if args.json:
        print(json.dumps({"run": run, "journal": journal}, ensure_ascii=False, indent=2))
        return 0

    print("run: %s  name: %s  status: %s  total: %s  ok: %s  failed: %s  running: %s" % (
        run_id, run.get("name"), run.get("status"), run.get("total"),
        run.get("completed"), run.get("failed"), run.get("running"),
    ))
    starts = [a.get("startedAt") or 0 for a in agents]
    base = min(starts) if starts else 0
    rows = agents
    if args.failures:
        rows = [a for a in agents if a.get("status") not in ("ok",)]
    print("%-22s %-8s %-10s %-10s %-28s %s" % (
        "label", "status", "start", "duration", "session", "error"))
    for a in rows:
        started = a.get("startedAt")
        offset = "-" if not started else "+" + fmt_sec(started - base)
        print("%-22s %-8s %-10s %-10s %-28s %s" % (
            a.get("label") or "",
            a.get("status") or "",
            offset,
            fmt_sec(a.get("durationMs")),
            a.get("sessionId") or "",
            (a.get("error") or "")[:80],
        ))
        if args.activity:
            last = activity.get(a.get("sessionId"))
            print("  最近观测: %s" % ("%s %s %s" % (last.get("time"), last.get("event"), last.get("tool") or "") if last else "未采集"))
    failed = [a for a in agents if a.get("status") not in ("ok", "running")]
    if failed:
        print("\n异常 Agent：")
        for a in failed:
            print("- %s: %s" % (a.get("label"), a.get("error") or a.get("status")))
    return 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""按阶段汇总返工/异常：耗时 + workflow 子 Agent + 闸门报告 + 缺口。

用法：
  py -3 tool-common-rework-report.py --module <id> --stage <1|2|3|4|6> [--lane server|both]

输出：
  <module>/runtime/rework_report_stage<N>.md
  stdout 打印一段结论（含主要返工原因）
"""

from __future__ import annotations

import argparse
import sys
import glob
import json
import os
import re
import time
from collections import Counter
from pathlib import Path

STAGE_DIR = {"1": "1-spec", "2": "2-arch", "3": "3-design", "4": "4-code", "5": "5-test-rule", "6": "6-test-verify"}
CHECK_GLOBS = ["**/runtime/*check*.md", "**/*_check.md", "**/spec_check_report.md"]
GAP_GLOBS = ["**/*gap*.md", "**/*gaps*.md"]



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


def read_text(path: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def fmt(sec: float) -> str:
    total = max(0, int(sec))
    if total < 60:
        return "%ds" % total
    m, s = divmod(total, 60)
    if m < 60:
        return "%dm%02ds" % (m, s)
    h, m = divmod(m, 60)
    return "%dh%02dm" % (h, m)


def yaml_module_dir(root: Path, module: str) -> Path:
    del root
    common = Path(__file__).resolve().parent
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import workspace_root
    return workspace_root() / "xtemp" / module


def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}


def timer_window(runtime: Path, stage: str) -> tuple[float, float] | None:
    data = load_json(runtime / "pipeline_timer.json")
    rec = ((data.get("stages") or {}).get(stage)) or {}
    if rec.get("start"):
        return float(rec["start"]), float(rec.get("end") or time.time())
    return None


def belongs_to_stage(name: str, stage: str) -> bool:
    rules = {"spec_": "1", "arch_": "2", "dd_": "3", "ci_": "4"}
    for prefix, st in rules.items():
        if name.startswith(prefix):
            return st == stage
    return True


def collect_runs(root: Path, window: tuple[float, float] | None, stage: str = "") -> dict:
    """workflow 统计优先用 journal（run 文件会被裁剪），run 文件只补 error/status。"""
    runs_dir = root / ".opencode-workflows" / "runs"
    journal_dir = root / ".opencode-workflows" / "journal"
    result = {"runs": 0, "agents": 0, "ok": 0, "failed": 0, "running": 0,
              "retries": 0, "agent_min": 0.0, "errors": Counter(), "failed_runs": []}
    if not window:
        result["skipped"] = True
        return result
    run_index: dict[str, dict] = {}
    run_names: dict[str, str] = {}
    for p in runs_dir.glob("*.json") if runs_dir.is_dir() else []:
        d = load_json(p)
        run_names[p.stem] = str(d.get("name") or "")
        for a in d.get("agents") or []:
            run_index[str(a.get("id"))] = a
    audit_prefix = ("audit_", "kwx_", "config_", "basic_", "flow_")
    seen_runs: set[str] = set()
    for p in journal_dir.glob("*.json") if journal_dir.is_dir() else []:
        name = run_names.get(p.stem, "")
        if name.startswith(audit_prefix):
            continue
        if stage and name and not belongs_to_stage(name, stage):
            continue
        d = load_json(p)
        entries = d.get("entries") or {}
        hit = False
        for eid, rec in entries.items():
            started = rec.get("startedAt")
            if not started or not (window[0] <= started / 1000 <= window[1]):
                continue
            hit = True
            result["agents"] += 1
            result["agent_min"] += (rec.get("durationMs") or 0) / 60000.0
            result["retries"] += 1 if (rec.get("attempt") or 1) > 1 else 0
            node = run_index.get(eid) or {}
            status = node.get("status")
            err = node.get("error")
            if not status:
                res = str(rec.get("result") or "")
                status = "failed" if ("FAIL" in res or "❌" in res or "error" in res.lower()) else "ok"
            if status == "running":
                result["running"] += 1
            elif status not in ("ok", None):
                result["failed"] += 1
                result["errors"][err or status] += 1
            else:
                result["ok"] += 1
        if hit:
            seen_runs.add(p.stem)
    result["runs"] = len(seen_runs)
    result["agent_min"] = round(result["agent_min"], 1)
    return result


def collect_reports(stage_dir: Path, lane: str) -> dict:
    seen: set[Path] = set()
    files: list[Path] = []
    for pat in CHECK_GLOBS:
        for p in stage_dir.glob(pat):
            if p not in seen and p.is_file():
                seen.add(p)
                files.append(p)
    fail = passn = issues = 0
    problems: list[str] = []
    for p in files:
        if lane == "server" and ("client" in p.parts):
            continue
        t = read_text(p)
        garbled = t.count("?") > 20 and not re.search(r"[\u4e00-\u9fff]", t)
        if garbled:
            problems.append("%s: 编码损坏（中文丢失）" % p.name)
            continue
        if "结果：失败" in t or "结果: 失败" in t:
            fail += 1
        elif "结果：通过" in t or "结果: 通过" in t:
            passn += 1
        bullets = len(re.findall(r"^- ", t, re.M))
        issues += bullets
        if bullets and (fail or "失败" in t[:80]):
            for line in t.splitlines():
                if line.startswith("- ") and len(problems) < 12:
                    problems.append("%s: %s" % (p.name, line[2:][:120]))
    return {"files": len(files), "pass": passn, "fail": fail, "issues": issues,
            "problems": problems}


def collect_events(runtime: Path, window: tuple[float, float] | None, stage: str) -> dict:
    path = runtime / "rework_events.jsonl"
    events: list[dict] = []
    pipeline_start = 0.0
    timer = load_json(runtime / "pipeline_timer.json")
    if timer.get("pipeline_start"):
        pipeline_start = float(timer["pipeline_start"])
    if path.is_file():
        for line in read_text(path).splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if str(rec.get("stage") or "") != stage:
                continue
            ts = float(rec.get("ts") or 0)
            if pipeline_start and ts < pipeline_start:
                continue
            if window and not (window[0] <= ts <= window[1]):
                continue
            events.append(rec)
    return {
        "total": len(events),
        "patch": [e for e in events if e.get("kind") == "patch"],
        "gate": [e for e in events if e.get("kind") == "gate"],
        "skip": [e for e in events if e.get("kind") == "skip"],
        "root_causes": Counter(
            e.get("root_cause") for e in events if e.get("root_cause")
        ),
        "domains": Counter(e.get("domain") for e in events if e.get("domain")),
        "owners": Counter(e.get("owner") or e.get("name") for e in events),
        "failures": ["%s | %s" % (e.get("owner") or e.get("name"), e.get("detail") or "")
                     for e in events if e.get("status") == "fail"],
        "rounds": dict(round_counts(events)),
        "chains": repair_chains(events),
    }


def round_counts(events: list[dict]) -> dict:
    """按阶段运行与 owner 统计已登记的 gate 复检，不推断未记录轮次。"""
    seq: dict[tuple[str, str], int] = {}
    for e in events:
        run_id = str(e.get("run_id") or "").strip()
        owner = str(e.get("owner") or "").strip()
        if e.get("kind") != "gate" or not run_id or not owner:
            continue
        key = (run_id, owner)
        seq[key] = seq.get(key, 0) + 1
    return {("%s:%s" % k): v for k, v in seq.items()}


def repair_chains(events: list[dict]) -> list[dict]:
    """只汇总已有链事件；缺失身份或阶段时不推测。"""
    chains: dict[str, list[dict]] = {}
    for event in events:
        repair_id = str(event.get("repair_id") or "")
        if repair_id:
            chains.setdefault(repair_id, []).append(event)
    result = []
    for repair_id, rows in chains.items():
        phases = {str(row.get("phase") or "") for row in rows}
        missing = [name for name in ("trigger", "execute", "recheck") if name not in phases]
        if any(not str(row.get("run_id") or "").strip() for row in rows):
            missing.append("run_id")
        rounds: dict[int, set[str]] = {}
        for row in rows:
            number = row.get("round")
            if type(number) is int and number > 0:
                rounds.setdefault(number, set()).add(str(row.get("phase") or ""))
        for number, seen in sorted(rounds.items()):
            for phase in ("execute", "recheck"):
                if phase not in seen:
                    missing.append("第%d轮:%s" % (number, phase))
        result.append({"repair_id": repair_id, "owner": str(rows[0].get("owner") or rows[0].get("name") or ""),
                       "rounds": sorted(rounds),
                       "missing": missing})
    return result


def collect_gaps(stage_dir: Path, lane: str) -> dict:
    files = 0
    lines = 0
    redispatch = 0
    for p in stage_dir.glob("**/*gap*.md"):
        if lane == "server" and ("client" in p.parts):
            continue
        t = read_text(p)
        items = [l for l in t.splitlines()
                 if l.startswith("- ") and l[2:].strip() not in ("无", "—", "-", "")]
        if not items:
            continue
        files += 1
        lines += len(items)
        dispatch = re.search(r"REDISPATCH:\s*(.+)", t)
        if dispatch and dispatch.group(1).strip() not in ("", "空", "无", "—", "-"):
            redispatch += 1
    return {"files": files, "lines": lines, "redispatch": redispatch}


def classify(text: str) -> Counter:
    c = Counter()
    rules = [
        ("跨阶段回写", ["no_code", "bindings.registry", "回写"]),
        ("契约漂移", ["IR", "proto", "Relink", "未嵌", "message_fields"]),
        ("字段声明", ["fields", "关键字段", "必须声明"]),
        ("派发清单", ["unit", "CHOW", "step_roster", "unit_inputs"]),
        ("编码/工具", ["编码", "????", "BOM", "yaml", "bool"]),
        ("基础设施", ["fetch failed", "aborted", "timeout"]),
    ]
    for name, kws in rules:
        if any(kw.lower() in text.lower() for kw in kws):
            c[name] += 1
    return c


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", required=True)
    ap.add_argument("--stage", required=True, choices=("1", "2", "3", "4", "6"))
    ap.add_argument("--lane", choices=("server", "both"), default="server")
    args = ap.parse_args()

    root = repo_root()
    module_dir = yaml_module_dir(root, args.module)
    stage_dir = module_dir / STAGE_DIR[args.stage]
    runtime = module_dir / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)

    window = timer_window(runtime, args.stage)
    duration = (window[1] - window[0]) if window else 0
    runs = collect_runs(root, window, args.stage)
    reports = collect_reports(stage_dir, args.lane)
    gaps = collect_gaps(stage_dir, args.lane)
    events = collect_events(runtime, window, args.stage)

    text = "\n".join(reports["problems"] + [str(k) for k in runs["errors"].keys()] +
                     [e.get("name", "") for e in events["patch"]])
    causes = classify(text)
    severe = runs["failed"] > 0 or reports["fail"] > 0 or gaps["redispatch"] > 0

    lines = ["# 返工报告 · stage %s（%s）" % (args.stage, STAGE_DIR[args.stage]), ""]
    lines += ["| 指标 | 值 |", "| --- | --- |",
              "| 阶段耗时 | %s |" % (fmt(duration) if duration else "-"),
              "| workflow runs | %s |" % ("跳过（无计时窗口）" if runs.get("skipped") else str(runs["runs"])),
              "| workflow 子 Agent | %d（ok %d / failed %d / running %d；不含其他派发） |" % (
                  runs["agents"], runs["ok"], runs["failed"], runs["running"]),
              "| workflow 重试 Agent | %d |" % runs["retries"],
              "| workflow Agent 工时 | %.1f min |" % runs["agent_min"],
              "| 闸门报告 | %d（通过 %d / 失败 %d） |" % (
                  reports["files"], reports["pass"], reports["fail"]),
              "| 报告列表项（不等于问题数） | %d |" % reports["issues"],
              "| 缺口文件 | %d（条目 %d / REDISPATCH %d） |" % (
                  gaps["files"], gaps["lines"], gaps["redispatch"]),
              "| 已记录返修事件 | %d（patch %d / gate %d / skip %d） |" % (
                  events["total"], len(events["patch"]), len(events["gate"]), len(events["skip"])),
              ""]
    if events["root_causes"] or events["domains"]:
        lines += ["## 返工根因", ""]
        if events["root_causes"]:
            lines.append(
                "- 根因：" + "、".join(
                    "%s×%d" % (k, v) for k, v in events["root_causes"].most_common()
                )
            )
        if events["domains"]:
            lines.append(
                "- 业务域：" + "、".join(
                    "%s×%d" % (k, v) for k, v in events["domains"].most_common()
                )
            )
        lines.append("")
    if events.get("rounds"):
        lines += ["## 同根因已记录复检次数", ""]
        for k, v in sorted(events["rounds"].items(), key=lambda kv: -kv[1]):
            if v > 1:
                lines.append("- %s：%d 次" % (k, v))
        lines.append("")
    if events.get("chains"):
        chains = events["chains"]
        incomplete = [item for item in chains if item["missing"]]
        lines += ["## 修复链完整性", "", "- 已记录链：%d，缺环节：%d" % (len(chains), len(incomplete))]
        for item in incomplete:
            lines.append("- %s（%s）：缺 %s；已记轮次 %s" % (
                item["repair_id"], item["owner"], ", ".join(item["missing"]),
                ", ".join(str(n) for n in item["rounds"]) or "未知"))
        lines.append("")
    if events.get("failures"):
        lines += ["## 失败原因（最近 10 条）", ""]
        for f in events["failures"][-10:]:
            lines.append("- %s" % f)
        lines.append("")
    if events["patch"]:
        lines += ["## 返修事件", ""]
        for e in events["patch"][-12:]:
            lines.append("- %s%s" % (e.get("name"), ("：" + e.get("detail")) if e.get("detail") else ""))
        lines.append("")
    if runs["errors"]:
        lines += ["## 子 Agent 异常", ""]
        for err, n in runs["errors"].most_common():
            lines.append("- %s × %d" % (err, n))
        lines.append("")
    if reports["problems"]:
        lines += ["## 闸门问题（前 12 条）", ""]
        lines += ["- " + x for x in reports["problems"]]
        lines.append("")
    lines += ["## 结论", ""]
    if severe:
        lines.append("有返工/阻断。")
        if causes:
            lines.append("主要来源：" + "、".join("%s×%d" % (k, v) for k, v in causes.most_common()))
    else:
        lines.append("已记录数据中无阻断返工；未记录的派发与返修无法统计。")
    lines.append("")

    out = runtime / ("rework_report_stage%s.md" % args.stage)
    out.write_text("\n".join(lines), encoding="utf-8-sig")

    print("══ 返工报告 stage=%s（%s） ══" % (args.stage, STAGE_DIR[args.stage]))
    wf = ("workflow 跳过(无计时窗口)" if runs.get("skipped") else
          "workflow runs=%d agents=%d ok=%d failed=%d running=%d retry=%d agent_min=%.1f" % (
              runs["runs"], runs["agents"], runs["ok"], runs["failed"],
              runs["running"], runs["retries"], runs["agent_min"]))
    print("耗时 %s | %s" % (fmt(duration) if duration else "-", wf))
    print("闸门 %d（通过 %d / 失败 %d / 列表项 %d） | 缺口 %d 文件 / %d 条 / REDISPATCH %d | 已记录返修 %d" % (
        reports["files"], reports["pass"], reports["fail"], reports["issues"],
        gaps["files"], gaps["lines"], gaps["redispatch"], len(events["patch"])))
    if events["root_causes"]:
        print("根因：" + "，".join(
            "%s×%d" % (k, v) for k, v in events["root_causes"].most_common(3)))
    if reports["problems"]:
        print("问题：" + "；".join(reports["problems"][:3]))
    if runs["errors"]:
        print("异常：" + "，".join("%s×%d" % (k, v) for k, v in runs["errors"].most_common(3)))
    if severe:
        print("结论：有返工/阻断" + ("；主要来源 " + "、".join(
            "%s×%d" % (k, v) for k, v in causes.most_common(3)) if causes else ""))
    else:
        print("结论：已记录数据中无阻断返工；未记录的派发与返修无法统计")
    print("报告：%s" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

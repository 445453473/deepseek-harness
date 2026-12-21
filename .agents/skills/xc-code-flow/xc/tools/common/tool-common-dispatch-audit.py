# -*- coding: utf-8 -*-
"""P1 只读派发审计：对照 dd_init / step_roster 与实际 run 记录。

只判规则是否被执行，不代替语义决策；无法确认的一律记 unresolved。
不修改输入，只写 runtime/dispatch_audit.{json,md}。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DEFAULT_RUNS = REPO / ".opencode-workflows" / "runs"
DEFAULT_JOURNAL = REPO / ".opencode-workflows" / "journal"
STEP_RE = re.compile(r"\b(code|dd)-step-([a-z0-9_]+)")
LAYER_RE = re.compile(r"([①②③])")


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _table(text: str, headers: list[str]) -> list[dict]:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        cols = _cells(line)
        if not all(h in cols for h in headers):
            continue
        idx = {h: cols.index(h) for h in headers}
        rows = []
        for row in lines[i + 1:]:
            if not row.strip().startswith("|"):
                break
            cells = _cells(row)
            if all(set(c) <= set("-: ") for c in cells):
                continue
            if len(cells) != len(cols):
                continue
            rows.append({h: cells[j] for h, j in idx.items()})
        return rows
    return []


def _type_of(step_key: str) -> str:
    key = (step_key or "").strip().strip("`")
    if key.endswith("Step"):
        key = key[:-4]
    return key.lower()


def _layer_of(row: dict) -> str:
    for key in ("落点", "策略"):
        m = LAYER_RE.search(str(row.get(key) or ""))
        if m:
            return m.group(1)
    return ""


def _dd_map(module_dir: Path) -> tuple[dict, str]:
    path = module_dir / "3-design" / "server" / "dd_init.md"
    if not path.is_file():
        return {}, ""
    rows = _table(path.read_text(encoding="utf-8", errors="replace"), ["StepKey", "策略", "落点"])
    out = {}
    for row in rows:
        t = _type_of(row.get("StepKey") or "")
        if not t:
            continue
        out[t] = {"layer": _layer_of(row), "strategy": row.get("策略") or "",
                  "step_key": row.get("StepKey") or ""}
    return out, str(path)


def _roster(module_dir: Path) -> tuple[set[str], str]:
    path = module_dir / "3-design" / "runtime" / "step_roster.md"
    if not path.is_file():
        return set(), ""
    rows = _table(path.read_text(encoding="utf-8", errors="replace"), ["type"])
    return {str(r.get("type") or "").strip().strip("`").lower() for r in rows if r.get("type")}, str(path)


def _dispatch_records(runs_dir: Path, journal_dir: Path, seen_runs: set[str]) -> list[dict]:
    out: list[dict] = []
    if runs_dir.is_dir():
        for path in sorted(runs_dir.glob("*.json")):
            run = _read_json(path)
            run_id = str(run.get("runId") or path.stem)
            if run:
                seen_runs.add(run_id)
            for agent in run.get("agents") or []:
                text = str((agent or {}).get("outputPreview") or "")
                m = STEP_RE.search(text)
                if m:
                    out.append({"run_id": run_id, "agent_id": agent.get("id"),
                                "attempt": agent.get("attempt"), "stage": m.group(1),
                                "type": m.group(2), "source": str(path)})
    if journal_dir.is_dir():
        for path in sorted(journal_dir.glob("*.json")):
            data = _read_json(path)
            run_id = str(data.get("runId") or path.stem)
            if run_id in seen_runs:
                continue
            for key, entry in (data.get("entries") or {}).items():
                text = str((entry or {}).get("result") or "")
                m = STEP_RE.search(text)
                if m:
                    out.append({"run_id": run_id, "agent_id": key, "attempt": None,
                                "stage": m.group(1), "type": m.group(2), "source": str(path)})
    return out


def _judge(rec: dict, dd: dict, roster: set[str]) -> tuple[str, str]:
    t = rec["type"]
    stage = rec["stage"]
    if stage == "dd":
        if not roster:
            return "unresolved", "3-design roster 缺失"
        if t in roster:
            return "compliant_3design", "roster 中存在"
        return "unresolved", "roster 中不存在，无法确认是否应派"
    if not dd:
        return "unresolved", "dd_init 缺失或未解析"
    row = dd.get(t)
    if not row:
        return "unresolved", "dd_init 无此 type"
    if row["layer"] == "①":
        return "deviation", "4-code 不应派 ① Step"
    return "compliant", "dd_init 层级为 %s" % (row["layer"] or "未知")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P1 只读派发审计")
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--runs-dir", default=str(DEFAULT_RUNS))
    ap.add_argument("--journal-dir", default=str(DEFAULT_JOURNAL))
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir)
    out_dir = Path(args.out_dir) if args.out_dir else (module_dir / "runtime")
    dd, dd_path = _dd_map(module_dir)
    roster, roster_path = _roster(module_dir)
    seen: set[str] = set()
    records = _dispatch_records(Path(args.runs_dir), Path(args.journal_dir), seen)

    judged = []
    summary = {"deviation": 0, "compliant": 0, "compliant_3design": 0, "unresolved": 0}
    for rec in records:
        status, reason = _judge(rec, dd, roster)
        summary[status] = summary.get(status, 0) + 1
        judged.append({**rec, "status": status, "reason": reason,
                       "dd_layer": (dd.get(rec["type"]) or {}).get("layer", ""),
                       "dd_strategy": (dd.get(rec["type"]) or {}).get("strategy", "")})

    payload = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "module_dir": str(module_dir),
        "dd_init": dd_path,
        "roster": roster_path,
        "dd_rows": len(dd),
        "roster_types": sorted(roster),
        "dispatched": len(judged),
        "summary": summary,
        "records": judged,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "dispatch_audit.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# 派发审计（只读）",
        "",
        "生成：%s" % payload["generated_at"],
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| dd_init | `%s` |" % (dd_path or "缺失"),
        "| roster | `%s` |" % (roster_path or "缺失"),
        "| dd rows | %d |" % len(dd),
        "| dispatched | %d |" % len(judged),
        "",
        "## 汇总",
        "",
        "| 状态 | 数量 |",
        "| --- | --- |",
    ]
    for key in ("compliant", "compliant_3design", "deviation", "unresolved"):
        lines.append("| %s | %d |" % (key, summary.get(key, 0)))
    lines += ["", "## 明细", "",
              "| run | agent | stage | type | dd 层 | 状态 | 原因 |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for rec in judged:
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            rec.get("run_id"), rec.get("agent_id"), rec.get("stage"), rec.get("type"),
            rec.get("dd_layer") or "-", rec.get("status"), rec.get("reason")))
    (out_dir / "dispatch_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("[OK] dispatched=%d deviation=%d unresolved=%d -> %s" % (
        len(judged), summary.get("deviation", 0), summary.get("unresolved", 0), out_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

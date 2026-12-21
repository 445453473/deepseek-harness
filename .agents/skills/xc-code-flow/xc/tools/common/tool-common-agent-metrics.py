# -*- coding: utf-8 -*-
"""P0 只读盘点：汇总 workflow run / journal 的 Agent 计时与 token。

不新增计时、不改 run journal、不覆盖阶段报告；只输出 runtime/agent_metrics.json。
缺少工具读取明细时，相关字段标 unavailable 并写 reason。
"""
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
from bootstrap import workspace_root  # noqa: E402

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DEFAULT_RUNS = REPO / ".opencode-workflows" / "runs"
DEFAULT_JOURNAL = REPO / ".opencode-workflows" / "journal"
DEFAULT_SPCE = REPO / workspace_root() / "doc" / "xc_spce_info.json"

TYPE_RE = re.compile(r"\b(?:code|dd)-step-([a-z0-9_]+)")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _module_from_spce() -> str:
    data = _read_json(DEFAULT_SPCE)
    return str(data.get("game_id") or (data.get("game_info") or {}).get("game_id") or "").strip()


def _type_hint(text: str) -> dict:
    m = TYPE_RE.search(text or "")
    if not m:
        return {"status": "unresolved", "value": None, "reason": "未在文本中找到 step 类型线索"}
    return {"status": "candidate", "value": m.group(1), "source": "outputPreview 首行候选"}


def _metric_unavailable(reason: str) -> dict:
    return {"status": "unavailable", "value": None, "reason": reason}


def _record_from_agent(run: dict, agent: dict, source: Path) -> dict:
    preview = str(agent.get("outputPreview") or "")
    duration = agent.get("durationMs")
    tokens = agent.get("tokens")
    token_rec = {"status": "unavailable", "input": None, "output": None, "cache_read": None,
                 "reason": "run.agents[].tokens 缺失"}
    if tokens is not None:
        token_rec = {
            "status": "actual",
            "input": agent.get("inputTokens"),
            "output": agent.get("outputTokens", tokens),
            "cache_read": agent.get("cacheReadTokens"),
            "source": "run.agents[].tokens",
        }
    return {
        "run_id": run.get("runId"),
        "session_id": agent.get("sessionId"),
        "attempt": agent.get("attempt"),
        "agent_id": agent.get("id"),
        "label": agent.get("label"),
        "module": {"status": "unresolved", "value": None, "reason": "run 记录无 module 字段"},
        "type": _type_hint(preview),
        "duration_ms": (
            {"status": "actual", "value": duration, "source": "run.agents[].durationMs"}
            if duration is not None else _metric_unavailable("run.agents[].durationMs 缺失")
        ),
        "tokens": token_rec,
        "first_write_at": _metric_unavailable("无工具写入事件"),
        "read_bytes": _metric_unavailable("无完整工具返回"),
        "read_chars": _metric_unavailable("无 profiler output_length"),
        "source": str(source.relative_to(REPO)) if source.is_relative_to(REPO) else str(source),
    }


def _records_from_runs(runs_dir: Path, sources: list[dict]) -> tuple[list[dict], set[str]]:
    records: list[dict] = []
    seen_runs: set[str] = set()
    if not runs_dir.is_dir():
        return records, seen_runs
    for path in sorted(runs_dir.glob("*.json")):
        run = _read_json(path)
        if not run:
            continue
        run_id = str(run.get("runId") or path.stem)
        seen_runs.add(run_id)
        sources.append({"path": str(path), "sha256": _sha256(path)})
        for agent in run.get("agents") or []:
            if not isinstance(agent, dict):
                continue
            records.append(_record_from_agent(run, agent, path))
    return records, seen_runs


def _records_from_journal(journal_dir: Path, seen_runs: set[str], sources: list[dict]) -> list[dict]:
    records: list[dict] = []
    if not journal_dir.is_dir():
        return records
    for path in sorted(journal_dir.glob("*.json")):
        data = _read_json(path)
        if not data:
            continue
        run_id = str(data.get("runId") or path.stem)
        if run_id in seen_runs:
            continue
        sources.append({"path": str(path), "sha256": _sha256(path)})
        for key, entry in (data.get("entries") or {}).items():
            entry = entry or {}
            result = str(entry.get("result") or "")
            duration = entry.get("durationMs")
            usage = entry.get("usage") if isinstance(entry.get("usage"), dict) else {}
            token_rec = {"status": "unavailable", "input": None, "output": None,
                         "cache_read": None, "reason": "journal entries[].usage 缺失"}
            if usage:
                token_rec = {
                    "status": "actual",
                    "input": usage.get("inputTokens"),
                    "output": usage.get("outputTokens"),
                    "cache_read": usage.get("cacheReadTokens"),
                    "source": "journal.entries[].usage",
                }
            records.append({
                "run_id": run_id,
                "session_id": entry.get("sessionId"),
                "attempt": entry.get("attempt"),
                "agent_id": key,
                "label": entry.get("label"),
                "module": {"status": "unresolved", "value": None, "reason": "journal 无 module 字段"},
                "type": _type_hint(result),
                "duration_ms": (
                    {"status": "actual", "value": duration, "source": "journal.entries[].durationMs"}
                    if duration is not None else _metric_unavailable("journal entries[].durationMs 缺失")
                ),
                "tokens": token_rec,
                "started_at": entry.get("startedAt"),
                "phase": entry.get("phase"),
                "first_write_at": _metric_unavailable("无工具写入事件"),
                "read_bytes": _metric_unavailable("无完整工具返回"),
                "read_chars": _metric_unavailable("无 profiler output_length"),
                "source": str(path.relative_to(REPO)) if path.is_relative_to(REPO) else str(path),
            })
    return records


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="P0 只读 Agent metrics 盘点")
    ap.add_argument("--module", default="")
    ap.add_argument("--runs-dir", default=str(DEFAULT_RUNS))
    ap.add_argument("--journal-dir", default=str(DEFAULT_JOURNAL))
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    module = (args.module or _module_from_spce() or "_metrics").strip()
    out = Path(args.out) if args.out else (
        REPO / workspace_root() / "xtemp" / module / "runtime" / "agent_metrics.json"
    )
    if out.exists() and not out.is_file():
        print("[ERR] --out 不是文件: %s" % out, file=sys.stderr)
        return 2

    sources: list[dict] = []
    records, seen = _records_from_runs(Path(args.runs_dir), sources)
    records += _records_from_journal(Path(args.journal_dir), seen, sources)

    payload = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "module": module,
        "sample_size": len(records),
        "sources": sources,
        "records": records,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[OK] records=%d -> %s" % (len(records), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

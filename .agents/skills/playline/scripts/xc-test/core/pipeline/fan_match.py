# -*- coding: utf-8 -*-
"""fan-match：3-req 组合行 × 知识库 composition.md → 机械匹配建议（runtime/test/3-req/fan-match.json）。

只做机械比较（规范化 / 家族判别 / 差异 / 牌面检查）；exact/new 的取舍仍由 Agent 写进
requirements.md「组合匹配」与 4-case「知识库匹配」（只认 exact|new）。
不一致：3-req 须在「来源」写理由（`req_gate_items`）；4-case 须在「依据」写理由（`case_items`）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from core import artifacts, fan_composition, paths
from core.pipeline import docs, ids

SCHEMA = "xc-test-fan-match/1"
NO_CAI_MODES = {"none"}


def path(module: str) -> Path:
    return paths.design_runtime(module, "3-req", "fan-match.json")


def fan_type() -> str:
    feature = fan_composition.feature_dir()
    return next((t for t, f in ids.TYPE_FEATURE.items() if f == feature), "")


def _inputs_sha(v: fan_composition.Vocab) -> str:
    parts = [artifacts.sha256_file(v.path)]
    parts += [artifacts.sha256_file(fan_composition.table_path(b)) for b in fan_composition.bases()]
    return artifacts.sha256_text("\n".join(parts))


def compute(module: str) -> dict[str, Any]:
    module_doc = artifacts.read_yaml_or(paths.sources(module, "module.yaml"), None) or {}
    base = str(module_doc.get("base") or "")
    modes = {str(m) for m in module_doc.get("modes") or []}
    no_cai = bool(modes) and modes <= NO_CAI_MODES
    v = fan_composition.vocab()
    kb_rows, kb_problems = fan_composition.all_rows(v)
    reqs, req_problems = docs.read_requirements(module)
    typ = fan_type()
    rows = []
    for r in reqs:
        if r["type"] != typ or r["status"] == "waived" or not r["composition"]:
            continue
        row = fan_composition.match_row(r, kb_rows, own_base=base, no_cai=no_cai, v=v)
        if "suggestion" in row:
            row["agrees"] = row["agent_match"] == row["suggestion"]
        rows.append(row)
    summary: dict[str, int] = {}
    for row in rows:
        key = row.get("suggestion") or "problem"
        summary[key] = summary.get(key, 0) + 1
    summary["disagree"] = sum(1 for row in rows if row.get("agrees") is False)
    req_path = paths.requirements_md(module)
    return {"schema_version": SCHEMA, "module": module, "base": base, "no_cai": no_cai,
            "inputs_sha": _inputs_sha(v),
            "requirements_sha": artifacts.sha256_file(req_path) if req_path.is_file() else "",
            "problems": kb_problems + req_problems, "summary": summary, "rows": rows}


def write(module: str) -> dict[str, Any]:
    doc = compute(module)
    artifacts.write_json(path(module), doc)
    return doc


def _set_match_cells(text: str, updates: dict[str, str]) -> tuple[str, int]:
    """requirements.md：按 REQ_ID 回写「组合匹配」列；返回 (新正文, 改动行数)。"""
    match_i = docs.REQ_COLUMNS.index("组合匹配")
    out: list[str] = []
    changed = 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if not stripped.startswith("|") or not stripped.endswith("|"):
            out.append(line)
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if not cells or cells[0] in ("REQ_ID", "---") or cells[0].startswith("---"):
            out.append(line)
            continue
        if len(cells) < len(docs.REQ_COLUMNS) or cells[0] not in updates:
            out.append(line)
            continue
        want = ids.kb_match_label(updates[cells[0]])
        if cells[match_i] == want or ids.kb_match_token(cells[match_i]) == ids.kb_match_token(want):
            out.append(line)
            continue
        cells[match_i] = want
        changed += 1
        nl = "\n" if line.endswith("\n") else ""
        out.append("| " + " | ".join(cells) + " |" + nl)
    return "".join(out), changed


def apply(module: str) -> dict[str, Any]:
    """把机械建议写回 `requirements.md`「组合匹配」，规范化人读列，再刷新 `fan-match.json`。

    只改组合匹配列；不改组合 / 挂阶 / 覆盖。不采纳建议须 Agent 手改并在「来源」写理由。
    回写后一律 `normalize_requirements_md`（中文标签 + `# 需求（N）`），与 `check` 产物标准一致。
    """
    doc = compute(module)
    req_path = paths.requirements_md(module)
    updates = {
        str(r["req_id"]): str(r["suggestion"])
        for r in doc.get("rows") or []
        if r.get("suggestion") and r.get("agrees") is False
    }
    applied = 0
    if updates and req_path.is_file():
        new_text, applied = _set_match_cells(artifacts.read_text(req_path), updates)
        if applied:
            artifacts.write_text(req_path, new_text)
    if req_path.is_file():
        docs.normalize_requirements_md(module)
    out = write(module)
    out["applied"] = applied
    return out


def by_req(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["req_id"]: r for r in doc.get("rows") or [] if "suggestion" in r}


def stale(module: str, doc: dict[str, Any]) -> str:
    """fan-match.json 与当前输入不一致时返回原因（空串 = 新鲜）。"""
    p = path(module)
    if not p.is_file():
        return "runtime/test/3-req/fan-match.json 缺失（先跑 fan-match）"
    old = artifacts.read_json(p) or {}
    for key in ("inputs_sha", "requirements_sha"):
        if old.get(key) != doc.get(key):
            return "runtime/test/3-req/fan-match.json 已过期（重跑 fan-match）"
    return ""

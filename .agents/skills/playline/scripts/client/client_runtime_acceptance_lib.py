# -*- coding: utf-8 -*-

# @xc.asset id: client-runtime-acceptance-lib
# @layer: tool
# @stage: dd,code
# @profile: -
# @purpose: 客户端 P0 原子运行时验收声明、静态汇总与 record/enforce 校验
# @owners: tools

"""客户端 runtime acceptance 公共库。

职责：
- 不再从概要不变量表派生 P0，p0_atoms 固定返回空；
- 生成 blueprint/runtime/client_runtime_acceptance.yaml；
- land-source 静态汇总 client_runtime_acceptance.json；
- 5-test 运行时结果 runtime-acceptance-result.json 的读取/校验；
- record（不阻断）/ enforce（缺 P0 运行时证据阻断）。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

import client_scope_lib as L
import client_artifact_lib as A

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

VERSION = 1
STATUSES = ("STATIC_PASS", "STATIC_FAIL", "NOT_CHECKED", "RUNTIME_PASS", "RUNTIME_FAIL", "NOT_RUN", "BLOCKED", "SKIPPED")


def decl_path(mod: Path) -> Path:
    return mod / "blueprint/runtime/client_runtime_acceptance.yaml"


def static_path(mod: Path) -> Path:
    return mod / "land-source/runtime/client_runtime_acceptance.json"


def result_path(mod: Path) -> Path:
    return mod / "accept-build/runtime/gates/client/verify/runtime-acceptance-result.json"


def _read_yaml(path: Path) -> dict:
    if yaml is None or not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig", errors="replace"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _write_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if yaml is not None:
        path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=160),
                        encoding="utf-8", newline="\n")
    else:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


def _sha(path: Path) -> str:
    return A.stable_sha256(path)


def _stage_hash(mod: Path) -> str:
    h = hashlib.sha256()
    for path in sorted((mod / "blueprint/client/stages").glob("spec_stage_*.md")):
        h.update(path.name.encode("utf-8"))
        h.update(path.read_bytes())
    return h.hexdigest()


def p0_atoms(mod: Path) -> tuple[list[str], list[dict]]:
    """不再从概要不变量表派生 P0。保留空返回，避免旧调用方崩掉。"""
    del mod
    return [], []


def _stage_atom(mod: Path, atom_id: str) -> dict:
    import client_stage_lib as S
    index = S.build_stage_index(mod)
    for stage in index.get("stages") or []:
        for atom in stage.get("atoms") or []:
            if str(atom.get("id")) == atom_id:
                path = S.stage_dir(mod) / Path(str(stage.get("output_file"))).name
                parsed = S.parse_stage_file(path) if path.is_file() else {}
                body = (parsed.get("atoms") or {}).get(atom_id) or {}
                return {
                    "stage": str(stage.get("id") or ""),
                    "fp": str(atom.get("fp") or ""),
                    "fields": body.get("fields") or {},
                }
    return {"stage": "", "fp": "", "fields": {}}


def _assertion_ids(mod: Path, atom: str) -> list[str]:
    return []


def build(mod: Path) -> tuple[dict, list[dict]]:
    ident = L.identity(mod)
    p0, inv_refs = p0_atoms(mod)
    gaps: list[dict] = []
    # P0 列表为空：概要不变量表已删除，不另找来源。允许交卷为空，不编造验收项。
    items = []
    for atom in p0:
        info = _stage_atom(mod, atom)
        fields = info.get("fields") or {}
        items.append({
            "id": "RA-%s" % atom,
            "atom": atom,
            "stage": info.get("stage") or "",
            "fp": info.get("fp") or "",
            "priority": "P0",
            "invariants": [r["id"] for r in inv_refs if r["id"]],
            "change_ids": [
                str(c.get("change_id")) for c in (_read_yaml(mod / "blueprint/runtime/client_change_set.yaml").get("changes") or [])
                if str(c.get("atom") or "") == atom and c.get("change_id")
            ],
            "assertion_ids": _assertion_ids(mod, atom),
            "scene": "SC-001",
            "precondition": str(fields.get("触发条件") or ""),
            "steps": [str(fields.get("客户端交互") or "")] if fields.get("客户端交互") else [],
            "observe": {
                "kind": "manual",
                "target": "客户端界面 / browserlog",
                "expected": str(fields.get("验收") or ""),
                "negative": str(fields.get("限制禁止") or ""),
            },
            "evidence": {
                "required": ["manual_note"],
                "optional": ["game_history", "browserlog", "screenshot"],
            },
            "static_status": "NOT_CHECKED",
            "runtime_status": "NOT_RUN",
        })
    data = {
        "version": VERSION,
        "module": mod.name,
        "client_res_id": ident.get("client_res_id") or "",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "generated_by": "tool-client-runtime-acceptance",
        "source": {
            "change_set_sha256": _sha(mod / "blueprint/runtime/client_change_set.yaml"),
            "stage_contract_sha256": _stage_hash(mod),
        },
        "policy": {"mode": "record", "required_priority": ["P0"], "allow_static_only": True},
        "scenes": [{
            "id": "SC-001",
            "scene": "loading-quick",
            "auto_script": "run",
            "timeout_sec": 300,
            "query": "quick=1",
        }],
        "items": items,
    }
    _write_yaml(decl_path(mod), data)
    return data, gaps


def _decl_map(mod: Path) -> dict:
    return _read_yaml(decl_path(mod))


def _assertion_findings(mod: Path) -> dict[str, list[dict]]:
    report = _read_json(mod / "land-source/runtime/client_assertion_check.json")
    out: dict[str, list[dict]] = {}
    for item in report.get("findings") or []:
        aid = str(item.get("id") or "")
        if aid:
            out.setdefault(aid, []).append(item)
    return out


def _runtime_map(mod: Path) -> dict[str, dict]:
    result = _read_json(result_path(mod))
    return {str(x.get("id") or ""): x for x in result.get("items") or []}


def _static_status(item: dict, findings: dict[str, list[dict]]) -> str:
    return "NOT_CHECKED"


def summarize(mod: Path, phase: str = "code", mode: str = "record",
              fail_on_static: bool = False) -> tuple[dict, list[dict]]:
    decl = _decl_map(mod)
    gaps: list[dict] = []
    if not decl:
        gaps.append({"kind": "runtime_acceptance_missing", "detail": str(decl_path(mod))})
        return {}, gaps
    findings = _assertion_findings(mod)
    runtime = _runtime_map(mod)
    items = []
    counts = {s: 0 for s in STATUSES}
    for item in decl.get("items") or []:
        item = dict(item)
        item["static_status"] = _static_status(item, findings)
        r = runtime.get(str(item.get("id") or "")) or {}
        item["runtime_status"] = str(r.get("runtime_status") or "NOT_RUN")
        item["evidence"] = list(r.get("evidence") or [])
        item["notes"] = str(r.get("notes") or "")
        counts[item["static_status"]] = counts.get(item["static_status"], 0) + 1
        counts[item["runtime_status"]] = counts.get(item["runtime_status"], 0) + 1
        items.append(item)
    p0 = [x for x in items if x.get("priority") == "P0"]
    runtime_pass = sum(1 for x in p0 if x.get("runtime_status") == "RUNTIME_PASS")
    static_pass = sum(1 for x in p0 if x.get("static_status") == "STATIC_PASS")
    if any(x.get("static_status") == "STATIC_FAIL" for x in p0) or any(x.get("runtime_status") == "RUNTIME_FAIL" for x in p0):
        status = "fail"
    elif p0 and runtime_pass == len(p0):
        status = "pass"
    elif static_pass == len(p0) and runtime_pass == 0:
        status = "static_only"
    else:
        status = "record"
    data = {
        "version": VERSION,
        "module": mod.name,
        "phase": phase,
        "mode": mode,
        "source": {
            "acceptance_sha256": _sha(decl_path(mod)),
            "change_set_sha256": _sha(mod / "blueprint/runtime/client_change_set.yaml"),
            "code_snapshot_sha256": _sha(mod / "land-source/runtime/client_pre_code_snapshot.json"),
        },
        "summary": {
            "total": len(items),
            "p0_total": len(p0),
            "static_pass": static_pass,
            "runtime_pass": runtime_pass,
            "runtime_fail": sum(1 for x in p0 if x.get("runtime_status") == "RUNTIME_FAIL"),
            "static_only": sum(1 for x in p0 if x.get("static_status") == "STATIC_PASS" and x.get("runtime_status") == "NOT_RUN"),
            "not_run": sum(1 for x in p0 if x.get("runtime_status") == "NOT_RUN"),
            "p0_coverage": (runtime_pass / len(p0)) if p0 else 0.0,
            "status": status,
        },
        "items": items,
    }
    _write_json(static_path(mod), data)
    # 静态断言已退出。P0 的 STATIC_FAIL 仍会阻断，当前静态状态固定为 NOT_CHECKED。
    if fail_on_static:
        for item in p0:
            if item.get("static_status") == "STATIC_FAIL":
                gaps.append({"kind": "runtime_acceptance_static_fail",
                             "detail": "%s P0 静态断言未通过" % item.get("id")})
        if not p0 and items:
            gaps.append({"kind": "runtime_acceptance_no_p0",
                         "detail": "声明有 %d 项但没有任何 P0 项" % len(items)})
    if phase == "verify" and mode == "enforce" and runtime_pass < len(p0):
        gaps.append({"kind": "runtime_acceptance_p0_not_run",
                     "detail": "P0 运行时证据 %d/%d" % (runtime_pass, len(p0))})
    return data, gaps


def validate(mod: Path, phase: str = "design") -> list[dict]:
    decl = _decl_map(mod)
    gaps: list[dict] = []
    if not decl:
        return [{"kind": "runtime_acceptance_missing", "detail": str(decl_path(mod))}]
    if int(decl.get("version") or 0) != VERSION:
        gaps.append({"kind": "runtime_acceptance_version", "detail": str(decl.get("version"))})
    source = decl.get("source") or {}
    checks = {
        "change_set_sha256": _sha(mod / "blueprint/runtime/client_change_set.yaml"),
        "stage_contract_sha256": _stage_hash(mod),
    }
    for key, actual in checks.items():
        if source.get(key) and actual and source[key] != actual:
            gaps.append({"kind": "runtime_acceptance_stale", "detail": key})
    for item in decl.get("items") or []:
        atom = str(item.get("atom") or "")
        if not item.get("scene"):
            gaps.append({"kind": "runtime_acceptance_scene_missing", "detail": str(item.get("id") or atom)})
    return gaps


def record(mod: Path, item_id: str, runtime_status: str, evidence: list[str] | None = None,
           notes: str = "") -> dict:
    path = result_path(mod)
    data = _read_json(path)
    if not data:
        data = {"version": VERSION, "module": mod.name, "phase": "verify",
                "mode": "record", "items": []}
    items = {str(x.get("id") or ""): x for x in data.get("items") or []}
    items[item_id] = {
        "id": item_id,
        "runtime_status": runtime_status if runtime_status in STATUSES else "NOT_RUN",
        "evidence": evidence or [],
        "notes": notes,
        "recorded_at": datetime.now().isoformat(timespec="seconds"),
    }
    data["items"] = [items[k] for k in sorted(items)]
    _write_json(path, data)
    return data

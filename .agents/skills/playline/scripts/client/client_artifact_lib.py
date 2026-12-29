# -*- coding: utf-8 -*-

# @xc.asset id: client-artifact-lib
# @layer: tool
# @stage: dd,code
# @profile: -
# @purpose: 客户端设计/写码产物契约校验：shape、跨层边、新鲜度、waiver
# @owners: tools

"""客户端 artifact contract 校验公共库。

设计原则：
- 只读；不生成业务产物。
- 所有 gap 都有稳定 kind，供 blueprint 7-check、land-source 0/6-check 共用。
- 先兼容 v1/v2/v3；strict 模式要求 v4/v2/v3/v2。
- 单一真相：stage -> change set -> scope/plan/assertions；下游只读投影。
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import client_scope_lib as L

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


CHANGE_SET_VERSION = 4
SCOPE_VERSION = 2
PLAN_VERSION = 3
ASSERTIONS_VERSION = 2
WAIVERS_VERSION = 2

ACTIONS = ("no-change", "edit", "create", "regenerate", "delete", "none")
CHANGES = ("add", "modify", "delete", "no-change-baseline", "no-change-extension", "override-baseline")
STATES = ("absent", "baseline", "extension", "conflict")
STATUSES = ("active", "blocked", "partial")
MERGE_MODES = ("stacked-listen", "rename", "merge-body", "overload-extend", "add-new", "replace-declared")
ASSERTION_KINDS = (
    "symbol_exists", "member_exists", "field_write", "event_dispatch", "event_listen",
    "cmd_register", "call_edge", "token_contains", "not_contains", "value_equals",
    "preserve_baseline", "preserve_guard", "body_contains", "assignment",
)

_CHANGE_ACTIONS = {
    "add": {"create", "edit", "regenerate"},
    "modify": {"edit"},
    "delete": {"delete"},
    "no-change-baseline": {"no-change"},
    "no-change-extension": {"no-change"},
    "override-baseline": {"edit"},
}


def _gap(kind: str, detail: str, artifact: str = "", path: str = "") -> dict:
    return {"kind": kind, "detail": detail, "artifact": artifact, "path": path}


def artifact_paths(mod: Path) -> dict[str, Path]:
    return {
        "change_set": mod / "blueprint/runtime/client_change_set.yaml",
        "scope": mod / "blueprint/runtime/client_scope.yaml",
        "assertions": mod / "blueprint/runtime/client_assertions.yaml",
        "waivers": mod / "blueprint/runtime/client_waivers.yaml",
        "baseline_index": mod / "blueprint/runtime/client_baseline_index.json",
        "plan": mod / "land-source/runtime/client_action_plan.json",
        "snapshot": mod / "land-source/runtime/client_pre_code_snapshot.json",
    }


def file_sha256(path: Path) -> str:
    if not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data_sha256(data: Any) -> str:
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def stable_sha256(path: Path) -> str:
    """语义哈希：排除 generated_at/created_at 等易变元数据。"""
    if not path.is_file():
        return ""
    if path.suffix in (".yaml", ".yml"):
        data = L.read_yaml(path)
    else:
        data = L.read_json(path)
    if isinstance(data, dict):
        data = {k: v for k, v in data.items() if k not in ("generated_at", "created_at")}
    return data_sha256(data)


def load_artifacts(mod: Path) -> dict:
    p = artifact_paths(mod)
    return {
        "change_set": L.read_yaml(p["change_set"]),
        "scope": L.read_yaml(p["scope"]),
        "assertions": L.read_yaml(p["assertions"]),
        "waivers": L.read_yaml(p["waivers"]),
        "baseline_index": L.read_json(p["baseline_index"]),
        "plan": L.read_json(p["plan"]),
        "snapshot": L.read_json(p["snapshot"]),
        "files": {name: file_sha256(path) for name, path in p.items()},
        "paths": p,
    }


def _as_list(value: Any) -> list:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, str):
        return [value]
    return [value]


def _is_true(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "y", "是")
    return bool(value)


def _target_ref(value: Any) -> dict:
    """把 change row 的 target/target_ref 归一到 {file, symbol}。"""
    if isinstance(value, dict):
        file = str(value.get("file") or "").strip()
        symbol = str(value.get("symbol") or "").strip()
        return {"file": file, "symbol": symbol}
    text = str(value or "").replace("`", "").strip()
    if not text:
        return {"file": "", "symbol": ""}
    refs = L.parse_target_refs(text)
    if not refs:
        return {"file": "", "symbol": ""}
    first = refs[0]
    file_raw = str(first.get("file_raw") or "").strip()
    symbol = str(first.get("symbol") or "").strip()
    if not file_raw and "." in symbol:
        # Class.method 由调用方结合 baseline index 解析；这里保留符号。
        file_raw = ""
    return {"file": file_raw, "symbol": symbol}


def _change_target(c: dict) -> dict:
    ref = c.get("target_ref")
    if isinstance(ref, dict):
        file = str(ref.get("file") or "").strip()
        symbol = str(ref.get("symbol") or "").strip()
        if file or symbol:
            return {"file": file, "symbol": symbol}
    return _target_ref(c.get("target"))


def _change_id(c: dict) -> str:
    raw = "|".join(str(c.get(k) or "") for k in ("doc", "section", "atom", "row", "target", "change"))
    return "chg-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _normalize_file(file: str, ident: dict) -> str:
    """把 `assets/42320#script/a.ts` / `script/a.ts` 归一到 `assets/42320/script/a.ts`。"""
    text = str(file or "").replace("\\", "/").strip()
    if "#" in text:
        left, right = text.split("#", 1)
        text = left.rstrip("/") + "/" + right.lstrip("/")
    bundle = str(ident.get("client_bundle") or "")
    if text.startswith("script/") or text.startswith("base_mahjong/"):
        text = bundle.rstrip("/") + "/" + text
    return text


def _scope_key(row: dict) -> tuple:
    return (
        str(row.get("id") or ""),
        str(row.get("stage") or ""),
        str(row.get("fp") or ""),
        str(row.get("target") or ""),
        str(row.get("code_action") or ""),
        str(row.get("change") or ""),
        str(row.get("status") or ""),
    )


def _plan_symbols(plan: dict) -> dict[tuple[str, str], dict]:
    out: dict[tuple[str, str], dict] = {}
    for entry in plan.get("entries") or []:
        file = str(entry.get("file") or "")
        for symbol, sp in (entry.get("symbol_plans") or {}).items():
            out[(file, str(symbol))] = sp
    return out


def _stage_atoms(mod: Path) -> dict[str, dict]:
    import client_stage_lib as S
    index = S.build_stage_index(mod)
    out: dict[str, dict] = {}
    for stage in index.get("stages") or []:
        for atom in stage.get("atoms") or []:
            out[str(atom.get("id") or "")] = {
                **atom,
                "stage": str(stage.get("id") or ""),
                "fp": str(atom.get("fp") or ""),
            }
    return out


def _stage_contract_hash(mod: Path) -> str:
    """blueprint stage 契约块 hash；用于 assertions 新鲜度。"""
    h = hashlib.sha256()
    for path in sorted((mod / "blueprint/client/stages").glob("spec_stage_*.md")):
        h.update(path.name.encode("utf-8"))
        h.update(path.read_bytes())
    return h.hexdigest()


def _spec_stage_hash(mod: Path) -> str:
    h = hashlib.sha256()
    for path in sorted((mod / "brief/stages").glob("spec_stage_*.md")):
        h.update(path.name.encode("utf-8"))
        h.update(path.read_bytes())
    return h.hexdigest()


def _parse_date(value: Any) -> date | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None


# ---------------------------------------------------------------- shape

def validate_shapes(art: dict, phase: str = "design") -> list[dict]:
    gaps: list[dict] = []
    cs = art.get("change_set") or {}
    scope = art.get("scope") or {}
    plan = art.get("plan") or {}
    waivers = art.get("waivers") or {}

    if not cs:
        gaps.append(_gap("schema_missing_artifact", "缺 client_change_set.yaml", "change_set"))
    else:
        version = int(cs.get("version") or 0)
        if version not in (3, 4):
            gaps.append(_gap("schema_bad_version", "change_set version=%s，期望 3/4" % version, "change_set"))
        if phase == "code" and version < CHANGE_SET_VERSION:
            gaps.append(_gap("schema_outdated_version", "change_set v%s，code 阶段要求 v%s"
                             % (version, CHANGE_SET_VERSION), "change_set"))
        for field in ("module", "changes"):
            if field not in cs:
                gaps.append(_gap("schema_missing_field", "change_set 缺 %s" % field, "change_set"))
        if not isinstance(cs.get("changes"), list):
            gaps.append(_gap("schema_bad_type", "change_set.changes 不是 list", "change_set"))
        seen_ids: set[str] = set()
        for i, c in enumerate(cs.get("changes") or []):
            if not isinstance(c, dict):
                gaps.append(_gap("schema_bad_row", "change_set.changes[%d] 不是 object" % i, "change_set"))
                continue
            cid = str(c.get("change_id") or _change_id(c))
            if cid in seen_ids:
                gaps.append(_gap("id_duplicate", "change_id 重复: %s" % cid, "change_set"))
            seen_ids.add(cid)
            action = str(c.get("action") or "")
            change = str(c.get("change") or "")
            status = str(c.get("status") or "active")
            if action and action not in ACTIONS:
                gaps.append(_gap("schema_bad_enum", "change action=%s" % action, "change_set", cid))
            if change and change not in CHANGES:
                gaps.append(_gap("schema_bad_enum", "change kind=%s" % change, "change_set", cid))
            if status not in STATUSES:
                gaps.append(_gap("schema_bad_enum", "change status=%s" % status, "change_set", cid))
            if change and action and action not in _CHANGE_ACTIONS.get(change, set()):
                gaps.append(_gap("edge_action_mismatch",
                                 "change=%s 应对应 %s，实际 action=%s"
                                 % (change, "/".join(sorted(_CHANGE_ACTIONS.get(change, set()))), action),
                                 "change_set", cid))
            ref = c.get("target_ref")
            if phase == "code" and not isinstance(ref, dict):
                gaps.append(_gap("schema_missing_target_ref", "change 缺 target_ref", "change_set", cid))
            if isinstance(ref, dict):
                if not str(ref.get("symbol") or "").strip():
                    gaps.append(_gap("schema_missing_target_symbol", "target_ref 缺 symbol", "change_set", cid))
            if change and change not in ("no-change-baseline", "no-change-extension") and not _change_target(c).get("symbol"):
                gaps.append(_gap("schema_missing_target", "change 缺 target/target_ref", "change_set", cid))
            if str(c.get("merge_mode") or "") and str(c.get("merge_mode")) not in MERGE_MODES:
                gaps.append(_gap("schema_bad_enum", "merge_mode=%s" % c.get("merge_mode"), "change_set", cid))
        if phase == "code":
            for field in ("generated_at", "source"):
                if not cs.get(field):
                    gaps.append(_gap("schema_missing_field", "change_set 缺 %s" % field, "change_set"))

    if not scope:
        gaps.append(_gap("schema_missing_artifact", "缺 client_scope.yaml", "scope"))
    else:
        version = int(scope.get("version") or 0)
        if version not in (1, 2):
            gaps.append(_gap("schema_bad_version", "scope version=%s" % version, "scope"))
        if phase == "code" and version < SCOPE_VERSION:
            gaps.append(_gap("schema_outdated_version", "scope v%s，code 阶段要求 v%s"
                             % (version, SCOPE_VERSION), "scope"))
        for field in ("module", "features"):
            if field not in scope:
                gaps.append(_gap("schema_missing_field", "scope 缺 %s" % field, "scope"))
        if not isinstance(scope.get("features"), list):
            gaps.append(_gap("schema_bad_type", "scope.features 不是 list", "scope"))

    if phase == "code":
        if not plan:
            gaps.append(_gap("schema_missing_artifact", "缺 client_action_plan.json", "plan"))
        else:
            version = int(plan.get("version") or 0)
            if version < PLAN_VERSION:
                gaps.append(_gap("schema_outdated_version", "plan v%s，code 阶段要求 v%s"
                                 % (version, PLAN_VERSION), "plan"))
            if not plan.get("source"):
                gaps.append(_gap("schema_missing_field", "plan 缺 source", "plan"))
            for entry in plan.get("entries") or []:
                if not entry.get("source") and not entry.get("file"):
                    continue
                for symbol, sp in (entry.get("symbol_plans") or {}).items():
                    action = str(sp.get("action") or "")
                    if action and action not in ACTIONS:
                        gaps.append(_gap("schema_bad_enum", "plan action=%s" % action, "plan", symbol))
                    if action in ("edit", "create") and not _as_list(sp.get("how_union")):
                        gaps.append(_gap("schema_how_empty", "plan %s 缺 how_union" % symbol, "plan", symbol))

    if waivers and phase == "code":
        version = int(waivers.get("version") or 0)
        if version < WAIVERS_VERSION:
            gaps.append(_gap("schema_outdated_version", "waivers v%s，code 阶段要求 v%s"
                             % (version, WAIVERS_VERSION), "waivers"))
        if version >= 2:
            for w in waivers.get("waivers") or []:
                if not isinstance(w, dict):
                    gaps.append(_gap("schema_bad_row", "waiver 不是 object", "waivers"))
                    continue
                for field in ("id", "atom", "change_id", "file", "symbol", "status",
                              "scope", "reason", "owner", "expires", "follow_up"):
                    if not str(w.get(field) or "").strip():
                        gaps.append(_gap("schema_missing_field",
                                         "waiver %s 缺 %s" % (w.get("id") or w.get("symbol") or "-", field),
                                         "waivers", str(w.get("id") or "")))
    return gaps


# ---------------------------------------------------------------- edges

def validate_edges(mod: Path, art: dict, phase: str = "design") -> list[dict]:
    ident = L.identity(mod)
    atoms = _stage_atoms(mod)
    gaps: list[dict] = []
    cs = art.get("change_set") or {}
    scope = art.get("scope") or {}
    plan = art.get("plan") or {}
    waivers = art.get("waivers") or {}
    changes = [c for c in (cs.get("changes") or []) if isinstance(c, dict)]
    features = [f for f in (scope.get("features") or []) if isinstance(f, dict)]
    plan_symbols = _plan_symbols(plan)

    # stage atom / fp
    for c in changes:
        atom = str(c.get("atom") or "")
        if c.get("shared") or c.get("gap"):
            continue
        if not atom:
            gaps.append(_gap("edge_change_atom_missing", "change 缺 atom", "change_set", _change_id(c)))
            continue
        if atom not in atoms:
            gaps.append(_gap("edge_change_atom_unknown", "change atom 不存在: %s" % atom, "change_set", _change_id(c)))
        else:
            expected_stage = atoms[atom].get("stage") or ""
            expected_fp = atoms[atom].get("fp") or ""
            if c.get("stage") and c.get("stage") != expected_stage:
                gaps.append(_gap("edge_change_stage_mismatch",
                                 "%s stage=%s，索引=%s" % (atom, c.get("stage"), expected_stage),
                                 "change_set", _change_id(c)))
            if c.get("fp") and expected_fp and c.get("fp") != expected_fp:
                gaps.append(_gap("edge_change_fp_mismatch",
                                 "%s fp=%s，索引=%s" % (atom, c.get("fp"), expected_fp),
                                 "change_set", _change_id(c)))

    # change <-> scope
    change_by_key: dict[tuple, dict] = {}
    for c in changes:
        if c.get("shared") or c.get("gap"):
            continue
        target = _change_target(c)
        target["file"] = _normalize_file(target.get("file") or "", ident)
        key = (
            str(c.get("atom") or ""), str(c.get("stage") or ""), str(c.get("fp") or ""),
            str(c.get("target") or ""), str(c.get("action") or ""),
            str(c.get("change") or ""), str(c.get("status") or "active"),
        )
        change_by_key[key] = c
        if not target.get("symbol"):
            continue
        # scope can match either the full target text or the symbol
        candidates = [
            f for f in features
            if str(f.get("id") or "") == str(c.get("atom") or "")
            and (str(f.get("target") or "") == str(c.get("target") or "")
                 or str(f.get("target") or "") == target.get("symbol")
                 or str(f.get("new") or "") == str(c.get("target") or "")
                 or str(f.get("base") or "") == str(c.get("target") or ""))
        ]
        if not candidates:
            gaps.append(_gap("edge_change_scope_missing",
                             "%s %s 不在 scope" % (c.get("atom") or "-", target.get("symbol")),
                             "change_set", _change_id(c)))
            continue
        if not any(str(f.get("code_action") or "") == str(c.get("action") or "") for f in candidates):
            gaps.append(_gap("edge_action_conflict",
                             "%s %s action change_set=%s scope=%s"
                             % (c.get("atom") or "-", target.get("symbol"), c.get("action"),
                                [f.get("code_action") for f in candidates]),
                             "change_set", _change_id(c)))
    for f in features:
        key = _scope_key(f)
        if key not in change_by_key:
            # v1 scope may not carry stage/fp; try a looser match.
            loose = [
                c for c in changes
                if str(c.get("atom") or "") == str(f.get("id") or "")
                and str(c.get("target") or "") in (str(f.get("target") or ""), str(f.get("new") or ""), str(f.get("base") or ""))
            ]
            if not loose:
                gaps.append(_gap("edge_scope_change_missing",
                                 "scope %s %s 不在 change set" % (f.get("id") or "-", f.get("target") or "-"),
                                 "scope", str(f.get("id") or "")))

    # plan <-> change/scope
    if phase == "code" and plan:
        for c in changes:
            if c.get("shared") or c.get("gap"):
                continue
            target = _change_target(c)
            target["file"] = _normalize_file(target.get("file") or "", ident)
            symbol = target.get("symbol") or ""
            file = target.get("file") or ""
            if not symbol:
                continue
            if symbol.endswith(".xml") or "fgui" in symbol.lower() or symbol.startswith("ui://"):
                continue
            sp = plan_symbols.get((file, symbol)) if file else None
            if sp is None:
                # plan may key by file or by symbol without file
                sp = next((v for (f, s), v in plan_symbols.items()
                           if s == symbol and (not file or f == file or f.endswith(file))), None)
            if sp is None:
                gaps.append(_gap("edge_plan_missing_symbol",
                                 "%s %s 不在 action plan" % (c.get("atom") or "-", symbol),
                                 "plan", _change_id(c)))
                continue
            if str(sp.get("action") or "") != str(c.get("action") or ""):
                gaps.append(_gap("edge_plan_action_conflict",
                                 "%s %s plan=%s change_set=%s"
                                 % (c.get("atom") or "-", symbol, sp.get("action"), c.get("action")),
                                 "plan", _change_id(c)))
        # plan entries must have provenance
        for (file, symbol), sp in plan_symbols.items():
            if not sp.get("atoms") and not sp.get("docs"):
                gaps.append(_gap("edge_plan_orphan", "%s#%s 无 atom/docs 来源" % (file, symbol), "plan", symbol))

    # waivers
    if phase == "code" and waivers:
        seen_waivers: set[tuple] = set()
        today = date.today()
        change_symbols = set()
        for c in changes:
            t = _change_target(c)
            t["file"] = _normalize_file(t.get("file") or "", ident)
            if t.get("symbol"):
                change_symbols.add((t.get("file") or "", t["symbol"]))
        for w in waivers.get("waivers") or []:
            if not isinstance(w, dict):
                continue
            wid = str(w.get("id") or "")
            file = _normalize_file(str(w.get("file") or ""), ident)
            symbol = str(w.get("symbol") or "")
            key = (file, symbol)
            if key in seen_waivers:
                gaps.append(_gap("edge_waiver_duplicate", "waiver 重复: %s#%s" % key, "waivers", wid))
            seen_waivers.add(key)
            if str(w.get("status") or "") not in ("blocked", "partial"):
                gaps.append(_gap("edge_waiver_status_invalid",
                                 "waiver %s status=%s" % (wid or key, w.get("status")), "waivers", wid))
            expires = _parse_date(w.get("expires"))
            if not expires:
                gaps.append(_gap("edge_waiver_expires_missing",
                                 "waiver %s 缺合法 expires" % (wid or key), "waivers", wid))
            elif expires < today:
                gaps.append(_gap("edge_waiver_expired",
                                 "waiver %s 已过期 %s" % (wid or key, expires), "waivers", wid))
            if key not in change_symbols:
                gaps.append(_gap("edge_waiver_target_missing",
                                 "waiver %s#%s 不在 change set" % key, "waivers", wid))
            change_id = str(w.get("change_id") or "")
            if change_id and change_id not in {str(c.get("change_id") or "") for c in changes}:
                gaps.append(_gap("edge_waiver_change_missing",
                                 "waiver %s change_id=%s 不在 change set" % (wid or key, change_id),
                                 "waivers", wid))
            if not str(w.get("owner") or "").strip():
                gaps.append(_gap("edge_waiver_owner_missing", "waiver %s 缺 owner" % (wid or key), "waivers", wid))
    return gaps


# ---------------------------------------------------------------- freshness / identity

def validate_freshness(mod: Path, art: dict, phase: str = "design") -> list[dict]:
    gaps: list[dict] = []
    cs = art.get("change_set") or {}
    plan = art.get("plan") or {}
    files = art.get("files") or {}

    source = cs.get("source") or {}
    if phase == "code" and source:
        checks = {
            "spec_stage_sha256": _spec_stage_hash(mod),
            "design_stage_sha256": _stage_contract_hash(mod),
            "baseline_index_sha256": (art.get("files") or {}).get("baseline_index", ""),
        }
        for key, actual in checks.items():
            if source.get(key) and actual and source[key] != actual:
                gaps.append(_gap("stale_change_set",
                                 "change_set.source.%s 与当前输入不一致" % key, "change_set"))
    if phase == "code" and not source:
        gaps.append(_gap("stale_change_set", "change set 缺 source hash，无法判断新鲜度", "change_set"))

    psource = plan.get("source") or {}
    if phase == "code" and plan:
        expected = {
            "change_set_sha256": stable_sha256(art.get("paths", {}).get("change_set") or Path("")),
            "scope_sha256": stable_sha256(art.get("paths", {}).get("scope") or Path("")),
            "snapshot_sha256": stable_sha256(art.get("paths", {}).get("snapshot") or Path("")),
            "baseline_index_sha256": stable_sha256(art.get("paths", {}).get("baseline_index") or Path("")),
        }
        for key, actual in expected.items():
            if psource.get(key) and actual and psource[key] != actual:
                gaps.append(_gap("stale_plan", "plan.source.%s 与当前产物不一致" % key, "plan"))
        if not psource:
            gaps.append(_gap("stale_plan", "plan 缺 source hash", "plan"))

    # identity
    ident = L.identity(mod)
    expected_module = str(ident.get("game_id") or mod.name)
    for name, data in (("change_set", cs), ("scope", art.get("scope") or {}),
                       ("plan", plan)):
        if not data:
            continue
        module = str(data.get("module") or "")
        if module and module not in (mod.name, expected_module):
            gaps.append(_gap("identity_module_mismatch",
                             "%s.module=%s，期望 %s/%s" % (name, module, mod.name, expected_module),
                             name))
        rid = str(data.get("client_res_id") or "")
        if rid and ident.get("client_res_id") and rid != str(ident.get("client_res_id")):
            gaps.append(_gap("identity_client_res_mismatch",
                             "%s.client_res_id=%s，期望 %s"
                             % (name, rid, ident.get("client_res_id")), name))
    return gaps


def validate_artifacts(mod: Path, phase: str = "design") -> tuple[list[dict], dict]:
    art = load_artifacts(mod)
    gaps: list[dict] = []
    gaps.extend(validate_shapes(art, phase))
    gaps.extend(validate_edges(mod, art, phase))
    gaps.extend(validate_freshness(mod, art, phase))
    stats = {
        "changes": len((art.get("change_set") or {}).get("changes") or []),
        "scope_features": len((art.get("scope") or {}).get("features") or []),
        "assertions": len((art.get("assertions") or {}).get("assertions") or []),
        "plan_entries": len((art.get("plan") or {}).get("entries") or []),
        "waivers": len((art.get("waivers") or {}).get("waivers") or []),
        "gaps": len(gaps),
    }
    return gaps, stats

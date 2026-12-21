#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-knowledge-resolve
# @layer: tool
# @stage: dd
# @profile: -
# @purpose: 客户端知识库平级解析、能力目录合并、baseline 清单与 kb-sync 完成校验
# @owners: tools

"""客户端知识库解析器。

平级目录：
  <knowledge>/frameworks/client/<profile>/
    10001/   基础框架
    42320/   杭州基座（extends 10001）

逻辑域一一对应（当前 27 张基础卡）；物理卡按需存在；未建卡自动继承父层。
知识库只描述规范/方法/流程/功能说明/编码规范，不写代码、不写 AT-ST-*/FP-ST-*/SPEC-* 需求编号。

子命令：
  resolve       解析层链/固定域集/能力目录，写 resolved.yaml、manifest.json、
                knowledge_check.md/json
  verify-done   校验 3-design/runtime/knowledge/.kb-sync.done 仍与当前输入一致
  lookup        查询某文件/符号的归属（baseline / extension / absent）
  info          打印层链与摘要
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "client"))
import client_scope_lib as L  # noqa: E402
import profile_yaml  # noqa: E402

RELATIONS = ("inherit", "override", "extend", "add", "unused")
CODE_ACTIONS = ("no-change", "edit", "create", "delete", "none")
# 基础层固定卡集大小的缺省值；实际以基础层 kb.yaml 的 expected_domains 为准。
EXPECTED_DOMAINS = 27
DEFAULT_KB = "xc/knowledge"
DEFAULT_CLIENT_ROOT = "xcodeDev/game/client"
RE_SECTION = re.compile(r"^§")
RE_ATOM = re.compile(r"\b(?:AT|FP)-ST-\d+-\d+\b")
RE_SPEC = re.compile(r"\bSPEC-\d[\w.-]*\b")


# ---------------------------------------------------------------- io

def _yaml(path: Path) -> dict:
    if yaml is None or not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig", errors="replace"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _dump(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120)
    path.write_text(text, encoding="utf-8", newline="\n")


def _sha(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _file_sha(path: Path) -> str:
    return _sha(path.read_text(encoding="utf-8-sig", errors="replace"))


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


# ---------------------------------------------------------------- paths

def paths(mod: Path) -> dict:
    design = mod / "3-design"
    runtime = design / "runtime"
    return {
        "module": mod,
        "design": design,
        "runtime": runtime,
        "knowledge": runtime / "knowledge",
        "resolved": runtime / "knowledge" / "resolved.yaml",
        "manifest": runtime / "knowledge" / "manifest.json",
        "check_md": runtime / "knowledge" / "knowledge_check.md",
        "check_json": runtime / "knowledge" / "knowledge_check.json",
        "done": runtime / "knowledge" / ".kb-sync.done",
        "baseline_index": runtime / "client_baseline_index.json",
    }


def knowledge_family(mod: Path) -> Path:
    change = L.read_yaml(L.change_path(mod))
    project = change.get("project_info") or {}
    raw = str(project.get("knowledge_root_path") or "").strip()
    profile = str(change.get("project_profile") or "").strip()
    if not raw and profile:
        prof = L.read_yaml(L.repo_root() / "xc/profiles" / profile / "profile.yaml")
        common = prof.get("common") or {}
        raw = str(common.get("knowledge_root") or "").strip()
    raw = raw or DEFAULT_KB
    root = Path(raw)
    if not root.is_absolute():
        root = L.repo_root() / root
    return root / "frameworks" / "client" / profile


def _resolve_client_root(raw: str) -> Path:
    import sys
    common = Path(__file__).resolve().parent
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import resolve_workspace_path
    path = Path(raw)
    return path if path.is_absolute() else resolve_workspace_path(raw)


def _client_root(ident: dict) -> Path:
    root = Path(ident.get("client_code_root") or DEFAULT_CLIENT_ROOT)
    if not root.is_absolute():
        root = _resolve_client_root(str(root))
    return root


# ---------------------------------------------------------------- layers

def _cap_id(rel: str) -> str:
    parts = [p for p in re.split(r"[/_-]+", rel[:-3] if rel.endswith(".md") else rel) if p and p != "fw"]
    dedup: list[str] = []
    for part in parts:
        if not dedup or dedup[-1] != part:
            dedup.append(part)
    return "CAP-" + "-".join(x.upper() for x in dedup)


def _normalise_cap(raw: dict, layer: str, layer_dir: Path, parent_caps: dict[str, dict]) -> dict:
    cap = dict(raw or {})
    cap["id"] = str(cap.get("id") or "").strip()
    cap["relation"] = str(cap.get("relation") or "inherit").strip()
    cap["parent"] = str(cap.get("parent") or "").strip() or None
    cap["name"] = str(cap.get("name") or cap["id"]).strip()
    cap["description"] = str(cap.get("description") or "").strip()
    cap["code_action"] = str(cap.get("code_action") or "no-change").strip()
    cap["layer"] = layer
    cap["layer_dir"] = str(layer_dir)
    local = str(cap.get("local_card") or "").strip()
    if not local and cap["relation"] in ("add", "override", "extend"):
        local = str(cap.get("card") or "").strip()
    cap["local_card"] = local or None
    cap["card"] = str(cap.get("card") or local or "").strip() or None
    for key in ("baseline_card", "baseline_section", "baseline_code", "baseline_range",
                "delta_section", "delta_code", "delta_range", "delta_members", "guard"):
        if key in cap and isinstance(cap[key], str):
            cap[key] = cap[key].strip()
    # 物理卡存在性
    card_path = None
    if cap["local_card"]:
        candidate = layer_dir / cap["local_card"]
        if candidate.is_file():
            card_path = candidate
    cap["local_card_path"] = str(card_path) if card_path else None
    cap["hash"] = capability_hash(cap)
    parent = parent_caps.get(cap["parent"]) if cap.get("parent") else None
    cap["parent_hash_at_load"] = parent.get("hash") if parent else None
    declared = str(cap.get("parent_hash") or "").strip()
    cap["declared_parent_hash"] = declared or None
    # 不在解析时自动填 parent_hash；否则永远检测不到父层漂移。
    cap["parent_hash"] = declared or None
    return cap


def capability_hash(cap: dict) -> str:
    payload = {
        "id": cap.get("id", ""),
        "name": cap.get("name", ""),
        "description": cap.get("description", ""),
        "card": cap.get("card") or cap.get("local_card") or "",
        "section": cap.get("delta_section") or cap.get("section") or "",
        "relation": cap.get("relation", ""),
        "baseline_card": cap.get("baseline_card", ""),
        "baseline_section": cap.get("baseline_section", ""),
        "baseline_code": cap.get("baseline_code", ""),
        "baseline_range": cap.get("baseline_range", ""),
        "delta_code": cap.get("delta_code", ""),
        "delta_range": cap.get("delta_range", ""),
        "delta_members": cap.get("delta_members", []),
        "guard": cap.get("guard", ""),
        "code_action": cap.get("code_action", ""),
    }
    return _sha(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def _derive_caps(layer_dir: Path, layer: str, kb: dict, parent_caps: dict[str, dict],
                 parent_domains: set[str]) -> list[dict]:
    caps: list[dict] = []
    overrides = [str(x).strip() for x in (kb.get("overrides") or []) if str(x).strip()]
    cards = [str(x).strip() for x in (kb.get("cards") or []) if str(x).strip()]
    for rel in overrides:
        if rel == "client-delta.md":
            continue
        cid = _cap_id(rel)
        caps.append({
            "id": cid, "relation": "override", "parent": cid,
            "name": rel, "description": "",
            "baseline_card": rel, "local_card": rel, "code_action": "no-change",
        })
    for rel in cards:
        if rel == "client-delta.md":
            continue
        if rel in overrides:
            continue
        cid = _cap_id(rel)
        caps.append({
            "id": cid, "relation": "add" if rel not in parent_domains else "override",
            "parent": cid if rel in parent_domains else None,
            "name": rel, "description": "",
            "baseline_card": rel if rel in parent_domains else None,
            "local_card": rel, "code_action": "no-change",
        })
    return [_normalise_cap(c, layer, layer_dir, parent_caps) for c in caps]


def _load_layer_caps(layer_dir: Path, layer: str, kb: dict,
                     parent_caps: dict[str, dict], parent_domains: set[str]) -> list[dict]:
    data = _yaml(layer_dir / "capability.yaml")
    raw_caps = data.get("capabilities") if isinstance(data, dict) else None
    if not raw_caps:
        return _derive_caps(layer_dir, layer, kb, parent_caps, parent_domains)
    return [_normalise_cap(c, layer, layer_dir, parent_caps) for c in raw_caps if isinstance(c, dict)]


def _layer_chain(kb_family: Path, game_id: str, fallback_id: str = "") -> tuple[list[dict], list[dict]]:
    frameworks = _yaml(kb_family / "frameworks.yaml")
    templates = frameworks.get("templates") or {}
    default_id = str(frameworks.get("default_template_id") or "10001").strip()
    chain: list[dict] = []
    seen: set[str] = set()
    # 当前架构：扩展代码全部在基座 assets/<client_res_id> 内，知识库只保留基座层。
    # 没有独立 game 层时，从模板链的基座层开始解析。
    current = game_id if (kb_family / game_id / "kb.yaml").is_file() else (fallback_id or game_id)
    while current:
        if current in seen:
            raise ValueError("extends cycle at %s" % current)
        seen.add(current)
        layer_dir = kb_family / current
        kb = _yaml(layer_dir / "kb.yaml")
        if not layer_dir.is_dir():
            raise ValueError("knowledge layer not found: %s" % layer_dir)
        extends = str(kb.get("extends") or "").strip()
        if not extends:
            meta = templates.get(current) or {}
            extends = str(meta.get("extends") or "").strip()
        chain.append({
            "template_id": current,
            "dir": layer_dir,
            "kb": kb,
            "extends": extends or None,
            "name": str(kb.get("name") or (templates.get(current) or {}).get("name") or current),
        })
        current = extends
        if not current:
            break
    if not chain:
        raise ValueError("empty knowledge chain")
    # 检查链末是 default/root
    if chain[-1]["template_id"] not in (default_id, "10001"):
        raise ValueError("knowledge chain root is %s, expected %s" % (chain[-1]["template_id"], default_id))
    return list(reversed(chain)), chain


def _logical_domains(root_dir: Path) -> list[str]:
    out = []
    for path in sorted(root_dir.rglob("*.md")):
        rel = path.relative_to(root_dir).as_posix()
        if path.name in ("kb.yaml", "capability.yaml", "capability_accept.yaml"):
            continue
        if rel == "client-delta.md":
            continue
        out.append(rel)
    return out


def _merge_caps(layers: list[dict]) -> tuple[list[dict], list[dict]]:
    """layers: root-first。返回 (resolved_caps, gaps)。"""
    gaps: list[dict] = []
    resolved: dict[str, dict] = {}
    # root
    root = layers[0]
    root_caps = _load_layer_caps(root["dir"], root["template_id"], root["kb"], {}, set())
    for cap in root_caps:
        cap["owner_layer"] = root["template_id"]
        cap["owner_relation"] = cap["relation"]
        cap["inherited_by"] = []
        resolved[cap["id"]] = cap
    for layer in layers[1:]:
        parent_view = dict(resolved)
        parent_domains = set(root["kb"].get("overrides") or []) | set(root["kb"].get("cards") or [])
        # parent domains 取直接父层物理卡
        parent_dir = layer["dir"].parent / str(layer["extends"])
        parent_domains = {p.relative_to(parent_dir).as_posix() for p in parent_dir.rglob("*.md")}
        child_caps = _load_layer_caps(layer["dir"], layer["template_id"], layer["kb"],
                                      parent_view, parent_domains)
        child_ids = {c["id"] for c in child_caps}
        for cid, cap in parent_view.items():
            if cid in child_ids:
                continue
            inherited = dict(cap)
            inherited["inherited_by"] = list(cap.get("inherited_by") or []) + [layer["template_id"]]
            inherited["view_relation"] = "inherit"
            resolved[cid] = inherited
        for cap in child_caps:
            if not cap["id"]:
                gaps.append({"kind": "capability_id_missing", "detail": str(layer["dir"])})
                continue
            if cap["id"] in resolved and resolved[cap["id"]]["owner_layer"] == layer["template_id"]:
                gaps.append({"kind": "capability_duplicate", "detail": cap["id"]})
            if cap["relation"] not in RELATIONS:
                gaps.append({"kind": "capability_bad_relation",
                             "detail": "%s: %s" % (cap["id"], cap["relation"])})
            if cap["relation"] in ("override", "extend", "inherit") and not cap.get("parent"):
                gaps.append({"kind": "capability_parent_missing", "detail": cap["id"]})
            if cap.get("parent") and cap["parent"] not in resolved:
                gaps.append({"kind": "capability_parent_unknown",
                             "detail": "%s -> %s" % (cap["id"], cap["parent"])})
            cap["owner_layer"] = layer["template_id"]
            cap["owner_relation"] = cap["relation"]
            cap["view_relation"] = cap["relation"]
            cap["inherited_by"] = list(cap.get("inherited_by") or [])
            resolved[cap["id"]] = cap
    # 清理临时字段
    out = []
    for cap in resolved.values():
        cap.pop("layer_dir", None)
        if "view_relation" not in cap:
            cap["view_relation"] = cap.get("owner_relation", cap.get("relation"))
        out.append(cap)
    out.sort(key=lambda c: c["id"])
    return out, gaps


def _resolve_domains(layers: list[dict], domains: list[str]) -> tuple[list[dict], list[dict], list[str]]:
    gaps: list[dict] = []
    rows = []
    baseline_paths: list[str] = []
    for rel in domains:
        owner = None
        card = None
        relation = "inherit"
        for layer in reversed(layers):
            candidate = layer["dir"] / rel
            if candidate.is_file():
                owner = layer["template_id"]
                card = candidate
                overrides = [str(x).strip() for x in (layer["kb"].get("overrides") or [])]
                cards = [str(x).strip() for x in (layer["kb"].get("cards") or [])]
                relation = "override" if rel in overrides else ("add" if rel in cards else "override")
                break
        if not card:
            gaps.append({"kind": "domain_unresolved", "detail": rel})
            continue
        rows.append({
            "path": rel,
            "owner": owner,
            "relation": relation,
            "card": str(card),
        })
        if owner == layers[0]["template_id"] and not any(
                (layer["dir"] / rel).is_file() for layer in layers[1:]):
            baseline_paths.append(str(card))
    return rows, gaps, baseline_paths


def _delta_cards(layers: list[dict]) -> list[dict]:
    out = []
    game = layers[-1]
    for rel in [str(x).strip() for x in (game["kb"].get("cards") or [])] + \
               [str(x).strip() for x in (game["kb"].get("overrides") or [])]:
        if not rel:
            continue
        path = game["dir"] / rel
        if path.is_file() and rel not in [x["path"] for x in out]:
            out.append({"path": rel, "file": str(path), "layer": game["template_id"]})
    return out


def _read_order(layers: list[dict], domain_rows: list[dict], delta_cards: list[dict]) -> list[str]:
    """基线卡按父→子，增量卡最后；路径相对知识库族根，便于注入 Agent。"""
    family = Path(layers[-1]["dir"]).parent
    order = []
    seen = set()

    def add(path: Path) -> None:
        rel = path.relative_to(family).as_posix()
        if rel not in seen:
            seen.add(rel)
            order.append(rel)

    for layer in layers:
        for row in domain_rows:
            card = Path(row["card"])
            if layer["dir"] in card.parents or card == layer["dir"] / row["path"]:
                add(card)
    for item in delta_cards:
        add(Path(item["file"]))
    return order


def _kb_files(kb_family: Path, game_id: str, baseline_id: str = "") -> list[Path]:
    out = []
    templates = (_yaml(kb_family / "frameworks.yaml").get("templates") or {})
    layers = list(templates.keys())
    for layer in (game_id, baseline_id):
        if layer and (kb_family / layer).is_dir() and layer not in layers:
            layers.append(layer)
    for layer in layers:
        base = kb_family / layer
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_file() and path.suffix in (".md", ".yaml"):
                out.append(path)
    return sorted(set(out))


def _requirement_leaks(kb_family: Path, game_id: str, baseline_id: str = "") -> list[dict]:
    gaps = []
    for path in _kb_files(kb_family, game_id, baseline_id):
        for no, line in enumerate(_read_text(path).splitlines(), 1):
            if "需求编号" in line or "AT-ST-*" in line or "FP-ST-*" in line or "SPEC-*" in line:
                continue
            for match in list(RE_ATOM.finditer(line)) + list(RE_SPEC.finditer(line)):
                gaps.append({"kind": "kb_requirement_id_leak",
                             "detail": "%s:%d %s" % (path, no, match.group(0))})
    return gaps


# 知识库只写规范/流程/功能说明；代码块占比过高说明又变成代码镜像了。只报告，不阻断。
KB_CODE_HEAVY_RATIO = 0.60
KB_CODE_MIN_BYTES = 2048
_RE_FENCE = re.compile(r"^\s*(```|~~~)")


def _code_ratio(path: Path) -> tuple[int, int, float]:
    text = _read_text(path)
    total = len(text)
    if not total:
        return 0, 0, 0.0
    inside = False
    code = 0
    for line in text.splitlines(keepends=True):
        if _RE_FENCE.match(line):
            inside = not inside
            continue
        if inside:
            code += len(line)
    return code, total, code / total


def _code_heavy(kb_family: Path, game_id: str, baseline_id: str = "") -> list[dict]:
    """列出代码块占比过高的知识卡（report-only）。"""
    out = []
    for path in _kb_files(kb_family, game_id, baseline_id):
        if path.suffix != ".md":
            continue
        code, total, ratio = _code_ratio(path)
        if total < KB_CODE_MIN_BYTES or ratio < KB_CODE_HEAVY_RATIO:
            continue
        out.append({
            "kind": "kb_code_heavy",
            "detail": "%s: %d%% 代码块（%.1fKB/%dKB）"
                      % (path, round(ratio * 100), code / 1024, total / 1024),
            "path": str(path),
            "ratio": round(ratio, 3),
        })
    return out


def _capability_gaps(caps: list[dict]) -> list[dict]:
    gaps = []
    for cap in caps:
        cid = cap.get("id", "")
        if not re.fullmatch(r"CAP-[A-Z0-9-]+", cid or ""):
            gaps.append({"kind": "capability_bad_id", "detail": cid})
        relation = cap.get("relation")
        action = cap.get("code_action")
        if action not in CODE_ACTIONS:
            gaps.append({"kind": "capability_bad_code_action", "detail": "%s: %s" % (cid, action)})
        if relation == "inherit":
            if cap.get("local_card"):
                gaps.append({"kind": "capability_inherit_local_card",
                             "detail": "%s: %s" % (cid, cap.get("local_card"))})
        elif relation in ("override", "extend", "add"):
            if not cap.get("local_card_path"):
                gaps.append({"kind": "capability_local_card_missing",
                             "detail": "%s: %s" % (cid, cap.get("local_card"))})
        if relation == "unused" and action not in ("none", "no-change"):
            gaps.append({"kind": "capability_unused_action", "detail": "%s: %s" % (cid, action)})
    return gaps


# ---------------------------------------------------------------- current source index

def _ref_parts(ref: str) -> tuple[str, str, str]:
    """`assets/42320#script/a.ts#Class.method` or `assets/42320/script/a.ts#Class.method`."""
    ref = str(ref or "").strip()
    if "#" not in ref:
        return "", "", ""
    first, rest = ref.split("#", 1)
    if "/" in first and not first.endswith(".ts") and not first.endswith(".tsx"):
        # assets/42320#script/a.ts#Sym
        file = first + "/" + rest.split("#", 1)[0] if "#" in rest else first
        symbol = rest.split("#", 1)[1] if "#" in rest else ""
    else:
        file = first
        symbol = rest
    symbol = symbol.split("#", 1)[0]
    class_name, name = "", symbol
    if "." in symbol:
        class_name, name = symbol.rsplit(".", 1)
    return file, name, class_name


def _ref_exists(index: dict, ref: str) -> bool:
    file, name, cls = _ref_parts(ref)
    for hit in (index.get("symbols") or {}).get(name, []):
        if file and hit.get("file") != file:
            continue
        if cls and hit.get("class") != cls:
            continue
        return True
    return False


def _build_current_index(ident: dict, client_root: Path) -> dict:
    prefix = ident.get("client_bundle") or ("assets/%s" % ident.get("client_res_id"))
    files = L.worktree_list_ts(client_root, prefix, excludes=("node_modules", "library", "temp"))
    parsed = [L.parse_ts(_read_text(client_root / rel), rel) for rel in files]
    return L.build_index(parsed, ident, {
        "mode": "worktree", "ref": "worktree", "root": str(client_root),
        "prefix": prefix, "dirty": L.is_dirty(client_root, prefix),
        "baseline_game_id": ident.get("baseline_game_id"),
    })


def _capability_symbols(caps: list[dict], baseline: dict, current: dict) -> list[dict]:
    out = []
    for cap in caps:
        for role in ("baseline_code", "delta_code"):
            refs = cap.get(role) or []
            if isinstance(refs, str):
                refs = [refs]
            for ref in refs:
                file, name, cls = _ref_parts(ref)
                in_base = _ref_exists(baseline, ref)
                in_cur = _ref_exists(current, ref)
                owner = "baseline" if in_base else ("extension" if in_cur else "missing")
                out.append({
                    "capability": cap.get("id"),
                    "role": role,
                    "ref": ref,
                    "file": file,
                    "symbol": name,
                    "class": cls,
                    "owner": owner,
                    "present": in_cur,
                })
    return out


def _build_inventory(mod: Path, ident: dict, caps: list[dict]) -> tuple[dict, list[dict]]:
    p = paths(mod)
    baseline = L.read_json(p["baseline_index"])
    gaps: list[dict] = []
    if not baseline:
        gaps.append({"kind": "baseline_index_missing", "detail": str(p["baseline_index"])})
        baseline = {"symbols": {}, "files": {}}
    client_root = _client_root(ident)
    current = _build_current_index(ident, client_root)
    cap_syms = _capability_symbols(caps, baseline, current)
    for item in cap_syms:
        if item["role"] == "delta_code" and not item["present"]:
            gaps.append({"kind": "stale_extension_symbol",
                         "detail": "%s: %s" % (item["capability"], item["ref"])})
        if item["role"] == "baseline_code" and not item["present"]:
            gaps.append({"kind": "baseline_symbol_missing",
                         "detail": "%s: %s" % (item["capability"], item["ref"])})
    # 扩展顶层符号：当前有、基线无
    extension_symbols = []
    top_kinds = {"class", "enum", "interface", "const"}
    for name, hits in (current.get("symbols") or {}).items():
        for hit in hits:
            if hit.get("kind") not in top_kinds:
                continue
            base_hits = (baseline.get("symbols") or {}).get(name) or []
            if any(b.get("file") == hit.get("file") for b in base_hits):
                continue
            extension_symbols.append({
                "symbol": name, "file": hit.get("file"), "kind": hit.get("kind"),
            })
    extension_symbols.sort(key=lambda x: (x["file"], x["symbol"]))
    inventory = {
        "version": 1,
        "module": ident.get("game_id"),
        "identity": {
            "game_key": ident.get("game_key"),
            "game_id": ident.get("game_id"),
            "play_key": ident.get("play_key"),
            "client_res_id": ident.get("client_res_id"),
            "baseline_game_id": ident.get("baseline_game_id"),
            "baseline_ref": (baseline.get("source") or {}).get("ref")
            or ident.get("baseline_client_ref") or "",
        },
        "baseline_index": str(p["baseline_index"]),
        "current_source": current.get("source"),
        "summary": {
            "baseline_symbols": len(baseline.get("symbols") or {}),
            "current_symbols": len(current.get("symbols") or {}),
            "extension_top_symbols": len(extension_symbols),
            "capability_refs": len(cap_syms),
            "missing_capability_refs": len([x for x in cap_syms if not x["present"]]),
        },
        "capability_symbols": cap_syms,
        "extension_symbols": extension_symbols,
    }
    return inventory, gaps


# ---------------------------------------------------------------- resolve

def _contract_info() -> tuple[dict, str]:
    """当前 profile 的符号契约（展开后）与 hash；缺失返回空。"""
    root = profile_yaml.repo_root()
    profile = profile_yaml.project_profile(root)
    path = profile_yaml.contract_path(root, profile)
    if not path.is_file():
        return {}, ""
    try:
        doc = profile_yaml.expand_contract(root, profile)
    except Exception:  # noqa: BLE001
        doc = {}
    return {
        "path": str(path),
        "sha256": _file_sha(path),
        "client": doc.get("client") or {},
    }, _file_sha(path)


def resolve(mod: Path, strict: bool = False) -> tuple[dict, list[dict]]:
    ident = L.identity(mod)
    game_id = ident["game_id"]
    baseline_id = ident["baseline_game_id"]
    kb_family = knowledge_family(mod)
    layers_root_first, layers_game_first = _layer_chain(kb_family, game_id, baseline_id)
    if baseline_id not in [layer["template_id"] for layer in layers_root_first]:
        raise ValueError("baseline_game_id %s not in extends chain %s"
                         % (baseline_id, [layer["template_id"] for layer in layers_root_first]))
    root = layers_root_first[0]
    domains = _logical_domains(root["dir"])
    try:
        expected_domains = int((root.get("kb") or {}).get("expected_domains") or EXPECTED_DOMAINS)
    except (TypeError, ValueError):
        expected_domains = EXPECTED_DOMAINS
    caps, cap_gaps = _merge_caps(layers_root_first)
    domain_rows, domain_gaps, _ = _resolve_domains(layers_root_first, domains)
    delta_cards = _delta_cards(layers_root_first)
    read_order = _read_order(layers_root_first, domain_rows, delta_cards)
    inventory, inv_gaps = _build_inventory(mod, ident, caps)
    leaks = _requirement_leaks(kb_family, game_id, baseline_id)
    warnings = _code_heavy(kb_family, game_id, baseline_id)
    gaps = cap_gaps + domain_gaps + inv_gaps + leaks
    gaps += _capability_gaps(caps)
    cap_cards = set()
    for cap in caps:
        for key in ("local_card", "baseline_card"):
            if cap.get(key):
                cap_cards.add(str(cap[key]))
    for rel in domains:
        if rel not in cap_cards:
            gaps.append({"kind": "domain_without_capability", "detail": rel})
    if game_id != baseline_id and not any(d["path"] == "client-delta.md" for d in delta_cards):
        gaps.append({"kind": "game_card_missing",
                     "detail": "%s/client-delta.md" % layers_root_first[-1]["dir"]})
    if len(domains) != expected_domains:
        gaps.append({"kind": "domain_count_mismatch",
                     "detail": "%d != %d" % (len(domains), expected_domains)})
    # 文件/哈希
    p = paths(mod)
    contract, contract_hash = _contract_info()
    kb_hashes = {str(path): _file_sha(path) for path in _kb_files(kb_family, game_id)}
    result = {
        "version": 1,
        "module": game_id,
        "identity": ident,
        "knowledge_family": str(kb_family),
        "contract": contract,
        "contract_hash": contract_hash,
        "inventory": inventory,
        "layers": [
            {"template_id": layer["template_id"], "dir": str(layer["dir"]), "name": layer["name"],
             "extends": layer["extends"]}
            for layer in layers_game_first
        ],
        "domains": domain_rows,
        "extra_cards": delta_cards,
        "read_order": read_order,
        "capabilities": caps,
        "warnings": warnings,
        "summary": {
            "layers": len(layers_root_first),
            "domains": len(domains),
            "expected_domains": expected_domains,
            "capabilities": len(caps),
            "delta_cards": len(delta_cards),
            "kb_files": len(kb_hashes),
            "gaps": len(gaps),
        },
    }
    manifest = {
        "version": 1,
        "module": game_id,
        "identity": {k: ident.get(k) for k in (
            "game_key", "game_id", "play_key", "client_res_id",
            "baseline_game_id", "baseline_label", "bundle_relation")},
        "layers": result["layers"],
        "domains": [{"path": r["path"], "owner": r["owner"], "relation": r["relation"],
                     "card": r["card"]} for r in domain_rows],
        "extra_cards": delta_cards,
        "read_order": read_order,
        "capabilities": [{k: c.get(k) for k in (
            "id", "relation", "view_relation", "owner_layer", "owner_relation",
            "parent", "parent_hash", "name", "description", "local_card",
            "delta_section", "baseline_code", "delta_code", "guard", "code_action")}
            for c in caps],
        "contract": contract,
        "gaps": gaps,
    }
    result["kb_hashes"] = kb_hashes
    _dump(p["resolved"], {k: v for k, v in result.items()
                          if k not in ("kb_hashes", "inventory")})
    L.write_json(p["manifest"], manifest)
    _write_check(p, gaps, result)
    return result, gaps


def _write_check(p: dict, gaps: list[dict], result: dict) -> None:
    lines = ["# 客户端知识库解析检查", ""]
    lines.append("- 模块: `%s`" % result["module"])
    lines.append("- 知识库: `%s`" % result["knowledge_family"])
    lines.append("- 层链: " + " → ".join(layer["template_id"] for layer in reversed(result["layers"])))
    lines.append("- 域: %d（期望 %d）" % (
        result["summary"]["domains"],
        result["summary"].get("expected_domains") or EXPECTED_DOMAINS))
    lines.append("- 能力: %d" % result["summary"]["capabilities"])
    lines.append("- 结论: " + ("通过" if not gaps else "存在缺口"))
    lines.append("- 缺口数: %d" % len(gaps))
    lines += ["", "## 缺口", ""]
    if gaps:
        for gap in gaps:
            lines.append("- `%s` %s" % (gap["kind"], gap.get("detail", "")))
    else:
        lines.append("无")
    lines += ["", "## 层链", ""]
    for layer in result["layers"]:
        lines.append("- `%s` %s（extends `%s`）" % (
            layer["template_id"], layer["name"], layer["extends"] or "-"))
    warnings = result.get("warnings") or []
    if warnings:
        lines += ["", "## 非阻断提示", ""]
        for warning in warnings:
            lines.append("- `%s` %s" % (warning["kind"], warning.get("detail", "")))
    lines += ["", "## 读取顺序", ""]
    for path in result["read_order"]:
        lines.append("- `%s`" % path)
    L.write_text(p["check_md"], "\n".join(lines) + "\n")
    L.write_json(p["check_json"], {
        "version": 1, "module": result["module"], "gaps": gaps,
        "warnings": warnings,
        "summary": result["summary"], "layers": result["layers"],
    })


# ---------------------------------------------------------------- done / verify

def write_done(mod: Path, result: dict) -> dict:
    p = paths(mod)
    ident = result["identity"]
    change = L.read_yaml(L.change_path(mod))
    kb_hashes = result.get("kb_hashes") or {}
    design_payload = json.dumps({
        "change": change,
        "kb": kb_hashes,
        "contract": result.get("contract_hash") or "",
    }, ensure_ascii=False, sort_keys=True)
    code_payload = json.dumps({
        "client_res_id": ident.get("client_res_id"),
        "files": (result.get("inventory") or {}).get("current_source"),
        "baseline_index": _file_sha(p["baseline_index"]) if p["baseline_index"].is_file() else "",
    }, ensure_ascii=False, sort_keys=True)
    done = {
        "version": 1,
        "module": ident.get("game_id"),
        "game_id": ident.get("game_id"),
        "client_res_id": ident.get("client_res_id"),
        "baseline_game_id": ident.get("baseline_game_id"),
        "baseline_ref": (ident.get("baseline_client_ref") or ""),
        "design_hash": _sha(design_payload),
        "code_hash": _sha(code_payload),
        "contract_hash": result.get("contract_hash") or "",
        "kb_hashes": kb_hashes,
        "resolved": str(p["resolved"]),
        "manifest": str(p["manifest"]),
        "summary": result.get("summary"),
    }
    L.write_json(p["done"], done)
    return done


def verify_done(mod: Path, design_only: bool = True) -> list[dict]:
    p = paths(mod)
    gaps: list[dict] = []
    if not p["done"].is_file():
        return [{"kind": "kb_sync_missing", "detail": str(p["done"])}]
    done = L.read_json(p["done"])
    change = L.read_yaml(L.change_path(mod))
    ident = L.identity(mod)
    family = knowledge_family(mod)
    current_kb = {str(path): _file_sha(path) for path in _kb_files(family, ident["game_id"])}
    _, contract_hash = _contract_info()
    design_payload = json.dumps({"change": change, "kb": current_kb, "contract": contract_hash},
                                ensure_ascii=False, sort_keys=True)
    if _sha(design_payload) != done.get("design_hash"):
        gaps.append({"kind": "kb_sync_stale", "detail": "change.yaml 或知识库已变更，重跑 kb-sync"})
    if not design_only:
        if not p["resolved"].is_file() or not p["manifest"].is_file():
            gaps.append({"kind": "kb_sync_output_missing", "detail": "resolved/manifest 缺失"})
        if p["baseline_index"].is_file():
            ident = L.identity(mod)
            current = _build_current_index(ident, _client_root(ident))
            payload = json.dumps({
                "client_res_id": ident.get("client_res_id"),
                "files": current.get("source"),
                "baseline_index": _file_sha(p["baseline_index"]),
            }, ensure_ascii=False, sort_keys=True)
            if _sha(payload) != done.get("code_hash"):
                gaps.append({"kind": "kb_sync_code_drift",
                             "detail": "客户端代码已变更，重跑 kb-sync（resolve --write-done）"})
    return gaps


# ---------------------------------------------------------------- lookup

def lookup(mod: Path, file: str, symbol: str, class_name: str = "") -> dict:
    ident = L.identity(mod)
    baseline = L.read_json(paths(mod)["baseline_index"])
    client_root = _client_root(ident)
    current = _build_current_index(ident, client_root)
    ref = "%s#%s%s" % (file, (class_name + ".") if class_name else "", symbol)
    return {
        "ref": ref,
        "baseline": _ref_exists(baseline, ref),
        "current": _ref_exists(current, ref),
        "owner": "baseline" if _ref_exists(baseline, ref)
                 else ("extension" if _ref_exists(current, ref) else "absent"),
    }


# ---------------------------------------------------------------- main

def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="客户端知识库解析与 kb-sync 校验")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("resolve")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--write-done", action="store_true")

    p = sub.add_parser("verify-done")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--with-code", action="store_true",
                   help="同时校验客户端代码快照（仅人工排查用，流程闸门不再调用）")
    p.add_argument("--optional", action="store_true",
                   help="知识库未配置时直接跳过（退出 0），供按需维护使用")

    p = sub.add_parser("lookup")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--symbol", required=True)
    p.add_argument("--class", dest="class_name", default="")

    p = sub.add_parser("info")
    p.add_argument("--module-dir", required=True)

    args = parser.parse_args(argv)
    mod = L.module_dir(args.module_dir)

    if args.cmd == "resolve":
        try:
            result, gaps = resolve(mod, strict=args.strict)
        except Exception as exc:
            print("[ERROR] %s" % exc)
            return 2
        print("知识库: %s" % result["knowledge_family"])
        print("层链: %s" % " → ".join(layer["template_id"] for layer in reversed(result["layers"])))
        print("域: %d  能力: %d  增量卡: %d  缺口: %d" % (
            result["summary"]["domains"], result["summary"]["capabilities"],
            result["summary"]["delta_cards"], len(gaps)))
        for gap in gaps:
            print("  GAP %s  %s" % (gap["kind"], gap.get("detail", "")))
        for warning in result.get("warnings") or []:
            print("  WARN %s  %s" % (warning["kind"], warning.get("detail", "")))
        if args.write_done and not gaps:
            done = write_done(mod, result)
            print("DONE %s" % paths(mod)["done"])
            print("  design_hash=%s" % done["design_hash"])
        return 1 if (gaps and args.strict) else 0

    if args.cmd == "verify-done":
        gaps = verify_done(mod, design_only=not args.with_code)
        if args.optional:
            # 知识库已退出流程：--optional 只报告、不阻断。
            # 需要真正校验时（人工维护）去掉 --optional。
            for gap in gaps:
                print("  SKIP %s  %s" % (gap["kind"], gap.get("detail", "")))
            print("OK 知识库按需维护：%d 项提示，不阻断流程" % len(gaps))
            return 0
        if gaps:
            for gap in gaps:
                print("  GAP %s  %s" % (gap["kind"], gap.get("detail", "")))
            return 1
        print("OK kb-sync 产物与当前输入一致")
        return 0

    if args.cmd == "lookup":
        data = lookup(mod, args.file, args.symbol, args.class_name)
        print(json.dumps(data, ensure_ascii=False))
        return 0

    if args.cmd == "info":
        pth = paths(mod)
        if not pth["manifest"].is_file():
            print("[ERROR] manifest 缺失，先跑 resolve")
            return 1
        manifest = L.read_json(pth["manifest"])
        print(json.dumps(manifest.get("summary", {}), ensure_ascii=False, indent=2))
        for layer in manifest.get("layers", []):
            print("  %s extends %s" % (layer["template_id"], layer.get("extends") or "-"))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

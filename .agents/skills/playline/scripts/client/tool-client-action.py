# -*- coding: utf-8 -*-

# @xc.asset id: tool-client-action
# @layer: tool
# @stage: code
# @profile: -
# @purpose: land-source 客户端动作计划、写前快照与写后归属校验
# @owners: tools

"""客户端写码归属工具。

子命令：
  snapshot  写码前对 assets/<client_res_id> 生成 client_pre_code_snapshot.json
  plan      从 client_scope.yaml 生成 client_action_plan.md/json
  verify    对比快照与当前代码，校验 reuse/edit/create/delete 是否按声明执行

用法：
  py -3 scripts/client/tool-client-action.py snapshot --module-dir run/42332
  py -3 scripts/client/tool-client-action.py plan --module-dir run/42332
  py -3 scripts/client/tool-client-action.py verify --module-dir run/42332
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import client_scope_lib as L
import client_code_model as M
import client_artifact_lib as A

_FACTS: dict | None = None


def set_facts(facts: dict | None) -> None:
    global _FACTS
    _FACTS = facts


_TS = re.compile(r"([A-Za-z0-9_./-]+\.ts)")
_EXCLUDE_PARTS = {"node_modules", "library", "temp", ".git"}


# ---------------------------------------------------------------- files

def client_root(ident: dict) -> Path:
    root = Path(ident["client_code_root"])
    if not root.is_absolute():
        root = Path(ident["client_code_root"])
    return root


def bundle_dir(ident: dict) -> Path:
    return client_root(ident) / ident["client_bundle"]


def iter_ts(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    out = []
    for path in sorted(root.rglob("*.ts")):
        rel = path.relative_to(root).as_posix()
        if any(part in _EXCLUDE_PARTS for part in Path(rel).parts):
            continue
        out.append(path)
    return out


def rel_to_bundle(path: Path, bundle: Path) -> str:
    return path.relative_to(bundle).as_posix()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def flat_symbols(parsed: dict) -> set[str]:
    out: set[str] = set()
    for name, info in parsed.get("classes", {}).items():
        out.add(name)
        out.update(info.get("fields") or [])
        out.update(info.get("methods") or [])
        out.update(item.get("method", "") for item in info.get("listeners") or [])
    for name, info in parsed.get("enums", {}).items():
        out.add(name)
        out.update(info.get("members") or [])
    for name, info in parsed.get("interfaces", {}).items():
        out.add(name)
        out.update(info.get("fields") or [])
        out.update(info.get("methods") or [])
    out.update(parsed.get("functions") or {})
    for info in (parsed.get("consts") or {}).values():
        out.update(info.get("members") or [])
    out.update(parsed.get("consts") or {})
    out.discard("")
    return out


def snapshot_dir(bundle: Path) -> dict:
    files = {}
    paths: list[tuple[str, str, Path]] = []
    for root in (bundle / "script", bundle / "base_mahjong"):
        if not root.is_dir():
            continue
        for path in iter_ts(root):
            rel = rel_to_bundle(path, bundle)
            paths.append((rel, path))
    client_root_dir = bundle.parent.parent
    bundle_rel = bundle.relative_to(client_root_dir).as_posix()
    facts_paths = [(rel, "%s/%s" % (bundle_rel, rel), path) for rel, path in paths]
    facts = None
    try:
        facts = M.extract_facts(client_root_dir, [frel for _, frel, _ in facts_paths],
                                out_path=Path(tempfile.gettempdir()) / "client_ts_facts_snapshot.json")
    except Exception as exc:  # noqa: BLE001
        print("[WARN] snapshot TS AST facts 不可用，回退 legacy parser: %s" % exc)
    for rel, facts_rel, path in facts_paths:
        if facts is not None:
            fa = M.file_facts(facts, facts_rel)
            parsed = M.facts_to_parsed(facts_rel, fa) if fa else {}
            parser = "ts-ast"
        else:
            parsed = L.parse_ts(L.read_text(path), rel)
            parser = "legacy"
        method_defs = []
        for method in parsed.get("method_defs") or []:
            item = dict(method)
            item.pop("body", None)
            method_defs.append(item)
        files[rel] = {
            "sha256": sha256(path),
            "parser": parser,
            "symbols": sorted(flat_symbols(parsed)),
            "method_defs": method_defs,
            "field_defs": list(parsed.get("field_defs") or []),
            "enums": dict(parsed.get("enums") or {}),
            "interfaces": dict(parsed.get("interfaces") or {}),
            "consts": dict(parsed.get("consts") or {}),
            "functions": dict(parsed.get("functions") or {}),
            "listeners": list(parsed.get("listeners") or []),
            "registrations": sorted(
                ({"method": r.get("method", ""), "cmd": r.get("cmd", "")}
                 for r in parsed.get("cmd_registrations") or []),
                key=lambda x: (x["method"], x["cmd"])),
        }
    return files


# ---------------------------------------------------------------- normalize

def norm_file(value: str, ident: dict) -> str:
    if not value:
        return ""
    m = _TS.search(value.replace("`", ""))
    if not m:
        return ""
    path = m.group(1).lstrip("./")
    # 目标写法可能是 assets/42320#script/a.ts；统一成真实路径。
    path = path.replace("#", "/")
    if path.startswith("assets/"):
        return path
    if path.startswith("script/"):
        return "%s/%s" % (ident["client_bundle"], path)
    if path.startswith("base_mahjong/"):
        return "%s/%s" % (ident["client_bundle"], path)
    return "%s/script/%s" % (ident["client_bundle"], path)


def _symbol_in_parsed(symbol: str, parsed: dict) -> bool:
    cls, _, member = symbol.partition(".")
    for section in ("classes", "enums", "interfaces"):
        info = (parsed.get(section) or {}).get(cls)
        if info is None:
            continue
        if not member:
            return True
        names = set(info.get("methods") or []) | set(info.get("fields") or [])
        names |= set(info.get("members") or [])
        if member in names:
            return True
    if not member and (cls in (parsed.get("consts") or {}) or cls in (parsed.get("functions") or {})):
        return True
    return False


def _resolve_symbol_file(symbol: str, baseline: dict, snapshot: dict, ident: dict) -> str:
    """把 `Class.member` / 顶层符号解析到 ts 文件；xml 等非 ts 目标不参与计划。"""
    symbol = (symbol or "").replace("`", "").strip()
    if not symbol or symbol.endswith(".xml") or symbol.endswith(".md"):
        return ""
    bundle = ident["client_bundle"]
    for full_path, parsed in (baseline or {}).items():
        if _symbol_in_parsed(symbol, parsed):
            return full_path
    for rel, parsed in (snapshot or {}).items():
        cls, _, member = symbol.partition(".")
        flat = set(parsed.get("symbols") or [])
        if (member and cls in flat and member in flat) or (not member and cls in flat):
            return "%s/%s" % (bundle, rel)
    return ""


def _row_file(row: dict, ident: dict) -> str:
    for key in ("目标代码", "基座落点", "新玩法落点"):
        value = row.get(key) or ""
        for part in value.split(","):
            file = norm_file(part, ident)
            if file:
                return file
    return ""


def _row_symbol(row: dict, ident: dict) -> str:
    for key in ("目标代码", "基座落点", "新玩法落点"):
        value = (row.get(key) or "").replace("`", "")
        parts = [p.strip() for p in value.split("#")]
        if len(parts) >= 2:
            for part in parts[1:]:
                if part and not part.endswith(".ts") and part not in ("-", "—"):
                    return part.replace("`", "").strip()
    return ""


def _infer_action(row: dict, file_in_baseline: bool, file_in_current: bool = False) -> str:
    action = (row.get("代码动作") or "").replace("`", "").strip()
    owner = (row.get("归属键") or "").replace("`", "").strip()
    if not action or action == "none":
        if owner.startswith("基座+新玩法"):
            return "edit"
        if owner.startswith("新玩法"):
            return "edit" if file_in_baseline else "create"
        if owner.startswith("基座"):
            return "no-change"
        return ""
    if action == "create" and (file_in_baseline or file_in_current):
        return "edit"
    if action == "edit" and not file_in_baseline and not file_in_current:
        return "create"
    return action


# ---------------------------------------------------------------- snapshot

def cmd_snapshot(args) -> int:
    mod = L.module_dir(args.module_dir)
    ident = L.identity(mod)
    out = mod / "land-source" / "runtime" / "client_pre_code_snapshot.json"
    preserved = input_snapshot_path(mod)
    if out.is_file() and not args.reset:
        old = L.read_json(out)
        if int(old.get("version") or 0) < 3:
            print("ERROR snapshot_outdated: %s version=%s，要求 v3；请 --reset --reason <原因>"
                  % (out, old.get("version")))
            return 1
        if not preserved.is_file():
            L.write_json(preserved, old)
        print("复用已有写前快照: %s" % out)
        return 0
    if args.reset and out.is_file() and not preserved.is_file():
        L.write_json(preserved, L.read_json(out))
    files = snapshot_dir(bundle_dir(ident))
    L.write_json(out, {
        "version": 3,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "reset_reason": getattr(args, "reason", "") or "",
        "facts_version": M.FACTS_VERSION,
        "identity": {
            "client_res_id": ident["client_res_id"],
            "client_bundle": ident["client_bundle"],
        },
        "files": files,
    })
    if not preserved.is_file():
        L.write_json(preserved, L.read_json(out))
    print("写前快照: %s (%d 个 ts)" % (out, len(files)))
    return 0


# ---------------------------------------------------------------- plan

def build_plan(mod: Path) -> tuple[dict, list[dict]]:
    ident = L.identity(mod)
    paths = L.scope_paths(mod)
    scope = L.read_yaml(paths["scope_yaml"])
    errors: list[dict] = []
    if not scope:
        return {"identity": ident, "entries": []}, [
            {"kind": "scope_missing", "detail": "缺 %s" % paths["scope_yaml"]}]
    if not scope.get("features") and not any((scope.get("modules") or {}).values()):
        return {"identity": ident, "entries": []}, [
            {"kind": "scope_empty",
             "detail": "%s 没有 features/modules 归属行" % paths["scope_yaml"]}]

    snap_path = mod / "land-source" / "runtime" / "client_pre_code_snapshot.json"
    snapshot = (L.read_json(snap_path).get("files") or {})
    design_files = design_snapshot_files(mod, snapshot)
    baseline = L.read_json(paths["index"]).get("files") or {}
    bundle = ident["client_bundle"]
    rank = {"no-change": 0, "edit": 1, "create": 2, "regenerate": 3, "delete": 4}

    entries: dict[str, dict] = {}
    for doc, rows in (scope.get("modules") or {}).items():
        for row in rows or []:
            owner = (row.get("归属键") or "").strip()
            file = _row_file(row, ident)
            symbol = _row_symbol(row, ident)
            if not file:
                target = (row.get("目标代码") or row.get("基座落点")
                          or row.get("新玩法落点") or "").strip()
                symbol = symbol or target
                file = _resolve_symbol_file(target, baseline, snapshot, ident)
            if not file or owner in ("纯服务端", "缺口"):
                continue
            rel = file.split(bundle + "/", 1)[-1] if file.startswith(bundle + "/") else file
            in_baseline = file in baseline
            in_current = rel in snapshot
            action = _infer_action(row, in_baseline, in_current)
            if not action:
                errors.append({"kind": "scope_bad_action",
                               "detail": "%s 行缺代码动作: %s" % (doc, row.get("cells"))})
                continue
            item = entries.setdefault(file, {
                "file": file, "symbols": [], "action": "no-change",
                "owner": owner, "guard": row.get("守卫") or "",
                "docs": [], "detail": [], "symbol_actions": {},
            })
            if rank.get(action, 0) > rank.get(item["action"], 0):
                item["action"] = action
            if owner.startswith("基座+新玩法"):
                item["owner"] = owner
            if row.get("守卫"):
                item["guard"] = row.get("守卫")
            if symbol:
                item["symbols"].append(symbol)
                item["symbol_actions"][symbol] = action
            item["docs"].append("%s:%s" % (doc, row.get("section") or ""))
            item["detail"].append(row.get("cells") or [])

    for file, item in entries.items():
        item["symbols"] = sorted(set(item["symbols"]))
        item["docs"] = sorted(set(item["docs"]))
        rel = file.split(bundle + "/", 1)[-1] if file.startswith(bundle + "/") else file
        existed = file in baseline or rel in design_files
        item["action"] = coerce_write_action(str(item.get("action") or ""), file, existed)
        if item["action"] == "delete" and any(v != "delete" for v in item["symbol_actions"].values()):
            errors.append({"kind": "scope_conflict",
                           "detail": "%s delete 与其它动作混用" % file})

    # 根入口：基线已有则不改；基线没有才创建
    root_entry = "%s/script/Game%s.ts" % (bundle, ident["client_res_id"])
    if root_entry not in baseline:
        entries.setdefault(root_entry, {
            "file": root_entry, "symbols": [], "action": "create",
            "owner": "基座(play_key/client_res_id)", "guard": "",
            "docs": ["runtime:root-entry"], "detail": ["Cocos 根入口缺失"],
            "symbol_actions": {},
        })

    # 根入口已在基线段处理；这里不再按写前快照重复添加

    for item in entries.values():
        item["symbols"] = sorted(set(item["symbols"]))
        item["docs"] = sorted(set(item["docs"]))

    # 附上 stage / FP / atom 归属，便于 land-source 按需求阶段理解文件用途。
    change_path = mod / "blueprint/runtime/client_change_set.yaml"
    changes = (L.read_yaml(change_path).get("changes") or []) if change_path.is_file() else []
    by_file: dict[str, dict] = {}
    by_stage: dict[str, dict] = {}
    for c in changes:
        target = str(c.get("target") or "")
        file = norm_file(target, ident)
        atom = str(c.get("atom") or "")
        stage = str(c.get("stage") or "")
        fp = str(c.get("fp") or "")
        action = str(c.get("action") or "")
        if file:
            slot = by_file.setdefault(file, {"atoms": [], "stages": [], "fps": [], "atom_actions": {}, "atom_how": {}})
            if atom and atom not in slot["atoms"]:
                slot["atoms"].append(atom)
            if stage and stage not in ("—", "-") and stage not in slot["stages"]:
                slot["stages"].append(stage)
            if fp and fp not in slot["fps"]:
                slot["fps"].append(fp)
            if atom and action:
                slot["atom_actions"][atom] = action
            how = str(c.get("how") or "")
            if atom and how:
                slot["atom_how"][atom] = how
        if stage and stage not in ("—", "-"):
            sslot = by_stage.setdefault(stage, {"files": [], "atoms": [], "actions": []})
            if file and file not in sslot["files"]:
                sslot["files"].append(file)
            if atom and atom not in sslot["atoms"]:
                sslot["atoms"].append(atom)
            if action and action not in sslot["actions"]:
                sslot["actions"].append(action)
    for item in entries.values():
        extra = by_file.get(item["file"]) or {}
        item["atoms"] = sorted(extra.get("atoms") or [])
        item["stages"] = sorted(extra.get("stages") or [])
        item["fps"] = sorted(extra.get("fps") or [])
        item["atom_actions"] = extra.get("atom_actions") or {}
        item["atom_how"] = extra.get("atom_how") or {}
    for stage in by_stage.values():
        stage["files"] = sorted(stage["files"])
        stage["atoms"] = sorted(stage["atoms"])
        stage["actions"] = sorted(stage["actions"])
    return {"identity": ident, "entries": [entries[k] for k in sorted(entries)],
            "by_stage": by_stage}, errors


# ---------------------------------------------------------------- plan v2

def load_plan(mod: Path, strict_facts: bool = False) -> tuple[dict, list[dict]]:
    path = mod / "land-source/runtime/client_action_plan.json"
    data = L.read_json(path)
    if data.get("entries") is not None:
        added = supplement_cmd_module_symbols(mod, data.get("identity") or L.identity(mod), data["entries"])
        if added:
            data["module_doc_supplements"] = list(dict.fromkeys(
                list(data.get("module_doc_supplements") or []) + added))
        return data, list(data.get("errors") or [])
    return build_plan_v2(mod, strict_facts=strict_facts)


def load_facts_for_plan(mod: Path, plan: dict) -> dict | None:
    ident = L.identity(mod)
    files = sorted({
        str(entry.get("file") or "")
        for entry in (plan.get("entries") or [])
        if str(entry.get("file") or "").endswith(".ts")
    })
    try:
        facts = M.extract_facts(client_root(ident), files,
                                out_path=mod / "land-source/runtime/client_ts_facts.json")
        set_facts(facts)
        return facts
    except Exception:  # noqa: BLE001
        set_facts(None)
        return None


def _parsed_file(file: str, ident: dict, cache: dict) -> dict:
    if file in cache:
        return cache[file]
    path = client_root(ident) / file
    if not path.is_file():
        cache[file] = {}
        return {}
    if _FACTS:
        fa = M.file_facts(_FACTS, file)
        if fa:
            parsed = M.facts_to_parsed(file, fa)
            cache[file] = parsed
            return parsed
    parsed = L.parse_ts(L.read_text(path), file)
    cache[file] = parsed
    return parsed


def _target_pairs(text: str, ident: dict) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for ref in L.parse_target_refs(text):
        file = norm_file(ref.get("file_raw") or "", ident)
        if file:
            pairs.append((file, ref.get("symbol") or ""))
    if pairs:
        return pairs
    file = norm_file(text, ident)
    return [(file, "")] if file else []


def _anchor_for(parsed: dict, symbol: str) -> dict:
    if not parsed or not symbol or "." not in symbol:
        return {}
    cls, member = symbol.split(".", 1)
    info = (parsed.get("classes") or {}).get(cls)
    if not info:
        return {}
    methods = info.get("method_defs") or []
    for idx, method in enumerate(methods):
        if method.get("name") == member:
            return {"class": cls, "line": method.get("start_line")}
    names = [m.get("name") for m in methods if m.get("name")]
    return {"class": cls, "after": names[-1] if names else "", "before": ""}


def _symbol_in_snapshot(snapshot: dict, rel: str, symbol: str) -> bool:
    """pre-code 快照里是否已有该符号（含常量/枚举成员、方法）。

    用于区分「写前就重复」与「本轮已写入」：add 行的符号不在快照、只存在于当前代码时，
    说明该新增已完成，不再报 symbol_already_exists。
    """
    facts = (snapshot or {}).get(rel) or {}
    if not facts:
        return False
    if symbol in (facts.get("symbols") or []):
        return True
    if "." in symbol:
        owner, member = symbol.rsplit(".", 1)
        for kind, key in (("consts", "members"), ("enums", "members"),
                          ("interfaces", "fields")):
            info = (facts.get(kind) or {}).get(owner) or {}
            if member in (info.get(key) or []):
                return True
        for method in facts.get("method_defs") or []:
            if (method.get("class") or "", method.get("name") or "") == (owner, member):
                return True
    return False


def _occurrences_for(parsed: dict, symbol: str, file: str = "") -> list[dict]:
    if not parsed or not symbol:
        return []
    if _FACTS and file:
        occ = M.symbol_occurrences(_FACTS, symbol, file)
        if occ:
            return occ
    return L.symbol_occurrences(parsed, symbol)


def _cmd_field_writes(mod: Path, symbol: str) -> list[dict]:
    if "dealdata" not in symbol.lower():
        return []
    class_name = symbol.split(".", 1)[0]
    out: list[dict] = []
    for path in sorted((mod / "blueprint/client/cmd").glob("*.md")):
        text = L.read_text(path)
        if class_name and class_name not in text:
            continue
        # 设计文档会用 `gameData.xxx = ...` 写反例/禁令；这些不是写入契约。
        active = "\n".join(
            line for line in text.splitlines()
            if not any(mark in line for mark in ("禁止", "不得", "不要", "❌", "反例"))
        )
        for m in re.finditer(r"gameData\.((?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*)\s*=(?!=)\s*([^;；\n]+)", active):
            target = "gameData." + m.group(1)
            rhs = m.group(2).strip()
            sources = re.findall(r"data\.([A-Za-z_]\w*)", rhs)
            transform = ""
            if rhs.startswith("{"):
                transform = "object"
            elif ".map(" in rhs:
                transform = "map"
            elif ".slice(" in rhs:
                transform = "slice"
            item = {
                "target": target,
                "source": ("data." + sources[0]) if sources else "",
                "transform": transform,
                "expr": rhs[:200],
            }
            if not any(x["target"] == item["target"] and x["source"] == item["source"] for x in out):
                out.append(item)
    return out


def _merge_unique(target: list, values) -> None:
    for value in values or []:
        if value not in target:
            target.append(value)


def _file_sha(path: Path) -> str:
    return A.stable_sha256(path)


def _md_tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    """Markdown 表。分隔行后的每一行是数据。"""
    lines = text.splitlines()
    tables: list[tuple[list[str], list[list[str]]]] = []
    i = 0
    while i < len(lines):
        if not lines[i].strip().startswith("|") or i + 1 >= len(lines):
            i += 1
            continue
        if not re.match(r"^\s*\|?\s*:?-{3,}", lines[i + 1]):
            i += 1
            continue

        def cells(line: str) -> list[str]:
            return [part.strip().strip("`") for part in line.strip().strip("|").split("|")]

        header = cells(lines[i])
        rows: list[list[str]] = []
        i += 2
        while i < len(lines) and lines[i].strip().startswith("|"):
            rows.append(cells(lines[i]))
            i += 1
        tables.append((header, rows))
    return tables


def _heading_body(text: str, heading: str) -> str:
    """从含 heading 的标题行取到同级或更高级标题之前。"""
    lines = text.splitlines()
    start = None
    level = 0
    for i, line in enumerate(lines):
        if line.startswith("#") and heading in line:
            start = i + 1
            level = len(line) - len(line.lstrip("#"))
            break
    if start is None:
        return ""
    out = []
    for line in lines[start:]:
        if line.startswith("#"):
            lv = len(line) - len(line.lstrip("#"))
            if lv <= level:
                break
        out.append(line)
    return "\n".join(out)


def _col(header: list[str], name: str) -> int:
    return header.index(name) if name in header else -1


def _cell(row: list[str], idx: int) -> str:
    if idx < 0 or idx >= len(row):
        return ""
    return row[idx].strip()


def _method_name(text: str) -> str:
    match = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)", text or "")
    return match.group(1) if match else ""


def _blank_plan_entry(file: str) -> dict:
    return {
        "file": file, "action": "no-change", "file_action": "no-change",
        "owner": "模块文档", "guard": "", "docs": [], "detail": [],
        "symbols": [], "symbol_actions": {}, "symbol_plans": {},
        "atoms": [], "stages": [], "fps": [], "atom_actions": {},
        "atom_how": {}, "atom_targets": {}, "errors": [],
    }


def supplement_cmd_module_symbols(mod: Path, ident: dict, entries) -> list[str]:
    """把详设里新增/修改、变更集没登记的 Cmd 符号补进 plan。

    文件在基线或写前快照里为 edit，否则为 create。已有同名符号不覆盖。
    """
    play = str((ident or {}).get("play_key") or "").strip()
    bundle = str((ident or {}).get("client_bundle") or "").strip()
    if not play or not bundle:
        return []
    cmd_doc = mod / "blueprint/client/M-client-cmd.md"
    proto_doc = mod / "blueprint/client/M-client-protocol.md"
    if not cmd_doc.is_file():
        return []
    cmd_text = L.read_text(cmd_doc)
    proto_text = L.read_text(proto_doc) if proto_doc.is_file() else ""
    class_file: dict[str, str] = {}
    for heading, folder in (("4.1", "gameCmd"), ("4.2", "recoverCmd")):
        body = _heading_body(proto_text, heading)
        for header, rows in _md_tables(body):
            file_i = _col(header, "文件")
            class_i = _col(header, "类名")
            if file_i < 0 or class_i < 0:
                continue
            for row in rows:
                class_name = _cell(row, class_i)
                file_name = _cell(row, file_i)
                if not class_name or not file_name.endswith(".ts"):
                    continue
                class_file[class_name] = "%s/script/protocol/%s/%s" % (bundle, folder, file_name)

    wanted: dict[tuple[str, str], list[str]] = {}

    def want(file: str, symbol: str, how: str) -> None:
        if not file or not symbol or not how:
            return
        wanted.setdefault((file, symbol), [])
        if how not in wanted[(file, symbol)]:
            wanted[(file, symbol)].append(how)

    ctrl = "%s/script/control/%sController.ts" % (bundle, play)
    for heading, recover in (("2.2.1", False), ("2.2.2", True)):
        body = _heading_body(cmd_text, heading)
        for header, rows in _md_tables(body):
            method_i = _col(header, "注册方法")
            class_i = _col(header, "Cmd 类")
            action_i = _col(header, "动作")
            how_i = _col(header, "注册语句")
            if method_i < 0 or class_i < 0 or action_i < 0:
                continue
            for row in rows:
                action = _cell(row, action_i)
                if "新增" not in action and "修改" not in action:
                    continue
                method = _method_name(_cell(row, method_i))
                class_name = _cell(row, class_i)
                stmt = _cell(row, how_i) or ("注册 %s" % class_name)
                if method:
                    want(ctrl, "%sController.%s" % (play, method), stmt)
                if not class_name:
                    continue
                folder = "recoverCmd" if recover or method == "initRecoverListen" else "gameCmd"
                cmd_file = class_file.get(class_name) or (
                    "%s/script/protocol/%s/%s.ts" % (bundle, folder, class_name))
                want(cmd_file, "%s.dealData" % class_name, stmt)
    for heading, source in (("2.3", cmd_text), ("6.", proto_text)):
        body = _heading_body(source, heading)
        for header, rows in _md_tables(body):
            method_i = _col(header, "方法")
            how_i = _col(header, "说明")
            if method_i < 0:
                continue
            for row in rows:
                method = _method_name(_cell(row, method_i))
                if not method:
                    continue
                want(ctrl, "%sController.%s" % (play, method),
                     _cell(row, how_i) or method)

    if isinstance(entries, dict):
        mapping = entries
        as_list = None
    else:
        mapping = {str(item.get("file") or ""): item for item in (entries or [])}
        as_list = entries
    known = {
        symbol
        for item in mapping.values()
        for symbol in (item.get("symbol_plans") or {})
    }
    paths = L.scope_paths(mod)
    baseline = L.read_json(paths["index"]).get("files") or {}
    snapshot = (L.read_json(mod / "land-source/runtime/client_pre_code_snapshot.json").get("files") or {})
    cache: dict = {}
    added: list[str] = []
    for (file, symbol), hows in wanted.items():
        if symbol in known:
            continue
        rel = file.split(bundle + "/", 1)[-1] if file.startswith(bundle + "/") else file
        known_file = file in baseline or rel in snapshot
        action = "edit" if known_file else "create"
        change = "override-baseline" if action == "edit" and _symbol_in_snapshot(snapshot, rel, symbol) else "add"
        item = mapping.get(file)
        if item is None:
            item = _blank_plan_entry(file)
            mapping[file] = item
            if as_list is not None:
                as_list.append(item)
        parsed = _parsed_file(file, ident, cache) if action == "edit" else {}
        plan = {
            "action": action,
            "current_state": "baseline" if action == "edit" else "absent",
            "change": change,
            "atoms": [], "stages": [], "fps": [],
            "docs": ["module:M-client-cmd.md"],
            "how_union": hows,
            "merge_mode": "", "events": [],
            "rename_from": None,
            "occurrences_before": _occurrences_for(parsed, symbol, file),
            "anchor": _anchor_for(parsed, symbol),
            "field_writes": [], "acceptance": [],
            "helpers": [], "status": "active",
            "owner": item.get("owner") or "模块文档", "guard": "",
            "from_module_doc": True,
        }
        item.setdefault("symbol_plans", {})[symbol] = plan
        _merge_unique(item.setdefault("symbols", []), [symbol])
        _merge_unique(item.setdefault("docs", []), ["module:M-client-cmd.md"])
        item["symbol_actions"] = item.get("symbol_actions") or {}
        item["symbol_actions"][symbol] = action
        rank = {"no-change": 0, "edit": 1, "create": 2, "delete": 3}
        if rank.get(action, 0) >= rank.get(item.get("file_action") or item.get("action") or "no-change", 0):
            item["file_action"] = action
            item["action"] = action
        if not item.get("rel"):
            item["rel"] = rel
        known.add(symbol)
        added.append("%s#%s" % (file, symbol))
    return added


def input_snapshot_path(mod: Path) -> Path:
    return mod / "land-source" / "runtime" / "client_input_snapshot.json"


def _protocol_compile_file(file: str) -> bool:
    text = str(file or "").replace("\\", "/")
    return "/script/protocol/" in text and text.endswith("_protocol.ts")


def coerce_write_action(action: str, file: str, existed: bool) -> str:
    """业务文件按写码前是否已有改 create/edit。协议 ts 的 create 仍表示覆盖编译。"""
    if action not in ("create", "edit"):
        return action
    if action == "create" and _protocol_compile_file(file):
        return action
    return "edit" if existed else "create"


def design_snapshot_files(mod: Path, current: dict) -> dict:
    """详设一致性只用写码第 0 步的快照。

    协议步 --reset 会改写 client_pre_code_snapshot.json，那一版只给后续
    prewrite 对字节。没有输入快照时，当前快照就是第 0 步那一版。
    """
    saved = L.read_json(input_snapshot_path(mod)).get("files")
    if isinstance(saved, dict) and saved:
        return saved
    if current:
        return current
    # blueprint 收口时尚无写码快照，按当前玩法目录判断文件是否已在。
    ident = L.identity(mod)
    bundle = bundle_dir(ident)
    if bundle.is_dir():
        return snapshot_dir(bundle)
    return {}


def build_plan_v2(mod: Path, strict_facts: bool = False) -> tuple[dict, list[dict]]:
    ident = L.identity(mod)
    paths = L.scope_paths(mod)
    scope = L.read_yaml(paths["scope_yaml"])
    errors: list[dict] = []
    if not scope:
        return {"identity": ident, "entries": []}, [
            {"kind": "scope_missing", "detail": "缺 %s" % paths["scope_yaml"]}]
    if not scope.get("features") and not any((scope.get("modules") or {}).values()):
        return {"identity": ident, "entries": []}, [
            {"kind": "scope_empty",
             "detail": "%s 没有 features/modules 归属行" % paths["scope_yaml"]}]

    snap_path = mod / "land-source" / "runtime" / "client_pre_code_snapshot.json"
    snap = L.read_json(snap_path)
    snapshot = snap.get("files") or {}
    design_files = design_snapshot_files(mod, snapshot)
    baseline_path = paths["index"]
    baseline = L.read_json(baseline_path).get("files") or {}
    change_path = mod / "blueprint/runtime/client_change_set.yaml"
    source = {
        "change_set_sha256": _file_sha(change_path),
        "scope_sha256": _file_sha(paths["scope_yaml"]),
        "snapshot_sha256": _file_sha(snap_path),
        "baseline_index_sha256": _file_sha(baseline_path),
        "facts_version": 0,
        "write_action_coerce": 1,
    }

    # 一次性加载本 plan 涉及文件的 AST facts；strict 失败时由 errors 阻断。
    facts_files: set[str] = set()
    for rows in (scope.get("modules") or {}).values():
        for row in rows or []:
            file = _row_file(row, ident)
            if file:
                facts_files.add(file)
    for c in (
        (L.read_yaml(change_path).get("changes") or []) if change_path.is_file() else []
    ):
        ref = c.get("target_ref") if isinstance(c.get("target_ref"), dict) else {}
        if ref.get("file"):
            facts_files.add(norm_file(str(ref.get("file")), ident))
        else:
            for file, _symbol in _target_pairs(str(c.get("target") or ""), ident):
                facts_files.add(file)
    facts_files = {f for f in facts_files if f.endswith(".ts")}
    try:
        facts = M.extract_facts(client_root(ident), sorted(facts_files),
                                out_path=mod / "land-source/runtime/client_ts_facts.json")
        set_facts(facts)
        source["facts_version"] = M.FACTS_VERSION
    except Exception as exc:  # noqa: BLE001
        set_facts(None)
        if strict_facts:
            errors.append({"kind": "facts_unavailable", "detail": str(exc)})
    bundle = ident["client_bundle"]
    rank = {"no-change": 0, "edit": 1, "create": 2, "delete": 3}

    changes = (L.read_yaml(change_path).get("changes") or []) if change_path.is_file() else []
    by_target: dict[tuple[str, str], list[dict]] = {}
    by_file_change: dict[str, dict] = {}
    for c in changes:
        target = str(c.get("target") or "")
        ref = c.get("target_ref") if isinstance(c.get("target_ref"), dict) else {}
        if ref.get("file") and ref.get("symbol"):
            pairs = [(norm_file(str(ref.get("file")), ident), str(ref.get("symbol")))]
        else:
            pairs = _target_pairs(target, ident)
        for file, symbol in pairs:
            if not file:
                continue
            by_target.setdefault((file, symbol), []).append(c)
            slot = by_file_change.setdefault(file, {
                "atoms": [], "stages": [], "fps": [], "atom_how": {}, "atom_targets": {},
            })
            atom = str(c.get("atom") or "")
            _merge_unique(slot["atoms"], [atom] if atom else [])
            _merge_unique(slot["stages"], [c.get("stage")] if c.get("stage") else [])
            _merge_unique(slot["fps"], [c.get("fp")] if c.get("fp") else [])
            if atom:
                slot["atom_how"].setdefault(atom, [])
                _merge_unique(slot["atom_how"][atom], [c.get("how")] if c.get("how") else [])
                slot["atom_targets"].setdefault(atom, [])
                _merge_unique(slot["atom_targets"][atom], [target] if target else [])

    parsed_cache: dict[str, dict] = {}
    entries: dict[str, dict] = {}

    def ensure_entry(file: str, owner: str, guard: str) -> dict:
        item = entries.setdefault(file, {
            "file": file, "action": "no-change", "file_action": "no-change",
            "owner": owner, "guard": guard, "docs": [], "detail": [],
            "symbols": [], "symbol_actions": {}, "symbol_plans": {},
            "atoms": [], "stages": [], "fps": [], "atom_actions": {}, "atom_how": {},
            "atom_targets": {}, "errors": [],
        })
        if owner.startswith("基座+新玩法"):
            item["owner"] = owner
        if guard:
            item["guard"] = guard
        return item

    for doc, rows in (scope.get("modules") or {}).items():
        for row in rows or []:
            owner = (row.get("归属键") or "").strip()
            if owner in ("纯服务端", "缺口"):
                continue
            target_text = (row.get("目标代码") or row.get("基座落点")
                           or row.get("新玩法落点") or "")
            if doc == "client-ui" or target_text.endswith(".xml"):
                continue
            pairs = _target_pairs(target_text, ident)
            if not pairs:
                errors.append({"kind": "scope_target_missing",
                               "detail": "%s 行缺目标代码: %s" % (doc, row.get("cells"))})
                continue
            action = str(row.get("代码动作") or "").strip()
            if not action:
                errors.append({"kind": "scope_bad_action",
                               "detail": "%s 行缺代码动作: %s" % (doc, row.get("cells"))})
                continue
            if action not in rank:
                errors.append({"kind": "scope_bad_action",
                               "detail": "%s 行代码动作非法: %s" % (doc, action)})
                continue
            for file, symbol in pairs:
                item = ensure_entry(file, owner, str(row.get("守卫") or ""))
                item["docs"].append("%s:%s" % (doc, row.get("section") or ""))
                item["detail"].append(row.get("cells") or [])
                item["file_action"] = max(
                    (item["file_action"], action), key=lambda x: rank.get(x, 0))
                if symbol:
                    _merge_unique(item["symbols"], [symbol])
                    item["symbol_actions"][symbol] = action
                key_symbol = symbol or file
                plan = item["symbol_plans"].setdefault(key_symbol, {
                    "action": action,
                    "current_state": "",
                    "change": "",
                    "atoms": [], "stages": [], "fps": [], "docs": [],
                    "how_union": [], "merge_mode": "", "events": [],
                    "rename_from": None, "occurrences_before": [],
                    "anchor": {}, "field_writes": [], "acceptance": [],
                    "helpers": [], "status": "active",
                    "owner": owner, "guard": str(row.get("守卫") or ""),
                })
                if plan["action"] != action:
                    errors.append({"kind": "symbol_action_conflict",
                                   "detail": "%s#%s 动作冲突：%s vs %s"
                                   % (file, key_symbol, plan["action"], action)})
                plan["action"] = action
                _merge_unique(plan["docs"], ["%s:%s" % (doc, row.get("section") or "")])

    # 用 change set 补齐每个符号的 current_state/change/how/status/merge/events/断言。
    for (file, symbol), rows in by_target.items():
        item = ensure_entry(file, "", "")
        key_symbol = symbol or file
        plan = item["symbol_plans"].setdefault(key_symbol, {
            "action": "", "current_state": "", "change": "",
            "atoms": [], "stages": [], "fps": [], "docs": [],
            "how_union": [], "merge_mode": "", "events": [],
            "rename_from": None, "occurrences_before": [],
            "anchor": {}, "field_writes": [], "acceptance": [],
            "helpers": [], "status": "active", "owner": "", "guard": "",
            "target_ref": {}, "change_id": "",
        })
        only_blocked = bool(rows) and all(str(c.get("status") or "") == "blocked" for c in rows)
        for c in rows:
            atom = str(c.get("atom") or "")
            _merge_unique(plan["atoms"], [atom] if atom else [])
            _merge_unique(plan["stages"], [c.get("stage")] if c.get("stage") else [])
            _merge_unique(plan["fps"], [c.get("fp")] if c.get("fp") else [])
            _merge_unique(plan["docs"], ["%s:%s" % (c.get("doc") or "", c.get("row") or "")])
            _merge_unique(plan["how_union"], [c.get("how")] if c.get("how") else [])
            if c.get("current_state"):
                plan["current_state"] = c.get("current_state")
            if c.get("change"):
                plan["change"] = c.get("change")
            if c.get("merge_mode"):
                plan["merge_mode"] = c.get("merge_mode")
            _merge_unique(plan["events"], c.get("events") or [])
            _merge_unique(plan["field_writes"], c.get("field_writes") or [])
            if c.get("action"):
                if plan["action"] and plan["action"] != c.get("action"):
                    errors.append({"kind": "symbol_action_conflict",
                                   "detail": "%s#%s change set 内动作冲突：%s vs %s"
                                   % (file, key_symbol, plan["action"], c.get("action"))})
                plan["action"] = c.get("action")
            if c.get("owner") and not plan.get("owner"):
                plan["owner"] = c.get("owner")
            if c.get("guard") and not plan.get("guard"):
                plan["guard"] = c.get("guard")
            if c.get("target_ref") and not plan.get("target_ref"):
                plan["target_ref"] = c.get("target_ref")
            if c.get("change_id") and not plan.get("change_id"):
                plan["change_id"] = c.get("change_id")
            if c.get("status") == "blocked" and only_blocked:
                plan["status"] = "blocked"
            elif c.get("status") == "partial" and plan["status"] == "active":
                plan["status"] = "partial"

        if plan["status"] == "blocked":
            # 整个符号都没解除上游缺口：不进入可写动作，prewrite 会直接拒绝。
            plan["action"] = "no-change"

    module_doc_supplements = supplement_cmd_module_symbols(mod, ident, entries)

    for file, item in entries.items():
        item["symbols"] = sorted(set(item["symbols"]))
        item["docs"] = sorted(set(item["docs"]))
        rel = file.split(bundle + "/", 1)[-1] if file.startswith(bundle + "/") else file
        item["rel"] = rel
        parsed = _parsed_file(file, ident, parsed_cache)
        existed = file in baseline or rel in design_files
        if not design_files:
            existed = existed or (client_root(ident) / file).is_file()
        previous_file_action = item.get("file_action") or "no-change"
        item["file_action"] = "no-change"
        item["symbol_actions"] = {}
        for symbol, plan in item["symbol_plans"].items():
            if not plan.get("action"):
                errors.append({"kind": "symbol_action_missing",
                               "detail": "%s#%s 缺 action（change set/scope 必须显式）"
                               % (file, symbol)})
            else:
                coerced = coerce_write_action(str(plan.get("action") or ""), file, existed)
                if coerced != plan.get("action"):
                    plan["action"] = coerced
                    if coerced == "edit" and plan.get("current_state") == "absent":
                        plan["current_state"] = "extension"
                    elif coerced == "create":
                        plan["change"] = "add"
                        plan["current_state"] = "absent"
            if plan.get("action") in rank:
                item["file_action"] = max(
                    (item["file_action"], plan["action"]), key=lambda x: rank.get(x, 0))
                item["symbol_actions"][symbol] = plan["action"]
            plan["occurrences_before"] = _occurrences_for(parsed, symbol, file)
            plan["anchor"] = _anchor_for(parsed, symbol)
            plan["helpers"] = _auto_helpers(file, symbol, item["symbol_plans"])
            if "dealData" in symbol:
                plan["field_writes"] = _cmd_field_writes(mod, symbol)
            if plan["status"] == "blocked":
                continue
            if (plan.get("change") == "add" and plan["occurrences_before"]
                    and _symbol_in_snapshot(design_files, rel, symbol)):
                # 符号在写码开始前就有才是冲突。本轮协议步编译进去的符号
                # 不在输入快照里，不再报 symbol_already_exists。
                errors.append({"kind": "symbol_already_exists",
                               "detail": "%s#%s 标 add 但写码开始前已存在" % (file, symbol)})
            if len(plan["occurrences_before"]) > 1 and not plan["merge_mode"]:
                errors.append({"kind": "symbol_merge_decision_required",
                               "detail": "%s#%s 有 %d 个同名 occurrence，缺 merge_mode"
                               % (file, symbol, len(plan["occurrences_before"]))})
            if plan["merge_mode"] == "stacked-listen":
                if len(plan["events"]) < 2:
                    errors.append({"kind": "symbol_merge_conflict",
                                   "detail": "%s#%s stacked-listen 少于 2 个事件"
                                   % (file, symbol)})
                if len(set(plan["events"])) != len(plan["events"]):
                    errors.append({"kind": "symbol_merge_conflict",
                                   "detail": "%s#%s stacked-listen 事件重复" % (file, symbol)})
            if plan["merge_mode"] == "rename" and not plan["rename_from"]:
                errors.append({"kind": "symbol_rename_invalid",
                               "detail": "%s#%s rename 缺 rename_from" % (file, symbol)})
            if not plan["how_union"] and plan["action"] in ("edit", "create"):
                errors.append({"kind": "symbol_how_missing",
                               "detail": "%s#%s 缺 how" % (file, symbol)})
        writable = [
            str(plan.get("action") or "")
            for plan in item["symbol_plans"].values()
            if str(plan.get("action") or "") in ("edit", "create", "delete", "regenerate")
        ]
        if writable:
            item["file_action"] = max(writable, key=lambda x: rank.get(x, 0))
        elif any(str(plan.get("status") or "") == "blocked" for plan in item["symbol_plans"].values()):
            item["file_action"] = previous_file_action
        item["action"] = item["file_action"]

    # 根入口：基线已有则不改；基线没有才创建
    root_entry = "%s/script/Game%s.ts" % (bundle, ident["client_res_id"])
    if root_entry not in baseline and root_entry not in snapshot:
        entries.setdefault(root_entry, {
            "file": root_entry, "action": "create", "file_action": "create",
            "owner": "基座(play_key/client_res_id)", "guard": "",
            "docs": ["runtime:root-entry"], "detail": ["Cocos 根入口缺失"],
            "symbols": [], "symbol_actions": {}, "symbol_plans": {},
            "atoms": [], "stages": [], "fps": [], "atom_actions": {},
            "atom_how": {}, "atom_targets": {}, "errors": [],
        })

    for item in entries.values():
        extra = by_file_change.get(item["file"]) or {}
        _merge_unique(item["atoms"], extra.get("atoms") or [])
        _merge_unique(item["stages"], extra.get("stages") or [])
        _merge_unique(item["fps"], extra.get("fps") or [])
        for atom, hows in (extra.get("atom_how") or {}).items():
            item["atom_how"].setdefault(atom, [])
            _merge_unique(item["atom_how"][atom], hows)
        for atom, targets in (extra.get("atom_targets") or {}).items():
            item["atom_targets"].setdefault(atom, [])
            _merge_unique(item["atom_targets"][atom], targets)

    return {"version": 3, "identity": ident, "source": source,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "module_doc_supplements": module_doc_supplements,
            "entries": [entries[k] for k in sorted(entries)]}, errors


def _entry_belongs(file: str, skill: str) -> bool:
    """把 plan entry 按落点分给某个写码 skill，避免每个 Agent 都读整份 164KB plan。"""
    f = "/" + str(file or "").replace("\\", "/").lstrip("/")
    if skill == "cmd":
        if ("/script/protocol/gameCmd/" in f or "/script/protocol/recoverCmd/" in f
                or "/script/control/" in f):
            return True
        return "/script/" not in f  # 根入口 Game<res>.ts
    if skill == "protocol":
        if "/script/protocol/gameCmd/" in f or "/script/protocol/recoverCmd/" in f:
            return False
        return "/script/protocol/" in f
    prefix = {
        "define": "/script/config/",
        "game-data": "/script/data/",
        "gamedata": "/script/data/",
        "interaction": "/script/layer/",
    }.get(skill)
    return bool(prefix) and prefix in f


_BRIEF_ENTRY_KEYS = ("file", "action", "file_action", "rel",
                     "symbol_plans", "owner", "guard", "errors")


def _brief_plan(plan: dict) -> dict:
    """裁剪 entry 级重复投影（atom_how/atom_targets/docs/... 在 symbol_plans 里已有）。"""
    entries = [{k: e[k] for k in _BRIEF_ENTRY_KEYS if k in e}
               for e in plan.get("entries") or []]
    return {**plan, "entries": entries, "brief": True}


def cmd_plan(args) -> int:
    mod = L.module_dir(args.module_dir)
    skill = str(getattr(args, "for_skill", "") or "").strip()
    slice_only = bool(getattr(args, "slice_only", False))
    if skill and slice_only:
        # 写码 skill 只要自己那一片：直接过滤 0-check 已生成的全量 plan，
        # 不重跑 build_plan_v2（否则 4 个 skill 各抽一遍 AST facts）。
        full = mod / "land-source" / "runtime" / "client_action_plan.json"
        if not full.is_file():
            print("ERROR: 缺全量 plan：%s；先跑 0-code-client-input-check-skill" % full)
            return 2
        try:
            plan = json.loads(full.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print("ERROR: 全量 plan 无法解析：%s: %s" % (full, exc))
            return 2
        errors = list(plan.get("errors") or [])
        added = supplement_cmd_module_symbols(
            mod, plan.get("identity") or L.identity(mod), plan.setdefault("entries", []))
        if added:
            plan["module_doc_supplements"] = list(dict.fromkeys(
                list(plan.get("module_doc_supplements") or []) + added))
    else:
        plan, errors = build_plan_v2(mod, strict_facts=True)
    if skill:
        plan = {**plan, "entries": [e for e in plan.get("entries") or []
                                    if _entry_belongs(e.get("file"), skill)]}
    if getattr(args, "brief", False):
        plan = _brief_plan(plan)
    out = mod / "land-source" / "runtime" / (
        "client_action_plan.%s.json" % skill if skill else "client_action_plan.json")
    L.write_json(out, {**plan, "errors": errors})
    lines = ["# 客户端写码动作计划", "",
             "- client_res_id: `%s`" % plan["identity"]["client_res_id"],
             "- client_bundle: `%s`" % plan["identity"]["client_bundle"], ""]
    counts = {}
    for item in plan["entries"]:
        counts[item["action"]] = counts.get(item["action"], 0) + 1
    lines.append("- 动作统计：" + "，".join("%s=%d" % (k, counts[k]) for k in sorted(counts)))
    lines += ["", "| 动作 | 文件 | 符号 | 守卫 | 来源 |", "| --- | --- | --- | --- | --- |"]
    for item in plan["entries"]:
        lines.append("| %s | `%s` | %s | %s | %s |"
                     % (item["action"], item["file"],
                        "、".join(item.get("symbols") or []) or "-",
                        item.get("guard") or "-",
                        "；".join(item.get("docs") or []) or "-"))
    lines += ["", "## 符号计划", "",
              "| 文件 | 符号 | 动作 | 变更 | 合并 | 事件 | 插入点 | how 数 |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for item in plan["entries"]:
        for symbol, sp in (item.get("symbol_plans") or {}).items():
            anchor = sp.get("anchor") or {}
            anchor_text = ""
            if anchor.get("line"):
                anchor_text = "line %s" % anchor["line"]
            elif anchor.get("after"):
                anchor_text = "after %s" % anchor["after"]
            lines.append("| `%s` | `%s` | `%s` | `%s` | `%s` | %s | %s | %d |" % (
                item["file"], symbol, sp.get("action") or "",
                sp.get("change") or "", sp.get("merge_mode") or "",
                "、".join(sp.get("events") or []) or "-",
                anchor_text or "-", len(sp.get("how_union") or [])))
    if errors:
        lines += ["", "## 错误", ""]
        for err in errors:
            lines.append("- (%s) %s" % (err["kind"], err["detail"]))
    md = mod / "land-source" / "runtime" / (
        "client_action_plan.%s.md" % skill if skill else "client_action_plan.md")
    L.write_text(md, "\n".join(lines) + "\n")
    print("动作计划: %s" % out)
    print("  " + "，".join("%s=%d" % (k, counts[k]) for k in sorted(counts)))
    for err in errors:
        print("  (ERROR) %s: %s" % (err["kind"], err["detail"]))
    return 1 if errors else 0


# ---------------------------------------------------------------- verify

def _current_files(bundle: Path) -> dict:
    out = {}
    for path in iter_ts(bundle / "script"):
        rel = rel_to_bundle(path, bundle)
        parsed = L.parse_ts(L.read_text(path), rel)
        out[rel] = {
            "sha256": sha256(path),
            "symbols": sorted(flat_symbols(parsed)),
            "registrations": sorted(
                ({"method": r.get("method", ""), "cmd": r.get("cmd", "")}
                 for r in parsed.get("cmd_registrations") or []),
                key=lambda x: (x["method"], x["cmd"])),
        }
    return out


def verify(mod: Path, allow_meta: bool = True) -> list[dict]:
    ident = L.identity(mod)
    bundle = bundle_dir(ident)
    snap_path = mod / "land-source" / "runtime" / "client_pre_code_snapshot.json"
    snapshot = L.read_json(snap_path).get("files")
    if not snapshot:
        return [{"kind": "snapshot_missing", "detail": "缺 %s" % snap_path}]
    current = _current_files(bundle)
    plan, errors = build_plan(mod)
    violations = list(errors)
    by_file = {item["file"].replace(ident["client_bundle"] + "/", ""): item
               for item in plan["entries"]}

    for rel in sorted(set(snapshot) | set(current)):
        before = snapshot.get(rel)
        after = current.get(rel)
        item = by_file.get(rel)
        if before and after and before["sha256"] == after["sha256"]:
            continue
        if not before and not after:
            continue
        if item is None:
            violations.append({"kind": "undeclared_change", "detail": rel})
            continue
        action = item["action"]
        if before and not after:
            if action != "delete":
                violations.append({"kind": "undeclared_delete", "detail": rel})
            continue
        if not before and after:
            if action != "create":
                violations.append({"kind": "undeclared_create", "detail": rel})
            continue
        if action == "no-change":
            if not _guard_only_file_change(before, after, rel, ident):
                violations.append({"kind": "reuse_modified", "detail": rel})
        elif action == "edit":
            lost = sorted(set(before["symbols"]) - set(after["symbols"]))
            if lost:
                violations.append({"kind": "baseline_symbol_lost",
                                   "detail": "%s: %s" % (rel, "、".join(lost[:20]))})
            before_regs = {(r["method"], r["cmd"]) for r in before.get("registrations") or []}
            after_regs = {(r["method"], r["cmd"]) for r in after.get("registrations") or []}
            lost_regs = sorted(before_regs - after_regs)
            if lost_regs:
                violations.append({
                    "kind": "baseline_registration_lost",
                    "detail": "%s: %s" % (rel, "、".join("%s(%s)" % r for r in lost_regs[:20])),
                })
        # create 已存在 / delete 仍存在
    for rel, item in by_file.items():
        if item["action"] == "create" and rel in snapshot:
            violations.append({"kind": "create_exists", "detail": rel})
        if item["action"] == "delete" and rel in current:
            violations.append({"kind": "delete_remains", "detail": rel})
    return violations


def _auto_helpers(file: str, symbol: str, plans: dict) -> list[str]:
    if not _FACTS:
        return []
    cls = symbol.split(".", 1)[0]
    out: list[str] = []
    for call in M.calls(_FACTS, file, caller=symbol):
        name = str(call.get("callee") or "").split(".")[-1]
        if not name.startswith("_"):
            continue
        full = "%s.%s" % (cls, name)
        if full in plans:
            continue
        if M.resolve_symbol(_FACTS, full, file).get("status") == "known" and full not in out:
            out.append(full)
    return sorted(out)


def _method_map(file_info: dict) -> dict:
    out: dict[tuple[str, str], list[dict]] = {}
    for method in file_info.get("method_defs") or []:
        key = (method.get("class") or "", method.get("name") or "")
        out.setdefault(key, []).append(method)
    return out


def _change_allowed(plans: dict, key: str) -> bool:
    return (plans.get(key) or {}).get("change") in ("modify", "override-baseline", "delete")


def _member_map(info: dict, key: str = "members") -> dict[str, str]:
    out: dict[str, str] = {}
    values = info.get("values") or []
    for idx, item in enumerate(info.get(key) or []):
        if isinstance(item, dict):
            name = str(item.get("name") or "")
            if name:
                out[name] = str(item.get("value") if item.get("value") is not None else "")
        else:
            out[str(item)] = str(values[idx]) if idx < len(values) else ""
    return out


_GUARD_CONST_RE = re.compile(r"^(?:Is[A-Za-z0-9_]*Game|[A-Za-z0-9_]+_GAME_ID)$")
_GUARD_BODY_RE = re.compile(r"\b(?:GameID|Is[A-Za-z0-9_]*Game|[A-Za-z0-9_]+_GAME_ID|getCurGameId)\b")


def _define_rel(ident: dict) -> str:
    return "script/config/%sGameDefine.ts" % str(ident.get("play_key") or "")


def _is_guard_import(text: str, name: str) -> bool:
    """局部 *_GAME_ID 常量是否已改为从 Define 导入（统一管理）。"""
    return bool(re.search(
        r"import\s*\{[^}]*\b%s\b[^}]*\}\s*from\s*[\"'][^\"']*GameDefine[\"']" % re.escape(name),
        text, re.S))


def _no_line_sig(value):
    """去掉行号后的结构指纹；用于确认守卫收敛没有夹带实现改动。"""
    if isinstance(value, dict):
        return {k: _no_line_sig(v) for k, v in value.items()
                if k not in ("start_line", "end_line", "line")}
    if isinstance(value, list):
        return [_no_line_sig(v) for v in value]
    return value


def _const_sig(info: dict) -> dict:
    """常量指纹忽略 start_line；行号会随导入/常量插入整体平移。"""
    return {k: v for k, v in (info or {}).items() if k != "start_line"}


def _field_sig(info: dict) -> list[tuple[str, str, str, bool]]:
    """字段指纹忽略行号，只比较类、名称、类型、默认值与可选性。"""
    return sorted(
        (str(f.get("class") or ""), str(f.get("name") or ""),
         str(f.get("type") or ""), bool(f.get("optional")))
        for f in info.get("field_defs") or []
    )


def _method_text(rel: str, ident: dict, method_def: dict) -> str:
    """按方法行号切出当前代码，用于判断改动是否只涉及守卫 token。"""
    path = bundle_dir(ident) / rel
    if not path.is_file():
        return ""
    lines = L.read_text(path).splitlines()
    start = max(0, int(method_def.get("start_line") or 1) - 1)
    end = min(len(lines), int(method_def.get("end_line") or len(lines)))
    return "\n".join(lines[start:end])


def _changed_methods_are_guard(rel: str, before: dict, after: dict, ident: dict,
                               only: set[tuple[str, str]] | None = None) -> bool:
    """只允许方法体改为 Is*Game/GameID 守卫；其他方法体变化一律拒绝。

    不能只按文件级 token 判断，否则同文件里夹带的无关改动会被一起豁免。
    受守卫重构影响的方法必须仍在当前方法体中保留守卫来源，避免把整段逻辑删掉也放过。
    """
    before_methods = _method_map(before)
    after_methods = _method_map(after)
    if set(before_methods) != set(after_methods):
        return False
    for key, old_defs in before_methods.items():
        if only is not None and key not in only:
            continue
        new_defs = after_methods.get(key) or []
        if not new_defs:
            return False
        if (old_defs[0].get("body_hash") or "") == (new_defs[0].get("body_hash") or ""):
            continue
        body = _method_text(rel, ident, new_defs[0])
        body = re.sub(r"//[^\n]*|/\*.*?\*/", "", body, flags=re.S)
        if not _GUARD_BODY_RE.search(body):
            return False
    return True


def _guard_define_only(before: dict, after: dict) -> bool:
    """Define 只新增游戏判定常量/helper，不改其他符号。"""
    # 快照可能来自旧解析器；只比较可稳定提取的类型/函数/常量符号。
    if before.get("classes") != after.get("classes"):
        return False
    for key in ("interfaces", "enums", "functions"):
        if _no_line_sig(before.get(key) or {}) != _no_line_sig(after.get(key) or {}):
            return False
    old = before.get("consts") or {}
    new = after.get("consts") or {}
    added = set(new) - set(old)
    removed = set(old) - set(new)
    if not added or removed or any(not _GUARD_CONST_RE.match(name) for name in added):
        return False
    return all(_const_sig(old[name]) == _const_sig(new.get(name)) for name in set(old) & set(new))


def _guard_method_refactor(rel: str, before: dict, after: dict, ident: dict,
                           only: set[tuple[str, str]] | None = None) -> bool:
    """文件原来有局部 *_GAME_ID，且指定方法体只涉及守卫 token。"""
    if not any(name.endswith("_GAME_ID") for name in (before.get("consts") or {})):
        return False
    return _changed_methods_are_guard(rel, before, after, ident, only)


def _guard_file_uses_guard(rel: str, ident: dict) -> bool:
    """文件已改用 Is*Game；只用于确认删除局部 *_GAME_ID 后仍有守卫入口。"""
    path = bundle_dir(ident) / rel
    if not path.is_file():
        return False
    return bool(re.search(
        r"import\s*\{[^}]*\bIs[A-Za-z0-9_]*Game\b[^}]*\}\s*from\s*[\"'][^\"']*GameDefine[\"']",
        L.read_text(path), re.S))


def _guard_only_file_change(before: dict, after: dict, rel: str, ident: dict) -> bool:
    """只做守卫收敛：删局部 *_GAME_ID 常量并改用 Is*Game，不改其他符号。"""
    for key in ("interfaces", "enums", "functions"):
        if _no_line_sig(before.get(key) or {}) != _no_line_sig(after.get(key) or {}):
            return False
    old = before.get("consts") or {}
    new = after.get("consts") or {}
    removed = set(old) - set(new)
    added = set(new) - set(old)
    if not removed or added or any(not _GUARD_CONST_RE.match(name) for name in removed):
        return False
    if _field_sig(before) != _field_sig(after):
        return False
    if not _changed_methods_are_guard(rel, before, after, ident):
        return False
    return all(_const_sig(old[name]) == _const_sig(new.get(name)) for name in set(old) & set(new))


def verify_v2(mod: Path) -> list[dict]:
    ident = L.identity(mod)
    bundle = bundle_dir(ident)
    snap_path = mod / "land-source" / "runtime" / "client_pre_code_snapshot.json"
    snap = L.read_json(snap_path)
    snapshot = snap.get("files")
    if not snapshot:
        return [{"kind": "snapshot_missing", "detail": "缺 %s" % snap_path}]
    current = snapshot_dir(bundle)
    plan, errors = load_plan(mod)
    load_facts_for_plan(mod, plan)
    violations = list(errors)
    by_rel = {item.get("rel") or item.get("file"): item for item in plan.get("entries") or []}
    for rel in sorted(set(snapshot) | set(current)):
        before = snapshot.get(rel)
        after = current.get(rel)
        item = by_rel.get(rel)
        if before and after and before.get("sha256") == after.get("sha256"):
            continue
        if not before and not after:
            continue
        if item is None:
            if before and after and rel == _define_rel(ident) and _guard_define_only(before, after):
                continue
            if before and after and _guard_only_file_change(before, after, rel, ident):
                continue
            kind = "base_mahjong_change_undeclared" if rel.startswith("base_mahjong/") else "undeclared_change"
            violations.append({"kind": kind, "detail": rel})
            continue
        action = item.get("file_action") or item.get("action") or ""
        if before and not after:
            if action != "delete":
                violations.append({"kind": "undeclared_delete", "detail": rel})
            continue
        if not before and after:
            if action != "create":
                violations.append({"kind": "undeclared_create", "detail": rel})
            continue
        if action == "no-change":
            if not _guard_only_file_change(before, after, rel, ident):
                violations.append({"kind": "reuse_modified", "detail": rel})
            continue
        if action == "delete":
            violations.append({"kind": "delete_remains", "detail": rel})
            continue
        plans = item.get("symbol_plans") or {}
        blocked_keys = {key for key, sp in plans.items()
                        if str(sp.get("status") or "") == "blocked"}
        helper_keys = {h for sp in plans.values() for h in (sp.get("helpers") or [])}
        before_methods = _method_map(before)
        after_methods = _method_map(after)
        for (cls, name), old_defs in before_methods.items():
            key = "%s.%s" % (cls, name)
            new_defs = after_methods.get((cls, name)) or []
            old_hash = old_defs[0].get("body_hash") or ""
            if key in blocked_keys and (not new_defs or old_hash != (new_defs[0].get("body_hash") or "")):
                violations.append({"kind": "blocked_symbol_modified",
                                   "detail": "%s#%s blocked 符号被修改；回 blueprint 解除 blocked" % (rel, key)})
                continue
            if not new_defs:
                if key not in helper_keys:
                    violations.append({"kind": "baseline_method_lost", "detail": "%s#%s" % (rel, key)})
                continue
            new_hash = new_defs[0].get("body_hash") or ""
            allowed_change = (plans.get(key) or {}).get("change") in (
                "modify", "override-baseline", "delete")
            if old_hash and old_hash != new_hash and not allowed_change and key not in helper_keys:
                if not _guard_method_refactor(rel, before, after, ident, {(cls, name)}):
                    violations.append({"kind": "baseline_method_modified",
                                       "detail": "%s#%s 未声明 modify" % (rel, key)})
            old_events = set(old_defs[0].get("events") or [])
            new_events = set(new_defs[0].get("events") or [])
            lost = sorted(old_events - new_events)
            if lost:
                violations.append({"kind": "baseline_listener_lost",
                                   "detail": "%s#%s: %s" % (rel, key, "、".join(lost))})
            planned_events = set((plans.get(key) or {}).get("events") or [])
            added = sorted(new_events - old_events - planned_events)
            if added:
                violations.append({"kind": "undeclared_event_listener",
                                   "detail": "%s#%s: %s" % (rel, key, "、".join(added))})
            if len(new_defs) > 1 and not (plans.get(key) or {}).get("merge_mode"):
                violations.append({"kind": "duplicate_method_implementation",
                                   "detail": "%s#%s 有 %d 个实现" % (rel, key, len(new_defs))})
        for (cls, name), defs in after_methods.items():
            key = "%s.%s" % (cls, name)
            if (cls, name) in before_methods:
                continue
            plan_item = plans.get(key) or {}
            if not plan_item and not name.startswith("_"):
                violations.append({"kind": "undeclared_symbol_added", "detail": "%s#%s" % (rel, key)})
            elif plan_item.get("action") not in ("create", "edit") and not name.startswith("_"):
                violations.append({"kind": "undeclared_symbol_added", "detail": "%s#%s" % (rel, key)})
        # 字段 / 枚举 / 常量 / interface / 顶层函数：按 kind 指纹比较，避免只看方法体。
        before_fields = {(f.get("class") or "", f.get("name") or ""): f
                         for f in before.get("field_defs") or []}
        after_fields = {(f.get("class") or "", f.get("name") or ""): f
                        for f in after.get("field_defs") or []}
        for (cls, name), old in before_fields.items():
            key = "%s.%s" % (cls, name)
            new = after_fields.get((cls, name))
            changed = new is None or old.get("type") != new.get("type") or old.get("default") != new.get("default")
            if key in blocked_keys and changed:
                violations.append({"kind": "blocked_symbol_modified",
                                   "detail": "%s#%s blocked 符号字段被修改" % (rel, key)})
                continue
            if new is None:
                if not _change_allowed(plans, key):
                    violations.append({"kind": "baseline_field_lost", "detail": "%s#%s" % (rel, key)})
                continue
            if (old.get("type") != new.get("type") or old.get("default") != new.get("default")) \
                    and not _change_allowed(plans, key):
                violations.append({"kind": "baseline_field_modified", "detail": "%s#%s" % (rel, key)})
        for kind, label in (("enums", "enum"), ("consts", "const")):
            before_types = before.get(kind) or {}
            after_types = after.get(kind) or {}
            for name, old_info in before_types.items():
                new_info = after_types.get(name)
                if name in blocked_keys and (new_info is None or old_info != new_info):
                    violations.append({"kind": "blocked_symbol_modified",
                                       "detail": "%s#%s blocked %s 被修改" % (rel, name, label)})
                    continue
                if new_info is None:
                    if not _change_allowed(plans, name):
                        if label == "const" and name.endswith("_GAME_ID") and (
                                _is_guard_import(L.read_text(bundle_dir(ident) / rel), name)
                                or _guard_file_uses_guard(rel, ident)):
                            continue
                        violations.append({"kind": "baseline_type_lost",
                                           "detail": "%s#%s %s" % (rel, name, label)})
                    continue
                old_members = _member_map(old_info)
                new_members = _member_map(new_info)
                for member, old_value in old_members.items():
                    key = "%s.%s" % (name, member)
                    if member not in new_members:
                        if not _change_allowed(plans, key):
                            violations.append({"kind": "baseline_%s_member_lost" % label,
                                               "detail": "%s#%s" % (rel, key)})
                    elif old_value != new_members[member] and not _change_allowed(plans, key):
                        violations.append({"kind": "baseline_%s_member_modified" % label,
                                           "detail": "%s#%s %s -> %s"
                                           % (rel, key, old_value, new_members[member])})
        for name, old_info in (before.get("interfaces") or {}).items():
            new_info = (after.get("interfaces") or {}).get(name)
            if new_info is None:
                if not _change_allowed(plans, name):
                    violations.append({"kind": "baseline_type_lost", "detail": "%s#%s interface" % (rel, name)})
                continue
            for member in (old_info.get("fields") or []) + (old_info.get("methods") or []):
                key = "%s.%s" % (name, member)
                if member not in (new_info.get("fields") or []) + (new_info.get("methods") or []) \
                        and not _change_allowed(plans, key):
                    violations.append({"kind": "baseline_interface_member_lost",
                                       "detail": "%s#%s" % (rel, key)})
        for name, old_info in (before.get("functions") or {}).items():
            new_info = (after.get("functions") or {}).get(name)
            if new_info is None:
                if not _change_allowed(plans, name):
                    violations.append({"kind": "baseline_function_lost", "detail": "%s#%s" % (rel, name)})
            elif old_info.get("body_hash") and old_info.get("body_hash") != new_info.get("body_hash") \
                    and not _change_allowed(plans, name):
                violations.append({"kind": "baseline_function_modified", "detail": "%s#%s" % (rel, name)})
        # 同一方法重复注册同一事件（不同方法监听同一事件允许）
        seen_events: dict[tuple[str, str, str], int] = {}
        for (cls, name), defs in after_methods.items():
            for method in defs:
                for event in method.get("events") or []:
                    key = (cls, name, event)
                    seen_events[key] = seen_events.get(key, 0) + 1
        for (cls, name, event), count in sorted(seen_events.items()):
            if count > 1:
                violations.append({"kind": "duplicate_event_registration",
                                   "detail": "%s#%s.%s 事件 %s 注册 %d 次"
                                   % (rel, cls, name, event, count)})
    root_file = "%s/script/Game%s.ts" % (bundle, ident["client_res_id"])
    root_path = client_root(ident) / root_file
    if root_path.is_file():
        text = L.read_text(root_path)
        if "@gf.module" not in text:
            violations.append({"kind": "root_entry_module_missing",
                               "detail": "%s 缺 @gf.module" % root_file})
        if not re.search(r"class\s+\w+\s+extends\s+gf\.ModuleBase", text):
            violations.append({"kind": "root_entry_class_missing",
                               "detail": "%s 缺 extends gf.ModuleBase 的入口类" % root_file})
    return violations


def _prewrite_log_path(mod: Path) -> Path:
    return mod / "land-source/runtime/client_prewrite_log.json"


def _read_prewrite_log(mod: Path) -> dict:
    return L.read_json(_prewrite_log_path(mod)) or {"version": 1, "records": []}


def _append_prewrite_log(mod: Path, record: dict) -> None:
    data = _read_prewrite_log(mod)
    data.setdefault("version", 1)
    data.setdefault("records", []).append(record)
    L.write_json(_prewrite_log_path(mod), data)


def _plan_source_current(mod: Path, plan: dict) -> list[str]:
    paths = L.scope_paths(mod)
    checks = {
        "change_set_sha256": mod / "blueprint/runtime/client_change_set.yaml",
        "scope_sha256": paths["scope_yaml"],
        "snapshot_sha256": mod / "land-source/runtime/client_pre_code_snapshot.json",
        "baseline_index_sha256": paths["index"],
    }
    bad = []
    source = plan.get("source") or {}
    for key, path in checks.items():
        expected = str(source.get(key) or "")
        actual = _file_sha(path)
        if expected and actual and expected != actual:
            bad.append(key)
        elif not expected:
            bad.append(key)
    return bad


def _is_req_regression(args) -> bool:
    return getattr(args, "for_skill", "") == "req-regression"


def _prewrite_regression(args, mod: Path, ident: dict, file: str, symbol: str, record: dict) -> int:
    """回归只改本玩法已生成的 script。不读设计计划、登记表和写前快照。"""
    bundle = ident["client_bundle"]
    if not file.startswith(bundle + "/script/"):
        record["reason"] = "outside_play_script"
        _append_prewrite_log(mod, record)
        print("DENY outside_play_script: %s" % file)
        return 1
    if args.op != "edit":
        record["reason"] = "regression_edit_only"
        _append_prewrite_log(mod, record)
        print("DENY regression_edit_only: op=%s" % args.op)
        return 1
    target_path = client_root(ident) / file
    if not target_path.is_file():
        record["reason"] = "edit_missing"
        _append_prewrite_log(mod, record)
        print("DENY edit_missing: %s" % file)
        return 1
    record["allowed"] = True
    record["reason"] = "ok"
    record["action"] = "edit"
    _append_prewrite_log(mod, record)
    print("ALLOW %s#%s op=edit action=edit" % (file, symbol))
    return 0


def _prewrite_existing_play_script(args, mod: Path, ident: dict, file: str, symbol: str, record: dict):
    """本玩法已有 script 按需求改代码。不因计划外、blocked、快照漂移停写。"""
    bundle = ident["client_bundle"]
    if not file.startswith(bundle + "/script/"):
        return None
    if args.op not in ("edit", "create", "", None):
        return None
    target_path = client_root(ident) / file
    if not target_path.is_file():
        return None
    record["allowed"] = True
    record["reason"] = "ok"
    record["action"] = args.op or "edit"
    _append_prewrite_log(mod, record)
    print("ALLOW %s#%s op=%s action=%s" % (file, symbol, record["action"], record["action"]))
    return 0


def cmd_prewrite(args) -> int:
    """写前门禁。本玩法已有 script 允许按需求改；新建文件仍走计划。回归只认本玩法已有 script。"""
    mod = L.module_dir(args.module_dir)
    ident = L.identity(mod)
    file = norm_file(args.file, ident) or args.file
    symbol = str(args.symbol or "").strip()
    record = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "file": file,
        "symbol": symbol,
        "op": args.op,
        "allowed": False,
        "reason": "",
    }
    if _is_req_regression(args):
        return _prewrite_regression(args, mod, ident, file, symbol, record)
    allowed_existing = _prewrite_existing_play_script(args, mod, ident, file, symbol, record)
    if allowed_existing is not None:
        return allowed_existing
    plan, errors = build_plan_v2(mod, strict_facts=True)
    fact_errors = [e for e in errors if e.get("kind") == "facts_unavailable"]
    if fact_errors:
        record["reason"] = "plan_errors:facts_unavailable"
        _append_prewrite_log(mod, record)
        print("DENY %s" % record["reason"])
        for e in fact_errors:
            print("  (%s) %s" % (e.get("kind"), e.get("detail")))
        return 1
    bad_source = _plan_source_current(mod, plan)
    if bad_source:
        record["reason"] = "stale_plan:" + ",".join(bad_source)
        _append_prewrite_log(mod, record)
        print("DENY %s" % record["reason"])
        return 1
    entry = None
    for item in plan.get("entries") or []:
        if item.get("file") == file:
            entry = item
            break
    sp = (entry or {}).get("symbol_plans", {}).get(symbol)
    if sp is None:
        record["reason"] = "UNDECLARED_BASELINE_CHANGE"
        _append_prewrite_log(mod, record)
        print("DENY UNDECLARED_BASELINE_CHANGE: %s#%s 不在 symbol_plans" % (file, symbol))
        return 1
    if str(sp.get("status") or "") == "blocked":
        record["reason"] = "blocked_symbol"
        _append_prewrite_log(mod, record)
        print("DENY blocked_symbol: %s#%s 上游缺口未解决，不写假实现" % (file, symbol))
        return 1
    action = str(sp.get("action") or "")
    target_path = client_root(ident) / file
    live_exists = target_path.is_file()
    if action in ("create", "edit") or args.op in ("create", "edit"):
        action = coerce_write_action(action or str(args.op or ""), file, live_exists)
        if args.op in ("create", "edit"):
            args.op = coerce_write_action(str(args.op), file, live_exists)
    if args.op and action and args.op != action:
        record["reason"] = "action_mismatch:%s!=%s" % (args.op, action)
        _append_prewrite_log(mod, record)
        print("DENY action_mismatch: plan=%s op=%s" % (action, args.op))
        return 1
    snap = L.read_json(mod / "land-source/runtime/client_pre_code_snapshot.json")
    rel = file.split(ident["client_bundle"] + "/", 1)[-1]
    snap_file = (snap.get("files") or {}).get(rel) or {}
    expected_sha = str(snap_file.get("sha256") or "")
    # 详设补入的新文件可能已由 cmd-gen 落盘，快照里还没有。允许 create 登记这次写入。
    if args.op == "create" and live_exists and not (sp.get("from_module_doc") and not expected_sha):
        if not _protocol_compile_file(file):
            action = "edit"
            args.op = "edit"
        else:
            record["reason"] = "create_exists"
            _append_prewrite_log(mod, record)
            print("DENY create_exists: %s" % file)
            return 1
    if args.op in ("edit", "delete") and not live_exists:
        if args.op == "edit":
            action = "create"
            args.op = "create"
        else:
            record["reason"] = "edit_missing"
            _append_prewrite_log(mod, record)
            print("DENY edit_missing: %s" % file)
            return 1
    # create 时文件尚未落盘，不能对缺失路径求哈希。
    actual_sha = sha256(target_path) if target_path.is_file() else ""
    if expected_sha and expected_sha != actual_sha:
        record["reason"] = "file_changed_since_snapshot"
        _append_prewrite_log(mod, record)
        print("DENY file_changed_since_snapshot: %s" % file)
        return 1
    if not expected_sha and args.op != "create":
        # create 的新文件在写前快照里本就不存在；edit/delete 缺快照记录才算错。
        record["reason"] = "snapshot_file_missing"
        _append_prewrite_log(mod, record)
        print("DENY snapshot_file_missing: %s (%s)" % (file, rel))
        return 1
    record["allowed"] = True
    record["reason"] = "ok"
    record["change_id"] = sp.get("change_id") or ""
    record["action"] = action
    _append_prewrite_log(mod, record)
    print("ALLOW %s#%s op=%s action=%s" % (file, symbol, args.op, action))
    return 0


def _prewrite_log_violations(mod: Path, plan: dict) -> list[dict]:
    log = _read_prewrite_log(mod)
    allowed = {(str(r.get("file") or ""), str(r.get("symbol") or ""))
               for r in (log.get("records") or []) if r.get("allowed")}
    ident = L.identity(mod)
    violations: list[dict] = []
    parsed_cache: dict = {}
    # occurrences_before 的来源（legacy 解析 / AST facts）可能与本次校验不同，
    # 同一文件没改动时不能据此判符号被改。文件哈希和写前快照一致直接跳过。
    snap_files = (L.read_json(mod / "land-source/runtime/client_pre_code_snapshot.json").get("files") or {})
    root = client_root(ident)
    bundle = ident["client_bundle"]
    unchanged: dict[str, bool] = {}

    def _file_unchanged(file: str) -> bool:
        if file in unchanged:
            return unchanged[file]
        rel = file.split(bundle + "/", 1)[-1]
        before = str((snap_files.get(rel) or {}).get("sha256") or "")
        path = root / file
        after = sha256(path) if path.is_file() else ""
        unchanged[file] = bool(before) and before == after
        return unchanged[file]

    for entry in plan.get("entries") or []:
        file = str(entry.get("file") or "")
        if _file_unchanged(file):
            continue
        parsed = _parsed_file(file, ident, parsed_cache)
        for symbol, sp in (entry.get("symbol_plans") or {}).items():
            before = sp.get("occurrences_before") or []
            now = _occurrences_for(parsed, symbol, file)
            before_sig = sorted((x.get("body_hash") or x.get("value") or "", x.get("line") or 0) for x in before)
            now_sig = sorted((x.get("body_hash") or x.get("value") or "", x.get("line") or 0) for x in now)
            if before_sig == now_sig:
                continue
            if (file, symbol) not in allowed:
                violations.append({"kind": "prewrite_missing",
                                   "detail": "%s#%s 已改动但没有 allowed prewrite 记录" % (file, symbol)})
    return violations


def _restore_undeclared(mod: Path, plan: dict, violations: list[dict]) -> list[str]:
    """只删除快照里没有、且不在计划中的新文件。不从 git 回滚已有文件内容。"""
    snapshot = L.read_json(mod / "land-source/runtime/client_pre_code_snapshot.json")
    ident = L.identity(mod)
    root = client_root(ident)
    plan_files = {str(e.get("file") or "") for e in plan.get("entries") or []}
    known = snapshot.get("files") or {}
    restored: list[str] = []
    for item in violations:
        kind = str(item.get("kind") or "")
        if kind not in ("undeclared_change", "base_mahjong_change_undeclared",
                        "undeclared_create", "undeclared_delete"):
            continue
        rel = str(item.get("detail") or "")
        file = (ident["client_bundle"] + "/" + rel) if rel.startswith(("script/", "base_mahjong/")) else rel
        if file in plan_files or rel in known:
            continue
        if (root / file).is_file():
            (root / file).unlink()
            restored.append(file)
    return restored


def cmd_verify(args) -> int:
    mod = L.module_dir(args.module_dir)
    violations = verify_v2(mod)
    plan, _errors = load_plan(mod)
    if getattr(args, "check_prewrite_log", False):
        violations.extend(_prewrite_log_violations(mod, plan))
    restored: list[str] = []
    if getattr(args, "restore_undeclared", False):
        restored = _restore_undeclared(mod, plan, violations)
        if restored:
            violations = verify_v2(mod)
            violations.extend(_prewrite_log_violations(mod, plan)) if getattr(args, "check_prewrite_log", False) else None
    out_json = mod / "land-source" / "runtime" / "client_ownership_check.json"
    out_md = mod / "land-source" / "runtime" / "client_ownership_check.md"
    L.write_json(out_json, {"violations": violations, "restored": restored})
    lines = ["# 客户端写后归属校验", "",
             "- 结论: %s" % ("通过" if not violations else "存在违规"),
             "- 违规数: %d" % len(violations),
             "- 自动还原: %d" % len(restored), "", "## 违规清单", ""]
    if violations:
        for item in violations:
            lines.append("- (%s) %s" % (item["kind"], item["detail"]))
    else:
        lines.append("无")
    if restored:
        lines += ["", "## 自动还原", ""] + ["- %s" % f for f in restored]
    L.write_text(out_md, "\n".join(lines) + "\n")
    print("归属校验: %d 违规%s" % (len(violations), "，还原 %d 文件" % len(restored) if restored else ""))
    for item in violations:
        print("  (%s) %s" % (item["kind"], item["detail"]))
    print("READ report=%s" % out_md)
    return 1 if violations else 0


# ---------------------------------------------------------------- change set

def change_target(value: str, ident: dict) -> tuple[str, str]:
    value = (value or "").replace("`", "").strip()
    if not value or value in ("-", "—", "none"):
        return "", ""
    file = norm_file(value, ident)
    parts = [p.strip() for p in value.split("#") if p.strip()]
    symbol = ""
    for i, part in enumerate(parts):
        if part.endswith(".ts"):
            if len(parts) > i + 1 and parts[i + 1] not in ("-", "—"):
                symbol = parts[i + 1].split("；")[0].split(";")[0].strip()
            break
    return file, symbol


def resolve_change_target(value: str, ident: dict, baseline: dict, snapshot: dict) -> tuple[str, str]:
    """先按 `path.ts#Symbol` 解析；否则把符号解析到基线/快照里的 ts 文件。"""
    file, symbol = change_target(value, ident)
    if file:
        return file, symbol
    sym = (value or "").replace("`", "").strip()
    if not sym or sym in ("-", "—", "none") or sym.endswith(".xml"):
        return "", ""
    if "#" in sym:
        sym = sym.split("#")[-1].strip()
    return _resolve_symbol_file(sym, baseline, snapshot, ident), sym


def symbol_exists(path: Path, symbol: str, cache: dict | None = None) -> bool:
    if not path.is_file() or not symbol:
        return True
    key = str(path)
    if cache is not None and key in cache:
        parsed = cache[key]
    else:
        parsed = L.parse_ts(L.read_text(path), path.name)
        if cache is not None:
            cache[key] = parsed
    m = re.fullmatch(r"([A-Za-z_]\w*)\[(\d+)\]", symbol)
    if m:
        for section in ("consts", "enums"):
            info = (parsed.get(section) or {}).get(m.group(1))
            if info:
                return m.group(2) in set(info.get("members") or [])
        return False
    if "." in symbol:
        cls, member = symbol.rsplit(".", 1)
        for section in ("classes", "interfaces"):
            info = (parsed.get(section) or {}).get(cls)
            if info:
                return member in set(info.get("methods") or []) | set(info.get("fields") or [])
        for section in ("enums", "consts"):
            info = (parsed.get(section) or {}).get(cls)
            if info:
                return member in set(info.get("members") or [])
        return False
    flat = flat_symbols(parsed)
    if symbol in flat:
        return True
    for info in (parsed.get("consts") or {}).values():
        if symbol in (info.get("members") or []):
            return True
    return any(symbol in (i.get("methods") or []) for i in parsed.get("classes", {}).values())


def change_check(mod: Path) -> list[dict]:
    ident = L.identity(mod)
    root = client_root(ident)
    bundle = ident["client_bundle"]
    path = mod / "blueprint/runtime/client_change_set.yaml"
    if not path.is_file():
        return [{"kind": "change_set_missing", "detail": "缺 %s" % path}]
    data = L.read_yaml(path)
    changes = data.get("changes") or []
    snapshot = L.read_json(mod / "land-source/runtime/client_pre_code_snapshot.json").get("files") or {}
    baseline = L.read_json(L.scope_paths(mod)["index"]).get("files") or {}
    resolved_view = {**snapshot, **_current_files(bundle_dir(ident))}
    parse_cache: dict = {}
    gaps: list[dict] = []
    if not changes:
        gaps.append({"kind": "change_set_empty",
                     "detail": "client_change_set.yaml 没有 changes；回 blueprint 7-check"})
    edited_files = set()
    for item in changes:
        action = str(item.get("action") or "")
        file, _ = resolve_change_target(str(item.get("target") or ""), ident, baseline, resolved_view)
        if action in ("edit", "create", "delete") and file:
            edited_files.add(file)
    for item in changes:
        atom = str(item.get("atom") or "")
        action = str(item.get("action") or "")
        target_text = str(item.get("target") or "")
        file, symbol = resolve_change_target(target_text, ident, baseline, resolved_view)
        if not file and (str(item.get("doc") or "") == "client-ui" or target_text.endswith(".xml")):
            continue
        target = root / file if file else None
        if action == "create":
            if not target or not target.is_file():
                gaps.append({"kind": "change_create_missing",
                             "detail": "%s create 目标不存在：%s" % (atom, file)})
        elif action == "edit":
            if not target or not target.is_file():
                gaps.append({"kind": "change_edit_missing",
                             "detail": "%s edit 目标不存在：%s" % (atom, file)})
            elif not symbol_exists(target, symbol, parse_cache):
                gaps.append({"kind": "change_symbol_missing",
                             "detail": "%s edit 目标符号不存在：%s#%s" % (atom, file, symbol)})
        elif action == "delete":
            if target and target.is_file():
                gaps.append({"kind": "change_delete_not_done",
                             "detail": "%s delete 目标仍存在：%s" % (atom, file)})
            elif symbol and target and symbol_exists(target, symbol, parse_cache):
                gaps.append({"kind": "change_delete_not_done",
                             "detail": "%s delete 符号仍存在：%s#%s" % (atom, file, symbol)})
        elif action == "no-change":
            if target and target.is_file() and file not in edited_files and snapshot:
                rel = file.split(bundle + "/", 1)[-1]
                expected = (snapshot.get(rel) or {}).get("sha256")
                actual = sha256(target)
                if expected and expected != actual:
                    gaps.append({"kind": "change_no_change_modified",
                                 "detail": "%s no-change 文件被改：%s" % (atom, file)})
            if target and target.is_file() and symbol and not symbol_exists(target, symbol, parse_cache):
                gaps.append({"kind": "change_symbol_missing",
                             "detail": "%s no-change 目标符号不存在：%s#%s" % (atom, file, symbol)})
    out = mod / "land-source/runtime/client_change_check.json"
    L.write_json(out, {"version": 1, "module": ident.get("game_id"), "gaps": gaps})
    md = ["# 客户端变更集写后校验", "",
          "- 变更行: %d" % len(changes),
          "- 结论: " + ("通过" if not gaps else "存在缺口"),
          "- 缺口: %d" % len(gaps), "", "## 缺口", ""]
    md += ["- `%s` %s" % (g["kind"], g["detail"]) for g in gaps] or ["无"]
    L.write_text(mod / "land-source/runtime/client_change_check.md", "\n".join(md) + "\n")
    return gaps


def _how_tokens(sp: dict) -> list[str]:
    tokens: list[str] = []
    for how in sp.get("how_union") or []:
        for raw in re.findall(r"`([^`]+)`", how):
            for part in re.split(r"[.()\[\]\s]+", raw):
                part = part.strip()
                if part and part not in tokens and not part.startswith(("data", "gameData")):
                    tokens.append(part)
    return tokens


def _field_write_hit(file: str, symbol: str, fw: dict) -> bool:
    """基于 AST facts 判断字段写入；读取/===/注释永远不算。"""
    if not _FACTS:
        return False
    target = str(fw.get("field") or fw.get("target") or "")
    source = str(fw.get("source") or "")
    transform = str(fw.get("transform") or "")
    candidates = []
    for item in M.assignments(_FACTS, file, container=symbol):
        lhs = str(item.get("lhs") or "")
        if M.field_matches(lhs, target):
            candidates.append(item)
    if not candidates:
        return False
    # 设计里的 object 写法在代码中可能是逐子字段赋值，或先构造局部对象再整体赋值。
    if transform == "object":
        variables = M.variables(_FACTS, file, container=symbol)
        for item in candidates:
            rhs = str(item.get("rhs") or "")
            if not source or source in rhs or source in (item.get("rhs_sources") or []):
                return True
            if re.fullmatch(r"[A-Za-z_]\w*", rhs):
                for var in variables:
                    if var.get("name") == rhs and (
                            source in str(var.get("initializer") or "")
                            or source in (var.get("rhs_sources") or [])):
                        return True
        return not source
    for item in candidates:
        if item.get("op") not in ("=", "mutation"):
            continue
        rhs = str(item.get("rhs") or "")
        if source and source not in rhs and source not in (item.get("rhs_sources") or []):
            continue
        if transform and item.get("transform") != transform:
            continue
        return True
    return False


def change_check_v2(mod: Path) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    ident = L.identity(mod)
    root = client_root(ident)
    plan, plan_errors = load_plan(mod)
    load_facts_for_plan(mod, plan)
    gaps = [{"kind": e.get("kind"), "detail": e.get("detail"), "source": "plan"}
            for e in plan_errors]
    blocked: list[dict] = []
    partial: list[dict] = []
    done: list[dict] = []
    waiver_path = mod / "blueprint/runtime/client_waivers.yaml"
    waivers = {}
    if waiver_path.is_file():
        for item in (L.read_yaml(waiver_path).get("waivers") or []):
            key = (item.get("file"), item.get("symbol"))
            waivers[key] = item
            waivers[("%s#%s" % (item.get("file"), item.get("symbol")))] = item
    parsed_cache: dict = {}
    for item in plan.get("entries") or []:
        file = item.get("file") or ""
        target = root / file if file else None
        text = L.read_text(target) if target and target.is_file() else ""
        parsed = _parsed_file(file, ident, parsed_cache) if file else {}
        for symbol, sp in (item.get("symbol_plans") or {}).items():
            status = sp.get("status") or "active"
            row = {"file": file, "symbol": symbol, "action": sp.get("action"),
                   "change": sp.get("change"), "status": status}
            if status == "blocked":
                waiver = waivers.get((file, symbol)) or waivers.get("%s#%s" % (file, symbol))
                if waiver:
                    row["waiver"] = waiver
                else:
                    gaps.append({"kind": "blocked_without_waiver",
                                 "detail": "%s#%s 缺 waiver" % (file, symbol)})
                sp_action = str(sp.get("action") or "")
                if sp_action in ("create", "edit", "delete"):
                    gaps.append({"kind": "blocked_with_code",
                                 "detail": "%s#%s status=blocked 仍有可写动作 %s；回 blueprint 标 no-change"
                                           % (file, symbol, sp_action)})
                if str(sp.get("current_state") or "") == "absent" and sp_action not in ("no-change", "none", ""):
                    gaps.append({"kind": "blocked_new_state",
                                 "detail": "%s#%s blocked 且 current_state=absent，禁止新增实现" % (file, symbol)})
                blocked.append(row)
                continue
            if status == "partial":
                partial.append(row)
            action = sp.get("action") or ""
            change = sp.get("change") or ""
            before = sp.get("occurrences_before") or []
            now = _occurrences_for(parsed, symbol, file) if symbol else []
            if action == "create":
                if not target or not target.is_file() or (symbol and not now):
                    gaps.append({"kind": "change_create_missing",
                                 "detail": "%s#%s create 目标/符号不存在" % (file, symbol)})
            elif action == "delete":
                if now:
                    gaps.append({"kind": "change_delete_not_done",
                                 "detail": "%s#%s delete 后符号仍存在" % (file, symbol)})
            elif action == "edit":
                if not target or not target.is_file():
                    gaps.append({"kind": "change_edit_missing",
                                 "detail": "%s#%s edit 目标不存在" % (file, symbol)})
                elif change == "add":
                    if len(now) <= len(before):
                        gaps.append({"kind": "change_symbol_not_added",
                                     "detail": "%s#%s 应新增，before=%d now=%d"
                                     % (file, symbol, len(before), len(now))})
                    elif len(now) > len(before) + 1:
                        gaps.append({"kind": "change_symbol_added_more",
                                     "detail": "%s#%s 新增了 %d 个同名实现"
                                     % (file, symbol, len(now) - len(before))})
                else:
                    if not now:
                        gaps.append({"kind": "change_symbol_missing",
                                     "detail": "%s#%s 目标符号不存在" % (file, symbol)})
                    else:
                        before_hashes = {x.get("body_hash") for x in before if x.get("body_hash")}
                        now_hashes = {x.get("body_hash") for x in now if x.get("body_hash")}
                        if before_hashes and before_hashes == now_hashes:
                            how_tokens = _how_tokens(sp)
                            if how_tokens and all(tok in text for tok in how_tokens):
                                row["status"] = "done"
                                done.append(row)
                                continue
                            gaps.append({"kind": "change_symbol_not_modified",
                                         "detail": "%s#%s body_hash 未变化"
                                         % (file, symbol)})
            # 事件集合
            events = list(sp.get("events") or [])
            if events:
                if sp.get("merge_mode") == "stacked-listen":
                    hit = [x for x in now if set(events).issubset(set(x.get("events") or []))]
                    if len(now) != 1 or len(hit) != 1:
                        gaps.append({"kind": "change_event_listen_missing",
                                     "detail": "%s#%s stacked-listen 需要单实现且包含事件 %s；实际 %s"
                                     % (file, symbol, events, [x.get("events") for x in now])})
                else:
                    seen = []
                    for event in events:
                        matched = [x for x in now if event in (x.get("events") or [])]
                        if not matched:
                            gaps.append({"kind": "change_event_listen_missing",
                                         "detail": "%s#%s 缺 @gf.listen(%s)" % (file, symbol, event)})
                        seen.extend(matched)
                    if len(seen) != len({id(x) for x in seen}):
                        gaps.append({"kind": "change_event_duplicate",
                                     "detail": "%s#%s 同一事件被多个实现监听" % (file, symbol)})
            # 字段写入
            for fw in sp.get("field_writes") or []:
                target_field = fw.get("field") or fw.get("target") or ""
                source_field = fw.get("source") or ""
                transform = fw.get("transform") or ""
                if _FACTS:
                    if not _field_write_hit(file, symbol, fw):
                        gaps.append({"kind": "change_field_write_missing",
                                     "detail": "%s#%s 缺写入 %s <- %s（AST 判定）"
                                     % (file, symbol, target_field, source_field)})
                    continue
                target_re = re.escape(target_field)
                source_re = re.escape(source_field) if source_field else ""
                pattern = target_re + r"\s*=\s*[^;]*" + source_re
                match = re.search(pattern, text)
                if not match:
                    # 对象字面量或逐子字段写入也视为满足。
                    if transform == "object" and re.search(target_re + r"\s*=\s*\{", text):
                        match = re.search(target_re + r"\s*=\s*\{", text)
                    elif re.search(target_re + r"\.", text) and (not source_field or source_field in text):
                        match = re.search(target_re + r"\.", text)
                if not match:
                    gaps.append({"kind": "change_field_write_missing",
                                 "detail": "%s#%s 缺映射 %s <- %s"
                                 % (file, symbol, target_field, source_field)})
                elif transform == "map":
                    rhs_match = re.search(target_re + r"\s*=\s*([^;；\n]+)", text)
                    if not rhs_match or ".map(" not in rhs_match.group(1):
                        gaps.append({"kind": "change_field_write_transform_missing",
                                     "detail": "%s#%s %s 需 .map(converter)"
                                     % (file, symbol, target_field)})
            # 共享包守卫：不再猜 Is<PlayKey>Game；由 dup 检查统一校验 GameID/Is*Game。
            guard = sp.get("guard") or item.get("guard") or ""
            owner = sp.get("owner") or item.get("owner") or ""
            how_text = " ".join(sp.get("how_union") or [])
            guard_required = "守卫" in how_text
            if guard and guard_required and ("基座+新玩法" in owner or item.get("shared")):
                if re.search(r"(?:^|\n)\s*(?:export\s+)?const\s+\w*_GAME_ID\s*=\s*\d+", text):
                    gaps.append({"kind": "change_guard_local_const",
                                 "detail": "%s#%s 仍定义局部 *_GAME_ID；统一放 GameDefine 并从那里导入"
                                 % (file, symbol)})
    out = mod / "land-source/runtime/client_change_check.json"
    L.write_json(out, {
        "version": 2,
        "module": ident.get("game_id"),
        "gaps": gaps,
        "blocked": blocked,
        "partial": partial,
        "done": done,
        "summary": {"gaps": len(gaps), "blocked": len(blocked),
                    "partial": len(partial), "done": len(done),
                    "waived": sum(1 for row in blocked if row.get("waiver"))},
    })
    md = ["# 客户端变更集写后校验", "",
          "- 结论: " + ("通过" if not gaps else "存在缺口"),
          "- 缺口: %d ｜ blocked: %d ｜ partial: %d ｜ done: %d ｜ waived: %d"
          % (len(gaps), len(blocked), len(partial), len(done),
             sum(1 for row in blocked if row.get("waiver"))),
          "", "## 缺口", ""]
    md += ["- `%s` %s" % (g["kind"], g["detail"]) for g in gaps] or ["无"]
    L.write_text(mod / "land-source/runtime/client_change_check.md", "\n".join(md) + "\n")
    return gaps, blocked, partial, done


def cmd_change_check(args) -> int:
    gaps, blocked, partial, done = change_check_v2(L.module_dir(args.module_dir))
    for gap in gaps:
        print("  GAP %s  %s" % (gap["kind"], gap["detail"]))
    for row in blocked:
        print("  BLOCKED %s#%s" % (row["file"], row["symbol"]))
    for row in partial:
        print("  PARTIAL %s#%s" % (row["file"], row["symbol"]))
    for row in done:
        print("  DONE %s#%s" % (row["file"], row["symbol"]))
    print("结论：%s（%d 项，blocked=%d，partial=%d，done=%d）"
          % ("通过" if not gaps else "存在缺口", len(gaps), len(blocked), len(partial), len(done)))
    return 1 if gaps else 0


# ---------------------------------------------------------------- main

def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="客户端写码归属工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("snapshot")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--reset", action="store_true")
    p.add_argument("--reason", default="")
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("plan")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--for-skill", default="",
                   choices=("", "define", "game-data", "protocol", "cmd", "interaction"),
                   help="只输出该 skill 负责的文件条目，写码 Agent 读它而不是整份 plan")
    p.add_argument("--slice-only", action="store_true",
                   help="配合 --for-skill：从现有全量 plan 过滤，不重建（写码 skill 用）")
    p.add_argument("--brief", action="store_true",
                   help="裁掉 entry 级重复投影，只留 symbol_plans 等写码必需字段")
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("change-check")
    p.add_argument("--module-dir", required=True)
    p.set_defaults(func=cmd_change_check)

    p = sub.add_parser("prewrite")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--symbol", required=True)
    p.add_argument("--op", choices=("edit", "create", "delete"), default="edit")
    p.add_argument("--for-skill", default="", choices=("", "req-regression"),
                   help="req-regression：只允许改本玩法已有 script，不查设计计划和写前快照")
    p.set_defaults(func=cmd_prewrite)

    p = sub.add_parser("verify")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--check-prewrite-log", action="store_true")
    p.add_argument("--restore-undeclared", action="store_true")
    p.set_defaults(func=cmd_verify)

    ns = parser.parse_args(argv)
    return ns.func(ns)


if __name__ == "__main__":
    sys.exit(main())

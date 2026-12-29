# -*- coding: utf-8 -*-

# @xc.asset id: tool-client-scope
# @layer: tool
# @stage: dd
# @profile: -
# @purpose: 客户端基座索引、归属证据、scope 汇总与门禁
# @owners: tools

"""客户端「基座 / 新玩法」双键归属工具。

子命令：
  scan       从工作区基线代码生成 client_baseline_index.json，不调用 git
  evidence   解析单份 M-client-*.md 的实体行，反查基线索引
  assemble   合并六份文档的归属列，生成 client_scope.yaml + runtime/M-client-scope.md
  check      校验覆盖率/闭集/符号存在性/守卫/文档一致性

用法：
  py -3 scripts/client/tool-client-scope.py scan --module-dir run/42332
  py -3 scripts/client/tool-client-scope.py evidence --module-dir ... --doc define
  py -3 scripts/client/tool-client-scope.py assemble --module-dir ...
  py -3 scripts/client/tool-client-scope.py check --module-dir ...
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import client_scope_lib as L
import client_code_model as M


SCOPE_COLS = ("归属键", "基座落点", "新玩法落点", "守卫", "代码动作")
_RE_ATOM = re.compile(L.CARD_ID)


# ---------------------------------------------------------------- scan

def cmd_scan(args) -> int:
    mod = L.module_dir(args.module_dir)
    ident = L.identity(mod)
    paths = L.scope_paths(mod)
    if paths["index"].is_file() and not args.refresh:
        print("复用已有基线索引: %s" % paths["index"])
        return 0

    client_root = Path(ident["client_code_root"])
    if not client_root.is_absolute():
        client_root = Path(ident["client_code_root"])
    prefix = ident["baseline_bundle"]
    source = {"mode": "worktree", "ref": "", "root": str(client_root),
              "prefix": prefix, "dirty": False,
              "baseline_game_id": ident["baseline_game_id"]}

    parsed = []
    files = L.worktree_list_ts(client_root, prefix, excludes=("node_modules", "library", "temp"))
    try:
        facts_path = paths["runtime"] / "client_ts_facts.json"
        parsed_map = M.extract_parsed(client_root, files, out_path=facts_path)
        parsed = [parsed_map[rel] for rel in files if rel in parsed_map]
        source.update({"parser": "ts-ast", "facts_version": M.FACTS_VERSION})
    except Exception as exc:  # noqa: BLE001
        print("[WARN] TS AST facts 不可用，回退 legacy parser: %s" % exc)
        parsed = [L.parse_ts(L.read_text(client_root / rel), rel) for rel in files]
        source.update({"parser": "legacy", "parse_degraded": str(exc)})
    source["file_count"] = len(files)

    index = L.build_index(parsed, ident, source)
    L.write_json(paths["index"], index)
    print("基线索引: %s" % paths["index"])
    print("  mode=%s ref=%s files=%d symbols=%d cmds=%d listeners=%d warnings=%d"
          % (source["mode"], source.get("ref", ""), len(parsed), len(index["symbols"]),
             len(index["cmd_registrations"]), len(index["listeners"]),
             len(index["parse_warnings"])))
    for name in ("HangzhouMahjongGameData", "HangzhouMahjongGameConfigCmd",
                 "HangzhouMahjongMsgRelinkOnResultCmd", "HangzhouMahjongController"):
        hits = L.lookup(index, name)
        print("  %-48s %s" % (name, hits[0]["file"] if hits else "MISSING"))
    return 0


# ---------------------------------------------------------------- evidence

def _symbol_ref(value: str) -> tuple[str, str]:
    """`Class.member` / `Const[123]` / `Class[123] = "x"` -> (qualifier, member)."""
    value = (value or "").replace("`", "").strip()
    m = re.search(r"([A-Za-z_]\w*)\s*\[\s*(\d+)\s*\]", value)
    if m:
        return m.group(1), m.group(2)
    if "." in value:
        cls, member = value.rsplit(".", 1)
        if re.fullmatch(r"[A-Za-z_]\w*", cls) and re.fullmatch(r"[A-Za-z_]\w*|\d+", member):
            return cls, member
    return "", value


def _is_shared(owner: str) -> bool:
    return owner == "基座+新玩法" or owner.startswith("基座+新玩法(")


def _target_refs(value: str) -> list[tuple[str, str]]:
    """`a.ts#A.b、#A.c` / `a.ts#A.b, a.ts#A.c` -> [(file, symbol), ...]。"""
    raw = (value or "").replace("`", "").strip()
    if not raw or raw.startswith(("-", "—", "沿用", "无")):
        return []
    # 去掉 `（baseline）` / `(baseline)` 等说明性括注
    raw = re.sub(r"（[^）]*）|\([^)]*\)", "", raw).strip()
    parts = [p.strip() for p in re.split(r"(?:<br\s*/?>|、|,|，|;|；)+", raw) if p.strip()]
    out: list[tuple[str, str]] = []
    last_file = ""
    for part in parts:
        file, sym = _parse_base(part)
        if not file and last_file:
            file = last_file
        if file:
            last_file = file
        if sym:
            out.append((file, sym))
    return out


def _owned_entities(rows: list[list[str]], label: str) -> list[dict]:
    """按归属列提取实体；优先用 `目标代码`，兼容短名/多目标/共享归属。"""
    if not rows:
        return []
    header = rows[0]
    if "归属键" not in header:
        return [{"section": label, "symbol": cells[0].replace("`", "").strip(), "kind": "fallback"}
                for cells in rows[1:] if cells and cells[0].strip()]
    idx = {name: header.index(name) for name in header}
    out = []
    for cells in rows[1:]:
        if not any(c.strip() for c in cells):
            continue
        owner = L.cell(cells, idx, "归属键").replace("`", "").strip()
        base = L.cell(cells, idx, "基座落点").replace("`", "").strip()
        new = L.cell(cells, idx, "新玩法落点").replace("`", "").strip()
        target = L.cell(cells, idx, "目标代码").replace("`", "").strip() if "目标代码" in idx else ""
        target_valid = target and not target.startswith(("-", "—")) and "#" in target and ".ts" in target
        shared = _is_shared(owner)
        # 共享行：基座侧看“基座落点”，新玩法侧看“目标代码”；非共享行用“目标代码”兜底。
        base_refs = _target_refs(base if shared else (target if target_valid else base))
        new_refs = _target_refs(target if target_valid else new)
        is_base = owner.startswith("基座")
        is_new = owner.startswith("新玩法") or shared
        if is_base:
            if shared:
                # 共享行：只校验实际目标（目标代码）；基座侧可能是 UI 元件名，不做符号门禁。
                for file, sym in new_refs:
                    nqual, nmember = _symbol_ref(sym)
                    if nmember:
                        out.append({"section": label, "symbol": nmember, "qualifier": nqual,
                                    "kind": "new", "file": file, "owner": owner})
            else:
                for file, sym in base_refs:
                    qualifier, member = _symbol_ref(sym)
                    if member:
                        out.append({"section": label, "symbol": member, "qualifier": qualifier,
                                    "kind": "base", "file": file, "owner": owner})
        elif is_new:
            for file, sym in new_refs:
                qualifier, member = _symbol_ref(sym)
                if member:
                    out.append({"section": label, "symbol": member, "qualifier": qualifier,
                                "kind": "new", "file": file, "owner": owner})
        elif owner in ("缺口", "纯服务端"):
            continue
        elif cells[0].strip():
            out.append({"section": label, "symbol": cells[0].strip(), "kind": "fallback"})
    return out


def _extract_rows(doc: str, mod: Path) -> list[dict]:
    path = L.docs(mod).get(doc)
    if not path or not path.is_file():
        return []
    lines = L.read_lines(path)

    # 通用路径：任何表只要有归属列，就按归属列提取 base/new 符号。
    owned: list[dict] = []
    for i, line in enumerate(lines):
        if not L.heading_level(line):
            continue
        section = line.strip().lstrip("#").strip()
        level = L.heading_level(line)
        body = []
        for nxt in lines[i + 1:]:
            nxt_level = L.heading_level(nxt)
            if nxt_level and nxt_level <= level:
                break
            body.append(nxt)
        for block in _table_blocks(body):
            rows = L.table_rows(block)
            if rows and "归属键" in rows[0]:
                owned.extend(_owned_entities(rows, section))
    if owned:
        seen = set()
        uniq = []
        for row in owned:
            key = (row.get("symbol"), row.get("qualifier", ""), row.get("kind"), row.get("file", ""))
            if key in seen:
                continue
            seen.add(key)
            uniq.append(row)
        return uniq

    # 兼容旧文档：没有归属列时按首列/命名回退。
    rows: list[dict] = []

    def add(section: str, symbol: str, raw: str) -> None:
        symbol = symbol.strip().strip("`")
        if symbol:
            rows.append({"section": section, "symbol": symbol, "kind": "fallback", "raw": raw})

    if doc == "define":
        for key, label in (("2. 游戏状态枚举", "§2"), ("4. 事件枚举", "§4"), ("3. 番型映射", "§3")):
            body = L.slice_section(lines, key) or []
            for cells in L.table_rows(body):
                add(label, cells[0] if cells else "", " | ".join(cells))
    elif doc == "game-data":
        for key, label in (("2. 新增字段", "§2"), ("3. 重写方法", "§3")):
            body = L.slice_section(lines, key) or []
            for cells in L.table_rows(body):
                add(label, cells[0] if cells else "", " | ".join(cells))
        body = L.slice_section(lines, "4. 辅助类型") or []
        for cells in L.table_rows(body):
            add("§4", cells[0] if cells else "", " | ".join(cells))
    elif doc == "protocol":
        body = L.slice_section(lines, "4.1 局内 Cmd") or L.slice_section(lines, "局内 Cmd") or []
        for cells in L.table_rows(body):
            joined = " ".join(cells)
            m = re.search(r"`([A-Za-z_]\w*Cmd\.ts)`", joined)
            if m:
                add("§4.1", m.group(1)[:-3], joined)
        body = L.slice_section(lines, "4.2 重连 Cmd") or []
        for cells in L.table_rows(body):
            joined = " ".join(cells)
            m = re.search(r"`([A-Za-z_]\w*Cmd\.ts)`", joined)
            if m:
                add("§4.2", m.group(1)[:-3], joined)
        body = L.slice_section(lines, "7. 字段字典") or []
        for cells in L.table_rows(body):
            if len(cells) >= 3:
                add("§7", cells[2], " | ".join(cells))
    elif doc == "cmd":
        body = L.slice_section(lines, "1. S→C") or L.slice_section(lines, "5 步全链路") or []
        for cells in L.table_rows(body):
            joined = " ".join(cells)
            for name in re.findall(r"`([A-Za-z_]\w*Cmd)`", joined):
                add("§1", name, joined)
        body = L.slice_section(lines, "3. View 监听") or []
        for cells in L.table_rows(body):
            joined = " ".join(cells)
            for name in re.findall(r"`([A-Za-z_]\w*)`", joined):
                if name.startswith("on") or name.startswith("Hangzhou"):
                    add("§3", name, joined)
    elif doc == "interaction":
        # 新格式：只抽「监听类」里的 TS 类（View/Comp/Controller/HandCards），
        # 不抽 FGUI 控件名（C_*/KW_*/Panel/Item），避免把控件当成基线符号。
        for line in lines:
            if "监听类" not in line and "事件" not in line:
                continue
            for name in re.findall(r"`([A-Za-z_]\w*)`", line):
                if re.search(r"(View|Comp|Controller|HandCards)$", name):
                    add("interaction", name, line)
        # 旧表兼容：按表头「监听类」列取类名。
        for key, label in (("1. 显示", "§1"), ("2. 解除", "§2")):
            body = L.slice_section(lines, key) or []
            table = L.table_rows(body)
            if not table or "监听类" not in table[0]:
                continue
            idx = table[0].index("监听类")
            for cells in table[1:]:
                if idx >= len(cells):
                    continue
                for name in re.findall(r"`([A-Za-z_]\w*)`", cells[idx]):
                    if re.search(r"(View|Comp|Controller|HandCards)$", name):
                        add(label, name, " | ".join(cells))
    return rows


def cmd_evidence(args) -> int:
    mod = L.module_dir(args.module_dir)
    paths = L.scope_paths(mod)
    index = L.read_json(Path(args.index) if args.index else paths["index"])
    if not index:
        print("[ERROR] 基线索引不存在，先跑 scan: %s" % paths["index"])
        return 2
    rows = _extract_rows(args.doc, mod)
    out_rows = []
    missing, ambiguous, unexpected = [], [], []
    for row in rows:
        symbol = row["symbol"]
        kind = row.get("kind", "fallback")
        if kind == "new":
            matches = L.lookup(index, symbol)
            qualifier = row.get("qualifier") or ""
            if qualifier:
                matches = [m for m in matches
                           if qualifier in (m.get("class"), m.get("interface"), m.get("const"), m.get("enum"))]
            if row.get("file"):
                matches = [m for m in matches
                           if str(m.get("file", "")).endswith(row["file"])]
            present = bool(matches)
            shared = str(row.get("owner") or "").startswith("基座+新玩法")
            out_rows.append({**row, "found": True if (present and shared) else (not present),
                             "expected_new": not shared,
                             "unexpected": present and not shared,
                             "matches": matches[:5]})
            if present and not shared:
                unexpected.append(symbol)
            continue
        matches = L.lookup(index, symbol)
        qualifier = row.get("qualifier") or ""
        if qualifier:
            matches = [m for m in matches
                       if qualifier in (m.get("class"), m.get("interface"), m.get("const"), m.get("enum"))]
        if row.get("file"):
            matches = [m for m in matches
                       if _file_match(m.get("file", ""), row["file"])]
        # fallback（交互监听类）优先取真实 class，避免同名的 ViewName 常量造成 ambiguous
        if row.get("kind") == "fallback":
            class_matches = [m for m in matches if m.get("kind") == "class"]
            if class_matches:
                matches = class_matches
        if not matches and symbol.isdigit() and not row.get("file"):
            matches = L.lookup(index, "HuFanId2String")
        found = bool(matches)
        files = {m.get("file") for m in matches}
        item = {**row, "found": found, "ambiguous": len(files) > 1,
                "matches": matches[:5]}
        out_rows.append(item)
        if not found:
            missing.append(symbol)
        elif len(files) > 1:
            ambiguous.append(symbol)
    ev = {"version": 1, "doc": args.doc, "rows": out_rows,
          "missing": sorted(set(missing)), "ambiguous": sorted(set(ambiguous)),
          "unexpected": sorted(set(unexpected))}
    out = Path(args.out) if args.out else L.evidence_path(mod, args.doc)
    L.write_json(out, ev)
    print("evidence[%s]: rows=%d missing=%d ambiguous=%d unexpected=%d -> %s"
          % (args.doc, len(out_rows), len(set(missing)), len(set(ambiguous)),
             len(set(unexpected)), out))
    for name in sorted(set(missing))[:20]:
        print("  MISSING %s" % name)
    for name in sorted(set(ambiguous))[:10]:
        print("  AMBIGUOUS %s" % name)
    for name in sorted(set(unexpected))[:10]:
        print("  UNEXPECTED_NEW %s" % name)
    return 1 if (missing or ambiguous or unexpected) and args.strict else 0


# ---------------------------------------------------------------- assemble

def _table_blocks(body: list[str]) -> list[list[str]]:
    """按连续表格行切块，返回每个表格的行（含表头与分隔线）。"""
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in body:
        s = line.strip()
        if s.startswith("|"):
            current.append(s)
        else:
            if current:
                blocks.append(current)
                current = []
    if current:
        blocks.append(current)
    return blocks


def _doc_tables(doc: str, mod: Path) -> list[dict]:
    path = L.docs(mod).get(doc)
    if not path or not path.is_file():
        return []
    lines = L.read_lines(path)
    rows_by_key: dict[tuple[str, ...], dict] = {}
    for i, line in enumerate(lines):
        if not L.heading_level(line):
            continue
        section = line.strip().lstrip("#").strip()
        level = L.heading_level(line)
        body = []
        for nxt in lines[i + 1:]:
            nxt_level = L.heading_level(nxt)
            if nxt_level and nxt_level <= level:
                break
            body.append(nxt)
        for block in _table_blocks(body):
            rows = L.table_rows(block)
            if not rows:
                continue
            header = rows[0]
            if "归属键" not in header or "代码动作" not in header:
                continue
            idx = {name: header.index(name) for name in header}
            for cells in rows[1:]:
                if not any(c.strip() for c in cells):
                    continue
                item = {"doc": doc, "section": section, "cells": cells}
                for name in header:
                    item[name] = L.cell(cells, idx, name)
                # 更深层标题后出现时覆盖父标题，保留最精确 section
                rows_by_key[tuple(cells)] = item
    return list(rows_by_key.values())


def _owner_of(row: dict) -> str:
    return (row.get("归属键") or "").replace("`", "").strip()


def _action_of(row: dict) -> str:
    return (row.get("代码动作") or "").replace("`", "").strip()


def _merge_owner(values: list[str]) -> str:
    order = ["缺口", "基座+新玩法", "新玩法(", "基座(", "纯服务端"]
    present = [v for v in values if v]
    for prefix in order:
        for value in present:
            if value == prefix or (prefix.endswith("(") and value.startswith(prefix)):
                return value
    return present[0] if present else ""


def assemble(mod: Path) -> tuple[dict, list[dict]]:
    ident = L.identity(mod)
    modules = {doc: _doc_tables(doc, mod) for doc in L.DOC_NAMES}
    features: dict[str, dict] = {}
    conflicts = []
    seen: dict[str, str] = {}
    for doc, rows in modules.items():
        for row in rows:
            atoms = _RE_ATOM.findall(" ".join(row["cells"]))
            owner = _owner_of(row)
            action = _action_of(row)
            base = row.get("基座落点", "")
            new = row.get("新玩法落点", "")
            guard = row.get("守卫", "")
            first = row.get("cells", [""])[0] if row.get("cells") else ""
            key = "%s#%s#%s" % (doc, row.get("section") or "", first)
            if action:
                prev = seen.get(key)
                if prev and prev != action:
                    conflicts.append({"row": key, "actions": sorted({prev, action})})
                seen[key] = action
            for atom in atoms or [""]:
                item = features.setdefault(atom or key, {
                    "id": atom, "client_duty": "", "owner": "",
                    "base": base, "new": new, "guard": guard,
                    "code_action": action, "evidence": [],
                })
                item["owner"] = _merge_owner([item["owner"], owner])
                if action:
                    item["code_action"] = action
                if base and (not item.get("base") or item["base"] in ("", "-", "—")):
                    item["base"] = base
                if new and (not item.get("new") or item["new"] in ("", "-", "—")):
                    item["new"] = new
                if guard and (not item.get("guard") or item["guard"] in ("", "-", "—")):
                    item["guard"] = guard
                item["evidence"].append("%s:%s" % (doc, row["section"]))
    data = {
        "version": 1,
        "identity": {
            "base_key": ident["base_key"],
            "new_key": ident["new_key"],
            "baseline_game_id": ident["baseline_game_id"],
            "bundle_relation": ident["bundle_relation"],
            "client_bundle": ident["client_bundle"],
            "baseline_code": ident["template_client_code"],
        },
        "features": [features[k] for k in sorted(features)],
        "modules": modules,
        "conflicts": conflicts,
        "gaps": [],
    }
    return data, conflicts


def _scope_md(data: dict) -> str:
    ident = data["identity"]
    lines = [
        "# 客户端基座 / 新玩法边界（`M-client-scope`）",
        "",
        "> 由 `tool-client-scope.py assemble` 从六份 `M-client-*.md` 的归属列生成；",
        "> 六份正文是源，本文件是派生摘要，不手工编辑。",
        "",
        "## 1. 双键身份",
        "",
        "| 侧 | 键 1 | 键 2 |",
        "| --- | --- | --- |",
        "| 基座客户端 | `play_key=%s` | `client_res_id=%s` |"
        % (ident["base_key"]["play_key"], ident["base_key"]["client_res_id"]),
        "| 新玩法扩展 | `game_key=%s` | `game_id=%s` |"
        % (ident["new_key"]["game_key"], ident["new_key"]["game_id"]),
        "",
        "- `baseline_game_id`：`%s`" % ident["baseline_game_id"],
        "- `bundle_relation`：`%s`" % ident["bundle_relation"],
        "- 客户端 bundle：`%s`" % ident["client_bundle"],
        "- 基线代码：`%s`" % ident["baseline_code"],
        "",
        "## 2. 功能归属",
        "",
        "| 功能点/原子 | 归属键 | 基座落点 | 新玩法落点 | 守卫 | 代码动作 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    client_features = [f for f in data["features"]
                       if (f.get("owner") or "") not in ("纯服务端", "缺口")]
    non_client = [f for f in data["features"]
                  if (f.get("owner") or "") in ("纯服务端", "缺口")]
    for f in client_features:
        lines.append("| `%s` | %s | %s | %s | %s | %s |"
                     % (f["id"] or "-", f["owner"] or "-", f["base"] or "-",
                        f["new"] or "-", f["guard"] or "-", f["code_action"] or "-"))
    lines += ["", "## 3. 非客户端实现汇总", "",
              "| 阶段 | 纯服务端 | 缺口 |", "| --- | --- | --- |"]
    groups = {}
    for f in non_client:
        m = re.search(r"AT-(ST-\d+)-", f.get("id") or "")
        stage = m.group(1) if m else "其他"
        item = groups.setdefault(stage, {"纯服务端": 0, "缺口": 0})
        if f.get("owner") == "纯服务端":
            item["纯服务端"] += 1
        elif f.get("owner") == "缺口":
            item["缺口"] += 1
    for stage in sorted(groups):
        lines.append("| `%s` | %d | %d |"
                     % (stage, groups[stage]["纯服务端"], groups[stage]["缺口"]))
    lines += ["", "> `纯服务端`/`缺口` 的逐原子明细见 `client_scope.yaml`；",
              "> 本表只汇总数量，避免主边界表被服务端展示项淹没。", "",
              "## 4. 冲突与缺口", ""]
    if data["conflicts"]:
        for c in data["conflicts"]:
            lines.append("- 冲突：`%s` 动作 %s" % (c["row"], " / ".join(c["actions"])))
    else:
        lines.append("- 无")
    return "\n".join(lines) + "\n"


def cmd_assemble(args) -> int:
    if not getattr(args, "legacy", False):
        print("ERROR scope_assemble_deprecated: client_scope.yaml 只由 blueprint 7-check 的 build_scope(change_set) 生成；"
              "如确需迁移旧产物，加 --legacy")
        return 1
    mod = L.module_dir(args.module_dir)
    paths = L.scope_paths(mod)
    data, conflicts = assemble(mod)
    out_yaml = Path(args.out_yaml) if args.out_yaml else paths["scope_yaml"]
    out_md = Path(args.out_md) if args.out_md else paths["scope_md"]
    if L.yaml is not None:
        L.write_text(out_yaml, L.yaml.safe_dump(data, allow_unicode=True, sort_keys=False))
    else:  # pragma: no cover
        L.write_json(out_yaml.with_suffix(".json"), data)
    L.write_text(out_md, _scope_md(data))
    print("scope: features=%d modules=%d conflicts=%d"
          % (len(data["features"]), sum(len(v) for v in data["modules"].values()), len(conflicts)))
    print("  %s" % out_yaml)
    print("  %s" % out_md)
    return 1 if conflicts else 0


# ---------------------------------------------------------------- knowledge

_KNOWLEDGE_CARDS = {
    "class-map": "step/fw-step-class-map.md",
    "event": "step/fw-step-event.md",
    "config": "config/fw-config-define.md",
    "data": "data/fw-data-model.md",
    "view": "step/fw-step-view.md",
}
_CLASS_LIKE = re.compile(r"^(?:HangzhouMahjong|BaseMah)[A-Za-z0-9_]+$")
_COUNT_ROW = re.compile(r"^\|.*`(HangzhouMahjongGameEvent|HangzhouMahjongMahUIEvent|NotifyInfoFlagEx)`.*$", re.M)


def _card_symbols(text: str) -> list[str]:
    out = set()
    for name in re.findall(r"`([^`]+)`", text):
        name = name.strip()
        if _CLASS_LIKE.match(name):
            out.add(name)
    return sorted(out)


def _card_counts(text: str) -> dict[str, int]:
    counts = {}
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells:
            continue
        name = cells[0].replace("`", "").strip()
        if name in ("HangzhouMahjongGameEvent", "HangzhouMahjongMahUIEvent", "NotifyInfoFlagEx"):
            for cell in cells[1:]:
                if cell.isdigit():
                    counts[name] = int(cell)
                    break
    return counts


def _enum_members(index: dict, name: str) -> set:
    out = set()
    for hit in L.lookup(index, name):
        for rel, info in (index.get("files") or {}).items():
            if rel != hit["file"]:
                continue
            enum = (info.get("enums") or {}).get(name)
            if enum:
                out.update(enum.get("members") or [])
            const = (info.get("consts") or {}).get(name)
            if const:
                out.update(const.get("members") or [])
    return out


def _lookup_fuzzy(index: dict, name: str) -> bool:
    """知识卡允许短名（ResultHuCmd / RelinkOnAction），按前缀或后缀匹配。"""
    if L.lookup(index, name):
        return True
    candidates = set()
    if name.endswith("Cmd"):
        candidates.add("HangzhouMahjong" + name)
    if name.startswith("RelinkOn"):
        candidates.add("HangzhouMahjongMsg" + name + "Cmd")
    if name.startswith("ResultHu"):
        candidates.add("HangzhouMahjong" + name)
    for cand in candidates:
        if L.lookup(index, cand):
            return True
    for symbol in (index.get("symbols") or {}):
        if symbol.endswith(name):
            return True
    return False


def cmd_knowledge(args) -> int:
    mod = L.module_dir(args.module_dir)
    ident = L.identity(mod)
    paths = L.scope_paths(mod)
    index = L.read_json(paths["index"])
    if not index:
        print("[ERROR] 基线索引不存在，先跑 scan: %s" % paths["index"])
        return 2
    root = L.repo_root()
    kdir = Path(args.knowledge_dir) if args.knowledge_dir else (
        __import__("pack").knowledge_root() / "frameworks" / "client" / ident["baseline_game_id"])
    if not kdir.is_dir():
        print("[ERROR] 知识库目录不存在: %s" % kdir)
        return 2

    missing, counts, warnings = [], [], []
    file_stems = {Path(rel).stem for rel in (index.get("files") or {})}
    for label, rel in _KNOWLEDGE_CARDS.items():
        path = kdir / rel
        if not path.is_file():
            warnings.append("%s 缺卡片 %s" % (label, rel))
            continue
        text = L.read_text(path)
        for name in _card_symbols(text):
            if not _lookup_fuzzy(index, name) and name not in file_stems:
                missing.append({"card": rel, "symbol": name})
        for name, expected in _card_counts(text).items():
            actual = len(_enum_members(index, name))
            if actual != expected:
                counts.append({"card": rel, "symbol": name,
                               "knowledge": expected, "baseline": actual})

    data_card = kdir / _KNOWLEDGE_CARDS["data"]
    if data_card.is_file():
        body = L.slice_section(L.read_lines(data_card), "3.2 玩法扩展字段") or []
        for cells in L.table_rows(body)[1:]:
            for name in re.findall(r"`([^`]+)`", " ".join(cells)):
                name = name.split(":")[0].strip().rstrip("[]")
                if name and not _lookup_fuzzy(index, name):
                    missing.append({"card": _KNOWLEDGE_CARDS["data"], "symbol": name})

    game_card_missing = []
    if ident["game_id"] != ident["baseline_game_id"]:
        game_card = kdir.parent / ident["game_id"] / "client-delta.md"
        if not game_card.is_file():
            game_card_missing.append(str(game_card))

    lines = ["# 客户端知识库对齐报告", "",
             "- baseline_game_id: `%s`" % ident["baseline_game_id"],
             "- baseline_ref: `worktree`",
             "- 结论: %s" % ("存在缺口" if (missing or counts) else "已对齐"),
             "- 缺失符号: %d" % len(missing),
             "- 数量不一致: %d" % len(counts), "", "## 缺失符号", ""]
    if missing:
        for item in missing:
            lines.append("- `%s`：%s 引用但基线索引不存在" % (item["symbol"], item["card"]))
    else:
        lines.append("无")
    lines += ["", "## 数量不一致", ""]
    if counts:
        for item in counts:
            lines.append("- `%s`：知识卡 %s / 基线 %s（%s）"
                         % (item["symbol"], item["knowledge"], item["baseline"], item["card"]))
    else:
        lines.append("无")
    lines += ["", "## 游戏增量卡", ""]
    if game_card_missing:
        for path in game_card_missing:
            lines.append("- 缺：`%s`" % path)
    else:
        lines.append("无（或 game_id == baseline_game_id）")
    if warnings:
        lines += ["", "## 警告", ""] + ["- " + w for w in warnings]
    out = mod / "blueprint/runtime/client_knowledge_align.md"
    L.write_text(out, "\n".join(lines) + "\n")
    L.write_json(mod / "blueprint/runtime/client_knowledge_align.json",
                 {"missing": missing, "counts": counts, "warnings": warnings,
                  "game_card_missing": game_card_missing})
    print("knowledge align: missing=%d counts=%d game_card_missing=%d warnings=%d"
          % (len(missing), len(counts), len(game_card_missing), len(warnings)))
    for item in missing[:30]:
        print("  MISSING %s (%s)" % (item["symbol"], item["card"]))
    for item in counts:
        print("  COUNT %s: knowledge=%s baseline=%s"
              % (item["symbol"], item["knowledge"], item["baseline"]))
    print("READ report=%s" % out)
    return 1 if (missing or counts or game_card_missing) and args.strict else 0



# ---------------------------------------------------------------- fields

def _cmd_write_fields(path: Path) -> list[str]:
    lines = L.read_lines(path)
    body = L.slice_section(lines, "3. Cmd") or []
    rows = L.table_rows(body)
    if not rows:
        return []
    header = rows[0]
    if "dealData 写数据" not in header:
        return []
    idx = header.index("dealData 写数据")
    cell = rows[1][idx] if len(rows) > 1 and idx < len(rows[1]) else ""
    return sorted(set(re.findall(r"data\.([A-Za-z_]\w*)", cell)))


def cmd_fields(args) -> int:
    mod = L.module_dir(args.module_dir)
    client = L.scope_paths(mod)["client"]
    json_path = client / "proto_parse_result.json"
    if not json_path.is_file():
        print("[ERROR] 缺 %s" % json_path)
        return 2
    data = L.read_json(json_path)
    msgs = {}
    for key in ("sc", "relink", "cs"):
        for msg in (data.get("messages") or {}).get(key) or []:
            msgs[msg.get("message_name")] = msg
    gaps = []
    cmd_dir = client / "cmd"
    for path in sorted(cmd_dir.glob("*.md")):
        name = path.stem
        writes = _cmd_write_fields(path)
        if not writes:
            continue
        msg = msgs.get(name)
        if msg is None:
            gaps.append({"kind": "message_not_in_proto",
                         "detail": "%s 不在 proto_parse_result.json" % name})
            continue
        allowed = {f.get("name") for f in msg.get("fields") or [] if f.get("name")}
        if not allowed:
            for field in writes:
                gaps.append({"kind": "field_not_in_message",
                             "detail": "%s.%s 不在消息 fields[]（本消息无字段）" % (name, field)})
            continue
        for field in writes:
            if field not in allowed:
                gaps.append({"kind": "field_not_in_message",
                             "detail": "%s.%s 不在消息 fields[]；可用：%s"
                                       % (name, field, "、".join(sorted(allowed)))})
    out = mod / "blueprint/runtime/client_field_check.md"
    lines = ["# cmd 字段一致性检查", "",
             "- module: %s" % mod.name,
             "- 结论: %s" % ("存在缺口" if gaps else "通过"),
             "- 缺口数: %d" % len(gaps), "", "## 缺口", ""]
    if gaps:
        for g in gaps:
            lines.append("- (%s) %s" % (g["kind"], g["detail"]))
    else:
        lines.append("无")
    L.write_text(out, "\n".join(lines) + "\n")
    L.write_json(mod / "blueprint/runtime/client_field_check.json", {"gaps": gaps})
    print("field check: %d gap(s)" % len(gaps))
    for g in gaps:
        print("  (%s) %s" % (g["kind"], g["detail"]))
    print("READ report=%s" % out)
    return 1 if gaps and args.strict else 0


# ---------------------------------------------------------------- check

def _scope_gap(kind: str, detail: str) -> dict:
    return {"type": "client-scope", "kind": kind, "detail": detail}


def _file_match(candidate: str, target: str) -> bool:
    a = str(candidate or "").replace("\\", "/")
    b = str(target or "").replace("\\", "/")
    if not a or not b:
        return True
    return a == b or a.endswith("/" + b) or b.endswith("/" + a) or a.endswith(b) or b.endswith(a)


def _parse_base(value: str) -> tuple[str, str]:
    """`assets/42320#script/data/X.ts#symbol#method` -> (file, symbol)。"""
    parts = [p.strip() for p in value.replace("`", "").split("#") if p.strip()]
    file = ""
    symbol = ""
    file_idx = -1
    for i, part in enumerate(parts):
        if part.endswith(".ts"):
            file = part
            file_idx = i
            break
    if file_idx >= 0:
        if len(parts) > file_idx + 1 and parts[file_idx + 1] not in ("-", "—"):
            symbol = parts[file_idx + 1]
    elif parts and "/" not in parts[0] and not parts[0].startswith("assets"):
        symbol = parts[0]
    return file, symbol


def check(mod: Path) -> list[dict]:
    paths = L.scope_paths(mod)
    gaps: list[dict] = []
    if not paths["scope_yaml"].is_file():
        return [_scope_gap("scope_missing", "缺 %s" % paths["scope_yaml"])]
    data = L.read_yaml(paths["scope_yaml"])
    index = L.read_json(paths["index"])
    if not index:
        gaps.append(_scope_gap("scope_index_missing", "缺 %s" % paths["index"]))

    features_ident = L.identity(mod)
    features = data.get("features") or []
    by_id = {str(f.get("id")): f for f in features if f.get("id")}
    atoms = L.spec_atoms(mod)
    for atom in atoms:
        client_duty = atom.get("client_duty", "").strip()
        needs = atom.get("duty") == "client" or (client_duty and client_duty not in ("-", "—", "无"))
        if needs and atom["id"] not in by_id:
            gaps.append(_scope_gap("scope_atom_missing",
                                   "%s 无归属行（阶段文件：%s，职责=%s）"
                                   % (atom["id"], atom.get("file") or "?", atom.get("duty") or "?")))

    def _lookup_ref(file: str, symbol: str) -> list:
        qualifier, member = _symbol_ref(symbol)
        matches = L.lookup(index, member) if member else []
        if qualifier:
            matches = [m for m in matches
                       if qualifier in (m.get("class"), m.get("interface"), m.get("const"), m.get("enum"))]
        if file:
            matches = [m for m in matches
                       if _file_match(m.get("file", ""), file)]
        return matches

    def check_row(row: dict, label: str) -> None:
        owner = (row.get("owner") or row.get("归属键") or "").replace("`", "").strip()
        action = (row.get("code_action") or row.get("代码动作") or "").replace("`", "").strip()
        if owner in ("缺口", "纯服务端"):
            return
        if owner and not L.owner_ok(owner, features_ident):
            gaps.append(_scope_gap(
                "scope_bad_owner",
                "%s 归属键非法：%s（基座必须为 基座(%s/%s)，新玩法必须为 新玩法(%s/%s)）"
                % (label, owner, features_ident.get("play_key"), features_ident.get("client_res_id"),
                   features_ident.get("game_key"), features_ident.get("game_id"))))
        if action and action not in L.ACTIONS:
            gaps.append(_scope_gap("scope_bad_action", "%s 代码动作非法：%s" % (label, action)))
        base = (row.get("base") or row.get("基座落点") or "").replace("`", "").strip()
        new = (row.get("new") or row.get("新玩法落点") or "").replace("`", "").strip()
        target = (row.get("目标代码") or "").replace("`", "").strip()
        if target and not target.startswith(("-", "—")) and "#" in target and ".ts" in target:
            base = target
            new = target
        guard = (row.get("guard") or row.get("守卫") or "").replace("`", "").strip()
        if owner.startswith("基座") and not _is_shared(owner) and base:
            for file, symbol in _target_refs(str(base)):
                if symbol and index and not _lookup_ref(file, symbol):
                    gaps.append(_scope_gap("scope_symbol_missing",
                                           "%s 基座符号未命中基线索引：%s" % (label, symbol)))
        if owner.startswith("新玩法") and new:
            for file, symbol in _target_refs(str(new)):
                if symbol and index and _lookup_ref(file, symbol):
                    gaps.append(_scope_gap("scope_new_exists",
                                           "%s 新玩法符号已在基线：%s" % (label, symbol)))
        if _is_shared(owner) and not guard:
            gaps.append(_scope_gap("scope_guard_missing",
                                   "%s 基座+新玩法缺 GameID/play_mode 守卫" % label))

    for feature in features:
        check_row(feature, "feature %s" % (feature.get("id") or "?"))
    for doc, rows in (data.get("modules") or {}).items():
        for i, row in enumerate(rows or [], 1):
            check_row(row, "%s 第 %d 行" % (doc, i))

    for conflict in data.get("conflicts") or []:
        gaps.append(_scope_gap("scope_doc_mismatch",
                               "同符号动作冲突：%s %s" % (conflict.get("row"), conflict.get("actions"))))
    return gaps


def cmd_check(args) -> int:
    mod = L.module_dir(args.module_dir)
    paths = L.scope_paths(mod)
    gaps = check(mod)
    lines = ["# 客户端归属门禁报告", "",
             "- module: %s" % mod.name,
             "- 结论: %s" % ("存在缺口" if gaps else "无缺口"),
             "- 缺口数: %d" % len(gaps), "", "## 缺口清单", ""]
    if gaps:
        for g in gaps:
            lines.append("- (%s) %s" % (g["kind"], g["detail"]))
    else:
        lines.append("无")
    lines += ["", "## 补跑指引", "", "REDISPATCH: %s"
              % (",".join(sorted({g["type"] for g in gaps})) if gaps else "空"), ""]
    L.write_text(paths["scope_check"], "\n".join(lines))
    L.write_json(paths["scope_json"], {"gaps": gaps})
    print("scope check: %d gap(s)" % len(gaps))
    for g in gaps:
        print("  (%s) %s" % (g["kind"], g["detail"]))
    print("READ report=%s" % paths["scope_check"])
    return 1 if gaps else 0


# ---------------------------------------------------------------- orientation / find

def _compact_classes(index: dict) -> dict:
    """class/enum -> {file, kind, fields, methods}：只留名字，供 0-stage 定向。

    原始 baseline index 约 1.3MB；这里压到几十 KB，agent 用它认路，
    需要某符号细节时再用 `find` 查。
    """
    out: dict = {}
    for path, info in (index.get("files") or {}).items():
        if not isinstance(info, dict):
            continue
        for name, cdata in (info.get("classes") or {}).items():
            if not isinstance(cdata, dict):
                continue
            entry = out.setdefault(str(name), {
                "file": path, "kind": cdata.get("kind") or "class",
                "fields": [], "methods": [],
            })
            for key in ("fields", "methods"):
                for member in cdata.get(key) or []:
                    if member not in entry[key]:
                        entry[key].append(member)
        for name, edata in (info.get("enums") or {}).items():
            if not isinstance(edata, dict):
                continue
            entry = out.setdefault(str(name), {
                "file": path, "kind": "enum", "fields": [], "methods": [],
            })
            members = [str(v) for v in edata.get("members") or []]
            if members:
                entry["fields"] = sorted(set(entry["fields"]) | set(members))
    return out


def _message_map(mod: Path) -> dict:
    path = L.scope_paths(mod)["client"] / "proto_parse_result.json"
    if not path.is_file():
        return {}
    data = L.read_json(path)
    out: dict = {}
    for rows in (data.get("messages") or {}).values():
        for row in rows or []:
            name = row.get("message_name")
            if name:
                out[str(name)] = {"xyid": row.get("xyid"),
                                  "cmd_class": row.get("cmd_class"),
                                  "cmd_file": row.get("cmd_file")}
    return out


def cmd_orientation(args) -> int:
    """生成 code_orientation.json：0-stage 每个 Agent 的公共定向索引。"""
    mod = L.module_dir(args.module_dir)
    index_path = L.scope_paths(mod)["index"]
    if not index_path.is_file():
        print("[ERROR] 缺 %s；先跑 scan" % index_path)
        return 2
    index = L.read_json(index_path)
    source = index.get("source") or {}
    payload = {
        "version": 1,
        "source": {"mode": source.get("mode"), "ref": source.get("ref"),
                   "files": len(index.get("files") or {}),
                   "symbols": len(index.get("symbols") or {})},
        "classes": _compact_classes(index),
        "messages": _message_map(mod),
        "cmd_registrations": index.get("cmd_registrations") or [],
        "listeners": index.get("listeners") or [],
    }
    out = Path(args.out) if args.out else L.scope_paths(mod)["runtime"] / "code_orientation.json"
    L.write_json(out, payload)
    size = len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode())
    print("orientation: %s" % out)
    print("  classes=%d messages=%d cmd_registrations=%d listeners=%d size=%dB"
          % (len(payload["classes"]), len(payload["messages"]),
             len(payload["cmd_registrations"]), len(payload["listeners"]), size))
    return 0


def cmd_find(args) -> int:
    """按关键字查代码符号：替代「让模型读 1.3MB index」。"""
    mod = L.module_dir(args.module_dir)
    index_path = L.scope_paths(mod)["index"]
    if not index_path.is_file():
        print("[ERROR] 缺 %s；先跑 scan" % index_path)
        return 2
    index = L.read_json(index_path)
    raw_patterns = args.pattern if isinstance(args.pattern, list) else [args.pattern]
    patterns = [str(p) for p in raw_patterns if str(p or "").strip()]
    regexes = [re.compile(p, re.I) for p in patterns] if args.regex else []
    needles = [p.lower() for p in patterns]
    limit = max(1, int(args.limit))
    wants = {x.strip() for x in (args.only or "").split(",") if x.strip()} or {
        "class", "symbol", "message", "listener", "cmd"}
    file_filter = str(args.file or "").replace("\\", "/")
    matches: list = []

    def hit(text) -> bool:
        text = str(text or "")
        if not text:
            return False
        if regexes:
            return any(r.search(text) for r in regexes)
        low = text.lower()
        return any(n in low for n in needles)

    def in_file(path) -> bool:
        return not file_filter or file_filter in str(path or "").replace("\\", "/")

    if "class" in wants:
        for name, entry in _compact_classes(index).items():
            if hit(name) and in_file(entry.get("file")):
                matches.append({"kind": "class", "name": name,
                                "file": entry["file"], "type": entry.get("kind"),
                                "fields": (entry.get("fields") or [])[:60],
                                "methods": (entry.get("methods") or [])[:60]})
    if "symbol" in wants:
        for name, occ in (index.get("symbols") or {}).items():
            for item in occ or []:
                if not in_file((item or {}).get("file")):
                    continue
                if hit(name) or hit(item.get("class")) or hit(item.get("enum")):
                    matches.append({"kind": "symbol", "name": name,
                                    "symbol_kind": item.get("kind"),
                                    "class": item.get("class") or item.get("enum") or item.get("const"),
                                    "file": item.get("file"), "line": item.get("line")})
                    break
    if "message" in wants:
        for name, info in _message_map(mod).items():
            if hit(name) or hit(info.get("cmd_class")):
                matches.append({"kind": "message", "name": name, **info})
    if "listener" in wants:
        for row in (index.get("listeners") or []):
            if hit(row.get("class")) or hit(row.get("event")) or hit(row.get("method")):
                matches.append({"kind": "listener", "class": row.get("class"),
                                "event": row.get("event"), "method": row.get("method"),
                                "line": row.get("line")})
    if "cmd" in wants:
        for row in (index.get("cmd_registrations") or []):
            if hit(row.get("class")) or hit(row.get("cmd")) or hit(row.get("method")):
                matches.append({"kind": "cmd_registration", "class": row.get("class"),
                                "method": row.get("method"), "cmd": row.get("cmd")})

    truncated = len(matches) > limit
    payload = {"pattern": patterns, "count": len(matches),
               "truncated": truncated, "matches": matches[:limit]}
    if args.out:
        L.write_json(Path(args.out), payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------- main

def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="客户端基座/新玩法归属工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("scan")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--refresh", action="store_true")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("evidence")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--doc", required=True, choices=L.DOC_NAMES)
    p.add_argument("--index", default="")
    p.add_argument("--out", default="")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=cmd_evidence)

    p = sub.add_parser("assemble")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--out-yaml", default="")
    p.add_argument("--out-md", default="")
    p.add_argument("--legacy", action="store_true", help="允许旧 assemble 写路径（仅迁移用）")
    p.set_defaults(func=cmd_assemble)

    p = sub.add_parser("fields")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=cmd_fields)

    p = sub.add_parser("check")
    p.add_argument("--module-dir", required=True)
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("knowledge")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--knowledge-dir", default="")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(func=cmd_knowledge)

    p = sub.add_parser("orientation")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--out", default="")
    p.set_defaults(func=cmd_orientation)

    p = sub.add_parser("find")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--pattern", required=True, action="append",
                   help="关键字；可重复传多个（一次查完，少来回）；--regex 时按正则处理")
    p.add_argument("--regex", action="store_true")
    p.add_argument("--only", default="", help="class,symbol,message,listener,cmd 子集")
    p.add_argument("--file", default="", help="只看路径含该片段的文件")
    p.add_argument("--limit", type=int, default=40)
    p.add_argument("--out", default="")
    p.set_defaults(func=cmd_find)

    ns = parser.parse_args(argv)
    return ns.func(ns)


if __name__ == "__main__":
    sys.exit(main())

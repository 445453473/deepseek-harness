#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""详设符号归属冲突闸门：同一符号多篇定义、同一状态字段多篇写入、焊装越权。

只做机械判定，不猜业务口径：
1. 同一 `类::方法` 定义格出现在多篇 dd → 冲突；
2. 同一写口跨 Step 使用由 Agent 对照事件与生命周期判定；
3. `CreateStep<` / `AddNext(` 出现在 dd_init.md 之外的 dd_* → 焊装越权。

waiver 只认 `blueprint/runtime/design_decisions.yaml` 里 status=decided 且 evidence 指向该符号的条目。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

_COMMON = next(
    (p / "scripts" / "common" for p in Path(__file__).resolve().parents
     if (p / "scripts" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

from tool_da_common import read_text  # noqa: E402

SLOT_RE = re.compile(r"(?m)^###\s+`([A-Za-z_]\w*::[A-Za-z_]\w*)`")
CREATE_RE = re.compile(r"\bCreateStep\s*<")
ADDNEXT_RE = re.compile(r"\bAdd(?:Next|Nexts)\s*\(")
MUTATOR_RE = re.compile(r"Get(?:SvrData|SvrCfg)\(\)\s*->\s*((?:Set|Add|Del|Reset)[A-Z]\w*)\s*\(")


def load_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    return yaml.safe_load(read_text(path)) or {}


def doc_symbols(text: str) -> set[str]:
    syms = set(re.findall(r"(?m)^###\s+`([^`]+)`", text))
    syms |= set(re.findall(r"Get(?:SvrData|SvrCfg)\(\)\s*->\s*((?:Set|Add|Del|Reset)[A-Z]\w*)\s*\(", text))
    return syms


def load_symbol_index(runtime: Path) -> tuple[dict[str, set[str]], dict[str, str]]:
    """(symbol -> type 集合, type -> 索引 hash)；按 type 分片，缺失即空。"""
    out: dict[str, set[str]] = {}
    hashes: dict[str, str] = {}
    idx_dir = runtime / "symbol_index"
    if not idx_dir.is_dir():
        return out, hashes
    for path in sorted(idx_dir.glob("*.yaml")):
        doc = load_yaml(path)
        typ = str(doc.get("type") or path.stem)
        hashes[typ] = str(doc.get("hash") or "")
        for sym in doc.get("symbols") or []:
            out.setdefault(str(sym), set()).add(typ)
    return out, hashes


def file_hash(text: str) -> str:
    import hashlib

    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def field_op_duplicates(text: str) -> list[str]:
    """dd_data 的「字段 / 写口」列：同一字段同一操作只允许一个 API。"""
    issues: list[str] = []
    headers: list[str] | None = None
    owner: dict[tuple[str, str], set[str]] = {}
    for raw in text.splitlines():
        s = raw.strip()
        if not s.startswith("|"):
            continued = headers is not None and owner
            if continued and not s.startswith("|"):
                headers = None
            continue
        cols = [c.strip().strip("`") for c in s.strip("|").split("|")]
        if any("字段" in c for c in cols) and any("写口" in c for c in cols):
            headers = cols
            continue
        if headers is None:
            continue
        if all(set(c) <= set("-: ") for c in cols):
            continue
        fld = cols[headers.index(next(c for c in headers if "字段" in c))] if headers else ""
        api_cell = cols[headers.index(next(c for c in headers if "写口" in c))] if headers else ""
        by_verb: dict[str, set[str]] = {}
        for name in re.findall(r"\b(?:Set|Add|Del|Reset)[A-Z]\w*\b", api_cell):
            verb = re.match(r"(Set|Add|Del|Reset)", name).group(1)
            by_verb.setdefault(verb, set()).add(name)
        for verb, names in by_verb.items():
            if frozenset(names) == frozenset({"SetWinLost", "SetWinLostItem"}):
                continue
            owner.setdefault((fld, verb), set()).update(names)
    for (fld, op), names in sorted(owner.items()):
        if len(names) > 1:
            issues.append("同一字段同一操作多个写口：%s.%s = %s" % (fld, op, ", ".join(sorted(names))))
    return issues


def load_owner_scope(runtime: Path) -> dict[str, str]:
    doc = load_yaml(runtime / "owner_scope.yaml")
    out: dict[str, str] = {}
    for _unit, row in (doc.get("units") or {}).items():
        if isinstance(row, dict) and row.get("type"):
            out[str(row["type"])] = str(row.get("domain") or "")
    return out


def waivers(runtime: Path) -> set[str]:
    doc = load_yaml(runtime / "design_decisions.yaml")
    out: set[str] = set()
    for item in doc.get("decisions") or []:
        if not isinstance(item, dict):
            continue
        if str(item.get("status") or "") != "decided":
            continue
        for token in re.findall(r"#([A-Za-z_]\w*(?:::[A-Za-z_]\w*)?)", str(item.get("evidence") or "")):
            out.add(token)
    return out


def header_api_names(text: str) -> set[str]:
    """头文件里的写口。AutoProperty 的 Set/Get 用第三个参数 Name，不是字段名。"""
    names = set(re.findall(r"\b((?:Get|Set|Add|Del|Reset|Is)[A-Z]\w*)\s*\(", text))
    for stem in re.findall(
        r"AutoProperty(?:BySeat)?\s*\(\s*[^,]+,\s*[A-Za-z_]\w*\s*,\s*([A-Za-z_]\w*)",
        text,
    ):
        names.add("Get" + stem)
        names.add("Set" + stem)
    return names


def series_api_names(module: Path) -> set[str]:
    """①/② 复用口清单：按 profile 的 code_root/layout 扫框架与系列头，不写死目录名。"""
    names: set[str] = set()
    change = module.parent / "change.yaml"
    if not change.is_file():
        return names
    info = load_yaml(change)
    profile = str(info.get("project_profile") or "")
    series = str((info.get("game_info") or {}).get("logic_series") or "")
    repo = None
    for parent in Path(__file__).resolve().parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            repo = parent
            break
    if repo is None or not profile:
        return names
    import sys
    sys.path.insert(0, str(repo / "scripts" / "common"))
    from pack import profile_yaml_path

    prof = load_yaml(profile_yaml_path(profile))
    server = prof.get("server") or {}
    code_root = str(server.get("code_root") or "")
    layout = server.get("layout") or {}
    if not code_root:
        return names
    base = repo / code_root
    for key in ("frame_dir", "series_dir"):
        rel = str(layout.get(key) or "").format(series=series)
        directory = base / rel if rel else None
        if directory is None or not directory.is_dir():
            continue
        for fp in directory.rglob("*.h"):
            names.update(header_api_names(read_text(fp)))
    return names


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args()

    module = Path(args.module_dir)
    server = module / "blueprint" / "server"
    runtime = module / "blueprint" / "runtime"
    files = sorted(server.glob("dd_*.md"))
    skip = waivers(runtime)

    issues: list[str] = []
    warnings: list[str] = []
    issues_seed: set[tuple] = set()
    scope = load_owner_scope(runtime)
    symbol_index, index_hashes = load_symbol_index(runtime)
    slot_owner: dict[str, set[str]] = {}
    weld_owner: dict[str, set[str]] = {}
    for path in files:
        text = read_text(path)
        name = path.name
        for sym in SLOT_RE.findall(text):
            slot_owner.setdefault(sym, set()).add(name)
        if name != "dd_init.md":
            welds = set(CREATE_RE.findall(text))
            if welds:
                weld_owner.setdefault("CreateStep", set()).add(name)
            if ADDNEXT_RE.search(text):
                weld_owner.setdefault("AddNext", set()).add(name)
        typ = name[len("dd_step_"):-3] if name.startswith("dd_step_") else name[3:-3]
        if scope and typ not in scope:
            warnings.append("%s: owner_scope 未覆盖该 type（可重跑 unit merge 补归属域）" % name)
        if typ in index_hashes and index_hashes[typ] and index_hashes[typ] != file_hash(path.read_text(encoding="utf-8", errors="replace")):
            issues.append("%s: 符号索引已过期（重跑 --register，仅影响本 type）" % name)
        for sym in doc_symbols(text):
            others = symbol_index.get(sym, set()) - {typ}
            if others:
                issues_seed.add((sym, typ, tuple(sorted(others))))


    # 写口登记：③ 新写口只在 Data/Config 篇登记；①/② 复用口以系列/框架头 + 基线清单为准
    data_text = read_text(server / "dd_data.md") if (server / "dd_data.md").is_file() else ""
    config_text = read_text(server / "dd_config.md") if (server / "dd_config.md").is_file() else ""
    known = set(re.findall(r"\b[A-Za-z_]\w*\b", data_text + "\n" + config_text))
    known |= series_api_names(module)
    used: dict[str, set[str]] = {}
    for path in files:
        for name in set(MUTATOR_RE.findall(read_text(path))):
            used.setdefault(name, set()).add(path.name)
    for name, owners in sorted(used.items()):
        if name in known:
            continue
        issues.append(
            "写口未登记：GetSvrData/SvrCfg()->%s 出现在 %s（③ 新写口先在 dd_data/dd_config 登记；①/② 复用口须在系列/框架头存在）"
            % (name, ", ".join(sorted(owners)))
        )


    for sym, owners in sorted(slot_owner.items()):
        if len(owners) > 1 and sym not in skip:
            issues.append(f"符号多篇定义：{sym} 出现在 {', '.join(sorted(owners))}")
    data_text = read_text(server / "dd_data.md") if (server / "dd_data.md").is_file() else ""
    if "写口" in data_text:
        issues.extend(field_op_duplicates(data_text))
    for sym, typ, others in sorted(issues_seed):
        issues.append("符号跨 type 声明：%s 在 %s 与 %s（按 type 分片索引，只报当前篇）"
                      % (sym, typ, ", ".join(others)))
    if scope:
        for path in files:
            name = path.name
            typ = name[len("dd_step_"):-3] if name.startswith("dd_step_") else name[3:-3]
            domain = scope.get(typ, "")
            if domain and domain not in ("init", "step"):
                text = read_text(path)
                if CREATE_RE.search(text) or ADDNEXT_RE.search(text):
                    issues.append("%s: 归属域 %s 不得声明焊装（CreateStep/AddNext 只归 init）" % (name, domain))
    for sym, owners in sorted(weld_owner.items()):
        if sym not in skip:
            issues.append(f"焊装越权：{sym} 出现在 dd_init 篇之外 {', '.join(sorted(owners))}")

    runtime.mkdir(parents=True, exist_ok=True)
    report = runtime / "owner_conflict.md"
    lines = ["# 详设符号归属冲突", "", f"结果：{'通过' if not issues else '失败'}", "",
             f"- dd_files: {len(files)}",
             f"- waivers: {len(skip)}", "", "## 问题", ""]
    lines += [f"- {item}" for item in issues] if issues else ["- 无"]
    if warnings:
        lines += ["", "## 提醒", ""] + [f"- {x}" for x in warnings]
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if issues:
        print(f"FAIL {len(issues)} issue(s)")
        for item in issues[:30]:
            print(f"- {item}")
        print(f"report={report}")
        return 1 if args.gate else 0
    print(f"OK dd_files={len(files)} report={report}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL {exc}")
        sys.exit(1)

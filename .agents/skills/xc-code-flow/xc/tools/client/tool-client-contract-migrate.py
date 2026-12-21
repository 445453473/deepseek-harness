#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把现有 stage 六列表迁移成 #### 机器契约 块。

用法：
  py -3 xc/tools/client/tool-client-contract-migrate.py \
      --module-dir xtemp/42332 [--write]

默认只打印统计；--write 才修改 stage 文件。
迁移后 stage 文件头改为 `> 断言版本：2`。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client_stage_lib as S
import client_scope_lib as L
import client_code_model as M

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None


TOKEN_KINDS = ("token_contains", "contains_all", "body_contains", "not_contains",
               "preserve_baseline", "preserve_guard")


_STRUCTURED_KEYS = ("events", "tokens", "field", "source", "transform", "value",
                    "guard", "mode", "tokens_any", "callee", "cmd")


def _assertion_obj(item: dict) -> dict:
    out = {k: item.get(k) for k in ("id", "kind", "target", "step", "verify", "evidence")
           if item.get(k)}
    # 已经是结构化断言（来自上一轮契约）时原样保留，保证 --write 幂等
    for key in _STRUCTURED_KEYS:
        value = item.get(key)
        if value:
            out[key] = value
    kind = str(item.get("kind") or "")
    tokens = S._split_assertion_list(item.get("expect") or "")
    if kind == "event_listen":
        out["events"] = out.get("events") or tokens
    elif kind in TOKEN_KINDS:
        out["tokens"] = out.get("tokens") or tokens
    elif kind == "event_dispatch":
        out["events"] = out.get("events") or tokens
    elif kind == "value_equals":
        if not out.get("value"):
            raw = S._clean_assertion_value(item.get("expect") or "")
            out["value"] = raw
    elif kind == "call_edge":
        callee = str(item.get("callee") or "").strip()
        if not callee and len(tokens) == 1 and S._is_code_token(tokens[0]):
            callee = tokens[0]
        if callee:
            out["callee"] = callee
    elif kind == "cmd_register":
        cmd = str(item.get("cmd") or "").strip()
        if not cmd and len(tokens) == 1 and S._is_code_token(tokens[0]):
            cmd = tokens[0]
        if cmd:
            out["cmd"] = cmd
    elif kind == "symbol_exists":
        pass
    elif kind == "member_exists":
        pass
    else:
        out["expect"] = item.get("expect") or ""
    if kind == "field_write" and not out.get("field"):
        raw = S._clean_assertion_value(item.get("expect") or "")
        if "<-" in raw:
            left, right = [part.strip() for part in raw.split("<-", 1)]
            out["field"] = left
            out["source"] = right
        elif len(tokens) >= 2 and all(S._is_code_token(part) for part in tokens[:2]):
            out["field"] = tokens[0]
            out["source"] = tokens[1]
    return out


def _synth_assertion(atom_id: str, step: dict, facts: dict, client_root: Path) -> dict:
    symbol = str((step.get("target") or {}).get("symbol") or "")
    file = str((step.get("target") or {}).get("file") or "")
    base = {"id": "CA-%s-9%02d" % (atom_id, int(step.get("step") or 1)),
            "target": symbol, "step": str(step.get("step") or ""),
            "verify": "迁移自动生成", "evidence": "contract-migrate"}
    events = list(step.get("events") or [])
    if events:
        return {**base, "kind": "event_listen", "events": events,
                "mode": "stacked" if step.get("merge_mode") == "stacked-listen" else ""}
    fws = list(step.get("field_writes") or [])
    if fws:
        fw = fws[0]
        return {**base, "kind": "field_write", "field": fw.get("target") or "",
                "source": fw.get("source") or "", "transform": fw.get("transform") or ""}
    fa = M.file_facts(facts, file) if facts else {}
    cls, _, member = symbol.partition(".")
    info = (fa.get("classes") or {}).get(cls) or {}
    for method in info.get("methods") or []:
        if method.get("name") != member:
            continue
        body = ""
        start, end = int(method.get("body_start") or 0), int(method.get("body_end") or 0)
        if start and end and (client_root / file).is_file():
            body = L.read_text(client_root / file)[start:end]
            body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
            body = re.sub(r"//[^\n]*", "", body)
        tokens = []
        for token in re.findall(r"[A-Za-z_]\w{2,}", body):
            if token in ("this", "return", "const", "let", "var", "function", "class",
                         "true", "false", "null", "undefined", "gameData"):
                continue
            if token not in tokens:
                tokens.append(token)
            if len(tokens) >= 3:
                break
        if tokens:
            return {**base, "kind": "preserve_baseline", "tokens": tokens}
    for kind_name in ("enums", "consts"):
        info = (fa.get(kind_name) or {}).get(cls) or {}
        for idx, m in enumerate(info.get("members") or []):
            if isinstance(m, dict) and m.get("name") == member:
                return {**base, "kind": "value_equals",
                        "value": str(m.get("value") if m.get("value") is not None else "")}
            if not isinstance(m, dict) and str(m) == member:
                values = info.get("values") or []
                return {**base, "kind": "value_equals",
                        "value": str(values[idx]) if idx < len(values) else ""}
    return {**base, "kind": "symbol_exists"}


def _target_symbol_from_program(program: str) -> str:
    text = str(program or "").replace("`", "").strip()
    if not text:
        return ""
    if text.startswith("无（"):
        return text
    for seg in re.split(r"\s*->\s*", text):
        seg = seg.strip()
        if re.match(r"^[A-Za-z_]\w*\.[A-Za-z_]\w*", seg):
            return seg
    return text.split("->")[0].strip()


def _steps_for_atom(row: dict, atom: dict, facts: dict, client_root: Path,
                    ident: dict | None = None, base_symbols: dict | None = None,
                    file_map: dict | None = None) -> list[dict]:
    steps = []
    changes = row.get("changes") or []
    for chain in atom.get("chain") or []:
        if chain.get("attr") != "新增":
            continue
        program = str(chain.get("program") or "")
        symbol = _target_symbol_from_program(program)
        modules = [m.strip() for m in re.split(r"[、,，/]", chain.get("modules") or "") if m.strip()]
        category = "/".join(modules) or "none"
        no_code = (any(m in ("ui", "none") for m in modules)
                   or symbol.startswith("无")
                   or ".xml" in program.lower()
                   or "fgui" in program.lower())
        candidates = [r for r in changes
                      if str(r.get("target") or "") == symbol
                      or str(r.get("target") or "").endswith("#" + symbol)
                      or symbol in str(r.get("target") or "")]
        cr = candidates[0] if candidates else {}
        target_ref = cr.get("target_ref") if isinstance(cr.get("target_ref"), dict) else {}
        if not (target_ref.get("file") and target_ref.get("symbol")):
            target_ref = {"file": "", "symbol": symbol}
        symbol_name = str(target_ref.get("symbol") or symbol)
        file = str(target_ref.get("file") or "")
        class_name = symbol_name.split(".", 1)[0] if "." in symbol_name else ""
        if not file and ident:
            file = S._convention_file(class_name, ident)
        # action 只由基线判定：已有文件、容器或符号是 edit，新文件才 create。
        if no_code:
            fallback_action, fallback_change, fallback_state = "no-change", "no-change-extension", "extension"
        else:
            fallback_action, fallback_change, fallback_state = S.derive_symbol_action(
                symbol_name, base_symbols or {}, file_map or {}, "新增步骤", file, client_root)
        step = {
            "step": str(chain.get("step") or len(steps) + 1),
            "category": category,
            "target": {
                "file": str(cr.get("target_ref", {}).get("file") or file) if isinstance(cr.get("target_ref"), dict) else file,
                "symbol": symbol_name,
            },
            "action": str(cr.get("action") or fallback_action),
            "change": str(cr.get("change") or fallback_change),
            "current_state": str(cr.get("current_state") or fallback_state),
            "owner": str(cr.get("owner") or ""),
            "guard": str(cr.get("guard") or ""),
            "merge_mode": str(cr.get("merge_mode") or ""),
            "events": list(cr.get("events") or []),
            "field_writes": list(cr.get("field_writes") or []),
            "dependencies": list(cr.get("depends_on") or atom.get("depends_on") or []),
            "blocked_by": list(cr.get("blocked_by") or atom.get("blocked_by") or []),
            "how": str(chain.get("behavior") or cr.get("how") or ""),
            "assertions": [],
        }
        steps.append(step)
    return steps


def _insert_contract(text: str, atom_id: str, steps: list[dict], source_sha256: str) -> str:
    lines = text.splitlines()
    # 定位 atom 行
    start = None
    for i, line in enumerate(lines):
        if line.startswith("### ") and "`%s`" % atom_id in line:
            start = i
            break
    if start is None:
        return text
    # atom 结束
    end = len(lines)
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("### ") or lines[i].startswith("## "):
            end = i
            break
    # 找 #### 链路 与下一个 heading
    chain = None
    for i in range(start + 1, end):
        if lines[i].strip() == "#### 链路":
            chain = i
            break
    if chain is None:
        return text
    insert_at = end
    for i in range(chain + 1, end):
        if lines[i].startswith("#### ") or lines[i].startswith("### "):
            insert_at = i
            break
    # 删除已有机器契约
    block_start = None
    block_end = None
    for i in range(start + 1, end):
        if lines[i].strip() == "#### 机器契约":
            block_start = i
            block_end = end
            for j in range(i + 1, end):
                if lines[j].startswith("#### ") or lines[j].startswith("### "):
                    block_end = j
                    break
            break
    if block_start is not None:
        del lines[block_start:block_end]
        if block_start < insert_at:
            insert_at -= (block_end - block_start)
    payload = yaml.safe_dump({"contract_version": 1,
                              "source_sha256": source_sha256,
                              "steps": steps},
                             allow_unicode=True, sort_keys=False, width=200).rstrip("\n")
    block = ["#### 机器契约", "", "```yaml", payload, "```", ""]
    lines[insert_at:insert_at] = block
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="stage 六列表 -> 机器契约块")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--write", action="store_true")
    p.add_argument("--only-missing", action="store_true",
                   help="只给还没有机器契约的有改动原子补生成，不覆盖手写契约")
    args = p.parse_args(argv)
    mod = L.module_dir(args.module_dir)
    rows, gaps = S.build_changes_from_stages(mod, use_contract=False)
    by_atom: dict[str, list[dict]] = {}
    for row in rows:
        atom = str(row.get("atom") or "")
        if atom:
            by_atom.setdefault(atom, []).append(row)
    ident = L.identity(mod)
    baseline = L.read_json(S.runtime_dir(mod) / "client_baseline_index.json")
    base_symbols = baseline.get("symbols") or {}
    file_map = S._class_file_map(mod, ident)
    client_root = Path(ident["client_code_root"])
    if not client_root.is_absolute():
        client_root = L.repo_root() / client_root
    target_files = sorted({str((r.get("target_ref") or {}).get("file") or "")
                           for r in rows if (r.get("target_ref") or {}).get("file")})
    facts = {}
    if target_files:
        try:
            facts = M.extract_facts(client_root, target_files,
                                    out_path=L.repo_root() / "xc/tools/client/.cache/contract_migrate_facts.json")
        except Exception as exc:  # noqa: BLE001
            print("[WARN] contract-migrate facts 不可用: %s" % exc)
    total = 0
    for path in sorted(S.stage_dir(mod).glob("spec_stage_*.md")):
        parsed = S.parse_stage_file(path)
        text = L.read_text(path)
        changed = False
        for atom_id, atom in (parsed.get("atoms") or {}).items():
            source_sha = S.atom_design_hash(path, atom_id)
            existing = atom.get("contract_steps") or []
            stored = atom.get("contract_source_sha256") or ""
            if args.only_missing and existing:
                # 无来源哈希的是旧版/手写契约，保持不覆盖；带哈希的生成契约按来源刷新。
                if not stored or stored == source_sha:
                    continue
            steps = _steps_for_atom({"changes": by_atom.get(atom_id) or []}, atom, facts, client_root, ident,
                                    base_symbols, file_map)
            if not steps:
                continue
            total += len(steps)
            if args.write:
                new_text = _insert_contract(text, atom_id, steps, source_sha)
                if new_text != text:
                    text = new_text
                    changed = True
        if args.write and changed:
            if "断言版本：2" not in text and "断言版本: 2" not in text:
                text = re.sub(r"断言版本\s*[：:]\s*\d+", "断言版本：2", text, count=1)
                if "断言版本" not in text:
                    lines = text.splitlines()
                    for i, line in enumerate(lines):
                        if line.startswith("# "):
                            lines.insert(i + 1, "\n> 断言版本：2")
                            break
                    text = "\n".join(lines) + "\n"
            path.write_text(text, encoding="utf-8", newline="\n")
            print("WROTE %s" % path)
    print("契约步骤: %d ｜ change gaps: %d ｜ write=%s" % (total, len(gaps), args.write))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

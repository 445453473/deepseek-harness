# -*- coding: utf-8 -*-

# @xc.asset id: client-code-model
# @layer: tool
# @stage: code
# @profile: -
# @purpose: 加载 TypeScript AST facts，提供符号/赋值/事件查询
# @owners: tools

"""客户端代码事实模型。

- 事实由 `ts/tool-client-ts-facts.js` 用 TypeScript Compiler API 生成。
- 本模块不做正则解析；只做 facts 归一化与查询。
- 未建模结构通过 facts.diagnostics 显式返回，不静默当“不存在”。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

FACTS_VERSION = 1


class FactsUnavailable(RuntimeError):
    """Node/TypeScript 不可用，或 facts 生成失败。"""


def node_available() -> bool:
    return bool(shutil.which("node"))


def typescript_root(client_root: Path) -> Path:
    return client_root / "node_modules" / "typescript"


def extract_facts(client_root: Path, rel_files: list[str], out_path: Path | None = None,
                  timeout: int = 120) -> dict:
    """调用 Node extractor，返回 facts dict。

    strict 调用方必须把 FactsUnavailable 当作 TOOL_ERROR，不能回退 Python parser。
    """
    if not node_available():
        raise FactsUnavailable("node 不可用")
    ts_root = typescript_root(client_root)
    if not ts_root.is_dir():
        raise FactsUnavailable("typescript 不存在: %s" % ts_root)
    script = Path(__file__).resolve().parent / "ts" / "tool-client-ts-facts.js"
    if not script.is_file():
        raise FactsUnavailable("facts extractor 不存在: %s" % script)
    files = sorted({str(f).replace("\\", "/").lstrip("./") for f in rel_files if str(f).strip()})
    out = out_path or (Path(tempfile.gettempdir()) / "client_ts_facts.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["node", str(script), "--client-root", str(client_root), "--out", str(out)]
    for rel in files:
        cmd.extend(["--file", rel])
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise FactsUnavailable(detail[-1] if detail else "ts facts extractor failed")
    try:
        data = json.loads(out.read_text(encoding="utf-8"))
    except Exception as exc:
        raise FactsUnavailable("facts JSON 解析失败: %s" % exc) from exc
    if data.get("version") != FACTS_VERSION:
        raise FactsUnavailable("facts version=%s，期望 %s" % (data.get("version"), FACTS_VERSION))
    return data


def load_facts(path: Path) -> dict:
    if not path.is_file():
        raise FactsUnavailable("缺 facts 文件: %s" % path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != FACTS_VERSION:
        raise FactsUnavailable("facts version=%s，期望 %s" % (data.get("version"), FACTS_VERSION))
    return data


def file_facts(facts: dict, rel: str) -> dict:
    return (facts.get("files") or {}).get(str(rel).replace("\\", "/")) or {}


def facts_to_parsed(rel: str, fa: dict) -> dict:
    """把 facts 单文件归一成 client_scope_lib.parse_ts 的旧结构，便于渐进迁移。"""
    parsed = {
        "file": rel,
        "classes": {}, "enums": {}, "interfaces": {}, "consts": {}, "functions": {},
        "cmd_registrations": [], "listeners": [], "warnings": [],
        "method_defs": [], "field_defs": [], "facts": fa,
    }
    for name, info in (fa.get("classes") or {}).items():
        method_defs = []
        listeners = []
        for m in info.get("methods") or []:
            method = {
                "class": name,
                "name": m.get("name") or "",
                "start_line": m.get("line") or 0,
                "end_line": m.get("end_line") or 0,
                "params": m.get("params") or "",
                "return_type": m.get("return_type") or "",
                "body_hash": m.get("body_hash") or "",
                "body": "",
                "events": list(m.get("events") or []),
                "decorators": [d.get("name") + "(" + ", ".join(d.get("args") or []) + ")"
                                for d in (m.get("decorators") or [])],
                "is_getter": bool(m.get("getter")),
                "is_setter": bool(m.get("setter")),
                "is_overload": bool(m.get("is_overload")),
                "kind": m.get("kind") or "method",
            }
            method_defs.append(method)
            for event in method["events"]:
                listeners.append({"event": event, "method": method["name"], "line": method["start_line"]})
        field_defs = []
        for f in info.get("fields") or []:
            field_defs.append({
                "class": name,
                "name": f.get("name") or "",
                "optional": bool(f.get("optional")),
                "type": f.get("type") or "",
                "default": f.get("initializer") or "",
                "line": f.get("line") or 0,
            })
        parsed["classes"][name] = {
            "kind": "class",
            "fields": sorted({f["name"] for f in field_defs}),
            "methods": sorted({m["name"] for m in method_defs}),
            "listeners": listeners,
            "field_defs": field_defs,
            "method_defs": method_defs,
            "start_line": info.get("line") or 0,
            "end_line": info.get("end_line") or 0,
            "extends": info.get("extends") or "",
        }
        parsed["method_defs"].extend(method_defs)
        parsed["field_defs"].extend(field_defs)
        parsed["listeners"].extend({"class": name, **item} for item in listeners)
    for name, info in (fa.get("enums") or {}).items():
        members = [m.get("name") for m in (info.get("members") or []) if m.get("name")]
        values = [str(m.get("value")) for m in (info.get("members") or []) if m.get("value") is not None]
        parsed["enums"][name] = {
            "kind": "enum", "members": members, "values": values,
            "start_line": info.get("line") or 0,
            "const": bool(info.get("const")),
        }
    for name, info in (fa.get("interfaces") or {}).items():
        fields = [m.get("name") for m in (info.get("members") or []) if m.get("kind") == "field"]
        methods = [m.get("name") for m in (info.get("members") or []) if m.get("kind") == "method"]
        parsed["interfaces"][name] = {
            "kind": "interface", "fields": fields, "methods": methods,
            "start_line": info.get("line") or 0,
        }
    for name, info in (fa.get("consts") or {}).items():
        parsed["consts"][name] = {
            "kind": "const",
            "members": list(info.get("members") or []),
            "values": list(info.get("values") or []),
            "start_line": info.get("line") or 0,
        }
    for name, info in (fa.get("functions") or {}).items():
        parsed["functions"][name] = {
            "kind": "function",
            "start_line": info.get("line") or 0,
            "end_line": info.get("end_line") or 0,
            "body_hash": info.get("body_hash") or "",
        }
    for reg in fa.get("registrations") or []:
        call = str(reg.get("kind") or "")
        if call in ("addXYCmd", "addRecoverCmd"):
            args = reg.get("args") or []
            cmd = ""
            if args:
                import re
                m = re.search(r"new\s+([A-Za-z_]\w*)", args[0])
                cmd = m.group(1) if m else args[0]
            parsed["cmd_registrations"].append({
                "class": reg.get("class") or "",
                "method": call,
                "cmd": cmd,
            })
    for diag in fa.get("diagnostics") or []:
        parsed["warnings"].append("%s:%s %s" % (rel, diag.get("line") or 0, diag.get("code") or "diagnostic"))
    return parsed


def extract_parsed(client_root: Path, rel_files: list[str], out_path: Path | None = None) -> dict[str, dict]:
    facts = extract_facts(client_root, rel_files, out_path=out_path)
    return {rel: facts_to_parsed(rel, fa) for rel, fa in (facts.get("files") or {}).items()}


def symbol_occurrences(facts: dict, symbol: str, rel: str = "") -> list[dict]:
    """按 Class.member / Enum.member / Const.key 返回 occurrence。"""
    text = str(symbol or "").replace("`", "").strip()
    files = [rel] if rel else list((facts.get("files") or {}).keys())
    out: list[dict] = []
    for file in files:
        fa = file_facts(facts, file)
        cls, _, member = text.partition(".")
        if not member:
            if cls in (fa.get("classes") or {}):
                info = fa["classes"][cls]
                out.append({"class": cls, "kind": "class", "file": file, "line": info.get("line") or 0})
            continue
        info = (fa.get("classes") or {}).get(cls)
        if info:
            for m in info.get("methods") or []:
                if m.get("name") == member:
                    out.append({
                        "class": cls, "name": member, "kind": "method", "file": file,
                        "line": m.get("line") or 0, "events": list(m.get("events") or []),
                        "body_hash": m.get("body_hash") or "",
                        "is_getter": bool(m.get("getter")), "is_setter": bool(m.get("setter")),
                        "is_overload": bool(m.get("is_overload")),
                    })
            if out:
                continue
            for f in info.get("fields") or []:
                if f.get("name") == member:
                    out.append({"class": cls, "name": member, "kind": "field", "file": file,
                                "line": f.get("line") or 0})
            if out:
                continue
        enum = (fa.get("enums") or {}).get(cls)
        if enum:
            for m in enum.get("members") or []:
                if m.get("name") == member:
                    out.append({"class": cls, "name": member, "kind": "enum_member", "file": file,
                                "line": m.get("line") or 0, "value": m.get("value")})
            if out:
                continue
        iface = (fa.get("interfaces") or {}).get(cls)
        if iface:
            for m in iface.get("members") or []:
                if m.get("name") == member:
                    out.append({"class": cls, "name": member,
                                "kind": "interface_member" if m.get("kind") == "field" else "interface_method",
                                "file": file, "line": m.get("line") or 0,
                                "type": m.get("type") or ""})
            if out:
                continue
        const = (fa.get("consts") or {}).get(cls)
        if const and member in (const.get("members") or []):
            out.append({"class": cls, "name": member, "kind": "const_member", "file": file,
                        "line": const.get("line") or 0})
    return out


def resolve_symbol(facts: dict, symbol: str, rel: str = "") -> dict:
    """返回 known/missing/unknown，不让空列表冒充不存在。"""
    text = str(symbol or "").replace("`", "").strip()
    cls = text.split(".", 1)[0]
    files = [rel] if rel else list((facts.get("files") or {}).keys())
    known_container = False
    diagnostics: list[dict] = []
    for file in files:
        fa = file_facts(facts, file)
        if (cls in (fa.get("classes") or {}) or cls in (fa.get("enums") or {})
                or cls in (fa.get("consts") or {}) or cls in (fa.get("interfaces") or {})):
            known_container = True
        for diag in fa.get("diagnostics") or []:
            diagnostics.append(diag)
    occ = symbol_occurrences(facts, text, rel)
    if occ:
        return {"status": "known", "occurrences": occ, "diagnostics": diagnostics}
    if known_container:
        return {"status": "missing", "occurrences": [], "diagnostics": diagnostics}
    return {"status": "unknown", "occurrences": [], "diagnostics": diagnostics}


def variables(facts: dict, rel: str = "", container: str = "") -> list[dict]:
    out: list[dict] = []
    files = [rel] if rel else list((facts.get("files") or {}).keys())
    for file in files:
        fa = file_facts(facts, file)
        for item in fa.get("variables") or []:
            if container and item.get("container") != container:
                continue
            out.append({**item, "file": file})
    return out


def assignments(facts: dict, rel: str = "", container: str = "", lhs_prefix: str = "") -> list[dict]:
    out: list[dict] = []
    files = [rel] if rel else list((facts.get("files") or {}).keys())
    for file in files:
        fa = file_facts(facts, file)
        for item in fa.get("assignments") or []:
            if container and item.get("container") != container:
                continue
            if lhs_prefix and not str(item.get("lhs") or "").startswith(lhs_prefix):
                continue
            out.append({**item, "file": file})
    return out


def field_matches(lhs: str, field: str) -> bool:
    """匹配设计字段与代码左值：忽略 this.，允许局部别名只保留末尾路径。

    设计常写 `Class.field` 或 `panel.C_Bank.selectedIndex`，代码里是
    `gameData.field` / `panel.C_Bank.selectedIndex`；按段后缀比较，避免把
    容器变量名当字段差异。
    """
    def _parts(value: str) -> list[str]:
        return [p for p in str(value or "").split(".") if p and p != "this"]

    left = _parts(lhs)
    want = _parts(field)
    if not left or not want:
        return False
    if left == want:
        return True
    if left[-1] != want[-1]:
        return False
    if len(left) == 1 or len(want) == 1:
        return True
    if left[-2:] == want[-2:]:
        return True
    # 设计写 Class.field，代码常写局部别名 gameData.field / panel.field。
    return want[-2][:1].isupper() and not left[-2][:1].isupper()


def event_bindings(facts: dict, class_name: str, method: str, rel: str = "") -> list[dict]:
    out: list[dict] = []
    files = [rel] if rel else list((facts.get("files") or {}).keys())
    for file in files:
        fa = file_facts(facts, file)
        info = (fa.get("classes") or {}).get(class_name) or {}
        for m in info.get("methods") or []:
            if m.get("name") != method:
                continue
            for idx, event in enumerate(m.get("events") or []):
                out.append({"event": event, "class": class_name, "method": method,
                            "file": file, "line": m.get("line") or 0, "index": idx})
    return out


def calls(facts: dict, rel: str = "", caller: str = "") -> list[dict]:
    out: list[dict] = []
    files = [rel] if rel else list((facts.get("files") or {}).keys())
    for file in files:
        fa = file_facts(facts, file)
        for item in fa.get("calls") or []:
            if caller and item.get("caller") != caller:
                continue
            out.append({**item, "file": file})
    return out

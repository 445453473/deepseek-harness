#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""@purpose 参考/基线能力扫描的公共纯函数：只提取符号，不判定、不带玩法口径。

调用方自行解析目录并做判定；本模块不读 profile、不读 waiver、不返回退出码。
"""
from __future__ import annotations

import re
from pathlib import Path

CLASS_RE = re.compile(r"(?m)^\s*class\s+(\w+)\s*:\s*public\s+(\w+)")
CREATE_STEP_RE = re.compile(r"CreateStep\s*<\s*([A-Za-z_]\w*)\s*>")
CONTEXT_METHOD_RE = re.compile(
    r"\b(?:bool|void|int8_t|int16_t|int32_t|int64_t|uint8_t|uint16_t|uint32_t|uint64_t)\s+"
    r"((?:Send|Fill)\w+)\s*\("
)
CONTEXT_CALL_RE = re.compile(r"GetContext\s*\(\s*\)\s*->\s*((?:Send|Fill)\w+)\s*\(")
MSG_RE = re.compile(r"(?m)^\s*message\s+([A-Za-z_]\w*)\s*\{")
PROTO_FIELD_RE = re.compile(
    r"^\s*(?:repeated\s+|optional\s+|required\s+)?[\w.]+(?:<[^>]*>)?\s+([A-Za-z_]\w*)\s*=\s*\d+"
)
AUTO_PROP_RE = re.compile(r"AutoProperty(?:BySeat)?\s*\(\s*[^,]+,\s*(\w+)")
PROTO_USE_RE = re.compile(r"\b[\w:]*::(Msg\w+)\b")

SCHEMA = "baseline_capabilities/v1"
SCALAR_CATS = ("init_steps", "classes", "context_methods", "protocol_messages", "data_config_props")


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _files(root: Path, suffixes: tuple[str, ...]) -> list[Path]:
    if not root.is_dir():
        return []
    return [p for p in sorted(root.rglob("*")) if p.is_file() and p.suffix.lower() in suffixes]


def resolve_common_dir(series_dir: Path) -> Path:
    direct = series_dir / "common_game"
    if direct.is_dir():
        return direct
    if series_dir.is_dir():
        cands = [p for p in sorted(series_dir.iterdir()) if p.is_dir() and "common" in p.name.lower()]
        if len(cands) == 1:
            return cands[0]
    return series_dir


def resolve_proto_dir(common_dir: Path) -> Path:
    direct = common_dir / "protocol"
    return direct if direct.is_dir() else common_dir


def resolve_context_h(common_dir: Path) -> Path | None:
    direct = common_dir / "common_game_context.h"
    if direct.is_file():
        return direct
    cands = sorted(p for p in common_dir.glob("*context*.h") if p.is_file()) if common_dir.is_dir() else []
    return cands[0] if cands else None


def resolve_init_cpp(common_dir: Path) -> Path | None:
    direct = common_dir / "common_game_init.cpp"
    if direct.is_file():
        return direct
    cands = sorted(p for p in common_dir.glob("*init*.cpp") if p.is_file()) if common_dir.is_dir() else []
    return cands[0] if cands else None


def scan_init_steps(common_dir: Path) -> list[str]:
    init = resolve_init_cpp(common_dir)
    return sorted(set(CREATE_STEP_RE.findall(read_text(init)))) if init else []


def scan_context_methods(common_dir: Path) -> list[str]:
    ctx = resolve_context_h(common_dir)
    return sorted(set(CONTEXT_METHOD_RE.findall(read_text(ctx)))) if ctx else []


def scan_context_calls(common_dir: Path) -> list[str]:
    found: set[str] = set()
    for p in _files(common_dir, (".h", ".hpp", ".cpp", ".cc")):
        found.update(CONTEXT_CALL_RE.findall(read_text(p)))
    return sorted(found)


def scan_proto(proto_dir: Path) -> tuple[list[str], dict[str, list[str]]]:
    messages: set[str] = set()
    fields: dict[str, set[str]] = {}
    for p in _files(proto_dir, (".proto",)):
        text = read_text(p)
        for m in MSG_RE.finditer(text):
            name = m.group(1)
            messages.add(name)
            depth = 0
            end = len(text)
            for i in range(m.end() - 1, len(text)):
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                    if depth == 0:
                        end = i
                        break
            bucket = fields.setdefault(name, set())
            for line in text[m.end():end].splitlines():
                fm = PROTO_FIELD_RE.match(line)
                if fm:
                    bucket.add(fm.group(1))
    return sorted(messages), {k: sorted(v) for k, v in fields.items()}


def scan_classes(common_dir: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in _files(common_dir, (".h",)):
        text = read_text(p)
        matches = list(CLASS_RE.finditer(text))
        for i, m in enumerate(matches):
            body = text[m.end(): matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            methods: list[str] = []
            for line in body.splitlines():
                if "virtual" not in line and "override" not in line:
                    continue
                mm = re.search(r"([A-Za-z_]\w*)\s*\(", line)
                if mm and not line.strip().startswith("virtual ~"):
                    name = mm.group(1)
                    if name not in methods:
                        methods.append(name)
            out.setdefault(m.group(1), {"base": m.group(2), "file": p.name, "methods": methods})
    return out


def scan_auto_props(common_dir: Path) -> list[str]:
    found: set[str] = set()
    for p in sorted(common_dir.glob("*.h")) if common_dir.is_dir() else []:
        found.update(AUTO_PROP_RE.findall(read_text(p)))
    return sorted(found)


def referenced_messages(common_dir: Path) -> list[str]:
    found: set[str] = set()
    for p in _files(common_dir, (".h", ".hpp", ".cpp", ".cc")):
        found.update(PROTO_USE_RE.findall(read_text(p)))
    return sorted(found)


def scan_contract(series_dir: Path) -> dict:
    common = resolve_common_dir(series_dir)
    messages, fields = scan_proto(resolve_proto_dir(common))
    return {
        "schema": SCHEMA,
        "scope": "series_common",
        "init_steps": scan_init_steps(common),
        "classes": sorted(scan_classes(common)),
        "context_methods": scan_context_methods(common),
        "protocol_messages": messages,
        "protocol_fields": fields,
        "data_config_props": scan_auto_props(common),
    }


def diff_contract(old: dict, new: dict) -> dict[str, list[str]]:
    lost: dict[str, list[str]] = {}
    for cat in SCALAR_CATS:
        gone = sorted(set(old.get(cat) or []) - set(new.get(cat) or []))
        if gone:
            lost[cat] = gone
    old_fields = old.get("protocol_fields") or {}
    new_fields = new.get("protocol_fields") or {}
    field_lost: dict[str, list[str]] = {}
    for msg, fields in old_fields.items():
        gone = sorted(set(fields or []) - set(new_fields.get(msg) or []))
        if gone:
            field_lost[msg] = gone
    if field_lost:
        lost["protocol_fields"] = field_lost
    return lost


def flatten_lost(lost: dict) -> list[str]:
    rows: list[str] = []
    for cat, value in lost.items():
        if cat == "protocol_fields":
            for msg, fields in value.items():
                rows += ["%s:%s.%s" % (cat, msg, f) for f in fields]
        else:
            rows += ["%s:%s" % (cat, x) for x in value]
    return rows


def series_root(root: Path | None, series: str) -> Path | None:
    """对账只认名为 game_<series> 的目录。game_simple 只在 series 本身是 simple 时成立。"""
    if root is None or not series or not root.is_dir():
        return None
    if root.name == "game_%s" % series:
        return root
    for cand in (root / "src" / ("game_%s" % series), root / ("game_%s" % series)):
        if cand.is_dir():
            return cand
    return None


def step_key(class_name: str) -> str:
    """同一职责的步骤类归一。CommonGame / Box / Game 只是系列前缀。"""
    key = class_name
    for prefix in ("CommonGame", "Box"):
        if key.startswith(prefix) and len(key) > len(prefix):
            key = key[len(prefix):]
            break
    if key.startswith("Game") and len(key) > len("Game"):
        key = key[len("Game"):]
    key = re.sub(r"Step$", "", key)
    return key.lower()

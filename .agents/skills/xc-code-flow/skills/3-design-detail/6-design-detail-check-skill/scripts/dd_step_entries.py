#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 入口解析（从 blueprint 抽出的共享实现）。"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_COMMON = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
                if (p / "xc" / "tools" / "common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
import requirement_cards as cards  # noqa: E402
from text_scan import extract_idents as _shared_extract_idents  # noqa: E402


H2_RE = re.compile(r"(?m)^##\s+")

TABLE_ROW_RE = re.compile(r"^\|")

SEP_RE = re.compile(r"^\|\s*:?-{3,}")

STEP_RE = re.compile(r"(?m)^\d+\.\s+\S")

IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

_READ_CITE_RE = re.compile(r"读[^。\n]{0,40}(?:篇|格|`dd_[^`]+`)")

_CITE_LINE_RE = re.compile(
    r"步骤见|本格只提供|本口只读|本文件只声明|见\s*`?dd_|读[^。\n]{0,40}(?:篇|格|`dd_)"
)

_GETSET_IDENT_RE = re.compile(r"\b(?:Get|Set|Is)[A-Z][A-Za-z0-9_]*\b")

_SLOT_SKIP_TITLES = frozenset({"调整", "新增", "复用", "①", "②", "③", "—", "-"})

_CALL_RE = re.compile(
    r"\b([A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*)\s*\("
)

_HOST_GET = frozenset(
    {
        "GetSvrData",
        "GetSvrCfg",
        "GetAlgorithm",
        "GetContext",
        "GetGameInterface",
    }
)

SKIP_SYMBOLS = {"", "—", "-", "–", "无", "blocked", "{符号}", "{落点}", "{查询函数名}"}

WELD_VERBS = {
    "DelAllStep",
    "SetFirstStep",
    "CreateStep",
    "AddNext",
    "AddNexts",
    "SetNexts",
    "SetResultStep",
}

SPEC_ID_RE = re.compile(cards.REFERENCE.pattern.replace("([A-Z]", "(?:[A-Z]", 1)
                        + r"|\b[A-Z][A-Z0-9]*-\d{2,4}(?:-R\d+)?\b")

def split_h2(text: str) -> dict[str, str]:
    parts = H2_RE.split(text)
    out: dict[str, str] = {}
    for part in parts[1:]:
        line, _, rest = part.partition("\n")
        title = line.strip()
        if title.startswith("1.") or title.startswith("1 "):
            out["list"] = rest
        elif title.startswith("2.") or title.startswith("2 "):
            out["blueprint"] = rest
        elif title.startswith("3.") or title.startswith("3 "):
            out["forbid"] = rest
    return out

def parse_table(section: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    header: list[str] = []
    for raw in section.splitlines():
        line = raw.strip()
        if SEP_RE.match(line):
            continue
        if not TABLE_ROW_RE.match(line):
            header = []
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not header:
            header = cells
            continue
        if len(cells) < len(header):
            cells.extend([""] * (len(header) - len(cells)))
        rows.append({header[i]: cells[i] for i in range(len(header))})
    return rows

def _line_is_cite_or_getset(line: str) -> bool:
    if _CITE_LINE_RE.search(line):
        return True
    stripped = _READ_CITE_RE.sub("", line)
    stripped = _GETSET_IDENT_RE.sub("", stripped)
    stripped = SPEC_ID_RE.sub("", stripped)
    stripped = IDENT_RE.sub("", stripped)
    stripped = re.sub(r"[`*|,;:：。、（）()\[\]/\\\-\s\d\.]", "", stripped)
    return not stripped

_DISPATCH_STEPKEY = {
    "play": "PlayStep",
    "pung": "PungStep",
    "chow": "ChowStep",
    "wait": "WaitStep",
    "hu": "HuStep",
    "huchoose": "HuChooseStep",
    "action": "ActionStep",
    "mkong": "MKongStep",
    "ckong": "CKongStep",
    "tkong": "TKongStep",
    "nexttake": "NextTakeStep",
    "selftake": "SelfTakeStep",
    "zhuangselftake": "ZhuangSelfTakeStep",
    "result": "ResultStep",
    "mix_card": "MixCardStep",
}

def step_key_from_text(text: str, typ: str) -> str:
    listing = split_h2(text).get("list", "")
    for row in parse_table(listing):
        for col in ("符号", "StepKey"):
            for ident in extract_idents(row.get(col) or ""):
                if ident.endswith("Step"):
                    return ident
    return _DISPATCH_STEPKEY.get(typ) or (typ[:1].upper() + typ[1:] + "Step")

def _numbered_items(body: str) -> list[str]:
    parts = re.split(r"(?m)(?=^\d+\.\s+\S)", body)
    return [part.strip() for part in parts if re.match(r"^\d+\.\s+\S", part.strip())]

def _item_is_cite(item: str) -> bool:
    if _CITE_LINE_RE.search(item) or re.search(r"`?dd_[a-z0-9_]+\.md`?", item):
        return True
    return all(
        _line_is_cite_or_getset(ln)
        for ln in item.splitlines()
        if ln.strip()
    ) and bool(item.strip())

def _item_calls(item: str, step_key: str, skip: set[str]) -> set[str]:
    found: set[str] = set()
    for raw in _CALL_RE.findall(item):
        short = raw.split("::")[-1]
        if short in skip or short in _HOST_GET or short in WELD_VERBS:
            continue
        if short.startswith(("Get", "Set", "Is")) and "::" not in raw:
            continue
        if "::" in raw:
            host = raw.split("::")[0]
            # 入口只在 Step 类上。Algorithm::GetSuit 这类共享工具是被调用，不是本条入口。
            if not host.endswith("Step") and host != step_key:
                continue
            found.add(raw)
        else:
            found.add("%s::%s" % (step_key, short))
    return found

def step_id_entries(
    text: str,
    typ: str,
    allowed: set[str] | None = None,
    skip: set[str] | None = None,
) -> dict[str, set[str]]:
    """§2 编号行：本轮号 × 正文调用符号。引用邻篇 / 只 accessor 的行不进。"""
    step_key = step_key_from_text(text, typ)
    skip = skip or set()
    blueprint = split_h2(text).get("blueprint", "")
    by_id: dict[str, set[str]] = {}
    inherit: set[str] = set()
    for title, body in slot_bodies(blueprint).items():
        if title in _SLOT_SKIP_TITLES:
            continue
        inherit = set()
        if re.match(r"^[A-Z][A-Za-z0-9]*$", title) and not title.endswith("Step") and title not in skip:
            inherit = {"%s::%s" % (step_key, title)}
        for item in _numbered_items(body):
            ids = set(SPEC_ID_RE.findall(item))
            if allowed is not None:
                ids &= allowed
            named = _item_calls(item, step_key, skip)
            if named:
                inherit = set(named)
            if not ids or _item_is_cite(item):
                continue
            for rid in ids:
                by_id.setdefault(rid, set()).update(named or inherit)
    return {rid: found for rid, found in by_id.items() if found}

def step_entry_miss_ids(
    text: str,
    typ: str,
    allowed: set[str] | None = None,
    skip: set[str] | None = None,
) -> list[str]:
    """§2 带号、非引用、却点不出入口的条目上那些编号。抢号闸靠入口对齐，点不出就得报。"""
    step_key = step_key_from_text(text, typ)
    skip = skip or set()
    blueprint = split_h2(text).get("blueprint", "")
    miss: set[str] = set()
    for title, body in slot_bodies(blueprint).items():
        if title in _SLOT_SKIP_TITLES:
            continue
        inherit: set[str] = set()
        if re.match(r"^[A-Z][A-Za-z0-9]*$", title) and not title.endswith("Step") and title not in skip:
            inherit = {"%s::%s" % (step_key, title)}
        for item in _numbered_items(body):
            ids = set(SPEC_ID_RE.findall(item))
            if allowed is not None:
                ids &= allowed
            named = _item_calls(item, step_key, skip)
            if named:
                inherit = set(named)
            if not ids or _item_is_cite(item):
                continue
            if not named and not inherit:
                miss.update(ids)
    return sorted(miss)

def _listing_accessors(server_dir: Path) -> set[str]:
    names: set[str] = set()
    for path in Path(server_dir).glob("dd_*.md"):
        if path.name.startswith("dd_step_") or _empty(path):
            continue
        listing = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("list", "")
        for row in parse_table(listing):
            for col in ("符号", "字段", "SetXxx"):
                for ident in extract_idents(row.get(col) or ""):
                    if ident.startswith(("Get", "Set", "Is")):
                        names.add(ident)
    return names

def extract_idents(cell: str) -> list[str]:
    return _shared_extract_idents(cell, IDENT_RE, SKIP_SYMBOLS)

def split_slot_names(seg: str) -> list[str]:
    cleaned = seg.replace("::", "/").replace("+", "/")
    names: list[str] = []
    for piece in cleaned.split("/"):
        piece = piece.strip().strip("`")
        if not piece or piece in SKIP_SYMBOLS:
            continue
        idents = extract_idents(piece)
        names.extend(idents if idents else [piece])
    return names

def slot_bodies(blueprint: str) -> dict[str, str]:
    parts = re.split(r"(?m)^###\s+", blueprint)
    out: dict[str, str] = {}
    for part in parts[1:]:
        title, _, rest = part.partition("\n")
        names: list[str] = []
        for seg in re.findall(r"`([^`]+)`", title):
            names.extend(split_slot_names(seg))
        for name in names:
            if not name or name in SKIP_SYMBOLS:
                continue
            if name in out and STEP_RE.search(out[name]):
                continue
            out[name] = rest
    return out

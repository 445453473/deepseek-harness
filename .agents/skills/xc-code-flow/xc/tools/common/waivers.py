#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""@purpose 统一 waiver 读取与判定：scope + 过期；兼容旧单条与 waivers 列表。

schema:
  version: 1
  waivers:
    - id: init:CommonGameMixCard
      reason: 本玩法明确不提供洗牌能力
      scope: capability        # capability|proto|compile|all
      expires: 2026-12-31
      review_at: 2026-09-30

只认 `waivers: []` 列表；单条旧格式不再解析。缺 scope 按 all；无 expires 视为永久。
"""
from __future__ import annotations

import datetime as _dt
import re
from pathlib import Path

import yaml

SCOPES = ("capability", "proto", "compile", "all")
_PLACEHOLDER_RE = re.compile(r"^(?:无|待补|tbd|todo|n/?a|-)+$", re.I)


def _read(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse(doc) -> list[dict]:
    if not isinstance(doc, dict):
        return []
    rows = doc.get("waivers")
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def load(path: Path | None) -> tuple[list[dict], list[str]]:
    if path is None or not path.is_file():
        return [], []
    try:
        doc = yaml.safe_load(_read(path)) or {}
    except yaml.YAMLError as exc:
        return [], ["invalid waiver yaml: %s" % exc]
    return parse(doc), []


def entry_scopes(entry: dict) -> list[str]:
    raw = entry.get("scope")
    if isinstance(raw, str):
        return [raw] if raw else []
    if isinstance(raw, list):
        return [str(x) for x in raw if x]
    return ["all"]


def check(entry: dict, scope: str, today: _dt.date | None = None) -> tuple[bool, str]:
    ident = str(entry.get("id") or "").strip()
    reason = str(entry.get("reason") or "").strip()
    if not ident:
        return False, "missing id"
    if len(reason) < 8 or _PLACEHOLDER_RE.match(reason.replace(" ", "")):
        return False, "reason too short or placeholder"
    scopes = entry_scopes(entry)
    bad = [s for s in scopes if s not in SCOPES]
    if bad:
        return False, "bad scope %s" % ",".join(bad)
    if scope not in scopes and "all" not in scopes:
        return False, "scope mismatch"
    review_at = entry.get("review_at")
    if review_at:
        try:
            _dt.date.fromisoformat(str(review_at))
        except ValueError:
            return False, "bad review_at"
    expires = entry.get("expires")
    if expires:
        try:
            day = _dt.date.fromisoformat(str(expires))
        except ValueError:
            return False, "bad expires"
        if (today or _dt.date.today()) > day:
            return False, "expired %s" % expires
    return True, ""


def select(entries: list[dict], scope: str, today: _dt.date | None = None) -> tuple[dict[str, dict], list[str], list[str]]:
    active: dict[str, dict] = {}
    problems: list[str] = []
    permanent: list[str] = []
    for entry in entries:
        ident = str(entry.get("id") or "").strip()
        ok, why = check(entry, scope, today)
        if ok:
            active[ident] = entry
            if not entry.get("expires"):
                permanent.append(ident)
        elif ident:
            problems.append("%s: %s" % (ident, why))
    return active, problems, permanent

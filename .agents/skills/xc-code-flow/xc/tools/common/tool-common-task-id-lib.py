# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-task-id-lib
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-task-id-lib
# @owners: tools

"""Canonical task ID parsing for task.md (shared by check / export / prepare).

Supported forms (game-mahjong weak-model fine-split):
  T001, T12, I003          — plain numeric
  T012a, T035b, T039h      — one letter suffix (a-z), siblings of same number

Normalization:
  T12a / t012A → T012a     — zero-pad digits (width 3), prefix upper, suffix lower

Depends may carry end tag: T075@server / T077a@client → base T075 / T077a.
"""
from __future__ import annotations

import re
from typing import Iterable, Optional, Set

# Single letter suffix optional; do not allow multi-letter (T012aa) or underscore.
TASK_ID_BODY = r"[TI]\d+[a-zA-Z]?"

TASK_ID_RE = re.compile(rf"^({TASK_ID_BODY})$", re.I)
TASK_ID_EXTRACT_RE = re.compile(rf"^({TASK_ID_BODY})(?:@\w+)?$", re.I)

TASK_LINE_RE = re.compile(
    rf"^\s*-\s*\[(?P<done>[ xX])\]\s*(?P<id>{TASK_ID_BODY})"
    rf"(?:\s*[:：]\s*|\s+)(?P<goal>.+?)\s*$"
)

# prepare_regen uncheck: keep groups for rewrite
TASK_LINE_UNCHECK_RE = re.compile(
    rf"^(\s*-\s*)\[(?P<done>[ xX])\](\s*(?P<id>{TASK_ID_BODY})\b.*)$"
)

# Lines that look like task checkboxes but may use illegal IDs
LOOKS_LIKE_TASK_RE = re.compile(r"^\s*-\s*\[[ xX]\]\s*[TI]\d+", re.I)

RANGE_RE = re.compile(r"^(T|I)(\d+)\s*-\s*(T|I)?(\d+)$", re.I)


def norm_tid(tid: str) -> str:
    """Normalize to T012 / T012a form."""
    raw = str(tid or "").strip()
    if not raw:
        return raw
    m = TASK_ID_EXTRACT_RE.match(raw)
    if not m:
        return raw.upper()
    body = m.group(1)
    prefix = body[0].upper()
    rest = body[1:]
    # split digits + optional letter
    m2 = re.match(r"^(\d+)([a-zA-Z]?)$", rest)
    if not m2:
        return raw.upper()
    num = int(m2.group(1))
    suffix = (m2.group(2) or "").lower()
    return "%s%03d%s" % (prefix, num, suffix)


def base_tid(dep: str) -> str:
    """Strip @server/@client (or other @tag) then normalize."""
    return norm_tid(str(dep or "").strip())


def parse_range(spec: Optional[str]) -> Optional[Set[str]]:
    """Parse T001-T020 and/or comma lists including T012a.

    Numeric ranges only expand plain Tnnn (no letter suffixes inside the range).
    Explicit suffix IDs in a comma list are kept.
    """
    if not spec or not str(spec).strip():
        return None
    out: Set[str] = set()
    for part in re.split(r"[,，\s]+", str(spec).strip()):
        if not part:
            continue
        m = RANGE_RE.match(part)
        if m:
            a, b = int(m.group(2)), int(m.group(4))
            prefix = m.group(1).upper()
            if a > b:
                a, b = b, a
            for n in range(a, b + 1):
                out.add("%s%03d" % (prefix, n))
        else:
            out.add(norm_tid(part))
    return out or None


def split_depends(val: str) -> list:
    parts = []
    for x in re.split(r"[,，]", val or ""):
        x = x.strip()
        if not x or x in ("—", "-", "无", "none", "None"):
            continue
        parts.append(x.strip())
    return parts

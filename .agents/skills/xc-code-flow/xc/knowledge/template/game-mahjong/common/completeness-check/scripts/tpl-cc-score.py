# -*- coding: utf-8 -*-

# @xc.asset id: tpl-cc-score
# @layer: tpl
# @stage: common/cc
# @profile: game-mahjong
# @purpose: spec landing + implementation depth (no online ref, no play-specific paths)
# @owners: template/game-mahjong

"""Mahjong-generic completeness: landing coverage vs implementation depth.

Landing = design symbols present in comment-stripped code (alias counts 0.7).
Depth = declare / define / wire / verify. No online/reference comparison.
No file-existence fallback. Missing design anchors are gaps, excluded from averages.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

SPEC_ID_RE = re.compile(r"(CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-(\d{3})")
SPEC_RANGE_RE = re.compile(
    r"(CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-(\d{3})\s*[~～]\s*(?:(?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-)?(\d{3})"
)
TITLE_RE = re.compile(
    r"^\|\s*`?((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d{3})`?\s*\|\s*([^|]+)\|"
)
COVER_LINE_RE = re.compile(r"覆盖:\s*(.+)$")
TASK_PATH_RE = re.compile(r"`(src/[^`]+)`")
TASK_CHECKED_RE = re.compile(r"^\s*-\s*\[(x|X| )\]")
PROTO_FIELD_RE = re.compile(
    r"(?:^|\s)(?:repeated\s+)?[A-Za-z_][\w.]*\s+[A-Za-z_]\w*\s*=\s*\d+\s*;",
    re.M,
)
IDENT_RE = re.compile(
    r"\b(?:CommonGame\w+|IsFanType\w+|Get\w+FanId|Calc\w+|kFT\w+|kLT\w+|"
    r"Load\w+JsonConfig|InitSuits|InitStep|InitAlgorithm|AddFanType|"
    r"CheckIsEndGame|Recommend\w+|Msg\w+|Set[A-Z]\w+|Get[A-Z]\w+|"
    r"[A-Z][A-Za-z0-9]*Step|k[A-Z][A-Za-z0-9]+|Send[A-Z]\w+)\b"
)
QUALIFIED_RE = re.compile(r"(?:CommonGame|[A-Z][A-Za-z0-9]*)::\w+")
CODE_EXTS = {".cpp", ".h", ".hpp", ".proto", ".cc"}
PB_SUFFIXES = (".pb.cc", ".pb.h")

# Only tokens that exist on almost every mahjong class; business landings stay countable.
GENERIC_SKIP = {
    "SetXxx",
    "GetXxx",
    "GetSvrCfg",
    "GetSvrData",
    "GetContext",
    "GetAlgorithm",
    "CommonGameContext",
    "CommonGameLogic",
    "CommonGameInit",
    "CommonGameFanType",
    "Execute",
    "HandleMessage",
}

PREFIX_ORDER = ["CFG", "BASE", "FLOW", "OP", "FAN", "HU", "SETTLE"]
PREFIX_LABEL = {
    "CFG": "配置",
    "BASE": "基础规则",
    "FLOW": "游戏流程",
    "OP": "打牌操作",
    "FAN": "番型",
    "HU": "胡牌类型",
    "SETTLE": "结算",
}

WEAK_SPEC_LIMIT = 10
ALIAS_FACTOR = 0.7
WEAK_FACTOR = 0.5
TIER_DECLARE = 0.40
TIER_DEFINE = 0.70
TIER_WIRE = 0.85
TIER_VERIFY = 1.00

FUNC_QUAL_RE = re.compile(
    r"(?:(?P<cls>[A-Z]\w*)::)?(?P<name>[A-Za-z_]\w*)\s*\((?P<args>[^;{}]*)\)"
    r"(?:\s*const)?(?:\s*override)?(?:\s*final)?\s*\{"
)
FUNC_SKIP = {
    "if",
    "for",
    "while",
    "switch",
    "catch",
    "else",
    "do",
    "try",
    "return",
    "sizeof",
}
STUB_RETURN_RE = re.compile(
    r"^\s*return\s*(false|true|0|nullptr|NULL|-1)?\s*;?\s*$",
    re.I,
)


@dataclass
class SpecItem:
    spec_id: str
    title: str
    prefix: str
    evidence: List[str] = field(default_factory=list)
    found: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    pct: float = 0.0
    depth_pct: float = 0.0
    exempt: bool = False
    exempt_reason: str = ""
    source: str = ""
    weak: bool = False


def parse_spec_index(path: Path) -> Dict[str, str]:
    items: Dict[str, str] = {}
    if not path.is_file():
        return items
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = TITLE_RE.match(line)
        if not m:
            continue
        items[m.group(1)] = m.group(2).strip()
    return items


def expand_spec_expr(expr: str, known: Set[str]) -> List[str]:
    found: List[str] = []
    for m in SPEC_RANGE_RE.finditer(expr):
        prefix, a, b = m.group(1), int(m.group(2)), int(m.group(3))
        if b < a:
            a, b = b, a
        for n in range(a, b + 1):
            sid = f"{prefix}-{n:03d}"
            if sid in known:
                found.append(sid)
    for m in re.finditer(
        r"(CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-(\d{3})((?:\s*/\s*\d{3})+)", expr
    ):
        prefix = m.group(1)
        nums = [int(m.group(2))] + [int(x) for x in re.findall(r"\d{3}", m.group(3))]
        for n in nums:
            sid = f"{prefix}-{n:03d}"
            if sid in known:
                found.append(sid)
    for m in SPEC_ID_RE.finditer(expr):
        sid = f"{m.group(1)}-{m.group(2)}"
        if sid in known:
            found.append(sid)
    out, seen = [], set()
    for s in found:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def infer_series_game(module_dir: Path) -> Tuple[Optional[str], Optional[str]]:
    proto_dir = module_dir / "protocol"
    if not proto_dir.is_dir():
        return None, None
    payload_stems: List[str] = []
    stub_stems: List[str] = []
    all_stems: List[str] = []
    for path in sorted(proto_dir.glob("*_protocol.proto")):
        stem = path.name[: -len("_protocol.proto")]
        all_stems.append(stem)
        text = path.read_text(encoding="utf-8", errors="replace")
        has_payload = bool(PROTO_FIELD_RE.search(text))
        (payload_stems if has_payload else stub_stems).append(stem)
    if len(all_stems) == 2:
        a, b = all_stems[0], all_stems[1]
        if len(a) != len(b):
            series = a if len(a) < len(b) else b
            game = b if series == a else a
            return series, game
    series = payload_stems[0] if payload_stems else (all_stems[0] if all_stems else None)
    game = stub_stems[0] if stub_stems else None
    if game == series:
        game = None
    return series, game


def infer_series_game_from_hld(hld_path: Path) -> Tuple[Optional[str], Optional[str]]:
    if not hld_path.is_file():
        return None, None
    text = hld_path.read_text(encoding="utf-8", errors="replace")
    sm = re.search(r"series\s*=\s*`([a-z][a-z0-9]+)`", text, re.I)
    gm = re.search(r"game\s*=\s*`([a-z][a-z0-9]+)`", text, re.I)
    return (sm.group(1) if sm else None, gm.group(1) if gm else None)


def resolve_scan_roots(
    code_root: Path,
    series: Optional[str],
    game: Optional[str],
    extra_roots: Optional[Iterable[str]] = None,
    exclude_subdirs: Optional[Iterable[str]] = None,
) -> List[Path]:
    extra_roots = list(extra_roots or [])
    exclude = set(exclude_subdirs or [])
    roots: List[Path] = []

    def _ok(path: Path) -> bool:
        parts = {p.lower() for p in path.parts}
        return not any(ex.lower() in parts for ex in exclude)

    if series:
        series_dir = code_root / "src" / ("game_%s" % series)
        common = series_dir / "common_game"
        if common.is_dir() and _ok(common):
            roots.append(common)
        if game:
            play = series_dir / ("%s_server" % game)
            if play.is_dir() and _ok(play):
                roots.append(play)
        elif series_dir.is_dir():
            for child in sorted(series_dir.iterdir()):
                if child.is_dir() and child.name.endswith("_server") and _ok(child):
                    roots.append(child)
    for extra in extra_roots:
        p = Path(extra)
        if not p.is_absolute():
            p = code_root / extra
        if p.is_dir() and _ok(p):
            roots.append(p)
    return roots


def parse_md_tables(text: str) -> List[Tuple[List[str], List[List[str]]]]:
    tables: List[Tuple[List[str], List[List[str]]]] = []
    header: Optional[List[str]] = None
    rows: List[List[str]] = []
    for line in text.splitlines():
        raw = line.strip()
        if not raw.startswith("|"):
            if header and rows:
                tables.append((header, rows))
            header, rows = None, []
            continue
        cells = [c.strip() for c in raw.strip("|").split("|")]
        if cells and all(re.match(r"^:?-+:?$", c or "") for c in cells):
            continue
        if header is None:
            header = cells
        else:
            rows.append(cells)
    if header and rows:
        tables.append((header, rows))
    return tables


def _header_idx(header: List[str], *needles: str) -> Optional[int]:
    for i, h in enumerate(header):
        hl = h.lower()
        if any(n.lower() in hl for n in needles):
            return i
    return None


def _clean_symbol(tok: str) -> str:
    tok = tok.strip().strip("`")
    tok = tok.split("=")[0].strip()
    if "::" in tok:
        tok = tok.split("::")[-1]
    tok = re.sub(r"\(.*$", "", tok)
    return tok


def _drop_contained_tokens(tokens: List[str]) -> List[str]:
    out: List[str] = []
    for t in tokens:
        if any(o != t and t in o and len(t) < len(o) for o in tokens):
            continue
        out.append(t)
    return out


def extract_design_evidence_split(
    design_dir: Path, known: Set[str]
) -> Tuple[Dict[str, List[str]], Dict[str, List[str]]]:
    ev: Dict[str, List[str]] = {sid: [] for sid in known}
    weak: Dict[str, List[str]] = {sid: [] for sid in known}
    if not design_dir.is_dir():
        return ev, weak

    def add(bucket: Dict[str, List[str]], spec: str, *symbols: str) -> None:
        if spec not in bucket:
            return
        for raw in symbols:
            s = _clean_symbol(raw)
            if not s or s in GENERIC_SKIP or s == spec or len(s) < 3:
                continue
            if s not in bucket[spec]:
                bucket[spec].append(s)

    for md in sorted(design_dir.glob("M-*.md")):
        text = md.read_text(encoding="utf-8", errors="replace")
        for header, rows in parse_md_tables(text):
            spec_i = _header_idx(header, "SPEC")
            if spec_i is None:
                continue
            sym_i = _header_idx(header, "符号", "枚举")
            usage_i = _header_idx(header, "声明", "用法")
            strat_i = _header_idx(header, "策略")
            class_i = _header_idx(header, "类名")
            key_i = (
                0
                if header and ("key" in header[0].lower() or "hld" in header[0].lower())
                else None
            )
            for row in rows:
                if spec_i >= len(row):
                    continue
                specs = expand_spec_expr(row[spec_i], known)
                if not specs:
                    continue
                bucket = weak if len(specs) > WEAK_SPEC_LIMIT else ev
                symbols: List[str] = []
                cells_for_sym = []
                if sym_i is not None and sym_i < len(row):
                    cells_for_sym.append(row[sym_i])
                if class_i is not None and class_i < len(row):
                    cells_for_sym.append(row[class_i])
                    symbols.extend(re.findall(r"[A-Z][A-Za-z0-9]*Step", row[class_i]))
                if usage_i is not None and usage_i < len(row):
                    cells_for_sym.append(row[usage_i])
                for cell in cells_for_sym:
                    symbols.extend(QUALIFIED_RE.findall(cell))
                    symbols.extend(IDENT_RE.findall(cell))
                    symbols.extend(
                        re.findall(r"\bkFT\w+|\bkLT\w+|\bIsFanType\w+|\bGet\w+FanId|\bCalc\w+", cell)
                    )
                if key_i is not None and key_i < len(row):
                    key = row[key_i].strip().strip("`")
                    if re.fullmatch(r"[a-z][a-z0-9_]{2,}", key):
                        usage = row[usage_i] if usage_i is not None and usage_i < len(row) else ""
                        strat = row[strat_i] if strat_i is not None and strat_i < len(row) else ""
                        if "不入" in usage or "无 proto" in usage or "平台" in strat:
                            continue
                        if "常量" in usage or re.search(r"\bk[A-Z]", usage):
                            symbols.extend(re.findall(r"\bk[A-Z][A-Za-z0-9]+", usage))
                        else:
                            symbols.append(key)
                            if "AutoProperty" in usage or "③" in strat:
                                camel = "".join(p.title() for p in key.split("_"))
                                symbols.append("Set" + camel)
                                symbols.append("Get" + camel)
                            if "GetBaseScore" in usage:
                                symbols.append("GetBaseScore")
                            if "GetMaxMult" in usage:
                                symbols.append("GetMaxMult")
                for spec in specs:
                    add(bucket, spec, *symbols)
    for sid in known:
        ev[sid] = _drop_contained_tokens(ev[sid])
        weak[sid] = _drop_contained_tokens(weak[sid])
    return ev, weak


def extract_design_evidence(design_dir: Path, known: Set[str]) -> Dict[str, List[str]]:
    ev, _weak = extract_design_evidence_split(design_dir, known)
    return ev


def parse_task_coverage(
    task_path: Path, known: Set[str]
) -> Tuple[Dict[str, List[str]], Dict[str, bool]]:
    cov: Dict[str, List[str]] = {sid: [] for sid in known}
    checked: Dict[str, bool] = {sid: False for sid in known}
    if not task_path.is_file():
        return cov, checked
    lines = task_path.read_text(encoding="utf-8", errors="replace").splitlines()
    pending_path: Optional[str] = None
    pending_checked = False
    for line in lines:
        cm_box = TASK_CHECKED_RE.match(line)
        pm = TASK_PATH_RE.search(line)
        if cm_box and pm:
            pending_path = pm.group(1)
            pending_checked = cm_box.group(1).lower() == "x"
        cov_m = COVER_LINE_RE.search(line.strip())
        if cov_m and pending_path:
            for sid in expand_spec_expr(cov_m.group(1), known):
                if pending_path not in cov[sid]:
                    cov[sid].append(pending_path)
                if pending_checked:
                    checked[sid] = True
    return cov, checked


def _skip_code_file(path: Path, exclude_subdirs: Iterable[str], exclude_suffixes: Iterable[str]) -> bool:
    name = path.name.lower()
    if any(name.endswith(suf.lower()) for suf in exclude_suffixes):
        return True
    if name.endswith(PB_SUFFIXES):
        return True
    parts = {p.lower() for p in path.parts}
    return any(ex.lower() in parts for ex in exclude_subdirs)


_STRIP_COMMENT_RE = re.compile(
    r"//[^\n]*|/\*.*?\*/|(\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')",
    re.S,
)


def strip_comments(text: str) -> str:
    def repl(m: re.Match) -> str:
        kept = m.group(1)
        if kept:
            return kept
        return "\n" * m.group(0).count("\n")

    return _STRIP_COMMENT_RE.sub(repl, text)


def load_haystack(
    roots: Iterable[Path],
    exclude_subdirs: Optional[Iterable[str]] = None,
    exclude_suffixes: Optional[Iterable[str]] = None,
) -> str:
    exclude_subdirs = list(exclude_subdirs or [])
    exclude_suffixes = list(exclude_suffixes or list(PB_SUFFIXES))
    chunks: List[str] = []
    seen: Set[Path] = set()
    for root in roots:
        if not root.is_dir():
            continue
        for p in root.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in CODE_EXTS:
                continue
            key = p.resolve()
            if key in seen:
                continue
            if _skip_code_file(p, exclude_subdirs, exclude_suffixes):
                continue
            seen.add(key)
            try:
                chunks.append(p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
    return "\n".join(chunks)


def find_matching_brace(text: str, open_pos: int) -> int:
    depth = 0
    n = len(text)
    i = open_pos
    while i < n:
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _alias_names(symbol: str) -> List[str]:
    names = [symbol]
    if symbol.startswith("FillMsg") and len(symbol) > 7:
        names.append("Fill" + symbol[7:])
        names.append("Send" + symbol[7:])
    if symbol.startswith("Msg") and len(symbol) > 3 and symbol[3:4].isupper():
        names.append(symbol[3:])
    if symbol.startswith("Box") and len(symbol) > 3 and symbol[3:4].isupper():
        names.append("CommonGame" + symbol[3:])
    return names


def extract_func_bodies(
    stripped: str, names: Optional[Iterable[str]] = None
) -> Dict[str, List[str]]:
    if names is not None:
        want: Set[str] = set()
        for n in names:
            if n:
                want.update(_alias_names(n))
        return _extract_bodies_named(stripped, want)
    bodies: Dict[str, List[str]] = {}
    pos = 0
    n = len(stripped)
    while pos < n:
        m = FUNC_QUAL_RE.search(stripped, pos)
        if not m:
            break
        name = m.group("name")
        if name in FUNC_SKIP:
            pos = m.end()
            continue
        brace = m.end() - 1
        if stripped[brace] != "{":
            pos = m.end()
            continue
        end = find_matching_brace(stripped, brace)
        if end < 0:
            pos = m.end()
            continue
        body = stripped[brace + 1 : end]
        bodies.setdefault(name, []).append(body)
        pos = end + 1
    return bodies


def find_matching_paren(text: str, open_pos: int) -> int:
    depth = 0
    n = len(text)
    i = open_pos
    while i < n:
        c = text[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _skip_trailing_qualifiers(text: str, pos: int) -> int:
    n = len(text)
    while pos < n and text[pos] in " \t\n\r":
        pos += 1
    for kw in ("const", "override", "final"):
        nxt = pos + len(kw)
        if text.startswith(kw, pos) and (nxt >= n or not (text[nxt].isalnum() or text[nxt] == "_")):
            pos = nxt
            while pos < n and text[pos] in " \t\n\r":
                pos += 1
    return pos


def _ident_boundary_ok(text: str, start: int) -> bool:
    if start <= 0:
        return True
    prev = text[start - 1]
    if prev.isalnum() or prev == "_":
        return False
    return True


def _extract_bodies_named(stripped: str, want: Set[str]) -> Dict[str, List[str]]:
    """str.find per name — avoid regex backtracking on concatenated sources."""
    bodies: Dict[str, List[str]] = {}
    n = len(stripped)
    for name in want:
        if not name or name in FUNC_SKIP or not re.fullmatch(r"[A-Za-z_]\w*", name):
            continue
        start = 0
        while True:
            i = stripped.find(name, start)
            if i < 0:
                break
            start = i + 1
            if not _ident_boundary_ok(stripped, i):
                continue
            after = i + len(name)
            if after < n and (stripped[after].isalnum() or stripped[after] == "_"):
                continue
            j = after
            while j < n and stripped[j] in " \t\n\r":
                j += 1
            if j >= n or stripped[j] != "(":
                continue
            close = find_matching_paren(stripped, j)
            if close < 0:
                continue
            k = _skip_trailing_qualifiers(stripped, close + 1)
            if k >= n or stripped[k] != "{":
                continue
            end = find_matching_brace(stripped, k)
            if end < 0:
                continue
            bodies.setdefault(name, []).append(stripped[k + 1 : end])
            start = end + 1
    return bodies


def is_stub(body: str) -> bool:
    t = body.strip()
    if not t:
        return True
    if re.search(r"TODO|FIXME|未实现", t, re.I):
        return True
    compact = re.sub(r"\s+", " ", t).strip()
    if STUB_RETURN_RE.match(compact):
        return True
    return False


def _is_ident_char(c: str) -> bool:
    return c.isalnum() or c == "_"


def _word_hit(text: str, tok: str) -> bool:
    if not tok:
        return False
    n = len(tok)
    start = 0
    while True:
        i = text.find(tok, start)
        if i < 0:
            return False
        left_ok = i == 0 or not _is_ident_char(text[i - 1])
        right = i + n
        right_ok = right >= len(text) or not _is_ident_char(text[right])
        if left_ok and right_ok:
            return True
        start = i + 1


def _exact_hit(tok: str, stripped: str) -> bool:
    if not tok:
        return False
    if re.fullmatch(r"[a-z][a-z0-9_]+", tok):
        if f'"{tok}"' in stripped or f"'{tok}'" in stripped:
            return True
    return _word_hit(stripped, tok)


def _looks_like_declaration(text: str, name_start: int) -> bool:
    j = name_start
    if j >= 2 and text[j - 2 : j] == "::":
        j -= 2
        while j > 0 and _is_ident_char(text[j - 1]):
            j -= 1
    k = j
    while k > 0 and text[k - 1] in " \t\n\r":
        k -= 1
    if k == 0:
        return False
    prev = text[k - 1]
    if prev in "{};=!.,?:":
        return False
    if prev in ">*&)]":
        return True
    t_end = k
    t_start = t_end
    while t_start > 0 and _is_ident_char(text[t_start - 1]):
        t_start -= 1
    prev_tok = text[t_start:t_end]
    if not prev_tok or prev_tok in FUNC_SKIP:
        return False
    if prev_tok in {"return", "case", "new", "delete", "co_return", "co_yield", "co_await"}:
        return False
    return True


def _count_calls(text: str, name: str) -> int:
    n = 0
    start = 0
    ln = len(name)
    tlen = len(text)
    while True:
        i = text.find(name, start)
        if i < 0:
            return n
        start = i + 1
        if not _ident_boundary_ok(text, i):
            continue
        j = i + ln
        if j < tlen and _is_ident_char(text[j]):
            continue
        while j < tlen and text[j] in " \t\n\r":
            j += 1
        if j >= tlen or text[j] != "(":
            continue
        close = find_matching_paren(text, j)
        if close < 0:
            continue
        k = _skip_trailing_qualifiers(text, close + 1)
        if k < tlen and text[k] == "{":
            start = k + 1
            continue
        if k < tlen and text[k] == ";" and _looks_like_declaration(text, i):
            start = k + 1
            continue
        n += 1
        start = close + 1
    return n


def match_symbol(symbol: str, stripped: str) -> Optional[str]:
    """Return 'exact' or 'alias' if present in comment-stripped code."""
    if _exact_hit(symbol, stripped):
        return "exact"
    if symbol.startswith("FillMsg") and len(symbol) > 7:
        rest = symbol[7:]
        if _exact_hit("Fill" + rest, stripped) or _exact_hit("Send" + rest, stripped):
            return "alias"
    if symbol.startswith("Msg") and len(symbol) > 3 and symbol[3:4].isupper():
        if _exact_hit(symbol[3:], stripped):
            return "alias"
    if symbol.startswith("Box") and len(symbol) > 3 and symbol[3:4].isupper():
        if _exact_hit("CommonGame" + symbol[3:], stripped):
            return "alias"
    # 评分别名（非一类）：局终出口 SendFooEx ↔ SendRoundFoo
    if symbol.startswith("Send") and symbol.endswith("Ex") and len(symbol) > 7:
        core = symbol[4:-2]
        if core and _exact_hit("SendRound" + core, stripped):
            return "alias"
    if symbol.startswith("FillMsg") and symbol.endswith("Ex") and len(symbol) > 9:
        core = symbol[7:-2]
        if core and (
            _exact_hit("FillRound" + core, stripped)
            or _exact_hit("FillMsgRound" + core, stripped)
        ):
            return "alias"
    return None


def symbol_in_haystack(symbol: str, haystack: str) -> bool:
    return match_symbol(symbol, strip_comments(haystack)) is not None


def _resolved_name(symbol: str, kind: Optional[str], stripped: str) -> str:
    if kind == "alias":
        if symbol.startswith("FillMsg") and len(symbol) > 7:
            rest = symbol[7:]
            if _exact_hit("Fill" + rest, stripped):
                return "Fill" + rest
            if _exact_hit("Send" + rest, stripped):
                return "Send" + rest
        if symbol.startswith("Msg") and len(symbol) > 3 and symbol[3:4].isupper():
            return symbol[3:]
        if symbol.startswith("Box") and len(symbol) > 3:
            return "CommonGame" + symbol[3:]
        if symbol.startswith("Send") and symbol.endswith("Ex") and len(symbol) > 7:
            core = symbol[4:-2]
            if core and _exact_hit("SendRound" + core, stripped):
                return "SendRound" + core
        if symbol.startswith("FillMsg") and symbol.endswith("Ex") and len(symbol) > 9:
            core = symbol[7:-2]
            if core and _exact_hit("FillRound" + core, stripped):
                return "FillRound" + core
            if core and _exact_hit("FillMsgRound" + core, stripped):
                return "FillMsgRound" + core
    return symbol


def token_depth(
    symbol: str,
    kind: Optional[str],
    stripped: str,
    bodies: Dict[str, List[str]],
    verified: bool,
    weak: bool,
) -> float:
    if kind is None:
        return 0.0
    name = _resolved_name(symbol, kind, stripped)
    alias_f = ALIAS_FACTOR if kind == "alias" else 1.0
    weak_f = WEAK_FACTOR if weak else 1.0
    defs = bodies.get(name) or bodies.get(symbol) or []
    non_stub = [b for b in defs if not is_stub(b)]
    call_n = _count_calls(stripped, name)
    if non_stub:
        defined = True
        wired = call_n > 0
    elif defs:
        defined = False
        wired = False
    else:
        defined = False
        wired = call_n > 0 and not re.fullmatch(r"[a-z][a-z0-9_]+", name)
    if defined and wired and verified:
        tier = TIER_VERIFY
    elif defined and wired:
        tier = TIER_WIRE
    elif defined:
        tier = TIER_DEFINE
    else:
        tier = TIER_DECLARE
    return tier * alias_f * weak_f


def score_specs(
    titles: Dict[str, str],
    design_ev: Dict[str, List[str]],
    task_cov: Dict[str, List[str]],
    haystack: str,
    exempt: Dict[str, str],
    gen_root: Path,
    task_checked: Optional[Dict[str, bool]] = None,
    design_ev_weak: Optional[Dict[str, List[str]]] = None,
) -> Tuple[List[SpecItem], Dict[str, Optional[float]]]:
    del gen_root, task_cov  # no file-existence fallback
    stripped = strip_comments(haystack)
    token_names: List[str] = []
    for sid in titles:
        token_names.extend(design_ev.get(sid, []))
        token_names.extend((design_ev_weak or {}).get(sid, []))
    bodies = extract_func_bodies(haystack, names=token_names)
    checked = task_checked or {}
    weak_ev = design_ev_weak or {}
    items: List[SpecItem] = []
    for sid, title in titles.items():
        item = SpecItem(spec_id=sid, title=title, prefix=sid.split("-")[0])
        if sid in exempt:
            item.exempt = True
            item.exempt_reason = exempt[sid]
            item.pct = 100.0
            item.depth_pct = 100.0
            item.source = "exempt"
            items.append(item)
            continue
        tokens = [t for t in design_ev.get(sid, []) if t and t not in {sid, item.prefix, *GENERIC_SKIP}]
        weak = False
        if not tokens:
            tokens = [t for t in weak_ev.get(sid, []) if t and t not in {sid, item.prefix, *GENERIC_SKIP}]
            weak = bool(tokens)
        if not tokens:
            item.source = "gap"
            item.pct = 0.0
            item.depth_pct = 0.0
            items.append(item)
            continue
        item.source = "design-weak" if weak else "design"
        item.weak = weak
        item.evidence = tokens
        land: List[float] = []
        depths: List[float] = []
        for t in tokens:
            kind = match_symbol(t, stripped)
            if kind is None:
                item.missing.append(t)
                land.append(0.0)
                depths.append(0.0)
                continue
            item.found.append(t)
            land.append(ALIAS_FACTOR if kind == "alias" else 1.0)
            depths.append(
                token_depth(t, kind, stripped, bodies, bool(checked.get(sid)), weak)
            )
        item.pct = 100.0 * (sum(land) / len(land))
        item.depth_pct = 100.0 * (sum(depths) / len(depths))
        items.append(item)

    counted = [i for i in items if not i.exempt and i.source != "gap"]
    by_prefix: Dict[str, Optional[float]] = {}
    by_prefix["ALL"] = (sum(i.pct for i in counted) / len(counted)) if counted else None
    for pre in PREFIX_ORDER:
        group = [i for i in counted if i.prefix == pre]
        by_prefix[pre] = (sum(i.pct for i in group) / len(group)) if group else None
    return items, by_prefix


def depth_by_prefix(items: List[SpecItem]) -> Dict[str, Optional[float]]:
    counted = [i for i in items if not i.exempt and i.source != "gap"]
    out: Dict[str, Optional[float]] = {}
    out["ALL"] = (sum(i.depth_pct for i in counted) / len(counted)) if counted else None
    for pre in PREFIX_ORDER:
        group = [i for i in counted if i.prefix == pre]
        out[pre] = (sum(i.depth_pct for i in group) / len(group)) if group else None
    return out


def _short_title(item: SpecItem, limit: int) -> str:
    title = item.title.replace("|", "/")
    if len(title) > limit:
        return title[: limit - 1] + "…"
    return title


def _fmt_pct(val: Optional[float]) -> str:
    if val is None:
        return "—"
    return "%.1f%%" % val


def _prefix_table(
    items: List[SpecItem],
    by_prefix: Dict[str, Optional[float]],
    attr: str,
) -> List[str]:
    counted = [i for i in items if not i.exempt and i.source != "gap"]
    lines = [
        "| 类别 | 条目 | 完成度 | 齐套 | 部分 | 缺失 |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    def row(label: str, group: List[SpecItem], val: Optional[float]) -> str:
        full = sum(1 for i in group if getattr(i, attr) >= 99.9)
        part = sum(1 for i in group if 0 < getattr(i, attr) < 99.9)
        miss = sum(1 for i in group if getattr(i, attr) <= 0)
        return f"| {label} | {len(group)} | **{_fmt_pct(val)}** | {full} | {part} | {miss} |" if label.startswith("全部") else (
            f"| {label} | {len(group)} | {_fmt_pct(val)} | {full} | {part} | {miss} |"
        )

    lines.append(row("全部有锚点", counted, by_prefix.get("ALL")))
    for pre in PREFIX_ORDER:
        group = [i for i in counted if i.prefix == pre]
        if not group:
            continue
        lines.append(row(f"{PREFIX_LABEL.get(pre, pre)}（{pre}）", group, by_prefix.get(pre)))
    return lines


def render_completeness(
    items: List[SpecItem],
    by_prefix: Dict[str, Optional[float]],
    meta: Optional[Dict[str, str]] = None,
    depth_map: Optional[Dict[str, Optional[float]]] = None,
) -> List[str]:
    meta = meta or {}
    dby = depth_map if depth_map is not None else depth_by_prefix(items)
    gaps = [i for i in items if i.source == "gap"]
    counted = [i for i in items if not i.exempt and i.source != "gap"]
    weak_items = [i for i in counted if i.source == "design-weak"]
    exempt_n = sum(1 for i in items if i.exempt)
    lines: List[str] = []
    lines.append("## 1. 落点覆盖")
    lines.append("")
    lines.append(
        f"**落点覆盖 {_fmt_pct(by_prefix.get('ALL'))}**"
        f"（{len(counted)} 条有设计锚点，其中 {len(weak_items)} 条弱锚点；"
        f"{len(gaps)} 条设计缺口，{exempt_n} 条豁免）"
    )
    lines.append("")
    lines.append(
        "> 口径：只计 `design/server` 抽出的落地符号是否出现在**去注释**代码里。"
        "精确命中 100%，FillMsg/Msg/Box 别名 70%。"
        "**设计缺口不进平均、不给 100%。** 不按「覆盖:」文件是否存在计分。"
    )
    lines.append("")
    if meta:
        lines.append("| 项 | 值 |")
        lines.append("| --- | --- |")
        for key in ("module", "series", "game", "code_root"):
            if meta.get(key):
                lines.append("| %s | `%s` |" % (key, meta[key]))
        lines.append("")
    lines.extend(_prefix_table(items, by_prefix, "pct"))
    lines.append("")
    incomplete = [i for i in counted if i.pct < 99.9]
    if incomplete:
        lines.append("### 落点未齐套")
        lines.append("")
        lines.append("| 编号 | 落点 | 深度 | 还缺 | 实现功能 |")
        lines.append("| --- | ---: | ---: | --- | --- |")
        for i in incomplete:
            miss_s = "、".join(f"`{x}`" for x in i.missing[:6]) or "—"
            lines.append(
                f"| `{i.spec_id}` | {i.pct:.0f}% | {i.depth_pct:.0f}% | {miss_s} | {_short_title(i, 36)} |"
            )
        lines.append("")
    if gaps:
        lines.append("### 设计缺口（无锚点，不进平均）")
        lines.append("")
        lines.append("| 编号 | 实现功能 |")
        lines.append("| --- | --- |")
        for i in gaps:
            lines.append(f"| `{i.spec_id}` | {_short_title(i, 48)} |")
        lines.append("")
    if weak_items:
        lines.append("### 弱锚点（范围行兜底，深度已 ×0.5）")
        lines.append("")
        lines.append("| 编号 | 落点 | 深度 | 共用符号 | 实现功能 |")
        lines.append("| --- | ---: | ---: | --- | --- |")
        for i in weak_items:
            ev = "、".join(f"`{x}`" for x in i.evidence[:4]) or "—"
            lines.append(
                f"| `{i.spec_id}` | {i.pct:.0f}% | {i.depth_pct:.0f}% | {ev} | {_short_title(i, 36)} |"
            )
        lines.append("")
    if counted and not incomplete and not gaps and not weak_items:
        lines.append("> 有锚点的功能点均已在去注释代码中命中。")
        lines.append("")

    lines.append("## 2. 实现深度")
    lines.append("")
    lines.append(f"**实现深度 {_fmt_pct(dby.get('ALL'))}**")
    lines.append("")
    lines.append(
        "> 声明 40% / 非空非 stub 定义 70% / 被调用接线 85% / 接线且任务卡 `[x]` 100%。"
        "别名 ×0.7；仅来自 >10 编号范围行的弱锚点 ×0.5。"
        "stub：空体、`return false/true/0`、原始函数体含 TODO/FIXME/未实现。"
    )
    lines.append("")
    lines.extend(_prefix_table(items, dby, "depth_pct"))
    lines.append("")
    shallow = [i for i in counted if i.depth_pct < 70.0]
    if shallow:
        lines.append("### 仅声明或空实现")
        lines.append("")
        lines.append("| 编号 | 深度 | 落点 | 实现功能 |")
        lines.append("| --- | ---: | ---: | --- |")
        for i in shallow:
            lines.append(
                f"| `{i.spec_id}` | {i.depth_pct:.0f}% | {i.pct:.0f}% | {_short_title(i, 40)} |"
            )
        lines.append("")

    lines.append("## 3. 逻辑对齐")
    lines.append("")
    lines.append("本能力不做实现对照；无对照仓库时为 —。")
    lines.append("")

    lines.append("<details><summary>全部功能点清单</summary>")
    lines.append("")
    lines.append("| 编号 | 落点 | 深度 | 来源 | 命中 | 缺失 | 实现功能 |")
    lines.append("| --- | ---: | ---: | --- | --- | --- | --- |")
    for i in items:
        if i.exempt:
            landing, depth, src = "豁免", "豁免", "exempt"
        elif i.source == "gap":
            landing, depth, src = "缺口", "缺口", "gap"
        else:
            landing, depth, src = f"{i.pct:.0f}%", f"{i.depth_pct:.0f}%", i.source
        hit = "、".join(f"`{x}`" for x in i.found[:4]) or "—"
        miss_s = "、".join(f"`{x}`" for x in i.missing[:4]) or "—"
        lines.append(
            f"| `{i.spec_id}` | {landing} | {depth} | {src} | {hit} | {miss_s} | {_short_title(i, 36)} |"
        )
    lines.append("")
    lines.append("</details>")
    lines.append("")
    return lines


def render_completeness_ai(
    items: List[SpecItem],
    by_prefix: Dict[str, Optional[float]],
    meta: Optional[Dict[str, str]] = None,
    depth_map: Optional[Dict[str, Optional[float]]] = None,
) -> List[str]:
    meta = meta or {}
    dby = depth_map if depth_map is not None else depth_by_prefix(items)
    counted = [i for i in items if not i.exempt and i.source != "gap"]
    gaps = [i for i in items if i.source == "gap"]
    weak_items = [i for i in counted if i.source == "design-weak"]
    incomplete = [i for i in counted if i.pct < 99.9]
    lines: List[str] = []
    lines.append("## 完整度（AI 精简）")
    lines.append("")
    lines.append(
        f"落点 **{_fmt_pct(by_prefix.get('ALL'))}**，深度 **{_fmt_pct(dby.get('ALL'))}**；"
        f"有锚点 {len(counted)}（弱锚点 {len(weak_items)}），设计缺口 {len(gaps)}，落点未齐套 {len(incomplete)}。"
        "缺口不进平均。本能力不做实现对照。"
    )
    lines.append("")
    if meta:
        bits = []
        for key in ("module", "series", "game"):
            if meta.get(key):
                bits.append("%s=`%s`" % (key, meta[key]))
        if bits:
            lines.append(" ".join(bits))
            lines.append("")
    if gaps:
        lines.append("### 设计缺口")
        lines.append("")
        for i in gaps:
            lines.append(f"- `{i.spec_id}` {_short_title(i, 40)}")
        lines.append("")
    if weak_items:
        lines.append("### 弱锚点")
        lines.append("")
        for i in weak_items:
            ev = "、".join(f"`{x}`" for x in i.evidence[:4]) or "—"
            lines.append(f"- `{i.spec_id}` 落点 {i.pct:.0f}% 深度 {i.depth_pct:.0f}% {ev}")
        lines.append("")
    if incomplete:
        lines.append("### 落点未齐套")
        lines.append("")
        lines.append("| 编号 | 落点 | 深度 | 还缺 | 实现功能 |")
        lines.append("| --- | ---: | ---: | --- | --- |")
        for i in incomplete:
            miss_s = "、".join(f"`{x}`" for x in i.missing[:8]) or "—"
            lines.append(
                f"| `{i.spec_id}` | {i.pct:.0f}% | {i.depth_pct:.0f}% | {miss_s} | {_short_title(i, 32)} |"
            )
        lines.append("")
    if not gaps and not incomplete:
        lines.append("有锚点的功能点落点均已命中。深度见人读报告。")
        lines.append("")
    return lines

# -*- coding: utf-8 -*-

# @xc.asset id: tpl-da-script-validate-proto-artifacts
# @layer: tpl
# @stage: da
# @profile: game-mahjong
# @purpose: tpl-da-script-validate-proto-artifacts
# @owners: template/game-mahjong

"""Validate design-arch landed .proto under module protocol/ (+ optional code_root).

Aligned with frameworks base/mahs/proto-short (hard gates for design-arch Phase B):
  - proto3 + package
  - payload files must import+reference lml_protocol.*; empty FIRST/LAST shells must NOT import / Msg*Stub
  - empty-shell XYID comments follow simple_protocol (PLAY_SHELL_XYID_STYLE)
  - forbid Msg*Stub placeholder messages
  - no parallel 1001-1009
  - no parallel 财神揭晓包 (must use MsgJoker)
  - optional: --code-root also checks synced series/play protos
  - --code-root --game: drop version/10000.cpp after real game_id (not simple)

Usage:
  py -3 validate_proto_artifacts.py --module-dir .xflow/xc/xtemp/<module>
  py -3 validate_proto_artifacts.py --module-dir … --code-root … --series hzmj --game hangzhoumj
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

LML_IMPORT_RE = re.compile(
    r'import\s+"mah_frame/protocol/lml_protocol\.proto"\s*;', re.I
)
# 勿把 import 路径里的 lml_protocol.proto 当成「字段引用」
LML_USE_RE = re.compile(r"\blml_protocol\.(?!proto\b)\w+", re.I)
PARALLEL_ID_RE = re.compile(
    r"\b(?:ID|XYID|[A-Z_]+)\s*=\s*100[1-9]\b|"
    r"1001\s*[~\-–—]\s*1009",
    re.I,
)
# 平行财神揭晓（应走 lml MsgJoker）
PARALLEL_JOKER_RE = re.compile(
    r"\bmessage\s+Msg(?:Fan)?CaiShen\w*\b|"
    r"\bmessage\s+Msg(?:Joker)?Unveil\w*\b|"
    r"\b(?:FAN_)?CAI_SHEN_(?:RESULT|UNVEIL|NOTIFY)\b|"
    r"\bMsgFanCaiShenResult\b",
    re.I,
)
PACKAGE_RE = re.compile(r"^\s*package\s+(\w+)\s*;", re.M)
SYNTAX_RE = re.compile(r'^\s*syntax\s*=\s*"proto3"\s*;', re.M)
# payload field: "int32 foo = 1;" / "lml_protocol.WinLost wl = 2;"（不含 enum 项 ID=2561）
FIELD_RE = re.compile(
    r"^\s*(repeated\s+)?(?:[\w.]+\s+){1,2}\w+\s*=\s*\d+\s*;",
    re.M,
)
ENUM_BLOCK_RE = re.compile(r"enum\s+(\w+)\s*\{([^}]*)\}", re.S)
ENUM_ITEM_RE = re.compile(r"^\s*([A-Za-z_]\w*)\s*=\s*(\d+)\s*;", re.M)
MSGID_ID_RE = re.compile(
    r"message\s+(\w+)\s*\{.*?enum\s+MSGID\s*\{[^}]*\bID\s*=\s*(\d+)\s*;",
    re.S,
)
ALLOW_ALIAS_RE = re.compile(r"option\s+allow_alias\s*=\s*true\s*;", re.I)
# module 全小写连写当 game（应 abbreviate Mahjong→mj）
BAD_GAME_STEM_RE = re.compile(r"^[a-z]*mahjong$", re.I)


def _is_empty_stub(text: str) -> bool:
    """True if only FIRST/LAST shell: no typed payload fields."""
    # drop enum blocks so ID = 2561 does not look like a field
    stripped = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", text, flags=re.S)
    return FIELD_RE.search(stripped) is None


STUB_MSG_RE = re.compile(r"^\s*message\s+Msg\w*Stub\b", re.M)
_PLAY_SHELL_FIRST_RE = re.compile(
    r"\b[A-Z0-9]+_FIRST\s*=\s*\d+\s*;\s*//\s*起始标记[，, ]*不实际发送"
)
_PLAY_SHELL_LAST_RE = re.compile(
    r"\b[A-Z0-9]+_LAST\s*=\s*\d+\s*;\s*//\s*结束标记[，, ]*不实际发送"
)
_PLAY_SHELL_NONE_SERIES_STYLE_RE = re.compile(
    r"\b[A-Z0-9]+_NONE\s*=\s*0\s*;\s*//[^\n]*protobuf3",
    re.I,
)


def _check_play_shell_xyid(text: str, rel: str) -> list[str]:
    """Empty play proto: FIRST/LAST comments follow simple_protocol, not series style."""
    if not _is_empty_stub(text):
        return []
    errs: list[str] = []
    if _PLAY_SHELL_NONE_SERIES_STYLE_RE.search(text):
        errs.append(
            "PLAY_SHELL_XYID_STYLE: %s empty-shell *_NONE must not copy series "
            "'protobuf3' comment; leave NONE uncommented "
            "(proto-short §1.1 / simple_protocol)" % rel
        )
    if not _PLAY_SHELL_FIRST_RE.search(text):
        errs.append(
            "PLAY_SHELL_XYID_STYLE: %s empty-shell *_FIRST must comment "
            "'起始标记，不实际发送' (proto-short §1.1 / simple_protocol)" % rel
        )
    if not _PLAY_SHELL_LAST_RE.search(text):
        errs.append(
            "PLAY_SHELL_XYID_STYLE: %s empty-shell *_LAST must comment "
            "'结束标记，不实际发送' (proto-short §1.1 / simple_protocol)" % rel
        )
    return errs


def _check_placeholder_version(root: Path, series: str, game: str) -> list[str]:
    """After real game_id files exist, scaffold version/10000.cpp must go.

    simple_server's 10000 is its canonical id and is exempt.
    """
    game = game.strip().lower().removesuffix("_server")
    series = series.strip().lower().removeprefix("game_")
    if game == "simple":
        return []
    vdir = (
        root / "src" / ("game_%s" % series) / ("%s_server" % game) / "version"
    )
    if not vdir.is_dir():
        return []
    cpp = [p.name for p in vdir.glob("*.cpp")]
    others = sorted(n for n in cpp if n != "10000.cpp")
    if "10000.cpp" in cpp and others:
        return [
            "PLACEHOLDER_VERSION_10000: %s keeps version/10000.cpp after real "
            "game_id files %s — delete the scaffold placeholder "
            "(cmake-short; simple_server may keep 10000)"
            % (vdir.as_posix(), others)
        ]
    return []


def _check_enum_collisions(text: str, rel: str) -> list[str]:
    """FIRST/LAST must not share values with business items; no duplicate values."""
    errs: list[str] = []
    if ALLOW_ALIAS_RE.search(text):
        return errs
    for em in ENUM_BLOCK_RE.finditer(text):
        body = em.group(2)
        by_val: dict[int, list[str]] = {}
        first_vals: set[int] = set()
        last_vals: set[int] = set()
        for im in ENUM_ITEM_RE.finditer(body):
            name, val_s = im.group(1), im.group(2)
            val = int(val_s)
            by_val.setdefault(val, []).append(name)
            if name.endswith("_FIRST") or name == "FIRST":
                first_vals.add(val)
            if name.endswith("_LAST") or name == "LAST":
                last_vals.add(val)
        for val, names in by_val.items():
            if len(names) < 2:
                continue
            # ignore NONE=0 only singles; duplicates always bad without allow_alias
            errs.append(
                "ENUM_VALUE_COLLISION: %s enum %s value %s used by %s "
                "(FIRST/LAST are markers only; business IDs need unique values; "
                "proto-short §1)"
                % (rel, em.group(1), val, ", ".join(names))
            )
        # MSGID.ID must not equal FIRST/LAST of any top-level XYID enum in file
        boundary = first_vals | last_vals
        if not boundary:
            continue
        for mm in MSGID_ID_RE.finditer(text):
            mid = int(mm.group(2))
            if mid in boundary and mid != 0:
                errs.append(
                    "MSGID_ON_BOUNDARY: %s message %s MSGID.ID=%s equals "
                    "FIRST/LAST marker (use begin+1 for first business msg)"
                    % (rel, mm.group(1), mid)
                )
    return errs


def _check_file(path: Path) -> list[str]:
    errs: list[str] = []
    if not path.is_file():
        return ["MISSING: %s" % path.as_posix()]
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.strip():
        return ["EMPTY: %s" % path.as_posix()]
    rel = path.as_posix()
    stem = path.name
    if stem.endswith(".proto"):
        stem = stem[: -len(".proto")]

    if not SYNTAX_RE.search(text):
        errs.append("NO_PROTO3: %s" % rel)
    pkg_m = PACKAGE_RE.search(text)
    if not pkg_m:
        errs.append("NO_PACKAGE: %s" % rel)
    else:
        pkg = pkg_m.group(1)
        if pkg != stem:
            errs.append(
                "PACKAGE_FILENAME_MISMATCH: %s package %s != filename stem %s"
                % (rel, pkg, stem)
            )
        # hangzhoumahjong_protocol → bad; hangzhoumj_protocol ok
        base = pkg[: -len("_protocol")] if pkg.endswith("_protocol") else pkg
        if BAD_GAME_STEM_RE.match(base) and len(base) > 6:
            errs.append(
                "BAD_GAME_STEM: %s package stem %s too long / full mahjong name; "
                "series short-code → game default std (or ≤4-letter variant)"
                % (rel, base)
            )

    stub = _is_empty_stub(text)
    if STUB_MSG_RE.search(text):
        errs.append(
            "PROTO_STUB_MSG: %s defines Msg*Stub — forbid placeholder messages "
            "nesting parent-layer types; empty game proto = FIRST/LAST only "
            "(fw-mah-proto-short §0/§1.1; mah_frame<-common<-game)" % rel
        )
    if stub:
        # 纯 FIRST/LAST：禁止为凑数 import 父协议
        if LML_IMPORT_RE.search(text) or re.search(
            r'import\s+"game_\w+/common_game/protocol/\w+_protocol\.proto"\s*;',
            text,
            re.I,
        ):
            errs.append(
                "EMPTY_SHELL_IMPORT: %s is FIRST/LAST-only but still imports "
                "parent proto — remove imports (fw-mah-proto-short §0; "
                "mah_frame<-common<-game)" % rel
            )
    elif not LML_IMPORT_RE.search(text):
        errs.append(
            "NO_LML_IMPORT: %s has payload messages; need import "
            "mah_frame/protocol/lml_protocol.proto" % rel
        )
    elif not LML_USE_RE.search(text):
        errs.append(
            "EMPTY_LML_USE: %s imports lml but has 0 lml_protocol.* refs "
            "while defining payload messages (nest WinLost/MsgJoker/…); "
            "empty FIRST/LAST-only shell needs no import" % rel
        )

    if PARALLEL_ID_RE.search(text):
        for m in PARALLEL_ID_RE.finditer(text):
            line_start = text.rfind("\n", 0, m.start()) + 1
            line_end = text.find("\n", m.end())
            if line_end < 0:
                line_end = len(text)
            line = text[line_start:line_end]
            if re.search(r"禁止|勿|纠偏|不要|forbidden", line, re.I):
                continue
            if line.strip().startswith("//") or line.strip().startswith("*"):
                continue
            errs.append("PARALLEL_100x: %s has %s" % (rel, m.group(0)))
            break

    if PARALLEL_JOKER_RE.search(text):
        errs.append(
            "PARALLEL_JOKER: %s defines 财神揭晓平行包; "
            "reuse lml_protocol.MsgJoker / MLXY_JOKER (proto-short §0.1)"
            % rel
        )

    errs.extend(_check_enum_collisions(text, rel))
    errs.extend(_check_play_shell_xyid(text, rel))
    return errs


_MSG_RE = re.compile(r"^\s*message\s+(\w+)\s*\{", re.M)
_FIELD_NUM_RE = re.compile(r"^\s*(?:repeated\s+)?[\w.]+\s+\w+\s*=\s*(\d+)\s*;", re.M)
_RESERVED_WAS_RE = re.compile(
    r"^\s*reserved\s+[\d,\s]+;\s*//\s*was\b",
    re.M | re.I,
)
# 平行中态 Notify（应走 mid-state-short A/B/C/D/E；禁每功能一条③ Notify）
_PLAY_MID_PARALLEL_RE = re.compile(
    r"Msg(?:Tan|Float|GenZhuang|ChengBao|Lao|ShiFeng|Wind)\w*(?:Notify|Result|Info)\b",
    re.I,
)
_SETTLE_BAG_RE = re.compile(
    r"Msg(?:Round|Final|Game)?Settle\w*|MsgSettle(?:Ex|Notify)?\b|"
    r"Msg\w*Settle\b",
    re.I,
)
# common MsgRelinkOnAction 骨架下限（剥 reserved 后）；系列只可追加不可删
_RELINK_ACTION_REQUIRED = (
    (r"lml_protocol\.MsgEndWait\b", "MsgEndWait"),
    (r"lml_protocol\.MsgStartGame\b", "MsgStartGame"),
    (r"lml_protocol\.MsgJuData\b", "MsgJuData"),
    (r"lml_protocol\.MsgThrowChip\b", "MsgThrowChip"),
    (r"lml_protocol\.MsgWallMah\b", "MsgWallMah"),
    (r"repeated\s+lml_protocol\.MsgPlayerMah\b", "repeated MsgPlayerMah"),
    (r"repeated\s+lml_protocol\.MsgOutMah\b", "repeated MsgOutMah"),
    (r"lml_protocol\.MsgTurnData\b", "MsgTurnData"),
    (r"lml_protocol\.MsgPower\b", "MsgPower"),
    (r"lml_protocol\.MsgPlayLmts\b", "MsgPlayLmts"),
    (r"repeated\s+lml_protocol\.MsgHuEx\b", "repeated MsgHuEx"),
)
_FIELD_LINE_RE = re.compile(
    r"^(\s*)(repeated\s+)?([\w.]+)\s+(\w+)\s*=\s*\d+\s*;(.*)$",
    re.M,
)


def _check_proto_comments(text: str, rel: str) -> list[str]:
    """proto-short §1.0: file/message/field comments."""
    errs: list[str] = []
    if not re.search(r"//", text[: max(text.find("package"), 0) + 200]):
        # allow comment after syntax before first message
        head = text[: text.find("message ")] if "message " in text else text[:400]
        if "//" not in head and "/*" not in head:
            errs.append(
                "PROTO_NO_FILE_COMMENT: %s missing file-header comment "
                "(series/play + XYID range + ①②③ role)" % rel
            )

    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^(message|enum)\s+(\w+)\b", line.strip())
        if not m:
            continue
        # skip nested enum MSGID
        if m.group(1) == "enum" and m.group(2) == "MSGID":
            continue
        prev = lines[i - 1].strip() if i > 0 else ""
        if not prev.startswith("//") and not prev.endswith("*/"):
            errs.append(
                "PROTO_NO_MSG_COMMENT: %s %s %s needs // comment on previous line"
                % (rel, m.group(1), m.group(2))
            )
            if len(errs) > 12:
                break

    # field comments: ignore inside enum MSGID blocks
    in_msgid = False
    bare_fields = 0
    checked_fields = 0
    for i, line in enumerate(lines):
        if re.search(r"enum\s+MSGID\s*\{", line):
            in_msgid = True
            continue
        if in_msgid:
            if "}" in line:
                in_msgid = False
            continue
        fm = _FIELD_LINE_RE.match(line)
        if not fm:
            continue
        checked_fields += 1
        trailing = fm.group(5) or ""
        prev = lines[i - 1].strip() if i > 0 else ""
        if "//" not in trailing and not prev.startswith("//"):
            bare_fields += 1
    if checked_fields >= 3 and bare_fields * 2 >= checked_fields:
        errs.append(
            "PROTO_SPARSE_FIELD_COMMENT: %s %d/%d fields lack // comments "
            "(proto-short §1.0; each business field needs Chinese note)"
            % (rel, bare_fields, checked_fields)
        )
    return errs


def _message_body(text: str, name: str) -> str | None:
    m = re.search(
        r"message\s+%s\s*\{" % re.escape(name),
        text,
    )
    if not m:
        return None
    start = m.end()
    depth = 1
    i = start
    while i < len(text) and depth:
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
        i += 1
    return text[start : i - 1]


def _relink_xyid_begin(last: int) -> int:
    """proto-short: floor((LAST-50)/10)*10."""
    return ((last - 50) // 10) * 10


def _check_relink_xyid_band(text: str, rel: str) -> list[str]:
    """proto-short Relink XYID 段位: ordinary (business) XYIDs pack from
    FIRST+1 forward; Relink XYIDs start at floor((LAST-50)/10)*10 and pack
    contiguously. Ordinary and Relink bands are separated — do not pack
    Relink at FIRST+1, and do not place ordinary messages at/after
    relink_begin."""
    errs: list[str] = []
    first_m = re.search(r"\b([A-Z0-9]+_FIRST|FIRST)\s*=\s*(\d+)\s*;", text)
    last_m = re.search(r"\b([A-Z0-9]+_LAST|LAST)\s*=\s*(\d+)\s*;", text)
    relink_vals = sorted(
        int(m.group(1))
        for m in re.finditer(r"\b[A-Z0-9_]*RELINK[A-Z0-9_]*\s*=\s*(\d+)\s*;", text)
    )
    if not first_m or not last_m or not relink_vals:
        return errs
    first = int(first_m.group(2))
    last = int(last_m.group(2))
    expect_relink_begin = _relink_xyid_begin(last)

    # 1) Relink must start at the formula band (not FIRST+1).
    if relink_vals[0] != expect_relink_begin:
        errs.append(
            "RELINK_XYID_BAND: %s Relink XYID min=%s but expect %s "
            "(floor((LAST=%s-50)/10)*10); ordinary msgs from FIRST+1, "
            "Relink from tail band (proto-short Relink XYID 段位)"
            % (rel, relink_vals[0], expect_relink_begin, last)
        )

    # 2) Relink block itself must be contiguous.
    if relink_vals != list(range(relink_vals[0], relink_vals[0] + len(relink_vals))):
        errs.append(
            "RELINK_XYID_BAND: %s Relink XYIDs not contiguous: %s "
            "(proto-short Relink XYID 段位)" % (rel, relink_vals)
        )

    # 3) Ordinary (non-Relink) XYIDs between FIRST and relink_begin must pack
    #    from FIRST+1 with no gaps; none may sit at/after relink_begin.
    all_vals = sorted(
        {
            int(m.group(1))
            for m in re.finditer(r"\b[A-Z0-9_]+\s*=\s*(\d+)\s*;", text)
        }
    )
    relink_set = set(relink_vals)
    business_ids = sorted(
        v for v in all_vals if first < v < last and v not in relink_set
    )
    business_before = [v for v in business_ids if v < expect_relink_begin]
    business_after = [v for v in business_ids if v >= expect_relink_begin]
    expect_seq = list(range(first + 1, first + 1 + len(business_before)))
    if business_before != expect_seq:
        errs.append(
            "RELINK_XYID_BAND: %s ordinary XYIDs not packed from FIRST+1 "
            "with no gaps before Relink band (got %s, expect %s) "
            "(proto-short Relink XYID 段位)"
            % (rel, business_before, expect_seq)
        )
    if business_after:
        errs.append(
            "RELINK_XYID_BAND: %s ordinary XYIDs %s overlap/after Relink "
            "band start %s; keep ordinary msgs before Relink, Relink from "
            "tail formula (proto-short Relink XYID 段位)"
            % (rel, business_after, expect_relink_begin)
        )

    # 4) Relink must not reach LAST.
    if relink_vals[-1] >= last:
        errs.append(
            "RELINK_XYID_BAND: %s Relink max=%s reaches/exceeds LAST=%s "
            "(proto-short Relink XYID 段位)" % (rel, relink_vals[-1], last)
        )
    return errs


def _check_relink_msg_joker(text: str, rel: str) -> list[str]:
    """If series has joker mid-state / joker_mode, Relink Action/SubHu/PlayEnd nest MsgJoker."""
    errs: list[str] = []
    has_joker_signal = bool(
        re.search(
            r"\bjoker_mah\b|\bjoker_mode\b|message\s+MsgGameState\b[\s\S]{0,800}?joker",
            text,
            re.I,
        )
    )
    if not has_joker_signal:
        return errs
    for name in ("MsgRelinkOnAction", "MsgRelinkOnSubHu", "MsgRelinkOnPlayEnd"):
        body = _message_body(text, name)
        if body is None:
            continue
        if not re.search(r"lml_protocol\.MsgJoker\b", body):
            errs.append(
                "RELINK_MISSING_MSG_JOKER: %s %s has joker mid-state/config signal "
                "but no lml_protocol.MsgJoker field — joker_mah scalar / thin "
                "SendSceneOnRelinkJoker is not enough (proto-short Relink)"
                % (rel, name)
            )
    return errs


_RELINK_NEST_MSGS = (
    "MsgRelinkOnTakeFirst",
    "MsgRelinkOnAction",
    "MsgRelinkOnSubHu",
    "MsgRelinkOnPlayEnd",
)


def _check_relink_nested_config_state(
    text: str, rel: str, has_config_msg: bool, has_mid_state_msg: bool
) -> list[str]:
    """Config / D-class snapshot must nest on every existing long Relink entry."""
    errs: list[str] = []
    seen_any = False
    for name in _RELINK_NEST_MSGS:
        body = _message_body(text, name)
        if body is None:
            continue
        seen_any = True
        if has_config_msg and not re.search(
            r"MsgGameConfig\b|\bgame_config\s*=", body
        ):
            errs.append(
                "RELINK_MISSING_CONFIG: %s %s has no MsgGameConfig/game_config "
                "— TakeFirst/Action/SubHu/PlayEnd that exist must all nest the "
                "same Config (proto-short Relink 凡存在必嵌)" % (rel, name)
            )
        if has_mid_state_msg and not re.search(
            r"\b(?:MsgGameState|MsgMidState)\b|\bgame_state\s*=", body
        ):
            errs.append(
                "RELINK_NO_MID_STATE: %s %s has no game_state/MidState "
                "— TakeFirst/Action/SubHu/PlayEnd that exist must all nest the "
                "same D-class snapshot (proto-short Relink 凡存在必嵌)"
                % (rel, name)
            )
    if has_config_msg and not seen_any:
        errs.append(
            "RELINK_MISSING_CONFIG: %s has MsgGameConfig but no Relink "
            "TakeFirst/Action/SubHu/PlayEnd to nest it "
            "(proto-short 创房/规则快照)" % rel
        )
    return errs


_RECOMMEND_MSG_RE = re.compile(r"message\s+Msg(\w+)Recommend\b")
_RELINK_ON_MSG_RE = re.compile(r"message\s+MsgRelinkOn(\w+)\b")


def _check_relink_own_stage(text: str, rel: str) -> list[str]:
    """Fixed-interaction stages (Recommend[/Submit/Result]) need own Relink msg."""
    errs: list[str] = []
    recs = set(_RECOMMEND_MSG_RE.findall(text))
    relinks = set(_RELINK_ON_MSG_RE.findall(text))
    for stem in sorted(recs):
        if stem in relinks:
            continue
        errs.append(
            "RELINK_STAGE_NO_OWN_MSG: %s has Msg%sRecommend but no "
            "MsgRelinkOn%s — a stage with Recommend/Submit must have its own "
            "Relink scene (do not reuse TakeFirst + MidState) — "
            "RC-STEP-IDENTITY / mid-state-short" % (rel, stem, stem)
        )
    return errs


def _check_relink_and_settle(proto_dir: Path) -> list[str]:
    """proto-short: reserved/comments/relink skeleton/config/settle."""
    errs: list[str] = []
    files = sorted(proto_dir.glob("*_protocol.proto"))
    if not files:
        return errs

    series_texts: list[tuple[Path, str]] = []
    play_texts: list[tuple[Path, str]] = []
    for fp in files:
        text = fp.read_text(encoding="utf-8", errors="replace")
        errs.extend(_check_proto_comments(text, fp.as_posix()))
        errs.extend(_check_relink_xyid_band(text, fp.as_posix()))
        if _RESERVED_WAS_RE.search(text):
            errs.append(
                "RESERVED_WAS_TEMPLATE: %s keeps 'reserved … // was …' from "
                "common_protocol — strip on new series (scaffold strips; "
                "proto-short 禁止历史 reserved)" % fp.as_posix()
            )
        if re.search(r"message\s+MsgRelinkOnAction\b", text):
            series_texts.append((fp, text))
            errs.extend(_check_relink_msg_joker(text, fp.as_posix()))
        else:
            # stub-only play proto (FIRST/LAST only) still goes here
            play_texts.append((fp, text))

    mid_parallels: list[str] = []
    settle_bags: list[str] = []
    for _fp, text in play_texts:
        for name in _MSG_RE.findall(text):
            if _PLAY_MID_PARALLEL_RE.search(name):
                mid_parallels.append(name)
            if _SETTLE_BAG_RE.search(name):
                settle_bags.append(name)

    if mid_parallels:
        errs.append(
            "PLAY_MID_PARALLEL_NOTIFY: play defines mid-state bags %s — "
            "prefer ① MsgActionNotify/MsgNotifyInfo/MsgPlayS/MsgPower for live "
            "updates; Relink nests the same state (proto-short 行牌中态)"
            % (", ".join(mid_parallels[:8]))
        )

    for fp, text in series_texts:
        has_config_msg = bool(re.search(r"message\s+MsgGameConfig\b", text))
        has_mid_state_msg = bool(
            re.search(r"message\s+Msg(?:GameState|MidState)\b", text)
        )
        errs.extend(
            _check_relink_nested_config_state(
                text, fp.as_posix(), has_config_msg, has_mid_state_msg
            )
        )
        errs.extend(_check_relink_own_stage(text, fp.as_posix()))

        body = _message_body(text, "MsgRelinkOnAction")
        if body is not None:
            # flatten nested message for type checks on outer fields only:
            # still search whole body including nested — required types must appear as fields
            outer = re.sub(r"message\s+\w+\s*\{[^}]*\}", "", body, flags=re.S)
            outer = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", outer, flags=re.S)
            missing = [
                label
                for pat, label in _RELINK_ACTION_REQUIRED
                if not re.search(pat, outer)
            ]
            if missing:
                errs.append(
                    "RELINK_ACTION_SKELETON_THIN: %s MsgRelinkOnAction missing "
                    "common skeleton types [%s] — copy common Relink then APPEND "
                    "config/game_state (proto-short Relink 扩而非削)"
                    % (fp.as_posix(), ", ".join(missing))
                )

    uniq_settle = sorted(set(settle_bags))
    if len(uniq_settle) >= 2:
        errs.append(
            "SETTLE_SPLIT_BAGS: play has multiple settle bags %s — merge into "
            "one Msg with settle_kind/oneof/optional modules "
            "(proto-short 结算单袋多模块)" % (", ".join(uniq_settle))
        )
    return errs


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--module-dir", required=True)
    p.add_argument("--code-root", default=None)
    p.add_argument("--series", default=None)
    p.add_argument("--game", default=None)
    args = p.parse_args(argv)

    module_dir = Path(args.module_dir).resolve()
    proto_dir = module_dir / "protocol"
    errs: list[str] = []

    if not proto_dir.is_dir():
        errs.append(
            "MISSING_DIR: %s (design-arch Phase B must land protocol/*.proto)"
            % proto_dir.as_posix()
        )
    else:
        protos = sorted(proto_dir.glob("*.proto"))
        if not protos:
            errs.append("NO_PROTO: %s has no *.proto" % proto_dir.as_posix())
        for fp in protos:
            errs.extend(_check_file(fp))
        errs.extend(_check_relink_and_settle(proto_dir))

    if args.code_root and args.series:
        root = Path(args.code_root).resolve()
        series = args.series.strip().lower().removeprefix("game_")
        common = (
            root
            / "src"
            / ("game_%s" % series)
            / "common_game"
            / "protocol"
            / ("%s_protocol.proto" % series)
        )
        errs.extend(_check_file(common))
        if args.game:
            game = args.game.strip().lower().removesuffix("_server")
            play_dir = (
                root / "src" / ("game_%s" % series) / ("%s_server" % game) / "protocol"
            )
            play = play_dir / ("%s_protocol.proto" % game)
            alts = list(play_dir.glob("*_protocol.proto")) if play_dir.is_dir() else []
            if play.is_file():
                errs.extend(_check_file(play))
            elif alts:
                for a in alts:
                    errs.extend(_check_file(a))
            else:
                errs.append("MISSING: play proto under %s" % play_dir.as_posix())
        errs.extend(_check_placeholder_version(root, series, args.game or ""))

    if errs:
        print("[ERR] validate_proto_artifacts: %d issue(s)" % len(errs), flush=True)
        for e in errs:
            print("  - %s" % e, flush=True)
        return 2
    print("[OK] proto artifacts valid under %s" % proto_dir.as_posix(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-validate-proto-artifacts
# @layer: tool
# @stage: da
# @profile: -
# @purpose: Validate contract landed .proto (proto-short hard gates)
# @owners: template

"""Validate contract landed .proto under module protocol/ (+ optional code_root).

Aligned with frameworks base/mahs/proto-short (hard gates for contract Phase B):
  - proto3 + package
  - payload files must import+reference frame protocol; empty FIRST/LAST shells must NOT import / Msg*Stub
  - empty-shell XYID comments follow simple_protocol (PLAY_SHELL_XYID_STYLE)
  - forbid Msg*Stub placeholder messages
  - no parallel 1001-1009
  - no parallel 财神揭晓包 (must use MsgJoker)
  - **proto 去重**：非全量
    `--range` 重生/rewrite 时，弱模型容易把已存在的 message 整段又贴一遍，或在
    追加新字段时抄错已用的字段号/字段名，造成字面重复——这类错误 protoc 编译时
    本来就会拒绝，但等到收尾编译（B 的另一半 `compile_cmd`）才报太晚、且报错
    信息对弱模型不够直接。本闸门把它挪到这里（6 步 `lane_hooks.pre_tools` 已挂
    的同一个脚本），零编译器依赖、纯文本静态检查：
      - 同一文件内 `message X` 顶层声明 ≥2 次（DUP_MESSAGE）
      - 同一 message 体内字段号重复（DUP_FIELD_NUMBER，忽略嵌套 message/enum）
      - 同一 message 体内字段名重复（DUP_FIELD_NAME）
  - optional: --code-root also checks synced series/play protos
  - --code-root --game: drop version/10000.cpp after real game_id (not simple)

Usage:
  py -3 validate_proto_artifacts.py --module-dir run/<module>
  py -3 validate_proto_artifacts.py --module-dir … --code-root … --series <series> --game <game>
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

_COMMON = next(
    (x / 'scripts' / 'common' for x in Path(__file__).resolve().parents
     if (x / 'scripts' / 'common').is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import file_path, layout_path, profile_data  # noqa: E402

from tool_da_common import baseline_message_names as _baseline_names  # noqa: E402



FRAME_IMPORT_RE = re.compile(r'import\s+"[^"]*/protocol/[A-Za-z0-9_]+_protocol\.proto"\s*;', re.I)
# 勿把 import 路径里的 <frame>_protocol.proto 当成「字段引用」
FRAME_USE_RE = re.compile(r"\b[A-Za-z0-9_]+_protocol\.(?!proto\b)\w+", re.I)
PARALLEL_ID_RE = re.compile(
    r"\b(?:ID|XYID|[A-Z_]+)\s*=\s*100[1-9]\b|"
    r"1001\s*[~\-–—]\s*1009",
    re.I,
)
# 平行财神揭晓（应走 lml MsgJoker）：正则从 protocol_lint 读，见 _load_lint_regex
PACKAGE_RE = re.compile(r"^\s*package\s+(\w+)\s*;", re.M)
SYNTAX_RE = re.compile(r'^\s*syntax\s*=\s*"proto3"\s*;', re.M)
# payload field: "int32 foo = 1;" / "<frame>_protocol.WinLost wl = 2;"（不含 enum 项 ID=2561）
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
# module 全小写连写当 game（应 abbreviate short-code→mj）


def _series_dir(code_root: Path, series: str) -> Path:
    return layout_path(code_root, "series_dir", series=series) or (code_root / "src")


def _game_dir(code_root: Path, series: str, game: str) -> Path:
    return layout_path(code_root, "game_dir", series=series, game=game) or (code_root / "src")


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


def _expects_play_proto(series: str, game: str) -> bool:
    """series == game 时全玩法共用一份系列 proto，工程无 game_dir/protocol。"""
    return bool(game) and game != series


def _check_placeholder_version(root: Path, series: str, game: str) -> list[str]:
    """After real game_id files exist, scaffold version/10000.cpp must go.

    simple_server's 10000 is its canonical id and is exempt.
    """
    game = game.strip().lower().removesuffix("_server")
    series = series.strip().lower().removeprefix("game_")
    if game == "simple":
        return []
    vdir = _game_dir(root, series, game) / "version"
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


def _window_marker_names(enum_name: str) -> tuple[set[str], set[str]]:
    """窗标记只有 FIRST/LAST 或 <STEM>_FIRST/<STEM>_LAST。
    禁止把 <SERIES>_RELINK_TAKE_FIRST 这种业务项当窗起点。"""
    firsts = {"FIRST"}
    lasts = {"LAST"}
    if enum_name.endswith("_XYID"):
        stem = enum_name[: -len("_XYID")]
        firsts.add(stem + "_FIRST")
        lasts.add(stem + "_LAST")
    return firsts, lasts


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
        first_names, last_names = _window_marker_names(em.group(1))
        for im in ENUM_ITEM_RE.finditer(body):
            name, val_s = im.group(1), im.group(2)
            val = int(val_s)
            by_val.setdefault(val, []).append(name)
            if name in first_names:
                first_vals.add(val)
            if name in last_names:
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


_FIELD_NAME_NUM_RE = re.compile(
    r"^\s*(?:repeated\s+)?[\w.]+\s+(\w+)\s*=\s*(\d+)\s*;", re.M
)

_MSG_DECL_RE = re.compile(r"\bmessage\s+(\w+)\s*\{")
_NESTED_BLOCK_RE = re.compile(r"\b(?:message|enum)\s+\w+\s*\{")


def _skip_comment(text: str, i: int) -> int:
    """i 处若是注释起点，返回注释之后的位置；否则返回 i。
    花括号计数必须跳过注释，否则注释里的 `{`/`}` 会把配对算歪。"""
    if text.startswith("//", i):
        j = text.find("\n", i)
        return len(text) if j < 0 else j + 1
    if text.startswith("/*", i):
        j = text.find("*/", i + 2)
        return len(text) if j < 0 else j + 2
    return i


def _iter_message_blocks(text: str) -> list[tuple[str, str, int]]:
    """按花括号配对扫出所有 message 声明，产出 (名字, 体, 嵌套深度)，depth=0 为顶层。

    必须用配对扫描而不是正则：`message\\s+\\w+\\s*\\{[^}]*\\}` 里的 `[^}]*` 会在
    第一个 `}` 处截断，嵌套 message 内还有 enum 时（现网 game_cli.proto 的
    `PlayerSet` 就是这个形状）内层字段会泄漏到外层，凭空造出撞号。
    """
    out: list[tuple[str, str, int]] = []
    stack: list[tuple[str, int, int]] = []
    depth = 0
    i = 0
    n = len(text)
    while i < n:
        j = _skip_comment(text, i)
        if j != i:
            i = j
            continue
        m = _MSG_DECL_RE.match(text, i)
        if m:
            stack.append((m.group(1), depth, m.end()))
            depth += 1
            i = m.end()
            continue
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if stack and stack[-1][1] == depth:
                name, d, start = stack.pop()
                out.append((name, text[start:i], d))
        i += 1
    return out


def _strip_nested_blocks(body: str) -> str:
    """剥掉 body 里的嵌套 message/enum 整块（含其内部任意层花括号）。
    `oneof` 故意不剥——oneof 字段与父消息共用字段号空间，本就该一起查重。"""
    out: list[str] = []
    i = 0
    n = len(body)
    while i < n:
        j = _skip_comment(body, i)
        if j != i:
            out.append(body[i:j])
            i = j
            continue
        m = _NESTED_BLOCK_RE.match(body, i)
        if m:
            depth = 1
            k = m.end()
            while k < n and depth:
                nk = _skip_comment(body, k)
                if nk != k:
                    k = nk
                    continue
                if body[k] == "{":
                    depth += 1
                elif body[k] == "}":
                    depth -= 1
                k += 1
            i = k
            continue
        out.append(body[i])
        i += 1
    return "".join(out)


def _check_duplicate_declarations(text: str, rel: str) -> list[str]:
    """proto 去重（docs 方案 §10「B」）：--range 重生/rewrite 场景下常见的两类
    字面重复，纯文本检查，不依赖 protoc。"""
    errs: list[str] = []
    blocks = _iter_message_blocks(text)

    # 只算顶层重名：不同父消息下各自嵌套一个同名 message 是合法 proto3（作用域不同），
    # 现网 camelim.proto 的 `MsgInfo`、db.proto 的 `TL` 就是这种，不能误报。
    name_counts: dict[str, int] = {}
    for name, _body, depth in blocks:
        if depth == 0:
            name_counts[name] = name_counts.get(name, 0) + 1
    for name, cnt in sorted(name_counts.items()):
        if cnt > 1:
            errs.append(
                "DUP_MESSAGE: %s message %s 重复声明 %d 次"
                "（--range/rewrite 场景常见：把已存在整段 message 又贴了一遍；"
                "应只追加新字段/新 message，禁止整段重复）" % (rel, name, cnt)
            )

    for name, body, _depth in blocks:
        outer = _strip_nested_blocks(body)

        by_num: dict[int, list[str]] = {}
        by_field_name: dict[str, list[int]] = {}
        for fm in _FIELD_NAME_NUM_RE.finditer(outer):
            fname, fnum = fm.group(1), int(fm.group(2))
            by_num.setdefault(fnum, []).append(fname)
            by_field_name.setdefault(fname, []).append(fnum)

        for fnum, fnames in sorted(by_num.items()):
            if len(fnames) > 1:
                errs.append(
                    "DUP_FIELD_NUMBER: %s message %s 字段号 %d 被 %s 重复占用"
                    "（--range 追加字段时抄错了已用编号；同一 message 内字段号必须唯一）"
                    % (rel, name, fnum, ", ".join(fnames))
                )
        for fname, fnums in sorted(by_field_name.items()):
            if len(fnums) > 1:
                errs.append(
                    "DUP_FIELD_NAME: %s message %s 字段 `%s` 重复声明 %d 次（字段号 %s）"
                    "（--range/rewrite 把已存在字段又声明了一遍）"
                    % (rel, name, fname, len(fnums), fnums)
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
    need_frame = bool((profile_data().get("protocol") or {}).get("frame_import_required", True))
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

    stub = _is_empty_stub(text)
    if STUB_MSG_RE.search(text):
        errs.append(
            "PROTO_STUB_MSG: %s defines Msg*Stub — forbid placeholder messages "
            "nesting parent-layer types; empty game proto = FIRST/LAST only "
            "(fw-mah-proto-short §0/§1.1; frame<-common<-game)" % rel
        )
    if stub:
        # 纯 FIRST/LAST：禁止为凑数 import 父协议
        if not need_frame and (FRAME_IMPORT_RE.search(text) or re.search(
            r'import\s+"game_\w+/common_game/protocol/\w+_protocol\.proto"\s*;',
            text,
            re.I,
        )):
            errs.append(
                "EMPTY_SHELL_IMPORT: %s is FIRST/LAST-only but still imports "
                "parent proto — remove imports (fw-mah-proto-short §0; "
                "frame<-common<-game)" % rel
            )
    elif need_frame and not FRAME_IMPORT_RE.search(text):
        errs.append(
            "NO_FRAME_IMPORT: %s has payload messages; need import frame protocol" % rel
        )
    elif need_frame and not FRAME_USE_RE.search(text):
        errs.append(
            "EMPTY_FRAME_USE: %s imports frame but has 0 frame protocol refs "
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

    if not need_frame and PARALLEL_JOKER_RE and PARALLEL_JOKER_RE.search(text):
        errs.append(
            "PARALLEL_JOKER: %s defines 财神揭晓平行包; "
            "reuse frame protocol MsgJoker (proto-short §0.1)"
            % rel
        )

    errs.extend(_check_enum_collisions(text, rel))
    errs.extend(_check_play_shell_xyid(text, rel))
    errs.extend(_check_duplicate_declarations(text, rel))
    errs.extend(_check_msgid_nest(text, rel))
    errs.extend(_check_settle_bag_shape(text, rel))
    errs.extend(_check_swap_row_out_mah(text, rel))
    errs.extend(_check_relink_skel_names(text, rel))
    errs.extend(_check_config_bag_name(text, rel))
    return errs


_MSGID_AS_FIELD_RE = re.compile(r"\bMSGID\.ID\s+ID\s*=\s*\d+\s*;")
_MSGID_TOPLEVEL_MSG_RE = re.compile(r"^\s*message\s+MSGID\s*\{", re.M)


def _is_row_message(name: str) -> bool:
    """行消息无独立 XYID：名以 Item 结尾。"""
    return name.endswith("Item")


def _check_msgid_nest(text: str, rel: str) -> list[str]:
    """对外 Msg* 必须内嵌 enum MSGID { ID = 号 }，禁止字段 MSGID.ID ID = 1。
    行消息（Msg*Item / SettleItem）不是对外消息，不要求嵌 MSGID。"""
    errs: list[str] = []
    if _MSGID_TOPLEVEL_MSG_RE.search(text):
        errs.append(
            "MSGID_TOPLEVEL_MESSAGE: %s 用 message MSGID { enum ID } 当号表；"
            "顶层必须是 enum <STEM>_XYID，每只对外消息内嵌 enum MSGID"
            % rel
        )
    if _MSGID_AS_FIELD_RE.search(text):
        errs.append(
            "MSGID_AS_FIELD: %s 把 XYID 写成字段 MSGID.ID ID = N；"
            "应内嵌 enum MSGID { NONE = 0; ID = 号; }，业务字段从 tag 1 起"
            % rel
        )
    if _is_empty_stub(text):
        return errs
    for name, body, depth in _iter_message_blocks(text):
        if depth != 0 or not name.startswith("Msg"):
            continue
        if _is_row_message(name):
            continue
        if not MSGID_ID_RE.search("message %s {%s}" % (name, body)):
            errs.append(
                "MSGID_NEST_MISSING: %s message %s 缺少内嵌 enum MSGID { ID = 号 }"
                % (rel, name)
            )
    return errs


_ROOM_CONFIG_RE = re.compile(r"\bmessage\s+MsgRoomConfig\b")


def _check_settle_bag_shape(text: str, rel: str) -> list[str]:
    """结算袋形口径读家族 settle_shape；enabled:false 显式跳过，缺键由 _render_config_errors fail-closed。"""
    cfg = _block("settle_shape")
    if cfg is None or cfg.get("__disabled__"):
        return []
    errs: list[str] = []
    row_name = str(cfg.get("row_name") or "").strip()
    if not row_name:
        return ["SETTLE_SHAPE_CONFIG: %s 家族 settle_shape 缺 row_name（fail-closed）" % rel]
    for bad in (cfg.get("forbidden_row_names") or []):
        bad = str(bad)
        if bad and re.search(r"\bmessage\s+%s\b" % re.escape(bad), text):
            errs.append("SETTLE_ITEM_RENAMED: %s 另起 %s；分项行必须叫 %s" % (rel, bad, row_name))
    for name, body, _depth in _iter_message_blocks(text):
        if name != row_name:
            continue
        for field in (cfg.get("row_forbidden_fields") or []):
            field = str(field)
            if field and re.search(r"\b%s\s*=" % re.escape(field), body):
                errs.append(
                    "SETTLE_ITEM_SCALAR_SEATS: %s %s 用了 %s；来源座必须 repeated（家族 settle_shape）"
                    % (rel, row_name, field)
                )
        missing = [str(f) for f in (cfg.get("row_required_fields") or [])
                   if not re.search(r"\b%s\s*=" % re.escape(str(f)), body)]
        if missing:
            errs.append("SETTLE_ITEM_FIELDS: %s %s 缺少 %s" % (rel, row_name, " / ".join(missing)))
    end_field = str(cfg.get("end_type_field") or "").strip()
    for name in _MSG_RE.findall(text):
        if not _settle_bag_name(name):
            continue
        body = _message_body(text, name) or ""
        if end_field and not re.search(r"\b%s\s*=" % re.escape(end_field), body):
            errs.append(
                "SETTLE_BAG_NO_END_TYPE: %s %s 缺少 %s（局终元数据，不是分项行）"
                % (rel, name, end_field)
            )
        if not re.search(r"\b%s\b" % re.escape(row_name), body):
            errs.append("SETTLE_BAG_NO_SETTLE_ITEM: %s %s 未嵌 %s" % (rel, name, row_name))
    return errs


def _is_swap_result_row(name: str, body: str, cfg: dict) -> bool:
    settle_cfg = _block("settle_shape")
    settle_row = str(settle_cfg.get("row_name") or "") if isinstance(settle_cfg, dict) else ""
    if not name.endswith("Item") or (settle_row and name == settle_row):
        return False
    if _match_any(cfg.get("row_name_patterns"), name):
        return True
    hints = [str(h) for h in (cfg.get("body_hints") or []) if str(h)]
    return bool(hints and any(h in body for h in hints) and re.search(r"\bfrom_seat\s*=", body))


def _check_swap_row_out_mah(text: str, rel: str) -> list[str]:
    """换张结果行必须同时有换出牌和换入牌字段；口径读家族 swap_row，enabled:false 显式跳过。"""
    cfg = _block("swap_row")
    if cfg is None or cfg.get("__disabled__"):
        return []
    from_patterns = cfg.get("from_field_patterns") or []
    to_patterns = cfg.get("to_field_patterns") or []
    errs: list[str] = []
    for name, body, depth in _iter_message_blocks(text):
        if depth != 0 or not _is_swap_result_row(name, body, cfg):
            continue
        if from_patterns and not _match_any(from_patterns, body):
            errs.append(
                "SWAP_ROW_NO_OUT_MAH: %s %s 换张结果行缺换出牌字段（家族 swap_row.from_field_patterns）"
                % (rel, name)
            )
        if to_patterns and not _match_any(to_patterns, body):
            errs.append(
                "SWAP_ROW_NO_IN_MAH: %s %s 换张结果行缺换入牌字段（家族 swap_row.to_field_patterns）"
                % (rel, name)
            )
    return errs


def _check_relink_skel_names(text: str, rel: str) -> list[str]:
    """Step 一对一允许 OnPlay/OnHu/OnResult；本探针不再按七只骨架拦改名。

    注：恒返回空（无消费者），按去麻将写死任务标注保留，未强行改。
    """
    del text, rel
    return []


def _check_config_bag_name(text: str, rel: str) -> list[str]:
    if _ROOM_CONFIG_RE.search(text):
        return [
            "CONFIG_BAG_ROOM_NAME: %s 配置袋叫 MsgRoomConfig；"
            "必须是 Msg + 系列 stem + Config"
            % rel
        ]
    return []


def _parse_first_last(text: str) -> tuple[int, int] | None:
    first_m = re.search(r"\b(?:[A-Z0-9]+_FIRST|FIRST)\s*=\s*(\d+)\s*;", text)
    last_m = re.search(r"\b(?:[A-Z0-9]+_LAST|LAST)\s*=\s*(\d+)\s*;", text)
    if not first_m or not last_m:
        return None
    return int(first_m.group(1)), int(last_m.group(1))


def _check_xyid_window(text: str, rel: str, window: dict, kind: str) -> list[str]:
    parsed = _parse_first_last(text)
    if not parsed:
        return []
    first, last = parsed
    if kind == "series":
        expect = (window["series_first"], window["series_last"])
        label = "②"
    else:
        expect = (window["play_first"], window["play_last"])
        label = "③"
    if (first, last) != expect:
        return [
            "XYID_WINDOW_MISMATCH: %s %s FIRST/LAST=%s-%s 但开号窗是 %s-%s "
            "（抄 xyid_window，禁止另开号段）"
            % (rel, label, first, last, expect[0], expect[1])
        ]
    return []


def _load_compute():
    import importlib.util

    path = Path(__file__).with_name("tool-da-compute-proto-xyid.py")
    spec = importlib.util.spec_from_file_location("compute_proto_xyid", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


_MSG_RE = re.compile(r"^\s*message\s+(\w+)\s*\{", re.M)
_FIELD_NUM_RE = re.compile(r"^\s*(?:repeated\s+)?[\w.]+\s+\w+\s*=\s*(\d+)\s*;", re.M)
_RESERVED_WAS_RE = re.compile(
    r"^\s*reserved\s+[\d,\s]+;\s*//\s*was\b",
    re.M | re.I,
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
    """财神信号/必嵌消息读家族 joker；enabled:false 显式跳过，缺键由 _render_config_errors fail-closed。"""
    cfg = _block("joker")
    if cfg is None or cfg.get("__disabled__"):
        return []
    signal_patterns = cfg.get("signal_patterns") or []
    type_pat = str(cfg.get("required_type_pattern") or "").strip()
    if not signal_patterns or not type_pat:
        return []
    if not _match_any(signal_patterns, text, re.I):
        return []
    try:
        type_re = re.compile(type_pat)
    except re.error:
        return ["JOKER_CONFIG: %s 家族 joker.required_type_pattern 非法正则（fail-closed）" % rel]
    errs: list[str] = []
    scene = _relink_scene_in(text)
    if scene:
        body = _message_body(text, scene) or ""
        if not type_re.search(body):
            errs.append(
                "RELINK_MISSING_MSG_JOKER: %s %s has joker signal but no family "
                "required_type (%s) — 家族 joker.required_type_pattern" % (rel, scene, type_pat)
            )
    return errs


_CONFIG_MSG_RE = re.compile(r"message\s+Msg(?!Room)\w*Config\b")
_CONFIG_NEST_RE = re.compile(r"Msg(?!Room)\w*Config\b|\b(?:game_)?config\s*=")


def _has_series_config_msg(text: str) -> bool:
    return bool(_CONFIG_MSG_RE.search(text))


_SCENE_EMBED_RE = re.compile(r"\bRelinkSceneBase\b")


def _relink_scene_in(text: str) -> str:
    """返回本 proto 的单只非空闲重连消息名：优先家族声明名，否则任何嵌入 RelinkSceneBase 的 message。"""
    declared = _relink_scene_message()
    if declared and re.search(r"message\s+%s\b" % re.escape(declared), text):
        return declared
    for name, body, depth in _iter_message_blocks(text):
        if depth == 0 and _SCENE_EMBED_RE.search(body):
            return name
    return ""


def _check_relink_nested_config_state(
    text: str, rel: str, has_config_msg: bool, has_mid_state_msg: bool,
    owned: set[str] | None = None,
) -> list[str]:
    """单只非空闲重连必须嵌 Config / D 类快照；Idle 只许 flag。"""
    del owned  # 单只重连不再按层归属过滤
    errs: list[str] = []
    idle = _relink_idle()
    if idle and re.search(r"message\s+%s\b" % re.escape(idle), text):
        body = _message_body(text, idle) or ""
        if has_config_msg and _CONFIG_NEST_RE.search(body):
            errs.append(
                "RELINK_IDLE_HAS_CONFIG: %s %s 嵌了 Msg*Config/config；Idle 只许 flag"
                % (rel, idle)
            )
    scene = _relink_scene_in(text)
    if not scene:
        if has_config_msg:
            errs.append(
                "RELINK_MISSING_CONFIG: %s 有 Config 袋但缺单只非空闲重连 %s（proto-short 创房/规则快照）"
                % (rel, _relink_scene_message() or "MsgRelinkScene")
            )
        return errs
    body = _message_body(text, scene) or ""
    if has_config_msg and not _CONFIG_NEST_RE.search(body):
        errs.append(
            "RELINK_MISSING_CONFIG: %s %s 未嵌 Msg*Config/config（单只重连必须嵌家族配置袋）"
            % (rel, scene)
        )
    if has_mid_state_msg and not re.search(
        r"\b(?:MsgGameState|MsgMidState)\b|\bgame_state\s*=", body
    ):
        errs.append(
            "RELINK_NO_MID_STATE: %s %s 未嵌 game_state/MidState（单只重连必须嵌 D 类快照）"
            % (rel, scene)
        )
    return errs


def _check_relink_scene_shape(text: str, rel: str) -> list[str]:
    """单只非空闲重连必须整只嵌入 RelinkSceneBase 且有 state 字段。"""
    errs: list[str] = []
    declared = _relink_scene_message()
    scene = _relink_scene_in(text)
    if not scene:
        if declared:
            errs.append(
                "RELINK_SCENE_MISSING: %s 缺单只非空闲重连 %s（新框架不按阶段拆消息）"
                % (rel, declared)
            )
        return errs
    embeds = _relink_scene_embeds() or "RelinkSceneBase"
    body = _message_body(text, scene) or ""
    if not re.search(r"\b%s\b" % re.escape(embeds), body):
        errs.append(
            "RELINK_SCENE_NO_BASE: %s %s 未整只嵌入 %s（单只重连从基类拿全量字段）"
            % (rel, scene, embeds)
        )
    state_field = _relink_state_field() or "state"
    outer = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", body, flags=re.S)
    has_state = bool(re.search(r"\b%s\s*=" % re.escape(state_field), outer))
    # 整只嵌入基类时阶段由基类 state 判别，本层不重写基类字段。
    if not has_state and not re.search(r"\b%s\b" % re.escape(embeds), body):
        errs.append(
            "RELINK_SCENE_NO_STATE: %s %s 缺 %s 字段（无法区分阶段）"
            % (rel, scene, state_field)
        )
    return errs


def _check_helper_message_names(proto_dir: Path) -> list[str]:
    """行消息（无 MSGID、被父消息嵌入）命名只用 Item/Record 后缀，禁止自由词。"""
    errs: list[str] = []
    for fp in sorted(proto_dir.glob("*_protocol.proto")):
        text = fp.read_text(encoding="utf-8", errors="replace")
        msgs = {m.group(1): m.group(2) for m in re.finditer(r"message\s+(\w+)\s*\{(.*?)\n\}", text, re.S)}
        for name, body in msgs.items():
            if "MSGID" in body:
                continue
            parents = [p for p, b in msgs.items() if p != name and re.search(r"\b%s\b" % re.escape(name), b)]
            if not parents:
                errs.append("HELPER_ORPHAN: %s 行消息未被任何消息引用" % name)
                continue
            if not name.endswith(("Item", "Record")):
                errs.append(
                    "HELPER_NAME: %s 行消息名必须以 Item / Record 结尾（父消息 %s）"
                    % (name, ",".join(parents))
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
                "系列协议模板 — strip on new series (scaffold strips; "
                "proto-short 禁止历史 reserved)" % fp.as_posix()
            )
        if _relink_scene_in(text) or _SCENE_EMBED_RE.search(text):
            series_texts.append((fp, text))
            errs.extend(_check_relink_msg_joker(text, fp.as_posix()))
        else:
            # stub-only play proto (FIRST/LAST only) still goes here
            play_texts.append((fp, text))

    mid_parallels: list[str] = []
    settle_bags: list[str] = []
    for _fp, text in play_texts:
        for name in _MSG_RE.findall(text):
            if _PLAY_MID_PARALLEL_RE and _PLAY_MID_PARALLEL_RE.search(name):
                mid_parallels.append(name)
            if _settle_bag_name(name):
                settle_bags.append(name)

    if mid_parallels:
        errs.append(
            "PLAY_MID_PARALLEL_NOTIFY: play defines mid-state bags %s — "
            "prefer ① MsgActionNotify/MsgNotifyInfo/MsgPlayS/MsgPower for live "
            "updates; Relink nests the same state (proto-short 行牌中态)"
            % (", ".join(mid_parallels[:8]))
        )

    reg_path = proto_dir.parent / "runtime" / "registry.yaml"
    owned2: set[str] = set()
    if reg_path.is_file():
        try:
            import yaml
            _reg = yaml.safe_load(reg_path.read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            _reg = {}
        owned2 = {str(r.get("name") or "") for r in (_reg.get("protocol") or [])
                  if str(r.get("layer") or "").strip() == "②"}
        # 现网基线已有消息属复用：形态由现网冻结，不按本模块 Relink 契约复检
        owned2 -= _baseline_names(proto_dir.parent)

    for fp, text in series_texts:
        has_config_msg = _has_series_config_msg(text)
        has_mid_state_msg = bool(
            re.search(r"message\s+Msg(?:GameState|MidState)\b", text)
        )
        errs.extend(
            _check_relink_nested_config_state(
                text, fp.as_posix(), has_config_msg, has_mid_state_msg, owned2
            )
        )
        errs.extend(_check_relink_scene_shape(text, fp.as_posix()))

    uniq_settle = sorted(set(settle_bags))
    if len(uniq_settle) >= 2:
        errs.append(
            "SETTLE_SPLIT_BAGS: play has multiple settle bags %s — merge into "
            "one Msg with settle_kind/oneof/optional modules "
            "(proto-short 结算单袋多模块)" % (", ".join(uniq_settle))
        )
    return errs


CONTRACT: dict = {}
RULES: dict = {}
CONFIG_KEY_SKIP: set = set()

RENDER: dict = {}
_REPO_OVERRIDE: str = ""
_PROFILE_OVERRIDE: str = ""


def _repo_root() -> Path:
    if _REPO_OVERRIDE:
        return Path(_REPO_OVERRIDE).resolve()
    here = Path(__file__).resolve()
    for parent in here.parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    return here.parents[4]


def _profile() -> str:
    """知识库根只认 project_profile；缺失返回空串。"""
    if _PROFILE_OVERRIDE:
        return _PROFILE_OVERRIDE.strip()
    import json

    from bootstrap import workspace_root
    info = workspace_root() / "req/xc_spce_info.json"
    try:
        return (json.loads(info.read_text(encoding="utf-8-sig")) or {}).get("project_profile") or ""
    except (OSError, ValueError):
        return ""


def _render_policy_file():
    profile = _profile()
    if not profile:
        return None
    from pack import knowledge_root

    return (
        knowledge_root(profile)
        / "frameworks"
        / "server"
        / profile
        / "base/protocol/ref-protocol-render.yaml"
    )


def load_render() -> None:
    """读家族 ref-protocol-render.yaml（按 project_profile）；失败留空，由 _render_config_errors fail-closed。"""
    import yaml

    global RENDER
    RENDER = {}
    path = _render_policy_file()
    if path is None or not path.is_file():
        return
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError, UnicodeError):
        return
    RENDER = data if isinstance(data, dict) else {}


def _block(key: str):
    """家族配置块：enabled:false → {'__disabled__': True}；缺失/非法 → None。"""
    cfg = RENDER.get(key)
    if isinstance(cfg, dict) and cfg.get("enabled") is False:
        return {"__disabled__": True}
    return cfg if isinstance(cfg, dict) else None


def _relink_cfg() -> dict:
    cfg = RENDER.get("relink")
    return cfg if isinstance(cfg, dict) else {}


def _relink_scene_cfg() -> dict:
    scene = _relink_cfg().get("scene")
    return scene if isinstance(scene, dict) else {}


def _relink_scene_message() -> str:
    return str(_relink_scene_cfg().get("message") or "").strip()


def _relink_scene_embeds() -> str:
    return str(_relink_scene_cfg().get("embeds") or "").strip()


def _relink_state_field() -> str:
    return str(_relink_scene_cfg().get("state_field") or "state").strip()


def _relink_idle() -> str:
    return str(_relink_cfg().get("idle_message") or "").strip()


def _relink_idle_fields() -> list[str]:
    return [str(x) for x in (_relink_cfg().get("idle_fields") or ["flag"])]


def _render_config_errors() -> list[str]:
    """缺 profile / 文件 / 单 Relink 声明 / settle_shape|swap_row|joker 键 → fail-closed。"""
    prof = _profile()
    if not prof:
        return ["RENDER_PROFILE_MISSING: 缺 project_profile，无法定位家族 ref-protocol-render.yaml（fail-closed）"]
    path = _render_policy_file()
    if path is None or not path.is_file():
        return ["RENDER_POLICY_MISSING: 缺家族知识库 %s（fail-closed）" % path]
    if not RENDER:
        return ["RENDER_POLICY_INVALID: 家族知识库为空或解析失败 %s（fail-closed）" % path]
    errs: list[str] = []
    if not _relink_idle() or not _relink_scene_message() or not _relink_scene_embeds() or not _relink_state_field():
        errs.append(
            "RENDER_RELINK_MISSING: 家族 relink 缺 idle_message / scene.message / scene.embeds / scene.state_field（fail-closed）"
        )
    for key in ("settle_shape", "swap_row", "joker"):
        cfg = RENDER.get(key)
        if cfg is None:
            errs.append("RENDER_%s_MISSING: 缺家族 %s 配置（无此能力请显式 enabled: false，fail-closed）"
                        % (key.upper(), key))
        elif not isinstance(cfg, dict):
            errs.append("RENDER_%s_INVALID: 家族 %s 必须是映射（含 enabled: false）" % (key.upper(), key))
    return errs


def _match_any(patterns, text: str, flags: int = 0) -> bool:
    """逐条 compile 后 search，兼容模式串自带 (?i) 等内联标志（整串拼接会报错）。"""
    for p in (patterns or []):
        p = str(p)
        if not p:
            continue
        try:
            if re.search(p, text, flags):
                return True
        except re.error:
            continue
    return False


def _settle_bag_name(name: str) -> bool:
    cfg = _block("settle_shape")
    if cfg is None or cfg.get("__disabled__"):
        return False
    return _match_any(cfg.get("bag_name_patterns"), name, re.I)


def _load_lint_regex(key: str):
    """从已加载的 family protocol_lint 读正则列表；缺键/空列表返回 None（显式无此能力）。"""
    lint = RENDER.get("protocol_lint") or {}
    RULES.setdefault("protocol_lint", lint)
    raw = lint.get(key)
    if not raw:
        return None
    items = [raw] if isinstance(raw, str) else [x for x in raw if x]
    if not items:
        return None
    try:
        return re.compile("|".join("(?:%s)" % x for x in items), re.I)
    except re.error:
        return None


PARALLEL_JOKER_RE = None
_PLAY_MID_PARALLEL_RE = None


def _refresh_lint_regex() -> None:
    global PARALLEL_JOKER_RE, _PLAY_MID_PARALLEL_RE
    PARALLEL_JOKER_RE = _load_lint_regex("joker_parallel_message_patterns")
    _PLAY_MID_PARALLEL_RE = _load_lint_regex("mid_parallel_message_patterns")


def load_policy(module_dir: Path) -> None:
    """从 module runtime/slot_vocab.yaml 取 render 口径（知识库表，脚本只读）。"""
    import yaml
    CONTRACT.clear()
    RULES.clear()
    CONFIG_KEY_SKIP.clear()
    p = module_dir / "runtime" / "slot_vocab.yaml"
    if not p.is_file():
        return
    render = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("render") or {}
    CONFIG_KEY_SKIP.update(((render.get("config_bag") or {}).get("key_skip")) or [])
    rp = module_dir / "runtime" / "relink_rules.yaml"
    if rp.is_file():
        RULES.update(yaml.safe_load(rp.read_text(encoding="utf-8")) or {})


def _outer_message_fields(text: str, name: str) -> dict[str, str]:
    body = _message_body(text, name)
    if body is None:
        return {}
    outer = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", body, flags=re.S)
    fields: dict[str, str] = {}
    for m in re.finditer(
        r"^\s*(?:repeated\s+)?([\w.]+)\s+(\w+)\s*=\s*\d+\s*;", outer, re.M
    ):
        fields[m.group(2)] = m.group(1)
    return fields


def _msgid_value(text: str, name: str) -> int | None:
    body = _message_body(text, name)
    if body is None:
        return None
    m = re.search(r"enum\s+MSGID\s*\{[^}]*\bID\s*=\s*(\d+)\s*;", body, re.S)
    return int(m.group(1)) if m else None


_WINDOW_ROW_RE = re.compile(
    r"^\|\s*(series_first|series_last)\s*\|\s*(\d+)\s*\|", re.M
)


def _window_bounds(module_dir: Path) -> tuple[int | None, int | None]:
    """从 runtime/xyid_window.md 读 series_first / series_last；缺失返回 None。"""
    path = module_dir / "runtime" / "xyid_window.md"
    if not path.is_file():
        return None, None
    text = path.read_text(encoding="utf-8", errors="replace")
    vals = {k: int(v) for k, v in _WINDOW_ROW_RE.findall(text)}
    return vals.get("series_first"), vals.get("series_last")


def _series_name(module_dir: Path) -> str:
    """从 change.yaml 读 logic_series，用于区分系列 / 玩法层 proto 文件。"""
    for base in (module_dir.parent, module_dir.parent.parent):
        path = base / "change.yaml"
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        m = re.search(r"(?m)^\s*logic_series:\s*['\"]?([A-Za-z0-9_][\w-]*)", text)
        if m:
            return m.group(1)
    return ""


def _registry_layer(
    row: dict, series_first: int | None = None, series_last: int | None = None
) -> str:
    layer = str(row.get("layer") or "").strip()
    if layer in {"①", "②", "③"}:
        return layer
    m = re.match(r"(\d+)", str(row.get("xyid") or ""))
    if not m or series_first is None or series_last is None:
        return ""
    value = int(m.group(1))
    if value < series_first:
        return "①"
    if value < series_last:
        return "②"
    return "③"


def _check_relink_stage_contract(proto_dir: Path, module_dir: Path) -> list[str]:
    """Relink 阶段硬卡 + 单配置袋 + registry 层归属/号一致性。"""
    errs: list[str] = []
    files = sorted(proto_dir.glob("*_protocol.proto"))
    if not files:
        return errs
    series_text = ""
    play_text = ""
    series_rel = ""
    play_rel = ""
    series_name = _series_name(module_dir)
    for fp in files:
        text = fp.read_text(encoding="utf-8", errors="replace")
        if series_name and fp.stem == series_name + "_protocol":
            series_text = text
            series_rel = fp.as_posix()
        else:
            play_text += ("\n" if play_text else "") + text
            play_rel = fp.as_posix()

    # 1) 单只非空闲重连：整只嵌入 RelinkSceneBase + state
    if series_text:
        errs.extend(_check_relink_scene_shape(series_text, series_rel))

    # 2) Idle 只允许家族声明的 idle_fields（默认 flag）
    idle_name = _relink_idle()
    if idle_name and re.search(r"message\s+%s\b" % re.escape(idle_name), series_text):
        fields = list(_outer_message_fields(series_text, idle_name).keys())
        extra = [f for f in fields if f not in _relink_idle_fields()]
        if extra:
            errs.append(
                "RELINK_IDLE_FIELDS: %s %s only %s, got [%s]"
                % (series_rel, idle_name, "/".join(_relink_idle_fields()), ", ".join(extra))
            )

    # 3) 配置袋：每层至多一只；至少一只（层内多袋判错，跨层允许）
    series_cfg = re.findall(r"message\s+(Msg\w*Config)\b", series_text)
    play_cfg = re.findall(r"message\s+(Msg\w*Config)\b", play_text)
    if len(series_cfg) > 1:
        errs.append(
            "CONFIG_BAG_COUNT: %s expects at most 1 Msg*Config, got %s"
            % (series_rel, series_cfg)
        )
    if len(play_cfg) > 1:
        errs.append(
            "CONFIG_BAG_COUNT: %s expects at most 1 Msg*Config, got %s"
            % (play_rel, play_cfg)
        )
    if not series_cfg and not play_cfg:
        errs.append("CONFIG_BAG_COUNT: 缺配置袋（系列或玩法层至少一只 Msg*Config）")

    # 7) 跨层同名一律禁止：玩法层顶层消息必须带玩法 token，禁止复用系列名
    play_names = set(re.findall(r"(?m)^\s*message\s+(\w+)", play_text))
    series_names_decl = set(re.findall(r"(?m)^\s*message\s+(\w+)", series_text))
    dup_all = sorted(play_names & series_names_decl)
    if dup_all:
        errs.append(
            "PLAY_MSG_DUP_LAYER: %s 与 %s 重名顶层消息 [%s]（玩法层须用 Msg<玩法Token> 前缀）"
            % (play_rel, series_rel, ", ".join(dup_all))
        )

    # 8) registry 层归属 / 号一致
    reg_path = module_dir / "runtime" / "registry.yaml"
    if reg_path.is_file():
        try:
            import yaml

            reg = yaml.safe_load(reg_path.read_text(encoding="utf-8")) or {}
        except Exception as exc:  # noqa: BLE001
            errs.append("REGISTRY_READ: %s" % exc)
            reg = {}
        series_first, series_last = _window_bounds(module_dir)
        for row in reg.get("protocol") or []:
            rid = str(row.get("id") or "")
            name = str(row.get("name") or "")
            if not name:
                continue
            layer = _registry_layer(row, series_first, series_last)
            if layer not in {"①", "②", "③"}:
                errs.append(
                    "REGISTRY_LAYER_MISSING: %s %s 缺 layer，且 xyid_window 无 series_first/series_last 可判"
                    % (rid, name)
                )
                continue
            in_series = bool(re.search(r"message\s+%s\b" % re.escape(name), series_text))
            in_play = bool(re.search(r"message\s+%s\b" % re.escape(name), play_text))
            if layer == "①" and (in_series or in_play):
                errs.append(
                    "LAYER_OWNER: %s %s is ① but redefined in series/play" % (rid, name)
                )
            if layer == "②" and not in_series:
                errs.append(
                    "LAYER_OWNER: %s %s is ② but missing from series proto"
                    % (rid, name)
                )
            if layer == "③" and not in_play:
                errs.append(
                    "LAYER_OWNER: %s %s is ③ but missing from play proto"
                    % (rid, name)
                )
            xyid = str(row.get("xyid") or "")
            if xyid.isdigit() and name:
                text = series_text if layer == "②" else play_text if layer == "③" else ""
                actual = _msgid_value(text, name) if text else None
                if actual is not None and actual != int(xyid):
                    errs.append(
                        "REGISTRY_XYID_MISMATCH: %s %s registry=%s proto=%s"
                        % (rid, name, xyid, actual)
                    )
    return errs


_CONFIG_KEY_SKIP = {
    "key",
    "int32",
    "bool",
    "true",
    "false",
    "json",
    "msg",
    "config",
}


def _check_config_bag_fields(module_dir: Path) -> list[str]:
    """hld_config 冻结表里的 JSON key 必须都进系列配置袋。"""
    errs: list[str] = []
    hld = module_dir / "hld_config.md"
    proto_dir = module_dir / "protocol"
    if not hld.is_file() or not proto_dir.is_dir():
        return errs
    series_text = ""
    for fp in sorted(proto_dir.glob("*_protocol.proto")):
        text = fp.read_text(encoding="utf-8", errors="replace")
        if re.search(r"message\s+Msg\w*Config\b", text):
            series_text += ("\n" if series_text else "") + text
    m = re.search(r"message\s+(Msg\w*Config)\b", series_text)
    if not m:
        return errs
    cfg_fields: set[str] = set()
    for cm in re.finditer(r"message\s+(Msg\w*Config)\b", series_text):
        cfg_fields |= set(_outer_message_fields(series_text, cm.group(1)).keys())
    keys: list[str] = []
    header: list[str] | None = None
    for line in hld.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip().startswith("|"):
            header = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if header is None:
            joined = "|".join(cells)
            if "JSON" in joined and "字段" in joined:
                header = cells
            continue
        if all(re.fullmatch(r":?-{3,}:?", c.replace(" ", "")) for c in cells):
            continue
        idx = next((i for i, h in enumerate(header) if "JSON" in h), -1)
        if idx < 0 or idx >= len(cells):
            continue
        cell = cells[idx]
        idx_act = next((i for i, h in enumerate(header) if "处置" in h), -1)
        idx_scope = next((i for i, h in enumerate(header) if "作用域" in h), -1)
        if 0 <= idx_act < len(cells) and "排除" in cells[idx_act]:
            scope = cells[idx_scope].strip().strip("`") if 0 <= idx_scope < len(cells) else ""
            if scope == "both":
                errs.append(
                    "CONFIG_BAG_SCOPE: excluded row %s marked scope=both" % cell.strip().strip("`")
                )
            continue
        if "不另开" in cell or cell in {"—", "-", ""}:
            continue
        for key in re.findall(r"[a-z][a-z0-9_]{2,}", cell):
            if key not in CONFIG_KEY_SKIP and key not in keys:
                keys.append(key)
    missing = [k for k in keys if k not in cfg_fields]
    if missing:
        errs.append(
            "CONFIG_FIELD_MISSING: %s config bag %s missing hld_config keys [%s]"
            % (proto_dir.as_posix(), m.group(1), ", ".join(missing))
        )
    return errs
_EXEMPT_PREFIX = (
    "MSGID_NEST_MISSING",
    "HELPER_NAME",
    "PROTO_NO_MSG_COMMENT",
    "LAYER_OWNER",
    "RELINK_STAGE_FIELDS",
    "RELINK_XYID_BAND",
    "CONFIG_BAG_COUNT",
)


def _is_baseline_error(err: str, names: set[str]) -> bool:
    if not any(err.startswith(p) for p in _EXEMPT_PREFIX):
        return False
    if err.startswith(("RELINK_XYID_BAND", "CONFIG_BAG_COUNT")):
        return True
    return any(re.search(r"\b%s\b" % re.escape(n), err) for n in names)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--module-dir", required=True)
    p.add_argument("--code-root", default=None)
    p.add_argument("--series", default=None)
    p.add_argument("--game", default=None)
    p.add_argument("--repo-root", default="", help="仓库根覆盖（排障/契约测试）；默认取脚本所在仓库")
    p.add_argument("--profile", default="", help="家族 profile 覆盖（排障/契约测试）；默认读 xc_spce_info.json")
    args = p.parse_args(argv)

    global _REPO_OVERRIDE, _PROFILE_OVERRIDE
    _REPO_OVERRIDE = args.repo_root
    _PROFILE_OVERRIDE = args.profile

    module_dir = Path(args.module_dir).resolve()
    if module_dir.name != "contract" and (module_dir / "contract").is_dir():
        module_dir = module_dir / "contract"
    proto_dir = module_dir / "protocol"
    errs: list[str] = []
    load_policy(module_dir)
    load_render()
    _refresh_lint_regex()
    errs.extend(_render_config_errors())

    if not proto_dir.is_dir():
        errs.append(
            "MISSING_DIR: %s (contract Phase B must land protocol/*.proto)"
            % proto_dir.as_posix()
        )
    else:
        protos = sorted(proto_dir.glob("*.proto"))
        if not protos:
            errs.append("NO_PROTO: %s has no *.proto" % proto_dir.as_posix())
        for fp in protos:
            errs.extend(_check_file(fp))
        errs.extend(_check_helper_message_names(proto_dir))
        errs.extend(_check_relink_and_settle(proto_dir))
        errs.extend(_check_relink_stage_contract(proto_dir, module_dir))
        errs.extend(_check_config_bag_fields(module_dir))
        if args.code_root and args.series:
            try:
                window = _load_compute().compute_window(
                    Path(args.code_root).resolve(), args.series
                )
            except (OSError, ValueError) as exc:
                errs.append("XYID_WINDOW_COMPUTE: %s" % exc)
            else:
                series = args.series.strip().lower().removeprefix("game_")
                game = (args.game or "").strip().lower().removesuffix("_server")
                for fp in protos:
                    kind = ""
                    if fp.name == "%s_protocol.proto" % series:
                        kind = "series"
                    elif game and fp.name == "%s_protocol.proto" % game:
                        kind = "play"
                    if kind:
                        errs.extend(
                            _check_xyid_window(
                                fp.read_text(encoding="utf-8", errors="replace"),
                                fp.as_posix(),
                                window,
                                kind,
                            )
                        )

    if args.code_root and args.series:
        root = Path(args.code_root).resolve()
        series = args.series.strip().lower().removeprefix("game_")
        game = (args.game or "").strip().lower().removesuffix("_server")
        sdir = _series_dir(root, series)
        common = file_path(root, "common_proto", series=series, game=game) or (
            sdir / "common_game" / "protocol" / ("%s_protocol.proto" % series)
        )
        errs.extend(_check_file(common))
        if _expects_play_proto(series, game):
            play_dir = _game_dir(root, series, game) / "protocol"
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

    baseline = _baseline_names(module_dir)
    if baseline:
        errs = [e for e in errs if not _is_baseline_error(e, baseline)]

    if errs:
        print("[ERR] validate_proto_artifacts: %d issue(s)" % len(errs), flush=True)
        for e in errs:
            print("  - %s" % e, flush=True)
        return 2
    print("[OK] proto artifacts valid under %s" % proto_dir.as_posix(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

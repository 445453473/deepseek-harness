# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-emit-proto-shell
# @layer: tool
# @stage: da
# @profile: -
# @purpose: 按 xyid_window / proto_roster 生成玩法空壳与系列空 message
# @owners: template

"""Emit proto shells. Does not invent names or XYIDs.

  --play-only: write play + series FIRST/LAST shells (no messages)
  default: require runtime/proto_roster.md, fill series empty messages;
           ③ rows also land on the play proto

Skip overwrite when the target already has payload fields.

Usage:
  py -3 tool-da-emit-proto-shell.py \\
    --module-dir xtemp/<module>/2-arch \\
    --series <series> --game <game> [--play-only]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_COMMON = next(
    (x / "xc" / "tools" / "common" for x in Path(__file__).resolve().parents
     if (x / "xc" / "tools" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

WINDOW_ROW_RE = re.compile(r"^\|\s*(\w+)\s*\|\s*(\S+)\s*\|")
TABLE_SEP_RE = re.compile(r"^\|\s*-+")
FIELD_RE = re.compile(
    r"(?:repeated\s+)?(?:[\w.]+\s+){1,2}\w+\s*=\s*\d+\s*;"
)
TBD_RE = re.compile(r"TBD|待定|待补|\?\?\?", re.I)

LAYER_SERIES = frozenset({"②", "2", "系列", "series"})
LAYER_PLAY = frozenset({"③", "3", "玩法", "play"})
BAND_ORDINARY = frozenset({"ordinary", "普通"})
BAND_RELINK = frozenset({"relink", "重连"})

INT_WINDOW_KEYS = (
    "series_first",
    "series_last",
    "relink_begin",
    "next_ordinary",
    "play_first",
    "play_last",
)


def proto_stem(name: str) -> str:
    return name.strip().lower().removeprefix("game_").removesuffix("_server")


def enum_stem(name: str) -> str:
    return proto_stem(name).upper()


def parse_window_md(text: str) -> dict:
    window: dict = {}
    for raw in text.splitlines():
        m = WINDOW_ROW_RE.match(raw)
        if not m:
            continue
        key, val = m.group(1), m.group(2)
        if key in INT_WINDOW_KEYS:
            window[key] = int(val)
        else:
            window[key] = val
    missing = [k for k in INT_WINDOW_KEYS if k not in window]
    if missing:
        raise ValueError("WINDOW_INCOMPLETE: 缺 %s" % ", ".join(missing))
    return window


def has_payload(text: str) -> bool:
    stripped = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", text, flags=re.S)
    return FIELD_RE.search(stripped) is not None


def _norm_layer(raw: str) -> str:
    key = raw.strip()
    if key in LAYER_SERIES:
        return "series"
    if key in LAYER_PLAY:
        return "play"
    raise ValueError("ROSTER_LAYER: 层=%s 只认 ②/③" % raw)


def _norm_band(raw: str) -> str:
    key = raw.strip().lower()
    if key in BAND_ORDINARY:
        return "ordinary"
    if key in BAND_RELINK:
        return "relink"
    raise ValueError("ROSTER_BAND: 段=%s 只认 ordinary/relink" % raw)


def parse_roster_md(text: str) -> list[dict]:
    if TBD_RE.search(text):
        raise ValueError("ROSTER_TBD: 名单含占位")
    rows: list[dict] = []
    header_seen = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        if TABLE_SEP_RE.match(line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 5:
            continue
        if cells[0] in {"层", "layer"}:
            header_seen = True
            continue
        if not header_seen:
            continue
        layer = _norm_layer(cells[0])
        name = cells[1]
        xyid = int(cells[2])
        band = _norm_band(cells[3])
        enum_item = cells[4]
        direction = cells[5] if len(cells) > 5 else ""
        if not name.startswith("Msg") or name.endswith("Stub"):
            raise ValueError("ROSTER_NAME: %s 必须 Msg* 且禁 Stub" % name)
        if not enum_item or not re.match(r"^[A-Z][A-Z0-9_]*$", enum_item):
            raise ValueError("ROSTER_ENUM: %s 枚举项非法" % enum_item)
        if band == "relink" and "Relink" not in name:
            raise ValueError("ROSTER_RELINK_NAME: %s 段=relink 但名无 Relink" % name)
        if band == "ordinary" and "Relink" in name:
            raise ValueError("ROSTER_ORDINARY_NAME: %s 段=ordinary 却是 Relink" % name)
        rows.append(
            {
                "layer": layer,
                "name": name,
                "xyid": xyid,
                "band": band,
                "enum": enum_item,
                "direction": direction,
            }
        )
    if not rows:
        raise ValueError("ROSTER_EMPTY: 没有数据行")
    names = [r["name"] for r in rows]
    enums = [r["enum"] for r in rows]
    xyids = [r["xyid"] for r in rows]
    if len(names) != len(set(names)):
        raise ValueError("ROSTER_DUP_NAME: 消息名重复")
    if len(enums) != len(set(enums)):
        raise ValueError("ROSTER_DUP_ENUM: 枚举项重复")
    if len(xyids) != len(set(xyids)):
        raise ValueError("ROSTER_DUP_XYID: XYID 重复")
    return rows


def _pack_ok(vals: list[int], start: int) -> bool:
    if not vals:
        return True
    ordered = sorted(vals)
    return ordered == list(range(start, start + len(ordered)))


def validate_roster(rows: list[dict], window: dict) -> None:
    series_first = window["series_first"]
    series_last = window["series_last"]
    relink_begin = window["relink_begin"]
    play_first = window["play_first"]
    play_last = window["play_last"]

    ordinary = sorted(
        r["xyid"]
        for r in rows
        if r["layer"] == "series" and r["band"] == "ordinary"
    )
    relink = sorted(
        r["xyid"] for r in rows if r["layer"] == "series" and r["band"] == "relink"
    )
    play_ids = sorted(r["xyid"] for r in rows if r["layer"] == "play")

    if any(v <= series_first or v >= relink_begin for v in ordinary):
        raise ValueError(
            "ROSTER_XYID_WINDOW: ② ordinary 必须 %s < id < %s"
            % (series_first, relink_begin)
        )
    if ordinary and not _pack_ok(ordinary, series_first + 1):
        raise ValueError(
            "ROSTER_GAP_ORDINARY: ② ordinary 须从 FIRST+1=%s 挨号，得到 %s"
            % (series_first + 1, ordinary)
        )
    if relink:
        if relink[0] != relink_begin:
            raise ValueError(
                "ROSTER_RELINK_BEGIN: Relink 须从 relink_begin=%s 起，得到 %s"
                % (relink_begin, relink)
            )
        if not _pack_ok(relink, relink_begin):
            raise ValueError("ROSTER_GAP_RELINK: Relink 须挨号，得到 %s" % relink)
        if relink[-1] >= series_last:
            raise ValueError(
                "ROSTER_RELINK_LAST: Relink max=%s 碰到 LAST=%s"
                % (relink[-1], series_last)
            )
    if any(v <= play_first or v >= play_last for v in play_ids):
        raise ValueError(
            "ROSTER_XYID_WINDOW: ③ 必须 %s < id < %s" % (play_first, play_last)
        )
    if play_ids and not _pack_ok(play_ids, play_first + 1):
        raise ValueError(
            "ROSTER_GAP_PLAY: ③ 须从 play_first+1=%s 挨号，得到 %s"
            % (play_first + 1, play_ids)
        )


def format_play_shell(
    game: str, play_first: int, play_last: int, extra: list[dict] | None = None
) -> str:
    stem = proto_stem(game)
    game_enum = enum_stem(game)
    extra = extra or []
    lines = [
        'syntax = "proto3";',
        "package %s_protocol;" % stem,
        "",
        "// %s 玩法协议（③空壳）" % stem,
        "// 号抄 xyid_window play_first / play_last",
        "enum %s_XYID {" % game_enum,
        "    %s_NONE = 0;" % game_enum,
        "    %s_FIRST = %s; // 起始标记，不实际发送" % (game_enum, play_first),
    ]
    for row in extra:
        note = (" // %s" % row["direction"]) if row["direction"] else ""
        lines.append(
            "    %s = %s;%s" % (row["enum"], row["xyid"], note)
        )
    lines.extend(
        [
            "    %s_LAST = %s;   // 结束标记，不实际发送" % (game_enum, play_last),
            "}",
            "",
        ]
    )
    for row in extra:
        lines.extend(_empty_message(row["name"], row["xyid"]))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _empty_message(name: str, xyid: int) -> list[str]:
    return [
        "message %s {" % name,
        "    enum MSGID {",
        "        NONE = 0;",
        "        ID = %s;" % xyid,
        "    }",
        "}",
    ]


def format_series_window_shell(series: str, window: dict) -> str:
    stem = proto_stem(series)
    series_enum = enum_stem(series)
    first = window["series_first"]
    last = window["series_last"]
    return (
        'syntax = "proto3";\n'
        "package %s_protocol;\n"
        "\n"
        "// %s 系列协议（②空壳）\n"
        "// 号抄 xyid_window series_first / series_last / relink_begin\n"
        "enum %s_XYID {\n"
        "    %s_NONE = 0;\n"
        "    %s_FIRST = %s; // 起始标记，不实际发送\n"
        "    %s_LAST = %s; // 结束标记，不实际发送\n"
        "}\n"
    ) % (stem, stem, series_enum, series_enum, series_enum, first, series_enum, last)


def emit_series_window(module_dir: Path, series: str, window: dict) -> str:
    out = module_dir / "protocol" / ("%s_protocol.proto" % proto_stem(series))
    text = format_series_window_shell(series, window)
    status = _write_if_empty_shell(out, text)
    return "%s %s" % (status, out.as_posix())


def series_proto_in_code_root(code_root: Path, series: str) -> Path | None:
    try:
        from profile_yaml import layout_path
    except Exception:  # noqa: BLE001
        return None
    series_dir = layout_path(code_root, "series_dir", series=series)
    if series_dir is None:
        return None
    p = series_dir / "common_game" / "protocol" / ("%s_protocol.proto" % proto_stem(series))
    return p if p.is_file() else None


def series_has_messages(path: Path | None) -> bool:
    if path is None or not path.is_file():
        return False
    return bool(re.search(r"(?m)^\s*message\s+\w+\s*\{", path.read_text(encoding="utf-8", errors="replace")))


def series_relink_landed(path: Path | None, relink_begin: int) -> bool:
    """脚手架把 Relink 放在普通段（如 1400）时不算已有系列。"""
    if not series_has_messages(path):
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    body = re.search(r"enum\s+\w*_XYID\s*\{(.*?)\n\}", text, re.S)
    if not body:
        return False
    vals = [int(v) for _, v in re.findall(r"(\w*RELINK\w*)\s*=\s*(\d+)", body.group(1))]
    return bool(vals) and min(vals) == relink_begin


def format_series_shell(series: str, window: dict, rows: list[dict]) -> str:
    stem = proto_stem(series)
    series_enum = enum_stem(series)
    first = window["series_first"]
    last = window["series_last"]
    relink_begin = window["relink_begin"]
    ordinary = [r for r in rows if r["layer"] == "series" and r["band"] == "ordinary"]
    relink = [r for r in rows if r["layer"] == "series" and r["band"] == "relink"]
    ordinary.sort(key=lambda r: r["xyid"])
    relink.sort(key=lambda r: r["xyid"])

    lines = [
        'syntax = "proto3";',
        "package %s_protocol;" % stem,
        "",
        "// %s 系列协议（②）" % stem,
        "// 号抄 xyid_window series_first / series_last / relink_begin",
        "enum %s_XYID {" % series_enum,
        "    %s_NONE = 0;" % series_enum,
        "    %s_FIRST = %s; // 起始标记，不实际发送" % (series_enum, first),
    ]
    for row in ordinary:
        note = (" // %s" % row["direction"]) if row["direction"] else ""
        lines.append("    %s = %s;%s" % (row["enum"], row["xyid"], note))
    if relink:
        lines.append("    // 重连段 relink_begin=%s" % relink_begin)
        for row in relink:
            note = (" // %s" % row["direction"]) if row["direction"] else ""
            lines.append("    %s = %s;%s" % (row["enum"], row["xyid"], note))
    lines.extend(
        [
            "    %s_LAST = %s; // 结束标记，不实际发送" % (series_enum, last),
            "}",
            "",
        ]
    )
    for row in ordinary + relink:
        lines.extend(_empty_message(row["name"], row["xyid"]))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _write_if_empty_shell(path: Path, text: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        old = path.read_text(encoding="utf-8")
        if has_payload(old):
            return "skip-payload"
    path.write_text(text, encoding="utf-8")
    return "wrote"


def emit_play(module_dir: Path, game: str, window: dict, extra: list[dict] | None = None) -> str:
    out = module_dir / "protocol" / ("%s_protocol.proto" % proto_stem(game))
    text = format_play_shell(game, window["play_first"], window["play_last"], extra)
    status = _write_if_empty_shell(out, text)
    return "%s %s" % (status, out.as_posix())


def emit_series(module_dir: Path, series: str, window: dict, rows: list[dict]) -> str:
    series_rows = [r for r in rows if r["layer"] == "series"]
    if not series_rows:
        raise ValueError("ROSTER_NO_SERIES: 名单没有 ② 行")
    out = module_dir / "protocol" / ("%s_protocol.proto" % proto_stem(series))
    text = format_series_shell(series, window, series_rows)
    status = _write_if_empty_shell(out, text)
    return "%s %s" % (status, out.as_posix())


def load_window(module_dir: Path) -> dict:
    path = module_dir / "runtime" / "xyid_window.md"
    if not path.is_file():
        raise FileNotFoundError("WINDOW_MISSING: %s" % path.as_posix())
    return parse_window_md(path.read_text(encoding="utf-8"))


def load_roster(module_dir: Path) -> list[dict]:
    path = module_dir / "runtime" / "proto_roster.md"
    if not path.is_file():
        raise FileNotFoundError("ROSTER_MISSING: %s" % path.as_posix())
    return parse_roster_md(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--module-dir", required=True)
    p.add_argument("--series", required=True)
    p.add_argument("--game", required=True)
    p.add_argument("--play-only", action="store_true")
    p.add_argument("--code-root", default="", help="系列已有实质协议时禁止再 emit 系列窗空壳")
    args = p.parse_args(argv)
    if not args.code_root:
        print("[WARN] 未传 --code-root：系列已有实质协议时仍会 emit 系列窗空壳，"
              "可能被 baseline 闸门判违规；existing 系列必须传 --code-root", flush=True)
    module_dir = Path(args.module_dir).resolve()
    try:
        window = load_window(module_dir)
        notes = [emit_play(module_dir, args.game, window)]
        existing = series_proto_in_code_root(Path(args.code_root).resolve(), args.series) if args.code_root else None
        series_existing = series_relink_landed(existing, int(window["relink_begin"]))
        if series_existing:
            notes.append("skip-series-existing %s" % existing.as_posix())
        else:
            notes.append(emit_series_window(module_dir, args.series, window))
        if not args.play_only and not series_existing:
            rows = load_roster(module_dir)
            validate_roster(rows, window)
            notes.append(emit_series(module_dir, args.series, window, rows))
            play_extra = [r for r in rows if r["layer"] == "play"]
            if play_extra:
                notes.append(emit_play(module_dir, args.game, window, play_extra))
    except (OSError, ValueError) as exc:
        print("[ERR] emit_proto_shell: %s" % exc, flush=True)
        return 2
    print("[OK] emit_proto_shell %s" % " | ".join(notes), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

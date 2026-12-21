# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-compute-proto-xyid
# @layer: tool
# @stage: da
# @profile: -
# @purpose: 从 common_protocol / simple 空壳 / 同窗系列 proto 算出 FIRST LAST Relink 窗
# @owners: template

"""Compute series/play XYID window. Agent copies numbers; does not invent FIRST/LAST.

Window source:
  1. code_root common_protocol.proto FIRST/LAST (required)
  2. series proto only if FIRST/LAST equal that window AND Relink XYIDs
     start at relink_begin and pack AND ordinary XYIDs pack from FIRST+1
     (keep next_ordinary)
  3. otherwise ignore drifted series proto (FIRST=2000, Relink at 1400,
     ordinary gaps) and use common
  4. play window = simple_protocol.proto FIRST/LAST if present, else 1936-2136
     (simple 空壳约定)；禁止 series LAST+1；与系列 LAST 之间允许空号
  next_ordinary 只扫顶层 *_XYID，不计入嵌套 MSGID.ID

Usage:
  py -3 tool-da-compute-proto-xyid.py \\
    --module-dir xtemp/<module>/2-arch \\
    --code-root <bundle.scaffold.code_root> \\
    --series <series> --game <game>
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_COMMON = next(
    (p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
     if (p / "xc" / "tools" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import file_path, layout_path  # noqa: E402

FIRST_RE = re.compile(r"\b(?:[A-Z0-9]+_FIRST|FIRST)\s*=\s*(\d+)\s*;")
LAST_RE = re.compile(r"\b(?:[A-Z0-9]+_LAST|LAST)\s*=\s*(\d+)\s*;")
ENUM_VAL_RE = re.compile(r"\b([A-Z][A-Z0-9_]*)\s*=\s*(\d+)\s*;")
XYID_ENUM_RE = re.compile(r"enum\s+\w+_XYID\s*\{([^}]*)\}", re.S)
RELINK_NAME_RE = re.compile(r"RELINK", re.I)
SIMPLE_PLAY_FIRST = 1936
SIMPLE_PLAY_LAST = 2136


def relink_xyid_begin(last: int) -> int:
    return ((last - 50) // 10) * 10


def parse_first_last(text: str) -> tuple[int, int] | None:
    first_m = FIRST_RE.search(text)
    last_m = LAST_RE.search(text)
    if not first_m or not last_m:
        return None
    return int(first_m.group(1)), int(last_m.group(1))


def series_dir(code_root: Path, series: str) -> Path:
    return layout_path(code_root, "series_dir", series=series) or (code_root / "src")


def game_dir(code_root: Path, series: str, game: str) -> Path:
    return layout_path(code_root, "game_dir", series=series, game=game) or (code_root / "src")


def find_common_protocol(code_root: Path) -> Path:
    profile_proto = file_path(code_root, "common_proto")
    if profile_proto and profile_proto.is_file():
        return profile_proto
    preferred = (
        series_dir(code_root, "simple")
        / "common_game"
        / "protocol"
        / "common_protocol.proto"
    )
    if preferred.is_file():
        return preferred
    hits = sorted(code_root.glob("**/common_protocol.proto"))
    if hits:
        return hits[0]
    raise FileNotFoundError(
        "COMMON_PROTOCOL_MISSING: %s 下没有 common_protocol.proto / gm_protocol.proto / base_protocol.proto" % code_root
    )


def find_simple_protocol(code_root: Path) -> Path | None:
    preferred = (
        game_dir(code_root, "simple", "simple")
        / "protocol"
        / "simple_protocol.proto"
    )
    if preferred.is_file():
        return preferred
    hits = sorted(code_root.glob("**/simple_protocol.proto"))
    return hits[0] if hits else None


def play_window(code_root: Path) -> tuple[int, int, str]:
    simple = find_simple_protocol(code_root)
    if simple:
        parsed = parse_first_last(simple.read_text(encoding="utf-8"))
        if parsed:
            return parsed[0], parsed[1], "simple_protocol"
    return SIMPLE_PLAY_FIRST, SIMPLE_PLAY_LAST, "simple_shell"


def series_proto_path(code_root: Path, series: str) -> Path:
    series = series.strip().lower().removeprefix("game_")
    return (
        series_dir(code_root, series)
        / "common_game"
        / "protocol"
        / ("%s_protocol.proto" % series)
    )


def xyid_enum_vals(text: str) -> list[tuple[str, int]]:
    """Top-level *_XYID only; nested MSGID.ID is not an XYID occupancy."""
    body = XYID_ENUM_RE.search(text)
    if not body:
        return []
    return [(name, int(val_s)) for name, val_s in ENUM_VAL_RE.findall(body.group(1))]


def series_relink_ok(text: str, first: int, last: int) -> bool:
    """Reusable only if Relink pack from relink_begin and ordinary pack
    from FIRST+1. Relink at common 1400 or ordinary gaps count as not landed."""
    begin = relink_xyid_begin(last)
    vals = xyid_enum_vals(text)
    relink_vals = sorted(v for n, v in vals if RELINK_NAME_RE.search(n))
    if relink_vals:
        if relink_vals[0] != begin:
            return False
        expect_relink = list(range(relink_vals[0], relink_vals[0] + len(relink_vals)))
        if relink_vals != expect_relink:
            return False
        if relink_vals[-1] >= last:
            return False
    ordinary = sorted(
        v
        for n, v in vals
        if not n.endswith("_FIRST")
        and n != "FIRST"
        and not n.endswith("_LAST")
        and n != "LAST"
        and not RELINK_NAME_RE.search(n)
        and first < v < last
    )
    before = [v for v in ordinary if v < begin]
    after = [v for v in ordinary if v >= begin]
    if after:
        return False
    expect_ord = list(range(first + 1, first + 1 + len(before)))
    return before == expect_ord


def next_ordinary(text: str, first: int, last: int) -> int:
    """新普通消息起点：接现网已占最大号之后（含已落 Relink 占用的号），禁止回填。"""
    begin = relink_xyid_begin(last)
    used = [
        v
        for n, v in xyid_enum_vals(text)
        if not n.endswith("_FIRST")
        and n != "FIRST"
        and not n.endswith("_LAST")
        and n != "LAST"
        and first < v < begin
    ]
    if not used:
        return first + 1
    return max(used) + 1


def compute_window(code_root: Path, series: str) -> dict:
    common = find_common_protocol(code_root)
    parsed = parse_first_last(common.read_text(encoding="utf-8"))
    if not parsed:
        raise ValueError("COMMON_PROTOCOL_NO_WINDOW: %s 缺少 FIRST/LAST" % common)
    first, last = parsed
    source = "common_protocol"
    nxt = first + 1
    series_state = "new"
    series_fp = series_proto_path(code_root, series)
    if series_fp.is_file():
        series_text = series_fp.read_text(encoding="utf-8")
        series_parsed = parse_first_last(series_text)
        if series_parsed == (first, last) and series_relink_ok(series_text, first, last):
            series_state = "existing"
            # 已有消息按复用处理：新号接现网最大普通号之后，禁止回填已占号
            nxt = next_ordinary(series_text, first, last)
            source = "series"
    play_first, play_last, play_source = play_window(code_root)
    return {
        "series_first": first,
        "series_last": last,
        "relink_begin": relink_xyid_begin(last),
        "next_ordinary": nxt,
        "play_first": play_first,
        "play_last": play_last,
        "play_relink_begin": relink_xyid_begin(play_last),
        "series_state": series_state,
        "window_source": source,
        "play_source": play_source,
        "common_path": common.as_posix(),
    }


def format_window_md(window: dict) -> str:
    return (
        "# XYID 窗\n\n"
        "开号脚本产出。写 proto **只抄表内数字**，禁止另开段、禁止手改本表号。\n\n"
        "| 键 | 值 | 用法 |\n"
        "| --- | --- | --- |\n"
        "| series_first | {series_first} | ② `FIRST` |\n"
        "| series_last | {series_last} | ② `LAST` |\n"
        "| relink_begin | {relink_begin} | ② Relink 段起点 |\n"
        "| next_ordinary | {next_ordinary} | ② 下一只普通消息；配置袋优先占 FIRST+1 |\n"
        "| play_first | {play_first} | ③ 空壳 `FIRST`（认 simple 窗，不是系列 LAST+1；与 LAST 之间允许空号） |\n"
        "| play_last | {play_last} | ③ 空壳 `LAST` |\n"
        "| play_relink_begin | {play_relink_begin} | ③ 玩法独有 Relink 段起点（< play_last） |\n"
        "| series_state | {series_state} | existing=系列已落实质协议（只复用）/ new=系列首建 |\n"
        "| window_source | {window_source} | common_protocol / series（同窗、Relink 从 relink_begin、普通从 FIRST+1 挤满才沿用） |\n"
        "| play_source | {play_source} | simple_protocol / simple_shell |\n"
    ).format(**window)


def apply_ownership(module_dir: Path, window: dict) -> dict:
    """归属以概要第一步的 code_ownership.yaml 为准，不按 proto 里有没有 message 重判。"""
    path = module_dir / "runtime" / "code_ownership.yaml"
    if not path.is_file():
        return window
    match = re.search(r"(?m)^series_state:\s*(\w+)\s*$", path.read_text(encoding="utf-8"))
    if not match or match.group(1) not in ("new", "existing"):
        return window
    window = dict(window)
    window["series_state"] = match.group(1)
    window["window_source"] = "code_ownership"
    return window


def write_window(module_dir: Path, window: dict) -> Path:
    runtime = module_dir / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    out = runtime / "xyid_window.md"
    out.write_text(format_window_md(window), encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--module-dir", required=True)
    p.add_argument("--code-root", required=True)
    p.add_argument("--series", required=True)
    p.add_argument("--game", default="")
    args = p.parse_args(argv)
    try:
        module_dir = Path(args.module_dir).resolve()
        window = apply_ownership(module_dir, compute_window(Path(args.code_root).resolve(), args.series))
        out = write_window(module_dir, window)
    except (OSError, ValueError) as exc:
        print("[ERR] compute_proto_xyid: %s" % exc, flush=True)
        return 2
    print(
        "[OK] xyid window series=%s-%s relink=%s play=%s-%s source=%s -> %s"
        % (
            window["series_first"],
            window["series_last"],
            window["relink_begin"],
            window["play_first"],
            window["play_last"],
            window["window_source"],
            out.as_posix(),
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

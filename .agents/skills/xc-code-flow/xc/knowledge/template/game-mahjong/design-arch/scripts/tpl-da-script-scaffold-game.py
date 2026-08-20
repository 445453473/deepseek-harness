# @xc.asset id: tpl-da-script-scaffold-game
# @layer: tpl
# @stage: da
# @profile: game-mahjong
# @purpose: tpl-da-script-scaffold-game
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""game-mahjong 空工程脚手架规则（仅规则；执行引擎在 tools）。

规则：
  - 新系列：整棵 `src/game_simple` → `src/game_<series>`，
    `simple_server` → `<game>_server`，并改写 proto/包名/包含路径。
  - 已有系列：仅拷贝 `simple_server` → `src/game_<series>/<game>_server`。
  - 脚手架会带上模板 `version/10000.cpp`。**真实 game_id 的 `version/<id>.cpp`
    落地后必须删除该占位文件**（`simple_server` 的 10000 是正式 id，保留）。
    闸门：`PLACEHOLDER_VERSION_10000` / `G8_PLACEHOLDER_VERSION_10000`。
  - series / game / mode 无法唯一确定时，由设计 Agent 向用户确认后再调用本入口，
    禁止脚本或 Agent 猜测命名与分类（见 design-arch rules「空工程确认」）。
  - **本脚本不改 CMakeLists.txt**。新系列须在脚手架后按 `fw-mah-cmake-short` /
    design-arch rules「CMake 工程接入」改 code_root CMake（扫描目录 +
    common_game 源收集 + add_game_targets），否则 REGISTERED_GAMES 为空。

由通用入口调用：
  py -3 .xflow/xc/tools/design-arch/tool-da-scaffold-game.py --profile game-mahjong ...
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import List

# tools/common on path when loaded by tools; also allow direct import
_REPO_CANDIDATES = list(Path(__file__).resolve().parents)
for _p in _REPO_CANDIDATES:
    for _common in (_p / "tools" / "common", _p / ".xflow" / "xc" / "tools" / "common"):
        if (_common / "bootstrap.py").is_file():
            if str(_common) not in sys.path:
                sys.path.insert(0, str(_common))
            break
    else:
        continue
    break

from scaffold_engine import ScaffoldJob  # noqa: E402


def normalize_series(s: str) -> str:
    s = s.strip().lower()
    return s[5:] if s.startswith("game_") else s


def normalize_game(s: str) -> str:
    s = s.strip().lower()
    if s.endswith("_server"):
        s = s[: -len("_server")]
    return s.replace("-", "").replace(" ", "")


def abbreviate_from_module(module: str, series: str | None = None) -> str:
    """Module → 候选 game 短名（参考用；系列已占短码时优先 std，勿叠床）。

    - 禁止 module.lower() 长连写（hangzhoumahjong）
    - 若传入 series 且候选名过长或与 series 语义重叠 → 返回 ``std``
      （多玩法变体由用户/registry 指定，不在此猜）
    """
    s = module.strip()
    s = re.sub(r"Mahjong$", "mj", s, flags=re.I)
    s = re.sub(r"[^A-Za-z0-9]", "", s)
    cand = s.lower()
    ser = (series or "").strip().lower().removeprefix("game_")
    if ser:
        # 系列已表达品类/地域时，玩法默认 std，避免 hangzhoumj 叠在 hzmj 下
        if len(cand) > 6 or ser[:2] in cand or cand.startswith(ser) or ser.startswith(
            cand[:2]
        ):
            return "std"
    return cand or "std"


def resolve_mode(code_root: Path, series: str, mode: str) -> str:
    if mode in ("new", "existing"):
        return mode
    series_dir = code_root / "src" / ("game_%s" % series)
    if series_dir.is_dir() and any(series_dir.iterdir()):
        return "existing"
    return "new"


def validate_source(code_root: Path) -> None:
    src = code_root / "src" / "game_simple"
    if not src.is_dir():
        raise FileNotFoundError("game_simple not found under %s" % code_root)


def _series_token(series: str) -> str:
    return series.upper()


def _game_token(game: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "", game).upper()


def _replacements(series: str, game: str) -> list[tuple[str, str]]:
    st = _series_token(series)
    gt = _game_token(game)
    series_proto = "%s_protocol" % series
    game_proto = "%s_protocol" % game
    game_server = "%s_server" % game
    game_dir = "game_%s" % series
    return [
        (
            "game_simple/common_game/protocol/common_protocol",
            "%s/common_game/protocol/%s" % (game_dir, series_proto),
        ),
        (
            "game_simple/simple_server/protocol/simple_protocol",
            "%s/%s/protocol/%s" % (game_dir, game_server, game_proto),
        ),
        ("game_simple/simple_server", "%s/%s" % (game_dir, game_server)),
        ("game_simple/common_game", "%s/common_game" % game_dir),
        ("game_simple", game_dir),
        ("simple_server", game_server),
        ("simple_protocol", game_proto),
        ("common_protocol", series_proto),
        ("SIMPLE_XYID", "%s_XYID" % gt),
        ("SIMPLE_FIRST", "%s_FIRST" % gt),
        ("SIMPLE_LAST", "%s_LAST" % gt),
        ("SIMPLE_NONE", "%s_NONE" % gt),
        ("COMMON_XYID", "%s_XYID" % st),
        ("COMMON_RELINK", "%s_RELINK" % st),
        ("COMMON_FIRST", "%s_FIRST" % st),
        ("COMMON_LAST", "%s_LAST" % st),
        ("COMMON_NONE", "%s_NONE" % st),
        ("simple 玩法", "%s 玩法" % game),
        ("simple 协议", "%s 协议" % game),
    ]


def _path_renames(series: str, game: str) -> dict[str, str]:
    return {
        "simple_server": "%s_server" % game,
        "common_protocol.proto": "%s_protocol.proto" % series,
        "simple_protocol.proto": "%s_protocol.proto" % game,
    }


def _filename_prefix_renames(series: str, game: str) -> list[tuple[str, str]]:
    return [
        ("common_protocol.", "%s_protocol." % series),
        ("simple_protocol.", "%s_protocol." % game),
    ]


# 新系列 proto 无线上包袱：剥掉 common 模板遗留的 reserved // was Clock|HuanEnd…
_STRIP_RESERVED_WAS = (
    r"^[ \t]*reserved\s+[\d,\s]+;\s*//\s*was[^\n]*\n?",
    "",
)


def build_scaffold_jobs(
    code_root: Path,
    series: str,
    game: str,
    mode: str,
    *,
    force: bool = False,
) -> List[ScaffoldJob]:
    """Return jobs for the common engine. ``mode`` must already be new|existing."""
    series = normalize_series(series)
    game = normalize_game(game)
    reps = _replacements(series, game)
    path_renames = _path_renames(series, game)
    prefix_renames = _filename_prefix_renames(series, game)
    regex_reps = [_STRIP_RESERVED_WAS]

    if mode == "new":
        dest = code_root / "src" / ("game_%s" % series)
        if dest.exists() and any(dest.iterdir()) and not force:
            raise FileExistsError(
                "series dir already exists: %s (use --mode existing or --force)"
                % dest.as_posix()
            )
        return [
            ScaffoldJob(
                src=code_root / "src" / "game_simple",
                dest=dest,
                text_replacements=reps,
                text_regex_replacements=regex_reps,
                path_renames=path_renames,
                filename_prefix_renames=prefix_renames,
                label="MODE=new series=%s game=%s" % (series, game),
            )
        ]

    if mode == "existing":
        series_dir = code_root / "src" / ("game_%s" % series)
        if not series_dir.is_dir():
            raise FileNotFoundError(
                "series missing: %s — use --mode new" % series_dir.as_posix()
            )
        dest = series_dir / ("%s_server" % game)
        if dest.exists() and any(dest.iterdir()) and not force:
            raise FileExistsError(
                "game server exists: %s (use --force)" % dest.as_posix()
            )
        return [
            ScaffoldJob(
                src=code_root / "src" / "game_simple" / "simple_server",
                dest=dest,
                text_replacements=reps,
                text_regex_replacements=regex_reps,
                path_renames=path_renames,
                filename_prefix_renames=prefix_renames,
                label="MODE=existing series=%s game=%s" % (series, game),
            )
        ]

    raise ValueError("mode must be new|existing, got %r" % mode)


# 禁止把完整 CLI 放在 knowledge；调试可转调 tools
if __name__ == "__main__":
    print(
        "[ERR] run via tools:\n"
        "  py -3 .xflow/xc/tools/design-arch/tool-da-scaffold-game.py --profile game-mahjong …",
        flush=True,
    )
    raise SystemExit(2)

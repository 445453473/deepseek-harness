# @xc.asset id: tpl-da-script-scaffold-game
# @layer: tpl
# @stage: da
# @profile: -
# @purpose: tpl-da-script-scaffold-game
# @owners: template

# -*- coding: utf-8 -*-
"""<profile> 空工程脚手架规则（仅规则；执行引擎在 tools）。

规则：
  - 新系列：整棵 `src/game_simple` → `src/game_<series>`，
    `simple_server` → `<game>_server`，并改写 proto/包名/包含路径。
  - 已有系列：仅拷贝 `simple_server` → `src/game_<series>/<game>_server`。
  - 脚手架会带上模板 `version/10000.cpp`。**真实 game_id 的 `version/<id>.cpp`
    落地后必须删除该占位文件**（`simple_server` 的 10000 是正式 id，保留）。
    闸门：`PLACEHOLDER_VERSION_10000` / `G8_PLACEHOLDER_VERSION_10000`。
  - series / game 无法唯一确定时，由设计 Agent 向用户确认后再调用本入口；
    mode 由 `resolve_mode()`（或 `tools/design-arch/tool-da-resolve-scaffold-mode.py`）
    按 code_root 下 `src/game_<series>` 是否已存在自动判定，不问用户；
    禁止脚本或 Agent 猜测 series/game 命名（见 extract-spec「空工程确认」）。
  - **本脚本不改 CMakeLists.txt**。新系列须在脚手架后按 `fw-mah-cmake-short` /
    extract-spec「CMake 工程接入」改 code_root CMake（扫描目录 +
    common_game 源收集 + add_game_targets），否则 REGISTERED_GAMES 为空。

由 2-design-arch-scaffold-skill 调用：
  py -3 skills/2-design-arch/2-design-arch-scaffold-skill/scripts/tool-da-scaffold-server.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import List

# tools/common on path when loaded by tools; also allow direct import
_REPO_CANDIDATES = list(Path(__file__).resolve().parents)
for _p in _REPO_CANDIDATES:
    _common = _p / "xc" / "tools" / "common"
    if _common.is_dir():
        if str(_common) not in sys.path:
            sys.path.insert(0, str(_common))
        break

from scaffold_engine import ScaffoldJob  # noqa: E402
from profile_yaml import layout_path  # noqa: E402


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

    - 禁止 module.lower() 长连写（<module>）
    - 若传入 series 且候选名过长或与 series 语义重叠 → 返回 ``std``
      （多玩法变体由用户/registry 指定，不在此猜）
    """
    s = module.strip()
    s = re.sub(r"[^A-Za-z0-9]", "", s)
    cand = s.lower()
    ser = (series or "").strip().lower().removeprefix("game_")
    if ser:
        # 系列已表达品类/地域时，玩法默认 std，避免玩法名叠在系列缩写上
        if len(cand) > 6 or ser[:2] in cand or cand.startswith(ser) or ser.startswith(
            cand[:2]
        ):
            return "std"
    return cand or "std"


def resolve_mode(code_root: Path, series: str, mode: str) -> str:
    if mode in ("new", "existing"):
        return mode
    series_dir = layout_path(code_root, "series_dir", series=series)
    if series_dir is None:
        series_dir = code_root / "src" / ("game_%s" % series)
    if series_dir.is_dir() and any(series_dir.iterdir()):
        return "existing"
    return "new"


def validate_source(code_root: Path) -> None:
    src = code_root / "src" / "game_simple"
    if not src.is_dir():
        raise FileNotFoundError("game_simple not found under %s" % code_root)


_VERSION_TEMPLATE = '''// 逻辑版本号
#define CURRENT_VER "%(id)s"
extern "C" {
const char* kGameLogicVersion = "%(id)s," CURRENT_VER;
const char* kCurrentInterfaceVersion = CURRENT_VER;
const char* kUploadUrl = "";
const char* kUploadBranch = "release";
}
#undef CURRENT_VER
'''


def rewrite_placeholder_version(
    game_server_dir: Path, game_id: str, dry_run: bool = False
) -> List[str]:
    """把模板 version/10000.cpp 落成 version/<game_id>.cpp（缺则补，占位删除）。

    工程生成器按 version/*.cpp 识别 GameID，缺文件会让 vs 工程登记空文件、
    编译期报 C1083；本函数保证脚手架产物与工程期望同源。
    """
    version_dir = Path(game_server_dir) / "version"
    placeholder = version_dir / "10000.cpp"
    target = version_dir / ("%s.cpp" % game_id)
    logs: List[str] = []
    if target.is_file():
        logs.append("[SKIP] version exists: %s" % target.as_posix())
        return logs
    if dry_run:
        logs.append("[DRY] version -> %s" % target.as_posix())
        return logs
    if not version_dir.is_dir():
        version_dir.mkdir(parents=True, exist_ok=True)
    if placeholder.is_file():
        text = placeholder.read_text(encoding="utf-8-sig", errors="replace")
        text = re.sub(r"\b10000\b", str(game_id), text)
        target.write_text(text, encoding="utf-8")
        if str(game_id) != "10000":
            placeholder.unlink()
        logs.append("[OK] version migrated %s -> %s" % (placeholder.name, target.name))
    else:
        target.write_text(_VERSION_TEMPLATE % {"id": game_id}, encoding="utf-8")
        logs.append("[OK] version created %s" % target.as_posix())
    logs.extend(_clean_placeholder_versions(version_dir, game_id, dry_run=dry_run))
    return logs


def _clean_placeholder_versions(version_dir: Path, game_id: str, dry_run: bool = False) -> List[str]:
    """删除与 game_simple 模板同内容的非 <game_id> 版本文件。

    模板默认版本文件不一定叫 10000.cpp（当前 simple 默认是 42296.cpp）；
    脚手架整目录复制后必须按内容识别并清理，避免 CMake 取首个 version/*.cpp
    时误报旧 GameID。
    """
    logs: List[str] = []
    game_server_dir = Path(version_dir).parent
    code_root = game_server_dir.parents[2]
    simple_version_dir = code_root / "src" / "game_simple" / "simple_server" / "version"
    if not simple_version_dir.is_dir():
        return logs

    def norm(path: Path) -> str:
        return path.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")

    template_texts = {norm(p) for p in simple_version_dir.glob("*.cpp")}
    for path in sorted(Path(version_dir).glob("*.cpp")):
        if path.stem == str(game_id):
            continue
        if norm(path) not in template_texts:
            continue
        if dry_run:
            logs.append("[DRY] version clean %s" % path.as_posix())
            continue
        path.unlink()
        logs.append("[OK] version cleaned placeholder %s" % path.name)
    return logs


def _series_token(series: str) -> str:
    return series.upper()


def _game_token(game: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]", "", game).upper()


def _render(value: str, ctx: dict[str, str]) -> str:
    out = str(value)
    for key, val in ctx.items():
        out = out.replace("{%s}" % key, val)
    return out


def _cfg_stems(cfg: dict, key: str) -> list[str]:
    stem = str(cfg.get(key) or "").strip()
    return [stem] if stem else []


def _rename_ctx(series: str, game: str, game_server: str, game_dir: str) -> dict[str, str]:
    return {
        "series": series,
        "game": game,
        "game_server": game_server,
        "game_dir": game_dir,
        "SERIES": _series_token(series),
        "GAME": _game_token(game),
    }


def _extra_text(cfg: dict, ctx: dict[str, str]) -> list[tuple[str, str]]:
    """家族 yaml 追加的文本替换（标识符前缀等）；引擎不写死玩法命名。"""
    return [(_render(a, ctx), _render(b, ctx)) for a, b in (cfg.get("text") or [])]


def _replacements(
    code_root: Path, cfg: dict, ctx: dict[str, str]
) -> list[tuple[str, str]]:
    series_protos = _cfg_stems(cfg, "series_proto")
    game_protos = _cfg_stems(cfg, "game_proto")
    reps: list[tuple[str, str]] = []
    for stem in series_protos:
        reps.append(
            ("game_simple/common_game/protocol/%s" % stem,
             "{game_dir}/common_game/protocol/{series}_protocol")
        )
    for stem in game_protos:
        reps.append(
            ("game_simple/simple_server/protocol/%s" % stem,
             "{game_dir}/{game_server}/protocol/{game}_protocol")
        )
    reps += [
        ("game_simple/simple_server", "{game_dir}/{game_server}"),
        ("game_simple/common_game", "{game_dir}/common_game"),
        ("game_simple", "{game_dir}"),
        ("simple_server", "{game_server}"),
    ]
    for stem in series_protos:
        reps.append((stem, "{series}_protocol"))
    for stem in game_protos:
        reps.append((stem, "{game}_protocol"))
    reps += _extra_text(cfg, ctx)
    return [(_render(a, ctx), _render(b, ctx)) for a, b in reps]


def _path_renames(
    code_root: Path, cfg: dict, ctx: dict[str, str]
) -> dict[str, str]:
    del code_root
    out = {"simple_server": ctx["game_server"]}
    for stem in _cfg_stems(cfg, "series_proto"):
        out["%s.proto" % stem] = "%s_protocol.proto" % ctx["series"]
    for stem in _cfg_stems(cfg, "game_proto"):
        out["%s.proto" % stem] = "%s_protocol.proto" % ctx["game"]
    for old, new in (cfg.get("file_names") or {}).items():
        out[_render(old, ctx)] = _render(new, ctx)
    return out


def _filename_prefix_renames(
    code_root: Path, cfg: dict, ctx: dict[str, str]
) -> list[tuple[str, str]]:
    del code_root
    out: list[tuple[str, str]] = []
    for stem in _cfg_stems(cfg, "series_proto"):
        out.append(("%s." % stem, "%s_protocol." % ctx["series"]))
    for stem in _cfg_stems(cfg, "game_proto"):
        out.append(("%s." % stem, "%s_protocol." % ctx["game"]))
    out += [(_render(a, ctx), _render(b, ctx)) for a, b in (cfg.get("file_prefixes") or [])]
    return out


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
    game_id: str | None = None,
    rename: dict | None = None,
) -> List[ScaffoldJob]:
    """Return jobs for the common engine. ``mode`` must already be new|existing."""
    series = normalize_series(series)
    game = normalize_game(game)
    series_path = layout_path(code_root, "series_dir", series=series)
    if series_path is None:
        series_path = code_root / "src" / ("game_%s" % series)
    game_path = layout_path(code_root, "game_dir", series=series, game=game)
    if game_path is None:
        game_path = series_path / ("%s_server" % game)
    game_server = game_path.name
    gdir = series_path.name
    cfg = rename or {}
    if not cfg.get("text"):
        print(
            "[WARN] scaffold.rename.text 未配置：只改路径/包含，标识符前缀不改",
            flush=True,
        )
    ctx = _rename_ctx(series, game, game_server, gdir)
    reps = _replacements(code_root, cfg, ctx)
    path_renames = _path_renames(code_root, cfg, ctx)
    prefix_renames = _filename_prefix_renames(code_root, cfg, ctx)
    regex_reps = [_STRIP_RESERVED_WAS]
    # 系列头必须全限定：裸短名会命中兄弟系列同名头，占住 include guard。
    regex_reps += [
        (
            r'#include\s+"(?:com_game/|\.\./)?(comm(?:on)?_game_com_base\.h)"',
            '#include "{game_dir}/common_game/com_game/\\1"',
        ),
        (
            r'#include\s+"(?:\.\./)?(comm(?:on)?_game_(?:server_data|server_config|context|algorithm|define|logic|init|fan_type)\.h)"',
            '#include "{game_dir}/common_game/\\1"',
        ),
        (
            r'#include\s+"common_game/(comm(?:on)?_game_(?:server_data|server_config|context|algorithm|define|logic|init|fan_type)\.h)"',
            '#include "{game_dir}/common_game/\\1"',
        ),
        (
            r"^(#(?:ifndef|define)\s+)(_?(?:COMM(?:ON)?_GAME)_[A-Z0-9_]+_H_?)\s*$",
            r"\g<1>{SERIES}_\g<2>",
        ),
    ]
    regex_reps += [
        (_render(a, ctx), _render(b, ctx)) for a, b in (cfg.get("regexes") or [])
    ]
    regex_reps = [(a, _render(b, ctx)) for a, b in regex_reps]

    if mode == "new":
        dest = series_path
        # 硬卡：已有系列 common 以现场为准，模板不得覆盖（即使 --force）。
        existing_common = dest / "common_game"
        if existing_common.is_dir() and any(existing_common.iterdir()):
            raise FileExistsError(
                "common_game already exists and must not be overwritten: %s "
                "(现有 common 为准；已有系列请用 --mode existing)" % existing_common.as_posix()
            )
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
        series_dir = series_path
        if not series_dir.is_dir():
            raise FileNotFoundError(
                "series missing: %s — use --mode new" % series_dir.as_posix()
            )
        dest = game_path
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
        "  py -3 xc/tools/design-arch/tool-da-scaffold-game.py --profile <profile> …",
        flush=True,
    )
    raise SystemExit(2)

# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-check-profile-boundary
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-check-profile-boundary
# @owners: tools

"""静态自检：`tools/**/*.py`（`common/` 除外）是否混入了游戏/活动专属硬编码。

治理约束见 `AGENTS.md` §3.8——`tools/` 只允许参数解析、profile 路径解析
（`bootstrap.profile_scripts_dir`/`template_dir`）、`bundle.yaml` 声明式配置的读取
与转发、subprocess 调度；具体游戏模块名/系列默认值/正则业务判断必须迁到
`knowledge/template/<profile>/<stage>/scripts/tpl-*.py`。

规则：
  A) LEAK      —— 命中黑名单关键词（游戏名/系列短名/麻将术语等）→ 阻断（exit!=0）。
  B) SUSPECT_FULL_IMPL —— 文件行数超阈值但看不到 launcher 特征
     （`runpy.run_path` / `profile_scripts_dir` / `run_bundle_gates` / `@xc.role: generic-engine`）
     → 仅警告，不阻断。通用引擎（备份/清产物/改 phase）人工 review 后打 generic-engine 标记。

不接入任何 command.md 的硬闸门流程（AGENTS.md §3.8）：改 tools/ 前建议手动跑一次。

用法:
  py -3 .xflow/xc/tools/tool-common-check-profile-boundary.py
  py -3 .xflow/xc/tools/tool-common-check-profile-boundary.py --tools-dir .xflow/xc/tools --max-lines 80
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_COMMON = HERE / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import repo_root as _repo_root  # noqa: E402

REPO_ROOT = _repo_root()

# 可维护词表：具体游戏名 / 系列短名 / 麻将术语字面量。
# 只匹配"专属字面量"，不匹配通用词（如 "game"/"module"/"series" 本身允许出现，
# 因为它们是通用参数名，不是某个具体游戏的名字）。
# 大小写不敏感：游戏名 / 系列短名。
_BLACKLIST_CI = [
    r"mahjong",
    r"麻将",
    r"hzmj",
    r"gzmj",
    r"scmj",
    r"xuezhan",
    r"hangzhou",
    r"guizhou",
    r"sichuan",
    r"game[_-]simple",
    r"activity[_-]go",
    r"mah_frame",
    r"mahjong_server",
    r"common_game",
]
# 大小写敏感：Pascal 标识；禁止把 YAML 字段 fantype 误判成 FanType。
_BLACKLIST_CS = [
    r"M-step",
    r"M-context",
    r"M-flow",
    r"M-algorithm",
    r"FanType",
]
_BLACKLIST_CI_RE = re.compile("|".join(_BLACKLIST_CI), re.IGNORECASE)
_BLACKLIST_CS_RE = re.compile("|".join(_BLACKLIST_CS))

# launcher / 已人工 review 的通用引擎：不是该迁到 template 的业务实现。
_LAUNCHER_MARKERS = (
    "runpy.run_path",
    "profile_scripts_dir",
    "run_bundle_gates",
    "template_dir(",
    "@xc.role: generic-engine",
)

_EXCLUDE_DIR_NAMES = {"common"}
_DEFAULT_MAX_LINES = 80

# 非"0-6 阶段流水线"工具（脚手架初始化 / 构建 / poco 自动化桥），本治理规则（AGENTS.md §3.8）
# 针对的是 `tools/<stage>/tool-*.py` 这条 launcher+bundle.yaml 驱动的 codegen 流水线；
# 这几个目录/脚本服务于完全不同的场景（选仓库/建工程/驱动客户端 UI），天然需要枚举具体
# 游戏名（如给用户选 profile），不算本轮收敛范围内的"业务判断硬编码进 launcher"。
_EXCLUDE_DIR_PREFIXES = {"build", "poco", "bundle"}
_EXCLUDE_FILE_NAMES = {
    "init_xcodedev.py",  # 项目初始化脚手架：需要列出可选 profile 供用户选择，非隐藏判断
    Path(__file__).name,  # 本文件自身的黑名单词表常量会自我命中，不是"leak"
}

# YAML 字段 fantype 不再命中 FanType 后，此项关账清单为空。
# 新文件不得往这里加业务字面量例外。
KNOWN_LEGACY_EXCEPTIONS: dict[str, str] = {}


def _iter_target_files(tools_dir: Path):
    for path in sorted(tools_dir.rglob("*.py")):
        rel = path.relative_to(tools_dir)
        if not rel.parts:
            continue
        if rel.parts[0] in _EXCLUDE_DIR_NAMES or rel.parts[0] in _EXCLUDE_DIR_PREFIXES:
            continue
        if path.name in _EXCLUDE_FILE_NAMES:
            continue
        if path.name.startswith("test_"):
            continue
        yield path


_TRIPLE_QUOTE_RE = re.compile(r"\"\"\"|'''")


def _scan_leaks(path: Path, text: str) -> list[tuple[int, str, str]]:
    """按行扫描；跳过纯 `#` 注释行与三引号 docstring 块内的行（示例/Usage 说明，非运行时字面量）。

    简化的按行三引号状态机——不追求 100% 精确的 tokenize，足够覆盖本仓库的实际排版
    （docstring 独占多行、代码里罕见跨行三引号字符串）。
    """
    hits: list[tuple[int, str, str]] = []
    in_docstring = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        quote_count = len(_TRIPLE_QUOTE_RE.findall(line))
        started_inside = in_docstring
        if quote_count % 2 == 1:
            in_docstring = not in_docstring
        # 本行任一部分处于 docstring 内（起始/结束行本身通常是示例文本，一并跳过）
        if started_inside or in_docstring:
            continue
        if stripped.startswith("#"):
            continue
        m = _BLACKLIST_CI_RE.search(line) or _BLACKLIST_CS_RE.search(line)
        if m:
            hits.append((lineno, m.group(0), stripped[:160]))
    return hits


def _looks_like_launcher(text: str) -> bool:
    return any(marker in text for marker in _LAUNCHER_MARKERS)


def run_check(tools_dir: Path, max_lines: int, verbose: bool = True) -> int:
    leaks: list[tuple[Path, int, str, str]] = []
    legacy_leaks: list[tuple[Path, int, str, str]] = []
    suspects: list[tuple[Path, int]] = []
    all_files = list(_iter_target_files(tools_dir))

    for path in all_files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as e:  # pragma: no cover
            if verbose:
                print("[WARN] 无法读取 %s: %s" % (path, e), flush=True)
            continue

        rel_posix = path.relative_to(tools_dir).as_posix()
        bucket = legacy_leaks if rel_posix in KNOWN_LEGACY_EXCEPTIONS else leaks
        for lineno, kw, line in _scan_leaks(path, text):
            bucket.append((path, lineno, kw, line))

        n_lines = text.count("\n") + 1
        if n_lines > max_lines and not _looks_like_launcher(text):
            suspects.append((path, n_lines))

    if verbose:
        print(
            "[profile-boundary] 扫描 %s（排除 %s / %s），共 %d 个文件"
            % (
                tools_dir.as_posix(),
                sorted(_EXCLUDE_DIR_NAMES | _EXCLUDE_DIR_PREFIXES),
                sorted(_EXCLUDE_FILE_NAMES),
                len(all_files),
            ),
            flush=True,
        )
        for path, lineno, kw, line in leaks:
            print(
                "[LEAK] %s:%d 命中 %r :: %s"
                % (path.relative_to(REPO_ROOT).as_posix(), lineno, kw, line),
                flush=True,
            )
        for path, lineno, kw, line in legacy_leaks:
            print(
                "[LEAK_LEGACY] %s:%d 命中 %r（KNOWN_LEGACY_EXCEPTIONS，仅警告不阻断）:: %s"
                % (path.relative_to(REPO_ROOT).as_posix(), lineno, kw, line),
                flush=True,
            )
        for path, n_lines in suspects:
            print(
                "[SUSPECT_FULL_IMPL] %s (%d 行，无 launcher 特征——人工 review 是否该迁移)"
                % (path.relative_to(REPO_ROOT).as_posix(), n_lines),
                flush=True,
            )
        print(
            "[profile-boundary] LEAK=%d LEAK_LEGACY=%d SUSPECT_FULL_IMPL=%d"
            % (len(leaks), len(legacy_leaks), len(suspects)),
            flush=True,
        )

    return 2 if leaks else 0


def _parse_cli(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--tools-dir",
        default=str(HERE),
        help="默认 .xflow/xc/tools（本脚本所在目录）",
    )
    p.add_argument("--max-lines", type=int, default=_DEFAULT_MAX_LINES)
    p.add_argument("--quiet", action="store_true")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_cli(list(sys.argv[1:] if argv is None else argv))
    tools_dir = Path(args.tools_dir).resolve()
    if not tools_dir.is_dir():
        print("[ERR] 找不到目录: %s" % tools_dir, file=sys.stderr)
        return 2
    return run_check(tools_dir, args.max_lines, verbose=not args.quiet)


if __name__ == "__main__":
    sys.exit(main())

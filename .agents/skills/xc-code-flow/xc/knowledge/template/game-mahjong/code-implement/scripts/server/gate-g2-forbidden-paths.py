# @xc.asset id: gate-g2-forbidden-paths
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: gate-g2-forbidden-paths
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""G2：硬禁路径（框架 / 仓库内 skill / 非本系列 / 已有系列 common_game）。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# 相对 code_root 的路径片段；命中即 FAIL
HARD_FORBIDDEN = (
    "src/mah_frame/",
    "mah_frame/",
    ".cursor/",  # code_root 内嵌 skill / glg，禁止写码或登记脚本改动
)

# 系列目录外、但工程接入允许的路径（相对 code_root）
ENGINEERING_ALLOW = (
    "CMakeLists.txt",
    "cmake/",
)

# 已有系列：禁止改其 common_game（第二款及以后只写 <game>_server）
# 新建系列（如 hzmj 首款）不在此表，允许写 common_game
EXISTING_SERIES_COMMON_READONLY = frozenset({"scmj", "gzmj"})


def _norm(path: str) -> str:
    # 注意：不可用 str.lstrip("./")，会把 ".cursor/..." 剥成 "cursor/..."
    n = path.replace("\\", "/").lstrip("\ufeff")
    while n.startswith("./"):
        n = n[2:]
    return n


def _forbid_series_common(
    series_n: str, *, series_mode: str | None, allow_common_game: bool
) -> bool:
    """是否禁止改本系列 common_game。"""
    if allow_common_game:
        return False
    mode = (series_mode or "auto").strip().lower()
    if mode == "new":
        return False
    if mode == "existing":
        return True
    # auto：已知已有系列 → 禁；其余（新建系列）放行
    return series_n in EXISTING_SERIES_COMMON_READONLY


def check_touched(
    touched: list[str],
    *,
    allow_common_game: bool = False,
    series: str | None = None,
    series_mode: str | None = None,
) -> list[str]:
    errors: list[str] = []
    series_n = (series or "").strip().lower()
    if series_n.startswith("game_"):
        series_n = series_n[5:]
    allow_prefix = ("src/game_%s/" % series_n) if series_n else None
    forbid_common = bool(series_n) and _forbid_series_common(
        series_n, series_mode=series_mode, allow_common_game=allow_common_game
    )

    for f in touched:
        n = _norm(f)
        hard_hit = False
        for bad in HARD_FORBIDDEN:
            if bad in n:
                errors.append("HARD_FORBIDDEN: %s (禁改框架/code_root 内 skill)" % f)
                hard_hit = True
                break
        if hard_hit:
            continue
        # CMake 工程接入：允许 code_root 根 CMakeLists / cmake/
        eng_ok = False
        for allow in ENGINEERING_ALLOW:
            if n == allow.rstrip("/") or n.startswith(allow):
                eng_ok = True
                break
        if eng_ok:
            continue
        if allow_prefix:
            if not n.startswith(allow_prefix):
                errors.append(
                    "OUTSIDE_SERIES_WRITE: %s (只允许 %s** 或 CMakeLists.txt；蓝本/他系列/框架只读)"
                    % (f, allow_prefix)
                )
                continue
            if forbid_common and "/common_game/" in n:
                errors.append(
                    "EXISTING_SERIES_COMMON_READONLY: %s "
                    "(系列 %s 已有 common_game，禁止改爸爸；只写 <game>_server，"
                    "继承 CommonGameXxx。确需改 common 才加 --allow-common-game)"
                    % (f, series_n)
                )
        elif not allow_common_game and "/common_game/" in n:
            errors.append("COMMON_GAME_TOUCH_NEEDS_AUTH: %s" % f)
    return errors


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--touched", required=True)
    p.add_argument(
        "--allow-common-game",
        action="store_true",
        help="授权改本系列 common_game（已有系列默认禁止）",
    )
    p.add_argument(
        "--series",
        default=None,
        help="系列短名（如 hzmj）；传入后仅允许写 src/game_<series>/**",
    )
    p.add_argument(
        "--series-mode",
        choices=("auto", "new", "existing"),
        default="auto",
        help="new=允许写 common；existing=禁写 common；auto=scmj/gzmj 禁、其余放行",
    )
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)
    touched = [
        ln.strip()
        for ln in Path(args.touched).read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    errors = check_touched(
        touched,
        allow_common_game=args.allow_common_game,
        series=args.series,
        series_mode=args.series_mode,
    )
    result = {
        "gate_id": "G2",
        "status": "FAIL" if errors else "PASS",
        "errors": [{"code": "G2", "message": e} for e in errors],
        "next_action": "fix_task" if errors else "continue",
    }
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if errors:
        print("FAIL G2:\n- " + "\n- ".join(errors), file=sys.stderr)
        return 2
    print("OK G2")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-scaffold-game
# @layer: tool
# @stage: da
# @profile: -
# @purpose: tool-da-scaffold-game
# @owners: tools

"""Generic scaffold CLI (design-arch).

Resolves profile script, calls ``build_scaffold_jobs(...)``, runs ``scaffold_engine``.

Profile script (knowledge) must expose:
  build_scaffold_jobs(code_root, series, game, mode, *, force) -> list[ScaffoldJob]
Optional:
  abbreviate_from_module(module) -> str
  normalize_series(s) / normalize_game(s)
  resolve_mode(code_root, series, mode) -> "new"|"existing"
  validate_source(code_root) -> None | raise

Usage:
  py -3 .xflow/xc/tools/design-arch/tool-da-scaffold-game.py \\
    --profile game-mahjong \\
    --code-root …/mahjong_server --series hzmj --game hangzhoumj --mode auto
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_TOOLS = Path(__file__).resolve().parents[1]
if str(_TOOLS / "common") not in sys.path:
    sys.path.insert(0, str(_TOOLS / "common"))

from bootstrap import (  # noqa: E402
    ensure_common_on_path,
    profile_scripts_dir,
    read_project_profile,
    repo_root,
)
from scaffold_engine import load_profile_module, run_jobs  # noqa: E402


def _peel_dispatch(argv: list[str]) -> tuple[dict[str, str | None], list[str]]:
    opts: dict[str, str | None] = {"entry": None, "profile": None}
    rest: list[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--entry" and i + 1 < len(argv):
            opts["entry"] = argv[i + 1]
            i += 2
            continue
        if a == "--profile" and i + 1 < len(argv):
            opts["profile"] = argv[i + 1]
            i += 2
            continue
        rest.append(a)
        i += 1
    return opts, rest


def _resolve_entry(opts: dict[str, str | None]) -> Path:
    if opts["entry"]:
        p = Path(opts["entry"])
        return p if p.is_absolute() else (repo_root() / p)
    profile = opts["profile"] or read_project_profile()
    if not profile:
        raise SystemExit(
            "[ERR] scaffold_game: need --profile / --entry or change.yaml project_profile"
        )
    # convention: design-arch/scripts/tpl-da-script-scaffold-game.py
    return profile_scripts_dir(profile, "design-arch") / "tpl-da-script-scaffold-game.py"


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    ensure_common_on_path()
    opts, rest = _peel_dispatch(raw)

    try:
        entry = _resolve_entry(opts)
    except SystemExit as e:
        print(e, flush=True)
        return 2
    if not entry.is_file():
        print("[ERR] profile scaffold missing: %s" % entry.as_posix(), flush=True)
        return 2

    p = argparse.ArgumentParser(
        description="Scaffold empty game tree (profile rules + common engine)"
    )
    p.add_argument("--code-root", required=True)
    p.add_argument("--series", required=True)
    p.add_argument("--game", default=None)
    p.add_argument("--module", default=None, help="derive --game when omitted")
    p.add_argument(
        "--mode",
        choices=("auto", "new", "existing"),
        default="auto",
    )
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    args = p.parse_args(rest)

    print("[scaffold] rules=%s" % entry.as_posix(), flush=True)
    mod = load_profile_module(entry)
    if not hasattr(mod, "build_scaffold_jobs"):
        print(
            "[ERR] profile script must define build_scaffold_jobs(...): %s"
            % entry.as_posix(),
            flush=True,
        )
        return 2

    code_root = Path(args.code_root).resolve()
    series = args.series
    if hasattr(mod, "normalize_series"):
        series = mod.normalize_series(series)
    game = args.game
    if game and hasattr(mod, "normalize_game"):
        game = mod.normalize_game(game)
    if not game:
        if not args.module:
            print("[ERR] need --game or --module", flush=True)
            return 2
        if not hasattr(mod, "abbreviate_from_module"):
            print("[ERR] profile has no abbreviate_from_module; pass --game", flush=True)
            return 2
        game = mod.abbreviate_from_module(args.module)

    if hasattr(mod, "validate_source"):
        try:
            mod.validate_source(code_root)
        except (FileNotFoundError, ValueError) as e:
            print("[ERR] %s" % e, flush=True)
            return 2

    mode = args.mode
    if hasattr(mod, "resolve_mode"):
        mode = mod.resolve_mode(code_root, series, mode)

    try:
        jobs = mod.build_scaffold_jobs(
            code_root, series, game, mode, force=args.force
        )
        logs = run_jobs(jobs, dry_run=args.dry_run, force=args.force)
    except (FileExistsError, FileNotFoundError, ValueError) as e:
        print("[ERR] %s" % e, flush=True)
        return 2

    for line in logs:
        print(line, flush=True)
    print(
        "[OK] scaffold mode=%s series=%s game=%s%s"
        % (mode, series, game, " (dry-run)" if args.dry_run else ""),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

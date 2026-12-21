# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-scaffold-server
# @layer: tool
# @stage: da
# @profile: -
# @purpose: 服务端空工程脚手架（零参数：身份读 xc_spce_info.json，路径读 bundle.yaml）
# @owners: tools

"""服务端骨架 CLI。身份来自 xc_spce_info.json，code_root/entry 来自 bundle.scaffold。"""
from __future__ import annotations

import argparse
import sys

from pathlib import Path

from _identity import bundle_block, identity, resolve_repo_path  # noqa: E402
from scaffold_engine import load_profile_module, run_jobs  # noqa: E402
from profile_yaml import layout_path  # noqa: E402

_SCRIPTS = Path(__file__).resolve().parent


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Scaffold server empty game tree")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    args = p.parse_args(list(sys.argv[1:] if argv is None else argv))

    try:
        ident = identity()
        block = bundle_block(ident["profile"], "scaffold")
    except SystemExit as e:
        print(e, flush=True)
        return 2

    series, game, profile = ident["series"], ident["game"], ident["profile"]
    raw_entry = block.get("entry")
    entry = (
        resolve_repo_path(str(raw_entry))
        if raw_entry
        else _SCRIPTS / "tpl-da-script-scaffold-game.py"
    )
    if not entry.is_file():
        print("[ERR] profile scaffold missing: %s" % entry.as_posix(), flush=True)
        return 2

    if not block.get("code_root"):
        print("[ERR] bundle.yaml scaffold.code_root 未声明", flush=True)
        return 2
    code_root = resolve_repo_path(str(block["code_root"]))

    print(
        "[scaffold-server] profile=%s module=%s series=%s game=%s"
        % (profile, ident["module"], series, game),
        flush=True,
    )
    print(
        "[scaffold-server] rules=%s code_root=%s" % (entry.as_posix(), code_root.as_posix()),
        flush=True,
    )

    mod = load_profile_module(entry)
    if not hasattr(mod, "build_scaffold_jobs"):
        print(
            "[ERR] profile script must define build_scaffold_jobs(...): %s"
            % entry.as_posix(),
            flush=True,
        )
        return 2

    if hasattr(mod, "normalize_series"):
        series = mod.normalize_series(series)
    if hasattr(mod, "normalize_game"):
        game = mod.normalize_game(game)

    game_id = ident["module"]
    game_server_dir = layout_path(code_root, "game_dir", series=series, game=game)
    if game_server_dir is None:
        game_server_dir = code_root / "src" / ("game_%s" % series) / ("%s_server" % game)

    def _rewrite_version() -> None:
        if not hasattr(mod, "rewrite_placeholder_version"):
            print(
                "[WARN] %s 未定义 rewrite_placeholder_version，version/<game_id>.cpp 可能缺失"
                % entry.name,
                flush=True,
            )
            return
        for line in mod.rewrite_placeholder_version(
            game_server_dir, game_id, dry_run=args.dry_run
        ):
            print(line, flush=True)

    def _ensure_props() -> None:
        props_dir = code_root / "proj_win32" / "simulator" / "props"
        props = props_dir / ("%s_server.props" % game)
        if props.is_file():
            return
        if args.dry_run:
            print("[DRY] props %s" % props.as_posix(), flush=True)
            return
        props_dir.mkdir(parents=True, exist_ok=True)
        template = props_dir / "simple_server.props"
        if not template.is_file():
            print(
                "[ERR] 缺 props 模板: %s（需按本工程 legacy props 命名提供）"
                % template.as_posix(),
                flush=True,
            )
            raise SystemExit(2)
        import re as _re

        text = template.read_text(encoding="utf-8")
        text = (text.replace("simple_server", "%s_server" % game)
                    .replace("game_simple", "game_%s" % series))
        text = _re.sub(
            r"(<UnifiedGameId(?:Gold|Room)>)\d+(<)",
            lambda m: "%s%s%s" % (m.group(1), game_id, m.group(2)),
            text,
        )
        props.write_text(text, encoding="utf-8")
        print("[OK] props created %s" % props.as_posix(), flush=True)

    if (
        not args.force
        and game_server_dir.is_dir()
        and any(game_server_dir.iterdir())
    ):
        print(
            "[SKIP] scaffold-server already exists: %s" % game_server_dir.as_posix(),
            flush=True,
        )
        _rewrite_version()
        _ensure_props()
        print(
            "[OK] scaffold-server skipped series=%s game=%s" % (series, game),
            flush=True,
        )
        return 0

    if hasattr(mod, "validate_source"):
        try:
            mod.validate_source(code_root)
        except (FileNotFoundError, ValueError) as e:
            print("[ERR] %s" % e, flush=True)
            return 2

    mode = "auto"
    if hasattr(mod, "resolve_mode"):
        mode = mod.resolve_mode(code_root, series, mode)

    try:
        jobs = mod.build_scaffold_jobs(
            code_root,
            series,
            game,
            mode,
            force=args.force,
            game_id=game_id,
            rename=block.get("rename") or {},
        )
        logs = run_jobs(jobs, dry_run=args.dry_run, force=args.force)
    except (FileExistsError, FileNotFoundError, ValueError) as e:
        print("[ERR] %s" % e, flush=True)
        return 2

    for line in logs:
        print(line, flush=True)
    _rewrite_version()
    _ensure_props()
    print(
        "[OK] scaffold-server mode=%s series=%s game=%s%s"
        % (mode, series, game, " (dry-run)" if args.dry_run else ""),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# -*- coding: utf-8 -*-

# @xc.asset id: tpl-da-script-sync-proto-to-code-root
# @layer: tpl
# @stage: da
# @profile: game-mahjong
# @purpose: tpl-da-script-sync-proto-to-code-root
# @owners: template/game-mahjong

"""Sync design-arch module protocol/*.proto into mahjong_server code_root.

Mapping (game-mahjong):
  protocol/<series>_protocol.proto
    → src/game_<series>/common_game/protocol/<series>_protocol.proto
  protocol/<play>_protocol.proto  (or <module>_protocol.proto)
    → src/game_<series>/<game>_server/protocol/<file>

Usage:
  py -3 sync_proto_to_code_root.py \\
    --module-dir .xflow/xc/xtemp/hangzhouMahjong \\
    --code-root .xflow/xc/xcodeDev/game-mahjong/server/Logic/mahjong_server \\
    --series hzmj --game hangzhoumj
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path


def _norm_series(s: str) -> str:
    s = s.strip().lower()
    return s[5:] if s.startswith("game_") else s


def _norm_game(s: str) -> str:
    s = s.strip().lower()
    if s.endswith("_server"):
        s = s[: -len("_server")]
    return s


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--module-dir", required=True)
    p.add_argument("--code-root", required=True)
    p.add_argument("--series", required=True)
    p.add_argument("--game", required=True, help="e.g. hangzhoumj")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)

    module_dir = Path(args.module_dir).resolve()
    code_root = Path(args.code_root).resolve()
    series = _norm_series(args.series)
    game = _norm_game(args.game)
    src_dir = module_dir / "protocol"
    if not src_dir.is_dir():
        print("[ERR] no protocol/ under %s" % module_dir, flush=True)
        return 2

    copied = 0
    for fp in sorted(src_dir.glob("*.proto")):
        name = fp.name.lower()
        stem = fp.stem.lower()  # xxx_protocol
        if stem == ("%s_protocol" % series) or name.startswith("%s_" % series):
            dest = (
                code_root
                / "src"
                / ("game_%s" % series)
                / "common_game"
                / "protocol"
                / fp.name
            )
        else:
            dest = (
                code_root
                / "src"
                / ("game_%s" % series)
                / ("%s_server" % game)
                / "protocol"
                / fp.name
            )
        print("%s -> %s" % (fp.as_posix(), dest.as_posix()), flush=True)
        if not args.dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fp, dest)
        copied += 1

    if copied == 0:
        print("[ERR] no *.proto to sync", flush=True)
        return 2
    print("[OK] synced %d proto(s)%s" % (copied, " (dry-run)" if args.dry_run else ""), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

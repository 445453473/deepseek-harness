# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-sync-proto-to-code-root
# @layer: tool
# @stage: da
# @profile: -
# @purpose: Sync design-arch module protocol/*.proto into code_root
# @owners: template

"""Sync design-arch module protocol/*.proto into code_root.

Mapping (<profile>):
  protocol/<series>_protocol.proto
    → src/game_<series>/common_game/protocol/<series>_protocol.proto
  protocol/<play>_protocol.proto  (or <module>_protocol.proto)
    → src/game_<series>/<game>_server/protocol/<file>

Usage:
  py -3 tool-da-sync-proto-to-code-root.py \\
    --module-dir xtemp/<module> \\
    --code-root <code_root> \\
    --series <series> --game <game>
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

_COMMON = next(
    (x / 'xc' / 'tools' / 'common' for x in Path(__file__).resolve().parents
     if (x / 'xc' / 'tools' / 'common').is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import layout_path  # noqa: E402


def _norm_series(s: str) -> str:
    s = s.strip().lower()
    return s[5:] if s.startswith("game_") else s


def _norm_game(s: str) -> str:
    s = s.strip().lower()
    if s.endswith("_server"):
        s = s[: -len("_server")]
    return s


def _series_dir(code_root: Path, series: str) -> Path:
    return layout_path(code_root, "series_dir", series=series) or (code_root / "src")


def _game_dir(code_root: Path, series: str, game: str) -> Path:
    return layout_path(code_root, "game_dir", series=series, game=game) or (code_root / "src")


def proto_destination(code_root: Path, series: str, game: str, proto: Path) -> tuple[Path, bool]:
    series = _norm_series(series)
    game = _norm_game(game)
    is_series = proto.stem.lower() == "%s_protocol" % series or proto.name.lower().startswith("%s_" % series)
    if is_series:
        common = layout_path(code_root, "common_dir", series=series) or (_series_dir(code_root, series) / "common_game")
        return common / "protocol" / proto.name, True
    return _game_dir(code_root, series, game) / "protocol" / proto.name, False


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--module-dir", required=True)
    p.add_argument("--code-root", required=True)
    p.add_argument("--series", required=True)
    p.add_argument("--game", required=True, help="e.g. hangzhoumj")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--allow-series-overwrite", action="store_true",
                   help="允许覆盖 code_root 已存在的系列 proto（仅新建系列/脚手架）")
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
        dest, is_series = proto_destination(code_root, series, game, fp)
        if is_series:
            if dest.exists() and not args.allow_series_overwrite:
                print("[SKIP] 系列协议已存在，默认不覆盖: %s" % dest.as_posix(), flush=True)
                continue
        print("%s -> %s" % (fp.as_posix(), dest.as_posix()), flush=True)
        if not args.dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            raw = fp.read_bytes()
            if raw.startswith(b"\xef\xbb\xbf"):
                raw = raw[3:]
            dest.write_bytes(raw)
        copied += 1

    if copied == 0:
        print("[ERR] no *.proto to sync", flush=True)
        return 2
    print("[OK] synced %d proto(s)%s" % (copied, " (dry-run)" if args.dry_run else ""), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

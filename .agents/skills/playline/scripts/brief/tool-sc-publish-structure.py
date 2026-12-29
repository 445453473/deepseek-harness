# -*- coding: utf-8 -*-
"""Publish structured ST cards from run/<gameId>/spec-structure/ST to spec_path."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

_xc_common = Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in sys.path:
            sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in sys.path:
            sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="把结构化需求卡发布到 spec_path")
    parser.add_argument("--keep-existing", action="store_true", help="目标目录已有 ST 卡时不覆盖")
    args = parser.parse_args()

    workspace = workspace_root()
    config = json.loads((workspace / "req" / "xc_spce_info.json").read_text(encoding="utf-8"))
    game_id = str(config.get("game_id") or "").strip()
    spec_path = str((config.get("spec_info") or {}).get("spec_path") or "").strip()
    if not game_id or not spec_path:
        print("ERROR: game_id 与 spec_path 不能为空", file=sys.stderr)
        return 2

    source = workspace / "run" / game_id / "spec-structure" / "ST"
    dest = resolve_workspace_path(spec_path)
    cards = sorted(source.glob("ST-*.md")) if source.is_dir() else []
    if not cards or not (source / "index.md").is_file():
        print("ERROR: 结构化产物不完整: %s" % source, file=sys.stderr)
        return 2

    existing = sorted(dest.glob("ST-*.md")) if dest.is_dir() else []
    if existing and args.keep_existing:
        print("[publish] kept existing cards: %s" % dest)
        return 0

    dest.mkdir(parents=True, exist_ok=True)
    copied = 0
    for src in [source / "index.md", *cards]:
        shutil.copy2(src, dest / src.name)
        copied += 1
    print("[publish] dest: %s" % dest)
    print("[publish] copied: %d" % copied)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

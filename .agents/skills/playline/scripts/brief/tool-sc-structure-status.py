# -*- coding: utf-8 -*-
"""Report whether structured spec cards or original requirement docs exist."""
from __future__ import annotations

import json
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


def load_config(workspace: Path) -> dict:
    path = workspace / "req" / "xc_spce_info.json"
    return json.loads(path.read_text(encoding="utf-8"))


def spec_cards(spec_dir: Path) -> list[Path]:
    if not spec_dir.is_dir():
        return []
    return sorted(spec_dir.glob("ST-*.md"))


def requirement_file(workspace: Path) -> Path | None:
    for folder in (workspace / "req" / "source", workspace / "source"):
        for name in ("requirement.md", "requirement.txt"):
            candidate = folder / name
            if candidate.is_file():
                return candidate
    return None


def main() -> int:
    workspace = workspace_root()
    config = load_config(workspace)
    spec_path = str((config.get("spec_info") or {}).get("spec_path") or "").strip()
    game_id = str(config.get("game_id") or "").strip()
    game_name = str(config.get("game_name") or "").strip()
    spec_dir = resolve_workspace_path(spec_path) if spec_path else workspace / "req"
    cards = spec_cards(spec_dir)
    source = requirement_file(workspace)
    print("[structure] game_id: %s" % game_id)
    print("[structure] game_name: %s" % game_name)
    print("[structure] spec_path: %s" % spec_path)
    print("[structure] cards: %d" % len(cards))
    print("[structure] source: %s" % (source.relative_to(workspace).as_posix() if source else ""))
    if cards:
        print("[structure] status: ready")
        return 0
    if source:
        print("[structure] status: needs-structure")
        return 4
    print("[structure] status: missing-source")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

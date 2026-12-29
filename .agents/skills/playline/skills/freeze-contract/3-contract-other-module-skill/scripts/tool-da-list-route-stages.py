#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 routes.yaml 列出本 type 需要打开的 stage 文件。只转写路径，不改产物。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

_COMMON = next(
    (p / "scripts" / "common" for p in Path(__file__).resolve().parents
     if (p / "scripts" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import resolve_module_dir  # noqa: E402

STAGE_NAME = re.compile(r"(ST-\d+-[^《\s:]+\.md)")
ALLOWED = {"config", "flow", "fan", "define", "proto"}


def load_card_stages(module_dir: Path) -> dict[str, str]:
    mapping: dict[str, str] = {}
    manifest = module_dir / "brief" / "source_manifest.json"
    if not manifest.is_file():
        return mapping
    data = json.loads(manifest.read_text(encoding="utf-8-sig"))
    for item in data.get("files") or []:
        if not isinstance(item, dict):
            continue
        name = Path(str(item.get("path") or "")).name
        if not name:
            continue
        for card in item.get("cards") or []:
            if isinstance(card, dict) and card.get("id"):
                mapping[str(card["id"])] = name
    return mapping


def stage_names(routes: dict, module_type: str, card_stages: dict[str, str] | None = None) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    cards = routes.get("cards") if isinstance(routes, dict) else None
    if not isinstance(cards, dict):
        return names
    lookup = card_stages or {}
    for card_id, item in cards.items():
        if not isinstance(item, dict):
            continue
        modules = item.get("modules") or []
        if module_type not in modules:
            continue
        name = ""
        match = STAGE_NAME.search(str(item.get("evidence") or ""))
        if match:
            name = match.group(1)
        elif card_id in lookup:
            name = lookup[card_id]
        if name and name not in seen:
            seen.add(name)
            names.append(name)
    return names


def list_stage_paths(module_dir: Path, module_type: str) -> list[Path]:
    stage_dir = module_dir / "brief" / "stages"
    routes_path = module_dir / "contract" / "runtime" / "routes.yaml"
    if routes_path.is_file():
        data = yaml.safe_load(routes_path.read_text(encoding="utf-8-sig")) or {}
        names = stage_names(data, module_type, load_card_stages(module_dir))
        return [stage_dir / name for name in names if (stage_dir / name).is_file()]
    if stage_dir.is_dir():
        return sorted(stage_dir.glob("ST-*.md"))
    return []


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--type", required=True, choices=sorted(ALLOWED))
    args = parser.parse_args()
    module_dir = resolve_module_dir(args.module_dir)
    paths = list_stage_paths(module_dir, args.type)
    if not paths:
        print("FAIL 无本 type 的 stage 文件：%s" % args.type)
        return 1
    for path in paths:
        print(path.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())

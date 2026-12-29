#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""relink hint 阶段级 S 累积：来自本模块 registry；非 S→C / success / relink 不入表。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import yaml

SCRIPT = Path(__file__).with_name("tool-da-relink-fields-hint.py")

VOCAB = {
    "relink_order": ["GameIdle", "Zhuang", "Joker", "FollowBankerChip"],
    "render": {
        "relink": {
            "idle": "GameIdle",
            "step_stem": {"zhuang": "Zhuang", "joker": "Joker", "follow_banker_chip": "FollowBankerChip"},
            "action_steps": [],
            "snapshot_stems": [],
            "required_all": ["MsgPlayerScore"],
            "required_by_stem": {},
            "forbidden_by_stem": {},
            "action_required": [],
        }
    },
}
REGISTRY = {
    "protocol": [
        {"id": "MSG-JOKER", "name": "MsgJoker", "direction": "S→C", "role": "state"},
        {"id": "MSG-FOLLOW", "name": "MsgFollowBankerChip", "direction": "S→C", "role": "state"},
        {"id": "MSG-PUNG_S", "name": "MsgPungS", "direction": "C→S", "role": "success"},
        {"id": "MSG-RELINK_JOKER", "name": "MsgXsmjRelinkOnJoker", "direction": "S→C", "role": "state"},
    ]
}


def main() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        runtime = root / "contract" / "runtime"
        runtime.mkdir(parents=True)
        (runtime / "slot_vocab.yaml").write_text(yaml.safe_dump(VOCAB, allow_unicode=True), encoding="utf-8")
        (runtime / "registry.yaml").write_text(yaml.safe_dump(REGISTRY, allow_unicode=True), encoding="utf-8")
        (root / "contract" / "hld_flow.md").write_text("# flow\n", encoding="utf-8")
        r = subprocess.run(
            [sys.executable, str(SCRIPT), "--module-dir", str(root)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        assert r.returncode == 0, r.stdout + r.stderr
        text = (runtime / "relink_fields_hint.md").read_text(encoding="utf-8")
        assert "阶段级 S 累积提示" in text
        assert "MsgFollowBankerChip" in text
        assert any(ln.startswith("| Joker |") and "MsgJoker" in ln for ln in text.splitlines())
        assert "MsgPungS" not in text and "RelinkOnJoker" not in text
    print("PASS relink-hint-stage-accum")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

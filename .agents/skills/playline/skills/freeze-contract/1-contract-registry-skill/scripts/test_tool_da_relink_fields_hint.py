#!/usr/bin/env python3
"""tool-da-relink-fields-hint 的最小契约测试：必须输出每阶段必带字段名。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import yaml

SCRIPT = Path(__file__).with_name("tool-da-relink-fields-hint.py")


def _make_module(root: Path) -> Path:
    arch = root / "contract"
    runtime = arch / "runtime"
    runtime.mkdir(parents=True)
    vocab = {
        "relink_order": ["GameIdle", "Start", "Piao", "Action", "Result"],
        "render": {
            "relink": {
                "idle": "GameIdle",
                "step_stem": {"start": "Start", "piao": "Piao", "result": "Result"},
                "action_steps": ["action"],
                "snapshot_stems": ["Action", "Result"],
                "required_all": ["MsgPlayerScore"],
                "required_by_stem": {"Start": ["MsgStartGame"], "Piao": ["MsgPiaoS"]},
                "forbidden_by_stem": {"Start": ["MsgWallMah"]},
                "action_required": ["MsgEndWait", "MsgPlayerMah"],
            }
        },
    }
    (runtime / "slot_vocab.yaml").write_text(
        yaml.safe_dump(vocab, allow_unicode=True), encoding="utf-8"
    )
    (arch / "hld_flow.md").write_text(
        "# flow\n\n| # | 阶段 | 说明 |\n| --- | --- | --- |\n| 1 | 1 | start |\n",
        encoding="utf-8",
    )
    return root


def test_hint_contains_field_names(tmp_path: Path) -> None:
    module = _make_module(tmp_path)
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(module)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert r.returncode == 0, r.stdout + r.stderr
    text = (module / "contract" / "runtime" / "relink_fields_hint.md").read_text(encoding="utf-8")
    assert "必带字段名" in text
    assert "player_score" in text
    assert "start_game" in text
    assert "piao_s" in text


def test_hint_warns_without_vocab(tmp_path: Path) -> None:
    module = _make_module(tmp_path)
    (module / "contract" / "runtime" / "slot_vocab.yaml").unlink()
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(module)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert r.returncode == 0, r.stdout + r.stderr
    text = (module / "contract" / "runtime" / "relink_fields_hint.md").read_text(encoding="utf-8")
    assert "槽位词表已退出" in text
    assert "下一步必须写" in text
    assert "relink_fields.yaml" in text
    assert "禁止读校验脚本源码" in text


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        test_hint_contains_field_names(Path(d))
        print("PASS test_hint_contains_field_names")
    with tempfile.TemporaryDirectory() as d:
        test_hint_warns_without_vocab(Path(d))
        print("PASS test_hint_warns_without_vocab")

# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "tool-common-check-stage-agents.py"
    spec = importlib.util.spec_from_file_location("check_stage_agents", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class StageAgentWiringTests(unittest.TestCase):
    def test_live_skill_passes(self) -> None:
        errs = _load().check()
        self.assertEqual(errs, [], errs)

    def test_design_detail_bundle_architect_fails(self) -> None:
        impl = _load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root / "agents" / "xc_designer.md",
                "禁止 HC-A1\n禁止注入 agents/xc_architect.md\n",
            )
            _write(
                root / "agents" / "xc_architect.md",
                "仅 3-design-arch。禁止被 4-design-detail 注入。\n",
            )
            _write(
                root / "commands" / "4-design-detail.md",
                "注入 agents/xc_designer.md\n禁止注入 agents/xc_architect.md\n",
            )
            _write(
                root / "skills" / "design-detail-skill" / "SKILL.md",
                "子 Agent（`xc_designer`）\nagents/xc_designer.md\n",
            )
            _write(
                root
                / "xc"
                / "knowledge"
                / "template"
                / "game-mahjong"
                / "design-detail"
                / "bundle.server.yaml",
                "execution:\n  agent_role: architect\n",
            )
            errs = impl.check(root)
            self.assertTrue(any("agent_role=architect" in e for e in errs), errs)

    def test_profile_leak_in_designer_fails(self) -> None:
        impl = _load()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root / "agents" / "xc_designer.md",
                "禁止 HC-A1\n禁止注入 agents/xc_architect.md\n收尾硬卡\nTestHu\n",
            )
            _write(
                root / "agents" / "xc_architect.md",
                "仅 3-design-arch。禁止被 4-design-detail 注入。\n收尾硬卡\n",
            )
            _write(
                root / "commands" / "4-design-detail.md",
                "注入 agents/xc_designer.md\n禁止注入 agents/xc_architect.md\n",
            )
            _write(
                root / "skills" / "design-detail-skill" / "SKILL.md",
                "子 Agent（`xc_designer`）\nagents/xc_designer.md\n",
            )
            errs = impl.check(root)
            self.assertTrue(
                any("profile-specific TestHu" in e for e in errs),
                errs,
            )


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""DSH 技能根必须带齐编排正文（skills/<name>-skill/SKILL.md）与子 Agent Prompt（agents/xc_*.md）。"""
from __future__ import annotations

import unittest
from pathlib import Path

_SKILL = Path(__file__).resolve().parents[2]


class DshLayoutTests(unittest.TestCase):
    def test_skill_orchestration_files_exist(self):
        names = (
            "spec-clarify-skill",
            "spec-check-skill",
            "design-arch-skill",
            "design-detail-skill",
            "task-skill",
            "code-implement-skill",
            "bundle-orchestrator-skill",
            "principle-check-skill",
            "completeness-check-skill",
            "xc-feishu-reader-skill",
            "xc-feishu-uploader-skill",
            "git-commit-skill",
        )
        missing = [
            n for n in names if not (_SKILL / "skills" / n / "SKILL.md").is_file()
        ]
        self.assertEqual(missing, [])

    def test_agent_prompts_are_chinese(self):
        text = (_SKILL / "agents" / "xc_extractor.md").read_text(encoding="utf-8")
        self.assertIn("标准 Prompt 模板", text)
        self.assertNotIn("????", text)

    def test_weak_model_regen_guidance_in_skill(self):
        """Rewrite/regen guidance for weak-model batches lives directly in
        code-implement-skill/SKILL.md, not a separate process/ file."""
        path = _SKILL / "skills" / "code-implement-skill" / "SKILL.md"
        self.assertTrue(path.is_file())
        self.assertIn("rewrite", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

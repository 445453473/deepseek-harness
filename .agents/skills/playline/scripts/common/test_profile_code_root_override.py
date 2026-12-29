# -*- coding: utf-8 -*-
"""change.yaml.project_info 覆盖 profile.code_root 的用例。"""
from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import sys
import tempfile
import unittest
import json
import importlib.util
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import profile_yaml as P  # noqa: E402


PROFILE = """\
common:
  version: 1
  profile: demo
server:
  code_root: xcodeDev/game/server/Logic/mahjong_server
client:
  code_root: xcodeDev/game/client
"""


class CodeRootOverrideTest(unittest.TestCase):
    def test_family_resolves_project_profile(self) -> None:
        info = self.root / "req/xc_spce_info.json"
        info.parent.mkdir(parents=True)
        skill = self.root / "skill"
        old = __import__("os").environ.get("PLAYLINE_WORKSPACE")
        __import__("os").environ["PLAYLINE_WORKSPACE"] = str(self.root)
        try:
            for profile in ("game-mahjong", "game-zipai", "game-custom_family"):
                info.write_text(json.dumps({"project_profile": profile}), encoding="utf-8")
                packed = self.root / "packs" / profile / "stage-yaml" / skill.name / "registry.yaml"
                packed.parent.mkdir(parents=True, exist_ok=True)
                packed.write_text("version: 1\n", encoding="utf-8")
                self.assertEqual(P.resolve_skill_yaml(skill, "registry.yaml", self.root), packed)
        finally:
            if old is None:
                __import__("os").environ.pop("PLAYLINE_WORKSPACE", None)
            else:
                __import__("os").environ["PLAYLINE_WORKSPACE"] = old
        self.assertEqual(P.family_from_profile("invalid"), "")

    def test_clean_scaffold_uses_project_profile(self) -> None:
        repo = Path(__file__).resolve().parents[2]
        script = repo / "skills/reset-run/clean-artifact-skill/scripts/tool-del-clean-artifacts.py"
        spec = importlib.util.spec_from_file_location("clean_family_test", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        info = self.root / "req/xc_spce_info.json"
        info.parent.mkdir(parents=True)
        base = self.root / "skill/references/yaml/scaffold.yaml"
        old = __import__("os").environ.get("PLAYLINE_WORKSPACE")
        __import__("os").environ["PLAYLINE_WORKSPACE"] = str(self.root)
        try:
            for family in ("game-mahjong", "game-zipai"):
                info.write_text(json.dumps({"project_profile": family}), encoding="utf-8")
                candidate = self.root / "packs" / family / "stage-yaml" / "skill" / "scaffold.yaml"
                candidate.parent.mkdir(parents=True, exist_ok=True)
                candidate.write_text("version: 1", encoding="utf-8")
                with patch.object(module, "_find_repo_root", return_value=self.root):
                    self.assertEqual(module._family_scaffold_yaml(base), candidate)
        finally:
            if old is None:
                __import__("os").environ.pop("PLAYLINE_WORKSPACE", None)
            else:
                __import__("os").environ["PLAYLINE_WORKSPACE"] = old

    def test_verify_uses_project_profile_family(self) -> None:
        repo = Path(__file__).resolve().parents[2]
        script = repo / "scripts/test-verify/build_verify_plan.py"
        spec = importlib.util.spec_from_file_location("verify_family_test", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        yaml_dir = self.root / "verify"
        for profile in ("game-mahjong", "game-zipai"):
            candidate = yaml_dir / profile / "verify.yaml"
            candidate.parent.mkdir(parents=True)
            candidate.write_text("nodes: []", encoding="utf-8")
            with patch.object(module, "YAML_DIR", yaml_dir):
                self.assertEqual(module.nodes_path(profile), candidate)
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        prof = self.root / "packs" / "demo"
        prof.mkdir(parents=True)
        (prof / "profile.yaml").write_text(PROFILE, encoding="utf-8")
        self.change = self.root / "run" / "change.yaml"
        self.change.parent.mkdir(parents=True)
        self._old_ws = __import__("os").environ.get("PLAYLINE_WORKSPACE")
        __import__("os").environ["PLAYLINE_WORKSPACE"] = str(self.root)

    def tearDown(self) -> None:
        if self._old_ws is None:
            __import__("os").environ.pop("PLAYLINE_WORKSPACE", None)
        else:
            __import__("os").environ["PLAYLINE_WORKSPACE"] = self._old_ws
        self._tmp.cleanup()

    def write_change(self, text: str) -> None:
        self.change.write_text(text, encoding="utf-8")

    def test_default_is_profile(self) -> None:
        data = P.profile_data(self.root, "demo")
        self.assertEqual(data["code_root"], "xcodeDev/game/server/Logic/mahjong_server")
        self.assertEqual(data["client_code_root"], "xcodeDev/game/client")

    def test_change_yaml_overrides_both(self) -> None:
        self.write_change(
            "project_profile: demo\n"
            "project_info:\n"
            "  server_code_root: xcodeDev/gen/42332/server\n"
            "  client_code_root: xcodeDev/gen/42332/client\n"
        )
        data = P.profile_data(self.root, "demo")
        self.assertEqual(data["code_root"], "xcodeDev/gen/42332/server")
        self.assertEqual(data["client_code_root"], "xcodeDev/gen/42332/client")

    def test_missing_change_keeps_profile(self) -> None:
        data = P.profile_data(self.root, "demo")
        self.assertEqual(
            data["code_root"], "xcodeDev/game/server/Logic/mahjong_server"
        )

    def test_empty_values_keep_profile(self) -> None:
        self.write_change("project_info:\n  server_code_root: ''\n")
        data = P.profile_data(self.root, "demo")
        self.assertEqual(
            data["code_root"], "xcodeDev/game/server/Logic/mahjong_server"
        )


if __name__ == "__main__":
    unittest.main()

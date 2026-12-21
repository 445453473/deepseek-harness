#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

HERE = Path(__file__).resolve().parent


def load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


scan_mod = load("baseline_scan", "tool-common-baseline-scan.py")
ref_mod = load("reference_scan", "reference_scan.py")


class TestBaselineScan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.code = self.root / "code"
        files = {
            "src/frame/base/base.h": "#pragma once\nclass BaseX : public IBase {\n public:\n  virtual bool Init();\n};\n",
            "src/game_simple/common_game/common_game_logic.h":
                "#pragma once\nclass CommonGameLogic : public ILogic {\n public:\n  virtual bool Init();\n};\n",
            "src/game_simple/simple_server/game_init.cpp":
                "auto s = CreateStep<StartStep>(gi);\n",
            "src/game_s/common_game/common_game_data.h":
                "#pragma once\nclass CommonGameData : public BaseData {\n public:\n  void Init();\n};\n",
            "src/game_s/g_server/game_init.cpp":
                "auto s = CreateStep<GameStartStep>(gi);\n",
        }
        for rel, text in files.items():
            path = self.code / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        self.profile = {
            "profile": "p",
            "layout": {
                "frame_dir": "src/frame",
                "series_dir": "src/game_{series}",
                "common_dir": "src/game_{series}/common_game",
                "game_dir": "src/game_{series}/{game}_server",
            },
            "reference_root": "{code_root}/src/game_simple",
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_roles_and_determinism(self):
        one = scan_mod.scan(self.profile, self.code, "s", "g", self.root)
        two = scan_mod.scan(self.profile, self.code, "s", "g", self.root)
        self.assertEqual(json.dumps(one, sort_keys=True), json.dumps(two, sort_keys=True))
        roles = {c["id"]: c["role"] for c in one["capabilities"]}
        self.assertEqual(roles.get("class:BaseX"), "framework")
        self.assertEqual(roles.get("class:CommonGameLogic"), "scaffold")
        self.assertEqual(roles.get("step:StartStep"), "reference")
        self.assertEqual(roles.get("step:GameStartStep"), "game")
        self.assertEqual(roles.get("class:CommonGameData"), "series")
        self.assertGreater(one["coverage"]["scanned_files"], 0)
        self.assertEqual(one["coverage"]["confidence"], "medium")
        ids = [c["id"] for c in one["capabilities"]]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(len(ids), len(set(ids)))

    def test_game_dir_override(self):
        other = self.root / "baseline_game"
        other.mkdir()
        (other / "game_init.cpp").write_text("auto s = CreateStep<OverrideStep>(gi);\n", encoding="utf-8")
        data = scan_mod.scan(self.profile, self.code, "s", "g", self.root, other)
        ids = [c["id"] for c in data["capabilities"]]
        self.assertIn("step:OverrideStep", ids)
        self.assertTrue(data["scopes"]["game"].endswith("baseline_game"))

    def test_shared_only_excludes_game_and_reference(self):
        data = scan_mod.scan(self.profile, self.code, "s", "g", self.root, shared_only=True)
        roles = {c["id"]: c["role"] for c in data["capabilities"]}
        self.assertEqual(roles.get("class:BaseX"), "framework")
        self.assertEqual(roles.get("class:CommonGameData"), "series")
        self.assertNotIn("step:GameStartStep", roles)
        self.assertNotIn("step:StartStep", roles)
        self.assertEqual(set(data["scopes"]), {"framework", "series"})
        self.assertTrue(data["scopes"]["series"].endswith("src/game_s/common_game"))

    def test_shared_only_requires_configured_common_dir(self):
        del self.profile["layout"]["common_dir"]
        with self.assertRaisesRegex(ValueError, "common_dir"):
            scan_mod.scan(self.profile, self.code, "s", "g", self.root, shared_only=True)

    def test_shared_scope_from_family_profiles(self):
        root = scan_mod.profile_yaml.repo_root()
        for name in ("game-mahjong", "game-zipai"):
            with self.subTest(profile=name):
                raw = yaml.safe_load((root / "xc/profiles" / name / "profile.yaml").read_text(encoding="utf-8"))
                profile = scan_mod.profile_yaml.normalize_profile(raw)
                layout = profile["layout"]
                code = self.root / name
                for key in ("frame_dir", "common_dir"):
                    (code / layout[key].format(series="s", game="g")).mkdir(parents=True)
                with patch.object(scan_mod, "git_state", return_value={}):
                    data = scan_mod.scan(profile, code, "s", "g", self.root, shared_only=True)
                self.assertEqual(set(data["scopes"]), {"framework", "series"})
                self.assertTrue(data["scopes"]["series"].endswith(layout["common_dir"].format(series="s", game="g")))

    def test_diff_manifest(self):
        base = {"capabilities": [{"id": "class:A", "role": "framework", "file": "a.h"}]}
        new = {"capabilities": [{"id": "class:A", "role": "series", "file": "a.h"},
                                {"id": "class:B", "role": "game", "file": "b.h"}]}
        rows = scan_mod.diff_manifest(base, new)
        self.assertTrue(any("role: class:A" in r for r in rows))
        self.assertTrue(any(r.startswith("added: class:B") for r in rows))

    def test_step_key_collapses_series_prefix(self):
        self.assertEqual(ref_mod.step_key("ActionStep"), ref_mod.step_key("BoxActionStep"))
        self.assertEqual(ref_mod.step_key("CommonGameCKong"), ref_mod.step_key("BoxCKongStep"))
        self.assertNotEqual(ref_mod.step_key("CommonGameMixCard"), ref_mod.step_key("CommonGameStart"))
        simple = self.code / "src" / "game_simple"
        self.assertEqual(ref_mod.series_root(self.code / "src" / "game_s", "s"), self.code / "src" / "game_s")
        self.assertEqual(ref_mod.series_root(self.code, "s"), self.code / "src" / "game_s")
        self.assertIsNone(ref_mod.series_root(simple, "s"))
        self.assertEqual(ref_mod.series_root(simple, "simple"), simple)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""清理路径解析：只在临时目录验证，不触碰业务产物。"""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("clean_game", HERE / "tool-del-clean-game-code.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
artifact_spec = importlib.util.spec_from_file_location("clean_artifact_config", HERE / "tool-del-clean-artifacts.py")
artifact_mod = importlib.util.module_from_spec(artifact_spec)
artifact_spec.loader.exec_module(artifact_mod)


class CleanPathsTest(unittest.TestCase):
    def test_default_scaffold_cleanup_keeps_series_and_other_games(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module = root / "current"
            (module / "contract").mkdir(parents=True)
            series = root / "series"
            game = series / "target"
            other = series / "other"
            game.mkdir(parents=True)
            other.mkdir()
            with patch.object(artifact_mod, "default_module", return_value="current"), \
                 patch.object(artifact_mod, "XTEMP", root), \
                 patch.object(artifact_mod, "resolve_series_dir", return_value=series), \
                 patch.object(artifact_mod, "resolve_game_code_targets", return_value=[game]), \
                 patch.object(artifact_mod, "_default_active_games", return_value=None):
                rc = artifact_mod.main(["--from", "2", "--module-dir", str(module), "--no-reset-phase"])
            self.assertEqual(rc, 0)
            self.assertTrue(series.is_dir())
            self.assertTrue(other.is_dir())
            self.assertFalse(game.exists())

    def test_series_identity_comes_from_current_module(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(artifact_mod, "_read_logic_series", return_value="configured"), \
             patch.object(artifact_mod, "_read_logic_game", return_value="target"):
            series = Path(tmp) / "other_series"
            (series / "unrelated_server").mkdir(parents=True)
            self.assertEqual(artifact_mod.infer_series_game(series), ("configured", "target"))

    def test_keep_game_code_preserves_series(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module = root / "current"
            (module / "contract").mkdir(parents=True)
            series = root / "series"
            (series / "target").mkdir(parents=True)
            with patch.object(artifact_mod, "default_module", return_value="current"), \
                 patch.object(artifact_mod, "XTEMP", root), \
                 patch.object(artifact_mod, "resolve_series_dir", return_value=series), \
                 patch.object(artifact_mod, "_default_active_games", return_value=None):
                rc = artifact_mod.main(["--from", "2", "--module-dir", str(module), "--keep-game-code", "--no-reset-phase"])
            self.assertEqual(rc, 0)
            self.assertTrue((series / "target").is_dir())

    def test_variant_all_rejects_series_deletion(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            change = root / "change.yaml"
            change.write_text("delta_of: base\n", encoding="utf-8")
            args = SimpleNamespace(keep_code=False, series_dir="")
            with patch.object(artifact_mod, "CHANGE_YAML", change):
                self.assertEqual(artifact_mod.clean_all(root, {}, args, set()), 2)

    def test_all_without_backup_does_not_require_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module = root / "module"
            (module / "blueprint").mkdir(parents=True)
            change = root / "change.yaml"
            change.write_text("{}\n", encoding="utf-8")
            with patch.object(artifact_mod, "CHANGE_YAML", change), \
                 patch.object(artifact_mod, "XTEMP", root), \
                 patch.object(artifact_mod, "profile_archive_root", return_value=""), \
                 patch.dict("os.environ", {"XFLOW_ARCHIVE_ROOT": ""}):
                rc = artifact_mod.main(["--all", "--module-dir", str(module), "--keep-code", "--no-reset-phase", "--dry-run"])
            self.assertEqual(rc, 0)
            self.assertTrue((module / "blueprint").is_dir())

    def test_rejects_module_outside_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside"
            outside.mkdir()
            with patch.object(artifact_mod, "XTEMP", root / "run"):
                self.assertEqual(artifact_mod.main(["--all", "--module-dir", str(outside), "--keep-code", "--no-reset-phase"]), 2)
            self.assertTrue(outside.is_dir())

    def test_actual_family_layouts(self):
        import sys
        common = HERE.parents[3] / "scripts/common"
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        import profile_yaml
        repo = HERE.parents[3]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for family, expected in (("game-mahjong", "src/game_demo/test_server"),
                                     ("game-zipai", "src/game_paohuzi/paohuzi_test_server")):
                data = profile_yaml.profile_data(repo, family)
                raw = data["layout"]["game_dir"].format(series="demo", game="test")
                self.assertEqual(raw, expected)
                def layout(code_root, key, **values):
                    return code_root / data["layout"][key].format(**values)
                with patch.object(profile_yaml, "layout_path", side_effect=layout), \
                     patch.object(profile_yaml, "profile_data", return_value=data):
                    self.assertEqual(mod.collect(repo, root, "demo", "test", False)[0], root / expected)

    def test_profile_game_and_shared_paths(self):
        import sys
        common = HERE.parents[3] / "scripts/common"
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        import profile_yaml
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / "different_layout" / "game"
            shared = root / "different_layout" / "shared"
            def layout(_root, key, **_kwargs):
                return {"game_dir": game, "common_dir": shared}.get(key)
            with patch.object(profile_yaml, "layout_path", side_effect=layout), \
                 patch.object(profile_yaml, "profile_data", return_value={"clean": {"code_targets": ["generated/{game}.json"]}}):
                self.assertEqual(mod.collect(HERE.parents[3], root, "series", "game", False), [game, root / "generated/game.json"])
                self.assertEqual(mod.collect(HERE.parents[3], root, "series", "game", True), [game, shared, root / "generated/game.json"])
            with patch.object(profile_yaml, "layout_path", return_value=None):
                with self.assertRaises(ValueError):
                    mod.collect(HERE.parents[3], root, "series", "game", False)

    def test_rejects_parent_escape(self):
        import profile_yaml
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(profile_yaml, "layout_path", return_value=root / "game"), \
                 patch.object(profile_yaml, "profile_data", return_value={"clean": {"code_targets": ["../outside"]}}):
                with self.assertRaises(ValueError):
                    mod.collect(HERE.parents[3], root, "s", "g", False)

    def test_rejects_series_directory_from_clean_targets(self):
        import profile_yaml
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def layout(code_root, key, **_kwargs):
                return {"game_dir": code_root / "series/game", "series_dir": code_root / "series", "frame_dir": code_root / "frame"}.get(key)
            with patch.object(profile_yaml, "layout_path", side_effect=layout), \
                 patch.object(profile_yaml, "profile_data", return_value={"clean": {"code_targets": ["series"]}}):
                with self.assertRaises(ValueError):
                    mod.collect(HERE.parents[3], root, "s", "g", False)


if __name__ == "__main__":
    unittest.main()

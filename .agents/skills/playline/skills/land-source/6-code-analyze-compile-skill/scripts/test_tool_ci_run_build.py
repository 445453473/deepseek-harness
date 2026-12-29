# -*- coding: utf-8 -*-
import importlib.util
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("run_build", _HERE / "tool-ci-run-build.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class TestRunBuild(unittest.TestCase):
    def test_first_error_parsed(self):
        log = "x.cpp\nsrc\\a.cpp(10,5): error C2039: foo\nsrc\\b.cpp(2,1): error LNK2001: bar\n"
        path, code = _MOD.first_error(log)
        self.assertEqual(path, r"src\a.cpp(10,5)")
        self.assertEqual(code, "C2039")

    def test_no_error(self):
        self.assertEqual(_MOD.first_error("Build succeeded"), ("", ""))

    def test_maybe_regen_project_runs_tool(self):
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            tool_dir = root / "tool" / "simulator"
            tool_dir.mkdir(parents=True)
            marker = root / "regen.marker"
            (tool_dir / "manage_simulator_project.py").write_text(
                "from pathlib import Path\nPath(%r).write_text('ok')\n" % str(marker),
                encoding="utf-8",
            )
            self.assertTrue(_MOD.maybe_regen_project(root, "auto"))
            self.assertEqual(marker.read_text(encoding="utf-8"), "ok")

    def test_maybe_regen_project_off_and_missing(self):
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(_MOD.maybe_regen_project(Path(d), "off"))
            self.assertFalse(_MOD.maybe_regen_project(Path(d), "auto"))

    def test_find_msbuild_explicit(self):
        self.assertEqual(_MOD.find_msbuild("C:/fake/MSBuild.exe"), "C:/fake/MSBuild.exe")

    def test_msbuild_cache_preferred_and_refresh(self):
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d:
            cache = Path(d) / "toolchain.json"
            msbuild = Path(d) / "MSBuild.exe"
            msbuild.write_text("", encoding="utf-8")
            with patch.object(_MOD, "_toolchain_cache", return_value=cache):
                _MOD._cache_write("msbuild", str(msbuild))
                with patch.object(_MOD, "_discover_msbuild", side_effect=AssertionError("must not discover")):
                    self.assertEqual(_MOD.find_msbuild(""), str(msbuild))
                with patch.object(_MOD, "_discover_msbuild", return_value=str(msbuild)) as discover:
                    self.assertEqual(_MOD.find_msbuild("", refresh=True), str(msbuild))
                    discover.assert_called_once()

    def test_msbuild_cache_ignores_missing_path(self):
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as d:
            cache = Path(d) / "toolchain.json"
            with patch.object(_MOD, "_toolchain_cache", return_value=cache):
                _MOD._cache_write("msbuild", str(Path(d) / "missing.exe"))
                with patch.object(_MOD, "_discover_msbuild", return_value="found"):
                    self.assertEqual(_MOD.find_msbuild(""), "found")


if __name__ == "__main__":
    unittest.main()

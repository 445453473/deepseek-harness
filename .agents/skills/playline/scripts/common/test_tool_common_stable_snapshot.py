import importlib.util
import json
import shutil
import sys
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "tool-common-stable-snapshot.py"
    spec = importlib.util.spec_from_file_location("stable_snapshot", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _touch(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x\n", encoding="utf-8")


class StableSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.impl = _load()
        self.root = self.impl.XTEMP / "_tmp_stable"
        if self.root.exists():
            shutil.rmtree(self.root)
        _touch(self.root / "brief" / "spec.md")
        _touch(self.root / "contract" / "hld.md")
        _touch(self.root / "blueprint" / "server" / "dd.md")
        _touch(self.root / "blueprint" / "runtime" / "skip.md")
        _touch(self.root / "land-source" / "code.cpp")
        (self.root / "change.yaml").write_text(
            "game_info:\n  game_id: \"_tmp_stable\"\n  logic_series: \"x\"\nspec_info:\n  spec_version: \"1.2.3\"\n",
            encoding="utf-8",
        )

    def tearDown(self):
        if self.root.exists():
            shutil.rmtree(self.root)
        stable = self.impl.XTEMP / "stable" / "x" / "_tmp_stable"
        if stable.exists():
            shutil.rmtree(stable)
        parent = stable.parent
        if parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()

    def test_snapshot_keeps_design_drops_code_and_runtime(self):
        self.assertEqual(
            self.impl.main(["--module-dir", str(self.root), "--version", "1.2.3"]),
            0,
        )
        target = self.impl.XTEMP / "stable" / "x" / "_tmp_stable"
        self.assertTrue((target / "brief" / "spec.md").is_file())
        self.assertTrue((target / "contract" / "hld.md").is_file())
        self.assertTrue((target / "blueprint" / "server" / "dd.md").is_file())
        self.assertFalse((target / "land-source").exists())
        self.assertFalse((target / "blueprint" / "runtime").exists())
        manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], "1.2.3")
        self.assertTrue(manifest["files"])

    def test_existing_stable_overwritten(self):
        self.impl.main(["--module-dir", str(self.root), "--version", "1.2.3"])
        _touch(self.root / "brief" / "spec.md")
        self.assertEqual(
            self.impl.main(["--module-dir", str(self.root), "--version", "1.2.4"]),
            0,
        )
        manifest = json.loads(
            (self.impl.XTEMP / "stable" / "x" / "_tmp_stable" / "manifest.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(manifest["version"], "1.2.4")


if __name__ == "__main__":
    unittest.main()

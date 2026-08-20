# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


def _load():
    path = Path(__file__).resolve().parent / "tool-common-check-doc-depends-on.py"
    spec = importlib.util.spec_from_file_location("check_doc_depends_on", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


_BUNDLE_YAML = """
version: 1
profile: fake-profile
stage: design-arch
main_artifact: hld.md
docs:
  - doc_id: delta-a
    output: runtime/delta_a.md
    depends_on: []
  - doc_id: delta-b
    output: runtime/delta_b.md
    depends_on: []
  - doc_id: framework-arch
    output: hld.md
    role: main
    depends_on: [delta-a, delta-b]
"""


def _make_repo(tmp: Path) -> Path:
    _write(
        tmp / "xc" / "knowledge" / "template" / "fake-profile" / "design-arch" / "bundle.yaml",
        _BUNDLE_YAML,
    )
    (tmp / "xc" / "tools").mkdir(parents=True, exist_ok=True)
    _write(tmp / "xc" / "flow.yaml", "name: fake\n")
    return tmp


class FindTargetDocTests(unittest.TestCase):
    def test_defaults_to_role_main(self) -> None:
        impl = _load()
        import yaml

        bundle = yaml.safe_load(_BUNDLE_YAML)
        doc = impl.find_target_doc(bundle, None)
        self.assertEqual(doc["doc_id"], "framework-arch")

    def test_explicit_doc_id_missing_raises(self) -> None:
        impl = _load()
        import yaml

        bundle = yaml.safe_load(_BUNDLE_YAML)
        with self.assertRaises(impl.CheckError):
            impl.find_target_doc(bundle, "does-not-exist")


class MissingDependsOnTests(unittest.TestCase):
    def test_flags_missing_and_empty_files_reports_present(self) -> None:
        impl = _load()
        import yaml

        bundle = yaml.safe_load(_BUNDLE_YAML)
        target = next(d for d in bundle["docs"] if d["doc_id"] == "framework-arch")
        with TemporaryDirectory() as tmp:
            module_dir = Path(tmp)
            _write(module_dir / "runtime" / "delta_a.md", "some real content\n")
            (module_dir / "runtime" / "delta_b.md").parent.mkdir(parents=True, exist_ok=True)
            (module_dir / "runtime" / "delta_b.md").write_text("", encoding="utf-8")
            problems = impl.missing_depends_on(bundle, target, module_dir)
        ids = {p[0] for p in problems}
        self.assertEqual(ids, {"delta-b"})

    def test_no_problems_when_all_present_and_nonempty(self) -> None:
        impl = _load()
        import yaml

        bundle = yaml.safe_load(_BUNDLE_YAML)
        target = next(d for d in bundle["docs"] if d["doc_id"] == "framework-arch")
        with TemporaryDirectory() as tmp:
            module_dir = Path(tmp)
            _write(module_dir / "runtime" / "delta_a.md", "a\n")
            _write(module_dir / "runtime" / "delta_b.md", "b\n")
            problems = impl.missing_depends_on(bundle, target, module_dir)
        self.assertEqual(problems, [])


class MainCliTests(unittest.TestCase):
    def test_phase_a_skipped_fails_gate(self) -> None:
        impl = _load()
        with TemporaryDirectory() as tmp:
            root = _make_repo(Path(tmp))
            module_dir = root / "xtemp" / "someModule"
            module_dir.mkdir(parents=True)
            # Phase A skipped: hld.md 直接落盘，runtime/delta_*.md 从未产出。
            _write(module_dir / "hld.md", "# hld\n")
            rc = impl.main(
                [
                    "--profile", "fake-profile",
                    "--stage", "design-arch",
                    "--module-dir", str(module_dir),
                    "--repo-root", str(root),
                ]
            )
        self.assertEqual(rc, 3)

    def test_phase_a_completed_passes_gate(self) -> None:
        impl = _load()
        with TemporaryDirectory() as tmp:
            root = _make_repo(Path(tmp))
            module_dir = root / "xtemp" / "someModule"
            _write(module_dir / "runtime" / "delta_a.md", "增量 a\n")
            _write(module_dir / "runtime" / "delta_b.md", "增量 b\n")
            _write(module_dir / "hld.md", "# hld\n")
            rc = impl.main(
                [
                    "--profile", "fake-profile",
                    "--stage", "design-arch",
                    "--module-dir", str(module_dir),
                    "--repo-root", str(root),
                ]
            )
        self.assertEqual(rc, 0)

    def test_no_depends_on_declared_skips_cleanly(self) -> None:
        impl = _load()
        with TemporaryDirectory() as tmp:
            root = _make_repo(Path(tmp))
            module_dir = root / "xtemp" / "someModule"
            module_dir.mkdir(parents=True)
            rc = impl.main(
                [
                    "--profile", "fake-profile",
                    "--stage", "design-arch",
                    "--module-dir", str(module_dir),
                    "--repo-root", str(root),
                    "--doc-id", "delta-a",
                ]
            )
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()

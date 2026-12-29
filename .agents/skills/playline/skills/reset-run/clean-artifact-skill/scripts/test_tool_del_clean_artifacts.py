# -*- coding: utf-8 -*-
"""Regression: clean-artifact keeps upstream and never touches keep dirs."""
from __future__ import annotations

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


def _load():
    path = Path(__file__).resolve().parent / "tool-del-clean-artifacts.py"
    spec = importlib.util.spec_from_file_location("clean_artifact", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _touch(path: Path, text: str = "x\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _fixture(impl, name: str) -> Path:
    root = impl.XTEMP / name
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    _touch(root / "change.yaml", "logic_series: clean_test\n")
    _touch(root / "brief" / "spec_index.md")
    _touch(root / "brief" / "ir" / "index.yaml")
    _touch(root / "brief" / "spec_config.md")
    _touch(root / "brief" / "spec_check_report.md")
    _touch(root / "brief" / "runtime" / "spec_check" / "mechanical.md")
    _touch(root / "2-spec-check" / "spec_check_report.md")
    _touch(root / "2-spec-check" / "runtime" / "spec_check" / "mechanical.md")
    _touch(root / "contract" / "hld.md")
    _touch(root / "contract" / "hld_flow.md")
    _touch(root / "contract" / "hld_proto.md")
    _touch(root / "contract" / "ir" / "model.yaml")
    _touch(root / "contract" / "ir" / "reuse_map.yaml")
    _touch(root / "contract" / "protocol" / "demo.proto")
    _touch(root / "contract" / "runtime" / "delta_flow.md")
    _touch(root / "contract" / "runtime" / "proto_roster.md")
    _touch(root / "contract" / "runtime" / "xyid_window.md")
    _touch(root / "contract" / "runtime" / "artifact_stamps.json")
    _touch(root / "contract-bak" / "hld_proto.md")
    _touch(root / "blueprint" / "server" / "dd_logic.md")
    _touch(root / "blueprint" / "ir" / "frozen.yaml")
    _touch(root / "blueprint" / "server" / "dd_data.md")
    _touch(root / "blueprint" / "server" / "steps" / "play.md")
    _touch(root / "blueprint" / "design" / "client" / "M-client-define.md")
    _touch(root / "design_server.md")
    _touch(root / "design" / "server" / "M-flow.md")
    _touch(root / "task_server.md")
    _touch(root / "land-source" / "ir" / "patch_plan.yaml")
    _touch(root / "replay-table" / "5-run" / "report.md")
    _touch(root / "accept-build" / "ir" / "checks.yaml")
    (root / "_meta").mkdir()
    _touch(root / "_meta" / "keep.txt")
    (root / "ref_compare").mkdir()
    _touch(root / "ref_compare" / "tool.py")
    return root


class CleanArtifactTests(unittest.TestCase):
    def setUp(self) -> None:
        self.impl = _load()
        self.root = _fixture(self.impl, "_tmp_clean_artifact")
        self.archive_root = Path(tempfile.mkdtemp(prefix="xc-archive-"))
        os.environ["XFLOW_ARCHIVE_ROOT"] = str(self.archive_root)
        self.addCleanup(lambda: os.environ.pop("XFLOW_ARCHIVE_ROOT", None))
        self.addCleanup(lambda: shutil.rmtree(self.archive_root, ignore_errors=True))

    def tearDown(self) -> None:
        if self.root.exists():
            shutil.rmtree(self.root)
        in_repo = self.impl.XTEMP / "_archive" / self.root.name
        if in_repo.exists():
            shutil.rmtree(in_repo)
        logs = self.impl.XTEMP / "logs" / self.root.name
        if logs.exists():
            shutil.rmtree(logs)
        logs_parent = self.impl.XTEMP / "logs"
        if logs_parent.is_dir() and not any(logs_parent.iterdir()):
            logs_parent.rmdir()

    def _run(self, *extra: str) -> int:
        return self.impl.main(
            ["--from", extra[0], "--module-dir", str(self.root), "--no-backup", "--no-reset-phase", *extra[1:]]
        )

    def _code_fixture(self, series="demo", game="demo"):
        tmp = tempfile.TemporaryDirectory(prefix="xc-clean-code-")
        self.addCleanup(tmp.cleanup)
        code_root = Path(tmp.name)
        common = self.impl.REPO_ROOT / "scripts/common"
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        import profile_yaml
        profile = {"code_root": str(code_root), "reference_root": "{code_root}/src/game_simple",
                   "layout": {"game_dir": "src/game_{series}/{game}_server"}}
        for target, name, value in ((profile_yaml, "profile_data", profile),
                                    (self.impl, "_read_logic_series", series),
                                    (self.impl, "_read_logic_game", game)):
            mock = patch.object(target, name, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)
        return code_root, code_root / "src/game_simple", code_root / "src" / ("game_" + series)

    def test_from_3_drops_new_dd_keeps_arch(self):
        _touch(self.root / "runtime/logs/pipeline/events.jsonl")
        _touch(self.root / "runtime/logs/active.json")
        self.assertEqual(self._run("3"), 0)
        self.assertTrue((self.root / "contract" / "hld.md").is_file())
        self.assertFalse((self.root / "blueprint").exists())
        self.assertTrue((self.root / "design_server.md").is_file())
        self.assertTrue((self.root / "design" / "server" / "M-flow.md").is_file())
        self.assertTrue((self.root / "task_server.md").is_file())
        self.assertTrue((self.root / "_meta" / "keep.txt").is_file())
        self.assertTrue((self.root / "ref_compare" / "tool.py").is_file())
        self.assertTrue((self.root / "runtime/logs/pipeline/events.jsonl").is_file())
        self.assertTrue((self.root / "runtime/logs/active.json").is_file())

    def test_from_3_type_logic_only(self):
        self.assertEqual(self._run("3", "--type", "logic"), 0)
        self.assertFalse((self.root / "blueprint" / "server" / "dd_logic.md").exists())
        self.assertTrue((self.root / "blueprint" / "server" / "dd_data.md").is_file())
        self.assertTrue((self.root / "blueprint" / "server" / "steps" / "play.md").is_file())
        self.assertTrue((self.root / "contract" / "hld.md").is_file())

    def test_from_3_type_unit_cleans_unit_state_only(self):
        design = self.root / "blueprint"
        for relative in ("server/units.yaml", "server/unit_data.md", "runtime/bindings.yaml",
                         "runtime/owner_scope.yaml", "runtime/unit_overrides.yaml",
                         "runtime/unit_route_check.md", "runtime/unit_check.md",
                         "runtime/no_code_review.done", "runtime/unit_lint_data.md",
                         "runtime/unit_input/manifest.json", "runtime/unit_inputs/UNIT-S-DATA.json",
                         "runtime/unit_routes/chunk_01.yaml"):
            _touch(design / relative)
        _touch(self.root / "runtime/logs/pipeline/events.jsonl")
        self.assertEqual(self._run("3", "--type", "unit"), 0)
        for relative in ("server/units.yaml", "server/unit_data.md", "runtime/bindings.yaml",
                         "runtime/owner_scope.yaml", "runtime/unit_overrides.yaml", "runtime/unit_check.md",
                         "runtime/no_code_review.done", "runtime/unit_lint_data.md", "runtime/unit_input",
                         "runtime/unit_inputs", "runtime/unit_routes"):
            self.assertFalse((design / relative).exists(), relative)
        self.assertTrue((design / "server/dd_data.md").is_file())
        self.assertTrue((design / "design/client/M-client-define.md").is_file())
        self.assertTrue((self.root / "runtime/logs/pipeline/events.jsonl").is_file())

    def test_from_2_type_delta_keeps_proto(self):
        self.assertEqual(self._run("2", "--type", "delta"), 0)
        self.assertFalse((self.root / "contract" / "runtime" / "delta_flow.md").exists())
        self.assertTrue((self.root / "contract" / "hld_proto.md").is_file())
        self.assertTrue((self.root / "contract" / "protocol" / "demo.proto").is_file())
        self.assertTrue((self.root / "contract" / "runtime" / "proto_roster.md").is_file())

    def test_from_2_type_proto_drops_roster_and_stamps(self):
        self.assertEqual(self._run("2", "--type", "proto"), 0)
        self.assertFalse((self.root / "contract" / "hld_proto.md").exists())
        self.assertFalse((self.root / "contract" / "protocol").exists())
        self.assertFalse((self.root / "contract" / "runtime" / "proto_roster.md").exists())
        self.assertFalse((self.root / "contract" / "runtime" / "xyid_window.md").exists())
        self.assertFalse((self.root / "contract" / "runtime" / "artifact_stamps.json").exists())
        self.assertTrue((self.root / "contract" / "runtime" / "delta_flow.md").is_file())

    def test_from_2_drops_arch_keeps_detail(self):
        self.assertEqual(self._run("contract"), 0)
        self.assertTrue((self.root / "brief" / "spec_index.md").is_file())
        self.assertFalse((self.root / "contract").exists())
        self.assertFalse((self.root / "contract-bak").exists())
        self.assertTrue((self.root / "blueprint" / "server" / "dd_logic.md").is_file())

    def test_from_2_cleans_only_module_staging_baseline(self):
        _touch(self.root / "change.yaml", "logic_series: clean_test\n")
        stable = self.impl.XTEMP / "stable" / "clean_test"
        self.addCleanup(lambda: shutil.rmtree(stable, ignore_errors=True))
        baseline = stable / self.root.name / "proto_baseline.json"
        waiver = baseline.with_name("proto_baseline_waiver.yaml")
        other = stable / "other" / "proto_baseline.json"
        for path in (baseline, waiver, other):
            _touch(path)
        self.assertEqual(self._run("2", "--dry-run"), 0)
        self.assertTrue(baseline.exists())
        self.assertEqual(self._run("2", "--type", "proto"), 0)
        self.assertTrue(baseline.exists())
        self.assertEqual(self._run("2"), 0)
        self.assertFalse(baseline.exists())
        self.assertTrue(waiver.exists())
        self.assertTrue(other.exists())

    def test_from_2_backs_up_staging_baseline(self):
        stable = self.impl.XTEMP / "stable" / "clean_test"
        self.addCleanup(lambda: shutil.rmtree(stable, ignore_errors=True))
        baseline = stable / self.root.name / "proto_baseline.json"
        _touch(baseline, "baseline")
        rc = self.impl.main(["--from", "2", "--module-dir", str(self.root),
                             "--backup", "--no-reset-phase"])
        self.assertEqual(rc, 0)
        self.assertFalse(baseline.exists())
        copies = list(self.archive_root.rglob("proto_baseline.json"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_text(encoding="utf-8"), "baseline")

    def test_from_2_drops_series_when_series_dir_given(self):
        series = self.impl.XTEMP / "_tmp_series_scmj"
        if series.exists():
            shutil.rmtree(series)
        _touch(series / "xzmj_server" / "protocol" / "x.proto")
        self.addCleanup(lambda: series.exists() and shutil.rmtree(series))
        rc = self.impl.main(
            [
                "--from",
                "2",
                "--module-dir",
                str(self.root),
                "--series-dir",
                str(series),
                "--no-reset-phase",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertFalse(series.exists())
        self.assertFalse((self.root / "contract").exists())

    def test_series_is_scaffold_compares_cooked_files(self):
        class Rules:
            def _replacements(self, *args):
                return [("simple", "demo")]

            def _path_renames(self, *args):
                return []

            def _filename_prefix_renames(self, *args):
                return []

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            templ = root / "game_simple"
            series = root / "game_demo"
            _touch(templ / "common_game" / "game_define.h", "class simple {}\n")
            _touch(series / "common_game" / "game_define.h", "class demo {}\n")
            self.assertTrue(
                self.impl.series_is_scaffold(
                    series, templ, Rules(), "demo", "demo"
                )
            )
            _touch(series / "common_game" / "game_logic.cpp", "business\n")
            self.assertFalse(
                self.impl.series_is_scaffold(
                    series, templ, Rules(), "demo", "demo"
                )
            )

    def test_from_4_with_code_keeps_series(self):
        _, simple, series = self._code_fixture()
        _touch(simple / "simple_server/game_logic.cpp", "STUB\n")
        _touch(series / "demo_server/game_logic.cpp", "CODE\n")
        _touch(series / "other_server/keep.cpp", "KEEP\n")
        rc = self.impl.main(
            [
                "--from",
                "4",
                "--module-dir",
                str(self.root),
                "--with-code",
                "--series-dir",
                str(series),
                "--no-reset-phase",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertTrue(series.is_dir())
        self.assertEqual((series / "demo_server/game_logic.cpp").read_text(encoding="utf-8"), "STUB\n")
        self.assertTrue((series / "other_server/keep.cpp").is_file())

    def test_from_4_strips_overlay_keeps_proto(self):
        _, simple, scmj = self._code_fixture()
        _touch(simple / "common_game" / "foo.cpp", "STUB\n")
        _touch(simple / "common_game" / "protocol" / "common_protocol.proto", "TPL_PROTO\n")
        _touch(simple / "simple_server" / "game_init.cpp", "STUB_INIT\n")
        _touch(scmj / "common_game" / "foo.cpp", "CODE\n")
        _touch(scmj / "common_game" / "protocol" / "demo_protocol.proto", "KEEP_PROTO\n")
        _touch(scmj / "common_game" / "com_game" / "extra.cpp", "EXTRA\n")
        _touch(scmj / "demo_server" / "game_init.cpp", "CODE_INIT\n")
        rc = self.impl.main(
            [
                "--from",
                "4",
                "--module-dir",
                str(self.root),
                "--series-dir",
                str(scmj),
                "--no-reset-phase",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertEqual((scmj / "common_game" / "foo.cpp").read_text(encoding="utf-8"), "STUB\n")
        self.assertEqual(
            (scmj / "demo_server" / "game_init.cpp").read_text(encoding="utf-8"), "STUB_INIT\n"
        )
        self.assertEqual(
            (scmj / "common_game" / "protocol" / "demo_protocol.proto").read_text(encoding="utf-8"),
            "KEEP_PROTO\n",
        )
        self.assertFalse((scmj / "common_game" / "com_game" / "extra.cpp").exists())
        self.assertTrue(scmj.is_dir())

    def test_family_scaffold_yaml_resolves_family_dir(self):
        base = self.impl._resolve_repo_path(
            "skills/freeze-contract/freeze-contract-scaffold-skill/references/yaml/scaffold.yaml"
        )
        found = self.impl._family_scaffold_yaml(base)
        self.assertTrue(found.is_file(), found)
        self.assertEqual(found.name, "scaffold.yaml")

    def test_from_4_auto_series_strips_game_dir_keeps_common(self):
        _, simple, series = self._code_fixture()
        _touch(simple / "simple_server" / "game_init.cpp", "STUB_INIT\n")
        _touch(simple / "common_game" / "foo.cpp", "STUB\n")
        _touch(series / "common_game" / "foo.cpp", "CODE\n")
        _touch(series / "common_game" / "com_game" / "extra.cpp", "EXTRA\n")
        _touch(series / "demo_server" / "game_init.cpp", "CODE_INIT\n")
        original_series = self.impl.resolve_series_dir
        self.impl.resolve_series_dir = lambda cfg, arg, module_dir: series
        self.addCleanup(lambda: setattr(self.impl, "resolve_series_dir", original_series))
        rc = self.impl.main(
            ["--from", "4", "--module-dir", str(self.root), "--no-backup", "--no-reset-phase"]
        )
        self.assertEqual(rc, 0)
        self.assertEqual((series / "common_game" / "foo.cpp").read_text(encoding="utf-8"), "CODE\n")
        self.assertTrue((series / "common_game" / "com_game" / "extra.cpp").is_file())
        self.assertEqual(
            (series / "demo_server" / "game_init.cpp").read_text(encoding="utf-8"), "STUB_INIT\n"
        )

    def test_overlay_rejects_series_outside_configured_code_root(self):
        _, simple, _ = self._code_fixture()
        _touch(simple / "simple_server/game_init.cpp", "STUB\n")
        with tempfile.TemporaryDirectory(prefix="xc-clean-outside-") as tmp:
            outside = Path(tmp) / "game_demo"
            _touch(outside / "demo_server/game_init.cpp", "ORIGINAL\n")
            rc = self.impl.main(["--from", "4", "--module-dir", str(self.root),
                                 "--series-dir", str(outside), "--no-backup", "--no-reset-phase"])
            self.assertEqual(rc, 2)
            self.assertEqual((outside / "demo_server/game_init.cpp").read_text(encoding="utf-8"), "ORIGINAL\n")

    def test_overlay_uses_profile_game_directory_name(self):
        code_root, simple, series = self._code_fixture()
        import profile_yaml
        alternate = {"code_root": str(code_root), "reference_root": "{code_root}/src/game_simple",
                     "layout": {"game_dir": "src/game_{series}/custom_{game}_server"}}
        _touch(simple / "simple_server/game_init.cpp", "STUB\n")
        _touch(series / "custom_demo_server/game_init.cpp", "CODE\n")
        _touch(series / "another_server/keep.cpp", "KEEP\n")
        with patch.object(profile_yaml, "profile_data", return_value=alternate):
            rc = self.impl.main(["--from", "4", "--module-dir", str(self.root),
                                 "--series-dir", str(series), "--no-backup", "--no-reset-phase"])
        self.assertEqual(rc, 0)
        self.assertEqual((series / "custom_demo_server/game_init.cpp").read_text(encoding="utf-8"), "STUB\n")
        self.assertTrue((series / "another_server/keep.cpp").is_file())

    def test_from_2_type_proto_keeps_series(self):
        series = self.impl.XTEMP / "_tmp_series_keep"
        if series.exists():
            shutil.rmtree(series)
        _touch(series / "keep.proto")
        self.addCleanup(lambda: series.exists() and shutil.rmtree(series))
        rc = self.impl.main(
            [
                "--from",
                "2",
                "--type",
                "proto",
                "--module-dir",
                str(self.root),
                "--series-dir",
                str(series),
                "--no-reset-phase",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertTrue(series.is_dir())

    def test_default_does_not_write_archive(self):
        rc = self.impl.main(
            ["--from", "2", "--type", "proto", "--module-dir", str(self.root), "--no-reset-phase"]
        )
        self.assertEqual(rc, 0)
        self.assertFalse((self.impl.XTEMP / "_archive" / self.root.name).exists())

    def test_yaml_archive_root_is_absolute_outside_repo(self):
        cfg = self.impl._load_yaml(self.impl.STAGES_YAML)
        root = self.impl.resolve_archive_root(cfg)
        self.assertTrue(root.is_absolute(), root)
        self.assertFalse(self.impl._is_relative_to(root, self.impl.REPO_ROOT.resolve()), root)

    def test_backup_rejects_in_repo_archive_root(self):
        rc = self.impl.main(
            [
                "--from",
                "2",
                "--type",
                "proto",
                "--module-dir",
                str(self.root),
                "--backup",
                "--archive-root",
                str(self.impl.XTEMP / "_archive"),
                "--no-reset-phase",
            ]
        )
        self.assertEqual(rc, 2)
        self.assertFalse((self.impl.XTEMP / "_archive" / self.root.name).exists())

    def test_backup_rejects_relative_archive_root(self):
        rc = self.impl.main(
            [
                "--from",
                "2",
                "--type",
                "proto",
                "--module-dir",
                str(self.root),
                "--backup",
                "--archive-root",
                "_archive",
                "--no-reset-phase",
            ]
        )
        self.assertEqual(rc, 2)
        self.assertFalse((self.impl.XTEMP / "_archive" / self.root.name).exists())

    def test_backup_uses_module_stage_stamp_and_only_targets(self):
        archive = Path(tempfile.mkdtemp(prefix="xc-bak-"))
        self.addCleanup(lambda: archive.exists() and shutil.rmtree(archive, ignore_errors=True))
        rc = self.impl.main(
            [
                "--from",
                "2",
                "--type",
                "proto",
                "--module-dir",
                str(self.root),
                "--backup",
                "--archive-root",
                str(archive),
                "--no-reset-phase",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertFalse((self.impl.XTEMP / "_archive" / self.root.name).exists())
        base = archive / self.root.name / "contract" / "proto"
        stamps = [p for p in base.iterdir() if p.is_dir()] if base.is_dir() else []
        self.assertEqual(len(stamps), 1, base)
        dest = stamps[0]
        self.assertTrue((dest / "MANIFEST.md").is_file())
        self.assertTrue((dest / "contract" / "hld_proto.md").is_file())
        self.assertTrue((dest / "contract" / "protocol" / "demo.proto").is_file())
        self.assertFalse((dest / "brief").exists())
        self.assertFalse((dest / "contract" / "runtime" / "delta_flow.md").exists())
        self.assertTrue((self.root / "contract" / "runtime" / "delta_flow.md").is_file())
        self.assertTrue((archive / "README.md").is_file())

    def test_backup_only_keeps_artifacts_and_uses_canonical_layout(self):
        archive = Path(tempfile.mkdtemp(prefix="xc-bak-only-"))
        self.addCleanup(lambda: archive.exists() and shutil.rmtree(archive, ignore_errors=True))
        rc = self.impl.main(
            [
                "--from",
                "1",
                "--module-dir",
                str(self.root),
                "--backup-only",
                "--archive-root",
                str(archive),
            ]
        )
        self.assertEqual(rc, 0)
        self.assertTrue((self.root / "brief" / "spec_index.md").is_file())
        base = archive / self.root.name / "brief"
        stamps = [p for p in base.iterdir() if p.is_dir()]
        self.assertEqual(len(stamps), 1, base)
        self.assertTrue((stamps[0] / "brief" / "spec_index.md").is_file())
        self.assertTrue((stamps[0] / "MANIFEST.md").is_file())
        self.assertTrue((archive / "README.md").is_file())

    def test_migrate_legacy_dry_run_plans_without_moving(self):
        legacy = self.archive_root
        (legacy / "42332-clean-blueprint-20261118-220757").mkdir()
        (legacy / "42332_round_20261114_094330").mkdir()
        (legacy / "unknown-dir").mkdir()
        rc = self.impl.main(["--migrate-legacy", "--archive-root", str(legacy)])
        self.assertEqual(rc, 0)
        self.assertTrue((legacy / "42332-clean-blueprint-20261118-220757").is_dir())
        self.assertTrue((legacy / "42332_round_20261114_094330").is_dir())
        self.assertFalse((legacy / "README.md").exists())

    def test_migrate_legacy_apply_moves_known_layouts(self):
        legacy = self.archive_root
        for name in (
            "42332-clean-blueprint-20261118-220757",
            "42332-contract-20261117-112716",
            "42332-20261114-170845",
            "42320-clean-all-20261114-103059",
            "42320_round_20261114_094330",
            "keep-me",
        ):
            (legacy / name).mkdir()
        rc = self.impl.main(["--migrate-legacy", "--apply", "--archive-root", str(legacy)])
        self.assertEqual(rc, 0)
        self.assertTrue((legacy / "42332" / "blueprint" / "20261118-220757").is_dir())
        self.assertTrue((legacy / "42332" / "contract" / "20261117-112716").is_dir())
        self.assertTrue((legacy / "42332" / "all" / "20261114-170845").is_dir())
        self.assertTrue((legacy / "42320" / "all" / "20261114-103059").is_dir())
        self.assertTrue((legacy / "42320" / "round" / "20261114-094330").is_dir())
        self.assertFalse((legacy / "42332-clean-blueprint-20261118-220757").exists())
        self.assertTrue((legacy / "keep-me").is_dir())
        self.assertIn("目录规范", (legacy / "README.md").read_text(encoding="utf-8"))

    def test_from_1_drops_check(self):
        _touch(self.root / "flow_index.yaml")
        _touch(self.root / "runtime" / "preflight.server.md")
        _touch(self.root / "runtime" / "phase_gate" / "brief.ok")
        self.assertEqual(self._run("1"), 0)
        self.assertFalse((self.root / "brief").exists())
        self.assertFalse((self.root / "2-spec-check").exists())
        self.assertFalse((self.root / "flow_index.yaml").exists())
        self.assertFalse((self.root / "runtime" / "preflight.server.md").exists())
        self.assertFalse((self.root / "runtime").exists())
        self.assertTrue((self.root / "contract" / "hld.md").is_file())

    def test_from_1_removes_external_game_logs(self):
        logs = self.impl.XTEMP / "logs" / self.root.name / "pipe"
        _touch(logs / "events.jsonl")
        _touch(self.root / "runtime" / "logs" / "pipe" / "events.jsonl")
        self.assertEqual(self._run("1"), 0)
        self.assertFalse((self.impl.XTEMP / "logs" / self.root.name).exists())
        self.assertFalse((self.root / "runtime" / "logs").exists())
        self.assertTrue((self.root / "contract" / "hld.md").is_file())

    def test_from_3_keeps_external_game_logs(self):
        logs = self.impl.XTEMP / "logs" / self.root.name / "pipe"
        _touch(logs / "events.jsonl")
        self.assertEqual(self._run("3"), 0)
        self.assertTrue((logs / "events.jsonl").is_file())

    def test_all_removes_external_game_logs(self):
        logs = self.impl.XTEMP / "logs" / self.root.name / "pipe"
        _touch(logs / "events.jsonl")
        rc = self.impl.main(
            ["--all", "--module-dir", str(self.root), "--keep-code", "--no-reset-phase"]
        )
        self.assertEqual(rc, 0)
        self.assertFalse((self.impl.XTEMP / "logs" / self.root.name).exists())

    def test_whole_stage_keeps_unified_logs(self):
        _touch(self.root / "runtime" / "logs" / "run" / "events.jsonl")
        self.assertEqual(self._run("3"), 0)
        self.assertTrue((self.root / "runtime" / "logs" / "run" / "events.jsonl").is_file())

    def test_type_only_keeps_unified_logs(self):
        path = self.root / "runtime" / "logs" / "run" / "events.jsonl"
        _touch(path)
        self.assertEqual(self._run("3", "--type", "logic"), 0)
        self.assertTrue(path.is_file())

    def test_from_1_type_check_keeps_spec(self):
        self.assertEqual(self._run("1", "--type", "check"), 0)
        self.assertTrue((self.root / "brief" / "spec_index.md").is_file())
        self.assertFalse((self.root / "brief" / "spec_check_report.md").exists())
        self.assertFalse((self.root / "brief" / "runtime" / "spec_check").exists())
        self.assertFalse((self.root / "2-spec-check").exists())

    def test_from_5_cleans_test_rule_keeps_verify(self):
        self.assertEqual(self._run("5"), 0)
        self.assertFalse((self.root / "replay-table").exists())
        self.assertTrue((self.root / "accept-build").exists())
        self.assertTrue((self.root / "blueprint" / "server" / "dd_logic.md").is_file())

    def test_from_6_cleans_verify_keeps_design(self):
        self.assertEqual(self._run("6"), 0)
        self.assertFalse((self.root / "accept-build").exists())
        self.assertTrue((self.root / "blueprint" / "server" / "dd_logic.md").is_file())
        self.assertTrue((self.root / "task_server.md").is_file())
        self.assertTrue((self.root / "design_server.md").is_file())

    def test_from_2_type_ir_keeps_arch(self):
        self.assertEqual(self._run("2", "--type", "ir"), 0)
        self.assertFalse((self.root / "contract" / "ir").exists())
        self.assertTrue((self.root / "contract" / "hld_flow.md").is_file())

    def test_all_drops_series_by_default(self):
        series = self.impl.XTEMP / "_tmp_series_all_code"
        if series.exists():
            shutil.rmtree(series)
        _touch(series / "xzmj_server" / "game_logic.cpp")
        self.addCleanup(lambda: series.exists() and shutil.rmtree(series))
        rc = self.impl.main(
            [
                "--all",
                "--module-dir",
                str(self.root),
                "--series-dir",
                str(series),
                "--no-reset-phase",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertFalse(series.exists())
        self.assertFalse((self.root / "blueprint").exists())
        self.assertTrue((self.root / "_meta" / "keep.txt").is_file())

    def test_all_keep_code_keeps_series(self):
        series = self.impl.XTEMP / "_tmp_series_all_keep"
        if series.exists():
            shutil.rmtree(series)
        _touch(series / "xzmj_server" / "game_logic.cpp")
        self.addCleanup(lambda: series.exists() and shutil.rmtree(series))
        rc = self.impl.main(
            [
                "--all",
                "--module-dir",
                str(self.root),
                "--keep-code",
                "--series-dir",
                str(series),
                "--no-reset-phase",
            ]
        )
        self.assertEqual(rc, 0)
        self.assertTrue((series / "xzmj_server" / "game_logic.cpp").is_file())
        self.assertFalse((self.root / "blueprint").exists())

    def test_unknown_stage(self):
        self.assertEqual(
            self.impl.main(["--from", "nope", "--module-dir", str(self.root), "--no-reset-phase"]),
            2,
        )

    def test_dry_run_keeps_files(self):
        rc = self.impl.main(
            ["--from", "3", "--module-dir", str(self.root), "--dry-run", "--no-backup", "--no-reset-phase"]
        )
        self.assertEqual(rc, 0)
        self.assertTrue((self.root / "blueprint" / "server" / "dd_logic.md").is_file())


    def test_from_2_cleans_game_code_by_default(self):
        root = self.impl.XTEMP / "_tmp_game_code_default"
        code = root / "demo_server" / "game_logic.cpp"
        if root.exists():
            shutil.rmtree(root)
        _touch(code)
        self.addCleanup(lambda: root.exists() and shutil.rmtree(root))
        original = self.impl.resolve_game_code_targets
        self.impl.resolve_game_code_targets = lambda cfg, module_dir: [code.parent]
        self.addCleanup(lambda: setattr(self.impl, "resolve_game_code_targets", original))
        self.assertEqual(self._run("2"), 0)
        self.assertFalse(code.parent.exists())

    def test_from_2_keep_game_code_keeps_local_code(self):
        root = self.impl.XTEMP / "_tmp_game_code_keep"
        code = root / "demo_server" / "game_logic.cpp"
        if root.exists():
            shutil.rmtree(root)
        _touch(code)
        self.addCleanup(lambda: root.exists() and shutil.rmtree(root))
        original = self.impl.resolve_game_code_targets
        self.impl.resolve_game_code_targets = lambda cfg, module_dir: [code.parent]
        self.addCleanup(lambda: setattr(self.impl, "resolve_game_code_targets", original))
        self.assertEqual(self._run("2", "--keep-game-code"), 0)
        self.assertTrue(code.is_file())

    def _ownership(self, src: Path, state: str, writable: list[str], readonly: list[str]) -> None:
        lines = ["series_state: %s" % state, "src_dir: '%s'" % src.as_posix(), "writable:"]
        lines += ["  - %s" % item for item in writable]
        lines += ["readonly:"]
        lines += ["  - %s" % item for item in readonly]
        _touch(self.root / "contract" / "runtime" / "code_ownership.yaml", "\n".join(lines) + "\n")

    def test_game_code_targets_skip_non_module_dir(self):
        self.assertEqual(self.impl.resolve_game_code_targets({}, self.root), [])

    def test_new_series_drops_common_and_empty_series_keeps_frame(self):
        code_root, _simple, series = self._code_fixture(series="ynmjong", game="feixiaoji")
        game = series / "feixiaoji_server"
        common = series / "common_game"
        frame = code_root / "src" / "mah_frame"
        _touch(game / "a.cpp")
        _touch(common / "b.h")
        _touch(frame / "c.h")
        self._ownership(code_root / "src", "new",
                        ["game_ynmjong/feixiaoji_server", "game_ynmjong/common_game"],
                        ["mah_frame"])
        with patch.object(self.impl, "default_module", return_value=self.root.name):
            targets = {p.resolve() for p in self.impl.resolve_game_code_targets({}, self.root)}
        self.assertIn(series.resolve(), targets)
        self.assertNotIn(frame.resolve(), targets)
        self.assertNotIn(common.resolve(), targets)

    def test_new_series_keeps_unlisted_sibling(self):
        code_root, _simple, series = self._code_fixture(series="ynmjong", game="feixiaoji")
        game = series / "feixiaoji_server"
        common = series / "common_game"
        other = series / "other_server"
        _touch(game / "a.cpp")
        _touch(common / "b.h")
        _touch(other / "keep.cpp")
        self._ownership(code_root / "src", "new",
                        ["game_ynmjong/feixiaoji_server", "game_ynmjong/common_game"],
                        ["mah_frame"])
        with patch.object(self.impl, "default_module", return_value=self.root.name):
            targets = {p.resolve() for p in self.impl.resolve_game_code_targets({}, self.root)}
        self.assertIn(game.resolve(), targets)
        self.assertIn(common.resolve(), targets)
        self.assertNotIn(series.resolve(), targets)
        self.assertNotIn(other.resolve(), targets)

    def test_existing_series_keeps_common(self):
        code_root, _simple, series = self._code_fixture(series="ynmjong", game="feixiaoji")
        game = series / "feixiaoji_server"
        common = series / "common_game"
        _touch(game / "a.cpp")
        _touch(common / "b.h")
        _touch(series / "other_server" / "keep.cpp")
        self._ownership(code_root / "src", "existing",
                        ["game_ynmjong/feixiaoji_server"],
                        ["mah_frame", "game_ynmjong"])
        with patch.object(self.impl, "default_module", return_value=self.root.name):
            targets = {p.resolve() for p in self.impl.resolve_game_code_targets({}, self.root)}
        self.assertIn(game.resolve(), targets)
        self.assertNotIn(common.resolve(), targets)
        self.assertNotIn(series.resolve(), targets)


if __name__ == "__main__":
    unittest.main()

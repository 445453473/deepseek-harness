# -*- coding: utf-8 -*-
"""契约测试：wave 证据迁移只迁移 result 成功且磁盘哈希一致的条目，并保留旧证据。"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

import path_guard

SCRIPT = Path(__file__).with_name("tool-common-migrate-wave.py")
SPEC = importlib.util.spec_from_file_location("tool_common_migrate_wave", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

OLD = "old-run"
NEW = "new-run"
# 连续两批 A→B、B→C 的 run_id。
RUN_A = "gen-a"
RUN_B = "gen-b"
RUN_C = "gen-c"


class MigrateWaveTest(unittest.TestCase):
    def _module(self, root: Path) -> tuple[Path, str, str]:
        module = root / "42324"
        (module / "land-source" / "runtime").mkdir(parents=True)
        (module / "blueprint" / "server").mkdir(parents=True)
        dd_rel = "blueprint/server/dd_data.md"
        file_rel = "land-source/runtime/Data.h"
        (module / dd_rel).write_text("# dd\n", encoding="utf-8")
        (module / file_rel).write_text("// data\n", encoding="utf-8")
        return module, dd_rel, file_rel

    def _wave(self, module: Path, dd_rel: str, file_rel: str, **entry_over) -> dict:
        entry = {
            "result": "pass",
            "dd": dd_rel,
            "dd_sha256": MODULE.dd_digest(dd_rel, module),
            "files": {file_rel: MODULE.content_hash(module / file_rel)},
        }
        entry.update(entry_over)
        for key in entry_over:
            if entry_over[key] is None:
                entry.pop(key, None)
        return {"run_id": OLD, "types": {"data": entry}}

    def _write(self, module: Path, data: dict, name: str = "code_wave_data.yaml") -> Path:
        path = module / "land-source" / "runtime" / name
        path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        return path

    def _read(self, path: Path) -> dict:
        return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}

    def _backup(self, module: Path, run_id: str,
                name: str = "code_wave_data") -> Path:
        return module / "land-source" / "runtime" / ("%s.pre_migrate.%s.yaml" % (name, run_id))

    def test_all_match_migrates(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 0)
            data = self._read(source)
            self.assertEqual(data["run_id"], NEW)
            self.assertEqual(data["migrated_from"], OLD)
            self.assertIn("data", data["types"])
            self.assertEqual(data["redo"], [])

    def test_pass_passed_ok_all_migrate(self):
        for ok in ("pass", "passed", "ok", "PASS"):
            with tempfile.TemporaryDirectory() as d:
                module, dd_rel, file_rel = self._module(Path(d))
                source = self._write(module, self._wave(module, dd_rel, file_rel, result=ok))
                with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                    rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
                self.assertEqual(rc, 0)
                data = self._read(source)
                self.assertIn("data", data["types"])
                self.assertEqual(data["redo"], [])

    def test_fail_result_not_migrated_even_if_hash_matches(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel, result="fail"))
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 0)
            data = self._read(source)
            self.assertNotIn("data", data["types"])
            self.assertIn("data", data["redo"])

    def test_skip_result_not_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel, result="skip"))
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 0)
            data = self._read(source)
            self.assertNotIn("data", data["types"])
            self.assertIn("data", data["redo"])

    def test_missing_result_not_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel, result=None))
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 0)
            data = self._read(source)
            self.assertNotIn("data", data["types"])
            self.assertIn("data", data["redo"])

    def test_redo_list_correct(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            base = {
                "dd": dd_rel,
                "dd_sha256": MODULE.dd_digest(dd_rel, module),
                "files": {file_rel: MODULE.content_hash(module / file_rel)},
            }
            ok = dict(base, result="pass")
            bad = dict(base, result="fail")
            source = self._write(module, {"run_id": OLD, "types": {"data": ok, "core": bad}})
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 0)
            data = self._read(source)
            self.assertEqual(set(data["types"]), {"data"})
            self.assertEqual(data["redo"], ["core"])

    def test_changed_target_not_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            (module / file_rel).write_text("// changed\n", encoding="utf-8")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 0)
            data = self._read(source)
            self.assertEqual(data["migrated_from"], OLD)
            self.assertNotIn("data", data["types"])
            self.assertEqual(data["redo"], ["data"])

    def test_changed_dd_not_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            self._write(module, self._wave(module, dd_rel, file_rel))
            (module / dd_rel).write_text("# dd changed\n", encoding="utf-8")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 0)
            data = self._read(module / "land-source/runtime/code_wave_data.yaml")
            self.assertNotIn("data", data["types"])
            self.assertEqual(data["redo"], ["data"])

    def test_missing_dd_sha_not_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            self._write(module, self._wave(module, dd_rel, file_rel, dd_sha256=None))
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 0)
            self.assertNotIn("data", self._read(module / "land-source/runtime/code_wave_data.yaml")["types"])

    def test_missing_files_not_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            self._write(module, self._wave(module, dd_rel, file_rel, files=None))
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 0)
            self.assertNotIn("data", self._read(module / "land-source/runtime/code_wave_data.yaml")["types"])

    def test_refuse_unknown_output(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            target = module / "land-source" / "runtime" / "other.yaml"
            target.write_text("not a wave record\n", encoding="utf-8")
            before = target.read_text(encoding="utf-8")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW,
                                  "--output", str(target)])
            self.assertEqual(rc, 2)
            self.assertEqual(target.read_text(encoding="utf-8"), before)
            self.assertEqual(self._read(source)["run_id"], OLD)

    def test_refuse_same_generation_output(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            self._write(module, self._wave(module, dd_rel, file_rel))
            target = self._write(module, {"run_id": NEW, "types": {}}, name="current.yaml")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW,
                                  "--output", str(target)])
            self.assertEqual(rc, 2)
            self.assertEqual(self._read(target)["run_id"], NEW)

    def test_dry_run_does_not_write(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            before = source.read_text(encoding="utf-8")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW, "--dry-run"])
            self.assertEqual(rc, 0)
            self.assertEqual(source.read_text(encoding="utf-8"), before)
            self.assertEqual(self._read(source)["run_id"], OLD)
            self.assertFalse(self._backup(module, OLD).exists())
            self.assertFalse(list((module / "land-source/runtime").glob("*.pre_migrate.*.yaml")))

    def test_in_place_creates_backup(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            before = source.read_text(encoding="utf-8")
            backup = self._backup(module, OLD)
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 0)
            self.assertEqual(self._read(source)["run_id"], NEW)
            self.assertTrue(backup.is_file())
            self.assertEqual(backup.read_text(encoding="utf-8"), before)
            self.assertEqual(self._read(backup)["run_id"], OLD)

    def test_in_place_backup_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            backup = self._backup(module, OLD)
            backup.write_text("EARLIEST\n", encoding="utf-8")
            before = source.read_bytes()
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 2)
            self.assertEqual(backup.read_text(encoding="utf-8"), "EARLIEST\n")
            self.assertEqual(source.read_bytes(), before)

    def test_in_place_matching_backup_can_be_reused(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            backup = self._backup(module, OLD)
            backup.write_bytes(source.read_bytes())
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 0)
            self.assertEqual(self._read(source)["run_id"], NEW)

    def test_restore_rejects_wrong_backup_identity(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            before = source.read_bytes()
            backup = self._backup(module, NEW)
            backup.write_bytes(before)
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--restore", NEW])
            self.assertEqual(rc, 2)
            self.assertEqual(source.read_bytes(), before)

    def test_restore_rejects_malformed_backup(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            before = source.read_bytes()
            self._backup(module, NEW).write_text("types: [\n", encoding="utf-8")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--restore", NEW])
            self.assertEqual(rc, 2)
            self.assertEqual(source.read_bytes(), before)

    def test_restore_preserves_current_file_without_identity(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            self._backup(module, OLD).write_bytes(source.read_bytes())
            source.write_text("无法识别的内容\n", encoding="utf-8")
            before = source.read_bytes()
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--restore", OLD])
            self.assertEqual(rc, 2)
            self.assertEqual(source.read_bytes(), before)

    def test_restore_rejects_same_run_different_content(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            self._backup(module, OLD).write_bytes(source.read_bytes())
            source.write_text(source.read_text(encoding="utf-8") + "extra: changed\n", encoding="utf-8")
            before = source.read_bytes()
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--restore", OLD])
            self.assertEqual(rc, 2)
            self.assertEqual(source.read_bytes(), before)

    def test_concurrent_source_change_before_publish_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            original = MODULE.atomic_write

            def concurrent(path, data, **kwargs):
                source.write_text("外部修改\n", encoding="utf-8")
                return original(path, data, **kwargs)

            with patch.object(path_guard, "XTEMP_DIR", Path(d)), patch.object(MODULE, "atomic_write", concurrent):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 2)
            self.assertEqual(source.read_text(encoding="utf-8"), "外部修改\n")

    def test_concurrent_new_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            self._write(module, self._wave(module, dd_rel, file_rel))
            target = module / "land-source/runtime/new.yaml"
            original = MODULE.os.link

            def concurrent(src, dst):
                target.write_text("外部文件\n", encoding="utf-8")
                return original(src, dst)

            with patch.object(path_guard, "XTEMP_DIR", Path(d)), patch.object(MODULE.os, "link", concurrent):
                with self.assertRaises(FileExistsError):
                    MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW, "--output", str(target)])
            self.assertEqual(target.read_text(encoding="utf-8"), "外部文件\n")

    def test_changed_dependency_before_commit_blocks_migration(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            before = source.read_bytes()
            original = MODULE.ensure_backup

            def change_dependency(*args):
                result = original(*args)
                (module / file_rel).write_text("// 外部修改\n", encoding="utf-8")
                return result

            with patch.object(path_guard, "XTEMP_DIR", Path(d)), patch.object(MODULE, "ensure_backup", change_dependency):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(rc, 2)
            self.assertEqual(source.read_bytes(), before)

    def test_interrupt_keeps_old_file_and_backup(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            before = source.read_text(encoding="utf-8")
            backup = self._backup(module, OLD)
            with patch.object(path_guard, "XTEMP_DIR", Path(d)), \
                    patch.object(MODULE.os, "replace", side_effect=OSError("boom")):
                with self.assertRaises(OSError):
                    MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW])
            self.assertEqual(source.read_text(encoding="utf-8"), before)
            self.assertTrue(backup.is_file())
            self.assertEqual(backup.read_text(encoding="utf-8"), before)
            self.assertFalse((module / "land-source/runtime/code_wave_data.yaml.tmp_migrate").exists())

    def test_non_in_place_refuse_existing_output(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            target = self._write(module, {"run_id": OLD, "types": {}}, name="target.yaml")
            before = target.read_text(encoding="utf-8")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW,
                                  "--output", str(target)])
            self.assertEqual(rc, 2)
            self.assertEqual(target.read_text(encoding="utf-8"), before)
            self.assertEqual(self._read(source)["run_id"], OLD)

    def test_non_in_place_writes_without_backup(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            target = module / "land-source" / "runtime" / "target.yaml"
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", NEW,
                                  "--output", str(target)])
            self.assertEqual(rc, 0)
            self.assertEqual(self._read(target)["run_id"], NEW)
            self.assertEqual(self._read(source)["run_id"], OLD)
            self.assertFalse(list((module / "land-source/runtime").glob("*.pre_migrate.*.yaml")))

    def test_run_id_from_start_record(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            source = self._write(module, self._wave(module, dd_rel, file_rel))
            runs = module / "runtime" / "stage_runs"
            runs.mkdir(parents=True)
            (runs / "land-source.start.json").write_text(json.dumps({"run_id": NEW}), encoding="utf-8")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data"])
            self.assertEqual(rc, 0)
            self.assertEqual(self._read(source)["run_id"], NEW)
            self.assertEqual(self._read(source)["migrated_from"], OLD)

    def test_consecutive_generations_backup_by_run_id(self):
        """连续两批 A→B、B→C：各代按旧 run_id 备份且互不覆盖。"""
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            wave = self._wave(module, dd_rel, file_rel)
            wave["run_id"] = RUN_A
            source = self._write(module, wave)
            backup_a = self._backup(module, RUN_A)
            backup_b = self._backup(module, RUN_B)
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc1 = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", RUN_B])
            self.assertEqual(rc1, 0)
            self.assertEqual(self._read(source)["run_id"], RUN_B)
            self.assertTrue(backup_a.is_file())
            self.assertEqual(self._read(backup_a)["run_id"], RUN_A)
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc2 = MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", RUN_C])
            self.assertEqual(rc2, 0)
            self.assertEqual(self._read(source)["run_id"], RUN_C)
            self.assertTrue(backup_a.is_file())
            self.assertEqual(self._read(backup_a)["run_id"], RUN_A)
            self.assertTrue(backup_b.is_file())
            self.assertEqual(self._read(backup_b)["run_id"], RUN_B)

    def test_restore_generation_by_run_id(self):
        """据 <old_run_B> 备份可恢复出 B。"""
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            wave = self._wave(module, dd_rel, file_rel)
            wave["run_id"] = RUN_A
            source = self._write(module, wave)
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", RUN_B])
                MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", RUN_C])
            backup_b = self._backup(module, RUN_B)
            self.assertTrue(backup_b.is_file())
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--restore", RUN_B])
            self.assertEqual(rc, 0)
            self.assertEqual(self._read(source)["run_id"], RUN_B)
            self.assertEqual(self._read(source)["types"], self._read(backup_b)["types"])

    def test_restore_missing_generation_refused(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            self._write(module, self._wave(module, dd_rel, file_rel))
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data", "--restore", RUN_B])
            self.assertEqual(rc, 2)

    def test_restore_dry_run_does_not_write(self):
        with tempfile.TemporaryDirectory() as d:
            module, dd_rel, file_rel = self._module(Path(d))
            wave = self._wave(module, dd_rel, file_rel)
            wave["run_id"] = RUN_A
            source = self._write(module, wave)
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                MODULE.main(["--module-dir", str(module), "--wave", "data", "--run-id", RUN_B])
            before = source.read_text(encoding="utf-8")
            with patch.object(path_guard, "XTEMP_DIR", Path(d)):
                rc = MODULE.main(["--module-dir", str(module), "--wave", "data",
                                  "--restore", RUN_A, "--dry-run"])
            self.assertEqual(rc, 0)
            self.assertEqual(source.read_text(encoding="utf-8"), before)


if __name__ == "__main__":
    unittest.main()

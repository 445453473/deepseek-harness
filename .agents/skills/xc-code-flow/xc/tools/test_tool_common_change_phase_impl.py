# -*- coding: utf-8 -*-
"""Regression: `do_set` must actually invoke the artifact-freshness stamp.

之前的 bug：`_stamp_artifacts_best_effort` 引用未定义的模块级 `HERE`，
被自身的 `except Exception` 吞掉，phase 照常写入但 `artifact_stamps.json`
从未生成。`test_artifact_freshness.py` 只测 `artifact_freshness` 模块本身
（直接调用 `stamp_after_mark`），没有经过 `do_set` 这条真实调用链，所以没
捕获到这个问题。本文件专测这条集成路径。
"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


def _load_impl():
    path = Path(__file__).resolve().parent / "tool-common-change-phase-impl.py"
    spec = importlib.util.spec_from_file_location("change_phase_impl", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class DoSetStampsArtifactsTests(unittest.TestCase):
    def test_do_set_writes_artifact_stamp(self):
        impl = _load_impl()
        with tempfile.TemporaryDirectory() as raw:
            xtemp = Path(raw)
            change = xtemp / "change.yaml"
            change.write_text("id: demoMod\nphase: detailed\n", encoding="utf-8")
            mdir = xtemp / "demoMod"
            mdir.mkdir()
            (mdir / "hld.md").write_text("h\n", encoding="utf-8")

            rc = impl.do_set(str(change), "tasked")
            self.assertEqual(rc, 0)

            stamp_path = mdir / "runtime" / "artifact_stamps.json"
            self.assertTrue(
                stamp_path.is_file(),
                "do_set 之后应生成 runtime/artifact_stamps.json（stamp 未真正生效）",
            )
            stamp = json.loads(stamp_path.read_text(encoding="utf-8"))
            self.assertEqual(stamp["phase"], "tasked")
            self.assertIn("hld.md", stamp["files"])

    def test_do_set_stamp_failure_does_not_block_phase_write(self):
        """打戳基础设施若坏了（如脚本被删），phase 写盘仍必须成功——不得因打戳失败而回退。"""
        impl = _load_impl()
        with tempfile.TemporaryDirectory() as raw:
            xtemp = Path(raw)
            change = xtemp / "change.yaml"
            change.write_text("id: demoMod\nphase: detailed\n", encoding="utf-8")
            mdir = xtemp / "demoMod"
            mdir.mkdir()

            orig_here = impl._here
            try:
                impl._here = lambda: str(xtemp / "does-not-exist")
                rc = impl.do_set(str(change), "tasked")
                self.assertEqual(rc, 0)
                self.assertEqual(impl.get_phase(change.read_text(encoding="utf-8")), "tasked")
            finally:
                impl._here = orig_here


if __name__ == "__main__":
    unittest.main()

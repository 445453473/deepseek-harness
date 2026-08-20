# -*- coding: utf-8 -*-
"""Regression: from-arch 清理不得删模块本地对照工具 ref_compare。"""
from __future__ import annotations

import importlib.util
import shutil
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "tool-da-clean-from-arch-artifacts.py"
    spec = importlib.util.spec_from_file_location("clean_from_arch", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class KeepRefCompareTests(unittest.TestCase):
    def test_clear_keeps_ref_compare_and_specs(self):
        impl = _load()
        # 打印路径用 relative_to(REPO_ROOT)；夹具须落在仓库内（xtemp 已 gitignore）
        module_dir = impl.REPO_ROOT / ".xflow" / "xc" / "xtemp" / "_tmp_keep_ref_compare"
        if module_dir.exists():
            shutil.rmtree(module_dir)
        module_dir.mkdir(parents=True)
        try:
            (module_dir / "spec_index.md").write_text("# spec\n", encoding="utf-8")
            (module_dir / "hld.md").write_text("# hld\n", encoding="utf-8")
            (module_dir / "ref_compare").mkdir()
            (module_dir / "ref_compare" / "compare_ref.py").write_text(
                "# tool\n", encoding="utf-8"
            )
            (module_dir / "protocol").mkdir()
            (module_dir / "protocol" / "x.proto").write_text(
                "syntax=proto3;\n", encoding="utf-8"
            )

            impl.clear_module_from_arch(module_dir, dry=False)

            self.assertTrue((module_dir / "spec_index.md").is_file())
            self.assertTrue((module_dir / "ref_compare" / "compare_ref.py").is_file())
            self.assertFalse((module_dir / "hld.md").exists())
            self.assertFalse((module_dir / "protocol").exists())
        finally:
            if module_dir.exists():
                shutil.rmtree(module_dir)


if __name__ == "__main__":
    unittest.main()

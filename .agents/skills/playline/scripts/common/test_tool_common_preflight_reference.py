# -*- coding: utf-8 -*-
"""参考目录来自调用方已选 profile。"""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
spec = importlib.util.spec_from_file_location("preflight", HERE / "tool-common-preflight.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class PreflightReferenceTest(unittest.TestCase):
    def test_custom_reference_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code = root / "code"
            reference = code / "templates/custom"
            reference.mkdir(parents=True)
            self.assertEqual(mod.configured_reference({"reference_root": "{code_root}/templates/custom"}, root, code), (reference, True))
            self.assertEqual(mod.configured_reference({"reference_root": "{code_root}/missing"}, root, code), (None, True))
            self.assertEqual(mod.configured_reference({}, root, code), (None, False))


if __name__ == "__main__":
    unittest.main()

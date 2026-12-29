# -*- coding: utf-8 -*-
"""契约测试：配置默认值不得占位；番型倍率与 SetFanMult 登记必须一致。"""
from __future__ import annotations

import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-dd-check-value-source.py")
SPEC = importlib.util.spec_from_file_location("dd_value_source", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class ValueSourceTest(unittest.TestCase):
    def _module(self, tmp: str, cfg: str, fan: str):
        server = Path(tmp) / "blueprint" / "server"
        server.mkdir(parents=True)
        (server / "dd_config.md").write_text(cfg, encoding="utf-8")
        (server / "dd_fantype.md").write_text(fan, encoding="utf-8")
        return Path(tmp)

    def test_placeholder_default_rejected(self):
        text = "| key | 默认值 |\n| --- | --- |\n| a | TBD |\n"
        issues = MODULE.config_default_issues(text, "dd_config.md")
        self.assertTrue(issues)

    def test_fanmult_mismatch_detected(self):
        cfg = "| key | 默认值 |\n| --- | --- |\n| a | 1 |\n\n`SetFanMult(kFTA, 2)`\n"
        fan = "| 番名 | 枚举值 | 倍率 | 倍率来源 |\n| --- | --- | --- | --- |\n| 甲 | `kFTA` = `1` | — | 固定:8 |\n"
        with tempfile.TemporaryDirectory() as tmp:
            module = self._module(tmp, cfg, fan)
            server, runtime = module / "blueprint" / "server", module / "blueprint" / "runtime"
            cfg_text = MODULE.read_text(server / "dd_config.md")
            registered = {m.group(1): m.group(2) for m in re.compile(MODULE.DEFAULTS["registry"]).finditer(cfg_text)}
            rows = MODULE.fantype_mult_rows(MODULE.read_text(server / "dd_fantype.md"), set(registered))
            self.assertEqual(rows.get("kFTA"), "8")
            self.assertNotEqual(rows.get("kFTA"), registered.get("kFTA"))

    def test_consistent_passes(self):
        cfg = "`SetFanMult(kFTA, 8)`\n"
        fan = "| 番名 | 枚举值 | 倍率 | 倍率来源 |\n| --- | --- | --- | --- |\n| 甲 | `kFTA` | — | 固定:8 |\n"
        registered = {m.group(1): m.group(2) for m in re.compile(MODULE.DEFAULTS["registry"]).finditer(cfg)}
        rows = MODULE.fantype_mult_rows(fan, set(registered))
        self.assertEqual(rows.get("kFTA"), registered.get("kFTA"))




class ConfigConsumerTest(unittest.TestCase):
    def test_keys_read_from_hld_not_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            module = Path(tmp)
            arch = module / "contract"
            arch.mkdir()
            (arch / "hld_config.md").write_text("| 原卡 ID | JSON 字段名 | 类型 |\n| --- | --- | --- |\n| R-X-01 | foo_bar | bool |\n", encoding="utf-8")
            self.assertEqual(MODULE.load_config_keys(module), ["foo_bar"])

    def test_unused_key_detected(self):
        self.assertEqual(MODULE.unused_config_keys(['foo_bar'], {'dd_step_x.md': 'GetBaz()'}), ['foo_bar'])

    def test_getter_counts_as_consumer(self):
        self.assertEqual(MODULE.unused_config_keys(['foo_bar'], {'dd_step_x.md': 'GetFooBar()'}), [])

    def test_literal_key_counts_as_consumer(self):
        self.assertEqual(MODULE.unused_config_keys(['foo_bar'], {'dd_step_x.md': '读取 foo_bar'}), [])

if __name__ == "__main__":
    unittest.main(verbosity=2)

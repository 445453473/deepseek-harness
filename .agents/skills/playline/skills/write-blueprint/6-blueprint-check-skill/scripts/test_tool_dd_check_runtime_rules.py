# -*- coding: utf-8 -*-
"""阶段口径表负向用例：非法 payers / inherits 非法键 / 旧式五段兼容。"""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "tool-dd-check-runtime-rules.py")


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


class RuntimeRulesTest(unittest.TestCase):
    def _run(self, root):
        return subprocess.run([sys.executable, SCRIPT, "--module-dir", root, "--gate"], capture_output=True, text=True)

    def test_settle_bad_payers(self):
        with tempfile.TemporaryDirectory() as root:
            _w(os.path.join(root, "blueprint", "server", "dd_step_result.md"), "# result\n")
            _w(os.path.join(root, "blueprint", "server", "dd_define.md"), "enum E { kSettleItemA = 1 };\n")
            _w(os.path.join(root, "blueprint", "runtime", "settle_matrix.yaml"), (
                "version: 1\nenum_source: blueprint/server/dd_define.md\nenum_prefix: kSettleItem\n"
                "items:\n  - {id: kSettleItemA, name: A, payers: bad, mult_source: nope, cap: 1, relation: x}\n"))
            r = self._run(root)
            self.assertEqual(r.returncode, 1, r.stdout)

    def test_zhuang_bad_override_key(self):
        with tempfile.TemporaryDirectory() as root:
            _w(os.path.join(root, "blueprint", "server", "dd_step_zhuang.md"), "# zhuang\n")
            _w(os.path.join(root, "blueprint", "runtime", "zhuang_fsm.yaml"), (
                "version: 1\ninherits: base/steps/fact-zhuang\noverrides:\n  foo: {a: 1}\n"))
            r = self._run(root)
            self.assertEqual(r.returncode, 1, r.stdout)

    def test_zhuang_legacy_full_ok(self):
        with tempfile.TemporaryDirectory() as root:
            _w(os.path.join(root, "blueprint", "server", "dd_step_zhuang.md"), "# zhuang\n")
            _w(os.path.join(root, "blueprint", "runtime", "zhuang_fsm.yaml"), (
                "version: 1\n"
                "first: {source: config}\nnext: {rule: winner}\n"
                "lian_zhuang: {condition: huang_zhuang}\nlast_round: {source: round_count}\n"
                "end: {call: SendEndGame}\n"))
            r = self._run(root)
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_window_checks_hld_stage_and_messages(self):
        with tempfile.TemporaryDirectory() as root:
            _w(os.path.join(root, "contract", "hld_flow.md"), "| Step | 前一步 |\n| --- | --- |\n| play | start |\n")
            _w(os.path.join(root, "contract", "hld_proto.md"), "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n| MsgChoice | 1 | C→S | ② | request | value |\n")
            window = os.path.join(root, "blueprint", "runtime", "window_matrix.yaml")
            _w(window, "windows:\n  - {id: choice, opens_at: play, submit_message: MsgChoice, result_message: '—', can_hu: true, can_peng: false}\n")
            r = self._run(root)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            _w(window, "windows:\n  - {id: choice, opens_at: missing, submit_message: MsgUnknown, result_message: '—', can_hu: true, can_peng: false}\n")
            r = self._run(root)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            report = open(os.path.join(root, "blueprint", "runtime", "runtime_rules_check.md"), encoding="utf-8").read()
            self.assertIn("MsgUnknown", report)
            self.assertIn("missing", report)


if __name__ == "__main__":
    unittest.main()

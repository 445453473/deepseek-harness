from pathlib import Path
# -*- coding: utf-8 -*-
"""owner-conflict 闸门：多篇定义 / Set 多写 / 焊装越权 三类必须命中，decided 裁定可豁免。"""

import importlib.util
import io
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "tool-dd-check-owner-conflict.py")
SPEC = importlib.util.spec_from_file_location("owner_conflict", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _run(module):
    r = subprocess.run([sys.executable, SCRIPT, "--module-dir", module, "--gate"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    report = os.path.join(module, "blueprint", "runtime", "owner_conflict.md")
    body = ""
    if os.path.isfile(report):
        with io.open(report, encoding="utf-8") as fh:
            body = fh.read()
    return r.returncode, r.stdout + body


class OwnerConflictTest(unittest.TestCase):
    def test_autoproperty_uses_accessor_name(self):
        text = "AutoProperty(int16_t, zhuang_seat, Zhuang);\nAutoProperty(TMah, just_take, JustTake);\n"
        names = MODULE.header_api_names(text)
        self.assertIn("SetZhuang", names)
        self.assertIn("SetJustTake", names)
        self.assertNotIn("SetZhuang_seat", names)


    def _module(self, root, docs, decisions=""):
        server = os.path.join(root, "blueprint", "server")
        _w(os.path.join(server, "dd_init.md"), "### `InitStep`\n1. `CreateStep<A>(gi)`\n")
        for name, text in docs.items():
            _w(os.path.join(server, name), text)
        if decisions:
            _w(os.path.join(root, "blueprint", "runtime", "design_decisions.yaml"), decisions)

    def test_duplicate_slot(self):
        with tempfile.TemporaryDirectory() as root:
            self._module(root, {
                "dd_a.md": "### `FooStep::Run`\n1. x\n",
                "dd_b.md": "### `FooStep::Run`\n1. y\n",
            })
            rc, out = _run(root)
            self.assertEqual(rc, 1, out)
            self.assertIn("FooStep::Run", out)

    def test_multi_writer(self):
        with tempfile.TemporaryDirectory() as root:
            self._module(root, {
                "dd_data.md": "| `Foo` | `SetFoo` |\n",
                "dd_step_a.md": "1. `GetSvrData()->SetFoo(1)`\n",
                "dd_step_b.md": "1. `GetSvrData()->SetFoo(2)`\n",
            })
            rc, out = _run(root)
            self.assertEqual(rc, 0, out)

    def test_weld_overreach(self):
        with tempfile.TemporaryDirectory() as root:
            self._module(root, {"dd_step_a.md": "1. `CreateStep<X>(gi)`\n"})
            rc, out = _run(root)
            self.assertEqual(rc, 1, out)
            self.assertIn("CreateStep", out)

    def test_unregistered_mutator(self):
        with tempfile.TemporaryDirectory() as root:
            self._module(root, {"dd_step_a.md": "1. `GetSvrData()->SetFoo(1)`\n"})
            rc, out = _run(root)
            self.assertEqual(rc, 1, out)
            self.assertIn("SetFoo", out)

    def test_registered_mutator(self):
        with tempfile.TemporaryDirectory() as root:
            self._module(root, {
                "dd_data.md": "| `F` | `SetFoo` |\n",
                "dd_step_a.md": "1. `GetSvrData()->SetFoo(1)`\n",
            })
            rc, out = _run(root)
            self.assertEqual(rc, 0, out)

    def test_decided_waiver(self):
        with tempfile.TemporaryDirectory() as root:
            self._module(
                root,
                {"dd_a.md": "### `FooStep::Run`\n1. x\n", "dd_b.md": "### `FooStep::Run`\n1. y\n"},
                decisions="version: 1\ndecisions:\n  - id: Q-1\n    status: decided\n"
                          "    evidence: dd_a.md#FooStep::Run\n    decision: x\n    code_status: pending\n",
            )
            rc, out = _run(root)
            self.assertEqual(rc, 0, out)

    def test_stale_symbol_index_detected(self):
        with tempfile.TemporaryDirectory() as root:
            self._module(root, {"dd_step_a.md": "### `A::Run`\n"})
            runtime = os.path.join(root, "blueprint", "runtime")
            os.makedirs(os.path.join(runtime, "symbol_index"), exist_ok=True)
            idx = os.path.join(runtime, "symbol_index", "a.yaml")
            _w(idx, "version: 1\ntype: a\nfile: dd_step_a.md\nhash: deadbeef\nsymbols: [A::Run]\n")
            rc, out = _run(root)
            self.assertEqual(rc, 1, out)
            self.assertIn("符号索引已过期", out)

    def test_field_op_duplicates(self):
        text = (
            "| 字段 | 写口 |\n| --- | --- |\n"
            "| BankerLao | SetBankerLao / SetBankerLevel |\n"
        )
        issues = MODULE.field_op_duplicates(text)
        self.assertTrue(issues)
        self.assertIn("BankerLao", issues[0])

    def test_symbol_index_written(self):
        with tempfile.TemporaryDirectory() as root:
            self._module(root, {"dd_step_a.md": "### `A::Run`\n1. `GetSvrData()->SetFoo(1)`\n"})
            runtime = Path(root) / "blueprint" / "runtime"
            # 通过脚本注册路径生成索引
            r = subprocess.run([sys.executable, os.path.join(HERE, "tool-dd-check-blueprint.py"),
                                "--module-dir", root, "--register"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(r.returncode, 0, r.stdout)
            idx = runtime / "symbol_index" / "a.yaml"
            self.assertTrue(idx.is_file())
            body = idx.read_text(encoding="utf-8")
            self.assertIn("A::Run", body)
            self.assertNotIn("SetFoo", body)



if __name__ == "__main__":
    unittest.main(verbosity=2)

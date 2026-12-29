# -*- coding: utf-8 -*-
"""blueprint ownership 闸门：落点 / target_h / target_cpp 必须与 code_ownership.writable 一致。"""

import io
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "tool-dd-check-ownership.py")

GAME = "src/game_x/x_server/game_init.cpp"
COMMON = "src/game_x/common_game/common_game_define.h"
FRAME = "src/mah_frame/base/step.h"


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _module(root, landing, strategy="调整", target=GAME, ownership="existing"):
    _w(
        os.path.join(root, "blueprint", "server", "dd_step_a.md"),
        "| 原子项 ID | 功能点 ID | 一句话 | 符号 | 策略 | 落点 | target_h | target_cpp |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        "| A | F | x | XStep | %s | %s | %s | — |\n" % (strategy, landing, target),
    )
    if ownership == "existing":
        body = (
            "version: 1\nseries_state: existing\nwritable:\n- game_x/x_server\n"
            "readonly:\n- mah_frame\n- game_x\n"
        )
    elif ownership == "new":
        body = (
            "version: 1\nseries_state: new\nwritable:\n- game_x/common_game\n"
            "- game_x/x_server\nreadonly:\n- mah_frame\n"
        )
    else:
        body = ""
    if body:
        _w(os.path.join(root, "blueprint", "runtime", "code_ownership.yaml"), body)


def _run(root):
    r = subprocess.run(
        [sys.executable, SCRIPT, "--module-dir", root, "--gate"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    report = os.path.join(root, "blueprint", "runtime", "ownership_check.md")
    body = ""
    if os.path.isfile(report):
        with io.open(report, encoding="utf-8") as fh:
            body = fh.read()
    return r.returncode, r.stdout + body


class OwnershipCheckTest(unittest.TestCase):
    def test_game_landing_to_game_is_allowed(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "③", "调整", GAME, "existing")
            rc, out = _run(root)
            self.assertEqual(rc, 0, out)

    def test_game_landing_to_common_is_blocked(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "③", "调整", COMMON, "existing")
            rc, out = _run(root)
            self.assertEqual(rc, 1, out)
            self.assertIn("非 writable", out)

    def test_existing_series_landing_is_blocked(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "②", "调整", COMMON, "existing")
            rc, out = _run(root)
            self.assertEqual(rc, 1, out)
            self.assertIn("existing", out)

    def test_new_series_landing_is_allowed(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "②", "调整", COMMON, "new")
            rc, out = _run(root)
            self.assertEqual(rc, 0, out)

    def test_framework_landing_is_blocked(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "①", "新增", FRAME, "new")
            rc, out = _run(root)
            self.assertEqual(rc, 1, out)
            self.assertIn("框架", out)

    def test_missing_target_is_blocked(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "③", "调整", "—", "existing")
            rc, out = _run(root)
            self.assertEqual(rc, 1, out)
            self.assertIn("target_h", out)

    def test_reuse_is_ignored(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "②", "复用", COMMON, "existing")
            rc, out = _run(root)
            self.assertEqual(rc, 0, out)

    def test_missing_ownership_is_blocked(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "③", "调整", GAME, "")
            rc, out = _run(root)
            self.assertEqual(rc, 1, out)
            self.assertIn("code_ownership", out)


if __name__ == "__main__":
    unittest.main()

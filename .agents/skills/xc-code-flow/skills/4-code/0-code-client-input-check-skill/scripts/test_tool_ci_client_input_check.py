# -*- coding: utf-8 -*-
"""契约测试：客户端输入校验脚本的缺口识别。"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-ci-client-input-check.py")
SPEC = importlib.util.spec_from_file_location("tool_ci_client_input_check", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)
REPO_ROOT = Path(__file__).resolve().parents[4]
MODULE._repo_root = lambda _module_dir: REPO_ROOT


class ClientInputCheckTest(unittest.TestCase):
    def _module(self, root: Path) -> Path:
        module = root / "42324"
        (module / "2-arch" / "protocol").mkdir(parents=True)
        (module / "3-design" / "client").mkdir(parents=True)
        (module / "3-design" / "client" / "cmd").mkdir(parents=True)
        return module

    def test_collect_missing(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            gaps = MODULE._collect(module)
            kinds = {g["kind"] for g in gaps}
            self.assertIn("missing_file", kinds)
            self.assertIn("cmd_dir_missing", kinds)
            self.assertIn("proto_missing", kinds)

    def test_collect_pass(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            for rel in ("3-design/client/M-client-define.md",
                        "3-design/client/M-client-game-data.md",
                        "3-design/client/M-client-interaction.md",
                        "3-design/client/M-client-protocol.md",
                        "3-design/client/M-client-cmd.md",
                        "3-design/client/cmd/MsgStartCmd.md"):
                path = module / rel
                path.write_text("# ok\n", encoding="utf-8")
            (module / "2-arch" / "protocol" / "game.proto").write_text("syntax = \"proto3\";\n", encoding="utf-8")
            gaps = MODULE._collect(module)
            file_kinds = {"missing_file", "empty_file", "placeholder", "cmd_dir_missing", "proto_missing"}
            self.assertFalse([g for g in gaps if g.get("kind") in file_kinds])

    def test_empty_cmd_section_skips_cmd_requirement(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            for rel in ("3-design/client/M-client-define.md",
                        "3-design/client/M-client-game-data.md",
                        "3-design/client/M-client-interaction.md",
                        "3-design/client/M-client-cmd.md"):
                (module / rel).write_text("# ok\n", encoding="utf-8")
            (module / "3-design/client/M-client-protocol.md").write_text(
                "# 协议\n\n### 4.1 局内 Cmd 清单（S→C）\n| 文件 | 类名 |\n| --- | --- |\n", encoding="utf-8"
            )
            (module / "2-arch" / "protocol" / "game.proto").write_text("syntax = \"proto3\";\n", encoding="utf-8")
            gaps = MODULE._collect(module)
            self.assertNotIn("cmd_dir_missing", {g["kind"] for g in gaps})

    def test_nonempty_cmd_section_requires_cmd(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            for rel in ("3-design/client/M-client-define.md",
                        "3-design/client/M-client-game-data.md",
                        "3-design/client/M-client-interaction.md",
                        "3-design/client/M-client-cmd.md"):
                (module / rel).write_text("# ok\n", encoding="utf-8")
            (module / "3-design/client/M-client-protocol.md").write_text(
                "# 协议\n\n### 4.1 局内 Cmd 清单（S→C）\n| 文件 | 类名 |\n| --- | --- |\n| MsgX.ts | MsgXCmd |\n",
                encoding="utf-8",
            )
            (module / "2-arch" / "protocol" / "game.proto").write_text("syntax = \"proto3\";\n", encoding="utf-8")
            gaps = MODULE._collect(module)
            self.assertIn("cmd_dir_missing", {g["kind"] for g in gaps})

    def test_placeholder_detected(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            for rel in ("3-design/client/M-client-define.md",
                        "3-design/client/M-client-game-data.md",
                        "3-design/client/M-client-interaction.md",
                        "3-design/client/M-client-protocol.md",
                        "3-design/client/M-client-cmd.md",
                        "3-design/client/cmd/MsgStartCmd.md"):
                (module / rel).write_text("# ok\n", encoding="utf-8")
            (module / "3-design/client/M-client-interaction.md").write_text("## 1. 交互步骤\nTBD\n", encoding="utf-8")
            (module / "2-arch" / "protocol" / "game.proto").write_text("syntax = \"proto3\";\n", encoding="utf-8")
            gaps = MODULE._collect(module)
            self.assertIn("placeholder", {g["kind"] for g in gaps})

    def test_design_lane_required_then_stale(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            gaps = MODULE._collect(module)
            self.assertIn("design_lane_missing", {g["kind"] for g in gaps})
            tool_dir = REPO_ROOT / "xc" / "tools" / "common"
            if str(tool_dir) not in sys.path:
                sys.path.insert(0, str(tool_dir))
            from stage_snapshot import snapshot
            current = snapshot(module, "3-design", "client")["artifacts"]
            lane = module / "runtime" / "lane_done" / "3-design.client.json"
            lane.parent.mkdir(parents=True)
            lane.write_text(json.dumps({
                "status": "pass", "gate_passed": True, "lane": "client",
                "artifacts_snapshot": current,
            }), encoding="utf-8")
            gaps = MODULE._collect(module)
            kinds = {g["kind"] for g in gaps}
            self.assertNotIn("design_lane_missing", kinds)
            self.assertNotIn("design_lane_stale", kinds)
            (module / "3-design" / "client" / "extra.md").write_text("x\n", encoding="utf-8")
            gaps = MODULE._collect(module)
            self.assertIn("design_lane_stale", {g["kind"] for g in gaps})


if __name__ == "__main__":
    unittest.main()

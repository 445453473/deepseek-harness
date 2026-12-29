# -*- coding: utf-8 -*-
"""真值索引负向用例：缺 ② 消息 / 下游引用未登记消息 必须失败。"""

import io
import os
import subprocess
import sys
import tempfile
import unittest
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "tool-arch-truth-index.py")


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def _module(root, registry, proto, extra_doc=None):
    rows = yaml.safe_load(registry).get("protocol") or []
    lines = ["## 协议冻结", "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |",
             "| --- | --- | --- | --- | --- | --- |"]
    for row in rows:
        lines.append("| %s | %s | S→C | %s | %s | %s |" % (
            row.get("name", ""), row.get("xyid", "—"), row.get("layer", ""),
            row.get("role", "state"), ", ".join(row.get("fields") or []) or "—"))
    _w(os.path.join(root, "contract", "hld_proto.md"), "\n".join(lines) + "\n")
    _w(os.path.join(root, "contract", "hld_config.md"),
       "## 配置\n| JSON 字段名 | 类型 |\n| --- | --- |\n| count | int32 |\n")
    _w(os.path.join(root, "contract", "runtime", "slot_vocab.yaml"), "relink_order: [Start]\n")
    _w(os.path.join(root, "contract", "hld_flow.md"),
       "| 原子项 ID | 功能点 ID | 序 | Step | 前一步 | 后一步 |\n| --- | --- | --- | --- | --- | --- |\n| a | b | 1 | start | — | — |\n")
    _w(os.path.join(root, "contract", "protocol", "p.proto"), proto)
    if extra_doc:
        _w(os.path.join(root, "blueprint", "server", "dd_step_hu.md"), extra_doc)


class TruthIndexTest(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([sys.executable, SCRIPT, *args, "--gate"], capture_output=True, text=True)

    def test_ok(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root,
                    "version: 1\nprotocol:\n  - {id: MSG-A, name: MsgA, layer: '②', role: state, xyid: 1281}\n",
                    "message MsgA { enum MSGID { ID = 1281; } string f = 1; }\n")
            r = self._run("--module-dir", root)
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_report_dir_keeps_upstream_report(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root,
                    "version: 1\nprotocol:\n  - {id: MSG-A, name: MsgA, layer: '\u2461', role: state, xyid: 1281}\n",
                    "message MsgA { enum MSGID { ID = 1281; } string f = 1; }\n")
            out = os.path.join(root, "blueprint", "runtime")
            r = self._run("--module-dir", root, "--report-dir", out)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertTrue(os.path.isfile(os.path.join(out, "truth_index_check.md")))
            self.assertFalse(os.path.isfile(os.path.join(root, "contract", "runtime", "truth_index_check.md")))

    def test_missing_b_message(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root,
                    "version: 1\nprotocol:\n"
                    "  - {id: MSG-A, name: MsgA, layer: '②', role: state, xyid: 1281}\n"
                    "  - {id: MSG-B, name: MsgB, layer: '②', role: state, xyid: 1282}\n",
                    "message MsgA { enum MSGID { ID = 1281; } string f = 1; }\n")
            r = self._run("--module-dir", root)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("MsgB", r.stdout + open(os.path.join(root, "contract", "runtime", "truth_index_check.md"),
                                                  encoding="utf-8").read())

    def test_check_rejects_stale_or_missing_index(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root,
                    "version: 1\nprotocol:\n  - {id: MSG-A, name: MsgA, layer: '③', role: state, xyid: 1281}\n",
                    "message MsgA {\n enum MSGID { ID = 1281; }\n string first = 1;\n}\n")
            self.assertNotEqual(self._run("--module-dir", root, "--check").returncode, 0)
            self.assertEqual(self._run("--module-dir", root).returncode, 0)
            self.assertEqual(self._run("--module-dir", root, "--check").returncode, 0)
            _w(os.path.join(root, "contract", "protocol", "p.proto"),
               "message MsgA {\n enum MSGID { ID = 1281; }\n string first = 1;\n string second = 2;\n}\n")
            self.assertNotEqual(self._run("--module-dir", root, "--check").returncode, 0)

    def test_verify_dir_unknown_ref(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root,
                    "version: 1\nprotocol:\n  - {id: MSG-A, name: MsgA, layer: '②', role: state, xyid: 1281}\n",
                    "message MsgA { enum MSGID { ID = 1281; } string f = 1; }\n",
                    extra_doc="- 引用 `MSG-NOT_EXIST` 落行\n")
            r = self._run("--module-dir", root, "--verify-dir", os.path.join(root, "blueprint", "server"))
            self.assertEqual(r.returncode, 1, r.stdout)

    def test_series_baseline_message_allowed(self):
        """系列 ② 消息定义在 code_root，模块只读复用：冻结基线里有即可，不要求在模块 proto 复写。"""
        with tempfile.TemporaryDirectory() as tmp:
            module = os.path.join(tmp, "42324")
            os.makedirs(module)
            _module(module,
                    "version: 1\nprotocol:\n"
                    "  - {id: MSG-A, name: MsgA, layer: '\u2461', role: state, xyid: 1281}\n"
                    "  - {id: MSG-B, name: MsgB, layer: '\u2461', role: state, xyid: 1282}\n",
                    "message MsgA { enum MSGID { ID = 1281; } string f = 1; }\n")
            stable = os.path.join(tmp, "stable", "hzmj", "42324")
            os.makedirs(stable)
            with io.open(os.path.join(tmp, "change.yaml"), "w", encoding="utf-8") as fh:
                fh.write("game_info:\n  logic_series: hzmj\n")
            with io.open(os.path.join(stable, "proto_baseline.json"), "w", encoding="utf-8") as fh:
                fh.write('{"version": 1, "series": "hzmj", "messages": {"MsgB": ["seat"]}}')
            r = self._run("--module-dir", module)
            self.assertEqual(r.returncode, 0, r.stdout)
            import yaml
            with open(os.path.join(module, "contract", "runtime", "truth_index.yaml"), encoding="utf-8") as fh:
                msg = yaml.safe_load(fh)["messages"]["MsgB"]
            self.assertEqual(msg["fields"], ["seat"])
            self.assertEqual(msg["fields_source"], "series_baseline")

    def test_reused_fields_keep_explicit_sources(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "version: 1\nprotocol:\n"
                    "  - {id: MSG-FRAME, name: MsgFrame, layer: '①', fields: [seat]}\n"
                    "  - {id: MSG-PLAY, name: MsgPlay, layer: '③', xyid: 1001}\n",
                    "message MsgPlay {\n enum MSGID { ID = 1001; }\n string value = 1;\n}\n")
            r = self._run("--module-dir", root)
            self.assertEqual(r.returncode, 0, r.stdout)
            import yaml
            index = yaml.safe_load(open(os.path.join(root, "contract", "runtime", "truth_index.yaml"), encoding="utf-8"))
            self.assertEqual(index["messages"]["MsgFrame"]["fields"], ["seat"])
            self.assertEqual(index["messages"]["MsgFrame"]["fields_source"], "hld_proto")
            self.assertEqual(index["messages"]["MsgPlay"]["fields_source"], "proto:p.proto")

    def test_duplicate_names_are_reported(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "version: 1\nprotocol:\n"
                    "  - {id: MSG-A, name: MsgA, layer: '③', xyid: 1001}\n"
                    "  - {id: MSG-B, name: MsgA, layer: '③', xyid: 1001}\n",
                    "message MsgA {\n enum MSGID { ID = 1001; }\n string value = 1;\n}\n")
            _w(os.path.join(root, "contract", "protocol", "q.proto"),
               "message MsgA {\n string value = 1;\n}\n")
            r = self._run("--module-dir", root)
            self.assertEqual(r.returncode, 1, r.stdout)
            report = open(os.path.join(root, "contract", "runtime", "truth_index_check.md"), encoding="utf-8").read()
            self.assertIn("proto 消息重名", report)
            self.assertIn("协议消息重复", report)

    def test_missing_hld_fails_closed(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "protocol: []\n", "")
            os.unlink(os.path.join(root, "contract", "hld_proto.md"))
            result = self._run("--module-dir", root)
            self.assertEqual(result.returncode, 1, result.stdout)
            with open(os.path.join(root, "contract", "runtime", "truth_index_check.md"), encoding="utf-8") as fh:
                self.assertIn("hld_proto.md", fh.read())

    def test_config_index_uses_hld_and_invalidates_when_changed(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "protocol: []\n", "")
            self.assertEqual(self._run("--module-dir", root).returncode, 0)
            index = yaml.safe_load(open(os.path.join(root, "contract", "runtime", "truth_index.yaml"), encoding="utf-8"))
            self.assertEqual(index["config_keys"], ["count"])
            _w(os.path.join(root, "contract", "hld_config.md"),
               "## 配置\n| JSON 字段名 | 类型 |\n| --- | --- |\n| changed | int32 |\n")
            self.assertNotEqual(self._run("--module-dir", root, "--check").returncode, 0)
            os.unlink(os.path.join(root, "contract", "hld_config.md"))
            self.assertNotEqual(self._run("--module-dir", root).returncode, 0)

    def test_stages_fall_back_to_flow_without_slot_vocab(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "protocol: []\n", "")
            os.unlink(os.path.join(root, "contract", "runtime", "slot_vocab.yaml"))
            result = self._run("--module-dir", root)
            self.assertEqual(result.returncode, 0, result.stdout)
            index = yaml.safe_load(open(os.path.join(root, "contract", "runtime", "truth_index.yaml"), encoding="utf-8"))
            self.assertEqual(index["stages"], ["start"])

    def test_excluded_both_scope_fails(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "protocol: []\n", "")
            _w(os.path.join(root, "contract", "hld_config.md"),
               "| JSON 字段名 | 类型 | 作用域 | 处置 |\n| --- | --- | --- | --- |\n"
               "| count | int32 | both | 新增 |\n| player_count | int32 | both | 排除 |\n")
            result = self._run("--module-dir", root)
            self.assertEqual(result.returncode, 1, result.stdout)
            report = open(os.path.join(root, "contract", "runtime", "truth_index_check.md"), encoding="utf-8").read()
            self.assertIn("排除项不能标作用域 both：player_count", report)
            self.assertNotIn("排除项不能标作用域 both：count", report)

    def test_excluded_config_key_not_indexed(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "protocol: []\n", "")
            _w(os.path.join(root, "contract", "hld_config.md"),
               "| JSON 字段名 | 类型 | 处置 |\n| --- | --- | --- |\n"
               "| count | int32 | 新增 |\n| round_count | int32 | 排除 |\n")
            self.assertEqual(self._run("--module-dir", root).returncode, 0)
            index = yaml.safe_load(open(os.path.join(root, "contract", "runtime", "truth_index.yaml"), encoding="utf-8"))
            self.assertEqual(index["config_keys"], ["count"])

    def test_malformed_config_table_fails_closed(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "protocol: []\n", "")
            _w(os.path.join(root, "contract", "hld_config.md"),
               "| JSON 字段名 | 类型 |\n| --- | --- |\n| count | int32 | 多余 |\n")
            result = self._run("--module-dir", root)
            self.assertEqual(result.returncode, 1, result.stdout)

    def test_config_table_allows_escaped_pipe(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root, "protocol: []\n", "")
            _w(os.path.join(root, "contract", "hld_config.md"),
               "| JSON 字段名 | 类型 | 说明 |\n| --- | --- | --- |\n| count | int32 | 甲\\|乙 |\n")
            self.assertEqual(self._run("--module-dir", root).returncode, 0)



if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""tool-ci-coverage-report：点名 vs 未点名条数，且不回写详设 runtime。"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "ci_coverage_report", SCRIPT_DIR / "tool-ci-coverage-report.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

_SPEC = """## 1. 功能点

| 功能点 ID | 功能点 | 整体需求说明 | 范围与边界 | 服务端职责 | 客户端职责 | 协作边界 |
| --- | --- | --- | --- | --- | --- | --- |
| `FP-FLOW-001` | 开局 | x | x | 定庄 | 展示 | x |

## 2. 原子需求

| 编号 | 功能点 ID | 节点 | 初始条件 | 流转条件 | 下一节点 | 异常处理 | 来源文件 | 来源定位 | 原文摘录 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `FLOW-001` | `FP-FLOW-001` | 入座 | a | b | c | 无 | f | l | t |
| `FLOW-002` | `FP-FLOW-001` | 码牌 | a | b | c | 无 | f | l | t |
"""

_UI = """## 1. 功能点

| 功能点 ID | 功能点 | 整体需求说明 | 范围与边界 | 服务端职责 | 客户端职责 | 协作边界 |
| --- | --- | --- | --- | --- | --- | --- |
| `FP-UI-001` | 展示 | x | x | | 展示 | x |

## 2. 原子需求

| 编号 | 功能点 ID | 节点 | 初始条件 | 流转条件 | 下一节点 | 异常处理 | 来源文件 | 来源定位 | 原文摘录 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `UI-001` | `FP-UI-001` | 动画 | a | b | c | 无 | f | l | t |
"""

_DD = """## 1. 清单

| 编号 | 一句话 |
| --- | --- |
| FLOW-001 | 入座 |

## 2. 函数蓝图

1. FLOW-001 写入。

## 3. 禁令

- 禁止把 FLOW-002 写进禁令当点名。
"""


class CoverageReportTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        spec = self.root / "brief"
        spec.mkdir()
        (spec / "spec_flow.md").write_text(_SPEC, encoding="utf-8")
        (spec / "spec_ui.md").write_text(_UI, encoding="utf-8")
        server = self.root / "blueprint" / "server"
        server.mkdir(parents=True)
        (server / "dd_logic.md").write_text(_DD, encoding="utf-8")
        runtime = self.root / "blueprint" / "runtime"
        runtime.mkdir(parents=True)
        (runtime / "owned_ids_unrouted.md").write_text(
            "# 已登记编号 unrouted\n\n- `FLOW-002` 码牌\n", encoding="utf-8"
        )
        (runtime / "blueprint_gaps.md").write_text(
            "# 详设交卷缺口\n\n## unrouted\n- `FLOW-002`\n\nREDISPATCH:\n",
            encoding="utf-8",
        )
        code_rt = self.root / "land-source" / "runtime"
        code_rt.mkdir(parents=True)
        (code_rt / "analyze_phase1.md").write_text(
            "# 写码后分析报告\n\n## 总判\n\n能走到局终。\n\n## 一 · 过\n\n- SetFirstStep 在。\n",
            encoding="utf-8",
        )
        self.report = code_rt / "coverage_report.md"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_hld_changes_invalidate_human_audit_basis(self) -> None:
        arch = self.root / "contract"
        arch.mkdir()
        hld = arch / "hld_proto.md"
        hld.write_text("初始冻结", encoding="utf-8")
        args = (self.root, self.report, self.report, "", "", "")
        first = MODULE._audit_basis(*args)
        self.assertEqual(first, MODULE._audit_basis(*args))
        hld.write_text("更新冻结", encoding="utf-8")
        self.assertNotEqual(first, MODULE._audit_basis(*args))

    def test_other_hld_affects_audit_but_arch_intermediate_does_not(self) -> None:
        arch = self.root / "contract"
        runtime = arch / "runtime"
        runtime.mkdir(parents=True)
        hld = arch / "hld_flow.md"
        hld.write_text("概要", encoding="utf-8")
        registry = runtime / "registry.yaml"
        registry.write_text("旧版本", encoding="utf-8")
        args = (self.root, self.report, self.report, "", "", "")
        first = MODULE._audit_basis(*args)
        registry.write_text("中间产物变化", encoding="utf-8")
        self.assertEqual(first, MODULE._audit_basis(*args))
        hld.write_text("概要变化", encoding="utf-8")
        self.assertNotEqual(first, MODULE._audit_basis(*args))

    def test_routes_one_and_keeps_unrouted(self) -> None:
        rc = MODULE.main(
            [
                "--module-dir",
                str(self.root),
                "--analyze-report",
                str(self.root / "land-source" / "runtime" / "analyze_phase1.md"),
                "--design-gaps",
                str(self.root / "blueprint" / "runtime" / "blueprint_gaps.md"),
                "--design-unrouted",
                str(self.root / "blueprint" / "runtime" / "owned_ids_unrouted.md"),
                "--report",
                str(self.report),
            ]
        )
        self.assertEqual(rc, 0)
        text = self.report.read_text(encoding="utf-8")
        self.assertIn("未点名 1", text)
        self.assertIn("半漏 1 个", text)
        self.assertIn("`FLOW-002` t", text)
        self.assertIn("能走到局终", text)
        self.assertIn("（人工说明：主 Agent 必须按 rules 全量核对后改写本节。只留这句话视为本步失败。）", text)
        self.assertNotIn("详设已落盘未点名账", text)
        self.assertNotIn("## unrouted", text)
        self.assertNotIn("`UI-001`", text.split("## 未点名编号")[1].split("## 质量")[0])
        leftover = (self.root / "blueprint" / "runtime" / "owned_ids_unrouted.md").read_text(
            encoding="utf-8"
        )
        self.assertEqual(leftover, "# 已登记编号 unrouted\n\n- `FLOW-002` 码牌\n")
        gate_spec = importlib.util.spec_from_file_location(
            "ci_coverage_gate", SCRIPT_DIR / "tool-ci-coverage-gate.py"
        )
        gate = importlib.util.module_from_spec(gate_spec)
        assert gate_spec and gate_spec.loader
        gate_spec.loader.exec_module(gate)
        self.assertEqual(gate.main(["--report", str(self.report)]), 2)
        filled = text.replace(
            "（人工说明：主 Agent 必须按 rules 全量核对后改写本节。只留这句话视为本步失败。）",
            "\n".join(
                [
                    "主路径有了开局。整块真漏呼叫转移。",
                    "证据 `common_game_com_hu.cpp:122` 胡分未封顶。",
                    "第五步抓得到焊环，抓不到未点名。",
                    "未点名不进本步补跑。",
                    "x" * 280,
                ]
            ),
        )
        filled = filled.replace(
            "（人工说明：主 Agent 必须写 ≥3 条带数字的判定，每条给指标或 `文件:行` 证据。）",
            "\n".join(
                [
                    "- 点名率 50.0%，2 条服务端原子项中 1 条已点名。",
                    "- 功能点 1 个，半漏 1 个，整块漏 0 个。",
                    "- 详设 1 份、源码 0 份，证据见 `dd_logic.md:5`。",
                ]
            ),
        )
        filled = filled.replace(
            "（人工说明：有未点名时主 Agent 必须逐条归类：客户端 / 房间层 / 框架已承接 / 真漏，并给知识库或 `文件:行` 依据。）",
            "- `FLOW-002` 客户端：展示类，知识库 responsibility-examples §4。",
        )
        self.report.write_text(filled, encoding="utf-8")
        self.assertEqual(gate.main(["--report", str(self.report)]), 0)


if __name__ == "__main__":
    unittest.main()

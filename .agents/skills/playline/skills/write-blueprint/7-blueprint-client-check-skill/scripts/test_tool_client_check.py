# -*- coding: utf-8 -*-
"""契约测试：交互详设的结构校验。收口不与原需求对账。"""
from __future__ import annotations

import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("tool-client-check.py")
SPEC = importlib.util.spec_from_file_location("tool_client_check", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

_STAGE = """# ST-006

## `FP-ST-006-008` 吃碰

#### `R-006-006` 吃碰禁手

- **客户端交互**：禁打牌原位压暗
- **客户端职责**：不采集；按权威结果展示禁打牌原位压暗；失败无独立提示，重连按权威手牌恢复。
- **布局元素**：手牌
- **FGUI交付**：
  - **组件**：`PlayerPanel`
  - **怎么用**：
    - 显示庄标

#### `R-006-007` 飘财限制

- **客户端交互**：禁打财神
- **客户端职责**：不采集；按权威结果展示财神不可点；失败无独立提示，重连按权威手牌恢复。
- **布局元素**：手牌
- **FGUI交付**：
  - **组件**：`ResultItem`
  - **怎么用**：
    - 显示跟庄

#### `R-006-009` 服务端算番

- **客户端交互**：本原子项无独立客户端交互
- **客户端职责**：不采集；不展示番型计算；失败无界面，重连无独立恢复。
- **布局元素**：无
"""

_SHOW = (
    "| UI | 步 | 功能点 | 关联原子项 | 时机 | 事件 | 监听类 | 控件类 | 赋值 | 参数 |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
)
_CLEAR = (
    "| UI | 步 | 时机 | 事件 | 监听类 | 控件类 | 赋值 |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
)
_UI = """# ui

## 1. 交付赋值

| UI | 交付 | 关联原子 | 组件 | 赋值 | 时机 | 数据来源 |
| --- | --- | --- | --- | --- | --- | --- |
| UI-001 | 庄标 | R-006-006 | PlayerPanel | 庄家 `C_Bank.selectedIndex = 1` | 开局 | `MsgDemoFlow.banker_level` |
| UI-002 | 跟庄 | R-006-007 | ResultItem | `KW_Text_GenZhuang.text = 跟庄` | 结算 | `MsgSettle.follow_tag_counts` |
"""


def _show(ui: str, step: str, fp: str, at: str, assign: str = "`C_Bank.selectedIndex = 1`") -> str:
    return (
        "| %s | %s | %s | %s | 开局 | `JuData` | DemoMahPlayerView | PlayerPanel | %s | `MsgDemoFlow.banker_level` |\n"
        % (ui, step, fp, at, assign)
    )


def _clear(ui: str, step: str = "1", assign: str = "`C_Bank.selectedIndex = 0`") -> str:
    return (
        "| %s | %s | 继续游戏 | `ResetUI` | DemoMahPlayerView | PlayerPanel | %s |\n"
        % (ui, step, assign)
    )


def _doc(show: str, clear: str) -> str:
    return "# t\n\n## 1. 显示\n\n" + _SHOW + show + "\n## 2. 解除\n\n" + _CLEAR + clear


def _steps_doc(body: str) -> str:
    return "# t\n\n## 1. 交互步骤\n\n" + body


def _ui_card(ui: str, title: str, atom: str, steps: list) -> str:
    return (
        "### %s %s\n\n"
        "> 功能点：`FP-ST-006-008`\n"
        "> 关联原子项：`%s`\n"
        "> 事件：`JuData` ｜ 监听类：`DemoMahPlayerView` ｜ 控件：`PlayerPanel`\n"
        "> 主流程：%s\n\n%s\n"
        % (ui, title, atom,
           " → ".join("S%d" % (i + 1) for i in range(len(steps))),
           "\n".join(steps))
    )


def _step(n: int, title: str, rid: str, kind: str, cond: str,
          assign: str, event_listen: str, control: str) -> str:
    lines = [
        "%d. **S%d %s**（`%s`）" % (n, n, title, rid),
        "   - 类型：%s" % kind,
        "   - 条件：%s" % cond,
        "   - 动作：按设计执行",
        "   - 赋值：%s" % assign,
        "   - 事件 → 监听：%s" % event_listen,
        "   - 控件：%s" % (control or ""),
        "   - 参数：`MsgDemoFlow.banker_level`",
    ]
    return "\n".join(lines)


class InteractionCheckTest(unittest.TestCase):
    def setUp(self):
        events = {"JuData", "ResetUI", "EndGame", "Power", "HuMah", "HangzhouMahjongResultHu"}
        self.event_patch = patch.object(MODULE, "_event_names", return_value=events)
        self.event_patch.start()
        self.addCleanup(self.event_patch.stop)

    def _module(self, interaction: str, ui: str = _UI) -> Path:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        module = root / "10001"
        client = module / "blueprint" / "client"
        client.mkdir(parents=True)
        _write_stage(module)
        (client / "M-client-ui.md").write_text(ui, encoding="utf-8")
        (client / "M-client-interaction.md").write_text(interaction, encoding="utf-8")
        return module

    def _kinds(self, module: Path) -> list:
        gaps: list = []
        MODULE._check_interaction(module, module / "blueprint" / "client", gaps)
        return [g["kind"] for g in gaps]

    def test_pass(self):
        text = _doc(
            _show("UI-001", "1", "FP-ST-006-008", "R-006-006")
            + _show("UI-001", "2", "", "", "`C_Bank.selectedIndex = 1`")
            + _show("UI-002", "1", "FP-ST-006-008", "R-006-007", "`KW_Text_GenZhuang.text = 跟庄`"),
            _clear("UI-001") + _clear("UI-001", "2") + _clear("UI-002"),
        )
        self.assertEqual(self._kinds(self._module(text)), [])

    def test_missing_ui(self):
        text = _doc(_show("UI-001", "1", "FP-ST-006-008", "R-006-006"), _clear("UI-001"))
        self.assertIn("missing_ui", self._kinds(self._module(text)))

    def test_order_mismatch(self):
        text = _doc(
            _show("UI-002", "1", "FP-ST-006-008", "R-006-007", "`KW_Text_GenZhuang.text = 跟庄`")
            + _show("UI-001", "1", "FP-ST-006-008", "R-006-006"),
            _clear("UI-002") + _clear("UI-001"),
        )
        self.assertIn("order_mismatch", self._kinds(self._module(text)))

    def test_unknown_method(self):
        text = _doc(
            _show("UI-001", "1", "FP-ST-006-008", "R-006-006", "`setGray`")
            + _show("UI-002", "1", "FP-ST-006-008", "R-006-007", "`KW_Text_GenZhuang.text = 跟庄`"),
            _clear("UI-001") + _clear("UI-002"),
        )
        self.assertIn("unknown_method", self._kinds(self._module(text)))

    def test_bad_clear(self):
        text = _doc(
            _show("UI-001", "1", "FP-ST-006-008", "R-006-006")
            + _show("UI-002", "1", "FP-ST-006-008", "R-006-007", "`KW_Text_GenZhuang.text = 跟庄`"),
            _clear("UI-001", assign="—") + _clear("UI-002"),
        )
        self.assertIn("bad_clear", self._kinds(self._module(text)))

    # ---- 新格式：每 UI 一个有序步骤卡 ----

    def test_steps_pass(self):
        text = _steps_doc(
            _ui_card("R-006-006", "庄标", "R-006-006", [
                _step(1, "开局显示庄标", "R-006-006-1", "显示", "开局",
                      "`C_Bank.selectedIndex = 1`", "`JuData` → `DemoMahPlayerView.onJuData`",
                      "PlayerPanel"),
                _step(2, "继续：ResetUI", "R-006-006-2", "继续", "ResetUI",
                      "`C_Bank.selectedIndex = 0`", "`ResetUI` → `DemoMahPlayerView`",
                      "PlayerPanel"),
            ])
            + _ui_card("R-006-007", "跟庄", "R-006-007", [
                _step(1, "结算显示跟庄", "R-006-007-1", "显示", "结算",
                      "`KW_Text_GenZhuang.text = 跟庄`", "`HuMah` → `DemoMahPlayerView.onResultHu`",
                      "ResultItem"),
                _step(2, "退出：归零", "R-006-007-2", "退出", "EndGame",
                      "`KW_Text_GenZhuang.text = \"\"`", "`EndGame` → `DemoMahPlayerView`",
                      "ResultItem"),
            ])
        )
        self.assertEqual(self._kinds(self._module(text)), [])

    def test_steps_order_mismatch(self):
        text = _steps_doc(
            _ui_card("R-006-007", "跟庄", "R-006-007", [
                _step(1, "显示", "R-006-007-1", "显示", "结算",
                      "`KW_Text_GenZhuang.text = 跟庄`", "`HuMah` → `DemoMahPlayerView`", "ResultItem"),
                _step(2, "退出", "R-006-007-2", "退出", "EndGame",
                      "`KW_Text_GenZhuang.text = \"\"`", "`EndGame` → `DemoMahPlayerView`", "ResultItem"),
            ])
            + _ui_card("R-006-006", "庄标", "R-006-006", [
                _step(1, "显示", "R-006-006-1", "显示", "开局",
                      "`C_Bank.selectedIndex = 1`", "`JuData` → `DemoMahPlayerView`", "PlayerPanel"),
                _step(2, "退出", "R-006-006-2", "退出", "EndGame",
                      "`C_Bank.selectedIndex = 0`", "`EndGame` → `DemoMahPlayerView`", "PlayerPanel"),
            ])
        )
        self.assertNotIn("order_mismatch", self._kinds(self._module(text)))

    def test_steps_gap_number(self):
        text = _steps_doc(_ui_card("R-006-006", "庄标", "R-006-006", [
            _step(1, "显示", "R-006-006-1", "显示", "开局",
                  "`C_Bank.selectedIndex = 1`", "`JuData` → `DemoMahPlayerView`", "PlayerPanel"),
            _step(3, "退出", "R-006-006-3", "退出", "EndGame",
                  "`C_Bank.selectedIndex = 0`", "`EndGame` → `DemoMahPlayerView`", "PlayerPanel"),
        ]))
        self.assertIn("bad_step", self._kinds(self._module(text)))

    def test_steps_missing_clear(self):
        text = _steps_doc(_ui_card("R-006-006", "庄标", "R-006-006", [
            _step(1, "显示", "R-006-006-1", "显示", "开局",
                  "`C_Bank.selectedIndex = 1`", "`JuData` → `DemoMahPlayerView`", "PlayerPanel"),
        ]))
        self.assertIn("bad_clear", self._kinds(self._module(text)))

    def test_steps_missing_control(self):
        text = _steps_doc(_ui_card("R-006-006", "庄标", "R-006-006", [
            _step(1, "显示", "R-006-006-1", "显示", "开局",
                  "`C_Bank.selectedIndex = 1`", "`JuData` → `DemoMahPlayerView`", ""),
            _step(2, "退出", "R-006-006-2", "退出", "EndGame",
                  "`C_Bank.selectedIndex = 0`", "`EndGame` → `DemoMahPlayerView`", "PlayerPanel"),
        ]))
        self.assertIn("empty_cell", self._kinds(self._module(text)))

    def test_steps_unknown_method(self):
        text = _steps_doc(_ui_card("R-006-006", "庄标", "R-006-006", [
            _step(1, "显示", "R-006-006-1", "显示", "开局",
                  "`setGray`", "`JuData` → `DemoMahPlayerView`", "PlayerPanel"),
            _step(2, "退出", "R-006-006-2", "退出", "EndGame",
                  "`C_Bank.selectedIndex = 0`", "`EndGame` → `DemoMahPlayerView`", "PlayerPanel"),
        ]))
        self.assertIn("unknown_method", self._kinds(self._module(text)))

    def test_steps_bad_event(self):
        text = _steps_doc(_ui_card("R-006-006", "庄标", "R-006-006", [
            _step(1, "显示", "R-006-006-1", "显示", "开局",
                  "`C_Bank.selectedIndex = 1`", "`NotAnEvent` → `DemoMahPlayerView`", "PlayerPanel"),
            _step(2, "退出", "R-006-006-2", "退出", "EndGame",
                  "`C_Bank.selectedIndex = 0`", "`EndGame` → `DemoMahPlayerView`", "PlayerPanel"),
        ]))
        self.assertIn("bad_event", self._kinds(self._module(text)))

    def test_steps_no_fgui_section(self):
        text = _steps_doc(
            _ui_card("R-006-006", "庄标", "R-006-006", [
                _step(1, "显示", "R-006-006-1", "显示", "开局",
                      "`C_Bank.selectedIndex = 1`", "`JuData` → `DemoMahPlayerView`", "PlayerPanel"),
                _step(2, "退出", "R-006-006-2", "退出", "EndGame",
                      "`C_Bank.selectedIndex = 0`", "`EndGame` → `DemoMahPlayerView`", "PlayerPanel"),
            ])
            + _ui_card("R-006-007", "跟庄", "R-006-007", [
                _step(1, "显示", "R-006-007-1", "显示", "结算",
                      "`KW_Text_GenZhuang.text = 跟庄`",
                      "`HuMah` → `DemoMahPlayerView`", "ResultItem"),
                _step(2, "退出", "R-006-007-2", "退出", "EndGame",
                      "`KW_Text_GenZhuang.text = \"\"`",
                      "`EndGame` → `DemoMahPlayerView`", "ResultItem"),
            ])
        ) + (
            "\n## 2. 无 FGUI 交付的交互\n\n"
            "### UI-XS-PIAO 飘财受限\n"
            "> 关联原子项：`R-006-006`\n"
            "> 事件：`Power` ｜ 监听类：`DemoMahPlayerView`\n\n"
            "1. **S1 受限清灰**（`I-XS-PIAO-1`）\n"
            "   - 类型：显示\n"
            "   - 条件：受限且本人出牌\n"
            "   - 动作：调清灰方法\n"
            "   - 赋值：`self.hand.applyGray()`\n"
            "   - 事件 → 监听：`Power` → `DemoMahPlayerView.refresh`\n"
            "   - 控件：`HandCards`\n"
        )
        self.assertEqual(self._kinds(self._module(text)), [])

def _write_stage(module: Path, text: str = _STAGE) -> None:
    path = module / "brief" / "stages" / "spec_stage_ST-006.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


_CHANGE_OVERLAY = """
game_info:
  game_id: "100"
  play_mode_id: "200"
  game_label: "目标"
project_info:
  baseline_game_id: "100"
  baseline_label: "基线"
"""

_STAGE_OVERLAY = """# ST-008

#### `R-008-005` 同禁打牌面全部受限

- **玩法职责**：`基线：保持。目标：第 3 次及以后同牌面受限。`
"""


class OverlayCheckTest(unittest.TestCase):
    def _module(self, *, labels=False, atom=False) -> Path:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        module = root / "100"
        client = module / "blueprint" / "client"
        extra = " 基线 目标" if labels else ""
        atom_line = " R-008-005" if atom else ""
        for name in (
            "M-client-define.md",
            "M-client-game-data.md",
            "M-client-protocol.md",
            "M-client-cmd.md",
            "M-client-interaction.md",
        ):
            path = client / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("# %s\n%s%s\n" % (name, extra, atom_line), encoding="utf-8")
        (module / "change.yaml").write_text(_CHANGE_OVERLAY, encoding="utf-8")
        stage = module / "brief" / "stages" / "spec_stage_ST-008.md"
        stage.parent.mkdir(parents=True, exist_ok=True)
        stage.write_text(_STAGE_OVERLAY, encoding="utf-8")
        return module

    def test_label_missing(self):
        module = self._module()
        kinds = {g["kind"] for g in MODULE._overlay_gaps(module, module / "blueprint" / "client")}
        self.assertIn("overlay_label_missing", kinds)

    def test_pass(self):
        module = self._module(labels=True, atom=True)
        self.assertEqual(MODULE._overlay_gaps(module, module / "blueprint" / "client"), [])


class ActionPlanGapTest(unittest.TestCase):
    def _module(self, changes):
        root = Path(tempfile.mkdtemp())
        runtime = root / "blueprint" / "runtime"
        runtime.mkdir(parents=True)
        (runtime / "client_scope.yaml").write_text("modules: {}\n", encoding="utf-8")
        (runtime / "client_change_set.yaml").write_text(
            "changes: %s\n" % ("[]" if not changes else "\n- atom: A\n"),
            encoding="utf-8",
        )
        return root

    def test_empty_change_set_skips_plan(self):
        module = self._module(False)
        self.assertEqual(MODULE._action_plan_gaps(module), [])

    def test_conflict_and_typescript_are_blocking_types(self):
        module = self._module(True)

        class _Fake:
            @staticmethod
            def build_plan_v2(module_dir, strict_facts=False):
                del module_dir, strict_facts
                return {}, [
                    {"kind": "symbol_action_conflict", "detail": "YunNanFanSkinMap create vs edit"},
                    {"kind": "facts_unavailable", "detail": "typescript 不存在: node_modules/typescript"},
                    {"kind": "scope_bad_action", "detail": "动作非法"},
                ]

        with patch.object(MODULE, "_ensure_client_typescript", return_value=None), \
                patch.object(MODULE, "_action_tool", return_value=_Fake):
            gaps = MODULE._action_plan_gaps(module)
        by_kind = {g["kind"]: g["type"] for g in gaps}
        self.assertEqual(by_kind["symbol_action_conflict"], "client-change-set")
        self.assertEqual(by_kind["facts_unavailable"], "client-toolchain")
        self.assertEqual(by_kind["scope_bad_action"], "client-scope")

    def test_missing_typescript_runs_npm_install_once(self):
        client = Path(tempfile.mkdtemp())
        (client / "package.json").write_text("{}", encoding="utf-8")

        def _install(cmd, **kwargs):
            del kwargs
            self.assertEqual(cmd[:3], ["npm", "install", "--prefix"])
            (client / "node_modules" / "typescript").mkdir(parents=True)
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with patch.object(MODULE, "_client_root", return_value=client), \
                patch.object(MODULE.subprocess, "run", side_effect=_install) as run:
            self.assertIsNone(MODULE._ensure_client_typescript(Path(".")))
        self.assertEqual(run.call_count, 1)
        self.assertTrue((client / "node_modules" / "typescript").is_dir())

    def test_typescript_present_skips_npm(self):
        client = Path(tempfile.mkdtemp())
        (client / "node_modules" / "typescript").mkdir(parents=True)
        with patch.object(MODULE, "_client_root", return_value=client), \
                patch.object(MODULE.subprocess, "run") as run:
            self.assertIsNone(MODULE._ensure_client_typescript(Path(".")))
        run.assert_not_called()


class StructuralGapFilterTest(unittest.TestCase):
    def test_drops_requirement_reconcile_keeps_structure(self):
        gaps = [
            {"kind": "stage_requirement_slot_missing", "detail": "原卡槽位"},
            {"kind": "stage_atom_missing", "detail": "需求原子未写入"},
            {"kind": "bad_delivery", "detail": "交付清单"},
            {"kind": "section_missing", "detail": "缺章节"},
            {"kind": "bad_clear", "detail": "缺解除"},
        ]
        kept = [g["kind"] for g in MODULE._structural_gaps(gaps)]
        self.assertEqual(kept, ["section_missing", "bad_clear"])


class CmdDispatchFillTest(unittest.TestCase):
    def _client(self, dispatch: str) -> Path:
        root = Path(tempfile.mkdtemp())
        client = root / "client"
        (client / "cmd").mkdir(parents=True)
        (client / "M-client-define.md").write_text(
            "# define\n\n## 4. 事件枚举 `DemoGameEvent`\n\n"
            "| ID | 枚举成员 | 值 | 触发时机 | 来源 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| `D-EVT-DemoKept` | `DemoGameEvent.DemoKept` | `\"DemoKept\"` | 已有 | 保持 |\n\n"
            "## 5. 方位映射\n",
            encoding="utf-8", newline="\n",
        )
        (client / "cmd" / "MsgFoo.md").write_text(
            "# MsgFoo\n\n## 2. 事件常量\n\n"
            "| 项 | 值 |\n| --- | --- |\n"
            "| 事件名 | 缺口 |\n"
            "| 定义文件 | `config/DemoGameDefine.ts`（无对应成员） |\n"
            "| dispatch | %s |\n" % dispatch,
            encoding="utf-8", newline="\n",
        )
        (client / "M-client-cmd.md").write_text(
            "| `C-MsgFoo` | `MsgFoo` | x | 缺口（无 `MsgFoo` 事件） | `DemoFooCmd` |\n",
            encoding="utf-8", newline="\n",
        )
        (client / "M-client-interaction.md").write_text(
            "> 事件：`MsgFoo`、`MsgBar`\n"
            "   - 条件：事件来源：MsgFoo\n"
            "   - 参数：`MsgFoo.askid`\n",
            encoding="utf-8", newline="\n",
        )
        return client

    def test_fills_gap_dispatch_from_message_name(self):
        client = self._client("缺口：无事件常量，不 dispatch")
        notes = MODULE._fill_missing_cmd_events(client, "Demo", [])
        self.assertEqual(notes, ["补 MsgFoo → DemoGameEvent.DemoFoo"])
        define = (client / "M-client-define.md").read_text(encoding="utf-8")
        self.assertIn("`DemoGameEvent.DemoFoo`", define)
        self.assertIn("`DemoGameEvent.DemoKept`", define)
        cmd = (client / "cmd" / "MsgFoo.md").read_text(encoding="utf-8")
        self.assertIn("`this.dispatch(DemoGameEvent.DemoFoo, data)`", cmd)
        index = (client / "M-client-cmd.md").read_text(encoding="utf-8")
        self.assertIn("`DemoGameEvent.DemoFoo`", index)
        self.assertNotIn("缺口", index)
        interaction = (client / "M-client-interaction.md").read_text(encoding="utf-8")
        self.assertIn("`DemoGameEvent.DemoFoo`", interaction)
        self.assertIn("事件来源：DemoGameEvent.DemoFoo", interaction)
        self.assertIn("`MsgFoo.askid`", interaction)
        again = MODULE._fill_missing_cmd_events(client, "Demo", [])
        self.assertEqual(again, [])

    def test_leaves_explicit_none_and_existing_dispatch(self):
        client = self._client("无")
        gaps = []
        self.assertEqual(MODULE._fill_missing_cmd_events(client, "Demo", gaps), [])
        self.assertEqual(gaps, [])
        self.assertNotIn("DemoFoo", (client / "M-client-define.md").read_text(encoding="utf-8"))
        (client / "cmd" / "MsgFoo.md").write_text(
            "| dispatch | `this.dispatch(DemoGameEvent.DemoKept, data)` |\n",
            encoding="utf-8", newline="\n",
        )
        self.assertEqual(MODULE._fill_missing_cmd_events(client, "Demo", []), [])


if __name__ == "__main__":
    unittest.main()

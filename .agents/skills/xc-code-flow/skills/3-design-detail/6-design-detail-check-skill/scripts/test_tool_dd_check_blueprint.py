#!/usr/bin/env python3
"""tool-dd-check-blueprint 回归夹具。

只钉真出过事故的闸门：环上名单展开、对账单不灌登记号、Init 照抄对账单、
派生依据认对账单宏 / ① 不写格、FP 无服务端职责禁止主写、同号同入口抢号、遗漏只记账不挡交卷、
写口不许拼成 Get、冻结番挂号、方向枚举类型名、
how 套话 `SetXxx(` / `{GetXxx}` 落进 §1/§2 必须占位函数名、
协议 Rec 只写 Commit 必须报缺 GetXxxRec、
Data 创房/JSON key 行必须删行禁止补 GetXxx。
不追覆盖率，新增闸门出过事故再进来。
"""
from __future__ import annotations

import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("tool-dd-check-blueprint.py")
SPEC = importlib.util.spec_from_file_location("dd_check_blueprint", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

_INIT_LISTING = """## 1. 清单

| StepKey | 策略 | 落点 | 系列类 | 玩法类 | 派生依据 |
| --- | --- | --- | --- | --- | --- |
| `PlayStep` | 调整 | ② 系列 | `CommonGamePlay` | — | `OP-001` |
| `HuStep` | 调整 | ② 系列 | `CommonGameHu` | — | `SETTLE-021` |

## 2. 蓝图

### `CreateStep<CommonGamePlay>`

### `CreateStep<CommonGameHu>`
"""


class ModuleFixture(unittest.TestCase):
    """<root>/2-arch/hld_flow.md + <root>/3-design/server 的最小模块骨架。"""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "1-spec").mkdir()
        (self.root / "2-arch").mkdir()
        self.server = self.root / "3-design" / "server"
        self.server.mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write_arch(self, name: str, text: str) -> None:
        (self.root / "2-arch" / name).write_text(text, encoding="utf-8")


class RosterTest(ModuleFixture):
    def test_layer_class_is_not_selected_by_majority(self) -> None:
        rows = [{"玩法类": "Alpha"}, {"玩法类": "Alpha"}, {"玩法类": "Beta"}]
        self.assertEqual(MODULE._pick_layer_class(rows, "玩法类", "TestStep"), "")

    def test_self_stage_comes_from_flow_macro(self) -> None:
        self.write_arch(
            "hld_flow.md",
            "| 阶段 | 宏 |\n| --- | --- |\n"
            "| 换三张 | `kGameExStateExchangeThree` |\n"
            "| 定缺 | `kGameExStateLackSuit` |\n",
        )
        self.assertEqual(
            MODULE.required_self_stepkeys(self.root),
            ["ExchangeThreeStep", "LackSuitStep"],
        )

    def test_roster_covers_framework_plus_self_stages(self) -> None:
        self.write_arch("hld_flow.md", "`kGameExStateExchangeThree`\n")
        with patch.object(MODULE, "_framework_steps_from_yaml", return_value={}):
            roster = MODULE.step_roster_keys(self.root)
        self.assertEqual(roster.get("exchangethree"), "ExchangeThreeStep")
        self.assertNotIn("HuChooseStep", roster.values())
        self.assertNotIn("WaitStep", roster.values())

    def test_roster_adds_wait_when_chain_lists_it(self) -> None:
        self.write_arch(
            "hld_flow.md",
            "| 序 | Step | 前一步 | 后一步 |\n| --- | --- | --- | --- |\n"
            "| `1` | `wait` | — | — |\n",
        )
        roster = MODULE.step_roster_keys(self.root)
        self.assertEqual(roster.get("wait"), "WaitStep")

    def test_resolve_module_dir_finds_root_from_server(self) -> None:
        self.assertEqual(MODULE.resolve_module_dir(self.server), self.root)


class InitStrategyCopyTest(ModuleFixture):
    """Init 照抄焊层对账单；对账单算不出依据时不许把 Init 锁死。"""

    def setUp(self) -> None:
        super().setUp()
        (self.server / "dd_init.md").write_text(_INIT_LISTING, encoding="utf-8")
        self._real_rows = MODULE.iter_strategy_rows

    def tearDown(self) -> None:
        MODULE.iter_strategy_rows = self._real_rows
        super().tearDown()

    def stub_rows(self, rows: list[dict[str, str]]) -> None:
        MODULE.iter_strategy_rows = lambda *_a, **_k: rows

    @staticmethod
    def row(typ: str, key: str, cls: str, basis: str) -> dict[str, str]:
        return {
            "type": typ,
            "stepkey": key,
            "策略": "调整",
            "层": "② 系列",
            "类": cls,
            "派生依据": basis,
        }

    def test_no_gap_when_init_copied_everything(self) -> None:
        self.stub_rows(
            [
                self.row("play", "PlayStep", "CommonGamePlay", "`OP-001`"),
                self.row("hu", "HuStep", "CommonGameHu", "`SETTLE-021`"),
            ]
        )
        self.assertEqual(MODULE.init_strategy_copy_gaps(self.server), [])

    def test_basis_token_mismatch_does_not_block_init(self) -> None:
        """对账单钩子 / 编号对不上不得反锁 Init，否则 step 一改 §2 就死循环。"""
        self.stub_rows([self.row("hu", "HuStep", "CommonGameHu", "`HuStep::CalcWinLost`")])
        self.assertEqual(MODULE.init_strategy_copy_gaps(self.server), [])

    def test_extra_wording_around_the_id_is_allowed(self) -> None:
        """派生依据只对实质：编号在就行，Init 可以多写一句，顺序也不锁。"""
        (self.server / "dd_init.md").write_text(
            _INIT_LISTING.replace(
                "| `HuStep` | 调整 | ② 系列 | `CommonGameHu` | — | `SETTLE-021` |",
                "| `HuStep` | 调整 | ② 系列 | `CommonGameHu` | — | "
                "`SETTLE-022` / `SETTLE-021`（承接父类结算） |",
            ),
            encoding="utf-8",
        )
        self.stub_rows(
            [self.row("hu", "HuStep", "CommonGameHu", "`SETTLE-021` / `SETTLE-022`")]
        )
        self.assertEqual(MODULE.init_strategy_copy_gaps(self.server), [])

    def test_blank_basis_goes_to_dd_step_not_deadlock_init(self) -> None:
        """对账单算不出依据 → 报到 dd_step 编号列；Init 抄 `—` 会被自证闸门判空，
        逼它照抄就成了两道闸门互锁。"""
        self.stub_rows(
            [
                self.row("play", "PlayStep", "CommonGamePlay", "—"),
                self.row("hu", "HuStep", "CommonGameHu", "`SETTLE-021`"),
            ]
        )
        gaps = MODULE.init_strategy_copy_gaps(self.server)
        self.assertEqual([gap["file"] for gap in gaps], ["dd_step_play.md"])
        self.assertEqual(gaps[0]["symbols"], ["PlayStep"])

    def test_layer_and_class_mismatch_reported(self) -> None:
        row = self.row("play", "PlayStep", "GamePlay", "`OP-001`")
        row["层"] = "③ 玩法"
        self.stub_rows([row])
        gaps = MODULE.init_strategy_copy_gaps(self.server)
        symbols = gaps[0]["symbols"]
        self.assertIn("PlayStep 落点", symbols)
        self.assertIn("PlayStep 焊装类", symbols)


class InitBasisTest(unittest.TestCase):
    """派生依据自证：空着、调整不点方法/宏、复用不点名父类方法都要报。"""

    @staticmethod
    def rows(strategy: str, basis: str) -> list[dict[str, str]]:
        return [{"StepKey": "PlayStep", "策略": strategy, "派生依据": basis}]

    def test_blank_basis_reported(self) -> None:
        gaps = MODULE.init_basis_gaps(self.rows("调整", "—"))
        self.assertTrue(gaps)
        self.assertIn("PlayStep", gaps[0][1])

    def test_adj_with_method_passes(self) -> None:
        self.assertEqual(
            MODULE.init_basis_gaps(self.rows("调整", "`PlayStep::Execute`")), []
        )

    def test_adj_without_method_or_macro_reported(self) -> None:
        gaps = MODULE.init_basis_gaps(self.rows("调整", "无差异"))
        self.assertTrue(gaps)

    def test_reuse_needs_parent_method(self) -> None:
        self.assertTrue(MODULE.init_basis_gaps(self.rows("复用", "无差异")))
        self.assertEqual(
            MODULE.init_basis_gaps(self.rows("复用", "`PlayStep::Execute`")), []
        )

    def test_adj_with_req_id_passes(self) -> None:
        self.assertEqual(MODULE.init_basis_gaps(self.rows("调整", "`OP-001`")), [])

    def test_adj_ledger_macro_passes_without_self_keys(self) -> None:
        """照抄对账单 `kGameExStateXxx`：StepKey 带反引号、hld 切段对不上也过。"""
        rows = [
            {
                "StepKey": "`ReplaceThreeStep`",
                "策略": "调整",
                "派生依据": "`kGameExStateReplaceThree`",
            }
        ]
        self.assertEqual(MODULE.init_basis_gaps(rows, set()), [])

    def test_adj_other_row_macro_still_reported(self) -> None:
        rows = [
            {
                "StepKey": "`PlayStep`",
                "策略": "调整",
                "派生依据": "`kGameExStateReplaceThree`",
            }
        ]
        self.assertTrue(MODULE.init_basis_gaps(rows, set()))


class InitSlotSkipTest(unittest.TestCase):
    """① 不写格：落点 ① 或默认 ① 框架步误标调整，都不要 ###。"""

    def test_circle_one_layer_does_not_need_slot(self) -> None:
        row = {
            "StepKey": "`ZhuangSelfTakeStep`",
            "策略": "调整",
            "落点": "① 框架",
            "派生依据": "`ZhuangSelfTakeStep::Execute`",
        }
        self.assertFalse(MODULE.init_row_needs_slot(row))

    def test_zhuang_self_mislabelled_adj_does_not_need_slot(self) -> None:
        row = {
            "StepKey": "`ZhuangSelfTakeStep`",
            "策略": "调整",
            "落点": "② 系列",
            "派生依据": "`ZhuangSelfTakeStep::Execute`",
        }
        self.assertFalse(MODULE.init_row_needs_slot(row))

    def test_play_adj_still_needs_slot(self) -> None:
        row = {
            "StepKey": "`PlayStep`",
            "策略": "调整",
            "落点": "② 系列",
            "派生依据": "`PlayStep::Execute`",
        }
        self.assertTrue(MODULE.init_row_needs_slot(row))


_STEP_TPL = """## 1. 清单

| 编号 | 一句话 |
| --- | --- |
| `HU-031` | 一炮多响取唯一响者 |

## 2. 函数蓝图

### `%s`（`调整` ② `否`）

%s

## 3. 禁令

- 无
"""


class DuplicateStepEntryTest(unittest.TestCase):
    """同号同入口才算抢：入口不同不算，只 Get / 点名邻篇不算写了步骤。"""

    def _gaps(self, hu_body: str, action_body: str) -> list[dict[str, object]]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        server = Path(tmp.name)
        (server / "dd_step_hu.md").write_text(
            _STEP_TPL % ("HuStep", hu_body), encoding="utf-8"
        )
        (server / "dd_step_action.md").write_text(
            _STEP_TPL % ("ActionStep", action_body), encoding="utf-8"
        )
        return MODULE.duplicate_step_gaps(server)

    def test_same_entry_reports_both_files(self) -> None:
        """两篇都在 HuStep::CheckHu 下写同一个号：两篇都报，脚本不挑赢家。"""
        body = "1. `HU-031` 调 `HuStep::CheckHu()` 取唯一响者，写 `hu_idx_`\n"
        gaps = self._gaps(body, body)
        self.assertEqual(
            sorted({str(gap["file"]) for gap in gaps}),
            ["dd_step_action.md", "dd_step_hu.md"],
        )
        for gap in gaps:
            self.assertEqual(gap["symbols"], ["HU-031"])
            self.assertIn("entry=HuStep::CheckHu", gap["lines"])
            self.assertTrue(gap["redisp"])

    def test_different_entry_is_not_a_conflict(self) -> None:
        self.assertEqual(
            self._gaps(
                "1. `HU-031` 调 `HuStep::CheckHu()` 取唯一响者\n",
                "1. `HU-031` 调 `ActionStep::MakePower()` 收窗口\n",
            ),
            [],
        )

    def test_shared_helper_is_not_an_entry(self) -> None:
        """三篇各自滤缺门都调 Algorithm::GetSuit()，那是工具不是入口，不算抢。"""
        body = (
            "1. `OP-013` 调 `Judge()`，缺门花色用 `Algorithm::GetSuit(comb.mahs[0])`"
            " 比对后删候选\n"
        )
        self.assertEqual(self._gaps(body, body), [])

    def test_cite_neighbour_is_not_writing_a_step(self) -> None:
        self.assertEqual(
            self._gaps(
                "1. `HU-031` 调 `HuStep::CheckHu()` 取唯一响者\n",
                "1. `HU-031` 见 `dd_step_hu.md` §2，本类只 `GetHuIdx(seat)`\n",
            ),
            [],
        )


class EntryNamedTest(unittest.TestCase):
    """点不出入口的编号步骤要报缺口。不带括号 = 没点名，脚本不猜。"""

    def _gaps(self, body: str) -> list[dict[str, object]]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        server = Path(tmp.name)
        (server / "dd_step_hu.md").write_text(
            _STEP_TPL % ("HuStep", body), encoding="utf-8"
        )
        return MODULE.entry_named_gaps(server)

    def test_named_entry_passes(self) -> None:
        self.assertEqual(
            self._gaps("1. `HU-031` 调 `CheckHu()` 取唯一响者，写 `hu_idx_`\n"), []
        )

    def test_entry_without_parens_is_reported(self) -> None:
        """不带括号点不出入口：以前静默跳过，现在报缺口。"""
        gaps = self._gaps("1. `HU-031` 调 `HuStep::CheckHu` 取唯一响者\n")
        self.assertEqual([gap["symbols"] for gap in gaps], [["HU-031"]])
        self.assertTrue(gaps[0]["redisp"])

    def test_prose_only_item_is_reported(self) -> None:
        gaps = self._gaps("1. `HU-031` 一炮多响时取唯一响者，其余按过手处理\n")
        self.assertEqual([gap["symbols"] for gap in gaps], [["HU-031"]])

    def test_cite_item_needs_no_entry(self) -> None:
        self.assertEqual(
            self._gaps(
                "1. `HU-031` 见 `dd_step_action.md` §2，本类只 `GetHuIdx(seat)`\n"
            ),
            [],
        )


def _spec_with_server(*rows: tuple[str, str, str]) -> str:
    """rows = (id, fp_id, server_duty). 只给服务端职责，不写客户端动作词。"""
    lines = [
        "| 功能点 ID | 服务端职责 |\n| --- | --- |\n",
    ]
    seen: set[str] = set()
    for _rid, fp_id, duty in rows:
        if fp_id and fp_id not in seen:
            seen.add(fp_id)
            lines.append("| `%s` | %s |\n" % (fp_id, duty))
    lines.append(
        "\n| 编号 | 需求点 | 一句话 | 功能点 ID |\n| --- | --- | --- | --- |\n"
    )
    for rid, fp_id, _duty in rows:
        lines.append("| `%s` | x | y | `%s` |\n" % (rid, fp_id) if fp_id else "| `%s` | x | y | |\n" % rid)
    return "".join(lines)


class UnroutedTest(ModuleFixture):
    """整包差集只对账：§1/§2 未点名才记账；点名了就算覆盖。禁止 REDISPATCH 认领。"""

    def setUp(self) -> None:
        super().setUp()
        (self.root / "1-spec" / "spec_op.md").write_text(
            _spec_with_server(("OP-099", "FP-OP-Z1", "校验并推进")),
            encoding="utf-8",
        )
        (self.root / "2-arch" / "hld_flow.md").write_text("", encoding="utf-8")

    def unrouted_symbols(self) -> list[str]:
        for gap in MODULE.coverage_gaps(self.root, self.server):
            if gap["type"] == "unrouted":
                return [str(s) for s in gap["symbols"]]
        return []

    def test_unroutable_id_is_reported(self) -> None:
        self.assertIn("OP-099", self.unrouted_symbols())

    def test_written_id_clears_coverage(self) -> None:
        (self.server / "dd_step_result.md").write_text(
            "## 1. 清单\n\n| 编号 | 策略 |\n| --- | --- |\n| `OP-099` | 调整 |\n",
            encoding="utf-8",
        )
        self.assertNotIn("OP-099", self.unrouted_symbols())

    def test_written_routable_id_reports_nothing(self) -> None:
        (self.root / "1-spec" / "spec_op.md").write_text(
            _spec_with_server(("OP-001", "FP-OP-B1", "校验并推进")),
            encoding="utf-8",
        )
        gaps = MODULE.coverage_gaps(self.root, self.server)
        self.assertTrue(gaps, "先确认没点名时确实记账")
        (self.server / "dd_step_play.md").write_text(
            "## 1. 清单\n\n| 编号 | 策略 |\n| --- | --- |\n| `OP-001` | 调整 |\n",
            encoding="utf-8",
        )
        self.assertEqual(MODULE.coverage_gaps(self.root, self.server), [])

    def test_unrouted_never_asks_for_redispatch(self) -> None:
        gaps = [
            gap
            for gap in MODULE.coverage_gaps(self.root, self.server)
            if gap["type"] == "unrouted"
        ]
        self.assertTrue(gaps)
        self.assertFalse(gaps[0]["redisp"], "未点名只记账，禁止派人认领")
        tail = MODULE.render_report(gaps).rsplit("REDISPATCH:", 1)[-1]
        self.assertNotIn("unrouted", tail)
        self.assertEqual(MODULE.blocking_gaps(gaps), [])
        body = MODULE.render_report(gaps)
        self.assertIn("记账：不进 REDISPATCH", body)
        self.assertIn("未点名编号", body)
        self.assertNotIn("须补符号", body)
        self.assertNotIn("首写补", MODULE.COVER_HINT)
        self.assertIn("不进 REDISPATCH", MODULE.COVER_HINT)
        self.assertIn("禁止按差集派 type 主写", MODULE.COVER_HINT)
        self.assertIn("未点名不是行为还缺", MODULE.COVER_HINT)

    def test_empty_server_duty_not_unrouted(self) -> None:
        (self.root / "1-spec" / "spec_op.md").write_text(
            _spec_with_server(("OP-088", "FP-OP-A1", "—")),
            encoding="utf-8",
        )
        self.assertEqual(self.unrouted_symbols(), [])

    def test_ui_prefix_not_unrouted_even_if_fp_has_server_duty(self) -> None:
        (self.root / "1-spec" / "spec_op.md").write_text("", encoding="utf-8")
        (self.root / "1-spec" / "spec_ui.md").write_text(
            _spec_with_server(("UI-001", "FP-UI-001", "计算并下发推荐")),
            encoding="utf-8",
        )
        self.assertEqual(self.unrouted_symbols(), [])
        (self.root / "1-spec" / "spec_op.md").write_text(
            _spec_with_server(("OP-099", "FP-OP-Z1", "校验并推进")),
            encoding="utf-8",
        )
        self.assertEqual(self.unrouted_symbols(), ["OP-099"])

    def test_row_duty_overrides_fp(self) -> None:
        (self.root / "1-spec" / "spec_op.md").write_text(
            "| 功能点 ID | 服务端职责 |\n| --- | --- |\n"
            "| `FP-OP-001` | 校验出牌意图 |\n"
            "\n"
            "| 编号 | 功能点 ID | 服务端职责 | 一句话 |\n"
            "| --- | --- | --- | --- |\n"
            "| `OP-007` | `FP-OP-001` | — | 本地 |\n"
            "| `OP-003` | `FP-OP-001` | 校验出牌意图 | 出牌 |\n",
            encoding="utf-8",
        )
        self.assertEqual(self.unrouted_symbols(), ["OP-003"])


class RegisterLedgerTest(ModuleFixture):
    """开号只出 roster；编号写后才登记。"""

    def test_owned_ids_only_writes_roster(self) -> None:
        self.write_arch("hld_flow.md", "")
        paths = MODULE.emit_owned_ids(self.root)
        self.assertEqual([p.name for p in paths], ["step_roster.md"])
        runtime = self.server.parent / "runtime"
        self.assertTrue((runtime / "step_roster.md").is_file())
        self.assertFalse(any(runtime.glob("owned_ids_*.md")))

    def test_register_copies_listing_ids(self) -> None:
        self.write_arch("hld_flow.md", "")
        (self.root / "1-spec" / "spec_op.md").write_text(
            _spec_with_server(("OP-001", "FP-OP-B1", "校验并推进")),
            encoding="utf-8",
        )
        (self.server / "dd_step_play.md").write_text(
            "## 1. 清单\n\n| 编号 | 策略 |\n| --- | --- |\n| `OP-001` | 调整 |\n",
            encoding="utf-8",
        )
        MODULE.register_owned_ids(self.root)
        runtime = self.server.parent / "runtime"
        owned = (runtime / "owned_ids_play.md").read_text(encoding="utf-8")
        self.assertIn("OP-001", owned)
        self.assertIn("引用", owned)
        self.assertNotIn("主写", owned)
        leftover = MODULE.parse_owned_id_list(
            (runtime / "owned_ids_unrouted.md").read_text(encoding="utf-8")
        )
        self.assertNotIn("OP-001", leftover)

    def test_file_check_skips_full_coverage(self) -> None:
        self.write_arch("hld_flow.md", "")
        (self.root / "1-spec" / "spec_op.md").write_text(
            _spec_with_server(
                ("OP-001", "FP-OP-B1", "校验并推进"),
                ("OP-099", "FP-OP-Z1", "校验并推进"),
            ),
            encoding="utf-8",
        )
        play = self.server / "dd_step_play.md"
        play.write_text(
            "## 1. 清单\n\n| 编号 | 策略 | 落点 | 系列类 | 玩法类 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| `OP-001` | 复用 | ① 框架 | — | — |\n\n"
            "## 2. 蓝图\n\n无\n",
            encoding="utf-8",
        )
        file_gaps = MODULE.collect_gaps(self.server, only_file=play, module_dir=self.root)
        self.assertFalse(
            any(gap.get("type") == "unrouted" for gap in file_gaps),
            "--file 不得报全库遗漏",
        )
        pack_gaps = MODULE.collect_gaps(self.server, module_dir=self.root)
        self.assertTrue(
            any(
                gap.get("type") == "unrouted" and "OP-099" in gap.get("symbols", [])
                for gap in pack_gaps
            )
        )


class DataQueryNameTest(unittest.TestCase):
    """写口不许被拼成 Get<写口名>——仓库里没有 GetAddSettleItem 这种函数。"""

    def test_write_side_field_keeps_its_own_name(self) -> None:
        for field in ("AddSettleItem", "AddHand", "DelHands", "SetPlayLimit"):
            self.assertEqual(MODULE.data_query_name(field), field)

    def test_plain_field_still_becomes_getter(self) -> None:
        self.assertEqual(MODULE.data_query_name("lack_suit"), "GetLackSuit")

    def test_existing_getter_is_kept(self) -> None:
        self.assertEqual(MODULE.data_query_name("GetSettleItems"), "GetSettleItems")

    def test_write_and_read_in_same_cell_keeps_write_name(self) -> None:
        self.assertEqual(
            MODULE.data_query_name("`AddSettleItem` / `GetSettleItems`（桌级 vector）"),
            "AddSettleItem",
        )

    def test_get_set_process_bag_keeps_getter(self) -> None:
        self.assertEqual(
            MODULE.data_query_name("`GetChangeDir` / `SetChangeDir`"),
            "GetChangeDir",
        )

    def test_macro_cell_uses_third_arg(self) -> None:
        self.assertEqual(
            MODULE.data_query_name("AutoPropertyBySeat(TMahs, swap3_recs, Swap3Recs)"),
            "GetSwap3Recs",
        )


class DataConfigSwitchGapsTest(ModuleFixture):
    """Data 立项创房/JSON key 必须删行；补 GetXxx 不能过门。"""

    def _data(self, listing_rows: str, blueprint: str) -> Path:
        path = self.server / "dd_data.md"
        path.write_text(
            "# Data\n\n## 1. 清单\n\n"
            "| 编号 | 一句话 | 字段 | 块 | 策略 | 落点 |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "%s\n\n## 2. 函数蓝图\n\n%s\n" % (listing_rows, blueprint),
            encoding="utf-8",
        )
        return path

    def test_chuangfang_row_asks_delete_not_getxxx(self) -> None:
        path = self._data(
            "| `FLOW-038` | 局数 | `ju_shu → SetJuShu` | 创房 | 新增 | ② |\n",
            "### `GetChangeDir`\n1. 方向袋。\n",
        )
        gaps = MODULE.check_file(path)
        reasons = [gap["reason"] for gap in gaps]
        self.assertTrue(any("删行" in reason for reason in reasons))
        dumped = MODULE.render_report(gaps)
        self.assertIn("`ju_shu`", dumped)
        self.assertNotIn("GetJuShu", dumped)
        self.assertFalse(any("具名查询格子" in reason for reason in reasons))

    def test_json_key_arrow_without_block_still_deletes(self) -> None:
        path = self._data(
            "| `SETTLE-047` | 擦挂 | `ca_gua → SetCaGua` | 结算 | 新增 | ② |\n",
            "### `GetChangeDir`\n1. 方向袋。\n",
        )
        gaps = MODULE.check_file(path)
        dumped = MODULE.render_report(gaps)
        self.assertIn("删行", dumped)
        self.assertIn("`ca_gua`", dumped)
        self.assertNotIn("GetCaGua", dumped)

    def test_reuse_chuangfang_also_deletes(self) -> None:
        path = self._data(
            "| `BASE-001` | 房数 | `suit_count → SetSuitCount` | 创房 | 复用 | ① |\n",
            "无\n",
        )
        gaps = MODULE.check_file(path)
        dumped = MODULE.render_report(gaps)
        self.assertIn("删行", dumped)
        self.assertIn("`suit_count`", dumped)
        self.assertNotIn("GetSuitCount", dumped)
        self.assertFalse(any("具名查询格子" in gap["reason"] for gap in gaps))

    def test_process_bag_still_needs_get_slot(self) -> None:
        path = self._data(
            "| `FLOW-006` | 方向 | `GetChangeDir` / `SetChangeDir` | 换张 | 新增 | ② |\n",
            "无\n",
        )
        gaps = MODULE.check_file(path)
        self.assertTrue(any("具名查询格子" in gap["reason"] for gap in gaps))
        dumped = MODULE.render_report(gaps)
        self.assertIn("GetChangeDir", dumped)
        self.assertNotIn("删行", dumped)

    def test_add_and_get_field_uses_write_slot(self) -> None:
        path = self._data(
            "| `SETTLE-036` | 分项袋 | `AddSettleItem` / `GetSettleItems` | 结算 | 新增 | ② |\n",
            "### `AddSettleItem`\n1. 落行。\n",
        )
        gaps = MODULE.check_file(path)
        dumped = MODULE.render_report(gaps)
        self.assertNotIn("GetSettleItems", dumped)
        self.assertFalse(any("具名查询格子" in gap["reason"] for gap in gaps))


class SourceGateTest(ModuleFixture):
    """源头校验：开关番倍率、Recommend 纯度、Relink 实参来源。"""

    def test_fan_switch_requires_setfanmult(self) -> None:
        (self.server / "dd_config.md").write_text(
            "# Config\n\n## 1. 清单\n\n"
            "| JSON key | SetXxx |\n| --- | --- |\n"
            "| `ka_wu_xing` | `SetKaWuXing` + `SetFanMult(kGftidKaWuXing, 开?4:0)` |\n",
            encoding="utf-8",
        )
        logic = self.server / "dd_logic.md"
        logic.write_text(
            "# Logic\n\n## 1. 清单\n\n## 2. 函数蓝图\n\n### `LoadBoxJsonConfig`\n"
            '1. `contains("ka_wu_xing")` → `SetKaWuXing(true)`。\n',
            encoding="utf-8",
        )
        self.assertTrue(MODULE.loadbox_ident_gaps(self.server))
        logic.write_text(
            "# Logic\n\n## 1. 清单\n\n## 2. 函数蓝图\n\n### `LoadBoxJsonConfig`\n"
            '1. `contains("ka_wu_xing")` → `SetKaWuXing(true)`、'
            "`SetFanMult(kGftidKaWuXing, 4)`。\n",
            encoding="utf-8",
        )
        self.assertEqual(MODULE.loadbox_ident_gaps(self.server), [])

    def test_recommend_must_not_write_data(self) -> None:
        path = self.server / "dd_algorithm.md"
        path.write_text(
            "# Algorithm\n\n## 1. 清单\n\n## 2. 函数蓝图\n\n"
            "### `CommonGameAlgorithm / RecommendPiao`（`新增` · `②`）\n"
            "1. 推荐值写 `SetPiaoRec(seat, value)`。\n",
            encoding="utf-8",
        )
        self.assertTrue(MODULE.recommend_purity_gaps(self.server))
        path.write_text(
            "# Algorithm\n\n## 1. 清单\n\n## 2. 函数蓝图\n\n"
            "### `CommonGameAlgorithm / RecommendPiao`（`新增` · `②`）\n"
            "1. 返回推荐值，由调用方写袋。\n",
            encoding="utf-8",
        )
        self.assertEqual(MODULE.recommend_purity_gaps(self.server), [])

    def test_relink_args_must_be_declared(self) -> None:
        path = self.server / "dd_context.md"
        path.write_text(
            "# Context\n\n## 1. 清单\n\n## 2. 函数蓝图\n\n"
            "### `SendSceneOnRelinkPiao`（新增 · ②）\n"
            "1. 声明 `bool SendSceneOnRelinkPiao(int16_t seat)`。\n"
            "2. `FillMsgPiaoRec(*msg.mutable_piao_rec(), seat, askid, options)`。\n",
            encoding="utf-8",
        )
        gaps = MODULE.relink_arg_gaps(self.server)
        self.assertTrue(any("askid" in gap["symbols"][0] for gap in gaps))
        path.write_text(
            "# Context\n\n## 1. 清单\n\n## 2. 函数蓝图\n\n"
            "### `SendSceneOnRelinkPiao`（新增 · ②）\n"
            "1. 声明 `bool SendSceneOnRelinkPiao(int16_t seat, uint32_t askid)`。\n"
            "2. `std::vector<int32_t> options;`\n"
            "3. `FillMsgPiaoRec(*msg.mutable_piao_rec(), seat, askid, options)`。\n",
            encoding="utf-8",
        )
        self.assertEqual(MODULE.relink_arg_gaps(self.server), [])


class FrozenFanTest(unittest.TestCase):
    """冻结番挂号：表行认番名，ident 认枚举字段。"""

    FAN_TABLE = (
        "| 番型名称 | 枚举字段 | 枚举值 | 倍率 | 落点 |\n"
        "| --- | --- | --- | --- | --- |\n"
        "| `根` | `kGftidGen` | `1` | `×2` | `②` |\n"
    )

    def test_frozen_rows_carry_no_ids_today(self) -> None:
        rows = MODULE.parse_frozen_fan_rows(self.FAN_TABLE)
        self.assertEqual([row["name"] for row in rows], ["根"])
        self.assertEqual(rows[0]["ids"], [], "模板没有「编号」列，所以永远拿不到号")

    def test_frozen_idents_come_from_enum(self) -> None:
        self.assertEqual(
            MODULE.frozen_fan_idents(self.FAN_TABLE), ["kGftidGen"]
        )

    def test_frozen_idents_ignore_outside_table_mentions(self) -> None:
        text = self.FAN_TABLE + "\n- 未沿用 `kGftidTianHu` / `kGftidDiHu`。\n"
        self.assertEqual(MODULE.frozen_fan_idents(text), ["kGftidGen"])


class StrategyNoRegisterIdsTest(ModuleFixture):
    """对账单派生依据只写方法 / 阶段宏，禁止把 §1 登记号灌回去。"""

    def test_adj_basis_is_method_not_listing_id(self) -> None:
        self.write_arch("hld_flow.md", "")
        (self.server / "dd_step_play.md").write_text(
            "## 1. 清单\n\n"
            "| 编号 | 策略 | 落点 | 系列类 | 玩法类 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| `OP-007` | 调整 | ② 系列 | `CommonGamePlay` | — |\n",
            encoding="utf-8",
        )
        with patch.object(MODULE, "step_roster_keys", return_value={"play": "PlayStep"}):
            rows = {row["stepkey"]: row for row in MODULE.iter_strategy_rows(self.server)}
        self.assertEqual(rows["PlayStep"]["策略"], "调整")
        self.assertEqual(rows["PlayStep"]["派生依据"], "`PlayStep::Execute`")
        self.assertNotIn("OP-007", rows["PlayStep"]["派生依据"])

    def test_overlay_hooks_become_basis(self) -> None:
        self.write_arch("hld_flow.md", "")
        (self.server / "dd_step_play.md").write_text(
            "## 1. 清单\n\n"
            "| 编号 | 策略 | 落点 | 系列类 | 玩法类 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| `OP-008` | 调整 | ② 系列 | `CommonGamePlay` | — |\n\n"
            "## 2. 蓝图\n\n"
            "### `PlayStep`（`调整` · `②`）\n\n"
            "1. `MakePower(TPowers& pow)`：先调父类再刷限制袋。\n"
            "2. `JudgeJustPlay(int16_t seat, TMah mah)`：对照限制袋。\n",
            encoding="utf-8",
        )
        with patch.object(MODULE, "step_roster_keys", return_value={"play": "PlayStep"}):
            rows = {row["stepkey"]: row for row in MODULE.iter_strategy_rows(self.server)}
        self.assertEqual(
            rows["PlayStep"]["派生依据"],
            "`PlayStep::MakePower` / `PlayStep::JudgeJustPlay`",
        )
        self.assertNotIn("OP-008", rows["PlayStep"]["派生依据"])

    def test_self_stage_uses_macro(self) -> None:
        self.write_arch(
            "hld_flow.md",
            "| 阶段 | 宏 |\n| --- | --- |\n"
            "| 换三张 | `kGameExStateExchangeThree` |\n",
        )
        (self.server / "dd_step_exchangethree.md").write_text(
            "## 1. 清单\n\n"
            "| 编号 | 策略 | 落点 | 系列类 | 玩法类 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| `OP-021` | 调整 | ② 系列 | `CommonGameExchangeThree` | — |\n",
            encoding="utf-8",
        )
        rows = {row["stepkey"]: row for row in MODULE.iter_strategy_rows(self.server)}
        self.assertEqual(
            rows["ExchangeThreeStep"]["派生依据"], "`kGameExStateExchangeThree`"
        )
        self.assertNotIn("OP-021", rows["ExchangeThreeStep"]["派生依据"])

    def test_reuse_layer_keeps_named_series_class(self) -> None:
        """复用行落点写成 ③ 但给了系列类：焊装类不能被框架 StepKey 顶掉。"""
        self.write_arch("hld_flow.md", "")
        (self.server / "dd_step_joker.md").write_text(
            "## 1. 清单\n\n"
            "| 编号 | 策略 | 落点 | 系列类 | 玩法类 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| `—` | 复用 | ③ | `CommonGameJoker` | — |\n",
            encoding="utf-8",
        )
        with patch.object(MODULE, "step_roster_keys", return_value={"joker": "JokerStep"}):
            rows = {row["stepkey"]: row for row in MODULE.iter_strategy_rows(self.server)}
        self.assertEqual(rows["JokerStep"]["类"], "CommonGameJoker")

    def test_mixed_step_symbols_do_not_create_strategy(self) -> None:
        self.write_arch("hld_flow.md", "")
        path = self.server / "dd_step_play.md"
        path.write_text(
            "## 1. 清单\n\n"
            "| 符号 | 策略 | 落点 | 系列类 | 玩法类 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| `PlayStep` | 复用 | ① | — | — |\n"
            "| `ExtraStep` | 新增 | ③ | — | `GameExtra` |\n",
            encoding="utf-8",
        )
        with patch.object(MODULE, "step_roster_keys", return_value={"play": "PlayStep"}):
            rows = MODULE.iter_strategy_rows(self.server)
            gaps = MODULE.check_file(path)
        self.assertEqual(rows[0]["策略"], "未产出")
        self.assertEqual(rows[0]["类"], "—")
        self.assertTrue(any("ExtraStep" in gap["symbols"] for gap in gaps))

    def test_same_step_multiple_rows_and_legacy_without_symbol(self) -> None:
        self.write_arch("hld_flow.md", "")
        path = self.server / "dd_step_play.md"
        path.write_text(
            "## 1. 清单\n\n"
            "| 符号 | 策略 | 落点 | 系列类 | 玩法类 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| `PlayStep` | 调整 | ② | `CommonGamePlay` | — |\n"
            "| `PlayStep` | 调整 | ② | `CommonGamePlay` | — |\n",
            encoding="utf-8",
        )
        with patch.object(MODULE, "step_roster_keys", return_value={"play": "PlayStep"}):
            self.assertEqual(MODULE.iter_strategy_rows(self.server)[0]["类"], "CommonGamePlay")
            self.assertFalse(any("StepKey 不一致" in gap["reason"] for gap in MODULE.check_file(path)))


class ServerlessClaimTest(ModuleFixture):
    """服务端职责为空（原子行「服务端承接」优先，缺列才看 FP）时禁止主写。"""

    SPEC = (
        "| 功能点 ID | 服务端职责 | 客户端职责 |\n"
        "| --- | --- | --- |\n"
        "| `FP-OP-A1` | — | 展示手牌 |\n"
        "| `FP-OP-B1` | 校验并推进状态 | — |\n"
        "\n"
        "| 编号 | 功能点 ID | 一句话 |\n"
        "| --- | --- | --- |\n"
        "| `OP-088` | `FP-OP-A1` | 展示 |\n"
        "| `OP-089` | `FP-OP-B1` | 出牌 |\n"
        "| `OP-090` | | 无功能点 |\n"
    )

    def setUp(self) -> None:
        super().setUp()
        (self.root / "1-spec" / "spec_op.md").write_text(self.SPEC, encoding="utf-8")

    def write_play(self, rid: str, strategy: str = "调整", expand: bool = False) -> Path:
        path = self.server / "dd_step_play.md"
        text = (
            "## 1. 清单\n\n"
            "| 编号 | 策略 |\n| --- | --- |\n"
            "| `%s` | %s |\n" % (rid, strategy)
        )
        if expand:
            text += (
                "\n## 2. 蓝图\n\n### `Execute`\n\n1. `%s` 校验并推进状态。\n" % rid
            )
        path.write_text(text, encoding="utf-8")
        return path

    def test_empty_server_duty_blocks_primary(self) -> None:
        path = self.write_play("OP-088", expand=True)
        gaps = MODULE.serverless_claim_gaps(path, self.root)
        self.assertEqual([gap["symbols"] for gap in gaps], [["OP-088"]])

    def test_listing_only_is_cite(self) -> None:
        path = self.write_play("OP-088")
        self.assertEqual(MODULE.serverless_claim_gaps(path, self.root), [])

    def test_filled_server_duty_allows_primary(self) -> None:
        path = self.write_play("OP-089", expand=True)
        self.assertEqual(MODULE.serverless_claim_gaps(path, self.root), [])

    def test_no_fp_id_is_not_blocked(self) -> None:
        path = self.write_play("OP-090", expand=True)
        self.assertEqual(MODULE.serverless_claim_gaps(path, self.root), [])

    def test_reuse_row_is_not_primary(self) -> None:
        path = self.write_play("OP-088", "复用")
        self.assertEqual(MODULE.serverless_claim_gaps(path, self.root), [])

    def test_row_duty_empty_blocks_even_if_fp_filled(self) -> None:
        (self.root / "1-spec" / "spec_op.md").write_text(
            "| 功能点 ID | 服务端职责 |\n| --- | --- |\n"
            "| `FP-OP-001` | 校验出牌意图 |\n"
            "\n"
            "| 编号 | 功能点 ID | 服务端职责 | 一句话 |\n"
            "| --- | --- | --- | --- |\n"
            "| `OP-007` | `FP-OP-001` | — | 本地 |\n",
            encoding="utf-8",
        )
        path = self.write_play("OP-007", expand=True)
        gaps = MODULE.serverless_claim_gaps(path, self.root)
        self.assertEqual([gap["symbols"] for gap in gaps], [["OP-007"]])


class CrossKindOwnOffTest(ModuleFixture):
    """跨 kind 一篇主写已关掉，避免 16 type 全量补跑。"""

    def test_dual_kind_same_id_does_not_emit_own_gap(self) -> None:
        self.write_arch("hld_flow.md", "")
        listing = (
            "## 1. 清单\n\n| 编号 | 策略 |\n| --- | --- |\n"
            "| `SETTLE-013` | 调整 |\n\n"
            "## 2. 蓝图\n\n### `OnResult`\n\n1. `SETTLE-013` 落行。\n"
        )
        (self.server / "dd_config.md").write_text(listing, encoding="utf-8")
        (self.server / "dd_step_result.md").write_text(listing, encoding="utf-8")
        gaps = MODULE.collect_gaps(self.server, module_dir=self.root)
        self.assertFalse(
            any(gap.get("reason") == "同一编号被多篇主写" for gap in gaps)
        )
        self.assertFalse(hasattr(MODULE, "cross_kind_own_gaps"))

    def test_merge_same_reason_symbols(self) -> None:
        gaps = [
            {
                "file": "dd_init.md",
                "type": "init",
                "skill": "4-design-detail-logic-skill",
                "reason": "自造编号，不在本局 spec 表",
                "symbols": ["OP-001"],
                "hint": "x",
                "lines": [],
                "redisp": True,
            },
            {
                "file": "dd_init.md",
                "type": "init",
                "skill": "4-design-detail-logic-skill",
                "reason": "自造编号，不在本局 spec 表",
                "symbols": ["OP-002"],
                "hint": "x",
                "lines": [],
                "redisp": True,
            },
        ]
        report = MODULE.render_report(gaps)
        self.assertEqual(report.count("- 缺：自造编号，不在本局 spec 表"), 1)
        self.assertIn("`OP-001`", report)
        self.assertIn("`OP-002`", report)
        self.assertEqual(report.count("4-design-detail-logic-skill:init"), 1)


class DataRecBagGapsTest(ModuleFixture):
    """协议表有 Rec 时 Data 必须占 Get<词根>Rec；只写 Commit 不算过。"""

    def _data(self, listing: str) -> None:
        (self.server / "dd_data.md").write_text(
            "## 1. 清单\n\n| 编号 | 字段 |\n| --- | --- |\n%s\n\n"
            "## 2. 蓝图\n\n无\n" % listing,
            encoding="utf-8",
        )

    def test_commit_only_flags_rec(self) -> None:
        self.write_arch("hld_proto.md", "`MsgSwapThreeRec` `MsgDingQueRec`\n")
        self._data("| `FLOW-013` | `GetSwapThreeCommit` |\n")
        gaps = MODULE.data_rec_bag_gaps(self.server, module_dir=self.root)
        self.assertEqual(
            [gap["reason"] for gap in gaps],
            ["概要协议表有 Rec 时 Data 没有对应 GetXxxRec"],
        )
        self.assertEqual(gaps[0]["symbols"], ["MsgSwapThreeRec", "MsgDingQueRec"])

    def test_rec_gets_pass(self) -> None:
        self.write_arch("hld_proto.md", "`MsgSwapThreeRec` `MsgDingQueRec`\n")
        self._data(
            "| `FLOW-013` | `GetSwapThreeRec` |\n"
            "| `FLOW-017` | `GetDingQueRec` |\n"
        )
        self.assertEqual(MODULE.data_rec_bag_gaps(self.server, module_dir=self.root), [])


class AlgorithmFileResultTest(ModuleFixture):

    def _algo(self, slots: str) -> None:
        (self.server / "dd_algorithm.md").write_text(
            "## 1. 清单\n\n| 编号 | 符号 |\n| --- | --- |\n| `FAN-001` | `TestFan` |\n\n"
            "## 2. 蓝图\n\n%s" % slots,
            encoding="utf-8",
        )

    def test_file_result_line(self) -> None:
        self.write_arch("hld_proto.md", "")
        self._algo("### `TestFan`\n1. 只加成。\n")
        algo = self.server / "dd_algorithm.md"
        argv = [
            "tool-dd-check-blueprint",
            "--module-dir",
            str(self.root),
            "--file",
            str(algo),
        ]
        stdout = io.StringIO()
        with patch.object(sys, "argv", argv):
            with patch.object(MODULE, "collect_gaps", return_value=[]):
                with patch.object(MODULE, "register_owned_ids", return_value=[]):
                    with patch.object(sys, "stdout", stdout):
                        with patch.object(sys, "stderr", io.StringIO()):
                            code = MODULE.main()
        self.assertEqual(code, 0)
        self.assertTrue(stdout.getvalue().startswith("FILE_RESULT type=algorithm exit=0\n"))


class DefineRuntimeTypeTest(ModuleFixture):
    def _write_define(self, symbols: str) -> None:
        (self.server / "dd_define.md").write_text(
            "## 1. 清单\n\n"
            "| 编号 | 一句话 | 符号 | 策略 | 落点 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| `BASE-001` | x | %s | 新增 | ② |\n\n"
            "## 2. 函数蓝图\n\n无\n" % symbols,
            encoding="utf-8",
        )

    def test_dir_k_values_need_type_name(self) -> None:
        self._write_define("`kHuanDirNone`=0 / `kHuanDirUp`=1")
        gaps = MODULE.define_dir_enum_type_gaps(self.server)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["file"], "dd_define.md")
        self.assertIn("HuanDir", gaps[0]["symbols"])

    def test_dir_type_name_passes(self) -> None:
        self._write_define("`HuanDirType` / `kHuanDirNone`=0 / `kHuanDirUp`=1")
        self.assertEqual(MODULE.define_dir_enum_type_gaps(self.server), [])

    def test_hld_copy_rejects_renamed_enum(self) -> None:
        self.write_arch(
            "hld_define.md",
            "| 符号 |\n| --- |\n| `YangZhuType::kYangZhuFree` |\n",
        )
        self._write_define("`YangZhu::kYangZhuZiYou`")
        gaps = MODULE.define_hld_copy_gaps(self.server, self.root)
        self.assertEqual(len(gaps), 1)
        self.assertTrue(any("YangZhu" in str(s) for s in gaps[0]["symbols"]))

    def test_excluded_config_key_is_not_in_roster(self) -> None:
        self.write_arch(
            "hld_config.md",
            "| JSON 字段名 | 处置 |\n| --- | --- |\n| `mode` | 新增 |\n| `player_count` | 排除 |\n",
        )
        (self.server / "dd_config.md").write_text(
            "## 1. 清单\n\n"
            "| 原子项 ID | JSON key | 策略 | 落点 |\n"
            "| --- | --- | --- | --- |\n"
            "| `K-ROOM-01` | `player_count` | 新增 | ② |\n",
            encoding="utf-8",
        )
        gaps = MODULE.config_key_roster_gaps(self.server, self.root)
        self.assertEqual(len(gaps), 1)
        self.assertIn("player_count", gaps[0]["symbols"])

    def test_hld_copy_allows_runtime_row_not_in_hld(self) -> None:
        self.write_arch(
            "hld_define.md",
            "| 符号 |\n| --- |\n| `YangZhuType::kYangZhuFree` |\n",
        )
        self._write_define("`YangZhuType::kYangZhuFree` / `RuntimeRow`")
        self.assertEqual(MODULE.define_hld_copy_gaps(self.server, self.root), [])


class BlockingGapsExitTest(unittest.TestCase):
    """blocking_gaps 直接决定整包交卷退出码：只记账不挡，混入 redisp=True 才失败。"""

    @staticmethod
    def _gap(redisp: bool, typ: str = "unrouted") -> dict:
        return {
            "file": "" if typ == "unrouted" else "dd_step_play.md",
            "type": typ,
            "skill": "6-design-detail-check-skill",
            "reason": "x",
            "symbols": ["OP-099" if redisp is False else "OP-FAKE"],
            "hint": MODULE.COVER_HINT,
            "lines": [],
            "redisp": redisp,
        }

    def _exit_for(self, gaps: list[dict]) -> int:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "3-design" / "server").mkdir(parents=True)
            argv = ["tool-dd-check-blueprint", "--module-dir", str(root)]
            with patch.object(sys, "argv", argv):
                with patch.object(MODULE, "collect_gaps", return_value=gaps):
                    with patch.object(MODULE, "register_owned_ids", return_value=[]):
                        with patch.object(sys, "stdout", io.StringIO()):
                            with patch.object(sys, "stderr", io.StringIO()):
                                return MODULE.main()

    def test_only_redisp_false_exits_zero(self) -> None:
        gaps = [self._gap(False)]
        self.assertEqual(MODULE.blocking_gaps(gaps), [])
        self.assertEqual(self._exit_for(gaps), 0)

    def test_mixed_redisp_true_exits_one(self) -> None:
        gaps = [self._gap(False), self._gap(True, "play")]
        blocked = MODULE.blocking_gaps(gaps)
        self.assertEqual(len(blocked), 1)
        self.assertTrue(blocked[0]["redisp"])
        self.assertEqual(self._exit_for(gaps), 1)


class PlaceholderLeakTest(ModuleFixture):
    """how 套话抄进 §1/§2 必须拦；真实 Set 名和模板词不拦。"""

    def _reasons(self, body: str) -> list[str]:
        path = self.server / "dd_config.md"
        path.write_text(
            "# Config\n\n## 1. 清单\n\n"
            "| 编号 | JSON key | SetXxx | 策略 |\n"
            "| --- | --- | --- | --- |\n"
            "| CFG-001 | speed | SetSpeed | 新增 |\n\n"
            "## 2. 函数蓝图\n\n%s\n" % body,
            encoding="utf-8",
        )
        return [gap["reason"] for gap in MODULE.check_file(path)]

    def test_how_setxxx_default_flags(self) -> None:
        reasons = self._reasons("1. Reset 里 SetXxx(缺省)")
        self.assertTrue(any("占位函数名" in reason for reason in reasons))

    def test_brace_getxxx_flags(self) -> None:
        reasons = self._reasons("### `{GetXxx}`（查询）")
        self.assertTrue(any("占位函数名" in reason for reason in reasons))

    def test_real_setters_do_not_flag(self) -> None:
        reasons = self._reasons("1. Reset 里 `SetSpeed(0)`、`SetJuCount(8)`")
        self.assertFalse(any("占位函数名" in reason for reason in reasons))

    def test_template_word_without_paren_does_not_flag(self) -> None:
        reasons = self._reasons("1. 读 GetXxx，清单列写 SetXxx")
        self.assertFalse(any("占位函数名" in reason for reason in reasons))


class FantypeJsonKeyGapsTest(ModuleFixture):
    """谓词点名创房 key 必须删 key；补 GetXxx 不能过门。"""

    def _hld(self) -> None:
        self.write_arch(
            "hld_config.md",
            "| JSON 字段名 |\n| --- |\n| `zhuang_dian_di_hu` |\n",
        )

    def _fantype(self, listing_cell: str, body: str) -> None:
        (self.server / "dd_fantype.md").write_text(
            "# FanType\n\n## 1. 清单\n\n"
            "| 编号 | 符号 | 判定口径 |\n| --- | --- | --- |\n"
            "| FAN-023 | `IsFanTypeDiHu` | %s |\n\n"
            "## 2. 蓝图\n\n### `IsFanTypeDiHu`\n%s\n" % (listing_cell, body),
            encoding="utf-8",
        )

    def test_key_flags_heading_not_key(self) -> None:
        self._hld()
        self._fantype("地胡", "读 `zhuang_dian_di_hu`")
        gaps = MODULE.fantype_json_key_read_gaps(self.server, self.root)
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["symbols"], ["IsFanTypeDiHu"])
        self.assertIn("删掉", gaps[0]["reason"])
        self.assertNotIn("GetXxx", gaps[0]["reason"])

    def test_getxxx_does_not_clear_key(self) -> None:
        self._hld()
        self._fantype("地胡", "读 `zhuang_dian_di_hu` 再 GetZhuangDianDiHu()")
        gaps = MODULE.fantype_json_key_read_gaps(self.server, self.root)
        self.assertEqual(len(gaps), 1)

    def test_no_key_passes(self) -> None:
        self._hld()
        self._fantype("地胡", "读基类已填字段，不点名创房 JSON key")
        self.assertEqual(MODULE.fantype_json_key_read_gaps(self.server, self.root), [])


class ForbiddenPhraseTest(ModuleFixture):
    """见上家不是指代式；见上 / 同上仍拦。"""

    def _reasons(self, line: str) -> list[str]:
        path = self.server / "dd_fantype.md"
        path.write_text(
            "# FanType\n\n## 1. 清单\n\n| 编号 |\n| --- |\n| FAN-001 |\n\n"
            "## 2. 蓝图\n\n%s\n" % line,
            encoding="utf-8",
        )
        return [gap["reason"] for gap in MODULE.check_file(path)]

    def test_see_shangjia_does_not_flag(self) -> None:
        self.assertFalse(any("指代式" in reason for reason in self._reasons("来源座是见上家")))

    def test_see_above_flags(self) -> None:
        self.assertTrue(any("指代式" in reason for reason in self._reasons("口径见上")))

    def test_same_as_above_flags(self) -> None:
        self.assertTrue(any("指代式" in reason for reason in self._reasons("同上")))


class ReportOmitsHintTest(unittest.TestCase):
    """补跑只认缺 / 符号 / 原文；kind hint 不得进报告。"""

    def test_render_omits_bufa(self) -> None:
        gaps = [
            {
                "file": "dd_fantype.md",
                "type": "fantype",
                "skill": "2-design-detail-core-skill",
                "reason": "L44 出现禁止句「指代式表述」",
                "symbols": [],
                "hint": "标题用冻结表枚举 `kGftid*` 或谓词 `IsFanType*`",
                "lines": ["L44: 口径见上"],
                "redisp": True,
            }
        ]
        report = MODULE.render_report(gaps)
        self.assertNotIn("补法", report)
        self.assertNotIn("kGftid*", report)
        self.assertIn("L44 出现禁止句", report)
        self.assertIn("2-design-detail-core-skill:fantype", report)


class ClaimOnceTest(ModuleFixture):
    """未点名不进 REDISPATCH，也不再写认领账。"""

    def setUp(self) -> None:
        super().setUp()
        (self.root / "1-spec" / "spec_op.md").write_text(
            _spec_with_server(
                ("OP-099", "FP-OP-Z1", "校验并推进"),
                ("HU-007", "FP-HU-A1", "校验并推进"),
            ),
            encoding="utf-8",
        )
        (self.root / "2-arch" / "hld_flow.md").write_text("", encoding="utf-8")
        (self.server / "dd_step_hu.md").write_text(
            "## 1. 清单\n\n"
            "| 编号 | 一句话 | 符号 | 策略 |\n"
            "| --- | --- | --- | --- |\n"
            "| `HU-001` | 胡资格 | `HuStep` | 调整 |\n",
            encoding="utf-8",
        )
        (self.server / "dd_init.md").write_text(
            "## 1. 清单\n\n"
            "| 编号 | 一句话 | 符号 |\n"
            "| --- | --- | --- |\n"
            "| `OP-001` | 焊装 | `PlayStep` |\n",
            encoding="utf-8",
        )

    def _unrouted_gaps(self) -> list[dict[str, object]]:
        return MODULE.coverage_gaps(self.root, self.server)

    def test_slots_skip_init(self) -> None:
        slots = MODULE.collect_claim_slots(self.server)
        self.assertTrue(slots)
        self.assertTrue(all(slot["file"] != "dd_init.md" for slot in slots))
        self.assertEqual(slots[0]["file"], "dd_step_hu.md")

    def test_need_claim_on_unrouted_without_stamp(self) -> None:
        gaps = self._unrouted_gaps()
        self.assertTrue(gaps)
        stdout = io.StringIO()
        with patch.object(sys, "stdout", stdout):
            MODULE.emit_claim_once(self.root, self.server, gaps, None)
        text = stdout.getvalue()
        self.assertNotIn("NEED_CLAIM=1", text)
        self.assertFalse((self.root / "3-design" / "runtime" / "claim_once.md").is_file())

    def test_stamp_covers_leftover_skips_second_claim(self) -> None:
        stamp = self.server / "id_claim_once.done"
        stamp.write_text(MODULE.render_claim_stamp(["OP-099", "HU-007"]), encoding="utf-8")
        stdout = io.StringIO()
        with patch.object(sys, "stdout", stdout):
            MODULE.emit_claim_once(self.root, self.server, self._unrouted_gaps(), None)
        text = stdout.getvalue()
        self.assertNotIn("CLAIM_DONE=1", text)
        self.assertNotIn("NEED_CLAIM=1", text)
        self.assertFalse((self.root / "3-design" / "runtime" / "claim_once.md").is_file())

    def test_new_leftover_id_not_in_stamp_needs_claim(self) -> None:
        stamp = self.server / "id_claim_once.done"
        stamp.write_text(MODULE.render_claim_stamp(["OP-001"]), encoding="utf-8")
        stdout = io.StringIO()
        with patch.object(sys, "stdout", stdout):
            MODULE.emit_claim_once(self.root, self.server, self._unrouted_gaps(), None)
        self.assertNotIn("NEED_CLAIM=1", stdout.getvalue())
        self.assertFalse((self.root / "3-design" / "runtime" / "claim_once.md").is_file())

    def test_file_mode_does_not_need_claim(self) -> None:
        stdout = io.StringIO()
        with patch.object(sys, "stdout", stdout):
            MODULE.emit_claim_once(
                self.root, self.server, self._unrouted_gaps(), self.server / "dd_step_hu.md"
            )
        text = stdout.getvalue()
        self.assertNotIn("NEED_CLAIM=1", text)
        self.assertNotIn("CLAIM_FILE=", text)
        self.assertFalse((self.root / "3-design" / "runtime" / "claim_once_dd_step_hu.md").is_file())

    def test_file_mode_skips_init(self) -> None:
        stdout = io.StringIO()
        with patch.object(sys, "stdout", stdout):
            MODULE.emit_claim_once(
                self.root, self.server, [], self.server / "dd_init.md"
            )
        self.assertEqual(stdout.getvalue(), "")

    def test_file_stamp_does_not_trigger_file_claim(self) -> None:
        (self.server / "id_claim_once.done").write_text(
            MODULE.render_claim_stamp(["OP-099"]), encoding="utf-8"
        )
        stdout = io.StringIO()
        with patch.object(sys, "stdout", stdout):
            MODULE.emit_claim_once(
                self.root, self.server, [], self.server / "dd_step_hu.md"
            )
        self.assertNotIn("NEED_CLAIM=1", stdout.getvalue())

    def test_reuse_rows_are_not_claim_slots(self) -> None:
        (self.server / "dd_step_play.md").write_text(
            "## 1. 清单\n\n"
            "| 编号 | 一句话 | 符号 | 策略 |\n"
            "| --- | --- | --- | --- |\n"
            "| `OP-009` | 超时 | `PlayStep` | 复用 |\n",
            encoding="utf-8",
        )
        slots = MODULE.collect_claim_slots(self.server, "dd_step_play.md")
        self.assertEqual(slots, [])

    def test_file_stamp_presence_does_not_claim(self) -> None:
        (self.server / "id_claim_once_dd_step_hu.done").write_text(
            MODULE.render_claim_stamp(["HU-007"]), encoding="utf-8"
        )
        stdout = io.StringIO()
        with patch.object(sys, "stdout", stdout):
            MODULE.emit_claim_once(
                self.root, self.server, [], self.server / "dd_step_hu.md"
            )
        self.assertNotIn("NEED_CLAIM=1", stdout.getvalue())
        self.assertNotIn("CLAIM_DONE=1", stdout.getvalue())

    def test_filter_keeps_related_drops_click(self) -> None:
        slots = [
            {
                "file": "dd_step_hu.md",
                "ids": "`HU-001` `SETTLE-001`",
                "summary": "胡资格即时分封顶",
                "symbol": "HuStep",
            }
        ]
        leftover = [
            {
                "id": "HU-007",
                "prefix": "HU",
                "summary": "过手胡未勾选",
                "title": "",
                "cond": "",
                "quote": "",
                "server_duty": "",
            },
            {
                "id": "OP-003",
                "prefix": "OP",
                "summary": "点击已提起的牌",
                "title": "",
                "cond": "",
                "quote": "",
                "server_duty": "",
            },
            {
                "id": "SETTLE-004",
                "prefix": "SETTLE",
                "summary": "自摸加底超封顶",
                "title": "",
                "cond": "",
                "quote": "",
                "server_duty": "",
            },
            {
                "id": "BASE-009",
                "prefix": "BASE",
                "summary": "提及听牌时",
                "title": "",
                "cond": "",
                "quote": "",
                "server_duty": "",
            },
        ]
        kept = [item["id"] for item in MODULE.filter_claim_leftover(leftover, slots)]
        self.assertIn("HU-007", kept)
        self.assertIn("SETTLE-004", kept)
        self.assertNotIn("OP-003", kept)
        self.assertNotIn("BASE-009", kept)

    def test_main_exit_zero_prints_need_claim(self) -> None:
        gaps = self._unrouted_gaps()
        argv = ["tool-dd-check-blueprint", "--module-dir", str(self.root)]
        stdout = io.StringIO()
        with patch.object(sys, "argv", argv):
            with patch.object(MODULE, "collect_gaps", return_value=gaps):
                with patch.object(MODULE, "register_owned_ids", return_value=[]):
                    with patch.object(sys, "stdout", stdout):
                        with patch.object(sys, "stderr", io.StringIO()):
                            self.assertEqual(MODULE.main(), 0)
        self.assertNotIn("NEED_CLAIM=1", stdout.getvalue())
        self.assertFalse((self.root / "3-design" / "runtime" / "claim_once.md").is_file())
        tail = MODULE.render_report(gaps).rsplit("REDISPATCH:", 1)[-1]
        self.assertNotIn("unrouted", tail)


_BULLET_SPEC = """# play 模块规格

## `AT-ST-002-001` 固定漂模式
- **功能点 ID**：`FP-ST-002-002`
- **阶段 ID**：`ST-002`
- **端侧职责**：服务端：冻结漂分并下发；客户端：展示控件；协作边界：服务端权威
- **来源定位**：§7.2

## `AT-ST-002-007` 选漂 UI 瞬间
- **功能点 ID**：`FP-ST-002-006`
- **阶段 ID**：`ST-002`
- **端侧职责**：客户端：瞬间出现选漂面板；协作边界：无服务端行为
"""


class NewSpecFormatTest(ModuleFixture):
    """新 spec 模块规格（逐原子项 bullet / AT-ST 号）必须被解析。"""

    def test_atomic_id_matches(self) -> None:
        self.assertEqual(MODULE.SPEC_ID_RE.findall("AT-ST-002-001"), ["AT-ST-002-001"])
        self.assertEqual(MODULE.SPEC_ID_RE.findall("FP-ST-002-001"), ["FP-ST-002-001"])

    def test_bullet_server_item_parsed(self) -> None:
        (self.root / "1-spec" / "spec_play.md").write_text(_BULLET_SPEC, encoding="utf-8")
        items = {i["id"]: i for i in MODULE.collect_spec_items(self.root / "1-spec")}
        self.assertIn("AT-ST-002-001", items)
        self.assertEqual(items["AT-ST-002-001"]["fp_id"], "FP-ST-002-002")
        self.assertEqual(items["AT-ST-002-001"]["server_duty"], "冻结漂分并下发")

    def test_client_only_bullet_has_no_server_duty(self) -> None:
        (self.root / "1-spec" / "spec_play.md").write_text(_BULLET_SPEC, encoding="utf-8")
        items = {i["id"]: i for i in MODULE.collect_spec_items(self.root / "1-spec")}
        self.assertEqual(items["AT-ST-002-007"]["server_duty"], "")

    def test_scope_allows_feature_id_column(self) -> None:
        (self.root / "1-spec" / "spec_play.md").write_text(_BULLET_SPEC, encoding="utf-8")
        (self.server / "dd_step_play.md").write_text(
            "## 1. 清单\n\n"
            "| 原子项 ID | 功能点 ID | 一句话 |\n| --- | --- | --- |\n"
            "| `AT-ST-002-001` | `FP-ST-002-002` | x |\n",
            encoding="utf-8",
        )
        self.assertEqual(MODULE.scope_gaps(self.server / "dd_step_play.md", self.root), [])

    def test_scope_flags_unknown_id(self) -> None:
        (self.root / "1-spec" / "spec_play.md").write_text(_BULLET_SPEC, encoding="utf-8")
        (self.server / "dd_step_play.md").write_text(
            "## 1. 清单\n\n"
            "| 原子项 ID | 一句话 |\n| --- | --- |\n"
            "| `AT-ST-999-999` | x |\n",
            encoding="utf-8",
        )
        self.assertTrue(MODULE.scope_gaps(self.server / "dd_step_play.md", self.root))

    def test_step_blank_y_reported(self) -> None:
        (self.server / "dd_step_play.md").write_text(
            "## 1. 清单\n\n"
            "| 原子项 ID | 功能点 ID | 一句话 | 符号 | 策略 | 落点 | 差量 Y |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-002-001` | `FP-ST-002-002` | x | `PlayStep` | 调整 | ② | |\n",
            encoding="utf-8",
        )
        gaps = MODULE.check_file(self.server / "dd_step_play.md")
        self.assertTrue(any("列留空" in str(g.get("reason")) for g in gaps))

    def test_step_filled_y_ok(self) -> None:
        (self.server / "dd_step_play.md").write_text(
            "## 1. 清单\n\n"
            "| 原子项 ID | 功能点 ID | 一句话 | 符号 | 策略 | 落点 | 差量 Y |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-002-001` | `FP-ST-002-002` | x | `PlayStep` | 调整 | ② | 差某条件，落 `MakePower` |\n"
            "## 2. 蓝图\n\n### `PlayStep`（`调整` · `②`）\n1. 差某条件，落 `MakePower`。\n",
            encoding="utf-8",
        )
        gaps = MODULE.check_file(self.server / "dd_step_play.md")
        self.assertFalse(any("列留空" in str(g.get("reason")) for g in gaps))

    def test_step_delete_strategy_y_mismatch(self) -> None:
        (self.server / "dd_step_play.md").write_text(
            "## 1. 清单\n\n"
            "| 原子项 ID | 功能点 ID | 一句话 | 符号 | 策略 | 落点 | 差量 Y |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-002-001` | `FP-ST-002-002` | x | `PlayStep` | 删 | ② | 无 Y |\n"
            "## 2. 蓝图\n\n### `PlayStep`\n1. x\n",
            encoding="utf-8",
        )
        gaps = MODULE.check_file(self.server / "dd_step_play.md")
        self.assertTrue(any("策略「删」" in str(g.get("reason")) for g in gaps))

    def test_step_real_y_without_blueprint(self) -> None:
        (self.server / "dd_step_play.md").write_text(
            "## 1. 清单\n\n"
            "| 原子项 ID | 功能点 ID | 一句话 | 符号 | 策略 | 落点 | 差量 Y |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| `AT-ST-002-001` | `FP-ST-002-002` | x | `PlayStep` | 调整 | ② | 差某条件落 `MakePower` |\n"
            "## 2. 蓝图\n\n无\n",
            encoding="utf-8",
        )
        gaps = MODULE.check_file(self.server / "dd_step_play.md")
        self.assertTrue(any("§2 蓝图无" in str(g.get("reason")) for g in gaps))


if __name__ == "__main__":
    unittest.main()

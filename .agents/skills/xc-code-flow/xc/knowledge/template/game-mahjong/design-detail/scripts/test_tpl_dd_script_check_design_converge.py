# -*- coding: utf-8 -*-
"""详设收敛闸门：进 Action 两参裸边、跨文件类名、delta 不得丢落 M-*。"""
from __future__ import annotations

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parent / "tpl-dd-script-check-design-md.py"
    spec = importlib.util.spec_from_file_location("check_design_md", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _load_hld():
    path = (
        Path(__file__).resolve().parents[2]
        / "design-arch"
        / "scripts"
        / "tpl-da-script-check-hld-md.py"
    )
    spec = importlib.util.spec_from_file_location("check_hld_md", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class BareAddNextTwoArgTests(unittest.TestCase):
    def test_two_arg_addnext_into_action_fails(self):
        impl = _load()
        text = "| ding_que → action | `AddNext(ding_que, action)` | 阶段迁移 |\n"
        errs = impl._check_impl_risks(text, "M-flow.md")
        self.assertTrue(any("AddNext" in e and "Action" in e for e in errs), errs)

    def test_addnexts_into_action_passes(self):
        impl = _load()
        text = "| ding_que → action | `AddNexts(action, {play})` | 第一拍候选 |\n"
        errs = impl._check_impl_risks(text, "M-flow.md")
        self.assertFalse(any("bare AddNext" in e for e in errs), errs)

    def test_linear_addnext_not_into_action_passes(self):
        impl = _load()
        text = "| take_first → huan_zhang | `AddNext(take_first, huan_zhang)` | 发牌后 |\n"
        errs = impl._check_impl_risks(text, "M-flow.md")
        self.assertFalse(any("bare AddNext" in e for e in errs), errs)


class StepClassAcrossModulesTests(unittest.TestCase):
    def test_flow_parent_vs_step_derived_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-flow.md").write_text(
                "| StepKey | 场景 | 框架基类 | 类名 |\n"
                "| --- | --- | --- | --- |\n"
                "| Action | hub | `ActionStep` | `ActionStep` |\n",
                encoding="utf-8",
            )
            (srv / "M-step-action.md").write_text(
                "| StepKey | 场景 | 框架基类 | 类名 |\n"
                "| --- | --- | --- | --- |\n"
                "| Action | hub | `ActionStep` | `CommonGameActionStep` |\n",
                encoding="utf-8",
            )
            errs = impl._check_step_class_across_modules(tmp, "design_server.md")
            self.assertTrue(any("Action" in e and "CommonGameActionStep" in e for e in errs), errs)
            self.assertTrue(any("W0" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_matching_class_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-flow.md").write_text(
                "| StepKey | 场景 | 框架基类 | 类名 |\n"
                "| --- | --- | --- | --- |\n"
                "| Action | hub | `ActionStep` | `CommonGameActionStep` |\n",
                encoding="utf-8",
            )
            (srv / "M-step-action.md").write_text(
                "| StepKey | 场景 | 框架基类 | 类名 |\n"
                "| --- | --- | --- | --- |\n"
                "| Action | hub | `ActionStep` | `CommonGameActionStep` |\n",
                encoding="utf-8",
            )
            errs = impl._check_step_class_across_modules(tmp, "design_server.md")
            self.assertEqual(errs, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class KeepFactsDesignAnchorTests(unittest.TestCase):
    def test_m_module_anchor_missing_token_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "runtime").mkdir()
            (tmp / "runtime" / "delta_flow.md").write_text(
                "### 不得丢（闸门）\n\n"
                "| SPEC | 落点 | 事实 |\n"
                "| --- | --- | --- |\n"
                "| FLOW-006 | M-flow | AddNexts |\n",
                encoding="utf-8",
            )
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-flow.md").write_text("AddNext(ding_que, action)\n", encoding="utf-8")
            errs = impl._check_delta_keep_facts_design(tmp, "design_server.md")
            self.assertTrue(any("AddNexts" in e and "FLOW-006" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_m_module_anchor_present_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "runtime").mkdir()
            (srv := tmp / "design" / "server").mkdir(parents=True)
            (tmp / "runtime" / "delta_flow.md").write_text(
                "### 不得丢（闸门）\n\n"
                "| SPEC | 落点 | 事实 |\n"
                "| --- | --- | --- |\n"
                "| FLOW-006 | M-flow | AddNexts |\n",
                encoding="utf-8",
            )
            (srv / "M-flow.md").write_text("AddNexts(action, {play})\n", encoding="utf-8")
            errs = impl._check_delta_keep_facts_design(tmp, "design_server.md")
            self.assertEqual(errs, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_hld_gate_skips_m_module_anchor(self):
        hld = _load_hld()
        rows = hld.parse_delta_keep_facts(
            "### 不得丢（闸门）\n\n"
            "| SPEC | 落点 | 事实 |\n"
            "| --- | --- | --- |\n"
            "| FLOW-006 | §5 | 庄家先打 |\n"
            "| FLOW-006 | M-flow | AddNexts |\n"
        )
        hld_ok = "# hld\n## 5. 打牌完整流程\n定缺后庄家先打。\n"
        errs = hld.check_delta_keep_facts(hld_ok, rows)
        self.assertEqual(errs, [])


class HuPowerHookTests(unittest.TestCase):
    def test_testhu_bare_one_with_factory_fails(self):
        impl = _load()
        text = (
            "NewFanFuncParams\n"
            "| TestHu（自摸判胡/拆牌） | ①委托父类 |\n"
            "| CheckHu | ② override 工厂 |\n"
        )
        errs = impl._check_impl_risks(text, "M-step-hu.md")
        self.assertTrue(any("TestHu" in e and "①" in e for e in errs), errs)

    def test_que_in_checkhu_fails(self):
        impl = _load()
        text = (
            "CheckHu：缺门才能胡恒强制，被 JudgeSelf 调 CheckHu 发权。\n"
            "TestHu ①委托父类。\n"
        )
        errs = impl._check_impl_risks(text, "M-step-hu.md")
        self.assertTrue(any("缺门" in e or "CheckHu" in e for e in errs), errs)

    def test_testhu_override_checkhu_landing_passes(self):
        impl = _load()
        text = (
            "NewFanFuncParams\n"
            "② override TestHu：缺门/已胡/工厂判番/起胡（发权）。\n"
            "CheckHu 沿用框架① Execute 落地记胡座 MsgHuEx。\n"
            "JudgeSelf 委托 TestHu。\n"
        )
        errs = impl._check_impl_risks(text, "M-step-hu.md")
        self.assertFalse(
            any("TestHu" in e or "缺门" in e or "发权" in e for e in errs),
            errs,
        )


class FnStepDepthTests(unittest.TestCase):
    def test_thin_outline_fails(self):
        impl = _load()
        corpus = (
            "### FN-hu-01\n"
            "| 策略 | ② override |\n"
            "**实现步骤**：\n"
            "1. 检查缺门\n"
            "2. 检查 2 倍起胡\n"
            "3. 通过后调父类\n"
        )
        errs = impl._check_fn_step_depth(corpus, "M-step-hu.md")
        self.assertTrue(any("FN-hu-01" in e and "3 numbered" in e for e in errs), errs)

    def test_five_steps_passes(self):
        impl = _load()
        corpus = (
            "### FN-hu-01\n"
            "| 策略 | ② override |\n"
            "**实现步骤**：\n"
            "1. a\n2. b\n3. c\n4. d\n5. e\n"
        )
        errs = impl._check_fn_step_depth(corpus, "M-step-hu.md")
        self.assertEqual(errs, [])

    def test_strategy_one_skipped(self):
        impl = _load()
        corpus = (
            "### FN-play-01\n"
            "| 策略 | ①复用验证点 |\n"
            "**实现步骤**（①）：\n"
            "1. 对照父类\n"
        )
        errs = impl._check_fn_step_depth(corpus, "M-step-play.md")
        self.assertEqual(errs, [])


def _load_waves():
    path = (
        Path(__file__).resolve().parent
        / "server"
        / "tpl-dd-script-plan-parallel-waves.py"
    )
    spec = importlib.util.spec_from_file_location("plan_parallel_waves", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class DeclaredSpecNotOneTests(unittest.TestCase):
    def test_kong_one_inline_judge_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "spec_play.md").write_text(
                "定缺花色不得杠（OP-027）。\n", encoding="utf-8"
            )
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-step-kong.md").write_text(
                "| MKong | 直杠 | `MKongStep` | ① | 定缺花色禁杠；①无override |\n"
                "### Judge 落点（非 FN；三型①复用内联）\n"
                "| 定缺禁直杠 | `CommonGameMKongStep::Judge` |\n",
                encoding="utf-8",
            )
            errs = impl._check_spec_action_limit_to_judge("design_server.md", tmp)
            self.assertTrue(
                any("①" in e or "Judge" in e or "杠" in e for e in errs), errs
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_kong_two_judge_fn_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "spec_play.md").write_text(
                "定缺花色不得杠（OP-027）。\n", encoding="utf-8"
            )
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-step-kong.md").write_text(
                "| MKong | 直杠 | ② | 定缺禁杠 FN-kong-01 |\n"
                "### FN-kong-01 `CommonGameMKongStep::Judge`\n"
                "| 策略 | ② override |\n"
                "定缺花色禁杠。\n",
                encoding="utf-8",
            )
            errs = impl._check_spec_action_limit_to_judge("design_server.md", tmp)
            self.assertEqual(errs, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class FnClassVsStepTableTests(unittest.TestCase):
    """RC-FN-STEP-MATCH：单动作 Judge 挂错类 / 挂在标①的类上。"""

    def test_judge_pung_on_action_hub_fails(self):
        impl = _load()
        corpus = (
            "### FN-action-01 `CommonActionStep::JudgePung` — 碰权限判定\n"
            "| 策略 | ② override |\n"
        )
        errs = impl._check_fn_class_vs_step_table(None, corpus, "design_server.md")
        self.assertTrue(
            any("JudgePung" in e and "枢纽" in e for e in errs), errs
        )

    def test_judge_kong_on_action_step_fails(self):
        impl = _load()
        corpus = (
            "### FN-action-02 `ActionStep::JudgeKong` — 杠权限判定\n"
            "| 策略 | ② override |\n"
        )
        errs = impl._check_fn_class_vs_step_table(None, corpus, "design_server.md")
        self.assertTrue(any("JudgeKong" in e for e in errs), errs)

    def test_judge_on_own_step_class_passes(self):
        impl = _load()
        corpus = (
            "### FN-pung-01 `CommonGamePungStep::Judge`\n"
            "| 策略 | ② override |\n"
        )
        errs = impl._check_fn_class_vs_step_table(None, corpus, "design_server.md")
        self.assertEqual(errs, [])

    def test_judge_fn_on_class_marked_one_in_step_table_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-flow.md").write_text(
                "### Step 全表\n\n"
                "| StepKey | 场景 | 框架基类 | 类名 | ①②③ |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| MKong | 直杠 | `MKongStep` | `MKongStep` | ①无override |\n"
                "\n### InitStep 焊装\n",
                encoding="utf-8",
            )
            corpus = (
                "### FN-action-01 `MKongStep::JudgeKong`\n"
                "| 策略 | ② override |\n"
            )
            errs = impl._check_fn_class_vs_step_table(tmp, corpus, "design_server.md")
            self.assertTrue(any("MKongStep" in e and "①" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_judge_fn_on_class_marked_two_three_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-flow.md").write_text(
                "### Step 全表\n\n"
                "| StepKey | 场景 | 框架基类 | 类名 | ①②③ |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| MKong | 直杠 | `MKongStep` | `CommonGameMKongStep` | ②override |\n"
                "\n### InitStep 焊装\n",
                encoding="utf-8",
            )
            corpus = (
                "### FN-kong-01 `CommonGameMKongStep::Judge`\n"
                "| 策略 | ② override |\n"
            )
            errs = impl._check_fn_class_vs_step_table(tmp, corpus, "design_server.md")
            self.assertEqual(errs, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class StepTableActionRowTests(unittest.TestCase):
    """RC-STEP-TABLE-ROW：SPEC 提碰/杠/吃时 Step 全表须有对应行。"""

    def test_spec_pung_missing_row_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "spec_play.md").write_text(
                "他家出牌后可碰（OP-008）。\n", encoding="utf-8"
            )
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-flow.md").write_text(
                "### Step 全表\n\n"
                "| StepKey | 场景 | 框架基类 | 类名 |\n"
                "| --- | --- | --- | --- |\n"
                "| MKong | 直杠 | `MKongStep` | `MKongStep` |\n"
                "\n### InitStep 焊装\n",
                encoding="utf-8",
            )
            errs = impl._check_step_table_action_rows(tmp, "design_server.md")
            self.assertTrue(any("碰" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_spec_pung_row_present_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "spec_play.md").write_text(
                "他家出牌后可碰（OP-008）。\n", encoding="utf-8"
            )
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-flow.md").write_text(
                "### Step 全表\n\n"
                "| StepKey | 场景 | 框架基类 | 类名 |\n"
                "| --- | --- | --- | --- |\n"
                "| Pung | 碰 | `PungStep` | `CommonGamePungStep` |\n"
                "\n### InitStep 焊装\n",
                encoding="utf-8",
            )
            errs = impl._check_step_table_action_rows(tmp, "design_server.md")
            self.assertEqual(errs, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_chow_disabled_explicitly_does_not_require_row(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "spec_play.md").write_text(
                "血战麻将不允许吃牌操作。\n", encoding="utf-8"
            )
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-flow.md").write_text(
                "### Step 全表\n\n"
                "| StepKey | 场景 | 框架基类 | 类名 |\n"
                "| --- | --- | --- | --- |\n"
                "| Action | 行牌 | `ActionStep` | `ActionStep` |\n"
                "\n### InitStep 焊装\n",
                encoding="utf-8",
            )
            errs = impl._check_step_table_action_rows(tmp, "design_server.md")
            self.assertEqual(errs, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class WavePlanPromptTests(unittest.TestCase):
    def test_w1_units_at_most_two_domain_cards(self):
        mod = _load_waves()
        for u in mod.PARALLEL_UNITS:
            cards = u.get("domain_cards") or []
            self.assertLessEqual(len(cards), 2, u["unit_id"])
            self.assertTrue(cards, u["unit_id"])

    def test_context_must_read_hld_chapter(self):
        mod = _load_waves()
        ctx = next(u for u in mod.PARALLEL_UNITS if u["unit_id"] == "M-context")
        self.assertIn("hld.md", ctx["must_read"])
        self.assertIn("§4.1", ctx["focus"])
        self.assertIn("FillMsgGameState", ctx["focus"])

    def test_hu_focus_testhu_not_judge_only(self):
        mod = _load_waves()
        hu = next(u for u in mod.PARALLEL_UNITS if u["unit_id"] == "M-step-hu")
        self.assertIn("TestHu", hu["focus"])
        self.assertIn("CheckHu", hu["focus"])
        self.assertIn("5～15", hu["focus"])
        self.assertIn("JudgeSelf", hu["focus"])
        self.assertIn("HuStep::Judge", hu["focus"])
        self.assertNotIn("定缺", hu["focus"])

    def test_l0_forbids_bulk_hu_spec_as_one(self):
        mod = _load_waves()
        waves = mod.build_waves(8, False)
        l0 = next(u for u in waves[0]["units"] if u["unit_id"] == "L0")
        self.assertIn("HU-002", l0["focus"])
        self.assertIn("①", l0["focus"])
        self.assertIn("spec_index.md", l0["must_read"])
        self.assertIn("轴A", l0["focus"])
        self.assertIn("SetDuoXiang(false)", l0["focus"])
        self.assertIn("M-step-huan-zhang", l0["focus"])

    def test_settle_reads_hld_not_fat_context(self):
        mod = _load_waves()
        waves = mod.build_waves(8, False)
        w2 = next(w for w in waves if w["wave_id"] == "W2")
        settle = next(u for u in w2["units"] if u["unit_id"] == "M-settle")
        self.assertIn("hld.md", settle["must_read"])
        self.assertNotIn("design/server/M-context.md", settle["must_read"])
        self.assertNotIn("擦挂", settle["focus"])
        self.assertRegex(settle["focus"], r"SPEC|hld|已声明")

    def test_w0_flow_reads_spec_play(self):
        mod = _load_waves()
        waves = mod.build_waves(8, False)
        flow = next(u for u in waves[0]["units"] if u["unit_id"] == "M-flow")
        self.assertIn("spec_play.md", flow["must_read"])
        self.assertIn("hld.md", flow["must_read"])

    def test_kong_focus_requires_two_judge(self):
        mod = _load_waves()
        kong = next(u for u in mod.PARALLEL_UNITS if u["unit_id"] == "M-step-kong")
        self.assertRegex(kong["focus"], r"②|Judge")
        self.assertIn("SPEC", kong["focus"])
        self.assertNotIn("OP-027", kong["focus"])
        self.assertNotIn("擦挂", kong["focus"])
        self.assertNotIn("及时雨", kong["focus"])

    def test_play_focus_follows_spec_not_named_hooks(self):
        mod = _load_waves()
        play = next(u for u in mod.PARALLEL_UNITS if u["unit_id"] == "M-step-play")
        self.assertIn("SPEC", play["focus"])
        self.assertIn("未声明", play["focus"])
        self.assertIn("②", play["focus"])
        for tok in ("must_que", "飘", "跟庄", "十风"):
            self.assertNotIn(tok, play["focus"], tok)

    def test_closing_card_is_profile_short(self):
        mod = _load_waves()
        self.assertTrue(mod.CLOSING_CARD.endswith("fw-mah-dd-closing-short.md"))
        card = (
            Path(__file__).resolve().parents[4]
            / "frameworks"
            / "server"
            / "game-mahjong"
            / "base"
            / "mahs"
            / "fw-mah-dd-closing-short.md"
        )
        self.assertTrue(card.is_file(), card)
        body = card.read_text(encoding="utf-8")
        self.assertIn("5～15", body)
        self.assertIn("②", body)
        self.assertIn("Judge", body)
        self.assertIn("已声明", body)
        self.assertIn("SetDuoXiang(false)", body)
        self.assertIn("CommonGame*", body)
        self.assertIn("MsgGameConfig", body)
        self.assertIn("FillMsgGameState", body)
        self.assertIn("HuStep::Judge", body)
        for tok in ("擦挂", "定缺", "飘", "及时雨", "TestHu"):
            self.assertNotIn(tok, body, tok)

    def test_plan_payload_includes_closing_card(self):
        mod = _load_waves()
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            root.mkdir(parents=True, exist_ok=True)
            self.assertEqual(mod.main(["--module-dir", str(root)]), 0)
            yml = (root / "runtime" / "design" / "parallel_waves.yaml").read_text(
                encoding="utf-8"
            )
            self.assertIn("fw-mah-dd-closing-short.md", yml)

    def test_named_play_hooks_not_in_any_w1_focus(self):
        mod = _load_waves()
        blob = " ".join(u["focus"] for u in mod.PARALLEL_UNITS)
        for tok in ("飘", "跟庄", "十风", "must_que", "OP-027"):
            self.assertNotIn(tok, blob, tok)

    def test_action_focus_disclaims_single_action_judge(self):
        """RC-FN-STEP-MATCH 生成前防线：Action focus 须点名不得开 Judge{Pung,Kong,Chow}。"""
        mod = _load_waves()
        action = next(u for u in mod.PARALLEL_UNITS if u["unit_id"] == "M-step-action")
        for tok in ("JudgePung", "JudgeKong", "JudgeChow", "M-step-pung", "M-step-kong"):
            self.assertIn(tok, action["focus"], tok)

    def test_pung_kong_chow_focus_reasserts_ownership(self):
        mod = _load_waves()
        for unit_id in ("M-step-pung", "M-step-kong", "M-step-chow"):
            u = next(v for v in mod.PARALLEL_UNITS if v["unit_id"] == unit_id)
            self.assertIn("M-step-action", u["focus"], unit_id)
            self.assertRegex(u["focus"], r"唯一落点", unit_id)


class AxisAAndFirstGameConvergeTests(unittest.TestCase):
    def test_l0_single_xiang_vs_flow_multi_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "design" / "server").mkdir(parents=True)
            (tmp / "design_server.md").write_text(
                "## 4. 纠偏要点\n\n"
                "| 项 | 落点 | 一句话 |\n"
                "| --- | --- | --- |\n"
                "| 一炮单响 | M-data-config | SetDuoXiang(false) 走默认 false |\n"
                "\n## 5. 风险与 blocked\n",
                encoding="utf-8",
            )
            (tmp / "design" / "server" / "M-flow.md").write_text(
                "行牌循环含一炮多响，点炮者分别结算。\n",
                encoding="utf-8",
            )
            errs = impl._check_axis_a_l0_vs_flow(tmp, "design_server.md")
            self.assertTrue(any("一炮单响" in e and "一炮多响" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_l0_freeze_slot_with_multi_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "design" / "server").mkdir(parents=True)
            (tmp / "design_server.md").write_text(
                "## 4. 纠偏要点\n\n"
                "| 项 | 落点 | 一句话 |\n"
                "| --- | --- | --- |\n"
                "| 一炮单响冻结位 | M-data-config | 仅当单响才 SetDuoXiang(false)；多响基线不调 |\n"
                "\n## 5. 风险与 blocked\n",
                encoding="utf-8",
            )
            (tmp / "design" / "server" / "M-flow.md").write_text(
                "行牌循环含一炮多响。\n",
                encoding="utf-8",
            )
            errs = impl._check_axis_a_l0_vs_flow(tmp, "design_server.md")
            self.assertEqual(errs, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_play_prefixed_server_data_fn_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (tmp / "design_server.md").write_text("# L0\n", encoding="utf-8")
            (srv / "M-data-config.md").write_text(
                "| FN ID | 符号 | 策略 |\n"
                "| --- | --- | --- |\n"
                "| FN-data-config-01 | `XuezhanServerData::ResetRound` | ③新建 |\n",
                encoding="utf-8",
            )
            errs = impl._check_first_game_common_class(tmp, "design_server.md")
            self.assertTrue(any("XuezhanServerData" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_common_game_server_data_fn_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (tmp / "design_server.md").write_text("# L0\n", encoding="utf-8")
            (srv / "M-data-config.md").write_text(
                "| FN-data-config-01 | `CommonGameServerData::ResetRound` | ②override |\n",
                encoding="utf-8",
            )
            errs = impl._check_first_game_common_class(tmp, "design_server.md")
            self.assertEqual(errs, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_config_key_alias_not_in_hld_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            hld = (
                "## 3.1 字段清单（配置 key 冻结）\n\n"
                "| JSON 字段名 | 类型 |\n"
                "| --- | --- |\n"
                "| `huanzhang_mode` | int |\n"
                "\n## 3.2 枚举\n"
            )
            (srv / "M-data-config.md").write_text(
                "### Config 配置项全表\n\n"
                "| JSON 字段名 | 类型 |\n"
                "| --- | --- |\n"
                "| `huan_zhang_type` | int |\n"
                "\n## 2. 函数蓝图\n",
                encoding="utf-8",
            )
            errs = impl._check_config_keys_match_hld(tmp, hld, "design_server.md")
            self.assertTrue(any("huan_zhang_type" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_w0_data_config_focus_copy_keys(self):
        mod = _load_waves()
        waves = mod.build_waves(8, False)
        cfg = next(u for u in waves[0]["units"] if u["unit_id"] == "M-data-config")
        self.assertIn("逐字复制", cfg["focus"])
        self.assertIn("CommonGame*", cfg["focus"])
        self.assertIn("可多次胡", cfg["focus"])


class Round2ConvergeTests(unittest.TestCase):
    def test_planned_paths_exclude_huan_zhang_unit(self):
        mod = _load_waves()
        planned = mod.planned_design_relpaths()
        self.assertIn("design/server/M-flow.md", planned)
        self.assertNotIn("design/server/M-step-huan-zhang.md", planned)
        self.assertNotIn("design/server/M-step-ding-que.md", planned)

    def test_l0_unplanned_module_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (tmp / "design_server.md").write_text(
                "| M-step-huan-zhang | `design/server/M-step-huan-zhang.md` | 换张 |\n",
                encoding="utf-8",
            )
            (srv / "M-flow.md").write_text("# flow\n", encoding="utf-8")
            errs = impl._check_l0_planned_files(tmp, "design_server.md")
            self.assertTrue(any("M-step-huan-zhang" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_l0_planned_existing_file_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (tmp / "design_server.md").write_text(
                "| M-flow | `design/server/M-flow.md` | 环件 |\n",
                encoding="utf-8",
            )
            (srv / "M-flow.md").write_text("# flow\n", encoding="utf-8")
            errs = impl._check_l0_planned_files(tmp, "design_server.md")
            self.assertEqual(errs, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_one_hu_vs_multi_hu_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (tmp / "spec_play.md").write_text(
                "血战一人一胡。对照：血流胡后可再胡。\n", encoding="utf-8"
            )
            (srv / "M-flow.md").write_text("轴 B：一人一胡，胡后退出摸打。\n", encoding="utf-8")
            (srv / "M-data-config.md").write_text(
                "| 血战续打 | `already_hu_[seat]` | 各座本局是否已胡过（血战可多次胡） |\n",
                encoding="utf-8",
            )
            errs = impl._check_one_hu_vs_multi(tmp, "design_server.md")
            self.assertTrue(any("可多次胡" in e and "一人一胡" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_one_hu_consistent_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (tmp / "spec_play.md").write_text("一人一胡、胡后续打。\n", encoding="utf-8")
            (srv / "M-flow.md").write_text("一人一胡。\n", encoding="utf-8")
            (srv / "M-data-config.md").write_text(
                "| 续打 | `already_hu_[seat]` | 该座本局是否已胡（至多一次） |\n",
                encoding="utf-8",
            )
            errs = impl._check_one_hu_vs_multi(tmp, "design_server.md")
            self.assertEqual(errs, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_hu_synth_judge_fn_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-step-fw-mah-hu.md").write_text(
                "### FN-step-hu-01 `CommonGameHuStep::Judge`\n\n发权入口。\n",
                encoding="utf-8",
            )
            errs = impl._check_hu_synth_judge(tmp, "design_server.md")
            self.assertTrue(any("HuStep::Judge" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_hu_judge_discard_fn_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (srv / "M-step-fw-mah-hu.md").write_text(
                "### FN-step-hu-01 `CommonGameHuStep::JudgeDiscard`\n\n点炮发权。\n",
                encoding="utf-8",
            )
            errs = impl._check_hu_synth_judge(tmp, "design_server.md")
            self.assertEqual(errs, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_isfan_fn_cap_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            lines = [
                "#### FN-fantype-%02d `IsFanTypeFoo%d`\n" % (i, i) for i in range(1, 14)
            ]
            (srv / "M-fantype.md").write_text("".join(lines), encoding="utf-8")
            errs = impl._check_isfan_fn_cap(tmp, "design_server.md")
            self.assertTrue(any("IsFanType" in e and "13" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_config_key_checkmark_column_not_in_hld_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            hld = (
                "## 3.1 字段清单（配置 key 冻结）\n\n"
                "| JSON 字段名 | 类型 |\n"
                "| --- | --- |\n"
                "| `huanzhang_mode` | int |\n"
                "\n## 3.2 枚举\n"
            )
            (srv / "M-data-config.md").write_text(
                "### Config 字段全表\n\n"
                "| hld §3.1 勾选 | 模块块 | JSON key | 字段名 |\n"
                "| --- | --- | --- | --- |\n"
                "| ✓ | 换张 | `huan_zhang_type` | `huan_zhang_type_` |\n"
                "\n## 2. 函数蓝图\n",
                encoding="utf-8",
            )
            errs = impl._check_config_keys_match_hld(tmp, hld, "design_server.md")
            self.assertTrue(any("huan_zhang_type" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_config_json_alias_not_in_proto_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            proto = tmp / "protocol"
            srv.mkdir(parents=True)
            proto.mkdir()
            (proto / "g.proto").write_text(
                "message MsgGameConfig {\n  int32 ju_count = 1;\n}\n",
                encoding="utf-8",
            )
            (srv / "M-data-config.md").write_text(
                "### Config 字段全表\n\n"
                "| JSON key |\n"
                "| --- |\n"
                "| `round_count` |\n"
                "\n## 2. 函数蓝图\n",
                encoding="utf-8",
            )
            errs = impl._check_config_keys_match_hld(tmp, "", "design_server.md")
            self.assertTrue(any("round_count" in e and "MsgGameConfig" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_fill_mid_state_vs_game_state_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            proto = tmp / "protocol"
            proto.mkdir(parents=True)
            (proto / "g.proto").write_text(
                "message MsgGameState { int32 que = 1; }\n",
                encoding="utf-8",
            )
            errs = impl._check_fill_matches_game_state(
                tmp, "### FN `FillMsgMidState`\n", "M-context.md"
            )
            self.assertTrue(any("MsgGameState" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_settle_missing_named_parts_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (tmp / "spec_settle.md").write_text("流局须退税、查花猪、查大叫。\n", encoding="utf-8")
            (srv / "M-settle.md").write_text("### FN `CalcWinLost`\n总分一次入账。\n", encoding="utf-8")
            errs = impl._check_settle_named_parts(tmp, "design_server.md")
            self.assertTrue(any("退税" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class CodeTreeDuoXiangTests(unittest.TestCase):
    def test_code_tree_set_false_as_axis_a_fails(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (tmp / "hld.md").write_text("本玩法一炮多响。\n", encoding="utf-8")
            (tmp / "spec_index.md").write_text("| HU-001 | 一炮多响 |\n", encoding="utf-8")
            (srv / "M-flow.md").write_text("行牌含一炮多响。\n", encoding="utf-8")
            (srv / "code_tree.md").write_text(
                "Logic 落点：`SetDuoXiang(false)`（轴 A 单响）\n",
                encoding="utf-8",
            )
            errs = impl._check_code_tree_duo_xiang(tmp, "code_tree.md")
            self.assertTrue(any("SetDuoXiang(false)" in e for e in errs), errs)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_code_tree_freeze_not_call_passes(self):
        impl = _load()
        tmp = Path(tempfile.mkdtemp())
        try:
            srv = tmp / "design" / "server"
            srv.mkdir(parents=True)
            (tmp / "hld.md").write_text("本玩法一炮多响。\n", encoding="utf-8")
            (tmp / "spec_index.md").write_text("| HU-001 | 一炮多响 |\n", encoding="utf-8")
            (srv / "M-flow.md").write_text("行牌含一炮多响。\n", encoding="utf-8")
            (srv / "code_tree.md").write_text(
                "冻结位：仅当单响才调用 `SetDuoXiang(false)`；多响基线不调\n",
                encoding="utf-8",
            )
            self.assertEqual(impl._check_code_tree_duo_xiang(tmp, "code_tree.md"), [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""Failing-first tests for mahjong-generic completeness scoring (no online ref)."""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("tpl-cc-score.py")
    spec = importlib.util.spec_from_file_location("tpl_cc_score", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tpl_cc_score"] = mod
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class ParseSpecIndexTests(unittest.TestCase):
    def test_reads_spec_rows(self):
        with tempfile.TemporaryDirectory() as raw:
            p = Path(raw) / "spec_index.md"
            p.write_text(
                "| 编号 | 实现功能 |\n| --- | --- |\n"
                "| `CFG-001` | 底分 |\n| `FAN-002` | 自摸 |\n",
                encoding="utf-8",
            )
            titles = _load().parse_spec_index(p)
            self.assertEqual(titles["CFG-001"], "底分")
            self.assertEqual(titles["FAN-002"], "自摸")

    def test_reads_rows_without_backticks(self):
        with tempfile.TemporaryDirectory() as raw:
            p = Path(raw) / "spec_index.md"
            p.write_text(
                "| 编号 | 实现功能 |\n| --- | --- |\n"
                "| CFG-001 | 底分 |\n| HU-010 | 一炮多响 |\n",
                encoding="utf-8",
            )
            titles = _load().parse_spec_index(p)
            self.assertEqual(titles["CFG-001"], "底分")
            self.assertEqual(titles["HU-010"], "一炮多响")


class InferSeriesGameTests(unittest.TestCase):
    def test_two_protos_shorter_stem_is_series(self):
        with tempfile.TemporaryDirectory() as raw:
            proto = Path(raw) / "protocol"
            proto.mkdir()
            (proto / "abmj_protocol.proto").write_text("message A { int32 x = 1; }\n", encoding="utf-8")
            (proto / "cdmj_protocol.proto").write_text("message First {}\nmessage Last {}\n", encoding="utf-8")
            series, game = _load().infer_series_game(Path(raw))
            self.assertEqual(series, "abmj")
            self.assertEqual(game, "cdmj")

    def test_hld_backtick_fields(self):
        with tempfile.TemporaryDirectory() as raw:
            p = Path(raw) / "hld.md"
            p.write_text("派生命名：series=`abmj`、game=`cdmj`（目录占位）。\n", encoding="utf-8")
            series, game = _load().infer_series_game_from_hld(p)
            self.assertEqual(series, "abmj")
            self.assertEqual(game, "cdmj")

    def test_does_not_hardcode_a_play(self):
        src = Path(__file__).with_name("tpl-cc-score.py").read_text(encoding="utf-8")
        for banned in ("xzmj", "xuezhan", "game_scmj", "BoxHu", "hangzhou"):
            self.assertNotIn(banned, src)


class ResolveScanRootsTests(unittest.TestCase):
    def test_layout_from_series_game_placeholders(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            common = root / "src" / "game_abmj" / "common_game"
            play = root / "src" / "game_abmj" / "cdmj_server"
            frame = root / "src" / "mah_frame"
            common.mkdir(parents=True)
            play.mkdir(parents=True)
            frame.mkdir(parents=True)
            roots = _load().resolve_scan_roots(
                code_root=root,
                series="abmj",
                game="cdmj",
                extra_roots=["src/mah_frame"],
                exclude_subdirs=["gan_yu"],
            )
            self.assertIn(common.resolve(), [p.resolve() for p in roots])
            self.assertIn(play.resolve(), [p.resolve() for p in roots])
            self.assertIn(frame.resolve(), [p.resolve() for p in roots])


class SymbolHaystackTests(unittest.TestCase):
    def test_json_key_and_ident(self):
        mod = _load()
        hay = 'cfg["base_score"] = 1;\nbool CommonGameFanType::IsFanTypeZiMo() { return true; }\n'
        self.assertTrue(mod.symbol_in_haystack("base_score", hay))
        self.assertTrue(mod.symbol_in_haystack("IsFanTypeZiMo", hay))
        self.assertFalse(mod.symbol_in_haystack("IsFanTypeQingYiSe", hay))

    def test_box_prefix_aliases_to_common_game(self):
        mod = _load()
        hay = "class CommonGameHuStep {};\n"
        self.assertTrue(mod.symbol_in_haystack("BoxHuStep", hay))

    def test_fill_msg_alias(self):
        mod = _load()
        hay = "void FillEndGame() {}\n"
        self.assertTrue(mod.symbol_in_haystack("FillMsgEndGame", hay))

    def test_send_settle_ex_aliases_round_settle(self):
        mod = _load()
        hay = "void SendRoundSettle() {}\n"
        self.assertTrue(mod.symbol_in_haystack("SendSettleEx", hay))


class ScoreSpecsTests(unittest.TestCase):
    def test_design_symbols_found_are_100(self):
        mod = _load()
        items, by_prefix = mod.score_specs(
            titles={"FAN-001": "平胡"},
            design_ev={"FAN-001": ["IsFanTypePingHu"]},
            task_cov={"FAN-001": []},
            haystack="bool IsFanTypePingHu() { return true; }",
            exempt={},
            gen_root=Path("."),
        )
        self.assertEqual(items[0].pct, 100.0)
        self.assertEqual(items[0].source, "design")
        self.assertEqual(by_prefix["ALL"], 100.0)

    def test_missing_symbol_is_zero(self):
        mod = _load()
        items, _ = mod.score_specs(
            titles={"FAN-001": "平胡"},
            design_ev={"FAN-001": ["IsFanTypePingHu"]},
            task_cov={"FAN-001": []},
            haystack="// empty",
            exempt={},
            gen_root=Path("."),
        )
        self.assertEqual(items[0].pct, 0.0)
        self.assertEqual(items[0].missing, ["IsFanTypePingHu"])

    def test_partial_and_equal_weight(self):
        mod = _load()
        items, by_prefix = mod.score_specs(
            titles={"FAN-001": "平胡", "FAN-002": "自摸"},
            design_ev={
                "FAN-001": ["IsFanTypePingHu"],
                "FAN-002": ["IsFanTypeZiMo", "GetZiMoFanId"],
            },
            task_cov={"FAN-001": [], "FAN-002": []},
            haystack="IsFanTypePingHu IsFanTypeZiMo",
            exempt={},
            gen_root=Path("."),
        )
        self.assertEqual(items[0].pct, 100.0)
        self.assertEqual(items[1].pct, 50.0)
        self.assertEqual(by_prefix["ALL"], 75.0)

    def test_task_file_is_gap_not_hundred(self):
        with tempfile.TemporaryDirectory() as raw:
            gen = Path(raw)
            rel = "src/game_abmj/common_game/foo.cpp"
            (gen / "foo.cpp").write_text("int x;\n", encoding="utf-8")
            mod = _load()
            items, by_prefix = mod.score_specs(
                titles={"OP-001": "碰", "FAN-001": "平胡"},
                design_ev={"OP-001": [], "FAN-001": ["IsFanTypePingHu"]},
                task_cov={"OP-001": [rel], "FAN-001": []},
                haystack="bool IsFanTypePingHu() { int n = 1; return n > 0; }",
                exempt={},
                gen_root=gen,
            )
            gap = next(i for i in items if i.spec_id == "OP-001")
            self.assertEqual(gap.source, "gap")
            self.assertEqual(by_prefix["ALL"], 100.0)

    def test_exempt_not_in_average(self):
        mod = _load()
        items, by_prefix = mod.score_specs(
            titles={"CFG-001": "底分", "CFG-099": "平台能力"},
            design_ev={"CFG-001": ["base_score"], "CFG-099": []},
            task_cov={"CFG-001": [], "CFG-099": []},
            haystack='cfg["base_score"]',
            exempt={"CFG-099": "平台外部能力"},
            gen_root=Path("."),
        )
        self.assertTrue(items[1].exempt)
        self.assertEqual(by_prefix["ALL"], 100.0)


    def test_no_anchor_is_gap_not_in_average(self):
        mod = _load()
        items, by_prefix = mod.score_specs(
            titles={"HU-001": "天胡", "FAN-001": "平胡"},
            design_ev={"HU-001": [], "FAN-001": ["IsFanTypePingHu"]},
            task_cov={"HU-001": [], "FAN-001": []},
            haystack="IsFanTypePingHu",
            exempt={},
            gen_root=Path("."),
        )
        self.assertEqual(items[0].source, "gap")
        self.assertEqual(by_prefix["ALL"], 100.0)
        self.assertIsNone(by_prefix.get("HU"))

    def test_all_gaps_are_not_hundred(self):
        mod = _load()
        items, by_prefix = mod.score_specs(
            titles={"HU-001": "天胡", "BASE-004": "缺一门"},
            design_ev={"HU-001": [], "BASE-004": []},
            task_cov={"HU-001": [], "BASE-004": []},
            haystack="int x;",
            exempt={},
            gen_root=Path("."),
        )
        self.assertTrue(all(i.source == "gap" for i in items))
        self.assertIsNone(by_prefix["ALL"])
        self.assertIsNone(mod.depth_by_prefix(items)["ALL"])
        text = "\n".join(mod.render_completeness(items, by_prefix))
        self.assertIn("落点覆盖 —", text)
        self.assertIn("实现深度 —", text)
        self.assertNotIn("100.0%", text)


class ExtractDesignEvidenceTests(unittest.TestCase):
    def test_reads_spec_symbol_table(self):
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            (d / "M-fantype.md").write_text(
                "| SPEC | 符号 |\n| --- | --- |\n"
                "| `FAN-001` | `IsFanTypePingHu` / `kFTGamePingHu` |\n",
                encoding="utf-8",
            )
            ev = _load().extract_design_evidence(d, {"FAN-001"})
            self.assertIn("IsFanTypePingHu", ev["FAN-001"])
            self.assertIn("kFTGamePingHu", ev["FAN-001"])

    def test_relink_method_not_split_into_k_suffix(self):
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            (d / "M-context.md").write_text(
                "| FN ID | 符号 | 策略 | SPEC | 摘要 |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| FN-1 | `CommonGameContext::SendSceneOnRelinkIdle` | ③ | FLOW-013 | 重连 |\n",
                encoding="utf-8",
            )
            ev = _load().extract_design_evidence(d, {"FLOW-013"})
            self.assertIn("SendSceneOnRelinkIdle", ev["FLOW-013"])
            self.assertNotIn("kIdle", ev["FLOW-013"])


class ParseTaskCoverageTests(unittest.TestCase):
    def test_checked_vs_unchecked(self):
        with tempfile.TemporaryDirectory() as raw:
            p = Path(raw) / "task_server.md"
            p.write_text(
                "- [x] `src/game_abmj/common_game/fan.cpp`\n"
                "  覆盖: FAN-001\n"
                "- [ ] `src/game_abmj/common_game/hu.cpp`\n"
                "  覆盖: HU-001\n",
                encoding="utf-8",
            )
            cov, checked = _load().parse_task_coverage(p, {"FAN-001", "HU-001"})
            self.assertEqual(cov["FAN-001"], ["src/game_abmj/common_game/fan.cpp"])
            self.assertTrue(checked["FAN-001"])
            self.assertFalse(checked["HU-001"])


class RenderTests(unittest.TestCase):
    def test_report_has_landing_not_ref_align(self):
        mod = _load()
        items, by_prefix = mod.score_specs(
            titles={"FAN-001": "平胡"},
            design_ev={"FAN-001": ["IsFanTypePingHu"]},
            task_cov={"FAN-001": []},
            haystack="IsFanTypePingHu",
            exempt={},
            gen_root=Path("."),
        )
        text = "\n".join(
            mod.render_completeness(
                items,
                by_prefix,
                meta={"module": "demoPlay", "series": "abmj", "game": "cdmj"},
            )
        )
        self.assertIn("落点覆盖", text)
        self.assertIn("100.0%", text)
        self.assertNotIn("参考", text)

    def test_ai_report_lists_only_incomplete(self):
        mod = _load()
        items, by_prefix = mod.score_specs(
            titles={"FAN-001": "平胡", "FAN-002": "自摸"},
            design_ev={
                "FAN-001": ["IsFanTypePingHu"],
                "FAN-002": ["IsFanTypeZiMo"],
            },
            task_cov={"FAN-001": [], "FAN-002": []},
            haystack="IsFanTypePingHu",
            exempt={},
            gen_root=Path("."),
        )
        text = "\n".join(mod.render_completeness_ai(items, by_prefix))
        self.assertIn("FAN-002", text)
        self.assertNotIn("FAN-001", text)
        self.assertIn("IsFanTypeZiMo", text)
        self.assertNotIn("全部功能点清单", text)
        self.assertNotIn("参考", text)


class TightMatchTests(unittest.TestCase):
    def test_comment_hit_is_not_found(self):
        mod = _load()
        self.assertFalse(mod.symbol_in_haystack("base_score", "// TODO: base_score 尚未实现\n"))

    def test_snake_case_requires_word_boundary(self):
        mod = _load()
        self.assertFalse(mod.symbol_in_haystack("is_die_wait", "int cfg_is_die_wait_legacy;\n"))
        self.assertTrue(mod.symbol_in_haystack("is_die_wait", 'cfg["is_die_wait"] = 1;\n'))

    def test_alias_is_partial_not_full_landing(self):
        mod = _load()
        items, _ = mod.score_specs(
            titles={"FLOW-001": "发牌"},
            design_ev={"FLOW-001": ["FillMsgEndGame"]},
            task_cov={"FLOW-001": []},
            haystack="void FillEndGame() { int n = 1; n++; }\n",
            exempt={},
            gen_root=Path("."),
        )
        self.assertEqual(items[0].found, ["FillMsgEndGame"])
        self.assertLess(items[0].pct, 100.0)
        self.assertGreater(items[0].pct, 0.0)

    def test_unimplemented_symbol_stays_low(self):
        mod = _load()
        items, by_prefix = mod.score_specs(
            titles={"HU-099": "未实现番"},
            design_ev={"HU-099": ["IsFanTypeDoesNotExist"]},
            task_cov={"HU-099": []},
            haystack="bool IsFanTypePingHu() { int n = 1; return n > 0; }\n",
            exempt={},
            gen_root=Path("."),
        )
        self.assertEqual(items[0].pct, 0.0)
        self.assertEqual(by_prefix["ALL"], 0.0)


class DepthTests(unittest.TestCase):
    def test_stub_return_false_is_declare_not_define(self):
        mod = _load()
        items, _ = mod.score_specs(
            titles={"FAN-001": "平胡"},
            design_ev={"FAN-001": ["IsFanTypePingHu"]},
            task_cov={"FAN-001": []},
            haystack="bool IsFanTypePingHu() { return false; }\n",
            exempt={},
            gen_root=Path("."),
        )
        self.assertEqual(items[0].pct, 100.0)
        self.assertAlmostEqual(items[0].depth_pct, 40.0)

    def test_real_body_plus_call_is_wire(self):
        hay = (
            "bool IsFanTypePingHu() { int n = CountMelds(); return n >= 3; }\n"
            "bool Check() { return IsFanTypePingHu(); }\n"
        )
        mod = _load()
        items, _ = mod.score_specs(
            titles={"FAN-001": "平胡"},
            design_ev={"FAN-001": ["IsFanTypePingHu"]},
            task_cov={"FAN-001": []},
            haystack=hay,
            exempt={},
            gen_root=Path("."),
        )
        self.assertAlmostEqual(items[0].depth_pct, 85.0)

    def test_checked_task_promotes_verify(self):
        hay = (
            "bool IsFanTypePingHu() { int n = CountMelds(); return n >= 3; }\n"
            "bool Check() { return IsFanTypePingHu(); }\n"
        )
        mod = _load()
        items, _ = mod.score_specs(
            titles={"FAN-001": "平胡"},
            design_ev={"FAN-001": ["IsFanTypePingHu"]},
            task_cov={"FAN-001": ["src/game_abmj/common_game/fan.cpp"]},
            task_checked={"FAN-001": True},
            haystack=hay,
            exempt={},
            gen_root=Path("."),
        )
        self.assertAlmostEqual(items[0].depth_pct, 100.0)

    def test_header_decl_plus_def_is_define_not_wire(self):
        hay = (
            "int GetReal();\n"
            "int GetReal() { return base_ * 2 + 1; }\n"
        )
        mod = _load()
        items, _ = mod.score_specs(
            titles={"CFG-001": "底分"},
            design_ev={"CFG-001": ["GetReal"]},
            task_cov={"CFG-001": []},
            haystack=hay,
            exempt={},
            gen_root=Path("."),
        )
        self.assertAlmostEqual(items[0].depth_pct, 70.0)

    def test_def_only_no_call_is_define(self):
        mod = _load()
        items, _ = mod.score_specs(
            titles={"CFG-001": "底分"},
            design_ev={"CFG-001": ["GetReal"]},
            task_cov={"CFG-001": []},
            haystack="int GetReal() { return base_ * 2 + 1; }\n",
            exempt={},
            gen_root=Path("."),
        )
        self.assertAlmostEqual(items[0].depth_pct, 70.0)

    def test_two_decls_plus_def_is_still_define(self):
        hay = (
            "int GetReal();\n"
            "virtual int GetReal() const;\n"
            "int GetReal() { return base_ * 2 + 1; }\n"
        )
        mod = _load()
        items, _ = mod.score_specs(
            titles={"CFG-001": "底分"},
            design_ev={"CFG-001": ["GetReal"]},
            task_cov={"CFG-001": []},
            haystack=hay,
            exempt={},
            gen_root=Path("."),
        )
        self.assertAlmostEqual(items[0].depth_pct, 70.0)

    def test_todo_comment_in_body_is_stub(self):
        hay = "bool IsFanTypePingHu() { int n = 1; // TODO\n return n; }\n"
        mod = _load()
        self.assertTrue(mod.is_stub(mod.extract_func_bodies(hay, names=["IsFanTypePingHu"])["IsFanTypePingHu"][0]))
        items, _ = mod.score_specs(
            titles={"FAN-001": "平胡"},
            design_ev={"FAN-001": ["IsFanTypePingHu"]},
            task_cov={"FAN-001": []},
            haystack=hay,
            exempt={},
            gen_root=Path("."),
        )
        self.assertAlmostEqual(items[0].depth_pct, 40.0)

    def test_control_if_is_not_a_function_body(self):
        hay = "if (ready) { return false; }\nbool IsFanTypePingHu() { int n = 1; return n > 0; }\n"
        mod = _load()
        bodies = mod.extract_func_bodies(mod.strip_comments(hay), names=["IsFanTypePingHu"])
        self.assertNotIn("if", bodies)
        self.assertTrue(bodies["IsFanTypePingHu"])
        self.assertFalse(mod.is_stub(bodies["IsFanTypePingHu"][0]))


class BatchExtractTests(unittest.TestCase):
    def test_seven_ids_are_not_dropped(self):
        known = {f"HU-{n:03d}" for n in range(1, 8)}
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            (d / "M-hu.md").write_text(
                "| SPEC | 符号 |\n| --- | --- |\n"
                "| `HU-001~007` | `IsFanTypeQueYiMen` |\n",
                encoding="utf-8",
            )
            ev, weak = _load().extract_design_evidence_split(d, known)
            self.assertIn("IsFanTypeQueYiMen", ev["HU-001"])
            self.assertFalse(weak["HU-001"])

    def test_wide_range_is_weak_fallback(self):
        known = {f"FAN-{n:03d}" for n in range(1, 44)}
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            (d / "M-fan.md").write_text(
                "| SPEC | 符号 |\n| --- | --- |\n"
                "| `FAN-001~043` | `IsFanTypePingHu` |\n",
                encoding="utf-8",
            )
            ev, weak = _load().extract_design_evidence_split(d, known)
            self.assertEqual(ev["FAN-001"], [])
            self.assertIn("IsFanTypePingHu", weak["FAN-001"])

    def test_business_symbols_not_in_generic_skip(self):
        skip = _load().GENERIC_SKIP
        for tok in ("CalcFanPoint", "MsgSettleEx", "FillMsgSettleEx", "gold_config", "match_mode", "CommonGameHuStep"):
            self.assertNotIn(tok, skip)


class PrefixRenderTests(unittest.TestCase):
    def test_empty_prefix_is_dash(self):
        mod = _load()
        items, by_prefix = mod.score_specs(
            titles={"FAN-001": "平胡"},
            design_ev={"FAN-001": ["IsFanTypePingHu"]},
            task_cov={"FAN-001": []},
            haystack="IsFanTypePingHu",
            exempt={},
            gen_root=Path("."),
        )
        text = "\n".join(mod.render_completeness(items, by_prefix, depth_map=mod.depth_by_prefix(items)))
        self.assertIn("落点覆盖", text)
        self.assertIn("实现深度", text)
        self.assertIn("逻辑对齐", text)
        self.assertNotIn("| 胡牌类型（HU） |", text)

    def test_weak_items_listed_separately(self):
        mod = _load()
        items, by_prefix = mod.score_specs(
            titles={"CFG-001": "底分", "FAN-001": "平胡"},
            design_ev={"CFG-001": [], "FAN-001": ["IsFanTypePingHu"]},
            design_ev_weak={"CFG-001": ["CommonGameServerConfig"], "FAN-001": []},
            task_cov={"CFG-001": [], "FAN-001": []},
            haystack="class CommonGameServerConfig {};\nbool IsFanTypePingHu() { int n = 1; return n > 0; }\n",
            exempt={},
            gen_root=Path("."),
        )
        self.assertEqual(items[0].source, "design-weak")
        text = "\n".join(mod.render_completeness(items, by_prefix))
        self.assertIn("弱锚点", text)
        self.assertIn("CFG-001", text)


if __name__ == "__main__":
    unittest.main()

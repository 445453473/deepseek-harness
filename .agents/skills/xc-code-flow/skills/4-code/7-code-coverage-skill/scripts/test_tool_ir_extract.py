# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("ir_extract", _HERE / "tool-ir-extract.py")
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


class TestIrExtract(unittest.TestCase):
    def test_first_step_must_match_and_be_unambiguous(self):
        self.assertEqual(_MOD.compare_first_step("SetFirstStep(a_step);", "SetFirstStep(a_step);"), [])
        self.assertTrue(_MOD.compare_first_step("SetFirstStep(a_step);", "SetFirstStep(b_step);"))
        with self.assertRaisesRegex(ValueError, "首步骤"):
            _MOD.compare_first_step("SetFirstStep(a_step);", "// SetFirstStep(a_step);\n")
        with self.assertRaisesRegex(ValueError, "首步骤"):
            _MOD.compare_first_step("SetFirstStep(a_step);", "SetFirstStep(a_step); SetFirstStep(b_step);")

    def test_result_step_is_also_checked(self):
        self.assertEqual(_MOD.compare_result_step("SetResultStep(b_step);", "SetResultStep(b_step);"), [])
        self.assertTrue(_MOD.compare_result_step("SetResultStep(b_step);", "SetResultStep(c_step);"))
        with self.assertRaisesRegex(ValueError, "结果步骤"):
            _MOD.compare_result_step("SetResultStep(b_step);", "")
    def test_jump_arguments_handle_nested_calls_and_ignore_normal_next(self):
        text = "ChangeNextStep(GetSvrData()->GetPreSeat(), GetNextStep());\nChangeNextStep(GetSeat(a, b), target_step);"
        assert _MOD.jump_targets(text) == ["target_step"]

    def test_unresolved_jump_expression_is_not_silently_ignored(self):
        with self.assertRaisesRegex(ValueError, "无法解析"):
            _MOD.jump_targets("ChangeNextStep(seat, ResolveTarget());")
        with self.assertRaisesRegex(ValueError, "无法解析"):
            _MOD.jump_targets("ChangeNextStep(seat, target_step")

    def test_declared_jumps_compare_and_detect_missing_extra(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "dd_init.md"
            path.write_text("### 直接跳转\n| 来源类 | 目标步骤变量 |\n| --- | --- |\n| GamePlay | result_step |\n", encoding="utf-8")
            expected = _MOD.parse_design_jumps(path)
            self.assertEqual(expected, {"GamePlay": ["result_step"]})
            self.assertEqual(_MOD.compare_jumps(expected, {"GamePlay": ["result_step"]}), [])
            self.assertTrue(_MOD.compare_jumps(expected, {}))
            self.assertTrue(_MOD.compare_jumps(expected, {"GamePlay": ["result_step", "other_step"]}))

    def test_explicit_no_jumps_and_missing_declaration(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "dd_init.md"
            path.write_text("### 直接跳转\n无\n## 2. 蓝图\n", encoding="utf-8")
            self.assertEqual(_MOD.parse_design_jumps(path), {})
            path.write_text("## 2. 蓝图\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "直接跳转"):
                _MOD.parse_design_jumps(path)

    def test_direct_jumps_in_multiline_method_and_comments(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "step.cpp").write_text(
                "void GamePlay::Execute() {\n// ChangeNextStep(seat, ignored_step);\n"
                "ChangeNextStep(\n  GetSeat(a, b),\n  result_step\n);\n}\n", encoding="utf-8")
            self.assertEqual(_MOD.parse_direct_jumps(root, {"GamePlay": "play"}), {"GamePlay": ["result_step"]})

    def test_direct_jump_local_alias_is_not_a_proven_target(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "step.cpp").write_text(
                "void GamePlay::Execute() {\n  auto target_step = ResolveTarget();\n"
                "  ChangeNextStep(seat, target_step);\n}\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "目标来源"):
                _MOD.parse_direct_jumps(root, {"GamePlay": "play"})

    def test_direct_jump_in_inherited_class_is_observed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "step.cpp").write_text(
                "void BasePlay::Execute() { ChangeNextStep(seat, result_step); }\n", encoding="utf-8")
            found = _MOD.parse_direct_jumps(root, {"GamePlay": "play"}, bases={"GamePlay": "BasePlay"})
            self.assertEqual(found, {"GamePlay": ["result_step"]})

    def test_overridden_parent_method_does_not_create_false_jump(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "step.cpp").write_text(
                "void BasePlay::Execute() { ChangeNextStep(seat, result_step); }\n"
                "void GamePlay::Execute() { ChangeNextStep(seat, GetNextStep()); }\n", encoding="utf-8")
            found = _MOD.parse_direct_jumps(root, {"GamePlay": "play"}, bases={"GamePlay": "BasePlay"})
            self.assertEqual(found, {})

    def test_parent_method_call_is_not_a_second_definition(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "step.cpp").write_text(
                "bool BoxPungStep::Judge() { ChangeNextStep(seat, result_step); }\n"
                "bool GamePungStep::Judge() {\n"
                "  if (!BoxPungStep::Judge()) { return false; }\n"
                "  return true;\n"
                "}\n", encoding="utf-8")
            found = _MOD.parse_direct_jumps(
                root, {"GamePungStep": "pung"}, bases={"GamePungStep": "BoxPungStep"})
            self.assertEqual(found, {"GamePungStep": ["result_step"]})

    def test_parent_call_inside_override_keeps_inherited_jump(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "step.cpp").write_text(
                "void BasePlay::Execute() { ChangeNextStep(seat, result_step); }\n"
                "void GamePlay::Execute() { BasePlay::Execute(); }\n", encoding="utf-8")
            found = _MOD.parse_direct_jumps(root, {"GamePlay": "play"}, bases={"GamePlay": "BasePlay"})
            self.assertEqual(found, {"GamePlay": ["result_step"]})

    def test_inline_method_jump_is_observed(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "step.h").write_text(
                "class GamePlay { public: void Execute() { ChangeNextStep(seat, result_step); } };\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "内联跳转"):
                _MOD.parse_direct_jumps(root, {"GamePlay": "play"})

    def test_inline_normal_next_is_not_a_direct_jump(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "step.h").write_text(
                "class GamePlay { public: void Execute() { ChangeNextStep(seat, GetNextStep()); } };\n", encoding="utf-8")
            self.assertEqual(_MOD.parse_direct_jumps(root, {"GamePlay": "play"}), {})

    def test_design_wiring_matches_actual_and_rejects_drift(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dd = root / "dd_init.md"
            dd.write_text("## 1. 清单\n### 焊装\n| 一句话 | 符号 |\n| --- | --- |\n"
                          "| `a_step = CreateStep<A>(gi)` | A |\n| `b_step = CreateStep<B>(gi)` | B |\n"
                          "| `SetFirstStep(a_step)` | A |\n| `SetResultStep(b_step)` | B |\n"
                          "| `a_step->AddNext(b_step)` | A |\n"
                          "### 直接跳转\n无\n## 2. 蓝图\n", encoding="utf-8")
            code = root / "init.cpp"
            code.write_text("auto a_step = CreateStep<A>(gi);\nauto b_step = CreateStep<B>(gi);\n"
                            "SetFirstStep(a_step);\nSetResultStep(b_step);\na_step->AddNext(b_step);\n", encoding="utf-8")
            expected, expected_edges = _MOD.parse_design_init(dd)
            actual, actual_edges = _MOD.parse_init(code)
            self.assertEqual(_MOD.compare_design(expected, expected_edges, actual, actual_edges), [])
            actual_edges["a_step"]["next"] = []
            self.assertTrue(_MOD.compare_design(expected, expected_edges, actual, actual_edges))
            actual["b_step"] = "Wrong"
            self.assertTrue(any("类不一致" in error for error in _MOD.compare_design(expected, expected_edges, actual, actual_edges)))

    def test_design_wiring_missing_or_unknown_reference_fails(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "dd_init.md"
            with self.assertRaises(ValueError):
                _MOD.parse_design_init(path)
            path.write_text("### 焊装\n| 一句话 |\n| --- |\n| `a_step = CreateStep<A>(gi)` |\n| `a_step->AddNext(GetNext())` |\n## 2. 蓝图\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "无法解析"):
                _MOD.parse_design_init(path)
            path.write_text("### 焊装\n| 一句话 |\n| --- |\n| `a_step = CreateStep<A>(gi)` |\n| `a_step->AddNext(b_step)` |\n## 2. 蓝图\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                _MOD.parse_design_init(path)

    def test_vector_addnexts_is_parsed(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "init.cpp"
            p.write_text(
                "auto a_step = CreateStep<A>(gi);\n"
                "auto b_step = CreateStep<B>(gi);\n"
                "a_step->AddNexts(b_step, std::vector<Step*>{b_step});\n",
                encoding="utf-8",
            )
            var_class, edges = _MOD.parse_init(p)
            self.assertIn("a_step", var_class)
            self.assertEqual(edges["a_step"]["next"], ["b_step"])
            self.assertEqual(edges["a_step"]["next_set"], ["b_step"])

    def test_code_wiring_rejects_unparsed_or_unknown_edges(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "init.cpp"
            p.write_text("auto a_step = CreateStep<A>(gi);\na_step->AddNext(GetTarget());\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "无法解析"):
                _MOD.parse_init(p, strict=True)
            p.write_text("auto a_step = CreateStep<A>(gi);\na_step->AddNext(b_step);\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "未声明"):
                _MOD.parse_init(p, strict=True)

    def test_code_wiring_ignores_unrelated_addnext_methods(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "init.cpp"
            p.write_text("auto a_step = CreateStep<A>(gi);\nother->AddNext(GetOther());\n", encoding="utf-8")
            classes, _ = _MOD.parse_init(p, strict=True)
            self.assertEqual(classes, {"a_step": "A"})

    def test_scan_roots_missing_series_is_not_silently_broadened(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "src"
            root.mkdir()
            with self.assertRaisesRegex(ValueError, "系列目录"):
                _MOD.scan_roots(root, "missing")

    def test_duplicate_creation_cannot_disappear_in_map(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "init.cpp"
            p.write_text("auto a_step = CreateStep<A>(gi);\na_step = CreateStep<B>(gi);\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "重复"):
                _MOD.parse_init(p, strict=True)

    def test_duplicate_design_creation_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "dd_init.md"
            path.write_text("### 焊装\n| 一句话 |\n| --- |\n| `a_step = CreateStep<A>(gi)` |\n"
                            "| `a_step = CreateStep<B>(gi)` |\n## 2. 蓝图\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "重复"):
                _MOD.parse_design_init(path)


    def test_disconnected_design_steps_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "dd_init.md"
            path.write_text("### 焊装\n| 一句话 |\n| --- |\n| `a_step = CreateStep<A>(gi)` |\n"
                            "| `b_step = CreateStep<B>(gi)` |\n| `c_step = CreateStep<C>(gi)` |\n"
                            "| `SetFirstStep(a_step)` |\n| `SetResultStep(b_step)` |\n"
                            "| `a_step->AddNext(b_step)` |\n### 直接跳转\n无\n## 2. 蓝图\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "不可达"):
                _MOD.parse_design_init(path)

    def test_disconnected_cycle_is_not_made_reachable_by_self_jump(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "dd_init.md"
            path.write_text("### 焊装\n| 一句话 |\n| --- |\n| `a_step = CreateStep<A>(gi)` |\n"
                            "| `b_step = CreateStep<B>(gi)` |\n| `SetFirstStep(a_step)` |\n"
                            "| `SetResultStep(b_step)` |\n"
                            "| `a_step->AddNext(a_step)` |\n### 直接跳转\n| 来源类 | 目标步骤变量 |\n"
                            "| --- | --- |\n| B | b_step |\n## 2. 蓝图\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "不可达"):
                _MOD.parse_design_init(path)

    def test_commented_edge_is_ignored(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "init.cpp"
            p.write_text(
                "auto a_step = CreateStep<A>(gi);\n"
                "auto b_step = CreateStep<B>(gi);\n"
                "// a_step->AddNexts(b_step, {b_step});\n",
                encoding="utf-8",
            )
            _, edges = _MOD.parse_init(p)
            self.assertEqual(edges["a_step"]["next"], [])
            self.assertEqual(edges["a_step"]["next_set"], [])

    def test_state_scan_is_series_scoped(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "src"
            (src / "mah_frame").mkdir(parents=True)
            for s in ("a", "b"):
                d = src / ("game_%s" % s) / "common_game"
                d.mkdir(parents=True)
                (d / "x.h").write_text(
                    "class SharedStep : public Base%s {\n"
                    "  public:\n"
                    "    int16_t GetStateEnum() const { return static_cast<int16_t>(k%sState); }\n"
                    "};\n"
                    "enum E { k%sOnly = %d };\n" % (s.upper(), s.upper(), s.upper(), 1 if s == "a" else 2),
                    encoding="utf-8",
                )
            self.assertEqual(_MOD.parse_states(src, "a").get("SharedStep"), "kAState")
            self.assertEqual(_MOD.parse_states(src, "b").get("SharedStep"), "kBState")
            self.assertEqual(_MOD.parse_bases(src, "b").get("SharedStep"), "BaseB")
            values = _MOD.parse_enum_values(src, "b")
            self.assertEqual(values.get("kBOnly"), 2)
            self.assertNotIn("kAOnly", values)


if __name__ == "__main__":
    unittest.main()

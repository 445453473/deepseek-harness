"""概要启动与统一流程入口契约。"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).with_name("run_design_arch.py")
SPEC = importlib.util.spec_from_file_location("design_arch_runner", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class ArchLauncherTest(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "仅验证 Windows 批处理参数传递")
    def test_windows_launcher_passes_instruction_to_read_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task = MODULE.LeafTask("other", "test", 1, 1, "第一行\n第二行")
            prompt = root / "other-test.prompt.md"
            prompt.write_text(task.prompt, encoding="utf-8")
            capture = root / "args.json"
            helper = root / "capture.py"
            helper.write_text("import json, sys\nfrom pathlib import Path\nPath(sys.argv[1]).write_text(json.dumps(sys.argv[2:]), encoding='utf-8')\n", encoding="utf-8")
            wrapper = root / "dsh.cmd"
            wrapper.write_text(f'@echo off\n"{sys.executable}" "{helper}" "{capture}" %*\n', encoding="utf-8")
            launcher = MODULE.write_cmd_launcher(task, prompt, root / "status", str(wrapper), "model")
            subprocess.run(["powershell.exe", "-NoProfile", "-File", str(launcher.with_suffix(".ps1"))], check=True)
            args = json.loads(capture.read_text(encoding="utf-8"))
            self.assertEqual(args[0], "run")
            passed = next(arg for arg in args if "Read the complete instructions in" in arg)
            self.assertNotIn("\n", passed)
            self.assertIn(str(prompt), passed)
            self.assertIn("Read", passed)


class PipelineEntryTest(unittest.TestCase):
    def test_input_paths_expand_profile_and_recursively_expand_stage_glob(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            nested = root / "brief/stages/子目录"
            nested.mkdir(parents=True)
            (nested / "阶段.md").write_text("# 阶段", encoding="utf-8")
            (root / "代码").mkdir()
            (root / "代码/define.h").write_text("// test", encoding="utf-8")
            (root / "packs" / "p").mkdir(parents=True)
            with patch.dict(os.environ, {"PLAYLINE_WORKSPACE": str(root)}, clear=False), \
             patch.object(MODULE, "ROOT", root), patch.object(MODULE, "file_path", return_value=root / "代码/define.h"):
                paths = MODULE.expand_input_paths(["<frame_define>", "brief/stages/**/*.md"],
                                                   "m", "s", "g", "p", root / "代码", "t")
            self.assertEqual(paths, [str(root / "代码/define.h"), str(nested / "阶段.md")])

    def test_unknown_path_placeholder_fails(self):
        with self.assertRaisesRegex(ValueError, "占位"):
            MODULE.expand_input_paths(["<不存在>"], "m", "s", "g", "p", Path("."), "t")

    def test_client_template_reference_is_resolved(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            family = root / "packs/p/frameworks/client"
            (family / "a/step").mkdir(parents=True)
            (family / "b/step").mkdir(parents=True)
            (family / "a/step/card.md").write_text("<!-- @template-ref: b -->\n", encoding="utf-8")
            target = family / "b/step/card.md"
            target.write_text("内容", encoding="utf-8")
            (root / "req").mkdir()
            (root / "req" / "xc_spce_info.json").write_text('{"project_profile":"p"}', encoding="utf-8")
            with patch.dict(os.environ, {"PLAYLINE_WORKSPACE": str(root)}, clear=False), \
             patch.object(MODULE, "ROOT", root):
                paths = MODULE.expand_input_paths(["knowledge/frameworks/client/<template_id>/step/card.md"],
                                                   "m", "s", "g", "p", root, "a")
            self.assertEqual(paths, [str(target)])

    def test_input_glob_must_resolve_to_files(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "folder.md").mkdir()
            with patch.dict(os.environ, {"PLAYLINE_WORKSPACE": str(root)}, clear=False), \
             patch.object(MODULE, "ROOT", root), self.assertRaisesRegex(ValueError, "未匹配"):
                MODULE.expand_input_paths(["*.md"], "m", "s", "g", "p", root, "t")

    def test_item_agent_declared_in_yaml_is_used(self):
        with patch.object(MODULE, "expand_input_paths", side_effect=lambda values, *args: ["输入"]):
            tasks = MODULE.build_tasks("42332", "other")
        config = next(task for task in tasks if task.kind == "config")
        self.assertIn("你是 config-architect", config.prompt)
        self.assertNotIn("{fact_cfg}", config.prompt)
        self.assertNotIn("<template_id>", "\n".join(task.prompt for task in tasks))

    def test_define_inputs_use_hld_not_intermediate_registry(self):
        for profile in ("game-mahjong", "game-zipai"):
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common"))
            from bootstrap import workspace_root
            path = workspace_root() / "packs" / profile / "stage-yaml" / "3-contract-other-module-skill" / "other.yaml"
            config = MODULE.read_yaml(path)
            item = next(row for row in config["modules"] if row["type"] == "define")
            joined = "\n".join(item["input_files"])
            for name in ("hld_config.md", "hld_flow.md", "hld_fan.md"):
                self.assertIn(name, joined)
            for name in ("registry.yaml", "bindings.yaml", "consumption_matrix.md"):
                self.assertNotIn(name, joined)

    def test_config_does_not_depend_on_protocol_registry(self):
        for profile in ("game-mahjong", "game-zipai"):
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common"))
            from bootstrap import workspace_root
            path = workspace_root() / "packs" / profile / "stage-yaml" / "3-contract-other-module-skill" / "other.yaml"
            item = next(row for row in MODULE.read_yaml(path)["modules"] if row["type"] == "config")
            joined = "\n".join(item["input_files"])
            self.assertIn("brief/stages", joined)
            self.assertNotIn("runtime/registry.yaml", joined)
            self.assertNotIn("runtime/bindings.yaml", joined)

    def test_proto_uses_declared_ownership_and_readonly_series_path(self):
        with tempfile.TemporaryDirectory() as raw:
            arch = Path(raw)
            (arch / "runtime").mkdir()
            (arch / "runtime/code_ownership.yaml").write_text("series_state: existing\n", encoding="utf-8")
            common = arch / "existing.proto"
            common.write_text("syntax", encoding="utf-8")
            with patch.object(MODULE, "module_dir", return_value=arch), \
                 patch.object(MODULE, "file_path", return_value=common), \
                 patch.object(MODULE, "expand_input_paths", return_value=[str(common)]):
                task = MODULE.build_tasks("42332", "proto")[0]
            self.assertIn(str(common), task.prompt)
            self.assertNotIn("{series_state}", task.prompt)
            self.assertNotIn("{series_proto_path}", task.prompt)

    def test_proto_validation_accepts_readonly_series_without_output_copy(self):
        with tempfile.TemporaryDirectory() as raw:
            arch = Path(raw) / "contract"
            (arch / "runtime").mkdir(parents=True)
            (arch / "runtime/code_ownership.yaml").write_text("series_state: existing\n", encoding="utf-8")
            (arch / "protocol").mkdir()
            (arch / "hld_proto.md").write_text("内容", encoding="utf-8")
            (arch / "protocol/play_protocol.proto").write_text("内容", encoding="utf-8")
            task = MODULE.LeafTask("proto", "proto", 1, 1, "")
            cfg = {"modules": [{"output": ["hld_proto.md", "protocol/<series>_protocol.proto", "protocol/<game>_protocol.proto"]}]}
            with patch.object(MODULE, "module_dir", return_value=arch), \
                 patch.object(MODULE, "resolve_skill_yaml", return_value=Path("unused")), \
                 patch.object(MODULE, "read_yaml", side_effect=lambda p: {"series_state": "existing"} if p == arch / "runtime/code_ownership.yaml" else cfg), \
                 patch.object(MODULE, "load_target", return_value={"server": {"logic_series": "common", "logic_game": "play"}}):
                MODULE.validate_wave("m", [task])

    def test_declared_module_waves_are_dispatched_in_order(self):
        tasks = [MODULE.LeafTask("other", "config", 1, 3, "", 1),
                 MODULE.LeafTask("other", "flow", 2, 3, "", 1),
                 MODULE.LeafTask("other", "define", 3, 3, "", 2)]
        with patch.object(MODULE, "build_tasks", side_effect=lambda _module, _phase, wave: [t for t in tasks if t.wave == wave]), \
             patch.object(MODULE, "resolve_skill_yaml", return_value=Path("unused")), \
             patch.object(MODULE, "read_yaml", return_value={"modules": [{"wave": 1}, {"wave": 2}]}), \
             patch.object(MODULE, "run_wave") as run, patch.object(MODULE, "finish_module_skill"):
            MODULE.run_module_skill("3-contract-other-module-skill", "m", "agent", "model",
                                    Path("."), True, "parallel", "agent")
        self.assertEqual([[t.kind for t in call.args[3]] for call in run.call_args_list],
                         [["config", "flow"], ["define"]])

    def test_config_is_checked_before_dependent_wave(self):
        tasks = [MODULE.LeafTask("other", "config", 1, 2, "", 1),
                 MODULE.LeafTask("other", "define", 2, 2, "", 2)]
        events = []
        with patch.object(MODULE, "build_tasks", side_effect=lambda _m, _p, w: [t for t in tasks if t.wave == w]), \
             patch.object(MODULE, "resolve_skill_yaml", return_value=Path("unused")), \
             patch.object(MODULE, "read_yaml", return_value={"modules": [{"wave": 1}, {"wave": 2}]}), \
             patch.object(MODULE, "run_wave", side_effect=lambda *args: events.append("run-" + args[3][0].kind)), \
             patch.object(MODULE, "run_gate", side_effect=lambda *_args: events.append("check")), \
             patch.object(MODULE, "validate_wave", side_effect=lambda *_args: events.append("validate")), \
             patch.object(MODULE, "finish_module_skill"):
            MODULE.run_module_skill("3-contract-other-module-skill", "m", "agent", "model",
                                    Path("."), False, "parallel", "cmd")
        self.assertEqual(events, ["run-config", "check", "validate", "run-define", "validate"])

    def test_main_skill_runs_config_check_once(self):
        text = (MODULE.SKILLS / "3-contract-other-module-skill" / "SKILL.md").read_text(encoding="utf-8-sig")
        self.assertGreaterEqual(text.count("tool-da-check-config-spec.py"), 1)

    def test_main_only_flow_cannot_report_cli_success(self):
        flow = MODULE.read_yaml(MODULE.FLOW)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "没有可由 CLI 执行"):
                MODULE.execute_flow("module", "agent", Path(tmp), True, flow, None)

    def test_configured_cli_runners_are_executed(self):
        flow = {"phases": [{"skill": "alpha", "runner": "agent", "model": "m"},
                           {"skill": "beta", "runner": "workflow", "model": "m"}]}
        with tempfile.TemporaryDirectory() as tmp, patch.object(MODULE, "execute_phase"):
            with self.assertRaisesRegex(Exception, "workflow"):
                MODULE.execute_flow("m", "agent", Path(tmp), True, flow, None)

    def test_skipped_main_steps_are_not_silently_completed(self):
        flow = {"phases": [{"skill": "main-step", "runner": "main"},
                           {"skill": "cli-step", "runner": "agent", "model": "m"}]}
        with tempfile.TemporaryDirectory() as tmp, patch.object(MODULE, "execute_phase"):
            with self.assertRaisesRegex(RuntimeError, "主 Agent"):
                MODULE.execute_flow("module", "agent", Path(tmp), True, flow, None)

    def test_arch_flow_uses_contiguous_steps(self):
        flow = MODULE.read_yaml(MODULE.FLOW)
        names = [phase["skill"] for phase in flow["phases"]]
        self.assertEqual(names, ["1-contract-registry-skill", "freeze-contract-scaffold-skill",
                                 "3-contract-other-module-skill", "4-contract-proto-skill",
                                 "5-contract-gate-skill"])
        self.assertEqual(MODULE.MODULE_SKILLS, {names[2]: "other", names[3]: "proto"})
        for name in names:
            self.assertTrue((MODULE.SKILLS / name / "SKILL.md").is_file(), name)

    def test_validate_wave_loads_family_configuration(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            skill = root / "skill"
            config = skill / "references/yaml/test-profile/other.yaml"
            config.parent.mkdir(parents=True)
            config.write_text("modules:\n  - type: config\n    output: hld_config.md\n", encoding="utf-8")
            output = root / "module/hld_config.md"
            output.parent.mkdir()
            output.write_text("内容", encoding="utf-8")
            task = MODULE.LeafTask("other", "config", 1, 1, "")
            with patch.object(MODULE, "SKILLS", root), \
                 patch.object(MODULE, "resolve_skill_yaml", return_value=config) as resolve, \
                 patch.object(MODULE, "module_dir", return_value=output.parent), \
                 patch.object(MODULE, "load_target", return_value={}):
                MODULE.validate_wave("test", [task])
            resolve.assert_called_once_with(root / "3-contract-other-module-skill", "other.yaml")

    def test_legacy_entries_removed(self):
        commands = MODULE.ROOT / "commands"
        names = ("1-to-arch", "1-to-detail", "1-to-code", "2-to-detail", "2-to-code", "3-to-code")
        for name in names:
            with self.subTest(name=name):
                self.assertFalse((commands / (name + ".md")).exists())

    def test_unified_entry_preserves_phase_routes_and_gates(self):
        text = (MODULE.ROOT / "skills/playline/SKILL.md").read_text(encoding="utf-8-sig")
        self.assertIn("未传 `--lane` 时默认 `three`", text)
        self.assertIn("选择的端被 profile 的 `common.lanes` 关闭则停止", text)
        self.assertIn("提问被拦截、失败、取消、无回答或选项无效时立即停止", text)
        self.assertIn("禁止依据当前 phase 推断范围", text)
        self.assertIn("起始阶段", text)
        self.assertIn("结束阶段", text)
        self.assertIn("执行端别", text)
        self.assertIn("禁止 `multi_select`", text)
        self.assertIn("`服务端、客户端、测试端`", text)
        self.assertIn("起止阶段都已传且未传 `--lane` 时不再询问，直接用 `three`", text)
        self.assertIn("Enter 确认当前项并进入下一步", text)
        self.assertNotIn("`multi_select: true`", text)
        self.assertNotIn("--lane auto", text)
        self.assertIn("todo_write", text)
        self.assertIn("skill` 工具加载", text)
        for term in ("$ARGUMENTS", "--from", "--to", "--lane", "server|client|both",
                     "skills/lock-brief/SKILL.md", "skills/freeze-contract/SKILL.md",
                     "skills/write-blueprint/SKILL.md", "skills/land-source/SKILL.md",
                     "tool-common-check-lane.py", "tool-common-check-phase.py"):
            with self.subTest(term=term):
                self.assertIn(term, text)

    def test_single_lane_uses_current_session_and_both_stays_parallel(self):
        text = (MODULE.ROOT / "skills/playline/SKILL.md").read_text(encoding="utf-8-sig")
        single = text.split("### 单端：当前会话", 1)[1].split("### 多端：当前会话直接派叶子", 1)[0]
        both = text.split("### 多端：当前会话直接派叶子", 1)[1]
        self.assertIn("禁止启动 `run_design_detail.py`、`run_code.py` 或端级 CMD", single)
        for term in ("skills/write-blueprint/SKILL.md", "skills/land-source/SKILL.md", "flow-<lane>.yaml", "lane-orchestrator.md",
                     "--stage blueprint --lane <lane>", "--stage land-source --lane <lane>", "`runner=agent`"):
            with self.subTest(term=term):
                self.assertIn(term, single)
        self.assertIn("禁止为每个端再派一只编排子会话", both)
        self.assertIn("叶子由当前阶段会话直接派", both)
        self.assertIn("`both` 只开服务端和客户端", both)
        self.assertIn("用户打断或中止时取消在跑的子 Agent", both)
        self.assertIn("禁止启动 `run_design_detail.py`、`run_code.py`、`run_test_rule.py`、`tool-common-run-detail-code.py`", both)
        self.assertIn("选择 `server` 或 `client` 时", text)


if __name__ == "__main__":
    unittest.main()

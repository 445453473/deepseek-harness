"""统一流程日志的并发、重跑和敏感信息测试。"""
from __future__ import annotations

import json
import contextlib
import multiprocessing
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import importlib.util
import os
import subprocess
from unittest.mock import Mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import flow_log  # noqa: E402


def writer(root, pipeline, number):
    for index in range(20):
        flow_log.emit(Path(root), pipeline, {"event": "test", "value": [number, index]})


def rework_writer(root, queue):
    try:
        flow_log.append_rework(Path(root), {"stage": "3", "run_id": "r", "kind": "gate", "owner": "o", "name": "复检"}, limit=1)
        queue.put("ok")
    except ValueError:
        queue.put("limited")


def across_runs_rework_writer(root, run_id, queue, limit=2, owner="same"):
    try:
        flow_log.append_rework(Path(root), {"stage": "3", "run_id": run_id, "kind": "gate",
                                            "owner": owner, "name": "复检"},
                               limit=limit, across_runs=True)
        queue.put("ok")
    except ValueError:
        queue.put("limited")


class FlowLogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.addCleanup(self._cleanup_logs)

    def _cleanup_logs(self):
        import shutil
        path = flow_log._logs_root(self.root)
        if path.exists():
            shutil.rmtree(path)

    def test_new_pipeline_id_uses_timestamp_and_unique_suffix(self):
        import re
        from concurrent.futures import ThreadPoolExecutor
        with patch.object(flow_log.time, "time_ns", return_value=1796130207315000000):
            with ThreadPoolExecutor(max_workers=16) as pool:
                ids = list(pool.map(lambda _: flow_log.new_pipeline_id(), range(256)))
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(all(re.fullmatch(r"1796130207315_[0-9a-f]{6}", value) for value in ids))

    def test_new_and_legacy_pipeline_ids_remain_readable(self):
        pipeline = flow_log.start_pipeline(self.root)
        self.assertRegex(pipeline, r"^\d{13}_[0-9a-f]{6}$")
        stage = flow_log.start_stage(self.root, pipeline, "1-spec", "server")
        self.assertEqual(flow_log.summarize(self.root, pipeline)["stages"][stage]["stage"], "1-spec")
        legacy = "a10bdc26886d44b6845bc673df0f6381"
        self.assertEqual(flow_log.start_pipeline(self.root, legacy), legacy)
        self.assertEqual(flow_log.summarize(self.root, legacy)["pipeline_id"], legacy)

    def test_stage_start_creates_timestamp_pipeline_and_preserves_legacy_explicit_id(self):
        spec = importlib.util.spec_from_file_location("stage_timestamp_id", HERE / "tool-common-stage-run.py")
        stage_tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(stage_tool)
        with patch.dict(os.environ, {}, clear=True), patch.object(stage_tool, "module_dir", return_value=self.root), \
             patch.object(stage_tool, "profile_lanes", return_value={"server": True}):
            args = SimpleNamespace(stage="1-spec", lane="server", module_dir=str(self.root), module="")
            self.assertEqual(stage_tool.start(args), 0)
            record = json.loads((self.root / "runtime/stage_runs/1-spec.start.json").read_text(encoding="utf-8"))
            self.assertRegex(record["pipeline_id"], r"^\d{13}_[0-9a-f]{6}$")
            events, errors = flow_log.read_events(self.root, record["pipeline_id"])
            self.assertFalse(errors)
            self.assertTrue(any(e.get("stage_run_id") == record["run_id"] and e.get("event") == "stage.started" for e in events))
            args.pipeline_id = "a10bdc26886d44b6845bc673df0f6381"
            self.assertEqual(stage_tool.start(args), 0)
            record = json.loads((self.root / "runtime/stage_runs/1-spec.start.json").read_text(encoding="utf-8"))
            self.assertEqual(record["pipeline_id"], args.pipeline_id)

    def test_shared_configuration_controls_python(self):
        config = self.root / "flow-log.json"
        with patch.object(flow_log, "FLOW_LOG_CONFIG", config):
            self.assertTrue(flow_log.capture_enabled())
            config.write_text('{"enabled": false}', encoding="utf-8")
            self.assertFalse(flow_log.capture_enabled())
            config.write_text('{"enabled": true}', encoding="utf-8")
            self.assertTrue(flow_log.capture_enabled())

    def test_missing_flow_log_config_is_created(self):
        config = self.root / "flow-log.json"
        with patch.object(flow_log, "FLOW_LOG_CONFIG", config):
            self.assertTrue(flow_log.capture_enabled())
        self.assertEqual(json.loads(config.read_text(encoding="utf-8")), {"enabled": True})

    def test_later_stage_without_pipeline_record_starts_a_new_one(self):
        spec = importlib.util.spec_from_file_location("stage_missing_pipeline", HERE / "tool-common-stage-run.py")
        stage_tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(stage_tool)
        with patch.dict(os.environ, {}, clear=True), patch.object(stage_tool, "module_dir", return_value=self.root), \
             patch.object(stage_tool, "profile_lanes", return_value={"server": True}):
            code = stage_tool.start(SimpleNamespace(stage="2-arch", lane="server", module_dir=str(self.root), module=""))
        self.assertEqual(code, 0)
        record = json.loads((self.root / "runtime/stage_runs/2-arch.start.json").read_text(encoding="utf-8"))
        self.assertRegex(record["pipeline_id"], r"^\d{13}_[0-9a-f]{6}$")
        active = json.loads((flow_log._logs_root(self.root) / "active.json").read_text(encoding="utf-8"))
        self.assertEqual(active["pipeline_id"], record["pipeline_id"])
        events, errors = flow_log.read_events(self.root, record["pipeline_id"])
        self.assertFalse(errors)
        self.assertTrue(any(row.get("event") == "stage.started" and row.get("stage") == "2-arch" for row in events))

    def test_missing_plugin_config_is_created_and_capture_stays_on(self):
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
const shell = {env:{}};
await hook.shellEnv({sessionID:'s'}, shell);
const config = JSON.parse(readFileSync(join(process.argv[2], 'xc', 'profiles', 'flow-log.json'), 'utf8'));
console.log(JSON.stringify({keys:Object.keys(hook), env:shell.env, config}));
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(self.root)],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["config"], {"enabled": True})
        self.assertIn("event", data["keys"])
        self.assertEqual(data["env"]["PYTHONIOENCODING"], "utf-8")

    def test_shared_configuration_controls_plugin_and_shell_subprocesses(self):
        config_dir = self.root / "xc/profiles"
        config_dir.mkdir(parents=True)
        (config_dir / "flow-log.json").write_text('{"enabled": false}', encoding="utf-8")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
const shell = {env:{}};
await hook.shellEnv({sessionID:'s'}, shell);
console.log(JSON.stringify({keys:Object.keys(hook), env:shell.env}));
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(self.root)],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["keys"], ["shellEnv"])
        self.assertEqual(data["env"]["PYTHONIOENCODING"], "utf-8")
        (config_dir / "flow-log.json").write_text('{"enabled": true}', encoding="utf-8")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(self.root)],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        enabled = json.loads(proc.stdout)
        self.assertIn("event", enabled["keys"])
        self.assertEqual(enabled["env"]["PYTHONIOENCODING"], "utf-8")

    def test_disabled_capture_keeps_stage_timer_and_rework_contracts(self):
        import io
        pipeline = flow_log.active_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        config = self.root / "flow-log.json"
        config.write_text('{"enabled": false}', encoding="utf-8")
        env = {"XC_FLOW_MODULE_DIR": str(self.root),
               "XC_FLOW_PIPELINE_ID": pipeline, "XC_FLOW_STAGE_RUN_ID": stage,
               "XC_FLOW_STAGE": "3-design", "XC_FLOW_LANE": "server"}
        with patch.object(flow_log, "FLOW_LOG_CONFIG", config), patch.dict(os.environ, env):
            with patch.object(flow_log, "read_events", side_effect=AssertionError("关闭后不应核验采集上下文")):
                self.assertEqual(flow_log.environment_context(self.root), {})
                self.assertEqual(flow_log.safe_launch_context(self.root, "3-design", "server", "cli", "测试"), {})
            context = {**env, "XC_FLOW_TASK_ID": "task"}
            flow_log.record_access(context, "read", Path("file"), "passed", 1)
            self.assertEqual(flow_log.start_script(context, Path("file"), self.root, "测试"), {})
            flow_log.finish_script(context, 0, 1, "输出", "")
            flow_log.record_gate(self.root, "3-design", "server", "passed", [], "report")
            output = self.root / "compat.log"
            flow_log.capture_stream(context, io.BytesIO(b"output\n"), "stdout", output)
            self.assertTrue(output.is_file())
            flow_log.append_rework(self.root, {"stage": "3", "run_id": stage, "kind": "gate", "owner": "o"}, limit=1)
            with self.assertRaises(ValueError):
                flow_log.append_rework(self.root, {"stage": "3", "run_id": stage, "kind": "gate", "owner": "o"}, limit=1)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual([row["event"] for row in rows], ["pipeline.started", "stage.started", "repair.recorded"])

    def test_disabled_plugin_only_keeps_utf8_shell_setup(self):
        config_dir = self.root / "xc/profiles"
        config_dir.mkdir(parents=True)
        (config_dir / "flow-log.json").write_text('{"enabled": false}', encoding="utf-8")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
const shell = {env:{}};
await hook.shellEnv({sessionID:'s'}, shell);
console.log(JSON.stringify({keys:Object.keys(hook), env:shell.env}));
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root),
                   XC_FLOW_PIPELINE_ID="pipeline", XC_FLOW_STAGE_RUN_ID="stage")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(self.root)],
                              env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["keys"], ["shellEnv"])
        self.assertEqual(data["env"]["PYTHONIOENCODING"], "utf-8")
        self.assertFalse((self.root / "runtime/logs").exists())

    def test_disabled_capture_allows_stage_start_and_timer_recovery(self):
        stage_spec = importlib.util.spec_from_file_location("stage_log_disabled", HERE / "tool-common-stage-run.py")
        stage_tool = importlib.util.module_from_spec(stage_spec)
        stage_spec.loader.exec_module(stage_tool)
        timer_spec = importlib.util.spec_from_file_location("timer_log_disabled", HERE / "tool-common-pipeline-timer.py")
        timer = importlib.util.module_from_spec(timer_spec)
        timer_spec.loader.exec_module(timer)
        config = self.root / "flow-log.json"
        config.write_text('{"enabled": false}', encoding="utf-8")
        with patch.object(flow_log, "FLOW_LOG_CONFIG", config), patch.dict(os.environ, {}, clear=True), \
             patch.object(stage_tool, "module_dir", return_value=self.root), \
             patch.object(stage_tool, "profile_lanes", return_value={"server": True}):
            self.assertEqual(stage_tool.start(SimpleNamespace(stage="1-spec", lane="server", module_dir=str(self.root), module="")), 0)
            self.assertEqual(stage_tool.start(SimpleNamespace(stage="3-design", lane="server", module_dir=str(self.root), module="")), 0)
            timer_path = self.root / "runtime/pipeline_timer.json"
            self.assertTrue(timer.save(timer_path, {"steps": {"test": {"start": 1}}}))
            self.assertEqual(timer.load(timer_path)["steps"]["test"]["start"], 1)

    def test_workflow_activity_is_scoped_and_factual(self):
        spec = importlib.util.spec_from_file_location("workflow_show_test", HERE / "tool-common-workflow-show.py")
        show = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(show)
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage,
                      "session_id": "s1", "tool": "read", "task_id": "t1"})
        flow_log.emit(self.root, pipeline, {"event": "tool.finished", "stage_run_id": stage,
                      "session_id": "s2", "tool": "read", "task_id": "t2"})
        agents = [{"sessionId": "s1"}, {"sessionId": "missing"}]
        result = show.observed_activity(self.root, pipeline, agents)
        self.assertEqual(result["s1"]["event"], "tool.started")
        self.assertEqual(result["s1"]["tool"], "read")
        self.assertNotIn("s2", result)
        self.assertNotIn("missing", result)

    def test_workflow_journal_without_snapshot_reports_unknown(self):
        spec = importlib.util.spec_from_file_location("workflow_show_journal_test", HERE / "tool-common-workflow-show.py")
        show = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(show)
        journal = {"runId": "run-1", "entries": {"run-1:0": {"label": "单元", "sessionId": "s1", "result": "完成"}}}
        agents = show.workflow_agents({}, journal)
        self.assertEqual(agents, [{"label": "单元", "sessionId": "s1", "status": "unknown"}])

    def test_new_pipeline_name_does_not_reuse_existing_name_after_removal(self):
        import yaml
        first = flow_log.active_pipeline(self.root)
        first_stage = flow_log.start_stage(self.root, first, "1-spec", "server")
        flow_log.project_stage(self.root, first, first_stage)
        second = flow_log.active_pipeline(self.root, fresh=True)
        second_stage = flow_log.start_stage(self.root, second, "1-spec", "server")
        flow_log.project_stage(self.root, second, second_stage)
        third = flow_log.active_pipeline(self.root, fresh=True)
        third_stage = flow_log.start_stage(self.root, third, "1-spec", "server")
        flow_log.project_stage(self.root, third, third_stage)
        index_path = self.root / "flow_index.yaml"
        index = yaml.safe_load(index_path.read_text(encoding="utf-8"))
        index["pipelines"] = [row for row in index["pipelines"] if row["pipeline_id"] != second]
        flow_log._write_yaml_atomic(index_path, index)
        fourth = flow_log.active_pipeline(self.root, fresh=True)
        fourth_stage = flow_log.start_stage(self.root, fourth, "1-spec", "server")
        flow_log.project_stage(self.root, fourth, fourth_stage)
        index = yaml.safe_load(index_path.read_text(encoding="utf-8"))
        self.assertEqual([row["name"] for row in index["pipelines"]], ["main_001", "main_003", "main_004"])

    def test_each_task_has_independent_timestamped_output(self):
        import io
        pipeline = flow_log.active_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.project_stage(self.root, pipeline, stage)
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design", "XC_FLOW_LANE": "server"}
        for task, content in (("task_a", "第一条"), ("task_b", "第二条")):
            flow_log.capture_stream({**ctx, "XC_FLOW_TASK_ID": task}, io.BytesIO((content + "\n").encode("utf-8")), "stdout")
        root = flow_log.log_dir(self.root, pipeline)
        logs = list((root / "3-design" / stage / "unassigned" / "scripts").glob("*.log"))
        self.assertEqual(len(logs), 2)
        self.assertTrue(all(path.name.split("_", 1)[0].isdigit() for path in logs))
        self.assertTrue(any("第一条" in path.read_text(encoding="utf-8") for path in logs))
        self.assertTrue(any("第二条" in path.read_text(encoding="utf-8") for path in logs))
        self.assertIn("第一条", flow_log.read_task_output(self.root, pipeline, "task_a", "stdout"))
        self.assertNotIn("第二条", flow_log.read_task_output(self.root, pipeline, "task_a", "stdout"))

    def test_non_spec_stage_reuses_durable_active_identity_after_log_cleanup(self):
        import shutil
        spec = importlib.util.spec_from_file_location("stage_run_recovery_test", HERE / "tool-common-stage-run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with patch.object(module, "module_dir", return_value=self.root), patch.object(module, "profile_lanes", return_value={"server": True}), patch.dict(os.environ, {}, clear=True):
            module.start(SimpleNamespace(stage="1-spec", lane="server", module_dir=str(self.root), module=""))
            first = json.loads((self.root / "runtime/stage_runs/1-spec.start.json").read_text(encoding="utf-8"))["pipeline_id"]
            shutil.rmtree(flow_log._logs_root(self.root))
            module.start(SimpleNamespace(stage="3-design", lane="server", module_dir=str(self.root), module=""))
            second = json.loads((self.root / "runtime/stage_runs/3-design.start.json").read_text(encoding="utf-8"))["pipeline_id"]
        self.assertEqual(first, second)

    def test_missing_main_creates_pipeline_for_downstream_stage(self):
        spec = importlib.util.spec_from_file_location("stage_run_no_main_test", HERE / "tool-common-stage-run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with patch.object(module, "module_dir", return_value=self.root), patch.object(module, "profile_lanes", return_value={"server": True}), patch.dict(os.environ, {}, clear=True):
            rc = module.start(SimpleNamespace(stage="3-design", lane="server", module_dir=str(self.root), module=""))
        self.assertEqual(rc, 0)
        self.assertTrue((flow_log._logs_root(self.root) / "active.json").exists())

    def test_rebuild_legacy_log_preserves_old_sources_and_is_idempotent(self):
        pipeline = flow_log.active_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        root = flow_log.log_dir(self.root, pipeline)
        source = root / "3-design" / stage / "server/tasks/task_a/stdout.0001.log"
        source.parent.mkdir(parents=True)
        source.write_text("旧输出\n", encoding="utf-8")
        flow_log.emit(self.root, pipeline, {"event": "output.part", "stage_run_id": stage, "task_id": "task_a", "channel": "stdout", "output_path": source.relative_to(root).as_posix()})
        flow_log.project_stage(self.root, pipeline, stage)
        (root / "3-design_01.log").write_text("当前输出\n", encoding="utf-8")
        flow_log.rebuild_index(self.root)
        log = root / "3-design_01.log"
        self.assertIn("旧输出", log.read_text(encoding="utf-8"))
        self.assertIn("当前输出", log.read_text(encoding="utf-8"))
        before = log.read_bytes()
        flow_log.rebuild_index(self.root)
        self.assertEqual(before, log.read_bytes())
        self.assertTrue(source.exists())

    def test_cli_emit_reads_utf8_json_even_if_stdin_encoding_is_gbk(self):
        pipeline = flow_log.start_pipeline(self.root)
        command = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit", "--module-dir", str(self.root),
                   "--pipeline-id", pipeline, "--stdin"]
        env = dict(os.environ, PYTHONIOENCODING="gbk", PYTHONUTF8="0")
        for text in ('中"', '中"字'):
            payload = json.dumps({"event": "test", "request": {"command": text}}, ensure_ascii=False).encode("utf-8")
            result = subprocess.run(command, input=payload, capture_output=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual([row["request"]["command"] for row in rows[-2:]], ['中"', '中"字'])

    def test_readable_index_tracks_reruns_and_stage_record_moves_with_artifacts(self):
        import shutil
        import yaml
        pipeline = flow_log.active_pipeline(self.root)
        first = flow_log.start_stage(self.root, pipeline, "1-spec", "server")
        flow_log.project_stage(self.root, pipeline, first)
        artifact = self.root / "1-spec" / "source_manifest.json"
        artifact.write_text('{"files":[]}', encoding="utf-8")
        snapshot = {"files": [{"path": "1-spec/source_manifest.json", "sha256": flow_log.hashlib.sha256(artifact.read_bytes()).hexdigest()}]}
        flow_log.emit(self.root, pipeline, {"event": "stage.marked", "stage_run_id": first, "stage": "1-spec", "lane": "server", "status": "passed", "artifacts_snapshot": snapshot})
        flow_log.project_stage(self.root, pipeline, first)
        design1 = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.project_stage(self.root, pipeline, design1)
        design2 = flow_log.start_stage(self.root, pipeline, "3-design", "server", rerun_of=design1)
        flow_log.project_stage(self.root, pipeline, design2)
        index = yaml.safe_load((self.root / "flow_index.yaml").read_text(encoding="utf-8"))
        run = index["pipelines"][0]
        self.assertEqual(run["name"], "main_001")
        self.assertEqual([r["name"] for r in run["stages"]], ["1-spec_01", "3-design_01", "3-design_02"])
        self.assertEqual(run["stages"][-1]["stage_run_id"], design2)
        self.assertEqual(run["stages"][0]["status"], "passed")
        target = self.root / "other"
        target.mkdir()
        shutil.copytree(self.root / "1-spec", target / "1-spec")
        moved = yaml.safe_load((target / "1-spec" / "generation_record.yaml").read_text(encoding="utf-8"))
        self.assertEqual(moved["runs"][0]["pipeline_id"], pipeline)
        self.assertEqual(moved["runs"][0]["stage_run_id"], first)
        self.assertEqual(moved["runs"][0]["artifacts"][0]["sha256"], snapshot["files"][0]["sha256"])
        new_pipeline = flow_log.active_pipeline(target)
        lineage, _ = flow_log.collect_stage_lineage(target, new_pipeline, "2-arch", "server")
        source = next(item for item in lineage["files"] if item["path"] == "1-spec/source_manifest.json")
        self.assertEqual(source["source_pipeline_id"], pipeline)
        self.assertEqual(source["stage_run_id"], first)
        (target / "1-spec" / "source_manifest.json").write_text('{"files":[1]}', encoding="utf-8")
        changed, _ = flow_log.collect_stage_lineage(target, new_pipeline, "2-arch", "server")
        changed_source = next(item for item in changed["files"] if item["path"] == "1-spec/source_manifest.json")
        self.assertEqual(changed_source["source_stage"], "unknown")
        self.assertEqual(changed_source["source_status"], "content_changed")
        new_run = flow_log.start_stage(target, new_pipeline, "1-spec", "server")
        flow_log.project_stage(target, new_pipeline, new_run)
        moved = yaml.safe_load((target / "1-spec" / "generation_record.yaml").read_text(encoding="utf-8"))
        self.assertEqual([r["stage_run_id"] for r in moved["runs"]], [first, new_run])
        self.assertNotEqual(pipeline, new_pipeline)

    def test_shell_environment_enforces_utf8_without_log_context(self):
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory:process.argv[2]});
const out = {env:{PYTHONIOENCODING:'gbk', PYTHONUTF8:'0'}};
await hook.shellEnv({sessionID:'s'},out);
console.log(JSON.stringify(out.env));
"""
        env = {k: v for k, v in os.environ.items() if not k.startswith("XC_FLOW_")}
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        shell = json.loads(proc.stdout)
        self.assertEqual(shell["PYTHONIOENCODING"], "utf-8")
        self.assertEqual(shell["PYTHONUTF8"], "1")
        child = subprocess.run([sys.executable, "-c", "print('缺详设')"], env={**env, **shell}, capture_output=True)
        self.assertEqual(child.stdout.decode("utf-8").strip(), "缺详设")

    def test_readable_log_index_links_task_and_normalizes_windows_newlines(self):
        import io
        pipeline = flow_log.active_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        task = "tool_123"
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage, "stage": "3-design", "lane": "server", "task_id": task, "tool": "shell", "request": {"command": "检查详设"}})
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        flow_log.capture_stream(ctx, io.BytesIO("缺详设\r\n下一行\r\n".encode("utf-8")), "stdout")
        flow_log.project_stage(self.root, pipeline, stage)
        folder = flow_log.log_dir(self.root, pipeline) / "3-design" / stage
        text = (folder / "index.md").read_text(encoding="utf-8")
        self.assertIn("检查详设", text)
        self.assertIn("tool_123_", text)
        raw = next((folder / "unassigned" / "scripts").glob("*.log")).read_bytes()
        self.assertNotIn(b"\r\r\n", raw)
        self.assertEqual(raw.count(b"\n"), 2)

    def test_stage_index_has_separate_agent_logs_and_parent_relationship(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.emit_many(self.root, pipeline, [
            {"event": "tool.started", "stage_run_id": stage, "stage": "3-design", "session_id": "parent", "agent_name": "build", "task_id": "parent_task", "tool": "subagent"},
            {"event": "task.session", "stage_run_id": stage, "stage": "3-design", "session_id": "child", "task_id": "parent_task", "parent_session_id": "parent"},
            {"event": "tool.started", "stage_run_id": stage, "stage": "3-design", "session_id": "child", "agent_name": "general", "task_id": "child_task", "parent_task_id": "parent_task", "tool": "read"},
        ])
        flow_log.project_stage(self.root, pipeline, stage)
        folder = flow_log.log_dir(self.root, pipeline) / "3-design" / stage
        parent_log = next((folder / "unassigned/agents/build").glob("*_parent.log"))
        child_log = next((folder / "unassigned/agents/general").glob("*_child.log"))
        self.assertIn("parent_task", parent_log.read_text(encoding="utf-8"))
        self.assertIn("child_task", child_log.read_text(encoding="utf-8"))
        index = (folder / "index.md").read_text(encoding="utf-8")
        self.assertIn("parent_task", index)
        self.assertIn("child_task", index)
        self.assertIn(child_log.name, index)

    def test_refresh_stage_index_updates_running_log_without_stage_state_change(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "server")
        flow_log.project_stage(self.root, pipeline, stage)
        original = (self.root / "flow_index.yaml").read_bytes()
        flow_log.write_observations(self.root, pipeline, [{"event": "tool.started", "event_id": "later",
            "stage_run_id": stage, "stage": "2-arch", "session_id": "worker", "agent_name": "general",
            "task_id": "later_task", "tool": "read", "request": {"filePath": "later.md"}}])
        result = flow_log.refresh_stage_log_index(self.root, pipeline, stage)
        self.assertIn("later.md", result.read_text(encoding="utf-8"))
        self.assertEqual((self.root / "flow_index.yaml").read_bytes(), original)
        canonical, _ = flow_log.read_events(self.root, pipeline)
        self.assertNotIn("later", [row.get("event_id") for row in canonical])
        other = "1796000000000_other"
        flow_log.write_observations(self.root, pipeline, [{"event": "tool.started", "event_id": "other",
            "stage_run_id": other, "stage": "2-arch", "tool": "read", "request": {"filePath": "other.md"}}])
        again = flow_log.refresh_stage_log_index(self.root, pipeline, stage)
        self.assertNotIn("other.md", again.read_text(encoding="utf-8"))
        self.assertIsNone(flow_log.refresh_stage_log_index(self.root, pipeline, "missing"))

    def test_queries_include_observations_and_audit_missing_start(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.write_observations(self.root, pipeline, [
            {"event": "tool.finished", "event_id": "observed-finish", "stage_run_id": stage,
             "stage": "3-design", "task_id": "observed-task", "status": "passed"}])
        summary = flow_log.summarize(self.root, pipeline)
        self.assertEqual(summary["tasks"]["observed-task"]["status"], "passed")
        self.assertTrue(any(x.get("code") == "TASK_START_MISSING" and x.get("task_id") == "observed-task"
                            for x in flow_log.audit_links(self.root, pipeline)))
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "show", "--module-dir", str(self.root),
               "--pipeline-id", pipeline, "--task-id", "observed-task"]
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["events"][0]["event_id"], "observed-finish")

    def test_workflow_import_links_observed_parent(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.write_observations(self.root, pipeline, [{"event": "workflow.started", "event_id": "obs-link",
            "stage_run_id": stage, "stage": "3-design", "workflow_run_id": "run-link", "task_id": "parent"}])
        flow_log.import_workflow(self.root, pipeline, stage, "run-link",
                                 {"runId": "run-link", "agents": [{"id": "run-link:0", "status": "ok"}]},
                                 {"runId": "run-link", "entries": {}})
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(next(row for row in rows if row["event"] == "workflow.agent")["parent_task_id"], "parent")

    def test_combined_events_deduplicates_recovered_observation_and_reports_conflict(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        event = {"event": "tool.started", "event_id": "same", "stage_run_id": stage,
                 "stage": "3-design", "task_id": "task", "tool": "read"}
        flow_log.write_observations(self.root, pipeline, [event])
        flow_log.emit(self.root, pipeline, event)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(sum(row.get("event_id") == "same" for row in rows), 1)
        folder = flow_log._observation_dir(self.root, pipeline, stage)
        path = next(folder.glob("*.json"))
        record = json.loads(path.read_text(encoding="utf-8"))
        record["tool"] = "write"
        path.write_text(json.dumps(record), encoding="utf-8")
        _, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertTrue(any("same" in error and "冲突" in error for error in errors))

    def test_observation_snapshot_skips_concurrently_deleted_file(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.write_observations(self.root, pipeline, [{"event": "test", "event_id": "gone", "stage_run_id": stage}])
        folder = flow_log._observation_dir(self.root, pipeline, stage)
        target = next(folder.glob("*.json"))
        original = Path.lstat

        def removed(path, *args, **kwargs):
            if path == target:
                path.unlink()
            return original(path, *args, **kwargs)

        with patch.object(Path, "lstat", removed):
            rows, errors = flow_log.read_observations(self.root, pipeline, stage)
        self.assertEqual((rows, errors), ([], []))

    def test_project_stage_preserves_observed_tool_events(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.write_observations(self.root, pipeline, [{"event": "tool.started", "event_id": "observed-tool",
            "stage_run_id": stage, "stage": "3-design", "session_id": "worker", "task_id": "task",
            "tool": "read", "request": {"filePath": "observed.md"}}])
        flow_log.project_stage(self.root, pipeline, stage)
        folder = flow_log.log_dir(self.root, pipeline) / "3-design" / stage
        logs = list((folder / "unassigned" / "agents").rglob("*.log"))
        self.assertTrue(any("observed.md" in path.read_text(encoding="utf-8") for path in logs))

    def test_plugin_observation_is_visible_through_cli_and_summary(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        workspace = HERE.parents[2]
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'c',tool:'read'},{args:{filePath:'observed.md'}});
await hook.toolAfter({sessionID:'s',callID:'c',tool:'read'},{output:'ok'});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=stage, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script,
                               str(workspace / "plugins/index/flow-log/flow-log.js"), str(workspace)],
                              env=env, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "show", "--module-dir", str(self.root),
               "--pipeline-id", pipeline, "--stage", "3-design"]
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        events = json.loads(result.stdout)["events"]
        started = next(row for row in events if row.get("external_call_id") == "c" and row["event"] == "tool.started")
        self.assertEqual(started["request"]["filePath"], "observed.md")
        self.assertIn(started["task_id"], flow_log.summarize(self.root, pipeline)["tasks"])
        self.assertFalse(any(row.get("code") == "TASK_START_MISSING" and row.get("task_id") == started["task_id"]
                             for row in flow_log.audit_links(self.root, pipeline)))

    def test_refresh_stage_index_uses_stage_named_by_later_events(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = "1796304927580_98738a"
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage,
            "stage": "2-arch", "session_id": "worker", "tool": "read", "task_id": "later_task",
            "request": {"filePath": "later.md"}})
        result = flow_log.refresh_stage_log_index(self.root, pipeline, stage)
        self.assertIn("later.md", result.read_text(encoding="utf-8"))

    def test_refresh_stage_index_uses_stage_run_record_when_start_event_is_absent(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = "1796304927580_record"
        runs = self.root / "runtime" / "stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.json").write_text(
            json.dumps({"stage": "3-design", "run_id": stage}), encoding="utf-8")
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage,
            "session_id": "worker", "tool": "read", "task_id": "later_task",
            "request": {"filePath": "later.md"}})
        result = flow_log.refresh_stage_log_index(self.root, pipeline, stage)
        self.assertIn("later.md", result.read_text(encoding="utf-8"))

    def test_refresh_stage_index_prefers_run_record_over_conflicting_event_stages(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = "1796304927580_prefer"
        runs = self.root / "runtime" / "stage_runs"
        runs.mkdir(parents=True)
        (runs / "4-code.start.json").write_text(
            json.dumps({"stage": "4-code", "run_id": stage}), encoding="utf-8")
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage, "stage": "3-design", "tool": "read"})
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage, "stage": "4-code", "tool": "read"})
        result = flow_log.refresh_stage_log_index(self.root, pipeline, stage)
        self.assertTrue(str(result).replace("\\", "/").endswith("4-code/%s/index.md" % stage))

    def test_refresh_stage_index_uses_caller_stage_when_events_have_no_stage(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = "1796304927580_hint"
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage,
            "session_id": "worker", "tool": "read", "task_id": "later_task",
            "request": {"filePath": "later.md"}})
        result = flow_log.refresh_stage_log_index(self.root, pipeline, stage, "4-code")
        self.assertIn("later.md", result.read_text(encoding="utf-8"))

    def test_refresh_stage_index_uses_latest_event_when_stages_conflict(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = "1796304927580_aabbcc"
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage, "stage": "2-arch", "tool": "read"})
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage, "stage": "3-design", "tool": "read"})
        result = flow_log.refresh_stage_log_index(self.root, pipeline, stage)
        self.assertTrue(str(result).replace("\\", "/").endswith("3-design/%s/index.md" % stage))

    def test_refresh_stage_index_caller_stage_wins_when_events_conflict(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = "1796304927580_hinted"
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage, "stage": "2-arch", "tool": "read"})
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage, "stage": "3-design", "tool": "read"})
        result = flow_log.refresh_stage_log_index(self.root, pipeline, stage, "4-code")
        self.assertTrue(str(result).replace("\\", "/").endswith("4-code/%s/index.md" % stage))

    def test_stage_index_refresh_skips_when_lock_is_held(self):
        import threading
        import time
        pipeline = flow_log.start_pipeline(self.root)
        stage = "1796304927580_lockskip"
        runs = self.root / "runtime" / "stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.start.json").write_text(
            json.dumps({"stage": "3-design", "run_id": stage}), encoding="utf-8")
        lock = flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / (".stage-index-" + stage + ".lock")
        def hold():
            with flow_log.locked(lock):
                time.sleep(2)
        worker = threading.Thread(target=hold)
        worker.start()
        time.sleep(0.05)
        try:
            with patch.object(flow_log, "read_events", side_effect=AssertionError("锁被占用时不应读事件")):
                started = time.monotonic()
                result = flow_log.refresh_stage_log_index(self.root, pipeline, stage, "3-design")
                elapsed = time.monotonic() - started
        finally:
            worker.join()
        self.assertLess(elapsed, 1)
        self.assertTrue(str(result).replace("\\", "/").endswith("3-design/%s/index.md" % stage))

    def test_refresh_stage_index_cli_uses_explicit_identity(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "server")
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "refresh-stage-index",
               "--module-dir", str(self.root), "--pipeline-id", pipeline, "--stage-run-id", stage]
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(Path(result.stdout.strip()).is_file())

    def test_summary_links_stage_log_from_registered_index(self):
        pipeline = flow_log.active_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.project_stage(self.root, pipeline, stage)
        report = flow_log.summary_markdown(self.root, pipeline)
        self.assertNotIn("[3-design_01.log](3-design_01.log)", report)
        self.assertIn("[任务索引](3-design/" + stage + "/index.md)", report)

    def test_existing_stage_name_is_preserved_when_reprojected(self):
        import yaml
        pipeline = flow_log.active_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.project_stage(self.root, pipeline, stage)
        index_path = self.root / "flow_index.yaml"
        index = yaml.safe_load(index_path.read_text(encoding="utf-8"))
        index["pipelines"][0]["stages"][0]["name"] = "C_01"
        index_path.write_text(yaml.safe_dump(index, allow_unicode=True), encoding="utf-8")
        flow_log.project_stage(self.root, pipeline, stage)
        index = yaml.safe_load(index_path.read_text(encoding="utf-8"))
        self.assertEqual(index["pipelines"][0]["stages"][0]["name"], "C_01")
        self.assertIn("[任务索引]", flow_log.summary_markdown(self.root, pipeline))

    def test_event_time_is_fixed_beijing_milliseconds_without_offset(self):
        import datetime as dt
        class FixedDatetime(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                instant = dt.datetime(2026, 11, 26, 2, 30, 0, 123456, tzinfo=dt.timezone.utc)
                return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)
        with patch.object(flow_log.dt, "datetime", FixedDatetime):
            pipeline = flow_log.start_pipeline(self.root)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[0]["time"], "2026-11-26 10:30:00.123")

    def test_event_handles_unpaired_surrogates_in_nested_fields(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "request": {"文件\udca4": "正常\udca4路径"}})
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["request"]["文件\udca4"], "正常\udca4路径")
        self.assertNotIn("invalid_unicode_replaced", rows[-1])
        path = flow_log.log_dir(self.root, pipeline) / "events.jsonl"
        self.assertIn(b"\\udca4", path.read_bytes())

    def test_output_handles_json_escaped_surrogate_without_losing_following_output(self):
        import io
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "测试")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        flow_log.capture_stream(ctx, io.BytesIO(b'{"type":"text","part":{"text":"bad\\udca4"}}\n{"type":"text","part":{"text":"after"}}\n'), "stdout")
        text = flow_log.read_task_output(self.root, pipeline, task, "stdout")
        self.assertIn("bad\\udca4", text)
        self.assertIn("after", text)

    def test_event_cli_handles_escaped_surrogate(self):
        pipeline = flow_log.start_pipeline(self.root)
        command = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit", "--module-dir", str(self.root),
                   "--pipeline-id", pipeline, "--stdin"]
        result = subprocess.run(command, input=b'{"event":"tool.started","request":{"path":"bad\\udca4"}}',
                                capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["request"]["path"], "bad\udca4")
        show = subprocess.run([sys.executable, str(HERE / "tool-common-flow-log.py"), "show", "--module-dir", str(self.root),
                               "--pipeline-id", pipeline], capture_output=True)
        self.assertEqual(show.returncode, 0, show.stderr.decode("utf-8", errors="replace"))
        self.assertEqual(json.loads(show.stdout)["events"][-1]["request"]["path"], "bad\udca4")

    def test_cli_output_remains_valid_json_for_surrogate_in_event_id(self):
        pipeline = flow_log.start_pipeline(self.root)
        command = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit", "--module-dir", str(self.root),
                   "--pipeline-id", pipeline, "--stdin"]
        result = subprocess.run(command, input=b'{"event":"test","event_id":"bad\\udca4"}', capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        self.assertEqual(result.stdout.decode("utf-8").strip(), r"bad\udca4")
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["event_id"], "bad\udca4")

    def test_surrogate_event_ids_do_not_collide(self):
        pipeline = flow_log.start_pipeline(self.root)
        for eid in ("id\udca4", "id\udca5", "id�"):
            flow_log.emit(self.root, pipeline, {"event": "test", "event_id": eid})
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual([r["event_id"] for r in rows[1:]], ["id\udca4", "id\udca5", "id�"])

    def test_conflicting_event_id_is_not_silently_deduplicated(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.emit(self.root, pipeline, {"event": "test", "event_id": "same", "message": "一"})
        with self.assertRaises(ValueError):
            flow_log.emit(self.root, pipeline, {"event": "test", "event_id": "same", "message": "二"})

    def test_duplicate_same_event_is_idempotent(self):
        pipeline = flow_log.start_pipeline(self.root)
        event = {"event": "test", "event_id": "same", "message": "内容"}
        flow_log.emit(self.root, pipeline, event)
        flow_log.emit(self.root, pipeline, event)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(len(rows), 2)

    def test_link_audit_detects_missing_task_and_mismatched_stage(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.emit(self.root, pipeline, {"event": "task.finished", "stage_run_id": stage, "stage": "4-code", "task_id": "missing", "status": "failed"})
        findings = flow_log.audit_links(self.root, pipeline)
        self.assertTrue(any(x["code"] == "TASK_START_MISSING" for x in findings))
        self.assertTrue(any(x["code"] == "STAGE_MISMATCH" for x in findings))

    def test_audit_flags_missing_ids_and_orphan_rerun(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.emit(self.root, pipeline, {"event": "stage.started", "stage": "3-design", "lane": "server"})
        stage = flow_log.start_stage(self.root, pipeline, "4-code", "server", rerun_of="missing")
        flow_log.emit(self.root, pipeline, {"event": "task.finished", "stage_run_id": stage, "status": "failed"})
        codes = {item["code"] for item in flow_log.audit_links(self.root, pipeline)}
        self.assertTrue({"STAGE_ID_MISSING", "TASK_ID_MISSING", "RERUN_START_MISSING"}.issubset(codes))

    def test_safe_emit_spools_redacted_event_and_replays_original_id(self):
        pipeline = flow_log.start_pipeline(self.root)
        event = {"event": "test", "event_id": "saved1", "password": "secretvalue", "message": "内容"}
        with patch.object(flow_log, "emit", side_effect=OSError("暂时不可写")):
            self.assertFalse(flow_log.safe_emit(self.root, pipeline, event))
        pending = flow_log.pending_events(self.root, pipeline)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["event"]["event_id"], "saved1")
        self.assertNotIn("secretvalue", json.dumps(pending))
        result = flow_log.recover_events(self.root, pipeline)
        self.assertEqual(result["recovered"], 1)
        self.assertFalse(result["errors"])
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["event_id"], "saved1")
        self.assertEqual(flow_log.pending_events(self.root, pipeline), [])

    def test_cli_recovery_and_audit_detect_pending_event(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "pending1"})
        base = [sys.executable, str(HERE / "tool-common-flow-log.py"), "--module-dir", str(self.root), "--pipeline-id", pipeline]
        audit = subprocess.run(base + ["audit"], capture_output=True, encoding="utf-8")
        self.assertEqual(audit.returncode, 1)
        self.assertIn("EVENT_PENDING", audit.stdout)
        recover = subprocess.run(base + ["recover"], capture_output=True, encoding="utf-8")
        self.assertEqual(recover.returncode, 0, recover.stderr)
        audit = subprocess.run(base + ["audit"], capture_output=True, encoding="utf-8")
        self.assertEqual(audit.returncode, 0, audit.stderr)

    def test_pending_snapshot_tolerates_recovery_removing_file(self):
        pipeline = flow_log.start_pipeline(self.root)
        target = flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "gone"})
        original = Path.read_text

        def removed_during_read(path, *args, **kwargs):
            if path == target:
                path.unlink()
                raise FileNotFoundError(str(path))
            return original(path, *args, **kwargs)

        with patch.object(Path, "read_text", removed_during_read):
            self.assertEqual(flow_log.pending_events(self.root, pipeline), [])

    def test_pending_snapshot_skips_locked_queue_file(self):
        pipeline = flow_log.start_pipeline(self.root)
        folder = flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".queue"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / "e65fa1ca0669d073b09de634f2438386.json"
        target.write_text('{"pipeline_id": "%s", "events": [{"event": "test", "event_id": "locked"}]}\n' % pipeline,
                          encoding="utf-8")
        original = Path.read_text

        def locked_during_read(path, *args, **kwargs):
            if path == target:
                raise PermissionError(13, "Permission denied", str(path))
            return original(path, *args, **kwargs)

        with patch.object(Path, "read_text", locked_during_read):
            self.assertEqual(flow_log.pending_events(self.root, pipeline), [])
            summary = flow_log.summarize(self.root, pipeline)
        self.assertFalse(summary["errors"])

    def test_pending_snapshot_tolerates_queue_file_removed_during_resolve(self):
        pipeline = flow_log.start_pipeline(self.root)
        folder = flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".queue"
        target = folder / "disappearing.json"
        flow_log._queue_file(target, {"pipeline_id": pipeline, "events": [{"event": "test"}]})
        original = Path.resolve

        def removed_during_resolve(path, *args, **kwargs):
            if path == target:
                path.unlink()
                return self.root / "missing.json"
            return original(path, *args, **kwargs)

        with patch.object(Path, "resolve", removed_during_resolve):
            self.assertEqual(flow_log.pending_events(self.root, pipeline), [])

    def test_pending_snapshot_rejects_queue_file_outside_directory(self):
        pipeline = flow_log.start_pipeline(self.root)
        folder = flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".queue"
        target = folder / "outside.json"
        flow_log._queue_file(target, {"pipeline_id": pipeline, "events": [{"event": "test"}]})
        original = Path.resolve

        def outside_during_resolve(path, *args, **kwargs):
            if path == target:
                return self.root / "outside.json"
            return original(path, *args, **kwargs)

        with patch.object(Path, "resolve", outside_during_resolve):
            with self.assertRaisesRegex(ValueError, "日志队列路径越界"):
                flow_log.pending_events(self.root, pipeline)

    def test_pending_snapshot_rejects_unresolvable_existing_queue_entry(self):
        pipeline = flow_log.start_pipeline(self.root)
        folder = flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".queue"
        target = folder / "unresolvable.json"
        flow_log._queue_file(target, {"pipeline_id": pipeline, "events": [{"event": "test"}]})
        original = Path.resolve

        def unresolvable(path, *args, **kwargs):
            if path == target:
                raise FileNotFoundError(str(path))
            return original(path, *args, **kwargs)

        with patch.object(Path, "resolve", unresolvable):
            with self.assertRaisesRegex(ValueError, "日志队列路径无法解析"):
                flow_log.pending_events(self.root, pipeline)

    def test_emit_or_spool_accepts_event_recovered_before_pending_check(self):
        pipeline = flow_log.start_pipeline(self.root)
        event = {"event": "test", "event_id": "already_recovered"}
        flow_log.emit(self.root, pipeline, event)
        with patch.object(flow_log, "safe_emit", return_value=False), \
             patch.object(flow_log, "pending_events", return_value=[]):
            self.assertEqual(flow_log.emit_or_spool(self.root, pipeline, event), "already_recovered")
            with self.assertRaises(OSError):
                flow_log.emit_or_spool(self.root, pipeline, {"event": "test", "event_id": "missing"})

    def test_audit_reports_missing_stream_and_pending_identity(self):
        flow_log.spool_event(self.root, "chain", {"event": "pipeline.started", "event_id": "start"})
        codes = {item["code"] for item in flow_log.audit_links(self.root, "chain")}
        self.assertEqual(codes, {"EVENT_STREAM_ERROR", "EVENT_PENDING"})
        listing = flow_log.list_pipelines(self.root)
        self.assertEqual(listing[0]["pipeline_id"], "chain")
        self.assertEqual(listing[0]["pending_count"], 1)

    def test_task_creation_survives_event_write_failure_with_original_id(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        with patch.object(flow_log, "emit", side_effect=OSError("暂时不可写")):
            task = flow_log.start_task(self.root, pipeline, stage, "server", "script", "任务")
        pending = flow_log.pending_events(self.root, pipeline)
        self.assertEqual(pending[0]["event"]["task_id"], task)
        self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 1)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["task_id"], task)

    def test_pending_stage_accepts_task_and_recovers_both(self):
        pipeline = flow_log.start_pipeline(self.root)
        with patch.object(flow_log, "emit", side_effect=OSError("暂时不可写")):
            stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
            task = flow_log.start_task(self.root, pipeline, stage, "server", "script", "任务")
        pending = flow_log.pending_events(self.root, pipeline)
        self.assertEqual({row["event"]["event"] for row in pending}, {"stage.started", "task.started"})
        self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 2)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertTrue(any(row.get("task_id") == task and row.get("stage_run_id") == stage for row in rows))

    def test_pending_stage_environment_context_is_usable(self):
        pipeline = flow_log.start_pipeline(self.root)
        with patch.object(flow_log, "emit", side_effect=OSError("暂时不可写")):
            stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        env = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design", "XC_FLOW_LANE": "server"}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(flow_log.environment_context(self.root)["XC_FLOW_STAGE_RUN_ID"], stage)

    def test_pending_duplicate_retry_is_idempotent_after_commit(self):
        pipeline = flow_log.start_pipeline(self.root)
        event = {"event": "test", "event_id": "same1", "message": "内容"}
        flow_log.emit(self.root, pipeline, event)
        flow_log.spool_event(self.root, pipeline, event)
        flow_log.spool_event(self.root, pipeline, event)
        result = flow_log.recover_events(self.root, pipeline)
        self.assertEqual(result, {"recovered": 1, "errors": []})
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(len(rows), 2)

    def test_recovery_waiting_for_event_lock_does_not_block_spooling(self):
        import threading
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "first"})
        event_lock = flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".events.lock"
        recovery_started = threading.Event()
        original = flow_log.emit_many
        result = []

        def marked_emit(*args, **kwargs):
            recovery_started.set()
            return original(*args, **kwargs)

        with flow_log.locked(event_lock), patch.object(flow_log, "emit_many", side_effect=marked_emit):
            worker = threading.Thread(target=lambda: result.append(flow_log.recover_events(self.root, pipeline, timeout=0.5)))
            worker.start()
            self.assertTrue(recovery_started.wait(2))
            flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "second"})
            worker.join(2)
            self.assertFalse(worker.is_alive())
        self.assertTrue(result[0]["errors"])
        self.assertEqual(len(flow_log.pending_events(self.root, pipeline)), 2)
        self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 2)

    def test_recovery_waits_out_the_shared_writer_lock(self):
        import threading
        import time
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "shared-queue"})
        lock = flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".queue" / ".writer.lock"
        lock.parent.mkdir(parents=True, exist_ok=True)
        def hold():
            with flow_log.locked(lock):
                time.sleep(1.5)
        worker = threading.Thread(target=hold)
        worker.start()
        time.sleep(0.05)
        try:
            result = flow_log.recover_events(self.root, pipeline, timeout=30)
        finally:
            worker.join()
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["recovered"], 1)

    def test_recovery_read_does_not_block_spooling(self):
        import threading
        pipeline = flow_log.start_pipeline(self.root)
        first = flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "slow_read"})
        entered, release = threading.Event(), threading.Event()
        original = Path.read_text
        result = []

        def slow_read(path, *args, **kwargs):
            if path == first and not entered.is_set():
                entered.set()
                release.wait(5)
            return original(path, *args, **kwargs)

        with patch.object(Path, "read_text", slow_read):
            worker = threading.Thread(target=lambda: result.append(flow_log.recover_events(self.root, pipeline)))
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "concurrent"})
            finally:
                release.set()
                worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertFalse(result[0]["errors"])
        self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 1)

    def test_spool_duplicate_check_does_not_block_other_events(self):
        import threading
        pipeline = flow_log.start_pipeline(self.root)
        event = {"event": "test", "event_id": "same_slow"}
        target = flow_log.spool_event(self.root, pipeline, event)
        entered, release = threading.Event(), threading.Event()
        original = flow_log.json.loads
        errors = []

        def slow_read(data, *args, **kwargs):
            if isinstance(data, bytes) and b"same_slow" in data and not entered.is_set():
                entered.set()
                release.wait(5)
            return original(data, *args, **kwargs)

        def duplicate():
            try:
                flow_log.spool_event(self.root, pipeline, event)
            except Exception as exc:
                errors.append(exc)

        with patch.object(flow_log.json, "loads", slow_read):
            worker = threading.Thread(target=duplicate)
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "other_fast"})
            finally:
                release.set()
                worker.join(5)
        self.assertFalse(errors)

    def test_recovery_cleanup_failure_is_idempotent(self):
        pipeline = flow_log.start_pipeline(self.root)
        path = flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "retry_cleanup"})
        original = Path.unlink

        def fail_target(file, *args, **kwargs):
            if file == path:
                raise OSError("模拟清理失败")
            return original(file, *args, **kwargs)

        with patch.object(Path, "unlink", fail_target):
            self.assertTrue(flow_log.recover_events(self.root, pipeline)["errors"])
        self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 1)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(sum(row.get("event_id") == "retry_cleanup" for row in rows), 1)

    def test_recovery_keeps_pending_files_when_event_stream_is_corrupt(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "pending1"})
        with (flow_log.log_dir(self.root, pipeline) / "events.jsonl").open("ab") as stream:
            stream.write(b'{"incomplete":')
        result = flow_log.recover_events(self.root, pipeline)
        self.assertEqual(result["recovered"], 0)
        self.assertTrue(result["errors"])
        self.assertEqual(flow_log.pending_events(self.root, pipeline)[0]["event"]["event_id"], "pending1")

    def test_spool_rejects_symlink_escape(self):
        pipeline = flow_log.start_pipeline(self.root)
        outside = self.root.parent / ("outside_" + flow_log.new_id())
        outside.mkdir()
        self.addCleanup(lambda: outside.rmdir())
        target = flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".pending"
        try:
            target.symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("当前平台不支持创建符号链接")
        with self.assertRaises(ValueError):
            flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "x"})
        self.assertEqual(list(outside.iterdir()), [])

    def test_stage_start_keeps_pipeline_id_when_lineage_snapshot_fails(self):
        spec = importlib.util.spec_from_file_location("stage_lineage_fault", HERE / "tool-common-stage-run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        pipeline = flow_log.active_pipeline(self.root)
        args = SimpleNamespace(stage="3-design", lane="server", module_dir=str(self.root), module="")
        with patch.object(module, "module_dir", return_value=self.root), patch.object(module, "profile_lanes", return_value={"server": True}), patch.object(flow_log, "collect_stage_lineage", side_effect=OSError("快照不可读")), patch.dict(os.environ, {}, clear=True):
            self.assertEqual(module.start(args), 0)
        record = json.loads((self.root / "runtime/stage_runs/3-design.start.json").read_text(encoding="utf-8"))
        self.assertEqual(record.get("pipeline_id"), pipeline)
        rows, errors = flow_log.read_events(self.root, record["pipeline_id"])
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["stage_run_id"], record["run_id"])
        self.assertEqual(rows[-1]["inputs"], "unknown")

    def test_rework_explicit_chain_reuses_generated_id_on_later_round(self):
        target = self.root / "xtemp/m"
        pipeline = flow_log.active_pipeline(target)
        stage = flow_log.start_stage(target, pipeline, "3-design", "server")
        spec = importlib.util.spec_from_file_location("rework_chain_auto", HERE / "tool-common-rework-event.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        base = ["rework", "--module", "m", "--stage", "3", "--run-id", stage, "--name", "修复", "--owner", "unit"]
        with patch.object(module, "repo_root", return_value=self.root), patch.dict(os.environ, {}, clear=True):
            with patch.object(sys, "argv", base + ["--kind", "note", "--phase", "trigger", "--event-id", "trigger1"]):
                self.assertEqual(module.main(), 0)
            with patch.object(sys, "argv", base + ["--kind", "gate", "--phase", "execute", "--trigger-event-id", "trigger1"]):
                self.assertEqual(module.main(), 0)
        rows, errors = flow_log.read_events(target, pipeline)
        self.assertFalse(errors)
        chain = [row for row in rows if row.get("event") == "repair.recorded"]
        self.assertTrue(chain[0].get("repair_id"))
        self.assertEqual(chain[0]["repair_id"], chain[1]["repair_id"])

    def test_valid_surrogate_pair_is_same_id_as_astral_character(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.emit(self.root, pipeline, {"event": "test", "event_id": "id\ud840\udc00"})
        flow_log.emit(self.root, pipeline, {"event": "test", "event_id": "id𠀀"})
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[-1]["event_id"], "id𠀀")

    def test_escaped_secret_key_does_not_bypass_redaction(self):
        import io
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.emit(self.root, pipeline, {"event": "test", "pass\udca4word": "hidden-secret"})
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "测试")
        context = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
                   "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        flow_log.capture_stream(context, io.BytesIO(b'{"type":"text","pass\\udca4word":"hidden-secret"}\n'), "stdout")
        event_data = (flow_log.log_dir(self.root, pipeline) / "events.jsonl").read_text(encoding="utf-8")
        output = flow_log.read_task_output(self.root, pipeline, task, "stdout")
        self.assertNotIn("hidden-secret", event_data)
        self.assertNotIn("hidden-secret", output)

    def test_rework_projection_preserves_surrogate_and_deduplication(self):
        pipeline = flow_log.active_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        record = {"stage": "3", "run_id": stage, "kind": "gate", "owner": "文件\udca4", "event_id": "r\udca4"}
        flow_log.append_rework(self.root, record, limit=1)
        flow_log.append_rework(self.root, record, limit=1)
        projection = self.root / "runtime/rework_events.jsonl"
        self.assertEqual(json.loads(projection.read_text(encoding="utf-8"))["owner"], "文件\udca4")

    def test_surrogate_summary_report_is_written(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.start_task(self.root, pipeline, stage, "server", "cli", "任务\udca4")
        command = [sys.executable, str(HERE / "tool-common-flow-log.py"), "report", "--module-dir", str(self.root), "--pipeline-id", pipeline]
        result = subprocess.run(command, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        self.assertIn(r"任务\udca4", (flow_log.log_dir(self.root, pipeline) / "summary.md").read_text(encoding="utf-8"))

    def test_plugin_surrogate_request_is_not_lost(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        workspace = HERE.parents[2]
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'c',tool:'read'},{args:{filePath:'x\\udca4'}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=stage, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script,
                               str(workspace / "plugins/index/flow-log/flow-log.js"), str(workspace)],
                              env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("采集失败", proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["request"]["filePath"], "x\udca4")

    def test_output_lines_have_beijing_capture_time_but_legacy_is_unchanged(self):
        import datetime as dt
        import io
        class FixedDatetime(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                instant = dt.datetime(2026, 11, 26, 2, 30, 0, 123456, tzinfo=dt.timezone.utc)
                return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "测试")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "2-arch", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        legacy = self.root / "old.log"
        with patch.object(flow_log.dt, "datetime", FixedDatetime):
            flow_log.capture_stream(ctx, io.BytesIO(b"[OK] first\nsecond\n"), "stdout", legacy)
        self.assertEqual(flow_log.read_task_output(self.root, pipeline, task, "stdout"),
                         "[2026-11-26 10:30:00.123] [OK] first\n[2026-11-26 10:30:00.123] second\n")
        self.assertEqual(legacy.read_text(encoding="utf-8"), "[OK] first\nsecond\n")

    def test_command_output_captures_redacted_body_and_is_queryable(self):
        import io
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        task = flow_log.start_task(self.root, pipeline, stage, "client", "cli", "测试")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design",
               "XC_FLOW_LANE": "client", "XC_FLOW_TASK_ID": task}
        payload = b'{"type":"text","part":{"text":"hello world"},"password":"secretvalue","prompt":"private prompt"}\n'
        flow_log.capture_stream(ctx, io.BytesIO(payload), "stdout")
        text = flow_log.read_task_output(self.root, pipeline, task, "stdout")
        self.assertIn("hello world", text)
        self.assertNotIn("secretvalue", text)
        self.assertNotIn("private prompt", text)

    def test_embedded_json_secret_is_redacted(self):
        result = flow_log.sanitize_output_line(b'error: {"access_token": "sensitivevalue", "status": 403}\n')
        self.assertNotIn("sensitivevalue", result)
        self.assertIn("403", result)

    def test_basic_authorization_payload_is_redacted(self):
        result = flow_log.sanitize_output_line(b"Authorization: Basic c2VjcmV0\n")
        self.assertNotIn("c2VjcmV0", result)

    def test_output_cli_reads_saved_text(self):
        import io
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "测试")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "2-arch", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        flow_log.capture_stream(ctx, io.BytesIO("输出正文\n".encode()), "stdout")
        result = subprocess.run([sys.executable, str(HERE / "tool-common-flow-log.py"), "output", "--module-dir", str(self.root),
                                 "--pipeline-id", pipeline, "--task-id", task], capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("输出正文", result.stdout)

    def test_stream_redacts_credentials_even_across_long_input(self):
        import io
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "测试")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        payload = ("普通输出\nAuthorization: Bearer abc987\n" + "x" * 65534 + "password=secret987\n").encode()
        flow_log.capture_stream(ctx, io.BytesIO(payload), "stderr")
        text = flow_log.read_task_output(self.root, pipeline, task, "stderr")
        self.assertIn("普通输出", text)
        self.assertNotIn("abc987", text)
        self.assertNotIn("secret987", text)

    def test_interrupted_output_part_remains_queryable(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "测试")
        folder = flow_log.log_dir(self.root, pipeline) / "2-arch" / stage / "server" / "tasks" / task
        folder.mkdir(parents=True)
        path = folder / "stdout.0001.log"
        path.write_text("已写入\n", encoding="utf-8")
        flow_log.emit(self.root, pipeline, {"event": "output.part", "task_id": task, "channel": "stdout",
                      "output_path": path.relative_to(flow_log.log_dir(self.root, pipeline)).as_posix(), "capture_status": "partial"})
        self.assertIn("已写入", flow_log.read_task_output(self.root, pipeline, task, "stdout"))

    def test_capture_multiline_resolves_stage_log_once(self):
        import io
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "测试")
        context = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
                   "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        with patch.object(flow_log, "task_output_path", wraps=flow_log.task_output_path) as lookup:
            flow_log.capture_stream(context, io.BytesIO(b"first\nsecond\nthird\n"), "stdout")
            self.assertEqual(lookup.call_count, 1)
        self.assertIn("third", flow_log.read_task_output(self.root, pipeline, task, "stdout"))

    def test_logging_lock_timeout_spools_without_waiting_indefinitely(self):
        import threading
        import time
        pipeline = flow_log.start_pipeline(self.root)
        acquired = threading.Event()
        def hold():
            with flow_log.locked(flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".events.lock"):
                acquired.set()
                time.sleep(2)
        thread = threading.Thread(target=hold)
        thread.start()
        self.assertTrue(acquired.wait(1))
        start = time.monotonic()
        self.assertFalse(flow_log.safe_emit(self.root, pipeline, {"event": "test", "event_id": "timeout_test"}))
        self.assertLess(time.monotonic() - start, 1.5)
        thread.join()
        self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 1)

    def test_replacement_character_marks_output_partial(self):
        import io
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "测试")
        context = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
                   "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        flow_log.capture_stream(context, io.BytesIO("已有�乱码\n".encode("utf-8")), "stdout")
        rows, _ = flow_log.read_output_events(self.root, pipeline)
        result = next(row for row in rows if row.get("event") == "output.captured" and row.get("task_id") == task)
        self.assertEqual(result["capture_status"], "partial")

    def test_plugin_slow_output_capture_does_not_block_tool_completion(self):
        workspace = self.root / "workspace"
        script_dir = workspace / "xc/tools/common"
        script_dir.mkdir(parents=True)
        marker = self.root / "captured.txt"
        (script_dir / "tool-common-flow-log.py").write_text(
            "import pathlib,sys,time\n"
            "if sys.argv[1] == 'capture-output':\n"
            " data=sys.stdin.buffer.read(); time.sleep(1.5); pathlib.Path(%r).write_bytes(data)\n" % str(marker), encoding="utf-8")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'c',tool:'shell'},{args:{command:'test'}});
const start=Date.now();
await hook.toolAfter({sessionID:'s',callID:'c',tool:'shell'},{output:'采集内容'});
console.log(Date.now()-start);
await new Promise(resolve=>setTimeout(resolve,2500));
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID="pipeline",
                   XC_FLOW_STAGE_RUN_ID="stage", XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(workspace)],
                              env=env, capture_output=True, text=True, encoding="utf-8", timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertLess(int(proc.stdout.strip()), 1000)
        self.assertEqual(marker.read_text(encoding="utf-8"), "采集内容")

    def test_plugin_coalesces_recovery_and_retries_failure(self):
        workspace = self.root / "workspace"
        script_dir = workspace / "xc/tools/common"
        script_dir.mkdir(parents=True)
        marker = self.root / "recoveries.txt"
        (script_dir / "tool-common-flow-log.py").write_text(
            "import pathlib,sys,time\n"
            "if sys.argv[1] == 'emit-batch':\n"
            " sys.stdin.buffer.read(); print('批量日志写入失败',file=sys.stderr)\n"
            "elif sys.argv[1] == 'recover':\n"
            " p=pathlib.Path(%r); n=int(p.read_text())+1 if p.exists() else 1; p.write_text(str(n)); time.sleep(0.6); sys.exit(1 if n==1 else 0)\n" % str(marker), encoding="utf-8")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
for (let i=0;i<3;i++) {
 await hook.toolBefore({sessionID:'s',callID:String(i),tool:'read'},{args:{}});
 await new Promise(resolve=>setTimeout(resolve,250));
}
await new Promise(resolve=>setTimeout(resolve,4500));
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID="pipeline",
                   XC_FLOW_STAGE_RUN_ID="stage", XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(workspace)],
                              env=env, capture_output=True, text=True, encoding="utf-8", timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(int(marker.read_text(encoding="utf-8")), 3)
        self.assertIn("将重试", proc.stderr)

    def test_plugin_triggers_deferred_recovery_without_warning(self):
        import time
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "background_pending"})
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'c',tool:'read'},{args:{filePath:'a'}});
await new Promise(resolve=>setTimeout(resolve,2500));
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=stage, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])],
                              env=env, capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("日志暂存恢复延后", proc.stderr)
        deadline = time.monotonic() + 5
        while flow_log.pending_events(self.root, pipeline) and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertFalse(flow_log.pending_events(self.root, pipeline))
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(sum(row.get("event_id") == "background_pending" for row in rows), 1)

    def test_plugin_recovers_existing_queue_without_new_event(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        folder = flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".queue"
        flow_log._queue_file(folder / "abandoned.json", {"pipeline_id": pipeline, "events": [
            {"event": "test", "event_id": "startup_recovery"}]})
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
await new Promise(resolve=>setTimeout(resolve,3500));
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=stage, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])],
                              env=env, capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(sum(row.get("event_id") == "startup_recovery" for row in rows), 1)

    def test_capture_failure_still_drains_subprocess_output(self):
        import io
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "测试")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "2-arch", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        stream = io.BytesIO(b"data\n")
        with patch.object(flow_log, "output_folder", side_effect=OSError("写入失败")):
            flow_log.capture_stream(ctx, stream, "stdout")
        rows, errors = flow_log.read_output_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["capture_status"], "unavailable")

    def test_capture_output_redacts_secret_fields_and_keeps_text(self):
        import io
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        task = flow_log.start_task(self.root, pipeline, stage, "client", "cli", "测试")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design",
               "XC_FLOW_LANE": "client", "XC_FLOW_TASK_ID": task}
        stream = io.BytesIO(b'{"type":"step_finish","secret":"hidden","part":{"text":"private"}}\nraw private\n')
        path = self.root / "old.log"
        flow_log.capture_stream(ctx, stream, "stdout", path)
        rows, errors = flow_log.read_output_events(self.root, pipeline)
        self.assertFalse(errors)
        event = rows[-1]
        self.assertEqual(event["event"], "output.captured")
        output = (flow_log.log_dir(self.root, pipeline) / event["output_path"]).read_text(encoding="utf-8")
        self.assertNotIn("raw private", output)
        self.assertNotIn("hidden", output)
        import re
        self.assertEqual(re.sub(r"(?m)^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}\] ", "", output),
                         path.read_text(encoding="utf-8"))
        self.assertEqual(event["capture_status"], "partial")

    def test_explicit_repair_fields_survive_projection(self):
        pipeline = flow_log.active_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        row = {"stage": "3", "run_id": stage, "kind": "patch", "name": "修复",
               "repair_id": "repair1", "trigger_event_id": "check1", "round": 2,
               "previous_event_id": "prior1", "files": ["src/a.cc"], "report": "r.md"}
        flow_log.append_rework(self.root, row)
        events, _ = flow_log.read_events(self.root, pipeline)
        event = events[-1]
        for key in ("repair_id", "trigger_event_id", "round", "previous_event_id", "files", "report"):
            self.assertEqual(event[key], row[key])

    def test_repair_cli_records_explicit_chain_and_round_limit(self):
        target = self.root / "xtemp/m"
        pipeline = flow_log.active_pipeline(target)
        stage = flow_log.start_stage(target, pipeline, "3-design", "server")
        script = HERE / "tool-common-rework-event.py"
        spec = importlib.util.spec_from_file_location("rework_chain_test", script)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        base = ["rework", "--module", "m", "--stage", "3", "--run-id", stage,
                "--repair-id", "chain1", "--name", "分片", "--owner", "owner"]
        with patch.object(module, "repo_root", return_value=self.root), patch.dict(os.environ, {}, clear=True):
            for options in (["--kind", "note", "--status", "fail", "--phase", "trigger", "--event-id", "trigger1", "--report", "report.md"],
                            ["--kind", "gate", "--phase", "execute", "--trigger-event-id", "trigger1", "--round", "1", "--file", "a.md", "--limit", "1"],
                            ["--kind", "note", "--phase", "recheck", "--trigger-event-id", "trigger1", "--round", "1", "--report", "recheck.md"]):
                with patch.object(sys, "argv", base + options):
                    self.assertEqual(module.main(), 0)
            with patch.object(sys, "argv", base + ["--kind", "gate", "--limit", "1"]):
                self.assertEqual(module.main(), 1)
        rows, errors = flow_log.read_events(target, pipeline)
        self.assertFalse(errors)
        chain = [r for r in rows if r.get("repair_id") == "chain1"]
        self.assertEqual([r["phase"] for r in chain], ["trigger", "execute", "recheck"])
        self.assertEqual(chain[0]["event_id"], "trigger1")
        self.assertEqual(chain[1]["trigger_event_id"], "trigger1")
        self.assertEqual(chain[1]["files"], ["a.md"])

    def test_launch_context_keeps_explicit_parent_for_same_stage(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        parent = flow_log.start_task(self.root, pipeline, stage, "server", "main", "父任务")
        runs = self.root / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": stage, "lane": "server"}), encoding="utf-8")
        env = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design", "XC_FLOW_TASK_ID": parent}
        with patch.dict(os.environ, env, clear=True):
            ctx = flow_log.launch_context(self.root, "3-design", "server", "cli", "子任务")
        rows, _ = flow_log.read_events(self.root, pipeline)
        self.assertEqual(rows[-1]["task_id"], ctx["XC_FLOW_TASK_ID"])
        self.assertEqual(rows[-1]["parent_task_id"], parent)

    def test_workflow_import_requires_real_stage(self):
        pipeline = flow_log.start_pipeline(self.root)
        with self.assertRaises(ValueError):
            flow_log.import_workflow(self.root, pipeline, "missing", "run-1",
                                     {"runId": "run-1"}, {"runId": "run-1"})

    def test_rework_cli_rejects_stale_stage_environment_task(self):
        target = self.root / "xtemp/m"
        pipeline = flow_log.active_pipeline(target)
        current = flow_log.start_stage(target, pipeline, "3-design", "server")
        runs = target / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": current, "lane": "server"}), encoding="utf-8")
        spec = importlib.util.spec_from_file_location("rework_stale_env", HERE / "tool-common-rework-event.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        env = {"XC_FLOW_MODULE_DIR": str(target), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE": "4-code", "XC_FLOW_STAGE_RUN_ID": "stale", "XC_FLOW_TASK_ID": "wrong"}
        with patch.object(module, "repo_root", return_value=self.root), patch.dict(os.environ, env, clear=True), patch.object(sys, "argv", ["rework", "--module", "m", "--stage", "3", "--kind", "patch", "--name", "修复"]):
            self.assertEqual(module.main(), 0)
        rows, errors = flow_log.read_events(target, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["stage_run_id"], current)
        self.assertIsNone(rows[-1]["task_id"])

    def test_environment_context_rejects_wrong_lane(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        env = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design", "XC_FLOW_LANE": "client"}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(flow_log.environment_context(self.root), {})

    def test_access_api_records_only_explicit_metadata(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "server")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "2-arch", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": ""}
        flow_log.record_access(ctx, "glob", Path("docs"), "passed", 7,
                               pattern="*.md", result_count=3, truncated=False)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["pattern"], "*.md")
        self.assertEqual(rows[-1]["result_count"], 3)
        self.assertEqual(rows[-1]["truncated"], False)

    def test_access_api_fails_open_with_nonserializable_metadata(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "server")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "2-arch", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": ""}
        flow_log.record_access(ctx, "read", Path("x"), "passed", 1, result_count=object())

    def test_rework_event_id_retry_is_idempotent(self):
        pipeline = flow_log.active_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        row = {"stage": "3", "run_id": stage, "kind": "gate", "name": "复检", "owner": "a", "event_id": "event1"}
        flow_log.append_rework(self.root, row, limit=1)
        flow_log.append_rework(self.root, row, limit=1)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(len([r for r in rows if r.get("event_id") == "event1"]), 1)

    def test_real_subprocess_output_is_safely_captured(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "shared")
        task = flow_log.start_task(self.root, pipeline, stage, "shared", "cli", "验证")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "2-arch",
               "XC_FLOW_LANE": "shared", "XC_FLOW_TASK_ID": task}
        process = subprocess.Popen([sys.executable, "-c", "import sys; print('stdout password=secret'); print('stderr token=secret', file=sys.stderr); sys.exit(7)"],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        threads = flow_log.capture_process(ctx, process, self.root / "compat.log")
        self.assertEqual(process.wait(timeout=10), 7)
        for thread in threads:
            thread.join(10)
            self.assertFalse(thread.is_alive())
        recovery = flow_log.recover_events(self.root, pipeline, timeout=30, rebuild_index=True)
        self.assertEqual(recovery["errors"], [])
        self.assertEqual(flow_log.pending_events(self.root, pipeline), [])
        rows, errors = flow_log.read_output_events(self.root, pipeline)
        self.assertFalse(errors)
        captured = [row for row in rows if row["event"] == "output.captured"]
        self.assertEqual({row["channel"] for row in captured}, {"stdout", "stderr"})
        for event in captured:
            text = (flow_log.log_dir(self.root, pipeline) / event["output_path"]).read_text(encoding="utf-8")
            self.assertNotIn("=secret", text)

    @unittest.skipUnless(os.environ.get("XC_FLOW_REAL_SMOKE") == "1", "真实入口冒烟需显式启用")
    def test_real_opencode_cli_and_tool_hook(self):
        import shutil
        workspace = HERE.parents[2]
        binary = shutil.which("opencode")
        self.assertIsNotNone(binary)
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "真实冒烟")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design",
               "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        command = [binary, "run", "--format", "json", "--auto",
                   "请使用 read 工具读取 xc/AGENTS.md，然后仅回复读取完成。"]
        process = subprocess.Popen(command, cwd=workspace, env={**os.environ, **ctx}, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        threads = flow_log.capture_process(ctx, process, self.root / "cli.log")
        try:
            code = process.wait(timeout=120)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise
        finally:
            for thread in threads:
                thread.join(10)
        self.assertEqual(code, 0)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertTrue(any(row.get("event") == "tool.started" and row.get("tool") == "read" for row in rows))
        output_rows, output_errors = flow_log.read_output_events(self.root, pipeline)
        self.assertFalse(output_errors)
        self.assertEqual({row.get("channel") for row in output_rows if row.get("event") == "output.captured"}, {"stdout", "stderr"})

    @unittest.skipUnless(os.environ.get("XC_FLOW_REAL_SMOKE") == "1", "真实入口冒烟需显式启用")
    def test_real_opencode_task_child_session(self):
        import shutil
        workspace = HERE.parents[2]
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "真实子任务冒烟")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design",
               "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        prompt = "必须调用 subagent 子代理，要求子代理使用 read 工具读取 xc/AGENTS.md，返回读取完成。不得修改文件。"
        process = subprocess.Popen([shutil.which("opencode"), "run", "--format", "json", "--auto", prompt],
                                   cwd=workspace, env={**os.environ, **ctx}, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        threads = flow_log.capture_process(ctx, process, self.root / "task.log")
        try:
            code = process.wait(timeout=180)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise
        finally:
            for thread in threads:
                thread.join(10)
        self.assertEqual(code, 0)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        links = [r for r in rows if r.get("event") == "task.session"]
        self.assertTrue(links, [(r.get("event"), r.get("tool")) for r in rows])
        child = links[0]
        self.assertTrue(any(r.get("session_id") == child["session_id"] and r.get("parent_task_id") == child["task_id"] for r in rows), rows)

    @unittest.skipUnless(os.environ.get("XC_FLOW_REAL_SMOKE") == "1", "真实入口冒烟需显式启用")
    def test_real_opencode_shell_output_capture(self):
        import shutil
        workspace = HERE.parents[2]
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "真实命令冒烟")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design",
               "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        prompt = "必须调用 shell 工具执行 python -c \"print('FLOW_CAPTURE_MARKER_9876')\"，执行后结束，不要改任何文件。"
        process = subprocess.Popen([shutil.which("opencode"), "run", "--format", "json", "--auto", prompt],
                                   cwd=workspace, env={**os.environ, **ctx}, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        threads = flow_log.capture_process(ctx, process, self.root / "command.log")
        try:
            code = process.wait(timeout=150)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise
        finally:
            for thread in threads:
                thread.join(10)
        self.assertEqual(code, 0)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        bash = [row for row in rows if row.get("event") == "tool.started" and row.get("tool") == "shell"]
        self.assertTrue(bash)
        self.assertTrue(any("FLOW_CAPTURE_MARKER_9876" in flow_log.read_task_output(self.root, pipeline, row["task_id"], "stdout") for row in bash))

    @unittest.skipUnless(os.environ.get("XC_FLOW_REAL_SMOKE") == "1", "真实入口冒烟需显式启用")
    def test_real_opencode_workflow_link(self):
        import shutil
        workspace = HERE.parents[2]
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "真实工作流冒烟")
        ctx = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "3-design",
               "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        prompt = ("必须调用 workflow 工具执行一个同步的最小工作流，background=false。"
                  "script 参数为：export const meta = { name: 'log_smoke', description: '日志验证' }; "
                  "return await agent('请只回复完成，不要修改任何文件'); 完成后回复。")
        process = subprocess.Popen([shutil.which("opencode"), "run", "--format", "json", "--auto", prompt],
                                   cwd=workspace, env={**os.environ, **ctx}, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        threads = flow_log.capture_process(ctx, process, self.root / "workflow.log")
        try:
            code = process.wait(timeout=180)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise
        finally:
            for thread in threads:
                thread.join(10)
        self.assertEqual(code, 0)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        links = [r for r in rows if r.get("event") == "workflow.started"]
        self.assertTrue(links, [(r.get("event"), r.get("tool"), r.get("message")) for r in rows])
        self.assertTrue(any(r.get("event") == "workflow.agent" and r.get("workflow_run_id") == links[0]["workflow_run_id"] for r in rows), rows)

    def test_workflow_hook_synchronizes_and_links_child_session(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        workspace = HERE.parents[2]
        with tempfile.TemporaryDirectory(dir=workspace / ".opencode-workflows/runs") as temp:
            run_id = "test_" + flow_log.new_id()
            workflow = workspace / ".opencode-workflows"
            run_path = workflow / "runs" / (run_id + ".json")
            journal_path = workflow / "journal" / (run_id + ".json")
            self.addCleanup(lambda: run_path.unlink(missing_ok=True))
            self.addCleanup(lambda: journal_path.unlink(missing_ok=True))
            run_path.write_text(json.dumps({"runId": run_id, "status": "completed", "agents": [{"id": run_id + ":0", "sessionId": "child", "status": "ok"}]}), encoding="utf-8")
            journal_path.write_text(json.dumps({"runId": run_id, "entries": {}}), encoding="utf-8")
            script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory: process.argv[2]});
await hook.toolBefore({sessionID:'p',callID:'c',tool:'workflow'},{args:{}});
await hook.toolAfter({sessionID:'p',callID:'c',tool:'workflow'},{output:JSON.stringify({runId:process.argv[3]})});
await hook.toolBefore({sessionID:'child',callID:'r',tool:'read'},{args:{filePath:'src/a'}});
"""
            env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                       XC_FLOW_STAGE_RUN_ID=stage, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
            proc = subprocess.run(["node", "--input-type=module", "-e", script, str(workspace / "plugins/index/flow-log/flow-log.js"), str(workspace), run_id], env=env, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            rows, errors = flow_log.read_combined_events(self.root, pipeline)
            self.assertFalse(errors)
            agent = next(row for row in rows if row["event"] == "workflow.agent")
            child = next(row for row in rows if row.get("external_call_id") == "r")
            self.assertEqual(child["parent_task_id"], agent["task_id"])

    def test_workflow_agent_projection_links_earlier_child_tool(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        workspace = HERE.parents[2]
        run_id = "test_" + flow_log.new_id()
        run_path = workspace / ".opencode-workflows/runs" / (run_id + ".json")
        journal_path = workspace / ".opencode-workflows/journal" / (run_id + ".json")
        self.addCleanup(lambda: run_path.unlink(missing_ok=True))
        self.addCleanup(lambda: journal_path.unlink(missing_ok=True))
        run_path.write_text(json.dumps({"runId": run_id, "status": "running", "agents": [{"id": run_id + ":0", "sessionId": "child", "status": "running"}]}), encoding="utf-8")
        journal_path.write_text(json.dumps({"runId": run_id, "entries": {}}), encoding="utf-8")
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'p',callID:'c',tool:'workflow'},{args:{}});
await hook.event({event:{type:'session.created',data:{sessionID:'child',parentID:'p'}}});
await hook.toolBefore({sessionID:'child',callID:'r',tool:'read'},{args:{filePath:'src/a'}});
await hook.toolAfter({sessionID:'p',callID:'c',tool:'workflow'},{output:JSON.stringify({runId:process.argv[3]})});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=stage, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(workspace / "plugins/index/flow-log/flow-log.js"), str(workspace), run_id], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        child = next(row for row in rows if row.get("external_call_id") == "r")
        agent = next(row for row in rows if row.get("event") == "workflow.agent")
        self.assertEqual(flow_log.summarize(self.root, pipeline)["tasks"][child["task_id"]]["parent_task_id"], agent["task_id"])

    def test_workflow_summary_uses_observed_agent_without_guessing(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.emit(self.root, pipeline, {"event": "agent.observed", "stage_run_id": stage,
                      "session_id": "child", "agent_name": "general"})
        flow_log.import_workflow(self.root, pipeline, stage, "run-1",
            {"runId": "run-1", "agents": [{"id": "run-1:0", "sessionId": "child", "label": "设计复核", "status": "ok"},
                                                {"id": "run-1:1", "sessionId": "other", "label": "未采集", "status": "ok"}]},
            {"runId": "run-1", "entries": {}})
        tasks = flow_log.summarize(self.root, pipeline)["tasks"]
        known = next(row for row in tasks.values() if row.get("name") == "设计复核")
        unknown = next(row for row in tasks.values() if row.get("name") == "未采集")
        self.assertEqual(known["agent_name"], "general")
        self.assertNotIn("agent_name", unknown)
        self.assertIn("设计复核 | general", flow_log.summary_markdown(self.root, pipeline))

    def test_workflow_phase_generates_wave_index(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.import_workflow(self.root, pipeline, stage, "run-1",
            {"runId": "run-1", "agents": [{"id": "run-1:0", "sessionId": "child", "label": "复核",
                                               "phase": "第一波", "startedAt": 1700000000123, "status": "ok"}]},
            {"runId": "run-1", "entries": {}})
        flow_log.project_stage(self.root, pipeline, stage)
        folder = flow_log.log_dir(self.root, pipeline) / "3-design" / stage
        wave = next(folder.glob("1700000000123_*/index.md"))
        text = wave.read_text(encoding="utf-8")
        self.assertIn("第一波", text)
        self.assertIn("复核", text)
        self.assertIn("child", text)
        self.assertIn("[日志]", text)

    def test_explicit_task_wave_is_linked_and_indexed(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "1-spec", "server")
        wave = flow_log.new_pipeline_id()
        flow_log.emit(self.root, pipeline, {"event": "wave.started", "stage_run_id": stage, "stage": "1-spec", "task_id": "origin", "session_id": "parent", "wave_id": wave, "name": "测试波次"})
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage, "stage": "1-spec", "session_id": "parent", "task_id": "task", "tool": "subagent", "wave_id": wave})
        flow_log.emit(self.root, pipeline, {"event": "task.session", "stage_run_id": stage, "stage": "1-spec", "session_id": "child", "task_id": "task", "wave_id": wave, "requested_agent_type": "general"})
        flow_log.emit(self.root, pipeline, {"event": "tool.started", "stage_run_id": stage, "stage": "1-spec", "session_id": "child", "agent_name": "general", "task_id": "child_task", "parent_task_id": "task", "tool": "read"})
        flow_log.project_stage(self.root, pipeline, stage)
        folder = flow_log.log_dir(self.root, pipeline) / "1-spec" / stage / wave
        index = (folder / "index.md").read_text(encoding="utf-8")
        self.assertIn("测试波次", index)
        self.assertIn("child", index)
        self.assertIn("[日志]", index)
        self.assertTrue(list((folder / "agents/general").glob("*_child.log")))

    def test_wave_cli_uses_context_and_rejects_missing_identity(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "1-spec", "server")
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "wave-start", "--module-dir", str(self.root), "--session-id", "parent"]
        env = {**os.environ, "XC_FLOW_PIPELINE_ID": pipeline, "XC_FLOW_STAGE_RUN_ID": stage,
               "XC_FLOW_STAGE": "1-spec", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": "task"}
        result = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        wave = result.stdout.strip()
        self.assertRegex(wave, r"^\d{13}_[0-9a-f]{6}$")
        end = subprocess.run([*cmd[:2], "wave-end", "--module-dir", str(self.root), "--session-id", "parent", "--wave-id", wave], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(end.returncode, 0, end.stderr)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual([r["event"] for r in rows if r["event"].startswith("wave.")], ["wave.started", "wave.finished"])

    def test_wave_cli_without_context_fails(self):
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "wave-start",
               "--module-dir", str(self.root)]
        env = {key: value for key, value in os.environ.items() if not key.startswith("XC_FLOW_")}
        result = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(result.returncode, 0)

    def test_plugin_wave_context_is_scoped_to_parent_session(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "1-spec", "server")
        wave = flow_log.new_pipeline_id()
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
const start={args:{command:'py -3 tool-common-flow-log.py wave-start'}};
await hook.toolBefore({sessionID:'parent',callID:'w',tool:'shell'},start);
if (!start.args.command.includes('--session-id parent')) throw Error('缺会话');
await hook.toolAfter({sessionID:'parent',callID:'w',tool:'shell'},{output:process.argv[3]});
await hook.toolBefore({sessionID:'parent',callID:'a',tool:'subagent'},{args:{agent:'general'}});
await hook.event({event:{type:'session.tool.success',data:{sessionID:'parent',id:'a',metadata:{sessionId:'child'}}}});
await hook.toolBefore({sessionID:'other',callID:'b',tool:'subagent'},{args:{agent:'general'}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=stage, XC_FLOW_STAGE="1-spec", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2]), wave], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        linked = next(row for row in rows if row.get("event") == "task.session" and row.get("session_id") == "child")
        other = next(row for row in rows if row.get("external_call_id") == "b")
        self.assertEqual(linked["wave_id"], wave)
        self.assertIsNone(other.get("wave_id"))

    def test_identity_reruns_and_parent(self):
        pipeline = flow_log.start_pipeline(self.root)
        a = flow_log.start_stage(self.root, pipeline, "1-spec", "shared")
        b = flow_log.start_stage(self.root, pipeline, "2-arch", "shared", inputs=[{"stage_run_id": a}])
        c = flow_log.start_stage(self.root, pipeline, "3-design", "client", inputs=[{"stage_run_id": b}])
        d = flow_log.start_stage(self.root, pipeline, "3-design", "client", inputs=[{"stage_run_id": b}], rerun_of=c)
        task = flow_log.start_task(self.root, pipeline, d, "client", "cmd", "demo")
        events, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        starts = [x for x in events if x["event"] == "stage.started"]
        self.assertEqual(starts[-1]["inputs"], [{"stage_run_id": b}])
        self.assertEqual(starts[-1]["rerun_of"], c)
        self.assertNotEqual(c, d)
        self.assertEqual(events[-1]["task_id"], task)

    def test_task_tracks_stage_and_lane_in_summary(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        task = flow_log.start_task(self.root, pipeline, stage, "client", "cmd", "测试")
        result = flow_log.summarize(self.root, pipeline)["tasks"][task]
        self.assertEqual(result["stage"], "3-design")
        self.assertEqual(result["lane"], "client")

    def test_task_rejects_other_pipeline_stage(self):
        first = flow_log.start_pipeline(self.root)
        second = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, first, "3-design", "server")
        with self.assertRaises(ValueError):
            flow_log.start_task(self.root, second, stage, "server", "cmd", "测试")

    def test_active_pipeline_state_write_is_atomic(self):
        pipeline = flow_log.active_pipeline(self.root)
        with patch.object(flow_log.os, "replace", side_effect=OSError("中断")):
            with self.assertRaises(OSError):
                flow_log.active_pipeline(self.root, fresh=True)
        self.assertEqual(flow_log.registered_pipeline(self.root), pipeline)

    def test_timer_projection_fallback_does_not_leak_to_new_pipeline(self):
        spec = importlib.util.spec_from_file_location("timer_pipeline_reset_test", HERE / "tool-common-pipeline-timer.py")
        timer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(timer)
        target = self.root / "xtemp/m"
        with patch.object(timer, "repo_root", return_value=self.root):
            flow_log.active_pipeline(target)
            timer.main(["start", "--module", "m", "--stage", "2", "--step", "old"])
            flow_log.active_pipeline(target, fresh=True)
            timer.main(["start", "--module", "m", "--stage", "3", "--step", "new"])
            data = timer.load(timer.timer_path("m"))
        self.assertNotIn("2/old", data.get("steps", {}))
        self.assertIn("3/new", data.get("steps", {}))

    def test_human_summary_displays_task_and_gaps(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        flow_log.start_task(self.root, pipeline, stage, "client", "cmd", "任务一")
        flow_log.emit(self.root, pipeline, {"event": "workflow.capture_gap", "capture_status": "unavailable", "message": "无运行ID"})
        report = flow_log.summary_markdown(self.root, pipeline)
        self.assertIn("任务一", report)
        self.assertIn("无运行ID", report)
        self.assertIn("3-design", report)

    def test_unknown_stage_task_rejected(self):
        pipeline = flow_log.start_pipeline(self.root)
        with self.assertRaises(ValueError):
            flow_log.start_task(self.root, pipeline, "unknown", "client", "cmd", "测试")

    def test_multi_process_serialization(self):
        pipeline = flow_log.start_pipeline(self.root)
        jobs = [multiprocessing.Process(target=writer, args=(str(self.root), pipeline, i)) for i in range(4)]
        for p in jobs: p.start()
        for p in jobs: p.join(); self.assertEqual(p.exitcode, 0)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(len(rows), 81)
        self.assertEqual([x["sequence"] for x in rows], list(range(1, 82)))

    def test_redaction_and_duplicate(self):
        pipeline = flow_log.start_pipeline(self.root)
        event = {"event_id": "once", "event": "test", "token": "secret", "message": "Authorization: Bearer xyz", "args": {"password": "secret"}}
        flow_log.emit(self.root, pipeline, event)
        flow_log.emit(self.root, pipeline, event)
        rows, _ = flow_log.read_events(self.root, pipeline)
        self.assertEqual(len(rows), 2)
        self.assertNotIn("secret", json.dumps(rows))
        self.assertNotIn("xyz", json.dumps(rows))

    def test_secret_plural_strings_are_not_treated_as_usage_counts(self):
        result = flow_log.redact({"access_tokens": "private", "tokens": 42, "token_usage": 5})
        self.assertEqual(result["access_tokens"], "[已脱敏]")
        self.assertEqual(result["tokens"], 42)
        self.assertEqual(result["token_usage"], 5)

    def test_failed_start_event_not_labeled_complete_stage(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "both")
        flow_log.emit(self.root, pipeline, {"event": "stage.failed", "stage_run_id": stage, "status": "failed"})
        summary = flow_log.summarize(self.root, pipeline)
        self.assertEqual(summary["stages"][stage]["status"], "failed")

    def test_stage_mark_does_not_imply_gate_pass(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "both")
        flow_log.emit(self.root, pipeline, {"event": "stage.marked", "stage_run_id": stage, "status": "passed"})
        summary = flow_log.summarize(self.root, pipeline)
        self.assertEqual(summary["stages"][stage]["status"], "running")
        self.assertEqual(summary["stages"][stage]["mark_status"], "passed")

    def test_phase_gate_event_records_result_without_overwriting_stage(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        runs = self.root / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.client.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": stage, "lane": "client"}), encoding="utf-8")
        flow_log.record_gate(self.root, "3-design", "client", "fail", [{"id": "check", "status": "fail", "report": "report.md"}], "gate.md")
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["event"], "gate.finished")
        self.assertEqual(rows[-1]["checks"][0]["id"], "check")
        self.assertEqual(flow_log.summarize(self.root, pipeline)["stages"][stage]["status"], "running")

    def test_secret_forms_are_removed(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.emit(self.root, pipeline, {"event": "test", "message": "--token abc123 --password=abc456 Authorization: Bearer abc789 https://host/?access_token=abc000"})
        rows, _ = flow_log.read_events(self.root, pipeline)
        for secret in ("abc123", "abc456", "abc789", "abc000"):
            self.assertNotIn(secret, json.dumps(rows))

    def test_task_completion_and_summary(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        task = flow_log.start_task(self.root, pipeline, stage, "client", "cmd", "测试")
        flow_log.finish_task(self.root, pipeline, stage, task, "failed", duration_ms=7)
        summary = flow_log.summarize(self.root, pipeline)
        self.assertEqual(summary["tasks"][task]["status"], "failed")
        self.assertEqual(summary["tasks"][task]["duration_ms"], 7)

    def test_tool_unknown_finish_does_not_override_real_status(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.emit(self.root, pipeline, {"event": "tool.result", "task_id": "t", "status": "failed"})
        flow_log.emit(self.root, pipeline, {"event": "tool.finished", "task_id": "t", "status": "unknown", "duration_ms": 15})
        task = flow_log.summarize(self.root, pipeline)["tasks"]["t"]
        self.assertEqual(task["status"], "failed")
        self.assertEqual(task["duration_ms"], 15)

    def test_workflow_status_does_not_downgrade_completed_task(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "workflow", "test")
        flow_log.finish_task(self.root, pipeline, stage, task, "passed")
        flow_log.emit(self.root, pipeline, {"event": "task.session", "task_id": task, "status": "running"})
        self.assertEqual(flow_log.summarize(self.root, pipeline)["tasks"][task]["status"], "passed")

    def test_invalid_pipeline_does_not_create_log(self):
        with self.assertRaises(ValueError):
            flow_log.active_pipeline(self.root, "../escape")
        self.assertFalse((self.root.parent / "escape").exists())

    def test_mismatched_stage_context_does_not_override_log_attribution(self):
        spec = importlib.util.spec_from_file_location("timer_env_mismatch", HERE / "tool-common-pipeline-timer.py")
        timer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(timer)
        target = self.root / "xtemp/m"
        pipeline = flow_log.start_pipeline(target)
        stage = flow_log.start_stage(target, pipeline, "4-code", "server")
        runs = target / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "4-code.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": stage, "lane": "server"}), encoding="utf-8")
        env = {"XC_FLOW_MODULE_DIR": str(target), "XC_FLOW_PIPELINE_ID": pipeline,
               "XC_FLOW_STAGE_RUN_ID": "stale", "XC_FLOW_STAGE": "3-design", "XC_FLOW_LANE": "server"}
        with patch.object(timer, "repo_root", return_value=self.root), patch.dict(os.environ, env, clear=True):
            timer.main(["start", "--module", "m", "--stage", "4", "--step", "unit"])
        rows, errors = flow_log.read_events(target, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["stage_run_id"], stage)

    def test_history_and_capture_gaps_are_visible(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.emit(self.root, pipeline, {"event": "repair.recorded", "name": "修复"})
        flow_log.emit(self.root, pipeline, {"event": "workflow.capture_gap", "capture_status": "unavailable"})
        summary = flow_log.summarize(self.root, pipeline)
        self.assertEqual(summary["repairs"][0]["name"], "修复")
        self.assertEqual(len(summary["capture_gaps"]), 1)

    def test_stage_input_hashes_reflect_actual_files(self):
        pipeline = flow_log.start_pipeline(self.root)
        input_file = self.root / "input.md"
        input_file.write_text("一", encoding="utf-8")
        a = flow_log.snapshot_files([input_file])
        first = flow_log.start_stage(self.root, pipeline, "3-design", "client", inputs=a)
        input_file.write_text("二", encoding="utf-8")
        second_inputs = flow_log.snapshot_files([input_file])
        second = flow_log.start_stage(self.root, pipeline, "3-design", "client", inputs=second_inputs, rerun_of=first)
        rows, _ = flow_log.read_events(self.root, pipeline)
        starts = [r for r in rows if r["event"] == "stage.started"]
        self.assertNotEqual(starts[-2]["inputs"][0]["sha256"], starts[-1]["inputs"][0]["sha256"])
        self.assertEqual(starts[-1]["rerun_of"], first)
        self.assertNotEqual(first, second)

    def test_stage_finish_missing_is_unknown(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "both")
        result = flow_log.summarize(self.root, pipeline)
        self.assertEqual(result["stages"][stage]["status"], "running")
        self.assertNotIn("passed", result["stages"][stage]["status"])

    def test_list_pipelines_reports_corruption(self):
        first = flow_log.start_pipeline(self.root)
        second = flow_log.start_pipeline(self.root)
        path = flow_log.log_dir(self.root, second) / "events.jsonl"
        with path.open("ab") as fh:
            fh.write(b"broken")
        listing = flow_log.list_pipelines(self.root)
        self.assertEqual({row["pipeline_id"] for row in listing}, {first, second})
        self.assertTrue(next(row for row in listing if row["pipeline_id"] == second)["errors"])

    def test_log_reader_detects_duplicate_sequence(self):
        pipeline = flow_log.start_pipeline(self.root)
        path = flow_log.log_dir(self.root, pipeline) / "events.jsonl"
        with path.open("ab") as fh:
            fh.write(json.dumps({"sequence": 1, "event_id": "other", "event": "test"}).encode() + b"\n")
        _, errors = flow_log.read_events(self.root, pipeline)
        self.assertTrue(errors)
        with self.assertRaises(ValueError):
            flow_log.emit(self.root, pipeline, {"event": "test"})

    def test_workflow_journal_import_requires_explicit_run_and_is_idempotent(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        run = {"runId": "run-1", "status": "completed", "agents": [{"id": "run-1:0", "label": "核验", "status": "ok", "sessionId": "s1", "durationMs": 123}]}
        journal = {"runId": "run-1", "entries": {"run-1:0": {"label": "核验", "sessionId": "s1", "attempt": 1, "result": "敏感正文"}}}
        flow_log.import_workflow(self.root, pipeline, stage, "run-1", run, journal)
        flow_log.import_workflow(self.root, pipeline, stage, "run-1", run, journal)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        imported = [row for row in rows if row["event"] == "workflow.agent"]
        self.assertEqual(len(imported), 1)
        self.assertEqual(imported[0]["session_id"], "s1")
        self.assertNotIn("敏感正文", json.dumps(rows, ensure_ascii=False))
        with self.assertRaises(ValueError):
            flow_log.import_workflow(self.root, pipeline, stage, "run-wrong", run, journal)

    def test_workflow_import_reads_log_a_bounded_number_of_times(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        run = {"runId": "run-1", "status": "completed", "agents": [
            {"id": "run-1:%d" % i, "status": "ok", "sessionId": "s%d" % i} for i in range(40)]}
        journal = {"runId": "run-1", "entries": {}}
        with patch.object(flow_log, "read_events", wraps=flow_log.read_events) as reads:
            flow_log.import_workflow(self.root, pipeline, stage, "run-1", run, journal)
            self.assertLessEqual(reads.call_count, 2)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(len([r for r in rows if r["event"] == "workflow.agent"]), 40)
        self.assertTrue(any(r.get("event") == "workflow.status" and r.get("status") == "completed" for r in rows))
        flow_log.import_workflow(self.root, pipeline, stage, "run-1", run, journal)
        self.assertEqual(flow_log.read_events(self.root, pipeline)[0], rows)

    def test_event_batch_rejects_conflicts_without_partial_append(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.emit(self.root, pipeline, {"event": "test", "event_id": "same", "value": 1})
        with self.assertRaises(ValueError):
            flow_log.emit_many(self.root, pipeline, [
                {"event": "test", "event_id": "new", "value": 2},
                {"event": "test", "event_id": "same", "value": 3}])
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertFalse(any(row.get("event_id") == "new" for row in rows))

    def test_incremental_index_avoids_repeated_full_event_scan(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.emit(self.root, pipeline, {"event": "test", "event_id": "indexed1"})
        with patch.object(flow_log, "read_events", side_effect=AssertionError("不应扫描完整日志")):
            flow_log.emit(self.root, pipeline, {"event": "test", "event_id": "indexed2"})
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["event_id"], "indexed2")

    def test_batch_redaction_runs_before_event_lock(self):
        pipeline = flow_log.start_pipeline(self.root)
        original = flow_log.redact
        acquired = False
        original_locked = flow_log.locked

        @contextlib.contextmanager
        def tracked(path, timeout=None):
            nonlocal acquired
            with original_locked(path, timeout=timeout):
                acquired = path.name == ".events.lock"
                try:
                    yield
                finally:
                    acquired = False

        def checked(value, key=""):
            if isinstance(value, dict) and value.get("event") == "test":
                self.assertFalse(acquired, "事件脱敏不应占用写入锁")
            return original(value, key)

        with patch.object(flow_log, "locked", side_effect=tracked), patch.object(flow_log, "redact", side_effect=checked):
            flow_log.emit_many(self.root, pipeline, [{"event": "test", "event_id": "prepared"}])
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["event_id"], "prepared")

    def test_batch_indexes_new_records_without_rescanning(self):
        pipeline = flow_log.start_pipeline(self.root)
        with patch.object(flow_log, "_sync_event_index", wraps=flow_log._sync_event_index) as sync:
            flow_log.emit_many(self.root, pipeline, [
                {"event": "test", "event_id": "index_a"},
                {"event": "test", "event_id": "index_b"},
            ])
            self.assertEqual(sync.call_count, 1)
        flow_log.emit(self.root, pipeline, {"event": "test", "event_id": "index_a"})
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual([row["event_id"] for row in rows[-2:]], ["index_a", "index_b"])

    def test_index_commit_failure_after_append_is_replayed_once(self):
        pipeline = flow_log.start_pipeline(self.root)
        event = {"event": "test", "event_id": "after_append"}
        original = flow_log._index_tail
        calls = 0

        def fail_after_append(path, offset):
            nonlocal calls
            calls += 1
            if calls == 3:
                raise OSError("模拟追加后索引更新失败")
            return original(path, offset)

        with patch.object(flow_log, "_index_tail", side_effect=fail_after_append):
            with self.assertRaises(OSError):
                flow_log.emit(self.root, pipeline, event)
        flow_log.emit(self.root, pipeline, event)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(sum(row.get("event_id") == "after_append" for row in rows), 1)


    def test_recovery_batches_spooled_events_without_repeated_scan(self):
        pipeline = flow_log.start_pipeline(self.root)
        for i in range(12):
            flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "pending%d" % i})
        with patch.object(flow_log, "emit_many", wraps=flow_log.emit_many) as writes:
            result = flow_log.recover_events(self.root, pipeline)
        self.assertEqual(result, {"recovered": 12, "errors": []})
        self.assertEqual(writes.call_count, 1)

    def test_index_recovers_unindexed_append_and_rejects_corrupt_tail(self):
        pipeline = flow_log.start_pipeline(self.root)
        path = flow_log.log_dir(self.root, pipeline) / "events.jsonl"
        external = {"event": "test", "event_id": "external", "sequence": 2}
        with path.open("ab") as stream:
            stream.write((json.dumps(external) + "\n").encode("utf-8"))
        flow_log.emit(self.root, pipeline, {"event": "test", "event_id": "after"})
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual([row["event_id"] for row in rows[-2:]], ["external", "after"])
        with path.open("ab") as stream:
            stream.write(b"broken")
        with self.assertRaises(ValueError):
            flow_log.emit(self.root, pipeline, {"event": "test"})

    def test_large_unindexed_stream_is_spooled_without_synchronous_rebuild(self):
        pipeline = "legacy"
        folder = flow_log.log_dir(self.root, pipeline)
        folder.mkdir(parents=True)
        row = {"event": "test", "event_id": "old", "sequence": 1, "data": "x" * (5 * 1024 * 1024)}
        (folder / "events.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
        self.assertFalse(flow_log.safe_emit(self.root, pipeline, {"event": "test", "event_id": "new"}))
        self.assertFalse((flow_log._internal_dir(folder) / ".events-index.sqlite3").exists())
        self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 1)

    def test_large_stale_index_defers_rebuild_until_recovery(self):
        pipeline = flow_log.start_pipeline(self.root)
        folder = flow_log.log_dir(self.root, pipeline)
        path = folder / "events.jsonl"
        row = {"event": "test", "event_id": "external", "sequence": 2, "data": "x" * (5 * 1024 * 1024)}
        with path.open("ab") as stream:
            stream.write((json.dumps(row) + "\n").encode("utf-8"))
        with patch.object(flow_log, "_sync_event_index", side_effect=AssertionError("不应同步重建索引")) as sync:
            self.assertFalse(flow_log.safe_emit(self.root, pipeline, {"event": "test", "event_id": "new"}))
            sync.assert_not_called()
        self.assertEqual(flow_log.recover_events(self.root, pipeline, rebuild_index=True)["recovered"], 1)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual([row["event_id"] for row in rows[-2:]], ["external", "new"])

    def test_spool_fsync_does_not_hold_pending_lock(self):
        import threading
        pipeline = flow_log.start_pipeline(self.root)
        syncing, release = threading.Event(), threading.Event()
        errors = []

        def slow_sync(fd):
            syncing.set()
            release.wait(5)

        def spool():
            try:
                flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "slow"})
            except Exception as exc:
                errors.append(exc)

        with patch.object(flow_log.os, "fsync", side_effect=slow_sync):
            worker = threading.Thread(target=spool)
            worker.start()
            try:
                self.assertTrue(syncing.wait(2))
                with flow_log.locked(flow_log.pending_dir(self.root, pipeline) / ".pending.lock", timeout=0.2):
                    pass
            finally:
                release.set()
                worker.join()
        self.assertFalse(errors)
        self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 1)

    def test_recovery_cli_rebuilds_large_missing_index(self):
        pipeline = "legacy"
        folder = flow_log.log_dir(self.root, pipeline)
        folder.mkdir(parents=True)
        row = {"event": "test", "event_id": "old", "sequence": 1, "data": "x" * (5 * 1024 * 1024)}
        (folder / "events.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
        flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "pending"})
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "recover",
               "--module-dir", str(self.root), "--pipeline-id", pipeline]
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual([row["event_id"] for row in rows], ["old", "pending"])
        self.assertEqual(flow_log.pending_events(self.root, pipeline), [])

    def test_sqlite_failure_is_reported_as_log_io_error(self):
        import sqlite3
        pipeline = flow_log.start_pipeline(self.root)
        with patch.object(flow_log.sqlite3, "connect", side_effect=sqlite3.OperationalError("index failure")):
            with self.assertRaises(OSError):
                flow_log.emit(self.root, pipeline, {"event": "test"})

    def test_successful_batch_recovers_pending_in_background_cli(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "pending1"})
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit-batch", "--module-dir", str(self.root), "--pipeline-id", pipeline, "--stdin"]
        result = subprocess.run(cmd, input=json.dumps({"events": [{"event": "test", "event_id": "new"}]}), capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(flow_log.pending_events(self.root, pipeline), [])

    def test_empty_pending_directory_does_not_compete_for_recovery_lock(self):
        pipeline = flow_log.start_pipeline(self.root)
        pending = flow_log.pending_dir(self.root, pipeline)
        pending.mkdir(parents=True)
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit-batch",
               "--module-dir", str(self.root), "--pipeline-id", pipeline, "--stdin"]
        with flow_log.locked(pending / ".recovery.lock"):
            result = subprocess.run(cmd, input=json.dumps({"events": [{"event": "test", "event_id": "empty-pending"}]}),
                                    capture_output=True, text=True, encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("日志暂存恢复延后", result.stderr)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertTrue(any(row.get("event_id") == "empty-pending" for row in rows))

    def test_deferred_batch_does_not_wait_for_recovery_lock(self):
        pipeline = flow_log.start_pipeline(self.root)
        flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "pending-deferred"})
        pending = flow_log.pending_dir(self.root, pipeline)
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit-batch",
               "--module-dir", str(self.root), "--pipeline-id", pipeline, "--stdin", "--defer-recovery"]
        with flow_log.locked(pending / ".recovery.lock"):
            result = subprocess.run(cmd, input=json.dumps({"events": [{"event": "test", "event_id": "new-deferred"}]}),
                                    capture_output=True, text=True, encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["recovery_needed"])
        self.assertNotIn("日志暂存恢复延后", result.stderr)
        self.assertNotIn("日志锁等待超时", result.stderr)
        self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 1)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(sum(row.get("event_id") == "pending-deferred" for row in rows), 1)

    def test_batch_reports_pending_beyond_recovery_limit(self):
        pipeline = flow_log.start_pipeline(self.root)
        for i in range(101):
            flow_log.spool_event(self.root, pipeline, {"event": "test", "event_id": "backlog%d" % i})
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit-batch", "--module-dir", str(self.root), "--pipeline-id", pipeline, "--stdin"]
        result = subprocess.run(cmd, input=json.dumps({"events": [{"event": "test", "event_id": "new"}]}),
                                capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("日志暂存恢复延后", result.stderr)
        self.assertEqual(len(flow_log.pending_events(self.root, pipeline)), 1)
        self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 1)

    def test_batch_lock_timeout_spools_and_recovers(self):
        import threading
        import time
        pipeline = flow_log.start_pipeline(self.root)
        acquired = threading.Event()
        release = threading.Event()

        def hold():
            with flow_log.locked(flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".events.lock"):
                acquired.set()
                release.wait(10)

        thread = threading.Thread(target=hold)
        thread.start()
        self.addCleanup(lambda: (release.set(), thread.join()))
        self.assertTrue(acquired.wait(2))
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit-batch",
               "--module-dir", str(self.root), "--pipeline-id", pipeline, "--stdin"]
        start = time.monotonic()
        result = subprocess.run(cmd, input=json.dumps({"events": [{"event": "test", "event_id": "batch_locked"}]}),
                                capture_output=True, text=True, encoding="utf-8", timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLess(time.monotonic() - start, 4)
        self.assertEqual(len(flow_log.pending_events(self.root, pipeline)), 1)
        release.set()
        thread.join()
        self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 1)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(sum(row.get("event_id") == "batch_locked" for row in rows), 1)

    def test_diagnostics_measure_lock_timeout_spool_and_recovery(self):
        import threading
        pipeline = flow_log.start_pipeline(self.root)
        acquired, release = threading.Event(), threading.Event()

        def hold():
            with flow_log.locked(flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".events.lock"):
                acquired.set()
                release.wait(5)

        worker = threading.Thread(target=hold)
        worker.start()
        self.addCleanup(lambda: (release.set(), worker.join()))
        self.assertTrue(acquired.wait(2))
        with patch.dict(os.environ, {"XC_FLOW_LOG_DIAGNOSTICS": "1", "XC_FLOW_STAGE": "2-arch"}):
            self.assertFalse(flow_log.safe_emit(self.root, pipeline, {"event": "test", "event_id": "diag"}))
            release.set()
            worker.join()
            self.assertEqual(flow_log.recover_events(self.root, pipeline)["recovered"], 1)
        report = flow_log.diagnostics_summary(self.root, pipeline)
        self.assertEqual(report["errors"], [])
        self.assertGreaterEqual(report["metrics"]["lock.events.timeout"]["max_wait_ms"], 400)
        self.assertEqual(report["metrics"]["spool.ok"]["count"], 1)
        self.assertEqual(report["metrics"]["recovery.ok"]["recovered"], 1)
        self.assertEqual(report["metrics"]["recovery.ok"]["remaining"], 0)
        self.assertEqual(report["metrics"]["safe_emit.spooled"]["count"], 1)
        self.assertEqual(report["stages"]["2-arch"]["safe_emit.spooled"]["count"], 1)
        self.assertTrue(all("diag" not in path.read_text(encoding="utf-8") for path in
                            (flow_log.log_dir(self.root, pipeline) / "diagnostics").glob("*.jsonl")))

    def test_diagnostics_failure_does_not_change_logging(self):
        pipeline = flow_log.start_pipeline(self.root)
        with patch.dict(os.environ, {"XC_FLOW_LOG_DIAGNOSTICS": "1"}), \
             patch.object(flow_log, "_write_diagnostic", side_effect=OSError("模拟故障")):
            self.assertTrue(flow_log.safe_emit(self.root, pipeline, {"event": "test", "event_id": "safe"}))
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["event_id"], "safe")

    def test_diagnostics_default_off_and_cli_reports_missing(self):
        pipeline = flow_log.start_pipeline(self.root)
        with patch.dict(os.environ, {"XC_FLOW_LOG_DIAGNOSTICS": "0"}):
            flow_log.safe_emit(self.root, pipeline, {"event": "test"})
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "diagnostics",
               "--module-dir", str(self.root), "--pipeline-id", pipeline]
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["files"], 0)

    def test_diagnostics_separates_concurrent_processes(self):
        pipeline = flow_log.start_pipeline(self.root)
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit-batch",
               "--module-dir", str(self.root), "--pipeline-id", pipeline, "--stdin"]
        env = dict(os.environ, XC_FLOW_LOG_DIAGNOSTICS="1")
        processes = [subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, encoding="utf-8", env=env) for _ in range(4)]
        for index, process in enumerate(processes):
            stdout, stderr = process.communicate(json.dumps({"events": [{"event": "test", "event_id": "p%d" % index,
                                                                            "stage": "3-design"}]}), timeout=15)
            self.assertEqual(process.returncode, 0, stdout + stderr)
        report = flow_log.diagnostics_summary(self.root, pipeline)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["metrics"]["emit.ok"]["count"], 4)
        self.assertEqual(report["stages"]["3-design"]["emit.ok"]["count"], 4)
        self.assertGreaterEqual(report["files"], 4)

    def test_plugin_reports_queue_delay_without_recording_event_contents(self):
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        pipeline = flow_log.start_pipeline(self.root)
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'c',tool:'read'},{args:{filePath:'private-fixture'}});
await new Promise(resolve=>setTimeout(resolve,1000));
"""
        env = dict(os.environ, XC_FLOW_LOG_DIAGNOSTICS="1", XC_FLOW_MODULE_DIR=str(self.root),
                   XC_FLOW_PIPELINE_ID=pipeline, XC_FLOW_STAGE_RUN_ID="stage", XC_FLOW_STAGE="2-arch", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])],
                              env=env, capture_output=True, text=True, encoding="utf-8", timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = flow_log.diagnostics_summary(self.root, pipeline)
        self.assertEqual(report["stages"]["2-arch"]["queue.observed"]["count"], 1)
        for path in (flow_log.log_dir(self.root, pipeline) / "diagnostics").glob("*.jsonl"):
            self.assertNotIn("private-fixture", path.read_text(encoding="utf-8"))

    @unittest.skipUnless(os.name == "nt", "仅验证 Windows PowerShell")
    def test_powershell_utf8_command_reads_chinese_file(self):
        fixture = self.root / "中文.txt"
        fixture.write_text("中文标点：测试内容\n", encoding="utf-8")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook=await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
const out={args:{command:`Get-Content -LiteralPath '${process.argv[3]}' -Raw`}};
await hook.toolBefore({sessionID:'s',callID:'c',tool:'shell'},out);
console.log(JSON.stringify(out.args.command));
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2]), str(fixture)], capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        command = json.loads(proc.stdout)
        result = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("中文标点：测试内容", result.stdout.decode("utf-8"))

    @unittest.skipUnless(os.name == "nt", "仅验证 Windows PowerShell")
    def test_powershell_utf8_directory_output(self):
        fixture = self.root / "中文阶段.md"
        fixture.write_text("内容", encoding="utf-8")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook=await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
const out={args:{command:`Get-ChildItem -LiteralPath '${process.argv[3]}' | Select-Object -ExpandProperty Name`}};
await hook.toolBefore({sessionID:'s',callID:'c',tool:'shell'},out);
console.log(JSON.stringify(out.args.command));
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2]), str(self.root)], capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = subprocess.run(["powershell", "-NoProfile", "-Command", json.loads(proc.stdout)], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("中文阶段.md", result.stdout.decode("utf-8"))

    def test_workflow_sync_does_not_block_event_loop_or_repeat_completed_run(self):
        workspace = self.root / "workspace"
        script_dir = workspace / "xc/tools/common"
        script_dir.mkdir(parents=True)
        runner = script_dir / "tool-common-flow-log.py"
        marker = self.root / "sync-count.txt"
        runner.write_text(
            "import pathlib,sys,time\n"
            "if sys.argv[1] == 'sync-workflow':\n"
            " time.sleep(1.5)\n"
            " with pathlib.Path(%r).open('a',encoding='utf-8') as f: f.write('1\\n')\n" % str(marker),
            encoding="utf-8")
        runs = workspace / ".opencode-workflows/runs"
        runs.mkdir(parents=True)
        (runs / "run-1.json").write_text(json.dumps({"runId": "run-1", "status": "completed", "agents": []}), encoding="utf-8")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'c',tool:'workflow'},{args:{}});
const start = Date.now();
await hook.toolAfter({sessionID:'s',callID:'c',tool:'workflow'},{output:'{"runId":"run-1"}'});
console.log(Date.now()-start);
await new Promise(resolve => setTimeout(resolve, 4500));
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID="pipeline",
                   XC_FLOW_STAGE_RUN_ID="stage", XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(workspace)],
                              env=env, capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertLess(int(proc.stdout.strip()), 1000)
        self.assertEqual(marker.read_text(encoding="utf-8").splitlines(), ["1"])

    def test_workflow_import_is_linked_to_existing_workflow_task(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        flow_log.emit(self.root, pipeline, {"event": "workflow.started", "stage_run_id": stage,
            "workflow_run_id": "run-1", "task_id": "parent", "lane": "client"})
        run = {"runId": "run-1", "agents": [{"id": "run-1:0", "status": "failed", "error": "failed"}]}
        journal = {"runId": "run-1", "entries": {}}
        flow_log.import_workflow(self.root, pipeline, stage, "run-1", run, journal)
        rows, _ = flow_log.read_events(self.root, pipeline)
        imported = next(row for row in rows if row["event"] == "workflow.agent")
        self.assertEqual(imported["parent_task_id"], "parent")
        self.assertEqual(imported["lane"], "client")
        self.assertEqual(imported["stage"], "3-design")

    def test_workflow_show_imports_only_explicit_linked_run(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        flow_log.emit(self.root, pipeline, {"event": "workflow.started", "stage_run_id": stage,
            "workflow_run_id": "run-1", "task_id": "parent", "lane": "client"})
        workflow_root = self.root / ".opencode-workflows"
        for directory in ("runs", "journal"):
            (workflow_root / directory).mkdir(parents=True)
        (workflow_root / "runs/run-1.json").write_text(json.dumps({"runId": "run-1", "status": "completed", "agents": [{"id": "run-1:0", "status": "ok"}]}), encoding="utf-8")
        (workflow_root / "journal/run-1.json").write_text(json.dumps({"runId": "run-1", "entries": {}}), encoding="utf-8")
        flow_log.sync_workflow(self.root, pipeline, "run-1", workflow_root)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(len([r for r in rows if r["event"] == "workflow.agent"]), 1)
        with self.assertRaises(ValueError):
            flow_log.sync_workflow(self.root, pipeline, "run-unlinked", workflow_root)

    def test_sync_workflow_uses_observation_link_without_scanning_event_log(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        flow_log.write_observations(self.root, pipeline, [{"event": "workflow.started", "event_id": "obs-link",
            "stage_run_id": stage, "workflow_run_id": "run-obs", "task_id": "parent", "lane": "client"}])
        workflow_root = self.root / ".opencode-workflows"
        for directory in ("runs", "journal"):
            (workflow_root / directory).mkdir(parents=True)
        (workflow_root / "runs/run-obs.json").write_text(json.dumps({"runId": "run-obs", "status": "completed", "agents": [{"id": "run-obs:0", "status": "ok"}]}), encoding="utf-8")
        (workflow_root / "journal/run-obs.json").write_text(json.dumps({"runId": "run-obs", "entries": {}}), encoding="utf-8")
        flow_log.sync_workflow(self.root, pipeline, "run-obs", workflow_root)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(len([row for row in rows if row["event"] == "workflow.agent"]), 1)

    def test_sync_linked_workflows_reports_missing(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        flow_log.emit(self.root, pipeline, {"event": "workflow.started", "stage_run_id": stage,
            "workflow_run_id": "run-missing", "task_id": "parent"})
        errors = flow_log.sync_linked_workflows(self.root, pipeline, self.root / "workflows")
        self.assertEqual(len(errors), 1)
        self.assertIn("run-missing", errors[0])

    def test_sync_workflow_cli_waits_when_run_file_is_absent(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.emit(self.root, pipeline, {"event": "workflow.started", "stage_run_id": stage,
            "workflow_run_id": "run-mx7lsk0l", "task_id": "parent"})
        workflow_root = self.root / "workflows"
        (workflow_root / "runs").mkdir(parents=True)
        cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "sync-workflow",
               "--module-dir", str(self.root), "--pipeline-id", pipeline,
               "--workflow-run-id", "run-mx7lsk0l", "--workflow-root", str(workflow_root)]
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("No such file", result.stderr)

    def test_workflow_running_attempts_do_not_erase_retry_evidence(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        journal = {"runId": "run-1", "entries": {}}
        run = {"runId": "run-1", "agents": [{"id": "run-1:0", "status": "running", "attempt": 1}]}
        flow_log.import_workflow(self.root, pipeline, stage, "run-1", run, journal)
        run["agents"][0]["attempt"] = 2
        flow_log.import_workflow(self.root, pipeline, stage, "run-1", run, journal)
        rows, _ = flow_log.read_events(self.root, pipeline)
        self.assertEqual([r["attempt"] for r in rows if r["event"] == "workflow.agent"], [1, 2])

    def test_workflow_attempt_errors_are_linked_redacted_and_idempotent(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        run = {"runId": "run-1", "agents": [{"id": "run-1:0", "label": "单元", "status": "running", "attempt": 2}]}
        journal = {"runId": "run-1", "entries": {"run-1:0": {"executions": [
            {"executionId": "run-1:0:1", "attempt": 1, "status": "failed", "sessionId": "s1",
             "durationMs": 123, "error": "Failed to execute statement password=secret123"}
        ]}}}
        flow_log.import_workflow(self.root, pipeline, stage, "run-1", run, journal)
        flow_log.import_workflow(self.root, pipeline, stage, "run-1", run, journal)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        attempts = [r for r in rows if r["event"] == "workflow.attempt"]
        self.assertEqual(len(attempts), 1)
        self.assertEqual(attempts[0]["attempt"], 1)
        self.assertEqual(attempts[0]["session_id"], "s1")
        self.assertIn("Failed to execute statement", attempts[0]["error"])
        self.assertNotIn("secret123", json.dumps(attempts))

    def test_session_error_hook_captures_only_safe_diagnostic_fields(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory: process.argv[2]});
await hook.event({event:{type:'session.execution.failed',data:{sessionID:'s1',error:{type:'UnknownError',message:'Failed to execute statement password=secret123',status:500}}}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])],
                              env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        error = next(r for r in rows if r.get("event") == "session.error")
        self.assertEqual(error["session_id"], "s1")
        self.assertEqual(error["error"]["data"]["statusCode"], 500)
        self.assertIn("Failed to execute statement", error["error"]["data"]["message"])
        self.assertNotIn("PRIVATE", json.dumps(error))
        self.assertNotIn("secret123", json.dumps(error))

    def test_step_failed_event_preserves_model_and_message_identity(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory: process.argv[2]});
await hook.event({event:{type:'session.step.started',data:{sessionID:'s1',assistantMessageID:'msg-1',agent:'build',model:{id:'model',providerID:'provider'},started:Date.now()}}});
await hook.event({event:{type:'session.step.failed',data:{sessionID:'s1',assistantMessageID:'msg-1',error:{type:'UnknownError',message:'Failed to execute statement',status:500}}}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])],
                              env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        error = next(r for r in rows if r.get("event") == "llm.finished")
        self.assertEqual((error["session_id"], error["message_id"]), ("s1", "msg-1"))
        self.assertEqual((error["provider_id"], error["model_id"]), ("provider", "model"))
        self.assertEqual(error["status"], "failed")
        self.assertNotIn("PRIVATE", json.dumps(error))

    def test_llm_step_events_capture_timing_and_tokens_without_content(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory:process.argv[2]});
const start={sessionID:'s1',assistantMessageID:'m1',agent:'build',model:{id:'m',providerID:'p'},started:Date.now()};
const finish={sessionID:'s1',assistantMessageID:'m1',finish:'stop',tokens:{input:7,output:3,reasoning:1,cache:{read:6,write:0}},text:'PRIVATE_TEXT'};
const evt=(type,data)=>({type,data});
await hook.event({event:evt('session.step.started',start)});
await hook.event({event:evt('session.step.started',start)});
await hook.event({event:evt('session.step.ended',finish)});
await hook.event({event:evt('session.step.ended',finish)});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])],
                              env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        steps = [r for r in rows if r.get("event") in ("llm.started", "llm.finished")]
        self.assertEqual([r["event"] for r in steps], ["llm.started", "llm.finished"])
        self.assertEqual(steps[-1]["input_tokens"], 7)
        self.assertEqual(steps[-1]["cache_read_tokens"], 6)
        self.assertEqual((steps[-1]["provider_id"], steps[-1]["model_id"]), ("p", "m"))
        self.assertGreaterEqual(steps[-1]["duration_ms"], 0)
        self.assertNotIn("PRIVATE_TEXT", json.dumps(steps))

    def test_llm_finish_without_start_is_marked_unavailable(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory:process.argv[2]});
await hook.event({event:{type:'session.step.ended',data:{sessionID:'s1',assistantMessageID:'m2',finish:'stop'}}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])],
                              env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        event = next(r for r in rows if r.get("event") == "llm.finished")
        self.assertEqual(event["duration_source"], "unavailable")
        self.assertIsNone(event["duration_ms"])

    def test_redact_quoted_values_and_url_userinfo(self):
        text = 'password="two words" --token "three words" https://user:abc@host/path'
        result = flow_log.redact(text)
        for secret in ("two", "words", "three", "abc"):
            self.assertNotIn(secret, result)

    def test_timer_records_event_with_explicit_context(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        spec = importlib.util.spec_from_file_location("timer_log_test", HERE / "tool-common-pipeline-timer.py")
        timer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(timer)
        env = {"XC_FLOW_PIPELINE_ID": pipeline, "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_LANE": "client",
               "XC_FLOW_MODULE_DIR": str(self.root / "xtemp/m"), "XC_FLOW_STAGE": "3-design"}
        with patch.object(timer, "repo_root", return_value=self.root), patch.dict(os.environ, env):
            self.assertEqual(timer.main(["start", "--module", "m", "--stage", "3", "--step", "unit"]), 0)
            self.assertEqual(timer.main(["end", "--module", "m", "--stage", "3", "--step", "unit"]), 0)
        rows, errors = flow_log.read_events(self.root / "xtemp/m", pipeline)
        self.assertFalse(errors)
        self.assertEqual([r["event"] for r in rows], ["timing.start", "timing.end"])
        self.assertEqual(rows[-1]["stage_run_id"], stage)
        self.assertEqual(rows[-1]["step"], "unit")

    def test_legacy_stage_start_joins_existing_pipeline(self):
        spec = importlib.util.spec_from_file_location("stage_run_auto_test", HERE / "tool-common-stage-run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        args = SimpleNamespace(stage="1-spec", lane="server", module_dir=str(self.root), module="")
        with patch.object(module, "module_dir", return_value=self.root), patch.object(module, "profile_lanes", return_value={"server": True}), patch.dict(os.environ, {}, clear=True):
            self.assertEqual(module.start(args), 0)
            first = json.loads((self.root / "runtime/stage_runs/1-spec.start.json").read_text(encoding="utf-8"))
            args.stage = "2-arch"
            self.assertEqual(module.start(args), 0)
            second = json.loads((self.root / "runtime/stage_runs/2-arch.start.json").read_text(encoding="utf-8"))
        self.assertTrue(first.get("pipeline_id"))
        self.assertEqual(first["pipeline_id"], second["pipeline_id"])

    def test_stage_failure_without_lane_does_not_claim_server(self):
        server = {"run_id": "s", "pipeline_id": "p", "lane": "server"}
        client = {"run_id": "c", "pipeline_id": "p", "lane": "client"}
        runs = self.root / "runtime/stage_runs"
        runs.mkdir(parents=True)
        for name, rec in (("3-design.start.json", server), ("3-design.client.start.json", client)):
            (runs / name).write_text(json.dumps(rec), encoding="utf-8")
        self.assertEqual(flow_log.stage_context(self.root, "3-design"), {})
        self.assertEqual(flow_log.stage_context(self.root, "3-design", "client")["stage_run_id"], "c")

    def test_client_gate_uses_shared_start_when_no_client_start(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "both")
        runs = self.root / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": stage, "lane": "both"}), encoding="utf-8")
        flow_log.record_gate(self.root, "3-design", "client", "fail", [], "gate.md")
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["event"], "gate.finished")
        self.assertEqual(rows[-1]["stage_run_id"], stage)
        self.assertEqual(rows[-1]["lane"], "client")

    def test_find_pipeline_by_explicit_stage_run(self):
        first = flow_log.start_pipeline(self.root)
        old = flow_log.start_stage(self.root, first, "3-design", "server")
        second = flow_log.active_pipeline(self.root, fresh=True)
        flow_log.start_stage(self.root, second, "3-design", "server")
        self.assertEqual(flow_log.pipeline_for_stage_run(self.root, "3-design", old), first)
        self.assertEqual(flow_log.pipeline_for_stage_run(self.root, "3-design", "missing"), "")

    def test_missing_log_directory_is_not_reported_as_empty_run(self):
        with self.assertRaises(FileNotFoundError):
            flow_log.read_events(self.root, "missing")

    def test_fresh_first_stage_starts_new_pipeline(self):
        spec = importlib.util.spec_from_file_location("stage_run_new_test", HERE / "tool-common-stage-run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        args = SimpleNamespace(stage="1-spec", lane="server", module_dir=str(self.root), module="")
        with patch.object(module, "module_dir", return_value=self.root), patch.object(module, "profile_lanes", return_value={"server": True}), patch.dict(os.environ, {}, clear=True):
            module.start(args)
            first = json.loads((self.root / "runtime/stage_runs/1-spec.start.json").read_text(encoding="utf-8"))
            module.start(args)
            second = json.loads((self.root / "runtime/stage_runs/1-spec.start.json").read_text(encoding="utf-8"))
        self.assertNotEqual(first["pipeline_id"], second["pipeline_id"])

    def test_stage_start_from_explicit_context_ignores_unrelated_environment(self):
        spec = importlib.util.spec_from_file_location("stage_run_environment_test", HERE / "tool-common-stage-run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        args = SimpleNamespace(stage="1-spec", lane="server", module_dir=str(self.root), module="")
        env = {"XC_FLOW_PIPELINE_ID": "foreign", "XC_FLOW_MODULE_DIR": str(self.root / "other")}
        with patch.object(module, "module_dir", return_value=self.root), patch.object(module, "profile_lanes", return_value={"server": True}), patch.dict(os.environ, env, clear=True):
            module.start(args)
        first = json.loads((self.root / "runtime/stage_runs/1-spec.start.json").read_text(encoding="utf-8"))
        self.assertNotEqual(first["pipeline_id"], "foreign")

    def test_rework_does_not_mix_foreign_pipeline(self):
        spec = importlib.util.spec_from_file_location("rework_log_test", HERE / "tool-common-rework-event.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module_dir = self.root / "xtemp/m"
        pipeline = flow_log.active_pipeline(module_dir)
        stage = flow_log.start_stage(module_dir, pipeline, "3-design", "server")
        runs = module_dir / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": stage, "lane": "server"}), encoding="utf-8")
        env = {"XC_FLOW_PIPELINE_ID": "other", "XC_FLOW_MODULE_DIR": str(self.root / "other")}
        with patch.object(module, "repo_root", return_value=self.root), patch.dict(os.environ, env, clear=True), patch.object(sys, "argv", ["rework", "--module", "m", "--stage", "3", "--kind", "patch", "--name", "修复"]):
            self.assertEqual(module.main(), 0)
        rows, _ = flow_log.read_events(module_dir, pipeline)
        self.assertEqual(rows[-1]["event"], "repair.recorded")
        self.assertEqual(rows[-1]["stage_run_id"], stage)

    def test_rework_with_unknown_lane_is_not_lost(self):
        spec = importlib.util.spec_from_file_location("rework_unknown_test", HERE / "tool-common-rework-event.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module_dir = self.root / "xtemp/m"
        pipeline = flow_log.active_pipeline(module_dir)
        server = flow_log.start_stage(module_dir, pipeline, "3-design", "server")
        client = flow_log.start_stage(module_dir, pipeline, "3-design", "client")
        runs = module_dir / "runtime/stage_runs"
        runs.mkdir(parents=True)
        for name, sid, lane in (("3-design.start.json", server, "server"), ("3-design.client.start.json", client, "client")):
            (runs / name).write_text(json.dumps({"pipeline_id": pipeline, "run_id": sid, "lane": lane}), encoding="utf-8")
        with patch.object(module, "repo_root", return_value=self.root), patch.dict(os.environ, {}, clear=True), patch.object(sys, "argv", ["rework", "--module", "m", "--stage", "3", "--kind", "patch", "--name", "修复"]):
            self.assertEqual(module.main(), 0)
        rows, _ = flow_log.read_events(module_dir, pipeline)
        self.assertEqual(rows[-1]["event"], "repair.recorded")
        self.assertIsNone(rows[-1]["stage_run_id"])

    def test_rework_detect_uses_common_writer_and_preserves_old_view(self):
        target = self.root / "module"
        pipeline = flow_log.active_pipeline(target)
        stage = flow_log.start_stage(target, pipeline, "1-spec", "server")
        runs = target / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "1-spec.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": stage, "lane": "server"}), encoding="utf-8")
        path = target / "1-spec/a.md"
        path.parent.mkdir()
        path.write_text("旧", encoding="utf-8")
        script = HERE / "tool-common-rework-detect.py"
        subprocess.run([sys.executable, str(script), "--module-dir", str(target), "--write-baseline"], check=True, capture_output=True)
        path.write_text("新", encoding="utf-8")
        subprocess.run([sys.executable, str(script), "--module-dir", str(target)], check=True, capture_output=True)
        rows, errors = flow_log.read_events(target, pipeline)
        self.assertFalse(errors)
        self.assertEqual([r["event"] for r in rows].count("repair.recorded"), 1)
        legacy = (target / "runtime/rework_events.jsonl").read_text(encoding="utf-8")
        self.assertIn("artifact changed: 1-spec/a.md", legacy)

    def test_rework_rebuilds_projection_after_interrupted_write(self):
        target = self.root / "module"
        pipeline = flow_log.active_pipeline(target)
        stage = flow_log.start_stage(target, pipeline, "3-design", "server")
        runs = target / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": stage, "lane": "server"}), encoding="utf-8")
        row = {"ts": 10, "stage": "3", "run_id": stage, "kind": "gate", "owner": "x", "name": "修复"}
        with patch.object(flow_log, "_write_rework_projection", side_effect=OSError("中断")):
            with self.assertRaises(OSError):
                flow_log.append_rework(target, row, limit=1)
        rows, errors = flow_log.read_events(target, pipeline)
        self.assertFalse(errors)
        self.assertEqual(len([r for r in rows if r["event"] == "repair.recorded"]), 1)
        with self.assertRaises(ValueError):
            flow_log.append_rework(target, row, limit=1)
        projection = (target / "runtime/rework_events.jsonl").read_text(encoding="utf-8")
        self.assertEqual(len(projection.splitlines()), 1)

    def test_missing_projection_does_not_bypass_rework_limit(self):
        target = self.root / "module"
        pipeline = flow_log.active_pipeline(target)
        stage = flow_log.start_stage(target, pipeline, "3-design", "server")
        runs = target / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": stage, "lane": "server"}), encoding="utf-8")
        row = {"ts": 10, "stage": "3", "run_id": stage, "kind": "gate", "owner": "x", "name": "修复"}
        flow_log.append_rework(target, row, limit=1)
        (target / "runtime/rework_events.jsonl").unlink()
        with self.assertRaises(ValueError):
            flow_log.append_rework(target, row, limit=1)
        projection = (target / "runtime/rework_events.jsonl").read_text(encoding="utf-8")
        self.assertEqual(len(projection.splitlines()), 1)

    def test_rework_unassociated_event_is_not_falsely_attached(self):
        target = self.root / "module"
        flow_log.append_rework(target, {"stage": "2", "kind": "patch", "name": "历史"})
        self.assertTrue((target / "runtime/rework_events.jsonl").is_file())
        self.assertFalse((target / "runtime/logs").exists())
        self.assertFalse(flow_log._logs_root(target).exists())

    def test_rework_history_preserves_order_across_pipelines(self):
        target = self.root / "module"
        first = flow_log.active_pipeline(target)
        flow_log.append_rework(target, {"stage": "2", "kind": "patch", "name": "先"}, context={"pipeline_id": first})
        second = flow_log.active_pipeline(target, fresh=True)
        flow_log.append_rework(target, {"stage": "2", "kind": "patch", "name": "后"}, context={"pipeline_id": second})
        names = [json.loads(line)["name"] for line in (target / "runtime/rework_events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(names, ["先", "后"])

    def test_existing_rework_history_migrated_once(self):
        target = self.root / "module"
        path = target / "runtime/rework_events.jsonl"
        path.parent.mkdir(parents=True)
        original = [{"stage": "2", "kind": "patch", "name": "旧一"}, {"stage": "3", "kind": "patch", "name": "旧二"}]
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in original), encoding="utf-8")
        flow_log.active_pipeline(target)
        flow_log.append_rework(target, {"stage": "3", "kind": "patch", "name": "新"})
        flow_log.append_rework(target, {"stage": "3", "kind": "patch", "name": "新二"})
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([row["name"] for row in rows], ["旧一", "旧二", "新", "新二"])
        events, errors = flow_log.read_events(target, "unassociated")
        self.assertFalse(errors)
        self.assertEqual(len([row for row in events if row["event"] == "repair.legacy"]), 2)

    def test_cleanup_log_reset_allows_old_projection_to_migrate_once(self):
        target = self.root / "module"
        first = flow_log.active_pipeline(target)
        flow_log.append_rework(target, {"stage": "2", "kind": "patch", "name": "旧"}, context={"pipeline_id": first})
        import shutil
        shutil.rmtree(flow_log._logs_root(target))
        flow_log.active_pipeline(target)
        flow_log.append_rework(target, {"stage": "2", "kind": "patch", "name": "新"})
        rows = [json.loads(line) for line in (target / "runtime/rework_events.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([row["name"] for row in rows], ["旧", "新"])

    def test_concurrent_rework_limit_is_atomic(self):
        target = self.root / "module"
        flow_log.active_pipeline(target)
        queue = multiprocessing.Queue()
        jobs = [multiprocessing.Process(target=rework_writer, args=(str(target), queue)) for _ in range(3)]
        for job in jobs: job.start()
        for job in jobs: job.join(); self.assertEqual(job.exitcode, 0)
        self.assertEqual(sorted(queue.get(timeout=5) for _ in jobs), ["limited", "limited", "ok"])
        rows, errors = flow_log.read_events(target, "unassociated")
        self.assertFalse(errors)
        self.assertEqual(len([r for r in rows if r["event"] == "repair.recorded"]), 1)

    def test_concurrent_across_runs_limit_is_atomic(self):
        target = self.root / "module"
        flow_log.active_pipeline(target)
        queue = multiprocessing.Queue()
        jobs = [multiprocessing.Process(target=across_runs_rework_writer, args=(str(target), "r%d" % index, queue))
                for index in range(4)]
        for job in jobs: job.start()
        for job in jobs: job.join(); self.assertEqual(job.exitcode, 0)
        results = sorted(queue.get(timeout=5) for _ in jobs)
        self.assertEqual(results, ["limited", "limited", "ok", "ok"])
        rows, errors = flow_log.read_events(target, "unassociated")
        self.assertFalse(errors)
        gates = [r for r in rows if r["event"] == "repair.recorded" and r.get("kind") == "gate"]
        self.assertEqual(len(gates), 2)

    def test_across_runs_counts_ignore_run_id_only_same_owner(self):
        target = self.root / "module"
        flow_log.append_rework(target, {"stage": "3", "run_id": "a", "kind": "gate", "owner": "o"}, limit=2, across_runs=True)
        flow_log.append_rework(target, {"stage": "3", "run_id": "b", "kind": "gate", "owner": "o"}, limit=2, across_runs=True)
        with self.assertRaises(ValueError):
            flow_log.append_rework(target, {"stage": "3", "run_id": "c", "kind": "gate", "owner": "o"}, limit=2, across_runs=True)
        flow_log.append_rework(target, {"stage": "3", "run_id": "d", "kind": "gate", "owner": "other"}, limit=2, across_runs=True)

    def test_default_rework_limit_stays_per_run(self):
        target = self.root / "module"
        flow_log.append_rework(target, {"stage": "3", "run_id": "a", "kind": "gate", "owner": "o"}, limit=1)
        flow_log.append_rework(target, {"stage": "3", "run_id": "b", "kind": "gate", "owner": "o"}, limit=1)
        with self.assertRaises(ValueError):
            flow_log.append_rework(target, {"stage": "3", "run_id": "a", "kind": "gate", "owner": "o"}, limit=1)

    def test_launch_context_uses_lane_record_and_refuses_wrong_lane(self):
        pipeline = flow_log.start_pipeline(self.root)
        server = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        runs = self.root / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.start.json").write_text(json.dumps({"run_id": server, "pipeline_id": pipeline, "lane": "server"}), encoding="utf-8")
        self.assertEqual(flow_log.launch_context(self.root, "3-design", "client", "cmd", "client"), {})
        ctx = flow_log.launch_context(self.root, "3-design", "server", "cmd", "server")
        self.assertEqual(ctx["XC_FLOW_STAGE_RUN_ID"], server)
        self.assertEqual(ctx["XC_FLOW_LANE"], "server")
        flow_log.finish_launch(ctx, "passed", 7)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["status"], "passed")
        self.assertEqual(rows[-1]["duration_ms"], 7)

    def test_shared_arch_context_accepts_single_server_stage(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "server")
        runs = self.root / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "2-arch.start.json").write_text(json.dumps({"run_id": stage, "pipeline_id": pipeline, "lane": "server"}), encoding="utf-8")
        ctx = flow_log.launch_context(self.root, "2-arch", "shared", "cmd", "proto")
        self.assertEqual(ctx["XC_FLOW_STAGE_RUN_ID"], stage)
        self.assertEqual(ctx["XC_FLOW_LANE"], "shared")

    def test_corrupt_tail_is_reported_and_write_rejected(self):
        pipeline = flow_log.start_pipeline(self.root)
        path = flow_log.log_dir(self.root, pipeline) / "events.jsonl"
        with path.open("ab") as f: f.write(b'{"broken":')
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertEqual(len(rows), 1)
        self.assertTrue(errors)
        with self.assertRaises(ValueError):
            flow_log.emit(self.root, pipeline, {"event": "test"})

    def test_reject_path_escape(self):
        with self.assertRaises(ValueError):
            flow_log.emit(self.root, "../outside", {"event": "test"})

    def test_stage_adapter_explicit_pipeline_and_rerun(self):
        spec = importlib.util.spec_from_file_location("stage_run_test", HERE / "tool-common-stage-run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        args = SimpleNamespace(stage="3-design", lane="client", module_dir=str(self.root), module="",
                               pipeline_id="chain", log_inputs='[{"stage_run_id":"upstream"}]', rerun_of="prior")
        with patch.object(module, "module_dir", return_value=self.root), patch.object(module, "profile_lanes", return_value={"client": True, "server": True}):
            self.assertEqual(module.start(args), 0)
            self.assertEqual(module.start(args), 0)
        rows, errors = flow_log.read_events(self.root, "chain")
        self.assertFalse(errors)
        starts = [r for r in rows if r["event"] == "stage.started"]
        self.assertEqual(len(starts), 2)
        self.assertNotEqual(starts[0]["stage_run_id"], starts[1]["stage_run_id"])
        self.assertEqual(starts[1]["inputs"], [{"stage_run_id": "upstream"}])
        self.assertEqual(starts[1]["rerun_of"], "prior")

    def test_automatic_lineage_uses_exact_lane_and_hash(self):
        spec = importlib.util.spec_from_file_location("stage_auto_lineage_test", HERE / "tool-common-stage-run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        args = SimpleNamespace(stage="3-design", lane="server", module_dir=str(self.root), module="")
        pipeline = flow_log.active_pipeline(self.root)
        upstream_server = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        upstream_client = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        (self.root / "3-design/server").mkdir(parents=True)
        (self.root / "3-design/client").mkdir(parents=True)
        server_file = self.root / "3-design/server/dd_a.md"
        client_file = self.root / "3-design/client/M-client-ui.md"
        server_file.write_text("服务端", encoding="utf-8")
        client_file.write_text("客户端", encoding="utf-8")
        import stage_snapshot
        server_snap = stage_snapshot.snapshot(self.root, "3-design", "server")
        client_snap = stage_snapshot.snapshot(self.root, "3-design", "client")
        for run, lane, snap in ((upstream_server, "server", server_snap), (upstream_client, "client", client_snap)):
            flow_log.emit(self.root, pipeline, {"event": "stage.marked", "stage": "3-design", "lane": lane,
                                               "stage_run_id": run, "status": "passed", "artifacts_snapshot": snap["artifacts"]})
        args.stage, args.lane = "4-code", "both"
        with patch.object(module, "module_dir", return_value=self.root), patch.object(module, "profile_lanes", return_value={"client": True, "server": True}), patch.dict(os.environ, {}, clear=True):
            self.assertEqual(module.start(args), 0)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        start = next(r for r in reversed(rows) if r["event"] == "stage.started")
        inputs = start["inputs"]
        by_path = {x["path"]: x for x in inputs["files"]}
        self.assertEqual(by_path["3-design/server/dd_a.md"]["stage_run_id"], upstream_server)
        self.assertEqual(by_path["3-design/client/M-client-ui.md"]["stage_run_id"], upstream_client)
        self.assertEqual(by_path["3-design/server/dd_a.md"]["sha256"], stage_snapshot.content_hash(server_file))

    def test_lineage_does_not_claim_changed_artifact_or_other_lane(self):
        import stage_snapshot
        pipeline = flow_log.active_pipeline(self.root)
        server = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        path = self.root / "3-design/server/dd_a.md"
        path.parent.mkdir(parents=True)
        path.write_text("原内容", encoding="utf-8")
        snap = stage_snapshot.snapshot(self.root, "3-design", "server")
        flow_log.emit(self.root, pipeline, {"event": "stage.marked", "stage": "3-design", "lane": "server",
                                          "stage_run_id": server, "status": "passed", "artifacts_snapshot": snap["artifacts"]})
        path.write_text("被修改", encoding="utf-8")
        inputs, reruns = flow_log.collect_stage_lineage(self.root, pipeline, "4-code", "server")
        item = next(x for x in inputs["files"] if x["path"] == "3-design/server/dd_a.md")
        self.assertEqual(item["stage_run_id"], "unknown")
        self.assertNotEqual(item["sha256"], snap["artifacts"]["files"][0]["sha256"])

    def test_automatic_rerun_tracks_each_lane_separately(self):
        spec = importlib.util.spec_from_file_location("stage_lane_lineage", HERE / "tool-common-stage-run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        pipeline = flow_log.active_pipeline(self.root)
        server = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        client = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        args = SimpleNamespace(stage="3-design", lane="both", module_dir=str(self.root), module="")
        with patch.object(module, "module_dir", return_value=self.root), patch.object(module, "profile_lanes", return_value={"client": True, "server": True}), patch.dict(os.environ, {}, clear=True):
            module.start(args)
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["rerun_by_lane"], {"server": server, "client": client})
        self.assertNotIn("rerun_of", rows[-1])

    def test_rerun_ambiguous_history_is_not_guessed(self):
        pipeline = flow_log.active_pipeline(self.root)
        flow_log.start_stage(self.root, pipeline, "3-design", "server")
        flow_log.start_stage(self.root, pipeline, "3-design", "server")
        _, prior = flow_log.collect_stage_lineage(self.root, pipeline, "3-design", "server")
        self.assertEqual(prior, {})

    def test_rerun_uses_explicit_current_stage_record_after_multiple_runs(self):
        spec = importlib.util.spec_from_file_location("stage_current_lineage", HERE / "tool-common-stage-run.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        pipeline = flow_log.active_pipeline(self.root)
        flow_log.start_stage(self.root, pipeline, "3-design", "server")
        current = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        runs = self.root / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": current, "lane": "server"}), encoding="utf-8")
        args = SimpleNamespace(stage="3-design", lane="server", module_dir=str(self.root), module="")
        with patch.object(module, "module_dir", return_value=self.root), patch.object(module, "profile_lanes", return_value={"server": True}), patch.dict(os.environ, {}, clear=True):
            module.start(args)
        rows, _ = flow_log.read_events(self.root, pipeline)
        self.assertEqual(rows[-1]["rerun_of"], current)

    def test_auto_lineage_skips_future_stage_snapshots(self):
        import stage_snapshot
        pipeline = flow_log.active_pipeline(self.root)
        upstream = flow_log.start_stage(self.root, pipeline, "2-arch", "both")
        downstream = flow_log.start_stage(self.root, pipeline, "4-code", "server")
        path = self.root / "2-arch/hld_flow.md"
        path.parent.mkdir(parents=True)
        path.write_text("共享输入", encoding="utf-8")
        files = [{"path": "2-arch/hld_flow.md", "sha256": stage_snapshot.content_hash(path)}]
        for stage, sid in (("2-arch", upstream), ("4-code", downstream)):
            flow_log.emit(self.root, pipeline, {"event": "stage.marked", "stage": stage, "lane": "server", "stage_run_id": sid,
                                               "status": "passed", "artifacts_snapshot": {"files": files}})
        inputs, _ = flow_log.collect_stage_lineage(self.root, pipeline, "3-design", "server")
        item = next(x for x in inputs["files"] if x["path"] == "2-arch/hld_flow.md")
        self.assertEqual(item["stage_run_id"], upstream)

    def test_auto_lineage_uses_content_snapshot_without_claiming_read(self):
        pipeline = flow_log.active_pipeline(self.root)
        path = self.root / "2-arch/hld_flow.md"
        path.parent.mkdir(parents=True)
        path.write_text("开工时内容", encoding="utf-8")
        inputs, _ = flow_log.collect_stage_lineage(self.root, pipeline, "3-design", "server")
        item = next(x for x in inputs["files"] if x["path"] == "2-arch/hld_flow.md")
        self.assertEqual(item["sha256"], __import__("hashlib").sha256(path.read_bytes()).hexdigest())
        self.assertEqual(item["stage_run_id"], "unknown")
        self.assertIn("实际读取", inputs["scope"])

    def test_output_filter_removes_multiline_private_key(self):
        import io
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "测试")
        context = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
                   "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "2-arch", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        data = b"begin\n-----BEGIN PRIVATE KEY-----\nsensitive-private-body\n-----END PRIVATE KEY-----\ndone\n"
        flow_log.capture_stream(context, io.BytesIO(data), "stdout")
        output = flow_log.read_task_output(self.root, pipeline, task, "stdout")
        self.assertIn("begin", output)
        self.assertIn("done", output)
        self.assertNotIn("sensitive-private-body", output)
        rows, _ = flow_log.read_events(self.root, pipeline)
        self.assertEqual(rows[-1]["capture_status"], "partial")

    def test_oversize_private_key_header_does_not_leak_following_lines(self):
        import io
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "2-arch", "server")
        task = flow_log.start_task(self.root, pipeline, stage, "server", "cli", "测试")
        context = {"XC_FLOW_MODULE_DIR": str(self.root), "XC_FLOW_PIPELINE_ID": pipeline,
                   "XC_FLOW_STAGE_RUN_ID": stage, "XC_FLOW_STAGE": "2-arch", "XC_FLOW_LANE": "server", "XC_FLOW_TASK_ID": task}
        data = b"-----BEGIN PRIVATE KEY-----" + b"a" * (1024 * 1024) + "\nprivate-body\n-----END PRIVATE KEY-----\n完成\n".encode()
        flow_log.capture_stream(context, io.BytesIO(data), "stdout")
        output = flow_log.read_task_output(self.root, pipeline, task, "stdout")
        self.assertNotIn("private-body", output)
        self.assertIn("完成", output)

    def test_tool_event_adapter_records_path_and_duration(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory: process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'c',tool:'read'},{args:{filePath:'docs/a.md',offset:2}});
await hook.toolAfter({sessionID:'s',callID:'c',tool:'read'},{output:'ok',metadata:{truncated:false}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="client")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])],
                              env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["request"]["filePath"], "docs/a.md")
        self.assertEqual(rows[-1]["request"]["offset"], 2)
        self.assertEqual(rows[-1]["lane"], "client")
        self.assertGreaterEqual(rows[-1]["duration_ms"], 0)

    def test_plugin_does_not_block_on_locked_log_and_flushes_in_order(self):
        import threading
        import time
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
const start = Date.now();
await hook.toolBefore({sessionID:'s',callID:'c',tool:'read'},{args:{filePath:'src/a'}});
await hook.toolAfter({sessionID:'s',callID:'c',tool:'read'},{output:'ok'});
console.log(Date.now()-start);
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=stage, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        acquired = threading.Event()
        def hold_lock():
            with flow_log.locked(flow_log._internal_dir(flow_log.log_dir(self.root, pipeline)) / ".events.lock"):
                acquired.set()
                time.sleep(4)
        thread = threading.Thread(target=hold_lock)
        thread.start()
        self.assertTrue(acquired.wait(2))
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])],
                              env=env, capture_output=True, text=True, encoding="utf-8", timeout=30)
        thread.join()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertLess(int(proc.stdout.strip()), 1500, "日志写锁不应阻塞工具钩子")
        deadline = time.monotonic() + 6
        while flow_log.pending_events(self.root, pipeline) and time.monotonic() < deadline:
            time.sleep(0.1)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(flow_log.pending_events(self.root, pipeline), [])
        self.assertEqual([row["event"] for row in rows[-2:]], ["tool.started", "tool.finished"])

    def test_batch_failure_falls_back_without_losing_event_ids(self):
        spec = importlib.util.spec_from_file_location("batch_log_test", HERE / "tool-common-flow-log.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        data = json.dumps({"events": [{"event": "test"}, {"event": "test", "event_id": "fixed"}]})
        with patch.object(sys, "argv", ["tool", "emit-batch", "--module-dir", str(self.root), "--pipeline-id", "p", "--data", data]), \
             patch.object(flow_log, "emit_many", side_effect=OSError("暂时不可写")), \
             patch.object(flow_log, "spool_event", wraps=flow_log.spool_event) as fallback:
            self.assertEqual(module.main(), 0)
        self.assertEqual(fallback.call_count, 2)
        self.assertTrue(fallback.call_args_list[0].args[2]["event_id"])
        self.assertEqual(fallback.call_args_list[1].args[2]["event_id"], "fixed")

    def test_tool_event_adapter_handles_chinese_quotes_under_gbk(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'c',tool:'shell'},{args:{command:'echo 中文"测试"'}});
await hook.toolAfter({sessionID:'s',callID:'c',tool:'shell'},{output:'中文输出',metadata:{truncated:false}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server",
                   PYTHONIOENCODING="gbk", PYTHONUTF8="0")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])],
                              env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("统一日志采集失败", proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        started = next(row for row in rows if row.get("event") == "tool.started")
        self.assertEqual(started["request"]["command"], 'echo 中文"测试"')
        self.assertIn("中文输出", flow_log.read_task_output(self.root, pipeline, started["task_id"], "stdout"))

    def test_plugin_reports_missing_tool_start_without_inventing_it(self):
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
await hook.event({event:{type:'session.tool.failed',data:{sessionID:'s',id:'c',error:{type:'QuestionRejected',message:'failed'}}}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=stage, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])],
                              env=env, capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertTrue(any(row.get("event") == "tool.capture_gap" and row.get("capture_status") == "unavailable" for row in rows))
        self.assertFalse(any(row.get("event") == "tool.started" for row in rows))

    def test_bash_output_hook_stores_redacted_command_output(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'c',tool:'shell'},{args:{command:'example'}});
await hook.toolAfter({sessionID:'s',callID:'c',tool:'shell'},{output:'运行成功\\npassword=pass123\\n'});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_output_events(self.root, pipeline)
        self.assertFalse(errors)
        capture = next(row for row in rows if row.get("event") == "output.captured")
        text = flow_log.read_task_output(self.root, pipeline, capture["task_id"], "stdout")
        self.assertIn("运行成功", text)
        self.assertNotIn("pass123", text)

    def test_tool_adapter_updates_child_context_after_verified_stage_start(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        new_sid = flow_log.start_stage(self.root, pipeline, "4-code", "client")
        runs = self.root / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "4-code.client.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": new_sid, "lane": "client"}), encoding="utf-8")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory: process.argv[2]});
await hook.event({event:{type:'session.created',data:{sessionID:'child',parentID:'parent'}}});
await hook.toolBefore({sessionID:'parent',callID:'one',tool:'shell'},{args:{command:'py -3 tool-common-stage-run.py start --stage 4-code --lane client'}});
await hook.toolAfter({sessionID:'parent',callID:'one',tool:'shell'},{output:'OK stage-run start stage=4-code run=' + process.argv[3]});
await hook.toolBefore({sessionID:'child',callID:'two',tool:'read'},{args:{filePath:'src/example.ts'}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="client")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2]), new_sid],
                              env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        child = next(row for row in rows if row.get("external_call_id") == "two" and row["event"] == "tool.started")
        self.assertEqual(child["stage_run_id"], new_sid)
        self.assertEqual(child["stage"], "4-code")

    def test_stage_run_id_uses_timestamp_and_plugin_accepts_it(self):
        pipeline = flow_log.start_pipeline(self.root)
        old_stage = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        stage = flow_log.start_stage(self.root, pipeline, "4-code", "server")
        self.assertRegex(stage, r"^\d{13}_[0-9a-f]{6}$")
        runs = self.root / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "4-code.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": stage, "lane": "server"}), encoding="utf-8")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'a',tool:'shell'},{args:{command:'py -3 tool-common-stage-run.py start --stage 4-code --lane server'}});
await hook.toolAfter({sessionID:'s',callID:'a',tool:'shell'},{output:'OK stage-run start stage=4-code run=' + process.argv[3]});
await hook.toolBefore({sessionID:'s',callID:'b',tool:'read'},{args:{filePath:'x'}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=old_stage, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2]), stage], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        read = next(row for row in rows if row.get("external_call_id") == "b")
        self.assertEqual(read["stage_run_id"], stage)

    def test_main_session_can_start_new_pipeline_after_previous(self):
        workspace = HERE.parents[2]
        tmp = tempfile.TemporaryDirectory(dir=workspace / "xtemp")
        self.addCleanup(tmp.cleanup)
        target = Path(tmp.name)
        old = flow_log.start_pipeline(target)
        sid = flow_log.start_stage(target, old, "4-code", "server")
        new = flow_log.start_pipeline(target)
        new_sid = flow_log.start_stage(target, new, "1-spec", "server")
        runs = target / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "1-spec.start.json").write_text(json.dumps({"pipeline_id": new, "run_id": new_sid, "lane": "server"}), encoding="utf-8")
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'main',callID:'s',tool:'shell'},{args:{command:'py -3 tool-common-stage-run.py start --stage 1-spec --module-dir "' + process.argv[3] + '"'}});
await hook.toolAfter({sessionID:'main',callID:'s',tool:'shell'},{output:'OK stage-run start stage=1-spec run=' + process.argv[4]});
await hook.toolBefore({sessionID:'main',callID:'r',tool:'read'},{args:{filePath:'docs/a'}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(target), XC_FLOW_PIPELINE_ID=old,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="4-code", XC_FLOW_LANE="server", XC_FLOW_TASK_ID="old_task")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(workspace / "plugins/index/flow-log/flow-log.js"), str(workspace), str(target), new_sid], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(target, new)
        self.assertFalse(errors)
        read_event = next(row for row in rows if row.get("external_call_id") == "r" and row["event"] == "tool.started")
        self.assertIsNone(read_event.get("parent_task_id"))

    def test_stage_start_records_observed_tool_begin_without_prior_context(self):
        workspace = HERE.parents[2]
        tmp = tempfile.TemporaryDirectory(dir=workspace / "xtemp")
        self.addCleanup(tmp.cleanup)
        target = Path(tmp.name)
        pipeline = flow_log.start_pipeline(target)
        stage = flow_log.start_stage(target, pipeline, "1-spec", "server")
        runs = target / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "1-spec.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": stage, "lane": "server"}), encoding="utf-8")
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'c',tool:'shell'},{args:{command:'py -3 tool-common-stage-run.py start --stage 1-spec --module-dir "' + process.argv[3] + '"'}});
await hook.event({event:{type:'session.tool.success',data:{sessionID:'s',id:'c'}}});
await hook.toolAfter({sessionID:'s',callID:'c',tool:'shell'},{output:'OK stage-run start stage=1-spec run=' + process.argv[4]});
"""
        env = {key: value for key, value in os.environ.items() if not key.startswith("XC_FLOW_")}
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(workspace / "plugins/index/flow-log/flow-log.js"), str(workspace), str(target), stage], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(target, pipeline)
        self.assertFalse(errors)
        calls = [row for row in rows if row.get("external_call_id") == "c"]
        self.assertEqual({row["event"] for row in calls}, {"tool.started", "tool.finished", "tool.result"})
        self.assertTrue(next(row for row in calls if row["event"] == "tool.started").get("observed_time"))
        self.assertFalse(any(row.get("code") == "TASK_START_MISSING" for row in flow_log.audit_links(target, pipeline)))

    def test_tool_error_event_is_recorded_without_after_hook(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory: process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'c',tool:'read'},{args:{filePath:'src/a.ts'}});
await hook.event({event:{type:'session.tool.failed',data:{sessionID:'s',id:'c',error:{type:'ToolError',message:'failed'}}}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["event"], "tool.result")
        self.assertEqual(rows[-1]["status"], "failed")

    def test_task_output_session_id_is_linked_to_parent_tool(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory: process.argv[2]});
await hook.toolBefore({sessionID:'p',callID:'c',tool:'subagent'},{args:{description:'核查'}});
await hook.toolAfter({sessionID:'p',callID:'c',tool:'subagent'},{metadata:{sessionId:'child'},output:'done'});
await hook.toolBefore({sessionID:'child',callID:'r',tool:'read'},{args:{filePath:'src/file.ts'}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        parent = next(row for row in rows if row["event"] == "tool.started" and row["external_call_id"] == "c")
        child = next(row for row in rows if row.get("event") == "tool.started" and row.get("session_id") == "child")
        self.assertEqual(child["parent_task_id"], parent["task_id"])

    def test_running_task_metadata_links_child_before_completion(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory: process.argv[2]});
await hook.toolBefore({sessionID:'p',callID:'c',tool:'subagent'},{args:{}});
await hook.event({event:{type:'session.tool.success',data:{sessionID:'p',id:'c',metadata:{sessionId:'child'}}}});
await hook.toolBefore({sessionID:'child',callID:'r',tool:'read'},{args:{filePath:'src/a'}});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        parent = next(row for row in rows if row.get("external_call_id") == "c" and row["event"] == "tool.started")
        child = next(row for row in rows if row.get("external_call_id") == "r")
        self.assertEqual(child["parent_task_id"], parent["task_id"])

    def test_agent_identity_is_recorded_and_visible_in_summary(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const hook = await (await import(pathToFileURL(process.argv[1]))).FlowLog({directory:process.argv[2]});
await hook.prompt({sessionID:'parent',agent:'build'},{});
await hook.toolBefore({sessionID:'parent',callID:'a',tool:'subagent'},{args:{agent:'general',description:'核查设计',prompt:'敏感任务正文'}});
await hook.event({event:{type:'session.tool.success',data:{sessionID:'parent',id:'a',metadata:{sessionId:'child'}}}});
await hook.prompt({sessionID:'child',agent:'general'},{});
await hook.toolBefore({sessionID:'child',callID:'b',tool:'read'},{args:{filePath:'src/a'}});
await hook.toolBefore({sessionID:'parent',callID:'c',tool:'subagent'},{args:{agent:'explore',description:'检查目录'}});
await hook.toolAfter({sessionID:'parent',callID:'c',tool:'subagent'},{metadata:{sessionId:'child2'},output:'done'});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        parent = next(row for row in rows if row.get("event") == "tool.started" and row.get("external_call_id") == "a")
        child = next(row for row in rows if row.get("event") == "tool.started" and row.get("external_call_id") == "b")
        self.assertEqual(parent["agent_name"], "build")
        self.assertEqual(parent["requested_agent_type"], "general")
        self.assertEqual(child["agent_name"], "general")
        self.assertEqual(child["parent_task_id"], parent["task_id"])
        tasks = flow_log.summarize(self.root, pipeline)["tasks"]
        self.assertEqual(tasks[parent["task_id"]]["child_agent_name"], "general")
        self.assertEqual(tasks[parent["task_id"]]["child_session_id"], "child")
        second = next(row for row in tasks.values() if row.get("child_session_id") == "child2")
        self.assertEqual(second["requested_agent_type"], "explore")
        self.assertNotIn("child_agent_name", second)
        report = flow_log.summary_markdown(self.root, pipeline)
        for value in ("核查设计", "general", "child", parent["task_id"]):
            self.assertIn(value, report)
        self.assertNotIn("敏感任务正文", json.dumps(rows, ensure_ascii=False))

    def test_shell_receives_verified_context_without_changing_existing_values(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory:process.argv[2]});
await hook.toolBefore({sessionID:'p',callID:'c',tool:'shell'},{args:{command:'example'}});
const out = {env:{EXISTING:'keep'}};
await hook.shellEnv({sessionID:'p',callID:'c'},out);
console.log(JSON.stringify(out.env));
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        shell = json.loads(proc.stdout)
        self.assertEqual(shell["XC_FLOW_PIPELINE_ID"], pipeline)
        self.assertEqual(shell["XC_FLOW_STAGE_RUN_ID"], sid)
        self.assertTrue(shell["XC_FLOW_TASK_ID"].startswith("tool_"))
        self.assertEqual(shell["EXISTING"], "keep")

    def test_shell_does_not_replace_explicit_child_task_context(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory:process.argv[2]});
const out = {env:{XC_FLOW_MODULE_DIR:'child-dir', XC_FLOW_PIPELINE_ID:'child-pipeline', XC_FLOW_TASK_ID:'child-task'}};
await hook.shellEnv({sessionID:'p',callID:'c'},out);
console.log(JSON.stringify(out.env));
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        child = json.loads(proc.stdout)
        self.assertEqual(child["XC_FLOW_PIPELINE_ID"], "child-pipeline")
        self.assertEqual(child["XC_FLOW_TASK_ID"], "child-task")

    def test_main_session_bootstraps_from_stage_start(self):
        workspace = HERE.parents[2]
        tmp = tempfile.TemporaryDirectory(dir=workspace / "xtemp")
        self.addCleanup(tmp.cleanup)
        target = Path(tmp.name)
        pipeline = flow_log.start_pipeline(target)
        stage = flow_log.start_stage(target, pipeline, "1-spec", "server")
        runs = target / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "1-spec.start.json").write_text(json.dumps({"pipeline_id": pipeline, "run_id": stage, "lane": "server"}), encoding="utf-8")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory: process.argv[2]});
await hook.toolBefore({sessionID:'main',callID:'one',tool:'shell'},{args:{command:'py -3 tool-common-stage-run.py start --stage 1-spec --module-dir "' + process.argv[3] + '"'}});
await hook.toolAfter({sessionID:'main',callID:'one',tool:'shell'},{output:'OK stage-run start stage=1-spec run=' + process.argv[4]});
await hook.toolBefore({sessionID:'main',callID:'two',tool:'read'},{args:{filePath:'docs/source.md'}});
"""
        env = {k: v for k, v in os.environ.items() if not k.startswith("XC_FLOW_")}
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(workspace), str(target), stage], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(target, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["request"]["filePath"], "docs/source.md")

    def test_workflow_result_links_explicit_run_id(self):
        pipeline = flow_log.start_pipeline(self.root)
        sid = flow_log.start_stage(self.root, pipeline, "3-design", "server")
        plugin = HERE.parents[2] / "plugins/index/flow-log/flow-log.js"
        script = """
import {pathToFileURL} from 'node:url';
const mod = await import(pathToFileURL(process.argv[1]));
const hook = await mod.FlowLog({directory: process.argv[2]});
await hook.toolBefore({sessionID:'s',callID:'call-1',tool:'workflow'},{args:{scriptPath:'flow.js'}});
await hook.toolAfter({sessionID:'s',callID:'call-1',tool:'workflow'},{output:'{"runId":"run-abc","status":"running"}'});
"""
        env = dict(os.environ, XC_FLOW_MODULE_DIR=str(self.root), XC_FLOW_PIPELINE_ID=pipeline,
                   XC_FLOW_STAGE_RUN_ID=sid, XC_FLOW_STAGE="3-design", XC_FLOW_LANE="server")
        proc = subprocess.run(["node", "--input-type=module", "-e", script, str(plugin), str(HERE.parents[2])], env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows, errors = flow_log.read_combined_events(self.root, pipeline)
        self.assertFalse(errors)
        workflow = [row for row in rows if row["event"] == "workflow.started"]
        self.assertEqual(workflow[0]["workflow_run_id"], "run-abc")

    def test_design_cmd_receives_matching_context(self):
        spec = importlib.util.spec_from_file_location("design_runner_log_test", HERE.parents[2] / "skills/3-design-detail/design-detail-skill/scripts/run_design_detail.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        pipeline = flow_log.start_pipeline(self.root)
        stage = flow_log.start_stage(self.root, pipeline, "3-design", "client")
        runs = self.root / "runtime/stage_runs"
        runs.mkdir(parents=True)
        (runs / "3-design.client.start.json").write_text(json.dumps({"run_id": stage, "pipeline_id": pipeline, "lane": "client"}), encoding="utf-8")
        run_dir = self.root / "3-design/.orchestration/demo"
        run_dir.mkdir(parents=True)
        (run_dir / "lane-client.done").write_text("ok", encoding="utf-8")
        task = module.LeafTask("lane", "client", 1, 1, "任务", ())
        process = Mock(pid=42)
        import lane_window_lib
        with patch.object(module, "ROOT", self.root), patch.object(lane_window_lib, "ROOT", self.root), patch.object(module.subprocess, "Popen", return_value=process) as popen, patch.object(module, "_agent_event"), patch.object(lane_window_lib, "_agent_event"):
            module.run_cmd_wave("opencode", "model", run_dir, [task], False)
        env = popen.call_args.kwargs["env"]
        self.assertEqual(env["XC_FLOW_PIPELINE_ID"], pipeline)
        self.assertEqual(env["XC_FLOW_STAGE_RUN_ID"], stage)
        self.assertEqual(env["XC_FLOW_LANE"], "client")
        rows, errors = flow_log.read_events(self.root, pipeline)
        self.assertFalse(errors)
        self.assertEqual(rows[-1]["event"], "task.finished")
        self.assertEqual(rows[-1]["status"], "unknown")


if __name__ == "__main__":
    unittest.main()

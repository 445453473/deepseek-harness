"""日志持久队列的并发与故障恢复契约。"""
from __future__ import annotations

import concurrent.futures
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import flow_log


@contextlib.contextmanager
def isolated_root():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        try:
            yield directory
        finally:
            logs = flow_log._logs_root(root)
            if logs.exists():
                shutil.rmtree(logs)


class QueueTest(unittest.TestCase):
    def test_batch_waiting_in_queue_reports_recovery_without_spooling(self):
        with isolated_root() as directory:
            root = Path(directory)
            flow_log.start_pipeline(root, "p")
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit-batch", "--module-dir", str(root),
                   "--pipeline-id", "p", "--stdin", "--defer-recovery"]
            with flow_log.locked(folder / ".writer.lock"):
                proc = subprocess.run(cmd, input=json.dumps({"events": [{"event": "test", "event_id": "queued"}]}),
                                      capture_output=True, text=True, encoding="utf-8", timeout=10)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(proc.stdout), {"ids": ["queued"], "recovery_needed": True})
                self.assertNotIn("写入失败", proc.stderr)
                self.assertEqual([row["event"]["event_id"] for row in flow_log.pending_events(root, "p")], ["queued"])
            result = flow_log.recover_events(root, "p", timeout=10, rebuild_index=True)
            self.assertEqual(result["errors"], [])
            self.assertEqual(flow_log.pending_events(root, "p"), [])
            rows, errors = flow_log.read_events(root, "p")
            self.assertEqual(errors, [])
            self.assertEqual(sum(row.get("event_id") == "queued" for row in rows), 1)

    def test_deferred_batch_reports_queued_request_left_by_safe_emit(self):
        with isolated_root() as directory:
            root = Path(directory)
            flow_log.start_pipeline(root, "p")
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit-batch", "--module-dir", str(root),
                   "--pipeline-id", "p", "--stdin", "--defer-recovery", "--observations"]
            with flow_log.locked(folder / ".writer.lock"):
                self.assertFalse(flow_log.safe_emit(root, "p", {"event": "test", "event_id": "queued"}))
                proc = subprocess.run(cmd, input=json.dumps({"events": [{"event": "test", "event_id": "obs"}]}),
                                      capture_output=True, text=True, encoding="utf-8", timeout=10)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertTrue(json.loads(proc.stdout)["recovery_needed"])
            self.assertEqual(flow_log.recover_events(root, "p", timeout=10, rebuild_index=True)["errors"], [])
            self.assertEqual(flow_log.pending_events(root, "p"), [])

    def test_safe_emit_keeps_queued_request_during_writer_contention(self):
        with isolated_root() as directory:
            root = Path(directory)
            pipeline = flow_log.start_pipeline(root, "p")
            folder = flow_log._internal_dir(flow_log.log_dir(root, pipeline)) / ".queue"
            stderr = io.StringIO()
            with flow_log.locked(folder / ".writer.lock"), contextlib.redirect_stderr(stderr):
                self.assertFalse(flow_log.safe_emit(root, pipeline, {"event": "test", "event_id": "queued-only"}))
                pending = flow_log.pending_events(root, pipeline)
                self.assertEqual([item["event"]["event_id"] for item in pending], ["queued-only"])
                self.assertFalse(any(flow_log.pending_dir(root, pipeline).glob("*.json")))
            self.assertNotIn("统一日志写入失败", stderr.getvalue())
            result = flow_log.recover_events(root, pipeline, timeout=10, rebuild_index=True)
            self.assertEqual(result["errors"], [])
            self.assertEqual(flow_log.pending_events(root, pipeline), [])
            rows, errors = flow_log.read_events(root, pipeline)
            self.assertEqual(errors, [])
            self.assertEqual(sum(row.get("event_id") == "queued-only" for row in rows), 1)

    def test_batch_recovery_waits_for_pending_writer(self):
        with isolated_root() as directory:
            root = Path(directory)
            flow_log.spool_event(root, "p", {"event": "test", "event_id": "pending"})
            lock = flow_log.pending_dir(root, "p") / ".pending.lock"
            command = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit-batch",
                       "--module-dir", str(root), "--pipeline-id", "p", "--stdin"]
            with flow_log.locked(lock):
                process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=subprocess.PIPE, text=True, encoding="utf-8")
                process.stdin.write(json.dumps({"events": [{"event": "test", "event_id": "fresh"}]}))
                process.stdin.close()
                time.sleep(1.2)
                self.assertIsNone(process.poll(), "暂存写锁被占用时恢复应等待")
            stdout = process.stdout.read()
            stderr = process.stderr.read()
            process.wait(timeout=30)
            self.assertEqual(process.returncode, 0, stderr)
            self.assertNotIn("日志锁等待超时", stderr)
            self.assertEqual(flow_log.pending_events(root, "p"), [])
            rows, errors = flow_log.read_events(root, "p")
            self.assertEqual(errors, [])
            self.assertEqual({row["event_id"] for row in rows}, {"pending", "fresh"})

    def test_parallel_writer_and_summary_share_single_pipeline(self):
        with isolated_root() as directory:
            root = Path(directory)
            pipeline = flow_log.start_pipeline(root)
            errors = []
            start = threading.Event()

            def writer(number):
                start.wait()
                for index in range(8):
                    flow_log.emit(root, pipeline, {"event": "test", "event_id": "%s_%s" % (number, index)}, timeout=10)

            def reader():
                start.wait()
                for _ in range(16):
                    errors.extend(flow_log.summarize(root, pipeline)["errors"])

            with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
                futures = [pool.submit(writer, n) for n in range(2)] + [pool.submit(reader)]
                start.set()
                for future in futures:
                    future.result(timeout=60)
            self.assertEqual(errors, [])
            rows, problems = flow_log.read_events(root, pipeline)
            self.assertEqual(problems, [])
            self.assertEqual(len([row for row in rows if row.get("event") == "test"]), 16)
            self.assertEqual(flow_log.pending_events(root, pipeline), [])

    def test_observation_does_not_need_shared_writer_lock_and_is_idempotent(self):
        with isolated_root() as directory:
            root = Path(directory)
            pipeline = flow_log.start_pipeline(root)
            event = {"event": "tool.started", "event_id": "obs", "session_id": "agent", "time": "2026-01-01 00:00:00.000"}
            lock = flow_log._internal_dir(flow_log.log_dir(root, pipeline)) / ".events.lock"
            with flow_log.locked(lock):
                self.assertEqual(flow_log.write_observations(root, pipeline, [event]), ["obs"])
                self.assertEqual(flow_log.write_observations(root, pipeline, [event]), ["obs"])
            rows, errors = flow_log.read_combined_events(root, pipeline)
            self.assertFalse(errors)
            self.assertEqual(sum(row["event_id"] == "obs" for row in rows), 1)
            with self.assertRaises(ValueError):
                flow_log.write_observations(root, pipeline, [{**event, "event": "different"}])

    def test_new_pipeline_keeps_internal_files_in_one_directory(self):
        with isolated_root() as directory:
            root = Path(directory)
            flow_log.emit(root, "p", {"event": "test", "event_id": "one"})
            folder = flow_log.log_dir(root, "p")
            self.assertTrue((folder / "events.jsonl").is_file())
            self.assertTrue((folder / ".internal" / ".events-index.sqlite3").is_file())
            self.assertTrue((folder / ".internal" / ".queue").is_dir())
            self.assertFalse((folder / ".events-index.sqlite3").exists())
            self.assertFalse((folder / ".queue").exists())

    def test_existing_pipeline_keeps_legacy_internal_paths(self):
        with isolated_root() as directory:
            root = Path(directory)
            folder = flow_log.log_dir(root, "p")
            folder.mkdir(parents=True)
            (folder / "events.jsonl").write_text(json.dumps({"event": "test", "event_id": "old",
                                                              "sequence": 1}) + "\n", encoding="utf-8")
            flow_log.emit(root, "p", {"event": "test", "event_id": "new"})
            self.assertTrue((folder / ".events-index.sqlite3").is_file())
            self.assertTrue((folder / ".queue").is_dir())
            self.assertFalse((folder / ".internal").exists())
            rows, errors = flow_log.read_events(root, "p")
            self.assertFalse(errors)
            self.assertEqual([row["event_id"] for row in rows], ["old", "new"])

    def test_terminated_producer_request_is_replayed_by_next_writer(self):
        with isolated_root() as directory:
            root = Path(directory)
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            folder.mkdir(parents=True)
            code = ("from pathlib import Path; import flow_log,os,sys; "
                    "flow_log._queue_file(Path(sys.argv[1])/'terminated.json', "
                    "{'pipeline_id':'p','events':[{'event':'test','event_id':'terminated'}]}); os._exit(0)")
            proc = subprocess.run([sys.executable, "-c", code, str(folder)], cwd=str(HERE), timeout=15)
            self.assertEqual(proc.returncode, 0)
            flow_log.emit(root, "p", {"event": "test", "event_id": "next"})
            rows, errors = flow_log.read_events(root, "p")
            self.assertFalse(errors)
            self.assertEqual({row["event_id"] for row in rows}, {"terminated", "next"})

    def test_recover_replays_request_left_by_exited_producer(self):
        with isolated_root() as directory:
            root = Path(directory)
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            folder.mkdir(parents=True)
            request = folder / "abandoned.json"
            flow_log._queue_file(request, {"pipeline_id": "p", "events": [
                {"event": "test", "event_id": "abandoned"}], "rebuild_index": True})
            flow_log.recover_events(root, "p", rebuild_index=True)
            rows, errors = flow_log.read_events(root, "p")
            self.assertFalse(errors)
            self.assertEqual([row["event_id"] for row in rows], ["abandoned"])
            self.assertFalse(request.exists())

    def test_recovery_after_append_before_reply_is_idempotent(self):
        with isolated_root() as directory:
            root = Path(directory)
            event = {"event": "test", "event_id": "committed"}
            flow_log.emit(root, "p", event)
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            flow_log._queue_file(folder / "crashed.json", {"pipeline_id": "p", "events": [event]})
            flow_log.recover_events(root, "p")
            rows, errors = flow_log.read_events(root, "p")
            self.assertFalse(errors)
            self.assertEqual(sum(row["event_id"] == "committed" for row in rows), 1)

    def test_failed_abandoned_request_is_not_discarded(self):
        with isolated_root() as directory:
            root = Path(directory)
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            folder.mkdir(parents=True)
            request = folder / "failed.json"
            flow_log._queue_file(request, {"pipeline_id": "p", "events": [{"event": ""}]})
            flow_log._drain_queue(root, "p")
            self.assertTrue(request.exists())
            self.assertTrue(json.loads(request.with_suffix(".result").read_text(encoding="utf-8"))["error"])

    def test_recover_reports_failed_queued_request(self):
        with isolated_root() as directory:
            root = Path(directory)
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            folder.mkdir(parents=True)
            request = folder / "failed.json"
            flow_log._queue_file(request, {"pipeline_id": "p", "events": [{"event": ""}]})
            result = flow_log.recover_events(root, "p", rebuild_index=True)
            self.assertTrue(result["errors"])
            self.assertTrue(request.exists())

    def test_recover_retries_transient_timeout_result(self):
        with isolated_root() as directory:
            root = Path(directory)
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            folder.mkdir(parents=True)
            request = folder / "retry.json"
            flow_log._queue_file(request, {"pipeline_id": "p", "events": [
                {"event": "test", "event_id": "retry"}]})
            flow_log._queue_file(request.with_suffix(".result"),
                                 {"error": "日志锁等待超时", "type": "TimeoutError"})
            result = flow_log.recover_events(root, "p", rebuild_index=True)
            self.assertFalse(result["errors"])
            rows, errors = flow_log.read_events(root, "p")
            self.assertFalse(errors)
            self.assertEqual([row["event_id"] for row in rows], ["retry"])

    def test_audit_reports_uncommitted_queued_event(self):
        with isolated_root() as directory:
            root = Path(directory)
            flow_log.start_pipeline(root, "p")
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            flow_log._queue_file(folder / "waiting.json", {"pipeline_id": "p", "events": [
                {"event": "test", "event_id": "queued"}]})
            findings = flow_log.audit_links(root, "p")
            self.assertTrue(any(item.get("code") == "EVENT_PENDING" and item.get("event_id") == "queued"
                                for item in findings))

    def test_queue_replays_in_enqueue_order_not_random_filename_order(self):
        with isolated_root() as directory:
            root = Path(directory)
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            folder.mkdir(parents=True)
            flow_log._queue_file(folder / "z-first.json", {"pipeline_id": "p", "events": [
                {"event": "test", "event_id": "first"}]})
            flow_log._queue_file(folder / "a-second.json", {"pipeline_id": "p", "events": [
                {"event": "test", "event_id": "second"}]})
            flow_log.recover_events(root, "p")
            rows, errors = flow_log.read_events(root, "p")
            self.assertFalse(errors)
            self.assertEqual([row["event_id"] for row in rows], ["first", "second"])

    def test_failed_request_does_not_block_new_batch(self):
        with isolated_root() as directory:
            root = Path(directory)
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            folder.mkdir(parents=True)
            request = folder / "000_failed.json"
            flow_log._queue_file(request, {"pipeline_id": "p", "events": [{"event": ""}]})
            flow_log._drain_queue(root, "p")
            flow_log.emit(root, "p", {"event": "test", "event_id": "healthy"})
            rows, errors = flow_log.read_events(root, "p")
            self.assertFalse(errors)
            self.assertEqual([row["event_id"] for row in rows], ["healthy"])
            self.assertTrue(request.exists())

    def test_committed_reply_is_read_while_writer_continues(self):
        with isolated_root() as directory:
            root = Path(directory)
            original = flow_log._queue_file
            ready, release = threading.Event(), threading.Event()
            worker = []

            def queue_file(path, data):
                original(path, data)
                if path.suffix != ".json":
                    return

                def writer():
                    with flow_log.locked(path.parent / ".writer.lock"):
                        ids = flow_log._emit_indexed(root, "p", data["events"])
                        original(path.with_suffix(".result"), {"ids": ids})
                        ready.set()
                        release.wait(5)
                        path.unlink(missing_ok=True)

                thread = threading.Thread(target=writer)
                thread.start()
                worker.append(thread)
                self.assertTrue(ready.wait(5))

            try:
                with patch.object(flow_log, "_queue_file", side_effect=queue_file):
                    self.assertEqual(flow_log.emit(root, "p", {"event": "test", "event_id": "one"}, timeout=0.05), "one")
                rows, errors = flow_log.read_events(root, "p")
                self.assertFalse(errors)
                self.assertEqual([row["event_id"] for row in rows], ["one"])
            finally:
                release.set()
                for thread in worker:
                    thread.join(5)

    def test_failed_request_remains_available_for_recovery(self):
        with isolated_root() as directory:
            root = Path(directory)
            with patch.object(flow_log, "_emit_indexed", side_effect=TimeoutError("暂时繁忙")):
                self.assertFalse(flow_log.safe_emit(root, "p", {"event": "test", "event_id": "retry"}))
            self.assertEqual(len(flow_log.pending_events(root, "p")), 1)
            result = flow_log.recover_events(root, "p")
            self.assertFalse(result["errors"])
            self.assertFalse(flow_log.pending_events(root, "p"))
            rows, errors = flow_log.read_events(root, "p")
            self.assertFalse(errors)
            self.assertEqual([row["event_id"] for row in rows], ["retry"])

    def test_success_reply_while_other_batch_is_processed(self):
        with isolated_root() as directory:
            root = Path(directory)
            folder = flow_log._internal_dir(flow_log.log_dir(root, "p")) / ".queue"
            folder.mkdir(parents=True)
            ready, release = threading.Event(), threading.Event()
            original = flow_log._emit_indexed
            drain = flow_log._drain_queue
            outcome = []

            def slow_second(module_dir, pipeline_id, events, **kwargs):
                if events[0]["event_id"] == "second":
                    ready.set()
                    release.wait(5)
                return original(module_dir, pipeline_id, events, **kwargs)

            def submit():
                try:
                    outcome.append(flow_log.emit(root, "p", {"event": "test", "event_id": "first"}, timeout=1))
                except Exception as exc:
                    outcome.append(exc)

            def writer_only(*args, **kwargs):
                if threading.current_thread().name == "producer":
                    raise TimeoutError("写入者正在工作")
                return drain(*args, **kwargs)

            with patch.object(flow_log, "_emit_indexed", side_effect=slow_second), \
                 patch.object(flow_log, "_drain_queue", side_effect=writer_only):
                with flow_log.locked(folder / ".writer.lock"):
                    caller = threading.Thread(target=submit, name="producer")
                    caller.start()
                    deadline = time.monotonic() + 2
                    while not list(folder.glob("*.json")) and time.monotonic() < deadline:
                        time.sleep(0.005)
                    self.assertTrue(list(folder.glob("*.json")))
                    flow_log._queue_file(folder / "second.json", {"pipeline_id": "p", "events": [
                        {"event": "test", "event_id": "second"}]})
                    writer = threading.Thread(target=flow_log._drain_queue, args=(root, "p"))
                    writer.start()
                try:
                    self.assertTrue(ready.wait(5))
                    caller.join(2)
                    self.assertEqual(outcome, ["first"])
                finally:
                    release.set()
                    writer.join(5)
                    caller.join(5)
            rows, errors = flow_log.read_events(root, "p")
            self.assertFalse(errors)
            self.assertEqual([row["event_id"] for row in rows], ["first", "second"])

    def test_parallel_batches_are_committed_without_lock_timeout(self):
        with isolated_root() as directory:
            root = Path(directory)
            cmd = [sys.executable, str(HERE / "tool-common-flow-log.py"), "emit-batch",
                   "--module-dir", str(root), "--pipeline-id", "parallel", "--stdin"]

            def send(number):
                events = [{"event": "test", "event_id": "%d_%d" % (number, i)} for i in range(12)]
                return subprocess.run(cmd, input=json.dumps({"events": events}), text=True,
                                      encoding="utf-8", capture_output=True, timeout=40)

            with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(send, range(6)))
            for result in results:
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("日志锁等待超时", result.stderr)
            recovery = flow_log.recover_events(root, "parallel", rebuild_index=True)
            self.assertFalse(recovery["errors"])
            rows, errors = flow_log.read_events(root, "parallel")
            self.assertFalse(errors)
            self.assertEqual(len(rows), 72)
            self.assertEqual(len({row["event_id"] for row in rows}), 72)
            self.assertEqual([row["sequence"] for row in rows], list(range(1, 73)))


    def test_output_and_timing_skip_the_main_writer_lock(self):
        with isolated_root() as directory:
            root = Path(directory)
            pipeline = flow_log.start_pipeline(root, "p")
            folder = flow_log._internal_dir(flow_log.log_dir(root, pipeline)) / ".queue"
            with flow_log.locked(folder / ".writer.lock"):
                started = time.monotonic()
                output_id = flow_log.emit(root, pipeline, {
                    "event": "output.part", "task_id": "t", "channel": "stdout", "output_path": "a.log"}, timeout=0.5)
                timing_id = flow_log.emit(root, pipeline, {
                    "event": "timing.state", "timer_state": {"steps": {"a": 1}}, "capture_status": "partial"}, timeout=0.5)
                self.assertLess(time.monotonic() - started, 2)
            main_rows, errors = flow_log.read_events(root, pipeline)
            self.assertFalse(errors)
            self.assertFalse(any(row.get("event") in ("output.part", "timing.state") for row in main_rows))
            output_rows, output_errors = flow_log.read_output_events(root, pipeline)
            self.assertFalse(output_errors)
            self.assertEqual(output_rows[0]["event_id"], output_id)
            self.assertEqual(flow_log.read_timing_state(root, pipeline), {"steps": {"a": 1}})
            self.assertTrue(timing_id)


if __name__ == "__main__":
    unittest.main()

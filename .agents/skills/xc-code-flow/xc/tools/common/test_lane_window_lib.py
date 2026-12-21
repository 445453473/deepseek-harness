"""可视化窗口在传输中断时续跑原会话。"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import lane_window_lib as WINDOW


def write_fake_opencode(root: Path, mode: str) -> Path:
    script = root / "fake_opencode.py"
    calls = root / "calls.jsonl"
    script.write_text(
        "import json, sys\n"
        "from pathlib import Path\n"
        "calls = Path(sys.argv[1])\n"
        "mode = sys.argv[2]\n"
        "args = sys.argv[3:]\n"
        "with calls.open('a', encoding='utf-8') as handle:\n"
        "    handle.write(json.dumps(args, ensure_ascii=False) + '\\n')\n"
        "count = len(calls.read_text(encoding='utf-8').splitlines())\n"
        "if mode == 'transport' and count == 1:\n"
        "    print('Error: Transport: ECONNRESET: The socket connection was closed unexpectedly.')\n"
        "    raise SystemExit(1)\n"
        "if mode == 'stderr' and count == 1:\n"
        "    print('Error: Transport: ECONNRESET: The socket connection was closed unexpectedly.', file=sys.stderr)\n"
        "    raise SystemExit(1)\n"
        "if mode == 'stderr':\n"
        "    raise SystemExit(0)\n"
        "if mode == 'transport':\n"
        "    raise SystemExit(0)\n"
        "if mode == 'flow':\n"
        "    print('Error: Transport: ECONNRESET: The socket connection was closed unexpectedly.')\n"
        "    raise SystemExit(1)\n"
        "print('流程失败')\n"
        "raise SystemExit(1)\n",
        encoding="utf-8",
    )
    wrapper = root / "opencode.cmd"
    wrapper.write_text(
        "@echo off\n"
        f'"{sys.executable}" "{script}" "{calls}" {mode} %*\n'
        "exit /b %errorlevel%\n",
        encoding="utf-8",
    )
    return wrapper


def run_launcher(root: Path, wrapper: Path, task_name: str = "server") -> subprocess.CompletedProcess[str]:
    task = WINDOW.LeafTask("lane", task_name, 1, 1, "第一行\n第二行", ())
    prompt = root / f"lane-{task_name}.prompt.md"
    prompt.write_text(task.prompt, encoding="utf-8")
    launcher = WINDOW.write_cmd_launcher(task, prompt, root / "status", str(wrapper), "model")
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-File", str(launcher.with_suffix(".ps1"))],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def calls_of(root: Path) -> list[list[str]]:
    path = root / "calls.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class TransportRetryTest(unittest.TestCase):
    def test_transport_reset_continues_same_session(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wrapper = write_fake_opencode(root, "transport")
            result = run_launcher(root, wrapper)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            rows = calls_of(root)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0][rows[0].index("--session") + 1], rows[1][rows[1].index("--session") + 1])
            self.assertIn("Read the complete instructions in", rows[0][1])
            self.assertIn("传输连接已中断", rows[1][1])
            self.assertIn("第 1 次续跑原会话", result.stdout)

    def test_flow_failure_file_does_not_retry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "status").with_suffix(".failed").write_text("阶段失败", encoding="utf-8")
            wrapper = write_fake_opencode(root, "flow")
            result = run_launcher(root, wrapper)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertEqual(len(calls_of(root)), 1)

    def test_stderr_stays_plain_text_and_still_retries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wrapper = write_fake_opencode(root, "stderr")
            result = run_launcher(root, wrapper)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(len(calls_of(root)), 2)
            self.assertIn("ECONNRESET", result.stdout)
            self.assertNotIn("NativeCommandError", result.stdout + result.stderr)
            self.assertNotIn("CategoryInfo", result.stdout + result.stderr)
            raw = (root / "status").with_suffix(".transport.log").read_bytes()
            log = raw.decode("utf-16") if raw.startswith(b"\xff\xfe") else raw.decode("utf-8", errors="replace")
            self.assertIn("ECONNRESET", log)

    def test_other_failure_does_not_retry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wrapper = write_fake_opencode(root, "other")
            result = run_launcher(root, wrapper)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertEqual(len(calls_of(root)), 1)


if __name__ == "__main__":
    unittest.main()

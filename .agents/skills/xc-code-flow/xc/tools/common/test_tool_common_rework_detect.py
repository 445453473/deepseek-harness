import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-common-rework-detect.py")


def test_detects_change_and_writes_event():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        stage = root / "1-spec"
        stage.mkdir()
        f = stage / "a.md"
        f.write_text("v1", encoding="utf-8")

        subprocess.run([sys.executable, str(SCRIPT), "--module-dir", str(root), "--write-baseline"], check=True,
                       capture_output=True, text=True)
        f.write_text("v2", encoding="utf-8")
        r = subprocess.run([sys.executable, str(SCRIPT), "--module-dir", str(root)], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout
        events = (root / "runtime" / "rework_events.jsonl").read_text(encoding="utf-8").splitlines()
        assert any("artifact changed: 1-spec/a.md" in json.loads(e).get("name", "") for e in events)

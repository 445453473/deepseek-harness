import json
import subprocess
import sys
from pathlib import Path

COMMON = Path(__file__).resolve().parent
SPEC_DIFF = COMMON / "tool-common-spec-diff.py"
AFFECTED = COMMON / "tool-common-inc-affected.py"


def _run(script, *args):
    return subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True)


def test_spec_diff_detects_change(tmp_path):
    module = tmp_path / "mod"
    spec = tmp_path / "doc"
    (module / "1-spec" / "stages").mkdir(parents=True)
    spec.mkdir()
    doc = spec / "a.md"
    doc.write_text("hello", encoding="utf-8")
    import hashlib
    sha = hashlib.sha256(b"hello").hexdigest()
    (module / "1-spec" / "source_manifest.json").write_text(json.dumps({
        "files": [{"path": str(doc), "sha256": sha}]
    }), encoding="utf-8")
    (module / "1-spec" / "stages" / "spec_stage_ST-001.md").write_text(
        "#### `AT-ST-001-001` x\n- **来源文件**：" + str(doc) + "\n", encoding="utf-8"
    )
    assert _run(SPEC_DIFF, "--module-dir", module, "--spec-path", spec).returncode == 0
    doc.write_text("hello2", encoding="utf-8")
    assert _run(SPEC_DIFF, "--module-dir", module, "--spec-path", spec).returncode == 0
    data = json.loads((module / "runtime" / "spec_delta.json").read_text(encoding="utf-8"))
    assert data["full"] is False
    assert data["changed"]
    assert "AT-ST-001-001" in data["affected_atoms"]


def test_affected_maps_atom_to_dd(tmp_path):
    module = tmp_path / "mod"
    (module / "3-design" / "runtime").mkdir(parents=True)
    (module / "3-design" / "server").mkdir(parents=True)
    (module / "3-design" / "runtime" / "bindings.yaml").write_text(
        "version: 1\natoms:\n  AT-ST-001-001:\n    units: [UNIT-S-PLAY]\n", encoding="utf-8"
    )
    (module / "3-design" / "server" / "units.yaml").write_text(
        "version: 1\nunits:\n  UNIT-S-PLAY:\n    atom_refs: [AT-ST-001-001]\n", encoding="utf-8"
    )
    (module / "3-design" / "server" / "dd_step_play.md").write_text("# x\n", encoding="utf-8")
    assert _run(AFFECTED, "--module-dir", module, "--atoms", "AT-ST-001-001").returncode == 0
    data = json.loads((module / "runtime" / "affected.json").read_text(encoding="utf-8"))
    assert data["units"] == ["UNIT-S-PLAY"]
    assert any("dd_step_play.md" in f for f in data["dd_files"])


def test_section_diff(tmp_path):
    module = tmp_path / "mod"
    spec = tmp_path / "doc"
    (module / "1-spec" / "stages").mkdir(parents=True)
    spec.mkdir()
    doc = spec / "a.md"
    doc.write_text("# T\n## A\nhello\n## B\nworld\n", encoding="utf-8")
    (module / "1-spec" / "source_units.json").write_text(json.dumps({"units": [
        {"source_unit_id": "SRC-AAAAAAAAAAAAAAAA", "source_file": doc.as_posix(), "line_start": 2, "line_end": 3},
        {"source_unit_id": "SRC-BBBBBBBBBBBBBBBB", "source_file": doc.as_posix(), "line_start": 4, "line_end": 5},
    ]}), encoding="utf-8")
    (module / "1-spec" / "stages" / "spec_stage_ST-001.md").write_text(
        "#### `AT-ST-001-001` x\n- **原文单元 ID**：`SRC-AAAAAAAAAAAAAAAA`\n", encoding="utf-8")
    assert _run(SPEC_DIFF, "--module-dir", module, "--spec-path", spec, "--freeze").returncode == 0
    doc.write_text("# T\n## A\nhello2\n## B\nworld\n", encoding="utf-8")
    assert _run(SPEC_DIFF, "--module-dir", module, "--spec-path", spec).returncode == 0
    data = json.loads((module / "runtime" / "spec_delta.json").read_text(encoding="utf-8"))
    assert data["mode"] == "section"
    assert any(x["heading"] == "A" for x in data["changed_sections"])
    assert "AT-ST-001-001" in data["affected_atoms"]

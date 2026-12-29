#!/usr/bin/env python3
"""tool-ci-check-dd-proto-fields 的输入段契约：缺名册/绑定时必须先失败。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import importlib.util
import yaml
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-ci-check-dd-proto-fields.py")
SPEC = importlib.util.spec_from_file_location("ci_check_inputs", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_required_inputs_use_hld_without_arch_registry(tmp_path):
    module = tmp_path / "module"
    for rel in ("contract/hld_proto.md", "blueprint/runtime/bindings.yaml", "blueprint/server/units.yaml"):
        path = module / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n", encoding="utf-8")
    (module / "contract/hld_proto.md").write_text(
        "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| MsgA | 1001 | S→C | ② | state | value |\n", encoding="utf-8")
    errors = MODULE.check_inputs(Path(__file__).resolve().parents[4], module)
    assert not any("缺文件" in item for item in errors), errors
    (module / "contract/hld_proto.md").unlink()
    assert any("hld_proto.md" in item for item in MODULE.check_inputs(Path(__file__).resolve().parents[4], module))


def test_missing_hld_freeze_table_fails(tmp_path):
    module = tmp_path / "module"
    for rel in ("contract/hld_proto.md", "blueprint/runtime/bindings.yaml", "blueprint/server/units.yaml"):
        path = module / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n", encoding="utf-8")
    errors = MODULE.check_inputs(Path(__file__).resolve().parents[4], module)
    assert any("冻结表" in item for item in errors), errors


def test_proto_variable_scope_is_function_local(tmp_path):
    dd = tmp_path / "dd_context.md"
    dd.write_text(
        "### SendA\n1. `demo_protocol::MsgA msg`；`msg.set_value(1)`。\n"
        "### SendB\n1. `demo_protocol::MsgB msg`；`msg.mutable_child()`。\n"
        "### SendC\n1. 未声明 `msg`；`msg.mutable_child()`。\n"
        "### SendD\n1. `demo_protocol::MsgA msg`；`msg.mutable_child()`。\n",
        encoding="utf-8",
    )
    errors = MODULE.check_dd_proto_fields(dd, {"MsgA": {"value"}, "MsgB": {"child"}})
    assert len(errors) == 1
    assert "dd_context.md:8" in errors[0]
    assert "mutable_child" in errors[0]


def test_proto_variable_declared_in_same_function_stays_checked(tmp_path):
    dd = tmp_path / "dd_context.md"
    dd.write_text("### SendA\n1. `demo_protocol::MsgA msg`。\n2. `msg.set_missing(1)`。\n", encoding="utf-8-sig")
    assert "set_missing" in MODULE.check_dd_proto_fields(dd, {"MsgA": {"value"}})[0]


def test_code_dispatch_uses_design_inputs_without_old_arch_registry():
    server = SCRIPT.parents[2]
    for skill, filename in (("1-code-data-skill", "data.yaml"),
                            ("2-code-core-skill", "core.yaml"),
                            ("3-code-step-skill", "step.yaml"),
                            ("land-source-logic-skill", "logic.yaml"),
                            ("5-code-ai-skill", "ai.yaml")):
        for family in ("game-mahjong", "game-zipai"):
            import sys
            sys.path.insert(0, str(SCRIPT.parents[4] / "scripts" / "common"))
            from bootstrap import workspace_root
            path = workspace_root() / "packs" / family / "stage-yaml" / skill / filename
            doc = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
            for row in doc["modules"]:
                inputs = row["input_files"]
                lookup = row.get("lookup_paths") or []
                assert not any("contract/runtime/registry.yaml" in item for item in inputs + lookup), str(path)
                if row["type"] in {"ai", "test_client", "test_client_ts"}:
                    assert any("contract/hld_proto.md" in item for item in lookup), str(path)
                    assert not any("contract/hld_proto.md" in item for item in inputs), str(path)
                else:
                    assert any("blueprint/server/dd_" in item for item in inputs), str(path)
                    assert not any("contract/hld_proto.md" in item for item in inputs), str(path)
                if row["type"] == "context":
                    assert any(item.endswith("dd_define.md") for item in lookup), str(path)
                    assert any(item.endswith("dd_context.md") for item in inputs), str(path)
                if row["type"] == "define":
                    assert any(item.endswith("how-settle-wiring.md") for item in lookup), str(path)
                    assert any(item.endswith("units.yaml") for item in inputs), str(path)
                if row["type"] == "<type>":
                    assert any("dd_step_<type>.md" in item for item in inputs), str(path)
                    assert any(item.endswith("dd_data.md") for item in lookup), str(path)


def test_design_dispatch_uses_hld_without_old_arch_registry():
    server = SCRIPT.parents[4] / "blueprint/server"
    for skill, filename in (("1-blueprint-data-skill", "data.yaml"),
                            ("2-blueprint-core-skill", "core.yaml"),
                            ("write-blueprint-step-skill", "step.yaml"),
                            ("4-blueprint-logic-skill", "logic.yaml"),
                            ("5-blueprint-ai-skill", "ai.yaml")):
        for family in ("game-mahjong", "game-zipai"):
            import sys
            sys.path.insert(0, str(SCRIPT.parents[4] / "scripts" / "common"))
            from bootstrap import workspace_root
            path = workspace_root() / "packs" / family / "stage-yaml" / skill / filename
            doc = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
            lookup = doc.get("lookup_paths") or []
            for row in doc["modules"]:
                inputs = row["input_files"]
                assert not any("contract/runtime/registry.yaml" in item for item in inputs), str(path)
                if row["type"] == "ai":
                    assert any("contract/hld_proto.md" in item for item in inputs), str(path)
                else:
                    assert any("contract/hld_proto.md" in item for item in lookup), str(path)
                    assert not any("contract/hld_proto.md" in item for item in inputs), str(path)


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        module = root / "42324"
        module.mkdir()
        r = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--module-dir", str(module),
                "--code-root", str(root),
                "--series", "demo",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        assert r.returncode == 1, r.stdout + r.stderr
        assert "缺文件" in r.stdout or "缺 yaml" in r.stdout, r.stdout
        assert (module / "land-source" / "runtime" / "input_check.md").is_file()
        print("PASS merged input segment")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

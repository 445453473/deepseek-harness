import importlib.util
import json
from pathlib import Path

import yaml

SCRIPT = Path(__file__).with_name("tool-common-step-input-project.py")
SPEC = importlib.util.spec_from_file_location("step_input_project", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def fixture(module):
    write(module / "contract/hld_proto.md", "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
          "| --- | --- | --- | --- | --- | --- |\n| MsgAction | 1001 | C→S | ② | request | value |\n")
    write(module / "blueprint/server/dd_init.md", "| StepKey | 策略 | 落点 |\n| --- | --- | --- |\n| `ActionStep` | 调整 | ② |\n")
    write(module / "blueprint/server/dd_step_action.md", "# 详设\nR-X-01\n")
    write(module / "blueprint/server/units.yaml", yaml.safe_dump({"units": {"UNIT-S-ACTION": {"atom_refs": ["R-X-01"], "registry_refs": ["MsgAction"]}}}))
    write(module / "blueprint/runtime/bindings.yaml", yaml.safe_dump({"atoms": {"R-X-01": {"units": ["UNIT-S-ACTION"], "registry": ["MsgAction"]}}}))
    write(module / "blueprint/runtime/rule_ledger.yaml", "rules: []\n")


def run(module):
    out = module / "out"
    MODULE.main(["--module-dir", str(module), "--type", "action", "--out-dir", str(out)])
    return json.loads((out / "projection.json").read_text(encoding="utf-8"))


def test_projection_reads_hld_and_original_cards(tmp_path):
    module = tmp_path / "module"
    fixture(module)
    result = run(module)
    assert result["status"] == "ok"
    assert result["atoms"] == ["R-X-01"]
    assert result["messages"] == ["MsgAction"]
    assert result["unresolved"] == []
    assert any(item["path"].endswith("hld_proto.md") for item in result["sources"])


def test_projection_reports_unfrozen_message(tmp_path):
    module = tmp_path / "module"
    fixture(module)
    path = module / "contract/hld_proto.md"
    write(path, path.read_text(encoding="utf-8").replace("MsgAction", "MsgDifferent"))
    assert any("MsgAction" in item for item in run(module)["unresolved"])


def test_projection_blocks_missing_freeze_table(tmp_path):
    module = tmp_path / "module"
    fixture(module)
    write(module / "contract/hld_proto.md", "# 协议设计\n")
    result = run(module)
    assert result["status"] == "blocked"
    assert any("冻结表" in item for item in result["unresolved"])

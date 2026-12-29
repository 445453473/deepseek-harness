import importlib.util
import sys
from pathlib import Path

import yaml

SCRIPT = Path(__file__).with_name("tool-dd-check-units.py")
SPEC = importlib.util.spec_from_file_location("check_units_hld", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def module_fixture(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "stage.md").write_text("# ST-001 阶段\n#### R-X-01 标题\n", encoding="utf-8")
    module = tmp_path / "module"
    MODULE.cards.copy_source(source, module / "brief")
    arch = module / "contract"
    runtime = arch / "runtime"
    runtime.mkdir(parents=True)
    (arch / "hld_proto.md").write_text(
        "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| MsgState | 1001 | S→C | ② | state | value |\n", encoding="utf-8")
    design = module / "blueprint"
    (design / "runtime").mkdir(parents=True)
    (design / "server").mkdir()
    (design / "runtime/bindings.yaml").write_text(yaml.safe_dump({"atoms": {
        "R-X-01": {"units": ["UNIT-S-TEST"], "registry": ["MsgState"]}
    }}), encoding="utf-8")
    (design / "server/units.yaml").write_text(yaml.safe_dump({"units": {
        "UNIT-S-TEST": {"atom_refs": ["R-X-01"], "registry_refs": ["MsgState"], "phase_refs": ["ST-001"]}
    }}), encoding="utf-8")
    return module


def test_package_checks_message_names_from_hld(tmp_path, monkeypatch):
    module = module_fixture(tmp_path)
    monkeypatch.setattr(sys, "argv", ["check", "--module-dir", str(module)])
    monkeypatch.setattr(MODULE, "load_unit_config", lambda *_: {"units": ["UNIT-S-TEST"]})
    assert MODULE.main() == 0
    path = module / "blueprint/server/units.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("MsgState", "MsgMissing"), encoding="utf-8")
    assert MODULE.main() == 1
    assert "MsgMissing" in (module / "blueprint/runtime/unit_check.md").read_text(encoding="utf-8")


def test_missing_design_bindings_not_replaced_by_arch_bindings(tmp_path, monkeypatch):
    module = module_fixture(tmp_path)
    (module / "blueprint/runtime/bindings.yaml").unlink()
    monkeypatch.setattr(sys, "argv", ["check", "--module-dir", str(module)])
    try:
        MODULE.main()
    except ValueError as exc:
        assert "详设绑定" in str(exc)
    else:
        raise AssertionError("缺详设绑定应失败")


def test_package_does_not_accept_old_registry_alias(tmp_path, monkeypatch):
    module = module_fixture(tmp_path)
    (module / "contract/runtime/registry.yaml").write_text(
        "protocol:\n- id: MSG-OLD\n  name: MsgState\n", encoding="utf-8")
    units = module / "blueprint/server/units.yaml"
    units.write_text(units.read_text(encoding="utf-8").replace("MsgState", "MSG-OLD"), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["check", "--module-dir", str(module)])
    monkeypatch.setattr(MODULE, "load_unit_config", lambda *_: {"units": ["UNIT-S-TEST"]})
    assert MODULE.main() == 1
    assert "MSG-OLD" in (module / "blueprint/runtime/unit_check.md").read_text(encoding="utf-8")

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("capacity", Path(__file__).with_name("tool-da-check-slot-capacity.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


HEAD = ("## 需求承接\n| 原卡 ID | 承接端 | 协议处置 | 消息 | 依据 |\n"
        "| --- | --- | --- | --- | --- |\n| R-X-01 | both | 要提交 | MsgA | 来源 |\n"
        "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 | 来源依据 |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n| MsgA | 1001 | C→S | ③ | request | value | 来源 |\n"
        "## 变体提交\n| 原卡 ID | 变体 | 提交消息 | 提交字段 | 依据 |\n| --- | --- | --- | --- | --- |\n")


def test_hld_capacity_positive_and_negative():
    valid = HEAD + "| R-X-01 | 子流程 | MsgA | value | 需求 |\n"
    assert module.capacity_issues(valid, {"R-X-01"}) == []
    assert any("字段" in x for x in module.capacity_issues(valid.replace("| MsgA | value |", "| MsgA | missing |"), {"R-X-01"}))
    assert any("消息" in x for x in module.capacity_issues(valid.replace("| 子流程 | MsgA |", "| 子流程 | — |"), {"R-X-01"}))
    assert any("未知原卡" in x for x in module.capacity_issues(valid.replace("| R-X-01 | 子流程", "| R-X-02 | 子流程"), {"R-X-01"}))
    assert any("依据" in x for x in module.capacity_issues(valid.replace("| value | 需求 |", "| value | — |"), {"R-X-01"}))


def test_absent_or_malformed_table_fails():
    assert module.capacity_issues("# 空", {"R-X-01"})
    assert module.capacity_issues(HEAD + "| R-X-01 | 子流程 |\n", {"R-X-01"})
    assert module.capacity_issues(HEAD.replace("| 原卡 ID | 变体", "| 原卡 ID | 变体X"), {"R-X-01"})


def test_declared_variants_require_hld_coverage():
    text = HEAD + "| R-X-01 | 子流程 | MsgA | value | 需求 |\n"
    assert module.capacity_issues(text, {"R-X-01"}, {("R-X-01", "MsgA"): set()}) == []
    assert any("未承接" in item for item in module.capacity_issues(HEAD, {"R-X-01"}, {("R-X-01", "MsgA"): set()}))
    assert module.capacity_issues(HEAD, {"R-X-01"}, {}) == []


def test_each_declared_submission_requires_matching_hld_message():
    text = HEAD + "| R-X-01 | 子流程 | MsgA | value | 需求 |\n"
    assert module.capacity_issues(text, {"R-X-01"}, {("R-X-01", "MsgA"): set()}) == []
    errors = module.capacity_issues(text, {"R-X-01"}, {("R-X-01", "MsgA"): set(), ("R-X-01", "MsgB"): set()})
    assert any("MsgB" in issue and "未承接" in issue for issue in errors)


def test_each_submission_preserves_declared_fields():
    text = HEAD.replace("| request | value |", "| request | value, extra |") + "| R-X-01 | 子流程 | MsgA | value | 需求 |\n"
    expected = {("R-X-01", "MsgA"): {"value", "extra"}}
    assert any("extra" in issue and "缺" in issue for issue in module.capacity_issues(text, {"R-X-01"}, expected))
    text = text.replace("| 子流程 | MsgA | value |", "| 子流程 | MsgA | value, extra |")
    assert module.capacity_issues(text, {"R-X-01"}, expected) == []


def test_main_checks_hld_without_slots_or_registry(tmp_path, monkeypatch):
    import sys
    arch = tmp_path / "contract"
    arch.mkdir()
    (arch / "hld_proto.md").write_text(HEAD + "| R-X-01 | 子流程 | MsgA | value | 需求 |\n", encoding="utf-8")
    source = tmp_path / "source"
    source.mkdir()
    (source / "stage.md").write_text("# ST-001 阶段\n#### R-X-01 规则\n", encoding="utf-8")
    module.cards.copy_source(source, tmp_path / "brief")
    monkeypatch.setattr(sys, "argv", ["check", "--module-dir", str(tmp_path)])
    assert module.main() == 0
    (arch / "hld_proto.md").write_text(HEAD + "| R-X-01 | 子流程 | MsgA | missing | 需求 |\n", encoding="utf-8")
    assert module.main() == 1


def test_main_reports_hld_missing_variant(tmp_path, monkeypatch):
    import sys
    import yaml
    arch = tmp_path / "contract"
    runtime = arch / "runtime"
    runtime.mkdir(parents=True)
    (arch / "hld_proto.md").write_text(HEAD, encoding="utf-8")
    (runtime / "slots.yaml").write_text(yaml.safe_dump({"atoms": {"R-X-01": {
        "disposition": "要提交", "slots": ["variant:a:c"], "fields": {"variant:a:c": ["value"]}}}}), encoding="utf-8")
    (runtime / "registry.yaml").write_text(yaml.safe_dump({"protocol": [{"name": "MsgAC", "fields": ["value"]}]}), encoding="utf-8")
    source = tmp_path / "source"
    source.mkdir()
    (source / "stage.md").write_text("# ST-001 阶段\n#### R-X-01 规则\n", encoding="utf-8")
    module.cards.copy_source(source, tmp_path / "brief")
    monkeypatch.setattr(sys, "argv", ["check", "--module-dir", str(tmp_path)])
    assert module.main() == 1
    assert "未承接" in (runtime / "slot_capacity_check.md").read_text(encoding="utf-8")

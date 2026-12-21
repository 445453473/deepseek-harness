import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("tool_sc_cards", Path(__file__).with_name("tool-sc-cards.py"))
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def test_missing_analysis_rejected_and_source_changes_detected(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    stage = source / "ST-001.md"
    stage.write_text("# ST-001 阶段\n#### R-TEST-01 规则\n- **触发**：开始\n", encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    assert any("分析槽缺失" in item for item in tool.check(output))
    stage.write_text("# ST-001 修改\n", encoding="utf-8")
    assert any("源文件变化" in item for item in tool.check(output))


def test_complete_card_has_no_structural_errors(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    original = "# ST-001 阶段\n#### R-TEST-01 规则\n" + "".join(f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["R"])
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    extension = "".join(f"- **{key}**：已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    (output / "stages" / "ST-001.md").write_text(original + extension, encoding="utf-8")
    assert tool.check(output) == []


def test_clarification_slot_is_optional_and_must_be_last(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    original = "# ST-001 阶段\n#### R-TEST-01 规则\n" + "".join(f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["R"])
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    duty = "".join(f"- **{key}**：已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    (output / "stages" / "ST-001.md").write_text(original + duty + "- **澄清**：选定事实\n", encoding="utf-8")
    assert tool.check(output) == []
    (output / "stages" / "ST-001.md").write_text(original + duty + "- **澄清**：\n", encoding="utf-8")
    assert any("分析槽内容为空" in item for item in tool.check(output))
    (output / "stages" / "ST-001.md").write_text(original + "- **澄清**：选定事实\n" + duty, encoding="utf-8")
    assert any("分析槽缺失或顺序错误" in item for item in tool.check(output))


def test_config_id_is_not_a_missing_card(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    body = "- **触发**：开始（C-BANK-05），见 `R-MISS-01`\n"
    original = "# ST-001 阶段\n#### R-TEST-01 规则\n" + body + "".join(
        f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["R"] if key != "触发")
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    extension = "".join(f"- **{key}**：已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    (output / "stages" / "ST-001.md").write_text(original + extension, encoding="utf-8")
    errors = tool.check(output)
    assert any("应改为按照父类实现" in item and "R-MISS-01" in item for item in errors)
    assert any("应改为按照父类实现" in item and "C-BANK-05" in item for item in errors)
    assert not any("引用未找到" in item for item in errors)


def test_copy_rewrites_undeclared_config_id_and_keeps_declared(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    k_slots = (
        "- **取档键**：创房\n"
        "- **表**：\n\n| ID | 项 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n| C-SCORE-02 | 封顶 | 本场 | 胡牌 |\n"
        "- **表里没有的档**：沿用基座\n"
        "- **多档同时**：无\n"
    )
    f_body = "- **输入**：底分（C-SCORE-01），封顶（C-SCORE-02）\n" + "".join(
        f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["F"] if key != "输入")
    text = "# ST-001 阶段\n#### K-ROOM-01 房规\n" + k_slots + "#### F-SCORE-01 胡牌分数\n" + f_body
    (source / "ST-001.md").write_text(text, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    changes = tool.rewrite_copied_parent_refs(output, {})
    copied = (output / "stages" / "ST-001.md").read_text(encoding="utf-8")
    assert "C-SCORE-01" not in copied
    assert "C-SCORE-02" in copied
    assert "按照父类实现" in copied
    assert "C-SCORE-01" in (source / "ST-001.md").read_text(encoding="utf-8")
    assert any(row["id"] == "C-SCORE-01" and row["parent"] == "未找到" for row in changes)
    errors = tool.check(output, parent_roots=[], scope="source")
    assert not any("C-SCORE-01" in item or "原文未保真" in item for item in errors)


def test_parent_index_finds_config_table_ids(tmp_path):
    parent = tmp_path / "parent"
    parent.mkdir()
    (parent / "ST-002.md").write_text(
        "# ST-002 阶段\n| ID | 项 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n"
        "| C-SCORE-01 | 底分 | 本局 | 算分 |\n| C-DEAL-01 | 起手张数 | 本局 | 发牌 |\n",
        encoding="utf-8")
    index = tool.parent_card_index([("通用基座", parent)])
    assert index["C-SCORE-01"] == "通用基座"
    assert index["C-DEAL-01"] == "通用基座"


def test_copy_labels_parent_config_id_and_keeps_local_config_id(tmp_path):
    parent = tmp_path / "parent"
    parent.mkdir()
    (parent / "ST-002.md").write_text(
        "# ST-002 阶段\n| ID | 项 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n"
        "| C-SCORE-01 | 底分 | 本局 | 算分 |\n| C-SCORE-02 | 封顶 | 本局 | 算分 |\n",
        encoding="utf-8")
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    k_slots = (
        "- **取档键**：创房\n"
        "- **表**：\n\n| ID | 项 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n| C-SCORE-02 | 封顶 | 本场 | 胡牌 |\n"
        "- **表里没有的档**：沿用基座\n"
        "- **多档同时**：无\n"
    )
    f_body = "- **输入**：底分（C-SCORE-01），封顶（C-SCORE-02）\n" + "".join(
        f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["F"] if key != "输入")
    text = "# ST-001 阶段\n#### K-ROOM-01 房规\n" + k_slots + "#### F-SCORE-01 胡牌分数\n" + f_body
    (source / "ST-001.md").write_text(text, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    changes = tool.rewrite_copied_parent_refs(output, tool.parent_card_index([("通用基座", parent)]))
    copied = (output / "stages" / "ST-001.md").read_text(encoding="utf-8")
    assert "C-SCORE-01" not in copied
    assert "C-SCORE-02" in copied
    assert any(row["id"] == "C-SCORE-01" and row["parent"] == "通用基座" for row in changes)
    assert not any(row["id"] == "C-SCORE-02" for row in changes)


def test_parent_card_follows_parent_and_is_not_local(tmp_path):
    parent = tmp_path / "parent"
    parent.mkdir()
    parent_slots = "".join(f"- **{key}**：父类事实\n" for key in tool.cards.ORIGINAL_SLOTS["A"])
    (parent / "ST-008.md").write_text("# ST-008 阶段\n#### A-SCORE-01 飘分\n" + parent_slots, encoding="utf-8")
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    body = "- **步骤**：打开前是否仍飘 `A-SCORE-01`，见 `R-MISS-01`\n"
    original = "# ST-001 阶段\n#### T-TEST-01 时序\n" + body + "".join(
        f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["T"] if key != "步骤")
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    extension = "".join(f"- **{key}**：已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    (output / "stages" / "ST-001.md").write_text(original + extension, encoding="utf-8")
    errors = tool.check(output, parent_roots=[("系列", parent)])
    assert any("应改为按照父类实现" in item and "A-SCORE-01" in item and "系列已有" in item for item in errors)
    assert any("应改为按照父类实现" in item and "R-MISS-01" in item and "未找到" in item for item in errors)
    assert not any("系列已有" in item and "R-MISS-01" in item for item in errors)
    rewritten = tool.cards.normalize_parent_refs(original, {"A-SCORE-01", "R-MISS-01"})
    (output / "stages" / "ST-001.md").write_text(rewritten + extension, encoding="utf-8")
    rewritten_errors = tool.check(output, parent_roots=[("系列", parent)])
    assert not any("原文未保真" in item for item in rewritten_errors)
    assert not any("A-SCORE-01" in item or "R-MISS-01" in item for item in rewritten_errors)


def test_copy_rewrites_parent_refs_and_writes_report(tmp_path):
    parent = tmp_path / "parent"
    parent.mkdir()
    parent_slots = "".join(f"- **{key}**：父类事实\n" for key in tool.cards.ORIGINAL_SLOTS["R"])
    (parent / "ST-008.md").write_text("# ST-008 阶段\n#### R-BANK-03 定庄\n" + parent_slots, encoding="utf-8")
    source = tmp_path / "source"
    source.mkdir()
    body = "- **触发**：见 `R-BANK-03`，另见 `R-MISS-01`\n" + "".join(
        f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["R"] if key != "触发")
    original = "# ST-001 阶段\n#### R-TEST-01 规则\n" + body
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    plan = tool.cards.source_inventory(source)
    row = plan["files"][0]
    row.update(stage_line=1, cards=[{"id": "R-TEST-01", "start": 2, "end": 2 + len(tool.cards.ORIGINAL_SLOTS["R"])}])
    output = tmp_path / "output"
    tool.cards.copy_selected_source(source, output, plan)
    changes = tool.rewrite_copied_parent_refs(output, {"R-BANK-03": "系列"})
    copied = (output / "stages" / "ST-001.md").read_text(encoding="utf-8")
    assert "R-BANK-03" not in copied
    assert "R-MISS-01" not in copied
    assert copied.count("按照父类实现") >= 2
    assert "R-BANK-03" in (source / "ST-001.md").read_text(encoding="utf-8")
    report = (output / "runtime" / "parent_ref_rewrites.md").read_text(encoding="utf-8")
    assert "R-BANK-03" in report and "系列" in report and "按照父类实现" in report
    assert any(row["id"] == "R-BANK-03" and row["parent"] == "系列" for row in changes)
    assert any(row["id"] == "R-MISS-01" and row["parent"] == "未找到" for row in changes)
    extension = "".join(f"- **{key}**：已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    (output / "stages" / "ST-001.md").write_text(copied + extension, encoding="utf-8")
    errors = tool.check(output, parent_roots=[("系列", parent)], scope="duty")
    assert errors == []


def test_fgui_delivery_is_optional_tail_on_ui_cards(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    body = "".join(f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["V"])
    body += "- **FGUI交付**：\n  - **组件**：面板\n  - **控制器**：页\n  - **怎么用**：\n    - 设页 1\n"
    original = "# ST-001 阶段\n#### V-TEST-01 常显\n" + body
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    extension = "".join(f"- **{key}**：已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    (output / "stages" / "ST-001.md").write_text(original + extension, encoding="utf-8")
    assert tool.check(output) == []
    plain = "# ST-001 阶段\n#### V-TEST-02 无交付\n" + "".join(
        f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["V"])
    (source / "ST-001.md").write_text(plain, encoding="utf-8")
    plain_output = tmp_path / "plain"
    tool.cards.copy_source(source, plain_output)
    (plain_output / "stages" / "ST-001.md").write_text(plain + extension, encoding="utf-8")
    assert tool.check(plain_output) == []


def test_parent_class_host_is_not_an_external_card(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    slots = {"挂": "基座操作按钮。按钮组沿用父类，本局不重写"}
    original = "# ST-001 阶段\n#### I-HAND-02 失效按钮\n" + "".join(
        f"- **{key}**：{slots.get(key, '事实')}\n" for key in tool.cards.ORIGINAL_SLOTS["I"])
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    extension = "".join(f"- **{key}**：已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    (output / "stages" / "ST-001.md").write_text(original + extension, encoding="utf-8")
    assert tool.check(output) == []


def test_unnumbered_table_is_preserved_without_analysis(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    original = "# ST-001 阶段\n| 项 | 取值 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n| A | 1 | 局 | 开始 |\n| B | 2 | 局 | 开始 |\n"
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    assert tool.check(output) == []
    assert (output / "stages" / "ST-001.md").read_text(encoding="utf-8") == original


def test_multiline_extension_is_not_empty(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    original = "# ST-001 阶段\n#### R-TEST-01 规则\n" + "".join(f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["R"])
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    ext = "".join(f"- **{key}**：\n  已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    (output / "stages" / "ST-001.md").write_text(original + ext, encoding="utf-8")
    assert tool.check(output) == []


def test_index_is_not_input(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n## 基线\n- 目录：`knowledge/基线/`\n", encoding="utf-8")
    (source / "ST-001.md").write_text("# ST-001 阶段\n", encoding="utf-8")
    output = tmp_path / "output"
    manifest = tool.cards.copy_source(source, output)
    assert [item["path"] for item in manifest["files"]] == ["ST-001.md"]
    assert not (output / "stages" / "index.md").exists()
    assert tool.check(output) == []


def test_unnumbered_analysis_is_not_added(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    original = "# ST-001 阶段\n| 项 | 取值 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n| A | 1 | 局 | 开始 |\n| A | 2 | 局 | 开始 |\n"
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    block = "\n配置分析\n"
    for line in (4, 5):
        block += f"\n#### 配置：A\n- **来源文件**：ST-001.md\n- **原表行**：2\n- **原行**：{line}\n- **作用域**：局\n"
        block += "".join(f"- **{name}**：{'server' if name == '职责域' else '已分析'}\n" for name in tool.cards.EXTENSIONS)
    (output / "stages" / "ST-001.md").write_text(original + block, encoding="utf-8")
    assert any("原文未保真" in error for error in tool.check(output))


@pytest.mark.parametrize("removed", ["来源依据", "基线与差异分析", "职责域", "待确认"])
def test_removed_extensions_are_rejected(tmp_path, removed):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    original = "# ST-001 阶段\n#### R-TEST-01 规则\n" + "".join(f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["R"])
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    ext = "".join(f"- **{key}**：已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    dest = output / "stages" / "ST-001.md"
    dest.write_text(original + ext, encoding="utf-8")
    assert tool.check(output) == []
    dest.write_text(original + ext + f"- **{removed}**：不应追加\n", encoding="utf-8")
    assert any("分析槽缺失或顺序错误" in issue for issue in tool.check(output))


def test_blank_duty_is_detected_after_blank_lines(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "index.md").write_text("# 索引\n", encoding="utf-8")
    original = "# ST-001 阶段\n#### R-TEST-01 规则\n" + "".join(f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["R"])
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    ext = "".join(f"- **{key}**：{' ' if key == '服务端职责' else '已分析'}\n\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    (output / "stages" / "ST-001.md").write_text(original + ext, encoding="utf-8")
    assert any("分析槽内容为空" in issue for issue in tool.check(output))


def test_unnumbered_reference_is_not_a_requirement(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    original = "# ST-001 阶段\n| 项 | 取值 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n| A | 参见 R-OTHER-01 | 局 | 开始 |\n"
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    assert tool.check(output) == []


def test_selected_cards_keep_tables_and_reject_unnumbered_content(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    text = ("# ST-001 阶段\n无编号前言\n#### K-TEST-01 查表\n"
            "- **取档键**：条件\n- **表**：\n\n| 项 | 值 |\n| --- | --- |\n| 甲 | 1 |\n"
            "- **表里没有的档**：无\n- **多档同时**：取高\n"
            "无编号后记\n")
    (source / "stage.md").write_text(text, encoding="utf-8")
    (source / "only-config.md").write_text("# ST-002 配置\n无编号配置\n", encoding="utf-8")
    plan = tool.cards.source_inventory(source)
    row = next(row for row in plan["files"] if row["path"] == "stage.md")
    row.update(stage_line=1, cards=[{"id": "K-TEST-01", "start": 3, "end": 11}])
    output = tmp_path / "output"
    tool.cards.copy_selected_source(source, output, plan)
    dest = output / "stages" / "stage.md"
    copied = dest.read_text(encoding="utf-8")
    assert "| 甲 | 1 |" in copied
    assert "无编号前言" not in copied and "无编号后记" not in copied
    assert not (output / "stages" / "only-config.md").exists()
    ext = "".join(f"- **{key}**：已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    dest.write_text(copied + ext, encoding="utf-8")
    assert tool.check(output) == []
    dest.write_text(copied + ext + "无编号后记\n", encoding="utf-8")
    assert any("原文未保真" in issue for issue in tool.check(output))


def test_selection_rejects_missing_cards_stale_files_and_overlap(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    path = source / "stage.md"
    path.write_text("# ST-001 阶段\n#### R-X-01 甲\n- **触发**：甲\n#### R-X-02 乙\n- **触发**：乙\n", encoding="utf-8")
    plan = tool.cards.source_inventory(source)
    row = plan["files"][0]
    row.update(stage_line=1, cards=[{"id": "R-X-01", "start": 2, "end": 3}])
    with pytest.raises(ValueError, match="清单不完整"):
        tool.cards.copy_selected_source(source, tmp_path / "output", plan)
    row["cards"].append({"id": "R-X-02", "start": 4, "end": 5})
    row["cards"][0]["end"] = 4
    with pytest.raises(ValueError, match="范围无效"):
        tool.cards.copy_selected_source(source, tmp_path / "output", plan)
    row["cards"][0]["end"] = 3
    path.write_text(path.read_text(encoding="utf-8") + "变更\n", encoding="utf-8")
    with pytest.raises(ValueError, match="哈希变化"):
        tool.cards.copy_selected_source(source, tmp_path / "output", plan)


def test_all_unnumbered_source_does_not_create_output(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "stage.md").write_text("# ST-001 阶段\n无编号需求\n", encoding="utf-8")
    with pytest.raises(ValueError, match="没有编号需求卡"):
        tool.cards.copy_selected_source(source, tmp_path / "output", tool.cards.source_inventory(source))
    assert not (tmp_path / "output").exists()


def test_cli_inventory_copy_and_check(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    text = "# ST-001 阶段\n不复制\n#### R-TEST-01 卡\n" + "".join(
        f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["R"])
    (source / "stage.md").write_text(text, encoding="utf-8")
    output = tmp_path / "output"
    command = [sys.executable, str(Path(__file__).with_name("tool-sc-cards.py")),
               "--source", str(source), "--output", str(output)]
    inventory = subprocess.run(command + ["inventory"], capture_output=True, text=True, encoding="utf-8", check=True)
    plan = json.loads(inventory.stdout)
    plan["files"][0].update(stage_line=1, cards=[{"id": "R-TEST-01", "start": 3, "end": 8}])
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
    subprocess.run(command + ["copy", "--plan", str(plan_path)], capture_output=True, text=True, encoding="utf-8", check=True)
    dest = output / "stages" / "stage.md"
    extension = "".join(f"- **{key}**：已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    dest.write_text(dest.read_text(encoding="utf-8") + extension, encoding="utf-8")
    subprocess.run(command + ["check"], capture_output=True, text=True, encoding="utf-8", check=True)


def test_source_scope_checks_original_cards_without_analysis_slots(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    original = "# ST-001 阶段\n#### R-TEST-01 规则\n" + "".join(
        f"- **{key}**：事实\n" for key in tool.cards.ORIGINAL_SLOTS["R"])
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    assert tool.check(output, scope="source") == []
    assert any("分析槽缺失" in item for item in tool.check(output, scope="full"))
    broken = "# ST-001 阶段\n#### R-TEST-01 规则\n- **触发**：见 `R-MISS-01`\n"
    (source / "ST-001.md").write_text(broken, encoding="utf-8")
    broken_output = tmp_path / "broken"
    tool.cards.copy_source(source, broken_output)
    errors = tool.check(broken_output, scope="source")
    assert any("原槽缺失或顺序错误" in item for item in errors)
    assert any("应改为按照父类实现" in item and "R-MISS-01" in item for item in errors)
    assert not any("分析槽" in item for item in errors)


def test_duty_scope_only_checks_the_appended_slots(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    original = "# ST-001 阶段\n#### R-TEST-01 规则\n- **触发**：见 `R-MISS-01`\n"
    (source / "ST-001.md").write_text(original, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    extension = "".join(f"- **{key}**：已分析\n" for key in tool.cards.DELIVERY_EXTENSIONS)
    dest = output / "stages" / "ST-001.md"
    dest.write_text(original + extension, encoding="utf-8")
    assert tool.check(output, scope="duty") == []
    assert any("应改为按照父类实现" in item and "R-MISS-01" in item for item in tool.check(output, scope="full"))
    dest.write_text(original + extension.replace("已分析", " ", 1), encoding="utf-8")
    assert any("分析槽内容为空" in item for item in tool.check(output, scope="duty"))
    dest.write_text(original.replace("见 `R-MISS-01`", "改过的事实") + extension, encoding="utf-8")
    duty_errors = tool.check(output, scope="duty")
    assert any("原文未保真" in item for item in duty_errors)
    assert not any("引用未找到" in item or "原槽缺失" in item or "源文件变化" in item for item in duty_errors)


def test_cli_copy_requires_explicit_numbered_card_selection(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    config = ("# ST-001 阶段\n\n| 项 | 取值 | 作用域 | 何时生效 |\n"
              "| --- | --- | --- | --- |\n| A | 1 | 局 | 开始 |\n")
    (source / "配置.md").write_text(config, encoding="utf-8")
    (source / "卡片.md").write_text("# ST-002 阶段\n#### R-X-01 卡\n", encoding="utf-8")
    output = tmp_path / "output"
    command = [sys.executable, str(Path(__file__).with_name("tool-sc-cards.py")), "copy",
               "--source", str(source), "--output", str(output)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode != 0 and "--plan" in result.stdout
    assert not output.exists()


def test_t_and_k_allow_optional_acceptance_slot(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    t_slots = list(tool.cards.ORIGINAL_SLOTS["T"]) + ["验收"]
    k_slots = list(tool.cards.ORIGINAL_SLOTS["K"]) + ["验收"]
    text = (
        "# ST-001 阶段\n"
        "#### T-TEST-01 时序\n" + "".join(f"- **{key}**：事实\n" for key in t_slots) +
        "#### K-TEST-01 查表\n" + "".join(f"- **{key}**：事实\n" for key in k_slots)
    )
    (source / "ST-001.md").write_text(text, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    assert tool.check(output, scope="source") == []


def test_t_rejects_out_of_order_acceptance_slot(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    slots = ["验收"] + list(tool.cards.ORIGINAL_SLOTS["T"])
    text = "# ST-001 阶段\n#### T-TEST-01 时序\n" + "".join(f"- **{key}**：事实\n" for key in slots)
    (source / "ST-001.md").write_text(text, encoding="utf-8")
    output = tmp_path / "output"
    tool.cards.copy_source(source, output)
    errors = tool.check(output, scope="source")
    assert any("原槽缺失或顺序错误" in item for item in errors)

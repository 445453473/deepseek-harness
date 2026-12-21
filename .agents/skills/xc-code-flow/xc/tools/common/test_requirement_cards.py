import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("requirement_cards", Path(__file__).with_name("requirement_cards.py"))
cards = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cards)


def test_multiline_card_and_config_are_preserved():
    text = "# ST-001 测试\n\n| 项 | 取值 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n| 选项 | 甲 | 本局 | 开始 |\n\n#### R-X-01 判定\n\n- **触发**：发生\n- **条件**：\n  | 值 | 结果 |\n  | --- | --- |\n  | 甲 | 是 |\n- **否则**：否\n- **结果**：通过\n- **验收**：甲\n"
    parsed = cards.parse_document(text, "ST-001.md")
    assert parsed["cards"][0]["id"] == "R-X-01"
    assert "| 甲 | 是 |" in parsed["cards"][0]["original"]
    assert parsed["config"][0]["item"] == "选项"
    assert parsed["config"][0]["scope"] == "本局"


def test_duplicate_ids_are_reported_across_files():
    a = cards.parse_document("# ST-001 测试\n#### R-X-01 判定\n", "a.md")
    b = cards.parse_document("# ST-002 测试\n#### R-X-01 判定\n", "b.md")
    assert cards.duplicate_ids([a, b]) == ["R-X-01"]


def test_copy_refuses_non_structured_and_existing_output(tmp_path):
    source = tmp_path / "input"
    source.mkdir()
    (source / "index.md").write_text("# 输入\n", encoding="utf-8")
    with pytest.raises(ValueError, match="结构化"):
        cards.copy_source(source, tmp_path / "output")
    (source / "ST-001.md").write_text("# ST-001 阶段\n", encoding="utf-8")
    output = tmp_path / "output"
    cards.copy_source(source, output)
    with pytest.raises(ValueError, match="已存在"):
        cards.copy_source(source, output)


def test_original_text_requires_exact_preservation():
    original = "# ST-001 测试\n\n#### R-X-01 判定\n\n- **触发**：事件\n"
    extended = original + "- **来源依据**：ST-001.md R-X-01\n"
    assert cards.original_preserved(original, extended)
    assert not cards.original_preserved(original, extended.replace("事件", "改动"))


def test_parent_ref_normalizes_to_parent_phrase():
    original = "- **步骤**：打开前是否仍飘 `A-SCORE-01`，见 `R-MISS-01`\n"
    rewritten = "- **步骤**：打开前是否仍飘 按照父类实现，见 `R-MISS-01`\n"
    parent_ids = {"A-SCORE-01"}
    assert cards.normalize_parent_refs(original, parent_ids) == cards.normalize_parent_refs(rewritten, parent_ids)
    assert cards.original_preserved(
        cards.normalize_parent_refs(original, parent_ids),
        cards.normalize_parent_refs(rewritten, parent_ids))
    assert not cards.original_preserved(
        cards.normalize_parent_refs(original, parent_ids),
        cards.normalize_parent_refs(rewritten.replace("打开前", "结束后"), parent_ids))


def test_nested_files_and_hash_change(tmp_path):
    source = tmp_path / "input"
    (source / "sub").mkdir(parents=True)
    (source / "index.md").write_text("# 来源\n", encoding="utf-8")
    (source / "sub" / "ST-001.md").write_text("# ST-001 阶段\n", encoding="utf-8")
    manifest = cards.copy_source(source, tmp_path / "out")
    assert [x["path"] for x in manifest["files"]] == ["sub/ST-001.md"]
    assert (tmp_path / "out" / "stages" / "sub" / "ST-001.md").is_file()
    (source / "index.md").write_text("# 已变更\n", encoding="utf-8")
    assert not cards.verify_sources(source, manifest)
    (source / "sub" / "ST-001.md").write_text("# ST-001 更新\n", encoding="utf-8")
    assert cards.verify_sources(source, manifest) == ["sub/ST-001.md"]


@pytest.mark.parametrize("prefix", list("RTNMFKPVIA"))
def test_ten_card_types_keep_original_ids(prefix):
    parsed = cards.parse_document(f"# ST-001 阶段\n#### {prefix}-TEST-01 标题\n", "ST-001.md")
    assert parsed["cards"][0]["id"] == f"{prefix}-TEST-01"


def test_fenced_markdown_is_not_a_card():
    text = "# ST-001 阶段\n```md\n#### R-EXAMPLE-01 示例\n```\n#### R-REAL-01 正文\n"
    assert [c["id"] for c in cards.parse_document(text, "x.md")["cards"]] == ["R-REAL-01"]


def test_overlapping_baseline_id_is_not_a_duplicate():
    current = cards.parse_document("# ST-001 阶段\n#### R-X-01 差异\n", "current.md")
    baseline = cards.parse_document("# ST-001 阶段\n#### R-X-01 基线\n", "baseline.md")
    assert cards.duplicate_ids([current]) == []
    assert cards.duplicate_ids([baseline]) == []


def test_config_after_card_is_parsed():
    text = "# ST-001 阶段\n#### R-X-01 卡\n- **触发**：开始\n\n## 配置\n| 项 | 取值 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n| A | 1 | 局 | 开始 |\n"
    assert cards.parse_document(text, "x.md")["config"][0]["item"] == "A"


def test_copy_only_includes_markdown_and_ignores_other_files(tmp_path):
    source = tmp_path / "input"
    source.mkdir()
    (source / "index.md").write_text("# 输入\n", encoding="utf-8")
    (source / "ST-001.md").write_text("# ST-001 阶段\n", encoding="utf-8")
    (source / "attachment.csv").write_bytes(b"a,b\n1,2\n")
    manifest = cards.copy_source(source, tmp_path / "output")
    assert [row["path"] for row in manifest["files"]] == ["ST-001.md"]
    assert not (tmp_path / "output" / "stages" / "attachment.csv").exists()
    (source / "attachment.csv").write_bytes(b"modified")
    assert cards.verify_sources(source, manifest) == []


def test_markdown_addition_invalidates_input_fingerprint(tmp_path):
    source = tmp_path / "input"
    source.mkdir()
    (source / "ST-001.md").write_text("# ST-001 阶段\n", encoding="utf-8")
    manifest = cards.copy_source(source, tmp_path / "output")
    (source / "ST-002.md").write_text("# ST-002 阶段\n", encoding="utf-8")
    assert cards.verify_sources(source, manifest) == ["ST-002.md"]


def test_analysis_content_can_be_multiline_but_original_is_exact():
    original = "# ST-001 阶段\n#### R-X-01 标题\n- **触发**：事件\n"
    expanded = original + "- **来源依据**：\n  第一行\n  第二行\n"
    assert cards.original_preserved(original, expanded)
    assert not cards.original_preserved(original, expanded.replace("事件", "修改"))


def test_card_boundary_stops_at_any_heading():
    text = "# ST-001 阶段\n#### R-X-01 标题\n- **触发**：事件\n## 后续\n说明\n"
    assert "## 后续" not in cards.parse_document(text, "x.md")["cards"][0]["original"]


def test_duplicate_configuration_location_requires_disambiguation():
    rows = [{"path": "a.md", "table_line": 3, "item": "开关", "scope": "本局", "line": 5},
            {"path": "a.md", "table_line": 3, "item": "开关", "scope": "本局", "line": 6}]
    assert cards.duplicate_config_locations(rows) == [("a.md", 3, "开关", "本局")]


def test_reference_extraction_does_not_include_card_header():
    text = "# ST-001 阶段\n#### R-X-01 标题\n- **条件**：见 `R-Y-02`\n"
    parsed = cards.parse_document(text, "x.md")
    assert parsed["cards"][0]["references"] == ["R-Y-02"]


def test_reject_unrecognized_insertions_after_an_extension():
    original = "# ST-001 阶段\n#### R-X-01 标题\n- **触发**：事件\n"
    expanded = original + "- **来源依据**：来源\n  注入一段原文之外的说明\n"
    assert cards.original_preserved(original, expanded)
    assert not cards.original_preserved(original, expanded + "未缩进的额外正文\n")


def test_copied_unlisted_file_is_detectable(tmp_path):
    source = tmp_path / "input"
    source.mkdir()
    (source / "index.md").write_text("# 输入\n", encoding="utf-8")
    (source / "ST-001.md").write_text("# ST-001 阶段\n", encoding="utf-8")
    manifest = cards.copy_source(source, tmp_path / "output")
    (tmp_path / "output" / "stages" / "extra.md").write_text("其他", encoding="utf-8")
    assert cards.verify_copies(tmp_path / "output", manifest) == ["extra.md"]


def test_slot_values_keep_tables_and_separate_analysis():
    text = ("# ST-001 阶段\n#### K-TEST-01 查表\n"
            "- **取档键**：条件\n- **表**：\n  | 条件 | 值 |\n  | --- | --- |\n  | 甲 | 1 |\n"
            "- **来源依据**：ST-001.md:2\n")
    card = cards.parse_document(text, "ST-001.md")["cards"][0]
    assert "| 甲 | 1 |" in card["original_fields"]["表"]
    assert card["analysis_fields"]["来源依据"] == "ST-001.md:2"
    assert "来源依据" not in card["original_fields"]


def test_configuration_row_references_are_extracted():
    text = "# ST-001 阶段\n| 项 | 取值 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n| A | 见 `R-X-01` | 局 | 开始 |\n"
    assert cards.parse_document(text, "x.md")["config"][0]["references"] == ["R-X-01"]


def test_card_identifier_may_have_longer_prefix():
    text = "# ST-001 阶段\n#### RULE-CHECK-01 标题\n- **触发**：开始\n"
    assert cards.parse_document(text, "x.md")["cards"][0]["id"] == "RULE-CHECK-01"


def test_library_lookup_prefers_current_card_and_returns_file_position(tmp_path):
    current, baseline = tmp_path / "current", tmp_path / "baseline"
    current.mkdir()
    baseline.mkdir()
    (current / "ST-001.md").write_text("# ST-001 阶段\n#### R-X-01 差异\n- **触发**：新\n", encoding="utf-8")
    (baseline / "ST-001.md").write_text("# ST-001 阶段\n#### R-X-01 基线\n- **触发**：旧\n#### R-Y-01 其他\n- **触发**：基线\n", encoding="utf-8")
    libraries = [cards.read_library(current), cards.read_library(baseline)]
    found = cards.find_card(libraries, "R-X-01")
    assert found["title"] == "差异"
    assert found["path"] == "ST-001.md"
    assert found["line"] == 2
    assert cards.find_card(libraries, "R-Y-01")["title"] == "其他"
    assert cards.find_card(libraries, "R-NOT-01") is None


def test_library_rejects_duplicate_id_within_one_scope(tmp_path):
    (tmp_path / "one.md").write_text("# ST-001 阶段\n#### R-X-01 甲\n", encoding="utf-8")
    (tmp_path / "two.md").write_text("# ST-002 阶段\n#### R-X-01 乙\n", encoding="utf-8")
    with pytest.raises(ValueError, match="重复卡 ID"):
        cards.read_library(tmp_path)


def test_config_lookup_reports_ambiguity_instead_of_guessing(tmp_path):
    text = "# ST-001 阶段\n| 项 | 取值 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n| A | 1 | 局 | 开始 |\n| A | 2 | 局 | 开始 |\n"
    (tmp_path / "ST-001.md").write_text(text, encoding="utf-8")
    docs = cards.read_library(tmp_path)
    with pytest.raises(ValueError, match="歧义"):
        cards.find_config(docs, "ST-001.md", 2, "A", "局")
    assert cards.find_config(docs, "ST-001.md", 2, "A", "局", 5)["row"]["取值"] == "2"


def test_crlf_and_no_final_newline_survive_extension():
    original = "# ST-001 阶段\r\n#### R-X-01 标题\r\n- **触发**：事件"
    extended = original + "\r\n- **来源依据**：原文\r\n"
    assert cards.original_preserved(original, extended)


def test_copy_rejects_source_under_existing_output_parent(tmp_path):
    output = tmp_path / "output"
    source = output / "source"
    source.mkdir(parents=True)
    (source / "index.md").write_text("# 输入\n", encoding="utf-8")
    (source / "ST-001.md").write_text("# ST-001 阶段\n", encoding="utf-8")
    with pytest.raises(ValueError):
        cards.copy_source(source, output)


def test_parse_table_location_includes_nearest_title():
    text = "# ST-001 阶段\n## 参数表\n| 项 | 取值 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n| A | 1 | 局 | 开始 |\n"
    row = cards.parse_document(text, "ST-001.md")["config"][0]
    assert row["table_title"] == "参数表"
    assert row["table_line"] == 3


def test_config_table_in_fenced_example_is_not_a_real_table():
    text = "# ST-001 阶段\n```md\n| 项 | 取值 | 作用域 | 何时生效 |\n| --- | --- | --- | --- |\n| A | 1 | 局 | 开始 |\n```\n"
    assert cards.parse_document(text, "ST-001.md")["config"] == []


def test_fgui_nested_fields_are_not_original_slots():
    text = (
        "# ST-001 阶段\n#### V-X-01 标识\n"
        "- **挂**：T-X-01\n- **出现条件**：发牌\n- **位置**：头像上\n"
        "- **文案格式**：无\n- **不出现**：不发牌\n- **保持到**：结束\n"
        "- **FGUI交付**：\n"
        "  - **组件**：`PlayerPanel`\n"
        "  - **控制器**：`C_PigTag`\n"
        "  - **怎么用**：\n"
        "    - 设页 1\n"
    )
    card = cards.parse_document(text, "ST-001.md")["cards"][0]
    names = [name for name, _ in card["slots"]]
    assert names == ["挂", "出现条件", "位置", "文案格式", "不出现", "保持到", "FGUI交付"]
    assert "组件" not in names
    assert "`PlayerPanel`" in card["original_fields"]["FGUI交付"]
    assert "`C_PigTag`" in card["original_fields"]["FGUI交付"]


def test_slot_inside_fenced_example_is_not_a_card_field():
    text = "# ST-001 阶段\n#### R-X-01 卡\n- **触发**：开始\n```md\n- **条件**：示例\n```\n- **条件**：实际\n"
    card = cards.parse_document(text, "ST-001.md")["cards"][0]
    assert [name for name, _ in card["slots"]] == ["触发", "条件"]
    assert card["original_fields"]["条件"] == "实际"


def test_heading_inside_fence_does_not_end_card():
    text = "# ST-001 阶段\n#### R-X-01 卡\n- **触发**：开始\n```md\n## 示例\n```\n- **条件**：实际\n"
    card = cards.parse_document(text, "ST-001.md")["cards"][0]
    assert card["original_fields"]["条件"] == "实际"


def test_copy_accepts_existing_stage_runtime_without_overwriting_it(tmp_path):
    source, output = tmp_path / "source", tmp_path / "output"
    source.mkdir()
    (source / "index.md").write_text("# 输入\n", encoding="utf-8")
    (source / "ST-001.md").write_text("# ST-001 阶段\n", encoding="utf-8")
    (output / "runtime").mkdir(parents=True)
    (output / "runtime" / "marker.txt").write_text("保留", encoding="utf-8")
    cards.copy_source(source, output)
    assert (output / "runtime" / "marker.txt").read_text(encoding="utf-8") == "保留"


def test_library_does_not_read_index(tmp_path):
    (tmp_path / "index.md").write_bytes(b"\xff\xfe\xff")
    (tmp_path / "ST-001.md").write_text("# ST-001 阶段\n", encoding="utf-8")
    assert [doc["path"] for doc in cards.read_library(tmp_path)] == ["ST-001.md"]
    assert cards.copy_source(tmp_path, tmp_path.parent / (tmp_path.name + "-output"))["files"][0]["path"] == "ST-001.md"


def test_config_analysis_preserves_declared_location_and_multiline_fields():
    text = ("# ST-001 阶段\n配置分析\n\n#### 配置：选项\n"
            "- **来源文件**：子目录/ST-001.md\n- **原表行**：4\n- **原行**：6\n"
            "- **作用域**：本局\n- **来源依据**：来源\n"
            "- **服务端职责**：首行\n  第二行\n")
    result = cards.parse_document(text, "子目录/ST-001.md")
    assert result["config_analysis"] == [{
        "path": "子目录/ST-001.md", "table_line": 4, "line": 6,
        "item": "选项", "scope": "本局", "analysis_line": 4,
        "analysis_fields": {"来源依据": "来源", "服务端职责": "首行\n  第二行"},
    }]


def test_config_analysis_reports_invalid_location():
    text = "# ST-001 阶段\n配置分析\n#### 配置：选项\n- **原表行**：不明\n"
    with pytest.raises(ValueError, match="配置分析来源定位"):
        cards.parse_document(text, "ST-001.md")


def test_read_delivery_preserves_delivered_configuration_and_analysis(tmp_path):
    source = tmp_path / "原文"
    source.mkdir()
    original = ("# ST-001 阶段\n\n| 项 | 取值 | 作用域 | 何时生效 |\n"
                "| --- | --- | --- | --- |\n| A | 1 | 本局 | 开始 |\n"
                "\n#### R-X-01 标题\n- **触发**：开始\n")
    (source / "阶段.md").write_text(original, encoding="utf-8")
    output = tmp_path / "1-spec"
    cards.copy_source(source, output)
    extension = "\n".join(f"- **{name}**：值" for name in cards.EXTENSIONS)
    config = ("\n配置分析\n#### 配置：A\n- **来源文件**：阶段.md\n"
              "- **原表行**：3\n- **原行**：5\n- **作用域**：本局\n" + extension + "\n")
    (output / "stages/阶段.md").write_text(original + extension + "\n" + config, encoding="utf-8")
    docs = cards.read_delivery(output)
    assert docs[0]["cards"][0]["id"] == "R-X-01"
    assert docs[0]["config"][0]["row"]["取值"] == "1"
    assert docs[0]["config_analysis"][0]["item"] == "A"
    assert docs[0]["config_analysis"][0]["analysis_fields"]["服务端职责"] == "值"


def test_read_delivery_rejects_missing_or_mismatched_source(tmp_path):
    spec = tmp_path / "1-spec"
    (spec / "stages").mkdir(parents=True)
    (spec / "source_manifest.json").write_text('{"version": 1}', encoding="utf-8")
    with pytest.raises(ValueError, match="版本"):
        cards.read_delivery(spec)


def test_config_analysis_stops_at_next_section():
    text = ("# ST-001 阶段\n配置分析\n#### 配置：A\n"
            "- **来源文件**：ST-001.md\n- **原表行**：2\n- **原行**：4\n- **作用域**：局\n"
            "- **来源依据**：来源\n## 后续\n- **待确认**：其他内容\n")
    row = cards.parse_document(text, "ST-001.md")["config_analysis"][0]
    assert row["analysis_fields"] == {"来源依据": "来源"}


def test_config_analysis_blank_line_after_heading_is_supported():
    text = ("# ST-001 阶段\n配置分析\n\n#### 配置：A\n\n"
            "- **来源文件**：ST-001.md\n- **原表行**：2\n- **原行**：4\n- **作用域**：局\n")
    rows = cards.parse_document(text, "ST-001.md")["config_analysis"]
    assert len(rows) == 1
    assert rows[0]["item"] == "A"


def test_config_analysis_detects_multiple_blank_separated_blocks():
    text = ("# ST-001 阶段\n配置分析\n\n"
            "#### 配置：A\n\n- **来源文件**：ST-001.md\n- **原表行**：2\n- **原行**：4\n- **作用域**：局\n\n"
            "#### 配置：B\n\n- **来源文件**：ST-001.md\n- **原表行**：2\n- **原行**：5\n- **作用域**：局\n")
    assert [row["item"] for row in cards.parse_document(text, "ST-001.md")["config_analysis"]] == ["A", "B"]


def test_delivery_selected_ranges_ignore_unselected_table(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    text = ("# ST-001 阶段\n| 项 | 作用域 | 何时生效 |\n| --- | --- | --- |\n| A | 局 | 开始 |\n"
            "#### R-X-01 标题\n- **触发**：开始\n")
    (source / "阶段.md").write_text(text, encoding="utf-8")
    plan = cards.source_inventory(source)
    plan["files"][0].update({"stage_line": 1, "cards": [{"id": "R-X-01", "start": 5, "end": 6}]})
    output = tmp_path / "1-spec"
    cards.copy_selected_source(source, output, plan)
    docs = cards.read_delivery(output)
    assert docs[0]["cards"][0]["id"] == "R-X-01"
    assert docs[0]["config"] == []


def test_delivery_selected_ranges_ignore_injected_configuration(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "阶段.md").write_text("# ST-001 阶段\n#### R-X-01 标题\n- **触发**：开始\n", encoding="utf-8")
    plan = cards.source_inventory(source)
    plan["files"][0].update({"stage_line": 1, "cards": [{"id": "R-X-01", "start": 2, "end": 3}]})
    output = tmp_path / "1-spec"
    cards.copy_selected_source(source, output, plan)
    stage = output / "stages/阶段.md"
    stage.write_text(stage.read_text(encoding="utf-8") +
                     "\n## 配置\n| 项 | 作用域 | 何时生效 |\n| --- | --- | --- |\n| A | 局 | 开始 |\n",
                     encoding="utf-8")
    assert cards.read_delivery(output)[0]["config"] == []


def test_config_locations_remain_original_after_card_analysis(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    text = ("# ST-001 阶段\n#### R-X-01 标题\n- **触发**：开始\n"
            "## 配置\n| 项 | 作用域 | 何时生效 |\n| --- | --- | --- |\n| A | 局 | 开始 |\n")
    (source / "阶段.md").write_text(text, encoding="utf-8")
    output = tmp_path / "1-spec"
    cards.copy_source(source, output)
    stage = output / "stages/阶段.md"
    stage.write_text(text.replace("## 配置", "- **服务端职责**：分析\n## 配置"), encoding="utf-8")
    row = cards.read_delivery(output)[0]["config"][0]
    assert (row["table_line"], row["line"]) == (5, 7)
    stage.write_text(stage.read_text(encoding="utf-8").replace("| A | 局 |", "| B | 局 |"), encoding="utf-8")
    with pytest.raises(ValueError, match="配置原行"):
        cards.read_delivery(output)


def test_delivery_selected_ranges_detect_changed_or_extra_card(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "阶段.md").write_text("# ST-001 阶段\n#### R-X-01 标题\n- **触发**：开始\n", encoding="utf-8")
    plan = cards.source_inventory(source)
    plan["files"][0].update({"stage_line": 1, "cards": [{"id": "R-X-01", "start": 2, "end": 3}]})
    output = tmp_path / "1-spec"
    cards.copy_selected_source(source, output, plan)
    stage = output / "stages/阶段.md"
    stage.write_text(stage.read_text(encoding="utf-8") + "\n#### R-X-02 多余\n", encoding="utf-8")
    with pytest.raises(ValueError, match="卡片"):
        cards.read_delivery(output)


def test_delivery_works_after_source_directory_is_unavailable(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    original = source / "阶段.md"
    original.write_text("# ST-001 阶段\n#### R-X-01 标题\n- **触发**：开始\n", encoding="utf-8")
    plan = cards.source_inventory(source)
    plan["files"][0].update({"stage_line": 1, "cards": [{"id": "R-X-01", "start": 2, "end": 3}]})
    output = tmp_path / "1-spec"
    cards.copy_selected_source(source, output, plan)
    original.unlink()
    source.rmdir()
    assert cards.read_delivery(output)[0]["cards"][0]["id"] == "R-X-01"

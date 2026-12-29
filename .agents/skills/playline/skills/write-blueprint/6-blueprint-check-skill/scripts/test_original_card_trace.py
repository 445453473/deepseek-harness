import importlib.util
import json
from pathlib import Path
import pytest


SCRIPT = Path(__file__).with_name("tool-dd-check-blueprint.py")
SPEC = importlib.util.spec_from_file_location("blueprint_original_cards", SCRIPT)
BLUEPRINT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BLUEPRINT)


def test_original_cards_drive_trace_and_both_is_server(tmp_path):
    spec = tmp_path / "brief"
    stages = spec / "stages" / "子目录"
    stages.mkdir(parents=True)
    (spec / "source_manifest.json").write_text(json.dumps({
        "version": 2, "files": [{"path": "子目录/原名.md"}]
    }), encoding="utf-8")
    (stages / "原名.md").write_text(
        "# ST-001 阶段\n#### R-TEST-01 规则\n- **职责域**：both\n- **服务端职责**：判定\n"
        "#### V-TEST-02 表现\n- **职责域**：client\n- **服务端职责**：无\n", encoding="utf-8")
    items = {item["id"]: item for item in BLUEPRINT.collect_spec_items(spec)}
    assert set(items) == {"R-TEST-01", "V-TEST-02"}
    assert BLUEPRINT.spec_item_is_server(items["R-TEST-01"])
    assert not BLUEPRINT.spec_item_is_server(items["V-TEST-02"])
    (stages / "原名.md").write_text(
        (stages / "原名.md").read_text(encoding="utf-8")
        + "#### V-TEST-03 表现\n- **职责域**：both\n- **服务端职责**：服务端不参与：只做表现\n"
        + "#### V-TEST-04 下发\n- **职责域**：both\n- **服务端职责**：下发结果，播放由客户端完成，服务端不参与\n",
        encoding="utf-8")
    more = {item["id"]: item for item in BLUEPRINT.collect_spec_items(spec)}
    assert not BLUEPRINT.spec_item_is_server(more["V-TEST-03"])
    assert BLUEPRINT.spec_item_is_server(more["V-TEST-04"])
    assert BLUEPRINT.SPEC_ID_RE.findall("`R-TEST-01` 和 `V-TEST-02`") == ["R-TEST-01", "V-TEST-02"]
    server = tmp_path / "blueprint" / "server"
    server.mkdir(parents=True)
    output = server / "dd_logic.md"
    output.write_text("## 1. 清单\n| 原子项 ID | 一句话 |\n| --- | --- |\n| `R-TEST-01` | 规则 |\n", encoding="utf-8")
    assert BLUEPRINT.scope_gaps(output, tmp_path) == []
    output.write_text(output.read_text(encoding="utf-8").replace("R-TEST-01", "R-OTHER-99"), encoding="utf-8")
    assert BLUEPRINT.scope_gaps(output, tmp_path)


def test_publish_tables_keep_column_counts():
    server = SCRIPT.parents[2]
    for path in server.glob("*/references/publish/tpl-dd-pub-*.md"):
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        for index, line in enumerate(lines[:-1]):
            if not line.startswith("| 原子项 ID |"):
                continue
            width = len(line.strip("|").split("|"))
            assert len(lines[index + 1].strip("|").split("|")) == width, str(path)
            if index + 2 < len(lines) and lines[index + 2].startswith("|"):
                assert len(lines[index + 2].strip("|").split("|")) == width, str(path)


def test_delivery_version_does_not_fall_back_to_old_cache(tmp_path):
    spec = tmp_path / "brief"
    runtime = spec / "runtime"
    runtime.mkdir(parents=True)
    (spec / "source_manifest.json").write_text('{"version": 1}', encoding="utf-8")
    (runtime / "spec_items.json").write_text('{"items": [{"id": "OLD-001"}]}', encoding="utf-8")
    with pytest.raises(ValueError, match="版本"):
        BLUEPRINT.collect_spec_items(spec)


def test_unnumbered_content_is_not_a_requirement(tmp_path):
    spec = tmp_path / "brief"
    stages = spec / "stages"
    stages.mkdir(parents=True)
    (spec / "source_manifest.json").write_text(json.dumps({"version": 2, "files": [{"path": "阶段.md"}]}), encoding="utf-8")
    (stages / "阶段.md").write_text(
        "# ST-001 阶段\n说明文字\n| 项 | 作用域 | 何时生效 |\n| --- | --- | --- |\n| 示例 | 局 | 开始 |\n"
        "#### R-TEST-01 规则\n- **职责域**：server\n- **服务端职责**：判定\n", encoding="utf-8")
    assert [item["id"] for item in BLUEPRINT.collect_spec_items(spec)] == ["R-TEST-01"]


def test_no_code_only_comes_from_design_binding(tmp_path):
    arch = tmp_path / "contract/runtime"
    arch.mkdir(parents=True)
    (arch / "bindings.yaml").write_text(
        "atoms:\n  R-TEST-01:\n    no_code: 概要原因\n", encoding="utf-8")
    assert BLUEPRINT._no_code_atoms(tmp_path) == set()
    runtime = tmp_path / "blueprint/runtime"
    runtime.mkdir(parents=True)
    (runtime / "bindings.yaml").write_text(
        "atoms:\n  R-TEST-02:\n    no_code: 详设原因\n", encoding="utf-8")
    assert BLUEPRINT._no_code_atoms(tmp_path) == {"R-TEST-02"}

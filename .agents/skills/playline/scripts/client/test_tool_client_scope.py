# -*- coding: utf-8 -*-
"""client_scope_lib / tool-client-scope 单元测试。"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import client_scope_lib as L  # noqa: E402


def load_scope_tool():
    spec = importlib.util.spec_from_file_location("tool_client_scope", HERE / "tool-client-scope.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SAMPLE_TS = '''
export class Foo extends Bar {
    public xsConfig: IXsConfig = null;
    private _count: number = 0;

    @gf.listen(GameEvent.A)
    onA(seat: number): void {
        this.addXYCmd(new XsConfigCmd(this));
    }

    init(): void {
        this.addRecoverCmd(new RelinkOnStartCmd(this));
    }
}

export enum GameEvent {
    A = "A",
    B = "B",
}

export interface IBar {
    x: number;
    y: string;
}

export const SeatMap: { [k: number]: string } = {};
'''


def test_symbol_occurrences_enum_member():
    parsed = L.parse_ts(SAMPLE_TS, "assets/42320/script/demo.ts")
    occ = L.symbol_occurrences(parsed, "GameEvent.A")
    assert occ and occ[0]["kind"] == "enum_member"


def test_parse_ts_symbols():
    parsed = L.parse_ts(SAMPLE_TS, "assets/42320/script/demo.ts")
    foo = parsed["classes"]["Foo"]
    assert "xsConfig" in foo["fields"]
    assert "onA" in foo["methods"]
    assert "init" in foo["methods"]
    assert any(item.get("event") == "GameEvent.A" and item.get("method") == "onA"
               for item in foo["listeners"])
    assert {"class": "Foo", "method": "addXYCmd", "cmd": "XsConfigCmd"} in parsed["cmd_registrations"]
    assert {"class": "Foo", "method": "addRecoverCmd", "cmd": "RelinkOnStartCmd"} in parsed["cmd_registrations"]
    assert parsed["enums"]["GameEvent"]["members"] == ["A", "B"]
    assert set(parsed["interfaces"]["IBar"]["fields"]) == {"x", "y"}
    assert "SeatMap" in parsed["consts"]


def test_build_index_lookup():
    parsed = L.parse_ts(SAMPLE_TS, "assets/42320/script/demo.ts")
    ident = {"client_res_id": "42320", "baseline_game_id": "42320", "bundle_relation": "shared"}
    index = L.build_index([parsed], ident, {"mode": "test"})
    assert L.lookup(index, "Foo")[0]["file"].endswith("demo.ts")
    assert L.lookup(index, "xsConfig")[0]["kind"] == "field"
    assert L.lookup(index, "onA")[0]["kind"] == "method"
    assert L.lookup(index, "addXYCmd")[0]["class"] == "Foo"
    assert L.lookup(index, "NotThere") == []


def test_spec_atoms_reads_cards_not_json(tmp_path):
    stages = tmp_path / "brief" / "stages"
    stages.mkdir(parents=True)
    (stages / "规则.md").write_text(
        "# ST-001 测试\n#### R-001-001 点按钮\n- **职责域**：client\n",
        encoding="utf-8")
    runtime = tmp_path / "brief" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "spec_items.json").write_text(json.dumps({"items": [
        {"id": "AT-ST-001-001", "fp_id": "FP-ST-001-001", "duty": "server", "client_duty": "显示"},
    ]}), encoding="utf-8")
    atoms = L.spec_atoms(tmp_path)
    assert [a["id"] for a in atoms] == ["R-001-001"]
    assert atoms[0]["duty"] == "client"
    assert atoms[0]["title"] == "点按钮"


def test_spec_atoms_reads_paired_duties_when_duty_field_absent(tmp_path):
    stages = tmp_path / "brief" / "stages"
    stages.mkdir(parents=True)
    (stages / "ST-003-定庄.md").write_text(
        "# ST-003 定庄\n"
        "#### R-LAO-01 牢庄\n"
        "- **服务端职责**：维护牢数。\n"
        "- **客户端职责**：显示庄标记，不自行推算牢数。\n"
        "#### R-SRV-01 纯服务端\n"
        "- **客户端职责**：无\n"
        "- **服务端职责**：计算牢数。\n",
        encoding="utf-8")
    atoms = {a["id"]: a for a in L.spec_atoms(tmp_path)}
    assert atoms["R-LAO-01"]["duty"] == "both"
    assert "庄标记" in atoms["R-LAO-01"]["client_duty"]
    assert atoms["R-SRV-01"]["duty"] == "server"


def test_doc_tables_reads_all_tables(tmp_path):
    tool = load_scope_tool()
    client = tmp_path / "blueprint" / "client"
    client.mkdir(parents=True)
    (client / "M-client-define.md").write_text(
        "# demo\n\n"
        "## 1. 常量\n\n"
        "| 项 | 值 | 归属键 | 基座落点 | 新玩法落点 | 守卫 | 代码动作 |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        "| GameID | 1 | 基座(play_key/client_res_id) | a.ts#GameID | - | - | no-change |\n"
        "\n"
        "## 2. 枚举\n\n"
        "### 2.1 标准\n\n"
        "| 枚举值 | 数值 | 归属键 | 基座落点 | 新玩法落点 | 守卫 | 代码动作 |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        "| START | 2 | 基座(play_key/client_res_id) | a.ts#START | - | - | no-change |\n"
        "\n"
        "### 2.2 扩展\n\n"
        "| 枚举值 | 数值 | 归属键 | 基座落点 | 新玩法落点 | 守卫 | 代码动作 |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        "| EXT | 26 | 新玩法(game_key/game_id) | - | a.ts#EXT | - | create |\n",
        encoding="utf-8",
    )
    rows = tool._doc_tables("define", tmp_path)
    assert len(rows) == 3
    assert {r["section"] for r in rows} == {"1. 常量", "2.1 标准", "2.2 扩展"}


def test_scope_check_missing_scope(tmp_path):
    tool = load_scope_tool()
    gaps = tool.check(tmp_path)
    assert gaps and gaps[0]["kind"] == "scope_missing"


def test_owned_entities_skips_pure_server():
    tool = load_scope_tool()
    rows = [
        ["关联原子", "原因", "归属键", "基座落点", "新玩法落点", "守卫", "代码动作"],
        ["AT-ST-001-001", "仅展示", "纯服务端", "-", "-", "-", "none"],
        ["AT-ST-001-002", "无交付", "缺口", "-", "-", "-", "none"],
    ]
    assert tool._owned_entities(rows, "§2") == []


def test_scope_check_atom_missing(tmp_path):
    tool = load_scope_tool()
    runtime = tmp_path / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "client_baseline_index.json").write_text(json.dumps({"symbols": {}}), encoding="utf-8")
    (runtime / "client_scope.yaml").write_text("features: []\nmodules: {}\n", encoding="utf-8")
    stages = tmp_path / "brief" / "stages"
    stages.mkdir(parents=True)
    (stages / "规则.md").write_text(
        "# ST-001 测试\n#### R-001-001 点按钮\n- **职责域**：client\n",
        encoding="utf-8")
    gaps = tool.check(tmp_path)
    assert any(g["kind"] == "scope_atom_missing" for g in gaps)


def test_scope_check_symbol_missing(tmp_path):
    tool = load_scope_tool()
    runtime = tmp_path / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "client_baseline_index.json").write_text(json.dumps({"symbols": {}}), encoding="utf-8")
    (runtime / "client_scope.yaml").write_text(
        "features:\n"
        "  - id: AT-ST-001-001\n"
        "    owner: 基座(play_key/client_res_id)\n"
        "    base: assets/42320#script/a.ts#NotThere\n"
        "    code_action: no-change\n"
        "modules: {}\n",
        encoding="utf-8",
    )
    gaps = tool.check(tmp_path)
    assert any(g["kind"] == "scope_symbol_missing" for g in gaps)


def test_scope_check_guard_missing(tmp_path):
    tool = load_scope_tool()
    runtime = tmp_path / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "client_baseline_index.json").write_text(json.dumps({
        "symbols": {"Existing": [{"file": "assets/42320/script/a.ts", "kind": "class"}]}
    }), encoding="utf-8")
    (runtime / "client_scope.yaml").write_text(
        "features:\n"
        "  - id: AT-ST-001-001\n"
        "    owner: 基座+新玩法\n"
        "    base: assets/42320#script/a.ts#Existing\n"
        "    code_action: edit\n"
        "modules: {}\n",
        encoding="utf-8",
    )
    gaps = tool.check(tmp_path)
    assert any(g["kind"] == "scope_guard_missing" for g in gaps)



def test_scope_check_placeholder_owner(tmp_path):
    tool = load_scope_tool()
    runtime = tmp_path / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "client_baseline_index.json").write_text(json.dumps({"symbols": {}}), encoding="utf-8")
    (runtime / "client_scope.yaml").write_text(
        "features:\n"
        "  - id: AT-ST-001-001\n"
        "    owner: 基座(play_key/client_res_id)\n"
        "    base: assets/42320#script/a.ts#Foo\n"
        "    code_action: no-change\n"
        "modules: {}\n",
        encoding="utf-8",
    )
    gaps = tool.check(tmp_path)
    assert any(g["kind"] == "scope_bad_owner" for g in gaps)



def test_cmd_fields_detects_unknown_field(tmp_path):
    tool = load_scope_tool()
    client = tmp_path / "blueprint" / "client"
    client.mkdir(parents=True)
    (client / "proto_parse_result.json").write_text(json.dumps({
        "messages": {"sc": [{"message_name": "MsgA", "fields": [{"name": "a"}]}],
                     "relink": [], "cs": []}
    }), encoding="utf-8")
    cmd = client / "cmd"
    cmd.mkdir()
    (cmd / "MsgA.md").write_text(
        "## 3. Cmd\n\n"
        "| Cmd 方法 | dealData 写数据 | Controller 动作 |\n"
        "| --- | --- | --- |\n"
        "| `dealXY` | gameData.x = data.a<br>gameData.y = data.b | dispatch |\n",
        encoding="utf-8",
    )

    class Args:
        module_dir = str(tmp_path)
        strict = True

    assert tool.cmd_fields(Args()) == 1
    report = json.loads((tmp_path / "blueprint" / "runtime" / "client_field_check.json").read_text(encoding="utf-8"))
    assert any(g["kind"] == "field_not_in_message" for g in report["gaps"])


def test_scope_check_new_exists(tmp_path):
    tool = load_scope_tool()
    runtime = tmp_path / "blueprint" / "runtime"
    runtime.mkdir(parents=True)
    (runtime / "client_baseline_index.json").write_text(json.dumps({
        "symbols": {"Existing": [{"file": "a.ts", "kind": "class"}]}
    }), encoding="utf-8")
    (runtime / "client_scope.yaml").write_text(
        "features:\n"
        "  - id: AT-ST-001-001\n"
        "    owner: 新玩法(game_key/game_id)\n"
        "    new: assets/42320#script/a.ts#Existing\n"
        "    code_action: edit\n"
        "modules: {}\n",
        encoding="utf-8",
    )
    (tmp_path / "brief" / "runtime").mkdir(parents=True)
    (tmp_path / "brief" / "runtime" / "spec_items.json").write_text(
        json.dumps({"items": [{"id": "AT-ST-001-001", "duty": "client", "client_duty": "x"}]}),
        encoding="utf-8")
    gaps = tool.check(tmp_path)
    assert any(g["kind"] == "scope_new_exists" for g in gaps)

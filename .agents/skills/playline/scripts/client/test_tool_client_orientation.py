#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""0-stage 定向产物回归：orientation / find / packet。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SCOPE = _load("tool_client_scope", "tool-client-scope.py")
STAGE = _load("tool_client_stage", "tool-client-stage.py")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def fixture(tmp_path: Path) -> Path:
    mod = tmp_path / "42332"
    _write(mod / "change.yaml", "game_info:\n  game_id: '42332'\n  client_res_id: '42320'\n")
    _write(mod / "brief/stages/spec_stage_ST-001.md",
           "# ST-001 测试阶段\n\n#### R-001-001 点按钮\n- **职责域**：client\n- **触发条件**：点按钮\n")
    _write(mod / "blueprint/runtime/client_baseline_index.json", json.dumps({
        "version": 1,
        "source": {"mode": "git", "ref": "b984"},
        "files": {
            "assets/42320/base_mahjong/control/BaseMahController.ts": {
                "classes": {"BaseMahController": {
                    "kind": "class",
                    "fields": ["cmdList", "gameData"],
                    "methods": ["sendCancel", "dealData"],
                }},
            },
            "assets/42320/base_mahjong/config/BaseMahDefine.ts": {
                "enums": {"BaseMahGameEvent": {
                    "kind": "enum", "members": ["JuData", "ResetUI"],
                }},
            },
        },
        "symbols": {
            "sendCancel": [{"file": "assets/42320/base_mahjong/control/BaseMahController.ts",
                            "kind": "method", "class": "BaseMahController", "line": 120}],
        },
        "cmd_registrations": [{"class": "BaseMahController", "method": "addXYCmd",
                               "cmd": "BaseMahStartGameCmd"}],
        "listeners": [{"class": "HangzhouMahjongMah2DView",
                       "event": "BaseMahGameEvent.ResetUI",
                       "method": "resetUI", "line": 269}],
    }, ensure_ascii=False))
    _write(mod / "blueprint/client/proto_parse_result.json", json.dumps({
        "messages": {"sc": [{"xyid": 779, "message_name": "MsgPower",
                             "cmd_class": "BaseMahPowerCmd", "cmd_file": "BaseMahPowerCmd.ts"}]}
    }, ensure_ascii=False))
    _write(mod / "contract/hld_proto.md",
           "## 协议冻结\n| 消息 | 字段 |\n| --- | --- |\n| MsgPower | askid |\n\n"
           "## 协议字段字典\n| 消息 | 字段 | 类型 |\n| --- | --- | --- |\n| MsgPower | askid | int32 |\n")
    _write(mod / "brief/runtime/spec_items.json", json.dumps({
        "version": 1,
        "items": [{"id": "R-001-001", "title": "点按钮",
                   "fp_id": "FP-ST-001-001", "duty": "client"}],
    }, ensure_ascii=False))
    return mod


def test_orientation_builds_compact_index(tmp_path):
    mod = fixture(tmp_path)
    rc = SCOPE.main(["orientation", "--module-dir", str(mod)])
    assert rc == 0
    data = json.loads((mod / "blueprint/runtime/code_orientation.json").read_text(encoding="utf-8"))
    assert data["classes"]["BaseMahController"]["methods"] == ["sendCancel", "dealData"]
    assert data["classes"]["BaseMahGameEvent"]["fields"] == ["JuData", "ResetUI"]
    assert data["messages"]["MsgPower"]["xyid"] == 779
    assert len(data["cmd_registrations"]) == 1
    assert data["listeners"][0]["method"] == "resetUI"
    assert data["source"]["files"] == 2


def test_find_class_and_symbol(tmp_path):
    mod = fixture(tmp_path)
    rc = SCOPE.main(["find", "--module-dir", str(mod), "--pattern", "sendCancel"])
    assert rc == 0
    # 通过文件产物校验（stdout 已打印 JSON）
    rc = SCOPE.main(["find", "--module-dir", str(mod), "--pattern", "sendCancel",
                     "--only", "symbol", "--out", str(mod / "find.json")])
    assert rc == 0
    data = json.loads((mod / "find.json").read_text(encoding="utf-8"))
    assert data["count"] == 1
    assert data["matches"][0]["class"] == "BaseMahController"
    assert data["matches"][0]["file"].endswith("BaseMahController.ts")


def test_find_accepts_multiple_patterns(tmp_path):
    mod = fixture(tmp_path)
    SCOPE.main(["find", "--module-dir", str(mod),
                "--pattern", "sendCancel", "--pattern", "resetUI",
                "--only", "symbol,listener", "--out", str(mod / "find4.json")])
    data = json.loads((mod / "find4.json").read_text(encoding="utf-8"))
    names = {m.get("name") or m.get("method") for m in data["matches"]}
    assert "sendCancel" in names and "resetUI" in names


def test_find_filters_and_limits(tmp_path):
    mod = fixture(tmp_path)
    SCOPE.main(["find", "--module-dir", str(mod), "--pattern", "BaseMah",
                "--only", "class,message", "--limit", "1",
                "--out", str(mod / "find2.json")])
    data = json.loads((mod / "find2.json").read_text(encoding="utf-8"))
    assert data["truncated"] is True
    assert len(data["matches"]) == 1
    assert data["count"] > 1

    SCOPE.main(["find", "--module-dir", str(mod), "--pattern", "ResetUI",
                "--out", str(mod / "find3.json")])
    rows = json.loads((mod / "find3.json").read_text(encoding="utf-8"))["matches"]
    assert any(r["kind"] == "listener" and r["method"] == "resetUI" for r in rows)


def test_packet_single_stage(tmp_path):
    mod = fixture(tmp_path)
    rc = STAGE.main(["packet", "--module-dir", str(mod), "--stage", "ST-001"])
    assert rc == 0
    packet = json.loads(
        (mod / "blueprint/runtime/stages/packets/ST-001.json").read_text(encoding="utf-8"))
    assert packet["stage"]["id"] == "ST-001"
    assert packet["paths"]["spec"] == "brief/stages/spec_stage_ST-001.md"
    assert packet["paths"]["output"].endswith("spec_stage_ST-001.md")
    assert packet["paths"]["orientation"].endswith("code_orientation.json")
    assert packet["write_scope"] == ["blueprint/client/stages/spec_stage_ST-001.md"]
    assert packet["atom_titles"] == {"R-001-001": "点按钮"}
    assert any("client_baseline_index.json" in x for x in packet["do_not_read"])
    assert any("spec_items.json" in x for x in packet["do_not_read"])
    assert not any(x.endswith("hld_proto.md") for x in packet["do_not_read"])
    assert any(x.endswith("hld_proto.md") for x in packet["paths"]["hld"])
    assert "协议字段以该文件为准" in packet["prompt"]
    # 单份 packet 必须是 KB 级，不能把索引塞进来
    assert len(json.dumps(packet, ensure_ascii=False).encode()) < 8000


def test_packet_server_only_stage_omits_orientation(tmp_path):
    mod = fixture(tmp_path)
    _write(mod / "brief/stages/spec_stage_ST-001.md",
           "# ST-001 测试阶段\n\n#### R-001-001 点按钮\n- **职责域**：server\n")
    assert STAGE.main(["packet", "--module-dir", str(mod), "--stage", "ST-001"]) == 0
    packet = json.loads(
        (mod / "blueprint/runtime/stages/packets/ST-001.json").read_text(encoding="utf-8"))
    assert packet["orientation_required"] is False
    assert "orientation" not in packet["paths"]
    assert "code_orientation" not in packet["prompt"]


def test_packet_all_and_unknown_stage(tmp_path):
    mod = fixture(tmp_path)
    assert STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"]) == 0
    assert (mod / "blueprint/runtime/stages/packets/ST-001.json").is_file()
    assert STAGE.main(["packet", "--module-dir", str(mod), "--stage", "ST-999"]) == 2


def test_packet_builds_without_index_file(tmp_path):
    mod = fixture(tmp_path)
    index_file = mod / "blueprint/runtime/client_stage_index.yaml"
    assert not index_file.exists()
    assert STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"]) == 0
    assert (mod / "blueprint/runtime/stages/packets/ST-001.json").is_file()
    assert not index_file.exists()


def test_packet_large_stage_splits_by_card(tmp_path):
    mod = fixture(tmp_path)
    lines = ["# ST-001 测试阶段", ""]
    for i in range(1, 22):
        lines.append("#### R-001-%03d 原子%d" % (i, i))
        lines.append("- **职责域**：client")
        lines.append("")
    _write(mod / "brief/stages/spec_stage_ST-001.md", "\n".join(lines))
    old_frag = mod / "blueprint/runtime/stages/packets/ST-999.FP-ST-999-001.json"
    _write(old_frag, "{}")
    assert STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"]) == 0
    assert not old_frag.exists()
    pool = json.loads((mod / "blueprint/runtime/stages/packets/pool.json").read_text(encoding="utf-8"))
    keys = [i["key"] for i in pool["items"]]
    assert keys == ["ST-001.R-001-001", "ST-001.R-001-021"]
    assert pool["merge_after"][0]["stage"] == "ST-001"
    assert (mod / "blueprint/runtime/stages/packets/ST-001.json").is_file()
    first = json.loads(
        (mod / "blueprint/runtime/stages/packets/ST-001.R-001-001.json").read_text(encoding="utf-8"))
    second = json.loads(
        (mod / "blueprint/runtime/stages/packets/ST-001.R-001-021.json").read_text(encoding="utf-8"))
    assert list(first["atom_titles"]) == ["R-001-%03d" % i for i in range(1, 21)]
    assert list(second["atom_titles"]) == ["R-001-021"]
    assert first["fragment"]["id"] == "R-001-001"
    slice_text = (mod / "blueprint/runtime/stages/ST-001/R-001-001.spec.md").read_text(encoding="utf-8")
    assert slice_text.startswith("# ST-001 测试阶段")
    assert "#### R-001-001 原子1" in slice_text
    assert "#### R-001-020 原子20" in slice_text
    assert "#### R-001-021 原子21" not in slice_text
    assert not (mod / "blueprint/runtime/stages/packets/ST-001.FP-ST-001-001.json").exists()


def test_packet_fp_is_rejected(tmp_path):
    mod = fixture(tmp_path)
    assert STAGE.main(["packet", "--module-dir", str(mod), "--stage", "ST-001",
                       "--fp", "FP-ST-001-001"]) == 2


def test_packet_fp_rejects_server_only_fp(tmp_path):
    """全服务端 FP 不派发片段包。"""
    mod = fixture(tmp_path)
    _write(mod / "brief/runtime/spec_items.json", json.dumps({
        "version": 1,
        "items": [
            {"id": "R-001-001", "title": "原子一", "fp_id": "FP-ST-001-001", "duty": "both"},
            {"id": "R-001-002", "title": "原子二", "fp_id": "FP-ST-001-002", "duty": "server"},
        ],
    }, ensure_ascii=False))
    assert STAGE.main(["packet", "--module-dir", str(mod), "--stage", "ST-001",
                       "--fp", "FP-ST-001-002"]) == 2


def test_merge_fragments_orders_and_renders_header(tmp_path):
    mod = fixture(tmp_path)
    _write(mod / "brief/stages/spec_stage_ST-001.md", """# ST-001 测试阶段

#### R-001-001 原子一
- **职责域**：both

#### R-001-002 原子二
- **职责域**：both
""")
    frag = mod / "blueprint/runtime/stages/ST-001"
    frag.mkdir(parents=True)
    common = """#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 无（全部为基座，可跳过） |

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
"""
    _write(frag / "R-001-001.md",
           "### `R-001-001` 有新增〔无改动〕\n\n"
           + common + "| 1 | MsgA | interaction | A.b | 做某事 | 新增 |\n")
    _write(frag / "R-001-002.md",
           "### `R-001-002` 双端原子〔无改动〕\n\n"
           + common + "| 1 | MsgB | interaction | B.c | 沿用展示 | 基座 |\n")

    assert STAGE.main(["merge-fragments", "--module-dir", str(mod), "--stage", "ST-001",
                       "--write"]) == 0
    text = (mod / "blueprint/client/stages/spec_stage_ST-001.md").read_text(encoding="utf-8")
    assert text.index("### `R-001-001`") < text.index("### `R-001-002`")
    assert "## `FP-" not in text


def test_merge_fragments_rejects_server_only_card(tmp_path):
    """职责域=server 的需求点不在客户端设计范围，片段必须被拒绝。"""
    mod = fixture(tmp_path)
    _write(mod / "brief/stages/spec_stage_ST-001.md", """# ST-001 测试阶段

#### R-001-001 原子一
- **职责域**：both

#### R-001-002 原子二
- **职责域**：server
""")
    frag = mod / "blueprint/runtime/stages/ST-001"
    frag.mkdir(parents=True)
    _write(frag / "R-001-001.md", "### `R-001-001` 原子一\n")
    _write(frag / "R-001-002.md", "### `R-001-002` 原子二\n")
    assert STAGE.main(["merge-fragments", "--module-dir", str(mod), "--stage", "ST-001",
                       "--write"]) == 2


def test_merge_fragments_rejects_wrong_card_heading(tmp_path):
    mod = fixture(tmp_path)
    _write(mod / "brief/stages/spec_stage_ST-001.md", """# ST-001 测试阶段

#### R-001-001 原子一
- **职责域**：both

#### R-001-002 原子二
- **职责域**：server
""")
    frag = mod / "blueprint/runtime/stages/ST-001"
    frag.mkdir(parents=True)
    _write(frag / "R-001-001.md", "### `R-001-002` 原子二\n")
    assert STAGE.main(["merge-fragments", "--module-dir", str(mod), "--stage", "ST-001",
                       "--write"]) == 2


def test_merge_fragments_rejects_mismatch(tmp_path):
    mod = fixture(tmp_path)
    frag = mod / "blueprint/runtime/stages/ST-001"
    frag.mkdir(parents=True)
    _write(frag / "R-001-999.md", "### `R-001-999` x\n")
    assert STAGE.main(["merge-fragments", "--module-dir", str(mod), "--stage", "ST-001",
                       "--write"]) == 2


def _cache(mod: Path) -> dict:
    packet = mod / "blueprint/runtime/stages/packets/ST-001.json"
    return json.loads(packet.read_text(encoding="utf-8"))["cache"]


def test_cache_marks_no_baseline_then_fresh(tmp_path):
    mod = fixture(tmp_path)
    out = mod / "blueprint/client/stages/spec_stage_ST-001.md"
    _write(out, "# 已生成\n")
    STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"])
    assert _cache(mod) == {"input_hash": _cache(mod)["input_hash"],
                           "stale": True, "reason": "no_baseline", "output_edited": False}
    assert STAGE.main(["mark-done", "--module-dir", str(mod), "--all-stages"]) == 0
    STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"])
    cache = _cache(mod)
    assert cache["stale"] is False and cache["reason"] == ""


def test_cache_invalidates_on_spec_change(tmp_path):
    mod = fixture(tmp_path)
    _write(mod / "blueprint/client/stages/spec_stage_ST-001.md", "# 已生成\n")
    STAGE.main(["mark-done", "--module-dir", str(mod), "--all-stages"])
    _write(mod / "brief/stages/spec_stage_ST-001.md",
           "# ST-001 测试阶段 v2\n\n#### R-001-001 点按钮\n- **职责域**：client\n- **触发条件**：改\n")
    STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"])
    assert _cache(mod)["reason"] == "input_changed"


def test_cache_invalidates_on_missing_output(tmp_path):
    mod = fixture(tmp_path)
    out = mod / "blueprint/client/stages/spec_stage_ST-001.md"
    _write(out, "# 已生成\n")
    STAGE.main(["mark-done", "--module-dir", str(mod), "--all-stages"])
    out.unlink()
    STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"])
    assert _cache(mod)["reason"] == "output_missing"


def test_cache_manual_edit_is_not_stale(tmp_path):
    mod = fixture(tmp_path)
    out = mod / "blueprint/client/stages/spec_stage_ST-001.md"
    _write(out, "# 已生成\n")
    STAGE.main(["mark-done", "--module-dir", str(mod), "--all-stages"])
    _write(out, "# 人工修正\n")
    STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"])
    cache = _cache(mod)
    assert cache["stale"] is False
    assert cache["output_edited"] is True


def test_mark_done_keeps_dispatch_time_hash(tmp_path):
    """派发后 spec 又改了：accept 不能把新指纹写进缓存，否则漂移被静默接受。"""
    mod = fixture(tmp_path)
    out = mod / "blueprint/client/stages/spec_stage_ST-001.md"
    _write(out, "# 已生成\n")
    STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"])
    dispatch_hash = _cache(mod)["input_hash"]
    # 派发后 spec 改了，但输出没重生成
    _write(mod / "brief/stages/spec_stage_ST-001.md",
           "# ST-001 测试阶段 v2\n\n#### R-001-001 点按钮\n- **职责域**：client\n")
    STAGE.main(["mark-done", "--module-dir", str(mod), "--all-stages"])
    cache = json.loads(
        (mod / "blueprint/runtime/stages/.stage-cache.json").read_text(encoding="utf-8"))
    done = cache["stages"]["ST-001"]
    assert done["input_hash"] == dispatch_hash
    assert not (mod / "blueprint/runtime/stages/ST-001").exists()
    STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"])
    assert _cache(mod)["reason"] == "input_changed"


def test_pool_manifest_shape(tmp_path):
    mod = fixture(tmp_path)
    _write(mod / "blueprint/client/stages/spec_stage_ST-001.md", "# 已生成\n")
    assert STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"]) == 0
    pool = json.loads(
        (mod / "blueprint/runtime/stages/packets/pool.json").read_text(encoding="utf-8"))
    assert pool["phase"] == "client-stage" and pool["concurrency"] == 6
    assert pool["skipped_fresh"] == []
    item = pool["items"][0]
    assert item["key"] == "ST-001"
    assert item["files"] == ["blueprint/client/stages/spec_stage_ST-001.md"]
    assert item["timeoutMs"] == max(600000, 1 * 60000)
    # prompt 只指向 packet/模板，不内联整份模板
    assert len(item["prompt"].encode()) < 600
    assert "packets/ST-001.json" in item["prompt"]
    assert "stage-designer.md" in item["prompt"]


def test_pool_items_exclude_fresh(tmp_path):
    mod = fixture(tmp_path)
    _write(mod / "blueprint/client/stages/spec_stage_ST-001.md", "# 已生成\n")
    STAGE.main(["mark-done", "--module-dir", str(mod), "--all-stages"])
    STAGE.main(["packet", "--module-dir", str(mod), "--all-stages"])
    pool = json.loads(
        (mod / "blueprint/runtime/stages/packets/pool.json").read_text(encoding="utf-8"))
    assert pool["items"] == []
    assert pool["skipped_fresh"] == ["ST-001"]


def test_packet_rejects_all_stages_with_fp(tmp_path):
    mod = fixture(tmp_path)
    assert STAGE.main(["packet", "--module-dir", str(mod), "--all-stages",
                       "--fp", "FP-ST-001-001"]) == 2


def test_packet_fp_writes_parent_too(tmp_path):
    mod = fixture(tmp_path)
    lines = ["# ST-001 测试阶段", ""]
    for i in range(1, 22):
        lines.append("#### R-001-%03d 原子%d" % (i, i))
        lines.append("- **职责域**：client")
        lines.append("")
    _write(mod / "brief/stages/spec_stage_ST-001.md", "\n".join(lines))
    assert STAGE.main(["packet", "--module-dir", str(mod), "--stage", "ST-001",
                       "--fp", "R-001-001"]) == 0
    assert (mod / "blueprint/runtime/stages/packets/ST-001.json").is_file()
    assert (mod / "blueprint/runtime/stages/packets/ST-001.R-001-001.json").is_file()


def test_coverage_flags_client_and_server_atoms(tmp_path):
    mod = fixture(tmp_path)
    _write(mod / "brief/stages/spec_stage_ST-001.md", """\
#### `R-001-001` 客户端原子

- **职责域**：both
- **客户端交互**：本端显示提示
- **验收**：x

#### `R-001-002` 纯服务端原子

- **职责域**：server
- **客户端交互**：按服务端结果展示
- **验收**：y

#### `R-001-003` 无改动客户端原子

- **职责域**：client
- **客户端交互**：本端显示提示
- **验收**：z
""")
    _write(mod / "blueprint/client/stages/spec_stage_ST-001.md", """# 测试阶段（客户端设计）

> 阶段 ID：`ST-001` ｜ 来源：`brief/stages/spec_stage_ST-001.md`
> 断言版本：2

### `R-001-001` 客户端原子〔有改动：1〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 有：1 |

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | 无 | none | 无（纯服务端，无客户端链路） | 客户端无实现 | 基座 |

### `R-001-002` 纯服务端原子〔有改动：1〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 有：1 |

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | 点击面板 | interaction | A.b | 做某事 | 新增 |

### `R-001-003` 无改动客户端原子〔无改动〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 无 |

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | 无 | view | XxxView.show | 沿用既有展示 | 基座 |
""")
    assert STAGE.main(["coverage", "--module-dir", str(mod)]) == 0
    data = json.loads(
        (mod / "blueprint/runtime/client_stage_coverage.json").read_text(encoding="utf-8"))
    flags = {r["atom"]: r["flags"] for r in data["flagged"]}
    assert "client_atom_no_new_row" in flags["R-001-001"]
    assert "client_atom_only_server_row" in flags["R-001-001"]
    assert "server_atom_with_new_row" in flags["R-001-002"]
    assert "R-001-003" not in flags
    assert data["summary"]["client_atoms"] == 2
    assert (mod / "blueprint/runtime/client_stage_coverage.md").is_file()


def test_coverage_strict_blocks_only_server_row(tmp_path):
    mod = fixture(tmp_path)
    _write(mod / "brief/stages/spec_stage_ST-001.md", """\
#### `R-001-001` 客户端原子

- **职责域**：client
- **客户端交互**：本端显示提示
- **验收**：x
""")
    _write(mod / "blueprint/client/stages/spec_stage_ST-001.md", """# 测试阶段（客户端设计）

### `R-001-001` 客户端原子〔无改动〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 无 |

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | 无 | none | 无（纯服务端，无客户端链路） | 客户端无实现 | 基座 |
""")
    assert STAGE.main(["coverage", "--module-dir", str(mod), "--strict"]) == 1


def test_packet_fp_writes_spec_slice(tmp_path):
    mod = fixture(tmp_path)
    lines = ["# ST-001 测试阶段", ""]
    for i in range(1, 22):
        lines.append("#### R-001-%03d 原子%d" % (i, i))
        lines.append("- **职责域**：client")
        lines.append("")
    _write(mod / "brief/stages/spec_stage_ST-001.md", "\n".join(lines))
    assert STAGE.main(["packet", "--module-dir", str(mod), "--stage", "ST-001",
                       "--fp", "R-001-021"]) == 0
    packet = json.loads(
        (mod / "blueprint/runtime/stages/packets/ST-001.R-001-021.json").read_text(encoding="utf-8"))
    slice_text = (mod / "blueprint/runtime/stages/ST-001/R-001-021.spec.md").read_text(encoding="utf-8")
    assert packet["paths"]["spec"].endswith("R-001-021.spec.md")
    assert packet["paths"]["spec_full"].endswith("spec_stage_ST-001.md")
    assert slice_text.startswith("# ST-001 测试阶段")
    assert "#### R-001-021 原子21" in slice_text
    assert "#### R-001-001 原子1" not in slice_text


def test_atoms_exports_only_referenced_atoms(tmp_path):
    mod = fixture(tmp_path)
    _write(mod / "blueprint/client/stages/spec_stage_ST-001.md", """# 测试阶段（客户端设计）

### `R-001-001` 原子一

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 有：1 |

### `R-001-002` 原子二

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 无 |
""")
    _write(mod / "land-source/runtime/client_action_plan.define.json", json.dumps({
        "version": 3,
        "entries": [{"file": "script/config/X.ts",
                     "symbol_plans": {"X.y": {"atoms": ["R-001-001"]}}}],
    }, ensure_ascii=False))
    assert STAGE.main(["atoms", "--module-dir", str(mod), "--for-skill", "define"]) == 0
    out = mod / "land-source/runtime/client_atoms.define.md"
    body = out.read_text(encoding="utf-8")
    assert "R-001-001" in body
    assert "R-001-002" not in body
    assert "共 1 个原子" in body


def test_atoms_requires_plan_slice(tmp_path):
    mod = fixture(tmp_path)
    assert STAGE.main(["atoms", "--module-dir", str(mod), "--for-skill", "define"]) == 2
    assert STAGE.main(["atoms", "--module-dir", str(mod), "--for-skill", "nope"]) == 2

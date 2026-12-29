# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client_stage_lib as S

_SPEC = importlib.util.spec_from_file_location(
    "tool_client_stage", Path(__file__).resolve().with_name("tool-client-stage.py"))
STAGE_LIB = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(STAGE_LIB)


STAGE_002 = """# 测试阶段（客户端设计）

> 阶段 ID：`ST-002`

## 1. 原子需求

### `R-002-001` 测试原子

测试触发后显示测试组件；不成立不显示；重连按服务端结果重建；职责域 client。

## 2. 基座流程（完整）

### 流程 1：MsgTest — 接收测试消息

中文流程：接收消息 -> 存测试数据

程序调用：FooCmd.dealData

对应原子：R-002-001

## 3. 需求流程（完整）

### 流程 1：MsgTest — 接收测试消息

中文流程：接收消息 -> 存测试数据 -> 显示测试组件

程序调用：FooCmd.dealData -> FooView.onTest

差异：新增显示测试组件

变更：ui -> assets/42320#script/layer/FooView.ts#FooView.onTest；新增步骤

怎么做：在 FooCmd.dealData 中写测试数据，再调 FooView.onTest 显示测试组件。

对应原子：R-002-001
"""

STAGE_001 = """# 空阶段（客户端设计）

> 阶段 ID：`ST-001` ｜ 来源：`brief/stages/spec_stage_ST-001.md`
> FP 0 ｜ AT 0 ｜ 客户端相关 0 ｜ 纯服务端 0

## 1. 需求覆盖矩阵

> 本阶段无功能点。

## 2. 原子级全链路

> 本阶段无原子项。
"""

def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _make_module(root: Path) -> Path:
    mod = root / "42332"
    _write(mod / "brief/feature_index.json", json.dumps({
        "module": "42332",
        "stages": [
            {"stage_id": "ST-001", "name": "空阶段", "features": [], "atoms": []},
            {"stage_id": "ST-002", "name": "测试阶段", "features": [
                {"id": "FP-ST-002-001", "name": "测试功能点"}],
             "atoms": [{"id": "R-002-001", "feature_id": "FP-ST-002-001", "name": "测试原子"}]},
        ],
    }, ensure_ascii=False))
    _write(mod / "brief/runtime/spec_items.json", json.dumps({
        "version": 1, "items": [{
            "id": "R-002-001", "fp_id": "FP-ST-002-001", "file": "spec_stage_ST-002.md",
            "title": "测试原子", "duty": "client", "client_duty": "测试客户端职责",
        }],
    }, ensure_ascii=False))
    _write(mod / "brief/stages/spec_stage_ST-001.md", "# ST-001 空阶段\n")
    _write(mod / "brief/stages/spec_stage_ST-002.md",
           "# ST-002 测试阶段\n\n#### R-002-001 测试原子\n- **职责域**：client\n")
    _write(mod / "blueprint/client/stages/spec_stage_ST-001.md", STAGE_001)
    _write(mod / "blueprint/client/stages/spec_stage_ST-002.md", STAGE_002)
    for name in ("M-client-define.md", "M-client-game-data.md", "M-client-protocol.md",
                 "M-client-cmd.md", "M-client-interaction.md"):
        _write(mod / "blueprint/client" / name,
               "# empty\n\n## 0. 需求覆盖索引\n\n| 阶段 | 功能点 | 原子 | 模块行 ID |\n| --- | --- | --- | --- |\n\n"
               "## 0.1 变更索引\n\n| 行 ID | 归属键 | 基座落点 | 新玩法落点 | 守卫 | 代码动作 | 当前状态 | 变更类型 | 目标代码 | 证据 |\n| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n")
    return mod


STAGE_ATOM_002 = """# 原子测试阶段（客户端设计）

> 阶段 ID：`ST-002`
> 有改动原子：`R-002-001`（共 1 个）；其余 0 个为无改动。
> 排除服务端原子：1 个（不在客户端设计范围，需求见 brief）。
> 结构：每个原子 = 原子需求 + 实现方式 + 链路。
> 同一原子内的重复链路按首个 `类/方法` 合并。
> 分类口径：cmd/define/game-data/protocol 为数据与协议；ui 为 FGUI 资源/交付；interaction 为实际交互代码；none 为纯服务端。

## `FP-ST-002-001` 测试功能点

### `R-002-001` 有改动原子〔有改动：3〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 有：3 条新增/修改链路（见链路 `归属=新增` 行） |
| 触发条件 | 测试触发 |
| 客户端交互 | 显示测试组件 |
| 限制禁止 | 不成立不显示 |
| 异常重连 | 按服务端结果重建 |
| 职责域 | client |
| 验收 | 给定触发 → 显示 |

#### 实现方式

- 客户端职责：测试职责
- 相关链路：MsgTest
- 本次改动：FooCmd 写数据，FooView 显示
- 本地落点：FooCmd.dealData、FooView.onTest

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | MsgTest | cmd | FooCmd.dealData | 写测试数据 | 新增 |
| 2 | 测试事件 | interaction | FooView.onTest | 显示测试组件 | 新增 |
| 3 | 打开界面 | interaction | FooView.initUI | 绑定本界面节点 | 新增 |
"""

# 职责域=server 的原子不得写进客户端 stage；单独保留用于反例测试。
SERVER_ATOM_BLOCK = """### `R-002-002` 服务端原子〔无改动〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 无（全部为基座，可跳过） |
| 触发条件 | 测试触发 |
| 客户端交互 | 无独立交互 |
| 限制禁止 | 无 |
| 异常重连 | 按服务端结果 |
| 职责域 | server |
| 验收 | 给定触发 → 按服务端结果 |

#### 实现方式

- 客户端职责：无独立实现，按服务端结果展示
- 相关链路：无既有客户端链路
- 本次改动：无，沿用基座既有分支，不新增客户端判定
- 本地落点：无；客户端只按服务端结果渲染

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | 无 | none | 无（纯服务端，无客户端链路） | 客户端无实现 | 基座 |
"""


def _make_atom_module(root: Path) -> Path:
    mod = root / "42332"
    _write(mod / "brief/feature_index.json", json.dumps({
        "module": "42332",
        "stages": [{
            "stage_id": "ST-002", "name": "原子测试阶段",
            "features": [{"id": "FP-ST-002-001", "name": "测试功能点"}],
            "atoms": [
                {"id": "R-002-001", "feature_id": "FP-ST-002-001", "name": "有改动原子"},
                {"id": "R-002-002", "feature_id": "FP-ST-002-001", "name": "无改动原子"},
            ],
        }],
    }, ensure_ascii=False))
    _write(mod / "brief/runtime/spec_items.json", json.dumps({
        "version": 1, "items": [
            {"id": "R-002-001", "fp_id": "FP-ST-002-001", "file": "spec_stage_ST-002.md",
             "title": "有改动原子", "duty": "client", "client_duty": "测试客户端职责"},
            {"id": "R-002-002", "fp_id": "FP-ST-002-001", "file": "spec_stage_ST-002.md",
             "title": "无改动原子", "duty": "server", "client_duty": ""},
        ],
    }, ensure_ascii=False))
    _write(mod / "brief/stages/spec_stage_ST-002.md",
           "# ST-002 原子测试阶段\n\n"
           "#### R-002-001 有改动原子\n- **职责域**：client\n\n"
           "#### R-002-002 无改动原子\n- **职责域**：server\n")
    _write(mod / "blueprint/client/stages/spec_stage_ST-002.md", STAGE_ATOM_002)
    for name in ("M-client-define.md", "M-client-game-data.md", "M-client-protocol.md",
                 "M-client-cmd.md", "M-client-interaction.md"):
        _write(mod / "blueprint/client" / name,
               "# empty\n\n## 0. 需求覆盖索引\n\n| 阶段 | 功能点 | 原子 | 模块行 ID |\n| --- | --- | --- | --- |\n")
    return mod


class StageLibTest(unittest.TestCase):
    def test_index_and_check_pass(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_module(Path(td))
            idx = S.build_stage_index(mod)
            self.assertEqual(1, len(idx["stages"]))
            self.assertEqual(1, sum(s["atom_count"] for s in idx["stages"]))
            gaps, stats = S.check_stages(mod)
            self.assertEqual([], gaps)
            self.assertEqual(1, stats["atoms"])

    def test_missing_atom_is_gap(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_module(Path(td))
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            _write(path, STAGE_002.replace("### `R-002-001` 测试原子", "### `R-002-999` 错原子"))
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertIn("stage_atom_missing", kinds)

    def test_missing_how_is_gap(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_module(Path(td))
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            _write(path, STAGE_002.replace(
                "怎么做：在 FooCmd.dealData 中写测试数据，再调 FooView.onTest 显示测试组件。\n\n", ""))
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertIn("stage_delta_flow_how_missing", kinds)

    def test_unchanged_flow_has_no_change(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_module(Path(td))
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            base = STAGE_002.split("## 3. 需求流程（完整）")[0]
            _write(path, base + "## 3. 需求流程（完整）\n\n### 流程 1：MsgTest\n\n不变\n")
            gaps, _ = S.check_stages(mod)
            self.assertEqual([], gaps)
            self.assertEqual(set(), S.changed_atoms(mod))
            changes, cgaps = S.build_changes_from_stages(mod)
            self.assertEqual([], cgaps)
            self.assertEqual([], changes)

    def test_missing_diff_is_gap(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_module(Path(td))
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            _write(path, STAGE_002.replace("差异：新增显示测试组件\n\n", ""))
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertIn("stage_delta_flow_diff_missing", kinds)

    def test_module_coverage_and_change_set(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_module(Path(td))
            gaps, _ = S.check_modules(mod, "define")
            self.assertEqual([], gaps)
            changes, cgaps = S.build_changes_from_stages(mod)
            self.assertEqual([], cgaps)
            self.assertEqual(1, len(changes))
            self.assertEqual("R-002-001", changes[0]["atom"])
            self.assertEqual("ST-002", changes[0]["stage"])
            self.assertEqual("", changes[0]["fp"])
            S.write_change_set(mod)
            self.assertEqual(STAGE_LIB.cmd_change_check(mod, True), 0)


    def test_atom_format_check_and_filter(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_atom_module(Path(td))
            gaps, stats = S.check_stages(mod)
            self.assertEqual([], gaps)
            self.assertEqual(1, stats["atoms"])
            self.assertEqual(1, stats["server_atoms_excluded"])
            cmd = S.filter_stage_view(mod, "cmd")
            self.assertEqual(1, cmd["counts"]["atoms"])
            self.assertEqual(1, cmd["counts"]["rows"])
            self.assertEqual("R-002-001", cmd["stages"][0]["atoms"][0]["atom"])
            self.assertEqual("FooCmd.dealData", cmd["stages"][0]["atoms"][0]["rows"][0]["program"])
            inter = S.filter_stage_view(mod, "interaction")
            self.assertEqual(1, inter["counts"]["atoms"])
            self.assertEqual("FooView.onTest", inter["stages"][0]["atoms"][0]["rows"][0]["program"])
            ui = S.filter_stage_view(mod, "ui")
            self.assertEqual(0, ui["counts"]["atoms"])

    def test_server_atom_in_stage_is_forbidden(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_atom_module(Path(td))
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            _write(path, STAGE_ATOM_002 + "\n" + SERVER_ATOM_BLOCK)
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertIn("stage_atom_server_forbidden", kinds)
            self.assertNotIn("stage_atom_missing", kinds)

    def test_prune_server_removes_block_and_passes_check(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_atom_module(Path(td))
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            _write(path, STAGE_ATOM_002 + "\n" + SERVER_ATOM_BLOCK)
            self.assertEqual(
                STAGE_LIB.main(["prune-server", "--module-dir", str(mod), "--write"]), 0)
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("R-002-002", text)
            self.assertIn("> 排除服务端原子：1 个", text)
            gaps, stats = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertNotIn("stage_atom_server_forbidden", kinds)
            self.assertNotIn("stage_atom_missing", kinds)
            self.assertEqual(1, stats["atoms"])
            self.assertEqual(1, stats["server_atoms_excluded"])
            # 幂等
            self.assertEqual(
                STAGE_LIB.main(["prune-server", "--module-dir", str(mod), "--write"]), 0)
            self.assertEqual(path.read_text(encoding="utf-8"), text)

    def test_atom_category_mismatch_is_gap(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_atom_module(Path(td))
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            _write(path, STAGE_ATOM_002.replace(
                "| 2 | 测试事件 | interaction | FooView.onTest |",
                "| 2 | 测试事件 | ui | FooView.onTest |"))
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertIn("stage_chain_category_mismatch", kinds)

    def test_atom_missing_how_bullet_is_gap(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_atom_module(Path(td))
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            _write(path, STAGE_ATOM_002.replace("- 本地落点：FooCmd.dealData、FooView.onTest\n", ""))
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertIn("stage_atom_how_bullet_missing", kinds)

    def test_atom_duplicate_chain_is_gap(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_atom_module(Path(td))
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            row = "| 1 | MsgTest | cmd | FooCmd.dealData | 写测试数据 | 新增 |\n"
            _write(path, STAGE_ATOM_002.replace(row, row + row))
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertIn("stage_chain_duplicate", kinds)

    def test_file_stem_as_class_is_gap(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mod = _make_atom_module(root)
            client_root = root / "client"
            _write(mod / "change.yaml", (
                "project_profile: game-mahjong\n"
                "game_info:\n  game_id: '42332'\n  client_res_id: '42320'\n"
                "project_info:\n  baseline_game_id: '42320'\n  client_code_root: %s\n"
            ) % client_root)
            _write(client_root / "assets/42320/script/config/FooGameDefine.ts",
                   'export enum FooEvent { A = "A" }\n')
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            _write(path, STAGE_ATOM_002
                   .replace("FooCmd.dealData", "`FooGameDefine.FooEvent`")
                   .replace("FooView.onTest", "FooEvent.A"))
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertIn("stage_program_file_stem_as_class", kinds)

    def test_real_enum_symbol_is_not_gap(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mod = _make_atom_module(root)
            client_root = root / "client"
            _write(mod / "change.yaml", (
                "project_profile: game-mahjong\n"
                "game_info:\n  game_id: '42332'\n  client_res_id: '42320'\n"
                "project_info:\n  baseline_game_id: '42320'\n  client_code_root: %s\n"
            ) % client_root)
            _write(client_root / "assets/42320/script/config/FooGameDefine.ts",
                   'export enum FooEvent { A = "A" }\n')
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            _write(path, STAGE_ATOM_002
                   .replace("FooCmd.dealData", "FooEvent.A")
                   .replace("FooView.onTest", "FooEvent.A"))
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertNotIn("stage_program_file_stem_as_class", kinds)

    def test_missing_symbol_marked_modify_still_creates(self):
        action, change, current = S.derive_symbol_action("FooCmd.dealData", {}, {}, "修改步骤")
        self.assertEqual(("create", "add", "absent"), (action, change, current))

    def test_new_top_level_symbol_on_existing_file_is_edit(self):
        file_map = {"FooGameDefine": "assets/42355/script/config/FooGameDefine.ts"}
        action, change, current = S.derive_symbol_action(
            "FooFanSkinMap", {}, file_map, "新增步骤",
            "assets/42355/script/config/FooGameDefine.ts")
        self.assertEqual(("edit", "modify", "extension"), (action, change, current))

    def test_existing_container_member_is_edit(self):
        base = {"FooGameEvent": [{"file": "assets/42320/script/config/FooGameDefine.ts", "kind": "enum"}]}
        action, change, current = S.derive_symbol_action("FooGameEvent.B", base, {}, "新增步骤")
        self.assertEqual("edit", action)
        self.assertEqual("override-baseline", change)
        self.assertEqual("baseline", current)

    def test_enum_member_add_is_edit_not_create(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mod = _make_atom_module(root)
            client_root = root / "client"
            _write(mod / "change.yaml", (
                "project_profile: game-mahjong\n"
                "game_info:\n  game_id: '42332'\n  client_res_id: '42320'\n"
                "project_info:\n  baseline_game_id: '42320'\n  client_code_root: %s\n"
            ) % client_root)
            _write(client_root / "assets/42320/script/config/FooGameDefine.ts",
                   'export enum FooGameEvent { A = "A" }\n')
            _write(mod / "blueprint/runtime/client_baseline_index.json", json.dumps({
                "symbols": {"FooGameEvent": [
                    {"file": "assets/42320/script/config/FooGameDefine.ts", "kind": "enum"}]},
            }, ensure_ascii=False))
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            row = "| 1 | MsgTest | cmd | FooCmd.dealData | 写测试数据 | 新增 |"
            _write(path, STAGE_ATOM_002.replace(
                row, "| 1 | MsgTest | define | FooGameEvent.B | 新增枚举成员 B | 新增 |"))
            changes, _ = S.build_changes_from_stages(mod)
            target_rows = [c for c in changes if c.get("target", "").endswith("FooGameEvent.B")]
            self.assertTrue(target_rows)
            self.assertEqual("edit", target_rows[0]["action"])
            self.assertEqual("override-baseline", target_rows[0]["change"])

    def test_new_const_on_existing_define_file_is_edit(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mod = _make_atom_module(root)
            client_root = root / "client"
            _write(mod / "change.yaml", (
                "project_profile: game-mahjong\n"
                "game_info:\n  game_id: '42332'\n  client_res_id: '42355'\n"
                "project_info:\n  baseline_game_id: '42320'\n  client_code_root: %s\n"
            ) % client_root)
            _write(client_root / "assets/42355/script/config/FooGameDefine.ts",
                   "export enum FooGameEvent { A = \"A\" }\n")
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            row = "| 1 | MsgTest | cmd | FooCmd.dealData | 写测试数据 | 新增 |"
            _write(path, STAGE_ATOM_002.replace(
                row, "| 1 | MsgTest | define | assets/42355/script/config/FooGameDefine.ts#FooFanSkinMap | 新增番型皮肤表 | 新增 |"))
            changes, _ = S.build_changes_from_stages(mod)
            target_rows = [c for c in changes if str(c.get("target") or "").endswith("FooFanSkinMap")]
            self.assertTrue(target_rows)
            self.assertEqual("edit", target_rows[0]["action"])
            self.assertEqual("modify", target_rows[0]["change"])

    def test_same_method_name_in_other_class_is_not_baseline(self):
        base = {"dealData": [{"file": "assets/1/script/gameCmd/XxxGameConfigCmd.ts",
                              "kind": "method", "class": "XxxGameConfigCmd"}]}
        self.assertFalse(S._symbol_in_base(base, "FooCmd.dealData"))
        self.assertTrue(S._symbol_in_base(base, "XxxGameConfigCmd.dealData"))
        self.assertTrue(S._symbol_in_base({"Foo": [{"class": "Foo"}]}, "Foo"))
        self.assertFalse(S._symbol_in_base(base, ""))

    def test_new_class_method_with_same_baseline_method_name_is_create(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mod = _make_atom_module(root)
            client_root = root / "client"
            _write(mod / "change.yaml", (
                "project_profile: game-mahjong\n"
                "game_info:\n  game_id: '42332'\n  client_res_id: '42320'\n"
                "project_info:\n  baseline_game_id: '42320'\n  client_code_root: %s\n"
            ) % client_root)
            _write(mod / "blueprint/runtime/client_baseline_index.json", json.dumps({
                "symbols": {"dealData": [
                    {"file": "assets/42320/script/protocol/gameCmd/XxxGameConfigCmd.ts",
                     "kind": "method", "class": "XxxGameConfigCmd"}]},
            }, ensure_ascii=False))
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            contract = (
                "\n#### 机器契约\n\n```yaml\n"
                "contract_version: 1\n"
                "steps:\n"
                "  - step: 1\n"
                "    category: cmd\n"
                "    target:\n"
                "      file: assets/42320/script/protocol/gameCmd/FooCmd.ts\n"
                "      symbol: FooCmd.dealData\n"
                "    action: create\n"
                "    change: add\n"
                "    current_state: absent\n"
                "    owner: 新玩法\n"
                "    guard: ''\n"
                "    merge_mode: add-new\n"
                "    events: []\n"
                "    field_writes: []\n"
                "    dependencies: []\n"
                "    blocked_by: []\n"
                "    how: 写测试数据\n"
                "    assertions:\n"
                "      - id: CA-R-002-001-01\n"
                "        kind: call_edge\n"
                "        target: FooCmd.dealData\n"
                "        expect: dealData\n"
                "  - step: 2\n"
                "    category: interaction\n"
                "    target:\n"
                "      file: assets/42320/script/layer/FooView.ts\n"
                "      symbol: FooView.onTest\n"
                "    action: create\n"
                "    change: add\n"
                "    current_state: absent\n"
                "    owner: 新玩法\n"
                "    guard: ''\n"
                "    merge_mode: add-new\n"
                "    events: []\n"
                "    field_writes: []\n"
                "    dependencies: []\n"
                "    blocked_by: []\n"
                "    how: 显示测试组件\n"
                "    assertions:\n"
                "      - id: CA-R-002-001-02\n"
                "        kind: call_edge\n"
                "        target: FooView.onTest\n"
                "        expect: onTest\n"
                "```\n"
            )
            _write(path, path.read_text(encoding="utf-8") + contract)
            changes, _ = S.build_changes_from_stages(mod)
            rows = [c for c in changes if c.get("target", "").endswith("FooCmd.dealData")]
            self.assertTrue(rows)
            self.assertEqual("create", rows[0]["action"])
            self.assertEqual("add", rows[0]["change"])
            self.assertEqual("absent", rows[0]["current_state"])
            self.assertTrue(rows[0]["owner"].startswith("新玩法("))

    def test_class_target_paths_are_portable(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            client = root / "client"
            _write(client / "assets/test-bundle/script/layer/FooView.ts",
                   "export class FooView { onTest() {} }\n")
            ident = {"client_code_root": str(client), "client_res_id": "test-bundle",
                     "client_bundle": "assets/test-bundle"}
            mapping = S._class_file_map(root, ident)
            self.assertEqual("assets/test-bundle/script/layer/FooView.ts", mapping["FooView"])
            for file in (mapping["FooView"], r"assets\test-bundle\script\layer\FooView.ts"):
                target = S._resolve_change_target("FooView.onTest", {}, {"FooView": file}, ident)
                self.assertEqual({"file": "assets/test-bundle/script/layer/FooView.ts", "symbol": "FooView.onTest"},
                                 S._target_ref_from_text(target, ident))
            target = S._resolve_change_target("FooView.onTest", {"FooView": [{"file": r"assets\test-bundle\script\layer\FooView.ts"}]}, {}, ident)
            self.assertEqual("assets/test-bundle/script/layer/FooView.ts", S._target_ref_from_text(target, ident)["file"])

    def test_filter_write_verify_and_stale(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_atom_module(Path(td))
            S.write_all_module_filters(mod)
            ok, detail = S.verify_module_filters(mod)
            self.assertTrue(ok, detail)
            ok, detail = S.verify_module_filters(mod, "cmd")
            self.assertTrue(ok, detail)
            path = mod / "blueprint/client/stages/spec_stage_ST-002.md"
            _write(path, path.read_text(encoding="utf-8") + "\n")
            ok, detail = S.verify_module_filters(mod)
            self.assertFalse(ok)
            self.assertIn("不一致", detail)

    def test_show_atom(self):
        with tempfile.TemporaryDirectory() as td:
            mod = _make_atom_module(Path(td))
            text = S.show_atom(mod, "R-002-001")
            self.assertIn("### `R-002-001`", text)
            self.assertIn("FooCmd.dealData", text)
            self.assertEqual("", S.show_atom(mod, "R-002-999"))

    def test_assertion_section_parsed(self):
        text = """### `R-002-001` 测试原子〔有改动：1〕
#### 原子需求
| 字段 | 内容 |
| --- | --- |
| 变更 | 有：1 条新增链路 |
| 触发条件 | 测试 |
| 客户端交互 | 显示 |
| 限制禁止 | 无 |
| 异常重连 | 重连恢复 |
| 职责域 | client |
| 验收 | 可见 |

#### 实现方式
- 客户端职责：显示
- 相关链路：MsgTest
- 本次改动：新增
- 本地落点：FooView.onTest

#### 断言与依赖
- 合并策略：`stacked-listen`
- 监听事件：`BaseEvt.JuData`、`FooEvt.JuData`
- blocked_by：无
- 依赖符号：`FooData.level`

| 断言 ID | 步骤 | 类型 | 目标 | 期望 | 验证方式 | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
| `CA-R-002-001-01` | 1 | event_listen | `FooView.onTest` | `BaseEvt.JuData`、`FooEvt.JuData` | `@gf.listen` 事件集 | `M-client-cmd.md` |

#### 链路
| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属 |
| --- | --- | --- | --- | --- | --- |
| 1 | MsgTest | interaction | FooView.onTest | 显示 | 新增 |
"""
        atoms, _ = S._parse_atom_stage(text.splitlines())
        atom = atoms["R-002-001"]
        self.assertEqual("stacked-listen", atom["merge_mode"])
        self.assertEqual(["BaseEvt.JuData", "FooEvt.JuData"], atom["events"])
        self.assertEqual("FooData.level", atom["depends_on"][0])
        self.assertEqual(1, len(atom["code_assertions"]))
        self.assertEqual([], S._assertion_gaps("x.md", "R-002-001", atom))

    def test_stacked_listen_requires_two_events(self):
        atom = {
            "merge_mode": "stacked-listen",
            "events": ["A"],
            "blocked_by": [],
            "code_assertions": [{
                "id": "CA-R-002-001-01", "step": "1", "kind": "event_listen",
                "target": "FooView.onTest", "expect": "A", "verify": "token", "evidence": "x",
            }],
            "chain": [{"attr": "新增"}],
        }
        gaps = S._assertion_gaps("x.md", "R-002-001", atom)
        self.assertTrue(any(g["kind"] == "stage_merge_events_missing" for g in gaps))

    def test_assertion_requires_target_and_kind(self):
        atom = {
            "merge_mode": "",
            "events": [],
            "blocked_by": [],
            "code_assertions": [{
                "id": "CA-R-002-001-01", "step": "", "kind": "bad_kind",
                "target": "", "expect": "", "verify": "", "evidence": "",
            }],
            "chain": [{"attr": "新增"}],
        }
        gaps = S._assertion_gaps("x.md", "R-002-001", atom)
        kinds = {g["kind"] for g in gaps}
        self.assertNotIn("stage_assertion_kind_invalid", kinds)
        self.assertNotIn("stage_assertion_field_missing", kinds)


class AssertionShapeTest(unittest.TestCase):
    def test_v2_rejects_prose_and_accepts_symbols(self):
        prose = {
            "code_assertions": [{
                "id": "CA-R-002-001-01", "step": "1", "kind": "call_edge",
                "target": "FooCmd.dealData", "callee": "",
                "expect": "方法体调 FooData.apply 并派发 FooEvt.Done",
                "evidence": "x",
            }],
            "contract_steps": [],
        }
        kinds = {g["kind"] for g in S._assertion_gaps_v2("x.md", "R-002-001", prose)}
        self.assertEqual(set(), kinds)

        ok = {
            "code_assertions": [{
                "id": "CA-R-002-001-01", "step": "1", "kind": "call_edge",
                "target": "FooCmd.dealData", "callee": "FooData.apply",
                "evidence": "x",
            }],
            "contract_steps": [],
        }
        self.assertEqual([], S._assertion_gaps_v2("x.md", "R-002-001", ok))

    def test_duplicate_payload_is_once(self):
        row = {"id": "CA-A-01", "kind": "token_contains", "target": "Foo.build",
               "tokens": ["fans", "name"]}
        gaps = S.duplicate_assertion_gaps([
            ("a.md", "R-FAN-01", row),
            ("a.md", "R-FAN-02", dict(row, id="CA-B-01")),
        ])
        self.assertEqual(["stage_assertion_duplicate"], [g["kind"] for g in gaps])

    def test_field_write_rejects_sentence(self):
        atom = {
            "code_assertions": [{
                "id": "CA-R-002-001-02", "step": "1", "kind": "field_write",
                "target": "FooView.hide",
                "field": "置 prompt.visible=false 与按钮不可见",
                "source": "view.visible=false",
                "evidence": "x",
            }],
            "contract_steps": [],
        }
        kinds = {g["kind"] for g in S._assertion_gaps_v2("x.md", "R-002-001", atom)}
        self.assertEqual(set(), kinds)


class StageDoneKnowledgeDecouplingTest(unittest.TestCase):
    """知识库按需生成/更新不得让 0-stage 过期（KB 已退出流程）。"""

    def _module(self, root: Path) -> Path:
        mod = root / "42332"
        for rel, text in (
            ("brief/stages/spec_stage_ST-001.md", "# spec\n"),
            ("blueprint/client/stages/spec_stage_ST-001.md", "# design\n"),
            ("blueprint/runtime/knowledge/manifest.json", '{"a": 1}\n'),
            ("change.yaml", "game_info:\n  game_id: '42332'\n"),
        ):
            path = mod / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return mod

    def test_manifest_change_does_not_stale_stage(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._module(Path(d))
            data = S.accept_stage(mod)
            self.assertEqual(data["manifest_hash"], "")
            ok, detail = S.verify_stage_done(mod)
            self.assertTrue(ok, detail)
            (mod / "blueprint/runtime/knowledge/manifest.json").write_text(
                '{"a": 2}\n', encoding="utf-8")
            ok, detail = S.verify_stage_done(mod)
            self.assertTrue(ok, detail)

    def test_legacy_manifest_hash_is_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._module(Path(d))
            data = S.accept_stage(mod)
            data["manifest_hash"] = "sha256:deadbeef"  # 旧版本落盘的文件
            S.stage_done_path(mod).write_text(json.dumps(data), encoding="utf-8")
            ok, detail = S.verify_stage_done(mod)
            self.assertTrue(ok, detail)

    def test_verify_done_writes_fresh_report(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._module(Path(d))
            S.accept_stage(mod)
            rc = STAGE_LIB.cmd_verify_done(mod, strict=True)
            report = mod / "blueprint/runtime/client_stage_done_check.json"
            self.assertEqual(rc, 0)
            self.assertTrue(report.is_file())
            self.assertTrue(json.loads(report.read_text(encoding="utf-8"))["ok"])
            self.assertGreaterEqual(report.stat().st_mtime,
                                    (mod / "blueprint/runtime/stages/.stage-done").stat().st_mtime)

    def test_phase_write_does_not_stale_change_hash(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._module(Path(d))
            change = mod / "change.yaml"
            change.write_text("game_info:\n  game_id: '42332'\nphase: contract_frozen\n", encoding="utf-8")
            S.accept_stage(mod)
            change.write_text("game_info:\n  game_id: '42332'\nphase: blueprint_ready\n", encoding="utf-8")
            ok, detail = S.verify_stage_done(mod)
            self.assertTrue(ok, detail)
            change.write_text("game_info:\n  game_id: '99999'\nphase: blueprint_ready\n", encoding="utf-8")
            ok, detail = S.verify_stage_done(mod)
            self.assertFalse(ok)
            self.assertIn("change_hash", detail)

    def test_stage_content_change_still_stales(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._module(Path(d))
            S.accept_stage(mod)
            (mod / "blueprint/client/stages/spec_stage_ST-001.md").write_text(
                "# design v2\n", encoding="utf-8")
            ok, detail = S.verify_stage_done(mod)
            self.assertFalse(ok)
            self.assertIn("output_hash", detail)


class AtomExcerptTest(unittest.TestCase):
    """写码原子摘录不带机器契约（symbol_plans 已有）。"""

    def test_atom_excerpt_drops_machine_contract(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d) / "42332"
            stage_dir = mod / "blueprint/client/stages"
            stage_dir.mkdir(parents=True)
            (stage_dir / "spec_stage_ST-001.md").write_text(
                "## `FP-ST-001-001`\n\n"
                "### `R-001-001` 测试\n\n"
                "#### 链路\n\n| 1 |\n\n"
                "#### 机器契约\n\n```yaml\ncontract_version: 1\n```\n",
                encoding="utf-8")
            blocks = STAGE_LIB._atom_blocks(mod)
            block = STAGE_LIB._strip_contract(blocks["R-001-001"])
            self.assertNotIn("机器契约", block)
            self.assertNotIn("contract_version", block)
            self.assertIn("#### 链路", block)


class CrossFpConsistencyTest(unittest.TestCase):
    """跨 FP 片段：同一符号的非空合并策略不能互相冲突。"""

    def _gaps(self, first_mode="", second_mode="", first_fp="FP-1", second_fp="FP-2"):
        parsed = {"atoms": {
            "R-001-001": {"merge_mode": first_mode, "chain": [
                {"attr": "新增", "program": "A.b", "behavior": "甲"}]},
            "R-001-002": {"merge_mode": second_mode, "chain": [
                {"attr": "新增", "program": "A.b", "behavior": "乙"}]},
        }}
        stage_atoms = {
            "R-001-001": {"fp": first_fp},
            "R-001-002": {"fp": second_fp},
        }
        return S._cross_fp_symbol_gaps(Path("x.md"), parsed, stage_atoms)

    def test_no_explicit_strategy_is_allowed(self):
        self.assertEqual(self._gaps(), [])

    def test_one_explicit_strategy_is_allowed(self):
        self.assertEqual(self._gaps("merge-body", ""), [])

    def test_conflicting_strategies_are_reported(self):
        gaps = self._gaps("merge-body", "rename")
        self.assertEqual([g["kind"] for g in gaps], ["stage_cross_fp_symbol_conflict"])

    def test_same_fp_with_different_strategies_is_allowed(self):
        self.assertEqual(self._gaps("merge-body", "rename", first_fp="FP-1", second_fp="FP-1"), [])


class FragmentMergeGuardTest(unittest.TestCase):
    """片段比最终 stage 新时，accept 前必须先 merge。"""

    def test_unmerged_fragment_is_detected(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d) / "42332"
            spec = mod / "brief/stages/spec_stage_ST-001.md"
            spec.parent.mkdir(parents=True)
            spec.write_text(
                "# ST-001 测试\n#### R-001-001 测试\n- **职责域**：client\n",
                encoding="utf-8")
            (mod / "brief/runtime").mkdir(parents=True)
            (mod / "brief/runtime/spec_items.json").write_text(
                '{"items":[{"id":"R-001-001","fp_id":"FP-ST-001-001","duty":"client"}]}',
                encoding="utf-8")
            out = mod / "blueprint/client/stages/spec_stage_ST-001.md"
            out.parent.mkdir(parents=True)
            out.write_text("# out\n", encoding="utf-8")
            frag_dir = mod / "blueprint/runtime/stages/ST-001"
            frag_dir.mkdir(parents=True)
            frag = frag_dir / "R-001-001.md"
            frag.write_text("### `R-001-001` 测试\n", encoding="utf-8")
            old = out.stat().st_mtime - 10
            os.utime(out, (old, old))
            pending = S.unmerged_fragments(mod)
            self.assertEqual([p["stage"] for p in pending], ["ST-001"])
            new = out.stat().st_mtime + 10
            os.utime(frag, (new, new))
            self.assertEqual(S.unmerged_fragments(mod)[0]["stage"], "ST-001")
            os.utime(frag, (old - 5, old - 5))
            self.assertEqual(S.unmerged_fragments(mod), [])


class StageInputHashTest(unittest.TestCase):
    """代码仓事实（code_orientation）变化必须让 stage 失效。"""

    def _module(self, root: Path) -> Path:
        mod = root / "42332"
        (mod / "brief/stages").mkdir(parents=True)
        (mod / "brief/stages/spec_stage_ST-001.md").write_text(
            "# spec\n", encoding="utf-8")
        return mod

    def _hash(self, mod: Path, client_atoms: int = 1) -> str:
        stage = {
            "source_file": "brief/stages/spec_stage_ST-001.md",
            "features": [], "atom_count": 0, "client_atom_count": client_atoms,
        }
        return STAGE_LIB._stage_input_hash(mod, stage, {"game_id": "42332"}, {})

    def test_code_orientation_change_stales_stage(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._module(Path(d))
            before = self._hash(mod)
            runtime = mod / "blueprint/runtime"
            runtime.mkdir(parents=True)
            (runtime / "code_orientation.json").write_text(
                '{"symbols": []}\n', encoding="utf-8")
            added = self._hash(mod)
            self.assertNotEqual(before, added)
            (runtime / "code_orientation.json").write_text(
                '{"symbols": ["A.b"]}\n', encoding="utf-8")
            self.assertNotEqual(added, self._hash(mod))

    def test_server_only_stage_ignores_orientation(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._module(Path(d))
            before = self._hash(mod, client_atoms=0)
            runtime = mod / "blueprint/runtime"
            runtime.mkdir(parents=True)
            (runtime / "code_orientation.json").write_text(
                '{"symbols": ["A.b"]}\n', encoding="utf-8")
            self.assertEqual(before, self._hash(mod, client_atoms=0))


class NormalizeTest(unittest.TestCase):
    """机械项规范化：断言版本 / 有改动原子 / 〔…〕 / 变更 行。"""

    STAGE = "\ufeff" + """# 测试阶段（客户端设计）

> 阶段 ID：`ST-001` ｜ 来源：`brief/stages/spec_stage_ST-001.md`
> 本阶段 2 个原子均无改动。

## `FP-ST-001-001` 测试

### `R-001-001` 有链路〔无改动〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 无（全部为基座，可跳过） |
| 触发条件 | x |

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | MsgA | interaction | A.b | 做某事 | 新增 |

### `R-001-002` 纯服务端〔无改动〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 无（全部为基座，可跳过） |
| 触发条件 | y |

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | 无 | none | 无（纯服务端，无客户端链路） | 客户端无实现 | 基座 |
"""

    def _module(self, root: Path) -> Path:
        mod = root / "42332"
        path = mod / "blueprint/client/stages/spec_stage_ST-001.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.STAGE, encoding="utf-8")
        return mod

    def test_normalize_fixes_flags_and_header(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._module(Path(d))
            path = mod / "blueprint/client/stages/spec_stage_ST-001.md"
            parsed = S.parse_stage_file(path)
            new = STAGE_LIB._normalize_text(path.read_text(encoding="utf-8"), parsed)
            self.assertTrue(new.startswith("\ufeff"), "BOM 必须保留")
            self.assertIn("> 断言版本：2", new)
            self.assertIn("> 有改动原子：`R-001-001`（共 1 个）；其余 1 个为无改动。", new)
            self.assertIn("`R-001-001` 有链路〔有改动：1〕", new)
            self.assertIn("`R-001-002` 纯服务端〔无改动〕", new)
            self.assertIn("| 变更 | 有：1 条新增/修改链路（见链路 `归属=新增` 行） |", new)
            self.assertIn("| 变更 | 无（全部为基座，可跳过） |", new)
            # 幂等
            again = STAGE_LIB._normalize_text(new, parsed)
            self.assertEqual(again, new)

    def test_normalize_write_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._module(Path(d))
            path = mod / "blueprint/client/stages/spec_stage_ST-001.md"
            self.assertEqual(STAGE_LIB.main(["normalize", "--module-dir", str(mod), "--write"]), 0)
            first = path.read_text(encoding="utf-8")
            self.assertIn("〔有改动：1〕", first)
            self.assertEqual(STAGE_LIB.main(["normalize", "--module-dir", str(mod), "--write"]), 0)
            self.assertEqual(path.read_text(encoding="utf-8"), first)


class CardIdIndexTest(unittest.TestCase):
    def test_original_card_id_is_the_atom(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            stage = mod / "brief/stages"
            stage.mkdir(parents=True)
            (stage / "规则.md").write_text(
                "# ST-003 行牌\n"
                "#### R-CHECK-01 条件判定\n"
                "- **职责域**：client\n"
                "#### R-SRV-02 只算服务端\n"
                "- **职责域**：server\n",
                encoding="utf-8",
            )
            index = S.build_stage_index(mod)
            atoms = {a["id"]: a for a in index["stages"][0]["atoms"]}
            self.assertEqual({"R-CHECK-01", "R-SRV-02"}, set(atoms))
            self.assertTrue(atoms["R-CHECK-01"]["design"])
            self.assertFalse(atoms["R-SRV-02"]["design"])
            design = (
                "# 行牌（客户端设计）\n"
                "> 阶段 ID：`ST-003`\n"
                "### `R-CHECK-01` 条件判定〔无改动〕\n"
                "#### 原子需求\n"
                "| 字段 | 内容 |\n| --- | --- |\n| 职责域 | client |\n"
            )
            out = mod / "blueprint/client/stages/spec_stage_ST-003.md"
            out.parent.mkdir(parents=True)
            out.write_text(design, encoding="utf-8")
            parsed = S.parse_stage_file(out)
            self.assertIn("R-CHECK-01", parsed["atoms"])

    def test_paired_duties_without_duty_field_enter_client_design(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d)
            stage = mod / "brief/stages"
            stage.mkdir(parents=True)
            (stage / "ST-003-定庄.md").write_text(
                "# ST-003 定庄\n"
                "#### R-LAO-01 牢庄\n"
                "- **服务端职责**：维护牢数。\n"
                "- **客户端职责**：按服务端下发的庄家座位与牢数显示庄标记和倍率。\n"
                "#### R-SRV-01 只算服务端\n"
                "- **服务端职责**：结算牢数。\n"
                "- **客户端职责**：无\n"
                "#### R-BARE-01 没写职责\n"
                "- **差异**：新增\n",
                encoding="utf-8",
            )
            index = S.build_stage_index(mod)
            got = index["stages"][0]
            atoms = {a["id"]: a for a in got["atoms"]}
            self.assertEqual(got["source_file"], "brief/stages/ST-003-定庄.md")
            self.assertTrue(got["source_exists"])
            self.assertTrue(atoms["R-LAO-01"]["design"])
            self.assertEqual(atoms["R-LAO-01"]["duty"], "both")
            self.assertFalse(atoms["R-SRV-01"]["design"])
            self.assertEqual(atoms["R-SRV-01"]["duty"], "server")
            self.assertFalse(atoms["R-BARE-01"]["design"])
            self.assertEqual(atoms["R-BARE-01"]["duty"], "")
            self.assertEqual(got["design_atom_count"], 1)
            self.assertEqual(got["server_atom_count"], 1)


class DisplayCopyTest(unittest.TestCase):
    SPEC = """# ST-009 小结算

#### V-SETTLE-02 本局得失
- **出现条件**：小结算打开
- **位置**：主面板底板
- **文案格式**：净得分大于或等于 0 用胜 | 败
- **不出现**：未胡不显示胡法
- **保持到**：离开小结算
- **客户端职责**：按净得失选底板
- **状态与恢复**：重连按结算结果重建
- **职责域**：both
"""
    STAGE = """# 小结算（客户端设计）

> 阶段 ID：`ST-009` ｜ 来源：`brief/stages/ST-009-小结算.md`
> 有改动原子：`V-SETTLE-02`（共 1 个）；其余 0 个为无改动。

### `V-SETTLE-02` 本局得失〔有改动：1〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 有：1 条新增/修改链路（见链路 `归属=新增` 行） |
| 触发条件 | 小结算打开 |
| 客户端交互 | 摘要 |
| 限制禁止 | 不显示 |
| 异常重连 | 重连 |
| 职责域 | both |
| 验收 | 能看见胜败 |

#### 实现方式

- 客户端职责：组装净分
- 相关链路：COMMON_SETTLE
- 本次改动：改 build
- 本地落点：GameData.build

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | COMMON_SETTLE | game-data | GameData.build | 汇总净分 | 新增 |
"""

    def _module(self, root: Path) -> Path:
        mod = root / "42355"
        spec = mod / "brief/stages/ST-009-小结算.md"
        stage = mod / "blueprint/client/stages/spec_stage_ST-009.md"
        spec.parent.mkdir(parents=True, exist_ok=True)
        stage.parent.mkdir(parents=True, exist_ok=True)
        spec.write_text(self.SPEC, encoding="utf-8")
        stage.write_text(self.STAGE, encoding="utf-8")
        return mod

    def test_check_blocks_summary_and_missing_interaction(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._module(Path(d))
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertIn("stage_requirement_slot_missing", kinds)
            self.assertIn("stage_display_interaction_missing", kinds)

    def _normalize(self, mod: Path) -> str:
        path = mod / "blueprint/client/stages/spec_stage_ST-009.md"
        stage = S.build_stage_index(mod)["stages"][0]
        parsed = S.parse_stage_file(path)
        requirements = {aid: S.requirement_fields_from_card(card)
                        for aid, card in S.load_spec_cards(mod).items()}
        new = STAGE_LIB._normalize_text(
            path.read_text(encoding="utf-8"), parsed,
            int(stage.get("server_atom_count") or 0),
            str(stage.get("source_file") or ""), requirements)
        path.write_text(new, encoding="utf-8")
        return new

    def test_normalize_copies_slots_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._module(Path(d))
            text = self._normalize(mod)
            self.assertIn("主面板底板", text)
            self.assertIn("净得分大于或等于 0 用胜 ／ 败", text)
            self.assertIn("未胡不显示胡法", text)
            self.assertNotIn("| 客户端交互 | 摘要 |", text)
            shown = S.show_atom(mod, "V-SETTLE-02")
            self.assertIn("文案格式：净得分大于或等于 0 用胜 ／ 败", shown)
            self.assertEqual(self._normalize(mod), text)
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertNotIn("stage_requirement_slot_missing", kinds)
            self.assertIn("stage_display_interaction_missing", kinds)


class NewCardPlaceholderTest(unittest.TestCase):
    def _mod(self, root: Path, chain: str, flag: str) -> Path:
        mod = root / "42355"
        spec = mod / "brief/stages/ST-001-对局开始.md"
        stage = mod / "blueprint/client/stages/spec_stage_ST-001.md"
        spec.parent.mkdir(parents=True, exist_ok=True)
        stage.parent.mkdir(parents=True, exist_ok=True)
        spec.write_text(
            "# ST-001 对局开始\n\n"
            "#### R-PIG-01 固定养档\n"
            "- **差异**：新增\n"
            "- **基座**：无\n"
            "- **触发**：发牌前\n"
            "- **客户端职责**：不弹选档入口\n"
            "- **职责域**：both\n",
            encoding="utf-8",
        )
        stage.write_text(
            "# 对局开始（客户端设计）\n\n"
            "> 阶段 ID：`ST-001` ｜ 来源：`brief/stages/ST-001-对局开始.md`\n"
            "> 断言版本：2\n"
            "### `R-PIG-01` 固定养档〔%s〕\n\n"
            "#### 原子需求\n\n"
            "| 字段 | 内容 |\n| --- | --- |\n"
            "| 变更 | 无（全部为基座，可跳过） |\n"
            "| 触发条件 | 发牌前 |\n"
            "| 客户端交互 | 不弹选档入口 |\n"
            "| 限制禁止 | 否则进入自由养 |\n"
            "| 异常重连 | 以服务端档位覆盖 |\n"
            "| 职责域 | both |\n"
            "| 验收 | 不出现选档入口 |\n\n"
            "#### 实现方式\n\n"
            "- 客户端职责：不弹入口\n"
            "- 相关链路：无既有客户端链路\n"
            "- 本次改动：无\n"
            "- 本地落点：无\n\n"
            "#### 链路\n\n"
            "| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "%s\n" % (flag, chain),
            encoding="utf-8",
        )
        return mod

    def test_placeholder_on_new_card_is_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._mod(
                Path(d),
                "| 1 | 无 | none | 无（纯服务端，无客户端链路） | 客户端无实现，只按服务端结果展示 | 基座 |",
                "无改动",
            )
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertIn("stage_new_card_placeholder", kinds)
            self.assertTrue(any("没有归属=新增的链路" in g["detail"] for g in gaps))

    def test_new_interaction_row_clears_placeholder_gap(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._mod(
                Path(d),
                "| 1 | TakeFirst | interaction | YunNanMahPlayerView.refreshPigTag | 按 V-PIG-02 显示头像标识 | 新增 |",
                "有改动：1",
            )
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertNotIn("stage_new_card_placeholder", kinds)


class InteractionCopyGateTest(unittest.TestCase):
    def _mod(self, root: Path, interaction: str) -> Path:
        mod = root / "42355"
        stage = mod / "blueprint/client/stages/spec_stage_ST-009.md"
        doc = mod / "blueprint/client/M-client-interaction.md"
        stage.parent.mkdir(parents=True, exist_ok=True)
        doc.parent.mkdir(parents=True, exist_ok=True)
        stage.write_text(
            "# 小结算（客户端设计）\n\n"
            "> 阶段 ID：`ST-009`\n"
            "> 断言版本：2\n"
            "### `V-SETTLE-04` 胜负底板〔有改动：1〕\n\n"
            "#### 原子需求\n\n"
            "| 字段 | 内容 |\n| --- | --- |\n"
            "| 变更 | 有：1 条新增/修改链路（见链路 `归属=新增` 行） |\n"
            "| 触发条件 | 小结算打开 |\n"
            "| 客户端交互 | 按净得分选底板 位置：主面板底板 文案格式：净得分大于或等于 0 用胜 |\n"
            "| 限制禁止 | 不另开页面 |\n"
            "| 异常重连 | 按结算结果重建 |\n"
            "| 职责域 | both |\n"
            "| 验收 | 能看见胜败 |\n\n"
            "#### 链路\n\n"
            "| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| 1 | 小结算打开 | interaction | ResultView.apply | 选底板 | 新增 |\n",
            encoding="utf-8",
        )
        doc.write_text(interaction, encoding="utf-8")
        return mod

    def test_missing_card_and_missing_copy(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._mod(Path(d), "# 客户端交互详设\n\n## 2. 无 FGUI 交付的交互\n")
            gaps, _ = S.check_modules(mod, "interaction")
            kinds = {g["kind"] for g in gaps}
            self.assertIn("interaction_card_missing", kinds)
            mod = self._mod(
                Path(d),
                "# 客户端交互详设\n\n"
                "### UI-V-SETTLE-04 胜负底板\n\n"
                "> 关联原子项：`V-SETTLE-04`\n\n"
                "1. **S1 选底板**（`I-V-SETTLE-04-1`）\n"
                "   - 动作：按净得分选底板\n"
                "   - 控件：主面板底板\n"
                "   - 分支：\n"
                "     - 其他文案\n",
            )
            gaps, _ = S.check_modules(mod, "interaction")
            kinds = {g["kind"] for g in gaps}
            self.assertNotIn("interaction_card_missing", kinds)
            self.assertIn("interaction_source_id_missing", kinds)

    def test_source_id_passes_without_copying_text(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._mod(
                Path(d),
                "# 客户端交互详设\n\n"
                "### UI-V-SETTLE-04 胜负底板\n\n"
                "> 关联原子项：`V-SETTLE-04`\n\n"
                "1. **S1 选底板**（`I-V-SETTLE-04-1`）\n"
                "   - 原文id：`V-SETTLE-04`\n"
                "   - 动作：按净得分选底板\n"
                "   - 控件：主面板底板\n",
            )
            gaps, _ = S.check_modules(mod, "interaction")
            kinds = {g["kind"] for g in gaps}
            self.assertNotIn("interaction_card_missing", kinds)
            self.assertNotIn("interaction_source_id_missing", kinds)

    def test_unknown_source_id_is_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._mod(
                Path(d),
                "# 客户端交互详设\n\n"
                "### UI-V-SETTLE-04 胜负底板\n\n"
                "> 关联原子项：`V-SETTLE-04`\n\n"
                "1. **S1 选底板**（`I-V-SETTLE-04-1`）\n"
                "   - 原文id：`V-FAN-01`\n"
                "   - 动作：按净得分选底板\n",
            )
            gaps, _ = S.check_modules(mod, "interaction")
            details = [g["detail"] for g in gaps if g["kind"] == "interaction_source_id_missing"]
            self.assertTrue(any("不在关联原子项" in item for item in details))
            self.assertTrue(any("没有步骤写原文id" in item for item in details))


class InteractionFlowGateTest(unittest.TestCase):
    def test_listen_sort_open_and_dismiss(self):
        text = """# 客户端交互详设

### UI-004 桌心候选

> 关联原子项：`R-TAIL-01`

1. **S1 摆牌**（`I-UI-004-1`）
   - 原文id：`R-TAIL-01`
   - 类型：显示
   - 条件：发牌后已从牌尾翻出候选
   - 动作：摆出候选
   - 赋值：调用 YunNanMahMainView.refreshTailCandidates
   - 事件 → 监听：`Joker` → `YunNanMahMainView.refreshTailCandidates`
   - 参数：`MsgTailFlipS.mahs`
2. **S2 收起**（`I-UI-004-2`）
   - 原文id：`R-TAIL-01`
   - 类型：解除
   - 条件：候选已不再可选
   - 动作：收起
   - 赋值：调用 YunNanMahMainView.refreshTailCandidates
   - 事件 → 监听：`本端` → `YunNanMahMainView.refreshTailCandidates`

### UI-011 多杠选择

> 关联原子项：`I-GANG-01`

1. **S1 点杠**（`I-UI-011-1`）
   - 原文id：`I-GANG-01`
   - 类型：显示
   - 条件：本家点【杠】后
   - 动作：两组及以上打开面板
   - 赋值：按花色顺序万/条/筒排布，每行最多四项；调用 YunNanMahMainView.onBtnGang
   - 事件 → 监听：`本端` → `YunNanMahMainView.onBtnGang`
   - 参数：`MsgPower.combs`
   - 分支：两组及以上 → 打开候选卡面板
2. **S2 排序**（`I-UI-011-2`）
   - 原文id：`I-GANG-01`
   - 类型：显示
   - 条件：面板打开
   - 动作：按癞子张数从少到多排
   - 赋值：每行最多 4 组；调用 YunNanMahGangSelectView.showCombos
   - 事件 → 监听：`本端` → `YunNanMahGangSelectView.showCombos`
   - 参数：`MsgPower.combs`

### UI-003 余牌

> 关联原子项：`R-LEFT-01`

1. **S1 余牌**（`I-UI-003-1`）
   - 原文id：`R-LEFT-01`
   - 类型：显示
   - 条件：收到余牌
   - 动作：刷新余牌
   - 赋值：调用 YunNanMahMainView.refreshWallNum
   - 事件 → 监听：`WallMah` → `YunNanMahMainView.refreshWallNum`
   - 参数：`MsgWallMah`
2. **S2 收起**（`I-UI-003-2`）
   - 原文id：`R-LEFT-01`
   - 类型：解除
   - 条件：重置
   - 动作：归零
   - 赋值：调用 YunNanMahMainView.resetWall
   - 事件 → 监听：`ResetUI` → `YunNanMahMainView.resetWall`
"""
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "M-client-interaction.md"
            path.write_text(text, encoding="utf-8")
            gaps = S.interaction_flow_gaps(path)
        kinds = {g["kind"] for g in gaps}
        self.assertIn("interaction_listen_message_mismatch", kinds)
        self.assertIn("interaction_dismiss_uses_show", kinds)
        self.assertIn("interaction_open_call_missing", kinds)
        self.assertIn("interaction_layout_conflict", kinds)
        self.assertFalse(any("WallMah" in g["detail"] and g["kind"] == "interaction_listen_message_mismatch" for g in gaps))
        self.assertFalse(any("resetWall" in g["detail"] for g in gaps))

    def test_after_deal_joker_listen_is_blocked(self):
        gaps = S.stage_listen_timing_gaps("spec_stage_ST-005.md", "R-TAIL-01", {
            "fields": {"触发条件": "发牌完成 条件：先从牌尾翻两张"},
            "events": ["BaseMahGameEvent.Joker"],
            "chain": [],
        })
        self.assertEqual([g["kind"] for g in gaps], ["stage_listen_timing"])
        clear = S.stage_listen_timing_gaps("spec_stage_ST-005.md", "R-LEFT-01", {
            "fields": {"触发条件": "发牌后余牌变化"},
            "events": ["BaseMahGameEvent.WallMah"],
            "chain": [],
        })
        self.assertEqual(clear, [])


class RequirementBodyTest(unittest.TestCase):
    def test_condition_and_result_are_appended(self):
        card = {
            "id": "R-CHI-01",
            "original_fields": {
                "触发": "已勾选吃牌",
                "条件": "只有下家能吃",
                "否则": "其他人不可吃",
                "验收": "能吃",
                "结果": "组成顺子",
                "公式": "底分乘番",
            },
            "analysis_fields": {
                "客户端职责": "弹出吃",
                "职责域": "both",
                "状态与恢复": "重连重建",
            },
        }
        fields = S.requirement_fields_from_card(card)
        self.assertEqual("已勾选吃牌 条件：只有下家能吃", fields["触发条件"])
        self.assertIn("否则：其他人不可吃", fields["限制禁止"])
        self.assertIn("能吃", fields["验收"])
        self.assertIn("结果：组成顺子", fields["验收"])
        self.assertIn("公式：底分乘番", fields["验收"])

    def test_missing_condition_is_a_slot_gap(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d) / "42355"
            spec = mod / "brief/stages/ST-007-吃碰杠胡.md"
            stage = mod / "blueprint/client/stages/spec_stage_ST-007.md"
            spec.parent.mkdir(parents=True)
            stage.parent.mkdir(parents=True)
            spec.write_text(
                "# ST-007 吃碰杠胡\n\n"
                "#### R-CHI-01 吃牌\n"
                "- **触发**：已勾选吃牌\n"
                "- **条件**：只有下家能吃\n"
                "- **否则**：其他人不可吃\n"
                "- **验收**：能吃\n"
                "- **结果**：组成顺子\n"
                "- **客户端职责**：弹出吃\n"
                "- **职责域**：both\n",
                encoding="utf-8",
            )
            stage.write_text(
                "# 吃碰杠胡（客户端设计）\n\n"
                "> 阶段 ID：`ST-007`\n"
                "> 断言版本：2\n"
                "### `R-CHI-01` 吃牌〔无改动〕\n\n"
                "#### 原子需求\n\n"
                "| 字段 | 内容 |\n| --- | --- |\n"
                "| 变更 | 无（全部为基座，可跳过） |\n"
                "| 触发条件 | 已勾选吃牌 |\n"
                "| 客户端交互 | 弹出吃 |\n"
                "| 限制禁止 | 无 |\n"
                "| 异常重连 | 重连 |\n"
                "| 职责域 | both |\n"
                "| 验收 | 能吃 |\n\n"
                "#### 链路\n\n"
                "| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |\n"
                "| --- | --- | --- | --- | --- | --- |\n"
                "| 1 | 无 | none | 无 | 无 | 基座 |\n",
                encoding="utf-8",
            )
            gaps, _ = S.check_stages(mod)
            missed = [g["detail"] for g in gaps if g["kind"] == "stage_requirement_slot_missing"]
            self.assertTrue(any("条件" in item for item in missed))
            self.assertTrue(any("否则" in item for item in missed))
            self.assertTrue(any("结果" in item for item in missed))
            rendered = S.render_interaction_requirements(mod)
            self.assertIn("触发条件：已勾选吃牌", rendered)
            self.assertIn("验收：能吃", rendered)
            self.assertNotIn("只有下家能吃", rendered)

    def test_step_card_must_keep_condition_sentence(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d) / "42355"
            stage = mod / "blueprint/client/stages/spec_stage_ST-007.md"
            doc = mod / "blueprint/client/M-client-interaction.md"
            stage.parent.mkdir(parents=True, exist_ok=True)
            doc.parent.mkdir(parents=True, exist_ok=True)
            stage.write_text(
                "# 吃碰杠胡（客户端设计）\n\n"
                "> 阶段 ID：`ST-007`\n"
                "> 断言版本：2\n"
                "### `R-CHI-01` 吃牌〔有改动：1〕\n\n"
                "#### 原子需求\n\n"
                "| 字段 | 内容 |\n| --- | --- |\n"
                "| 变更 | 有：1 条新增/修改链路（见链路 `归属=新增` 行） |\n"
                "| 触发条件 | 已勾选吃牌 条件：只有下家能吃 |\n"
                "| 客户端交互 | 弹出吃 控件：吃按钮 |\n"
                "| 限制禁止 | 否则：其他人不可吃 |\n"
                "| 异常重连 | 重连 |\n"
                "| 职责域 | both |\n"
                "| 验收 | 能吃 结果：组成顺子 |\n\n"
                "#### 链路\n\n"
                "| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |\n"
                "| --- | --- | --- | --- | --- | --- |\n"
                "| 1 | 吃 | interaction | View.showChi | 弹出 | 新增 |\n",
                encoding="utf-8",
            )
            doc.write_text(
                "# 客户端交互详设\n\n"
                "### UI-R-CHI-01 吃\n\n"
                "> 关联原子项：`R-CHI-01`\n\n"
                "1. **S1 吃**（`I-R-CHI-01-1`）\n"
                "   - 条件：上家刚打出\n"
                "   - 动作：弹出吃\n"
                "   - 控件：吃按钮\n",
                encoding="utf-8",
            )
            gaps, _ = S.check_modules(mod, "interaction")
            missed = [g["detail"] for g in gaps if g["kind"] == "interaction_source_id_missing"]
            self.assertTrue(any("没有原文id" in item for item in missed))
            doc.write_text(
                "# 客户端交互详设\n\n"
                "### UI-R-CHI-01 吃\n\n"
                "> 关联原子项：`R-CHI-01`\n\n"
                "1. **S1 吃**（`I-R-CHI-01-1`）\n"
                "   - 原文id：`R-CHI-01`\n"
                "   - 条件：上家刚打出\n"
                "   - 动作：弹出吃\n"
                "   - 控件：吃按钮\n",
                encoding="utf-8",
            )
            gaps, _ = S.check_modules(mod, "interaction")
            kinds = {g["kind"] for g in gaps}
            self.assertNotIn("interaction_source_id_missing", kinds)


class HowLandingTest(unittest.TestCase):
    def _mod(self, root: Path, attr: str) -> Path:
        mod = root / "42355"
        spec = mod / "brief/stages/ST-007-吃碰杠胡.md"
        stage = mod / "blueprint/client/stages/spec_stage_ST-007.md"
        spec.parent.mkdir(parents=True, exist_ok=True)
        stage.parent.mkdir(parents=True, exist_ok=True)
        spec.write_text(
            "# ST-007 吃碰杠胡\n\n"
            "#### V-DIM-01 补牌遮罩\n"
            "- **职责域**：both\n",
            encoding="utf-8",
        )
        stage.write_text(
            "# 吃碰杠胡（客户端设计）\n\n"
            "> 阶段 ID：`ST-007`\n"
            "> 断言版本：2\n"
            "### `V-DIM-01` 补牌遮罩〔有改动：1〕\n\n"
            "#### 原子需求\n\n"
            "| 字段 | 内容 |\n| --- | --- |\n"
            "| 变更 | 有：1 条新增/修改链路（见链路 `归属=新增` 行） |\n"
            "| 触发条件 | 补牌面板弹出 |\n"
            "| 客户端交互 | 展示压暗层 |\n"
            "| 限制禁止 | 未选牌不显示 |\n"
            "| 异常重连 | 非选牌则隐藏 |\n"
            "| 职责域 | both |\n"
            "| 验收 | 桌面压暗 |\n\n"
            "#### 实现方式\n\n"
            "- 客户端职责：随面板显示与收起\n"
            "- 相关链路：补牌面板弹出、ResetUI\n"
            "- 本次改动：复用底板作压暗层\n"
            "- 本地落点：YunNanMahKongPickView.showCandidates、YunNanMahMainView.resetUI\n\n"
            "#### 链路\n\n"
            "| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| 1 | 补牌面板弹出 | interaction | `YunNanMahKongPickView.showCandidates` | 显示压暗层 | 新增 |\n"
            "| 2 | ResetUI | interaction | `YunNanMahMainView.resetUI` | 收起压暗层 | %s |\n" % attr,
            encoding="utf-8",
        )
        return mod

    def test_baseline_landing_is_missing(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._mod(Path(d), "基座")
            gaps, _ = S.check_stages(mod)
            missed = [g for g in gaps if g["kind"] == "stage_how_landing_missing"]
            self.assertTrue(any("YunNanMahMainView.resetUI" in g["detail"] for g in missed))
            self.assertFalse(any("showCandidates" in g["detail"] for g in missed))

    def test_new_row_clears_landing_gap(self):
        with tempfile.TemporaryDirectory() as d:
            mod = self._mod(Path(d), "新增")
            gaps, _ = S.check_stages(mod)
            kinds = {g["kind"] for g in gaps}
            self.assertNotIn("stage_how_landing_missing", kinds)


class SpecCardSliceTest(unittest.TestCase):
    def test_show_spec_card_is_one_atom(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d) / "42355"
            spec = mod / "brief/stages/ST-007-吃碰杠胡.md"
            spec.parent.mkdir(parents=True)
            spec.write_text(
                "# ST-007 吃碰杠胡\n\n"
                "#### R-CHI-01 吃牌\n"
                "- **条件**：只有下家能吃\n"
                "- **否则**：其他人不可吃\n\n"
                "#### R-PONG-01 碰牌\n"
                "- **条件**：两张同面才能碰\n",
                encoding="utf-8",
            )
            text = S.show_spec_card(mod, "R-CHI-01")
            self.assertIn("只有下家能吃", text)
            self.assertIn("其他人不可吃", text)
            self.assertNotIn("R-PONG-01", text)
            self.assertNotIn("两张同面才能碰", text)
            self.assertEqual("", S.show_spec_card(mod, "R-NONE-01"))

    def test_interaction_atoms_exports_spec_cards(self):
        with tempfile.TemporaryDirectory() as d:
            mod = Path(d) / "42355"
            spec = mod / "brief/stages/ST-007-吃碰杠胡.md"
            stage = mod / "blueprint/client/stages/spec_stage_ST-007.md"
            plan = mod / "land-source/runtime/client_action_plan.interaction.json"
            spec.parent.mkdir(parents=True)
            stage.parent.mkdir(parents=True)
            plan.parent.mkdir(parents=True)
            spec.write_text(
                "# ST-007 吃碰杠胡\n\n"
                "#### R-CHI-01 吃牌\n"
                "- **条件**：只有下家能吃\n\n"
                "#### R-PONG-01 碰牌\n"
                "- **条件**：两张同面才能碰\n",
                encoding="utf-8",
            )
            stage.write_text(
                "# 吃碰杠胡（客户端设计）\n\n"
                "### `R-CHI-01` 吃牌〔有改动：1〕\n\n"
                "#### 原子需求\n\n"
                "| 字段 | 内容 |\n| --- | --- |\n"
                "| 变更 | 有 |\n\n"
                "### `R-PONG-01` 碰牌〔无改动〕\n\n"
                "#### 原子需求\n\n"
                "| 字段 | 内容 |\n| --- | --- |\n"
                "| 变更 | 无 |\n",
                encoding="utf-8",
            )
            plan.write_text(json.dumps({
                "version": 3,
                "entries": [{"file": "script/layer/View.ts",
                             "symbol_plans": {"View.showChi": {"atoms": ["R-CHI-01"]}}}],
            }), encoding="utf-8")
            code = STAGE_LIB.main(["atoms", "--module-dir", str(mod), "--for-skill", "interaction"])
            self.assertEqual(0, code)
            body = (mod / "land-source/runtime/client_spec.interaction.md").read_text(encoding="utf-8")
            self.assertIn("只有下家能吃", body)
            self.assertNotIn("两张同面才能碰", body)
            atoms = (mod / "land-source/runtime/client_atoms.interaction.md").read_text(encoding="utf-8")
            self.assertIn("R-CHI-01", atoms)
            self.assertNotIn("R-PONG-01", atoms)
            interaction = mod / "blueprint/client/M-client-interaction.md"
            interaction.parent.mkdir(parents=True, exist_ok=True)
            interaction.write_text(
                "# 客户端交互详设\n\n"
                "### UI-R-PONG-01 碰\n\n"
                "> 关联原子项：`R-PONG-01`\n\n"
                "1. **S1 碰**（`I-R-PONG-01-1`）\n"
                "   - 原文id：`R-PONG-01`\n"
                "   - 动作：亮出三张\n",
                encoding="utf-8",
            )
            code = STAGE_LIB.main(["atoms", "--module-dir", str(mod), "--for-skill", "interaction"])
            self.assertEqual(0, code)
            body = (mod / "land-source/runtime/client_spec.interaction.md").read_text(encoding="utf-8")
            self.assertIn("只有下家能吃", body)
            self.assertIn("两张同面才能碰", body)
            atoms = (mod / "land-source/runtime/client_atoms.interaction.md").read_text(encoding="utf-8")
            self.assertNotIn("R-PONG-01", atoms)


class NewViewFileTest(unittest.TestCase):
    def test_missing_file_is_create_and_shares_path(self):
        ident = {"client_res_id": "42355", "client_code_root": "/tmp/playline-no-such-client"}
        rows = [
            {"action": "edit", "change": "modify", "current_state": "extension", "gap": False,
             "target": "YunNanMahPigView.onClickPigBtn",
             "target_ref": {"file": "", "symbol": "YunNanMahPigView.onClickPigBtn"}},
            {"action": "edit", "change": "modify", "current_state": "extension", "gap": False,
             "target": "assets/42355/script/layer/YunNanMahPigView.ts#YunNanMahPigView.onGameConfig",
             "target_ref": {"file": "assets/42355/script/layer/YunNanMahPigView.ts",
                            "symbol": "YunNanMahPigView.onGameConfig"}},
        ]
        S._align_change_files(rows, ident, {}, {})
        self.assertEqual("create", rows[0]["action"])
        self.assertEqual("create", rows[1]["action"])
        self.assertEqual("assets/42355/script/layer/YunNanMahPigView.ts", rows[0]["target_ref"]["file"])
        self.assertEqual(rows[0]["target_ref"]["file"], rows[1]["target_ref"]["file"])

    def test_scaffold_protocol_rows_move_to_series_file(self):
        ident = {
            "client_res_id": "42355",
            "client_bundle": "assets/42355",
            "logic_series": "ynmjong",
            "logic_game": "feixiaoji",
        }
        rows = [{
            "action": "edit",
            "change": "override-baseline",
            "current_state": "baseline",
            "gap": False,
            "stage": "ST-002",
            "fp": "",
            "atom": "K-ROOM-01",
            "owner": "基座+新玩法",
            "base": "assets/42355/script/protocol/common_protocol.ts#MsgGameConfig",
            "new": "",
            "target": "assets/42355/script/protocol/common_protocol.ts#MsgGameConfig",
            "target_ref": {
                "file": "assets/42355/script/protocol/common_protocol.ts",
                "symbol": "MsgGameConfig",
            },
            "how": "扩展配置",
            "how_union": ["扩展配置"],
        }]
        with patch.object(
            S, "_protocol_replacements", return_value=[("common_protocol", "ynmjong_protocol")],
        ):
            S._retarget_scaffold_protocols(Path("."), ident, rows)
        self.assertEqual(
            "assets/42355/script/protocol/ynmjong_protocol.ts",
            rows[0]["target_ref"]["file"],
        )
        self.assertEqual("MsgGameConfig", rows[0]["target_ref"]["symbol"])
        deleted = [row for row in rows if row.get("action") == "delete"]
        self.assertEqual(1, len(deleted))
        self.assertEqual(
            "assets/42355/script/protocol/common_protocol.ts",
            deleted[0]["target_ref"]["file"],
        )

    def test_new_symbol_in_existing_file_stays_edit(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            file = "assets/42355/script/config/YunNanGameDefine.ts"
            _write(root / file, "export const HuFanId2String = {};\n")
            ident = {"client_res_id": "42355", "client_code_root": str(root)}
            rows = [{
                "action": "create", "change": "add", "current_state": "absent", "gap": False,
                "target": file + "#YunNanFanSkinMap.1",
                "target_ref": {"file": file, "symbol": "YunNanFanSkinMap.1"},
            }]
            S._align_change_files(rows, ident, {}, {})
            self.assertEqual("edit", rows[0]["action"])
            self.assertEqual("add", rows[0]["change"])

    def test_new_view_without_init_is_gap(self):
        with tempfile.TemporaryDirectory() as td:
            mod = Path(td) / "mod"
            stage = mod / "blueprint/client/stages/spec_stage_ST-001.md"
            body = (
                "# 测试\n\n### `T-PIG-01` 新界面〔有改动：1〕\n\n#### 原子需求\n\n| 字段 | 内容 |\n| --- | --- |\n| 变更 | 有 |\n\n#### 链路\n\n"
                "| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |\n"
                "| --- | --- | --- | --- | --- | --- |\n"
                "| 1 | 打开 | interaction | NewPigView.onClick | 点按钮 | 新增 |\n"
            )
            _write(stage, body)
            gaps = S.new_view_init_gaps(mod)
            self.assertTrue(any(g["kind"] == "stage_new_view_init_missing" and "NewPigView" in g["detail"]
                                for g in gaps))
            _write(stage, body + "| 2 | 打开 | interaction | NewPigView.initUI | 绑定节点 | 新增 |\n")
            gaps = S.new_view_init_gaps(mod)
            self.assertFalse(any(g["kind"] == "stage_new_view_init_missing" for g in gaps))


if __name__ == "__main__":
    unittest.main()

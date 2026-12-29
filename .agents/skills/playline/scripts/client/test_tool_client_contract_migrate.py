#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""机器契约生成回归：--only-missing 只补缺失、保留手写、幂等。"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client_stage_lib as S

_SPEC = importlib.util.spec_from_file_location(
    "tool_client_contract_migrate",
    Path(__file__).resolve().with_name("tool-client-contract-migrate.py"))
MIG = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(MIG)

CONTRACT_KEEP = """#### 机器契约

```yaml
contract_version: 1
steps:
- step: '1'
  category: interaction
  target:
    file: ''
    symbol: C.d
  action: edit
  change: modify
  how: KEEP-ME
```
"""

STAGE = """# 测试阶段（客户端设计）

> 阶段 ID：`ST-001` ｜ 来源：`brief/stages/spec_stage_ST-001.md`
> 断言版本：2
> 有改动原子：`R-001-001`、`R-001-002`（共 2 个）；其余 0 个为无改动。

## `FP-ST-001-001` 测试

### `R-001-001` 缺契约〔有改动：1〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 有：1 条新增/修改链路（见链路 `归属=新增` 行） |

#### 断言与依赖

| 断言 ID | 步骤 | 类型 | 目标 | 期望 | 验证方式 | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
| CA-R-001-001-01 | 1 | event_listen | A.b | E1 | token | e.md |

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | MsgA | interaction | A.b | 写 gameData.x | 新增 |

### `R-001-002` 已手写契约〔有改动：1〕

#### 原子需求

| 字段 | 内容 |
| --- | --- |
| 变更 | 有：1 条新增/修改链路（见链路 `归属=新增` 行） |

#### 断言与依赖

| 断言 ID | 步骤 | 类型 | 目标 | 期望 | 验证方式 | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
| CA-R-001-002-01 | 1 | event_listen | C.d | E2 | token | e.md |

#### 链路

| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |
| --- | --- | --- | --- | --- | --- |
| 1 | MsgC | interaction | C.d | 写 gameData.y | 新增 |

""" + CONTRACT_KEEP


def _module(root: Path) -> Path:
    mod = root / "42332"
    path = mod / "blueprint/client/stages/spec_stage_ST-001.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(STAGE, encoding="utf-8")
    (mod / "change.yaml").write_text("game_info:\n  game_id: '42332'\n", encoding="utf-8")
    return mod


class OnlyMissingTest(unittest.TestCase):
    def setUp(self):
        self._orig = S.build_changes_from_stages
        S.build_changes_from_stages = lambda mod, use_contract=True: ([], [])

    def tearDown(self):
        S.build_changes_from_stages = self._orig

    def test_generates_missing_and_keeps_handwritten(self):
        with tempfile.TemporaryDirectory() as d:
            mod = _module(Path(d))
            path = mod / "blueprint/client/stages/spec_stage_ST-001.md"
            self.assertEqual(MIG.main(["--module-dir", str(mod), "--only-missing", "--write"]), 0)
            text = path.read_text(encoding="utf-8")
            self.assertIn("KEEP-ME", text, "手写契约不得被覆盖")
            atoms = S.parse_stage_file(path)["atoms"]
            self.assertTrue(atoms["R-001-001"]["contract_steps"], "缺失契约必须被补上")
            step = atoms["R-001-001"]["contract_steps"][0]
            self.assertEqual(step["target"]["symbol"], "A.b")
            self.assertEqual([], step["assertions"])

    def test_second_run_is_noop(self):
        with tempfile.TemporaryDirectory() as d:
            mod = _module(Path(d))
            path = mod / "blueprint/client/stages/spec_stage_ST-001.md"
            MIG.main(["--module-dir", str(mod), "--only-missing", "--write"])
            first = path.read_text(encoding="utf-8")
            MIG.main(["--module-dir", str(mod), "--only-missing", "--write"])
            self.assertEqual(path.read_text(encoding="utf-8"), first)

    def test_stale_generated_contract_is_refreshed(self):
        with tempfile.TemporaryDirectory() as d:
            mod = _module(Path(d))
            path = mod / "blueprint/client/stages/spec_stage_ST-001.md"
            MIG.main(["--module-dir", str(mod), "--only-missing", "--write"])
            atom = S.parse_stage_file(path)["atoms"]["R-001-001"]
            first_sha = atom["contract_source_sha256"]
            self.assertTrue(first_sha)
            text = path.read_text(encoding="utf-8").replace("写 gameData.x", "写 gameData.z")
            path.write_text(text, encoding="utf-8")
            changed_sha = S.atom_design_hash(path, "R-001-001")
            self.assertNotEqual(first_sha, changed_sha)
            MIG.main(["--module-dir", str(mod), "--only-missing", "--write"])
            atom = S.parse_stage_file(path)["atoms"]["R-001-001"]
            self.assertEqual(atom["contract_source_sha256"], changed_sha)
            self.assertEqual(atom["contract_steps"][0]["how"], "写 gameData.z")

    def test_stale_source_is_reported_by_check(self):
        with tempfile.TemporaryDirectory() as d:
            mod = _module(Path(d))
            spec = mod / "brief/stages/spec_stage_ST-001.md"
            spec.parent.mkdir(parents=True, exist_ok=True)
            spec.write_text(
                "# ST-001 测试\n#### R-001-001 缺契约\n- **职责域**：client\n"
                "#### R-001-002 已手写契约\n- **职责域**：client\n",
                encoding="utf-8")
            (mod / "brief/runtime").mkdir(parents=True)
            (mod / "brief/runtime/spec_items.json").write_text(
                '{"items":[{"id":"R-001-001","fp_id":"FP-ST-001-001","duty":"client"},'
                '{"id":"R-001-002","fp_id":"FP-ST-001-001","duty":"client"}]}',
                encoding="utf-8")
            path = mod / "blueprint/client/stages/spec_stage_ST-001.md"
            MIG.main(["--module-dir", str(mod), "--only-missing", "--write"])
            text = path.read_text(encoding="utf-8").replace("写 gameData.x", "写 gameData.z")
            path.write_text(text, encoding="utf-8")
            gaps, _stats = S.check_stages(mod)
            self.assertIn("stage_contract_stale", {g["kind"] for g in gaps})

    def test_without_flag_rewrites_handwritten(self):
        with tempfile.TemporaryDirectory() as d:
            mod = _module(Path(d))
            path = mod / "blueprint/client/stages/spec_stage_ST-001.md"
            MIG.main(["--module-dir", str(mod), "--write"])
            self.assertNotIn("KEEP-ME", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

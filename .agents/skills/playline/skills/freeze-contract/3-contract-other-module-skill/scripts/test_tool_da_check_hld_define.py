# -*- coding: utf-8 -*-
"""契约测试：hld_define 的确定值必须与上游 hld_flow / hld_fan / spce 对账。"""
from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-da-check-hld-define.py")
SPEC = importlib.util.spec_from_file_location("tool_da_check_hld_define", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

DEFINE = """# 定义
## 1. 玩法基本信息
| 项 | 值 | 来源 |
| --- | --- | --- |
| GameID | 42324 | xc_spce_info.json |
| GameKey | boxKaWuXing | xc_spce_info.json |
## 2. 游戏状态枚举
| 状态名 | 值 | 头文件 | 来源 |
| --- | --- | --- | --- |
| kStateA | 1 | base_define.h | hld_flow.md |
## 3. 事件枚举
| 事件名 | 值 | 触发时机 | 头文件 | 来源 |
| --- | --- | --- | --- | --- |
| GameEvent.Start | 1 | 开始 | common_game_define.h | hld_flow.md |
## 4. 番型映射
| 番型名称 | 枚举字段 | 枚举值 | 头文件 | 来源 |
| --- | --- | --- | --- | --- |
| 平胡 | kGftidPingHu | 1000 | common_game_fan_type.h | hld_fan.md |
## 5. 座位/方位映射
本玩法无
## 6. 其它定义
### 结算分项
本玩法无
### 流水
本玩法无
### 对局模式
| 名称 | 符号 | 值 | 头文件 | 来源 | 复用/新增 |
| --- | --- | --- | --- | --- | --- |
| 无 | GameMode::kGameModeNone | 0 | common_game_define.h | 系列脚手架头 | 复用 |
| 包房 | GameMode::kGameModeBox | 1 | common_game_define.h | 系列脚手架头 | 复用 |
| 金币 | GameMode::kGameModeGold | 2 | common_game_define.h | 系列脚手架头 | 复用 |
### 过程枚举
本玩法无
"""


class HldDefineTest(unittest.TestCase):
    def _module(self, root: Path) -> Path:
        module = root / "run" / "42324"
        arch = module / "contract"
        arch.mkdir(parents=True)
        (arch / "hld_define.md").write_text(DEFINE, encoding="utf-8")
        (arch / "hld_flow.md").write_text(
            "# flow\n\n## 流程宏定义\n\n| 宏名 | 值 |\n| --- | --- |\n| kStateA | 1 |\n\nGameEvent.Start\n",
            encoding="utf-8")
        (arch / "hld_fan.md").write_text(
            "# fan\n\n## 1. 番型清单（枚举冻结）\n\n| 番型名称 | 枚举字段 | 枚举值 |\n| --- | --- | --- |\n| 平胡 | kGftidPingHu | 1000 |\n",
            encoding="utf-8")
        (arch / "hld_config.md").write_text("# config\n", encoding="utf-8")
        doc = root / "req"
        doc.mkdir(parents=True)
        (doc / "xc_spce_info.json").write_text(
            '{"game_info":{"game_id":"42324","client_res_id":"42324","game_key":"boxKaWuXing"}}',
            encoding="utf-8")
        return module

    def test_valid_define_passes(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            self.assertEqual(MODULE._collect(module / "contract" / "hld_define.md"), [])

    def test_missing_fan_section_fails_when_upstream_has_fans(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            path = module / "contract" / "hld_define.md"
            before, rest = DEFINE.split("## 4. 番型映射", 1)
            tail = "## 5. 座位/方位映射" + rest.split("## 5. 座位/方位映射", 1)[1]
            path.write_text(before + tail, encoding="utf-8")
            gaps = MODULE._collect(path)
            self.assertTrue(any("缺番型映射章节" in x or "番型映射漏项" in x for x in gaps), gaps)

    def test_upstream_items_missing_from_define_fails(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            path = module / "contract" / "hld_define.md"
            no_fan = DEFINE.replace("| 平胡 | kGftidPingHu | 1000 | common_game_fan_type.h | hld_fan.md |\n", "本玩法无\n")
            path.write_text(no_fan, encoding="utf-8")
            gaps = MODULE._collect(path)
            self.assertTrue(any("番型映射漏项" in x for x in gaps), gaps)

    def test_fan_value_mismatch_fails(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            path = module / "contract" / "hld_define.md"
            path.write_text(DEFINE.replace("| 1000 |", "| 9999 |", 1), encoding="utf-8")
            gaps = MODULE._collect(path)
            self.assertTrue(any("番型枚举值不一致" in x for x in gaps), gaps)

    def test_event_found_in_registry_passes(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            arch = module / "contract"
            path = arch / "hld_define.md"
            path.write_text(DEFINE.replace("GameEvent.Start", "MsgSettle"), encoding="utf-8")
            (arch / "runtime").mkdir(exist_ok=True)
            (arch / "runtime" / "registry.yaml").write_text(
                "version: 1\nmessages:\n  MSG-SETTLE:\n    name: MsgSettle\n", encoding="utf-8")
            self.assertEqual(MODULE._collect(path), [])

    def test_client_identity_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            path = module / "contract" / "hld_define.md"
            path.write_text(
                DEFINE.replace(
                    "| GameKey | boxKaWuXing | xc_spce_info.json |",
                    "| GameKey | boxKaWuXing | xc_spce_info.json |\n| PlayKey | BoxPlay | xc_spce_info.json |",
                ),
                encoding="utf-8",
            )
            gaps = MODULE._collect(path)
            self.assertTrue(any("不写客户端字段" in x and "PlayKey" in x for x in gaps), gaps)

    def test_bare_other_enum_symbol_fails(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            path = module / "contract" / "hld_define.md"
            path.write_text(
                DEFINE.replace("GameMode::kGameModeNone", "kGameModeNone"),
                encoding="utf-8",
            )
            gaps = MODULE._collect(path)
            self.assertTrue(any("完整名" in x and "kGameModeNone" in x for x in gaps), gaps)

    def test_event_without_trigger_fails(self):
        with tempfile.TemporaryDirectory() as d:
            module = self._module(Path(d))
            path = module / "contract" / "hld_define.md"
            path.write_text(DEFINE.replace("| GameEvent.Start | 1 | 开始 |", "| GameEvent.Start | 1 | — |"), encoding="utf-8")
            self.assertTrue(any("事件枚举" in x for x in MODULE._collect(path)))


if __name__ == "__main__":
    unittest.main()

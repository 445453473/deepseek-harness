import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).with_name("merge_unit_routes.py")
SPEC = importlib.util.spec_from_file_location("merge_unit_routes_allowed", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

FLOW = """
| 原卡 ID | 序 | Step | state_key | 前一步 | 后一步 | 复用/差异 |
| --- | --- | --- | --- | --- | --- | --- |
| `R-WIN-04` | `20` | `tkong` | `kGameStateSubTKong` | `action` | `self_take` | `调整` |
| `R-BANK-04` | `4` | `banker_level` | `kHzmjStateBankerLevel` | `chip` | `specf` | `新增` |
"""


def test_step_name_derives_unit_and_ability_name_does_not():
    names = MODULE.flow_step_units(FLOW)
    assert "UNIT-S-TKONG" in names
    assert "UNIT-S-BANKERLEVEL" in names
    assert "UNIT-S-PIAO" not in names


ROUTE = """
| 需求分类 | 概要落点 | 详设落点 | 写码落点 |
| --- | --- | --- | --- |
| `config` 创房 | 创房配置 | define / config | define.h |
| `fan` 番 | 番型枚举 | fantype | game_fan_type |
| `settle` 结算 | 番 / 创房 | data / result Step | server_data |
| `flow` 流程 | 流程宏 | init / 各 Step | game_init |
| 协议 | 协议 | context / data / config | proto |
"""


def test_additional_unit_must_match_chain_step():
    config = {"units": ["UNIT-S-PIAO", "UNIT-S-ZHUANGSELFTAKE"], "additional_units": {
        "UNIT-S-PIAO": {"step": "play", "reason": "飘财", "evidence": "hld_flow.md"},
        "UNIT-S-ZHUANGSELFTAKE": {"step": "zhuang_self", "reason": "类名更长", "evidence": "ZhuangSelfTakeStep"},
    }}
    flow = FLOW + "| `—` | `9` | `zhuang_self` | `kGameStateBankerTake` | `take_first` | `first_wait` | `复用` |\n"
    errors = MODULE.additional_unit_errors(config, flow)
    assert any(item.startswith("UNIT-S-PIAO:") for item in errors)
    assert not any(item.startswith("UNIT-S-ZHUANGSELFTAKE:") for item in errors)


def test_route_table_supplies_non_step_buckets():
    roles = MODULE.route_role_units(ROUTE)
    assert roles == {
        "UNIT-S-DEFINE", "UNIT-S-CONFIG", "UNIT-S-FANTYPE",
        "UNIT-S-DATA", "UNIT-S-INIT", "UNIT-S-CONTEXT",
    }

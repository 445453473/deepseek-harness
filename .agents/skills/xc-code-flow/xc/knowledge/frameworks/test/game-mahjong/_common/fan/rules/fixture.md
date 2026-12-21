# fan fixture 编码与断言口径（§6.3/§7.5）

写卡业务规则：[`case-authoring.md`](case-authoring.md)。清理后重生流程：`fan-regen-skill`（[`regen-playbook.md`](regen-playbook.md)）。

## scenario

- `schema_version: xflow-test-scenario`，`scenario_kind=fan`、`scenario_scope=full`、`assertion_profile=settlement_full`（默认）或 `settlement_reach`（opt-in）。
- `initial_data`：`banker_seat=0`、`wall`（84 张，§5.5 放置策略）、`player_hands`、`banker_streak`、`declarations`；fixed 模式附 `joker: 83`。
- `rule`：assets game def 默认 + 规则包 `case_config` + 本卡 `配置变更`（若有）选用值覆盖；`fan_rule` 空串。
- **不注入 100 退出动作**（full 场景由胡牌自然结束）。
- flip（契约预留）：`declarations kind=1001 cards:[X]`；`wall[82]=X` 仅兜底。

## expect

- `schema_version: xflow-test-expect`，`actions: []`，`settlement` 来自 KB `期望结算` 对应胡法行：

```json
{
  "schema_version": "xflow-test-expect",
  "assertion_profile": "settlement_full",
  "actions": [],
  "settlement": {
    "success": true, "content": "...", "end_type": 1,
    "hu_results": [{"seat": 0, "code": "zi_mo", "from_seat": -1, "point": 1,
                     "win_card": 66, "fan_ids": [<番型ID>], "fan_points": [1]}],
    "win_results": [{"seat": 0, "score": 24}, {"seat": 1, "score": -8},
                     {"seat": 2, "score": -8}, {"seat": 3, "score": -8}],
    "details": []
  }
}
```

- `settlement_reach`：同上结构可保留 `win_results`（编码仍产出）；fixture 契约只强制 `end_type` + `hu_results[].fan_ids`（比较层不对拍）。

## 对拍

### `settlement_full` / `settlement_reach`（同口径）

- 硬断言：结算存在、`success`、有胡（`end_type=1` 且 `hu_results` 非空）。
- **不对拍**：`fan_ids`、`point`、`fan_points`、逐座 `score`、零和、`code`/`from_seat`/`win_card`、hu 数量/seat。
- expect 仍可保留完整 `settlement`（编码产出）；比较层记 gap「结算表字段跳过」，不挡 `exec=passed`。

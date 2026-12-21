# 操作 fixture 编码规则

> 本文件是 operation fixture 的 schema 与编码口径；下游只通过 `1-sources/feature-rules/operation.yaml#docs.fixture` 读取。

## scenario

```json
{
  "id": "<case_id>",
  "desc": "<场景摘要>",
  "label": ["variant:<base>-<mode>", "banker:<seat>", "players:<N>", "op:<action>", "case:<ok|fail>"],
  "players": [{"seat": 0, "role": "zhuang", "numid": 0, "score": 0}],
  "rule": "{...由 game def 序列化的规则串...}",
  "fan_rule": "",
  "initial_data": {
    "banker_seat": 0,
    "wall": [],
    "player_hands": [{"seat": 0, "cards": []}],
    "banker_streak": 0,
    "declarations": []
  },
  "actions": [
    {"action_type": 1, "seat": 0, "card_values": [41], "flag": 0}
  ],
  "source": {
    "generator": "xc-test",
    "case_id": "<case_id>",
    "base": "<base>",
    "mode": "<mode>",
    "format_commit": "<lock commit>",
    "format_sha256": {"proto": "...", "tiles": "..."}
  }
}
```

## expect（window / reject）

```json
{
  "assertion_profile": "window",
  "actions": [
    {
      "step": 2,
      "action_items": [
        {
          "seat": 1,
          "power": [2, 6],
          "2": [[33, 34, 35]],
          "3": [],
          "4": [],
          "5": [],
          "card_values": [33, 34, 35],
          "result": "ok"
        }
      ]
    }
  ]
}
```

## 字段规则

- `power`：该步可用动作类型集合，按集合相等比对。
- `2/3/4/5`：动作分组，存在即比对该动作类型的候选组；空组可省略。
- 动作类型编号来自 format proto；操作语义来自规则包 `actions`（`config.yaml`）。
- `card_values`：本步提交或候选的牌值；`result ∈ ok|fail`，负例必须 `fail`。
- `expect.actions[].step` 必须对齐 scenario 的推进步；缺失 step 视为 `step_missing` 失败。
- permission-only 结算使用规则包 `assertion.permission_settlement`（`config.yaml`）。
- `partial` 场景必须有 `exit_action_type` 对应的退出动作。
- 暗杠/补杠的 `card_values` 为单张 `[X]`（与下发一致），候选组 `4` 仍为四张。
- 杠后选补牌（game def `gang_draw.choose=true` 且 `replace` 写全）：
  - 牌墙尾按 `replace` 顺序布候选（`wall[-1]` 起），选择写 `initial_data.declarations`：`{kind: gang_draw.declaration_kind, seat, cards: [选中张]}`；
  - `expect.gang_draws = {trace: gang_draw.trace, draws: [{seat, offer: [候选升序], pick}]}`（被抢的杠不计）；
  - compare 从引擎消息流按 `trace` 字段号取候选下发与补牌结果，逐次比对 座位/候选/选中张/次数；无消息流 = `inconclusive`。
- 选补牌游戏的杠缺 `replace` 或 game def 缺 `declaration_kind`/`trace` → `expect.unsupported`，不计 pass。
- `no_window`：无窗断言落在退出步时，退出前补一轮出牌人下家摸切（摸牌墙下一张；不安全则换入未持有字牌）；断言项带 `absent`（空候选的操作类型），compare 只判这些操作不在 `power` 且无候选、声明的 `power` 均在。
- 其他 assertion profile 未实现时不得写入 fixture。

## 禁止

- 禁止省略 `source.format_commit`/`format_sha256` 或写入与 lock 不一致的 commit。
- 禁止在 scenario 中写后端专属字段（Docker/镜像/SO）；fixture 只描述牌局与期望。
- 禁止把未过 `stage_ready` 的 case 编成 fixture；禁止手改 `index.yaml` 补条目。

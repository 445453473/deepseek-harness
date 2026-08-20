<!--
@xc.asset id: tpl-ci-blood-flow-vs-xz
@layer: tpl
@stage: ci
@profile: game-mahjong
@purpose: tpl-ci-blood-flow-vs-xz
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 血流 vs 血战（scmj）钩子对照

`source: distilled for logic-flow blood_flow deltas`
蓝本：**xzmj（血战）**。`blood_mode=xl` 时只覆写下列钩子；**禁止**打开/拷贝 `xlmj` 业务实现。`xlmj` 仅节点 5/对比预言机。

| 原子 id | 相对血战要改什么 | 典型落点 |
|---------|------------------|----------|
| `xl.end_on_wall_only` | 去掉「剩一人未胡即终」；墙尽（+杠后留牌）才终 | `*HuChooseStep::CheckIsEndGame` |
| `xl.hu_seat_still_take` | 摸牌轮转只跳过破产，已胡仍摸 | `*NextTakeStep::Init` |
| `xl.hu_seat_kong_keep_ting` | 已胡可直/暗/补杠，杠后听口不变；收费跳破产 | `*Kong*::Judge` + Skip*Score |
| `xl.multi_hu` | 同一座位可多次胡；已胡仍进判胡/听牌 | `*HuStep` TestHu / IsSkipHuPowerSeat |
| `xl.auto_hu_on_timeout` | 已胡超时自动胡或打出刚摸牌 | `game_com_action` 超时/Bot |
| `xl.winner_zhuang` | 赢家（分最高）坐庄，并列随机 | `*JuStep::JudgeZhuang` |
| `xl.settle_skip_broken` | 查叫/结算跳过破产或血流差异 | `game_com_result` |

## 写码硬规则

1. scaffold `reference_game` 必须是 **xzmj**（或同系列血战），不是 xlmj。
2. 生成物不得残留 `Xlmj` / `xlmj_server` 符号。
3. 跳过「已结束座位」优先 `IsBrokenSeat`；勿用「已胡=退出」的血战语义。
4. Task 只读本卡 + 原子 acceptance；超预算 `split_task`。

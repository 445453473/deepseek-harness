# 需求差异怎么落基线

见对照。

## 1. 对照

- 对照：需求相对基线是复用、覆盖、新增还是禁用；判断依据、证据、作用域（玩法 / 房间模式 / 路径）；差异怎么交给下游。
- 不对照：各模块类怎么写；Step 语义；配置字段清单；协议号段。

## 2. 做法

1. 先查基线：用能力索引确认能力存在（exact / wildcard），再确认当前玩法是否生效（active / inactive / unknown）。
   **硬卡**：存在不等于生效；没有入口、注册或调用证据就写 `unknown`，禁止默认 `active`。
2. 判结果：`reuse`（基线有且 active 且满足）、`override`（有入口但语义 / 取值 / 时序 / 分支不满足，或 inactive 需启用）、`add`（基线无或不该复用）、`remove`（需求显式不要）、`unknown`（证据不足）。
   **硬卡**：`scaffold` / `reference` 只能做模板或证据，禁止判 `reuse`；`reuse` 只允许 `framework` / `series` / `game`。
3. 定作用域：每条判断写 `scope{玩法, 房间模式, 路径}`；不得把好友房的 active 推到金币房。
   **硬卡**：同符号承载变更时，保留行为跟着一起回归；不要因为整符号哈希变了就判越界。
4. 记证据：需求位置 + 实现证据 + 生效证据，三者缺一不可；`add` 写清“为何不是复用”，`remove` 写清显式需求。
   **硬卡**：需求没说不是 `remove`；未提及的能力记保留，不造需求原子。
5. 交下游：判断写进实现映射 / `baseline_manifest`；`impl_op` 与 `contract_op` 分开；落成 `reuse / extend / new / replace / delete / config` 由架构与设计决定并留追踪。
   **硬卡**：复用不跳过契约；协议处置、名册、绑定、消费矩阵仍要保留。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `baseline_manifest` | 实现事实产物 |
| `match_ref` | 原子 + lane + 能力，稳定不编号 |
| `status` | `reuse` / `override` / `add` / `remove` / `unknown` |
| `activation` | `active` / `inactive` / `unknown` |
| `scope` | 玩法 + 房间模式 + 路径 |
| `asset_keep` / `behavior_keep` | 资产保留 / 玩法生效 |

## 4. 反例

1. 索引里有就判 `reuse`，没看是否生效。
2. 把 `scaffold` / `reference` 当已上线资产。
3. 需求没提就当 `remove` 删共享能力。
4. 好友房 active 直接推到金币房。
5. 同符号新增字段却要求整符号哈希不变，或整符号变化就判越界。
6. `unknown` 当 `reuse` 跳过。

## 5. RC-*

一类：`RC-DELTA-MATCH`。一类：`RC-DELTA-SCOPE`。一类：`RC-DELTA-EVIDENCE`。

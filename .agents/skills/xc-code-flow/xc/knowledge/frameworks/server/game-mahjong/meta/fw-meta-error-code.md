<!--
@xc.asset id: fw-meta-error-code
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: error code
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 错误码 / 操作失败码（麻将对局）

> 基线来自 `mah_frame/base/base_define.h` 的 `ActionFlag`。
> 玩法扩展用 `ActionFlagEx`（从 `kAFCount` 之后追加）。**禁止**另造冲突值。

## 1. 框架级公共码（通用）

| Code | 枚举 | 含义 |
| --- | --- | --- |
| `0` | `kSuccess` | 成功 |
| `1` | `kParam` | 参数错误 |
| `2` | `kSystem` | 系统错误 |
| `3` | `kInProcessing` | 处理中 / 重复提交 |
| `10` | `kNotInRoom` | 不在房间 |
| `11` | `kIllegalOp` | 非法操作（非当前可操作集合） |
| `12` | `kNotYourTurn` | 非当前行动座位 |
| `13` | `kStateMismatch` | 状态不匹配 |

## 2. 行牌 ActionFlag（①直接复用）

| Code | 枚举 | 含义 |
| --- | --- | --- |
| `0` | `kAFNone` | 无 |
| `1` | `kAFChowFail` | 吃失败 |
| `2` | `kAFChowNoSeat` | 吃座位不合法 |
| `3` | `kAFChowNoAskid` | 吃请求 ID 不合法 |
| `4` | `kAFChowNoPower` | 无吃权限 |
| `5` | `kAFChowNoComb` | 无合法吃组合 |
| `10` | `kAFPungFail` | 碰失败 |
| `11` | `kAFPungNoSeat` | 碰座位不合法 |
| `12` | `kAFPungNoAskid` | 碰请求 ID 不合法 |
| `13` | `kAFPungNoPower` | 无碰权限 |
| `14` | `kAFPungNoComb` | 无合法碰组合 |
| `20` | `kAFKongFail` | 杠失败 |
| `21` | `kAFKongNoSeat` | 杠座位不合法 |
| `22` | `kAFKongNoAskid` | 杠请求 ID 不合法 |
| `23` | `kAFKongNoPower` | 无杠权限 |
| `24` | `kAFKongNoComb` | 无合法杠组合 |
| `30` | `kAFHuFail` | 胡失败 |
| `31` | `kAFHuNoSeat` | 胡座位不合法 |
| `32` | `kAFHuNoAskid` | 胡请求 ID 不合法 |
| `33` | `kAFHuNoPower` | 无胡权限 |
| `40` | `kAFCancelFail` | 过失败 |
| `41` | `kAFCancelNoSeat` | 过座位不合法 |
| `42` | `kAFCancelNoAskid` | 过请求 ID 不合法 |
| `43` | `kAFCancelNoPower` | 无过权限 |
| `50` | `kAFWaitFail` | 听失败 |
| `51` | `kAFWaitNoSeat` | 听座位不合法 |
| `52` | `kAFWaitNoAskid` | 听请求 ID 不合法 |
| `53` | `kAFWaitNoPower` | 无听权限 |
| `54` | `kAFWaitNoStep` | 听步骤不合法 |
| `60` | `kAFPlayFail` | 出牌失败 |
| `61` | `kAFPlayNoSeat` | 出牌座位不合法 |
| `62` | `kAFPlayNoAskid` | 出牌请求 ID 不合法 |
| `63` | `kAFPlayNoPower` | 无出牌权限 |
| `64` | `kAFPlayNoMah` | 牌不合法 |
| `65` | `kAFPlayNoLimit` | 触发出牌限制 |
| `70` | `kAFEndWaitFail` | 结束等待失败 |
| `71` | `kAFEndWaitNoSeat` | 结束等待座位不合法 |
| `72` | `kAFEndWaitNoAskid` | 结束等待请求 ID 不合法 |
| `73` | `kAFEndWaitNoState` | 结束等待状态不合法 |
| `74` | `kAFEndWaitHave` | 结束等待已发生 |
| `10000` | `kAFCount` | 段结束哨兵；玩法扩展从此后追加 |

> 上表与 `base_define.h` 同步蒸馏；若工程新增枚举，以头文件为准并回写本表。

## 3. 玩法扩展（ActionFlagEx）

- 起点：`kAFExBaseCount = kAFCount`（10000）之后只追加、不插入。
- 先在本表 §4 登记再使用。
- 能表达为框架码的优先用 §2，禁止平行造第二套 1/10/20… 段。

## 4. 玩法级业务码登记（追加区）

| 玩法key | 消息 / 场景 | Code | 枚举 | 含义 | 登记日期 |
| --- | --- | --- | --- | --- | --- |
| `{playKey}` | `{MsgXxx}` | `{n}` | `k{Reason}` | {含义} | {YYYY-MM-DD} |

## 5. 约定

- 框架码不重新编号、不改语义、不复用
- 业务失败优先映射 `ActionFlag`；大厅/进房错误不写进对局 ActionFlag 段

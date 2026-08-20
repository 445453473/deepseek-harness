<!--
@xc.asset id: fw-mah-fan
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: fan
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 番型基线（game_simple / mah_frame）

> 番种在基线中的承载方式；simple **不附带**完整地区番表。实现写法见下游 `fw-mah-fantype-short`。
> 分类链：`FAN-` → `spec_fan.md` → 本分册 → `delta-fan`（见 [fw-meta-rule-class-map.md](../meta/fw-meta-rule-class-map.md)）。

## 1. 承载点（①有）

| 承载点 | 说明 |
| --- | --- |
| 创房 `fan_mult` | `[{fanid, mult}, …]`，见 [fw-mah-config.md](fw-mah-config.md) |
| Config `SetFanMult` / `GetFanMult` | 倍数真相源在配置，不在 fan_type 类内 map |
| `MsgHuItem.fan_ids` | 胡结果番种 id 列表 |
| `MsgHuItem.fan_point` | 总番数 |
| `WinLost.mult` / 封顶 | 与 `max_mult` 等配合 |
| Algorithm `AddFan` + `TestFan` | 注册与取高/互斥 |
| FanType `IsFanType*` | 纯静态判定 |

## 2. 计分算法与入桶（强制 · 业务口径）

> 供 `spec_fan` / `delta_fan` / hld §6 共用。

### 2.1 计分算法（先于入桶标签）

| 步骤 | 规则 |
| --- | --- |
| ① 全选 | 收集本手**全部**成立的番（不按「基础/叠加」类别预先只留一个） |
| ② 互斥裁剪 | **仅**对互斥表声明的冲突组取最高/裁剪 |
| ③ 相乘 | 裁剪后命中集倍数相乘 |

**禁止**：「基础番型 = 该桶内一律互斥取最高」；「最终倍数 = 唯一基础 × Π叠加」的机械公式。互斥是**规则表**，不是入桶标签自带性质。
**结构组 / 清一色组 / FAN-037 明细表 ≠ 全表互斥**：未在互斥表声明冲突的基础番可同时命中并相乘；禁止把 `kStructuralFanPriority` 做成「命中集只留最高」。
**落地**：`InitFanType` 只登记声明冲突组（黑名单 `SetFanFanFlag(1)` + `AddFanFanRep` 一对/一组）。**禁止**抄 `game_simple` 基础段双重循环两两 `AddFanFanRep`。override `TestFan` 必须 `CanCon` 消费该表；禁表与 if 链双轨相反。降档不是互斥，表外后处理。

### 2.2 入桶口径（与计分正交）

| 分层 | 准入 | 典型例 | 禁止误入 |
| --- | --- | --- | --- |
| **叠加番** | ① **操作/流程**；或 ② **外部环境**（不能仅凭本座手牌+副露静态推断） | 自摸、杠上开花、杠上炮、抢杠；绝张；海底捞月/炮 | 把手牌属性番只因可叠乘就塞进叠加 |
| **基础番** | 能从**自身手牌（+副露）**合理推断的牌型/属性/组合番 | 平胡/碰碰胡/七对/一条龙/清一色/断幺九/夹心五/卡二条/门清/根；清碰/清龙等 | 把操作/外部番塞进基础表冒充牌型；把「基础」写成「一律互斥」 |

补充：澄清/概要若与「清一色/断幺九改叠加」或「基础桶两两互斥」旧文冲突，**以本条为准**。

## 3. 能力边界

| 项 | 基线 | 禁止 |
| --- | --- | --- |
| 每个番单独协议消息 | ③无 | 为每个番种造 XYID |
| 地区完整番表 | ③无（玩法/系列自建判定库） | 把 Excel 行号当框架 fan_id |
| 番型枚举 | 进 `*_fan_type.h`（类前 enum；登记段） | 整表塞进 `.proto` enum；或塞进 `*_define.h` |
| 取高引擎 | ①走框架 `TestFan` | fan_type 内自建 ResolveHighest |

## 4. 弱模型落点

- 一般用 `fanid` + `MsgHuEx`，不为番种造协议。
- 首款判定库放 **common** `IsFanType*`；玩法 FanType **stub**。
- 番 ID 用系列登记段（见 id-registry），禁 `0..N-1` 表行号。
- **展示向叠乘**（客户端按 `fan_ids` 渲染）必须有枚举并进 `MsgHuItem.fan_ids`；细则见 `fw-mah-fantype-short` §9 / `RC-FAN-WELD`（禁结算旁路乘倍）。

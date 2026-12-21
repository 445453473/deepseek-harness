# 阶段机基线（fact-steps）

见对照。

## 1. 对照

- 对照：阶段序、行牌动作、胡两轴。
- 不对照：开局焊环细节、`TestHu` 签名。

## 2. 做法

### 阶段序

```
入座就绪 → Start → Zhuang → Chip → [做牌可选] → 洗牌 → [其它开局阶段] → TakeFirst → ZhuangSelfTake
  → [开局自建可选] → 行牌循环(Power/Take/Play/Chow|Pung|Kong|Hu|Cancel|Wait)
  → 胡(HuEx) 或 流局(Drawn) → Result(结算袋 → MsgEndGame 尾包)
  → [未打满：下一局再从 Start→Zhuang…] / [打满：整场出口]
```

**硬卡**：图里的 `Chip` 只是投骰（`ChipStep` / `ThrowChip`）。发牌后自建阶段禁止判成「调整 Chip」。

**硬卡（庄家首摸）**：发牌后必须先走 `ZhuangSelfTakeStep`（`RC-INIT-BANKER-TAKE`）。开局自建只接在它后面、入行牌前。禁止插在 `TakeFirst` 与 `ZhuangSelfTake` 之间。有几步、叫什么看步骤链，禁止写成固定两步。

**硬卡（主环齐）**：Start（或等价开局）、Take、Play、Wait、Action、Hu、Result 必须齐；缺 Wait / 听 即视为步骤链不完整（`RC-HAND-STAGE-ORDER`）。有吃 ⇒ `ChowStep`。没差异也要挂父类。依赖手牌的阶段必须晚于 `MsgTakeFirst`。别先交牌值再发手牌。

开了 `MsgJoker`，相对 `MsgTakeFirst` **必须说清楚谁先谁后**；好友房洗牌保留在发牌前。图里的「做牌可选」只指 ① 做牌，**不是**开局自建阶段。做牌只走 ① `MsgSpecf*`。开局自建、且有独立 Recommend/Submit/Result 的阶段，禁止写成复用做牌。这类阶段必须各有一条阶段宏，禁止并进 `Chip`（`RC-DEF-STATE`）。

**硬卡（焊环写法）**：每一行 `前一步` 只写一个已存在的 Step 名（不用 ` / ` 串联多个、不带反引号）；多前驱汇合写在该步的 `后一步` 闭集里（如 `action {play, c_kong}`）；hub（action / hu_choose）与终点（result）前后步都写 `—`；**`wait` 不是终点**，必须有一条回 `action {play}` 的出边，写 `—` 即断环（`RC-STEP-WELD-EDGE`）。
**硬卡（自建阶段状态唯一）**：一只 Step 对应一个阶段、一只 `GetStateEnum()`。没改 `GetStateEnum` 的子类，创建的就是这只子类，用它换掉父类，只建这一只。禁止父类和子类各建一只，也禁止两只返回同一 state 的类各建一只。环上再多一只对象，就必须是另一个阶段。同一阶段里的差别只留在这一只的 `Judge` / `MakePower`。`DragonMah::AddStep` 以 state 为键，同键后注册的 Step 会析构覆盖先注册对象（`mah_frame/dragon_mah.cpp`），链上 `AddNext` 变悬空。中间步必须单独取值。新增 Step 的状态与 `hld_flow` 宏、`hld_define` 状态枚举同步，禁止复用既有 Step 的状态值。

**硬卡（做牌与洗牌）**：框架有可选做牌阶段 `SpecfHandStep`，是否进入由做牌开关决定；好友房洗牌默认接在做牌之后、发牌之前，需求写「不写洗牌道具」也保留这一步。做牌未启用不代表洗牌关闭（`RC-SPECF-DEFAULT`）。

**硬卡（同回合子流程）**：「某动作同拍触发、可跳过、取消=过」的子流程不占 `kGameExState*` / `CreateStep`；只有推进回合或开局自建的独立阶段才占阶段宏。

**硬卡（焊环步骤链）**：从第一步到最后一步列齐会焊 `CreateStep`；摸 / 出 / 吃 / 碰 / 杠 / 胡 / 听 各占一行，禁止并成 Action 一行；中态子流程不进表（`RC-HAND-STAGE-ORDER`）。

### 当局 / EndGame

| 术语 | 定义 |
| --- | --- |
| 当局 | 一次发牌→当局结束；Logic 作用域 |
| 整场 | 多局；大厅/房卡 |
| 胡事件 | `MsgHuEx`（可多响）；**不是**当局结束 |
| 当局结束 | `CheckIsEndGame` → Result：结算袋 → **`MsgEndGame` 最后** |
| 定庄 | 每局开局 `ZhuangStep`；不是局末阶段 |

中途胡不发 EndGame。别把 EndGame 当整场大结算。轴 B 说了接着打，别第一人胡就 EndGame；要挂 `HuChooseStep`。进房 / 大厅准备不属于对局 Logic。

### 动作 ↔ 协议

| 动作 | 请求 | 广播 | 权限 |
| --- | --- | --- | --- |
| 摸 | — | `MsgTake` | 常随 `MsgPower` |
| 出 | `MsgPlayC` | `MsgPlayS` | Power + 可选 `MsgPlayLmts` |
| 过 | `MsgCancel` | — | |
| 吃 | `MsgChowC` | `MsgChowS` | `MsgPower.combs` |
| 碰 | `MsgPungC` | `MsgPungS` | |
| 杠 | `MsgKongC` | `MsgKongS` | comb.flag 直/补/暗 |
| 胡 | `MsgHuC` | `MsgHuEx` | 两轴 |
| 听 | `MsgWaitC` | `MsgWaitS`（`SendWaitSeats`） | `MsgWaitInfos`（`SendWaitInfos`） |

听请求只进 Action。报听广播 / 听提示 / 报听后出牌限制，基类 `WaitStep` / `ActionStep` / `PlayStep` 已发，系列禁止再发同包。数据口认 `AddWaitSeat` / `GetWaitInfos` / `SetWaitHuFan`。

框架没有独立的补杠结算 Step；是否需要以及如何承接补杠结算，按需求和本系列实现确定。

副露用 `CombInfo`。可操作集合只通过 `MsgPower`。杠后补牌还是 `MsgTake`。出牌限制用 `MsgPlayLmts`。单动作能不能做走各动作 `Judge`，结果进 `MsgPower`。本窗只准某类动作仍走 `MsgPower`，不走 `Judge` 冒充收敛（`RC-POWER-LAYER`）。不要新消息。别自建 meld / Op/Notify 全家桶。契约要写明本玩法开了哪些碰 / 杠 / 胡 / 过（吃可选）。上表 C→S 只进 Action（`RC-ACTION-MSG`）。Action 只分发，不改牌面（`RC-POWER-LAYER`）。

**硬卡（过无回包）**：过只发 `MsgCancel`，服务端不回包；成功态由下一次 `MsgPower` / 牌面体现，失败用框架 `kAFCancel*`，禁止为过另开 `MsgXxxS` 或塞成功包（`RC-STEP-CANCEL-NOREPLY`）。

### 胡协议与两轴

`MsgHuC` / `MsgHuEx`+`MsgHuItem`+`WinLost`（含 `duo_xiang`）/ `MsgPower`（`hu_mah` / `hu_point` / `hu_type`）。别自建多响平行消息，也别用 Notify 替代 HuEx。玩法特殊胡装不下再增量，别整套换掉。业务枚举进 `*_define.h`。

**两轴**互不替代：A 一响 / 多响（`duo_xiang`）管发权；B 胡后结束 / 接着打。是否挂 `HuChooseStep` 按系列基线及需求确定。`SetDuoXiang(false)` **只有**需求写了单响才能用。`TestHu` 和 `CheckHu` 是两只口（`RC-HU-TESTCHECK`），本卡不展开分层。

**框架实有 Step**：`StartStep` / `ZhuangStep` / `ChipStep` / `SpecfHandStep` / `TakeFirstStep` / `ZhuangSelfTakeStep` / `NextTakeStep` / `SelfTakeStep` / `PlayStep` / `PungStep` / `MKongStep` / `CKongStep` / `TKongStep` / `HuStep` / `WaitStep` / `ResultStep`。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `Chip` / `ChipStep` / `ThrowChip` | 只投骰；禁止当发牌后自建阶段 |
| `MsgTakeFirst` | 依赖手牌的阶段必须晚于它 |
| `MsgEndGame` | 当局最后一包；中途胡不发 |
| `MsgPower` / `CombInfo` | 可操作集合 / 副露 |
| `SendWaitSeats` / `SendWaitInfos` / `AddWaitSeat` / `GetWaitInfos` | 听广播 / 听提示 / 听袋；基类已发禁止系列再发 |
| `MsgHuEx` + `MsgHuItem` + `WinLost` | 胡结果；禁止 Notify 替代 |
| `HuChooseStep` | 轴 B 接着打必须挂 |
| `duo_xiang` / `SetDuoXiang(false)` | 轴 A；只有需求写了单响才能关 |

## 4. 反例

1. 先交牌值再发手牌。
2. 中途胡发 `MsgEndGame`；把 EndGame 当整场大结算。
3. 轴 B 接着打，第一人胡就 EndGame。
4. 自建 meld / Op/Notify 全家桶；用 Notify 替代 `MsgHuEx`。
5. 需求没写单响就 `SetDuoXiang(false)`。
6. 开局自建阶段协议写成复用 `MsgSpecf*`。
7. 独立三跳不占阶段宏，或把发牌后自建阶段判成「调整 Chip」。
8. 本窗只准某类动作，却写成各 `Judge` 收敛（`RC-POWER-LAYER`）。

## 5. RC-*

一类：`RC-HAND-STAGE-ORDER`。一类：`RC-ENDGAME-ROUND`。一类：`RC-STEP-WELD-EDGE`。一类：`RC-STEP-CANCEL-NOREPLY`。

<!--
@xc.asset id: fw-mah-inherit-priority-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: inherit priority short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

﻿# 父类优先（弱模型必读 · 全模块通用）

**所有模块同一口诀，不只协议：**

```
① 优先用父类（框架 / common 已有能力，直接复用）
    ↓ 不够
② 继承后重写（override 差异点；其余走父类）
    ↓ 仍没有
③ 最后才自己生成（新建系列 common 实装 / 真增量消息 / 真新枚举）
```

禁止反过来：先自建全家桶，再空继承父类交差。

## 0. 三层楼（不要跳层）

```
mah_frame          ← 框架爸爸（默认只读）
    ↑
common_game        ← 系列爸爸（CommonGameXxx / series proto / common_game_define）
    ↑
<game>_server      ← 玩法儿子（GameXxx / 玩法 proto / game_define；默认空 stub）
```

## 1. 覆盖范围（每个模块都走①→②→③）

| 模块 | ① 优先用父类 | ② 继承重写 | ③ 自己生成（最后） |
| --- | --- | --- | --- |
| 类（Logic/Context/Init/Algorithm/Fan/Data/Config） | 有 `CommonGameXxx` → `class GameXxx : public CommonGameXxx {}` | 仅 design 标明差异点 override | 新建系列时才写 `CommonGameXxx : public BaseXxx` 实装 |
| Step | 框架 Step / common `Box*` | 玩法 `com_game` 覆写差异 Step | 禁止为对称再建空壳 Step 全家桶 |
| InitStep 焊装 | `CreateStep<父类/common>` | 仅差异位换玩法 Step；**已有② Judge/Execute 禁再焊框架父类**（`G8_INITSTEP_ORPHAN_OVERRIDE`） | 禁止默认为每个环节点新建玩法空壳 |
| 协议 | `lml_protocol` Msg/`MLXY_*` | 系列 proto 扩展字段/消息 | 玩法 proto 真增量（可空 FIRST/LAST） |
| 枚举/常量 | `base_define` / 框架已有 | 非番型→`common_game_define.h`；**番型 ID→`common_game_fan_type.h`** | 非番型→`game_define.h`；玩法组合番 id→`game_fan_type.h`；**禁**塞进 `.proto` |
| 胡牌方式 | 框架 `HuType`（自摸/点炮/抢杠/点杠花…） | **禁止**用 `HuTypeEx`/`kHtEx*` 再列爆头/财飘/杠爆等番语义 | 真非番业务枚举才进 define；番条件→`fan_id` |
| 番型 | 复用 common `IsFanType*` + `AddFan`；**单一登记段 ID** | server FanType stub；差异番才 override；组合番 id 在 `game_fan_type.h` | 禁止 server 重写整库；禁止 `kGftid*` 旁路段与 `kFT*` 并行 |
| Data/Config | 父类已有字段直接用（人数→`BaseData`；底分等→`BaseConfig`）；真增量才 AutoProperty；`InitConfig*` 只默认 | server 子类补玩法字段 | 禁止 Config 再声明 `player_count`/`base_score`…；禁止 Config 内解析创房 JSON（走 Logic `LoadBoxJsonConfig`）；禁止手搓平行 Get/Set 袋 |

## 2. 类继承细节

1. **先找** 本系列 `CommonGameXxx` → 儿子空派生或差异 override。
2. **再找** `mah_frame` `BaseXxx` → 仅「新建系列 common」时：`CommonGameXxx : public BaseXxx`。
3. **错例**：`class GameXxx : public BaseXxx` 跳过 common；或 common/server **双实装**同一组件。
4. **空 stub / 头源同步（强制）**：无差异时 `.h` 用 `class GameXxx : public CommonGameXxx {};`，`.cpp` 勿写未声明成员。`.cpp` 有 `Xxx::Foo` 定义 ⇒ `.h` 必须声明。`override` 仅当父类确有同名虚函数；父 ctor/dtor `= delete` / 非虚时禁写子类 `override`（**G8** `G8_HDR_CPP_DECL_MISMATCH`）。

## 3. 已有系列 vs 新建系列

| 情况 | ①②③ 怎么用 |
| --- | --- |
| **已有系列**（common 已定型上线） | **不能改** common；只在 `<game>_server` 做 ② override；禁止 ③ 再造一套 common |
| **新建系列首款** | ③ 写在 `common_game`；`<game>_server` 默认 ① 空 stub；差异才 ② |

## 4. 写码前自问（每张卡）

1. 父类/框架/common **能不能直接用**？→ 能则停在 ①。
2. 只要改一点？→ ② 继承 + override，别复制粘贴。
3. 父层真没有？→ 才 ③；且新建系列写 common，玩法层仍尽量 stub。
4. 改的是别人系列 / `mah_frame`？→ 停手。

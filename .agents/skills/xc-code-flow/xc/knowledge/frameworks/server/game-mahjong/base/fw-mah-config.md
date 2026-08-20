<!--
@xc.asset id: fw-mah-config
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: config
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 创房规则配置基线（game_simple）

> `LoadBoxJsonConfig` + `BaseConfig` 实际支持的创房 JSON 字段。分层见 [`../meta/fw-meta-impl-baseline.md`](../meta/fw-meta-impl-baseline.md)。
> 分类链：`CFG-` → `spec_config.md` → 本分册 → `delta-config`（见 [fw-meta-rule-class-map.md](../meta/fw-meta-rule-class-map.md)）。

## 1. 基线字段清单

| JSON 字段名 | 类型 | 合法取值 | 典型默认 | 服务端落点 | 说明 |
| --- | --- | --- | --- | --- | --- |
| `base_score` | int | `1` / `2` / `5` | `1` | `SetBaseScore` | 底分 |
| `max_mult` | int | `>0`；常用 `4`/`8`/`16`/`32` | `32` | `SetMaxMult` | 封顶倍数 |
| `next_zhuang_type` | int | `0` 赢家坐庄 / `1` 顺序轮庄 | `0` | `SetZhuangType` | 轮庄（`kZt*`） |
| `suit_count` | int | `1`~`DM_BASE_SUIT_COUNT`（3） | `3` | `SetSuitCount` | 花色数 |
| `self_take_mult_type` | int | `0` 不计 / `1` 加倍 / `2` 加底 | `0` | `SetSelfTakeMultType` | 自摸加分 |
| `is_guo_shou_hu` | int/bool | `0` / `1` | `0` | `SetIsXunLimitHu` | 过手胡 |
| `is_guo_shou_pung` | int/bool | `0` / `1` | `0` | `SetIsXunLimitPung` | 过手碰 |
| `is_2_bei_qi_hu` | int/bool | `0`→`min_fan=1` / `1`→`min_fan=2` | `0` | `SetMinFan` | 2 倍起胡 |
| `is_guo_shou_jia_fan_hu` | int/bool | `0` / `1`（开则必须同时开过手胡） | `0` | `SetIsXunLimitHuAddFan` | 过手加番胡 |
| `fan_mult` | array | `[{fanid, mult}, ...]` | 玩法默认番表 | `SetFanMult` | 番型开关/倍数 |
| `bot` | int/bool | `0` / `1` | — | `SetBotEnable` | 托管开关 |
| `make_card` / `is_open_preset` | int | `>0` 开调试做牌 | `0` | `SetIsGod` / `SetIsOpenCard` | 仅测试；线上勿开 |

> 短名映射（若客户端发短名）：以玩法实现为准；基线 `game_simple` 当前以**长名**为主。

## 2. 取值宏 / 枚举

```cpp
#define BOX_RULE_BASE_SCORE_1 1
#define BOX_RULE_BASE_SCORE_2 2
#define BOX_RULE_BASE_SCORE_5 5

#define BOX_RULE_MAX_MULT_4  4
#define BOX_RULE_MAX_MULT_8  8
#define BOX_RULE_MAX_MULT_16 16
#define BOX_RULE_MAX_MULT_32 32

#define DM_BASE_SUIT_COUNT 3  // 万/条/筒

// 轮庄 → SetZhuangType
enum { kZtRobBanker = 0,   // 赢家坐庄
       kZtTurnBanker = 1 }; // 顺序轮庄

enum SelfTakeMultType {
    kStmtNone   = 0,  // 不加倍
    kStmtDouble = 1,  // 加倍
    kStmtAdd    = 2,  // 加底
};

enum FirstZhuangType {
    kFZTRandom = 0,  // 随机定庄（基线 define 有；simple 创房 JSON 未强制下发）
    kFZTOwner  = 1,  // 房主定庄
};
```

## 3. 配置约束（基线）

- `is_guo_shou_jia_fan_hu=1` 时必须 `is_guo_shou_hu=1`，否则服务端强制关闭加番胡
- `base_score` 非法档位：拒绝落库并打错误日志
- `max_mult` 必须 `>0`

## 4. Init vs LoadBox（强制分工）

```text
OnGameStart
  → GetSvrCfg()->InitConfigByBox|Gold(player_count)  // Config：仅默认值，签名无 JSON
  → LoadBoxJsonConfig / LoadGoldJsonConfig(config)   // Logic：解析校验 → SetXxx
  → GetSvrData()->SetPlayerCount(player_count)       // 人数落 BaseData
```

| 项 | 落点 | 禁止 |
| --- | --- | --- |
| 默认基线 | `InitConfigByBox(int16_t)` / `ByGold` | `InitConfigByBox(..., Json)`；Config 内 `contains`/`SafeGetJson` |
| 创房 JSON 覆盖 | Logic `LoadBoxJsonConfig` | 把解析塞进 ServerConfig |
| 人数 | `BaseData::PlayerCount` | Config 再声明 `player_count` |
| 底分/封顶/花色等 | `BaseConfig` 继承字段 | Config 平行 `AutoProperty(base_score…)` |

写码短卡：[cards/fw-mah-data-config-short.md](mahs/fw-mah-data-config-short.md)、[cards/fw-mah-logic-short.md](mahs/fw-mah-logic-short.md)。

## 5. 能力边界（弱模型）

| 项 | 基线 | 禁止 |
| --- | --- | --- |
| 上表 JSON 字段 | ①复用长名 + SetXxx（在 Logic LoadBox） | 为每个开关造行牌 XYID |
| 地区规则开关（财神/缺一色/拷响…） | ③玩法扩展字段 | 塞进平行 Enter/TableInfo 协议袋替代创房 JSON |
| 配置运行时下发 | ③ simple 无统一包；系列可增 `MsgGameConfig` | 玩法再抄一份与系列双份 |
| 枚举取值 | define / 本册宏 | 整表进 `.proto` enum |

创房差异走 JSON；协议只承载「必须进桌同步」的快照（见 [fw-mah-protocol.md](fw-mah-protocol.md) §3）。

## 6. 配置字段设计纪律（一类规则 · 强制）

> **问题类**：创房/`MsgGameConfig` 字段膨胀与语义糊掉。不是某一玩法特例。

| 规则 | 口径 |
| --- | --- |
| 禁止死占位 | **禁止**在创房 JSON / `MsgGameConfig` 冻结无业务语义的汇总占位字段（裸 `flag`、`reserved`、空「保留标志」等）。需要扩展时再加**有名字、有开关语义**的字段 |
| 一规则一 key | 可独立开关的多步结算/检查（如流局退税 / 查花猪 / 查大叫）必须**拆成独立 config key**，禁止合成单一 opaque「口径」枚举打包 |
| 顺序另钉 | 多步之间的**执行顺序**写结算规则（如 SETTLE 固定序），不塞进某一个开关字段的取值里 |
| 命名 | 布尔开关优先 `is_*` / 明确动词名；禁止靠注释解释「预留、以后再说」却无当前语义 |

闸口探针：`tool-da-check-hld-md`（`MsgGameConfig` 禁裸 `flag`）。索引：**HC-A7** / **RC-CFG-ATOMIC**。

# Config 创房

见对照。

## 1. 对照

- 对照：创房清单认哪些 key、JSON 在哪解析、初始化默认写哪、番倍与通用扩展 key 怎么处理、配置接线怎么闭环。
- 不对照：Data 过程袋；番型判定；Step 签名。

## 2. 做法

### 固定 key（禁改）

1. 创房清单只认 Config 符号名（JSON key / `SetXxx`）；禁止把 Data 口形参写进创房清单类型列。以下名字直接抄 code，禁止拼音化或另起别名：`player_count`、`round_count`、`base_score`、`max_mult`、`zhuang_type`、`first_count`、`drawn_cnt`、`suit_count`、`take_count`、`kong_take_count`、`self_take_mult_type`、`min_fan`、`discard`、`rob_kong`。
2. 人数 / 局数只由平台与房间受理，配置不解析 `round_count`、不映射 `player_count`。
3. 固定客户端 key：`make_card`、`is_open_preset`、`bot`，在 `LoadBoxJsonConfig` 解析；`make_card` → `SetIsGod`，`is_open_preset` → `SetIsOpenCard`，`bot` → `SetBotEnable`。
4. 正式包宏 `DM_FORCE_DISABLE_SPECF` 存在时，`make_card` / `is_open_preset` 强制关，`BaseData::GetIsAIModel` 固定返回 `false`；`test` 通道按 JSON，AI 模式按场景或回放是否启用。该读写口在 `mah_frame` 的 `BaseData`，手写且非虚函数，系列和玩法不得再声明。
   **硬卡**：做牌 `GetIsGod()`、财神 `GetIsJoker()` 是 `BaseConfig` 开关；翻财神方式 `cai_shen_type`、等待时长 `joker_wait_time` 属系列 `CommonGameServerConfig` 扩展，不在 `BaseConfig`。禁止写成「基类必须提供财神开关」，也禁止把这些 key 加进 `mah_frame/base/base_config.h`。系列重写 `JokerStep::Execute` 时自行读取这两个字段并提供默认值。

### 通用扩展 key

- 牌库干预：`gan_yu_enable` / `gan_yu_rule_json` / `gan_yu_normal_rule_json` / `gan_yu_rule_ai_json`。
- 番倍覆盖：`fan_mult`；规则透传：`game_rule`；2 倍起胡：`is_2_bei_qi_hu`。
- 洗牌停留：`mix_card_wait_time`（毫秒）；洗牌默认在链上，`make_card` / `is_open_preset` 控制做牌。
- 以上由公共层解析，玩法不得另造同义名。

### 命名与初始化

1. 写 Config 字段前先扫本系列已落盘 `*ServerConfig` 头：已有 `SetXxx` 直接复用。清单**落点列**必须写声明层（基类 / 系列 / 玩法），禁止因为配置袋落在系列就不标落点。系列未定型时，配置袋这只消息整只落系列，玩法不另开袋。基类已有的 key 沿用原名，落点仍标基类；取值与基类默认相同标复用，不同标差异，不改落点。脚手架模板里的同名 key 不是基类已有。系列已定型后，才把系列没有的增量 key 落玩法，落点标玩法。
2. 先复用已落盘 `SetXxx` 对应 snake；其次需求已点名 key；都没有才用中文拼音，一维一 key。
2. `InitConfigByBox` / `ByGold`：先调 common，再覆盖差异；`ByGold` 必须先调 Box 再覆盖。两个入口只写默认，不带 JSON。
3. `Reset` 里逐项用 `SetName` 写本类缺省；`InitConfigByBox` 只写与缺省不同的覆盖，禁止两边各抄一遍。
4. 冻结表倍率用 `SetFanMult(kGftid*, n)`；创房可配番不写死；同一 JSON key 的 Load 与配置袋 Get 必须对同一 `kGftid*`。
5. 解析只在 `LoadBox` / `LoadGold` 对应入口（`LoadBoxJsonConfig` / `LoadGoldJsonConfig`）：每个 key 先 `contains` 再 `SafeGetJson*`，禁止在 Config 头里 `contains`。

### 接线

- 消费配置模式时按已冻结枚举名写分支及规则映射，不以数字代替模式名。
- 每个冻结 key 必须有 Logic 消费点（解析 + Set + 使用），只定义不消费 = 缺口。
- 配置袋逐 key 覆盖已冻结字段，禁止只抄一部分。

7. **默认值与示例分工**：每个配置项必须有默认值（数值或枚举取值都写成具体值），并标来源（创房冻结表 / 基线代码 / 平台受理）；需求里的示例数字只作说明，不得直接当默认值，示例与机制句冲突时以机制句为准并登记。
   **硬卡**：配置表写了本玩法默认（含默认关），默认列写这个值。和基线默认不同就标差异，禁止把基线默认抄进默认列再标复用。规则卡里「开启后」只描述开着时的行为，不是默认开。
8. **未传兜底写死**：回落默认值还是继承基线、非法值如何拒绝，必须明确，禁止静默纠正。
9. **模式不适用的勾选仍开房**：需求写明某模式没有某勾选项，创房仍把该项提交为开：房照开，该项不生效，不因这项组合整单拒绝。概要写明房照开且该项不生效，禁止写成未判定，也禁止改成静默关闭。需求写明要拒绝的互斥、非法取值、类型错误仍整单拒绝。
## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `LoadBoxJsonConfig` / `LoadGoldJsonConfig` | JSON 解析唯一入口 |
| `InitConfigByBox` / `InitConfigByGold` | 默认值；Gold 先调 Box |
| `SetFanMult` / `GetFanMult` | 番倍；fanid 抄冻结枚举 |
| `SetIsGod` / `SetIsOpenCard` / `SetBotEnable` | 做牌 / 托管开关 |
| `DM_FORCE_DISABLE_SPECF` | 正式包宏，强制关做牌；`BaseData::GetIsAIModel` 固定返回 `false`，且不可重写 |
| `mix_card_wait_time` | 洗牌停留毫秒 |

## 4. 反例

1. 用拼音或缩写另起同义 key；模式与数值塞进同一个 int。
2. 在 Init 里带 JSON；Config 内 `contains`。
3. `Reset` 漏本类字段，或 `InitConfigByBox` 重复写全部默认。
4. 解析了 key 但没有业务消费点。
5. `DM_FORCE_DISABLE_SPECF` 下 `GetIsAIModel` 仍按字段返回 true，或把该读口做成虚函数。

## 5. 纪律

- 固定 key 禁改（`RC-CFG-FIXED`）。
- 解析只在 Load，初始化不带 JSON（`RC-CFG-ATOMIC`）。
- 同一语义一个正名，禁止双登记（`RC-CFG-ALIAS`）。

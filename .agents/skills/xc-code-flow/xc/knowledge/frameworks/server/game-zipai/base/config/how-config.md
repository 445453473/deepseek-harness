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
4. 正式包宏 `DM_FORCE_DISABLE_SPECF` 存在时，`make_card` / `is_open_preset` 强制关；`test` 通道按 JSON。

### 通用扩展 key

- 牌库干预：`gan_yu_enable` / `gan_yu_rule_json` / `gan_yu_normal_rule_json` / `gan_yu_rule_ai_json`。
- 番倍覆盖：`fan_mult`；规则透传：`game_rule`；2 倍起胡：`is_2_bei_qi_hu`。
- 洗牌停留：`mix_card_wait_time`（毫秒）；能力默认在链上，开关见 `make_card` / `is_open_preset`。
- 以上由公共层解析，玩法不得另造同义名。

### 命名与初始化

1. 写 Config 字段前先扫本系列已落盘 `*ServerConfig` 头：已有 `SetXxx` 直接复用，清单**落点列**写声明层（框架 / 系列 / 玩法）。
2. 先复用已落盘 `SetXxx` 对应 snake；其次需求已点名 key；都没有才用中文拼音，一维一 key。
2. `InitConfigByBox` / `ByGold`：先调 common，再覆盖差异；`ByGold` 必须先调 Box 再覆盖。两个入口只写默认，不带 JSON。
3. `Reset` 里逐项用 `SetName` 写本类缺省；`InitConfigByBox` 只写与缺省不同的覆盖，禁止两边各抄一遍。
4. 冻结表倍率用 `SetFanMult(kGftid*, n)`；创房可配番不写死；同一 JSON key 的 Load 与配置袋 Get 必须对同一 `kGftid*`。
5. 解析只在 `LoadBox` / `LoadGold` 对应入口（`LoadBoxJsonConfig` / `LoadGoldJsonConfig`）：每个 key 先 `contains` 再 `SafeGetJson*`，禁止在 Config 头里 `contains`。

### 接线

- 消费配置模式时按已冻结枚举名写分支及规则映射，不以数字代替模式名。
- 每个冻结 key 必须有 Logic 消费点（解析 + Set + 使用），只定义不消费 = 缺口。
- 配置袋逐 key 覆盖已冻结字段，禁止只抄一部分。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `LoadBoxJsonConfig` / `LoadGoldJsonConfig` | JSON 解析唯一入口 |
| `InitConfigByBox` / `InitConfigByGold` | 默认值；Gold 先调 Box |
| `SetFanMult` / `GetFanMult` | 番倍；fanid 抄冻结枚举 |
| `SetIsGod` / `SetIsOpenCard` / `SetBotEnable` | 做牌 / 托管开关 |
| `DM_FORCE_DISABLE_SPECF` | 正式包宏，强制关做牌 |
| `mix_card_wait_time` | 洗牌停留毫秒 |

## 4. 反例

1. 用拼音或缩写另起同义 key；模式与数值塞进同一个 int。
2. 在 Init 里带 JSON；Config 内 `contains`。
3. `Reset` 漏本类字段，或 `InitConfigByBox` 重复写全部默认。
4. 解析了 key 但没有业务消费点。

## 5. 纪律

- 固定 key 禁改（`RC-CFG-FIXED`）。
- 解析只在 Load，初始化不带 JSON（`RC-CFG-ATOMIC`）。
- 同一语义一个正名，禁止双登记（`RC-CFG-ALIAS`）。

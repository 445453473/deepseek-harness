# 场景测试输入 JSON

见对照。

## 1. 对照

- 对照：`Fixture` JSON 的 `players` / `rule` / `initial_data` / `actions` / `settlement`；对拍认哪些字段；对不上时改 JSON 还是改代码。
- 不对照：场景类怎么写；回放逐帧；番谓词公式；创房 JSON 怎么解析。

## 2. 做法

1. 输入是 `Fixture` 的 JSON。顶层只认 `id`、`desc`、`label`、`players`、`rule`、`initial_data`、`actions`、`settlement`。`rule` 是规则 JSON 的字符串，不是对象。
   **硬卡**：开局声明只写 `initial_data.declarations`。换牌、定缺、飘分、出字、亮牌不进 `actions`。
2. `initial_data` 认 `banker_seat`、`wall`、`player_hands`、`banker_streak`、`declarations`。`player_hands` 一项是 `seat` + `cards`。`declarations` 一项是 `kind`、`seat`、`int_values`、`cards`、`ref_seats`。`kind` 用本系列声明枚举。墙的顺序就是后续摸牌顺序，首张是庄家首摸。
3. `actions` 一项是 `step` + `action_items`。一项动作是 `action_type`、`seat`、`card_values`、`flag`。公共动作：出 `1`、吃 `2`、碰 `3`、杠 `4`、胡 `5`、过 `6`、听 `8`。系列扩展值只认本系列枚举。
   **硬卡**：同一次发权的多座动作写在同一 `step` 的 `action_items`。禁止拆成下一步。
4. `settlement` 里对拍只认 `end_type`、`hu_results` 的座位、`hu_results[].fan_ids` 数字全等。`end_type`：胡 `1`、流局 `2`。`win_results.score`、`point`、`content`、`details` 可以打印，**禁止**当失败主因。`details` 不参与对拍。`trace_rounds` 只在系列打开操作轨迹时才有，也不参与对拍，禁止拿轨迹当失败主因。座位 `0` 有效；可选座位用 `-1` 表示无。
5. 先分档，再改。没到终局、卡在发权、胡座集合或 `end_type` 不一致，停在流程，禁止先改番。
   - 日志 `no action item for seat`：JSON 档。把该座动作并进同一 `step`。
   - 日志 `action_type` 不在当时 `power` 里：JSON 档。过只认当时 `power`，禁止看相邻动作猜。只改这一条。
   - 终局已到且 `end_type` 一致，期望番号对不上本系列枚举、只在源编号里：JSON 档。把 `fan_ids` 写成本系列枚举。
   - 胡座集合对、只是 `hu_results` 顺序不同：JSON 档。改 fixture 顺序，或改本系列记录顺序。禁止改比较器。
   - 实际多了本系列和牌必带的底番：JSON 档。补进期望，禁止为删底番去改谓词。
   - 编号已是本系列枚举，用这一局牌走谓词走不通：代码档。只改本系列番谓词。
   - 谓词对，记录里的 `fan_ids` 没写上：代码档。只改本系列记胡的那一段。
6. JSON 档只改该局 fixture JSON，改完重生成无后缀二进制。代码档只改本系列 `common_game` 与本玩法目录。两档都像就停下来问。用户没说修，只交卷，不改盘。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `Fixture` | 场景输入 JSON 的顶层 |
| `initial_data.declarations` | 开局声明；不进行牌 `actions` |
| `actions[].action_items` | 同一 `step` 里的多座动作 |
| `settlement.end_type` | 对拍认的结束类型 |
| `hu_results[].fan_ids` | 对拍认的番号，数字全等 |
| `hu_results[].seat` | 对拍按下标比座位 |

## 4. 反例

1. 看到缺少某个 `fan_id` 就改番谓词。
2. 用净分或 `point` 当失败主因去改算分。
3. 同一次发权的两座动作拆成两个 `step`。
4. 开局声明写进 `actions`。
5. 同一局既改 fixture 又改番谓词。

## 5. RC-*

一类：`RC-SCENARIO-FIXTURE`。

# 做牌与洗牌

见对照。

## 1. 对照

- 对照：做牌与洗牌是不是默认能力、归哪一层、在阶段链哪一段、什么时候可以关闭或替换。
- 不对照：番型判定；结算公式；具体道具发放与购买。

## 2. 做法

1. **做牌**用框架 `SpecfHandStep`；`GetIsGod()` 为真才 `CreateStep` 并接在投骰与洗牌之间，为假则不建该步骤、投骰直接接洗牌，禁止关闭时仍建步骤让它空等。
2. **洗牌**由系列公共层承接；好友房默认挂链。需求未写、或需求索引写「不写洗牌道具」，步骤链仍保留洗牌。逐座检查待生效道具，有触发座才广播并等待，无触发座直接推进。
3. 投骰后先经过可选做牌，再经过洗牌；洗牌后经已启用的开局阶段进入发牌。重连恢复实际洗牌阶段。
4. 洗牌停留取本系列 Config；触发座位写入本系列 Data，时间单位与访问器以源码为准。
5. 洗牌不是框架 Step，`mah_frame` 没有这只类。从 `game_simple` 拷来的洗牌步、`SendMixCard` / `MsgMixCard`、`SendPlayInfo` / `SendScoreNotify`、`MsgVsPlayerInfo` / `MsgScoreNotify` 不能标复用，要改造。新增系列：改造进系列 `common_game` 与系列协议。子游戏：本系列已有实质实现才沿用系列，只改造玩法差量。禁止把 `SimpleMixCardStep` 标成复用。

## 3. 符号

| 符号 | 路径 / 用法 |
| --- | --- |
| `SpecfHandStep` | `mah_frame/com_basic/com_specf.*`，框架做牌步；state `GameState::kGameStateSpecf`；lml `MsgSpecf*` |
| `GetIsGod()` | `BaseConfig` 做牌开关；开启才建 `SpecfHandStep` |
| `common_game_com_mix_card.*` | 系列洗牌步；类名以本系列源码为准 |
| `kGameExStateMixCard` | 洗牌扩展状态，具体符号以本系列源码为准 |
| `kPropsTypeMixCard` | 系列 `common_game_define.h`，洗牌道具类型 |
| `GetMixCardWaitTime()` | 系列 Config；配置 key `mix_card_wait_time`，默认值以本系列配置为准 |
| `GetMixCardSeats()` | Data 触发座位袋；增删访问器以本系列源码为准 |
| `SendMixCard()` | 系列洗牌广播出口；重连出口以本系列源码为准 |
| `MsgMixCard` | 系列洗牌广播；重连消息以本系列协议为准 |
| `SendPlayInfo()` / `MsgVsPlayerInfo` | 系列默认出口；从 `game_simple` 拷来的按新增系列 / 子游戏改造，不标复用 |
| `SendScoreNotify()` / `MsgScoreNotify` | 系列默认出口；从 `game_simple` 拷来的按新增系列 / 子游戏改造，不标复用 |

## 4. 反例

- 把做牌或洗牌写进玩法层，另起一套 Step。
- 因为需求没提洗牌，或索引写「不写洗牌道具」，就在好友房删掉洗牌步。
- 把 `game_simple` 的 `SimpleMixCardStep` 标成复用。
- 新系列没有 `SendPlayInfo` / `SendScoreNotify`、`MsgVsPlayerInfo` / `MsgScoreNotify` 就把这四只删掉。
- 用玩法名或系列名做分支判断是否洗牌；只认配置与道具。

## 5. 纪律

一类：`RC-SPECF-FRAME`。一类：`RC-SPECF-DEFAULT`。

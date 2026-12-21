# 金币场 / 好友房双模式（fact-gold-mode）

见对照。

## 1. 对照

- 对照：同一玩法金币场与好友房怎么分、`game_id` 是否分开、差异需求从哪来、2-arch 只产哪些差异。
- 不对照：金币场税费 / 番型 / 结算公式；`Gold*` 类怎么写；`GetGameMode()` 怎么选 Step。

## 2. 做法

1. 同一玩法两模式共用逻辑与 common 主体；`game_id` 必须分开（好友房一个、金币场一个），运行时模式来自房间 / `GetGameMode()`；禁止同一 `game_id` 用开关切模式。
2. 金币场是好友房的差异覆盖：`Gold*` 类只承载差异；common 不出现金币场分支，禁止复制一份 common。
3. 2-arch 只产金币场差异：协议 / 配置 / 流程 / 番型 / 结算差异；好友房基线只读，禁止改基线。
4. 金币场差异需求来自单独需求目录；`change.yaml` 用 `game_mode: gold` + `delta_of: <好友房 module>` 标识；1-spec 以基线 `spec_items` 继承，只生成差异原子。
5. 3-design / 4-code 才落 `Gold*` 覆盖实现；2-arch 不写类实现。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `kGameModeGold` / `kGameModeBox` | 运行时模式；来自房间，不是版本文档 |
| `Gold*` | 金币场差异覆盖类 |
| `game_mode` / `delta_of` | 模块身份：模式 + 基线模块 |

## 4. 反例

1. 同一 `game_id` 用开关区分两模式。
2. 为金币场复制一份 common 或改 common 分支。
3. 2-arch 改好友房基线或写 `Gold*` 实现。
4. 金币场差异需求混进好友房完整需求。

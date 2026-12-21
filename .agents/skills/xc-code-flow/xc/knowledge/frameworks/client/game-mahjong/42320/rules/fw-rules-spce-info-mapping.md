<!--
@xc.asset id: fw-rules-spce-info-mapping
@layer: fw
@stage: 1-spec,3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/rules/fw-rules-spce-info-mapping.md
@delta: override
@source: doc/xc_spce_info.json, xtemp/change.yaml, assets/42320/script/config/HangzhouMahjongGameDefine.ts
@purpose: 身份字段与 42320 客户端模板的映射；区分模板变量与固定类名
@consumers: client 1-spec/3-design/4-code
-->

# 身份与模板映射（杭州麻将 42320）

> `xc_spce_info.json` 描述**当前任务**身份；42320 是**客户端模板**。
> 客户端 `{PlayKey}` / 包名取 `game_info.play_key`（缺省才从 `game_key` 推导）。服务端仍用 `game_key`。

## 1. 适用范围

- 接入新 profile / 新任务时确认身份字段。
- 判断 `{PlayKey}` / `{gameId}` / `{series}` 的取值。
- 确认资源包与 `play_key` / `client_res_id` 的对应关系。

## 2. 变量来源与 42320 取值

| 变量 | 来源 | 42320 客户端 |
|---|---|---|
| `template_id` | `project_info.baseline_game_id` | `"42320"` |
| `{PlayKey}` | `game_info.play_key`；缺省则 `game_key` 首字母大写 | 当前 `HangzhouMahjong` |
| `{game_key_lower}` | 同 `{PlayKey}` | 当前 `hangzhoumahjong` |
| `{gameId}` | `game_info.client_res_id` | `42320`（客户端资源号） |
| `{series}` | `game_info.logic_series` | `hzmj` |
| `{game}` | `game_info.logic_game` | 服务端变体名（当前 `hzmj`） |
| `{SERIES}` / `{GAME}` | 服务端协议命名 | 服务端侧使用 |

规则：客户端类名 / 包名 / bundle 跟 `play_key` 与 `client_res_id`；服务端目录 / 规则跟 `game_key` / `logic_game`。`play_mode_id` 只选同一客户端包内的模式分支。

## 3. 当前身份文件

`doc/xc_spce_info.json`（当前工作区快照；会随任务变化，以实际文件为准）：

| 字段 | 当前值 |
|---|---|
| `project_profile` | `game-mahjong` |
| `project_info.baseline_game_id` | `42320` |
| `game_info.game_id` | `42320` |
| `game_info.play_mode_id` | `42332` |
| `game_info.client_res_id` | `42320` |
| `game_info.game_name` | `萧山麻将` |
| `game_info.game_key` | `xiaoshanMahjong` |
| `game_info.play_key` | `HangzhouMahjong` |
| `game_info.logic_series` | `hzmj` |
| `game_info.logic_game` | `hzmj` |

解读：

- `game_id=42320` 是客户端/模块包；`play_mode_id=42332` 是同一包内的萧山模式。
- 客户端类名取 `play_key=HangzhouMahjong`，不要把 `game_key=xiaoshanMahjong` 推成 `XiaoshanMahjong*`。
- 服务端仍用 `game_key` / `logic_game`，不跟 `play_key`。

## 4. 代码常量

| 常量 | 值 | 用途 |
|---|---:|---|
| `GameID` | 42320 | 客户端游戏 ID |
| `ResBundle` | `"42320"` | FGUI / 音效 bundle |
| `PlayKey` | `"HangzhouMahjong"` | 类名 / View 名派生 |

## 5. 落点与步骤

1. **新任务接入**：确认 `project_info.baseline_game_id` 指向 42320；确认 `client_res_id=42320`。
2. **变体任务**：服务端 `game_id` 可变；客户端不改 `GameID` / 类名 / 包名。
3. **新客户端模板**：按 [fw-rules-new-game.md](fw-rules-new-game.md) 方式 B 复制并改 `GameID/ResBundle/PlayKey`。
4. **知识库选择**：`client_template_id` 取 `project_info.baseline_game_id`；目录不存在时停，不回落 10001。

## 6. 真相源

- `doc/xc_spce_info.json`
- `xtemp/change.yaml`
- `assets/42320/script/config/HangzhouMahjongGameDefine.ts`
- `xc/knowledge/frameworks/client/game-mahjong/frameworks.yaml`

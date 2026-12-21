<!--
@xc.asset id: fw-rules-spce-info-mapping
@layer: knowledge
@stage: dd, code
@profile: game-mahjong
@purpose: 模板变量映射规则，所有客户端 3-design / 4-code 模板通过 shared_rules 引用
@consumers: design-detail-client-define-skill, design-detail-client-game-data-skill, design-detail-client-protocol-skill, design-detail-client-cmd-skill, code-client-define-skill, code-client-game-data-skill, code-client-cmd-skill
-->

# 模板变量映射规则

> 所有客户端模板中的 `{变量}` 占位符，统一按本规则从 `xc_spce_info.json` 解析。
> 禁止 Agent 从其他文件推导变量值。

## 变量来源表

| 变量 | 来源字段 | 转换规则 | 示例 |
| --- | --- | --- | --- |
| `{PlayKey}` | `game_info.play_key`；缺省则 `game_info.game_key` | 有 `play_key` 用原值；否则 PascalCase 首字母大写 | `play_key=HangzhouMahjong` → `HangzhouMahjong`；无则 `xueZhan` → `XueZhan` |
| `{game_key_lower}` | 同 `{PlayKey}` | 全小写 | `HangzhouMahjong` → `hangzhoumahjong` |
| `{gameId}` | `game_info.game_id` | 原值 | `42272` |
| `{series}` | `game_info.logic_series` | 原值（小写） | `scmj` |
| `{game}` | `game_info.logic_game` | 原值（小写） | `xzmj` |
| `{SERIES}` | `game_info.logic_series` | 全大写 | `SCMJ` |
| `{GAME}` | `game_info.logic_game` | 全大写 | `XZMJ` |

## 关键禁令

- ⚠️ `{PlayKey}` 是**客户端**类名前缀：先取 `play_key`，没有再从 `game_key` 推导。服务端仍用 `game_key`，禁止用 `PlayKey` 改服务端目录/类名
- `{PlayKey}` **不是** `logic_game`
- `{gameId}` 取 `game_id`，不是目录名或模块名
- `{series}` / `{game}` 取 `logic_series` / `logic_game`，小写原值
- 禁止从 `hld.md`、`spec_*.md`、proto 文件名推导变量
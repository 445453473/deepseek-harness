# Profile 配置入口

统一索引入口：`index.yaml`。实际配置仍写在各玩法自己的 `profile.yaml`，一个玩法一份，避免所有玩法挤在一个文件里。

`xcode_versions.yaml` 是 client、server、local-dev 共用的检出版本，麻将、字牌、活动读同一份。不放进某个玩法的 `profile.yaml`。

| profile | 配置文件 | code_root | 流程 |
| --- | --- | --- | --- |
| game-zipai | `game-zipai/profile.yaml` | `xcodeDev/game/server/Logic/paohuzi_server` | 共享 `references/yaml/flow*.yaml`（client lane 关闭） |
| game-mahjong | `game-mahjong/profile.yaml` | `xcodeDev/game/server/Logic/mahjong_server` | 共享 `references/yaml/flow*.yaml` |

## 迁移去向

- 原 `game-zipai/spec-flow.yaml`、`design-arch-flow.yaml`、`design-detail-flow-server.yaml`、`code-flow-server.yaml` 及 `profile.yaml` 的 `pipeline` / `flows` 段已删除；阶段清单只在各 skill 的 `references/yaml/flow*.yaml`。
- `xc_spce_info.json` 声明本次目标（`project_profile` + `game_id`）和 `spec_info`。各 game_id 的玩法配置在 `profiles/<profile>/games/<game_id>.yaml`。
- `xtemp/change.yaml` 的 `project_info` 是生成副本，不是配置源。
- 阶段 YAML 的 `<...>` 路径变量从 `profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 展开。

## 约束

- `--lane` 缺省 `auto`：命令按 `common.lanes` 解析；显式 `server|client|both` 只能收窄，profile 关闭的 lane 直接报错。
- 只改 `profile.yaml`，不改 `change.yaml`。
- 新增玩法：复制一份 `<profile>/profile.yaml`，在 `index.yaml` 登记。

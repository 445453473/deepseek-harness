# 麻将 XFlow（profile: game-mahjong）

## 状态

- 沿用原麻将流程；`pipeline` / `flows` 走共享 `skills/sdd/**/references/yaml/flow*.yaml`。
- 代码路径、`layout`、`files`、`ai` 在 `profile.yaml`。
- 统一入口索引：`../index.yaml`；迁移去向见 `../README.md`。

## 代码目录

- server：`xcodeDev/game/server/Logic/mahjong_server`
- client：`xcodeDev/game/client`

## 说明

- 麻将没有 profile 级 `pipeline` / `flows` 覆盖，继续使用共享 flow。
- `xc_spce_info.json` 留本次目标 `game_id` 和 `spec_info`；该局玩法配置在 `games/<game_id>.yaml`。`change.yaml` 的 `project_info` 是生成副本。

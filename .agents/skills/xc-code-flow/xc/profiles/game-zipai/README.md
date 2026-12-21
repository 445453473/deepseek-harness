# 字牌 XFlow（profile: game-zipai）

## 状态

- server lane 可用；client lane 关闭（`common.lanes`）。
- 代码目录：`xcodeDev/game/server/Logic/paohuzi_server`。
- 所有 profile 配置都在 `profile.yaml` 的 `common` / `server` / `client` 三段；阶段 YAML 与麻将共用。
- 统一入口索引：`../index.yaml`；迁移去向见 `../README.md`。

## 运行

1. `0-init-env` 生成 `change.yaml`，`project_profile=game-zipai`。
2. `1-spec-clarify` → `2-design-arch` → `3-design-detail --lane server` → `4-code --lane server`。
3. 子 skill 从 `profile.yaml` 展开 `code_root` / `layout` / `files` / `ai`，再替换阶段 YAML 里的 `<...>` 路径变量；flow 读各 skill 的 `references/yaml/flow*.yaml`，lane 由 `common.lanes` 决定。

## 边界

- `src/zi_frame` 只读；`src/game_paohuzi/common_game` 已有文件只读、允许新增；生成目标 `src/game_paohuzi/paohuzi_{game}_server`。
- 玩法规则、配置值、番型表、结算公式只来自 `req` / `contract`，知识库只写框架写法。
- 客户端仓库与知识卡未接入，`common.lanes.client=false`。

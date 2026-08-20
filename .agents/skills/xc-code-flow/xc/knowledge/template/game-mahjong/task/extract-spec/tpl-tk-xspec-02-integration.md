<!--
@xc.asset id: tpl-tk-xspec-02-integration
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: tpl-tk-xspec-02-integration
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 抽取要点：跨端协调（integration）

在 **两端清单已存在** 后生成 `integration.md`。

## 必须遵守

1. 输入：`task_server.md` + `task_client.md` + 双端 design + `hld`（窄读）。
2. **仅**收录跨边界集成任务 `I001…`；不复制模块内任务全文。
3. 跨端 depends 必须带端标签：`Tnnn@server` / `Tnnn@client`。
4. 约定：`.proto` 仅 server lane 修改；client 消费生成物/契约。
5. 推荐顺序 mermaid：`ServerP0 --> ClientP0 --> Integration`（可并行写码，联调串行）。
6. 若 `--lane` 非 both：可写短文件「联调延后（单端 lane）」并保留文件。

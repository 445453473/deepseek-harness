<!--
@xc.asset id: tpl-tk-xspec-01-client
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: tpl-tk-xspec-01-client
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 抽取要点：客户端任务清单（lane=client）

只从 `design_client.md` + `hld.md` + 相关 `spec_*.md` 抽取。**禁止**把服务端实现任务抄进本清单。

## 必须遵守

1. 先读 `rules/client/tpl-tk-rule-03-client-constraints.md`、`rules/tpl-tk-rule-02-weak-model-split.md`（后者双端共用，位于 `rules/` 根目录）。
2. **窄读**：design_client 章节锚点 + hld 协议/字段表；禁止整本服务端 design。
3. **阶段顺序**：协议消费/绑定 → Store/模型 → 主界面 → 行牌交互 → 结算/弹层 → 重连 → 收尾。
4. **depends**：仅本清单内 ID；禁止 `@server`。
5. 细拆同 rules/02；路径必须是客户端工程路径。
6. 交付前 `check_task_md.py --lane client` 通过。

# fan 插件文档

> 插件读法与产物约定；**业务口径只在 KB**，经 `cli.py features --doc fan` 列出路径。知识库根 `xc/knowledge/frameworks/test/game-mahjong/`（下称 KB）。

| 项 | 去哪读（禁止在本文件复述细则） |
| --- | --- |
| 上游 | `feature.yaml` `upstream`：`hld_fan` / `hld_config`；须与 `1-sources/arch.yaml` `fans` 对齐 |
| 需求覆盖 / 数量 / waived / 3-req 抽取分类 | KB `_common/fan/rules/scope.md` + `_common/ladder/req-coverage.md`（§5～§7） |
| 挂阶 / 主维 / 门清 / 抢杠 / 单差分 | KB `_common/ladder/fan-stages.md`；阶清单只在 `ladder-list.md`；大类在 `taxonomy.md` |
| 组合 / 家族 / 关系 / 关系靶 | KB `_common/fan/composition-vocab.md`（`families.md` 为 `kb --write` 生成物） |
| 匹配建议 | `fan-match` / `fan-match --apply`（写回「组合匹配」）；采纳规则见 `scope.md` + `req-coverage` §7.1；**KB 优先**见 `feature.yaml` `kb_first`；有 kb_ref 继承 Index 见 `inherits_kb_index` |
| 新类型约定 | 默认 `kb_first: true`、`new_requires_kb: false`（new 自写 → 全绿 promote）；见 `ladder/new-game-onboarding.md` |
| scenario / settlement | KB `_common/fan/rules/data-schema.md`；样板 `fan/settlement/`（禁止 promote） |
| `fan/index.md` 列 | 用例ID / 模式 / 语义键 / 番型名 / 胡法 / 边界（**无**番型ID；ID 只读 settlement） |
| 胡法段 / 脚本卡 / 断言档 / 回写 | 见 `feature.yaml` capabilities 与 KB `data-schema`；回写只改 `fan/data` 场景 |

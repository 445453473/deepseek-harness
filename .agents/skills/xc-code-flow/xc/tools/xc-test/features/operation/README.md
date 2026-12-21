# operation 插件文档

> 插件读法与产物约定；**业务口径只在 KB**，经 `cli.py features --doc operation` 列出路径。知识库根 `xc/knowledge/frameworks/test/game-mahjong/`（下称 KB）。

| 项 | 去哪读（禁止在本文件复述细则） |
| --- | --- |
| 上游 | `feature.yaml` `upstream`：`1-spec` 吃/碰/杠/过胡相关；须在 `1-sources/spec.yaml` |
| 需求覆盖 / 数量 / waived / 3-req 抽取分类 | KB `_common/operation/rules/scope.md` + `_common/ladder/req-coverage.md`（§5～§7） |
| 挂阶 / 分类 | KB `_common/ladder/operation-stages.md`；阶清单只在 `ladder-list.md`；大类在 `taxonomy.md` |
| 匹配（类似判据） | KB `operation/rules/scope.md`（动作 / 窗口 / 结果）；**KB 优先**见 `feature.yaml` `kb_first: true`、`new_requires_kb: false`（可自写 scenario；全绿 promote） |
| 新类型约定 | 后续插件同样默认 `kb_first: true`、`new_requires_kb: false`（与 FAN 同口径；见 `ladder/new-game-onboarding.md`） |
| scenario / 断言档 / 负向 | KB `_common/operation/rules/data-schema.md`、`scenario.md`、`quality.md`；档位名见 `feature.yaml` |
| 非预期胡窗 / 能力键 | `feature.yaml` `capabilities` + KB `data-schema`；胡型能力 `hu.forms` / `hu.form_rules` |

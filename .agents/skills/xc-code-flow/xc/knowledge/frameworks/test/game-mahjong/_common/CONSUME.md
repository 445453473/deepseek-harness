# 知识库消费面（跨基座 · **附录**）

> 本文件由 `xc-test kb --write` 生成，禁止手改。
> **不是**学习脊柱入口：Agent 先读 `_common/README.md` 脊柱，再用本文做跨基座发现/去重。卡仍分仓 `<base>/<feature>/data`。

## 入口（附录索引）

| 面 | 路径 | 用途 |
| --- | --- | --- |
| operation 去重清单 | `_common/operation/rules/catalog.md` | 同名且同功能才过滤；新卡先查再造 |
| fan 家族目录 | `_common/fan/rules/families.md` | 语义键 × 家族；跨基座选型 |
| 阶梯清单 | `_common/ladder/ladder-list.md` | 各类型阶与依赖（唯一来源） |
| 需求覆盖口径 | `_common/ladder/req-coverage.md` | 3-req 导出/抽取/分类 + 按类型挂阶（非阶段清单） |
| 大类登记 | `_common/ladder/taxonomy.md` | 阶大类 / 小类词表 |
| 类型分类方法 | `_common/ladder/fan-stages.md` | 主维 / 门清分阶 / 单差分 |
| 组合词表 | `_common/<feature>/composition-vocab.md` | 键 / 家族 / 关系靶 |
| 机读目录 | 模块 `1-sources/kb-catalog.json` | 全基座卡 + 挂阶；`sources` / `kb --write` 写出 |

## 规模（生成时快照）

| 项 | 数 |
| --- | ---: |
| 有卡用例 | 92 |
| operation 清单行 | 36 |
| fan 家族 | 17 |
| 游戏基座 | 3 |

## 回写后必做

标准清单：`skills/5-test-rule/7-test-kb-evolve-skill/references/policies/promote-writeback.md`（一事一地；禁止手改本文件）。

1. `cli.py kb --write`（或 `sources` / promote `--apply`）刷新本文件与 catalog/families；
2. `cli.py kb --check`：目录新鲜、全局 kb_id 不冲突、编号合类型标准、Index段齐；
3. 新卡：清单有条目；分节合 data-schema；挂阶只写 `ladder-map` **差分行**（不抄全表）；
4. 读 warn：未挂阶 / 挂阶无卡 / identical 同名同功能 → 禁止再开一张。

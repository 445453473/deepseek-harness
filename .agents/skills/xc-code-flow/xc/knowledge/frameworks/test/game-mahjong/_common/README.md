# 麻将测试知识库公共层（_common）

本目录是麻将测试的公共标准层，不是游戏基座：没有 `test-config.yaml`、`index.md` 或 `data/`，只提供规则与格式。

## 学习脊柱（Agent 只按此序读）

```text
1. 本文件边界 + 本序
2. <base>/<feature>/config.yaml + knowledge.md     # 倍数/条件等业务表
3. <base>/fan/composition.md（或 operation 对等） # 语义键 / 组合
4. <base>/*/data/<kb_id>.md                      # Index段 + 场景体（业务真源）
5. <base>/fan/settlement/<kb_id>.md              # 机读番型ID / 期望结算（仅 fan）
6. <base>/*/ladder-map.md                        # 挂阶差分 / 不启用裁定（非全表库存）
7. 模块 1-sources/kb-catalog.json                 # 穷举联接（机读）
附录：_common/CONSUME.md、families.md（生成物，勿当教材）
```

**一事一地**：`index.md` = 登记 6 列；`ladder-map` = 挂阶/未挂**理由**；`data` = Index段+场景；`settlement` = ID/结算；`knowledge` = 倍数条件；`composition` = 认番组合。
promote 回写标准 → `skills/5-test-rule/7-test-kb-evolve-skill/references/policies/promote-writeback.md`。

## 边界

| 层 | 位置 | 承载 | 禁止 |
| --- | --- | --- | --- |
| 公共标准 | `_common/<feature>/rules/` | 枚举、卡格式、家族词汇、操作 catalog | 具体游戏番型 ID/条件/结算 |
| 游戏知识 | `<base>/<feature>/rules/` + knowledge | 本游差异 | 整份复制 `_common` |
| 游戏案例 | `<base>/<feature>/index.md` + `data/` | 登记 + 场景卡 | 结算机读字段写进 data；他游卡 |

**检出治理**：live = `10001` + `42355` + `42332` + `_common`；禁止 zip 全量覆盖；`ladder-map` 挂阶可空。

## 机读真源

代码只读 `1-sources/feature-rules/<feature>.yaml`（合并结果）与 `docs.*`；`rules.schema.data_sections` / `index_columns` 在 **config.yaml**（人读说明见各 `schema.md`，勿当第二事实源）。阶梯：`ladder/README.md`。

## case_id 对照（fan vs operation）

| feature | 形态 | 例 | 真源 |
| --- | --- | --- | --- |
| **fan** | `{MODE}-FAN-{语义键大写}`（可选 `-SELF\|DISCARD\|ROB` / `-nn`） | `NJ-FAN-PINGHU`、`YN-FAN-MENQING` | `_common/fan/rules/config.yaml` |
| **operation** | 默认 `{MODE}-{CHI\|…}-{nnn}`；本游缺口 `{MODE}-OP-{SEMANTIC}` | `NJ-CHI-001`、`YN-OP-AN-GANG` | `_common/operation/rules/config.yaml` + `data-schema.md` |

卡正文标准：各 feature `rules/data-schema.md`（**Index段** + 场景体）。promote 校验：`ids.kb_id_problem`。
匹配/认番看 **语义键** + `composition.md`；挂阶看 **阶 ID**。对照：`ladder/README.md`。

## 跨基座附录

**`CONSUME.md`**（`kb --write` 生成，禁止手改）= 跨基座发现附录，**不是**与脊柱并行的第二入口。
内含：operation `catalog.md`、fan `families.md`（生成索引）、ladder-list、taxonomy、机读 catalog。卡仍分仓在各 `<base>/`。

## 与验证流程对齐（防偏离）

| 流程面 | 唯一 home | KB 侧对应 |
| --- | --- | --- |
| 失败选招 / 执行 | `core.pipeline.repair`（METHODS） | 用例自修改 `data`/映射；程序类不改 SO、不经 promote |
| promote 回写 | `promote-writeback.md` | 只动 `data` Index段+场景 + 必要 `index` 登记行；禁写 settlement/knowledge/composition/CONSUME |
| 调度 | `05-test-rule.js` | 编译、环境各一次；每波读 `schedule.wave_pool`，`repair`∥`execute` 跨线同波派工（order/OP/FAN 不挡旁路）；全部通过后回写一次。经验写模块 `harness/experience.md`，不写入 KB 卡正文 |
| Agent 读序 | 本文件学习脊柱 | 禁止以 CONSUME/families 为并行根入口 |

## 使用姿势

- 改公共标准：只改 `_common` → `kb --write` → `sources --write`。
- 新游戏：`extends: _common` + 差异 knowledge；选型先读脊柱，再查 catalog/CONSUME 附录，不从 0 重造。
- 新番型：`composition.md` 加行 → `kb --write` 刷新 families；卡写 `data` Index段。
- 新操作：先查 `operation/rules/catalog.md`，同名且同功能才沿用已有卡。
- 回写后：`kb --check`；遵守 promote-writeback，不手改 CONSUME/families。

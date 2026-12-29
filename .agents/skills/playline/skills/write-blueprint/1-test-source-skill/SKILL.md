---
name: 1-test-source-skill
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 1-test-source-skill

runner: `agent` · agent: [`agents/source-locker.md`](agents/source-locker.md)

规则索引：`../test-design-skill/references/rules.md`（本包自含）。

## 解决的问题

change / spec / arch / 知识库 / 阶梯 / format 散落，下游会猜。

## 功能

跑 source adapter，把上游收成锁定副本。下游只读 `1-sources/`，不回读原件。

```bash
py -3 <技能包根>/scripts/xc-test/cli.py sources --module <module> --init   # 无 test-config.yaml 时先起草
py -3 <技能包根>/scripts/xc-test/cli.py sources --module <module>
```

`--init` 写 `blueprint/test/test-config.yaml`（与人读规格同目录；其余 `blueprint/test/` 以 md 为主）。模式轴取值：`none` / `fixed` / `flip`，按 `sources --init` 输出，来源是游戏定义能力声明；推不出 → 报错；基座不支持的模式打印警告，由 Agent 决定是否保留。`test-config.yaml` 只认 `blueprint/test/`；若发现 `blueprint/test-config.yaml`，加载时挪到该路径并告警。

### wildcard神模式确认（硬步骤）

写或改 `cai_shen_modes` 前必须完成；改完后先 `sources`，过机读校验再进 `2-common` / `3-req` / `4-case`。

1. 读 `contract/contract 配置表` 玩法模式键（如 `玩法模式键`）与 `game_def` `capabilities.能力 wildcard 配置能力.modes`（`--init` 打印的 `suggested_modes` / 来源）。
2. `--init` 默认写入建议全集；**禁止**事后静默改成仅 `none`（有 `fixed` 的游戏漏测wildcard神/wildcardpiao）。
3. 要收窄（声明 ⊂ 建议）：先与人对齐，再写 `cai_shen_modes` + 非空 `cai_shen_modes_note`（人确认理由）；无 note → `sources` / 加载 test-config 直接失败。
4. 不测翻wildcard神 = 不把 `flip` 写入 config；`game_def` 未声明的模式写入 → 失败（要测须先改 game_def）。
5. 对照通过后再锁 `1-sources`；模式变更后须重跑设计面依赖模式的需求/用例（如 `cai=require` 的 suite-fixed 阶）。

## 产物

`blueprint/runtime/test/1-sources/`：

| 文件 | 内容 |
| --- | --- |
| `inputs.lock.json` | 全部输入路径 + sha256 |
| `module.yaml` | module、base、人数、模式、启用类型 |
| `spec.yaml` / `arch.yaml` / `kb.yaml` / `assets.yaml` / `format*` | 上游副本 |
| `kb-catalog.json` | 全局知识库卡目录（本基座 + 他基座）；每卡带基座、`kb_path`、挂阶、是否基准例 |
| `ladder.yaml` | 阶梯清单机读（派生自 KB `ladder-list.md` 的**模板冻结**；本游 in/waived 不在本步决定） |
| `taxonomy.yaml` | 大类 / 小类登记 |
| `feature-rules/<type>` | 类型插件口径 |

`inputs.lock` 指纹（KB，与机读同源；改则须重跑 `sources`）：

| 路径 | 用途 |
| --- | --- |
| `_common/ladder/ladder-list.md` | 阶清单 → `ladder.yaml` |
| `_common/ladder/taxonomy.md` | 大类 → `taxonomy.yaml` |
| `_common/ladder/req-coverage.md` | 3-req/4-case 覆盖口径（Agent） |
| `_common/ladder/fan-stages.md` | 类型插件分类方法（Agent） |
| `_common/ladder/operation-stages.md` | 操作分类方法（Agent） |
| `_common/fan/composition-vocab.md` | 组合键 / 家族 / 关系（机读） |

业务怎么挂阶 / 分类：只读上表与 `features --doc`，不在本技能裁剪或复述。

## 禁止

- 禁止写 `blueprint/test/` 人读面。
- 禁止写用例、fixture、期望、结算公式。
- 禁止回写 brief、contract、知识库、run/change.yaml。
- 禁止把凭据写入产物或日志。
- 禁止无 `cai_shen_modes_note` 且未与人对齐时把建议全集收窄（尤其静默改成仅 `none`）；禁止写入 game_def 未声明的模式。

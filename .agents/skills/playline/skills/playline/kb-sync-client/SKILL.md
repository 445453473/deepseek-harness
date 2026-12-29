---
name: kb-sync-client
description: >
  客户端知识库按需维护（无序号，不在流程闸门内）：只整理规范/方法/流程/功能说明，
  不扫代码、不写 code_snapshot、不产生流程硬门。产出 resolved.yaml / manifest.json
  供人工或 Agent 查阅。
  触发：客户端知识库维护 / kb-sync / 知识卡更新 / 人工排查。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# kb-sync-client

**按需执行，不在 blueprint / land-source 流程里。** 任何模块 skill 都不得把它当前置条件。

## 职责边界（强制）

**知识库 = 规范 + 方法 + 流程 + 功能说明 + 编码规范。不是代码仓库，也不是代码索引。**

| 收 | 例子 |
| --- | --- |
| 规范 | `rules/fw-rules-coding.md`（编码总纲）、`rules/fw-rules-eslint.md`、`rules/fw-rules-naming.md`、`rules/fw-rules-cmd.md`、`rules/fw-rules-view-bind.md` |
| 方法 | `rules/fw-rules-new-game.md`、`rules/fw-rules-new-enum.md`、`rules/fw-rules-new-struct.md`、`rules/fw-rules-spce-info-mapping.md` |
| 流程 | `step/fw-step-class-map.md`、`step/fw-step-event.md`、`step/fw-step-protocol.md`、`step/fw-step-view.md` |
| 功能说明 | `fw-client-guide.md`、`config/*`、`data/*`、`fgui/*`、`settlement/*`、`client-delta.md` |
| 判定口径 | 每条规则的适用范围、正例/反例、由哪个闸门执行 |

| 不收 | 处理方式 |
| --- | --- |
| 源码、代码片段抄本 | 需要示例时只给最小正例/反例，并注明「示例不构成实现」；真实实现在代码库 |
| 符号清单 / 文件哈希 / `code_snapshot` | 代码事实由 `tool-client-scope.py scan` → `blueprint/runtime/client_baseline_index.json` 与 land-source 快照提供 |
| 需求编号（原卡 ID） | 只写能力与落点，不写需求编号 |
| 生成物内容（`*_protocol.ts` 等） | 只写「生成物、勿手改、引用方式」；不抄生成内容 |
| 游戏专属符号 | 只放对应 profile 的 `client-delta.md`，不进公共 `rules/*` |

- `capability.yaml` 只登记「能力 → 卡」映射与 `code_action`，**不登记符号存在性**；`delta_code` / `baseline_code` 仅作说明性落点，不是知识库主体。


## 知识库口径

- 只保留 `10001 → <baseline_game_id>` 两层；扩展代码在 `assets/<client_res_id>` 内，扩展内容统一登记到基座层 `<baseline_game_id>/client-delta.md`。
- 逻辑域与基础卡一一对应（当前 27 张：含 `rules/fw-rules-coding.md` 编码规范总纲、`fgui/fw-fgui-mah-control.md` 交互调用目录）；物理卡按需存在；未建卡自动继承父层。
- `rules/fw-rules-*` 等通用规则优先只放根层；只有本层真实改写时才建卡。

## 调用

```text
py -3 <技能包根>/skills/playline/kb-sync-client/scripts/tool-kb-sync-check.py \
    --module-dir run/<module> --mode check
```

| mode | 作用 |
| --- | --- |
| `resolve` | 解析层链与固定域集，生成 `blueprint/runtime/knowledge/{resolved.yaml,manifest.json}` |
| `sync` | 文档层对账：父子能力链、`inherit_review`、`base_drift` |
| `check` | `resolve` + `sync`（默认） |
| `all` | 同上，保留给批处理 |

报告：`blueprint/runtime/knowledge/knowledge_check.md`、`blueprint/runtime/kb_sync_check.md`。

## 执行

1. 读 `run/change.yaml`：`game_info.game_id` / `client_res_id` / `play_key` / `game_key` / `project_profile`；`project_info.knowledge_root_path` / `baseline_game_id`。缺 `knowledge_root_path` 即停（该模块没有知识库，属正常情况）。
2. `--mode check`。非 0 时 Read `knowledge_check.md` / `kb_sync_check.md`，只改报告点名的卡。
   - `inherit_review`：复核子能力是否仍符合父能力；确认后 `tool-common-kb-sync.py accept --all`，再复跑。
   - `base_drift`：父层能力已变，先改子层 `capability.yaml` / 增量卡，禁止用 `accept --all` 盖章。
3. 人工核对内容质量：卡内是否只写规范/方法/流程/功能说明/编码规范；是否混入需求编号、源码抄本或代码快照；新增编码规则是否标了执行闸门。
4. 需要给设计/写码 Agent 参考时，Read `resolved.yaml` 或 `manifest.json` 的 `domains[]` 取路径；**不要**把整份 `read_order` 全量塞进 prompt。

## 与流程的关系

- **谁在用知识库**：见 `references/knowledge-usage-client.md`。blueprint 各步的知识卡在 `lookup_paths`，按题检索；land-source 写码步骤把编码规则卡放进 `input_files`，不注入功能说明/流程全量。
- blueprint、land-source、accept-build 都不跑知识库同步，也不把知识库维护放进闸门。本 skill 只在人工单独调用时使用。

## 硬卡

- 禁止把知识库做成代码镜像：不写符号清单、不写文件哈希、不写“某符号当前是否存在”。
- **10001 卡只写框架/通用符号**：`tool-client-skill-generic-check.py` 会把 `10001/**/*.md` 里的所有 identifier 当 allowlist 放行；写入游戏专属符号会连带放行 skill 里的同名定制。游戏实例放 `<baseline_game_id>/client-delta.md` 或对应层卡。
- 禁止手改 `blueprint/runtime/knowledge/*` 派生文件；只改知识库源卡。
- 禁止在公共 skill 写游戏专属 ID/符号。
- 本 skill 不改 `brief/`、`contract/`、`blueprint/client/M-client-*.md`、client 代码。

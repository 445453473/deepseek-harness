---
name: contract-skill
description: 串联 contract：分流、骨架、其他模块与 proto（顺序，先 other 后 proto）。不生成槽位、名册或绑定。用于 contract、技术架构设计。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# contract-skill

**边界**：contract 只产服务端 HLD / proto / 契约；客户端只做 scaffold 与 define 映射，不产客户端实现。

开工先跑 `py -3 <技能包根>/scripts/common/tool-common-preflight.py --module <module> --stage contract --tools-only`；非 0 即停。

**开工先跑归属**：`py -3 <技能包根>/scripts/common/tool-common-code-ownership.py --module-dir run/<module> --stage contract`。后续 flow / define / config / fan 一律读 `contract/runtime/code_ownership.yaml`：`readonly` 只允许复用，`writable` 才落实现；`series_state` 也必须以它为准。

读 `references/yaml/flow.yaml` 的 `phases[]`（profile 只提供 `lanes` 与路径）：`mode` 与 `runner` 严格按该 phase 的配置，严禁自造；未写则停止。各 `runner` 怎么执行见下文「Runner 执行」。失败时记录卡点，依赖失败结果的步骤阻塞，已有输入可独立执行的同阶段检查继续；最终汇总并判失败，不进详设。

每个 phase 只读该条 `skill_md` 展开后的完整路径。`skill_md` 相对技能包根，必须先展开成 `<技能包根>/skills/freeze-contract/<skill>/SKILL.md` 再 Read。本目录 `references/yaml/` 只读 `flow.yaml`。禁止按 phase 序号猜 `phase1.yaml`、`phase2.yaml`，禁止到 `contract-skill/references/yaml/` 查找子技能配置。

| phase | 只读这一份 SKILL.md |
| --- | --- |
| `1-contract-registry-skill` | `<技能包根>/skills/freeze-contract/1-contract-registry-skill/SKILL.md` |
| `freeze-contract-scaffold-skill` | `<技能包根>/skills/freeze-contract/freeze-contract-scaffold-skill/SKILL.md` |
| `3-contract-other-module-skill` | `<技能包根>/skills/freeze-contract/3-contract-other-module-skill/SKILL.md` |
| `4-contract-proto-skill` | `<技能包根>/skills/freeze-contract/4-contract-proto-skill/SKILL.md` |
| `5-contract-gate-skill` | `<技能包根>/skills/freeze-contract/5-contract-gate-skill/SKILL.md` |

## 调用

```text
contract-skill
```

本 flow 读取 `references/yaml/flow.yaml`。阶段 YAML 的 `<...>` 路径变量从 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 展开。

--module 只读 run/change.yaml.game_info.game_id。

`runner: main`（本 flow 全部 phase）：**强制计时**——开跑前 `py -3 <技能包根>/scripts/common/tool-common-pipeline-timer.py start --module <module> --stage 2 [--reset]`。每个 phase 开始跑 `start --stage 2 --step <子 skill 名>`。前四步结束后即可 `end --step`。`5-contract-gate-skill` 必须等 `phase-gate` 为 pass 才能 `end --step`；未通过时计时保持打开。阶段 `end --stage 2` 放在该步结束之后。步骤耗时落 `runtime/step_timings.md`。同名步骤已结束再 start 只留最新一次；还在计时再 start 保留第一次开始。

收尾统一 BOM（PowerShell 5.1 读 .md 不乱码）：
`py -3 <技能包根>/scripts/common/tool-common-utf8-bom.py --root run/<module>
py -3 <技能包根>/scripts/common/tool-common-check-md-encoding.py --root run/<module>`

收尾返工报告（必须把结论贴给用户）：
`py -3 <技能包根>/scripts/common/tool-common-rework-report.py --module <module> --stage 2`

计时结束后补采本轮统计：`py -3 <技能包根>/scripts/common/tool-common-perf-stats.py --module <module> --stage 2 --run-id <run_id> --label <run_id> --result <success|failed>`；`run_id` 取 `runtime/stage_runs/contract.start.json`。

禁止启动 `run_design_arch.py`，由当前会话执行。本 flow 全部 phase 由当前会话按 `runner: main` 执行。

## Runner 执行（强制）

- 严格按 `flow.yaml` 的 `runner`：`main` 由当前会话顺序执行 phase。子技能 SKILL 写了派几只，就按那个派：other 的 `modules[]` 各是一只，proto 的分批写在同一只 proto-architect 里。由当前会话直接派叶子，禁止另开外部进程或可视化窗口。
- 并行不可用时停止并报告，禁止串行代跑。
- 派子 Agent 时不要只传 DSH 的 `provider/model` 字符串。DSH 要求 `provider` 和 `model` 成对出现；flow.yaml 没写这对值时，两个都不传，沿用当前会话模型。开工先跑 `py -3 <技能包根>/scripts/common/tool-common-flow-phase.py check --flow <技能包根>/skills/freeze-contract/contract-skill/references/yaml/flow.yaml`，非 0 即停。这项检查只核对 phase 字段，不读取工作区和技能包以外的目录。402、限流不是换模型的理由。

## 禁止

调度器不读 publish / rules / input 正文。
每一步只读当前 phase 在上表列出的那一份 `SKILL.md`，禁止预读后续 SKILL，禁止递归盘点技能包或工作区，禁止猜 `phaseN.yaml`。
知识库只在工作区内容包 `<工作区>/packs/<project_profile>/`。派子步骤时把 yaml 里的 `knowledge/` 展开成该完整路径，只让主 Agent 或子 Agent 到工作区 `packs/<project_profile>/` 查找知识库。完整路径必须落在工作区 `packs/<project_profile>/`，禁止写成 `knowledge/` 相对路径。Read 失败先核对自己拼的路径，禁止改猜目录。
闸门脚本失败或崩溃时只回派对应子 Agent，禁止主 Agent 打开、调试或修改技能包脚本。回派必须新派干净子会话，禁止对旧会话 `send_message` 续聊。
协议步先跑 hint，读完后下一步必须写 `runtime/relink_fields.yaml`。hint 必带字段表为空是预期。yaml 未落盘前禁止开号、禁止读校验脚本源码、禁止递归扫盘。
other-module / proto / 分析分片派出后结束本轮，等子 Agent 完成通知。禁止 `send_message` 续聊，禁止轮询产物目录。累计 20 分钟对应 `output` 仍不存在时，只核对该文件并按对应子技能新派 1 次。产物已存在但子 Agent 仍未返回时，中断并保留已落盘文件，由主流程继续闸门。

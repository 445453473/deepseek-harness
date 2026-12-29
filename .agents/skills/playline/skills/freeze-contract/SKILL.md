---
name: freeze-contract
user-invocable: true
description: "freeze-contract：生成双端公共契约。闸门：phase 必须为 checked。"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


## 调用

```text
freeze-contract --module <module> [--profile <profile>]
```

`--module` 缺省读 `run/change.yaml.game_info.game_id`。
`--profile` 缺省读 `run/change.yaml.project_profile`。

## 执行

0. 记开始时间：`Get-Date -Format "yyyy-MM-dd HH:mm:ss"`
1. 闸门：`py -3 <技能包根>/scripts/common/tool-common-check-phase.py brief_locked`（非 0 则停在 contract，原样报告闸门输出。禁止重跑上一阶段，禁止修改前面流程已经落下的全部产物）
   （**阻断、不回退 phase**）：
2. 运行开始：`py -3 <技能包根>/scripts/common/tool-common-stage-run.py start --stage contract --module-dir run/<module>`；再 `py -3 <技能包根>/scripts/common/tool-common-code-ownership.py --module-dir run/<module> --stage contract`（生成动态代码归属/修复上限）；再 `py -3 <技能包根>/scripts/common/tool-common-run-manifest.py create --module-dir run/<module> --stage contract`；再读取 `skills/freeze-contract/contract-skill/SKILL.md` 并执行，透传参数。每个 phase 只读 `flow.yaml` 里该条 `skill_md` 展开后的 `<技能包根>/skills/freeze-contract/<skill>/SKILL.md`。禁止按序号猜 `phase1.yaml`。严格按 skill 步骤调用执行，直到成功
3. 收口：先跑 `py -3 <技能包根>/scripts/common/tool-common-phase-gate.py --module <module> --stage contract --set-phase --clear-stale`。非 pass 不得 `stage-run mark`，不得结束阶段计时；只修 `runtime/phase_gate/contract.json` 里未通过的检查。`proto-stage-gate` 与 `define-gate` 只修对应报告，不重开分析分片。pass 之后才写运行记录 `py -3 <技能包根>/scripts/common/tool-common-stage-run.py mark --stage contract --module-dir run/<module>`，并打印一行 `⏱ 总耗时 <起 → 止>`。`summary` 前对 `contract/runtime/routes.yaml`、`contract/runtime/truth_index.yaml`、`contract/runtime/analysis/findings.json`、`contract/protocol/*.proto`、`hld_*.md` 逐项 `py -3 <技能包根>/scripts/common/tool-common-run-manifest.py link --module-dir run/<module> --stage contract --artifact <相对路径>`；最后 `py -3 <技能包根>/scripts/common/tool-common-run-manifest.py summary --module-dir run/<module> --stage contract`

## 约束

- 不改 brief 已落下的任何产物，包括阶段稿、runtime、json 和 md。不写单端业务实现（profile 明确允许的骨架/协议路径除外）
- 不硬编码 profile 章节；**禁止**把「从零写 `.proto` / 手搓空工程」留给 后续阶段
- 输入边界：各步只读本步 `references/yaml/*.yaml` 的 `input_files` + 本模块产物；不读客户端知识、兄弟玩法、历史产物
- 第 1 步只按该 skill 写出的命令执行。不要盘点技能目录，不要根据旧的失败记录判断缺文件
- 每一步只读当前子 skill。禁止预读后续 SKILL，禁止 `Get-ChildItem -Recurse` 扫技能包或工作区
- 知识库只在工作区内容包 `<工作区>/packs/<project_profile>/`。展开 yaml 路径时写成完整路径，只到工作区 `packs/<project_profile>/` 查找知识库
- 知识库完整路径必须落在工作区 `packs/<project_profile>/`。禁止写成 `knowledge/` 相对路径。Read 失败先核对自己拼的路径，禁止改猜目录
- 闸门脚本失败或崩溃时只回派对应子步骤，禁止主 Agent 打开、调试或修改技能包脚本。回派必须新派干净子会话，禁止对旧会话 `send_message` 续聊
- 协议步先跑 hint，读完后下一步必须写 `runtime/relink_fields.yaml`。hint 必带字段表为空是预期。yaml 未落盘前禁止开号、禁止读校验脚本源码、禁止递归扫盘
- 子 Agent 派出后结束本轮，等子 Agent 完成通知；wave1 的 config / flow / fan 并行，谁先完成不改变等待方式。禁止 `send_message` 续聊，禁止轮询产物目录。累计 20 分钟对应产物仍不存在时，只核对该文件并按该子技能新派 1 次。产物已存在但子 Agent 仍未返回时，中断并保留已落盘文件，由主流程继续闸门
- 冲突登记：需求矛盾 / 跨端不一致记在本阶段分析结论里，状态用 blocked。不计 contract P0，但未裁定不得放行，`semantic_review` 未放行不得写 phase（收口阻断）。不另写开放项账给详设
- 完整性按本阶段范围判定；开放项只登记，不降级

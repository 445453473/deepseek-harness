---
name: 1-contract-registry-skill
description: 概要第一步分流与准备：基线扫描、代码归属，按原卡登记 config/flow/fan/define/proto 分流与排除依据。只读账本，不改需求。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 1-contract-registry-skill

读交付的编号原卡，完成基线扫描、代码归属与原卡分流。**不生成槽位、名册或绑定**。

本步文件是封闭的：只执行下面写出的命令，只读 `references/yaml/routes.yaml` 列出的输入。不要扫描本技能目录，不要核对本步以外的脚本或 yaml。目录里没有别的文件，不是缺件，直接按下面的步骤做。上一轮失败记录如果把本步说成缺脚本或缺配置，那是过时结论，不要复读，不要为此停步。

> `<profile>` 取 `req/xc_spce_info.json` 的 `project_profile`；须与 `run/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。

## 执行

配置只有 `references/yaml/routes.yaml` 这一份。本技能下没有按 profile 分的配置目录。

1. **基线扫描（强制）**：

```bash
py -3 <技能包根>/skills/freeze-contract/1-contract-registry-skill/scripts/tool-da-baseline-scan.py \
  --code-root <code_root> --series <series> --game <game> \
  --out run/<module>/contract/runtime/baseline_scan.md
```

1.1 **基线能力清单（强制）**：

```bash
py -3 <技能包根>/scripts/common/tool-common-baseline-scan.py \
  --module <module> --out run/<module>/contract/runtime/baseline_manifest.yaml
```

2. **代码归属（强制，脚手架拷贝之前）**：

本步在第 2 步拷贝代码之前写定 `series_state`。只看系列目录里有没有别的 `*_server`：没有就是系列首个玩法（`new`，系列公共层可写）；有就是子游戏（`existing`，系列只读）。脚手架模板 proto 里有 `message` 不算已有系列。blueprint / land-source 沿用这份，禁止按拷贝后的文件重判。

```bash
py -3 <技能包根>/scripts/common/tool-common-code-ownership.py \
  --module-dir run/<module> --stage contract
```

3. **写分流表** `contract/runtime/routes.yaml`：只打开 `references/yaml/routes.yaml`，按其中 `input_files` 读取。知识库路径里的尖括号替换成 `run/change.yaml` 的 `project_profile`，再把 `knowledge/` 展开成 `<工作区>/packs/<project_profile>/` 完整路径；`run/` 相对会话工作区展开；`stages/**/*.md` 展开成实际文件后逐份 Read。只到工作区 `packs/<project_profile>/` 查找知识库。列出的输入缺失才停。逐张已交付编号原卡登记 `modules`（可多个：config / flow / fan / define / proto）和 `evidence`；`evidence` 必须以该卡所在 stage 文件名开头，格式 `ST-00N-阶段名.md …`。不承接的写 `excluded`，未决写 `pending`。分流由 Agent 判断，脚本不按关键词改判。读完 stage 后立刻写 `routes.yaml`，禁止先盘点技能目录、禁止把原卡 dump 到临时文件、禁止预读后续子 skill。

4. **分流检查（非 0 即本步未完成）**：

```bash
py -3 <技能包根>/skills/freeze-contract/1-contract-registry-skill/scripts/tool-da-check-routes.py \
  --module-dir run/<module> \
  --routes run/<module>/contract/runtime/routes.yaml \
  --modules config,flow,fan,define,proto
```

5. 全部核对通过后，在 `/playline` 中调用 `tool-common-flow-log.py emit`，填写 `stage=contract`、`lane=shared`、`skill=1-contract-registry-skill`，结论及逐项事实和证据路径。完成后打印：`✅ 分流已完成`。

## 输出

- `contract/runtime/baseline_scan.md`
- `contract/runtime/baseline_manifest.yaml`
- `contract/runtime/code_ownership.yaml`
- `contract/runtime/routes.yaml`

## 禁止

- 禁止读需求原文；只读 brief 交付的编号原卡。
- 禁止生成槽位、名册、绑定或协议；这些由后续概要直接写入 HLD。
- 禁止脚本按关键词决定分流或复用；脚本只校验已声明结果与覆盖。
- 禁止把本步做成文件盘点。未在上面命令和 `routes.yaml` 的 `input_files` 里出现的路径，不存在也继续。
- 只到工作区 `packs/<project_profile>/` 查找知识库。知识库路径必须展开成技能包完整路径。
- 禁止 `Get-ChildItem -Recurse`、禁止 Glob 技能包或工作区、禁止 Read 校验脚本源码、禁止预读 scaffold / other-module / proto / gate 的 SKILL。

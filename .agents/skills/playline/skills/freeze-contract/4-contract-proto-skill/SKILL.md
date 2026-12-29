---
name: 4-contract-proto-skill
description: >
  读 packs/<profile>/stage-yaml/<本skill目录名>/proto.yaml，基于账本和 HLD 生成协议，
  按 proto.yaml output 落盘。用于 contract 第 4 步、协议合并、生成 proto。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# contract-proto-skill

先写 `relink_fields.yaml` → 开号 → emit 两份窗空壳 → 补冻结表 → `check-relink --ir-only` → 派 1 个子 Agent 分批写 → 闸门 → sync → validate。
前置：骨架已搭好；`hld_config` / `hld_flow` / `hld_fan` / `hld_define` 已齐。禁止 `mark_phase`。

## 调用

```text
contract-proto-skill --module <module> [--profile <profile>]
```

--module 缺省读 run/change.yaml.game_info.game_id。
--profile 缺省读 run/change.yaml.project_profile。
--series 读 run/change.yaml.game_info.logic_series。
--game 读 run/change.yaml.game_info.logic_game。
--code-root 由 `packs/<profile>/stage-yaml/<本skill目录名>/proto.yaml` 的 `code_root` 展开；`<code_root>` 取 profile 的服务端代码根，`run/change.yaml.project_info.server_code_root` 非空时覆盖。

> `<profile>` 取 `req/xc_spce_info.json` 的 `project_profile`；须与 `run/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `packs/<profile>/stage-yaml/<本skill目录名>/proto.yaml`。

## 执行

> 检查清单唯一源：`references/yaml/gate.yaml`；下文单跑命令只用于排障，正式收口以 group + 聚合闸门为准。

0. **基础概要即输入**：不再生成槽位/名册。先跑 hint 生成 `runtime/relink_fields_hint.md`，Read 该 hint 后，下一步必须写 `runtime/relink_fields.yaml`（`base` + `state_stage` + `one_off` + `parent_covers`）。本步不依赖 `xyid_window.md` / `hld_proto.md`，禁止在本步跑 `check-relink`。hint 的「各阶段必带字段」为空是预期，不是缺依据；按注入的协议知识卡与 `hld_flow.md` 补全后立刻落盘，禁止把空表当完整依据，也禁止为填空表去反推校验器。Relink 落哪一层、几只，认注入的协议知识卡，不在本步另定。系列未定型时 Relink 在系列 proto，③ 不建 Relink。系列已定型时，玩法层若有增量才恰好一只，不拆 `RelinkOn<阶段>`。父协议由上面的 hint 按系列归属选好，消息名和全部字段在 hint 的「父 Relink 字段」。不得把脚手架 Relink 当父层已有。父层非 Idle Relink 写入 `parent_covers`，每只至少一项 `{stage, message, fields}`，`fields` 照该节全量写入。整只嵌入或逐字段覆盖仍按知识卡。该节为空时，再按系列 common proto；其中没有非 Idle 的 Relink，或该 Relink 号不在 `relink_begin`，改用框架 `lml_protocol.proto`，禁止改读 `game_simple`。整只嵌入另写 `field`（类型就是这只父消息）；逐字段覆盖不写 `field`，父字段名逐个出现在本层消息上。每个流程阶段至少一项。缺父消息、缺阶段、缺字段即停，再进入 step 4.1。
   - 本步只允许 Read：hint、`hld_flow.md`、`code_ownership.yaml`、注入的协议知识卡、hint 点名的那一只父协议。父协议字段以 hint「父 Relink 字段」为准，禁止再通读父协议全文。
   - `relink_fields.yaml` 未落盘前，禁止开号、禁止 emit、禁止进入后续步骤，禁止长时间继续搜索。
   - 禁止 Read / Get-Content / Select-String 任何 `tool-da-*.py`、`test_tool_da_*.py` 或其它校验脚本源码。
   - 禁止 `Get-ChildItem -Recurse`、禁止 Glob 技能包或工作区、禁止读客户端 `.ts` 协议、禁止读兄弟玩法 proto。

```bash
py -3 <技能包根>/skills/freeze-contract/1-contract-registry-skill/scripts/tool-da-relink-fields-hint.py \
  --module-dir run/<module>
```

0.5 **存量对齐（强制）**：

- **系列归属只认第一步** `contract/runtime/code_ownership.yaml` 的 `series_state`。禁止用「目录里已有 message」或 Relink 是否落在 `relink_begin` 改判。`new` 写系列 proto；`existing` 系列 proto 只读，只写 `<game>_protocol.proto`。消息落 ①②③ 哪一层认注入的协议知识卡。Relink 号仍抄开号窗，那是编号，不是归属。
- **只有整个系列/common 协议缺失或仍为 `game_simple` 零差脚手架**：才把模板复制为候选 seed / 生成系列 proto，并只做新增；同步系列文件时给 sync 加 `--allow-series-overwrite`。
- 禁止读外部仓库 proto；同名消息/字段只增不削，禁止另造平行消息；helper 命名 `*Item`/`*Record`，禁止 `Msg` 前缀且无 MSGID 的 helper；既有 helper 禁止改名。
1. **开号**（禁止读脚本源码；产出 `runtime/xyid_window.md`，缺此文件不准派写）。`runtime/relink_fields.yaml` 未落盘不准开号。全量重跑前先移走 `code_root` 里本玩法上一轮 sync 的旧 proto；否则普通号接着旧号，validate 报 `RELINK_XYID_BAND`：
   ```bash
   py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-compute-proto-xyid.py \
     --module-dir run/<module>/contract \
     --code-root <code_root> \
     --series <logic_series> --game <logic_game>
   ```
2. **emit 两份窗空壳**（玩法 + 系列 `FIRST`/`LAST`；禁止读脚本源码）：
   ```bash
py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-emit-proto-shell.py \
  --module-dir run/<module>/contract \
  --series <logic_series> --game <logic_game> --play-only \
  --code-root <code_root>
   ```
3. 按 `packs/<profile>/stage-yaml/<本skill目录名>/proto.yaml` 展开成完整路径再注入：替换 `<module>` / `<series>` / `<game>` / `<profile>`（YAML 里的 `<...>` 代码路径变量从 `packs/<profile>/profile.yaml` 的 `code_root` / `layout` / `files` / `ai` 取）；`knowledge/` → `<工作区>/packs/<project_profile>/`；`run/` / `req/` 相对会话工作区展开；`publish` / `rules` 以本 skill 根展开；`output` → `run/<module>/contract/`；`code_root` 相对工作区展开。`stages/**/*.md` 不得整表注入，先跑 `py -3 <技能包根>/skills/freeze-contract/3-contract-other-module-skill/scripts/tool-da-list-route-stages.py --module-dir run/<module> --type proto`，只注入打印出的完整路径；脚本非 0 即停，禁止回落全部 `ST-*.md`。禁止给相对路径。只到工作区 `packs/<project_profile>/` 查找知识库。完整路径必须落在工作区 `packs/<project_profile>/`，禁止写成 `knowledge/` 相对路径。Read 失败先核对自己拼的路径，禁止改猜目录。已列 input 缺了就停。
4. **Relink 先算后写**（禁止交给子 Agent 现想）：按注入知识卡从 `hld_flow.md` 核算只数与本阶段 `Rec`，按阶段序在 `hld_proto.md` 冻结表补 Relink 行（`frozen` / ② 或 ③ / `state` / 非空 `fields`）。缺行不准派写。
4.1 **Relink 对账**（开号与 relink 行落盘后）：

```bash
py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-relink.py \
  --module-dir run/<module>/contract --ir-only \
    --parent-proto <父协议>
```

非 0 时按本命令打印的缺口改 `relink_fields.yaml` 或冻结表，再跑同一条。退出码为 0 后再进第 5 步。`--parent-proto` 与聚合闸门解析到的必须是同一只父文件，可重复传入。第 5 步派出前必须把 `relink_fields.yaml` 改完；子 Agent 运行期间禁止再改这份 yaml。
5. **按本平台派 1 个子 Agent**：prompt 填 `agents/proto-architect.md`（只注入路径），末贴其收尾硬卡。名单以 `hld_proto.md` 冻结表为权威；无冻结表时按原卡、`hld_flow` 与 `xyid_window` 命名。分批补进窗空壳在这只内部做完，最后写 `hld_proto.md`。同时只允许 1 只在跑；20 分钟重派或闸门失败回派时，先中断旧会话再新派。禁止一次写出整份系列 proto。派出后结束本轮，等子 Agent 完成通知。禁止 `send_message` 续聊。子 Agent 运行期间禁止改 `relink_fields.yaml`。累计等待满 20 分钟时，只核对该条 output 完整路径：仍不存在则 `interrupt_agent`，再按同一套模板和收尾硬卡新派 1 次；已存在但子 Agent 仍未返回，则 `interrupt_agent`，保留已落盘文件，由主流程验文件并跑闸门。
   - 注入 `series_state`：只抄 `code_ownership.yaml`。`existing` → `series_proto_path` 指向 `code_root` 现网系列 proto（**只读**），子 Agent 只写 `play_proto_path`；`new` → 两份都在 `contract/protocol/` 可写。禁止按 proto 里有没有 message 改这份。分层认协议知识卡。
6. 逐个验 yaml `output`：`series_state=existing` 只验 `hld_proto.md` + `protocol/<game>_protocol.proto`，系列 proto 只读 `code_root`、不写不验；`series_state=new` 才验三条完整路径。存在、非空、无占位。一条命令只验一个文件，禁止 `dir` / `ls`、禁止 `&` 连写。子 Agent 的 ✅ / 回包不算完成。缺文件/空：立刻新派 1 次，必须同时注入【输入】路径块 + 收尾硬卡。已齐则 sync → validate。第二次仍不齐 = 禁止再派；主 Agent 按同一套已展开路径、按同一套 rules 分片落盘一次（兜底）。兜底也禁止一次整份系列 proto。兜底后仍不齐才停手。未失败禁止代写。闸门失败回派时必须新派一只干净子会话，只注入路径、收尾硬卡和失败报告路径；禁止对旧会话 `send_message` 续聊。
> 统一入口：本段闸门用一条命令按清单顺序跑（单查仍可用 `--check <name>`）。跑之前若还没有系列基线，先执行 6.5 的 `--action freeze`。系列已有的 ② 消息留在系列 proto，靠基线放行，不复制进玩法 proto。
>
> ```bash
> py -3 <技能包根>/scripts/common/tool-common-stage-gate.py \
>   --manifest skills/freeze-contract/4-contract-proto-skill/references/yaml/gate.yaml --group proto --module-dir run/<module> --code-root <code_root> --series <logic_series> --game <logic_game>
> ```
>
> relink 项必须带上 `code_root` 与 `series`。检查器按 `code_ownership.yaml` 的 `series_state` 解析父协议：`new` 使用基类，`existing` 优先使用已有系列；与 step 4.1 的 `--parent-proto` 同一只。单条 Relink 没读到父协议不得通过。
6.1.3 **承载闸门**（变体提交的提交消息与字段必须落在 hld_proto）：
   ```bash
   py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-slot-capacity.py \
       --module-dir run/<module>/contract
   ```
   非 0 ⇒ 本步未完成。只按 `runtime/slot_capacity_check.md` 修 `hld_proto.md` 的变体提交表。

6.1.4 **IR ↔ proto 对账闸门**（②/③ 全量：Relink 双向严格，普通消息 IR ⊆ proto）：   ```bash
   py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-ir-proto.py \
       --module-dir run/<module>/contract
   ```
   非 0 ⇒ 本步未完成。只按 `runtime/ir_proto_check.md` 补 proto 或补/收 IR，禁止只改一侧。

6.1.6 **消息来源闸门**（检查 HLD 原卡承接、冻结消息及来源依据）：

```bash
py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-message-source.py \
    --module-dir run/<module>/contract
```

非 0 ⇒ 本步未完成。按 `runtime/message_source_check.md` 修正 `hld_proto.md` 后重跑。

6.1.5 **① 枚举表闸门**（有 ① 枚举字段必过；缺行 / 缺常量即非 0）：

```bash
py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-proto-enums.py \
    --module-dir run/<module>
```

非 0 ⇒ 本步未完成。只按 `runtime/proto_enum_check.md` 补 `hld_proto.md` 的「① 通知 / 失败码枚举表」，禁止改冻结枚举值。

6.2 **Relink 闸门**（禁止读脚本源码；缺只数 / 顺序 / 必嵌字段 / 漏父消息一律非 0）。单跑也要带父协议，与聚合闸门同一只：
   ```bash
   py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-relink.py \
       --module-dir run/<module>/contract \
       --code-root <code_root> --series <logic_series> \
       --parent-proto <父协议>
   ```
   非 0 ⇒ 本步未完成。只按 `runtime/relink_check.md` 修 Relink 行、`parent_covers` 与 proto。漏一条父消息、漏一个字段、嵌错类型都要改到报错消失，禁止只改报告。
6.1.2 **焊环步骤闸门**（按家族 `step_chain` 声明的 hub/终点/入口/衔接 + 结构事实）：
   ```bash
   py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-step-chain.py \
       --module-dir run/<module>/contract
   ```
   非 0 ⇒ 本步未完成。只按 `runtime/step_chain_check.md` 修 `hld_flow.md`。

6.3 **系列共享保留闸门**（合回实际工程前必跑 `--strict`；本仓脚手架跑不带 ref）：
   ```bash
   py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-series-shared.py \
       --module-dir run/<module>/contract \
       --ref-root <实际工程 src> [--strict]
   ```
   `--strict` 缺 `--ref-root` 直接失败（共享层不得跳过）；非 strict 才允许 SKIP 写 `runtime/series_shared_check.md`。缺失只数写报告；同名缺失必须补，改名缺失先定映射再 sync。

> 顺序硬卡：`check-relink` / `check-proto-roster` / `validate` 只在 proto 落盘后跑；proto 未写时 `check-relink` 输出 SKIP（不算失败）。禁止在 emit 之前拿这些闸门当缺口清单。
6.5 **增量主体保护（默认必跑）**：只要 `code_root` 已有本系列 proto，或 `run/change.yaml` 的 `variant` / `base_module` 非空，或本轮临时基线 `run/stable/<series>/<module>/proto_baseline.json` 已存在，就必须过本闸门；都无才 SKIP。归档里的旧 `proto_baseline.json` 不算。
   - **硬卡**：写 proto 之前先 `--action freeze`（无基线时 `--action check` 会自动从 `code_root` 现存系列 proto 冻结一次），写完必须 `--action check --gate`；两种顺序缺一即本步未完成。
   - 基线每次从 `code_root` 现存系列 proto 重新冻结到 `run/stable/<series>/<module>/proto_baseline.json`，覆盖上一份。不归档、不读 `stable/series/<series>/proto_baseline.json`。豁免清单仍可归档。旧位置 `contract/runtime/proto_baseline.json` 仅在本轮 staging 还没有时兼容读取。
   - 写 proto 之前先冻结（已有基线也覆盖）：
     ```bash
     py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-proto-baseline.py \
       --module-dir run/<module>/contract \
       --code-root <code_root> --series <logic_series> --action freeze
     ```
   - 同步前校验候选 proto 只增不削（含结算 / 配置 / 流水袋字段；改名字按删除计）：
     ```bash
     py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-check-proto-baseline.py \
       --module-dir run/<module>/contract \
       --code-root <code_root> --series <logic_series> --action check --gate
     ```
   - 删除消息/枚举/字段必须写入豁免清单 `allow_remove`，并在变更单记录；非 0 停手，不得进入 sync。禁止用「重造整份 proto」绕过。豁免位置与基线同源：优先 `stable/series/<series>/proto_baseline_waiver.yaml`（归档），次选 `run/stable/<series>/<module>/proto_baseline_waiver.yaml`（归档可带走），旧位 `contract/runtime/proto_baseline_waiver.yaml` 仅兼容。

7. **sync**（禁止读脚本源码）：
   ```bash
   py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-sync-proto-to-code-root.py \
     --module-dir run/<module>/contract \
     --code-root <code_root> \
     --series <logic_series> --game <logic_game>
   ```
   > 已有实现系列不生成/复制 `<series>_protocol.proto`；sync 默认跳过已存在的系列文件。新建系列 / 脚手架确需同步系列文件时加 `--allow-series-overwrite`。
8. **validate**（非 0 ⇒ 本步未完成）：
   ```bash
   py -3 <技能包根>/skills/freeze-contract/4-contract-proto-skill/scripts/tool-da-validate-proto-artifacts.py \
     --module-dir run/<module>/contract \
     --code-root <code_root> \
     --series <logic_series> --game <logic_game>
   ```

9. **协议收口**：`--group proto` 通过后必须 `sync` + `validate`；contract 聚合闸门已含 `proto-validate` / `proto-sync-check`（只读比对 code_root 与 contract），不一致不得收口。

完成后在 `/playline` 中调用 `tool-common-flow-log.py emit`：`stage=contract`、`lane=shared`、`skill=4-contract-proto-skill`，填写结论与逐项证据路径；再打印 `✅ <type> 已完成`。清单以 `packs/<profile>/stage-yaml/<本skill目录名>/proto.yaml` 为准；模板与规则以 `references/` 为准。

## 禁止

禁止探目录；禁止把 rules / input / 产物正文贴进对话或产物。未失败禁止代写。禁止静默代写。禁止用 ✅ 当完成条件。派出后结束本轮，等子 Agent 完成通知，禁止 `send_message` 续聊，禁止子 Agent 运行期间改 `relink_fields.yaml`。主 Agent 全程禁止打开、调试或修改技能包校验脚本及其测试源码；闸门只跑命令、只读报告。闸门脚本失败或崩溃时只按报告改产物或新派干净子会话。step 0 在 `relink_fields.yaml` 落盘前禁止扫盘、禁止读客户端协议、禁止读兄弟玩法 proto。

## 协议基线补充

- 基线以当前 profile 的 `reference_root`（或 `code_root` 现有系列脚手架 proto）为准；不同玩法基线可能不同，禁止在本流程点名具体参考目录。允许修改，但必须在 `runtime/proto_baseline_waiver.yaml` 或 override 记录中写明改动，禁止用空基线绕过。
- `relink_fields.yaml` 以 `hld_flow` 阶段序为准：hint 在 step 0；`check-relink --ir-only` 在 step 4.1（开号与 relink 行落盘后）。单条 Relink 的 4.1、6.2 与 `--group proto` 都必须读到同一只父协议。
- `settle-shape` 结构重叠检查：读取 `runtime/settle_shape.yaml` 的 `settle_shape: nested|compat|unknown` 与 `allow_flat`；默认只报告，`--gate` 仅在 `nested` 且出现未允许平铺字段时失败；不根据设计文本强制改需求协议。

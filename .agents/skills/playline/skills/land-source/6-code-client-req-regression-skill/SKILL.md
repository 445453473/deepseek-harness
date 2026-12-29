---
name: 6-code-client-req-regression-skill
description: >
  写码之后、收口校验之前，按原始需求核对客户端功能行为有没有实现，并修复。
  不拿文案格式、节点名、FGUI 交付表和写码范围当验收。
  触发：client-req-regression、客户端需求回归。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 6-code-client-req-regression-skill

这是写码阶段的需求校验。对照 `run/change.yaml.spec_info.spec_path` 的原始需求，顺着已生成代码把客户端链路走通。只读原卡、注入的编码规则卡和客户端代码。不读 brief 副本，不读 blueprint，不使用 change set、`symbol_plans`、scope 或详设允许写清单来决定过不过。链路和原卡不一致时，按规则卡改本玩法已有客户端代码。

本步在 `5-code-client-interaction-skill` 之后、`7-code-client-check-fix-skill` 之前。有 `gap` 时写入报告，不阻止进入收口校验。

> 写码边界只看本 skill：落点是 `assets/<client_res_id>/script` 里已经存在的文件。不回 blueprint 补登记。

## 核对什么

功能 = 原文件 `####` 编号卡。只问这张卡要求的行为有没有在已生成代码里发生：

| 卡型 | 行为 |
| --- | --- |
| R | 触发后得到卡上的结果；否则分支也要走到 |
| V | 该出现时出现，不该出现时不出现，到保持时点后收起 |
| I | 允许的操作能提交，禁止的操作做不到，同次其余操作不误动 |
| A | 该起播时起播，按卡上的顺序结束并进入下一步 |
| T | 步骤能走完；中断和结束时状态收回 |
| N | 读到的是卡上那一份 |
| M | 生效后是卡上的值；清除时点后没有残留 |
| P | 展示用的是卡上指定的那一份数 |
| F、K | 不重算。只有句子里的展示或清理要走链 |

服务端负责判定时，仍核对本端有没有把结果做出来，不能因此 skipped。只有这张卡完全没有客户端行为才 skipped。服务端入账、发牌权威、番型计算不在本步重写。

创房不在本步。卡面是创建房间、创房房规或创房面板选档的，`status=skipped`，`chain` 为空。局内怎么使用已经选定的房规，仍由点名该行为的其他卡走链。

下列差异不算缺陷，不记 `gap`：文案格式、标点、节点名、控制器页名、坐标、皮肤资源名、FGUI 交付表是否逐字一致；符号在不在设计计划里、文件归哪一层、prewrite 的范围。行为已经做对就是 `pass`。

## 链路

每张卡从入口读到效果，再读到清理。`pass` 必须写下走过的 `类.方法 → 类.方法`。只命中文案、或写「服务端判定」而没有这条链，不算查过。

| 缺陷 | 查什么 |
| --- | --- |
| `unimplemented` | 该做的显示、隐藏、点击、上送、移牌、播动画或清状态没有代码路径 |
| `wrong_impl` | 条件、结果、顺序或对象写反，做出来的结果和卡不同 |
| `wrong_use` | 用错协议字段、事件数据或牌组，导致结果不对 |
| `wrong_listen` | 听错事件，行为不发生或发生在错误时点 |
| `broken_chain` | 听了没往下调用，或该做的方法没有调用方 |
| `stale` | 该收起、解除、清除的面板、遮罩、倒计时或临时标记还在 |

控件名不同、文案格式不同、FGUI 资源名不同，只要该行为在该时机发生，不算 `wrong_use`。沿用基座的卡也要走基座上这条链，确认行为没有被本玩法写断。基座已经把行为做对的不改。

## 执行

1. 需求目录取 `spec_info.spec_path`。相对路径按工作区 `req/` 解析。目录不存在即停。
2. 列出原文件（不含 `index.md`）：
   ```text
   py -3 <技能包根>/skills/lock-brief/brief-source-skill/scripts/tool-sc-cards.py inventory --module <module>
   ```
   只用 `files[].path`。其中 `cards` 为空，不能当派发清单。无 `####` 卡的文件跳过。
3. 配置唯一来源是 `references/yaml/bundle.yaml`。解析本步配置，`PROBLEM` 非空即停：
   ```text
   py -3 <技能包根>/scripts/client/tool-client-skill-config.py resolve --skill <本 skill 目录> --module-dir run/<module>
   ```
4. 先生成核对清单，再按清单派发。禁止主 Agent 自己重新分组：
   ```text
   py -3 <技能包根>/scripts/client/tool-client-req-regression.py check-pool --module-dir run/<module> --write
   ```
   清单在 `land-source/runtime/client_req_regression_check_pool.json`。每项已按文件内 `####` 顺序切成最多 4 张卡。填 `references/agents/req-regression.md` 的核对模板，注入该组卡号、原文件完整路径、`client_code_root`、`client_res_id`，以及 resolve 的 `input_files` / `publish`。
5. 调度硬卡：读取 `bundle.yaml` 中 `execution_plan.phases` 的 `client-req-regression`。`concurrency` 缺失、非正整数或超过平台上限即停。原卡文件相同不是串行理由。各组按批派出，每批个数 = min(剩余组数, concurrency)，同批一次并发派出。禁止等一组返回再派下一组，禁止写出「正在等待该组返回」后再派同文件的下一组。并行不可用即停。核对 Agent 只核对、只写本组报告，不改客户端代码。禁止主 Agent 自己逐卡改代码。
6. 核对 Agent 只处理分到的卡。句子点名了别的卡号时，只读那一张卡。从入口顺着调用读方法体，并检索该方法的调用方。禁止只凭文案命中判定，禁止通读整个 `script/`。行为写反时本批不改代码：`status=gap`，`chain` 写下已经走过的 `类.方法`，`note` 写缺少或写反的行为，并写要改的那一个 `类.方法`。
7. 核对 Agent 把本组写到 `land-source/runtime/client_req_regression/<原文件名>__<首卡号>.json`。`pass` 必须有 `chain`。缺报告，或 `pass` 没有 `chain`，只重派该组一次。全部核对批返回前，不派修复。
8. 全部核对批返回后，生成修复清单再派发：
   ```text
   py -3 <技能包根>/scripts/client/tool-client-req-regression.py repair-pool --module-dir run/<module> --write
   ```
   清单在 `land-source/runtime/client_req_regression_repair_pool.json`。没有 `gap` 则 `items` 为空，不派修复。有 `gap` 时每项最多 4 张 gap 卡，填同一份 `req-regression.md` 的修复模板。同一原文件的各项共用报告路径，同批不能并行；不同原文件按 `concurrency` 并发。禁止把不同原文件的修复排成一条长队。每个要改的符号先跑：
   ```text
   py -3 <技能包根>/scripts/client/tool-client-action.py prewrite --module-dir run/<module> --for-skill req-regression --file <file> --symbol <Class.member> --op edit
   ```
   `--for-skill req-regression` 不查设计计划，禁止为此回 blueprint 或 `--reset` 快照。修复前必须 Read 该卡 `chain` 和 `note` 点名的方法体，对照原卡再改；禁止只按 note 改。只改本玩法已有 `script`。改成后把该卡改为 `fixed`，`chain` 按改完后的真实调用重写，并补上 `files`。前一个修复已经改过的方法，后面的修复要读改完后的方法体。改不动保持 `gap`，`note` 仍只写缺少或写反的行为。
9. 主 Agent 汇总为 `land-source/runtime/client_req_regression.json`。有 `gap` 时 `status` 保持 `fail`，并列出卡号。然后仍进入 `7-code-client-check-fix-skill`。禁止为了继续把 `gap` 改成 `pass`。

## 禁止

- 禁止改原始需求、brief、blueprint、服务端、proto、校验脚本和 phase gate
- 禁止整文件重写。基座已经把行为做对的不改。行为没做对且本玩法已有代码能修，就修本玩法代码
- 禁止用文件存在或子 Agent 的 ✅ 当通过
- 禁止手改回归报告把 `gap` 改成 `pass`
- 禁止核对批改代码。禁止同一原卡文件一组返回后再派下一组

完成后打印：`code-req-regression 已完成`。有 `gap` 时同一行带上卡号，然后进入收口校验。

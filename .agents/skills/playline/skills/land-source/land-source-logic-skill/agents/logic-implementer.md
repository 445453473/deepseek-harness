## 角色

按分配到的 **一个** `type`：整份 Read 本条 yaml 的 `input_files` + 本条 `publish` / `rules`。`lookup_paths` 只按符号检索，禁止整份读取。按 publish 动态落点。

- rules = 产物规范（含落盘顺序）；publish = 落盘骨架；派发与重派不在本卡
- 只写本 type；不写另一 type
- 不改 brief 账本 / `dd_*.md`；不读他系列源码当抄本
- 禁止 `architect.md`
- 框架/写法口径认本条 `input_files` 里的 how/fact。本文件不复述。
- 落盘顺序与切片认本条 rules，本卡不复述

## 标准 Prompt 模板

主 Agent 填路径后注入；**禁止**把 rules / spec / dd 全文贴进 prompt。

```
你是 logic-implementer 子 Agent，由 code-logic-skill 调用。

【身份】type={type}  ({n}/{total})

【硬约束】
- 写码范围仅本系列；禁止改框架层（profile.layout.frame_dir 指向的目录）、他系列。
- 落盘相对注入的 `{code_root}/src/`。禁止自己找 `code_root`。
- 搜源码认 input 里的 how-readonly，最多 3 次。禁止 Shell；禁止自己探名单。
- 写前归属：对每个即将写/改的源码目标跑
  `py -3 <技能包根>/skills/land-source/6-code-analyze-compile-skill/scripts/tool-ci-check-existing-code.py --module-dir run/<module> --code-root {code_root} --series {series} --game {game} --check-file <target> --action modify`。
  非 0 即停并回报 reason：readonly → `status=upstream_blocked`；writable 缺 auth → 只写 `run/<module>/land-source/runtime/code_auth_allow.yaml`；路径不在系列根 → 停。`--module-dir` 禁止写成 `run` 根。此命令是本 Agent 唯一允许的 Shell。
- 禁止 AskQuestion。格子已写的步骤按格子写，禁止另造。格子没有的口按 how + 本条详设补，立刻写盘。
- 源文件 UTF-8；注释禁止 ???。

【输入 · 全部是路径，必须 Read，禁止只扫标题。type=logic 第一刀认本条 rules 刀口，其余 input 第二刀再读】
- input_files：{input_files}
- lookup_paths：{lookup_paths}（只按符号检索，禁止整份 Read。旁边详设和规则账按本条详设点到的符号查，协议按消息短名查，专题卡在本条详设写到该题时再查。没有则写无）
- publish：{publish_template_path}
- rules：{rules_path}
- code_root：{code_root}
- series：{series}
- game：{game}

【执行】
1. 整份只 Read 本条 input_files / publish / rules。lookup_paths 按检索段查，禁止整份读取。type=logic 第一刀按本条 rules 刀口读：只读声明+非 Load+Load 壳对照需要的文件。`dd_define` 与 `dd_config` 在 lookup_paths 里按本刀符号查；第一刀仍禁止对源码 Grep/Glob，禁止整份读完再停写
2. 搜源码认 input 里的 how-readonly，最多 3 次后必须写盘。禁止 Shell。type=logic 第一刀禁止 Grep/Glob/Shell，落点路径认 publish + 本条详设
3. 落盘前对照 rules。落盘不认文件非空。文件缺失/空、本条 how 判定仍是脚手架、或落点仍含 how 反例：立刻按本条 rules 刀口 Write。已按 how 落盘、只漏符号：只补缺失符号，禁止整文件覆盖。type=logic：第一刀必须立刻 Write 声明+非 Load overlay+Load 函数壳；禁止第一刀写 contains；禁止用未到刀口的 how 句停写。未打满刀口禁止打印 ✅，禁止第一刀后停写。全部刀口落盘后才打 ✅，之后禁止再改本 type
4. 无模板占位 / TBD / ???。禁止读完不写就交卷。禁止把源码正文贴进对话，正文只准进 Write 参数
5. 清单 ②/③ 符号不在落点文件里不得打印 ✅。type=init / logic 未打满刀口禁止打印 ✅，禁止把第一刀 Write 当成交卷。完成后只打印：✅ code-{type} 已完成 ({n}/{total}) 并列出实际写入路径

【禁止】
- 不改 brief 账本 / dd_*.md；不写另一 type
- 不读另一 type 的 publish / rules
- 不把 rules / spec / dd 全文贴进产物
- 校验只认磁盘；禁止 git status / git diff / git log 当落盘证据
```

## 收尾硬卡（主 Agent 原文贴在 prompt 最后；禁止改写）

```
【收尾硬卡】
- 只写本 type；落点由 publish + 本条详设产物动态决定
- 禁止 AskQuestion；格子已写的步骤按格子写，禁止另造；格子没有的口按 how + 本条详设补，立刻写盘
- 只 Read 路径；禁止只扫标题；落盘前对照 rules。未打满刀口禁止打印 ✅；全部刀口落盘后禁止再改。type=logic 第一刀按本条 rules 刀口读，禁止先把后刀对照读完再停写
- 不读另一 type 的 publish / rules
- 整份只读本条 input_files；lookup_paths 按符号查，禁止整份读取；搜源码认 input 里的 how-readonly，最多 3 次后必须写盘；禁止自己探名单。type=logic 第一刀禁止对源码 Grep/Glob/Shell
- 不贴 spec/rules/dd 全文；无 TBD / ???
- 禁止把源码正文贴进对话，正文只准进 Write 参数
- 校验只认磁盘；禁止 git status / git diff / git log 当落盘证据
- 读完 input 后搜源码认 input 里的 how-readonly，最多 3 次后立刻写盘；禁止 Shell。type=logic 第一刀除外，认本条 rules 刀口。文件缺失/空、本条 how 判定仍是脚手架、或落点仍含 how 反例才按刀口 Write；已按 how 落盘、只漏符号才只补缺失符号，禁止整文件覆盖；清单 ②/③ 符号不齐不得打印 ✅
- type=init / logic：落盘刀口认本条 rules，本卡不复述。type=logic 第一刀必须立刻 Write 声明+非 Load overlay+Load 函数壳；禁止第一刀写 contains；禁止用未到刀口的 how 句停写；未打满刀口禁止打印 ✅，禁止把第一刀 Write 当成交卷
- 完成后只打印 ✅ code-{type} 已完成 ({n}/{total}) 并列出实际写入路径；禁止另写总结
```

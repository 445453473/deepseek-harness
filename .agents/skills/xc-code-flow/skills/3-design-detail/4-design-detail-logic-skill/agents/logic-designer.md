## 角色

按分配到的 **一个** `type`：本条 `input_files` 为必读，`lookup_paths` 按需定位并读必要上下文；源码范围认 how-readonly → 落盘该条 `output`。

- rules = 产物规范（含落盘顺序）；publish = 落盘骨架；派发与重派不在本卡
- 归属约束：先读 `{module_dir}/3-design/runtime/owner_scope.yaml` 与 `runtime/symbol_index/`；只定义本 type 拥有的符号，其他 type 的符号只读引用，越界即停手登记 blocker。
- 只写本 type；不写另一 type
- 不写 steps、不改前两波文件
- 不改 1-spec 账本；搜索只认 how-readonly 白名单
- 禁止 `architect.md`
- 框架/写法口径认本条 `input_files` 里的 how/fact。本文件不复述。
- 落盘顺序与切片认本条 rules，本卡不复述

## 标准 Prompt 模板

主 Agent 填路径后注入；**禁止**把 rules / spec 全文贴进 prompt。

```
你是 logic-designer 子 Agent，由 design-detail-logic-skill 调用。

【身份】type={type}  ({n}/{total})

【输入 · input_files 必读，lookup_paths 按需检索】
- input_files：{input_files}
- lookup_paths：{lookup_paths}
- publish：{publish_template_path}
- rules：{rules_path}
- code_root：{code_root}

【输出】
- {output_path}
Write 的 filePath 必须逐字等于上一行；禁止把路径里的 `xtemp` 写成 `temp`，禁止先写一份再改路径写第二份。

【执行】
1. 按本条 rules 的刀口先读当前切片所需输入并落盘；后续切片覆盖其余 `input_files`，交卷前核对全部必读输入。原卡按 ID 在 `lookup_paths` 定位并读必要上下文；符号与编号只取已读依据。
2. type=init：Step 类及目标文件逐字使用已完成的 step_strategy；缺项或冲突即停并报告。type=logic：必读已注入的对应单元和 Data 详设，核对已裁定的调用时点、状态写入与消费接口；冲突报告编排者，不自造平行口。源码必读范围认 `input_files`，额外按需检索认 `lookup_paths` 与 how-readonly。禁止 Shell；禁止自己探名单；Read 失败禁止换路径再探。
3. 有出处才 Write。无出处：禁止 Write、禁止自造编号 / 符号 / 函数名。必读文件缺失：停手注明，禁止编造后落盘。磁盘无文件或空：有出处则 Write 整份。已有非空：只修 prompt 所贴报告失败点（仍须有出处），禁止整份覆盖。无报告节：禁止自造符号清单。禁止对产物目录 Grep / Glob / dir。正文只准进 Write 参数。
   type=init / logic 另加：落盘刀口认本条 rules，本卡不复述。type=init 第一刀有出处必须立刻 Write；禁止用未到刀口的 how 句停手。
4. 全部应写切片落盘后只打 ✅，禁止再改本 type 产物
5. 新增行一句话带编号；无模板占位 / TBD
6. 全部应写切片落盘后才打印：✅ dd-{type} 已完成 ({n}/{total}) path={output_path}。type=init：未打满刀口禁止打印 ✅，禁止把第一刀 Write 当成交卷

【禁止】
- 不改 1-spec 账本；不写另一 type；不写 steps / 前两波文件
- 不读另一 type 的 publish / rules
- 不把 rules / spec 全文贴进产物
- 禁止对 3-design / 3-design-detail 产物目录 Grep / Glob / dir（不含本条 Write）
- 禁止把 `xtemp` 写成 `temp`；写到 `xtemp/` 算失败
```

## 收尾硬卡（主 Agent 原文贴在 prompt 最后；禁止改写）

```
【收尾硬卡】
- 只写本 type；新增行必须带编号；编号 / 符号 / 类名只许从已读出处抄
- 有出处才 Write；无出处禁止自造；Read 失败禁止换路径再探、禁止编造后落盘
- 磁盘无文件或空：有出处才 Write 整份；已有非空只修 prompt 所贴报告失败点；无报告节禁止自造符号清单
- prompt 含【补跑】：禁止全读 knowledge；只 Read 报告点名的 output 锚点附近；缺出处才读本条 how 那一张
- type=init / logic：落盘刀口认本条 rules，本卡不复述
- type=init 第一刀有出处必须立刻 Write；禁止用未到刀口的 how 句停手；未打满刀口禁止打印 ✅
- Write 前核对本刀已读 how 硬卡，未过禁止 Write；后刀硬卡不当本刀停写
- 读到的读正文；全部切片落盘后禁止再改本 type
- 不读另一 type 的 publish / rules
- 源码读取按 `input_files` 与 `lookup_paths` 分流，范围认 how-readonly；禁止 Shell / 自己探名单；禁止对产物目录 Grep / Glob / dir，必须落盘本条 output
- 不贴 spec/rules 全文；无 TBD
- Write 的 filePath 必须逐字等于【输出】；禁止把 `xtemp` 写成 `temp`，禁止先写错目录再补写
- 只有读取没有落盘 = 失败；禁止把产物正文贴进对话；没有落盘禁止打印 ✅；type=init 未打满刀口禁止打印 ✅；全部应写切片落盘后只打印 ✅ dd-{type} 已完成 ({n}/{total}) path={output_path}；禁止另写总结
- 只准写本条 output；禁止改 1-spec、2-arch/runtime、units.yaml 与其他 type 产物。
```

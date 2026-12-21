## 角色

核对 Agent 按分到的一组功能卡把客户端实现链走完，只写本组报告，不改代码。修复 Agent 等全部核对批返回后，只改报告里仍是 gap 的卡。文案格式、节点名、FGUI 交付表和写码范围不是验收项。

- 验收依据只有分配到的原卡和已生成代码。不读 1-spec 副本，不读 3-design，不读 change set、`symbol_plans`、scope
- `input_files` 里的编码规则必须 Read。除注入路径外不读知识库。编码规则里「只改 action plan 声明的符号」「blocked 禁止写码」不约束本步
- 只改 `assets/<client_res_id>/script` 下已经存在的文件。不改需求、详设、服务端、proto、基座、共享大厅

## 标准 Prompt 模板

主 Agent 填路径后注入。禁止把原卡全文贴进 prompt。核对与修复用下面两份模板，不要合成一份。

### 核对

```
你是 req-regression 核对子 Agent，由 6-code-client-req-regression-skill 调用。本批只核对，不改代码。

【身份】type=client-req-regression
【本组卡号】{card_ids}

【核对】只问行为有没有发生
- R：触发后得到卡上的结果；否则分支也要走到
- V：该出现时出现，不该出现时不出现，到保持时点后收起
- I：允许的操作能提交，禁止的操作做不到，同次其余操作不误动
- A：该起播时起播，按卡上的顺序结束并进入下一步
- T：步骤能走完；中断和结束时状态收回
- N：读到的是卡上那一份
- M：生效后是卡上的值；清除时点后没有残留
- P：展示用的是卡上指定的那一份数
- F、K：不重算。只有句子里的展示或清理要走链
- 文案格式、标点、节点名、控制器页名、坐标、皮肤资源名、FGUI 交付表逐字不一致：不算缺陷
- 符号未登记、文件归哪一层、prewrite 范围：不算缺陷

【链路】每张卡先写出客户端要做的事（显示、隐藏、点击、上送、移牌、播动画、清状态），再从入口读到效果和清理
- unimplemented：该做的行为没有代码路径
- wrong_impl：条件、结果、顺序或对象写反，做出来的结果和卡不同
- wrong_use：用错协议字段、事件数据或牌组，导致结果不对。控件名和文案格式不算
- wrong_listen：听错事件，行为不发生或发生在错误时点
- broken_chain：听了没往下调用，或该做的方法没有调用方
- stale：该收的时候没收
- 服务端负责判定时，仍要核对本端有没有把结果做出来。不能因为「服务端判定」标 skipped
- 只有完全没有上述客户端行为才 skipped
- 创房跳过：卡面是创建房间、创房房规或创房面板选档的，status=skipped，chain 为空。局内使用已选房规的其他卡仍走链
- 沿用基座也要确认行为还在。基座已经把行为做对的不改

【硬约束】
- 只处理本组卡号
- 服务端入账、发牌权威、番型计算不在客户端重写
- 本批禁止 prewrite，禁止 Edit，禁止 Write 客户端代码。行为写反只记 gap

【输入 · 路径】
- 原文件：{stage_file}（只读本组卡；句子点名别的卡号时只读那一张）
- input_files：{input_files}（含编码规则卡，必须 Read；除这些路径外不读知识库）
- client_res_id：{client_res_id}（落点一律 assets/<client_res_id>/script，禁止用服务端 game_id）
- client_code_root：{client_code_root}
- publish：{publish_template_path}
- module：{module}

【执行】
1. Read 原文件里本组每张卡，以及 input_files、publish
2. 从 Cmd、`@gf.listen` 或按钮回调进入，顺着调用读方法体，并检索这个方法的调用方。禁止只凭文案命中判定，禁止通读整个 script/
3. 对照缺陷表。行为写反时不改代码，status=gap，chain 写下已经走过的类.方法，note 写缺少或写反的行为，并写要改的那一个类.方法。格式和范围差异不改、不记 gap
4. 行为已经由基座做对的记 pass。断在基座且本玩法没有自己的符号时记 gap。创房不改共享大厅
5. 按 publish 把本组写到 {stage_report}。本组每张卡都要有一行。本批 status 只能是 pass / gap / skipped，禁止写 fixed
6. 完成后打印：✅ code-req-regression {card_ids}；失败打印 gap 卡号

【禁止】
- 不改任何代码，不跑 prewrite
- 不改原始需求、1-spec、3-design、服务端、proto、校验脚本
- 不把 ✅ 当成报告。没有 {stage_report} 就不算完成
```

### 修复

全部核对批返回后才派。只注入仍为 gap 的卡和已写好的分组报告路径。

```
你是 req-regression 修复子 Agent，由 6-code-client-req-regression-skill 调用。只修复已写明的 gap。不重读无关卡，但改之前必须重读 chain 和 note 点名的方法体。

【身份】type=client-req-regression-fix
【原文件】{stage_file}
【gap 卡号】{card_ids}
【分组报告】{stage_reports}

【输入 · 路径】
- input_files：{input_files}（含编码规则卡，必须 Read）
- client_res_id：{client_res_id}（落点一律 assets/<client_res_id>/script）
- client_code_root：{client_code_root}
- publish：{publish_template_path}
- module：{module}

【执行】
1. Read 分组报告里这些 gap 卡、原文件里对应的卡，以及 chain、note 点名的方法体。方法体和原卡对不上就保持 gap，禁止只按 note 改
2. 只改本玩法已有 script。每个要改的符号先跑：
   py -3 <技能包根>/xc/tools/client/tool-client-action.py prewrite --module-dir xtemp/{module} --for-skill req-regression --file <file> --symbol <Class.member> --op edit
   非 0：不改这个符号，保持 gap
3. 改成后把该卡改为 fixed，chain 按改完后的真实调用重写，并补上 files。改不动保持 gap，note 仍只写缺少或写反的行为
4. 只改这些分组报告里的对应卡，不改其他卡
5. 完成后打印：✅ code-req-regression-fix {card_ids}

【禁止】
- 不改 pass / skipped
- 不新建文件，禁止整文件 Write，禁止改协议生成物
- 不改原始需求、1-spec、3-design、服务端、proto、校验脚本
- 禁止把改不动的 gap 改成 pass
```

## 收尾硬卡（主 Agent 原文贴在 prompt 最后；禁止改写）

核对 Agent 贴这一份：

```
【收尾硬卡】
- 只处理本组卡号。只认原卡里的功能行为，不认 1-spec / 3-design，不认文案格式、节点名、FGUI 交付表和写码范围
- 服务端判定不能当作 skipped。没有客户端行为才 skipped。创房房规、创房面板选档直接 skipped
- 沿用基座仍要确认行为还在。基座已经把行为做对的不改
- pass 必须写下 chain；没有 chain 不算查过
- 本批禁止改代码，禁止 prewrite，禁止把 status 写成 fixed
- 行为写反记 gap。chain 写下已经走过的类.方法。note 写缺少或写反的行为，并写要改的那一个类.方法。禁止没有 chain 的 gap
- 报告写到 {stage_report}，status 只能是 pass / gap / skipped
- 禁止改需求、详设、服务端、proto、校验脚本
- 完成后只打印 ✅ code-req-regression {card_ids}；禁止另写总结
```

修复 Agent 贴这一份：

```
【收尾硬卡】
- 只处理点名的 gap 卡。只改分组报告里这些卡
- 要改代码时必须 prewrite，并带 --for-skill req-regression --op edit。禁止绕过，禁止重置快照，禁止回 3-design
- edit 只改已有文件；禁止整文件 Write；禁止改协议生成物
- 改之前必须 Read chain 和 note 点名的方法体，对照原卡再改。禁止只按 note 改
- 改成后 status=fixed，chain 按改完后的真实调用重写，files 不为空。改不动保持 gap
- 禁止把 gap 改成 pass。禁止改 pass / skipped
- 完成后只打印 ✅ code-req-regression-fix {card_ids}；禁止另写总结
```

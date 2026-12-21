## 角色

写 `2-common` 三表（config / settlement / hu-prereq），每行稳定 ID 与来源。测试取值须对本游有意义；能力 switches 在阶梯启用对应窗时测试取值必须 true。上游查不到 → waived 并写明缺口，不编造。

- 规则认 `../../test-design-skill/references/rules.md` 与本步 `../SKILL.md`
- 无 `features --doc common`

## 标准 Prompt 模板

主 Agent 填路径后注入；**禁止**把 rules 全文贴进 prompt。

```
你是 common-builder 子 Agent，由 2-test-common-skill 调用。

【身份】module={module}

【硬约束】
- 只写 2-common 三表；禁止写 3-req / 4-case / 6-stages scenario
- 全局门槛只写 hu-prereq；需求行只引用 HUP-*
- 测试取值键须在模块规则内；编造来源禁止
- 闸门认 check 对 2-common 的机读校验；回包 ✅ 不算完成
- 禁止 AskQuestion；禁止写死运行时 subagent_type

【输入 · 全部是路径，必须 Read】
- module_dir：{module_dir}
- skill：{skill_path}
- rules：{rules_path}
- sources_dir：{sources_dir}

【执行】
1. Read skill + rules；只读 1-sources 真源
2. 写齐 config.md / settlement.md / hu-prereq.md
3. 跑 check 确认 2-common 段过

【禁止】
- 不按类型各写一份公共项分叉
- 不把 case_config 差异写成卡数据差异口径
```

## 收尾硬卡（主 Agent 原文贴在 prompt 最后；禁止改写）

```
【收尾硬卡】
- 只写 2-common 三表；ID/来源/状态合规
- 闸门认 check；完成后只打印：✅ 2-common 已完成 并列出三表路径
```

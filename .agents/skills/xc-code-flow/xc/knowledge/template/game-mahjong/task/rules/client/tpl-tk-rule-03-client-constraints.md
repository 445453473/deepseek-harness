<!--
@xc.asset id: tpl-tk-rule-03-client-constraints
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: tpl-tk-rule-03-client-constraints
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 客户端任务硬约束（lane=client）

> 与服务端清单 ID 空间独立；跨端引用只出现在 `integration.md`。

## 1. 输入与边界

- 只消费 `design_client.md` + `hld.md`（协议/错误码/字段契约）+ 相关 spec。
- **禁止** depends 指向 `@server`（联调用 `I*` + `Tnnn@server` 写在 integration）。
- **禁止**在客户端任务里改服务端 `code_root` / `.proto` 源（proto 由 server lane 落地；client 消费生成物或共享契约说明）。

## 2. 建议阶段顺序

```text
协议消费/消息绑定 → 数据模型/Store → 主界面/FGUI → 行牌交互 → 结算/弹层 → 重连表现 → 客户端收尾
```

## 3. 细拆（与 rules/02 一致）

- 完成标准 ≤5 且 ≤180 字；覆盖 SPEC ≤5；禁范围省略。
- UI 密集域建议：契约/绑定 → 主路径交互 → 分支态 → 动效/收尾（可分卡）。

## 4. 自检

- [ ] 路径落在客户端 `code_root`（bundle `lanes.client.code_root`）
- [ ] 无 `@server` depends；无服务端 `.cpp/.h` 路径
- [ ] 统计合计 = 任务行数
- [ ] `check_task_md.py --lane client` 退出码 0

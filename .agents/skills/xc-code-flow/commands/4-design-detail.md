> DSH 适配：本文件是阶段入口，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。
> 确认参数后 `read` 对应 `skills/<name>-skill/SKILL.md` 按编排执行。
> 所有 `pwsh` / `py -3` 的 cwd 必须是本技能的 `resourceBase.path`（`SKILL.md` 所在目录）。
> 脚本用 `xc/tools/...`。`xc/xtemp` / `xc/xcodeDev` / `xc/doc` / `xc/xref` 是逻辑名，实目录相对 `xc/workspace.root` 计算，技能里没有这些文件夹。先 `py -3 xc/tools/print_workspace.py` 看实路径。禁止用 Write 在技能目录下建 `doc` / `xtemp` / `xcodeDev` / `xref`。
> 派发子代理用 DSH 的 `subagent` / `subagent_fork`，把 `agents/xc_designer.md` 全文写入任务。
> **禁止**注入 `agents/xc_architect.md`（那是 3-design-arch / HC-A1，会把详设写成提纲）。

# 4-design-detail

> 编排：`skills/design-detail-skill/SKILL.md`
> 章节/闸门：`template/<profile>/design-detail/`
> 产物：`design_server.md` / `design_client.md`（按 lane）

## 角色

在 `3-design-arch` 的**双端公共契约**（`hld` + proto）之上，按端生成可实现的详细设计，供 `5-task --lane` 拆任务。

- **概要设计（上游）**：只定逻辑+客户端都要的 PB / 配置 key / 流程消息 / 错误码等公共约定
- **本节点**：各端模块怎么落地（增量清单 + ①②③ + 大体方案）

## 输入参数

```text
4-design-detail --module <module> [--profile <profile>] [--lane server|client|both] [--docs <doc_id,...>]
```

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `--module` | 是 | `xc/xtemp/<module>/` |
| `--profile` | 否 | 默认 `change.yaml.project_profile` |
| `--lane` | 否 | 默认 **`server`（逻辑）**；`client`/`both` 可选（客户端暂不作为主路径） |
| `--docs` | 否 | 覆盖 bundle 子集；缺省按 `bundle.lanes.<lane>.docs` |

## 执行

1. **闸门**：`py -3 xc/tools/tool-common-check-phase.py architected`（非 0 退出）。
   随后过期 WARN（**不阻断、不回退 phase**）：
   `py -3 xc/tools/common/tool-common-check-artifact-freshness.py --module <module>`
2. 确认 module / profile / **lane**。
3. 确认 `skills/design-detail-skill/SKILL.md` + `design-detail/bundle.yaml` 存在。
3a. **角色卫生**（非 0 退出）：`py -3 xc/tools/common/tool-common-check-stage-agents.py`
    → 确认 4 绑的是 `agents/xc_designer.md`，不是 `architect.md`。
4. 校验输入：`hld.md`（须含 §4.1 消息冻结 / §3.1 配置冻结 / §5 流程；缺则提示先重跑或补 `3-design-arch`）+ 建议有 `protocol/*.proto`、`spec_*`。
4b. **目录**：`py -3 xc/tools/design-detail/tool-dd-ensure-design-dirs.py --module-dir xc/xtemp/<module>`
   → `design/server/`（逻辑 L1）+ `design/client/README.md`（客户端预留）。
4c. **冻结投影（逻辑 lane）**：
   `py -3 xc/tools/design-detail/tool-dd-scaffold-l0-from-hld.py --module-dir xc/xtemp/<module>`
   → `runtime/scaffold/l0_from_hld.md`（只读；**勿抄进** `design_server.md`）+ 缺失 `M-*.md` 空壳。
5. **按 `skills/design-detail-skill/SKILL.md` 执行**（透传 `--lane`）：每个 unit 派 `xc_designer`，prompt 注入 `agents/xc_designer.md`（**禁止** `architect.md`）。**禁止**把 `rules`/`shared_rules`/`hld` 全文贴进子任务，只给路径 + `domain_cards`（≤2）+ 收尾硬卡 + `closing_card` 原文。`must_read` 与 focus 点名的 hld 章节 **必须 Read**。`design_server.md` = **薄模块索引**；清单/FN → `design/server/M-*.md`（`M-flow` 含环件/焊装/mermaid）。SPEC 已声明的动作限制必须 ② Judge FN。
6. **内容闸门**：
   `py -3 xc/tools/design-detail/tool-dd-check-design-md.py --module-dir xc/xtemp/<module> --lane <lane>`
   非 0 ⇒ 按报错补清单，禁止假装完成。
7. **原则校验（本阶段 P0 硬拦）**：写 phase **之前**跑
   `py -3 xc/tools/common/tool-common-principle-run.py --module <module> --mode all --block-on-p0 --expect-phase detailed`
   非 0 ⇒ **禁止** mark_phase。编号未进 design 此时为 P1，不挡。
8. **写 phase**：
   `py -3 xc/tools/design-detail/tool-dd-mark-phase.py --path xc/xtemp/change.yaml` → `detailed`。

## 输出

- `design_server.md`（lane=server|both）— **L0 模块索引**（非厚总表）
- `design/server/**` — 逻辑 L1 函数蓝图（`M-*.md` + `code_tree.md`）
- `design/client/README.md` — 客户端预留占位（函数级后置）
- `design_client.md`（lane=client|both）— 客户端正文（可选）
- `phase = detailed`

## 约束

- 薄入口：不硬编码章节；不回写 hld/spec/proto。
- 公共契约缺口回 `3-design-arch`；不在详细设计补造双端 PB。
- `--docs` 与 `--lane` 同时出现时：以 lane 映射为底，再与 docs 求交（或 docs 覆盖，以 `skills/design-detail-skill/SKILL.md` 为准）。

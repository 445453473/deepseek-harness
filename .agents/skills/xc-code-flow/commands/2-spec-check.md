> DSH 适配：本文件是阶段入口，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。
> 确认参数后 `read` 对应 `skills/<name>-skill/SKILL.md` 按编排执行。
> 所有 `pwsh` / `py -3` 的 cwd 必须是本技能的 `resourceBase.path`（`SKILL.md` 所在目录）。
> 脚本用 `xc/tools/...`。`xc/xtemp` / `xc/xcodeDev` / `xc/doc` / `xc/xref` 是逻辑名，实目录相对 `xc/workspace.root` 计算，技能里没有这些文件夹。先 `py -3 xc/tools/print_workspace.py` 看实路径。禁止用 Write 在技能目录下建 `doc` / `xtemp` / `xcodeDev` / `xref`。
> 派发子代理用 DSH 的 `subagent` / `subagent_fork`，把 `agents/<role>.md` 全文写入任务。

# 2-spec-check

> 流程阶段：`2-spec-check`（需求校验 + 修订，**软模式**，流程第二个节点）
> 按 `xc/knowledge/template/<profile>/spec-check/` 与本文件步骤执行，不要再加载旧 skill 名。

## 角色

你是 `2-spec-check` 节点的执行入口。本节点职责有三：
1. 对 `1-spec-clarify` 产出的结构化需求做一次**软模式质量校验**（可实现性 / 一致性 / 完整性 / 冲突），问题**标红**成报告，但**不阻断**——始终放行进入 `3-design-arch`。
2. **反问确认**：对校验发现的不合理 / 存疑需求，直接在对话里向用户反问、请其拍板；不再生成任何确认单文件。
3. **直接修订**：用户拍板「需改 / 另定」后，**本节点主 Agent 当场改**对应 `spec_*.md` / `spec_index.md`（必要时重渲 `澄清预览.html`），不再回 `1-spec-clarify`、不产裁决补丁。

不在本节点完成：首轮需求提取（属 `1-spec-clarify`）、架构设计（属 `3-design-arch`）。

## 输入参数

```text
2-spec-check --module <module> [--profile <profile>]
```

| 参数        | 必填 | 说明                                                                 |
| ----------- | ---- | -------------------------------------------------------------------- |
| `--module`  | 是   | 本次活动唯一 key，定位 `xc/xtemp/<module>/`                            |
| `--profile` | 否   | 领域 profile；缺省时读 `xc/xtemp/change.yaml.project_profile` 推断 |

参数缺失处理：`--module` 缺失先向用户询问；`--profile` 缺省按 `change.yaml` 推断，推断不到再询问，不臆造。

## 执行

1. 定位 `xc/xtemp/<module>/`，确认存在 `spec_index.md` 与各 `spec_*.md`；缺失不报错中断，记为完整性 🔴 后继续。
2. **校验**：`read` `skills/spec-check-skill/SKILL.md` 并执行，透传 `--module`/`--profile`。**先跑机械探针**（`coverage_check.py` + `template/<profile>/spec-check/scripts/tpl-sc-script-check-refs.py`，软模式不阻断），再派 reviewer 做人读四维。报告骨架 `xc/knowledge/template/<profile>/spec-check/report.md`。产出 `spec_check_report.md` 与 `runtime/spec_check/mechanical.md`。校验阶段只读 spec，不提前改文件。
3. **反问确认（交互，必做）**：把校验判为不合理 / 存疑的需求逐条在对话里向用户反问，不能默默产报告就过：
   - 先给**校验摘要**：各类条目数、🔴/🟠/🟡 标红计数、需重点拍板的存疑项（尤其埋点等衍生项）。
   - 逐条反问：一句话问题 + 修复建议，请用户答「接受现状 / 需改 / 另定」。
   - 用户答复归类：
     - **接受现状 / 澄清即可** → 在 `spec_check_report.md` 记录裁决，继续放行。
     - **需改 / 另定（拍板了具体值）** → 在报告记录裁决后，**主 Agent 当场修订**对应 `spec_*.md` / `spec_index.md`（见 Step 4）。
   - 软模式语义不变：用户暂不回应也**照常放行**，报告标注"待确认"，提示后续补答。
4. **直接修订（有落位裁决才做）**：对 Step 3 里「需改 / 另定」的项，由**主 Agent**（非 reviewer 子 Agent）按用户拍板值改写：
   - 改对应类 `spec_*.md` 明细与 `spec_index.md` 中的实现功能 / 相关行；编号复用已有前缀规则，禁止无故改号。
   - 若改动了对玩家可见的行为或跨类链路（需求主干变化），再跑 `py -3 xc/tools/spec-clarify/build_clarify_preview.py xc/xtemp/<module>` 重渲 `澄清预览.html`；纯数值/措辞落位可跳过。
   - **不**产 `spec_decisions.yaml`，**不**回 `1-spec-clarify`。
5. **原则校验（本阶段 P0 硬拦）**：写 phase **之前**跑
   `py -3 xc/tools/common/tool-common-principle-run.py --module <module> --mode all --block-on-p0 --expect-phase checked`
   非 0 ⇒ **禁止** mark_phase。P1/P2 只汇报。人读四维标红仍不挡（见 Step 7）。
6. **收尾写阶段标记**：报告落盘、反问与修订处理完毕、原则 P0 通过后运行
   `py -3 xc/tools/spec-check/mark_phase.py --path xc/xtemp/change.yaml`
   把 `xc/xtemp/change.yaml.phase` 写为 `checked`（`3-design-arch` 闸门预检依据）。
7. **四维始终放行**：无论 spec-check 标红多少、反问是否全部回应，**需求语义**结论都为放行。仅在返回里提示"有 N 项标红 / M 项待用户答复 / K 项已修订"。原则 P0 仍硬拦（本步通常无产物 P0）。

## 输出

- 校验报告：`xc/xtemp/<module>/spec_check_report.md`（四维结论 + 标红清单 + 反问裁决 + 已修订说明，含放行声明）。
- 机械探针：`xc/xtemp/<module>/runtime/spec_check/mechanical.md`（软模式，不阻断）。
- 修订后的 `spec_*.md` / `spec_index.md`（仅当用户拍板需改时有变更；可选重渲 `澄清预览.html`）。
- 阶段标记：`xc/xtemp/change.yaml.phase = checked`。
- 返回结果必须包含：
  1. 报告路径
  2. 四维标红计数（🔴/🟠/🟡）与总览结论（🟢 通过 / 🟡 有标红）
  3. 是否已跑 `coverage_check.py` 及两道覆盖差集数
  4. **反问与修订结果**：哪些项用户接受现状 / 哪些已由本节点直接修订 / 哪些待答复
  5. 是否已写 `phase=checked`
  6. 明确「已放行进入 `3-design-arch`」，以及"待用户答复项数 / 已修订项数"

## 约束

- **软模式（人读四维）**：spec-check 标红不阻断；不得因四维标红拒绝放行。
- **原则 P0 硬拦**：写 `checked` 前 `--block-on-p0 --expect-phase checked`；本步通常无产物 P0。
- **校验只读、拍板后可写**：校验与反问前不改 spec；用户拍板「需改 / 另定」后，主 Agent 可改 `spec_*.md` / `spec_index.md`（及按需重渲预览）。reviewer 子 Agent 仍只出报告、不改文件。**禁止**把 `CFG-` 产物编号或线上字段名写回需求原文。
- **不回 1**：不再产 `spec_decisions.yaml`，不再提示 `1-spec-clarify --apply-decisions`。
- 报告结构唯一来源 `xc/knowledge/template/<profile>/spec-check/report.md`，不自创结构。

---
name: spec-check
description: "2-spec-check 节点的需求质量校验技能（软模式）：对 skills/spec-clarify-skill/SKILL.md 产出的 spec_*.md 做可实现性/一致性/完整性/冲突四维校验，发现不合理项以对话反问用户确认，拍板后由主 Agent 直接修订 spec，问题标红写入校验报告，但永不阻断——始终放行进入 3-design-arch。"
---

> DSH：本文件是编排正文，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。由对应 `commands/*.md` 确认参数后 `read` 本文件。脚本 cwd = 本技能 `resourceBase.path`。派发用 DSH `subagent` / `subagent_fork`。

# spec-check

> 对应流程节点 `2-spec-check`（需求校验 + 修订，软模式）。
> 一句话职责：把 `1-spec-clarify` 产出的结构化需求做一次体检，把"读不懂/接不上/缺/打架"的地方**标红**列成一份可复核的报告，并对**不合理项以对话反问用户**确认；用户拍板需改时**本节点主 Agent 直接修订** `spec_*.md`，**不拦路、不回 1**。

## 1. 硬规则（软模式语义）

- **只标红、不阻断**：无论发现多少问题、何种严重度，本节点都**放行**进入 `3-design-arch`。报告里的 🔴/🟠/🟡 是复核优先级，不是闸门。
- **🔴 必须反问**：凡 🔴 项**必须**在对话里向用户逐条反问；用户不答也放行，但须记「待答复」并写入报告头部「待确认」字段（下游 3 必读）。
- **机械优先**：数值/编号/覆盖差集/重复认领等能脚本查的，先跑 `coverage_check.py` **和** profile `spec-check/scripts/tpl-sc-script-check-refs.py`，**不要**让 reviewer 凭印象判悬空引用。机械探针含 `source_doc.md` 卫生（产物编号 / 线上字段名）时列入报告，**禁止把这些写法回写进需求原文**。
- **校验只读、拍板后可写**：反问前不回写 spec；用户拍板「需改 / 另定」后由**主 Agent** 当场修订（reviewer 只出报告）。修订只动 `spec_*.md` / `spec_index.md`，**禁止**把 `CFG-`/`FAN-` 等产物编号或线上 JSON 字段名写回需求原文。
- **不回 1**：不再产 `spec_decisions.yaml`。
- **结构来自模板**：`xc/knowledge/template/<profile>/spec-check/report.md`。
- **可复现**：同一套输入标红应稳定；口径见四维清单。

## 2. 输入与定位

1. 入参：`--module <module>`（必填）；`--profile` 可缺省，缺省时读 `xc/xtemp/change.yaml.project_profile` 推断。
2. 定位被校验目录 `xc/xtemp/<module>/`，加载：`spec_source.md`、`spec_index.md`、全部 `spec_*.md`（**类清单以该 profile `spec-clarify/bundle.yaml` 为准**；麻将无 `spec_track`，勿写死）。
3. 解析 `xc/knowledge/template/<profile>/spec-check/report.md` 作为报告骨架；读同目录 `bundle.yaml` 与 `rules/`（一类规范）。
4. **先跑机械探针（软模式，exit 恒 0）**：
   - `py -3 xc/tools/spec-clarify/coverage_check.py <spec_dir>`
   - `py -3 xc/knowledge/template/<profile>/spec-check/scripts/tpl-sc-script-check-refs.py --module-dir xc/xtemp/<module>`
   - 机械报告：`xtemp/<module>/runtime/spec_check/mechanical.md`（无脚本则记「profile 未提供机械探针」并继续）
5. 再派 reviewer。缺文件（如 `spec_index.md` 不存在）→ 记为 🔴「完整性」问题并继续（仍放行），不报错中断。

## 3. 四维校验口径

> 逐条 spec 过一遍，命中即起一条标红记录（维度 / 严重度 / 定位"文件+编号" / 问题 / 建议）。

### 3.1 可实现性（能否据此设计/编码）
- 命中条件：出现 `TBD`/`待定`/`待补`/`见文档`/`按需`/`等` 等模糊词，或残留 `{…}` 占位；数值类未落到 `CFG-xxx`。
- 严重度：影响可设计/可实现 → 🔴；有歧义但能猜 → 🟠；措辞小瑕疵 → 🟡。

### 3.2 一致性（跨类引用 / 编号）
- 命中条件：①「依赖↔被引用」不镜像（A 依赖 B 但 B 的被引用没有 A）；②引用的编号在 `spec_index.md` 不存在（悬空引用）；③同一编号在不同文件语义漂移。
- 严重度：悬空引用/编号冲突 → 🔴；单向引用未镜像 → 🟠。

### 3.3 完整性（覆盖 / 无占位 / 无空节）
- 机械兜底：先跑 `coverage_check.py`，再跑 `template/<profile>/spec-check/scripts/tpl-sc-script-check-refs.py`（悬空引用 / index 缺口 / TBD）
  - 硬缺口 → 🔴
  - `runtime/spec_coverage_soft_warn.md` 中多类重复认领 / 摘录过短 → 至少 🟠（提示人复核归类/浅切）
  - `runtime/spec_check/mechanical.md` 有 `SC-MECH-*` → 一致性/可实现性至少对照列入报告，禁止忽略
- 人工补查：模板占位 `{…}` 残留、空小节、`change.yaml` 身份字段缺失。

### 3.4 冲突（跨类 / 同类矛盾）
- 命中条件：规则与结算口径相互打架；同一可调值在不同类取值矛盾；状态流转有死结/二义；准入与规则互斥。
- 严重度：导致无法实现的硬矛盾 → 🔴；口径需对齐 → 🟠。

## 4. 反问确认（交互）

- 校验产出标红后，把**判为不合理 / 存疑的需求**逐条在对话里向用户反问（一句话问题 + 建议），请其拍板。
- 用户答复归类处理：
  - **接受现状 / 澄清即可**：在 `spec_check_report.md` 记录裁决，继续放行。
  - **需改 / 另定（拍板了具体值或需固化落位）**：在报告记录裁决后，进入 §5.2 直接修订。
- 用户暂不回应也**照常放行**，但报告头部 **「待确认 🔴 数」必须 >0 时醒目写出**，返回摘要同样带该数字。

## 5. 产出

### 5.1 校验报告 `spec_check_report.md`

1. 按 `report.md` 骨架填出校验报告，落盘 `xc/xtemp/<module>/spec_check_report.md`：
   - **报告最顶部**（元信息前或紧随其后）：`待确认 🔴：N` + 待答复编号列表（N=0 写「无」）。此字段供 `3-design-arch` **必读**。
   - 总览结论表（四维 × 🔴🟠🟡 计数）+ **放行声明**（永远放行；若 N>0 须写「含待确认」）。
   - 「标红问题清单」汇总表；四维明细各一节。

### 5.2 直接修订（有落位裁决才做）

- 触发：§4 反问里出现「用户拍板了具体值 / 需固化落位」的裁决（`需改 / 另定`）。全部「接受现状」则**跳过**本步。
- 执行者：**主 Agent**（非 `xc_reviewer` 子 Agent）。
- 动作：
  1. 按拍板值改写对应类 `spec_*.md` 明细，并同步 `spec_index.md` 中该编号的「实现功能」等行。
  2. 编号复用已有前缀规则；禁止无故改号；跨类引用一并改到实值，禁止留占位。
  3. 若改动了对玩家可见的行为或跨类链路（需求主干变化），再跑 `py -3 xc/tools/spec-clarify/build_clarify_preview.py xc/xtemp/<module>` 重渲 `澄清预览.html`；纯数值/措辞落位可跳过。
- **不**产 `spec_decisions.yaml`，**不**回 `1-spec-clarify`。
- 与报告的分工：报告 §2「反问裁决」列登记全部裁决（含接受现状 / 已修订 / 待答复）。

### 5.3 收尾与返回

1. **收尾写阶段标记**：报告落盘、修订处理完毕后运行 `py -3 xc/tools/spec-check/mark_phase.py --path xc/xtemp/change.yaml`，把 `xc/xtemp/change.yaml.phase` 写为 `checked`（`3-design-arch` 闸门预检依据）。
2. 返回：报告路径、四维标红计数、**待确认 🔴：N**、结论（🟢/🟡）、是否已跑覆盖脚本、反问/修订结果、`phase=checked`、明确「已放行」。

## 5.A 子 Agent 引用：xc_reviewer

完整角色定义、标准 Prompt 模板、输入/输出契约、四维校验详细口径、验收清单见仓库参考文档：

**[`agents/xc_reviewer.md`](../../../agents/xc_reviewer.md)**

派发约定（与文档同步）：

- xc-flow `DSH `subagent``，把上述文档"标准 Prompt 模板"章节全文注入 prompt 字段
- spec-check 是单 phase 串行任务（一个 reviewer 子 Agent 即可覆盖所有 spec_*.md），无需并发
- reviewer **只出报告、不改 spec**；落位修订由主 Agent 在反问后执行
- 失败处理：报告生成失败 → 重跑；最多 2 次重试后人工介入
- 覆盖脚本：调用前先跑 `xc/tools/spec-clarify/coverage_check.py` 拿机械差集结果，作为完整性维度的输入
- 引用探针：调用前先跑 `template/<profile>/spec-check/scripts/tpl-sc-script-check-refs.py`，把 `runtime/spec_check/mechanical.md` 交给 reviewer（悬空引用禁止凭印象）

## 6. 边界

- 不做架构可行性深判（那是 `3-design-arch`）。本节点只判「需求自身是否说清楚、内部是否自洽」，并在用户拍板后落位修订。
- 不替代人工对齐：报告是复核输入，不合理项以对话反问用户为准。
- 首轮提取仍属 `1-spec-clarify`；本节点不做整套重抽。

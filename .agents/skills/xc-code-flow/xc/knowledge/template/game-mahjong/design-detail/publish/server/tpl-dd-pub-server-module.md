<!--
@xc.asset id: tpl-dd-pub-server-module
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: tpl-dd-pub-server-module
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# {模块标题}（`{ModuleId}`）

> 逻辑侧 L1：**单真源**，同时给人读与 AI/写码（通则 §15b 人机分层）。
> 落点：`.xflow/xc/xtemp/<module>/design/server/{file}`
> 契约：`hld.md`；规则：`spec_*.md`。禁止完整 C++；禁止贴短卡全文。

## 0. 人读摘要

> **强制 · 标题字面稳定**（闸门/切片按此标题识别）。**≤15 行**正文；**禁止**本区写 `### FN-*` 实现步骤。
> 人通读只看本节；写码/task 再下钻 §1/§2。

- **职责**：一句话说明本模块干什么
- **相对框架差异**：无差异写「①全复用 / 无 override」；有差异列 3～8 条（只写增量）
- **关键口径**：（可选）1 条关键规则或 1 个数值例指针
- **下钻**：有 FN 时写 `见 §2 FN-…`；①模块写「无 FN，焊装见 M-flow」

## 1. 清单

> 给人扫一眼 + 给 AI 索引。① 行写 `①无override` / `①父类覆盖：SPEC`，**不展开步骤**。
> **标题字面必须是 `## 1. 清单`**（闸门识别）；子节可用 `### 模块范围` / `### 函数清单` / `### Step 表`。

### 模块范围

| 项 | 内容 |
| --- | --- |
| ModuleId | `{ModuleId}` |
| 主要 SPEC 前缀 | … |
| 关联 L0 章节 | §… |
| code 落点 | `common_game/…` / `<game>_server/…` |

### 函数清单

> **仅 ②/③**。① 复用写在 Step/API 表或 `①父类覆盖：…`（通则 §15b）。
> ①全复用模块：本表写「无 FN」即可，**禁止**再开 `## 轴说明` 长文（指针回 `M-flow` / 本模块 §0）。

| FN ID | 符号 | 策略 | SPEC | 摘要 |
| --- | --- | --- | --- | --- |
| FN-…-01 | `Class::Method` | ②/③ | … | … |

（Step/API/字段等清单表按模块需要接在本节；须在 **`## 1. 清单`** 之下。）

## 2. 函数蓝图

> 给 AI / task / 写码。人默认不读。**仅 ②/③** 开 `### FN-*`。
> **有 FN 时标题字面必须是 `## 2. 函数蓝图`**。步骤里助手名须同文件已声明；番型 `kFT…=数值` 沿用 hld §6。

### FN-{module}-01 `ClassName::MethodName`

| 项 | 内容 |
| --- | --- |
| 路径 | `…/xxx.cpp` |
| 策略 | ②override / ③新建（禁止①） |
| 签名意图 | … |
| SPEC | … |
| 调用 | … |
| ①②③依据 | 为何不能① |

**实现步骤**：

1. …
2. …
3. …
4. …
5. …

## 3. 禁令与闸门锚点（可选 · 短）

> 只写**本模块真约束** 3～8 条；禁止复述通则/短卡全文。无则整节可省略。

- …

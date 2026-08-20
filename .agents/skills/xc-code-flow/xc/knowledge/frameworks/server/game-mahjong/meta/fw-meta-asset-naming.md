<!--
@xc.asset id: fw-meta-asset-naming
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: xc 麻将链路知识库 / skill / 脚本统一命名与文件头规范（设计稿，W0）
@consumers: AGENTS.md, skills/design-arch-skill/SKILL.md, skills/design-detail-skill/SKILL.md, skills/task-skill/SKILL.md, skills/code-implement-skill/SKILL.md
@note: W1～W3 已落地；详见 rename-map
-->

# 资产命名规范（game-mahjong · W0）

> **状态**：W1～W4/W5 已落地（`fw-*` / `tpl-*` / `gate-*` / `tool-*` + 索引收尾）；旧 tools 文件名保留 shim；`commands/` / `skills/` / `bundle.yaml` 文件名仍冻结。
> **对照表**：[fw-meta-asset-naming-rename-map.md](fw-meta-asset-naming-rename-map.md)
> **目标**：路径/文件名全英文；文件名强制短前缀，脱离目录也能一眼看出归属；内容带归属注释。

## 0. 决策摘要

| 项 | 选择 |
| --- | --- |
| 策略 | 完整规范 + 批量重命名（兼容别名过渡） |
| 文件名语言 | 全英文 `kebab-case`；中文只出现在标题/正文 |
| 归属载体 | 文件名强制层码（+ 阶段码等）前缀 |
| 覆盖范围 | 麻将链路；**不含** `activity-go` 等其他 profile |
| 方案 | **层码 + 阶段码双前缀** |

## 1. 硬边界（禁止本波改动）

### 1.1 冻结入口与平台契约

一律 **不改名、不改结构、不强制加 `@xc.asset` 头**：

| 冻结项 | 说明 |
| --- | --- |
| `commands/**` | **全部** 阶段入口（含 3～6），保持 `N-<stage>.md` |
| `skills/**` | **全部** 编排正文（含 design-arch/detail/task/code-implement） |
| `bundle.yaml` | 各 stage 的 bundle 文件名与内容结构本波不动（引用路径随 docs/scripts 改名再改） |
| `0/1/2` 阶段 template | `template/.../spec-clarify/**`、`spec-check/**` |
| `SKILL.md` / 根 `README.md`（平台固定名） | 不改名 |

词表中的 `cmd` / `sk` / `sc` / `skc` 仅作分类说明或未来可推广，**不纳入本波重命名清单**。

### 1.2 冻结产物名（xtemp 契约）

| 产物 | 稳定名 |
| --- | --- |
| 概要设计主产物 | **`hld.md`**（禁止改名） |
| 1/2 阶段产物 | `spec_*.md`、`澄清预览.html`、`spec_check_report.md` 等保持现状 |
| 详细设计索引 | `design_server.md` / `design_client.md` |
| 模块切片 | `M-<topic>.md` |
| 任务清单 | `task_server.md` / `task_client.md`（及兼容壳 `task.md`） |

> design-arch 的 **知识 / 模板文档 / tools 脚本** 可以改名；**`commands/` / `skills/` / `bundle.yaml` / 产物名（尤其 `hld.md`）** 不可改。

## 2. 词表

### 2.1 层码（Layer）— 文件名第一段，必选

| 码 | 归属 | 说明 |
| --- | --- | --- |
| `cmd` | `commands/` | 分类用；**本波不改名** |
| `sk` | `skills/` | 分类用；**本波不改名** |
| `tool` | `.xflow/xc/tools/` | 与 profile 无关的流水线引擎 |
| `tpl` | `knowledge/template/game-mahjong/` | profile 模板（rules/publish/scripts…；**不含** `bundle.yaml`） |
| `fw` | `knowledge/frameworks/**/game-mahjong/` | 框架事实 / 短卡 / meta |
| `gate` | `template/.../code-implement/scripts/g*.py` | 写码闸门（与普通 check 脚本区分） |

### 2.2 阶段短码（Stage）

| 短码 | 节点 / 目录 | 本波 |
| --- | --- | --- |
| `sc` | `1-spec-clarify` | 冻结 |
| `skc` | `2-spec-check` | 冻结 |
| `da` | `3-design-arch` | 可改知识侧；产物名冻结 |
| `dd` | `4-design-detail` | 启用 |
| `tk` | `5-task` | 启用 |
| `ci` | `6-code-implement`（编排正文 `skills/code-implement-skill/SKILL.md`） | 启用 |

无阶段归属（如通用 `fw` 短卡、`tool/common`）可省略 stage。

### 2.3 领域短码（Domain）

| 短码 | 含义 |
| --- | --- |
| `mah` | 麻将对局（server `game-mahjong`） |
| `mahcli` | 麻将客户端 frameworks（预留） |
| `meta` | 跨阶段硬约束 / 规则分类 / 传播 / 本命名规范 |

### 2.4 角色段（Role）— 主要用于 `tpl`

| 角色 | 目录含义 |
| --- | --- |
| `rule` | `rules/` |
| `pub` | `publish/` |
| `xspec` | `extract-spec/` |
| `script` | `scripts/`（非 gate） |

固定平台名（冻结）：`bundle.yaml`、`SKILL.md`、命令文件、skill 目录 — **不改名、不强制文件头**。

## 3. 命名公式

```text
<layer>[-<stage>][-<domain>][-<role>][-<nn>][-<name>][-<qualifier>].<ext>
```

规则：

- 全小写 `kebab-case`，段用 `-` 连接
- `nn` 为两位序号（仅人读文档需要排序时）
- `qualifier`：`short` / `full` 等
- **禁止**：中文文件名、空格、下划线作路径分隔、U+200C 等不可见字符

### 3.1 分资产公式

| 资产 | 公式 | 示例 | 本波 |
| --- | --- | --- | --- |
| Phase 入口 | 保持 `N-<stage-name>.md` | `4-design-detail.md` | **冻结** |
| Workflow | 保持 `skills/<name>-skill/SKILL.md` | `skills/design-detail-skill/SKILL.md` | **冻结** |
| `bundle.yaml` | 固定名 | `bundle.yaml` | **冻结** |
| Tools 引擎 | `tool-<stage>-<verb>-<object>.py` | `tool-dd-check-design-md.py` | 启用 |
| Tools 公共 | `tool-common-<name>.py` | `tool-common-lane-lib.py` | 启用 |
| Template 文档 | `tpl-<stage>-<role>-[<nn>-]<name>.md`（跨端专属文件须含 `-server`/`-client`） | `tpl-dd-rule-01-server-overview.md` | 启用 |
| Template 非闸门脚本 | `tpl-<stage>-script-<name>.py` | `tpl-da-script-scaffold-game.py` | 启用 |
| Gate | `gate-g<n>-<name>.py` | `gate-g1-placement.py` | 启用 |
| Frameworks 主题分册 | `fw-mah-<topic>.md` | `fw-mah-flow.md` | 启用 |
| Frameworks 短卡 | `fw-mah-<topic>-short.md` | `fw-mah-proto-short.md` | 启用 |
| Frameworks 详版 | `fw-mah-<topic>-full.md` | `fw-mah-fantype-full.md` | 启用 |
| Frameworks meta | `fw-meta-<name>.md` | `fw-meta-rule-class-map.md` | 启用 |

### 3.2 目录名

本波 **优先改文件名**；`design-detail/`、`mahs/`、`tools/design-detail/` 等目录名可留待后续波次，避免与加载器/bundle 路径一次全炸。

## 4. 文件头注释（受规范文件必填）

`@xc.asset id` **必须等于文件名 stem**（不含扩展名）。

### 4.1 Markdown

```markdown
<!--
@xc.asset id: fw-mah-proto-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: <一句话用途>
@consumers: skills/design-arch-skill/SKILL.md, skills/design-detail-skill/SKILL.md, skills/code-implement-skill/SKILL.md
-->
# Proto Short — 协议分层硬约束
```

### 4.2 Python

```python
# @xc.asset id: tool-dd-check-design-md
# @layer: tool
# @stage: dd
# @profile: -                 # 引擎脚本用 -；tpl/gate 填 game-mahjong
# @purpose: Validate design_server.md / M-* for design-detail lane
# @owners: tools/design-detail
```

### 4.3 其他

| 位置 | 要求 |
| --- | --- |
| 目录 `README.md` | 资产 id 索引；迁移期含 `legacy` 列 |
| `domain_cards_map.yaml` | 可加顶部注释；短卡 id 双写（见 §5） |
| `bundle.yaml` | **不改**（路径引用随 docs/scripts 改名再改字段值即可） |
| Python docstring | 首段复述 purpose |
| 冻结文件（`commands/` / `skills/` / `bundle.yaml` / `hld.md` / 0～2） | 不强制新头 |

## 5. 兼容与引用

| 机制 | 规则 |
| --- | --- |
| `commands/` / `skills/` / `bundle.yaml` | 名称冻结；只更新其内部对已改名知识/脚本的路径引用 |
| Tools | `tools/<stage>/` 目录暂不改，只改脚本文件名 |
| 短卡 id | `domain_cards_map` 双写：新 id = 文件 stem；旧 id（如 `fw-mah-proto-short`）映射到新 id |
| 正文引用 | 优先 asset id，其次相对路径 |

## 6. 迁移波次

| Wave | 内容 | 验收 |
| --- | --- | --- |
| **W0** | 本规范 + rename map | 文档审过（当前） |
| W1 | `fw-*` + 文件头；短卡 map 双写 | 引用可解析 |
| W2 | `tpl-da/dd/tk/ci-*`（文档/脚本）+ `gate-*`；**跳过** `bundle.yaml` | 既有 `bundle.yaml` 仍能加载（仅更新其中路径字段） |
| W3 | `tool-da/dd/tk/ci-*` + `tool-common-*` | `py -3` 关键入口可用 |
| W4 | 清遗漏引用、同步 skill/command **内路径**（不改文件名） | **done** |
| W5 | 更新 AGENTS / meta / README 索引 | **done** |

**每波纪律**：改名 + 文件头 → 改引用 → 跑相关 check/smoke → 更新 rename map 状态列。

## 7. 成功标准

1. 新文件名可直接读出 layer（及 stage，若有）
2. 受规范文件有 `@xc.asset` 且 id = stem
3. commands / skills / `bundle.yaml` / 0～2 / `hld.md` 等冻结项零改名
4. 麻将 3～6 链路在兼容别名期内可跑通

## 8. 附录：xtemp 产物（非强制前缀）

运行时产物 **不套** `fw-/tpl-/tool-` 前缀，继续使用上表稳定契约名，避免与知识资产混淆。

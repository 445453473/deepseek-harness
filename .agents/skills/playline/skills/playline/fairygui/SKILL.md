---
name: fairygui
description: FairyGUI 工程的查看、校验与发布工作流。当用户提到 FGUI / FairyGUI 工程的查看结构、检查问题、发布到目录，或要求组合执行 inspect → validate → publish 时使用。validate 出现 error 时阻断 publish。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# FairyGUI Workflow

处理 FairyGUI 工程任务时优先使用 FairyGUI 专用工具，不要用 shell 手动调用 fairygui-tools.mjs。

## 能力映射

| 需求 | 调用 tool |
| --- | --- |
| 查看 / 分析工程结构 | fairygui_inspect |
| 检查 / 校验工程问题 | fairygui_validate |
| 发布 / 导出到目录 | fairygui_publish |

## 推荐执行顺序

1. inspect（可选）：了解工程结构、package / 资源分布
2. validate：检查 error / warning
3. publish：发布到指定输出目录

## 关键规则

- validate 出现 error（exit code 非零）：报告错误，不要继续 publish
- validate 只有 warning / info（exit code 为 0）：报告后可继续 publish
- publish 成功标志：stdout 末行出现 `Done! Output:` 或 `Published N package(s)`
- `Sharp not available — atlas PNGs will NOT be generated` 是已知限制（单文件工具未内置 sharp），atlas 只做布局不生成 PNG，但 .fui 二进制与音频正常发布，不算失败

## 工作流示例

用户说"检查一下这个 FGUI 工程，没问题的话发布到 xxx"：

1. 调 `fairygui_inspect` → 报告工程结构
2. 调 `fairygui_validate` → 检查 error
   - 有 error → 报告错误并停止，不执行 publish
   - 无 error（只有 warning / info）→ 报告后继续
3. 调 `fairygui_publish`（projectPath + outputPath）→ 发布到指定目录
4. 报告发布结果（成功 / 失败 + 输出目录 + warning）

## 参数

- inspect / validate：仅需 `projectPath`（.fairy 文件或工程根目录）
- publish：需要 `projectPath` + `outputPath`

## 约束

- 不要使用 shell 手动调用 fairygui-tools.mjs
- 优先使用 fairygui_inspect / fairygui_validate / fairygui_publish 三个专用 tool
- 输入可以是 .fairy 文件路径或工程根目录（工具会自动发现 .fairy 文件）

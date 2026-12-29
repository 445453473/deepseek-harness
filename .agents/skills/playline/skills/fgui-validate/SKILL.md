---
name: fgui-validate
user-invocable: true
description: "检查 FairyGUI 工程（错误/警告/信息）"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


验证 FairyGUI 工程：$1

执行：

!`node host-tools/runtime/fairygui-tools.mjs validate "$1" --throw-on-error`

输出：

- 是否通过（成功标志：stdout 出现 `Validation: OK`；命令 exit code 非零表示存在 error）
- Errors / Warnings / Infos 数量
- 出错组件 / 出错资源（逐条列出）

判断规则：

- 存在 error（exit code 非零）：报告错误，不要继续后续发布操作
- 只有 warning / info（exit code 为 0）：报告后可继续后续操作

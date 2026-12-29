---
name: fgui-publish
user-invocable: true
description: "发布 FairyGUI 工程到指定目录"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


请发布 FairyGUI 工程。

源工程：$1

输出目录：$2

执行：

!`node host-tools/runtime/fairygui-tools.mjs publish "$1" --output "$2"`

根据执行结果报告：

- 是否发布成功（成功标志：stdout 末行出现 `Done! Output:` 或 `Published N package(s)`）
- 源工程路径
- 输出目录
- warning
- error

注意：`Sharp not available — atlas PNGs will NOT be generated` 是已知限制（单文件工具未内置 sharp），atlas 只做布局不生成 PNG，但 .fui 二进制与音频仍正常发布，不算失败。

如果命令执行失败（exit code 非零），不要假装成功。

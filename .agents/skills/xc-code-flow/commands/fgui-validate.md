---
description: "检查 FairyGUI 工程（错误/警告/信息）"
---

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

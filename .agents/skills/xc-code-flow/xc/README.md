# X Code Flow（DSH 技能本体）

本目录是 `xc-code-flow` 技能里的 `xc/`：工具脚本、知识库、流程定义。

- 技能入口：上一级 `SKILL.md`（DeepSeek Harness 只加载这一份）
- 阶段入口：`../commands/`
- 编排正文：`../skills/`
- 子 Agent：`../agents/`
- 工作区根：`workspace.root`（相对本目录）。`doc/` `xtemp/` `xcodeDev/` `xref/` 在工作区，不在本技能里

指定工作区：

```sh
# cwd = 技能根（SKILL.md 所在目录）
py -3 xc/tools/set_xtemp.py <工作区根>
```

旧 OpenCode 仓布局是 `.xflow/xc/`；脚本同时认 `xc/` 与 `.xflow/xc/`。

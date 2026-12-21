---
name: xc-code-flow
description: 玄武开发流水线总入口。可跑完整流程，也可只点名其中一个大步骤。
user-invocable: true
---

# xc-code-flow

技能包根是本文件所在目录。实施目录是当前会话工作区。

## 单独调用

斜杠菜单只保留大步骤和独立命令：

- 全流程：`/xc-flow`
- 阶段：`/0-init-env`、`/1-spec-clarify`、`/2-design-arch`、`/3-design-detail`、`/4-code`、`/5-test-rule`、`/6-test-verify`
- 其它命令：`/clean-stage`、`/fgui-inspect`、`/fgui-publish`、`/fgui-validate`、`/mahjong-local-dev-stack`、`/schedule`、`/verify-code`、`/xc-profile`、`/xf-implement`

阶段内部的子技能放在对应大步骤目录里，例如 `skills/1-spec-clarify/spec-clarify-skill/`。大步骤按文件路径读取它们，不出现在斜杠菜单。只做一步时，加载对应大步骤并按其正文执行，不要自动进入下一阶段。

## 目录

| 路径 | 归属 | 内容 |
|---|---|---|
| `skills/<大步骤>/` | 技能包 | 大步骤可斜杠调用；子技能放在该大步骤目录内 |
| `commands/` | 技能包 | 阶段命令正文 |
| `xc/tools/` | 技能包 | 脚本 |
| `xc/knowledge/` | 技能包 | 知识库与模板 |
| `xc/profiles/` | 技能包 | profile |
| `xc/doc/` | 技能包 | 默认配置和需求，工作区缺失时由第一步补进去 |
| `plugins/index/workflow/` | 技能包 | 验收等步骤点名的工作流脚本 |
| `host-tools/` | 技能包 | FairyGUI 检查、发布脚本 |
| `<工作区>/doc/` | 工作区 | 需求与 `xc_spce_info.json` |
| `<工作区>/xtemp/` | 工作区 | 阶段产物、日志、`change.yaml` |
| `<工作区>/xcodeDev/` | 工作区 | 生成和修改的代码 |
| `<工作区>/xref/` | 工作区 | 对照源码 |

脚本用 `py -3 <技能包根>/xc/tools/...`。cwd 保持会话工作区。禁止把产物、日志、代码写进技能包或 harness。

执行时只读技能包，以及当前工作区的 `doc/`、`xtemp/`、`xcodeDev/`、`xref/`。不读取其它工程，不调用 OpenCode，不读取 `D:\documents\opencode` 或用户目录下的 OpenCode 日志。

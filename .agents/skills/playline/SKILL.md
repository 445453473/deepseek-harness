---
name: playline
description: playline 总入口。可跑完整流程，也可只点名其中一个大步骤。
user-invocable: true
---

# playline

这是 DSH 技能包，不是插件。启动方式只有 harness：先开 DSH，再在当前会话里调用本技能。不要另开 8766 进度页当入口。

技能包根是本文件所在目录。实施目录是当前会话工作区。身份文件路径是 `<工作区>/run/change.yaml`。内容包固定在 `<工作区>/packs/<project_profile>/`。

## 怎么启动

1. 打开已经在跑的 DSH Web。默认地址是本机 `http://127.0.0.1:3080/`。
2. 选中实施工作区。斜杠技能由已启动的 DSH 提供，工作区不放技能包。
3. 在该会话输入 `/playline` 或某一个阶段技能。开工准备由 `/playline` 自动执行，不必先跑 `/ready-host`。

只有需要重建，或 3080 被旧进程占住时，才运行 `tool/dev-web.bat` 或 `tool/restart-web.bat`。

需求澄清是流程第 1 阶段的前半段，技能名是 `/structure-spec`。原文放在工作区 `req/source/requirement.md`，基线读 `packs/<project_profile>/specs/`，编号卡发布到 `spec_info.spec_path`。`spec_path` 里已经有 `ST-*.md` 时，这一步结束，不覆盖已有卡。只做澄清时直接执行 `/structure-spec`，不要启动 `xc-spec-clarify` 的网页。

DSH 自己的会话、技能、子 Agent、提问、待办、文件和终端都保留。阶段在当前 DSH 会话里执行。

## 单独调用

斜杠菜单只保留大步骤和独立命令：

- 全流程：`/playline`，缺省从 1 需求跑到 6 验收
- 连续几步：`/playline --from 1 --to 2`，阶段号是 1 需求、2 概要、3 详设、4 写码、5 自动测试、6 验收
- 阶段：`/structure-spec`、`/lock-brief`、`/freeze-contract`、`/write-blueprint`、`/land-source`、`/replay-table`、`/accept-build`
- 可选：`/ready-host` 只在需要单独重拉工程或复查身份时手动执行
- 其它命令：`/reset-run`、`/fgui-inspect`、`/fgui-publish`、`/fgui-validate`、`/mahjong-local-dev-stack`、`/schedule`、`/verify-code`、`/play-profile`、`/land-patch`

阶段内部的子技能放在对应大步骤目录里，例如 `skills/lock-brief/brief-skill/`。大步骤按文件路径读取它们，不出现在斜杠菜单。只做一步时，加载对应大步骤并按其正文执行，不要自动进入下一阶段。

## 目录

| 路径 | 归属 | 内容 |
|---|---|---|
| `skills/<大步骤>/` | 技能包 | 大步骤可斜杠调用；子技能放在该大步骤目录内 |
| `commands/` | 技能包 | 阶段说明副本；执行以对应 `skills/<阶段>/SKILL.md` 为准 |
| `scripts/` | 技能包 | 引擎脚本 |
| `pack-standard/` | 技能包 | 内容包规范和范例 |
| `defaults/` | 技能包 | 空身份模板；缺字段就停 |
| `host-tools/` | 技能包 | FairyGUI 检查、发布脚本 |
| `<工作区>/packs/<type>/` | 内容 | 该类型的知识库、模板、profile、阶段 yaml |
| `<工作区>/req/` | 需求 | 本局身份、原文、编号卡。不放进内容包 |
| `<工作区>/req/xc_spce_info.json` | 需求 | 本局身份 |
| `<工作区>/req/source/` | 需求 | 本局原文，主文件 `requirement.md` |
| `<工作区>/req/<spec_path>/` | 需求 | 编号卡。澄清写出后，后续阶段当输入读 |
| `<工作区>/xcodeDev/` | 代码 | 可手改。生成后的修 bug 也改这里。对照骨架也在这里 |
| `<工作区>/run/` | 生成 | 阶段产物、日志、`change.yaml` |

内容包规范见 `pack-standard/STANDARD.md`。检查命令：

```text
py -3 <技能包根>/scripts/common/tool-common-check-pack.py
```

脚本用 `py -3 <技能包根>/scripts/...`。cwd 保持会话工作区。禁止把产物、日志、代码写进技能包或 harness。

执行时读技能包，以及当前工作区的 `packs/`、`req/`、`run/`、`xcodeDev/`。不读取其它工程，只检查 phase 字段，不读取 `D:\documents\dsh` 或用户目录下的 DSH 日志。

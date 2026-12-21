# xc-code-flow 目录规范

本目录是完整技能包。迁移内容只放在这里，不拆到其它目录。

## 技能包

```text
xc-code-flow/
  SKILL.md          总入口
  README.md         本规范
  skills/<大步骤>/           可斜杠调用的大步骤，必须有 SKILL.md
  skills/<大步骤>/<子技能>/  该步骤内部子技能，必须有 SKILL.md
  commands/         阶段命令正文
  xc/tools/         脚本
  xc/doc/           默认配置和需求，首次执行时补进工作区
  xc/knowledge/     知识库
  xc/profiles/      profile
  xc/AGENTS.md
  xc/flow.yaml
  plugins/index/workflow/  验收等步骤点名的工作流脚本
  host-tools/       FairyGUI 检查、发布脚本
```

技能名使用 kebab-case，与目录名一致。大步骤放在 `skills/<大步骤>/`，子技能放进对应大步骤目录，不把正文散落到技能包外面。

斜杠菜单只列出大步骤和独立命令。Harness 的技能发现只扫一层目录，收进大步骤后的子技能不会单独出现在菜单里。大步骤按文件路径读取子技能。

## 工作区

当前会话选中的工作区就是实施目录：

```text
<工作区>/
  doc/        需求输入
  xtemp/      阶段产物和日志
  xcodeDev/   代码
  xref/       对照源码
```

技能包只读。脚本通过当前工作目录或环境变量 `XC_WORKSPACE` 定位工作区。工作区不是 harness 仓库，也不是本技能包。

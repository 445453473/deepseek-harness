# playline 目录规范

本目录是引擎技能包。游戏知识库、模板、profile 和阶段 yaml 放在工作区内容包，不放进 harness。

## 启动

用 harness 启动，不另开进度页：

1. 打开已经在跑的 DSH Web，默认 `http://127.0.0.1:3080/`。只有需要重建，或 3080 被旧进程占住时，才运行 `tool/dev-web.bat` 或 `tool/restart-web.bat`。
2. 选中工作区。
3. 会话里执行 `/playline` 或阶段技能。`/playline` 缺省从需求跑到验收。开工准备由 `/playline` 自动执行。需求澄清用 `/structure-spec`，它也是 `/playline` 第 1 阶段的前半段。

## 技能包

```text
playline/
  SKILL.md
  README.md
  skills/<大步骤>/
  commands/
  scripts/
  pack-standard/     内容包规范和范例
  defaults/          空身份模板
  host-tools/
  AGENTS.md
  flow.yaml
```

## 内容包

固定位置：

```text
<工作区>/packs/<type>/
```

`<type>` 等于 `req/xc_spce_info.json` 的 `project_profile`。规范见 `pack-standard/STANDARD.md`，范例见 `pack-standard/example/`。

## 工作区

```text
<工作区>/
  packs/<type>/   内容：该类型知识库、模板、profile、阶段 yaml
  req/            需求：本局身份、原文、编号卡
    xc_spce_info.json
    source/requirement.md
    <spec_path>/  本局编号卡
  xcodeDev/       代码，可手改。对照骨架也在这里
  run/            生成：阶段产物、日志、change.yaml
    <game_id>/spec-structure/   需求澄清工作目录
```

技能包只读。脚本通过当前工作目录或环境变量 `PLAYLINE_WORKSPACE` 定位工作区。

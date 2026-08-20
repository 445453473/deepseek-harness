<!--
@xc.asset id: tpl-cc-rule-02-isolation
@layer: tpl
@stage: common/cc
@profile: game-mahjong
@purpose: isolation from gates and principle-check
@consumers: completeness-check-skill
-->

# 与现有闸门 / 原则校验隔离（强制）

本模块与 G1–G10 / `principle-check` **并行、互不改对方文件**。

1. **不改** `gate-g*.py`、`check_*_md.py`、既有错误码。不新增 G 闸门。
2. **不挂** 进其它 stage 的 `bundle.yaml.validation.tools`。本包在 `common/`，禁止与 1～6 阶段目录平级。
3. 报告只写 `runtime/completeness_check/`（`report.md` 人读完整版，`report_ai.md` AI 精简版只列未齐套），**禁止**写 `runtime/gates/`。
4. **独立命令**默认不阻断 `mark_phase`。本模块默认不进 1–6 写 phase 前硬拦（那是 `principle-check` 的职责）。
5. 写码热路径（`task_server.md`、`runtime/tasks/`、`src/game_*`、短卡、code-implement-skill）本模块只读产物、不改。
6. 不改 `change.yaml.phase`。

闸门问「这张卡改没改错文件」。原则校验问「是否符合设计原则」。本模块问「需求落点在生成代码里齐不齐」。

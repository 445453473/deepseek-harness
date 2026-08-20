<!--
@xc.asset id: tpl-pc-rule-02-isolation
@layer: tpl
@stage: common/pc
@profile: game-mahjong
@purpose: isolation from existing gates
@consumers: principle-check-skill
-->

# 与现有闸门隔离（强制）

本模块与 G1–G10 / `check_hld` / `check_design` / `check_task` **并行、互不改对方文件**。

1. **不改** `gate-g*.py`、`check_*_md.py`、既有错误码。不新增 G11。
2. **不挂** 进其它 stage 的 `bundle.yaml.validation.tools`（那是闸门调度表）。本包在 `common/`，禁止与 1～6 阶段目录平级。
3. 报告只写 `runtime/principle_check/`，**禁止**写 `runtime/gates/`。
4. **独立命令**默认不阻断 `mark_phase`。**1–6 各阶段交付**在写 phase 前跑 `--block-on-p0 --expect-phase <即将写入的 phase>`：本阶段 **P0 硬拦**（禁止 mark_phase）；P1/P2 只汇报。这不是 G 闸门，也不进 `flow.yaml` / 各 stage `validation.tools`。
5. 写码热路径（`task_server.md`、`runtime/tasks/`、`src/game_*`、短卡、code-implement-skill）本模块只读产物、不改。
6. `PC-ART-04` 编号**并集**：`clarified`/`checked` 不检；`architected`/`detailed` 为 P1；`tasked`/`implemented` 为 P0。`PC-ART-08` design 单层缺口始终 P1（不升 P0）。`PC-ART-09` task「覆盖:」与 `check_task_md` 同语义豁免，`tasked` 起 P0。`PC-ART-10` 上游产物过期为 P1（不回退 phase）。2-spec-check **人读四维**仍软放行。

闸门问「这张卡改没改错文件」。本模块问「是否符合设计原则」。

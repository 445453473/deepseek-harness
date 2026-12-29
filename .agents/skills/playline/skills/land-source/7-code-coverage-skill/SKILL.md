---
name: 7-code-coverage-skill
description: >
  第 6 步对照需求、改完代码并编译之后，出覆盖与质量报告，做编译收口。
  不另建对比账本。只交卷，不补代码、不改详设和概要。触发：code-coverage。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# code-coverage-skill

编译相之后跑。口径只认本目录：本文件、`references/rules/tpl-ci-rule-coverage.md`、`references/yaml/coverage.yaml`。禁止读其它 skill。禁止 `mark_phase.py`；本端收口只走文末 `phase-gate --lane server --set-phase`。

路径只认 yaml。禁止派 Agent。禁止改代码 / 详设 / 概要 / 需求。对错已在 `6-code-analyze-compile-skill` 对照原卡时落到代码。本步不补跑分析分片或对比账本，不写契约计分，不生成 `metrics_code.json`。

**完成条件：gate 脚本 exit 0。记账脚本 exit 0 不算完成。禁止看到报告文件或 `NEED_LLM` 就打印 ✅。**

任一检查失败先记录；继续前置齐全且不依赖失败结果的独立检查，缺前置项标阻塞，最后汇总全部卡点。失败时禁止冻结、置 phase 或打印完成。

## 调用

```text
code-coverage-skill --module <module> [--reference-root <path>]
```

缺省：`--module` / `--series` / `--game` 读 `run/change.yaml` 的 `game_info`。未传入用默认项。禁止反问。

## 执行

1. 读 yaml，展开 `module_dir`、`report`、`code_root`。把 `<module>` / `{series}` / `{game}` 换成上面的值。
2. 跑记账脚本（禁止读脚本源码）。它会把 `## 产物质量` 写成占位。stdout 带 `NEED_LLM` = 还没完成：

```bash
py -3 <技能包根>/skills/land-source/7-code-coverage-skill/scripts/tool-ci-coverage-report.py \
    --module-dir <module_dir> \
    --code-root <code_root> \
    --series <series> \
    --game <game> \
    --module <module> \
    --report <report>
```

3. 记账非 0 或报告缺失 → 记录失败，报告相关动作标阻塞，继续前置齐全的独立检查。禁止打印 ✅。
4. 主 Agent 自己全量核对（禁止跳过、禁止只复述第五步过、禁止写「抽检」）：
   - 读报告「数据总览」「按功能点」「未点名编号」「质量」。没有分析分片报告不补跑
   - 整块未点名 / 半漏：用该节原文判定「真漏 / 术语或邻格已承接 / 客户端为主」。禁止另编新编号
   - 已点名：按需求原卡和代码核对，不对照 `dd_*`。证据必须写 `文件:行`（含 `.cpp:`）
   - 写明第五步抓得到什么、抓不到什么
5. 改报告三节：`## 产物质量`、`## 未点名归类`、`## 结论`，换掉占位。归类逐条标归属（客户端 / 房间层 / 框架已承接 / 基类已承接 / 真漏）并给知识库条目或 `文件:行`；结论 ≥3 条、每条带数字。禁止改脚本表、禁止改未点名列表。
6. 跑闸门。非 0 → 补写产物质量再跑，禁止打印 ✅：

```bash
py -3 <技能包根>/skills/land-source/7-code-coverage-skill/scripts/tool-ci-coverage-gate.py \
    --report <report>
```

7. 写 `land-source/reports/quality_report.md`。只有第 6 步已经写出 `land-source/reports/arch_delta.md` 时才在质量报告里点名它。没有概要差异不要新建该文件。不改已有设计产物。
8. 报告一致性（阻断）：

```bash
py -3 <技能包根>/skills/land-source/7-code-coverage-skill/scripts/tool-ci-check-reports.py \
  --module-dir <module_dir>
```

非 0 → 只改报告。不生成 `metrics_code.json`，也不按它改报告。

9. 冻结能力快照只在文末「## 最终合同门禁」全部 exit 0 后执行；禁止在 proto / 编译门禁之前冻结。

10. 以上（含最终合同门禁与冻结）全部 exit 0 后做本端收口，收口 exit 0 才打印 `✅ code-coverage 已完成`。不派补跑。禁止 `mark_phase.py`。

```bash
py -3 <技能包根>/scripts/common/tool-common-stage-run.py mark --stage land-source --lane server --module-dir run/<module> --skip-analysis
py -3 <技能包根>/scripts/common/tool-common-phase-gate.py --module <module> --stage land-source --lane server --set-phase --clear-stale --skip-check-ids compile-evidence
```

服务端这条运行记录不写 `analysis_passed` / `analysis_skipped`。分片栏只留在需求和概要；客户端记录仍用 `analysis_skipped`。本次开始记录只有服务端时，这条闸门写全局 `source_landed`。客户端也已开始时，只写 `runtime/lane_done/land-source.server.json`，不写全局 phase。缺这份记录不得打印完成。`compile-evidence` 本技能已经跑过，闸门复用报告。

## 禁止

- 禁止读 / 派其它 skill
- 禁止改代码、详设、需求、知识库、`frame`
- 禁止把未点名账当补代码清单
- 禁止通读 spec 散文另编缺口；分析只认报告里已列出的编号与原文
- 禁止把脚本表当成产物质量；禁止跳过大模型抽检
- 禁止闸门未过就打印 ✅
- 禁止 `git status` / `diff` / `log` 当证据

不对 `dd_init.md` 做焊装对账。

## 最终合同门禁

```bash
# 协议只增不削。reference-root 传 code_root，脚本只认其中的 game_<series>。
py -3 <技能包根>/skills/land-source/7-code-coverage-skill/scripts/tool-proto-only-add.py \
  --reference-root <code_root> --code-root <code_root> --series <series> \
  --out land-source/runtime/proto_diff.md --gate \
  --waiver land-source/runtime/waivers.yaml

# 编译证据（或统一 waiver）
py -3 <技能包根>/skills/land-source/7-code-coverage-skill/scripts/tool-compile-evidence.py \
  --code-root <code_root> --series <series> --game <game> --module-dir <module_dir> \
  --out land-source/runtime/compile_evidence.md --gate
```

waiver 格式、`scope` 与过期口径只认 `references/rules/tpl-ci-rule-coverage.md` 的 `## waiver`；只认 `land-source/runtime/waivers.yaml`。

对账只认本系列 `game_<series>` 的协议。`game_simple` 和其他系列不是对账标准，脚本直接 SKIP，不用 waiver 把模板消息补成“未删除”。显式 `--baseline` 必须指向本系列协议。当前系列无 proto → 报错。

以上门禁全部 exit 0 后，最后冻结能力快照（失败轮禁止冻结）：

```bash
py -3 <技能包根>/skills/land-source/6-code-analyze-compile-skill/scripts/tool-ci-check-baseline-parity.py \
  --freeze --code-root <code_root> --series <series> --module-dir <module_dir>
```

- 写 `run/stable/<series>/<module>/baseline_capabilities.json`，只冻符号名，不冻实现体。
- 已有快照且新符号集更小 → exit 1 判 `BASELINE_REGRESSION`，停手；只有人工确认放弃该符号才可 `--force`。
- 首轮无快照直接写；同一轮重跑覆盖不算回归。

任一门禁或冻结非 0：停，写报告，不打印完成；协议删除/无编译证据均不允许静默通过。

<!--
@xc.asset id: tpl-ci-weak-model-batches
@layer: tpl
@stage: ci
@profile: game-mahjong
@purpose: tpl-ci-weak-model-batches
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 弱模型重生成批次（game-mahjong · B 层依赖序）

> 适用于任意新系列按本 Pack 短卡重写；每批 ≤8 卡。
> **禁止**一次 `--all`。

按依赖从底向上（批与批之间串行；**批内**可用 `plan_parallel_waves` 多 Agent）：

1. **确认** design-arch 已落盘 proto（同步进 code_root）→ Context（Send*/Fill*/Relink）
2. Data/Config（`AutoProperty`）→ define 枚举落点
3. fan_type（`IsFanType*`）+ Init `AddFanType` 焊装
4. Algorithm 扩展面（`MakeFanFuncParams` / `TestFan`…）+ Logic 入口
5. stub 分层（common 实装 / server 空派生）— **典型可并行**（各 stub 不同 path）
6. Step 零件 → InitStep / Op 焊装（全行牌环）— Step 各文件可并行；焊装串行

批内并行：

```bash
py -3 .xflow/xc/tools/code-implement/tool-ci-plan-parallel-waves.py \
  --module-dir … --lane server --range <本批> --max-parallel 8
```

同波条件：`depends` 已满足且 `may_edit` 路径不相交。默认 `--max-parallel 8`（与 `tool-ci-plan-parallel-waves.py` 一致）；冲突自动拆波。

批次 1 前：`tools/design-arch/tool-da-ensure-id-registry.py` + `validate_proto_artifacts.py` 预检。
**禁止**在弱模型批次「从零编写」`.proto`（作者态在 design-arch）。

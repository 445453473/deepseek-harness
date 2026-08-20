<!--
@xc.asset id: tpl-pc-rule-04-scope
@layer: tpl
@stage: common/pc
@profile: game-mahjong
@purpose: deferred 7/8 nodes and client codegen
@consumers: principle-check-skill
-->

# 范围：待补充项（本模块不检、不建）

| 项 | 入口 | 本模块 |
| --- | --- | --- |
| `7-test-verify` | 无 command | 忽略；禁止当已落地节点扫 P0 |
| `8-baseline-freeze` | 无 command | 同上 |
| 客户端代码生成规则 | `6-code-implement --lane client` 阻断；`bundle.client.yaml` 空壳 | **只保留入口**；不建 C 闸门、不写生成规则、不因缺 `design_client.md` 打 P0 |
| 44 维阶段质量评分 | 属第 8 步 | 不检 |

无 `7-*.md` / `8-*.md` command 是预期状态，不是本模块缺陷。

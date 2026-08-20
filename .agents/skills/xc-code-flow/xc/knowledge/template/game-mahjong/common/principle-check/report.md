# {玩法名} 原则校验报告（principle-check）

> 横切模块：**不替代** G1–G10 / check_hld / check_design / check_task。
> 默认不阻断 `mark_phase`。一类规则见 `template/<profile>/common/principle-check/rules/`。

## 0. 元信息

| 项 | 值 |
| --- | --- |
| module | `{module}` |
| profile | `{profile}` |
| mode | `{pipeline / artifact / all}` |
| 时间 | `{YYYY-MM-DD HH:mm}` |
| block-on-p0 | `{yes/no}` |

## 1. 总览

| 级 | 条数 | 说明 |
| --- | --- | --- |
| P0 | `{n}` | 本命令在 `--block-on-p0` 时才非 0 |
| P1 | `{n}` | 标红放行 |
| P2 | `{n}` | 仅评分 |
| **合计** | `{N}` | |

## 2. 问题清单

| 序号 | 码 | 级 | 面 | 原则 | 定位 | 问题 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `{PC-*}` | P1 | pipeline | P-04 | `{path}` | `{desc}` |

无则写「无」。

## 3. Artifact 摘要（mode 含 artifact 时）

- spec_index 编号数：`{n}`
- HLD 命中 / design 命中 / task「覆盖:」命中 / 并集：`{a}/{b}/{c}/{u}`
- design 单层缺口（P1，不要求 100%）：`{n}`
- task「覆盖:」缺口（语义豁免入座/码牌/准备开始后）：`{n}`
- 上游产物过期（相对上次 mark_phase 戳，P1 WARN）：`{yes/no}`
- 玩法 proto message 数：`{n}`

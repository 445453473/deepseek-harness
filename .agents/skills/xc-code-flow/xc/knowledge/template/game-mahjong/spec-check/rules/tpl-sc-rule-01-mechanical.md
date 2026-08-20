<!--
@xc.asset id: tpl-sc-rule-01-mechanical
@layer: tpl
@stage: spec-check
@profile: game-mahjong
@purpose: mechanical vs reviewer split
@consumers: spec-check-skill
-->

# 机械探针 vs reviewer（软模式）

脚本先跑、reviewer 后读。脚本稳定抓形；语义/冲突仍由 reviewer。

| 码 | 脚本抓 | 不由脚本抓 |
| --- | --- | --- |
| `SC-MECH-DANGLING` | spec 明细引用了 index 没有的编号 | 同号语义漂移 |
| `SC-MECH-INDEX-GAP` | index 有、7 类明细都没出现该号 | 覆盖锚点（`coverage_check.py`） |
| `SC-MECH-TBD` | `TBD` / 待定 / 待补 / `{…}` | 条文里的「金币场（待确认）」 |
| `SC-MECH-MISSING-FILE` | 缺 7 类 spec 或 `spec_index.md` | — |
| `SC-MECH-SOURCE-HYGIENE` | change 级 `source_doc.md` 含产物编号（`CFG-018`）或线上字段名 | spec_* / hld 合法编号与冻结字段 |

硬约束：

1. 退出码恒 0（软模式）。结果写入 `runtime/spec_check/mechanical.md`。
2. **不**写入 `runtime/gates/`，**不**改 `gate-g*.py`。
3. `bundle.yaml.validation.tools` 必须为空。
4. reviewer 必须先读机械报告，再做人读四维；禁止只凭印象判悬空引用。

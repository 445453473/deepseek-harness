<!--
@xc.asset id: fw-meta-change-propagation
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: change propagation
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 改动传播检查清单（3-design-arch → 6-code-implement）

> 面向人类维护者。分层不合并；改一类东西时按表扫同步点。
> 硬约束数值见 [fw-meta-global-hard-constraints.md](fw-meta-global-hard-constraints.md)。
> 规则分类见 [fw-meta-rule-class-map.md](fw-meta-rule-class-map.md)。
> 一类规则 vs 探针见 [fw-meta-rule-layering.md](fw-meta-rule-layering.md)（HC-G5）。

## 1. phase 枚举（`architected` 起）

| 你改了 | 同步检查 |
| --- | --- |
| `architected` / `detailed` / `tasked` / `implemented` 值名 | `.xflow/xc/tools/common/tool-common-change-phase.py` 白名单（若有）、`check_phase.py`、各阶段 `mark_phase.py`、commands `3`～`6` Step1、`AGENTS.md` §3.5 |

## 2. 概要设计（design-arch）

| 你改了 | 同步检查 |
| --- | --- |
| `main_artifact` / proto 模式 | `template/.../design-arch/bundle.yaml`、`design-arch-skill`、`tpl-da-script-check-hld-md.py`、`validate_proto_artifacts.py`、4 的「缺 hld 阻断」 |
| delta 主题增删 | [fw-meta-rule-class-map.md](fw-meta-rule-class-map.md)、bundle `docs[]`、`extract-spec/delta`、`base/<主题>.md`、template README 提取类 |
| Phase B 脚手架/命名确认 | `rules/tpl-da-rule-01-overview.md`、`tpl-da-script-scaffold-game.py`、`fw-mah-cmake-short`、`ensure_id_registry`；真实 game_id 后删 `version/10000.cpp` |
| architect Prompt | **唯一正文** `design-arch-skill/agents/architect.md`；`.opencode/agents/xc_architect.md` 仅指针（仅 3；禁止注入 4） |
| 行中即时分 / 线上 int 枚举 | `fw-mah-mid-state-short` §4·§5.9 → extract 7b → `tpl-da-rule-01` → **hld** `DA_SCORE_TYPE_ENUM` / `DA_SCORE_FLOW_SEQ` / `DA_KEEP_LAYER`；`fw-mah-da-closing-short`；禁 `M-flow` 交差、禁只写见 `*_define.h` |
| designer Prompt | **唯一正文** `design-detail-skill/agents/designer.md`；`.opencode/agents/xc_designer.md` 仅指针（仅 4） |

## 3. 详细设计（design-detail）

| 你改了 | 同步检查 |
| --- | --- |
| L0 / `M-*.md` 结构 | `design-detail/publish/**`、`rules/server/tpl-dd-rule-01-server-overview.md`、`tpl-dd-script-check-design-md.py`、profile `scripts/` |
| 详设子 Agent | `design-detail-skill/agents/designer.md`；bundle `agent_role: designer`；`tool-common-check-stage-agents.py`；**禁止** `architect` |
| shared_rules 短卡列表 | bundle `shared_rules`、短卡文件名（须 `*-short`）、5-task 对 design 的校验 |
| `--lane` 语义 | command `4`、`design-detail-skill`、`lane_lib`（**client 仍预留，勿删参数面除非产品决策**） |

## 4. 任务（task）

| 你改了 | 同步检查 |
| --- | --- |
| 卡格式 / depends / 焊装 | `task/rules/01`·`02`、`scaffold_task_server.py`、`tpl-tk-script-check-task-md.py`、6 的 `export_task_cards.py` |
| 验收引用短卡名 | 短卡 id 与 `domain_cards_map.yaml` 一致（`*-short`） |
| lane 产物名 | `task_server.md` / `task_client.md` / `integration.md`、code-implement bundle `lanes.*` |

## 5. 写码（code-implement）

| 你改了 | 同步检查 |
| --- | --- |
| 短卡 id / 文件名 | `base/mahs/<id>.md`、`base/README.md` §3、`domain_cards_map.yaml`、`code-implement/bundle.yaml` `default_domain_cards`、`export_task_cards.py` 回退默认值、task/design 文案 |
| 弱模型预算数字 | [fw-meta-global-hard-constraints.md](fw-meta-global-hard-constraints.md) `HC-I*`、`process/budgets.md`、export 拒派逻辑 |
| gate G0–G10 | `gates_entry` / profile `scripts/server/tpl-ci-script-run-gates.py`、短卡条款、`code-implement-skill` Step |
| implementer Prompt | **唯一正文** `code-implement-skill/agents/server/implementer-server.md`；`.opencode/agents/xc_implementer.md` 仅指针 |
| **一类规则 / 探针（HC-G5）** | [fw-meta-rule-layering.md](fw-meta-rule-layering.md) `RC-*` 行 → 对应短卡正文 →（可选）gate 探针名单 → CI README「缺陷模式」左列；**勿**把细则堆进 AGENTS / skill 热路径 |
| **RC-FAN-WELD / 胡资格 vs 番型** | `fw-mah-fantype-short` §9 → common-mistakes → **G6** `G6_FAN_ELIGIBILITY_IN_ISFAN` → skill 一行；玩法词只作反例（`HC-G6`） |
| **RC-FAN-WELD / 发权 TestHu vs 落地 CheckHu** | `fw-mah-algorithm-short` §4 → step-types-short §3.1 → `tpl-dd-rule-01` §13 → `tpl-dd-script-check-design-md` 缺门挂 CheckHu 探针 → `tpl-tk-rule-01d` Hu×扩展 Params → **G6** `G6_HU_NEW_FAN_PARAMS` / `G6_HU_POWER_IN_CHECKHU` → code-implement skill 一行；禁只 ② CheckHu、Judge* 改调 CheckHu |
| **RC-FAN-WELD / 展示向叠乘→fan_ids** | `tpl-da-rule-01` §6 + pub 模板 → fantype-short §9 → **hld** `DA_FAN_DISPLAY_BYPASS` → **G6** `G6_FAN_DISPLAY_BYPASS` → design-arch/code-implement skill 一行；禁再写「附加叠乘一律进扩展袋」 |
| **RC-FAN-WELD / 互斥表同轨** | `fw-mah-fan` §2.1 → algorithm-short §8 → common-mistakes → **G6** `G6_FAN_BASE_MUTEX_BUCKET` / `G6_FAN_MUTEX_TABLE_DEAD` → skill 一行；禁抄脚手架基础两两 `AddFanFanRep`、禁表与 if 双轨 |
| **RC-FAN-WELD / 番号段落登记段** | `tpl-da-rule-01` §6 → fantype-short §6 → **hld** `DA_FAN_ID_SEGMENT`（`kFT…=N`∈本系列 fantype；前缀对齐；禁整表只占 next）；禁在脚本写死某系列起止号 |
| **RC-FAN-WELD / DuoXiang 反例** | `tpl-tk-rule-01d` 一炮单响禁止句 → `tpl-tk-script-check-task-md` 多响禁正指令 → **G6** `G6_DUO_XIANG_FORBIDDEN`（spec/hld/M-flow 多响则禁 `SetDuoXiang(false)`；`G6_DUO_XIANG_MISSING` 仅单响）→ skill 一行；禁绑血战 |
| **RC-SETTLE-AXIS / 冻结轴例外** | `fw-mah-settle` §5 → common-mistakes → `tpl-da-rule-01` §5 → `tpl-dd-rule-01` §15 → `tpl-tk-rule-01d` Result 行 → **G6** `G6_SETTLE_AXIS_NO_BRANCH`；禁并入 `RC-FAN-WELD` / `RC-SETTLE-ASSEMBLE`；HC-G6 禁把转移函数名当一类主语 |
| **InitStep ②焊装** | inherit-priority InitStep 行 → logic-short §3 → common-mistakes [InitStep] → **G8** `G8_INITSTEP_ORPHAN_OVERRIDE`（有 Judge/Execute 差异禁焊框架父类） |
| **spec_index 反引号分母** | extract-spec `0-编号清单` → spec-check `SC-MECH-INDEX-NO-BACKTICK` → completeness `TITLE_RE` 兼认裸号；`SendSettleEx`→`SendRoundSettle` 别名 |
| **RC-CFG-ATOMIC / LoadBox JSON 齐套** | data-config-short §3 → logic-short §1.2 → 01d 创房 JSON → task LoadBox 覆盖=hld §3.1 → **G5** `G5_JSON_KEY_MISSING`；Init 默认 ≠ JSON 消费 |
| **RC-POWER-LAYER / SPEC→Judge** | `fw-mah-step-types-short` §3.1 → `fw-mah-common-mistakes-short` → `tpl-dd-rule-01` §12/§16 → `tpl-dd-script-check-design-md` SPEC→Judge 探针 → task `tpl-tk-rule-01` Action 行；**勿**写死某玩法定缺禁碰杠 |
| **task FN 锚点进验收** | `tpl-tk-rule-01` §0.1b → `tpl-tk-script-check-task-md`（锚点符号须进完成标准；Data 派生查询；焊装 CreateStep 类名）→ `task-skill` 一行索引 |
| **RC-TILE-SUIT / 花色坐标系** | `fw-mah-tile-encode-short` §3 → data-config §2.2 → common-mistakes → dd/tk rules+gates（mah↔suit 结构触发）→ **G8** `G8_SUIT_OFF_BY_ONE` → skill 一行；**HC-G6** 禁绑玩法实例 |
| **HC-G6 / 一类禁玩法绑定** | 改短卡/`RC-*`/gate/skill 前过 rule-layering §2.1；增一类须能迁移到未见过的玩法 |
| **RC-STEP-IDENTITY / ③新建 Step** | `fw-mah-step-types-short` §1.3 → mid-state-short → common-mistakes → `tpl-da-xspec` / `tpl-dd-rule-01` / `tpl-tk-rule-01` → **G8** `G8_NEW_STEP_NO_*` / `G8_NEW_STEP_HARDCODE_NAME` / `G8_STEP_EX_NAME_NO_SENTINEL` / `G8_RELINK_DELEGATE_OTHER` / `G8_RELINK_UNPACK_THEN_SCENE` → skill 一行；`GameStateEx` 落 `*_define.h`；`GetStateName` 禁写死字面量；Relink 禁委托他阶段 / 禁中态冒充固定阶段 |
| **RC-DATA-RESET-OFFLINE** | `fw-mah-data-config-short` §2.0b → common-mistakes → dd/tk rules → **G8** `G8_MAP_CLEAR_SEAT` → skill 一行 |
| **RC-SETTLE-ASSEMBLE / 局终总分封顶** | `fw-mah-settle` §4 → common-mistakes → algorithm-short 禁止 → `tpl-da-rule-01` §5 → `tpl-dd-rule-01` §15 → `tpl-tk-rule-01`/`01d` Result 行 → extract/publish `6-结算` → **G8** `G8_SETTLE_ITEM_ADDS_WINLOST` / `G8_SETTLE_CAP_THEN_ADD` → skill 一行；禁并入 `RC-ENDGAME-ROUND`（尾包序）或 `RC-FAN-WELD`（番/互斥）；HC-G6 禁绑玩法分项专名 |

## 6. 麻将规则正文

| 你改了 | 同步检查 |
| --- | --- |
| 某主题基线能力（有/无） | 对应 `base/<主题>.md` → design-arch 该 delta 的对照口径 →（若影响协议）`fw-mah-protocol.md` / `fw-mah-proto-short` →（若影响落点）`class-map` / 相关 `*-short` |
| 番型/胡/结算互斥 | `fw-mah-fan.md`/`fw-mah-hu.md`/`fw-mah-settle.md` + `fw-mah-fantype-short`/`fw-mah-algorithm-short` + task 焊装 depends |
| 创房字段 | `fw-mah-config.md` + hld 配置冻结 + `fw-mah-data-config-short` |

# game-mahjong · code-implement/scripts

本目录 = **麻将写码闸门（探针面）**。
一类规则正文在短卡 / `meta/fw-meta-rule-layering.md`（**HC-G5**）；下表左列是**缺陷模式（一类）**，右列是可增补探针码——**探针 ≠ 规则全集**。

## 目录布局（按 lane 拆分）

| 位置 | 归属 | 内容 |
| --- | --- | --- |
| `scripts/`（扁平） | 双端共用 | `tpl-ci-script-export-task-cards.py`（`--lane` 参数化） |
| `scripts/server/` | 逻辑侧专用 | `tpl-ci-script-run-gates.py`、`gate-g1`…`gate-g10`、`_proto_outlet_layer.py`、`_settle_proto_layer.py`、`g8_com_game_filename_allow.txt` |
| `scripts/client/` | 客户端专用（当前预留，无脚本） | — |

`checkers_dir` / `gates_entry` 已按 lane 拆分搬进 `bundle.server.yaml`（顶层 `bundle.yaml` 只留路由字段；归属总规则见 `../rules/tpl-ci-rule-00-file-ownership.md`），并显式指向 `scripts/server/`；`tools/code-implement/tool-ci-check-gates.py` / `tool-ci-check-final-coverage.py` 的兜底 convention 解析支持 `--lane`（先试 `bundle.<lane>.yaml`，再退回扁平 `scripts/<lane>/`，再退回扁平 `scripts/`，默认 `server`）。

| 文件 | 角色 |
| --- | --- |
| `tpl-ci-script-run-gates.py` | **唯一对外入口**（编排 G1–G8/G10；可选 `--final-coverage`→G9） |
| `tpl-ci-script-export-task-cards.py` | Task Card 导出引擎：解析 `task_server.md`/`task_client.md`，分配 `domain_cards`、蓝本（`bundle.server.yaml` 的 `blueprint.oracle_series` + goal 符号命中，miss=none）、`forbidden`、ctx.md；通用入口 `tools/code-implement/tool-ci-export-task-cards.py` |
| `gate-g1-*.py` … `gate-g5-*.py` | 麻将内部闸门，仅由 `tpl-ci-script-run-gates` 调用 |
| `gate-g6-fan-weld.py` | 番型单一 ID / HuTypeEx / AddFan 闭环 / 组合番路径·孤儿 Get* / InitAlgorithm / Phase2 跳过合成 / Params cast 静默失败 / 弱杠开 / `IsFanType*` 内胡资格形 |
| `gate-g7-const-accessors.py` | `DEFINE_*_ACCESSORS` **仅非 const**（对齐框架宏）；**禁** const 双份 / Step* cast |
| `gate-g8-codegen-hygiene.py` | **系列无关**：Gold←Box / 空 stub·薄 OnRelink / LOG-only 转发 / 注释 `???` 乱码 / 座位裸 `-1` / 财神序 / 硬跳·平行流局·Data 平行袋 / **InitStep 无 AddNext** / **AddWallAll 双计** / **can_hu=true** / active_games / **脚手架 10000.cpp** / com_game 文件名 |
| `g8_com_game_filename_allow.txt` | G8 文件名遗留白名单（可选；不进 skill） |
| `gate-g9-final-feature-coverage.py` | **终检（非每卡）**：`spec_index` 功能点 ↔ 代码字面/ map 证据；全量收尾用；通用入口见 `tools/code-implement/tool-ci-check-final-coverage.py`；`tool-ci-mark-phase.py` 已自动接入（`bundle.yaml.validation.tools`） |
| （收尾编译，非 G*） | **lane 级一次**：`tools/code-implement/tool-ci-check-compile.py`；命令在 `bundle.server.yaml compile_cmd`；有命令失败硬拦 mark_phase；空则降级。**不是**每卡 G3S |
| （gen_proto，非 G*） | **逻辑生成后**：`tools/code-implement/tool-ci-gen-proto.py --code-root <code_root>` 动态跑 `{code_root}/tool/gen_proto.bat`；找不到或失败硬拦。全量收尾由 `bundle.yaml.validation.tools` 再兜底 |
| `gate-g10-power-layer.py` | **权限分层**（`fw-mah-step-types-short` §3.1）：禁 Action 裁 `kPowerId*`；禁 Judge 钩子进 Action；禁自造 `FilterCombos`/`OnNoResponse`；禁 Action 内 `GetSuitCount`/`IsWan`（缺一色属 InitSuits）；禁仅 just_play 窗口守卫的薄 `GetPowerAndCombs`；`--skip-power-layer` 可跳过 |

## 缺陷 → 闸门映射（系列无关）

| 缺陷模式 | 闸门码 | 短卡 |
| --- | --- | --- |
| `RegisterAllFans` 代替 `InitAlgorithm` | `G6_LOGIC_NO_INIT_ALGORITHM` | logic / fantype |
| InitStep CreateStep 无 `AddNext` /「不重连」 | `G8_INITSTEP_NO_ADDNEXT` | logic §3.6b |
| `AddWallAll(COUNT_A+COUNT_B)` | `G8_ADDWALL_DOUBLE_COUNT` | logic §3.9 |
| `can_hu = true` 占位 | `G8_CAN_HU_ALWAYS_TRUE` | step-types §3.2 |
| 组合番登记但 TestFan 跳过合成 | `G6_COMBO_SYNTHESIS_SKIPPED` | algorithm / fantype |
| server `Get*FanId` 无人调用 | `G6_ORPHAN_COMBO_MAPPER` | fantype §6 |
| `MakeFanFuncParams` cast 失败 `return true` | `G6_FAN_PARAMS_CAST_BAIL` | algorithm |
| 有 `NewFanFuncParams`+`TestFan` 但 Hu 未 ② `TestHu`/工厂未进 `TestHu` | `G6_HU_NEW_FAN_PARAMS` | algorithm / hu |
| `Judge*` 发权改调 `CheckHu`（缺门/资质挂落地钩子） | `G6_HU_POWER_IN_CHECKHU` | hu / step-types §3.1 |
| Hu `CountFan` 后再 `CountFanPoint` 盖点数 | `G6_COUNTFANPOINT_OVERWRITE` | hu |
| MakeFan 硬置 ten_wind/gang_piao=0（后续卡） | `G6_MAKEFAN_HARDZERO` | algorithm |
| 任务要求一炮单响但无 `SetDuoXiang(false)` | `G6_DUO_XIANG_MISSING` | logic / config |
| 多响玩法代码仍 `SetDuoXiang(false)` | `G6_DUO_XIANG_FORBIDDEN` | logic / config |
| 冻结轴下转移类分项无轴分支 | `G6_SETTLE_AXIS_NO_BRANCH` | `fw-mah-settle` §5 · `RC-SETTLE-AXIS` |
| LoadBoxJsonConfig 漏 hld §3.1 JSON key | `G5_JSON_KEY_MISSING` | logic / data-config |
| 超时非 trust 早退无 MsgCancel | `G10_TIMEOUT_HUMAN_EARLY_RETURN` | action |
| 协议 Send/Fill/Relink 与 Msg* proto 层不一致（系列袋禁玩法独实装/LOG 虚桥） | `G3_PROTO_OUTLET_LAYER` | context §7 |
| 玩法已 override 系列出口但 common 声明非 virtual | `G3_PROTO_OUTLET_NOT_VIRTUAL` | context §7 |
| 杠开只比 `gang_level==1` | `G6_WEAK_GANG_KAI` | fantype §9 |
| `IsFanType*` 内写胡资格（定缺/缺门/已胡等） | `G6_FAN_ELIGIBILITY_IN_ISFAN` | fantype §9 / RC-FAN-WELD |
| 展示向叠乘旁路（「不进 fan_ids」+ 结算旁路乘） | `G6_FAN_DISPLAY_BYPASS` | fantype §9 / RC-FAN-WELD |
| 抄脚手架基础段两两 `AddFanFanRep` | `G6_FAN_BASE_MUTEX_BUCKET` | algorithm-short §8 / RC-FAN-WELD |
| Init 填了互斥表但 override TestFan 不 `CanCon` | `G6_FAN_MUTEX_TABLE_DEAD` | algorithm-short §8 / RC-FAN-WELD |
| hld §6 展示向叠乘进附加袋 / 多档枚举 `—` | `DA_FAN_DISPLAY_BYPASS` | tpl-da-rule-01 §6 |
| `FilterCombos`/`OnNoResponse` / Action 缺一色 | `G10_ACTION_*` | step-types §3.1 |
| Action `GetPowerAndCombs` 仅 just_play 守卫+父类 | `G10_ACTION_THIN_WINDOW_GET_POWER` | step-types §3 / §3.1 |
| override 仅 Parent+LOGD | `G8_LOG_ONLY_FORWARD_OVERRIDE` | step-types §3 |
| 注释 `???` 乱码占位 | `G8_CORRUPT_COMMENT` | common-mistakes |
| 座位语境裸 `-1` | `G8_SEAT_MAGIC_NEG1` | symbol-index / api-signatures §6 |
| 臆造框架宏/API 元数（无参 Get 带实参；`LOGE` 缺 errcode） | `G8_FRAME_API_BAD_ARITY` | api-signatures §6 |
| 空 stub 头源不同步 / 对 delete 父析构写 override | `G8_HDR_CPP_DECL_MISMATCH` | inherit-priority §2 |
| accessor const 双份 | `G7_ACCESSOR_HAS_CONST` | api-signatures §1.1 |
| Start 吞并定庄/骰子/发牌/SendJoker | `G8_START_MEGA_STEP` | logic-short §3.10 |
| InitStep 无 Zhuang/Chip | `G8_INITSTEP_NO_OPENING_CHAIN` | logic-short §3.10 |
| ② Step 有 Judge/Execute 差异却焊框架父类 | `G8_INITSTEP_ORPHAN_OVERRIDE` | inherit-priority / logic-short §3 |
| Result::Enter | `G8_RESULT_ENTER_AMBIGUOUS` | common-mistakes |
| 抢杠 Judge 后直接 return true | `G8_HU_TKONG_EARLY_PASS` | common-mistakes |
| SendJoker 前未 SetOpen/SetJokers | `G8_JOKER_SEND_BEFORE_DATA` | context §7 |
| Relink 有财神却无嵌 MsgJoker / 薄 RelinkJoker | `G8_RELINK_NO_MSG_JOKER` / `G8_THIN_RELINK_JOKER` | context / proto-short |
| `SendSettleEx` 仅 LOGD / 注释空体 | `G8_EMPTY_STUB_BODY` | context §7 |
| Data 平行 `joker_mah`/`liu_ju_qi` | `G8_DATA_PARALLEL_BASE` | data-config §2.0 |
| Take 硬 `JumpToStep(GameState)` / 平行流局计数 | `G8_OP_STEP_HARD_JUMP` / `G8_PARALLEL_DRAWN_COUNTER` | step-types §3.2–3.3 |
| `(mah/MAH_DIVIDED)+1` 平行花色换算 | `G8_SUIT_OFF_BY_ONE` | tile-encode §3 · `RC-TILE-SUIT` · HC-G6 |
| ③新建 `public Step` 无 `GetStateEnum` / `OnRelink` | `G8_NEW_STEP_NO_STATE` / `G8_NEW_STEP_NO_RELINK` | step-types §1.3 · `RC-STEP-IDENTITY` |
| `GetStateName` 写死字面量 / 名表缺 Init 空档 | `G8_NEW_STEP_HARDCODE_NAME` / `G8_STEP_EX_NAME_NO_SENTINEL` | step-types §1.3 · `RC-STEP-IDENTITY` |
| ③ Relink 委托 TakeFirst/Action 或拆 Recommend 再发场景 | `G8_RELINK_DELEGATE_OTHER` / `G8_RELINK_UNPACK_THEN_SCENE` | step-types §1.3 · mid-state · `RC-STEP-IDENTITY` |
| 局终分项 `AddWinLost` / 先总分封顶再加项 | `G8_SETTLE_ITEM_ADDS_WINLOST` / `G8_SETTLE_CAP_THEN_ADD` | `fw-mah-settle` §4 · `RC-SETTLE-ASSEMBLE` |
| `AutoPropertyBySeat` 写 `field_.clear(seat)` / `ResetOffline` 清局内态 | `G8_MAP_CLEAR_SEAT` | data-config §2.0b · `RC-DATA-RESET-OFFLINE` |
| 真实 game_id 落地后仍留脚手架 `version/10000.cpp` | `G8_PLACEHOLDER_VERSION_10000` | cmake-short |

## 完成语义（防误解）

**任务卡勾选 / 文件步骤生成完成 ≠ 该文件全部函数业务已填充。**

| 层 | 「完成」含义 |
| --- | --- |
| task 卡 | 本卡「完成标准」句满足（可含 stub/①委托/虚桥约定） |
| 写码闸门 | 模式红线不触犯（G1–G10）；不证明语义正确或全 FN 非空 |
| design FN | 蓝图要求；codegen 可能仍留骨架 / LOG-only / `=0` |

仍算未填满的合法例外须在卡/短卡显式写出（如 `SetAddonFanIds({})` 结算侧叠乘、纯虚逼 override）；**禁止**靠「文件已生成」默认全函数已实装。

```bash
# tools 不枚举 G*，只转发到入口：
py -3 .xflow/xc/tools/code-implement/tool-ci-check-gates.py \
  --entry …/game-mahjong/code-implement/scripts/server/tpl-ci-script-run-gates.py \
  --task-card … --touched …

# 或靠 profile / bundle.server.yaml 的 gates_entry 解析
py -3 .xflow/xc/tools/code-implement/tool-ci-check-gates.py --profile game-mahjong --task-card … --touched …

# G9 最终功能点：mark_phase 已自动跑（推荐，见下）；手测/单独跑用通用 launcher：
py -3 .xflow/xc/tools/code-implement/tool-ci-check-final-coverage.py \
  --profile game-mahjong \
  --module-dir .xflow/xc/xtemp/<module> \
  --code-root <series_code_root> \
  --strict \
  --out .xflow/xc/xtemp/<module>/runtime/gates/G9_FINAL_FEATURE_COVERAGE.json \
  --out-md .xflow/xc/xtemp/<module>/runtime/gates/G9_FINAL_FEATURE_COVERAGE.md

# map 模板：../pack/server/feature_coverage_map.example.yaml → 复制为 xtemp/<module>/feature_coverage_map.yaml

# 全量收尾（G9 已由 bundle.yaml.validation.tools 声明，写 phase 前自动执行，无需手动串联）：
py -3 .xflow/xc/tools/code-implement/tool-ci-mark-phase.py \
  --path .xflow/xc/xtemp/change.yaml --module <module> [--lane server] [--code-root <series_code_root>]
```

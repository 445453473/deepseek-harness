<!--
@xc.asset id: tpl-dd-xspec-01-server
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: tpl-dd-xspec-01-server
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 抽取要点：服务端详细设计（game-mahjong · 方案 A）

从 `hld.md`（**§4.1 消息冻结 + §3.1 配置冻结 + §5 流程**）+ `spec_*.md` + 落盘 proto 深化（`rules/server/tpl-dd-rule-01-server-overview.md`）。
**每一模块**都要产出「已有 vs 新增」+「①复用 / ②override / ③新建」清单（通则 §15），**清单正文落 `design/server/M-*.md`**。
`design_server.md` = **纯 L0 索引**（范围 + 契约指针 + 模块表 + 纠偏/blocked）；**禁止**在此展开消息/Config/Step 全表或 FN 步骤。
冻结投影用 `scaffold_l0_from_hld.py` → `runtime/scaffold/l0_from_hld.md`（**勿合并进 L0**）。
**禁止**在 design 写任务排期正文（阶段序 / P0-a… / Txxx / depends）——留给 `5-task`；L0 仅可写「任务拆分留给 5-task」指针。
L0 **禁止**用 `## 6/7/8` 数字章（Step 全表/焊装切片真源在 `M-flow`）。
禁止改冻结表中的 XYID/配置 key 名；缺口回概要设计。
**hld §5.1/§5.3 自相矛盾（如 MsgEndGame）⇒ blocked 回 3，禁止照抄圆场。**

### 生成时就必须对齐 hld 的硬口径（勿等闸门纠偏）

> 闸门是兜底；**W0 `M-flow` / Result / HuChoose 落笔前**先读 hld §5，禁止套旧玩法模板。

1. **`MsgEndGame`（HC-A9）** = **当局尾包**：`Result` 内 **先** `MsgRoundSettle`（+ 必要分），**再** `MsgEndGame`。
   - **禁止**写「仅大结算 / 整场专用 / 小局结束不发 EndGame」。
   - 整场出口 = 系列/大厅（打满 `round_count`），**不是** EndGame 冒充。
   - 中途胡事件只用 `MsgHuEx`，**≠** EndGame。
2. **开局链顺序以 hld §5 为准**（川麻常见）：`Start→Zhuang→Chip→TakeFirst→[HuanZhang]→DingQue→…`。
   - 换张在 **发牌后、定缺前**；**禁止**焊 `Chip→HuanZhang→TakeFirst`（发牌前换张）。
3. **HuChoose 轴 B 以 hld 为准**（通则 §13 写死表）：
   - hld 写 **未终局续打**（血战典型：已胡 N-1 或墙尽才 Result）→ 须改 `CheckIsEndGame`（及必要时 `GetTakeStep`），**禁止**照抄「胡后即终局 / ①无override」。
   - 仅当 hld 明确「任一已胡即终局」时才 `HuChooseStep` ①无override。
   - 轴 A（一响/多响）落 Action/Hu，与轴 B 正交。

0. **并行波次（强制）**：先
   `py -3 .xflow/xc/tools/design-detail/tool-dd-plan-parallel-waves.py --module-dir …`
   → `runtime/design/parallel_waves.yaml`；**按波多 Agent**（W0 地基串行 → W1 零件并行 → W2 settle/code_tree → W3 闸门）。禁单 Agent 串写全部 `M-*`（除非 `--serial`）。
1. **目录**：W0 跑 `ensure_design_dirs` + `scaffold_l0_from_hld`
2. **总则**：①用父类 → ②继承重写 → ③最后自建
3. **W0 写薄 `design_server.md` + `M-flow` + `M-data-config`**（blocked 继承 `spec_check_report` 待确认；**M-flow 先对齐上方硬口径**）
4. **每个 `M-*.md` 人机分层（标题字面）**：`## 0. 人读摘要`→`## 1. 清单`→`## 2. 函数蓝图`；禁止用「模块范围/FN 列表」顶替；Agent **只写本 unit outputs**
5. **协议/Context / Step / Fan / 结算**：按 waves 分派；**所有** `Send*`/`FillMsg*`/`Relink*` **跟对应 Msg 所在 proto 层**（系列 `common_game/protocol`→`CommonGameContext` 默认 Fill+Send/`virtual`，玩法可 ② override；玩法 `*_server/protocol`→`GameContext`）
6. **番型枚举名/数值沿用 hld §6 冻结表，禁止重分配**；结算封顶仅当 hld/proto 含 `max_mult`，否则写「不 clamp」
7. **单一叙述**：HuChoose 轴长文只在 `M-step-hu-choose`；结算公式/数值例只在 `M-settle`；他处指针
8. **伪代码钉死助手名**；①全复用模块短写（≤60 行，禁川麻对照长文）
9. **code_tree** 在 W2；**闸门**在 W3（`check_design_md` 验标题/①预算/枚举对齐/悬空助手/**HC-A9·开局链·轴B**）
10. 真实路径；禁止贴短卡全文；禁止完整 C++；缺口 blocked；复盘见通则 §16
11. **① 收口（通则 §15b）**：无差异方法只写 `①无override` / `①父类覆盖`；禁止「①验证点」FN
12. **HuChoose（通则 §13）**：环必须焊；轴 B **抄 hld 不是抄杭麻默认**；轴 A 落 Action/Hu

下游 task：零件以 L1 **§1** 为来源；FN 以 **§2** 为来源。人审优先 **§0**。

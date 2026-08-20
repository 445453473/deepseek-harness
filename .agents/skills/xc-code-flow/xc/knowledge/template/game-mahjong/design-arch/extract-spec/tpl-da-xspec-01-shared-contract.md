<!--
@xc.asset id: tpl-da-xspec-01-shared-contract
@layer: tpl
@stage: da
@profile: game-mahjong
@purpose: tpl-da-xspec-01-shared-contract
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 协议合并 + hld 组装（同一 Agent · 七章）

## 核心职责

**Phase B 一次完成**（不拆子 Agent、不另开流水线）。**顺序强制**：

```text
ID 登记 → 空工程脚手架 → 生成/落盘 PB → 组装 hld（§1～§7）
```

脚手架必须在 PB **之前**；未搭好 `game_<series>/<game>_server` 不得 `sync_proto_to_code_root`。

不重新从零分析各 spec；默认不读 `xcodeDev/` 业务实现；不改 mah_frame。
**§4.2.3 必须贴专属 proto 正文**（与落盘一致）；①② 只引用或 diff。
**禁止**把「写 `.proto` / 手搓空工程」留给后续 task / implement。

## 步骤 A1：登记 + 脚手架（先于 PB）

```bash
py -3 .xflow/xc/tools/design-arch/tool-da-ensure-id-registry.py \
  --series <series> --repo-root <mahjong_server code_root> --apply
py -3 .xflow/xc/tools/design-arch/tool-da-scaffold-game.py \
  --series <series> --game <game> --code-root <mahjong_server> --mode auto
```

`<series>` / `<game>` / `mode` 优先从 module/change + 已有 `src/game_*` 解析。
**`game` 命名**：系列已占短码时默认 **`std`**（或用户指定 ≤4 字母变体）；**禁止**
`module.lower()` 长连写、禁止与 series 语义叠床的长名。
与 `id_registry` 已有 layer 冲突时以 registry / 用户确认为准。
**任一无法唯一确定** ⇒ **先请用户输入** `series`、`game`、`new|existing`，禁止猜测后脚手架。
缺登记不得分配玩法 XYID。脚手架见 `scripts/tpl-da-script-scaffold-game.py`。

## 步骤 A2：协议合并 / 生成 PB（脚手架之后）

输入：全部类 delta + `base/fw-mah-protocol.md` + `base/fw-mah-protocol-lml.md` + **`base/mahs/fw-mah-proto-short.md`** + **`base/mahs/fw-mah-mid-state-short.md`** + `meta/fw-meta-error-code.md`。

1. 汇总各 delta「协议影响」，去重同义建议
2. **父类优先阶梯**（强制；`fw-mah-proto-short`）：
   - ① `lml_protocol` 已有同义 Msg/XYID → **复用**，禁止平行新建
   - ② 系列公共增量 → 落盘 `protocol/<series>_protocol.proto`
   - ③ 仅①②都没有 → 才进 `protocol/<game>_protocol.proto`（可仅 FIRST/LAST；`<game>`=abbreviate）
   - ④ 业务枚举 → **不进 proto**；hld 用取值表，落地进 `*_define.h`
3. 按 `base/fw-mah-protocol.md` §3 + `fw-mah-proto-short` §0.1 能力表；驳回 1001~1009 全家桶与平行能力袋
4. **财神/癞子揭晓（硬）**：一律 `lml_protocol.MsgJoker` / `MLXY_JOKER`；**禁止**自建平行揭晓包；hld §4.1 **不得**冻结这些名
5. **有 payload 才真嵌套父类型**：系列/玩法有业务字段时，至少一处引用父协议类型（禁 `EMPTY_LML_USE`）；玩法纯 FIRST/LAST 空壳不 import、禁 `Msg*Stub`（HC-A8；mah_frame←common←玩法）。空壳 XYID 对照 `simple_protocol`：`NONE=0` 无 protobuf3 旁注；`FIRST`/`LAST` 旁注「起始/结束标记，不实际发送」（禁套用系列 `未知协议（protobuf3…）` / `系列协议起始ID`）
6. **XYID 占号（硬 · `fw-mah-proto-short`）**：`*_FIRST`/`*_LAST` 仅边界；**普通协议**从 `FIRST+1` 顺序挨号；**重连**从 `floor((LAST-50)/10)*10` 起连续占号；两块分开、禁止混排
7. **重连骨架**：先完整拷贝 common Relink 骨架再追加 Config；仅 D 类嵌快照袋；禁止削薄 Action。有 Config 或 D 类时，**已存在的** `MsgRelinkOnTakeFirst` / `Action` / `SubHu` / `PlayEnd` **凡存在就嵌同一只**（禁止只补长阶段）。此条不表示③新建阶段复用 TakeFirst。有独立 Recommend/Submit/Result 的阶段必须另开 `MsgRelinkOn*` + `SendSceneOnRelink*`，禁止把进行中进度塞进 D 类中态交差
7b. **行中即时分**：客户端要知道「为何加减」时，② 即时流水袋必带 `score_type`；hld **§3.2 必须 `kXxx=N` 赋值**（禁止只写「见 `*_define.h`」）；① `MsgPlayerScore` 无原因字段，禁止只推无类型总分；胡分仍 `MsgHuEx`；局终明细仍进唯一结算袋。该袋进 §4.1 后，§5.3 mermaid 杠/胡后必须画出（闸门 `DA_SCORE_TYPE_ENUM` / `DA_SCORE_FLOW_SEQ`）
8. **注释**：文件头 + 每个 message/enum + 每个业务字段中文注释；XYID 旁注 `C→S`/`S→C`
8b. **②③ 新增成对动作**（`fw-mah-proto-short` §1.2）：`MsgXxxC` + `MsgXxxS`；通知可选且优先① `MsgNotifyInfo`；禁每个动作一条新 `*Info`；①与已冻结名不改
9. **行牌中态**（`fw-mah-mid-state-short`）：每个功能点先标 A/B/C/D/E
10. **结算**：一个扩展 Msg + 模块字段；禁止双 Settle 主袋
11. 落盘前 `validate_proto_artifacts` 必须 exit 0
12. XYID 取自已登记段；落盘 → sync → 再 validate

```bash
py -3 .xflow/xc/tools/design-arch/tool-da-validate-proto-artifacts.py \
  --module-dir .xflow/xc/xtemp/<module> \
  --code-root <mahjong_server> --series <series> --game <game>
py -3 .xflow/xc/tools/design-arch/tool-da-sync-proto-to-code-root.py \
  --module-dir … --code-root … --series <series> --game <game>
```

## 步骤 B：组装 hld（PB 已定之后 · 七章）

严格按 `publish/tpl-da-pub-01-overview.md` 标题层级输出：

| hld | 主要输入 |
| --- | --- |
| §1 公共基础信息 | 玩法名/key；`change.yaml` / `source_doc`（来源/**具体版本字符串**/日期） |
| §2 基础牌张 | `delta_rule.md` + `spec_basic.md` |
| §3 玩法规则配置 | `delta_config.md`；§3.2 线上 int 枚举（`score_type` 等）写 `kXxx=N`；§3.4 ← error-code（若有）；有待确认 ⇒ **§3.5 未决表** |
| §4 协议设计 | 已落盘 proto；§4.1 冻结表（含 Relink 骨架 `MsgPlayerMah`/`MsgOutMah`/`MsgTurnData`）；§4.2.3 **贴专属 proto 全文** |
| §5 打牌完整流程 | `delta_flow` + `delta_play`（+ hu/settle）；§5.3 行牌 alt 含碰/杠/胡/过；带 `score_type` 的袋必须画出；墩位等常数钉死或进未决表 |
| §6 番型设计 | `delta_fan.md` + `spec_fan.md`；**一行一倍率 FAN**；枚举 `kFT…=数值`（落本系列 fantype 段、前缀对齐）；§6.1 Path A/B + **入桶=操作/外部→叠加、手牌可推断→基础**（`fw-mah-fan` §2）+ 展示向叠乘→`fan_ids`（禁旁路袋）；详设只消费 |
| §7 数据源相关设计 | 从 §3/§4/§5/§6 归纳权威 vs 纯客户端分工 |
| 附录 SPEC 追溯 | `spec_index.md` 全量硬前缀 → 章节（可区间） |

中态 A/B/C/D/E + Relink + Config + 结算主袋：写在 §4 说明和/或 §5.4.3。

## 质量约束

- 禁止 `?` / TBD；默认禁止读 xcodeDev 业务源
- 顺序：脚手架 → PB → hld；不得先 sync PB 再 scaffold
- 同一轮输出：骨架目录 + `protocol/*.proto` + `hld.md`（七章）
- §5 时序消息与 proto / lml / common 一致；行牌禁止「空 loop」
- §5.1 与 §5.3 同语义：`MsgEndGame`=**当局结束尾包**（HC-A9；结算袋→EndGame；定庄在开局 Zhuang；禁整场专用/禁挂中途胡/禁局末轮庄）；`MsgJoker` 相对 `MsgTakeFirst` 必须显式定序
- §6 禁止 `FAN-a~b` 区间行；多档倍必须拆行；枚举列禁止「详设分配」；`kFT…=N` 落本系列 fantype 段且前缀对齐；须钉 Path A/B；展示向叠乘须枚举进 `fan_ids`，禁旁路袋（`RC-FAN-WELD`）
- 「待确认/参数化预留」必须进 §3.5 未决表（含下游可否进详设）；§3.1「兜底」须标权威出处
- **SPEC 追溯**附录覆盖 spec_index；**§3.1 key ↔ MsgGameConfig**；**§5.3 Msg ⊆ §4.1**；带 `score_type` 的袋 **§4.1 ⊇ 时序**（`DA_SCORE_FLOW_SEQ`）
- 不产 excel
- `validate_proto_artifacts` / `check_hld_md` 任一非 0 ⇒ 本阶段未完成；**禁止** `mark_phase`
- `mark_phase` 默认会再跑上述闸门；失败拒绝写 `architected`（勿用 `--skip-gates`）

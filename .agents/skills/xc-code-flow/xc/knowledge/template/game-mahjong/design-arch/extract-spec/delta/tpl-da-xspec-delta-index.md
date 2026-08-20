<!--
@xc.asset id: tpl-da-xspec-delta-index
@layer: tpl
@stage: da
@profile: game-mahjong
@purpose: tpl-da-xspec-delta-index
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 分类增量提炼（通用）

## 输入

- frameworks `base/<类>.md`（及该类声明的交叉手册）
- 对应 `spec_*.md` + `spec_index.md` 中本类编号
- `meta/fw-meta-impl-baseline.md`（只读约束：不改 mah_frame）

## 产出

`runtime/delta_<类>.md`，结构见 `publish/delta/tpl-da-pub-delta-index.md`。

## 提炼规则

1. 逐条需求编号对照 base 手册
2. 判定仅三选一：**复用** / **调整** / **新增**（调整 ≠ 改 mah_frame）
3. 「协议影响」：无 | 扩展现有 message | 新专属 XYID（只建议，不分配号段、不写 .proto）
4. 摸打碰杠胡/权限/开局发牌：**禁止**建议同义新 XYID（见 `base/fw-mah-protocol.md`）
5. 禁止读 `xcodeDev/`；禁止抄其它玩法整表
6. **番型类（delta-fan）额外**：分层入桶必须遵守 `base/fw-mah-fan.md` §2——叠加仅操作/外部；手牌（+副露）可推断一律基础。写入 hld 要点时不得建议「清一色/断幺九改叠加」之类与该口径冲突的改判
7. **不得丢表（强制 · 闸门）**：§3 除复用/调整/新增要点外，须出 `### 不得丢（闸门）` 表（`SPEC | 落点 | 事实`）。
   - **调整 / 新增**行：说明里的路径/窗口/阶段事实各占一行
   - **复用**行：说明若写了基线没有的先后（先打 / 先摸 / 跳过某步 / 额外 Relink 覆盖），同样进表
   - 事实列只写必须出现的词（顿号分隔）
   - 落点：`§5` / `§5.3` / `§5.4.3` → `check-hld` 验 hld 章节；`M-flow` / `M-algorithm` 等 → 详设闸门验 `design/server/M-*.md`（进 Action 的边写 `AddNexts`；命名算法写 hld 已钉符号，禁另造启发式）
   - **线上 int 枚举**（`score_type`、换张方向若上线）落点必须 `§3.2`（事实含 `score_type` / `kXxx=N`）；即时流水袋消息名另占 `§5.3`。**禁止**把 `score_type` 标到 `M-flow`（闸门 `DA_KEEP_LAYER`）
   - 组装 hld 不得用 publish 示例 mermaid 覆盖本表；无表则跳过（旧 delta 兼容）

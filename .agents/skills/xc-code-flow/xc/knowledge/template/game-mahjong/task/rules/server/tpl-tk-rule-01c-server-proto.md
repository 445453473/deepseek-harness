<!--
@xc.asset id: tpl-tk-rule-01c-server-proto
@layer: tpl
@stage: tk
@profile: game-mahjong
@purpose: server proto hard acceptance (split from 01)
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 协议 .proto 硬验收（lane=server）

> 从 `tpl-tk-rule-01` 拆出，§ 编号保留。总则 / 排期 / 清单自检仍读 `tpl-tk-rule-01-server-hard-constraints.md`。
> 能力表见 `fw-mah-proto-short` / `fw-mah-proto-full`。

## 2. 协议 `.proto` 硬验收（相对 `fw-mah-proto-short` + frameworks `protocol*`）

### 2.0 父类优先 → 再自定义（强制；高于 hld/design 原文）

标准：`fw-mah-proto-short` + `frameworks/.../base/fw-mah-protocol.md` / `fw-mah-protocol-lml.md`。
骨架复用 `lml_protocol`；玩法侧可空（FIRST/LAST）。`game_gzmj` proto **不**作为任务验收必读。

**判定阶梯（能停上层就禁止下层新建）**：

| 顺序 | 协议 | 定义（枚举/常量） |
| --- | --- | --- |
| ① 框架爸爸 | `lml_protocol` Msg / `MLXY_*` | `mah_frame` / `base_define` 已有枚举 |
| ② 系列爸爸 | `<series>_protocol.proto` 真共享增量 | `common_game_define.h` |
| ③ 玩法儿子 | `<game>_protocol.proto`（可仅 FIRST/LAST） | `game_define.h`（错误码等） |

| 层 | 必须 | 禁止 |
| --- | --- | --- |
| 框架骨架 | 开局/结束/牌墙/骰子/发牌/摸打吃碰杠胡/权限/报听/重连/**财神揭晓**等走 **`lml_protocol` 已有 Msg/XYID** | 再造平行全家桶（如自建 Enter/Ready/Start/Deal/Op/Notify/Hu/Settle = 1001~1009；或 `MsgCaiShenUnveil*`） |
| 类型复用 | 按 **能力**复用（见 `fw-mah-proto-short` §0.1）：`CombInfo` / `MsgJoker` / `WinLost` / `MsgHuItem` / `MsgStartGame`… | 有 payload 却空 import；或自建 `ScoreItem`/`FanItem` 替代 `WinLost`/`MsgHuItem`；或玩法空壳造 `Msg*Stub` |
| 系列/玩法 proto | **只写①没有的增量**；系列已有 Config/Settle 时玩法禁止再抄一份；玩法财神走 `MsgJoker` | 按语义袋重建 `XxxSeatInfo`/`XxxMeldInfo`/`XxxOpInfo` 替代框架类型 |
| 业务枚举 | 财神/操作/状态等位 → **`*_define.h`**；**番型 ID → `*_fan_type.h`**；proto 字段 `int32` | 在玩法 `.proto` 堆枚举大表；或把 `*FanTypeId` 塞进 define.h |
| 任务来源 | 验收写「**符合 proto-short**」+「与 design-arch `protocol/*.proto` **同步/确认**」；**禁止**任务卡写死某一玩法专用协议金句 | 把 hld「平行 cmd 表」原样抄进 T001/T002；或要求本阶段「从零落地/编写」proto |
| 作者态归属 | `.proto` + `ensure_id_registry` 在 **design-arch**；T000–T002 只校验/同步进 code_root | 在 task/implement 从零生成两套 proto 当交付 |

**纠偏优先于 hld/design**：若上游平行协议号段，完成标准仍按本 §2 + `fw-mah-proto-short`；约束注明「纠偏」。协议正文纠偏应回 `3-design-arch` 重落盘，**不得**在 task 卡从零重写交差。

**完成标准禁写平行号段（强制；约束写「纠偏」不能豁免）**：

| 卡 | 禁止出现在「完成标准」 | 应写 |
| --- | --- | --- |
| 玩法/系列 `.proto` | `kId 1001-1009` / `1001~1009` /「玩法增量 MSGID=1001…」 | 仅 series 没有的增量 XYID（**id-registry 登记段**）；骨架行牌/开局走 `MLXY_*` |
| Start/Op 焊装、Logic | `HandleStart 按 proto 1003 路由` / `按 proto 100x` | `HandleStart`/`HandleOp` 按 **lml + 增量 XYID** 段路由 |

### 2.1 格式最低要求（确认态；正文须已由 design-arch 写好）

同步进 code_root 后的系列/玩法 `.proto` **至少**满足（与 design-arch 闸门一致）：

1. `syntax = "proto3"`；`package <keyword>_protocol;`
2. **XYID 枚举**在 `.proto` 内声明（增量段对齐 id-registry；骨架 ID 用框架）；**禁止**仅在 C++ `.h` 写 cmd 常量
3. 每个对外消息：`message MsgXxx { enum MSGID { NONE=0; ID=<xyid>; } ... }`
4. **有 payload**：必须 `import` 父协议并复用（系列→`lml_protocol.*`；玩法有独有袋→系列）。**纯 FIRST/LAST 空壳：不 import、禁 `Msg*Stub`**（链：mah_frame←common←玩法）
5. 命名对齐 `fw-mah-proto-short`；T001/T002 完成标准须含「同步/确认 design-arch `protocol/`」字样
6. `.pb.h/.pb.cc` 用工程脚本生成；不造手写 pb 任务；**禁止**完成标准写「从零编写/落地」proto（作者态在 design-arch）

> 根因对照（两代不合格）：
> ① 早期：按语义袋做 SeatInfo，无 XYID/MSGID/import。
> ② 杭麻重生：有 XYID/MSGID + 空 import `lml_protocol`，但仍自建 1001~1009 全家桶 → **不符合 `fw-mah-proto-short` 增量**。

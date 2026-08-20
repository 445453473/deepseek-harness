<!--
@xc.asset id: fw-mah-proto-full
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: full detail; default not in domain_cards. proto short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 协议（详版）

> **详版**（不进 domain_cards）。弱模型热路径用 fw-mah-proto-short.md。

写/改 `*_protocol.proto` 时强制。
总则同全模块（`fw-mah-inherit-priority-short`）：**①用父类 → ②扩展/重写 → ③最后自建**。

## 0. 协议上的 ①②③

| 顺序 | 来源 | 用法 |
| --- | --- | --- |
| ① 用父类 | `lml_protocol` | 开局/发牌/摸打吃碰杠胡/权限/听/重连 → **直接复用** Msg/`MLXY_*`/`CombInfo`/`WinLost`… |
| ② 扩展 | 系列 `<series>_protocol.proto` | 框架没有、系列真共享的增量（Config/结算/重连扩展） |
| ③ 自建 | 玩法 `<game>_protocol.proto` | **仅**①②都没有的独有消息；可空 FIRST/LAST |
| 落点旁路 | C++ `*_define.h` | 业务枚举/常量 → **define.h**；proto 字段 `int32`（不是第④套协议） |

**继承 / 依赖链（强制 · 与 C++ 一致）**：

```text
mah_frame (lml / ①父)  ←被继承—  common_game (系列 ②)  ←被继承—  <game>_server (③子，如 xzmj)
```

- **父不依赖子**：`mah_frame` 不 import 系列/玩法；`common_game` 不 import 玩法。
- **子可依赖父**：有真实 payload 时，② import+复用 ①；③ import+复用 ②（必要时再嵌 ① 类型）。
- **空壳纪律**：③ 无独有消息时，`<game>_protocol.proto` **仅** `FIRST/LAST`——**禁止**为凑数 import 父协议，**禁止** `Msg*Stub` 嵌套父类型。

**禁止反过来**：先自建 `HangzhouMahjongEnter/Op/Notify/Hu/Settle=1001~1009`，再空 import 父协议；或为过闸门造 Stub。
（下文若写「父/子」，均指本链；**不用**易混的「上/下」。）

## 0.1 能力 → 框架类型（蒸馏强制；全玩法通用）

写协议时按**能力**查表，**禁止**在任务卡写死某一玩法专用句式（如「杭麻必须写某某」）。
任务验收写「**符合 proto-short**」即可；实现与闸门按本表硬拦平行袋。

| 能力（语义） | ① 必须复用（lml） | ② 系列可增量（仅框架不够时） | ③ 禁止平行自建 |
| --- | --- | --- | --- |
| 开局/底分骨架 | `MsgStartGame` / `MLXY_START_GAME` | 创房开关全集 → `MsgGameConfig` | 自建 Enter/Start 全家桶 |
| 财神 / 癞子揭晓 | `MsgJoker` / `MLXY_JOKER` | —（模式枚举进 define.h） | `MsgCaiShenUnveil*`、玩法侧再造揭晓包 |
| 摸打吃碰杠过听权限 | 对应 `MLXY_*` Msg | — | 平行 Op/Notify 号段 |
| 胡结果 / 番 id 列表 | `MsgHuEx` + `MsgHuItem`（`fan_ids`） | 见下「局结算展示因子」 | 用自建 `FanItem` 袋**替代** HuEx |
| 单座得失分 | `WinLost`（可挂在 HuEx / 结算扩展袋） | — | 自建 `ScoreItem{seat,score}` 平行袋 |
| 流局 | `MsgDrawn` | — | 仅用 bool 字段假装流局全家桶 |
| 当局结束 / 实时总分 | `MsgEndGame`（当局尾包）/ `MsgPlayerScore` | 系列当局结算袋先于 EndGame；整场打满另走系列/大厅（**勿**用 EndGame 冒充整场） | 玩法再抄一份与系列双份；把 EndGame 标成整场专用；EndGame 早于结算袋 |
| 副露 / 供选 | `CombInfo` | — | `XxxMeldInfo` / `XxxOpInfo` |
| **行牌中态 / 事件** | 先按 `fw-mah-mid-state-short` 判 A/B/C/D/E | 仅 **D 类**才②加**一个**快照袋；B 用 `MsgNotifyInfo`（可广播） | 未分类就塞满 `MsgGameState`；每态一条③ `*Notify` |
| **重连行牌中态** | **先完整对齐** Relink 骨架（含 OutMah/Power/**PlayLmts**） | 有 Config 则嵌；**仅有 D 类**才嵌同一快照袋 | 削薄骨架；或以为「只要 PlayLmts」能还原桌上规则态 |
| **创房/规则快照** | — | 系列若有 Config 袋 → **重连入口 Relink 必须能还原**（嵌 Config 或等价字段） | 假定客户端仍持有开局 Config |
| **局结算展示因子** | `MsgHuEx`/`WinLost` = 番与得失分骨架 | **一个**结算扩展 Msg：A 类结果（承包座位等）进模块/`extra_items` | 局结+大结双 Settle；行牌碎 Notify 各带半套结果 |

**判定**：能力已在①有 Msg → 必须发/嵌套该类型；只有①字段不够才进②；③永远禁止「同名同义再造一套」。
**中态细则**：`fw-mah-mid-state-short.md`（结果标记 / Notify 边界 / 何时才要 GameState / 重连靠什么）。

**Relink 扩而非削（强制）**：

从 `common_protocol` 对齐系列 Relink 时：

1. **先保留骨架嵌套的 lml 块**（剥 `reserved // was *` 后字段可顺延，但**类型集合不得删**）
2. **再追加** Config；**仅存在 D 类中态时**再追加同一快照袋
3. Config / D 类快照袋必须嵌进**所有已存在**的 `MsgRelinkOnTakeFirst` / `MsgRelinkOnAction` / `MsgRelinkOnSubHu` / `MsgRelinkOnPlayEnd`（同一只袋，禁止只补长阶段）。**已存在**＝框架 Relink 骨架袋；③ 新建阶段若有独立 Recommend/Submit/Result，必须另开 `MsgRelinkOn*`，禁止把进行中进度塞进 TakeFirst + 中态交差
4. **禁止**把 `MsgRelinkOnAction` 削成「只有牌面+中态」几字段；也禁止无 D 类却硬造空 state

`MsgRelinkOnAction` 骨架最少须含（类型级，名可本地化）：
`MsgEndWait` · `MsgStartGame` · `MsgJuData` · `MsgThrowChip` · `MsgWallMah` ·
**`repeated MsgPlayerMah`** · **`repeated MsgOutMah`** · `MsgTurnData` · `MsgPower` ·
`MsgPlayLmts` · **`repeated MsgHuEx`**。
玩法有财神/癞子时：揭晓后 Relink（至少 **Action / SubHu / PlayEnd**）还须能嵌 **`lml_protocol.MsgJoker`**（完整 jokers/open；**禁止**只用中态 `joker_mah` 标量替代；**禁止**仅靠独立 `SendSceneOnRelinkJoker` 交差却不在 Relink 袋嵌套）。
`MsgRelinkOnSubHu` / `MsgRelinkOnPlayEnd` 同理：以 common 对应消息的 lml 嵌套集为下限，再追加 Config/state/Settle[/MsgJoker]。

**XYID 占号（强制 · 系列公共协议；普通 / 重连分开）**：

```text
普通协议：FIRST+1 起顺序挨号（Config / Settle / State…），且全部 < relink_begin
重连协议：MsgRelinkOn* 从 relink_begin 起连续占号
relink_begin = floor( (LAST - 50) / 10 ) * 10
```

例：`FIRST=2560` / `LAST=2816` → `relink_begin=2760`
→ 普通 `2561,2562…`（止于 `<2760`）；重连 `2760,2761…`；两块之间 / 重连之后的空号留给后续增量。

**禁止**：Relink 从 `FIRST+1` 堆段首；普通协议号 ≥ `relink_begin`；两块交叉或混排。
闸门：`validate_proto_artifacts`（`RELINK_XYID_BAND`）。

**硬自检（arch 落盘前；不通过不得 mark_phase）**：

1. **禁止历史 reserved**：不得保留 `reserved … // was *`
2. **Relink 不削骨架**：Action/SubHu/PlayEnd 满足上表类型下限，再扩中态/Config
3. **行牌中态**：符合 `fw-mah-mid-state-short`（A/B/C/D/E）；禁止每态一条③ Notify；禁用 D 硬塞满状态袋
4. **Config/中态进重连**：有 Config 或 D 类快照袋 → **已存在的** TakeFirst/Action/SubHu/PlayEnd 凡存在必嵌（禁止只补 Action；③ 固定交互阶段须自有 `MsgRelinkOn*`）
5. **结算单袋多模块**：一个结算扩展 Msg；A 类局终结果进此袋；行中要展示原因的分另走带 `score_type` 的即时流水（不替代 HuEx、不拆平行 Settle）
6. **注释完备**：见 §1.0
7. §1 一行写明：各中态功能点通道选型（A/B/C/D/E）+ Relink（OutMah/Power/Lmts[/D-state]）+ Config + 结算主袋名
8. **XYID 占号**：普通 `FIRST+1↑`、重连 `floor((LAST-50)/10)*10↑`，两块分开（见上）
9. **有财神则 Relink 嵌 MsgJoker**：Action/SubHu/PlayEnd 字段级可见 `lml_protocol.MsgJoker`（中态标量不够）

## 1. 格式硬要求

### 1.0 注释（强制 · 低端模型易漏）

落盘的每个 `*_protocol.proto`：

1. **文件头**：`syntax` 前或后有段注释（系列/玩法、登记号段、①②③职责一句）
2. **每个** `message` / 顶层 `enum`：声明行**上一行**有 `//` 说明用途
3. **每个业务字段**（含 `repeated`；不含 `MSGID` 内 `NONE/ID`）：行尾或上一行有 `//` 中文短注
4. **XYID 枚举项**：每个业务项旁注释方向/阶段（S→C 等）

无注释 ⇒ 闸门失败，不得 mark_phase。

### 1.1 其余格式

1. `syntax=proto3`；`package <game|_series>_protocol;`，文件名 = package stem + `.proto`
2. **命名**：系列已占短码时玩法默认 `std`/短变体；禁 module 全小写长连写
3. **XYID 枚举**只在 `.proto`；业务 ID ∈ `(FIRST, LAST)`，**禁止**复用 common `1400–1406`
4. **`*_FIRST` / `*_LAST` 仅边界**；业务 MSGID ≥ begin+1；禁无 alias 的同值
5. 每个对外消息：`message MsgXxx { enum MSGID { NONE=0; ID=<xyid>; } ... }`
6. **有 payload 才 import 父协议**：②有业务字段 ⇒ import+引用 `lml_protocol.*`；③有独有袋 ⇒ import 系列（需要时再嵌 `lml_protocol.*`）。**纯 FIRST/LAST 空壳：不 import、不 Stub**
7. 玩法/系列只加①②没有的增量；禁 1001–1009 平行全家桶；**禁 `Msg*Stub` 占位消息**
8. Relink：**扩 common 骨架，不削薄**（见 §0.1）；剥 `reserved // was *`；XYID 用本系列段，且按上节「普通/重连分开」占号
9. ③有独有袋时 import ②；禁双份配置/结算袋；空壳 ③ 不 import


10. 结算/财神去重见 §0.1；Step 禁直 `SendMessage`
11. 改 proto 走工程生成脚本；不手写 `.pb.cc`
12. XYID 段须已 `id_registry` 登记；作者态在 design-arch

### 1.2 ②③ 新增动作命名（强制；不改①、不改已冻结名）

只约束**同一动词的请求+主结果**成对新增。①已有名（`MsgPlayC`/`MsgPlayS`、`MsgCancel`、`MsgStartGame`、`MsgNotifyInfo`…）与已落盘②③消息（如 Recommend/Submit/Result）**一律不改名**。

| 后缀 | 方向 | 何时用 |
| --- | --- | --- |
| `MsgXxxC` | C→S | 客户端请求 |
| `MsgXxxS` | S→C | 该动作主结果。①行牌里 S **已经是全桌广播**，不要再为同一动词加第三条 |
| 通知 | S→C | **可选第三条**。仅当操作者单播与全桌广播 **payload 不同** 才拆；轻提示（飘字/音效/`flag`+`seat`）优先① `MsgNotifyInfo` / `MsgActionNotify` |

**不是全包后缀**：开局/发牌/权限/配置/重连/结算按语义命名（`MsgGameConfig`、`MsgRoundSettle`、`MsgRelinkOnAction`），不强加 C/S/Info。嵌套袋（`CombInfo`、`MidState`）不是对外 XYID，不套这套后缀。

阶段协议若是「服务端先推 → 客户端提交 → 结果广播」，用 Recommend/Submit/Result（或既有名），**禁止**硬套 C/S/Info。

XYID 旁注仍写 `C→S`/`S→C`（§1.0），不靠后缀推断方向。

## 2. 反例（禁止照抄）

- 仅按 frameworks `proto-common.md` 生成 `HzmjSeatInfo` 语义袋、无 XYID/MSGID
- 有 XYID + 空 import，仍平行造 1001~1009 全家桶（不合格形态）
- 框架已有 `MsgJoker`，玩法再造 `MsgCaiShenUnveilNotify` / **`MsgFanCaiShenResult`** + 误挂 `WinLost`
- 系列 proto 定义了结算/配置 payload，却 0 处 `lml_protocol.*`（空 import；闸门 `EMPTY_LML_USE`）
- 玩法空壳为过闸门造 `MsgXxxStub { lml_protocol.WinLost … }` 或无业务仍 import 父协议（应仅 FIRST/LAST）
- 玩法空壳把系列 `*_NONE`/`*_FIRST` 注释套过来（`未知协议（protobuf3…）` / `系列协议起始ID` / `玩法专属段起始`）；应为 `NONE=0` 无旁注、`FIRST/LAST`「起始/结束标记，不实际发送」
- hld §4.1 同时冻结 `MsgJoker` 与 `MsgFanCaiShenResult`（矛盾；`check_hld_md` 硬拦）
- `game`/`package`/文件名三者 stem 不一致，或把业务 module 长名直接当协议 stem（命名见 design-arch rules）
- `*_FIRST = 2816` 与 `*_TAN_INFO = 2816` 同值；或 hld 写 `MsgRelinkPlayEnd` 而 proto 为 `MsgRelinkOnPlayEnd`
- 结算已用 `WinLost`，再平行定义 `ScoreItem`；胡已有 `MsgHuItem.fan_ids`，再造 `FanItem` 替代 HuEx
- Relink 残留 `reserved … // was *`；或 **削薄** `MsgRelinkOnAction`（缺 Wall/Power/PlayLmts/`repeated PlayerMah` 等）
- 为各中态功能各造③ Notify；或未判 A/B/C/D/E 就默认胖中态快照袋
- 每个新动作强制三件套 `MsgXxxC`/`MsgXxxS`/`MsgXxxInfo`；或为凑 Info 平行 Notify；或给开局/Config/Relink/嵌套袋套 C/S/Info；或把已冻结 Submit/Recommend/Result 改名凑后缀
- 用 `MsgNotifyInfo` 塞结构化进度；重连只补 PlayLmts 却要求还原桌上规则态 UI
- 有 Config 但 Relink 不嵌；局结+大结两个平行 Settle 主袋；A 类结果不进结算袋

- proto **无中文注释**（message/字段裸奔）
- Relink 消息 ID 抄 common `1400–1406`（须落在本系列登记段）
- Relink 从 `FIRST+1` 堆段首，或把 Config/Settle 排进 Relink 尾段混号（须：普通 `FIRST+1↑`、重连 `floor((LAST-50)/10)*10↑`）
- 任务卡写死具体 Msg/字段名（应写能力规则 + 自检）
- 业务枚举（`CaiShenMode`/`OpType`…）整表塞进玩法 proto，而不进 `common_game_define.h`；或把 **番型 ID** 塞进 define 而不进 `*_fan_type.h`

- `MsgGameConfig` 与玩法 `TableInfo` 字段 1:1 双份
- 生成物留「段位待登记」再手改注释冒充已登记
- 任务卡写死某一玩法专用协议句当唯一验收（应写「符合 proto-short」）

标准：本短卡 + frameworks `fw-mah-protocol-lml.md` / `fw-mah-protocol.md`；玩法侧可空（FIRST/LAST）。

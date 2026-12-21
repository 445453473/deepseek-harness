# Context 协议出口怎么写

见对照。

## 1. 对照

- 对照：Step 只调 `GetContext()->SendXxx()`；本层行中独立下发的配置袋 / Rec / S / 流水袋是否各有 `Send*`（不含 Relink 壳、不含 Relink 嵌套的 ① 袋）；已冻 `Msg*Rec` 是否各有 `Send*Rec`；业务 `SendXxx` 走 `SendMessage` 还是 `SendScene`；`SendMessage` 第一参抄什么；`Send*Rec` 有座时第四参抄谁；已立项 `GetXxx` 的形参与取值形态照抄到什么程度；`Fill*` 从 Data 组包；结算袋 `Fill*` 是否逐行抄袋；`Fill*` 从 `TMahs` / 自建结构抄 proto 还是把 `Msg*` 写回 Data；Data §2 为「无」时能不能编袋名；Relink 一次 `SendSceneOnRelink*`；Relink 词根先抄框架已有出口还是按类名另造；定庄后 `ju_data`；配置袋 `GetFanMult` 的 fanid 怎么抄、冻结清单没有对应番怎么填。
- 不对照：XYID 怎么编号；Action 怎么分发。

## 2. 做法

### SendXxx

1. 继承 `BaseContext` / `CommonGameContext`，`#include "protocol/*_protocol.pb.h"`。给类型安全的 `GetSvrData` / `GetSvrCfg`。该有的：`SendSceneOnRelink*`、`SendXxx` / `FillMsgXxx`。
2. **发包**：Step 只调 `GetContext()->SendXxx()`。**不要**在 Step 里 `new` proto、`SendMessage`、`SendScene`、自造 `BroadcastMessage`。业务 `SendXxx` 只调 `SendMessage(msg.ID, msg, ...)`。调用句只写这一口。只有 `SendSceneOnRelink*` 才调 / 才写 `SendScene`。
**硬卡**：只抄协议表里本层自建、方向 S→C、行中独立下发的配置袋 / Rec / S / 流水袋，各占 `Send*`，词根 = 消息名去掉 `Msg`。`MsgXxxRec` → `SendXxxRec`；`MsgXxxS` → `SendXxxS`。系列 `MsgRelinkOn*` 只占 `SendSceneOnRelink*`，禁止再造 `SendRelinkOn*`。C→S 不占 `Send*`。Relink 嵌套的 ① 袋与父类已有出口不占新 `Send*`。禁止把行中该发的 Rec / S / 配置袋 / 流水袋省成只嵌 Relink。禁止 `SendMsgXxxRec`。开窗 / 收齐必须发 `Send*Rec`，禁止只写结果跳 `Send*S`。其余何时发由 Step / Judge 定；Context 只管怎么填、怎么发（`RC-REC-STEM`）。阶段提示包（`Msg*Flow` 一类）必须写清成立条件（例：仅在上楼成立时发）；每局固定发的也要写明「每局固定发」，禁止不写条件。
   **硬卡**：`SendMessage` 第一参只准 `msg.ID`（proto 实例上的 ID 常量）。禁止手写消息号，禁止裸枚举名，禁止改写成 `package::消息号枚举`。`Send*Rec` 形参有 `seat` 时，`SendMessage` 第四参必须抄该 `seat`。禁止省座走默认广播。配置袋 / `Send*S` 才允许默认座广播（`RC-SEND-CHANNEL`）。
3. **出牌限制袋**：能打哪些张由 `PlayStep` 先 `MakePower`，再 `SetPlayLimit` 写入 Data，Context 只 `Fill`/`Send` `MsgPlayLmts`。**禁止**在 `MakePower` 里滤 comb 当限制。父类不算这份名单时，不能因为基线也有这只消息就标 ①。
### Relink

1.    **硬卡**：Relink 归属：基类一只 Idle + 单只 Relink，Idle 继承不重写。系列自己一只 Relink（新 XYID），从基类那一只拿来再加系列差量，不按阶段另拆。玩法从系列那一只拿来，有差量才另建一只。每个焊上的 Step 必须有本层 Relink 出口；吃碰杠胡听共用 Action 出口。`NextTake` / `SelfTake` / `ZhuangSelfTake` 共用 Take 出口。阶段按需填字段，没有的不发。所有 `SendSceneOnRelink*` 的 `SendScene` 第四参必须传当前座位场景时钟（系列已有 `GetSceneClock` / `FillMsgClock` 出口）；Idle 也传，禁止默认 `Clock()`。
**范围**：以下 2–3 条只用于父层出口已经按阶段拆开时核对嵌哪些字段。本层不另拆出口。
`OnRelink(int16_t)` **一次** `return GetContext()->SendSceneOnRelink*(seat)`。吃 / 碰 / 杠三型 / 胡 / 听没有子窗口时只调 `SendSceneOnRelinkAction`；有子窗口（碰 / 杠 / 胡 / 听 / 亮倒 / 补杠结算）时按基类口调 `SendSceneOnRelinkSub<Type>`，禁止用子窗口出口顶替阶段包。三只摸只调 `SendSceneOnRelinkTake`，填本层 Relink 的 Take 字段（本层没有 `take` 就不填）。禁止新开 `SendSceneOnRelinkWait`（`RC-PROTO-RELINK-SKEL`）。不要转去另一只 Step 再拆包发 Recommend / Power。空转发父类的 override 删掉。已有 Relink 袋只能加不能删。Idle 禁止填 `config` / 牌面。
   规则：`SendSceneOnRelink*` 只填本阶段所属系列 `MsgRelinkOn*` 已冻结字段；基类模板才是其 Scene 的 `base`/顶层袋（以模板 proto 为准）。禁止从邻阶段或框架常识抄字段。本阶段没有的字段（例：TakeFirst 消息无 `turn_data`）→ 回 2-arch 补协议字段，禁止在 dd 里点名该字段、禁止拿邻阶段字段顶。本只没有 `men_feng` → 门风走已嵌的 `start_game`，禁止另填。本只没有 `take` → 摸牌态只能按本只已有字段组包（无对应字段就回 2-arch 补），禁止 `mutable_take` / 另填 `MsgTake`。本只已冻结有 `take` 才填 `MsgTake`。
2. **Relink 子表列哪些**：子表只列本局环上焊上的 Step 对应出口；`SendSceneOnRelinkGameIdle` 本层发 Idle 才进。做牌 / 骰：环上不焊则不要进子表。吃碰杠胡听不进子表独立行，归 `SendSceneOnRelinkAction`。**禁止**为没焊的类留空骨架行。其余自建阶段只列环上真有的。
3. **Relink 子表格式**：进了子表的每一只禁止标 ①，必须各占一组编号步骤。**进了子表的每一只 `SendSceneOnRelink*` 禁止标 ①**，必须各占一组 `### `{符号}`` 编号步骤，不要并格。父类能发、本局无差异：主表标 ②，格子写清调哪只父类出口、嵌哪只袋；禁止标 ① 空过。不进子表才是不写。
   规则：Context 子表标 ②：Context 这只出口要写格子。Step 仍按父类有没有差异标：父类 Step 已走同一只出口、袋无差异时 Step 仍 ①，禁止只为换名 overlay `OnRelink`（`RC-INHERIT-P123`）。禁止因为 Context 子表标了 ② 就给 Step 也标 ②。
**硬卡**：`SendSceneOnRelink*` 抄父类 `OnRelink` 已调的那只。三只摸父类出口填同一只系列 Take 消息，禁止按类名再开 `OnNextTake` / `OnSelfTake` / `OnZhuangSelf` 壳。没有框架口的自建阶段才按类名词根新开。基类没有同名虚函数的新开口，声明不要 `override`，不限于某几个阶段。出牌基类口是 `SendSceneOnRelinkSubPlay`，本层新开 `SendSceneOnRelinkPlay`，禁止当基类 override。`CKong`=暗杠，`TKong`=补杠，`MKong`=直杠（`RC-STEP-IDENTITY`）。`SendSceneOnRelink*` 组包实参只来自形参、本只已立项 Data 口或本篇显式声明的局部量；禁止裸写 `askid` / 候选袋等未声明变量；候选需重算时写明由调用方传入哪只袋 / 哪只查询，禁止在出口里隐式重算。
### 组包

1. 只调 Data 详设 §2 已立项的 `GetXxx`，函数名 + 参数个数 + 取值形态逐字照抄立项签名。`AutoProperty` / `AutoPropertyBySeat` 给的是返回值式 `GetName()` / `GetName(seat)`，禁止裸 `Name()`，禁止套 setter 两参写成出参 `GetName(seat, out)`。父类 `IsXunLimit*` / `IsDiscard` / `IsRobKong` / `IsDuoXiang` 照抄、禁止加 `Get`。三只袋形禁止互抄：`void GetHands(int16_t seat, TMahs& mahs)` 出参、`TCombs GetAllCombs(int16_t seat)` 返回值、`GetSettleItems(items)` / `GetFlowRecords(seat, out)` 出参。
   每个自行组包的 `Send*` / `SendSceneOnRelink*` 分别声明本函数的消息实例类型与变量名，类型取本层已冻结协议；`Fill*` 写明消息参数类型与变量名。字段调用只用本函数声明的实例或参数。
   **硬卡**：局终袋只抄 Data 已立项 `AddSettleItem` / `GetSettle*` 行，禁止 `GetFlowRecords` 当 `SettleItem`。`Fill*` 必须逐行抄进 `repeated SettleItem`，禁止按种类名挑选、禁止只抄总分、禁止漏行。协议字段名与 `add_` 抄已落盘协议，名单复数跟类型走：容器 `from_seats`，标量 `from_seat`。值从 Data 同行成员写入。父类若按种类名组包或读流水袋顶分项，本层必须 overlay，禁止标 ① 当无差异。`Send*Rec` / `Send*S` 的 `###` 必须写出完整形参。一次公开写无座；按座才写 `seat`。禁止只留函数名让调用方猜。
    **硬卡**：`Fill*` 的 `add_` / `set_` / `mutable_` 逐字抄本消息已冻结字段名与行类型。本消息没有的字段禁止填，禁止按职责臆造近义 add。`repeated` 行类型是嵌套 message：先 `add_行名()` 拿行指针，再填行内已冻结字段；禁止 `add_行名(标量)`。`repeated` 标量（int32 / bool 等）只能 `add_字段(值)`，禁止 `set_字段(值)` 或 `mutable_字段()`。显示牌值袋与选项行袋分字段时各自按类型填，禁止把牌值 add 进选项行。`S` 行只填本行已冻结字段，禁止把 `Rec` 推荐袋 / 另一只袋填进本行没有的字段。
2. `Fill*` 候选或提示：逐字段抄已立项来源；有推荐牌时从已立项 `GetXxxRec` 抄，方向按需求从方向袋抄。禁止从 `bool GetChips(std::vector<uint8_t>&)` 或 Rec 袋抄方向。需求有选牌前方向时禁止 Rec 协议漏方向、只靠 `S` 或 `ThrowChip`。`Send*Rec` / `Send*S` 调用必须照抄本篇已立项形参，禁止无参重载。Data §2 整节「无」时禁止写口头袋名交差；没有已立项 `GetXxx` 就停。Relink 要不要带已发生结果，问 Data，别自己扫座位。禁止 `GetIsAllXxx` / `GetIsXxxAll` 两套并存。多只骨架相同，每只格子仍写全读哪个 `GetXxx`。产物禁止「同上 / 同前 / 见上 / 并入上组」。
   **硬卡**：定庄及更后的 `SendSceneOnRelink*` 必须填 `ju_data`，禁止只填 `start_game`。开局那只可以不填。
3. **怎么加出口**：父类已经能发这种包，直接用，别再包一层同名 `Send*`。函数体只调父类、没差异，不算 override，删掉。同一骨架靠枚举 / 字段区分就行，别每个事件一个 `Send*`。
4. 组包只读 Data / Config，禁止现算现改，禁止自编过程号。状态先写进 Data，再调发送。`FillMsg*` 从 `GetSvrData()` 组包。组包读 Data 写成 `GetXxx` / `GetSvrCfg()->GetYyy`。`int32` 过程字段填 define 已冻枚举。
   **硬卡**：`Fill*` 从 Data 的 `TMahs` / 标量 / 自建结构抄进 proto，禁止把 `Msg*` 写回 Data（`RC-DATA-BAG`）。同号直填只当访问器取值与冻结 JSON 合法取值同型同号。类型不同（bool 对 `0/1` 档，或 `int32` 档对 bool）必须按合同 `0/1` 单写映射后再填，禁止把 bool 当档位直填。禁止写「逐字段回填」交差。禁止另编第三套档位数字，禁止按另一套注释反转。协议字段语义是花色时，直接赋 `kMSNone` / `kMSWan` / `kMSTiao` / `kMSTong`，禁止按数字对照换算（`RC-TILE-SUIT`）。
### 配置袋

1. `GetFanMult` 的 fanid 逐字抄本系列冻结表完整枚举名，必须先 `#include` 本系列 `*_fan_type.h`。落盘禁止留下字面 `kGftid*`。禁止从脚手架枚举、他系列旧符号或 Config 开关名推。
   **硬卡**：配置袋只填冻结清单里真实存在的完整枚举名。协议字段还在、清单没有对应番 → 该字段保持默认 `0`，禁止伪造 ident。协议字段 / JSON key 对完整枚举名认创房 `LoadBox` 已写的同一条映射，禁止按字段名近义对照（`RC-FAN-BAG`）。
2. 财神：先 `SetOpen` / `SetJokers`，再 `SendJoker`。没写完就发，不行。
3. common 的 `virtual Send*`：要么真正 Fill+Send，要么 `=0`。别空体或只 `LOGD`。
### 哪层出口

1. `Msg*` 在哪层 proto，`Send*` / `Fill*` / Relink 就在哪层：系列 proto → `CommonGameContext`（`virtual`）；只有玩法 proto → `GameContext`；lml → `BaseContext`。
2. 有 `SendSceneOnRelinkJoker`：必须嵌完整 `MsgJoker`。别只 `SetOpen+SendJoker+SendPlayerScore`，行牌 Relink 却没有 `MsgJoker`。
3. 结算袋也一样：状态先写进 Data，出口跟已落盘 proto 所在层。袋名跟 proto，别写死某一个 `SendSettleEx`。局终只有一个扩展袋。Result / Algorithm 别拼 proto 向量传入。common 发玩法袋别 include 玩法 `*.pb.h`（纯虚，玩法自己 override）。`Send*` / `Fill*`：只有组包或发送策略真有差异，或父类没有这个出口，才 ② / ③。**Relink 不走这条**：子表已列的 `SendSceneOnRelink*` 一律 ②/③ 且写格子，走 Relink 第 3 步，禁止因「父类能发」标 ①。


### 重连子态

- 阶段有子窗口（碰/杠/胡/亮倒/补杠结算）时，重连必须下发对应 `SendSceneOnRelinkSubXxx`，不只发阶段包。
- 子态消息与 Step 一一对应；禁止用阶段包顶所有子态。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `protocol/*_protocol.pb.h` | 系列协议头；禁止只写文件名 |
| `SendXxx` / `FillMsgXxx` / `Send*Rec` / `Send*S` | 发包 / 组包；只占本层行中独立下发的配置袋 / Rec / S / 流水袋；词根去掉 `Msg`（Rec / S 再去掉后缀）；Relink 壳不占业务 `Send*`；禁止 `SendMsgXxxRec`；`###` 写出完整形参；Step 只调 `GetContext()->SendXxx()` |
| `SendMessage` | 业务 `SendXxx` 唯一发包口；第一参只准 `msg.ID`；`Send*Rec` 有座则第四参抄该座，禁止默认广播；配置袋 / `Send*S` 才广播；禁止手写消息号 / 裸枚举 / `package::消息号枚举`；禁止业务口写 `SendScene` |
| `SendScene` | 只在 `SendSceneOnRelink*` 里用 |
| `SendSceneOnRelink*` | Relink 一次出口；返回 `bool`，参数 `int16_t`；进子表禁止 ①，必须 `###`；抄父类 `OnRelink` 已调的那只；基类已有同名虚函数才 `override`；新开口不要 `override`；出牌禁止 `SubPlay` |
| `SendSceneOnRelinkSpecf` | 做牌 Relink 出口；环上焊了才进子表 |
| `GetXxx` / `GetSvrCfg()->GetYyy` | 组包只读 Data / Config；函数名 + 参数个数 + 取值形态照抄立项签名；`AutoProperty*` 是 `GetName()`，禁止裸 `Name()`；父类 `IsDiscard` / `IsRobKong` / `IsDuoXiang` / `IsXunLimit*` 禁止加 `Get`；`GetHands` / `GetSettleItems` 出参，`GetAllCombs` 返回值，禁止互抄；`Fill*` 从 `TMahs` / 自建结构抄 proto，禁止回写 `Msg*`；`add_` / `set_` / `mutable_` 抄本消息已冻结字段，嵌套行先 `add_行名()` 再填行内，禁止 `add_行名(标量)` / 臆造近义 add |
| `GetFanMult` | 配置袋倍率；只填本系列冻结清单真实存在的完整枚举名；清单没有则字段默认 `0`；对号认 `LoadBox` 同一条映射 |
| `SetOpen` / `SetJokers` / `SendJoker` | 先写再发 |
| `MsgPlayLmts` | 只 Fill/Send；名单由 `PlayStep` `SetPlayLimit` 写入 |

## 4. 反例

只改违规处，**不要**整份 Context 重写。

1. 没有 `protocol/*_protocol.pb.h`、没有 Send / Fill / Relink。
2. 空转发标 override；或本层新 Relink 口标 override；或同构事件拆一堆 `Send*`。
3. 业务 `SendXxx` 调用句写了 `SendScene`；或把 Relink 壳 / 嵌套 ① 袋抄成业务 `Send*`；或行中该发的配置袋 / Rec / S / 流水袋只嵌 Relink 不占 `Send*`；或 `SendMessage` 第一参手写消息号枚举。
4. 系列 `Msg*` 只在玩法实装，或 common 组玩法袋 / 不是 `virtual`。
5. 没写完就 `SendJoker`；或 Relink 有财神不嵌 `MsgJoker`。
6. 转调另一只 Step 的 Relink；`HandleMessage` 顶 `OnRelink`；Context 造提交入口。
7. 自己扫座位判断结果；或改 Data §2 标题 / 发明 `GetIsXxx`。
8. 组包不写 `GetXxx`；把 `GetName(seat)` 调成两参出参式；或配置袋档位另编号再换算；或把 bool 口当 `0/1` 合同字段直填；或花色按数字对照换算再赋；或结算袋 `Fill*` 按种类名挑选 / 只抄总分 / 父类这样组包仍标 ①。
9. `MsgPlayLmts` 标 ①；或 `MakePower` 滤 comb 当限制。
10. Relink 格子「同上」/ 多只并格 / 已列却标 ①；没焊还列空骨架行；Idle 出口填了 `config` / 牌面；吃碰杠胡听另列 `SendSceneOnRelinkWait` / `Sub*`；三只摸各开一只 Relink 壳，或 `OnTake` Relink 漏 `MsgPlayLmts` / 抄上 `MsgPower`；`OnTakeFirst` 本只没有 `men_feng` 却另填；`OnTake` 本只没有 `take` 却 `mutable_take`。
11. `GetFanMult` 用了族名占位却不 include 本系列番型头；或从脚手架 / 开关名推 ident。
12. 协议字段还在却伪造已删 / 他系列枚举；或按字段名近义对到另一只冻结番。
13. `Send*Rec` 形参有座，`SendMessage` 却省第四参走默认广播。
14. `Fill*` 把牌值 `add_` 进嵌套行袋，或臆造本消息没有的 `add_*` / `mutable_*`；`S` 行填了本行没有的字段。

## 5. RC-*

一类：`RC-PROTO-OUTLET`。一类：`RC-FAN-BAG`。一类：`RC-SEND-CHANNEL`。

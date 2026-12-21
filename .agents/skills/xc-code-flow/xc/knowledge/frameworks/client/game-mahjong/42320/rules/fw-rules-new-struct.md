<!--
@xc.asset id: fw-rules-new-struct
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/rules/fw-rules-new-struct.md
@delta: override
@source: assets/42320/script/protocol/**, assets/42320/script/data/HangzhouMahjongGameData.ts, assets/42320/script/layer/HangzhouMahjongMahResultView.ts
@purpose: 杭州麻将客户端协议结构、业务接口、结算类型、数据对象的落点与约束
@consumers: client 3-design/4-code
-->

# 新增结构体 / 接口（杭州麻将 42320）

> 先判定是「协议消息」「玩法数据」「结算 View 数据」还是「运行时接口」。
> 42320 的协议类型来自生成文件，不能手写替代；玩法业务结构放 GameData / 配置 / View 接口。

## 1. 分层落点

| 类型 | 落点 | 现有例子 |
|---|---|---|
| 框架协议消息 | `base_mahjong/protocol/lml_protocol.ts` | `MsgStartGame`、`MsgPower`、`MsgResultHu` |
| 杭麻协议消息 | `script/protocol/hzmj_protocol.ts` | `MsgTanUpdate`、`MsgPiao`、`MsgJuData`、`MsgRelinkOn*` |
| 公共协议 | `script/protocol/common_protocol.ts` | `MsgSettle` 等（当前未注册） |
| 玩法数据对象 | `script/data/HangzhouMahjongGameData.ts` | `HangzhouMahjongGameData`、`ITanItem`、`IBaoSettleItem` |
| 基座数据对象 | `base_mahjong/data/BaseMahGameData.ts` | `BaseMahGameData`、`ComboData`、`ICombInfo` |
| 局内通用接口 | `base_mahjong/config/BaseMahDefine.ts` | `TingMahInfos`、`EndType`、`IBoxRoomMahResult` |
| 结算 View 数据 | `script/layer/HangzhouMahjongMahResultView.ts` | `IhangzhoumahjongMahResultViewData` |
| 规则快照 | `script/data/HangzhouMahjongGameData.ts` | `IHangzhouMahjongGameConfig` |

规则：数据结构不定义在 View 层（结算 View 数据类型除外）；业务字段不塞 `BaseMahGameData`；生成文件不手改；`Long` / `UNRECOGNIZED` 保留。

## 2. 步骤

### 2.1 新增协议消息

1. 在 proto 源定义消息（本仓库以生成文件为准）。
2. 重新生成 `lml_protocol.ts` / `hzmj_protocol.ts`；禁止手改。
3. 在 `HangzhouMahjongController` 注册对应 Cmd。
4. Cmd 内逐字段映射到 GameData；不要整对象赋值。

### 2.2 新增玩法数据字段

1. 判断是基座通用还是杭麻专属。
2. 通用 → `BaseMahGameData`（同步 42320 这份 copy）；专属 → `HangzhouMahjongGameData`。
3. 加字段 + `init()` 复位 + Cmd 写入点。
4. 若参与重连，补 `recoverCmd` 写入。

### 2.3 新增结算 View 字段

1. 在 `IhangzhoumahjongMahResultViewData` 加可选字段（`?`）。
2. 在 `HangzhouMahjongMahMainView._buildResultPayload` 组装。
3. 在 Mid / Left 消费；不要反向写回 GameData。
4. 先确认 `IBoxRoomMahResultNewViewData` 是否已有同义字段。

## 3. 禁止

- **禁止把玩法私有协议消息塞进 `lml_protocol.ts` / `common_protocol.ts`**（框架 / 公共文件）；即不要往 `LML_XYID` 里塞玩法协议号，应放 `hzmj_protocol.ts` 的 `HZMJ_XYID`。
- 禁止手改 protobuf 生成文件的消息结构；`Long` / `UNRECOGNIZED` 保留。
- 禁止在 View 层定义业务结构体（结算 View 数据类型除外）。
- 禁止把业务字段塞进 `BaseMahGameData`；用 `HangzhouMahjongGameData` 扩展。
- 禁止手写一份协议类型替代生成类型。
- 禁止把 snake_case 协议对象直接赋给 camelCase 数据字段。

## 4. 真相源

- `assets/42320/base_mahjong/protocol/lml_protocol.ts`
- `assets/42320/script/protocol/hzmj_protocol.ts`
- `assets/42320/script/data/HangzhouMahjongGameData.ts`
- `assets/42320/base_mahjong/data/BaseMahGameData.ts`
- `assets/42320/base_mahjong/config/BaseMahDefine.ts`
- `assets/42320/script/layer/HangzhouMahjongMahResultView.ts`

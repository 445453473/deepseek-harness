<!--
@xc.asset id: fw-rules-cmd
@layer: fw
@stage: 3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/rules/fw-rules-cmd.md
@delta: override
@source: assets/42320/base_mahjong/protocol/BaseMahCmdBase.ts, assets/42320/base_mahjong/control/BaseMahController.ts, assets/42320/script/control/HangzhouMahjongController.ts, assets/42320/script/protocol/**
@purpose: 杭州麻将客户端 Cmd 的注册、下行路由、编写步骤与禁止项
@consumers: client 3-design/4-code
-->

# 客户端 Cmd 规则（杭州麻将 42320）

> 当前 Cmd 模型：`BaseMahCmdBase` 三段式 + `addXYCmd` / `addRecoverCmd`。

## 0. 继承关系

- Base 来源：`../../10001/rules/fw-rules-cmd.md`
- Delta：`override`
- 阅读方式：本卡自包含；§2 通用规则，§3 42320 落点。

## 1. 适用范围

- 新增 / 修改 S→C 消息处理。
- 排查「协议到了但 UI 没反应」「命令没注册」「重连走错 Cmd」。
- 不覆盖：协议号段（见 [../step/fw-step-protocol.md](../step/fw-step-protocol.md)）、事件（见 [../step/fw-step-event.md](../step/fw-step-event.md)）。

## 2. 基础标准（Base）

### 2.1 方向判定

| 方向 | 做法 |
|---|---|
| S→C | 必须建 Cmd；`xyid` + `decodeData` + `dealData` + 注册 |
| C→S | 不建 Cmd；Controller 的 `send{Action}` 封装 |

### 2.2 Cmd 结构

```ts
export class HangzhouMahjongXxxCmd extends BaseMahCmdBase {
    xyid: number = HZMJ_XYID.HZMJ_XXX;

    dealXY(buffer: Uint8Array, justUpdateData: boolean = false): void {
        this.dealData(this.decodeData(buffer), justUpdateData);
    }

    decodeData(buffer: Uint8Array): MsgXxx {
        return MsgXxx.decode(buffer);
    }

    dealData(data: MsgXxx, justUpdateData: boolean = false): void {
        this.logCmd(data);
        // 写 GameData（座位先转本地）
        if (!justUpdateData) {
            this.dispatch(HangzhouMahjongGameEvent.HangzhouMahjongXxx, data);
        }
    }
}
```

- `dealData` 是唯一写数据入口。
- `justUpdateData=true` 时只写数据、不派发 UI。
- 先写完整关联数据，再 dispatch。
- 赋值、可空容器、`gameData.xxx`、座位转换和 `this.dispatch` 见 `rules/fw-rules-coding.md` §3。禁止 `this.ctrl.gameData`、`this.ctrl.dispatch`、`gameData.selfSeat`。

### 2.3 注册

- 基座 Cmd：`BaseMahController.initBaseXYListen()` 注册 26 个。
- 玩法 Cmd：`HangzhouMahjongController.initOtherXYListen()` 用 `addXYCmd` 注册 11 个。
- 重连 Cmd：`HangzhouMahjongController.initRecoverListen()` 用 `addRecoverCmd` 注册 6 个。
- `addXYCmd` 写 `cmdList[xyid]` 与 `_xyDealFun[xyid]`。
- `addRecoverCmd` 有 `states` 时写 `_RecoverDealFun[state]`；无 `states` 时按 `xyid`。

### 2.4 下发

`tableController` → `GameController.svrPushToClient(tableid, xyid, data, justUpdateData)` → `_xyDealFun[xyid]`；未命中打印 `gameXY miss deal Fun`。

## 3. 42320 落点与步骤

### 3.1 新增 S→C Cmd

1. **协议号 / 消息体**：在 `script/protocol/hzmj_protocol.ts` 生成（框架消息在 `lml_protocol.ts`）；不手改生成物。
2. **Cmd 文件**：`script/protocol/gameCmd/HangzhouMahjongXxxCmd.ts`（重连放 `recoverCmd/`）。
3. **继承**：`BaseMahCmdBase`；构造器传 controller；`xyid` 用枚举常量。
4. **解码**：`decodeData` 只做 `MsgXxx.decode(buffer)`。
5. **写数据**：座位先 `TableData.inst.seatToLocal`；写 `HangzhouMahjongGameData` / `BaseMahGameData`；注意全量 / 增量。
6. **派发**：`this.dispatch(HangzhouMahjongGameEvent.HangzhouMahjongXxx, ...)`；`justUpdateData` 时不派发。
7. **注册**：`HangzhouMahjongController.initOtherXYListen()` 加 `this.addXYCmd(new HangzhouMahjongXxxCmd(this))`。
8. **View**：监听事件，只读 GameData 刷新。

### 3.2 新增重连 Cmd

1. 文件放 `script/protocol/recoverCmd/`。
2. `states` 用 `HangzhouMahjongMahGameState` 成员（当前只注册 2/5/10/23/26/27）。
3. `dealData`：`dispatch(RelinkStart)` → 重放内层协议 → `dispatch(HangzhouMahjongRelinkOnXxx)` → `isRelink=false`。
4. 注册：`initRecoverListen()` 加 `addRecoverCmd`。

### 3.3 新增 C→S 动作

- 不写 Cmd。
- 基座发包：在 `BaseMahController` 加 `sendXxx`；玩法发包：在 `HangzhouMahjongController` 加 `sendXxx`。
- 统一：`MsgXxx.encode(obj).finish()` → `this.send(xyid, bytes)`。
- `askid` 取 `curPowerAskid`；`seat` 默认自己；`comb` 为空提前 return。

## 4. 禁止

- **禁止在 View 里直写 GameData**；View 只读，写数据走 Cmd / Controller。
- 禁止把玩法私有消息塞进 `lml_protocol.ts` / `common_protocol.ts`。
- 禁止手改 `*_protocol.ts` 生成物。
- 禁止私造 XYID；用 `LML_XYID` / `HZMJ_XYID` 常量。
- 禁止绕过 `addXYCmd` / `addRecoverCmd` 私注册。
- 禁止在 Game 入口内联注册 Cmd；必须在 `HangzhouMahjongController` 重写 `initOtherXYListen` / `initRecoverListen`。
- 禁止在 Cmd 里做 UI；Cmd 只写数据 + dispatch。
- 禁止用 `.create()` / `.fromJSON()` / `.fromPartial()`；只暴露 `encode` / `decode`。
- 禁止整对象赋值协议数据；逐字段 snake_case → camelCase。

## 5. 真相源

- `assets/42320/base_mahjong/protocol/BaseMahCmdBase.ts`
- `assets/42320/base_mahjong/control/BaseMahController.ts`
- `assets/42320/script/control/HangzhouMahjongController.ts`
- `assets/42320/script/protocol/gameCmd/**`
- `assets/42320/script/protocol/recoverCmd/**`
- `assets/42320/script/protocol/hzmj_protocol.ts`

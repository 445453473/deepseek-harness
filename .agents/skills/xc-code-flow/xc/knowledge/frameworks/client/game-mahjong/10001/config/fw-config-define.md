# 客户端玩法常量（{PlayKey}GameDefine）

> 玩法专属常量落点 `script/config/{PlayKey}GameDefine.ts`。
> 音效配置见 [fw-config-sound.md](fw-config-sound.md)；FGUI 相关见 `../fgui/fw-fgui-guide.md`。

## 1. 必须包含

| 内容 | 示例 |
|------|------|
| `export const GameID` | 数字，对应服务端 game_id（10001 模板 `GameID = 10001`） |
| `export const ResBundle` | 字符串，**必须等于** `GameID` 字符串 |
| `export enum {PlayKey}MahGameState` | 断线重连游戏状态，`NONE=1` 起递增 |
| `export const HuFanId2String` | `{ [fanId: number]: "番名" }`，用于结算展示 |

## 2. Event事件定义

| 内容 | 说明 |
|------|------|
| `SC_PLAYER_LOCAL_SEAT_MAP3` | 方位盘灯光资源映射（2/3/4 人 × 庄家位 → `desk_light_*` 资源名），2DView 覆写 `setDongFengSeat` 用 |
| 玩法新增事件常量 | 枚举名是 `{PlayKey}GameEvent`，不是文件名 `{PlayKey}GameDefine`。成员命名 `{PlayKey}GameEvent_{语义}` |

## 3. {PlayKey}MahGameState 完整枚举

`NONE=1` 起递增：

```
NONE, START, BANKER, CHIP, SPECF, JOKER, TAKE_FIRST, REPLACE_AFTER_TAKE_FIRST, REPLACE_FLOWER,
ACTION, BANKER_TAKE, NEXT_TAKE, SELF_TAKE, SUB_WAIT, SUB_CHOW, SUB_PUNG, SUB_M_KONG, SUB_C_KONG,
SUB_T_KONG, SUB_HU, SUB_PLAY, HU_CHOOSE, RESULT, END, COUNT
```

> recoverCmd 的 `states` 数组取用其中成员（如 `[BANKER, CHIP, SPECF]`）。

### 3.1 玩法专属阶段扩展

标准 25 项为框架通用枚举。若 hld 阶段总览表中存在无法映射到标准枚举值的阶段，需扩展 `{PlayKey}MahGameState`。

**推导方法**：

1. 取 hld 阶段总览表中的所有阶段
2. 逐阶段尝试映射到标准 25 项枚举值
3. 无法映射的阶段 → 需扩展，按 hld 阶段时序插入相邻标准枚举值之间

## 4. 禁止

- 禁占位符残留：`ResBundle`/`GameID` 必须真实，禁假 ID
- 禁活动域命名：配置常量不用 `act_` 前缀
- 禁业务枚举进 `.proto`（proto 字段用 `int32`）

## 5. 花色值映射（定缺 / 换张用）

统一引用 `MahDefine.MahType`，不重复定义：

| 花色 | MahType | MahType 常量 |
|------|---------|-------------|
| 万 | 1 | `MahDefine.MahType.MF_WAN` |
| 条 | 2 | `MahDefine.MahType.MF_TIAO` |
| 筒 | 3 | `MahDefine.MahType.MF_TONG` |

- 定义位置：`biz_modules/mahModule/src/config/MahDefine.ts:215`。
- 牌值→花色：`MahDefine.MahValueSuit[mahValue]` → MahType。
- 协议 `que` 字段（`MsgQueRec.que` / `MsgQueC.que` / `MsgQueS_QueItem.que`）直接对应 MahType，无需转换。

## 6. 牌值编码与花色判定（换三张 / 定缺用）

| 花色 | 牌值范围 | MahType |
|------|----------|---------|
| 万 | 17-25 (共 9 张) | 1 |
| 条 | 33-41 (共 9 张) | 2 |
| 筒 | 49-57 (共 9 张) | 3 |
| 风 | 65-68 | 4 |
| 箭 | 81-83 | 5 |
| 花 | 97-104 | 6 |

- **查单张牌花色**：`MahDefine.MahValueSuit[mahValue]` → MahType。
- **牌值集合**：`MahDefine.MahValueWan` / `MahDefine.MahValueTiao` / `MahDefine.MahValueTong`。
- **定义位置**：`biz_modules/mahModule/src/config/MahDefine.ts:226`（MahValueSuit）、`:277`（MahValueWan）。
- **换三张场景**：`getMahsUp()` 返回 `number[]`，可通过 `MahValueSuit` 校验是否同花色。

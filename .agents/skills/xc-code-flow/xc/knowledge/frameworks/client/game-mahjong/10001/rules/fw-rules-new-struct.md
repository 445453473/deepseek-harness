## 1. 先判断：结构体属于哪一层

| 类型 | 放哪 | 生成方式 |
|------|------|----------|
| 框架协议消息体 | `base_mahjong/protocol/lml_protocol.ts` | protobuf（`MsgStartGame` + `_MSGID`） |
| 公共重连协议消息体 | `script/protocol/common_protocol.ts` | protobuf（`MsgRelinkOn*` + `_MSGID`） |
| **玩法私有协议消息体** | **`script/protocol/{PlayKey}_protocol.ts`** | protobuf（`MsgXxx` + `_MSGID`） |
| 玩法数据对象（业务字段） | `script/data/{PlayKey}GameData.ts` | 手写（extends `BaseMahGameData`） |
| 业务辅助接口 | `base_mahjong/config/BaseMahDefine.ts` | 手写（`IBoxRoomMahResult`/`TingMahInfos`） |

## 2. 步骤 + 硬约束

### Step 1 协议消息体 → `script/protocol/{PlayKey}_protocol.ts`
- `interface` + `{MsgXxx}_MSGID` 枚举，`ID` 指向协议号（`SIMPLE_XYID` 段）
- **硬约束**：`UNRECOGNIZED=-1` 保留；字段类型 `number`(int32)/`Long`(int64)/`number[]`/嵌套 interface

### Step 2 玩法数据对象 → `script/data/{PlayKey}GameData.ts`
- extends `BaseMahGameData`，② 可重写听牌计算，③ 加玩法独有字段
- **硬约束**：业务字段不进 `BaseMahGameData`（用 `{PlayKey}GameData` 扩展）

### Step 3 业务辅助接口 → `base_mahjong/config/BaseMahDefine.ts`
- 框架通用业务接口（结算/听牌/类型），手写，跨玩法复用
- **硬约束**：数据结构不定义在 View 层

## 3. 禁止

- 禁止把玩法私有消息体塞进 `lml_protocol`/`common_protocol`（那是框架/公共文件）
- 禁止手改 protobuf 生成文件的消息结构（`Long`/`UNRECOGNIZED` 保留）
- 禁止在 View 层定义业务结构体（数据结构归 GameData/BaseMahDefine）
- 禁止业务字段塞进 `BaseMahGameData`（用 `{PlayKey}GameData` 扩展）

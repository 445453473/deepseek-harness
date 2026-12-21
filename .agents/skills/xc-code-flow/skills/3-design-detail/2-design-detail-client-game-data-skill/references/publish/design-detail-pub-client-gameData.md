<!--
@xc.asset id: design-detail-pub-client-gameData
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: 客户端 GameData 数据模型发布模板（数据驱动，不含游戏专属硬编码）
@consumers: design-detail-skill, design-detail-client-game-data-skill
-->

# {PlayKey}GameData.ts 定义（`M-client-game-data`）

> 客户端 L1 模块详设：为 4-code 提供 `{PlayKey}GameData.ts` 写入依据。
> 落点：`xtemp/{gameId}/3-design/client/M-client-game-data.md`
> 真实落点：`assets/{ResBundle}/script/data/{PlayKey}GameData.ts`
> {ResBundle} = game_info.client_res_id（客户端 bundle 号，不是服务端 game_id）。
> 数据来源：`hld_config.md` §1.1 字段清单（不读服务配置、排除项）+ `hld_proto.md` 协议冻结 / 协议字段字典 + proto 文件
> 规范来源：`fw-data-model.md`（BaseMahGameData 字段全表 + 重写模式）、`fw-rules-new-struct.md`


## 1. 类声明

| ID | 项 | 值 |
| --- | --- | --- |
| `G-CLASS` | 类名 | `{PlayKey}GameData` |
| `G-CLASS-PARENT` | 父类 | `BaseMahGameData` |
| `G-CLASS-PATH` | 真实路径 | `assets/{ResBundle}/script/data/{PlayKey}GameData.ts` |
| `G-CLASS-STRATEGY` | 策略 | `②重写`（基线已有类）/ `③新建`（基线无类） |
| `G-CLASS-SOURCE` | 来源 | `fw-data-model.md` §3 玩法扩展模式 |

> 同一行 ID 只写一次；类声明多行时使用上面的语义 ID，不要重复 `G-CLASS`。

## 2. 新增字段

| ID | 字段 | 类型 | 读写 | 说明 | 来源 |
| --- | --- | --- | --- | --- | --- |
| `G-{字段}` | `{字段}` | `{类型}` | `{读写}` | `{说明}` | `hld_proto 协议字段字典 Msg{消息名}` |

overlay 业务表：`| ID | 字段 | 类型 | 读写 | {baseline_label} | {game_label} | 来源 |`

## 3. 重写方法

> 说明列必须写 3~5 步可执行逻辑，不能只写一句话。

| ID | 方法 | 策略 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| `G-{方法}` | `{方法}` | ②重写/③新增 | ①取数据源 → ②过滤/变换 → ③调 super 前后 → ④需要 import 的模块 | `fw-data-model.md` |

overlay 业务表：`| ID | 方法 | 策略 | {baseline_label} | {game_label} | 来源 |`

## 4. 辅助类型

### 4.1 `I{PlayKey}GameConfig`（玩法配置快照）

| ID | 字段 | 类型 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| `G-CFG-{字段}` | `{字段}` | `{类型}` | `{说明}` | `hld_config §1.1` |

### 4.2+ 嵌套消息辅助类型

| ID | 类型 | 字段 | 说明 | 来源 |
| --- | --- | --- | --- | --- |
| `G-AUX-{类型}-{字段}` | `I{语义}` | `{字段}` | `{说明}` | `proto` |

## 5. 禁令与闸门锚点

- 禁把业务字段塞进 `BaseMahGameData`（用 `{PlayKey}GameData` 扩展）。
- 禁绕过 `getHand()` 直接读 `hands` 数组（防显示层改源）。
- 禁在 View 层定义业务结构体（数据结构归 GameData）。
- 禁手改 protobuf 生成文件的消息结构。
- 禁定义 BaseMahGameData 已有字段。
- 配置字段只照抄 `hld_config.md` §1.1（原卡、JSON 字段名、类型、合法取值、默认、作用域），含处置为排除的行。不读服务配置和排除项。缺依据不补默认值。
- 消息字段名、类型以 `hld_proto.md` 协议冻结、协议字段字典和 proto 文件为准。
- 无 TBD / ?? / 待确认。

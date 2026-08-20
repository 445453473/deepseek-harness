# 客户端命名口径（通用麻将）

> 约束客户端常用命名，避免不同玩法各自发明名字。

## 1. 玩法目录与类名

- 玩法key：小驼峰，= module 名（如 `xuezhanMahjong`）
- 类名派生：`{PlayKey}` = 首字母大写（如 `XuezhanMahjongView` / `XuezhanMahjongModule`）
- 目录：以真实工程 `xcodeDev/game-mahjong/client` 约定为准

## 2. 牌桌组件 ID（建议稳定）

| 组件语义 | 建议 ID | 说明 |
| --- | --- | --- |
| 手牌区 | `hand_tile_area` | 本家手牌 |
| 出牌区 | `discard_area` | 出牌展示 |
| 操作条 | `op_bar` | 碰/杠/胡/过 |
| 倒计时 | `op_countdown` | 出牌/响应倒计时 |
| 定缺面板 | `dingque_panel` | 开局定缺 |
| 换张面板 | `huanzhang_panel` | 开局换张 |
| 结算弹窗 | `result_panel` | 局末结算 |

## 3. 事件 / 通知

- 刷新牌桌：`ON_UPDATE_{PlayKey}_TABLE`
- 可操作集合变化：`ON_UPDATE_{PlayKey}_OPS`
- 结算到达：`ON_UPDATE_{PlayKey}_SETTLE`

## 4. 禁止

- 禁止同一语义多套组件 ID
- 禁止用活动域命名（`act_` 前缀）命名牌桌组件

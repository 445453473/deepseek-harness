<!--
@xc.asset id: fw-fgui-view-result
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: 10001 小结算列表 xxx_mah_result / ListView 的组件与控制器
@consumers: design-detail-skill, task-skill, code-implement-skill
-->

# FGUI · 小结算列表（xxx_mah_result）

> 总指南见 [fw-fgui-guide.md](fw-fgui-guide.md)。
> 本包是公共结算框里的玩家列表，不是结算壳。壳按钮不在本包。
> 真相源：`fgui_game/fgui_game_10001/assets/xxx_mah_result`。

## 1. 挂载

| 项 | 内容 |
| --- | --- |
| 类 | `XxxMahResultListComp` |
| 包 | `xxx_mah_result` |
| fguiObject | `ListView` |
| 挂入 | `Game10001` 把列表脚本设到 `BoxRoomMahResultFrameView` |
| 数据 | `BoxRoomMahResultViewData` + 本家流水 `IFlowRecordStr[]` |
| 展示 | 只渲染传入快照，不监听结算事件，不本地裁决终局 |

`ListViewScale` 只是把 `ListView` 放大 1.15 的外壳。绑定用 `ListView`。

## 2. ListView

| 元件 | 规则 |
| --- | --- |
| `SelfItem` | 本家行。`CPlayerCount` 为 1–4 时显示 |
| `OtherItem1` | 下一家。人数 2–4 时显示 |
| `OtherItem2` | 对家。人数 3–4 时显示 |
| `OtherItem3` | 上一家。人数 4 时显示 |
| `SelfLiuShui` | 本家流水。仅 `CDetail` 为 1 时显示 |
| `TPlayer2` / `TPlayer3` / `TPlayer4` | 按人数从右侧滑入。急速房直接停在终态 |

`CPlayerCount` 的 selectedIndex 等于参战人数。0 不显示任何行。

`CDetail`：0 收起流水，1 展开。只由本家行的 `KW_BTN_Detail` 切换。

## 3. 玩家行

`SelfItem` 与 `OtherItem` 同结构。本家行多一个 `KW_BTN_Detail`。

| 区域 | 元件 | 规则 |
| --- | --- | --- |
| 头像 | `Avatar` | 点击打开玩家信息。节点不是 `KW_BTN` |
| 昵称 | `TxtNickname` | 空座位清空 |
| 方位 | `cDirection` | 页名：本家 / 右侧 / 对面 / 左侧。本家行页 0 为「无」；其他行页 0 页名为空 |
| 房间 | `CRoomType` | 0 金币场，1 好友房 |
| 玩法 | `cPlayType` | 0 血战，1 血流。胡序、胡型图只在血战页显示。10001 固定血战 |
| 胡型 | `CHuType` | 用 selectedIndex，不用 pageId |
| 胡序 | `CHuOrder` | selectedIndex 0–3 |
| 输赢 | `CWin` | 0 负分显示 `titleLose`，1 非负分显示 `titleWin`。两套文本都写同一分数字符串，正分带「+」 |
| 副露 | `KW_CompList_1`–`KW_CompList_4`、`C_ShowComp` | selectedIndex = 组数，最多 4 组 |
| 手牌 | `KW_Mah_List` | 剩余手牌 |
| 胡牌 | `KW_Mah_XZ_Hu` | `hu_df > 0` 时 `Info.CHu` 为 1，否则为 0 |

### 3.1 CHuType

selectedIndex 与备注：

| selectedIndex | 备注 |
| --- | --- |
| 0 | 没胡 |
| 1 | 自摸胡 |
| 2 | 点炮胡 |
| 3 | 抢杠胡 |
| 4 | 点杠花 |

第 5 页的 pageId 两行不一致：`SelfItem` 是 5，`OtherItem` 是 6。赋值用 selectedIndex。

## 4. 牌

| 组件 | 元件 | 规则 |
| --- | --- | --- |
| `CardItem` | `Card`、`Info` | 副露和手牌的列表项 |
| `Card` | `KW_Value`、`KW_Corner` | 牌面；财神角标按 `corner_values` 显隐 |
| `CardInfo` | `CHu`、`CHuCount`、`TxtHuCount` | `CHu` 为 1 显示胡标记。`CHuCount` 为 1 显示胡次 |
| `FrameComboSefl` | `list`、`C_ComboType`、`C_IsAnGan` | `C_ComboType`：0 三张、1 四张。`C_IsAnGan`：0 明、1 暗 |

## 5. 本家流水

`SelfLiuShui.ListLiuShui` 的项是 `SelfLiuShuiItem`。

| 元件 | 规则 |
| --- | --- |
| `CList` | 0 空列表，1 有记录 |
| `CWin` | 按本家总分切流水面板输赢色 |
| `TxtFrom` | 来源，有文案时包「【】」 |
| `TxtType` | 类型文案 |
| `TxtMultiple` | 倍数，变量 `{multiple}` |
| `TxtScore` | 分数，变量 `{score}`。赢页文本前加「+」 |
| 行 `CWin` | 按该条分数切冷色 / 暖色 |

`KW_BTN_Detail`（`ButtonLiuShui`）的 `COpen` 与 `ListView.CDetail` 同步：0 收起，1 展开。展开时按行数重测高度，最多露出约五行半。

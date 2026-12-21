# 客户端 FGUI 包与 View 层（总指南）

> 自研框架 `gf` 的 `@FguiView` 装饰器管理 FGUI 包加载与 View 渲染。
> **关键**：所有 View 类**继承 `gf.mvc.UIController<FGUI_..._Declare>`**（不是 `gf.Bean`）。
> FGUI 工程位于 `fgui_game/fgui_game_{gameId}/`。
> 各 View 细节见 `fw-fgui-view-{view}.md` 分册。

## 1. View 层序（FuiCommonGameViewSorting）

| 层序 | 常量 | 含义 | 10001 View 类 | 包 / fguiObject |
| --- | --- | --- | --- | --- |
| 0 | `Back` | 背景 | `XxxMahBackView` | `xxx_mah_back` / `XxxMahBackView` |
| 1 | `Card` | 牌桌牌控件 | `XxxMah2DView` | `game_mah` / `BoxScmjMah2DView` |
| 2 | `Player` | 玩家头像区 | `XxxMahPlayerView` | `xxx_mah_player` / `XxxMahPlayerView` |
| 3 | `Main` | 主界面/操作条 | `XxxMahMainView` | `xxx_mah_game` / `XxxMahMainView` |
| 4 | `Ani` | 动画/特效 | `XxxMahAniView` | `xxx_mah_ani` / `XxxMahAniView` |
| 5 | `Top` | 做牌面板 | `XxxMahSpecfView` | `game_mah` / `Mah2DCheat` |
| 6 | `Result` | 结算弹窗 | 公共结算框 + `XxxMahResultListComp` | 公共框 / `xxx_mah_result`·`ListView` |

## 2. 各 View 分册索引

| View | 分册 | 包 / fguiObject | 内容 |
| --- | --- | --- | --- |
| Back | [fw-fgui-view-back.md](fw-fgui-view-back.md) | `xxx_mah_back` / `XxxMahBackView` | 背景层，无监听 |
| 2D | [fw-fgui-view-2d.md](fw-fgui-view-2d.md) | `game_mah` / `BoxScmjMah2DView` | 牌控件创建、`Mah2D*_Box` 资源 |
| Player | [fw-fgui-view-player.md](fw-fgui-view-player.md) | `xxx_mah_player` / `XxxMahPlayerView` | 头像区、聊天、庄标 |
| Main | [fw-fgui-view-main.md](fw-fgui-view-main.md) | `xxx_mah_game` / `XxxMahMainView` | 操作条按钮、听牌、杠多选 |
| Ani | [fw-fgui-view-ani.md](fw-fgui-view-ani.md) | `xxx_mah_ani` / `XxxMahAniView` | 开局/吃碰杠/胡特效 |
| Specf | [fw-fgui-view-specf.md](fw-fgui-view-specf.md) | `game_mah` / `Mah2DCheat` | 做牌面板 |
| Result | [fw-fgui-view-result.md](fw-fgui-view-result.md) | `xxx_mah_result` / `ListView` | 结算玩家列表，挂在公共结算框里 |

## 3. FGUI 包命名

| FGUI 包 | 含义 | 对应 View | 10001 实际 |
| --- | --- | --- | --- |
| `{PlayKey}_MahGame` | 牌桌主界面/操作条 | MainView | `xxx_mah_game` |
| `{PlayKey}_MahPlayer` | 玩家头像区 | PlayerView | `xxx_mah_player` |
| `{PlayKey}_MahCommon` | 玩家信息公共件（`playerHead` 等） | 被 PlayerView 引用 | `xxx_mah_common` |
| `{PlayKey}_MahAniView` | 动画/特效 | AniView | `xxx_mah_ani` |
| `{PlayKey}_MahBackView` | 背景 | BackView | `xxx_mah_back` |
| `{PlayKey}_MahResult` | 结算玩家列表 | `{PlayKey}MahResultListComp` | `xxx_mah_result` |
| `game_mah` | 共享包（2D 牌控件/做牌面板） | 2DView/SpecfView | bundle `"fgui_lobby"` |

共享包（跨玩法）：
| 包 | 路径 | 用途 |
| --- | --- | --- |
| `game_mah` | `assets/biz_modules/mahModule/` | `BoxScmjMah2DView`（2D 牌控件）、`Mah2DCheat`（做牌面板）、`Mah2D*_Box` 牌控件资源 |
| `fgui_lobby` | 公共 | 通用 UI 控件 |

### 3.1 包→View 映射（模板变量）

> 适用于 10001 及基于 10001 克隆的玩法模板。`{PlayKey}` / `{game_key_lower}` 都走客户端身份：有 `play_key` 时 `{PlayKey}` 用原值、`{game_key_lower}` 取其小写；没有 `play_key` 时 `{PlayKey}` 取 `game_key` 首字母大写、`{game_key_lower}` 取 `game_key` 小写。服务端仍用 `game_key`。设计/代码中只使用包名和 View 名，不写死 FGUI 包 ID。

| FGUI 包 | View | fguiObject |
| --- | --- | --- |
| `{game_key_lower}_mah_back` | `{PlayKey}MahBackView` | `{PlayKey}MahBackView` |
| `{game_key_lower}_mah_game` | `{PlayKey}MahMainView` | `{PlayKey}MahMainView` |
| `{game_key_lower}_mah_player` | `{PlayKey}MahPlayerView` | `{PlayKey}MahPlayerView` |
| `{game_key_lower}_mah_ani` | `{PlayKey}MahAniView` | `{PlayKey}MahAniView` |
| `{game_key_lower}_mah_common` | 被 `{PlayKey}MahPlayerView` 引用 | `playerHead` 等公共件 |
| `{game_key_lower}_mah_result` | `{PlayKey}MahResultListComp` | `ListView` |
| `game_mah` | `{PlayKey}Mah2DView` | `BoxScmjMah2DView` |
| `box_scmj_mah2D_Main` | `{PlayKey}MahSpecfView` | `BoxScmjMah2DCheat` |

> 牌类交互详设只从本表取包→View 归属；具体组件名从交互步骤卡的「控件」「赋值」逐字读取。

## 4. @FguiView 装饰器

```typescript
@FguiView({
    name: "XxxMahMainView",
    layer: gf.ViewLayer.Base,
    bundle: ResBundle,
    packages: ["xxx_mah_game"],
    fguiObject: "XxxMahMainView",
    sortingOrder: FuiCommonGameViewSorting.Main,
    safeArea: false,
})
export class XxxMahMainView extends gf.mvc.UIController<FGUI_xxx_mah_game_XxxMahMainView_Declare> {
    @gf.listen(BaseMahGameEvent.Power)
    onPower(data: any) { ... }
}
```

| 属性 | 说明 |
| --- | --- |
| `name` | View 注册名（`{PlayKey}Mah{Xxx}View`） |
| `layer` | 通常 `gf.ViewLayer.Base` |
| `bundle` | 资源 bundle（`ResBundle` 或 `"fgui_lobby"`） |
| `packages` | 依赖的 FGUI 包名数组；**被依赖包在前，本 View 所在包必须放最后**（框架用最后一个包创建对象） |
| `fguiObject` | FGUI 元件名 |
| `sortingOrder` | 层序（`FuiCommonGameViewSorting`） |
| `safeArea` | 是否避让安全区 |

> 每个 `@FguiView` 类声明 `FGUI_{包名}_{元件名}_Declare` 类型参数（`assets/scripts/game_declares` 生成）。`@gf.listen` 监听事件与 `gf.Bean` 一致。`getImpl(BaseMah2DViewController)`/`getImpl(IViewPlugin)` 用于跨 View 取实例。

## 5. FGUI 元件命名约定

| 前缀 | 含义 | 示例 |
| --- | --- | --- |
| `KW_` | 导出到 TS 声明的元件 | `KW_Handler.KW_BTN_Hu`、`KW_Ting_Node`、`KW_HandMah_0` |
| `KW_WallNode` | 牌墙节点 | 牌墙区 |
| `KW_DeskCent` | 牌桌中心 | 计时器/骰子/方位灯光 |
| `KW_ShowCard0` | 放大牌 | 出牌放大展示 |
| `KW_Player_0` | 玩家头像 | 4 座头像区 |

> 各 View 的完整元件 ID 见对应分册（`fw-fgui-view-*.md`）。

## 6. 生命周期时序

```
gf.ModuleBase.initUI()
  → 按 @FguiView 声明加载 bundle/package
  → 2DView/SpecfView 复用共享包 "fgui_lobby" → "game_mah"
  → 玩法包 "xxx_mah_game" / "xxx_mah_player" / "xxx_mah_common" / "xxx_mah_ani" / "xxx_mah_back"
  → 按 FuiCommonGameViewSorting 层序创建 View
```

## 7. 禁止

- 禁止同一语义多套组件 ID
- 禁止用活动域命名（`act_` 前缀）命名牌桌组件
- 禁止在 View 构造里直调 `loadPackage`（由 `@FguiView` 声明驱动）
- 禁止 View 继承 `gf.Bean`（应为 `gf.mvc.UIController<FGUI_..._Declare>`）

## 8. 按钮绑定规范

> 按钮点击 / 游戏事件两种绑定的边界与规范见 [`../rules/fw-rules-view-bind.md`](../rules/fw-rules-view-bind.md)。

# fgui-uideclare 规范

约束 `fgui/uideclare/` 下 `.d.ts` 描述文件的创建，供 UI 代码直接引用 FGUI 节点类型。

---

## 一、文件位置与命名

```text
client/fgui/uideclare/<packageName>/
└── FGUI_<packageName>_<ComponentName>.d.ts   （每个页面/组件一个文件）
```

示例：`client/fgui/uideclare/lobby_luckyTurnTable/FGUI_lobby_luckyTurnTable_LuckyTurnTableView.d.ts`

---

## 二、文件结构模板

```ts
/** This is an automatically generated class by FairyGUI. Please do not modify it. **/

/* eslint-disable @typescript-eslint/no-empty-interface */
declare interface FGUI_<packageName>_<ComponentName>_Declare extends fgui.<BaseType> {
    // Controller（可选，有 Controller 时声明）
    C_Xxx: fgui.Controller;
    // KW_* 节点绑定
    KW_XXX: fgui.<NodeType> & FGUI_<pkg>_<Com>_Declare;
    KW_YYY: fgui.GTextField;
}
```

### 参考示例（`lobby_luckyTurnTable`）

```ts
/** This is an automatically generated class by FairyGUI. Please do not modify it. **/

/* eslint-disable @typescript-eslint/no-empty-interface */
declare interface FGUI_lobby_luckyTurnTable_LuckyTurnTableView_Declare extends fgui.GComponent {
    KW_BLOCK_LAYER: fgui.GButton & FGUI_common_BlackBottomUI_Declare;
    KW_MAIN_LAYER: fgui.GComponent & FGUI_lobby_luckyTurnTable_LuckyTurnTableLayer_Declare;
}
```

```ts
/** This is an automatically generated class by FairyGUI. Please do not modify it. **/

/* eslint-disable @typescript-eslint/no-empty-interface */
declare interface FGUI_lobby_luckyTurnTable_ComPropItem_Declare extends fgui.GButton {
    C_RedPoint: fgui.Controller;
    C_Received: fgui.Controller;
    KW_LDR_PROP: fgui.GLoader;
    KW_TEXT_NUM: fgui.GTextField;
    KW_TEXT_TIPS: fgui.GTextField;
    KW_REDPOINT: fgui.GComponent & FGUI_common_ComRedPoint_Declare;
}
```

---

## 三、基础类型映射

| XML 组件类型 | extends 基类 |
|-------------|-------------|
| 普通容器页面 / 组件 | `fgui.GComponent` |
| 按钮组件（`extention="Button"`） | `fgui.GButton` |

---

## 四、节点类型映射

| XML 节点 | `.d.ts` 类型 |
|---------|------------|
| `<text>` / `<label>` | `fgui.GTextField` |
| `<image>` | `fgui.GImage` |
| `<loader>` | `fgui.GLoader` |
| `<loader3d>` | `fgui.GLoader3D` |
| `<button>` | `fgui.GButton` |
| `<component>` 子组件 | `fgui.GComponent & FGUI_<pkg>_<Com>_Declare` |
| `<list>` | `fgui.GList` |

---

## 五、约束规则

- 每个含 `KW_*` 节点的页面/组件都必须有对应 `.d.ts`，**缺失即不完成**
- 文件扩展名必须是 `.d.ts`，**禁止使用 `.ts`**
- 接口名必须以 `_Declare` 结尾
- 接口中只声明 XML 中真实存在的 `KW_*` 节点和 `Controller`，禁止伪造
- 子组件节点类型必须同时 `& FGUI_<pkg>_<Com>_Declare`，不能只写 `fgui.GComponent`
- 跨包公共组件（如 `common` 包）必须引用其所在包的 `_Declare` 接口

---

## 六、生成后必检清单

| # | 校验项 |
|---|---|
| 1 | 文件扩展名为 `.d.ts`，不是 `.ts` |
| 2 | 每个含 `KW_*` 节点的页面/组件都有对应 `.d.ts` |
| 3 | 接口字段与 XML 中 `KW_*` 节点一一对应，无多无少 |
| 4 | 子组件类型同时带 `& FGUI_*_Declare` |
| 5 | 有 `Controller` 的组件在接口中声明了对应 `C_*` 字段 |

---

## 七、历史经验

### WelcomeWealthGod

- 问题：`uideclare` 描述文件生成为 `.ts` 而非 `.d.ts`，导致 UI 代码无法正确引用类型声明
- 根因：规范中未明确文件扩展名，AI 生成时默认使用 `.ts`
- 结论：已升级为第五节约束，文件必须以 `.d.ts` 结尾

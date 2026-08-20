# 客户端命名规范

约束客户端常用命名口径，避免不同阶段各自发明名字。

---

## 一、类名规范

| 层        | 命名规则                 | 示例                        |
| --------- | ------------------------ | --------------------------- |
| View      | `XxxView`（大驼峰）      | `WelcomeWealthGodView`      |
| Module    | `XxxModule`（大驼峰）    | `WelcomeWealthGodModule`    |
| Data      | `XxxData`（大驼峰）      | `WelcomeWealthGodData`      |
| ViewProxy | `XxxViewProxy`（大驼峰） | `WelcomeWealthGodViewProxy` |

- **TS 文件名与类名完全一致**：`WelcomeWealthGodModule.ts` → `class WelcomeWealthGodModule`
- Module 层统一使用 `XxxModule`，禁止新建 `XxxController` 命名（仓库存量的 `nobleController`、`mailController` 是历史遗留，不作为新活动参考）

---

## 二、FGUI 包名规范

- 命名规则：`lobby_{activityName}`（小驼峰 activityName）
- 示例：`lobby_welcomeWealthGod`、`lobby_luckyTurnTable`
- 禁止写成 `lobby_act_xxx_xxx_xxx` 这类下划线长串

---

## 三、AppMsgEventDefine 事件常量命名

统一使用**小驼峰**，前缀表示动作类型：

| 用途          | 前缀       | 示例                               |
| ------------- | ---------- | ---------------------------------- |
| View 数据刷新 | `onUpdate` | `onUpdateWelcomeWealthGodInfo`     |
| 红点刷新      | `onUpdate` | `onUpdateWelcomeWealthGodRedPoint` |
| 入口显隐      | `onShow`   | `onShowWelcomeWealthGodIcon`       |
| 操作结果通知  | `onUpdate` | `onUpdateLuckyTurnTableDraw`       |

- 禁止使用 `ON_UPDATE_XXX` 全大写下划线风格
- 禁止在模块内自造字符串事件名，统一在 `AppMsgEventDefine` 中声明

---

## 四、目录结构规范

### 标准活动（推荐）

```text
assets/lobby/scripts/ui/{activityName}/
├── module/XxxModule.ts
├── data/XxxData.ts
└── view/XxxView.ts
```

目录名使用**小驼峰**：`welcomeWealthGod`、`luckyTurnTable`

### 强弹 ViewProxy

```text
client/assets/lobby/scripts/hall/popup/viewProxy/XxxViewProxy.ts
```

---

## 五、禁止写法

- 禁止 TS 文件名使用下划线、短横线或全小写拼接（`welcome_wealth_god.ts` ❌）
- 禁止类名不使用大驼峰（`welcomeWealthGodModule` ❌）
- 禁止新建 `XxxController` 命名的 Module 层文件
- 禁止活动 FGUI 包名写成 `lobby_act_xxx_xxx_xxx`
- 禁止事件常量使用全大写下划线（`ON_UPDATE_XXX` ❌）

---

## 六、历史经验

<!-- 填写格式：
### [活动名 / 时间]
- 问题：xxx
- 根因：xxx
- 结论：xxx（已升级为第 N 节约束）
-->

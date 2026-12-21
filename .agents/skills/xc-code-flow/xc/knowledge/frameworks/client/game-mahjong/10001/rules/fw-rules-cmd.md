# 生成 Cmd 步骤与约束

## 0. 先识别：哪些协议要生成 Cmd（S→C 清单从哪来）

**生成 Cmd 前，先确定"有哪些 S→C 消息"** —— 清单来自 proto，不是知识库：

1. **读协议真相源**：`*.proto`（服务端定义）或 `hld.md` §4.1 冻结协议表，或生成 TS（`*_protocol.ts`）注释
2. **按方向标注筛选**：注释含 `S-->C`/`S→C`（服务端→客户端）的消息 → **逐个生成 Cmd**；注释含 `C-->S`/`C→S`（客户端→服务端）的消息 → **不生成 Cmd**，走 Controller `send{Action}` 封装
3. **框架 S→C 协议**（`lml_protocol.ts` 的 `MLXY_*`）已有 `BaseMah*Cmd`，玩法不重复生成；**玩法新增 S→C** 须同步生成 Cmd
4. **判定口诀**：S→C = 服务端下发 = 客户端处理 = 需要 Cmd；C→S = 客户端上报 = 需要 send 封装

> 方向标注例（生成 TS 注释）：`/** MLXY_PLAY_S - 出牌S-->C */` 是 S→C → 有 `BaseMahPlayCmd`；`/** MLXY_PLAY_C - 出牌C-->S */` 是 C→S → 无 Cmd，走 `sendPlay`。

## 1. 5 步生成

| 步 | 动作 | 落点 |
|----|------|------|
| 1 | 加协议号 + 消息结构体 | `script/protocol/{PlayKey}_protocol.ts` |
| 2 | 加事件枚举（若需 View 刷新） | `script/config/{PlayKey}GameDefine.ts` |
| 3 | 写 Cmd 处理器类 | `script/protocol/gameCmd/{PlayKey}OpCmd.ts` |
| 4 | 注册到玩法 Controller | `script/control/{PlayKey}Controller.ts` |
| 5 | View 监听刷新 | `script/layer/{PlayKey}Mah{Xxx}View.ts` |

## 2. 逐步约束

### Step 1 协议号 + 结构体（`{PlayKey}_protocol.ts`）
- 协议号**必须**走 `SIMPLE_XYID` 段（`SIMPLE_FIRST=1936`~`SIMPLE_LAST=2136`），禁止私造值
- 玩法私有消息**禁止**塞进 `lml_protocol.ts`/`common_protocol.ts`
- 公共消息复用 `common_protocol`（1280–1536），不重复定义
- `UNRECOGNIZED=-1` 保留
- 消息体 `interface` + `{MsgXxx}_MSGID` 枚举，`ID` 指向协议号

### Step 2 事件枚举 `{PlayKey}GameEvent`（`{PlayKey}GameDefine.ts`）
- 事件枚举成员**必须**定义在常量文件，禁止散落字符串
- 命名 `{PlayKey}GameEvent_{语义}`，**不用** `ON_UPDATE_*` 前缀

### Step 3 Cmd 类（`gameCmd/{PlayKey}OpCmd.ts`）
- 继承 `BaseMahCmdBase`，构造器赋值 `xyid`
- 三段式：`dealXY`(入口) → `decodeData`(解码) → `dealData`(写数据 + dispatch)
- `dealData` 是**唯一写数据入口**；dispatch 带 `localSeat` 等参数
- 赋值、可空容器、`gameData.xxx`、座位转换和 `this.dispatch` 见 `rules/fw-rules-coding.md` §3。禁止 `this.ctrl.gameData`、`this.ctrl.dispatch`、`gameData.selfSeat`
- **每个 S→C（服务端→客户端）协议必须有一个对应 Cmd 文件**（新增 S→C 协议时同步新增 `gameCmd/{PlayKey}*Cmd.ts` 并注册）；C→S 协议走 Controller `send{Action}` 封装，不需要 Cmd 文件
- **代码格式约束**：
  - 对象字面量赋值**必须一 key 一行**，禁止挤在同一行
  - 嵌套对象（如 `data.items.map(...)`）**必须逐层换行展开**
  - 代码中**禁止出现中文**变量名、函数名、参数名（注释除外）
  - **禁止声明未使用的变量**
  - 引用的模块/类**必须有对应 import**，禁止遗漏
  - **相对路径层级校验**：`protocol/gameCmd/` 到 `assets/` 根需 `../../../../`（4 级），`script/layer/` 到 `assets/` 根需 `../../../`（3 级），写 import 前先数目录深度

### Step 3.1 数据更新约束

- Cmd 详设必须明确目标字段、更新方式、更新范围、对象匹配标识及空值/缺失值处理；不适用项可省略。
- 更新方式必须来自协议或上游设计；未明确时登记为设计缺口，禁止写码时自行选择覆盖、追加或合并。
- 必须先完成本消息涉及的全部关联数据更新，再派发对应事件，保证监听方读取到一致状态。
- 事件监听和 View 展示不得再次执行同一业务数据更新，避免重复追加、重复扣减。
- 静默处理与正常处理使用相同的数据更新逻辑，仅按约定控制表现行为。

### Step 4 注册（`{PlayKey}Controller.ts`）
- 注册**必须**在玩法 Controller 重写 `initOtherXYListen`/`initRecoverListen`
- **禁止**在 Game 入口内联覆写注册
- 注册走 `addXYCmd`/`addRecoverCmd`，禁止绕过私注册
- Game 入口 `init()` 只 `new XxxController(gamedata)` 挂 `GameInstController`
- 基类构造器自动调 `initBaseXYListen → initOtherXYListen → initRecoverListen`
- **发包方法规则**：
  - 发包固定模式：`const obj: MsgXxx = { field, ... }; this.send(XYID, MsgXxx.encode(obj).finish());`
  - 本项目 protobuf 类型只暴露 `encode`/`decode`，**禁止使用 `.create()` / `.fromJSON()` / `.fromPartial()` 等不存在的方法**
  - 直接传对象字面量给 `encode()`，对象 shape 与对应 `interface MsgXxx` 一致即可

### Step 5 View 监听（`layer/{PlayKey}Mah{Xxx}View.ts`）
- 用 `@gf.listen(事件)` 监听，方法内**读** gameData 刷新 UI
- View 禁止直写 GameData / 直调协议收发 / 直调其他 View
- **View 监听描述必须拆为两列**：
  - `职责描述`：一句话说清楚这个 View 监听要做什么，不写"如何做"
  - `实现方式`：逐条列出操作步骤，带方法名、组件 ID、数据来源
- **实现方式必须标注创建策略**（`①复用` / `②扩展`）：
  - `①复用`：框架已有组件/方法，直接调用（如 `BaseMah2DViewController`、`BoxRoomMahResultView`）
  - `②扩展`：在已有 View 类中新增监听方法，操作已有 FGUI 组件
  - 实现方式中每个步骤末尾标注策略，如 `①`、`②`
  - 例：`解析 FGUI XML 真相源 → 定位 KW_BTN_QueWan/KW_BTN_QueTiao/KW_BTN_QueTong 按钮② → 高亮推荐② → setTimeout 超时调 sendDingQueSubmit ②`
- **FGUI 组件来源**：所有组件必须以 `fgui_game/fgui_game_{game_id}/assets/` 下 XML 为真相源，写入前交叉校验；若 XML 中不存在所需组件，报错阻断，禁止臆造

## 3. 重连 Cmd 变体

- 落点 `script/protocol/recoverCmd/{PlayKey}MsgRelinkOnXxxCmd.ts`
- `xyid` = `COMMON_XYID.COMMON_RELINK_ON_*`（1400~1406）
- `states` = `{PlayKey}MahGameState` 状态枚举成员数组（**不是**协议号）
- `dealData`：`dispatch(RelinkStart)` → 复用局内 Cmd `dealData` 重放 → `dispatch(RelinkEnd)` → `isRelink=false`
- 注册走 `initRecoverListen` → `addRecoverCmd`

## 4. 禁止

- 禁止把玩法私有消息塞进 `lml_protocol`/`common_protocol`
- 禁止在 View 里直写 GameData
- 禁止私造 XYID（走 `SIMPLE_XYID` 段或 hld 契约）
- 禁止绕过 `addXYCmd` 私注册
- 禁止在 Game 入口内联注册 Cmd（必须在玩法 Controller 重写）

## 5. 生成前闸门（写码前必须通过，禁止先写后补）

每轮代码生成前，**必须先执行以下校验**，任一失败则阻断写入：

| # | 校验项 | 验证方式 |
|---|--------|----------|
| 1 | **import 路径可解析** | 根据当前文件所在目录，计算出 `../` 级数，拼接目标路径后用 `ls`/`glob` 确认文件存在 |
| 2 | **引用签名正确** | 读目标模块源码，确认导出方式（default/named）、方法是否存在（`encode` 有、`create` 无） |
| 3 | **目录深度正确** | `layer/`→`assets/` 需 3 级 `../`，`protocol/gameCmd/`→`assets/` 需 4 级，类推 |
| 4 | **无中文混入代码** | grep `[\u4e00-\u9fa5]` 校验，标识符/变量名/参数名不含中文（注释除外） |

**禁止行为**：凭记忆或模板直接写码、写完再跑编译看报错、路径相对层级拍脑袋数、假设 protobuf 有 `create`/`fromPartial`。

**相对路径机械算法**：每次写 import 必须**从当前文件所在目录起算**，禁止抄同项目其他文件的 `../`：

1. 取当前文件的绝对目录路径
2. 取目标文件的绝对目录路径
3. 用 `path.relative(当前目录, 目标文件)` 算出真实相对路径
4. 将 `\` 替换为 `/`，去掉 `.ts` 扩展名

**示例**：
```
当前: assets/42272/script/protocol/gameCmd/XueZhanQueSCmd.ts
目标: assets/common_game/data/TableData.ts
→ path.relative → ../../../../common_game/data/TableData
```

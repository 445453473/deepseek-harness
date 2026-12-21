<!--
@xc.asset id: design-detail-pub-client-cmd
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: 汇总所有 S→C 消息 5 步全链路 + Controller 类 + View 监听汇总（数据驱动）
@consumers: design-detail-skill, design-detail-client-cmd-skill
@note: 每个 S→C 消息一条记录，5 步详表引用独立 cmd/{MsgName}.md；汇总文件落点 M-client-cmd.md
-->

# {PlayKey}Controller.ts + View 监听定义（`M-client-cmd`）

> 客户端 L1 模块详设：为 4-code 提供 `{PlayKey}Controller.ts` 和 View 层事件监听绑定写入依据。
> 落点：`xtemp/{gameId}/3-design/client/M-client-cmd.md`
> 真实落点：`assets/{ResBundle}/script/control/{PlayKey}Controller.ts` + `assets/{ResBundle}/script/layer/{PlayKey}Mah*View.ts`
> 每个 S→C 消息 5 步详表见 `design/client/cmd/{MsgName}.md`。


## 1. S→C 消息 5 步全链路映射表

| ID | 消息 | XYID | Step1 协议号 | Step2 事件 | Step3 Cmd 类 | Step4 注册 | Step5 View 监听 | 详表 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `C-{消息名}` | `Msg{消息名}` | `{SERIES}_{枚举}` | `{SERIES}_{枚举}` | `{PlayKey}{事件}` | `{PlayKey}{语义}Cmd` | `initOtherXYListen` | `{View}.{方法}` | `cmd/{MsgName}.md` |

## 2. Controller 类（②扩展 / ③新建）

### 2.1 类声明

| ID | 项 | 值 |
| --- | --- | --- |
| `C-CLASS` | 类名 | `{PlayKey}Controller` |
| `C-CLASS` | 父类 | `BaseMahController` |
| `C-CLASS` | 真实路径 | `assets/{ResBundle}/script/control/{PlayKey}Controller.ts` |
| `C-CLASS` | 策略 | ②扩展（基线已有 Controller）/ ③新建（基线无 Controller） |

### 2.2 重写方法

| ID | 方法 | 职责 |
| --- | --- | --- |
| `C-REG-OTHER` | `initOtherXYListen()` | 注册 {PlayKey} 专属局内 Cmd（`addXYCmd`） |
| `C-REG-RECOVER` | `initRecoverListen()` | 注册 {PlayKey} 专属重连 Cmd（`addRecoverCmd`） |

> 如果 `initOtherXYListen` / `initRecoverListen` 需要重写注册清单，必须在 §2.2.1 / §2.2.2 把注册项逐条列出，不能只写“重写注册清单”。

### 2.2.1 局内 Cmd 注册清单

| ID | 注册方法 | Cmd 类 | 注册语句 | 动作 |
| --- | --- | --- | --- | --- |
| `C-REG-...` | `initOtherXYListen` | `{PlayKey}{语义}Cmd` | `this.addXYCmd(new {PlayKey}{语义}Cmd(this));` | 沿用/新增/修改/删除 |

### 2.2.2 重连 Cmd 注册清单

| ID | 注册方法 | Cmd 类 | 注册语句 | 动作 |
| --- | --- | --- | --- | --- |
| `C-REG-...` | `initRecoverListen` | `{PlayKey}{语义}Cmd` | `this.addRecoverCmd(new {PlayKey}{语义}Cmd(this));` | 沿用/新增/修改/删除 |

### 2.3 新增发包方法

| ID | 方法 | 说明 | 来源 |
| --- | --- | --- | --- |
| `C-SEND-{方法}` | `send{语义}(参数)` | {说明} | `M-client-protocol.md §6` |

### 2.4 重连 Cmd

| 项 | 值 |
| --- | --- |
| 类名/文件名 | `{PlayKey}MsgRelinkOn{Step}Cmd`（取 `M-client-protocol.md §4.2`，不新建） |
| 落点 | `assets/{ResBundle}/script/protocol/recoverCmd/` |
| 状态路由 | `states` 必须映射到 `{PlayKey}MahGameState` 成员，禁止直接填 `GameIdle` |
| 注册 | `initRecoverListen()` → `this.addRecoverCmd(new ...)` |

> 重连 Cmd 不单独走 5 步的 Step 2/3；事件、状态与类名以 `M-client-protocol.md §4.2` 为准。

## 3. View 监听汇总（按 View 层分组）

### 3.x {PlayKey}Mah{层名}View（{层名}层，{策略}）

| ID | 监听事件 | 方法 | 职责描述 | 实现方式 | 策略 |
| --- | --- | --- | --- | --- | --- |
| `C-VIEW-{View}-{方法}` | `{事件名}` | `on{语义}` | {一句话职责} | {操作步骤，带方法名/组件 ID/数据来源} | ①复用/②扩展/③新建（③仅当基线无该 View 且 scope 明确 create） |

overlay 业务表：`| ID | 监听事件 | 方法 | {baseline_label} | {game_label} | 实现方式 | 策略 |`

## 4. 禁令与闸门锚点

- 禁在 View 里直写 GameData。
- 禁在 View 里直调 `send()`（必须通过 `BaseMahController`）。
- 禁止在 Game 入口内联注册 Cmd（必须在 Controller 重写 `initOtherXYListen`/`initRecoverListen`）。
- 禁止绕过 `addXYCmd`/`addRecoverCmd` 私注册。
- 禁止客户端本地终局裁决。
- 事件名逐字取自 `M-client-define.md` §4，禁私造。
- 事件与消息的对应关系逐字取自 `M-client-protocol.md` §3.1。本地事件不生成 Cmd。对不上记缺口，不按名称猜。
- 消息列表以 M-client-protocol.md §4 为准。
- 无 TBD / ?? / 待确认。

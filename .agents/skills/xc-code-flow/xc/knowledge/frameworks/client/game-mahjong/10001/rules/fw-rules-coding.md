<!--
@xc.asset id: fw-rules-coding
@layer: meta
@stage: 4-code
@profile: game-mahjong
@purpose: 客户端编码规范总纲：规范与判定口径（不放实现代码），每条标注执行闸门
@consumers: 4-code 客户端写码步骤、评审与人工维护
-->

# 客户端编码规范（总纲）

> 本卡只写**规范与判定口径**，不放实现代码；示例仅用于说明反例/正例。
> 优先级：`.eslintrc.json` / `tsconfig.json` / 工具闸门 > 本卡 > 各 skill 模板正文。
> lint 细则见 `rules/fw-rules-eslint.md`，命名细则见 `rules/fw-rules-naming.md`；本卡补的是**闸门强制、但 lint 不管**的那部分。

## 一、文件与符号

| 规范 | 判定 | 执行者 |
| --- | --- | --- |
| `类/方法` 必须写真实导出符号（`Class.method` / `Enum.Member` / `ConstName`） | 文件名不是类名：`Xxx{NN}Cmd.ts` 导出 `XxxCmd`，必须写后者 | `tool-client-stage.py check`（`stage_program_file_stem_as_class`） |
| 不私造节点、消息、字段、类名 | 设计/代码里出现的符号必须能在基线索引或本次新增声明中找到 | 断言检查 + 评审 |
| 文件放对层 | 基座改动落 `assets/<res>/base_mahjong/**`，新玩法实现落 `assets/<res>/script/**` | `tool-client-action.py verify`（`base_mahjong_change_undeclared`） |
| 枚举成员 `UPPER_CASE`；class/interface/PascalCase；私有成员 `_camelCase` | 见命名卡 | ESLint |

## 二、类型与空安全

- **`strict` 全开**，不得靠 `any` / `@ts-ignore` 逃逸；`@ts-expect-error` 才允许，且必须写明原因。
- **可空错误必须修**：`TS18047` / `TS18048` / `TS2531` / `TS2532` 不得留在本次改动里；可空容器写入另见 `NULL_01`（`tool-check-fix.py`）。
- 成员变量/函数参数/class property 必须有显式类型注解（lint `typedef`）。
- 禁止 non-null 断言 `!`；优先 `as T` 而不是 `<T>`。
- export 函数必须显式声明返回类型。

## 三、赋值规范

### 3.1 先看目标字段是不是可空容器

| 目标字段形态 | 写法 | 禁止 |
| --- | --- | --- |
| 标量 / 枚举 / 基本类型 | 逐字段直接赋值 | — |
| 声明即初始化的容器（`= _newXxx()` / `= {}` / `= []`，且 `init()` 不置 null） | 可逐字段、逐元素写 | — |
| **可空容器**（声明 `\| null` / `?`，或 `init()` 里被置 null） | **先构造完整对象，再整体赋值** | `gameData.<容器>.<字段> = ...` |
| 协议数组 / 对象数组 | `.slice()` / `[...]` / `.map()` 复制并映射 | 直接把协议数组赋给业务字段（共享引用 + snake_case 元素） |
| 协议消息 → 业务结构 | 逐字段映射到业务字段 | `gameData.<业务字段> = data` 整对象赋值 |
| 目标字段本身就是协议类型（`MsgXxx`） | 允许整体保存协议对象（`= data` 或 `= data.<字段>`） | 赋给业务结构、或拆字段后拼错类型 |
| 可选对象字段 | `data.x ?? { ...默认值 }` | 保留 `null` 后逐字段写 |

- 判定“可空”以**字段声明和 `init()`** 为准，不以“看起来是对象”为准：声明处已初始化（`= _newXxx()` / `= {}` / `= []`）且 `init()` 重建的，属非空容器，可逐字段；声明 `| null` 且 `init()` 置 null 的，属可空容器，必须整体重建。
- 执行者：`tool-check-fix.py`（`NULL_01`；扫描 `*Cmd.ts`，按包隔离可空字段集）。

### 3.2 可空容器：整对象重建

- 反例：`gameData.<可空容器>.<字段> = data.<字段>`（首条消息到达时容器仍是 null，直接崩）
- 正例：`gameData.<可空容器> = { ...逐字段映射 }`，一次赋值完成
- 对象字面量内一样遵守映射规则：`data.snake_case` → `camelCase`，座位类字段用框架的本地座位转换，数组用 `[...]` 复制。
- 执行者：`tool-check-fix.py`（`NULL_01`，不可自动修，必须人改）。

### 3.3 数组与对象：复制，不共享

- 协议数组不得直接赋给 GameData：`.slice()` / `[...data.x]` / `.map(...)` 三选一。
- 元素结构不同时用 `.map` 显式挑字段（如 `data.items.map(item => ({ id: item.id }))`），不把整个协议元素塞进业务数组。
- 可选对象字段用 `??` 给默认值，避免下游再判空。
- 执行者：代码评审 + `NULL_01`；没有单独机械规则，评审必须看。

### 3.4 协议 → 业务：逐字段 snake_case → camelCase

- **禁止把协议数据整对象赋给业务字段**；`gameData.<业务字段> = data` 一律不接受。
- 目标字段本身就是协议类型（`MsgXxx`，如 `容器: MsgXxx | null`）时，允许整体保存协议对象；但不得把 A 协议对象赋给 B 业务结构。
- 标量逐字段：`gameData.<camelCase> = data.<snake_case>`。
- 容器按 3.1 选择“逐字段”还是“整体重建”；两种情况下字段名都必须转 camelCase，并保留每个词根（见 `rules/fw-rules-naming.md`）。
- 执行者：`tool-cmd-gen.py` 校验 `dealData` 右值字段存在于 proto；评审看命名转换与类型匹配。

### 3.5 先取一次局部别名

- 写 GameData 的 `dealData` 方法体开头统一取一次 `const gameData = this._gameData as <PlayKey>GameData;`，后续只写 `gameData.xxx`。
- 禁止每个字段都写一次 `this._gameData as ...`，也禁止在 View 里写 GameData（View 只读）。
- 执行者：`tool-cmd-gen.py` 生成的固定形态 + 评审。

### 3.6 座位与派发

- 派发写 `this.dispatch(...)`。禁止 `this.ctrl.dispatch(...)`。
- `seat` / `from_seat` 是服务端座位，写入前用 `TableData.inst.seatToLocal(...)`。自座用 `SELF_LOCAL_SEAT`（`gameBaseModule`）。`GameData` 上没有 `selfSeat`。

### 3.7 View 赋值

- 只写交互步骤「赋值」声明的项：控件名、控制器页、文本字段、皮肤/动画名都以该步为准。
- 文本取 GameData 驼峰字段，不追加该步没要求的字；控制器页写 `selectedIndex`，不混用 pageId。
- View 不写 GameData；写数据走 Cmd / Controller。
- 执行者：`tool-ci-client-input-check.py` + 交互写码评审。

## 四、同名函数与方法命名

### 4.1 框架契约名固定，跨类同名是约定

| 契约 | 固定名 | 说明 |
| --- | --- | --- |
| Cmd 入口 | `dealData(data, justUpdateData)` | 所有 Cmd（含重连 Cmd）同名同签名，不按玩法改名 |
| Cmd 路由 | `dealXY` / `decodeData` | 框架回调名，不得改写 |
| 协议编解码 | `encode` / `decode` | 生成物契约名 |
| 生命周期 | `init` / `initUI` / `resetUI` / `onEnable` / `onDisable` / `onDestroy` | 基类已定义，重写不改名 |
| 按钮回调 | `onBtnXxx` | 由 FGUI 元件名自动派生（见 4.2） |
| 发包封装 | `sendXxx` | 基座放 `BaseMahController`，玩法放 `<PlayKey>Controller` |

- 这些名字**跨类重复是正确的**，不要为了“唯一”加玩法前缀或语义后缀。
- 重写基类方法保持同名；需要扩展时新增私有辅助方法，不改契约名。

### 4.2 自动绑定名由元件名决定

> 完整绑定规则（动态节点、列表、复用节点解绑）见 `rules/fw-rules-view-bind.md`；这里只固定命名映射。

| 元件名 | 方法名 |
| --- | --- |
| `KW_BTN_Foo` | `onBtnFoo` |
| `KW_BTN_Foo_Bar` | `onBtnFooBar` |
| `KW_BTNS_Foo_0` | `onBtnsFoo`（最后一段作为参数） |
| `KW_CLOSE` | `onBtnClose` |

- 静态按钮只靠自动绑定，不在 `onUIBinded` 里手工再绑一次。
- 动态节点 / 列表行用 `addClick` + 私有方法，方法名自取但要能读出语义；复用前 `clearClick()`。

### 4.3 监听与基类转发

- `@gf.listen` 方法用 `on<语义>`（如 `onPower`、`onUpdateJoker`），同一事件只允许一个实现。
- 基类监听不会自动继承：子类需要时用**同名方法**转发基类监听，不另起名字（如 `{PlayKey}MahResultView` 同名转发基类监听）。
- `stacked-listen` 合并必须是单方法单实现，事件集完整；不得拆成两个方法各监听一半。

### 4.4 同名去重规则（机械判定）

| 场景 | 规则 | 执行者 |
| --- | --- | --- |
| 跨文件顶层符号同名（class / enum / const / function） | 禁止；`interface` 允许 declaration merging | `tool-dup-symbol-check.py`（`DUP_01`） |
| 同一类同名方法多实现 | 禁止；getter/setter 成对除外 | `DUP_02_duplicate` / `DUP_02_undeclared` |
| 已声明合并方式的同名方法 | 仅 `rename` / `merge-body` / `overload-extend` / `replace-declared` 放行，且必须先在 plan 声明 | `DUP_02_merge_candidate` |
| 枚举 / 常量成员重名 | 禁止 | `DUP_03` |
| 同一方法重复挂同一事件 | 禁止 | `DUP_04` |

- 合并候选不是“自动通过”：plan 里没有 `merge_mode` 的重复实现仍按 `DUP_02_undeclared` 阻断。
- 同一类允许 TS overload 声明（多个签名 + **单一实现**）；多个实现一律按重复方法处理。
- 执行者：`tool-dup-symbol-check.py`；`tool-client-action.py verify` 另查 `duplicate_method_implementation`。

## 五、语言特性与兼容性（ES2015 目标）

| 禁止 | 替代 | 执行者 |
| --- | --- | --- |
| `.flatMap(...)` | `.reduce<typeof x.prop>((acc, x) => acc.concat(x.prop), [])` | `tool-check-fix.py`（`RU_01`） |
| `as unknown as Record<string, fgui.GComponent>` 等不安全泛型 cast | 显式类型 / 具体子类 cast | `tool-check-fix.py`（`RU_02`） |
| 魔法数字 | 具名常量 | ESLint（`bf-eslint-plugin/bf-no-magic-numbers`） |

## 六、事件监听

- 进局消息听哪条事件，见 `step/fw-step-event.md`「监听时序」。
- `@gf.listen` 参数写事件枚举成员（如 `{PlayKey}GameEvent.Xxx`），不写字符串字面量；断言 `event_listen` 会比对事件值，评审确认无拼写漂移。
- 监听方法必须有真实实现：空方法体、只剩 `void x;`、或用「由 … 负责」注释甩锅，都算未实现。
  - 执行者：`tool-view-listen-check.py`（`VL_01/02/03`）。
- `stacked-listen` 必须**单一实现**且事件集完整（不得拆成两个方法各监听一半）。
  - 执行者：`tool-dup-symbol-check.py`（`DUP_02_*` / `DUP_04`）+ 断言检查（`change_event_listen_missing`）。
- 监听与解除成对：`类型=解除/退出` 的步骤必须回到默认态，不得留残留监听。

## 七、导入与协议生成物

- **相对 import 必须可解析**：目标 `.ts` 必须存在。
  - 执行者：`tool-import-check.py`。
- 生成协议（`*_protocol.ts`）使用**全局 `protobuf`**，依赖 `dts/protobuf-global.d.ts` 提供类型。
- **禁止**给 `*_protocol.ts` 加运行时 `import * as protobuf from ".../protobufjs"`：Cocos 运行时会报「不支持目录导入」。
- `*_protocol.ts` 在 ESLint `ignorePatterns` 内，文件名不受 PascalCase 约束；不要手改生成物。

## 八、FGUI 使用

- **不私造节点/控件名**：用到的 `name` 必须能在 FGUI 工程 XML 里查到。
- 查控件用 `tool-fgui-find.py --pattern <名字>`（只扫 XML），**禁止把整个 `fgui_game/assets` 目录当输入读**（十几 MB，几乎全是图片）。
- 界面资源引用用 `ui://` 包路径；不手拼资源路径、不猜控制器名。
- 新增 View 才允许建类；已有 View 只加监听/赋值，不重建。

## 九、变更纪律（所有权）

- **只改 action plan 声明的符号**：`no-change` 不写；`edit` 只改声明插入点；`create`/`delete` 只按声明执行。
- 写前快照在协议编译和 import 改写落盘之后、第一次 `prewrite` 之前重拍，并重建 action plan。第 0 步的快照只用于输入检查。
- 每个符号写前必须过 `prewrite`；非 0 立即停手回 3-design，**禁止绕过**。同一文件先把计划内符号全部登记完，再改第一处字节。
- 需求回归带 `--for-skill req-regression`。这一步只读原卡和已生成代码，不查 action plan、`symbol_plans`、blocked、变更集和写前快照。只改本玩法 `script` 下已有文件，禁止为此回 3-design 或重置快照。
- **禁止整文件 Write**（`edit` 用 Edit 改插入点）；禁止清空目录。
- 基座符号不得丢失/改写：方法、字段、枚举成员、监听、类型别名都在 `verify` 的守护范围内。
- 执行者：`tool-client-action.py prewrite / verify`（`undeclared_*`、`baseline_*_lost/modified`、`prewrite_missing`、`duplicate_*`）。
- **blocked 禁止写码**：`status=blocked` 的符号不得新增/修改；协议或上游缺口未解决时停在缺口，禁止用 `false`/`0`/空分支占位。
- **服务端结果不镜像**：服务端已给最终结果/结束条件/分配结果时，客户端只展示，不新增 `triggered/settled/wait` 状态或本地推算。

## 十、规则 → 闸门对照

| 闸门 | 覆盖 |
| --- | --- |
| `tool-check-fix.py` | `RU_01` flatMap、`RU_02` cast、`NULL_01` 可空容器 |
| `tool-view-listen-check.py` | `VL_01/02/03` 监听空实现 |
| `tool-dup-symbol-check.py` | `DUP_01–04` 重复符号 / 重复方法 / 重复事件 |
| `tool-cmd-gen.py` | `dealData` 赋值右值字段存在性 |
| `tool-import-check.py` | 相对 import 可解析 |
| `tool-eslint-check.py` | `.eslintrc.json` 全量规则 |
| `tool-client-action.py verify` | 未声明改动、基线符号丢失/改写、`prewrite_missing`、重复方法实现 |

## 十一、人工评审补充

以下无法机械判定，写码与评审时必须人工确认：

- 赋值形态是否与目标字段的可空性匹配（可空容器是否整体重建、数组是否复制而非共享引用）；
- 新增判断是否真的必要（能否沿用基座分支）；
- 业务行为是否与 0-stage 链路表一致（消息、事件、字段、时序）；
- 重连路径是否覆盖（断线重进后状态可重建）；
- 失败/拒绝分支是否给出提示并恢复入口。
- **反例（服务端结束条件）**：拖底由服务端判定。客户端不新增 `tuoDiTriggered`、不等待飘分结束信号、不解析拖底分；正常胡牌/流局结算流程不变，大结算只展示服务端最终 `score`。

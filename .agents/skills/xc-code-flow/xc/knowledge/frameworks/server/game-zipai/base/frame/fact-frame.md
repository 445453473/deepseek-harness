# 父类 / 模块地图（fact-frame）

见对照。

## 1. 对照

- 对照：三层目录、核心类在哪一层、Step 头文件分布、牌值编码。
- 不对照：焊环边怎么写、必须用哪个宏（那是写法卡）。

## 2. 做法

1. **三层**：`src/zi_frame`（`ziframe::BaseXxx` + `ComXxxStep`，只读）→ `src/game_paohuzi/common_game`（`CommGameXxx` + 公共 Step，已有文件只读）→ `src/game_paohuzi/<game>_server`（`GameXxx` / `XxxStep` 派生，生成目标）。
2. **核心类**：

| 模块 | 框架 | 公共层 | 玩法层 | 职责 |
| --- | --- | --- | --- | --- |
| Logic | `ILogic` / `IGameInterface` | — | `GameLogic` | 生命周期、协议入口、写分 |
| Init | — | — | `GameInit` | `InitBase/InitData/InitStep/InitAlgorithm` |
| Context | `BaseContext` | `CommGameContext` | `GameContext` | 协议发送、重连场景 |
| Algorithm | `Algorithm` | `CommGameAlgorithm` | `GameAlgorithm` | 洗牌、组合、胡牌、番型、囤醒 |
| Data | `BaseData` | `CommGameServerData` | `ServerData` | 运行时状态 |
| Config | `BaseConfig` | `CommGameServerConfig` | `ServerConfig` | 创房/金币配置 |
| Define | `base_define.h` | `comm_game_define.h` | `game_define.h` | 枚举、状态、番型 |

3. **Step 头分布**（`zi_frame/com_basic/`）：`com_ju.h`（Start/Zhuang/TakeFirst/Liang/AfterLiang/Result/End）、`com_take.h`（NextTake）、`com_action.h`（Action）、`com_play.h`、`com_discard.h`、`com_chow.h`、`com_pung.h`、`com_wei.h`、`com_run.h`、`com_ti.h`、`com_hu.h`、`com_wait.h`、`com_specf.h`。
4. **公共 Step**（`common_game/com_game/`）：`comm_game_com_ju.h`、`comm_game_com_hu.h`、`comm_game_com_mix_card.h`、`comm_game_com_base.h`。
5. **牌值编码**：小字 `1..10`、大字 `11..20`、王霸 `21`、牌背 `22`；无牌 `kCvNone=0`。禁止数字魔数比较。

### 框架扩展点（CustomParam / EventManager）

- `CustomParam` / `VarValue`：平台或房间下发的可变类型参数容器；只做参数承载，禁止当业务状态存储。
- `EventManager`：事件注册与转发；房间层事件走这里，对局层不重复实现事件总线。
- 禁止：把扩展参数当配置（不进 Config 校验）、把事件总线当业务调度。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `zi_frame/` / `common_game/` / `<game>_server/` | 三层目录 |
| `BaseXxx` / `CommGameXxx` / `GameXxx` | 三层类名 |
| `com_ju.h` | 开局链与结算 |
| `com_take.h` | 摸牌 |
| `com_action.h` | 动作仲裁 |
| `kCvSmallOne..kCvWang` | 牌值 |

## 4. 反例

1. 玩法层跳过公共层直接继承 `BaseXxx`。
2. 在 `zi_frame` / `common_game` 已有文件里加玩法分支。
3. 把 `TakeFirstStep` 当成 `com_take.h`。
4. 牌值比较写 `== 21` 以外的魔数。

## 5. RC-*

一类：`RC-ZIPAI-FRAME-LAYER`。一类：`RC-ZIPAI-FRAME-TILE`。

> 公共命名与基础规范见 `knowledge/frameworks/server/_common/naming.md` 与 `_common/base-rules.md`（跨族硬规则，族文档不得放宽禁止项）。

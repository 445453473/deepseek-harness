# 父类 / 模块地图（fact-frame）

见对照。

## 1. 对照

- 对照：三层目录；核心类在哪一层；Step 头在哪个 `com_*.h`；牌值是不是花色×16+点数。
- 不对照：焊环边怎么写；比较必须用哪几个宏（那是写法卡）。

## 2. 做法

1. **硬卡**：禁止绕过已有系列差异、禁止双实装、禁止改 `mah_frame/`。
   **三层**：框架 `mah_frame/` 是 `BaseXxx`，**默认只读**。系列 `game_<series>/common_game/` 是 `CommonGameXxx`，首款实装在此。玩法 `game_<series>/<game>_server/` 是 `GameXxx`，系列有对应类时默认 `public CommonGameXxx {}`；已有系列缺对应类时可对照框架基类。禁止通读 `mah_frame/**`。新玩法从 `game_simple/`（`common_game` + `simple_server`）拷贝改名起步；**禁止**改 `mah_frame/`。`game_simple` 是拷贝样例，不是字段/API 闭集。
2. **核心类**（有 / 没有，不写怎么写）：

| 模块 | 框架 | 系列 | 职责 | 玩法默认 |
| --- | --- | --- | --- | --- |
| Logic | `DragonMah` / 对局入口 | `CommonGameLogic` | 入口编排；方法多但以转发为主，业务不落本类 | stub + `DYNAMICCREATE` |
| Init | — | `CommonGameInit` | `CreateStep` 焊环、`AddFanType` | stub；焊装可在 `.cpp` |
| Context | `BaseContext` | `CommonGameContext` | 协议出口 Send*/Fill*/Relink | stub |
| Algorithm | `BaseAlgorithm` | `CommonGameAlgorithm` | ①拆牌听牌 `TestWaitEx`/`TestHuEx`；②`TestFan`/`Params`/`Recommend*` | stub |
| FanType | — | `CommonGameFanType` | 静态 `IsFanType*` + 同文件番 ID | stub |
| Data | `BaseData` | `CommonGameServerData` | 运行时；`AutoProperty` | stub 或差异字段 |
| Config | `BaseConfig` | `CommonGameServerConfig` | 创房容器；`InitConfigByBox(int16_t)` 只默认 | stub 或差异字段 |
| Define | `base_define.h` | `common_game_define.h` | 枚举/常量（非 XYID、非番 ID） | `game_define.h` |

人数落 `BaseData::SetPlayerCount`。Logic/Init 源码在 `common_game/` **根**，禁止写入 `com_game/`；Step ∈ `com_game/`。系列 common 的 Step 类一律 `CommonGameXxx`（不带 `Step`）。玩法层新 / 旧系列前缀分别可见 `BoxXxxStep` / `GameXxxStep`。

3. **硬卡**：Step 头认源码头。开局链与结算只认 `com_ju.h`（Start / Zhuang / Chip / TakeFirst / Result）。无 `com_start.h`，基线无 `com_result.h`，TakeFirst ∉ `com_take.h`。`ZhuangSelfTakeStep` ∈ `com_take.h`，禁止并进 `com_ju.h`。做牌 ∈ `com_specf.h`。其余 `com_<职责>.h`。财神焊 `JokerStep`，禁止平行袋。
### 牌张

基线有编码公式 `牌值 = 花色编号 × 16 + 点数`（`MAH_DIVIDED=16`）。无牌是 `MV_NONE`，空花色是 `kMSNone`，二者数值都是 0 也不许混。比较禁止魔数。

### 框架扩展点（CustomParam / GameModule / EventManager）

- `CustomParam` / `VarValue`：平台或房间下发的可变类型参数容器；只做参数承载，禁止当业务状态存储。
- `GameModule`：模块生命周期容器（初始化 / 释放），不承载玩法规则。
- `EventManager`：事件注册与转发；房间层事件走这里，对局层不重复实现事件总线。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `mah_frame/` / `common_game/` / `*_server/` | 三层目录 |
| `BaseXxx` / `CommonGameXxx` / `GameXxx` | 三层类名 |
| `com_ju.h` | Start / Zhuang / Chip / TakeFirst / Result |
| `com_take.h` | NextTake / SelfTake / ZhuangSelfTake |
| `MV_NONE` ≠ `kMSNone` | 无牌 ≠ 空花色 |

## 4. 反例

1. 系列已有对应差异，玩法 `public BaseXxx` 绕过系列。
2. Logic / Init 源文件写进 `com_game/`。
3. TakeFirst 当成 `com_take.h`；`ZhuangSelfTake` 并进 `com_ju.h`；另造 `com_start.h` / `com_result.h`。
4. 没有财神通道就新开平行袋。
5. 牌值比较写 `== 33`。

> 公共命名与基础规范见 `knowledge/frameworks/server/_common/naming.md` 与 `_common/base-rules.md`（跨族硬规则，族文档不得放宽禁止项）。

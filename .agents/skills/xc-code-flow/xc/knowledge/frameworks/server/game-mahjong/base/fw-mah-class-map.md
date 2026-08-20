<!--
@xc.asset id: fw-mah-class-map
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: class map
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 父类 / 模块地图（弱模型 · ①用父类）

> 全模块总则：①优先用父类 → ②继承重写 → ③最后自建。
> 路径相对 `Logic/mahjong_server/src/`。本表只列**职责与落点**，不贴源码。
> 写码验收真相源：[`cards/*-short.md`](mahs/) + 任务 acceptance；`game_gzmj` 仅为 oracle（抽检/生成 .bp.md）。

## 1. 三层继承

| 层 | 目录 | 角色 |
| --- | --- | --- |
| 框架 | `mah_frame/` | `BaseXxx`；**默认只读** |
| 系列 | `game_<series>/common_game/` | `CommonGameXxx`；新建系列首款实装在此 |
| 玩法 | `game_<series>/<game>_server/` | `GameXxx`；默认 `public CommonGameXxx {}` |

禁止：玩法直接 `public BaseXxx` 跳过 common；common + server 双实装同一组件。

## 2. 核心类（①有什么）

| 模块 | 框架爸爸 | 系列常见类 | 职责（一句话） | 玩法默认 |
| --- | --- | --- | --- | --- |
| Logic | `DragonMah` / 框架对局入口 | `CommonGameLogic` | `OnGameStart`→InitStep→Start；HandleMessage 按 XYID 段转 Context | stub + `DYNAMICCREATE` |
| Init | — | `CommonGameInit` | `CreateStep` 焊装环、`AddFanType` 注册 | stub；焊装可在 `.cpp` |
| Context | `BaseContext` | `CommonGameContext` | **协议出口** Send*/Fill*/SendSceneOnRelink* | stub |
| Algorithm | `BaseAlgorithm` | `CommonGameAlgorithm` | `AddFan` / `TestFan` / `MakeFanFuncParams` | stub |
| FanType | — | `CommonGameFanType` | 纯静态 `IsFanType*` + **同文件番型 ID 枚举** | stub（可含玩法独有 fan id） |
| Data | `BaseData` | `CommonGameServerData` | 运行时状态；`AutoProperty` | stub 或差异字段 |
| Config | `BaseConfig` | `CommonGameServerConfig` | 创房配置容器；`InitConfigByBox(int16_t)` **只设默认**；`GetFanMult` | stub 或差异字段 |
| Logic（JSON） | — | `CommonGameLogic` | `LoadBoxJsonConfig`/`LoadGoldJsonConfig` 解析创房 JSON → `GetSvrCfg()->SetXxx`；人数 `BaseData::SetPlayerCount` | 可 override |
| Define | `base_define.h` | `common_game_define.h` | 枚举/常量（非 XYID） | `game_define.h` 错误码 |

## 3. Step 基类（焊装优先挂这些）

| 场景 | 基类 | 头文件（mah_frame） |
| --- | --- | --- |
| 开局 | `StepBase` | `com_basic/com_base.h` |
| 出牌 | `PlayStep` | `com_basic/com_play.h` |
| 多路动作 | `ActionStep` | `com_basic/com_action.h` |
| 胡 | `HuStep` | `com_basic/com_hu.h` |
| 碰 | `PungStep` | `com_basic/com_pung.h` |
| 摸牌 | `NextTakeStep` / `SelfTakeStep` | `com_basic/com_take.h` |
| 听 | `WaitStep` | `com_basic/com_wait.h` |
| 明/暗/补杠 | `MKongStep` / `CKongStep` / `TKongStep` | `com_basic/com_kong.h` |
| 结算 | `ResultStep` | `com_basic/com_result.h` |

硬约束：`OnRelink(int16_t)`→`bool`；`DoActionEnd()` 无参；**Step 不直发协议**（调 Context）。

系列常见：`Box*` Step 放 `common_game`；玩法仅差异覆写（吃/财神/飘等）。

## 4. 协议 / 定义落点（勿混）

| 内容 | 落点 |
| --- | --- |
| 行牌骨架 Msg / XYID | `mah_frame/protocol/lml_protocol.proto` |
| 系列增量 Msg | `…/common_game/protocol/<series>_protocol.proto` |
| 玩法增量 Msg | `…/<game>_server/protocol/<game>_protocol.proto`（可空） |
| 业务枚举 | 非番型 → `*_define.h`；**番型 ID** → `*_fan_type.h`；proto 字段用 `int32` |

## 5. 弱模型判定口诀

| 问题 | 答案落在 |
| --- | --- |
| 有没有同义消息？ | [fw-mah-protocol-lml.md](fw-mah-protocol-lml.md) / [fw-mah-play.md](fw-mah-play.md) |
| 该挂哪个 Step？ | 上表 §3 → ①；差异才 ② |
| 类写哪一层？ | §2：首款 ③→common；玩法 ①→stub |
| 枚举放哪？ | 非番型→define.h；番型 ID→fan_type.h；不进 proto |

## 6. 定点查源白名单（KB 不够时）

**只开下列文件核对签名/字段，禁止递归通读 `mah_frame/**`：**

- `mah_frame/protocol/lml_protocol.proto`
- `mah_frame/base/base_define.h`
- `mah_frame/base/base_context.h`（或工程内等价路径）
- 上表 §3 对应的单个 `com_basic/com_*.h`
- 可选 oracle（非默认）：`game_gzmj/common_game/common_game_*.h`（只读抽检，勿通读）

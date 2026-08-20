<!--
@xc.asset id: fw-mah-api-signatures-full
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: full detail; default not in domain_cards. api signatures short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 框架 API 签名（详版）

> **详版**（不进 domain_cards）。弱模型热路径用 fw-mah-api-signatures-short.md。

写 Step / Init / Context 发包前核对；签名错则编译失败。

## 1. Step

| 方法 | 签名 | 注意 |
| --- | --- | --- |
| 进入 | `void Execute()` | 无参 |
| 可否进入 | `bool Init(std::vector<StepBase*>&)` | false=跳过 |
| 消息 | `bool HandleMessage(int32_t, int32_t, const std::string&, int32_t)` | 四参 |
| 超时 | `void DealTimeOutAction(int32_t)` | |
| **重连** | `bool OnRelink(int16_t)` | 返回 **bool**；参 **int16_t** |
| 离开 | `void End()` | 不是 OnEnd |
| Action 结束 | `void DoActionEnd()` | **不是** OnActionEnd；**无参** |

### 1.1 Accessors（强制 · 对齐框架宏）

`DEFINE_COMMON_GAME_ACCESSORS` / `DEFINE_GAME_ACCESSORS` **只提供非 const** 的 `GetSvrData` / `GetSvrCfg` / `GetContext` / `GetAlgorithm`。
**禁止**再写一份 `GetXxx() const`（双份不合理，且与已有系列分叉）。
闸门：**G7** `G7_ACCESSOR_HAS_CONST`（`gate-g7-const-accessors.py`）。

`common_game_com_base.h` / `game_com_base.h` **必须**在宏定义前 `#include` 返回类型完整头（对照 api-signatures-short §1.1）：
`*server_data.h` / `*server_config.h`（或玩法 `server_*.h`）/ `*context.h` / `*algorithm.h`。

**正例（宏同构）**：

```cpp
virtual CommonGameServerData* const GetSvrData() {
    return static_cast<CommonGameServerData*>(this->GetGameInterface()->GetSvrData());
}
virtual CommonGameServerConfig* const GetSvrCfg() {
    return static_cast<CommonGameServerConfig*>(this->GetGameInterface()->GetSvrCfg());
}
// GetContext / GetAlgorithm 同理；无 const 重载
```

| 错 | 对 |
| --- | --- |
| 宏内 `GetSvrData() const` / `const_cast<Self*>` 双份 | 只留非 const（上表） |
| Step 辅助标 `const` 再调 `GetSvrData()` → discards qualifiers | **去掉 helper 的 `const`** |
| `com_base.h` 无 Data/Context include | 按上表补全 include（同 gzmj） |

## 2. Init / 焊装

| 需求 | 正确 |
| --- | --- |
| 创建并注册 Step | `CreateStep<XxxStep>(gi)`（勿手写 new+AddStep） |
| 清旧链 | `InitStep*` **首行** `DelAllStep()` |
| 起始 Step | **末行** `SetFirstStep(start)` |
| 单路/多路 | `AddNext` / `AddNexts` |
| 注册番 | `AddFan(...)` / Init 内 `AddFanType` |
| 组墙计数 | `SetWallAll(0)` → 每入墙花色 **一次** `AddWallAll(DEF_*_COUNT)`（一花色一本 COUNT） |
| 组墙牌张 | 同花色循环 `AddAllMah` / `AddKeGroup` / `AddKongGroup`（与 COUNT 调用分离，勿把多花色之和塞进循环的 `AddWallAll`） |
| 单后继 | `step->AddNext(next)` |
| 分发后继 | `step->AddNexts(action_or_hub, {opt1, opt2, …})`（第一参=默认/枢纽，第二参=权限/分支集） |

**反例**：`for (suit : {kMSFeng, kMSJian}) { AddWallAll(DEF_FENG_COUNT + DEF_JIAN_COUNT); … }` → 墙数双计。
**正例**：循环内 `switch(suit)` 分别 `AddWallAll(DEF_FENG_COUNT)` / `AddWallAll(DEF_JIAN_COUNT)`；或循环外各调一次。详见 `fw-mah-logic-short` §3.8–3.9。

**连边反例**：`CreateStep` + `SetFirstStep` 后用 `(void)wait` 消告警、注释「脚手架已有，不重连」→ 环断。必须按焊装图写 `AddNext`/`AddNexts`（`fw-mah-logic-short` §3.6b）。

## 3. 发包

| 场景 | 正确 | 禁止 |
| --- | --- | --- |
| Step 触发 | `GetContext()->SendXxx(...)` | Step 内 `new Msg` + `SendMessage` |
| 单播/广播 | 经 Context 或接口约定 API | 自造 `BroadcastMessage` 名 |

## 4. 配置 JSON

| 需求 | 正确 |
| --- | --- |
| 读整型 | `contains` 判断 + `CommonUtils::SafeGetJsonInt64` + `static_cast` |
| 读字符串 | `SafeGetJsonString` |
| 禁止 | `config["k"].get<int>()`（缺字段抛异常） |

## 5. 番倍数运行时

| `SetFanMult(id, v)` | 含义 |
| --- | --- |
| `-1` | 禁用 |
| `0` | 用注册默认倍 |
| `N>0` | 强制 N 倍 |

## 6. 无效座位 / 无效牌 / BaseData 只读

| 需求 | 正确 | 禁止 |
| --- | --- | --- |
| 无效座位 | `INVALID_SEAT`（`base_define.h`） | 座位语境裸 `-1`（`piao_seat_=-1` / `GetPiaoSeat()!=-1`） |
| 相对下一座 | `GetNextSeat(seat)` → `(seat+1)%player_count`；失败认 `INVALID_ID` | 另造第三套「无效座」；臆造对称 `GetXxx(seat)` |
| 相对上一座 | `(seat + player_count - 1) % player_count` | 臆造「上一座」重载（框架无此 API） |
| 步骤/状态座位 | `GetPreSeat()` 等 **AutoProperty 无参** Get（上一步骤玩家等） | 给无参 Get **加实参**，或把状态字段当几何相对座 |
| 错误日志 | `LOGE(msg, errcode)`（常见 `…, 0`） | 单参 `LOGE(msg)`（`LOGI`/`LOGD`/`LOGW` 才是单参） |
| 无牌 / 未翻开 | `MV_NONE`；或 `GetOpen(open)` 后判 `open.mah` | 再包 `GetJokerMah()→-1` 平行语义 |
| 读财神/翻开 | 直接 `GetOpen` / `GetJokers*`（父类 API） | 仅为 const 便利再 `const_cast` 调非 const 父类 getter |

**同类问题（强制）**：调用框架 API / 宏前核对本卡与头文件声明——**禁止臆造重载或改元数**。例：`AutoProperty` 无参 Get 勿加实参；`LOGE` 必须两参；相对座位只用已声明的 `GetNextSeat(seat)`，其余手算。闸门：**G8** `G8_FRAME_API_BAD_ARITY`。

说明：`BaseData::GetOpen` / `GetJokers` / `CountWalls` 等出参 API **非 const**。派生查询优先**不要标 `const`**，避免 `const_cast<CommonGameServerData*>(this)`；确需 const 时在短卡注明「父类非 const 出参」且勿再发明 `-1` 返回值。详见 `fw-mah-symbol-index-short` 宏表 / 闸门 **G8**。

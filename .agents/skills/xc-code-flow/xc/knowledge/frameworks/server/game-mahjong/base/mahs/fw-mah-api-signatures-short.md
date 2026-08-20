<!--
@xc.asset id: fw-mah-api-signatures-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: api signatures short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 框架 API 签名（短卡片）

> 正例代码见 `fw-mah-api-signatures-full.md`（不进 `domain_cards`）。§ 编号与详版一致。

写 Step / Init / Context 发包前核对。

## 1. Step

| 方法 | 签名 | 注意 |
| --- | --- | --- |
| 进入 | `void Execute()` | 无参 |
| 可否进入 | `bool Init(std::vector<StepBase*>&)` | false=跳过 |
| 消息 | `bool HandleMessage(int32_t, int32_t, const std::string&, int32_t)` | 四参 |
| 超时 | `void DealTimeOutAction(int32_t)` | |
| **重连** | `bool OnRelink(int16_t)` | 返回 bool；参 int16_t |
| 离开 | `void End()` | 不是 OnEnd |
| Action 结束 | `void DoActionEnd()` | 不是 OnActionEnd；无参 |

### 1.1 Accessors（强制）

`DEFINE_COMMON_GAME_ACCESSORS` / `DEFINE_GAME_ACCESSORS` **只提供非 const** `GetSvrData`/`GetSvrCfg`/`GetContext`/`GetAlgorithm`。禁再写 `GetXxx() const`。闸门 G7。
`com_base.h` 宏前必须 include Data/Config/Context/Algorithm 完整头。Step helper 调 GetSvr* 则**不要标 const**。

## 2. Init / 焊装

`CreateStep<XxxStep>(gi)`；InitStep 首行 `DelAllStep()`、末行 `SetFirstStep`。单路 `AddNext`、分发 `AddNexts(hub, {…})`。组墙：每花色一次 `AddWallAll(DEF_*_COUNT)`（禁循环内 FENG+JIAN 双计）。连边必须按焊装图写，禁 `(void)step`。细则 logic-short §3.6–3.9。

## 3. 发包

Step 触发 `GetContext()->SendXxx(...)`。禁 Step 内 `new Msg`+`SendMessage`；禁自造 `BroadcastMessage`。

## 4. 配置 JSON

`contains` + `SafeGetJsonInt64`/`SafeGetJsonString`。禁 `config["k"].get<int>()`。

## 5. 番倍数运行时

`SetFanMult(id,v)`：`-1` 禁用；`0` 用注册默认；`N>0` 强制 N 倍。

## 6. 无效座位 / 无效牌 / BaseData 只读

无效座 `INVALID_SEAT`（禁裸 `-1`）。下一座 `GetNextSeat(seat)`。无参 AutoProperty Get 勿加实参。`LOGE(msg, errcode)` 两参。无牌 `MV_NONE`。读 Open/Jokers 直接调父类（非 const）；派生查询优先不标 const。禁臆造重载/改元数。闸门 G8 `G8_FRAME_API_BAD_ARITY`。

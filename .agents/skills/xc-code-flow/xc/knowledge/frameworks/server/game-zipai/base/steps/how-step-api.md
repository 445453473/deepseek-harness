# Step 签名与访问器（how-step-api）

见对照。

## 1. 对照

- 对照：生命周期函数签名、构造、消息口、访问器宏、座位/边 API。
- 不对照：焊哪条边、阶段开关配在哪。

## 2. 做法

1. **构造**：`Xxx(IGameInterface* gi) : Parent(gi) {}`；`CreateStep<T>(gi)` 依赖它。
2. **生命周期**：
   - `bool Init(const std::vector<Step*>& cur_power_steps)`：只登记/清本步袋；父类已满足不 override。
   - `void Execute()`：本阶段主逻辑，结束 `ChangeNextStep` 或 `OnEndResult`。
   - `void End()`：离开。
   - `bool OnRelink(int16_t seat)`：只处理入参座。
   - `bool DealTimeOutAction(int16_t seat)` / `bool DealAutoAction(int16_t seat)` / `bool DealOfflineAction(int16_t seat)`：只处理入参座；有缺口才 override 且先调父类。
3. **消息**：`bool HandleMessage(const int16_t chair_id, const uint16_t msg_id, const std::string& message, int32_t ask_id)`；自建阶段只按 `msg_id` 转发 `OnMsg*`，解析/落袋/广播/交环不在这个函数。
4. **权限步**：`InitPower()` / `Judge()` / `MakePower(TPowers&)` / `GetPower()` / `GetLevel()`。
5. **访问器**：
   - 只访问公共层：`DEFINE_COMM_GAME_ACCESSORS()`；
   - 访问玩法层独有口：`DEFINE_GAME_ACCESSORS()`；
   - 宏必须带 `()`，且头文件同时 include 宏定义头 + 同层四头。
6. **座位/边**：`GetSvrData()->GetNextSeat(seat)`；`INVALID_SEAT`；`AddNext` / `AddNexts`；`ChangeNextStep(合法座, next)`。

### 超时 / 托管 / 离线 / 自动摸打

- 时间配置按用途分四类，各有秒级与毫秒级成对字段（`*Ms` 缺省 = 秒 × 1000）：`StartWaitTime`（阶段开窗）、`PowerTime`（候选询问）、`BotWaitTime`（托管 / 机器人）、`AutoPlayWaitTime`（自动摸打）。
- 同一窗口只认一个时间口径，禁止秒与毫秒混用。
- 开窗 `StartWait(time)` 必须配对 `DealTimeOutAction(seat)` 收口；超时落账走与 `OnMsg*` 同一条收口 / 交环。
- 三态分清：托管 `GetTrust(seat)`、机器人 `IsBotAuto(seat)`、断线 `IsBrokenSeat(seat)`；托管不等于断线，机器人不属于玩家托管；付款范围、轮转、窗口跳过只认断线判定。
- 四个入口职责不同：`DealTimeOutAction` 一次性超时收口，`DealAutoAction` 托管持续代打，`DealOfflineAction` 掉线接管，`TryAuto*` / `TestAuto` 单次自动决策；禁止互相替代。
- 禁止：超时 / 托管 / 离线路径绕过正常合法集，或在其中直接改牌局真值；禁止扫全员。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `Init` / `Execute` / `End` | 生命周期 |
| `OnRelink` / `DealTimeOutAction` / `DealAutoAction` | 重连 / 超时 / 托管 |
| `HandleMessage` | 消息口 |
| `InitPower` / `Judge` / `MakePower` | 权限步 |
| `DEFINE_COMM_GAME_ACCESSORS()` / `DEFINE_GAME_ACCESSORS()` | 访问器 |
| `GetNextSeat` / `INVALID_SEAT` | 座位 |

## 4. 反例

1. `HandleMessage` 两参都用 `int32_t`。
2. `Init` 返回 false 当跳过阶段。
3. 超时/重连扫全员。
4. 宏写成 `DEFINE_GAME_ACCESSORS`（无括号）。
5. const 成员里调 `GetSvrCfg`。

## 5. RC-*

一类：`RC-ZIPAI-STEP-API`。一类：`RC-ZIPAI-STEP-ACCESSOR`。

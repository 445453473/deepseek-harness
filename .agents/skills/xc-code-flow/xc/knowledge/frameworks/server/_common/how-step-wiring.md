# Step 转场与权限回调（麻将 / 牌牌通用）

见对照。

## 1. 对照

- 对照：Step 之间怎么接、power 按什么维度存、超时回调怎么收口、组合 flag 怎么匹配。
- 不对照：各玩法具体阶段名与番型规则（见 `base/steps/` 与 `base/algo/`）；日志格式（见 `_common/how-log.md`）。

## 2. 做法

1. 转场用 `AddNext(唯一后继)` / `AddNexts(主后继, {可并发权限步骤})`；一次转场只允许一个主后继。
2. 吃、碰、杠成立后必须回到 Action 重新算权（`AddNexts(action, {play, ckong, tkong, wait})` 或 `AddNext(self_take)` 形式），不得直接 `AddNext(play)`：`PowerStep::InitPower` 只由 Action 装载 power 步骤时调用，直连会沿用上一手座位。
3. 明杠/暗杠 → `AddNext(self_take)`；补杠 → `AddNexts(action, {tally, hu})`；胡 → `AddNexts(hu_choose, {next_take, result})`。
4. `power` 按座位存：`SetActionPower(seat, power)` / `GetActionPower(seat)`；`0` 表示该座当前无任何操作权限，禁止用其它座位的权限覆盖或借用。
5. 出牌鉴权：仅当"本座仍有其它候选（power≠0 且缺 play 位）"时才要求先【过】；`power==0` 属无候选（吃碰杠后接手的常规出牌），允许出牌。
6. 组合必须按动作匹配 flag：吃 `kCMFChow`、碰 `kCMFPung`、杠 `(flag>>CMF_MOVE)==kCMFKong`；同一 `MsgPower` 可能同时带吃/碰/杠候选，禁止随机取。
7. 超时回调三判：① 该座是当前等待方（`GetClockSeatByPower` / askid 持有座）；② `GetActionPower(seat) > 0`；③ 无更高优先处理在跑。任一不满足直接返回，不代打、不碰窗口。
8. 超时处理结束后必须调基类 `Step::DealTimeOutAction(seat)` 收口等待态；只 `return true` 会让窗口永久保持。
9. `askid` 必须单调递增；同一 askid 下不得下发两套不同候选（客户端按 askid 去重会沿用旧候选）。

## 3. 符号

- `AddNext` / `AddNexts` / `ChangeNextStep` / `SetNextActionStep`
- `PowerStep::InitPower` / `ActionStep::InitPowerStepConAction`
- `GetActionPower` / `SetActionPower` / `GetClockSeatByPower` / `GetAskid` / `GetNextAskid`
- `kPowerIdPlay` / `kPowerIdChow` / `kPowerIdPung` / `kPowerIdKong` / `kPowerIdHu` / `kPowerIdWait`
- `kCMFChow` / `kCMFPung` / `kCMFMKong` / `kCMFCKong` / `kCMFTKong` / `CMF_MOVE`
- `Step::DealTimeOutAction` / `ActionStep::DealTimeOutAction`

## 4. 反例

1. `chow->AddNext(play)`：吃后 Play 的 `InitPower` 不执行，出牌座位沿用上一手，导致"mah not in stands"。
2. 超时回调先调基类再 `return true`：基类只结束等待、不推进，窗口空转，客户端反复重发同一请求。
3. 用 `GetActionPower(other_seat)` 或把 0 当"无限制"放行：越权出牌。
4. 同一 `MsgPower` 里随机取组合提交：吃候选当碰提交，服务端按 flag 判不在候选集。
5. 同一 askid 复用于两套候选：客户端去重后仍用旧组合。

## 5. RC

`RC-STEP-WIRING`

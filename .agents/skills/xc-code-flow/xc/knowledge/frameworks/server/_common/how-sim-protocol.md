# 测试客户端行为约定（麻将 / 牌牌通用）

见对照。

## 1. 对照

- 对照：模拟器/测试客户端如何处理服务端下发的 power、clock、askid 与候选组合。
- 不对照：模拟器工程结构与构建（见 `proj_win32/simulator` 与构建 how 卡）。

## 2. 做法

1. `power` 按座位下发；本座 `power == 0` 表示"本座无权限"，只作等待通知，不得起自己的倒计时。
2. 倒计时只在"本座有权限（power ≠ 0）"时启动；`clock` 里的等待座不是本座时忽略。
3. 提交吃/碰/杠必须按动作匹配组合 flag：吃 `kCMFChow`、碰 `kCMFPung`、杠 `(flag>>CMF_MOVE)==kCMFKong`；同一 `MsgPower` 可能同时带多种候选。
4. `askid` 按窗口单调递增；同一 askid 只对应一套候选，客户端按 askid 去重。
5. 托管/机器人代打需要同时满足：本座有 power、`bot_time > 0`、阶段可托管；缺一不代打。
6. 模拟器出现"协议超时"时必须能定位到具体 askid 与窗口持有座，禁止只打座位号。

## 3. 符号

- `kPowerIdPlay` / `kPowerIdChow` / `kPowerIdPung` / `kPowerIdKong` / `kPowerIdHu` / `kPowerIdWait`
- `kCMFChow` / `kCMFPung` / `kCMFMKong` / `CMF_MOVE`
- `OnBotAction` / `OnBotStatus` / `DealTimeOutAction` / `GetActionPower` / `GetAskid`
- `clock.bot_time`

## 4. 反例

1. 收到"等待别人"的 power 通知就给自己起 1s 超时 → 假超时。
2. 从候选里随机取一组，不看动作 flag → 吃组合当碰提交被拒。
3. 同 askid 下发两套候选，客户端沿用旧组合。
4. 无 power、`bot_time=0` 仍尝试代打 → 空转刷日志。

## 5. RC

`RC-TEST-CLIENT`

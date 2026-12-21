# 操作失败码（ref-error-code）

> 码表以 `src/zi_frame/define/base_define.h` 的 `ActionFlag` 为准；本卡只给分组与用法，不抄一份码值。

## 1. 分组

| 分组 | 起始 | 组内偏移 |
| --- | --- | --- |
| 吃 | `kAFEatFail` | `NoSeat` / `NoAskid` / `NoPower` / `HadResponded` / `NoComb` |
| 碰 | `kAFPengFail` | 同上 |
| 偎 | `kAFWeiFail` | 同上 |
| 跑 | `kAFRunFail` | 同上 |
| 提 | `kAFTiFail` | 同上 |
| 胡 | `kAFHuFail` | `NoSeat` / `NoAskid` / `NoPower` / `HadResponded` |
| 取消 | `kAFCancelFail` | 同上 |
| 出牌 | `kAFPlayFail` | `NoSeat` / `NoAskid` / `NoPower` / `HadResponded` / `NoCard` / `NoLimit` |
| 报警 | `kAFAlarmFail` | `NoSeat` / `NoAskid` / `NoPower` / `HadResponded` |
| 解析 | `kAFParseFail` | — |

## 2. 用法

1. 校验入口统一用 `ActionStep::ValidateActionBase(req_seat, chair_id, req_askid, power, fail_flag)`。
2. 偏移常量：`kAFOffNoSeat` / `kAFOffNoAskid` / `kAFOffNoPower` / `kAFOffAlreadyResponded`。
3. 失败只回错误码/通知，不改手牌、组合、阶段。
4. 新增错误码追加在对应分组之后，不复用旧值。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `ActionFlag` | 错误码枚举 |
| `ValidateActionBase` | 统一校验 |
| `kAFOff*` | 组内偏移 |

## 4. 反例

1. 自造 `-1` / `-2` 错误码。
2. 失败后仍改状态。
3. 把网络错误码和业务失败码混用。

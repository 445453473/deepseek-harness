# 错误码登记表（公共契约事实源）

活动错误码的**唯一登记表**。design-arch 阶段生成 `hld.md` §4「公共错误码」时，框架级公共码直接复用本表；业务级码先在本表按顺序追加，再回填 `hld.md`。

- 框架级公共码：所有活动直接复用，**不新增、不改编号**。
- 业务级码：每个新活动在下方登记表追加自己的一节，同一 response 内从 `101` 起单调递增。
- 复合返回码：`Response.Code = kId * 1000 + Code`（`Code = 0` 成功为特例）。

---

## 一、框架级公共错误码（所有活动复用）

每个 response 的 `enum Code` 至少含 `kSuccess` / `kParam` / `kSystem`；有幂等/配置需求的再加 `kInProcessing` / `kBizCfg`。

| Code | 枚举            | 含义                             | 客户端处理建议                         |
| ---- | --------------- | -------------------------------- | -------------------------------------- |
| `0`  | `kSuccess`      | 成功                             | 正常流程                               |
| `1`  | `kParam`        | 请求缺字段、格式错误、非法值     | 提示重试 / 上报                        |
| `2`  | `kSystem`       | DAO、Redis、外部服务异常         | "系统繁忙，请稍后再试"                 |
| `3`  | `kInProcessing` | 幂等锁未释放 / 重复提交          | 拦截连点，稍后重试                     |
| `4`  | `kBizCfg`       | 配置缺失 / 版本错误 / 活动未开启 | 拉新 `BizCfg` 重试；仍失败则视为未开启 |

> 配置类错误：普通活动用 `kBizCfg = 4`；CPS 系模块历史命名为 `kConfigError = 4`（语义相同，沿用即可，新活动优先用 `kBizCfg`）。

---

## 二、业务级错误码登记表（现有活动，作为新增参考）

> 业务级码定义在各 response 的 `enum Code` 里，**按 response 各自定义**，不要求全局唯一编号；多数从 `101` 递增。新增时参照相近活动、保持项目内一致。
> 命名口径（见 AGENTS.md §3.6）：下表「活动 key」列为**小驼峰**事实源（= module 名）；「cmd」列为**大驼峰**派生形态 `{ActivityKey}{Verb}`（`{ActivityKey}` = 活动key 首字母大写）。

| 活动 key        | cmd（kId）                      | 业务级 `Code`                                                                                                                                                  | 含义                             |
| --------------- | ------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------- |
| `freeGold`      | `FreeGoldDraw`(300102)          | `kNotExist=101` / `kAlreadyDrawn=102`                                                                                                                          | 活动不存在 / 已领取              |
| `freeDiamond`   | `FreeDiamondDraw`(300202)       | `kNoRemain=101`                                                                                                                                                | 今日已领完                       |
| `hourlyBenefit` | `HourlyBenefitDraw`(300302)     | `kAlreadyDrawn=101` / `kNotInTime=102`                                                                                                                         | 今日已领取 / 不在领取时间内      |
| `familyGift`    | `FamilyGiftDraw`(300402)        | `kAlreadyDrawn=101` / `kPreNotDrawn=102`                                                                                                                       | 今日已领取 / 前置奖励未领取      |
| `tomorrowGift`  | `TomorrowGiftSubscribe`(300502) | `kAlreadySubscribed=101`                                                                                                                                       | 已订阅                           |
| `tomorrowGift`  | `TomorrowGiftDraw`(300503)      | `kNotSubscribed=101` / `kAlreadyDrawn=102`                                                                                                                     | 未订阅 / 已领取                  |
| `freeGoldAd`    | `FreeGoldAdAdvance`(300602)     | `kAlreadyFull=101`                                                                                                                                             | 进度已满                         |
| `freeGoldAd`    | `FreeGoldAdDraw`(300603)        | `kAlreadyDrawn=101` / `kProgressNotEnough=102`                                                                                                                 | 已领取 / 进度不足                |
| `dailySignIn`   | `DailySignInDraw`(300702)       | `kInvalidDay=101` / `kAlreadyDrawn=102` / `kSignTypeMismatch=103`                                                                                              | 无效天数 / 已签到 / 签到类型不符 |
| `dailySignIn`   | `DailySignInAddupDraw`(300703)  | `kNotReached=101` / `kAlreadyDrawn=102`                                                                                                                        | 累积天数不足 / 已全部领取        |
| `cps`           | `CpsReward`(300802)             | `kClaimed=5` / `kUnCompleted=6` / `kRewardFailed=7` / `kActivityNotInTime=8` / `kTagGiftDisabled=9` / `kTaskRewardNotClaimed=10` / `kExtraRewardNotMatched=11` | CPS 领奖各类失败                 |

---

## 三、新增活动业务码规则

1. **复用框架级码**：`kSuccess/kParam/kSystem/kInProcessing/kBizCfg` 直接用，不重新编号。
2. **按顺序追加业务码**：在第二节登记表末尾新增本活动一行（或多行），同一 response 内业务码从 `101` 起单调递增、不复用、不改前序。
3. **命名**：`k<Reason>`，PascalCase，语义清晰（`kAlreadyDrawn` / `kNotReached` / `kNotInTime` 等），优先沿用登记表已有语义词，避免同义词泛滥。
4. **回填 hld**：登记完成后，把本活动业务码回填 `hld.md` §4.3。
5. **文案登记**：客户端展示文案（`message`）与排障文案（`serverMessage`）由 `errorCode` 配置维护，未登记则客户端收到空 `message`。

---

## 四、新增登记模板

```
| `{activityKey}` | `{ActivityKey}{Verb}`({kId}) | `k{Reason1}=101` / `k{Reason2}=102` | {含义} |
```

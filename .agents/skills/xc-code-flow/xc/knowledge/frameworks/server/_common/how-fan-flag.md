# 番型全局开关语义

见对照。

## 1. 对照

- 对照：`SetFanFlag` / `fan_flag_` 在 `CountFanPoint` 里是相加还是连乘，`max_mult` 截的是什么；`fan_fan_flag_` 管相容还是相斥。
- 不对照：具体番名、倍数、互斥表怎么填、底分乘 2 的番次方怎么入账。

## 2. 做法

1. `SetFanFlag(0)`：`CountFanPoint` 从 0 起，把每个番的 `GetFanPoint * cnt` 相加。`SetFanFlag(1)`：从 1 起，把每个番的 `GetFanPoint * cnt` 连乘。初始化必须显式调用，禁止依赖缺省。选 0 还是 1 看需求。
   **硬卡**：`1` 是连乘，不是相加，也不是取高。`0` 是相加，不是同维取高。
2. `max_mult > 0` 时，写入 `real_point` 的是这个和或这个积，超过就压成 `max_mult`。返回值仍是截断前的和或积。需求若是先把番压到档位再做 2 的次方，不要用本开关或这次截断冒充，入账处按需求另算。
3. 逐番开关用 `SetFanFanFlag`。`fan_fan_flag_` 为 0 走相容表 `AddFanFanCon`，为 1 走相斥表 `AddFanFanRep`。不要用 `SetFanFlag` 表达互斥。
4. 判番谓词只判成立。点数用 `AddFan` 登记的 `point`，由 `CountFanPoint` 按 flag 合计。

## 3. 符号

- `SetFanFlag` / `GetFanFlag`：`0` 相加，`1` 连乘。≠ `SetFanFanFlag`
- `CountFanPoint(ftcnts, real_point, max_mult)`：按 flag 求和或连乘；`real_point` 承接封顶后的值
- `GetFanPoint`：单个番的点数
- `AddFanFanCon` / `AddFanFanRep`：相容表 / 相斥表

## 4. 反例

1. 注释写相加，调用 `SetFanFlag(1)`。`1` 从 1 开始连乘，点数为 0 的番会把整笔乘成 0。
2. 把 `max_mult` 当成番的上限，先改番再做指数。这里截的是和或积。
3. 用 `AddFanFanRep` 去登记本来要相容的一对，相斥语义反过来。
4. 在判番谓词里乘点数，和 `CountFanPoint` 再算一次。

## 5. RC

`RC-FAN-FLAG`

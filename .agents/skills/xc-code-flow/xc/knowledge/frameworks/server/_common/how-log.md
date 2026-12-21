# 服务端关键节点日志（麻将 / 牌牌通用）

见对照。

## 1. 对照

- 对照：哪些节点必须打日志、每条至少写哪些字段、格式与禁例。
- 不对照：日志系统怎么配、异步落盘；各玩法局号取法差异（见各 profile 同名卡）。

## 2. 做法

1. 决策点三段落盘：输入（座、power、askid 持有座、是否等待方）→ 判定 → 结果。
2. 以下节点必须打印：Init/CreateStep、Step 进入/退出/交环、收包、发包、裁决与优先级、超时/托管/代打、重连快照、拒绝与异常、结算分项。
3. 超时/代打回调，`power`、`askid` 持有座、是否等待方三项缺一不合格；只写「已处理」不合格。
4. 发包必须带消息摘要；收包必须带消息名或 XYID 与 askid。
5. 失败、拒绝、`false`、异常一律 `LOGE` 写原因与关键入参，随后一次 `LOGD` 记录状态收敛。
6. 循环内按批次打一行，禁止逐张刷屏；`IsFanType*` 等谓词禁止逐次打日志。

## 3. 符号

- 局号取法：Logic GetTablePtr()->GetRoundIDStr()；Data GetRoundID()；Context / Step / FanType / Init GetSvrData()->GetRoundID()；Algorithm GetRoundId()（禁止 GetSvrData() / GetRoundID()）。

- `LOGD` / `LOGI` / `LOGE`
- `Algorithm::FormatR(局号, "Class::Method::key=%d", 值)`
- `ShortDebugString()`
- `GetSvrData()->GetRoundID()` / `GetTablePtr()->GetRoundIDStr()` / `GetRoundId()`

## 4. 反例

1. 只在 override 里补 `LOGD` 不改行为。
2. 关键分支只 `return true`，不打状态变化。
3. 超时回调不打 power / askid / 等待方，无法定位卡死。
4. `FormatR` 首参为空或漏局号；Algorithm 里写 `GetSvrData()->GetRoundID()`。
5. 发包不打 `ShortDebugString()`。
6. 头文件（`define.h`、`include_*_com.h`）里写日志。

## 5. RC

`RC-LOG-WRITE`

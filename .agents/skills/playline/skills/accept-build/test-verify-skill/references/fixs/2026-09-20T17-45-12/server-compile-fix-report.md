# server 编译修复报告（module 42272）

- 类型：server_compile（compile-only，不启动服务）
- lane：both
- 轮次上限：20
- stack：xzmj（mock 4105 / logic 9800，env=.env）
- 起始：2026-09-20T17:25:00+08:00

## 前置检查（已全部通过）

- check_server_git：首轮 mah_frame 报 2 个文件修改（`protocol/lml_protocol.pb.cc` / `.pb.h`）；
  `git diff` 无内容差异（core.autocrlf=true 的 CRLF 假象，非真实改动），按 mah_frame
  恢复规则 `git checkout -- .` 还原后复检 pass；mahjong_server pass（main / 落后 0）。
- ensure_localdev_stack：action=reuse，stack=xzmj。
- ensure_cmake_games_dir：matched，UNIFIED_GAMES_DIR=game_scmj。
- sync_logic_host_protocol：fixed，`series_gzmj.cpp` 2 处 `MsgDingQue` -> `MsgLackSuitRec`。

## 轮次 1（编译）

- 命令：`compile_server.py --module-dir run/42272`（无 --up，compile-only）
- 结果：失败，errorCount=25，compile_game.py exit=1
- 日志：`runtime/gates/server/verify/compile-log-2026-09-20T17-28-47.json`（+ compile-raw）
- 报错（去重后 3 类）：
  1. `common_game_context.h:124-133` —— `scmj_protocol::MsgHuan` / `MsgHuanBroadcast` /
     `MsgHuanEnd` / `MsgDingQue` / `MsgDingQueBroadcast` / `MsgDingQueEnd` has not been declared
     （凡 include 该头的 .cpp 均复现）
  2. `common_game_com_changethree.cpp:219/229/231/266` —— `GetIsChangeThreeAllSubmitted()`
     实需 1 参 / `GetChangeThreeCommit(seat, mahs)` 实只接受 1 参
  3. `common_game_com_action.cpp:36` —— `CommonGameServerConfig` 无 `GetIsHouSiZhangBiHu`

## 根因（系统性，非个别编译错误）

- 本轮 land-source 产物（`42272\land-source\server`，已同步到代码根）
  把 `scmj_protocol.proto` 整体替换为 contract 新设计：`MsgScmjConfig` / `MsgChangeThreeRec|C|S` /
  `MsgDingQueRec|C|S` / `FlowRecord` / `MsgFlowRecord` / `MsgSettle` / 新 `MsgRelinkOn*`，
  并删除了 HEAD 里既有的全部旧消息（`MsgHuan*` / `MsgDingQue*` / `MsgHuJiaoZhuanYi` / `MsgHuaPig` /
  `MsgChaJiao` / `MsgShuiTui` / `MsgKongInfo` / `MsgKongItem` / `MsgNoTingInfo` / `MsgMixCard` /
  `MsgGameFlowRecordList` / `MsgFlowRecordList` / `MsgRelinkOnSpecf|SubHu|HuanZhang|PlayEnd` 等）。
- 旧代码仍在编译单元内且未同步迁移（common_game 是 xzmj 目标的 GLOB 源）：
  - `common_game_context.h/.cpp`：旧业务发送口（`SendHuanZhang` / `SendHuanBroadcast` / `SendHuanEnd` /
    `SendSelectQue` / `SendSelectQueEnd` / `SendSelectQueSuitBroadcast` / `SendKongInfo` /
    `SendHuJiaoZhuanYi` / `SendNoTing` / `SendHuaPig` / `SendChaJiao` / `SendTuiShui` /
    `SendFlowRecordList` / `SendGameFlowRecordList` / `SendMixCard`）+ 19 个旧重连口 + 6 个旧 `Fill*`，
    全部引用已删除的旧消息。
  - `common_game/com_game/*.cpp`（`Box*` 共享层）：约 40 处调用上述旧 context 口
    （`SendHuanZhang` / `SendSelectQue` / `SendKongInfo` / `SendMixCard` / `SendHuaPig` /
    `SendChaJiao` / `SendTuiShui` / `SendNoTing` / `SendFlowRecordList` / `SendGameFlowRecordList` /
    `SendSceneOnRelinkHuanZhang|SelectQue|NotTing|HuaPig|ChaJiao|TuiShui|PlayEnd|SubHu|Sub*Kong|TKongTally` /
    `OnMsgHuanZhang` / `OnMsgSelectQue` 解析 `MsgHuan` / `MsgDingQue`）。
  - `common_ai_model/{replay,scenario}/*`：约 100+ 处引用旧消息。
- 另有新代码自身命名不符：`common_game_context.cpp` 新段引用 `scmj_protocol::MsgChangeThreeItem` /
  `MsgDingQueItem` / `MsgFanMult`，新 proto 中分别为 `ChangeThreeItem` / `DingQueItem` / 不存在。
- 实测旧协议引用行合计 **390 行 / 21 个文件**。

## 处置

- 判定为「协议整体换代 + 旧代码未迁移」的结构性缺口，需重跑 land-source 或按新协议整改 common_game 全层，
  不属于可点修的最小编译错误。按 repair-policy「修不动」处理。
- **不做绕过式/防御式假修复**：不向 proto 回灌旧消息（会污染 contract 设计协议、且新旧 `MsgRelinkOn*`
  同名不同字段无法并存），不删除旧业务逻辑（会丢语义，违反项目「完整暴露错误、追根因」原则）。

## 结果

- status = fail；hard_block = false；sticky_failure = true
- 修复轮次：0（仅完成前置检查与根因定位，未改代码）
- 遗留：25 条捕获 error（全量错误面受 buildkit 截断，实际 200+）

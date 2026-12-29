# server 编译修复报告（module 42272）

- 类型：server_compile（compile-only，不启动服务）
- lane：both
- 轮次上限：20
- stack：xzmj（mock 4105 / logic 9800，env=.env）
- 起始：2026-09-20T20:36:06+08:00

## 前置检查（全部通过）

- check_server_git：mah_frame pass（main / 落后 0 / 无文件修改）；mahjong_server pass（main / 落后 0）。
  日志 `git-preflight-2026-09-20T20-49-13.json`
- ensure_localdev_stack：action=reuse，stack=xzmj。
- ensure_cmake_games_dir：matched，UNIFIED_GAMES_DIR=game_scmj。
  日志 `cmake-preflight-2026-09-20T20-49-20.json`
- sync_logic_host_protocol：fixed，共 11 处替换（series_gzmj.cpp MsgLackSuitRec/MsgDingQue
  互纠 + series_scmj.cpp 的 MsgChangeThreeC/DingQueRec/DingQueC::ID ->> _MSGID_ID + MsgDingQue->MsgLackSuitRec）。
  日志 `protocol-sync-2026-09-20T20-49-22.json`

## 轮次 1（编译）

- 命令：`compile_server.py --module-dir run/42272`（无 --up，compile-only）
- 结果：失败，errorCount=31（去重后 3 类），compile_game.py exit=1
- 日志：`compile-log-2026-09-20T20-50-14.json`（+ compile-raw / compile-run-1.log）
- 报错（3 类）：
  1. `game_scmj/common_game/common_game_context.h:124-133` —— `scmj_protocol::MsgHuan` /
     `MsgHuanBroadcast` / `MsgHuanEnd` / `MsgDingQue` / `MsgDingQueBroadcast` / `MsgDingQueEnd`
     `has not been declared`（凡 include 该头的编译单元均复现）
  2. `common_game/com_game/common_game_com_changethree.cpp:219/229/231/266` ——
     `GetIsChangeThreeAllSubmitted()` 实需 1 参 / `GetChangeThreeCommit(seat, mahs)` 实只接受 1 参
  3. `common_game/com_game/common_game_com_action.cpp:36` —— `CommonGameServerConfig` 无 `GetIsHouSiZhangBiHu`

## 根因（与上一轮 2026-09-20T17-45-12 同因，本轮无改善）

- land-source 交付的 `game_scmj/common_game/protocol/scmj_protocol.proto` 已是 contract 新设计
  （`MsgScmjConfig` / `MsgChangeThreeRec|C|S` / `MsgDingQueRec|C|S` / `FlowRecord` / `MsgFlowRecord` /
  `MsgSettle` / `MsgRelinkOn*`），删除了全部旧消息（`MsgHuan*` / `MsgDingQue*` 等）。
- 但 common_game 旧层代码未迁移，仍引用已删除消息：
  - `common_game_context.h` 同时保留旧 `Fill*`/`Send*`/重连口（124-133 等）与新 API（141-181）。
  - `common_game_context.cpp` 90 处、`com_game/*.cpp` 约 40 处旧发送口调用；
    `common_ai_model/replay/*`（logic/parser/verify/registry）约 130 处旧消息引用。
    legacy 方法引用合计 159 处（context 90 + com_game 约 42 + 其余）。
- 交付源确认为坏：`InputDir=2026-09-18-v7\42272\land-source\server\src\game_scmj\common_game\common_game_context.h`
  与代码根同文件同 mtime（2026-09-20 16:18:11，len=10208），sync 只是原样搬运，非 sync 缺失可解。
- 另新代码自身命名不符：`common_game_com_action.cpp:36` `GetIsHouSiZhangBiHu` 应为
  `GetLastFourMustHu`（详设 dd_step_action）；`common_game_com_changethree.cpp` 调用旧 Data 签名。

## 历史修复参考

- 命中 `references/fixs/2026-09-20T17-45-12/server-compile-fix-report.md`：同 module / 同 lane /
  同根因（协议整体换代 + 旧层未迁移），当轮判「修不动」。
- `2026-09-16T17-12-14` 曾编译通过，但当时仅少量命名/字段不符（com_game 命名对齐），
  并非 com_game/context/ai_model 整层协议换代，方案不可平移。

## 处置

- 判定为「协议整体换代 + common_game 旧层未迁移」的结构性缺口，需重跑 land-source 按新协议整改
  common_game（context / com_game / ai_model），不属可点修的最小编译错误。
- 不做绕过式/防御式假修复：不向 proto 回灌旧消息，不删除旧业务逻辑，不注释引用。

## 结果

- status = fail；hard_block = false；sticky_failure = true
- 修复轮次：0（仅完成前置检查与根因定位，未改代码）
- 遗留：31 条捕获 error（buildkit 首个失败目标即中止，实际错误面 300+ 行 / 21 文件）
- 未执行：restart_services / 健康检查 / 端口可达性检查（compile-only，由后续 server 启动 Agent 负责）

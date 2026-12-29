# client 运行时修复记录（module 42272）

- lane: client（runtime：browserlogs 收集 + 运行时修复 + 牌局结束验收）
- client_code_root: `xcodeDev/game-mahjong/client`
- scene: loading-quick
- 运行时修复上限: 2 轮
- 历史参考: `references/fixs/2026-09-20T17-45-12`（同 module 同报错「缺根入口脚本 Game42272.ts」，历史用新增根入口 + asset-db refresh 成功）

## 第 0 轮 前置状态

| 项 | 结果 |
|---|---|
| client-result.json | status=pass，sticky_failure=false（compile-only，preview 未执行） |
| server-compile-result.json | status=fail，sticky_failure=true（common_game 旧层未迁移到新 scmj_protocol，编不过） |
| mock/logic 容器 | xzmj-mock-server-1 / xzmj-logic-host-1 均 Exited (255) 6 小时前 |
| 端口 | 4105 / 9800 无监听 |
| preview_page.json | 陈旧（2026-09-20T09:38，上一轮） |
| 运行时阻塞 | `assets/42272/` 缺根入口脚本 `Game42272.ts` |

## 第 1 轮

### 阻塞 1：client_res_id 预检失败（缺根入口脚本）

- 命令: `py -3 <技能包根>/scripts/test-verify/run_preview_and_auto.py --scene loading-quick --dir <client_code_root>`
- 结果: 预检报「资源包 assets/42272/ 缺入口脚本 Game42272.ts」，退出码 1，preview/browserlogs 未执行
- 根因: land-source 重新部署后 `assets/42272/` 只剩 `base_mahjong/` 与 `script/`，根入口 `Game42272.ts` 缺失；`script/Game42272.ts` 存在且末尾 `(window as any).Game42272 = XueZhanView;`，但 `Game.ts` 只读 `window["Game42272"]`，预检要求根入口存在

### 本轮修改

| 操作 | 文件 |
|---|---|
| 新增根入口 | `assets/42272/Game42272.ts`（`import { XueZhanView } from "./script/Game42272"; export { XueZhanView };`，触发 script 入口侧效应注册 window.Game42272） |
| 资产刷新 | `cocoscli eval --context editor` 调 `asset-db refresh-asset db://assets/42272`，入库 uuid=7fa9568a-6464-4cff-93b9-d09d171ae769 |

参考历史：`references/fixs/2026-09-20T17-45-12/client-runtime-fix-report.md`，采用同方案。

### 重跑 `run_preview_and_auto.py`（完整打一局）

- 预检通过（根入口存在）
- previewscene 成功：`window.cc = object`，预览页 pageId=578D051482F3290164B4BF8D0503D197
- auto_play：无游戏端连接（mock server 未运行），300s 超时，退出码 2
- 无 `[bridge] 游戏端已连接`、无「检测到牌局结束, 退出」、无 `[bridge] 游戏端已断开`
- `run_preview_and_auto.py` 读 auto_play stdout 触发 `UnicodeDecodeError: 'gbk' codec`（Python 3.14，历史已知工具问题，仅吞输出不影响判定）

### 重跑 `run_browserlogs.py`

- 日志: `.cocoscli/logs/browserlogs/browserlogs-2026-09-20T12-58-51.json`，count=10
- 10 条全部为网络错误：`ws://127.0.0.1:4105/` 与 `http://127.0.0.1:4105/lobby/api/auth/login` 连接失败（mock server 未运行）
- 未出现任何 client JS 缺陷（无 Game42272 undefined / 无 GameXueZhan 重复注册 / 无 FguiView 未定义）
- 结论: 无 client 脚本可改项，根因在 server 未启动（属 server lane，本 lane 不动）

## 汇总

- 修复轮次: 1
- 修改文件数: 1（新增 `assets/42272/Game42272.ts`）
- 剩余 browserlogs error: 10（全部 4105 网络不可达，server 未启动）
- game_over: fail（auto_play 退出码 2 超时；无「检测到牌局结束」；无 bridge 断开）
- 结论: **fail**

## 工具问题（记录，未改工具）

- `run_preview_and_auto.py` 读 auto_play 子进程 stdout `UnicodeDecodeError: 'gbk' codec`（Python 3.14，仅吞掉输出，不影响判定）
- `run_browserlogs.py` 的 `count_real_errors()` 读 `message`/`error`/`code` 字段，而 `cocoscli browserlogs` JSON 实际用 `text`/`type` → 10 条 error 被误判为 0 条，打印「[完成] browserlogs 无 error」并退出码 0（假通过，需人工核对 JSON）；本轮靠人工核对判定为 10 条

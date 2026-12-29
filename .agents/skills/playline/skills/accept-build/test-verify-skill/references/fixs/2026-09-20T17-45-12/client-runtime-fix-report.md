# client 运行时修复记录（module 42272）

- lane: client（runtime：browserlogs 收集 + 运行时修复 + 牌局结束验收）
- client_code_root: `xcodeDev/game-mahjong/client`
- scene: loading-quick
- 运行时修复上限: 2 轮
- 历史参考: `references/fixs/2026-09-16T17-12-14`（同 module 同报错「缺入口脚本 Game42272.ts」，当时未修复）

## 第 0 轮 前置状态

| 项 | 结果 |
|---|---|
| client-result.json | status=pass，sticky_failure=false（compile-only，preview 未执行） |
| server-compile-result.json | status=fail，sticky_failure=true（server 编不过，mock/logic 容器 Exited） |
| preview_page.json | 陈旧（2026-09-17），预览页不在 CDP 页面列表 |
| 运行时阻塞 | `assets/42272/` 缺根入口脚本 `Game42272.ts` |

## 第 1 轮

### 阻塞 1：client_res_id 预检失败（缺根入口脚本）

- 命令: `run_preview_and_auto.py --scene loading-quick`
- 结果: 预检报 `资源包 assets/42272/ 缺入口脚本 Game42272.ts`，退出码 1，preview/browserlogs 未执行
- 现状: 入口实现在 `assets/42272/script/Game42272.ts`（`@gf.module({name:"GameXueZhan"})`，末尾 `(window as any).Game42272 = XueZhanView;`）
- 根因: land-source 把入口生成在 `script/` 子目录，与设计参考（`client/assets/42272/Game42272.ts` 游戏入口 XueZhanView）及已知可运行包 `assets/10000/Game10000.ts`（根入口）不一致；`Game.ts:314` 只读 `window["Game42272"]`，run_preview 预检要求根入口存在
- 附加发现: 部署后 `assets/42272/` 根与 `script/` 部分文件缺 `.meta`，Cocos 资产库未导入该入口（`query-asset-info db://assets/42272/script/Game42272.ts` 返回 null）

### 本轮修改

| 操作 | 文件 |
|---|---|
| 新增根入口 | `assets/42272/Game42272.ts`（`import { XueZhanView } from "./script/Game42272"; export { XueZhanView };`，触发 script 入口侧效应注册 window.Game42272） |
| 资产刷新 | `cocoscli eval --context editor` 调 `asset-db refresh-asset db://assets/42272`，入库 uuid=7fa9568a-6464-4cff-93b9-d09d171ae769，生成 `Game42272.ts.meta` / `base_mahjong.meta` |

### 重跑 `run_preview_and_auto.py`（完整打一局）

- 预检通过（根入口存在）
- previewscene 成功：`window.cc = object`，预览页 pageId=2E3B4BF51BF1448B671AF0B8DECF0418
- auto_play：等游戏端连接 → 无游戏进入 → 300s 超时，退出码 2
- 无 `[bridge] 游戏端已连接`、无 `检测到牌局结束, 退出`、无 `[bridge] 游戏端已断开`

### 重跑 `run_browserlogs.py`

- 日志: `.cocoscli/logs/browserlogs/browserlogs-2026-09-20T09-43-55.json`，count=10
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

- `run_preview_and_auto.py` 读取 auto_play 子进程 stdout 时 `UnicodeDecodeError: 'gbk' codec`（Python 3.14，仅吞掉输出，不影响判定）
- `run_browserlogs.py` 的 `count_real_errors()` 读 `message`/`error`/`code` 字段，而 `cocoscli browserlogs` JSON 实际用 `text`/`type` → 10 条 error 被误判为 0 条，打印「[完成] browserlogs 无 error」并退出码 0（假通过，需靠人工核对 JSON 才能发现）

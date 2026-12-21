# client 编译修复记录（module 42272）

- lane: client（compile-only）
- client_code_root: `xcodeDev/game-mahjong/client`
- scene: loading-quick
- 编译上限: 3 轮
- 历史参考: `references/fixs/2026-09-16T16-16-02`（仅 server 编译，无 client 编译历史，按自行分析处理）

## Step 0 编译配置检查

- 文件: `.cocoscli/compile.config.json`
- 读取结果: `includePath = ["assets/42272"]`，与 client_res_id=42272 一致
- 处理: 无需修改，跳过

## 前置校验

| 项 | 结果 |
|---|---|
| profile == game-mahjong | 通过（工程根含 assets/ + settings/） |
| cocoscli 副本 + npm link | 通过（install_cocoscli.py 幂等，跳过 re-link） |
| assets/42272.meta userData.isBundle | 通过（true，check_bundle_meta.py 返回 0，无需 close/open 刷新） |
| cocoscli doctor | 通过（git / node / npm / cdp-cli runtime 必需项 4/4） |
| cocoscli open | 通过（工程已打开，MCP 端口 3001） |
| wait_mcp_ready | 通过（health 0s + 额外 15s 工具注册） |

## 第 1 轮编译

- before_ts: 2026-09-16T16:26:01+08:00
- 命令: `cocoscli compile <dir>`
- 日志: `.cocoscli/logs/compile/compile-log-2026-09-16T08-26-48.json`
- 结果: 1 个真实 error（退出码 0）
- 报错:

| file | line | column | code | message |
|---|---|---|---|---|
| assets/42272/base_mahjong/data/BaseMahGameData.ts | 607 | 49 | TS7030 | Not all code paths return a value. |

### 分析与修改

- `BaseMahGameData.ts` 的 `static isGang(mah, hand)` 在 `count !== 4` 时直接走到函数尾部，缺少 return，触发 `noImplicitReturns` 下的 TS7030。
- 最小修改：在函数尾部补 `return;`（返回类型为 `number[] | undefined`，语义即"非杠返回 undefined"）。
- 修改文件（1 个）: `xcodeDev/game-mahjong/client/assets/42272/base_mahjong/data/BaseMahGameData.ts`（第 612 行插入 `return;`）
- 参考依据：同仓库 `assets/10002/base_mahjong/data/BaseMahGameData.ts` 的同名函数即为此写法。

## 第 1 轮复编（修复后）

- before_ts: 2026-09-16T16:27:17+08:00
- 日志: `.cocoscli/logs/compile/compile-log-2026-09-16T08-27-47.json`
- 结果: `ok=true`，真实 error 0 条 → 编译通过
- 未跑 preview（compile-only 模式，由后续 client 预览 Agent 负责）

## 汇总

- 修复轮次: 1
- 修改文件数: 1
- 遗留 error: 0
- 结论: 编译通过（pass），sticky_failure=false

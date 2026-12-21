# cocoscli Verify Flow (Client Lane)

> 6-test-verify `--lane client` 的详细执行流程。
> 本文件只做 xc-flow 上下文适配；cocoscli 子命令本身的语义以 cocoscli 源仓库文档为准。

## 定位

6-test-verify 的 client lane 走 cocoscli 验证管线，对 client Cocos 工程
做**编译 + 预览 + 运行日志**的自动化验证。与 server lane 的核心差异：

| 维度 | server lane | client lane |
|------|-------------|-------------|
| 校验对象 | server C++ 编译 + docker 运行 | client Cocos 工程已有代码 |
| 改码约束 | **agent 自己最小改**（compile/docker error 修复循环内） | **agent 自己最小改**（compile/browserlogs 修复循环内） |
| 工具 | `compile_server.py`（读 game_id 调 compile_game.py --up）+ `collect_docker_logs.py`（stack 隔离 logs） | `cocoscli` 验证管线 |
| 报告段 | `## server` | `## client` |

> 两个 lane 均不依赖 6 产出，phase 闸门软检查可独立测试。

## 前置条件

1. **profile 能力开关**：`profile.verify.capabilities.cocos_preview` 为 false 时
   client lane 阻断并显式说明（不再用 profile 名称判断）。
2. **client code_root 存在**：取 `profile.verify.client_project_root`（runner 经
   `verify_plan.json` 注入），目录须同时含 `assets/` 与
   `settings/`（Cocos 3.x 工程根标志）。缺失 → 阻断，提示先补 profile 配置。
3. **cocoscli 可用**：副本位于 `client/cocos_tools/cocoscli`，
   由 `install_cocoscli.py` 检查产物完整性 + `npm link` 让全局命令可用。
   副本需事先到位（6-test-verify 不负责初始化）。
   client lane Step 3b.0 自动调
   `py -3 <技能包根>/xc/tools/test-verify/install_cocoscli.py`
   （幂等：已 link 跳过，未 link 则检查副本完整后 `npm link`；副本不完整 →
   直接阻断，不猜测获取路径）。手动操作：
   `py -3 <技能包根>/xc/tools/test-verify/install_cocoscli.py --force`（重 link）/
   `--check`（只检测）。
4. **scene 参数**：`--scene` 缺省 `loading-quick`（对应
   `assets/loading/scene/loading-quick.scene`，不带 `.scene` 后缀）；可覆盖。
5. **client_res_id 入口脚本**（Step 4 预检，自动）：`run_preview_and_auto.py`
   读 `change.yaml` 的 `client_res_id` 后立即校验
   `<dir>/assets/<client_res_id>/Game<client_res_id>.ts` 是否存在。不存在
   则阻断（退出码 1），不进预览。原因：进桌时 `Game.ts:314` 的
   `startGameLogic` 会 `loadBundle(id)` 成功（目录存在）但
   `window["Game<id>"]` 为 `undefined`，`getImpl(undefined)` 读 `.name`
   必崩 `TypeError: Cannot read properties of undefined`。正确值如
   `10000`（`assets/10000/Game10000.ts` → `XzmjView`）；`10001`/`10002`
   只有 `base_mahjong/` 共享组件，无入口脚本，不可用。
6. **client_res_id bundle meta**（Step 2b 前置校验 + Step 4 预检，自动）：
   `check_bundle_meta.py` 检查 `assets/<client_res_id>.meta` 的
   `userData.isBundle` 是否为 `true`。缺失则 `assetManager.loadBundle(id)`
   找不到注册的 bundle，进桌必崩。`--fix` 自动写入 `isBundle: true`，
   修复后需 `cocoscli close → open → wait_mcp_ready` 刷新编辑器。
   `run_preview_and_auto.py` Step 0a2 也做只读检查（最后一道防线）。

## 验证管线

```text
Step 0 编译配置检查 → fix_missing_quote → doctor → open → compile ⇄ 修复(≤3轮) → previewscene → browserlogs ⇄ 修复(≤2轮) → 测试牌局结束 → 汇总
```

每步结果可见可控；agent 看每步输出决定下一步。**禁止**直接跑
`cocoscli verify`（内置编排会二次 spawn opencode，与本 skill 套娃冲突）。

> 下文命令示例中 `<dir>` = `profile.verify.client_project_root`（runner 经
> `verify_plan.json` 注入，`--dir` 仅诊断覆盖），`<scene>` = `loading-quick`
> （对应 `assets/loading/scene/loading-quick.scene`）；由 6-test-verify 传入，
> agent 不用手动指定。
>
> 每步记录开始/结束时间戳，报告里汇总为耗时表（见"与 6-test-verify 报告
> 对接"）。previewscene+auto_play 耗时从 `run_preview_and_auto.py` 的
> `[耗时]` 输出读取。

### Step 0 — 编译配置检查（compile 前必跑）

读取 `<dir>/.cocoscli/compile.config.json`，检查 `includePath` 字段。

```bash
# Agent 直接读 JSON + 改写，无独立脚本
```

- `includePath` 应只含一个元素 `"assets/{client_res_id}"`（当前模块的 client_res_id）
- 若 `includePath` 含其他路径（如 `assets/10000`），改为 `["assets/{client_res_id}"]` 并保存
- 若文件不存在或 `includePath` 已正确，跳过

**问题背景**：切换模块时 `compile.config.json` 的 `includePath` 仍指向上一个模块的
`assets/10000`，导致 cocoscli compile 编译错误的目标 bundle，产生大量误报。

### Step 0b — 修复 import 闭合引号（compile 前必跑）

```bash
py -3 <技能包根>/xc/tools/test-verify/fix_missing_quote.py --root <dir>/assets/<client_res_id> --apply
```

- 修复 `from "...common_game/...;` 缺闭引号 → `from "...common_game/...";`
- 防止 browser preview 报 `Module "common_game/..." not found`
- 无匹配则跳过（不产生 false positive）

**问题背景**：4-code 迁移脚本吞掉了 import 语句结尾的引号，
导致 browser preview 无法解析 `common_game/` 模块引用。

### Step 1 — doctor（依赖体检）

```bash
cocoscli doctor
```

- 必需项（git / node / npm / cdp-cli runtime）全过 → 进 Step 2。
- 有必需项缺失 → 退出码非 0，提示用户跑 `npm run setup`，本 lane 中止。

### Step 2 — attach（优先复用已打开的编辑器）

```bash
py -3 <技能包根>/xc/tools/test-verify/ensure_editor.py --dir <dir> [--no-open]
```

- **attach 优先**：先探 `~/.cocoscli/projects.json` 里该工程注册的 MCP 端口，
  `/health` 已 `ready=true` 就直接复用，**不杀进程、不重启**。
- 未就绪默认最多等 120s；`--no-open` 时只等不拉起，适合用户自己已开编辑器的场景。
- 仅当未注册/未就绪且未传 `--no-open` 时，才 `cocoscli open <dir>` 一次。
- **禁止**为了让状态干净而 `cocoscli close` 后重启；启动一次约 2–5 分钟。
- 路径必须用 `cocoscli list` 里的**真实路径**（勿用 junction 路径），否则会
  出现 SystemJS `__unresolved_*` / scene 就绪超时。

### Step 2b — wait_mcp_ready（等待 CocosMCP 工具就绪，**open 之后必跑**）

```bash
py -3 <技能包根>/xc/tools/test-verify/wait_mcp_ready.py --dir <dir>
```

- 轮询 `http://127.0.0.1:<port>/health` 直到可访问（最多 90s，每 3s 一次）。
- health 可访问后额外等 15s 让 CocosMCP 工具（如 `run_script_diagnostics`）
  注册完成。
- **open 之后必跑**：即使编辑器"已开跳过启动"，MCP health 可访问 ≠
  `run_script_diagnostics` 工具已注册。不跑这步直接 compile 会第 4 条失败。
- **close+open 恢复时也必跑**：close 后 MCP server 断了，open 后要重新等。
- 超时 → 阻断，提示确认 CocosCreator 已打开。
- `--timeout` / `--extra-wait` 可覆盖默认值。

### Step 3 — compile（编译检查 + 修复循环，最多 3 轮）

```bash
cocoscli compile <dir>
```

命令内部做四条链路前置检查：①CocosMCP 已装 ②CocosMCP 已 build
③MCP HTTP server 可访问 ④`run_script_diagnostics` 工具可用。任一失败给
出具体修复提示并 exit 1，agent 按提示处理（未装则 `cocoscli init`，未 build
则进扩展目录 `npm install + npm run build`）。

**第 4 条失败（run_script_diagnostics 不可用）的恢复流程**（最多重试 2 次）：

```text
round = 0
while (第 4 条失败 且 round < 2):
    round++
    py -3 <技能包根>/xc/tools/test-verify/ensure_editor.py --dir <dir> --no-open
    # 未就绪时提示用户保持/打开编辑器；禁止 close 后重启
    重试 cocoscli compile <dir>
```

> close+open+wait_mcp_ready+重试 是固定恢复路径，**不要跳过 wait_mcp_ready
> 直接重试 compile**（MCP health 可访问 ≠ 工具已注册）。

通过后做编译检查，结果：
- 无 error → 进 Step 4。
- 有 error → 打印 error 列表 + 写 `<dir>/.cocoscli/logs/compile/compile-log-{ts}.json`。

#### 修复子循环

```text
round = 0
while (有 error 且 round < 3):
    round++
    before_ts = 当前时间戳
    重跑 cocoscli compile <dir>
    只读 mtime >= before_ts 的 .cocoscli/logs/compile/compile-log-*.json
    （每条含 file/line/column/code/message/snippet）
    agent 按最小修改原则改这些脚本（只动报错处，不改无关代码）
```

退出条件：无 error（成功，记录"经 N 轮修复"）/ 修不动（停止）/ 达 3 轮上限
（记录剩余 error，继续 Step 4 收集诊断信息）。

> **sticky failure**：compile 达 3 轮上限仍有 error →
> `compile_status = FAIL`（sticky）。后续步骤（preview/browserlogs/game_over）
> 即使全 PASS，client lane_result 仍锁定为 FAIL。
> 除非重新跑 compile 并确认通过，否则 lane_result 永远 FAIL。
> 这允许 Agent 继续收集诊断信息，但不会误判验收通过。

### Step 4 — previewscene + 自动打一局（预览 + 自动对局，5 分钟超时）

封装脚本完成"配置 preview.config.json + 预览 + 自动打一局"全流程：

```bash
py -3 <技能包根>/xc/tools/test-verify/run_preview_and_auto.py --scene <scene> --dir <dir> [--timeout <秒>] [--auto-script xtemp]
```

> `--auto-script default`(缺省)=auto_play_once.py(写死按钮名);
> `--auto-script xtemp`=auto_play_generated.py(配置驱动,需先跑
> `py -3 <技能包根>/xc/tools/poco/gen_poco_script.py --game-id <id>` 生成)。
> 换三张/定缺 UI 改为动态生成后用 `xtemp` 适配新按钮名。

封装脚本内部：
0. **读 change.yaml 配置 preview.config.json**：读 `game_info.client_res_id` +
   `game_info.game_id`，写 `<dir>/.cocoscli/preview.config.json`（`default` +
   `scenes.loading` 都用 `ui=<client_res_id>&gameid=<game_id>`），让
   previewscene 打开正确目标 URL。
   **0a. 预检 client_res_id 入口脚本**：校验
   `assets/<client_res_id>/Game<client_res_id>.ts` 是否存在；不存在则阻断
   （退出码 1），不写配置、不启动 auto_play、不预览，避免浪费 5 分钟
   超时在必崩的 TypeError 上。
1. 后台启动 `auto_play_once.py`（中转 5003/5004 + 自动打牌，见
   `xc/tools/poco/`）。
2. `cocoscli previewscene <scene> <dir>` 打开浏览器预览：
   - scene_management get_list 确认场景存在 → scene_management open 切场景
   - server_information 取动态 previewUrl → cdp-cli 在 CDP Chrome 打开预览
   - `eval typeof(window.cc)` 验证引擎就绪
   - 游戏端 Poco.ts 连 `ws://localhost:5004` → auto_play_once.py 检测到连接
   - CDP Chrome 不可达时自动启动（端口 9223，独立 user-data-dir）
3. auto_play_once.py：等发牌（手牌非空）→ 自动打牌（能胡就胡 / 轮到出牌
   随机打 / 其他默认过）→ 一局结束（isGameOver）退出。
4. 等 auto_play_once.py 退出（从启动起 5 分钟超时；超时杀进程）。

返回码：
- `0`：一局正常结束，进 Step 5 browserlogs。
- 非 0：cocoscli previewscene 失败或 auto_play_once.py 异常。
- `2`：超时（5 分钟），auto_play_once.py 被杀，**停止整个 6-test-verify 流程**。
- `3`：卡死（auto_play 自退 result=stuck），**不阻断**，继续后续运行时诊断。

> 超时即停止：不进 browserlogs，不写 phase，退出码 2。
> 失败排查：场景名拼错（previewscene 会列出可用场景）；引擎未就绪且控制台
> 刷 `cce:/internal` CORS 错 → `temp/programming` 编译产物损坏，关编辑器删
> `temp/programming` 重开重编译。

### Step 5 — browserlogs（读浏览器日志 + 修复循环，最多 2 轮）

**用 `run_browserlogs.py` 包装脚本，不要直接调 `cocoscli browserlogs`。**

```bash
py -3 <技能包根>/xc/tools/test-verify/run_browserlogs.py --dir <dir> [--type error] [--all] [--timeout 120]
```

> **为什么不直接调 `cocoscli browserlogs`**：previewscene 打开浏览器预览并记录
> pageId，auto_play 打完一局后，如果在这两步之间目标浏览器被关闭（CDP Chrome
> 崩溃/用户手关/进程被杀），直接调 `cocoscli browserlogs` 会：
> 1. 检测 Chrome 不可达 → 自动重启 Chrome（但新 Chrome 是空白页，旧预览页已
>    丢失）→ 用旧 pageId 查 → "Page not found" 假通过（exit 0 但 0 条真实日志）
> 2. 某些场景下 cdp-cli 等待已不存在的页面响应 → 流程卡死
>
> `run_browserlogs.py` 三层防护：
> - **A. 预检预览页存活**：读 `preview_page.json` 的 pageId，用 cdp-cli tabs 查
>   当前页面列表，pageId 不在 → 直接报 FAIL"预览页丢失"（0.5s），不调 browserlogs
> - **B. 超时兜底**：browserlogs 调用加 subprocess timeout（默认 120s），卡死时
>   杀进程报 FAIL
> - **C. 结果校验**：browserlogs 返回后检测输出/JSON 含 "Page not found" /
>   "LIST_CONSOLE_FAILED" → 判 FAIL（不当"通过"）

包装脚本内部调 `cocoscli browserlogs <dir> --type error --all`，结果写
`<dir>/.cocoscli/logs/browserlogs/browserlogs-{ts}.json`。

#### 修复子循环

```text
round = 0
while (有 error 且 round < 2):
    round++
    before_ts = 当前时间戳
    读 mtime >= before_ts 的 .cocoscli/logs/browserlogs/browserlogs-*.json
    （分析每条 error 的堆栈/来源脚本）
    agent 按最小修改原则改对应脚本
    重跑 py -3 <技能包根>/xc/tools/test-verify/run_preview_and_auto.py --scene <scene> --dir <dir>
    （完整重新打一局，让改动生效并产生新的 game_over 证据）
    重跑 py -3 <技能包根>/xc/tools/test-verify/run_browserlogs.py --dir <dir>
```

> 修复后必须重新跑 `run_preview_and_auto.py`（完整打一局），
> 而不是只跑 `previewscene`。原因：改过代码后旧的 game_over
> 证据已过期，需要用新代码重新验证一局完整结束。

退出条件：无 error（成功）/ 修不动 / 达 2 轮上限（记录剩余 error，继续汇总）。

### Step 6 — 测试牌局结束（确认一局正常结束 + 可结算）

`auto_play_once.py` 在 Step 4 已等一局结束并退出（exit 0）。本步为独立
验收点，复用 Step 4 的 `run_preview_and_auto.py` 输出，无需新脚本：

- `auto_play_once.py` 退出码 0（非 0 / 超时返回 2 → Step 4 已停止流程）
- 日志含「检测到牌局结束, 退出」
- 游戏端正常断开（`[bridge] 游戏端已断开`）

主 Agent 从 Step 4 的 `run_preview_and_auto.py` 输出整理上述三项作为本步
sign-off，结果记录进 `runtime/gates/client/verify/game_over.log`。

- 三项全中 → pass，进汇总。
- 任一缺失/异常 → fail，记录原因，进汇总。Step 6 FAIL →
  client lane FAIL → both lane FAIL → 禁止写 phase=verified。
  Step 6 是独立验收点，不由 Step 4 的 exit 0 替它背书。

## 与 6-test-verify 报告对接

完整报告模板见 `SKILL.md` Step 3 Report（含 Summary / Test Scope / Findings /
Performance Results / Recommendations / Sign-off）。client lane 验证管线结果填入
报告的 `## client` 段：

```markdown
## client
- profile: game-mahjong
- dir: <code_root>
- scene: <scene>
- doctor: [通过] / [失败] <缺失项>
- compile: 无 error / 经 N 轮修复 / 仍有 N 个 error（见下表）
- previewscene: <previewUrl> + window.cc=<typeof> / [失败] <原因>
- browserlogs: 无 error / 经 N 轮修复 / 仍有 N 个 error（见下表）
- 测试牌局结束: auto_play 退出码 0 + 检测到牌局结束 + 游戏端正常断开 / [失败] <原因>
- 结论: 通过 / 部分通过 / 失败

### 耗时
| 步骤 | 耗时(秒) |
|---|---|
| doctor | <N> |
| open | <N> |
| compile | <N> |
| previewscene + auto_play | <N> |
| browserlogs | <N> |
| 测试牌局结束 | <N> |
| **总耗时** | **<N>** |

> 主 Agent 每步用 `Measure-Command` 或记录时间戳；previewscene+auto_play
> 耗时从 `run_preview_and_auto.py` 的 `[耗时]` 输出读取。

### compile 错误（去重后，相同 file+line+code 只列一次）
| file | line | column | code | message |
|---|---|---|---|---|
| <相对路径> | <行> | <列> | <TSxxxx> | <消息> |

> 无 error 时标"无"。来源：`.cocoscli/logs/compile/compile-log-*.json`。
> 去重规则：相同 file+line+code 视为重复，只列一次。

### browserlogs 错误（去重后，相同 message 只列一次）
| 来源 | message |
|---|---|
| <脚本/函数> | <错误消息> |

> 无 error 时标"无"。来源：`.cocoscli/logs/browserlogs/browserlogs-*.json`。
> 去重规则：相同 message 视为重复，只列一次。
```

## 常见问题

| 现象 | 处理 |
|------|------|
| cocoscli 未安装 / `cocoscli` 命令找不到 | 跑 `py -3 <技能包根>/xc/tools/test-verify/install_cocoscli.py`（幂等 `npm link` 让全局命令可用） |
| cocoscli 副本缺 `dist` / `deps` 产物 | 副本未正确初始化。6-test-verify 不负责副本获取，需先确保 `client/cocos_tools/cocoscli` 产物完整（dist + deps + node_modules）再重跑 |
| cocoscli 装坏了想重 link | `py -3 <技能包根>/xc/tools/test-verify/install_cocoscli.py --force` |
| compile 提示"CocosMCP 未安装" | 先跑 `cocoscli init` 装扩展 |
| compile 提示"CocosMCP 未 build" | 进 `extensions/CocosMCP` 跑 `npm install + npm run build` |
| compile 提示"MCP HTTP server 不可访问" | 编辑器没开或扩展没加载，先 `cocoscli open`，等扩展加载（首次开要等几十秒） |
| compile 提示"run_script_diagnostics 工具不可用" | **close → open → wait_mcp_ready → 重试 compile**（最多 2 次）；MCP health 可访问 ≠ 工具已注册，**不要跳过 wait_mcp_ready**；详见 Step 3 恢复流程 |
| previewscene 提示"场景不存在" | 命令会列出可用场景名，按列表纠正 `--scene` 参数（不带 `.scene` 后缀） |
| previewscene 引擎未就绪 + cce CORS 错 | `temp/programming` 编译产物损坏。关编辑器 → 删 `temp/programming` → 重开重编译 |
| browserlogs 提示"未找到预览页面" | CDP Chrome 里还没预览页，先跑 `cocoscli previewscene <scene>` |
| 修复后 error 没减少 | 确认改动已保存；编译产物缓存可删 `temp/programming` 强制重编；preview 改动后需重跑 previewscene |
| CDP Chrome 没起来 | previewscene/browserlogs 会自动启动；失败提示"找不到 Chrome"，确认 Chrome 已装 |

## 约束

- **最小修改**：改脚本时只动报错处，不顺手重构，避免引入新 error。
- **修复轮数兜底**：编译最多 3 轮，日志最多 2 轮，避免死循环。
- **previewscene 必须先于 browserlogs**：browserlogs 依赖 CDP Chrome 里
  已有预览页。
- **MCP 端口动态读**：从工程 `settings/mcp-server.json` 读，默认 3001，多
  工程时可能 3002；子命令内部已处理，agent 不用关心。
- **CDP Chrome**：端口 9223、独立 user-data-dir
  （`{tmpdir}/cocoscli-chrome-cdp`），与用户日常浏览器隔离。
- **不改 6 的 server 产物**：client lane 改码只动 client Cocos 工程内脚
  本，禁止回写 `runtime/tasks/server/` / `implement_report.md` /
  `task_server.md` 等 server 产物。
- **cocoscli 副本**：位于
  `client/cocos_tools/cocoscli`，由 `install_cocoscli.py` 检查产物
  完整性 + `npm link` 让全局命令可用；副本不完整直接阻断，
  不负责副本初始化。

## 引用说明

本流程基于 cocoscli 子命令实现，设计来源为 cocoscli 源仓库文档（外部仓库，不在 xc-flow 内）。

cocoscli 源码位置（外部仓库，不在 xc-flow 内）：

- `src/commands/doctor.ts` / `open.ts` / `compile.ts` /
  `preview-scene.ts` / `browser-logs.ts`
- 共用工具：`src/utils/verify.ts` / `compile-log.ts` / `dep-check.ts` /
  `cdp-cli.ts`

xc-flow 内的副本（`client/cocos_tools/cocoscli`）需事先到位，
`install_cocoscli.py` 只检查产物完整性 + `npm link`，不负责初始化。

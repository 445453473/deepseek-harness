# Server Verify Flow

6-test-verify server lane 的详细流程。SKILL.md 只保留决策点，本文放完整流程。

## 核心闭环

```text
server lane:
  1) 记录 start_ts（ISO 格式，供 Step 2c docker 日志 --since 用）
  2) 读 xc_spce_info.json 的 game_info.game_id + game_info.logic_game
  3) localDev stack 登记（Step 2a.0，调 ensure_localdev_stack.py）
     → game_name = logic_game + "_server"
     → 查 GAME_NAME_STACK（_common.py），不在则登记新独立 stack
       （改 STACKS + GAME_NAME_STACK + 写 .env.<stack>.example + .gitignore；
        端口取下一空闲对，ui 取 client_res_id）
     → 不调 compile_game.py --up（编译留给下一步）
  4) compile_server.py --up → subprocess 调 compile_game.py <game_id> --up
     → 按 gameid 解析 stack（此时 GAME_NAME_STACK 已有映射，不会 fallback 到 xzmj）
     → 写对应 .env → docker compose --env-file <env> -p <stack> build logic-host
     → 导出 .so 到 so/compiled/<gameid>/ + 更新 so.yaml
     → build mock-server + up -d --force-recreate logic-host + mock-server
     → 捕获输出，解析 gcc/cmake error → compile-log-*.json
  5) [client 跑完后] collect_docker_logs.py --since <start_ts>
     → 读 game_id → 扫 .env 找匹配 stack
     → docker compose --env-file <env> -p <stack> logs → docker-analysis-*.json
  6) 写 report_meta.json → generate_report_md.py + generate_report_html.py
  7) 全 PASS → phase=verified
```

## Step 2a.0 — localDev stack 登记

代码以前置阶段已经生成。本阶段不检查 git 分支，不检查工作区是否有改动，不 checkout、不 pull、不丢弃本地修改，直接登记 stack 并编译。

调 `ensure_localdev_stack.py`：

```bash
py -3 <技能包根>/xc/tools/test-verify/ensure_localdev_stack.py \
  --game-id <id> --game-name <logic_game>_server --client-res-id <ui> [--series <series>]
```

脚本读 `_common.py` 的 `GAME_NAME_STACK`：
- **reuse**：`game_name` 在 → 不改文件，输出 `action=reuse`
- **created**：不在 → 六步事务（Recover/Prepare/Validate/Stage/Backup/Commit）改 `STACKS` + `GAME_NAME_STACK` + 写 `.env.<stack>.example` + `.gitignore`

### 端口分配规则

取 `STACKS` 里当前最大一对的下一对（容器内端口仍是 4105/9700，只改主机映射）。
当前 max `4108/9703` → 下一对 `4109/9704`。

### 占位符

| 占位符 | 说明 |
| --- | --- |
| `<stack>` | compose 项目名 + `--stack` 键（ascii），如 `newmj` |
| `<label>` | 日志短名，可用中文，如 `新玩法` |
| `<game_name>` | 玩法目录名，= `logic_game + "_server"` |
| `<gameid>` | = `game_info.game_id` |
| `<series>` | = `game_info.logic_series`；缺则空 |
| `<ui>` | = `game_info.client_res_id` |
| `<mock_port>` / `<logic_port>` | 下一空闲端口对，取 `max+1` |
| `<env_file>` | `.env.<stack>`（血战例外：`.env`） |

### _common.py STACKS 条目

```python
"<stack>": {
    "label": "<label>",
    "project": "<stack>",
    "env_file": ".env.<stack>",
    "mock_port": <mock_port>,
    "logic_port": <logic_port>,
    "ui": "<ui>",
},
```

`GAME_NAME_STACK` 条目：

```python
"<game_name>": "<stack>",
```

### game.env.<stack>.example

```text
GAME_ID=<gameid>
GAME_NAME=<game_name>
GAME_SERIES=<series>
GAME_TARGET=<game_name>_<gameid>_debug_Logic
APP_ID=<gameid>
ROOM_ID=<gameid>
MOCK_PUBLISH_PORT=<mock_port>
LOGIC_HOST_PUBLISH_PORT=<logic_port>
COMPOSE_PROJECT_NAME=<stack>
SCENARIO_MODE=0
```

### 不要改

- `docker-compose.yml` 的 services（已插值 `MOCK_PUBLISH_PORT` / `LOGIC_HOST_PUBLISH_PORT` / `GAME_*`）
- 其它 stack 的 `.env` / `.env.xlmj` / `.env.simple`
- Logic C++ / Cocos 源码

### 阻断条件

- `xc_spce_info.json` 无 `logic_game` 字段 → 阻断，提示 0-init-env 补字段
- `game_name` 一对多 → 脚本提示询问（禁止猜测）

## Step 2a.0b — CMake 预检

stack 登记后、编译前，调 `ensure_cmake_games_dir.py` 检查 `CMakeLists.txt` 的
`UNIFIED_GAMES_DIR` 是否指向当前 `logic_series` 对应的游戏目录。

```bash
py -3 <技能包根>/xc/tools/test-verify/ensure_cmake_games_dir.py \
  --module-dir xtemp/<module>
```

脚本从 `xc_spce_info.json` 读 `logic_series`，推断 `game_<series>`（如 `scmj` →
`本系列目录`），检查 `CMakeLists.txt` 第 10 行 `UNIFIED_GAMES_DIR` 是否匹配。
不匹配则自动修复为 `${UNIFIED_SHARED_SRC_DIR}/game_<series>`。

| 退出码 | 含义 | 处理 |
| --- | --- | --- |
| 0 | matched（已匹配）或 fixed（已修复） | 继续编译 |
| 1 | error（文件缺失 / 目录不存在） | hard_block=true，跳到 Report |

预检日志写 `<module>/runtime/gates/server/verify/cmake-preflight-*.json`。

**问题背景**：`UNIFIED_GAMES_DIR` 硬编码系列目录（如 `本系列目录`）。切换系列时
若不修改，CMake 扫描不到游戏目录，报 `No games registered` 致命错误（exit code 1
但 `errorCount=0`，旧逻辑误判为"通过"）。

## Step 2a.0c — logic-host 协议命名同步

CMake 预检后、编译前，调 `sync_logic_host_protocol.py` 检查 logic-host 源码是否
引用了与 本系列目录 协议定义不配对的旧命名，自动替换。

```bash
py -3 <技能包根>/xc/tools/test-verify/sync_logic_host_protocol.py \
  --module-dir xtemp/<module>
```

脚本扫描 `logic-host/CMakeLists.txt` + `src/*.cpp` + `src/*.h`，按已知映射表
自动替换旧协议命名。`--check` 只检查不修改。

| 退出码 | 含义 | 处理 |
| --- | --- | --- |
| 0 | synced（已同步）或 fixed（已修复） | 继续编译 |
| 1 | error（目录不存在等） | hard_block=true，跳到 Report |

预检日志写 `<module>/runtime/gates/server/verify/protocol-sync-*.json`。

**问题背景**：本系列目录 的 `scmj_protocol.proto` 更新协议命名和消息拆分后，
logic-host 的 `host_table.cpp` / `series_<series>.cpp` 可能仍引用旧命名
（如 `SCMJ_HUAN` → `SCMJ_EXCHANGE_REC`、`MsgHuan` → `MsgExchangeRec`），
导致编译失败。每次发现新的不配对问题，在脚本的 `PROTOCOL_RENAMES` 追加条目。

## Step 2a.1 — 编译检查

```bash
py -3 <技能包根>/xc/tools/test-verify/compile_server.py \
  --module-dir xtemp/<module>
```

### version 文件兜底机制

`game_id` 不在 `compile_game.py` 注册表时（业务 id 无对应 `version/<id>.cpp`），
先扫描 `服务端 src` 下所有 `series/game_name/version/` 目录，收集所有
含 .cpp 但无 `{game_id}.cpp` 的候选目录。按候选数量判定：

| 候选数 | 处理 |
| --- | --- |
| 0 个 | hard_block（无候选，禁止猜测） |
| 1 个 | 自动创建：复制其 .cpp 为 `{game_id}.cpp` 并改 `kGameLogicVersion` 的 gameid |
| >1 个 | hard_block（多候选，禁止猜测，`fallback_detail` 含 candidates 列表供用户选择） |

兜底成功后重新检查注册表，通过则继续编译。兜底失败或仍未注册 → 写
`compile-log-*.json` 标 `failure_type="config_error"`，**退出码 3（硬阻断）**，
主 Agent 跳到 Step 3（报告，写 `summary.hard_block=true` + `hard_block_reason`）
+ Step 4（phase 由 Gate Policy 决定：full_gate→verify_failed，非 full_gate→不变），
**只跳过后续验证步骤（Step 2b client + Step 2c docker logs），永远不跳
Report / Phase / profiler finalize**。

### 编译修复循环

在注册表 → 继续 `docker compose build logic-host`，解析 gcc/cmake error，
生成 `runtime/gates/server/verify/compile-log-*.json` + `compile-raw-*.log`。

有 error → 进入修复循环（最多 20 轮）：
1. agent 记录 `before_ts`
2. 只读 `mtime >= before_ts` 的 `compile-log-*.json`
3. 检查 error 文件路径是否含 `框架层`：
   - 含 `框架层`（三方库保护）:
     → 禁止修改框架层文件，不检查、不丢弃本地修改
     → `hard_block=true`，
       `hard_block_reason="框架层 三方库 error 无法修复（禁止修改三方库文件）"`，
       中断整个修复循环
   - 不含 `框架层`（正常修复）:
     → 按最小修改原则改 C++ 源码（只动报错处，不顺手重构）
4. 重跑 `compile_server.py`

无 error（成功）/ 修不动 / 达 20 轮上限 → 记录剩余 error，继续后续步骤。

## Step 2c.0 — Docker 日志获取

```bash
py -3 <技能包根>/xc/tools/test-verify/collect_docker_logs.py \
  --module-dir xtemp/<module> --since <start_ts>
```

获取 logic-host + mock-server 从 `start_ts` 到现在的日志，解析 error 并按
`error_type` 分类（code/config/infra），去重，生成
`runtime/gates/server/verify/docker-logs-*.log` + `docker-analysis-*.json`。

## Step 2c.1 — Docker Runtime Repair

agent 记录 `before_ts`，只读 `mtime >= before_ts` 的 `docker-analysis-*.json`，
按 error 类型分流：

| error_type | 处理 |
| --- | --- |
| `code_error`（源码引用/运行时 error） | agent 最小改 server C++ → `restart_services.py --stack <stack>` → 重跑 Step 2c.0，最多 2 轮 |
| `config_error`（.env / so.yaml / stack 映射错） | **Hard Block**：停止后续验证步骤，进 Report，写 `hard_block=true` + `hard_block_reason`（phase 由 Gate Policy 决定，不在此写） |
| `infra_error`（容器未起 / 端口冲突 / Docker Desktop 未开） | FAIL，不改码，进 Report 提示 |

修复后必须重跑 collect（与 client "修复后重新打一局"一致），否则 runtime evidence
是旧代码产生的。

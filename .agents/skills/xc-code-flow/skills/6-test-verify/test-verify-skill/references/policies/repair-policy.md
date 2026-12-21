# Repair Policy

6-test-verify 的修复循环策略。server lane 和 client lane 修复逻辑一致：agent 自己最小改，只动报错处，不顺手重构。

## 修复循环总则

| 维度 | server 编译 | server docker | client 编译 | client browserlogs |
| --- | --- | --- | --- | --- |
| 最大轮数 | 20 | 2 | 3 | 2 |
| 读日志 | `compile-log-*.json` | `docker-analysis-*.json` | `compile-log-*.json` | `browserlogs-*.json` |
| 时间过滤 | `mtime >= before_ts` | `mtime >= before_ts` | `mtime >= before_ts` | `mtime >= before_ts` |
| 改码对象 | server C++ 源码 | server C++ 源码 | client Cocos 工程脚本 | client Cocos 工程脚本 |
| 重跑命令 | `compile_server.py` | `restart_services.py --stack` → `collect_docker_logs.py` | `cocoscli compile` | `run_preview_and_auto.py` → `run_browserlogs.py` |
| fix-report | `server-compile-fix-report.md` | `server-runtime-fix-report.md` | `client-compile-fix-report.md` | `client-runtime-fix-report.md` |
| 历史参考 | `xtemp/<module>/6-test-verify/runtime/fixs/*/server-compile-fix-report.md` | `xtemp/<module>/6-test-verify/runtime/fixs/*/server-runtime-fix-report.md` | `xtemp/<module>/6-test-verify/runtime/fixs/*/client-compile-fix-report.md` | `xtemp/<module>/6-test-verify/runtime/fixs/*/client-runtime-fix-report.md` |

## before_ts 机制

每轮修复开始时记录 `before_ts`（ISO 格式），只读 `mtime >= before_ts` 的
产物 JSON，避免读到上一轮的旧 error。这是修复循环的防回退核心。

## 最小修改原则

- 改码只动报错处（如缺分号补分号、缺 import 补 import）
- 不顺手重构（不改函数签名、不重命名变量、不调整结构）
- 不加防御性代码（不写 null 检查 / try-catch 吞错）
- 修复后必须重跑完整流程（server docker 修复后重跑 collect；client browserlogs
  修复后重新打一局），否则 evidence 是旧代码产生的

## 框架层 三方库保护规则

`服务端工程/框架层` 是三方框架库，**禁止修改其文件**。验收阶段不检查 git
分支，也不检查、不丢弃本地修改。修复循环中如 error 涉及 框架层 路径下文件：

1. 不跑 git status / checkout / pull，不恢复工作区
2. 立即中断：
   - `hard_block=true`
   - `hard_block_reason="框架层 三方库 error 无法修复（禁止修改三方库文件）"`
   - 停止整个修复循环，进 Report + Phase + profiler finalize

> 三方库 error 不在本阶段用 git 同步或丢弃本地修改来处理。

## Docker error_type 分类

`collect_docker_logs.py` 的 `classify_error()` 把 docker error 分三类：

| error_type | 关键词特征 | 处理 |
| --- | --- | --- |
| `code_error` | 源码引用 error（如 `undefined reference`、`segmentation fault`、`null pointer`） | agent 最小改 server C++ → restart → 重跑 collect，最多 2 轮 |
| `config_error` | 配置类（如 `.env` 缺字段、`so.yaml` 映射错、stack 未注册） | **Hard Block**：停后续验证，进 Report，写 `hard_block=true` |
| `infra_error` | 基础设施（如 `container not running`、`port conflict`、`Docker Desktop not started`） | FAIL，不改码，进 Report 提示 |

### INFRA_KEYWORDS

`container`、`not running`、`port`、`conflict`、`docker desktop`、`daemon`、
`network`、`timeout`、`connection refused`、`no such container`

### CONFIG_KEYWORDS

`.env`、`so.yaml`、`stack`、`not registered`、`not found`、`mapping`、
`env_file`、`missing`

## 协议引用类错误分类

服务端协议由 4-code 动态生成，编译/运行时 error 若落在协议引用上，按下列三类处理（口径见 [`localdev-sync-flow.md`](localdev-sync-flow.md)）：

| 类别 | 特征 | 处理 |
|---|---|---|
| 消息类 | 消息名不存在（如旧 `MsgHuan` / `MsgDingQue` 被新 proto 删除或改名） | 先由 Phase 1.7 协议适配对齐；编译期仍报 → 只改引用处最小替换为新消息类 |
| 枚举 / 常量 | MSGID 枚举名、编号常量语义变化 | 以当轮 proto 为唯一事实源更新引用，禁止回灌旧 proto |
| include / 命名空间 | 头文件路径、命名空间、字段结构不配 | 只改 include 与访问写法，不动协议定义 |

> 禁止为让编译通过而回灌旧 proto、删除旧业务逻辑或注释掉引用；改不动时按 Hard Block 处理并写进 fix-report。

## 端口冲突阻断语义

`compile_game.py --up` 启动前的端口冲突预检：端口被其它 compose project 占用时**阻断并列出占用容器**（返回 `port_conflict=true`）。
预检未过不得强起容器；按 `infra_error` 处理（FAIL，不改业务代码），并在 problems 写明占用方。

## Hard Block 语义

Hard Block **不直接写 phase**。它只负责：
1. 写 `summary.hard_block=true` + `hard_block_reason`
2. 停止后续验证步骤（Step 2b client + Step 2c docker logs）
3. 进 Report + Phase + profiler finalize（**永远不跳这三步**）

phase 写什么由 **Gate Policy**（Step 4）决定：
- full_gate → `verify_failed`
- 非 full_gate → 不变

## 退出码约定

| 退出码 | 含义 | 来源 |
| --- | --- | --- |
| 0 | 全 PASS | 主流程 |
| 1 | 脚本内部 error | 各工具脚本 |
| 2 | 验证 FAIL（含 Hard Block） | 主流程 / run_preview_and_auto.py 超时 |
| 3 | 配置硬阻断（`compile_server.py` 预检失败） | `compile_server.py` |
| 3 | 卡死（`run_preview_and_auto.py` auto_play 自退 result=stuck） | `run_preview_and_auto.py` |

> **退出码 3 在 client 预览阶段**：hard_block=false，不停止流程，继续后续运行时诊断。

## fix-report 修复记录机制

每个编译/运行时 Agent 每轮修复后更新对应 fix-report.md（repair_log_path），首轮不存在则创建。

| fix-report 文件 | 路径 | Agent |
| --- | --- | --- |
| server-compile-fix-report.md | `runtime/gates/server/verify/` | server-compile-checker |
| server-runtime-fix-report.md | `runtime/gates/server/verify/` | server-runtime-verifier |
| client-compile-fix-report.md | `runtime/gates/client/verify/` | client-compile-checker |
| client-runtime-fix-report.md | `runtime/gates/client/verify/` | client-runtime-verifier |

### 修复记录汇总

修复记录汇总 Agent 读取 4 份 fix-report.md + 4 份 result JSON，合并为
`<module>/verify-repair-record.md`，含：
- 每个阶段的 pass/fail 状态
- 每轮修复的报错摘要 + 修改文件清单
- 汇总统计（总修复轮次 / 总修改文件数 / 遗留问题）

### 归档 fix-report

归档 Agent 复制 4 份 fix-report + `meta.json` 到工作区 `xtemp/<module>/6-test-verify/runtime/fixs/<时间戳>/`。
`meta.json` 含 module / lane / timestamp / checks 摘要。归档失败不阻断主流程。

## 历史修复参考

编译/运行时 Agent 发现报错后，先扫描工作区 `xtemp/<module>/6-test-verify/runtime/fixs/` 与技能包遗留 `references/fixs/` 下各时间戳文件夹的
`meta.json`，匹配 `problems` 中含相同报错关键词的条目。读对应 fix-report.md
提取历史修复方案，优先尝试历史成功修复方案，再自行分析。无历史时正常自行分析，
不影响流程。

| 报错来源 | 扫描 meta.json 匹配 | 读对应 fix-report |
| --- | --- | --- |
| server 编译 | TS 编号 / C++ error message 摘要 | server-compile-fix-report.md |
| client 编译 | TS 编号 / error message 摘要 | client-compile-fix-report.md |
| server 运行时 | error_type / error message 摘要 | server-runtime-fix-report.md |
| client 运行时 | error message 摘要 | client-runtime-fix-report.md |

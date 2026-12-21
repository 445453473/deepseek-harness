# 统一流程日志规范

- 总开关：`xc/profiles/flow-log.json` 的 `enabled`。文件不存在时生成 `{"enabled": true}`，不中断当前流程。修改后重启 OpenCode。关闭插件采集和后台恢复检查，保留阶段身份、计时及返工限次所需记录。后续阶段没有主流程记录时新建一条流程，不要求带上历史事件日志。

- 写入：流程状态事件追加到 `xtemp/logs/<game_id>/<pipeline_id>/events.jsonl`；插件观测事件以事件 ID 独立落盘，读取时组合；跨文件只按观测时间展示，不推断严格先后。`<game_id>` 是模块目录名。
- 时间：北京时间 `YYYY-MM-DD HH:mm:ss.SSS`；输出行加 `[时间]`，表示采集时间。
- 身份：记录已知 `pipeline_id`、`stage_run_id`、`task_id`、`parent_task_id`、阶段和端别；实际 Agent 名取运行时事件，请求类型取子任务调用参数，Workflow 标签取运行记录。未知明确标记，不推测。
- 新流程 `pipeline_id`、阶段 `stage_run_id` 和波次 ID 使用 Unix 毫秒时间戳加 6 位随机后缀；历史 ID 原样读取，不重命名目录。
- 内容：阶段、任务、脚本、闸门及修复记录开始、结束、状态、耗时、实际报告或产物路径；不从日志判业务结果。
- 访问：仅记录实际可观察的读、搜索、列目录、写入及其路径、范围、状态和耗时；不复制文件正文。脚本内部未显式接入时标记未采集。
- 安全：输出先脱敏后写盘；敏感字段、私钥及无法确认安全的内容不落原文；采集缺口标记 `partial` 或 `unavailable`。
- 目录：`pipeline_id` 为流程日志 ID。任务输出写入 `<pipeline_id>/<stage>/<stage_run_id>/unassigned/scripts/<毫秒时间戳>_<task_id>_<唯一后缀>_<通道>.log`。阶段投影按已登记的普通任务波次或 Workflow `phase` 生成波次索引和会话日志；未采集到波次或名称时目录用 `unassigned`。插件在运行期间每 30 秒刷新已关联阶段的索引，退出后停止；刷新不改变阶段状态。另一次刷新正在写同一份阶段索引时，等到那次写完，等待本身不是阶段失败。`flow_index.yaml` 指向阶段索引或历史日志。锁、SQLite 索引、队列和暂存位于 `.internal/`。
- 查询：`list` 列流程及汇总；`show` 查事件；`summary` 输出汇总；`report` 写 `summary.md`；`output` 按事件引用读取指定任务和通道输出，兼容历史阶段文本。
- 写入与恢复：流程状态事件进入持久队列；插件观测事件直接原子写入独立文件，失败转入既有暂存。插件发现暂存后通过结构化结果触发后台恢复，不将正常排队作为警告；恢复失败仍告警并重试。服务端和客户端共用这条流程队列。后台恢复等到当前写入结束，另一端占着写锁不是恢复失败。Workflow 运行记录还没落盘时，同步下轮再试，不记失败。运行期间每 30 秒检查，退出后不运行；重启关联上下文或手动 `recover` 可重试。`audit` 同时报未提交事件；格式或 ID 冲突须先排查。
- 可靠性：写入前进程退出、磁盘故障或持久化失败仍可能丢失；不承诺零丢失或永不超时。缺失事件、队列状态和恢复结果分别报告，禁止用测试通过推断整条工作流已完整采集。
- 调用：脚本通过公共日志接口传递实际事实；子进程只有启动并加载 OpenCode 插件才走插件钩子。日志故障告警，不改变原任务退出码。
- 阶段启动时若调用前尚无上下文，插件暂存已观察的工具开始事实；阶段记录身份核验成功后再写入，不补造历史事实。
- 普通任务波次：一条命令只做一件事。`wave-start` 生成并打印波次 ID，调用方保存；`wave-end` 必须传这个 ID。身份不从文件名或上一轮失败记录猜测。缺身份报错，不记波次，也不阻断本批业务；记「未采集」后继续。

```text
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py wave-start --module-dir <模块目录> --pipeline-id <流程ID> --stage-run-id <阶段运行ID> --task-id <当前任务ID> --session-id <当前会话ID> --stage <阶段> --lane shared --name <批次名>
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py wave-end --module-dir <模块目录> --pipeline-id <流程ID> --stage-run-id <阶段运行ID> --task-id <当前任务ID> --session-id <当前会话ID> --wave-id <刚返回的波次ID>
```

环境变量 `XC_FLOW_PIPELINE_ID`、`XC_FLOW_STAGE_RUN_ID`、`XC_FLOW_TASK_ID`、`XC_FLOW_STAGE`、`XC_FLOW_LANE` 已设置时，同名参数可省略。没有 `XC_FLOW_SESSION_ID`，`--session-id` 必须写在这条 `py` 命令上。

## 状态与采集缺口

- 状态只使用事件里已经写出的值：`passed`、`failed`、`aborted`、`running`、`unknown`。采集不完整用 `partial`，没有观测用 `unavailable`。`tool.finished` 的 `unknown` 与另一条 `tool.result=passed` 同时存在时，只说明该次工具调用的结果已看到、结束状态未采全，不代表步骤通过。
- `audit` 的 `TASK_START_MISSING`：某条 `tool.finished` 或 `tool.result` 没有对应的 `tool.started` / `task.started`。常见来源是阶段刚启动时的 `tool.capture_gap`，开始事实当时还没有阶段身份，规范只暂存已观察到的开始、核验成功后再写，不回补更早的事实。
- 同一次 `audit` 里多次 `TASK_START_MISSING` 按 `stage_run_id` 分开看。已有 `stage.failed` 的旧运行留在同一 `pipeline_id` 下，不并进当前 `stage.started` 且尚未失败的运行。
- 禁止补造缺失的开始、结束、波次或交卷。磁盘上没有的调用不能事后写成已采集。需要核对当前运行时只读该 `stage_run_id` 的事件。
- 子任务结束时，`tool.finished` 记录任务名和返回摘要（最多 500 字），完整返回另存为该任务的 stdout。概要、详设、写码和客户端共用这一插件，不按阶段另写一套。用 `output --task-id <任务ID> --channel stdout` 查看。返回空记「子任务返回空」。已结束的旧运行不能补上这段摘要。
- 一条 shell 里用分号串起多条 `py`，日志只记成一次工具调用，不能拆成多项成功。`--session-id` 等参数写到后一条命令上，前一条命令收不到。
- 诊断：启动 OpenCode 前设置 `XC_FLOW_LOG_DIAGNOSTICS=1`；记录写入、锁、暂存、恢复和插件队列耗时到流程 `diagnostics/`，查询用 `tool-common-flow-log.py diagnostics --module-dir <模块目录> --pipeline-id <流程ID>`。未传阶段记 `unknown`；同步 `safe_emit` 耗时不含诊断自身的最后一次落盘，队列耗时不等于主流程阻塞时间。诊断有磁盘开销，默认关闭。

## 命令

以下以 Windows 为例，macOS 把 `py -3` 换成 `python3`；路径和身份以实际值为准。

```text
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py list --module-dir <模块目录>
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py summary --module-dir <模块目录> --pipeline-id <流程ID>
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py report --module-dir <模块目录> --pipeline-id <流程ID>
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py show --module-dir <模块目录> --pipeline-id <流程ID> --stage <阶段>
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py output --module-dir <模块目录> --pipeline-id <流程ID> --task-id <任务ID> --channel stdout
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py audit --module-dir <模块目录> --pipeline-id <流程ID>
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py recover --module-dir <模块目录> --pipeline-id <流程ID>
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py diagnostics --module-dir <模块目录> --pipeline-id <流程ID>
py -3 <技能包根>/xc/tools/common/tool-common-flow-log.py refresh-stage-index --module-dir <模块目录> --pipeline-id <流程ID> --stage-run-id <阶段运行ID>
```

`report` 会写汇总文件，`recover` 会写入待恢复事件；其余查询不代表阶段闸门通过。Windows 已测试，macOS 尚未实测。

脚本内已确认的文件访问可调用：

```python
import flow_log
context = flow_log.environment_context(module_dir)
flow_log.record_access(context, "glob", directory, "passed", duration_ms,
                       pattern=pattern, result_count=len(paths), truncated=False)
```

`module_dir`、路径、状态、耗时及结果由调用方提供；空上下文不写入。目录遍历发生在子进程时，父进程只记录子进程调用，不声称看到其内部访问。

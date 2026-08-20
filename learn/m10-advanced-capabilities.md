# m10 · 进阶能力缝：压缩、Subagent、Workflow、审批、沙箱

**阶段 D（跟 m06 一起）。** m05 第 6 节把这些列成「先知道存在，阶段 D/E 再下钻」——本章把它们从名字清单变成能画图的知识。

## 目标

对压缩、subagent、workflow、审批、沙箱这五条缝，各能说出：它是不是 loop 内核的一部分、Definition/Provider/Consumer 分别是谁、一次调用会往 session 日志写什么。压缩这条还要能画出「计量 → 可选剪枝 → 选头部范围 → LLM 摘要 → replace」的顺序。

## 知识点

### 1. 压缩（compaction）——上下文超限时怎么办

`ctx.compaction`（[dsh-compaction](../packages/compaction/compaction)）是**可选能力**，不属于 agent loop 内核，所以它的词汇定义在自己包里而不是 `core`。默认 Provider 是 [dsh-compaction-basic](../packages/compaction/compaction-basic)；面向用户的 Consumer 是 `/compact` 命令（[dsh-command-compact](../packages/compaction/command-compact)）。可选配套 [dsh-compaction-tool-result-pruner](../packages/compaction/compaction-tool-result-pruner) 提供 `ctx.toolResultPruner`：不调模型、只砍超大 `tool/result`。

计价不在压缩自己的 API 上，由单例 `ctx.tokenMeter` 拥有。算法、阈值、保留尾部、摘要调用都在 basic Provider 里；换一个 tokenizer/模板后端只要实现同一三个动词。

#### 1.1 三种触发

| 触发 | 谁叫 | 特点 |
|---|---|---|
| `pressure` | `agent/pre-step` 瀑布里自动跑（必须 `next()`） | 到阈值才压缩；失败只 warn，turn 继续 |
| `context-overflow` | `agent/request-error` 且错误码是 `CONTEXT_WINDOW_EXCEEDED` | 即使低于阈值也强制缩减；表层前进了才允许重试原请求 |
| 手动 `compactNow()` | `/compact`，轮次之间的空闲维护 | 空闲会话也能生效；`turn: null`；没有可压范围则 `null` 且不写日志 |

```ts
// packages/compaction/compaction/src/index.ts
abstract compactIfNeeded(agent, trigger: 'pressure' | 'context-overflow', signal): Promise<CompactionResult | null>
abstract compactNow(agent, signal, sourceCommandId?): Promise<CompactionResult | null>
abstract compactRegion(start, end, agent, signal?): Promise<CompactionResult>
```

`auto: false` 时不注册那两个 listener，只剩手动 / 编程调用。

#### 1.2 算法：先剪枝，再摘要头部

核心直觉：**最近的对话原样留着，把更早的一整段收成一条检查点 user 消息。** 日志只追加、不改旧事件；`deriveMessages()` 投影时被 `replace` 遮蔽的节点不再进模型历史。

```mermaid
flowchart TD
  A["pressure / overflow / compact"] --> B["tokenMeter.measure(session)"]
  B --> C{"pressure 且总量低于阈值?"}
  C -->|是| Z["不压缩，next()"]
  C -->|否| D{"pressure 或 overflow，且装了 pruner?"}
  D -->|是| E["pruneSession：超大 tool/result 留头+标记+尾"]
  E --> F["重新 measure"]
  D -->|否，含手动 /compact| F
  F --> G{"pressure 且现已低于阈值?"}
  G -->|是| Z
  G -->|否| H["selectCompactableRange：从尾往前攒满 retain，切点再挪到工具配对平衡处"]
  H --> I{"有可压的头部范围?"}
  I -->|否| Z
  I -->|是| J["事务：start → LLM 摘要 → summary → user/message replace → end"]
  J --> K{"摘要后仍超阈值，且还有 retry?"}
  K -->|是| H
  K -->|否| L["下一 step 看见：检查点 + 保留尾部"]
```

**pressure 路径**（默认旋钮，相对当前路由模型的 `contextWindow`）：

1. 没有已记录的 `provider/model` 路由 → 直接跳过。
2. `thresholdTokens = floor(window × 0.8)`，`retainTokens = floor(window × 0.16)`（或绝对 `retainTokens`，两者互斥）。
3. `totalTokens < threshold` → 不剪、不摘要。
4. 过了阈值才剪枝；剪完再量一次，够低就结束（**零次摘要调用**）。
5. 仍高：选「最旧完整表层单元」压成一条摘要，**尾部 `retainTokens` 原样保留**。切点必须让 assistant 的 tool call / result 成对，可以切在一个过大 turn 的较早 step 上，但不能切开一对。
6. 摘要必须比被遮蔽内容更短，否则拒绝这次摘要。最多 `compactionRetries + 1` 次（默认 2 次）；仍超阈值就抛。

**overflow 路径**：不看阈值、`retainTokens = 0`（尽量压头部，只留最新不可分单元）。先剪再摘要。只要 `surface.replaceGeneration` 前进（包括「只剪成功、摘要后来炸了」），`agent/request-error` 就返回 `{ kind: 'retry' }`。取消、没替换、重试次数用尽，则保留原来的窗口溢出错误。

**手动路径**：同样 `retainTokens = 0`，**不跑剪枝**。摘要等待期间允许无关 `inject()` 插在 start/end 之间；稳定性检查只要求**所选 span** 没变，注入会留在检查点之后。自动路径要求整个表层相等。

未闭合、不可再切的尾部在闭合前拒绝压缩。系统提示词、工具 schema、会话前缀**不在表层压缩范围内**——再压也缩不了 envelope 本身。

#### 1.3 选范围（`selectCompactableRange`）

从当前表层**尾部往前**累加 token，直到 `>= retainTokens`，得到「原样保留」的起点 `keepFrom`。若切点会劈开一对 tool call/result，就把 `keepFrom` 再往前挪到平衡处。压缩区间是表层位置上的 `[nodes[0], nodes[keepFrom-1]]`，不是数字 seq 闭区间——先前的 replace 可能让新摘要节点的 seq 比被它遮蔽的旧节点还大。

```text
表层（左旧右新）:
  [u1][a1][t1][u2][a2][t2][u3][a3]
       |← 压成一条检查点 →|  |← retain 尾部原样 →|
```

#### 1.4 一次事务写什么

锁就是日志里的标记对，不是内存 mutex。活动的未匹配 `compaction/start` 阻塞所有入口；比最新 `session/end-seed` 更早的未匹配 start 是上一生命周期的陈旧证据，忽略。

```text
（自动路径、锁外）compaction/prune + 新 tool/result(replace 单节点)   可选剪枝，可单独让压力回落
compaction/start          拿锁（自动：turn 数字；手动：null）
  compaction/summary      只记日志：摘要、范围、被遮蔽 seq、token、provider/model
  user/message            摘要事务唯一的表层变更：surfaceOp:{op:'replace', start, end}
                          source = compactCheckpointSource(compactionId)
compaction/end            放锁；失败则带 error，表层保持这次 replace 之前的样子（commit 阶段除外）
```

`compaction/*` **不能**进 `SurfaceEventType`。摘要靠复用 `user/message` 落地，没有单独的 surface 事件类型。被遮蔽事件仍在原始日志里，回放确定。

**只有 start 没有匹配的 end** = 崩溃残留的 busy 锁。手动失败码：`busy | cancelled | changed | summary | commit | persistence`。`changed` / `summary` 表层不变但仍会记下失败尝试。

#### 1.5 两套「模型看见的东西」

**会话模型**（压缩之后的普通 step）看到的是检查点 + 保留尾部，不是被遮蔽的原文：

```text
This is an automatically generated checkpoint ...（固定前导，告诉模型当背景、别复述、别致谢）
<compacted-summary>
…结构化摘要…
</compacted-summary>
然后是未遮蔽的近期 user / assistant / tool/result
```

**摘要模型**是另一次直接 `ctx.llm.stream()`，**不是** agent-loop step，不走 `agent/request`。它逐字回放被遮蔽区域上次路由请求的 system + tools + 消息（含图片引用），再在末尾追加压缩指令当最后一条 user 消息，从而复用提供方热前缀 KV cache。`GenerateOptions.purpose = 'compaction'`（DeepSeek 适配器会带 `x-deepseek-harness-compact: 1`），不改模型可见请求体。只要返回文本：丢掉 reasoning 和 tool call，图片输出直接 `UNSUPPORTED_CONTENT`。已有的 `<compacted-summary>` 当「上一检查点」合并，不原样拷贝。

摘要结构固定八节：Primary Request / Key Technical Concepts / Files and Code / Errors and Fixes / Pending Jobs / Current Work / Next Step / Critical Context。原文在 [compaction-basic README](../packages/compaction/compaction-basic/README.zh.md)「压缩指令」一节。

#### 1.6 默认配置与剪枝

| 键 | 默认 | 含义 |
|---|---|---|
| `thresholdRatio` | `0.8` | `floor(window × ratio)` 处开始压 |
| `retainRatio` | `0.16` | 尾部原样保留；与 `retainTokens` 互斥 |
| `maxTokens` | `8192` | 摘要调用生成上限（可含推理 token） |
| `compactionRetries` | `1` | 首次之后额外尝试次数 |
| `maxOverflowRetries` | `1` | 确认溢出后的最大恢复次数；`0` 关掉恢复 |
| `auto` | `true` | 是否挂 pre-step / request-error |
| `modelPolicies` | `[]` | 精确 `{provider, model}` 覆盖 |

剪枝（独立包，basic 用 `ctx.get('toolResultPruner')` 读取）：文本码点超 `thresholdChars`（默认 8192）时，留头 4096 + `\n\n[... tool result middle pruned ...]\n\n` + 尾 1024。非文本块位置不变。它自己也是 `surfaceOp: replace` 单节点，前面跟一条 `compaction/prune` 给 token meter 记账。

#### 1.7 压缩不了什么

- 系统提示、工具 schema、会话前缀（envelope 过大不是表层压缩能修的）。
- 不可再切的非工具节点；工具对里「可砍的主体」不是文本结果、或砍完仍超窗口。
- 计量在缺少提供方 usage 时回退到字符启发式，不是精确 tokenizer。

### 2. Subagent——委派给子 Agent

`ctx.subagents`（[dsh-subagent](../packages/subagent/subagent)）是这条缝里**唯一允许同一上下文多个 Provider 共存**的一个：按名字注册（像 LLM 适配器），不是像 bash 那样单执行器。六个 Provider 兄弟包：`spawn-in-process`、`fork-in-process`、`acp`、`codex`、`claude-code`、`dsh-sdk`。面向模型的 Consumer 三件套：`tool-subagent`（发起委派）、`tool-subagent-control`（可选的 `send_message`/`interrupt_agent`/`list_agents`）、`tool-subagent-report`（子→父的 report 通道）。

两种子 agent，行为完全不同：

| | one-shot（`SubagentRun`） | continuable（持久 Session + Activation） |
|---|---|---|
| 生命周期 | 一次性、await 结果、必须 `dispose()` | 可反复 `followup()`，支持冷恢复 |
| 谁能中途插话 | 不能（无 steering） | `followup()` 排进它自己的 inbox FIFO |
| 停止 | 等 `result` 结算 | `interrupt()` 发信号即返回，不等停稳 |

`fork` Provider 会把父级**已完成轮次前缀**当种子传给子 agent（`inheritsParentContext: true`）；`spawn`/`acp` 不继承。委派深度记在持久 `SessionHeader.delegationDepth`，冷恢复不能把深度降回去——这是防止无限递归委派的账本。

```text
one-shot (SubagentRun)          continuable (Activation)
  spawn → await result            spawn → followup()* → interrupt()
  无 steering                     inbox FIFO，可中途插话
  必须 dispose()                  可冷恢复；深度记在 SessionHeader
```

同一 `ctx` 上可以同时挂多个 subagent Provider（按名字选）；`ctx.workflowEngine` 不行，第二个会换掉第一个。

### 3. Workflow——模型写脚本编排子 Agent

`ctx.workflowEngine`（[dsh-workflow](../packages/workflow/workflow)）也是可选能力，但和 subagent 不同：**每个上下文只允许一个引擎实现**，没有命名注册表（装第二个会替换第一个，不是并存）。默认 Provider [dsh-workflow-worker-thread](../packages/workflow/workflow-worker-thread) 给每次 run 开一个 `node:worker_threads`，脚本跑在其中的 vm 上下文里；Consumer 是 `dsh-tool-workflow`。

调用方给的是 `{ script, meta, args }`：`meta`（`name`/`description`/`whenToUse`/`phases`）会先被引擎按 schema 校验，**引擎绝不会靠对脚本文本求值来拿 meta**。脚本里可以调用 `agent()` 启动子 agent，这些子 agent 全部挂在发起方 `parent` 名下（深度、cwd 走 subagent seam）。

`WorkflowRun.result` **永不 reject**：脚本失败也会 resolve 成 `stopReason: 'error'`，消费方据此把它映射成 `isError` 工具结果。但脚本内部「钩子误用」（参数类型错、schema 超出支持子集、深度超限）会抛 `WorkflowError.fatal`，`parallel()`/`pipeline()` 组合器对这类错误会直接重抛，而不是像普通子 run 失败那样悄悄折叠成 `null`——拼写错的选项必须炸出来，不能装死。

### 4. 审批——「这个操作能不能继续」

`ctx.approval`（[dsh-user-approval](../packages/interaction/user-approval)）只回答一个问题。结果是封闭类型：`allowed-once | rejected | cancelled | unavailable`；**除了 `allowed-once` 全部按拒绝处理**（fail-closed）——缺应答者、应答者抛异常、返回了不认识的值，统统落到 `unavailable`。

会话级策略两档：`ask`（走已注册应答者链，无人应答兜底 `unavailable`）和 `never`（确定性 `rejected`，CI/无人值守场景用）。分发点 `approval/request` 是 waterfall；`never` 策略在分发之前就在服务内部拦死，所以哪怕后来用 `prepend: true` 抢注册也绕不过去。

```ts
// packages/interaction/user-approval/src/types.ts
export type ApprovalOutcome = 'allowed-once' | 'rejected' | 'cancelled' | 'unavailable'
```

```text
request()
  ├─ 策略 never  → rejected（不进 waterfall）
  └─ 策略 ask    → approval/request waterfall
                    ├─ 应答者返回 allowed-once → 放行
                    ├─ rejected / cancelled    → 拒绝
                    └─ 无人 / 抛错 / 怪值     → unavailable → 仍按拒绝
```

一次询问必定成对写日志：`approval/asked` → `approval/decided`，且不携带工具参数（用 `callId` 关联已经流给模型看过的那次工具调用，避免渲染出两份可能不一致的参数）。这两条只记日志，不进模型 transcript。

### 5. 进程沙箱——只管文件系统效果

`ctx.sandbox`（[dsh-sandbox](../packages/sandbox/sandbox)）的词汇**只覆盖文件系统效果**，网络和进程可见性不在它管辖范围。三档模式：`read-only` / `workspace-write` / `danger-full-access`（最后一档绕过隔离，消费方直接 spawn 原始 argv，不经过 `ctx.sandbox`）。

后端会如实报告强制执行完整性：`full` vs `partial`（比如较旧 Landlock ABI、Windows ACL 的 Everyone/硬链接边界只能管一部分）。要绝对保证的消费方必须自己检查这个字段，不能把 `partial` 当 `full` 用。

`ctx.sandboxPolicy.resolve()` 按**每次调用**解析策略（会话的不可变 cwd 决定 `workspaceRoot`），bash/fs 等消费方统一走它，不必各自重复"默认值该是什么"的判断——这是 m06 里"显式优于隐式"纪律的具体案例。`confine(argv, policy)` 返回包装后的 argv，外加两组独立的 stderr 分类证据：`denialSignatures`（沙箱生效并挡住了）和 `runnerFailureRules`（沙箱本身先失败，命令根本没跑）——消费方必须先查后者，别把"沙箱工具坏了"误判成"命令被正常拒绝"。

```ts
// packages/sandbox/sandbox/src/index.ts
abstract confine(argv: readonly string[], policy: SandboxPolicy): ConfinedArgv
```

消费方 spawn 的是 `confine()` 的返回值，不是自己的原始 argv。`danger-full-access` 才绕过这一步。

### 6. 其它能力缝（先知道存在，用到再查）

这些本章不展开，遇到再翻对应 subsystems 页：

| 缝 | 一句话 | 查哪 |
|---|---|---|
| `ctx.jobs` | 后台任务（不阻塞当前轮次的长任务） | `docs/subsystems/jobs.zh.md` |
| `ctx.terminals` | 持久终端会话，可选注入给模型 | `docs/subsystems/terminal.zh.md` |
| `ctx.lsp` | 语言服务器导航（跳转/引用/诊断） | `docs/subsystems/lsp.zh.md` |
| MCP client | 接外部 MCP 服务的工具/资源 | `packages/mcp/mcp-client` 包 README（无独立 subsystems 页） |
| goal / plan | 持久目标状态、Plan 模式的仅记日志状态 | `docs/subsystems/goal.zh.md`、`docs/subsystems/plan.zh.md` |
| feedback | 绑定生命周期的逐消息用户反馈 | `docs/subsystems/feedback.zh.md` |
| session-query | 有界事件读取、全文检索 | `docs/subsystems/session-query.zh.md` |
| token-meter | 不可变的 token 计量与回放 | `docs/subsystems/token-meter.zh.md` |
| e2b | 远程沙箱 POC（fs/subprocess 走同一执行世界） | `packages/e2b/*` 包 README（无独立 subsystems 页） |

## 必读

1. [`docs/subsystems/compaction.zh.md`](../docs/subsystems/compaction.zh.md) 读正文段落，Cordis API 生成区当字典查
2. [`docs/subsystems/subagent.zh.md`](../docs/subsystems/subagent.zh.md) 只读到「进程内后端」一节即可，`listChildren`/`listDescendants` 细节用到再查
3. [`docs/subsystems/workflow.zh.md`](../docs/subsystems/workflow.zh.md)
4. [`docs/subsystems/approval.zh.md`](../docs/subsystems/approval.zh.md)
5. [`docs/subsystems/sandbox.zh.md`](../docs/subsystems/sandbox.zh.md)

## 动手

1. `pnpm dsh --profile web --dump-config`，找到 `compaction-basic`（看 `thresholdRatio` / `retainRatio` / `auto`）、`compaction-tool-result-pruner`、`command-compact`、`subagent-*`（本机启用的几个 Provider）、`workflow-worker-thread`、`user-approval`、`sandbox-local` 各一行。
2. 对照源码走一遍选范围：[`packages/compaction/compaction-basic/src/region.ts`](../packages/compaction/compaction-basic/src/region.ts) 的 `selectCompactableRange`，和 [`index.ts`](../packages/compaction/compaction-basic/src/index.ts) 的 `compactIfNeeded`。不必改代码。
3. Web 里发起一次会调用 subagent 的任务（例如让模型「委派一个子任务去做 X」），在 session 日志里找 `subagent/start` / `subagent/end` 配对。长对话或 `/compact` 之后再找 `compaction/start` → `compaction/summary` → 带 `surfaceOp.replace` 的 `user/message` → `compaction/end`。
4. 想清楚（不必真做）：如果 `ctx.workflowEngine` 只允许一个实现，你想同时对比两种编排策略该怎么办——答案是分两次 `--patch` 换掉 Provider，而不是同时注册两个。

## 自检

- [ ] 能说出压缩为什么不在 `core/agent-loop` 里定义词汇。
- [ ] 能画出压力压缩：计量 →（可选剪枝）→ 选头部范围 → LLM 摘要 → `replace`；并说出阈值 / 保留尾默认比例。
- [ ] 能区分会话模型看见的检查点，和摘要模型看见的「回放前缀 + 压缩指令」。
- [ ] 能区分 one-shot 子 agent 和 continuable 子 agent 谁能被 `interrupt()`。
- [ ] 能解释为什么 workflow 是「替换」而 subagent 是「注册表共存」。
- [ ] 能说出审批结果里哪个值是唯一的「放行」，其余为什么都算拒绝。
- [ ] 能区分沙箱的 `partial` 强制执行和 `full` 的差别，并举一个 `partial` 的真实例子。

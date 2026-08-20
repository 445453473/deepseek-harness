# DeepSeek Harness 学习路径

> 个人学习笔记，**不是**官方文档。权威事实在 [`docs/`](../docs/) 与各包 README。
> 从根目录 [`PROJECT_GUIDE.md`](../PROJECT_GUIDE.md) / [`插件说明.md`](../插件说明.md) 迁出并按模块拆开。
>
> **阅读入口：** 打开 [`index.html`](index.html)（单页，带目录与代码高亮）。改完 `m*.md` 后执行 `py -3 learn/build-html.py` 重新生成。

## 这份目录解决什么

根目录原来的 `PROJECT_GUIDE.md` 是「能装、能跑、能指到 Skill」的速览，缺三块：

1. **顺序**：先读什么、后读什么，依赖关系不清楚。
2. **一次对话怎么走完**：session / prompt / llm / tools / turn 没有单独成章。
3. **能力怎么长出来**：Service Definition / Provider / Consumer、profile 叠层、扩展点只点到名。

本目录按学习模块拆开：每章有目标、知识点清单、必读官方页、动手、自检。读完应能自己画一张「从 `dsh web` 到模型回一条 tool_result」的图，并知道新行为该挂在哪条扩展点上。

## 建议规划（约 4 周，可压缩）

按「能跑 → 能解释一次 turn → 能指认扩展点 → 能改一小块」递进。每天 1.5–3 小时即可；官方长文只读当前模块列出的页，不要通读 `docs/`。

| 阶段 | 天数 | 模块 | 结束时你应能 |
|---|---|---|---|
| A 上手 | 1–2 | [m00](m00-overview.md) [m01](m01-repo-build-run.md) [m02](m02-home-config.md) | 本机 `pnpm dsh web` 能聊；说清构建产物和密钥落点 |
| B 组合 | 3–4 | [m03](m03-cordis-plugins.md) [m04](m04-profile-bundle.md) | 对照 `--dump-config` 指出每一行从哪一层来 |
| C 循环 | 4–5 | [m05](m05-core-loop.md) | 用 session 日志对上 turn/step/tool 事件 |
| D 能力 | 5–7 | [m06](m06-capability-seams.md) [m10](m10-advanced-capabilities.md) | 任选一条 seam（fs / shell / skill）画出三角色；再说清压缩/subagent/workflow/审批/沙箱各是什么 |
| E 外围 | 4–5 | [m07](m07-skill-vs-plugin.md) [m08](m08-local-plugins.md) [m09](m09-artifacts-sdk.md) [m11](m11-testing-and-contribution.md) | 分清 Skill / Cordis 插件 / 社区包；知道 CLI、ACP、Python SDK 各自吃哪棵树；知道测试分层和何时该带 Agent Note |
| F 验收 | 1 | [m12](m12-checklist.md) | 过完自检清单，决定下一刀读哪个 package README |

并行规则：A 未跑通不要进 C；B 的 dump-config 没对上不要进 D。E 可与 D 后半重叠；m10/m11 可留到你要真的改代码前再读，不阻塞先把 D/E 其它模块过完。

```mermaid
flowchart LR
  A["A 上手<br/>能跑 Web"] --> B["B 组合<br/>对上 dump-config"]
  B --> C["C 循环<br/>对上 session 日志"]
  C --> D["D 能力<br/>画出一条缝"]
  D --> E["E 外围<br/>Skill / SDK / 测试"]
  E --> F["F 验收"]
```

## 模块索引

| 编号 | 文件 | 原速览对应 | 学什么 |
|---|---|---|---|
| m00 | [定位与产品形态](m00-overview.md) | 原第一、二节 | Harness 是什么、四种产品面、和 Claude Code 的关系 |
| m01 | [仓库、构建、运行](m01-repo-build-run.md) | 原第三、四、五节 | monorepo 布局、tsc/tsdown、四种启动方式 |
| m02 | [Home、密钥、设置](m02-home-config.md) | 原第六节 | `DSH_HOME`、四层凭证、settings 分节 |
| m03 | [Cordis 与一切皆插件](m03-cordis-plugins.md) | 原理念一句 | 五个 Cordis 观念、effect、waterfall |
| m04 | [Profile / Bundle / 启动](m04-profile-bundle.md) | 原运行里的 profile | 叠层顺序、`cordis.patch.yml`、app-boot |
| m05 | [核心循环](m05-core-loop.md) | 几乎没有 | session、prompt、llm、tools、agent-loop |
| m06 | [能力缝](m06-capability-seams.md) | 几乎没有 | Definition / Provider / Consumer、新行为挂哪 |
| m07 | [Skill 与插件](m07-skill-vs-plugin.md) | 原第八节 | 发现 rank、`/skill`、`xc-code-flow`、工作区根 |
| m08 | [本机社区插件](m08-local-plugins.md) | `插件说明.md` | 本机已装包、入口、和官方能力的差别 |
| m09 | [产物、SDK、ACP](m09-artifacts-sdk.md) | 原第七节 + 运行方式三 | npm/PyPI 产物、JSON-RPC、ACP |
| m10 | [进阶能力缝](m10-advanced-capabilities.md) | 无 | 压缩 / subagent / workflow / 审批 / 沙箱，各自 Definition/Provider/Consumer |
| m11 | [测试与贡献纪律](m11-testing-and-contribution.md) | 无 | 测试分层、何时补 snapshot、防御性模式、Agent Notes |
| m12 | [动手验收](m12-checklist.md) | 原第九节 | 按阶段勾选；下一步读官方哪一页 |

## 全模块知识点总表

下面是规划用的细目。正文、命令、迁移内容在各 `m*.md`，这里只列「要点名」。

### m00 定位

- Harness = 驱动 LLM 读改跑的运行时，不是某个业务 Agent
- 「一切皆插件」指 Cordis 包，不是 Skill
- 产品面：Web CLI、headless、ACP、Python/JSON-RPC SDK
- 和 Claude Code / Codex 的类比：同类产品引擎，组合方式不同
- 官方入口：`README.md`、`docs/architecture.md`

### m01 仓库与运行

- pnpm workspace + `packages/<group>/<pkg>` + `@deepseek-ai/dsh-*`
- Host / Client 两套 tsconfig；`tsc -b` 出类型，`tsdown` 出运行时
- `apps/cli`、`apps/web`、`vendor/`、`native/`、`python/`、`.agents/skills/`
- 源码启动：`node --import tsx/esm`（不要假设 Node 原生 TS）
- 运行：`npx` 发布版 / `pnpm dsh web` / headless / `--dump-config` / `--patch`
- 构建产物在各包 `lib/` 与 `apps/web/dist/`，默认 gitignore

### m02 Home

- 默认 `~/.dsh` 或 `%USERPROFILE%\.dsh`，可用 `DSH_HOME`
- `.credentials.yaml` / `settings.yaml` / `profiles/` / `sessions/` / `storages/`
- 凭证四层：进程环境 > file > 项目 `.env` > 用户 `.env`
- 同用户进程可读密钥；harness 只是不把路径喂给模型
- settings 按插件命名空间分节（如 `llm-deepseek.baseURL`）

### m03 Cordis

- plugin / `ctx` / `inject` / 类型事件 / 可逆 effect
- `emit` / `waterfall` / `parallel` / `serial`
- waterfall 必须 `next()`，否则短路
- 配置里 `!!js`（不是 `!js`）只出现在 `config` 与 `disabled`
- 注册一律 `ctx.effect()` / `ctx.on()`，`register()` 返回 disposer

### m04 组合

- profile = `$DSH_HOME/profiles/<name>` + `dsh.profile.bundles` + 用户 patch
- bundle = 带 `dsh.bundle.patch` 的 npm 包（`dsh-base` / `dsh-web-app` / `dsh-headless`）
- 叠层：各 bundle 声明序 → profile `cordis.patch.yml` → home 级 → `--patch`
- `dsh plugin --profile web add` 改的是运行时组合，不是 Skill
- `app-boot`：`boot` / `composeEntries` / `renderConfigDump` / fail-loud

### m05 循环

- `ctx.sessions` 追加日志；**模型可见 ⟺ 已入日志**
- `ctx.systemPrompt` 拼 section + tool schema
- `ctx.llm` 适配器；`llm/stream` 瀑布
- `ctx.tools` 注册与 `tools/pre-execute|execute|post-execute`
- `ctx.agents` / `ctx.agentLoop`：turn = 若干 step；step = 一次模型请求 + 其工具
- 关键事件：`turn/*` `step/*` `agent/pre-step` `agent/request` `assistant/*` `tool/*`
- 新的模型可见输入必须加 `SessionEventMap` 成员

### m06 能力缝

- 一条完整 seam = Definition + Provider + Consumer，缺一角不算完
- 换 Provider 应带动整条消费链（fs + subprocess 共享执行世界）
- 新行为优先挂文档里的扩展点，不要改 `agent-loop` 除非更新 architecture
- 对照表：加模型 / 加工具 / 加命令 / 加 sandbox / 加 UI 节点各走哪
- 动手模板：`docs/cookbook/adding-a-tool.md` 或读 `packages/shell/`

### m07 Skill

- Skill = `SKILL.md` + 资源目录，由 skill 插件族扫进上下文
- 发现 rank：project-dsh 100 → project-agents 200 → custom → user-dsh → user-agents → bundled
- `/技能名` 直接注入；自然语言则先调 `skill` 工具
- `resourceBase` = 技能根；脚本 cwd 必须是它
- `xc-code-flow` 在 `.agents/skills/xc-code-flow/`；工作区数据在 `workspace.root` 外置
- 「变成插件」四条路：用户级 Skill / customSkillDirs / npm badge / 真工具插件

### m08 本机插件

- better-sidebar / vision-toolkit / web-ui-all / dsh-tui
- web-search-pro / library / deepread / memory-vault（2026-08-18 新增）
- 已卸：modlens、鲸吟皮肤
- 社区包改的是本机 profile patch，不是仓库 `packages/`

### m09 产物与对外

- `@deepseek-ai/dsh` CLI；各 `@deepseek-ai/dsh-*` 可单独组装
- Landlock 预编译包；Python `deepseek-harness-sdk` + runtime-bin
- SDK = 子进程 + stdio JSON-RPC；当前 POSIX 向
- ACP = 自动化协议服务，不是给人点的 Web

### m10 进阶能力缝

- 压缩：可选能力；pressure（阈值 0.8 / 保留尾 0.16）先可选剪枝再摘要头部；overflow / `/compact` 尽量压头部；三条仅记日志事件 + `user/message` 的 `surfaceOp:replace` 落地；摘要是另一次 `llm.stream()`，不是 loop step
- subagent：唯一允许多 Provider 共存的缝；one-shot（`SubagentRun`）vs continuable（Activation + `followup`）
- workflow：每上下文唯一引擎实现（非注册表）；`result` 永不 reject，脚本失败也是 `stopReason:'error'`
- 审批：`ApprovalOutcome` 封闭，除 `allowed-once` 全部拒绝；`ask`/`never` 两档策略
- 沙箱：只管文件系统效果三档模式；`enforcement: full|partial` 必须消费方自己识别
- 其它先知道存在：jobs / terminal / lsp / mcp-client / goal / plan / feedback / session-query / token-meter / e2b

### m11 测试与贡献

- 五层测试（unit / coverage / e2e / snapshot / web snapshot）各自证明什么，别用错层
- 只 mock 昂贵或不确定边界；e2e 断言外部世界，不做关键词自证
- 模型/协议/人类可见的非平凡变更必须同 PR 补 snapshot
- 七条防御性模式：正交结果、公共约定两侧、异步≠同步状态、dispose 等停稳、回调隔离、密钥不落盘泄露、`lstat`+`unlink`
- 非机械改动同 PR 必须带 Agent Note；提交前只跑覆盖改动那层的检查

### m12 验收

- 每阶段 5–8 条「说得清 / 找得到 / 跑得通」
- 过关后再下钻 package README 与 `docs/subsystems/`

## 阅读纪律

1. **先官方、后本目录。** 机制冲突时以 `docs/` 与源码为准，改本目录。
2. **一次只开一章列出的链接。** 禁止通读 `mah_frame` 式地扫 `packages/`。
3. **对照运行时。** dump-config、session 日志、一次真实 tool 调用，比抄概念有用。
4. **不把学习笔记写进官方 `docs/`。** 官方有字数预算和中英配对；本目录保持中文个人笔记。

## 旧文件

| 旧路径 | 现在 |
|---|---|
| [`../PROJECT_GUIDE.md`](../PROJECT_GUIDE.md) | 薄指针，指向本目录 |
| [`../插件说明.md`](../插件说明.md) | 薄指针，指向 [m08](m08-local-plugins.md) |

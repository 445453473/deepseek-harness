# m00 · 定位与产品形态

**阶段 A · 约 2 小时。** 先建立「这是什么」，再碰构建。

## 目标

说清 DeepSeek Harness 解决什么问题、有哪几张产品脸、和「写一个 Agent」有何不同。

## 知识点

### 1. 它是运行时，不是某个业务 Agent

**DeepSeek Harness**（命令行 `dsh`）是用来驱动 LLM 读文件、改代码、跑命令、调工具的 **Agent 运行框架**。业务任务（改这个仓库、跑玄武流水线）是会话里的工作，不是框架本身。

类比：Claude Code / Codex CLI 这类产品的底层引擎。本仓库是引擎源码 + 默认组合（web / headless / ACP）。

### 2. 核心口号的准确含义

「**一切皆插件**」说的是 **Cordis 插件**：`packages/*/*` 里的 TypeScript 包，挂在 `ctx` 上，由 profile / bundle / `cordis.yml` 组合。模型适配、工具表、会话日志、**Agent 循环本身**都是插件，没有不可替换的内核。

**Skill 不是这句话里的插件。** Skill 是可发现的 Markdown 指令 + 资源目录，由已经装好的 skill 插件族扫进模型上下文。详见 [m07](m07-skill-vs-plugin.md)。

### 3. 四张产品脸

| 脸 | 怎么启动 | 谁在用 |
|---|---|---|
| Web UI | `dsh web` / `pnpm dsh --profile web` | 浏览器聊天、选 workspace、改设置 |
| Headless | `dsh --profile headless "任务"` | 脚本 / CI，一次问答退出 |
| ACP | `pnpm run demo:acp` 或 ACP 包 | 自动化客户端，JSON-RPC |
| SDK | Python `DeepSeekHarness` 或 TS JSON-RPC 客户端 | 宿主进程拉起 harness 子进程 |

同一棵插件树可以按 profile 加减层。Web 多 `dsh-web-app`；headless 多一次性 runner、没有 HTTP 服务。

```mermaid
flowchart LR
  subgraph faces [四张产品脸]
    Web["dsh web"]
    Headless["dsh --profile headless"]
    ACP["ACP JSON-RPC"]
    SDK["Python / TS SDK"]
  end
  Boot["app-boot.boot()"]
  Tree["同一棵 Cordis 插件树"]
  Web --> Boot
  Headless --> Boot
  ACP --> Boot
  SDK --> Boot
  Boot --> Tree
```

差别在最外层 bundle 和传输，不在「再写一套 loop」。

### 4. 语言与仓库角色（只记职责）

| 区域 | 技术 | 职责 |
|---|---|---|
| `packages/*/*` | TypeScript | 全部运行时插件 |
| `apps/cli` | TypeScript | `dsh` 参数解析 + 按 profile 启动 |
| `apps/web` + `packages/client/*` | React / Vite | 浏览器壳 |
| `vendor/` | TypeScript | 钉死的 Cordis 源码副本 |
| `native/landlock-run` | C11 | Linux 子进程沙箱启动器 |
| `python/sdk*` | Python | 子进程 JSON-RPC 客户端 + 打包运行时 |
| `website/` | VitePress | 文档站（投影 `docs/` 一部分） |
| `.agents/skills/` | Markdown + 脚本 | 仓库级 Skill（含 `xc-code-flow`） |

### 5. 你要改代码时先读哪

改 `packages/` 之前读 [`docs/architecture.md`](../docs/architecture.md)（中文 [`architecture.zh.md`](../docs/architecture.zh.md)）。不懂 Cordis 先读 [`docs/cordis-primer.zh.md`](../docs/cordis-primer.zh.md)。贡献纪律在根 [`AGENTS.md`](../AGENTS.md)。

## 必读（本模块只这三份）

1. 根 [`README.md`](../README.md) 产品段
2. [`docs/architecture.zh.md`](../docs/architecture.zh.md) 开篇到「Profiles and bundles」
3. [`docs/glossary.zh.md`](../docs/glossary.zh.md) 里查：plugin、profile、bundle、capability seam、skill

## 动手

- 打开 `docs/architecture.zh.md`，用自己的话写三句：插件树从哪来、loop 是不是内核、新功能默认加在哪。
- 在本机终端执行 `pnpm dsh --help`，对照四张脸找出对应子命令 / profile。

## 自检

- [ ] 能向别人解释：为什么改循环要更新 architecture，而加一个工具通常不用。
- [ ] 能指出 Skill 和 Cordis 插件各在哪个目录。
- [ ] 不把 `xc-code-flow` 说成「已经是框架插件」。

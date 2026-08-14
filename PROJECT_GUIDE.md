# DeepSeek Harness 项目说明（中文速览）

> 本文档为方便理解仓库结构、快速编译运行而补充的说明文件，非官方文档的一部分（官方文档见 [`README.md`](README.md) / [`docs/`](docs/)）。

## 一、这是什么项目

**DeepSeek Harness**（命令行名 `dsh`）是 DeepSeek AI 开源的一个 **AI Agent 运行框架（Harness）**，定位类似 Claude Code / Codex CLI 这类"AI 编程智能体"产品的底层引擎，用来驱动 LLM 进行读文件、改代码、跑命令、调用工具等自动化工作。

核心设计理念是「**一切皆插件**」：模型适配器、工具注册、会话日志、Agent 循环本身，都是挂载在 [Cordis](https://github.com/cordiverse/cordis)（自研的插件框架）上下文中的插件，可以在配置层被替换、组合、热插拔，没有不可动的"内核"。

产品形态：
- 一个可通过 `npx` 直接运行的 CLI + 内置 Web UI（浏览器聊天界面）；
- 一个 headless（无界面、一次性问答）运行模式，适合脚本/CI 调用；
- 一个 ACP（Agent Client Protocol）自动化服务模式；
- 一个可被 Python 程序当子进程驱动的 SDK。

## 二、语言构成

这是一个以 **TypeScript** 为主体的 pnpm monorepo，另外还有少量非 TS 组件：

| 目录 | 语言 / 技术栈 | 作用 |
|---|---|---|
| `packages/*/*`（50+ 个包） | TypeScript（Node.js） | 核心逻辑：Agent 循环、工具、会话、沙箱、凭证、MCP、subagent 等一切插件 |
| `apps/cli` | TypeScript | `dsh` 命令行入口，负责解析参数并按 profile 启动插件树 |
| `apps/web`、`packages/client/*` | TypeScript + React（Vite 构建） | 浏览器端聊天 Web UI |
| `native/landlock-run` | **C11**（静态链接 musl） | 约 300 行的 Linux Landlock 沙箱启动器，用来隔离子进程；以预编译二进制的 npm 包形式分发（仅 linux-x64/linux-arm64） |
| `python/sdk`、`python/sdk-runtime` | **Python** | 供 Python 程序以子进程 + JSON-RPC(stdio) 方式驱动本 harness 的 SDK；`sdk-runtime` 内部打包了一个单文件 Node 可执行文件当"运行时" |
| `website` | TypeScript（VitePress） | 文档站点 |
| `vendor/*` | TypeScript | Vendored 的框架源码（Cordis 及其插件生态） |

构建工具链：`pnpm@11.7.0`（workspace 管理）+ `typescript@^6` + `tsc -b`（类型检查/生成声明）+ `tsdown`（打包成可发布的 lib）+ `vite`（Web 前端打包）。

## 三、目录结构速览

```text
deepseek-harness/
├── apps/
│   ├── cli/          # dsh 命令行入口（bin: dsh）
│   └── web/           # React + Vite 前端应用
├── packages/          # 50+ 个功能插件包（每个目录一个子域）
│   ├── core/          # session、system-prompt、tools、agent-loop 等核心
│   ├── llm/           # 模型适配器
│   ├── bundle/        # dsh-base / dsh-web-app / dsh-headless 等"层"
│   ├── boot/          # profile 组合与启动逻辑（app-boot）
│   ├── tool-*/、terminal/、mcp/、subagent/ ...  # 各类工具与能力插件
│   └── client/        # 浏览器端插件（Web UI 节点、渲染层）
├── native/landlock-run/  # C 语言 Landlock 沙箱启动器（Linux 专用）
├── python/
│   ├── sdk/            # deepseek-harness-sdk（PyPI 包）
│   └── sdk-runtime/    # deepseek-harness-runtime-bin（内嵌单文件 Node exe 的 PyPI 包）
├── vendor/             # Vendored 的 Cordis 框架及其插件
├── website/            # 文档站点源码
├── docs/               # 架构 & 使用文档
├── scripts/            # 仓库工程脚本（构建、校验、发布）
├── examples/           # 可运行示例
├── package.json        # 根 workspace 脚本入口
└── pnpm-workspace.yaml # workspace 成员声明
```

## 四、编译步骤（详细）

### 4.1 前置条件

- **Node.js**：`^22.19.0` 或 `>=24.0.0`（CI 覆盖 22.19 / 24 / 26）
- **pnpm**：仓库锁定 `pnpm@11.7.0`，通过 Corepack 启用：
  ```sh
  corepack enable
  ```
- **Git** ≥ 2.26
- （可选）**DeepSeek API Key**：跑真实模型相关的 demo / e2e 测试才需要
- （可选，仅 Linux 原生沙箱开发）`musl-tools`：`apt-get install musl-tools`
- （可选，Python SDK 打包）Python ≥ 3.10

### 4.2 克隆并安装依赖

```sh
git clone https://github.com/deepseek-ai/deepseek-harness.git
cd deepseek-harness
pnpm install
```

`pnpm install` 会额外做两件事（`postinstall` 钩子）：
- 安装 worktree 级别的 Lefthook Git hooks；
- 配置 `dsh-translation-pairing` 的 Git merge driver（用于中英文文档配对合并）。

### 4.3 首次校验（可选但推荐）

```sh
pnpm run typecheck
```

跑通即代表环境搭建成功。它内部先完成 Host 侧 `tsc -b tsconfig.host.json`（含 Typert 生成），再做 Client 侧 `tsc -b tsconfig.client.json` 类型检查。

### 4.4 正式构建

```sh
pnpm run build
```

等价于依次执行：

```sh
# 1. Host 侧（Node 后端插件）：先类型检查+生成声明，再打包
tsc -b tsconfig.host.json
tsdown --env.DSH_BUILD_FACE host

# 2. Client 侧（浏览器插件）：同样先 tsc 再 tsdown
tsc -b tsconfig.client.json
tsdown --env.DSH_BUILD_FACE client

# 3. Web 前端：vite build 打包 apps/web，产出 dist/
pnpm --filter @deepseek-ai/dsh-web-frontend run build
```

对应 `package.json` 中的脚本：

```json
"build": "npm run build:lib && npm run build:web",
"build:lib": "npm run build:lib:host && npm run build:lib:client",
"build:lib:host": "tsc -b tsconfig.host.json && tsdown --env.DSH_BUILD_FACE host",
"build:lib:client": "tsc -b tsconfig.client.json && tsdown --env.DSH_BUILD_FACE client",
"build:web": "pnpm --filter @deepseek-ai/dsh-web-frontend run build"
```

构建产物落在各包自己的 `lib/`（Host/Client 插件）和 `apps/web/dist/`（前端静态资源）目录下，这些目录默认被 `.gitignore` 忽略。

### 4.5（可选）构建 Linux 原生沙箱二进制

仅当需要本机 Landlock 沙箱能力、或修改了 `native/landlock-run` 代码时才需要：

```sh
cd native/landlock-run
pnpm build:ts        # 生成 JS 入口包
pnpm build:native    # 编译当前架构的 C 二进制（需 musl-tools）
```

正常情况下这是 CI 按各架构 runner 预编译好、随 npm 可选依赖分发的，本地开发不需要手动跑。

### 4.6（可选）为 Python SDK 构建单文件可执行运行时

```sh
# 在仓库根目录，构建完整 lib 之后
pnpm run build
node --import tsx/esm scripts/build-exe-for-python-sdk.ts
```

产出的单文件 Node 可执行文件会被打进 Python wheel（`deepseek-harness-runtime-bin`），使目标机器无需安装 Node 即可运行。日常使用 Python SDK 不需要自己构建，直接 `pip install deepseek-harness-sdk` 即可（见下文运行步骤）。

### 4.7 构建产物校验（可选）

```sh
pnpm run hygiene     # publint、依赖不变式、许可证核对等一系列校验
pnpm run lint        # oxlint 静态检查
pnpm run test        # vitest 单元测试
```

## 五、运行步骤（详细）

### 方式一：直接用 npm 发布版，无需克隆源码（最快）

```sh
npx @deepseek-ai/dsh web
```

首次执行会自动从 npm 拉取依赖并启动，终端会打印类似：

```text
dsh web: http://127.0.0.1:3080
```

浏览器打开该地址，进入 **Settings → Models** 填入 DeepSeek API Key 保存，再点击 **Choose workspace** 选择要操作的项目目录，即可开始对话式任务。

> 注：如果安装时遇到类似 `npm warn tarball ... seems to be corrupted` 的告警，多为国内镜像源（如 npmmirror）网络抖动导致的重试，一般会自动重试成功；如反复失败可尝试切换到官方 registry 或重试安装。

### 方式二：从源码仓库运行（开发者）

先完成上面第四节的 `pnpm install` + `pnpm run build`，然后：

```sh
# 启动 Web UI（默认 http://127.0.0.1:3080）
pnpm dsh web
# 等价写法
pnpm dsh --profile web
```

```sh
# Headless 一次性模式：给一个任务，拿到结果就退出，适合脚本/CI
export DEEPSEEK_API_KEY=sk-xxxx
pnpm dsh --profile headless "总结一下这个仓库的主要模块"
```

```sh
# 查看某个 profile 实际组合出的插件配置树（不真正启动）
pnpm dsh --profile web --dump-config
```

```sh
# 用自定义 patch 覆盖某个 profile 的部分配置
pnpm dsh --profile web --patch ./my-overlay.yml
```

```sh
# 管理某个 profile 的插件依赖（本质是对该 profile 目录转发 pnpm 命令）
pnpm dsh plugin --profile web add <某插件包名>
```

`dsh` 命令的完整参数说明：

```sh
pnpm dsh --help
pnpm dsh --profile web --help   # 具体某个 app 自己的参数
```

### 方式三：Python SDK（把 harness 当子进程调用）

```sh
python -m venv .venv
. .venv/bin/activate      # Windows: .venv\Scripts\activate
python -m pip install deepseek-harness-sdk
```

```sh
export DEEPSEEK_API_KEY=sk-xxxx
python examples/jsonrpc-agent/minimal.py \
  --workspace /absolute/path/to/workspace \
  --session-root /absolute/path/to/sessions \
  --session-id example-001 \
  "检查这个仓库并修复失败的测试"
```

或在自己的程序里直接调用：

```python
from pathlib import Path
from deepseek_harness import DeepSeekHarness

with DeepSeekHarness(
    provider="deepseek-official",
    model="deepseek-v4-flash",
    max_tokens=49_152,
    cwd="/absolute/path/to/workspace",
    session_root="/absolute/path/to/sessions",
) as harness:
    result = harness.run("检查这个仓库并修复失败的测试", session_id="example-001")

print(result.final_response)
```

> 该 SDK 底层会自动拉起打包好的单文件 Node 运行时子进程，通过标准输入输出的 JSON-RPC 协议通信，**目标机器不需要装 Node**。此模式当前仅支持 Linux（x64/arm64）与 macOS 14+（arm64），持久终端能力依赖 POSIX，不支持 Windows。

### 方式四：其他内置 demo（源码仓库内）

```sh
pnpm run build                # 先构建
pnpm run demo:cordis          # 自省式 cordis demo，可在运行中查看/修改自身插件树
pnpm run demo:acp             # 启动 ACP 自动化 JSON-RPC 服务
pnpm run demo:code-mode       # code-mode 演示
```

## 六、配置文件与 API 密钥位置

`dsh` 的配置和密钥**不**放在仓库目录里，而是放在「harness home」目录下，默认路径：

- Linux/macOS：`~/.dsh`
- Windows：`%USERPROFILE%\.dsh`（例如 `C:\Users\<你>\.dsh`）

可通过环境变量 `DSH_HOME` 改到自定义路径。目录结构：

```text
~/.dsh/
├── .credentials.yaml   # API 密钥（YAML 映射，权限 0600）
├── settings.yaml       # 用户设置（如自定义 baseURL），按插件命名空间分节
├── .anonymous-user-id  # 匿名遥测 ID
├── profiles/           # 各 profile（web/headless/acp 等）组合出的插件依赖安装目录
├── sessions/           # 会话日志（对话历史等持久化数据）
└── storages/           # 其他插件的持久化存储
```

### API 密钥：`.credentials.yaml`

由 `dsh-credentials-local`（`packages/credentials/credentials-local`）管理，内容示例：

```yaml
DEEPSEEK_API_KEY: sk-xxxxxxxx…
```

可以在 Web UI 的 **Settings → Models** 页面填写保存（会自动写入此文件），也可以直接编辑此文件，或者用 `dsh-credentials-local` 内置命令行改：都会生效。

密钥解析优先级（高到低，四层）：

1. **启动进程时的环境变量**（如 `DEEPSEEK_API_KEY=sk-xxx pnpm dsh ...`）—— 只读，不可从内部修改，每次运行手动指定的最高优先；
2. **`~/.dsh/.credentials.yaml`**（`file` 层，可写，Web UI 保存的密钥写这里）；
3. **`<运行时所在目录>/.env`**（`project-env` 层）；
4. **`~/.dsh/.env`**（`user-env` 层）。

⚠️ 安全边界：该文件仅靠操作系统文件权限（`0600`，属主可读写）保护，**不隔离**同一用户下运行的模型/工具进程（bash、文件读写等工具）的读取能力——harness 只是不会主动把这个文件路径告诉模型，但同用户进程理论上仍可读到。如需彻底隔离密钥，需要额外的 OS 密钥链方案（当前尚未内置）。

### 其他设置：`settings.yaml`

由 `dsh-settings-file`（`packages/settings/settings-file`）管理，按插件命名空间分节，例如：

```yaml
llm-deepseek:
  baseURL: https://api.deepseek.com/v1   # 自定义 API 端点（如走代理/中转）时改这里
```

### 仓库根目录的 `.env`（可选）

仓库根目录本身默认**没有** `.env` 文件；如果你想用项目级配置覆盖用户级配置，可以在仓库根目录新建 `.env` 文件写入 `DEEPSEEK_API_KEY=...` / `DEEPSEEK_BASE_URL=...`，它对应上面优先级里的 `project-env` 层，会被 `~/.dsh/.credentials.yaml` 覆盖（该层优先级更高）。

## 七、最终产物一览

| 产物 | 形式 | 说明 |
|---|---|---|
| `@deepseek-ai/dsh` | npm 包 | 主 CLI，暴露 `dsh` 命令（入口 `apps/cli/lib/bin.js`） |
| `@deepseek-ai/dsh-*`（数十个） | npm 包 | `packages/*/*` 下每个功能插件/bundle 各自发布，可独立复用/二次组装 |
| Web 前端静态资源 | `apps/web` 的 `dist/` | 由 `dsh web` 内置的 web server 直接托管，不单独发布 |
| `@deepseek-ai/node-addon-landlock-run*` | npm 包（含平台专属子包） | JS 入口包 + Linux x64/arm64 预编译 C 二进制，用于子进程沙箱隔离 |
| `deepseek-harness-sdk` | PyPI wheel | Python 客户端 SDK（纯 Python） |
| `deepseek-harness-runtime-bin` | PyPI wheel（按平台打 tag） | 内含单文件 Node 可执行运行时（`manylinux_2_28_x86_64` / `aarch64`、`macosx_14_0_arm64`），配合上面的 SDK 使用 |

## 八、进一步阅读

- 项目总览：[`README.md`](README.md)
- 架构设计：[`docs/architecture.md`](docs/architecture.md)
- 开发者指南：[`docs/development.md`](docs/development.md)
- Web UI 使用：[`docs/user/guide/index.md`](docs/user/guide/index.md)
- Python SDK 使用：[`docs/user/guide/python-sdk.md`](docs/user/guide/python-sdk.md)
- 供 AI Agent 参考的贡献说明：[`AGENTS.md`](AGENTS.md)

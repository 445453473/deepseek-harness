# m01 · 仓库、构建、运行

**阶段 A。** 迁自原 `PROJECT_GUIDE` 第三～五节，并补上源码启动约束。

## 目标

能从零安装、typecheck、用源码拉起 Web / headless，并说清 `lib/` 是怎么来的。

## 知识点

### 1. 目录怎么记

```text
deepseek-harness/
├── apps/cli                 # dsh bin
├── apps/web                 # Vite 前端
├── packages/<group>/<pkg>   # 运行时包，npm 名 @deepseek-ai/dsh-<pkg>
├── vendor/                  # Cordis 钉死副本（改它走 vendor/README 同步流程）
├── native/landlock-run      # C 沙箱，日常开发通常不用本机编
├── python/                  # SDK + 内嵌 Node 运行时
├── docs/                    # 官方架构与参考（有字数预算、中英配对）
├── examples/                # 可运行 cordis.yml 叶子
├── scripts/                 # 仓库闸门与生成器
├── website/                 # 文档站
├── .agents/skills/          # 项目 Skill
└── learn/                   # 本学习目录（非官方）
```

包分组职责表在 [`packages/README.md`](../packages/README.md)，不要在笔记里再抄一份完整清单。

### 2. 源码面 vs 产物面

静态检查和单测走 tsconfig `paths` 指到 `src/`。真正用 Node 跑配置子进程时吃的是各包 `lib/`。两面不要混：没 build 就去跑依赖 `lib/` 的脚本会失败。

```text
源码面（日常改代码）          产物面（配置子进程 / 发布）
  src/*.ts  ← tsconfig paths      lib/*.js  ← tsc + tsdown
  pnpm dsh  ← node --import tsx   node lib/bin.js（普通 Node，无 tsx）
  vitest 解析到 src               包 bin / Python runtime-bin 吃这里
```

源码启动 CLI：`node --import tsx/esm`（`pnpm dsh` 走这条）。模块必须是 ESM。不要假设 Node 原生 TypeScript 模式在本仓库引擎范围内可用。

### 3. 前置

- Node `^22.19 || >=24`（CI 还有 26）
- pnpm 锁定 `11.7.0`：`corepack enable`
- Git ≥ 2.26
- 真模型：`DEEPSEEK_API_KEY`（e2e / demo 才硬要）
- Linux 编 Landlock：`musl-tools`（可选）
- Python SDK 打包：Python ≥ 3.10（可选）

### 4. 安装与校验

```sh
pnpm install
pnpm run typecheck
```

`pnpm install` 的 postinstall 会装 Lefthook，并配置文档中英配对的 merge driver。

`typecheck`：先 Host `tsc -b tsconfig.host.json`（含 Typert 生成），再 Client `tsc -b tsconfig.client.json`。

### 5. 正式构建

```sh
pnpm run build
```

等价于：

```sh
tsc -b tsconfig.host.json
tsdown --env.DSH_BUILD_FACE host
tsc -b tsconfig.client.json
tsdown --env.DSH_BUILD_FACE client
pnpm --filter @deepseek-ai/dsh-web-frontend run build
```

产物：各包 `lib/` + `apps/web/dist/`，均 gitignore。

日常改 TypeScript、用 `pnpm dsh` 源码启动，**不必每次全量 build**。需要跑「吃 lib 的配置子进程」或发布路径时再 build。

### 6. 可选构建

| 场景 | 命令 |
|---|---|
| 改了 Landlock C 源 | `native/landlock-run` 下 `pnpm build:ts` + `pnpm build:native` |
| 给 Python wheel 打单文件 Node | 先 `pnpm run build`，再 `node --import tsx/esm scripts/build-exe-for-python-sdk.ts` |
| 质量闸门（按需，勿当默认全套） | `pnpm run lint` / `pnpm run test` / `pnpm run hygiene` |

CI 才扛全量和平台矩阵。本地只跑覆盖你改动的那一层，见 [`.agents/skills/dsh-pre-push-checks/SKILL.md`](../.agents/skills/dsh-pre-push-checks/SKILL.md)。

### 7. 四种运行方式

**发布版（不克隆）：**

```sh
npx @deepseek-ai/dsh web
```

打开打印的 `http://127.0.0.1:3080`，Settings → Models 填 key，Choose workspace 选目录。

**源码 Web：**

```sh
pnpm dsh web
# 或
pnpm dsh --profile web
```

本仓库便捷脚本：`tool/restart-web.bat`（先腾 3080 再拉起）。

**Headless：**

```sh
# Windows PowerShell
$env:DEEPSEEK_API_KEY="sk-xxxx"
pnpm dsh --profile headless "总结一下这个仓库的主要模块"
```

**看清实际插件树（不启动服务）：**

```sh
pnpm dsh --profile web --dump-config
```

**叠加自己的 patch：**

```sh
pnpm dsh --profile web --patch ./my-overlay.yml
```

**给某 profile 装 Cordis 插件：**

```sh
pnpm dsh plugin --profile web add <包名>
```

这和把 Skill 拷进 `.agents/skills` 不是一条路。

### 8. 仓库里的 demo

```sh
pnpm run demo:cordis    # 运行中看/改自身插件树
pnpm run demo:acp       # ACP 服务
pnpm run demo:code-mode
```

都要 key（或按文档自跳过）。

## 必读

- [`docs/development.zh.md`](../docs/development.zh.md) 日常工作流与 TS 工程布局
- [`apps/cli`](../apps/cli/) 的 README（`dsh` 参数）
- 根 [`package.json`](../package.json) 的 `scripts` 段（对照，不要背）

## 动手

1. `pnpm install` + `pnpm run typecheck`。
2. `pnpm dsh web`，选 **本仓库根** 当 workspace（后面 Skill 依赖这个）。
3. 另开终端 `pnpm dsh --profile web --dump-config`，保存一份，m04 要用。

## 自检

- [ ] 能说明 `tsc -b` 和 `tsdown` 各产出什么。
- [ ] 能说明什么时候必须 build、什么时候 `pnpm dsh` 即可。
- [ ] 能独立拉起 Web，并找到 `--dump-config` 输出里的 `dsh-base` 行。

# m09 · 产物、SDK、ACP

**阶段 E。** 迁自原第七节与运行方式三，补上「对外接口吃哪棵树」。

## 目标

说清 npm / PyPI / 原生包各是什么；Python SDK 和 `dsh web` 是否同一进程（不是）。

## 知识点

### 1. 发布产物

| 产物 | 形式 | 说明 |
|---|---|---|
| `@deepseek-ai/dsh` | npm | 主 CLI，入口 `apps/cli` 编出的 bin |
| `@deepseek-ai/dsh-*` | npm | 各功能包 / bundle，可二次组装 |
| Web 静态资源 | `apps/web/dist/` | 由 `dsh web` 托管，不单独当产品发布 |
| `@deepseek-ai/node-addon-landlock-run*` | npm + 平台子包 | Linux x64/arm64 预编译 C 启动器 |
| `deepseek-harness-sdk` | PyPI | 纯 Python 客户端 |
| `deepseek-harness-runtime-bin` | PyPI（按平台 tag） | 内嵌单文件 Node，给 SDK 拉起子进程 |

日常学框架：源码 + `pnpm dsh` 即可。碰发布/打包再看 `scripts/` 与各包 `package.json` 的 `files` 字段。

### 2. Python SDK

```sh
python -m venv .venv
.venv\Scripts\activate
python -m pip install deepseek-harness-sdk
```

```python
from deepseek_harness import DeepSeekHarness

with DeepSeekHarness(
    provider="deepseek-official",
    model="deepseek-v4-flash",
    max_tokens=49_152,
    cwd=r"E:\path\to\workspace",
    session_root=r"E:\path\to\sessions",
) as harness:
    result = harness.run("检查这个仓库并修复失败的测试", session_id="example-001")
print(result.final_response)
```

仓库示例：`examples/jsonrpc-agent/minimal.py`。

要点：

- 底层拉起**打包好的 Node 单文件**，stdio 上走 JSON-RPC。目标机不必先装 Node。
- 当前文档承诺：Linux x64/arm64、macOS 14+ arm64。持久终端依赖 POSIX，**不支持 Windows**。
- 这是 **另一棵已组合的运行时**，不是 attach 到你正在跑的 `dsh web`。

官方：[`docs/user/guide/python-sdk.zh.md`](../docs/user/guide/python-sdk.zh.md)。协议：`packages/sdk/`。

### 3. ACP

Agent Client Protocol：**自动化** JSON-RPC 服务，给人写的编辑器/脚本连，不是浏览器聊天页。

```sh
pnpm run demo:acp
```

包：`packages/acp/`。和 Web 的差别：无 GUI host，协议与生命周期按 ACP 规范。

### 4. 和 Web / headless 怎么选

| 需求 | 用 |
|---|---|
| 自己点、看 UI、装社区插件 | `dsh web` |
| CI / 一条命令出结果 | `headless` |
| 从 Python/TS 宿主驱动 | SDK / JSON-RPC |
| 给外部 IDE 自动化 | ACP |

四条路都是「boot 一棵 Cordis 树」，差别在最外层 bundle 和传输。

```mermaid
flowchart LR
  Py["你的 Python 进程"]
  Bin["deepseek-harness-runtime-bin<br/>单文件 Node"]
  RPC["stdio JSON-RPC"]
  Tree["内部 dsh 插件树"]
  Home["SDK 自己的 session_root<br/>≠ 正在跑的 dsh web"]
  Py --> Bin
  Bin --> RPC
  RPC --> Tree
  Tree --> Home
```

## 必读

- [`docs/user/guide/index.zh.md`](../docs/user/guide/index.zh.md) 或英文 user guide
- [`packages/sdk/README.md`](../packages/sdk/README.md)
- [`packages/acp/README.md`](../packages/acp/README.md) 扫职责即可

## 动手

- 读 `examples/jsonrpc-agent/minimal.py` 的参数：`workspace` / `session-root` / `session-id` 各对应框架哪块。
- 若在 Linux/mac 有环境，跑一次 minimal；Windows 上只读代码，记下「为什么本机不能跑 SDK」。

## 自检

- [ ] 能画出：你的 Python 进程 → runtime-bin → 内部 dsh 插件树。
- [ ] 能说明 SDK 会话目录和 Web 的 `$DSH_HOME/sessions` 不是自动同一处。
- [ ] 不把 ACP demo 说成「又一个 Web UI」。

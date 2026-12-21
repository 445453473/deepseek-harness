---
name: 0-init-env
user-invocable: true
description: "从固定 xc_spce_info.json 生成 change.yaml 并初始化本地代码环境；首次拉取 client、server 及其子模块，本地环境已就绪则跳过。"
---

> DSH：本技能可单独调用。技能包根是本文件向上两级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


## 输入参数

```text
0-init-env [--force] [--update]
```

| 参数       | 必填 | 说明                                                                       |
| ---------- | ---- | -------------------------------------------------------------------------- |
| `--force`  | 否   | 环境目录非 git 仓库时强制清空后重新 clone；仅作用环境侧。                  |
| `--update` | 否   | 已存在 git 仓库时执行 `git pull --rebase` 与递归子模块更新；仅作用环境侧。 |

`--force` / `--update` 透传给 `xc/tools/init_xcodedev.py`。不得支持 `--input`、`--profile`、`--module` 或 `--force-input`。

需求来源、游戏 ID 和 profile 只来自 `doc/xc_spce_info.json`。本命令不接收或询问需求文档、profile、module 或 game key；不下载或转换需求文档。

## 固定配置

配置文件 `doc/xc_spce_info.json` 是需求初始化的唯一事实源
运行基线生成脚本后，`xtemp/change.yaml` 必须包含：

```yaml
project_profile: <profile>
game_info:
  game_id: <game_id>
  client_res_id: <client_res_id>
  game_name: <game_name>
  game_key: <game_key>
  play_key: <play_key>
  logic_series: <logic_series>
  logic_game: <logic_game>
spec_info:
  spec_path: <spec_path>
```

配置缺失、JSON 无效、`spec_path` 不是本地目录、`game_id` / `project_profile` 为空时立即中止，不得回退到交互选择或已有环境推断。

## 执行

1. **宿主检查**：当前跑在 DeepSeek Harness，不检查、不安装 OpenCode CLI，也不读取 OpenCode 配置。
2. **确保 profiler 目录**：优先运行：

```bash
 py -3 xc/tools/common/tool-common-ensure-profiler-dir.py
```

该步骤幂等创建 `xtemp/profiler-usage-result/` 与 `reports/` 子目录。

3. **初始化代码环境**：从 `xc/profiles/xcode_versions.yaml` 读取仓库地址和版本，固定落到 `xcodeDev/game/`；不读取玩法 profile。已有仓库先检查工作区，有未提交改动则停止；按清单对齐版本及子模块，未指定版本跟随远端默认分支。

```bash
py -3 xc/tools/init_xcodedev.py [--update] [--force]
```

4. **生成 change 基线**：

```bash
 py -3 xc/tools/spec-clarify/tool-sc-bootstrap-change.py
```

该步骤覆盖写入 `xtemp/change.yaml`，并严格检查模板路径；失败则中止。`game_info.game_id` 是唯一游戏 ID，`spec_info.spec_path` 是唯一需求目录。需要检查客户端知识库目录时传 `--template-id <id>`，仅用于目录检查。

5. 不写 phase 标记；阶段跟踪由 `1-spec` 产物完成后写入 `clarified`。命令入口不直接执行 git 操作。

## 输出

- `xtemp/profiler-usage-result/` 与 `reports/` 子目录：profiler 基础目录（幂等创建）。
- OpenCode CLI：已存在或由 npm 全局安装并通过 PATH 检测。
- `xtemp/change.yaml`：固定配置生成的 change 基线（客户端模板 ID 为 `project_info.baseline_game_id`，缺省 `10001`）。
- 环境已就绪时：打印 `✅ 本地环境已就绪: <base>`。
- 环境初始化时：透传脚本的 clone、更新与子模块进度。
- 报告固定的 `project_profile`、`game_info.game_id`、`game_info.game_key`、`game_info.play_key` 与 `spec_info.spec_path`，供下游 `1-spec` 使用。

## 约束

- 不读取或写入 `xtemp/source_doc.md`。
- 不接受或询问玩家输入的需求来源，不拉取飞书或转换 Word。
- `game_info.game_key` 由固定 JSON 原样写入，供服务端身份 / 协议命名使用；不由流程推导。
- `game_info.play_key` 由固定 JSON 原样写入，供客户端类名 / 包名前缀使用；缺省时客户端才回落 `game_key`。禁止用 `play_key` 改服务端。
- `change.yaml` 只能由 `xc/tools/spec-clarify/tool-sc-bootstrap-change.py` 从固定 JSON 生成。
- `change.yaml` 落点始终是 `xtemp/change.yaml`；不使用仓库根 `xtemp/`。
- 不读取、写入、打印或传递 `opencode.json`、`.opencode/opencode.json` 及其他 OpenCode 配置文件；不得暴露其中的 API Key。

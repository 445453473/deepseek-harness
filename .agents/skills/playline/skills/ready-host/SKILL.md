---
name: ready-host
user-invocable: true
description: "补齐工作区默认配置，初始化本地代码环境，并生成 run/change.yaml；首次拉取 client、server 及其子模块，本地环境已就绪则跳过。"
---

> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把工作区联接目录、`.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


## 输入参数

```text
ready-host [--force] [--update]
```

| 参数       | 必填 | 说明                                                                       |
| ---------- | ---- | -------------------------------------------------------------------------- |
| `--force`  | 否   | 环境目录非 git 仓库时强制清空后重新 clone；仅作用环境侧。                  |
| `--update` | 否   | 已存在 git 仓库时执行 `git pull --rebase` 与递归子模块更新；仅作用环境侧。 |

`--force` / `--update` 透传给 `scripts/init_xcodedev.py`。不得支持 `--input`、`--profile`、`--module` 或 `--force-input`。

需求来源、玩法身份和 profile 只来自工作区 `req/xc_spce_info.json`。本命令不下载飞书或转换 Word。`spec_path` 已有编号卡时保持原样；没有编号卡但有原文时，确认配置后先执行 `/structure-spec`。`/playline` 启动时会自动执行本步骤，不必先单独调用。只有单独复查身份，或使用 `--force` / `--update` 重拉工程时，才手动执行 `/ready-host`。

## 固定配置

技能包默认配置在 `defaults/`。工作区 `req/xc_spce_info.json` 是需求初始化的唯一事实源。
运行基线生成脚本后，`run/change.yaml` 必须包含：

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

先把技能包默认文件补进工作区。工作区已有的文件保持原样。`设计文档` 不属于默认配置，不复制，工作区里已有的也删掉。补齐后再对照实际文件；仍缺配置、需求目录或必填字段时，停下来让用户补。文件齐了之后，若尚未确认，或身份文件在确认后又改过，才问用户当前配置是不是已经修改完成。已经确认且文件未改时直接继续。

## 执行

1. **宿主检查**：当前跑在 DeepSeek Harness，不检查、不安装外部 CLI，也不读取外部配置。
2. **补齐并核对工作区默认文件**：

```bash
py -3 <技能包根>/scripts/common/tool-common-seed-workspace.py
```

该步骤把技能包 `defaults/` 里工作区还没有的文件复制到 `<工作区>/req/`。已有文件不覆盖。`设计文档` 目录不复制，并删除工作区里的 `req/设计文档`。然后检查 `req/xc_spce_info.json`、`project_profile`、`game_id`、`spec_path`。`spec_path` 没有编号卡时，只要 `req/source/requirement.md` 或 `source/requirement.md` 存在，就不因需求目录缺失而失败。

- 退出码 2：把缺失项告诉用户，等待补齐后重新运行本脚本。
- 退出码 0：配置已经确认且身份文件未改，直接继续后面的步骤。
- 退出码 3：文件已经齐，但尚未确认，或确认后身份文件又改过。把脚本打印的 `project_profile`、`game_id`、`spec_path` 展示给用户，并询问：「当前配置是不是已经修改完成？」用户还要改时等待其改完，再不带参数重跑本脚本并再次询问。用户确认已改好或就用当前配置后，才执行：

```bash
py -3 <技能包根>/scripts/common/tool-common-seed-workspace.py --config-confirmed
```

确认通过前，不要拉工程，不要生成 `run/change.yaml`。

确认后先运行：

```bash
py -3 <技能包根>/scripts/brief/tool-sc-structure-status.py
```

- 退出码 0：`spec_path` 已有编号卡，保持原样。
- 退出码 4：读取并执行 `skills/structure-spec/SKILL.md`。基线确认和待确认问题必须用 `ask_user_question`。发布完成后再继续。
- 退出码 2：停下来让用户补原文或编号卡。

3. **初始化代码环境**：从 `profiles/xcode_versions.yaml` 读取仓库地址和版本，固定落到 `xcodeDev/game/`；不读取玩法 profile。已有仓库先检查工作区，有未提交改动则停止；按清单对齐版本及子模块，未指定版本跟随远端默认分支。

```bash
py -3 <技能包根>/scripts/init_xcodedev.py [--update] [--force]
```

第一次执行这条命令就申请 `sandbox_permissions: danger-full-access`，理由写明 clone 需要 git 读取本机凭据并创建 sh 管道。当前「工作区内修改」会把子进程降到 Low integrity，git 的 HTTPS 和 sh 管道会失败，不要先在沙箱里试一次。用户还没确认配置时，脚本退出码 3，回到上一步询问。

4. **生成 change 基线**：

```bash
py -3 <技能包根>/scripts/brief/tool-sc-bootstrap-change.py
```

该步骤覆盖写入 `run/change.yaml`，并严格检查模板路径；失败则中止。`game_info.game_id` 是唯一游戏 ID，`spec_info.spec_path` 是唯一需求目录。需要检查客户端知识库目录时传 `--template-id <id>`，仅用于目录检查。

5. 不写 phase 标记；阶段跟踪由 `brief` 产物完成后写入 `clarified`。命令入口不直接执行 git 操作。

## 输出

- `<工作区>/req/`：默认配置和需求文件；已有文件保持原样。
- `run/change.yaml`：固定配置生成的 change 基线（客户端模板 ID 为 `project_info.baseline_game_id`，缺省 `10001`）。
- `run/profiler-usage-result/` 只在 profiler 或 `/play-profile` 真正写入 trace 或报告时创建。
- 环境已就绪时：打印 `✅ 本地环境已就绪: <base>`。
- 环境初始化时：透传脚本的 clone、更新与子模块进度。
- 报告固定的 `project_profile`、`game_info.game_id`、`game_info.game_key`、`game_info.play_key` 与 `spec_info.spec_path`，供下游 `brief` 使用。

## 约束

- 不读取或写入 `run/source_doc.md`。
- 不拉取飞书或转换 Word。原文转编号卡只走 `/structure-spec`。
- `game_info.game_key` 由固定 JSON 原样写入，供服务端身份 / 协议命名使用；不由流程推导。
- `game_info.play_key` 由固定 JSON 原样写入，供客户端类名 / 包名前缀使用；缺省时客户端才回落 `game_key`。禁止用 `play_key` 改服务端。
- `run/change.yaml` 只能由 `scripts/brief/tool-sc-bootstrap-change.py` 从固定 JSON 生成。
- 身份文件落点始终是当前会话工作区的 `run/change.yaml`。
- 不读取、写入、打印或传递外部配置文件；不得暴露其中的 API Key。

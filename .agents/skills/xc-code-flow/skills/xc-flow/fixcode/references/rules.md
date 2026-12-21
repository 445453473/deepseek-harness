# fixcode 规则

对话修 bug 的细则。写法认共享知识库。本目录不存放知识正文。

## 1. 本次目标：传入优先，没传再读本地

先认本次调用里已经写明的字段，再拿本地补没写的。两边不一样时用本次写明的，不用本地把已经点名的目标盖回去。

本次传入，有则优先：

- `--profile`、`--module`、`--series`、`--lane`
- 原话里点名的 profile、game_id、系列、玩法名、需求目录
- 编译命令、报错路径、堆栈、终端任务名里的 `--game`、`--series`、`src/game_<series>`、`<game>_server`

点名不限对话原句。上列任一处写明了目录或游戏，就是本次点名。它和 `change.yaml` 或 `xc_spce_info.json` 不一致时，停下来问按哪一边。问清楚之前不改另一边的目录，也不拿本地玩法去落知识库里「补到系列」的写法。不一致还没问清时提出的改法，用户随后说可以，仍然不算改点名。

本地只补本次没点名的字段，顺序固定：

1. `xtemp/change.yaml`
2. `doc/xc_spce_info.json`

点名要对得上现有材料，不另造一张对照表：

- profile：`xc/profiles/index.yaml` 里的名字
- 玩法：`xc/profiles/<profile>/games/*.yaml` 的 `game_id`、`game_name`、`logic_series`、`logic_game`
- 需求目录：`doc/` 下的目录名
- 系列目录：该 profile 的 `server.code_root` 下 `src/game_<series>`

对上了就用这一边。本地仍是云南麻将、本次点名川麻时，知识库、代码目录、第 1 步需求都按川麻解。点名对不上任何一项时停下来问，不用本地目标顶上。

`knowledge_root`、`server.code_root`、`client.code_root` 读对上的 `xc/profiles/<project_profile>/profile.yaml`。玩法层目录用该玩法 yaml 的 `logic_series`、`logic_game` 填 profile 里的 `{series}`、`{game}`。

## 2. 知识库

索引不写死牌类。`lane` 是 `server` 或 `client`：

```text
{knowledge_root}/frameworks/<lane>/<project_profile>/spec-index.md
```

`knowledge_root` 缺省是 `xc/knowledge`。这份索引不存在就停，不拿另一端、另一个 profile 的索引顶。客户端若在 `frameworks/client/<project_profile>/<template_id>/` 下才有索引，`template_id` 用本次点名的，没点名则用该玩法 yaml 的 `baseline_game_id`。

分流先定搜哪一问，再只打开那一行的 `fact-*` / `how-*`。禁止按目录名搜 `base/**`。对不上任何一行就停，禁止猜下一张卡。

| 信号 | 索引里的问 |
| --- | --- |
| 场景 `FAIL`、卡住、fixture JSON | 场景测试输入 JSON |
| 其余代码问题 | 用这次问题对索引「问」列，只开对上的一行 |

改服务端代码时，除了上面这一张，再读索引里这两问：`①用父类 → ②重写 → ③自建`、`源码能搜哪、能改哪`。同一 lane 下若有 `frameworks/<lane>/_common/`，里面的禁止项照用，族文档不得放宽。

拟改的写法和这些硬卡冲突时，停下来问用户按知识库还是按这次要求。没得到选择之前不改代码。这次调用 `finish --status 待确认`，写明冲突的知识库文件和拟改的位置。

## 3. 需求和代码对不上

对照第 1 步需求。已有 `xtemp/<module>/1-spec/stages/` 就读这里；没有就读本次点名的 `doc/` 目录，没点名则用本地 `spec_path`。不打开 `2-arch`、`3-design`、`4-code`、`hld_*`、`dd_*`。

改法和需求不一致时，先记下来，再停下来问：按需求改，还是按这次说的改。没得到选择之前不改代码。`finish --status 待确认`。用户选定按这次说的改之后，照改，禁止再因需求对不上而拒绝。选定按需求改，就按需求改。

```text
py -3 <技能包根>/skills/xc-flow/fixcode/scripts/tool-fixcode-log.py req-diff --module <module> --call-log <调用日志> --requirement "<需求文件>" --requirement-text "<需求里的写法>" --change "<这次实际改法>" --files "<改动文件>"
```

记录在 `xtemp/fixcode/req-diff/`。`finish` 的 `--req-diff` 填这条路径。没有偏差就写「无」。

## 4. 按知识库校验现有代码

用户要求对照知识库看代码规不规范时走这里，不改代码。范围是用户点名的目录或文件；没点名则只查本次目标的玩法目录（profile 展开的 `game_dir`）。不扫框架目录，除非用户点名了那个目录。

对照 §2 读到的 `how-*`，以及同一 lane 的 `_common/`。只报对得上的硬卡，对不上的问不记成不符合。

```text
py -3 <技能包根>/skills/xc-flow/fixcode/scripts/tool-fixcode-log.py norm-check --module <module> --profile <profile> --knowledge "<spec-index 路径>" --scope "<检查范围>" --findings "<不符合的文件、硬卡、差异>"
```

结果在 `xtemp/fixcode/norm-check/`。没有不符合时 `--findings` 写「无」。

## 5. 拉取日志

工作目录是本次目标的 `server.code_root`。脚本读该工程自己的 `config/log_mcp.json`。

脚本在 `{server_code_root}/skills/bug-analyzer/scripts/`：`log_filter.py`、`fetch_remote_log.py`。参数说明优先该工程的 `context/log-workflow.md`，没有则用该工程 `bug-analyzer/SKILL.md` 里的远程下载步骤。Windows 用 `py -3`。先在该工程 `local_log/` 里对局号；没有再下载到同一目录，然后只看 `log_filter.py` 的过滤结果。

用户明确不要拉日志，或该工程没有这两个脚本时，调用日志里写「未拉」。不执行该工程的 `bug-analyzer` 技能，也不执行 `game-logic-generator`。

## 6. 场景对拍

用户贴场景 `FAIL`、卡住，或拿出 fixture JSON 时走这里。分流已经定为索引里「场景测试输入 JSON」那一行，分类只认那张卡，不另写一套。

按那张卡分成 JSON 档或代码档。JSON 档只改该局 fixture JSON，改完重生成无后缀二进制。代码档只改卡点名的本系列代码。两档都像，或卡上没有这一问，停下来问。用户没说修，只交卷分类，不改盘。

**禁止**用净分、`point`、`details` 当主因去改算分。**禁止**同一局既改 fixture 又改代码。

## 7. 编译

用户主动要求编译才做。在 `{server_code_root}` 里调用该工程自带的 `tool/run_py.bat` 和 `tool/build/build.py`，不读、不改 `tool/build/server-config.local.json`。

仓库根「运行任务」里按名字点选。前缀是 `import_server_tasks.py` 给该工程起的名字。清单由这个脚本导入。服务端任务变了之后，再跑一次「刷新这里的服务端任务」。

本机没有远端编译配置时，交卷写明无法校验，不把没跑的编译说成通过。

本条是工程内可选编译，**不能**代替 §8 的 `env` + `so-prep --rebuild`（验证面权威 SO 在 `5-test-rule/2-so/`）。

## 8. fixcode 修完后刷新验证面（硬）

改了服务端 Logic（含 `game_<series>` / `ai_model` / 影响 debug Logic 的源）且本次 `finish --status 完成` 时，必须立刻：

```bash
python3 <技能包根>/xc/tools/xc-test/cli.py env --module <module>
python3 <技能包根>/xc/tools/xc-test/cli.py so-prep --module <module> --rebuild
```

开轮前 `replay_ready` 移交：以 `runtime/1-env/replay-defects.json` 为清单；修完同样先 `env`（须 `replay_ready=pass`），再 `so-prep`（改了 Logic 用 `--rebuild`）。

常见硬缺（对照 `how-scenario.md` / `1-test-env-skill`）：

- **L5**：禁止在 scenario 构造里写死 `SetOperationTraceEnabled(true)`；须在 AI 开且快速结束已绑后打开（常落 `OnGameStart`）。
- **L6**：禁止在 `Init`/构造无条件 `SetQuickEndCallback`；须 `GetIsAIModel` / `IsEnabled` 为真时再绑，回调体含 `kQuick`。
- **L2/L4/L8**：`InitStep` 使用 `GetIsAIModel`；`SendMessage` 先场景 `OnHandleServerMessage`；结算记一次 `RecordHuSettlement`。
- **L7**：禁止系列 `EndGame`/`OnGameEnd` 调 `FinalizeAndReport`；上报挂框架 `MsgEndGame`。

- `--rebuild`：强制 4-code docker 再编，清掉 `5-test-rule/2-so/` 里本 `game_id` 的既有 debug Logic，再写入新 SO。
- 禁止默认 so-prep（已有 SO 只拷贝）。禁止 `--reuse-cache`。禁止手拷 `.so` 冒充。
- `<module>` 用本次 `--module` / 点名的 game_id。
- 交卷写明 `env` 的 `replay_ready`、`so-prep` 的 `so=` 与 `rebuild=true`；失败则 `finish` 记失败原因，不算修复闭环完成。
- 之后用已有用例复验：`run --rerun`（见 `6-test-fixed-skill`），不在本技能内改用例。

## 禁止

- 禁止把本目录的 `knowledge/` 当知识库
- 禁止改 `xc/knowledge/`
- 禁止用另一端、另一个 profile 的索引顶替当前这次
- 禁止用本地配置改本次编译目标或报错路径已经点名的另一个目录
- 禁止在知识库硬卡冲突时直接改代码
- 禁止因为和第 1 步需求不一致就拒绝修改
- 禁止把 `tool/run_py.bat`、`tool/build/*.py`、拉日志脚本、`config/log_mcp.json` 复制进本仓库
- 禁止修完服务端 Logic 后跳过 `env` + `so-prep --rebuild`，或用默认 so-prep / `--reuse-cache` 留着旧 `2-so`

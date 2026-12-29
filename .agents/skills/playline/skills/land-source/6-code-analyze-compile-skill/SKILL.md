> DSH：本技能可单独调用。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。

﻿---
name: 6-code-analyze-compile-skill
description: >
  写码后先做 json 取值、协议引用和 Step 命名，再对照需求原卡把代码改完。
  对照原卡期间不编译。改完后先做基线能力校验，通过后再统一编译。
  不对照详细设计，不改已有设计产物。触发：code-analyze。
---

# code-analyze-compile-skill

写码都写完之后跑。先做 json 取值、协议引用、Step 命名，再对照 `brief` 原卡把要改的代码全部改完。这一段禁止编译。改完后先做基线能力校验，通过后再统一编译。服务端职责有内容就以它为准；职责空着但原卡正文写了服务端要做的事，按正文补代码。原卡正文和基座编号卡都没写的不编造，记入 `land-source/runtime/blockers.md` 后停。失败只改代码，可自动修复。禁止改 brief / contract / blueprint。禁止 `mark_phase`。

禁止跑分片分析，禁止对照 `dd_*.md` 判对错。

本阶段检查失败先记录；继续前置齐全且不依赖失败结果的独立检查，缺前置项标阻塞。汇总全部卡点；闸门未过禁止交卷或进入验收。

## 调用

```text
code-analyze-compile-skill --module <module> [--scope full|sample] [--local-compile] [--reference-root <path>]
```

`--scope` 缺省 `full`（全量检测）；显式 `sample` 才切抽检。

缺省：`--module` / `--series` / `--game` 读 `run/change.yaml` 的 `game_info`。`--code-root` 读本 skill yaml。未传入用默认项。禁止反问。

## 模拟器配置

不生成对照详设的 source_map。编译通过后跑模拟器配置自检（防消息映射漂移）：

```bash
py -3 <技能包根>/skills/land-source/6-code-analyze-compile-skill/scripts/tool-ci-check-simulator.py \
  --code-root <code_root> --series <series> --game <game> --gate
```

## 构建准备（先做，不编译）

0. 不跑契约检查，不新建契约台账。已有 `known_issues.yaml` 原样保留，不拿它判断代码对错。

构建准备不编译，编译统一在本阶段下方编译段。

1. **version**：按 profile 的 `layout.game_dir` 定位 version 目录（`{game_dir}/version`），生成 `<game_id>.cpp`，不允许与 `10000.cpp` 并存。
2. **CMake**：按本 type 灌入的构建 how 卡接目标，这一步必须执行。麻将：禁止因为 `version/*.cpp` 已在、或本地 `simulator.sln` 已有该玩法配置，就跳过 CMake。必须把 `game_<series>` 写进 `{code_root}/CMakeLists.txt` 的系列扫描列表，收集 `common_game` 源，并注册 `add_game_targets`。本地解决方案不能代替远端 CMake 列表。字牌：根 CMake 已按目录下 `version/*.cpp` 自动注册时，不改根 CMake，只保证 `version/<game_id>.cpp` 存在。若存在 `{code_root}/tool/simulator/manage_simulator_project.py`，CMake 接线完成后再跑 `--validate`。
3. **sync proto**：

```bash
py -3 <技能包根>/skills/land-source/6-code-analyze-compile-skill/scripts/tool-cc-sync-proto-to-code-root.py \
  --module-dir run/<module>/contract \
  --code-root <code_root> --series <logic_series> --game <logic_game>
```

4. **生成 simulator_client.json**：

```bash
py -3 <技能包根>/skills/land-source/6-code-analyze-compile-skill/scripts/tool-cc-gen-simulator-client.py \
  --module-dir run/<module>/contract \
  --code-root <code_root> --series <logic_series> --game <logic_game>
```

5. **生成 pb**：

```bash
py -3 <技能包根>/skills/land-source/6-code-analyze-compile-skill/scripts/tool-cc-gen-proto.py --code-root <code_root>
```

任一步非 0 阻断依赖该构建结果的动作；其它独立检查继续并记录卡点。不手改 `.pb.h` / `.pb.cc`。

## 执行

> 检查清单唯一源：`references/yaml/gate.yaml`；下文单跑命令只用于排障，正式收口以 group + 聚合闸门为准。

1. 读 yaml，展开 `code_root`、`src_trees`、`max_fix_rounds`。不把 `dd_dir` 当校验分母。`<code_root>` 从 `packs/<profile>/profile.yaml` 取。
2. **json 取值**（不对照详细设计，不跑基线能力）。失败只改代码，最多按 yaml `max_fix_rounds` 自动修，禁止改详设：

```bash
py -3 <技能包根>/scripts/common/tool-common-stage-gate.py \
  --manifest skills/land-source/6-code-analyze-compile-skill/references/yaml/gate.yaml \
  --check json-api --module-dir run/<module> \
  --code-root <code_root> --series <logic_series> --game <logic_game>
```

这一步只跑 json 取值。失败就改成 `CommonUtils::SafeGetJsonInt64`（bool 用 `!= 0`）。禁止在这里跑 `--group code_structure` 或 `--group baseline`。基线能力放到文末编译段，需求改完之前不跑。

3. **协议引用**：

```bash
py -3 <技能包根>/scripts/common/tool-common-check-proto-refs.py --series-dir <series_dir> --extra-proto-dir <frame_dir>/protocol --scan-subdir common_game --scan-subdir <game_subdir> --module-dir run/<module>
```

退出码 1 就改代码里的消息引用。不改协议概要，不改详设。

4. **Step 命名**：

```bash
py -3 <技能包根>/skills/write-blueprint/6-blueprint-check-skill/scripts/tool-step-naming.py --module <module> --stage code
```

上面第 2–4 步只改脚本点名的那一处，不重读写法卡，禁止顺手补玩法。

5. 上面第 2–4 步清零后对照需求，不另开步骤。读 `brief/stages` 里每张原卡。服务端职责有内容就以它为准。职责空着但原卡正文写了服务端要做的事，按正文补代码，不把空职责排除。原卡正文和基座编号卡都没写的，不编造，记入 `land-source/runtime/blockers.md` 后停在本步。对错只认原卡。禁止读 `blueprint/server/dd_*.md`、`units.yaml`、`bindings.yaml`、`rule_ledger.yaml` 来判断对错。
6. 按原卡所在文件分组，每组一个子 Agent，同批最多 8 个。同一源码文件不要两个人一起改。对不上就改代码，需求里有而代码没有的要补上。确实改不了才停。不要写成依赖详设的豁免，也不要为每张卡另写 json 或检查报告。全部原卡组改完之前禁止编译：禁止 `build.py --task build`、MSBuild、`tool-ci-run-build.py`、`tool-ci-run-docker-build.py`，禁止单目标补编，禁止边改边编。`build.py --task sync` 也留到编译段。主会话失败、退出或中断前，先结束仍在运行的对照子 Agent，再写失败。禁止主会话退出后让子 Agent 继续改代码。子 Agent 超时或无返回时，只重派该组一次；仍无返回就记失败并停，禁止改用 1800 秒、3600 秒空等。
   补行为时写法只认知识库，不另抄一份清单，也不在本 skill 写 type 对照表。`<profile>` 取 `run/change.yaml` 的 `project_profile`。被改文件属于哪条模块，按 `flow-server.yaml` 里本步之前、当初写这个文件的那个 skill 自己的选模块规则，打开它的 `packs/<profile>/stage-yaml/<本skill目录名>/*.yaml` 里对应那条 `modules[]`。有没有某个 type、别名落到哪条，只以那份 yaml 和那个 skill 为准。主 Agent 取出该条 `input_files` 里全部 `knowledge/` 路径，注入子 Agent；子 Agent 整份读这些卡（禁止跳过、禁止只读一节），不读那个 skill 的 `SKILL.md`。同一条 `lookup_paths` 不整包读：这次改动点到某张检索卡所管的题才打开那一张，打开条件以那张卡自己的「对照」为准。看源码只认刚注入的 `how-readonly`，目录以那张卡为准。
7. 代码改动属于协议、配置、流程、番型或双端定义，而现行概要没有同样写明时：代码保持按需求改完的结果，只写一份 `land-source/reports/arch_delta.md`。每条写原卡、范围（`proto` / `config` / `flow` / `fan` / `define`）、概要文件、代码已经落地的行为、概要需要同步的内容。不要回去改概要或详设。没有这类差异就不要创建这个文件。
8. 全部原卡组都改完、没有仍在进行的代码改动后，才进入文末编译。编译错误只修本玩法可写代码。编译失败后立即按首个 error 修代码并重编，禁止空等一轮再看。

## 输出

- `land-source/runtime/json_api_check.md`
- `land-source/runtime/baseline_parity_check.md`
- `land-source/runtime/compile_evidence.md`
- 只有代码改动涉及概要时才写 `land-source/reports/arch_delta.md`
- 不产出对照详设的分片分析，不另建需求对比账本

## 禁止

- **本阶段只改代码**：禁止回改 brief / contract / blueprint
- 禁止读 / 派其它 skill。对照需求时按本文件第 6 步分组派子 Agent：写法注入对应写码 yaml 的 knowledge 路径，不打开那个 skill 的 `SKILL.md`
- 禁止跑 `tool-common-analysis.py`，禁止对照详细设计
- 禁止改详设、需求、知识库、`frame`
- 禁止整份覆盖已有非空文件；补跑只修点名缺口
- 禁止读 playline / 其它工作区 / 参考实现 / 历史版本当对错标准
- 禁止 git status / diff / log 当证据

## Step 命名（唯一入口）

```bash
py -3 <技能包根>/skills/write-blueprint/6-blueprint-check-skill/scripts/tool-step-naming.py --module <module> --stage code
```

校验 `CreateStep<T>`、`class <系列类/玩法类> : public *Step` 和文件名；系列类前缀按家族 `step.yaml` / `ref-step-map.yaml`，命名规则只在本命令维护，其它 check 只做表/层级一致性。

结构问题只在本步修代码，不对 `dd_init.md` 做焊装对账。

## 编译（同一阶段内，默认开；支持 exe / docker）

json 取值、协议引用、Step 命名和需求对照都做完，并且这一轮要改的代码都已落盘，才进入本段。先跑基线能力，通过后再统一编译；编译错误在本段循环修代码。对照原卡期间禁止提前进入本段。CMake 接线不在这里跳过。这里只选编译和测试方式：Windows 默认走 `simulator.sln`，跳过 Docker；配置指定 `docker` 才走 Docker 编译。禁止把这个跳过理解成不改 `CMakeLists.txt`。

基线能力（不编译）。缺失按消失符号补回，禁止删快照。非 0 只改代码后再跑这一条，通过后才允许下面的编译。本段后面任何一轮改了源码，先重跑这条，通过后再编译：

```bash
py -3 <技能包根>/scripts/common/tool-common-stage-gate.py \
  --manifest skills/land-source/6-code-analyze-compile-skill/references/yaml/gate.yaml \
  --group baseline --module-dir run/<module> \
  --code-root <code_root> --series <logic_series> --game <logic_game>
```

开关：**默认开**；显式关闭 `--no-local-compile` > `XC_LOCAL_COMPILE=0` > `run/change.yaml local_compile: false`；显式开启 `--local-compile` > `XC_LOCAL_COMPILE=1` > `run/change.yaml local_compile: true`。关闭编译时必须把 `local_compile: false` 落到 `run/change.yaml`，否则 `compile-evidence` 仍按默认开要求产物。开启编译但尚未产出时，先写 `land-source/runtime/compile_requested`（ISO 时间），供 `compile-evidence` 阻断缺产物。
模式：`--compile-mode auto|exe|docker` > `XC_COMPILE_MODE` > `run/change.yaml local_compile_mode` > `compile.yaml compile.mode`。`auto`：Windows 走 exe，Darwin/Linux 走 Docker；Windows 可显式 `docker`。

打开后循环，**最多 20 轮**（读 `references/yaml/compile.yaml` 的 `compile.max_rounds`）。同一错误再出现就换修法，这一轮没改到文件也换修法，这两项都不停。只有满 20 轮编译仍然报错才停。

**硬卡**：

- 错误归属先读 `land-source/runtime/code_ownership.yaml`（概要设计生成）：首个 error 落在 `readonly`（系列/框架）→ 记 `status=upstream_blocked`、写 `compile_escalation.md`、退出码 4，**不进入修复轮次**（`upstream_blocked_rounds=0`）；不得改共享层、不得补桩、不得放宽闸门。
- 修复上限按阶段分，不搞全局一刀切：同一分片同一根因 `recheck_rounds=5`；自有代码编译 `compile_rounds=20`；accept-build server 编译 `verify_compile_rounds=20`；`upstream_blocked=0`。
- 改 `common_game/` 或 `common_game_com_*` 共享层：跑本系列 1 局。同系列下还有其他已编译玩法时，再至少跑其中 1 局，结果写 `land-source/runtime/shared_impact_check.md`。同系列没有其他已编译玩法就跳过，不跑别的系列。未按此写报告不进 coverage。仅 `code_ownership.series_state=new` 时允许改系列公共层。
- 每轮必须记 `round / exit / first_error / 失败理由 / 改动文件`；失败轮禁止只写“已修”。
- 禁止用 PowerShell here-string / `Set-Content` 写 C++ 或 md；改用编辑工具或 Python 脚本。
- `exe` 只在 Windows 跑 VS / msbuild / `simulator.exe`；`docker` 不跑这些 Windows 程序。自动化启动 exe 的脚本必须带平台过滤。
- 超过 `max_rounds` 必须停并升级，禁止手工继续加轮次。


1. `py -3 {code_root}/tool/simulator/manage_simulator_project.py --validate`
2. 首次/改源码后先同步：`py -3 {code_root}/tool/build/build.py --task sync --series <series>`；`--task build` 不会自动同步，漏 sync 会编旧代码。
2. 按模式编译：
   - `exe`（Windows）：MSBuild（`simulator.sln`，`Debug_<game>_server`，x64），轮次/exit/首个 error 落 `land-source/runtime/compile_rounds.jsonl`：

```bash
py -3 <技能包根>/skills/land-source/6-code-analyze-compile-skill/scripts/tool-ci-run-build.py \
  --code-root <code_root> --series <series> --game <game> \
  --module-dir <module_dir> --round <N>
```
   - `docker`（macOS/Linux，或 Windows 显式指定）：调 `compile_server.py`，构建上下文写 `land-source/runtime/build_context/`，成功后把 debug Logic SO 导出到 `local-dev/so/compiled/<game_id>/`。轮次/exit 同样落 `compile_rounds.jsonl`（`mode: docker`）：
```bash
py -3 <技能包根>/skills/land-source/6-code-analyze-compile-skill/scripts/tool-ci-run-docker-build.py \
  --module-dir <module_dir> --round <N> [--up]
```
3. 成功 → 冒烟。冒烟超时、退出码非 0、停在某个 Step，都算失败，必须修了再跑，禁止记一笔就结束。
   - `exe`：先跑 `py -3 {code_root}/proj_win32/simulator/automation/run_random_loop.py --game <game>_server --times 1 --timeout <timeout_seconds>`。`<timeout_seconds>` 只读 `compile.yaml` 里 `type: smoke` 的 `timeout_seconds`。禁止把超时改大。
   - 边跑边读模拟器日志，禁止等进程把整段输出攒到结束。日志已经是有出牌权但没有提交出牌时，立刻结束这一轮，禁止空等到超时。然后整份读该条 `input_files`，`lookup_paths` 按「对照」才打开，输出只按该条 `publish` / `rules`。改的是手牌恢复和出牌提交，禁止只加打印。改完再编，再跑这 1 局。
   - 提交逻辑已经按输入改过，下一局仍是同一不出牌签名：写 `land-source/runtime/compile_escalation.md` 并停冒烟。禁止再拉长超时、再加打印、再空等一轮。不进第 7 步，不问用户，不把冒烟失败记进 `blockers.md` 后交卷。
   - 这 1 局通过后必须再跑 `--times 10 --timeout <timeout_seconds>`。两次的退出码、是否出现「游戏流程执行完毕」、停住位置都写入报告。禁止只跑 1 局，也禁止 `--times 10` 没有记录。
   - `docker`：`--up` 时检查 logic-host/mock-server 容器健康；Docker 模式不跑 Windows `run_random_loop.py`，在编译记录写 `docker_smoke` 结果；未启容器则记 `SKIP`，不得伪报通过。Windows 默认不走这条。

   共享层变更检测：py -3 <技能包根>/skills/land-source/6-code-analyze-compile-skill/scripts/tool-ci-check-shared-impact.py --module-dir {module_dir} --code-root {code_root} --series {series} --game {game}_server --run-adjacent。只跑同系列下其他已编译玩法；没有则报告写跳过，视为通过，不跑别的系列。
4. 失败 → 读首个 error 文件:行。缺 include、签名不符、类型不对：只改这一处，不重读写法卡，禁止顺手补玩法。必须新写一段行为时，按执行第 6 步重读对应写码模块的 knowledge。改过源码后先重跑基线能力。回到编译前记账：`py -3 <技能包根>/scripts/common/tool-common-rework-event.py --module <module> --stage 4 --kind gate --name compile --owner compile --run-id <runtime/stage_runs/land-source.server.start.json 的 run_id> --status fail --phase execute --detail <轮次与首个 error>`。`tool-ci-run-build.py` / `tool-ci-run-docker-build.py` 在退出码非 0 时已写一条 `--phase trigger`。命令失败即停，不进入下一轮编译。通过后再回到编译第 1 步
5. 每轮记录 error signature（`file:line: error`）与改动文件集：
   - 同一 signature 再次出现，或这一轮没有改到文件：换一种修法继续，禁止停，禁止重复上一轮的改法
   - 修到 Step / 协议 / Data → 再跑 `tool-step-naming --stage code`；命名失败继续修代码，不对照详设
   - 满 20 轮编译仍然报错 → `[HUMAN-INTERVENTION]`，停，写升级报告，不进 coverage

满 20 轮编译仍然报错必须**爆出来**，不能静默停：

- 打印 `[HUMAN-INTERVENTION] compile loop stopped: reason=max_rounds rounds=<N>`
- 写 `land-source/runtime/compile_escalation.md`，至少包含：轮次、最后 error signature、改动文件、已尝试修复、step naming 结果、建议人工判断点
- 写 `land-source/reports/quality_report.md`（失败也要出）：
  `py -3 <技能包根>/skills/land-source/6-code-analyze-compile-skill/scripts/tool-ci-build-quality-report.py --module-dir run/<module> --status fail --reason "<原因>" --change <改动文件>`
- 不打印完成，不进入 `7-code-coverage-skill`，不写 `phase=source_landed`

纯编译错误只修代码，不做详设对账。

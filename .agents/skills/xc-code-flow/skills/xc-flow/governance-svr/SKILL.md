---
name: governance-svr
description: >
  服务端横切：写或检查知识库、skill、脚本。改流程、命令、skill、脚本、yaml、知识库之前必须先走本 skill。
  写之前必须对照已有规范并先分析再落盘，禁止瞎写。
  强制：精简，别写别人看不懂的。
  用于 governance-svr、服务端知识库、服务端 skill、服务端脚本、写服务端知识库、检查服务端 skill、改流程、改命令、改 yaml。不用于客户端。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是本文件向上三级的 `xc-code-flow` 目录。
> 实施目录是当前会话工作区。`doc/`、`xtemp/`、`xcodeDev/`、`xref/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/xc/tools/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。
> 原文里的 OpenCode `question`、`opencode run`、独立 CMD 窗口，在 DSH 里分别改为对话确认、`subagent` / `subagent_fork`、当前会话执行。


# governance-svr

服务端。权威优先外引，本 skill 只补缺口。主 Agent **只跑本 skill 脚本**做机械检；内容检对照规范，禁止手改目录来「修」报告。

改写 skill / 知识库 / rules：**宁严勿漏**。格式认权威（知识库 `spec-format`，skill 认 rules §3 标尺）。责任范围认 rules §1 判据。脚本绿不算过。两可归更前一层。内容检不过禁止 ✅。

先读 [`references/rules.md`](references/rules.md)。禁止只跑脚本不读规则。生成质量/流程优化前先看 rules §6。

## 0. 分层与固化（强制）

改流程 / 命令 / skill / 脚本 / yaml / 知识库之前，先判断落层，禁止按玩法加分支：

| 层 | 管什么 | 新玩法上线 |
| --- | --- | --- |
| 引擎（流程、命令、skill、脚本、闸门） | 阶段顺序、产物、校验、写码顺序 | **不改**；只修通用缺陷 |
| profile | 代码根、布局、协议、Step/状态前缀、别名映射引用、scaffold 模板 | 加一份 profile |
| 家族 yaml | unit 清单、step 模块、module 输入 | 加一套 yaml |
| 知识库 | 规则、枚举、字段、Step 语义、番型/结算 | 加一套 knowledge |

- 引擎脚本/命令/skill 禁止出现玩法名或家族分支（`mahjong` / `zipai` / `paohuzi` / `whmj` 及 `if gc==...`）。 <!-- generic-ok -->
- 判据顺序：能否落 **知识库** → **profile** → **家族 yaml**；三层都表达不了，才是引擎缺通用能力。
- 改引擎必须三件套一起：**通用能力 + 对应校验 + 契约测试**；禁止为单个玩法加 `if`。
- 改引擎前先答：这次差异为什么不能由知识库/profile/家族 yaml 表达；答不出禁止改。

**入口**：任何流程、命令、skill、脚本、yaml 的修改，先 `check --target <path>`，再分析并 `write`。目标检查未通过时，只能定向修复已发现问题；修后必须复检，P0 未清禁止交付或进入下一阶段。禁止为消报告放宽规则或探针。

## 0.1 脚本与配置位置（分类）

### 配置

| 类别 | 位置 | 放什么 | 禁止 |
| --- | --- | --- | --- |
| 模块身份 | `doc/xc_spce_info.json`、`xtemp/change.yaml` | profile / game_id / series / game / spec_path / phase | 手改身份；脚本写死 |
| profile | `xc/profiles/index.yaml`、`profiles/<profile>/profile.yaml` | 允许 `common` / `server` / `client` / `verify`：`code_root`、`layout`、`files`、`ai`、`lanes`、`plugins`；禁止 `protocol` / `baseline_delta` / `flows` / `pipeline` / `status` 等顶层键 | 写玩法规则 |
| 引擎 yaml（单份） | `<skill>/references/yaml/<name>.yaml` | flow/check/analyze/compile/coverage/verify/source/stage/feature/duty/ui/bundle/proto-parse 等无家族目录的流程/闸门清单 | 建 `mahjong|zipai` 子目录；塞玩法口径 |
| 家族 yaml（完全独立） | `<skill>/references/yaml/<project_profile>/<name>.yaml` | 每个家族一份**完整**清单：unit/step/data/core/logic/ai/registry/scaffold/other/proto；允许后续自由改名/增删 | 跨家族 include/引用；只改一份当通用；缺键缺模块 |
| 知识库 | `xc/knowledge/frameworks/server/<profile>/`：`spec-format.md`、`spec-index.md`、`base/{arch,protocol,steps,config,algo,settle,special,frame,ai}/` | 玩法语义：fact-/how-/ref- 卡片、Step 语义、别名/kind 映射 | 写落盘顺序/切片/闸门/开号 |
| 运行时产物 | `xtemp/<module>/1-spec|2-arch|3-design|4-code|5-test-rule|6-test-verify|runtime` | 本局账本、详设、报告、契约、IR | 写进可复用层 |

### 脚本

| 类别 | 位置 | 命名/职责 |
| --- | --- | --- |
| 通用引擎 | `xc/tools/common/tool-common-*.py` | phase、clean、timer、rework、BOM/编码、proto-refs、profile 边界、lane、插件 runner、profile 契约 |
| 服务端公共引擎 | `xc/tools/common/server/tool-common-*.py` | 服务端详细设计 / 代码生成的公共校验接口（如 contract、IR）；服务端独有，禁止与客户端入口混放 |
| 领域工具 | `xc/tools/{bundle,spec-clarify,design-detail,task,code-implement,test-verify,client,fgui,poco,profiler-usage,workflows,build}/` | 各阶段编排/校验/运行 |
| skill 引擎脚本 | `skills/**/scripts/tool-*.py` | 纯逻辑；只读 profile/知识库参数；`tool-cc-gen-simulator-client.py` 从 proto 生成模拟器配置 |
| skill 模板脚本 | `skills/**/scripts/tpl-*.py` | 代码骨架生成；**可按家族独立**，由 profile 指向 |
| skill 编排脚本 | `run_*.py`、`prepare_*.py`、`merge_*.py`、`gen_*.py` | 串联/分片/合并 |
| skill 单测 | `test_*.py` | 与脚本同目录，不进流程 |
| 命令 | `commands/*.md` | 流程入口；只调用 skill/命令，不写玩法 |
| workflow | `xc/tools/workflows/**`、`.opencode-workflows/` | 动态工作流脚本与运行记录 |

### 分类判据

1. 换玩法仍成立、且讲类/消息/字段/名单 → **知识库**。
2. 讲代码根、目录布局、协议名、Step/状态前缀、别名映射引用 → **profile**。
3. 讲 unit/step/module 清单 → **家族 yaml**。
4. 讲产物形态/落盘顺序/切片 → **references/rules 或 publish**。
5. 主 Agent 亲自跑的开号/派发/闸门/重派 → **SKILL.md**。
6. 以上都不成立，才是引擎脚本；引擎改动必须附校验+契约测试。

### 当前拆分现状

- 15 个 skill 均按 profile **完全独立**：各一份完整 yaml（unit/step/data/core/logic/ai/registry/scaffold/other/proto）。
- 允许同名文件内容暂时相同，但按独立 fork 管理：可自由改名、增删模块、调整路径；**不做自动合并**。
- 家族由 `project_profile` 选择，脚本通过 `profile_yaml.resolve_skill_yaml` 解析；禁止脚本写死 `references/yaml/<name>.yaml`。
- 维护规则：通用缺陷修复必须同时改所有家族，或提升为共享模板；家族专属改动只改本家族。禁止「只改一份当通用」。
- 新玩法只加：`profiles/<profile>/profile.yaml` + `references/yaml/<family>/*.yaml`（15 份完整）+ `knowledge/frameworks/server/<profile>/` + 需求；不改引擎。
- **ID 唯一**：新结构化需求只引用原卡 ID；历史产物保留原编号。禁止新增第二套、alias 映射或重新发号。
- 完整性校验（必须）：每个家族 yaml 的键集/模块集合/引用路径齐全；缺键缺模块视为未完成。

### 插件与家族接入

- 家族专属检查登记在 `profile.plugins.checks`，字段：`id/stage/hook/entry/order/enabled`；引擎不写玩法分支。
- 统一执行：

```text
py -3 <技能包根>/xc/tools/common/tool-common-run-hooks.py --stage <stage> --hook <hook> --module <id>
```

插件 `entry` 指向 py，暴露 `run(ctx)` 返回 findings；`severity=P0` 阻断，报告落 `xtemp/<id>/<stage>/runtime/hooks_<hook>.md`。

- 新玩法接入前先跑契约预检：

```text
py -3 <技能包根>/xc/tools/common/tool-common-check-profile-contract.py --profile <profile> --gate
```

检查 profile 必填、frame 代码/协议、知识库、家族 yaml；缺 frame 或家族 yaml 为 error，series/game 产物缺失为 warning（供开号前）。

- 模拟器配置由 proto 生成，不手写：

```text
py -3 <技能包根>/skills/4-code/6-code-analyze-compile-skill/scripts/tool-cc-gen-simulator-client.py --module-dir xtemp/<id>/2-arch --code-root <code_root> --series <series> --game <game>
```

## 调用

```text
governance-svr write [--target <path>]
governance-svr check [--target <path>]
                     [--scope all|1-spec|2-arch|3-design|4-code|5-test-rule|6-test-verify|knowledge]
```

用户说「写」→ `write`；「检查 / 治理」→ `check`。`--target` 未给时：`write` 用对话指定对象；`check` 默认 `--scope all`。禁止反问已能判定的参数。
`--kind` **禁止手传**：有 `--target` 时按路径自动定（`fact-`/`how-`/`ref-` → knowledge；`SKILL.md` → skill；`scripts/tool-*.py` → script）。跑 `tool-gr-resolve-kb.py --infer-path`。定不了才问。

知识库根只认 `doc/xc_spce_info.json` 的 `project_profile`。yaml 写 `knowledge/frameworks/server/<profile>/...`，禁止写死夹名。展开：

```text
py -3 <技能包根>/skills/xc-flow/governance-svr/scripts/tool-gr-resolve-kb.py --expand-path <raw>
```

缺档或缺目录 → 停手。编号 `SKILL.md` 只用 `{input_files}`，禁止写死卡名。禁止 Glob `base/**`。`2-arch` 禁 how（槽 C 与本阶段落盘写法除外）；`4-code` 禁 `fact-*`。只灌 fact 却要写 how 句 → 补灌 how。有详设产物的 4-code type 必须灌本 type 对应 `dd_*`；有概要产物的 3-design type 必须灌本 type 对应 `hld_*`。要用邻模块冻结 ident，还要灌那张邻模块的详设 / 概要。`.proto` 只进协议 / Context / 创房袋对号的 type，禁止灌进 Step。compile / verify 不算。

## 1. 写

禁止先落盘再找理由。顺序：

1. 读权威（见 rules §0），再读同类已有文件。禁止另造一套格式。写 / 检 `knowledge` **只认** `spec-format.md`（含 §1 约束口）。按文件名前缀自动分 `fact`/`how`/`ref`，禁止手传种类。card-writing 是改卡说明书，不是第二套格式。
2. **先分析**（必须写给用户看，未过这一步禁止 Write）：
   - 答哪一问 / 不答哪一问
   - 已有谁覆盖（`spec-index` / 同阶段 skill / 同名前缀脚本）
   - 该新建、改旧、还是不写。改 `spec-index` 问句先过 rules 写前四问第 5 条：旧卡补硬卡禁止改索引
   - 落点、文件名、种类（`fact-`/`how-`/`ref-`；编号 skill / 编排 skill；`tool-*`/`tpl-*`/`run_*`/`test_*`）
   - **槽位（写 `knowledge` / `references/rules` / `agents` / 编号 `SKILL.md` / `publish` / `yaml` 时必答，外引 rules §1 判据，禁止另立）**：本轮每一句按 1→4 问。1 成立或与 2 两可 → **知识库**，禁止落 rules。写 rules 必须写清「为何不是判据 1」；写不出 = 未过分析。判据指向的层与正在改的文件不是同一层 → **禁止 Write**，改到对的文件或删句。未写出「本句落在哪一层、为何不是更前判据」= 未过分析。宁可将句判给知识库或删句，禁止为交差把业务说成形态。脚本写 `tool-*` 只走 §4，不问槽位
   - **源头（写 `knowledge` 必答）**：原约束缺哪半句；补硬卡还是堆反例；能写死还是看需求。先补做法硬卡 / 符号。禁止先堆反例。本局错法进详设。未写出这三问 = 未过分析
3. 用户未否决缺口后，按 rules 对应节落盘。禁止把判据指向知识库的业务句写进 rules / agents / `SKILL.md`。格式不合格先停，禁止「先写上再过」。
4. 立刻走第 2 节自检。机械 P0 未清禁止交差。内容检不过（错槽 / 复述已有 / 格式）禁止 ✅：先改到对层或删句。本轮新句引入的 P0 / P1 必须清；存量 `SK_CLONE` 只登记，禁止拿存量当本轮也过。禁止只报「脚本合格」。

## 2. 检

指定 `--target` 则只检该路径（可多文件）。未指定则机械扫 `--scope`。

1. 读 rules。
2. 机械（skill 目录 / 编排 / 脚本所有权 / frameworks 路径 / 知识库正文互指）：
   ```text
   py -3 <技能包根>/skills/xc-flow/governance-svr/scripts/tool-gr-check-skill-layout.py --scope <scope>
   ```
   `--target` 指向单个 skill 时 `--scope` 取该 skill 所在阶段。

   文档引用的脚本必须存在（脚本删了文档没删 → P0）：
   ```text
   py -3 <技能包根>/skills/xc-flow/governance-svr/scripts/tool-gr-check-tool-refs.py --gate
   ```

   通用性（skill / 知识库 / 工具脚本禁止出现本局标识）：
   ```text
   py -3 <技能包根>/skills/xc-flow/governance-svr/scripts/tool-gr-check-genericity.py --scope all
   ```
   P0 非 0 = 改动不通用，禁止 ✅；本局数据只准落 `<module>/runtime/*.yaml` 与详设 / 代码。
   ```text
   py -3 <技能包根>/skills/xc-flow/governance-svr/scripts/tool-gr-check-kb-staleness.py \
     --kb xc/knowledge/frameworks/server/<profile> \
     --src <project_info.server_code_root>/src
   ```
   仅 `--scope knowledge` 或 `--target` 命中 `base/**` 时跑：报 RC 重复 / 声明源码路径 / `XxxStep` / X 锚「仍调用」调用存活；只报不阻断，不并入 P0/P1。

   阶段单向（skill/脚本禁止以路径读取下游阶段目录）：
   ```text
   py -3 <技能包根>/xc/tools/common/tool-common-check-stage-direction.py --gate
   ```
   家族 yaml 完整性与引擎家族硬编码：
   ```text
   py -3 <技能包根>/skills/xc-flow/governance-svr/scripts/tool-gr-check-family-yaml.py
   py -3 <技能包根>/skills/xc-flow/governance-svr/scripts/tool-gr-check-engine-family.py [--gate]
   ```
   完整性必须 0；引擎家族硬编码默认只报，清零后加 `--gate` 阻断。

   重复逻辑（单一实现）：
   ```text
   py -3 <技能包根>/skills/xc-flow/governance-svr/scripts/tool-gr-check-duplicate-logic.py --root skills --gate
   ```
   同一条判定（分层/编号/字段归属/复用判断）只准一处实现；P0 新增重复必须收敛，存量只在 `references/yaml/duplicate_logic_baseline.yaml` 登记、只减不增。
3. 内容：对照 rules §1 槽位归属 + §2～§4，对 `--target`（或本轮新写文件）打 P0/P1。脚本钉不准的假好必须补判并打码，禁止当过。改了 `knowledge` / `rules` / `agents` / 编号 `SKILL.md` 时：对本轮新增或改写的句子逐句报「判据几、为何不是更前判据」。有一条错层或 `SK_SLOT_*` = 未完成，即使脚本 P0=0 也禁止 ✅。写/改 `knowledge` 还必须报源头三问与 `spec-format` 格式码。宁严勿漏。
4. 返回：P0 条数 + 路径；P1 条数 + 路径。不要只报「合格」。本轮新引入的问题必须点名，禁止淹没在存量里。

`--block-on-p1` 且有 P1 时 exit ≠ 0。独立命令默认不阻断后续阶段。

完成后打印：`✅ governance-svr <write|check> 已完成`。

## 禁止

- 不进 1～5 阶段链；不改 `sdd/` / `knowledge/frameworks` 来消报告
- 不扫 `knowledge/template`、线上代码；脚本引用检查包含 commands
- 新增「何谓合格」先改 `references/rules.md`，再补探针

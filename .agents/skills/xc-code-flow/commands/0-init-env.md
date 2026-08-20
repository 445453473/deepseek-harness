> DSH 适配：本文件是阶段入口，不是独立 skill。禁止再 `skill` 加载 OpenCode 旧名。
> 确认参数后 `read` 对应 `skills/<name>-skill/SKILL.md` 按编排执行。
> 所有 `pwsh` / `py -3` 的 cwd 必须是本技能的 `resourceBase.path`（`SKILL.md` 所在目录）。
> 脚本用 `xc/tools/...`。`xc/xtemp` / `xc/xcodeDev` / `xc/doc` / `xc/xref` 是逻辑名，实目录相对 `xc/workspace.root` 计算，技能里没有这些文件夹。先 `py -3 xc/tools/print_workspace.py` 看实路径。禁止用 Write 在技能目录下建 `doc` / `xtemp` / `xcodeDev` / `xref`。
> 派发子代理用 DSH 的 `subagent` / `subagent_fork`，把 `agents/<role>.md` 全文写入任务。

# 0-init-env

> 流程入口命令(节点 0,在 1-spec-clarify 之前)
> 调脚本:`xc/tools/init_xcodedev.py`

## 角色

你是 `0-init-env` 命令的执行入口。本命令的两项职责:

1. **环境就绪** —— 在 `xc/xcodeDev/<profile>/{client,server,local-dev}` 下拉取 / 更新 client + server + local-dev 仓库(含子模块按 `.gitmodules` 递归拉取)。
2. **产物落档** —— 把用户提供的需求原始文档落到 `xc/xtemp/source_doc.md`(供下游 `1-spec-clarify` 拆解),并在 `xc/xtemp/change.yaml` 写下 change 级方言基线(`project_profile` 已锁、`id` / `affected_modules` 留空待 `1-spec-clarify` 锁定 module 后回填)。

不在本命令完成:任何流程节点工作。环境与产物落档后,继续按用户实际意图走 `1-spec-clarify` / `2-spec-check` / `3-design-arch`。

## 输入参数

```text
0-init-env --input <doc_or_url_or_dir> [--profile {game-mahjong,activity-go}] [--force] [--update]
```

| 参数 | 必填 | 说明 |
|---|---|---|
| `--input` | 否 | 需求原始材料来源:本地 `*.md` 路径 / 本地 `*.docx` 路径 / 本地目录 / 飞书 Wiki/Docx/Sheet URL。本命令把它落到 `xc/xtemp/source_doc.md`(目录型输入按文件名字典序拼接成单 MD,每份加 `<!-- ===== <name> ===== -->` 分隔)。未传则跳过产物落档,只做环境就绪 |
| `--profile` | 否 | profile 名;未传则进入优先级解析(cmdline → `xc/xtemp/change.yaml.project_profile` → 本地 env → 交互) |
| `--force` | 否 | 目录非 git 仓库时强制清空重 clone(**仅作用环境侧,与产物落档冲突行为无关**) |
| `--update` | 否 | 目录已是 git 仓库时执行 `git pull --rebase` + 递归子模块更新(**仅作用环境侧**) |
| `--force-input` | 否 | 产物落档冲突时强制覆盖已有 `source_doc.md` / `change.yaml`(默认拒绝覆盖,退出码 5) |

`--profile` / `--force` / `--update` 透传给 `xc/tools/init_xcodedev.py`,但本命令**始终**显式传入 `--profile`,不再让脚本侧进入交互。

## 解析 profile(必须确定)

按以下优先级确定 profile(命中即停):

1. **命令行 `--profile <X>`** —— 直接采用,不再问。
2. **当前 change 已锁定 profile** —— 读 `xc/xtemp/change.yaml.project_profile`,若存在且可识别(在 `game-mahjong` / `activity-go` 集合内)直接采用;否则把读到的值原样告警并继续第 3 步。
3. **现有本地环境** —— 扫描 `xc/xcodeDev/` 下已存在的 `<profile>/` 子目录:
   - 唯一(只有 game-mahjong 或只有 activity-go)→ 采用该 profile。
   - 两个都在 → 同 4(让用户决定)。
   - 都没有 → 同 4(让用户决定)。
4. **交互确认(profile 2 选 1,默认 game-mahjong)** —— 渲染:
   ```
   选择 profile(当前仅支持 game-mahjong / activity-go):
     1. 玄武麻将游戏 (game-mahjong)  ← 默认
     2. 玄武活动      (activity-go)
   请选择 [1/2,默认 1]:
   ```
   用户输入 `1` / Enter / 空 → `game-mahjong`;输入 `2` → `activity-go`;其他 → 重问。

> 解析出 profile 后,本命令记下该值,后续调脚本时**显式 `--profile <X>` 传入**,不让脚本再走交互(避免双层 prompt)。

## 产物落档(`--input` 命中时执行)

> 这是本命令的第二职责。仅当用户传了 `--input` 才进入本节;否则只做环境就绪,下面这些文件不存在。

落档目标统一在 `xc/xtemp/`（本地持久化，整目录 gitignore）:

| 文件 | 内容 | 来源 |
|---|---|---|
| `source_doc.md` | 需求原始材料(单文件拼接或单一 md) | `--input` 拉取 / 转换 |
| `change.yaml` | change 级方言基线 | 本命令按已锁 profile 写入 |

### `source_doc.md` 来源分流

- **本地 `*.md`**:`cp` 到目标,目录型按文件名字典序遍历拼接,每份加 `<!-- ===== <basename> ===== -->` 分隔。
- **本地 `*.docx`**:转 md 后写入(可用 `pandoc -o out.md in.docx`,无 pandoc 则报工具缺失)。
- **飞书 Wiki / Docx / Sheet URL**:按 `skills/xc-feishu-reader-skill/SKILL.md` 拉到目标路径（`node xc/tools/feishu/feishu_read.js`）;默认落 `source_doc.md`,如有冲突按 `<feishu-doc-name>.md` 命名(参考 §3.1)。
- **本地目录**:按文件名字典序遍历 `*.md` / `*.docx`,逐份转 md 拼成单一 `source_doc.md`,每份加分隔。

### `change.yaml` schema

```yaml
# change.yaml — 0-init-env 落档的方言基线
# id / affected_modules 留空,待 1-spec-clarify 锁定 module 后回填
id: ""                                          # 待回填(本次活动唯一 key)
project_profile: <profile>                       # 本命令锁定
source_doc: xc/xtemp/source_doc.md        # 本命令落档
affected_modules: []                              # 待 1-spec-clarify 回填
# phase: 0-init-env 不写 phase;阶段跟踪由 1-spec-clarify 起步
```

### 冲突处理

- `source_doc.md` 已存在 → 拒绝覆盖,退出码 5;显式带 `--force-input` 时允许覆盖。
- `change.yaml` 已存在 → 拒绝覆盖(用户已用本流程开过头则提示先 `rm` 再跑,或显式带 `--force-input`),退出码 5。

> **路径协调提示**:`change.yaml` 统一落 `xc/xtemp/change.yaml`（整目录 gitignore）。`1-spec-clarify` 直接 update 这份 yaml 补 module，后续阶段统一从该路径读；不再使用仓库根 `xtemp/change.yaml`。
>
> **更新（迁移已完成）**:`1-spec-clarify` / `2-spec-check` / `3-design-arch` 三个节点的 mark_phase 调用都已切到 `xc/xtemp/change.yaml`,旧路径的 `xtemp/change.yaml` 不再被任何 skill 写入;`mark_phase.py` 收到旧入参会发 deprecation 警告一次并改写新路径。本提示保留作为迁移背景说明。

## 幂等 —— 已存在环境则不执行

**判定为「已就绪」**:`xc/xcodeDev/<profile>/client/.git`、`<profile>/server/.git` **和** `<profile>/local-dev/.git` 都存在。

- 所有子目录都是 git 仓库 → **直接跳过本命令**,向用户报告「本地环境已就绪」,**不调脚本**。
- 只有部分是 git 仓库 → 调脚本时按 `--profile` 单次执行;脚本会跳过已存在一侧、只补缺失一侧(原生行为已支撑)。
- 都不是 git 仓库(目录存在但内容空或非 git) → 按"非 git 目录冲突":不擅自 wipe,提示用户手动处理或显式带 `--force`。
- 用户显式带 `--update` / `--force` → 跳过判定不生效,直接调脚本对应模式。

## 执行

1. **解析 profile**(见上节)。
2. **就绪判定**(无 `--update` / `--force` 时):
   - 取 `XCODEDEV = xc/xcodeDev/<profile>/`;
   - 若 `client/.git`、`server/.git` 与 `local-dev/.git` 都存在 → 报告「已就绪」并跳过环境初始化。
3. **产物落档**(仅 `--input` 命中时):
   - **3a**. 拉取 / 转换源文档到 `xc/xtemp/source_doc.md`(见「产物落档」分流)。
   - **3a-卫生（硬拦）**：`py -3 xc/tools/spec-clarify/check_source_hygiene.py --input xc/xtemp/source_doc.md`。非 0 则拒绝落档完成、提示改需求原文（去掉 `CFG-018` 类产物编号与线上字段名）后再跑。
   - **3b**. 写 `xc/xtemp/change.yaml` 见 schema(冲突按「冲突处理」处理)。
4. **调脚本**(环境侧非就绪时):
   ```bash
   py -3 xc/tools/init_xcodedev.py --profile <profile> [--update|--force]
   ```
   完全透传 `--update` / `--force`;本命令**不直接执行 `git clone` / `git pull` / `git submodule`**,所有 git 细节走脚本。
5. 不写任何 phase 标记、phase 跟踪由 `1-spec-clarify` 起开始写。

## 输出

- 跳过情形:打印一行「✅ 本地环境已就绪:`<base>`」并退出。
- 执行情形:透传脚本输出(脚本自己已打印每个仓库 clone/pull/update + 子模块的进度)。
- 产物落档情形:报告「📥 已落档:`<dest>`」并打印写入字节数 / md 段数。
- 冲突情形:
  - 目录存在但非 git:`⛔ `<base>` 是非 git 目录,请手动删除或带 `--force` 重 init」,退出码 4。
  - 产物落档冲突(未带 `--force-input`):`⛔ `<dest>` 已存在,带 `--force-input` 强制覆盖`,退出码 5。
- 报告当前解析出的 profile,让用户清楚下一步走的是哪个方言。

## 约束

- 不假设子模块一定存在:无 `.gitmodules` 的仓库 `submodule update --init --recursive` 是 no-op。
- 不修改 `init_xcodedev.py`;所有路径/分支逻辑都在脚本里。
- 不在脚本之外直接 `git clone` / `git pull` / `git submodule`。
- `--update` / `--force` 完全透传,本命令不二次确认。
- profile 解析失败(读 `change.yaml` 拿到非枚举值、扫描发现未支持 profile 等)按"无效输入"重问,不擅自回退。
- 产物落档(`--input`/`--force-input`):冲突默认拒绝,退出码 5,与 `--force`(环境侧)解耦。
- `change.yaml` 落点是 `xc/xtemp/change.yaml`（gitignore）；`1-spec-clarify` 应直接 update 这份 yaml 补 module，per-module 产物落 `xc/xtemp/<module>/`，不再使用仓库根 `xtemp/`。
- 进入流程节点前应先调一次 `0-init-env`,但本命令不强制要求 —— 用户显式跳过也行。

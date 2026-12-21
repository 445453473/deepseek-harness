# 源码能搜哪、能改哪、能读几下

见对照。

## 1. 对照

- 对照：能改哪些目录、能搜哪四处、Grep / Read 几次。
- 不对照：类落哪一层、字段怎么声明、焊环怎么写、阶段产物目录。

## 2. 做法

1. **硬卡**：只改本系列 `game_<series>/common_game/` 与本玩法 `game_<series>/<game>_server/` 里本轮落点。没有本轮授权，禁止改 `mah_frame/**`、他系列、`_archive`、`_golden`。同系列兄弟 `*_server` 与 `common_game` 既有派生类只读；禁止删除 / 改名 / 清空文件，删除或改名任何文件都要本轮授权。
2. **硬卡**：搜索只用 Grep / Glob，每次必须带 `path` = `{code_root}/src/` + 叶子。只许四处：本系列 `common_game`、本玩法 `*_server`、`mah_frame`、`game_simple/common_game`（只读：零差不是父类，父类是框架基类；禁止对着脚手架 diff 研究，也禁止按它整表另起）。`<series>` / `<game>` 只许换成已注入的 `logic_series` / `logic_game`。除本系列和 `game_simple` 以外的 `src/game_*` 一律他系列，禁止 Read / Grep / Glob。
3. **硬卡**：`path` 省略、写成 `src/` / 仓库根 / 只写叶子 = 禁止。禁止 `**/server_data.h` 从根上 Glob。
4. **硬卡**：框架 / 脚手架 / 他系列的 `*.cpp` 默认禁读。本步 / 本类父类那一个 `.cpp` 可以 Read。看接口先 Read `*.h`。`mah_frame` 与 `game_simple` 只读父类那一对 `.h` / `.cpp`，禁止再拆其它框架 cpp。
5. **硬卡**：input + how 够写步骤就不要搜实现。清单标 ① 禁止 Grep 确认父类已有。② overlay 调父类虚函数 / 框架口时，必须 Read 父类那一个 `.h` 核对宿主与签名；对应 `.cpp` 可以读；how 点名了符号也不豁免。禁止拿父类 cpp 当本层实现抄本，禁止再读其它 `.cpp` 对实现。③ 签名 how 里没有才 Grep 白名单 `*.h`。禁止 Grep 另一 type 的源码落点。
6. Grep 空命中时，源码仍可能在工作区。按算出的全路径 Read `.h`；禁止因为 Grep 空就当源码不在、禁止扫邻目录探树。
7. **硬卡**：禁止 Shell、禁止 Read 目录、禁止扫他系列和整树。禁止对未注入产物 Glob / Grep。禁止 `git status` / `git diff` / `git log`。禁止按 `GameState` / `kGameState*` 搜文件找落点。
8. **硬卡**：Grep / Glob 最多 3 次。第 3 次之后按已注入符号写盘。业务源码 Read：算出的那一对各一次、本层 `include_*_com.h` 一次、父类头一个 `.h`；对应 `.cpp` 可以再读一次。

### 硬卡：存量代码只读（严禁改动已有代码）

- 本轮流程启动前已有的源码是存量：禁止擅自修改、覆盖、改名、删除；「只增字段 / 只增方法 / 补 include」也是修改。
- 本轮生成的骨架不是启动前存量：须有对应生成记录和文件依据，经逐文件授权后按已定设计填充；仅凭文件为空或看似模板不能认定来源，来源不明按存量处理。
- 本轮骨架仍受目录归属和写码前快照约束；写码前已存在的可写文件须逐文件授权，只读目录不得修改。
- 存量需要补符号时用新增文件继承/扩展，或回上游改设计；无法满足即停手登记，禁止先改存量代码。
- **差异承载按「系列类是否已存在」分两种，不要混用**：
  1. 系列类已存在 → 差异只能在玩法层 `<game>_server/**` 新增子类 `override`/派生，禁止回到系列层改父类；
  2. 系列层尚无该类（首次成为系列类）→ 允许**新增**系列文件（按 `CommonGame<StepKey>` 与 `common_game_com_<kind>.*` 命名），既有系列文件仍不得改动；新增决定必须先在 2-arch / 3-design 落定，写码不得自行扩系列面。
- **禁止把父类实现当抄本**：只允许 Read 父类那一个 `.h` 核对签名；禁止照抄父类 `.cpp` 逻辑到玩法层，也禁止照抄 `*_server` 存量实现。
- 唯一例外：用户逐文件明确授权，并把 `scope=write_existing` 写入 `runtime/access_audit.jsonl`。
- **授权证据**：逐文件授权写 `4-code/runtime/code_auth_allow.yaml`，每项含 `path`（相对本系列源码根）、`action`（modify/delete）、`evidence`（用户确认依据），可选 `module` / `run_id`；检查器只校验证据与实际改动一致，未登记即阻断；P0 不接受普通 waiver。
- **写码前快照**：`tool-ci-check-existing-code.py --snapshot` 冻结源码哈希（含 version/module/series/game/run_id）；新 stage-run 不得用已修改源码重新冻结；快照缺失、损坏、身份不匹配或旧格式空 `{}` 判失败；确需重建基线用 `--force --reason <依据>`，理由随快照留证。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `{code_root}/src/` + 叶子 | Grep / Glob 的 `path`；每次必填；禁止省略、只写叶子或仓库根 |
| `*.h` | 接口默认只读 `*.h`；父类那一个 `.cpp` 可以读；其余框架 / 脚手架 / 他系列禁 `*.cpp` |
| 文件删除 / 改名 | 本轮授权才做；同系列兄弟变体与 `common_game` 既有派生类只读 |
| 四处白名单 | 本系列 `common_game` / 本玩法 `*_server` / `mah_frame` / `game_simple/common_game` |

## 4. 反例

1. `dir` / `findstr` 扫 `mah_frame` 或仓库根。
2. 三次 Grep 空就当源码不在工作区，去扫邻目录。
3. 只写叶子名当 Grep path（工作区根下没有 `game_<series>/`）。
4. Read 非本类父类的框架 / 脚手架 `.cpp` 反推写法。
5. 搜白名单外、`reference_*`、他系列当抄本。
6. 对非父类的框架 `.cpp` 对实现；或 ② 调框架口却不 Read 父类那一个 `.h`。
7. 按 `GameState` / `kGameState*` 搜文件找落点。
8. Grep / Glob 不写 `path`（默认仓库根全局搜）。
9. 打开非本系列 `game_*` 抄玩法或 Data 字段。
11. 对设计产物目录 Glob `**/*.md`，或打开未在本条 `input_files` 的产物文件。
12. 清单标 ① 还用 Grep 确认父类已有。
13. Grep 另一 type 的源码落点。
14. 把同系列兄弟变体目录当生成范围一并删除；或删掉 `CommonGameAction` / `CommonGamePung` 后用 `ActionStep` / `PungStep` 代替。

## 5. RC-*

一类：`RC-RO-WRITE`。一类：`RC-RO-SEARCH`。一类：`RC-RO-CAP`。

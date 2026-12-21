# compare 模式检验规则（review-svr）

> 服务端横切抽检，不是麻将一类。
> 权威：本文件。合同背景：`docs/14-三步产物对比与需求完整性方案.md`。
> 探针：本 skill `scripts/tool-ac-svr-compare-artifacts.py`。
> 不进 1～5 阶段链。不替代 `6-design-detail-check-skill`。
> 对照一局：`xtemp/<module>/`。代码只认脚手架 `code_root` + 白名单两处，禁止扫整棵 `src/`。

先定这一步过没过，再看下一层。概要坏，详设再好看也是在补契约；详设坏，代码编过也是坏。

三问，按顺序：

1. **对题吗**（有没有串层）
2. **钉对了吗**（真源有没有丢、入口对不对）
3. **下一层能不能只用本步产物往下做**

第 3 问只看**本轮**产物是否自洽。spec / 概要 / 详设 / 写码同一套。上一轮备份不是冻结源。后段整链重生成只抄本轮已落盘产物。跨轮改名（key / 字段 / 符号 / 函数名）只报差异，不挡这一问。不该变只认已发 XYID / 同职责番号换号。

抽检默认 3 条编号：一个 `CFG-*`、一个行牌限制（`HU-*` / `OP-*`）、一个 `FAN-*`。有 `--ids` 用用户指定。不要通读。

---

## 0. 目录与阶段

| 步 | 目录 | 产物 |
| --- | --- | --- |
| spec | `1-spec/spec_*.md` | 编号真源。跳过 `spec_index` / `spec_source` |
| 概要 | `2-arch/hld_*.md` + `protocol/*.proto` | 本轮冻结：key / 番枚举 / 宏 / XYID |
| 详设 | `3-design/server/dd_*.md` | 清单编号 + ②/③ `### {符号}` |
| 写码 | `code_root/src/game_<series>/common_game/` 与 `game_<series>/<game>_server/` | 函数体。不搜框架层、他系列 |

`code_root` 默认取 profile 的 `server.code_root`。
`--series` / `--game` 缺省：协议文件名 + 磁盘 `game_*/<game>_server`。

**不合格**：

| 码 | 级 | 何时 |
| --- | --- | --- |
| `SPEC_MISSING` | P0 | 没有 `1-spec/spec_*.md` |
| `STAGE_MISSING` | P0 | `--scope` 点了该步，目录不存在 |
| `STAGE_ABSENT` | P1 | `--scope all` 时该步尚未产出 |
| `HLD_FILE_MISSING` | P0 | spec 有对应前缀，概要目录在，但该 `hld_*` 不在 |

spec 有 `FAN-*` 必须有 `hld_fan.md`；`CFG-*` → `hld_config.md`；`FLOW-*` → `hld_flow.md`。proto 对照认 `hld_proto.md`。

---

## 1. 概要（arch）

概要冻名字和号。不写 `Judge` 步骤、不写类怎么写。

编号在 spec 表「编号」列。HU/OP/SETTLE/BASE **不要求**进 `hld_*`（概要可以只点契约）。必须对上的：

| 前缀 | 在哪找 | 命中 |
| --- | --- | --- |
| `CFG-*` | `hld_config.md` | 编号或配置项中文名（如「底分」）。不要求蛇形 JSON key 与备份相同 |
| `FAN-*` | `hld_fan.md` | 编号或番名；枚举值须是具体数字 |
| ②/③ XYID | `hld_proto.md` 与本地 `protocol/*.proto` | 表里的号能在 proto 里找到 `= N` |

**不合格（P0）**：

1. `ID_MISSING_HLD`：CFG/FAN 在对应 `hld_*` 里既没有编号也没有名称（FLOW 不走这条）
2. `FREEZE_VAGUE`：出现「按需求」；或枚举/字段仍是 `{N}` / `{field_name}` / `{fan_name}`；或只写号段不写具体值
3. `LAYER_HLD`：标题或编号步骤写成 `Judge` / `TestHu` / `CheckHu`；或正文出现玩法 `.cpp` 路径
4. `XYID_MISSING_PROTO`：`hld_proto` 里非 `lml_protocol` 的 XYID，本地 proto 没有对应 `= N`
5. `KEY_HLD_PROTO`（Agent 补判）：本轮 `hld_config` 已写 JSON key，本轮配置袋没有同名字段（或袋有、表没有）。只比本轮表与本轮袋

**不算不合格**：跨轮改名认文首。本步另钉：本轮表与本轮袋不同字 → `KEY_HLD_PROTO`。

过关：详设抄本轮 hld 的 JSON key / 番号 / XYID，不用猜，也不用对齐备份名字。
不过关：回第 2 步，禁止在详设里补冻号。

---

## 2. 详设（design）

详设钉子 + 编号步骤。写码不读 spec，所以这一步必须把条件消化进格子。

对照范围：会进代码的编号（`CFG` / `FAN` / `HU` / `OP` / `FLOW` / `SETTLE` / `BASE`）。

**不合格（P0）**：

1. `ID_MISSING_DD`：该编号没出现在任何 `dd_*.md`
2. `SLOT_MISSING`：清单策略含 ②/③，没有对应 `### `{符号}`` 或格子里没有编号步骤。config 表齐了 §2 允许「无」
3. `SEE_SPEC`：出现「见 spec」「细则不展开」「依赖 HU-* 不展开」「同上」当口径
4. `NAIL_LAYER`：`dd_algorithm` 出现 `IsFanType*`；焊环步骤写在 `dd_logic`（`CreateStep` / `AddNext` 当 logic 入口）
5. `LANDING_DOWNWARD`：宿主落点比被用类型更靠上，被用类型却只有下一层。层级：框架 < 系列 < 玩法。例：`dd_context` 系列，`dd_data` 只有玩法（Context 不能倒挂玩法 Data）

**不合格（P1）**：

1. `READ_WHERE_VAGUE`：蓝图写「读配置」「对齐已有 API」，没有 `GetXxx` / `SetXxx` / `IsXxx` 这种函数名
2. `PLACEHOLDER`：落盘仍留 `{符号}` / `{落点}` / `{查询函数名}`

**不算不合格**：符号 / 读哪函数名与上一轮备份不同。写码对的是本轮 `dd_*`。跨轮改名认文首。

过关：第 4 步只读本条 `dd_*` + how。
不过关：回第 3 步重跑该 type。

---

## 3. 写码（code）

对着本条详设看，不是看编过。只搜白名单两处。

从 SAMPLE 编号对应的 `dd_*` 行取「符号」「落点」。

**不合格（P0）**：

1. `SYMBOL_MISSING_CODE`：符号在落点目录找不到（函数名 / 枚举 / 类名）
2. `LANDING_WRONG`：落点是「系列」，符号只出现在 `<game>_server`、`common_game` 没有
3. `PLAY_FILE_UNEXPECTED`：玩法类是 `—` / `无`，却在 `<game>_server` 为该符号生了 `.h`/`.cpp`

**不合格（P1）**：

1. `CODE_PATH_UNKNOWN`：推断不出 series/game，无法搜
2. `SKIP_FRAME`：落点是「框架」，本探针不搜框架层（只汇报，不判丢）

编译过只说明语法能过。编过也算坏：详设 `TestHu` 写在 `CheckHu`；玩法 `—` 仍生玩法 Step 文件。这类脚本能钉的记 P0，钉不准的留给 Agent 30 秒表。

**不算不合格**：实现符号与上一轮备份不同。对的是本轮 `dd_*` 落点。跨轮改名认文首。

过关：关上 spec 和 hld，只拿 `dd_*` 能指出「这一步对应哪几行」。

---

## 4. 假好（Agent 补判，脚本不必全覆盖）

| 看起来像好 | 其实 |
| --- | --- |
| 概要有类图、继承树 | 串进详设 |
| 详设很长、有伪代码 | 太厚；写码会复制粘贴 |
| 写码搜了很多框架层文件 | 在猜落点 |
| 每个 Step 都有玩法 `.cpp` | 没差异不该生文件 |
| 和上一轮备份名字不同 | 只报差异；不是丢编号。各阶段同一套 |

---

## 5. 断在哪一步

| 症状 | 断在 |
| --- | --- |
| 本轮没有冻结 key / 番号 / XYID（跨轮改名不算） | 概要 |
| 有编号、没有 `### {符号}` 或读哪没有函数名 | 详设 |
| 有步骤、磁盘函数对不上或落错层 | 先看详设钉子；钉子对才算写码 |
| 钉错层（`CheckHu` 当资格） | 详设（how 没吃进去），不要只改代码一处 |

三条里坏一条：记最先断的那一步，回那一步重跑该 type，不要整条管线重来。

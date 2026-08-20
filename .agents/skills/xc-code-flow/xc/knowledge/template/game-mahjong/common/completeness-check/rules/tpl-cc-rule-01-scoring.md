<!--
@xc.asset id: tpl-cc-rule-01-scoring
@layer: tpl
@stage: common/cc
@profile: game-mahjong
@purpose: landing + depth scoring (no file-existence fallback)
@consumers: completeness-check-skill
-->

# 完整度口径（一类）

本模块分三个维度报，**禁止用单一数字冒充「生成代码完成度」**。

| 维度 | 回答什么 | 本脚本 |
| --- | --- | --- |
| 落点覆盖 | 设计里登记的符号有没有出现在去注释代码里 | 算 |
| 实现深度 | 声明 / 非空定义 / 被调用 / 任务已勾 | 算 |
| 逻辑对齐 | 实现逻辑对不对 | **不算**（无对照仓库时为 —；禁止调用玩法专用对照脚本） |

脚本禁止写死某一玩法路径或模块名。

## 1. 落点覆盖

- 分母：`spec_index.md` 中**抽得到设计锚点**的编号，等权平均。麻将 7 类：CFG / BASE / FLOW / OP / FAN / HU / SETTLE。
- 分子：该 SPEC 在 `design/server/M-*.md` 表里抽出的落地符号，在**去掉注释**后的生成代码中出现的比例。精确命中记 1.0，`FillMsg`/`Msg`/`Box` 别名记 0.7。
- 符号抽取必须按词边界（含 snake_case）。禁止注释命中、禁止把 `SendSceneOnRelinkIdle` 切成 `kIdle`。同一 SPEC 上被更长符号包含的短 token 丢弃。
- **禁止**按 `task_server.md`「覆盖:」文件是否存在计分。抽不到锚点 → **设计缺口**：0%、不进平均、单独列表。
- **有锚点条数为 0**（全是缺口/豁免）时，落点与深度都是「—」，**禁止报 100%**。CLI 打 `[ERR]` 并以非 0 退出。
- 表格行：`expand` 后 ≤10 个编号照常抽符号；>10 个编号的范围行作为弱锚点（深度再 ×0.5），报告单独列出，不与强锚点混成一排同分。
- `bundle.yaml.exempt` 中的编号记豁免，不进平均。某一类全部豁免或全是缺口时显示「—」，不是 0.0%。
- `score.yaml` 只写 `landing` / `depth` / `gap`，不写 `overall`。

## 2. 实现深度（有锚点的条目）

四档，取该 SPEC 各 token 的平均：

| 档 | 权重 | 条件 |
| --- | --- | --- |
| 声明 | 40% | 符号可见，无非 stub 函数体 |
| 定义 | 70% | 有非空、非 stub 函数体 |
| 接线 | 85% | 定义且被其它函数调用（`.h` 声明 `Type Name();` 与定义本身不计调用） |
| 验证 | 100% | 接线且对应任务卡为 `[x]` |

stub：空函数体、`return false/true/0/nullptr`、**剥注释前**的原始函数体含 `TODO`/`FIXME`/`未实现`。别名命中再 ×0.7。

任务卡：只把 `- [x]` 视为已勾；`- [ ]` 不能抬到验证档。勾选状态**不**单独当落点分。

## 3. 扫描范围（按玩法解析，不写死）

- `code_root` 来自 bundle `scan.code_root` 或 `--code-root`。
- `series` / `game` 来自 `--series` / `--game`，缺省依次：模块 `protocol/*_protocol.proto` 文件名 → `hld.md` 中的 `series=\`…\` / game=\`…\``。
- 实际扫描：`src/game_{series}/common_game`、`src/game_{series}/{game}_server`，外加 bundle `extra_roots`（如 `src/mah_frame`）。
- 排除平台/陪打子目录与 `*.pb.cc` / `*.pb.h`。即使 PyYAML 缺失，默认排除仍必须生效（lite 解析 + 脚本内默认并集），禁止静默扫进生成桩与陪打目录。

## 4. 明确不做

- 不拿线上/参考仓库做类配对、函数 diff、文本相似度；不调用玩法专用 `ref_compare`。
- 脚本与规则禁止写死某一玩法目录名或模块名。
- 不把「落点覆盖 100%」写成「实现完成」。
- `GENERIC_SKIP` 只剔除几乎每个麻将类都有的框架符号；禁止把结算/配置业务符号（如 `CalcFanPoint`、`MsgSettleEx`、`gold_config`）写进黑名单。

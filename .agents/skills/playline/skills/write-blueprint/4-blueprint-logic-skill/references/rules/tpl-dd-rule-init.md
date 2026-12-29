## 归属硬卡（生成前）

- 读 `blueprint/runtime/code_ownership.yaml`：`writable` 才允许落实现，`readonly` 禁止设计成要改的落点。
- `series_state=existing` 时系列公共层只读：落点 ② 只允许「复用」；「调整 / 新增」必须落 ③（玩法目录）。`series_state=new` 时 ② 才可调整/新增。
- 调整 / 新增必须填 `target_h` / `target_cpp`；目标必须 `writable` 且与落点一致（① 框架 / ② `common_game` / ③ `<game>_server`）。缺目标或目标非 writable = 不合格，禁止只写落点口头合规。
- 框架或只读层没有这段行为：在 writable 的玩法目录继承重写，不停。玩法目录也没有可覆写的钩子：才停这一条并写缺口 / `upstream_blocked`，禁止在 blueprint 临场扩权，禁止询问。

## 规则目标

- 一个 Agent 只写本 type。禁止写另一 type、另开章节、另开产物文件。
- 禁止读另一 type 的 publish/rules。input 只认本条 yaml `input_files`。原卡、协议和基线只按本 yaml `lookup_paths` 检索：原卡按 ID，协议按消息短名，基线按符号。不整包读取，不另开路径。
- 源码只准 how-readonly 白名单里的 `*.h`。禁止读他系列当抄本。
- 禁止 AskQuestion。含糊按 input how + 本条详设拍板并落盘。

框架/写法口径认本条 `input_files` 里的 how/fact。本文件不复述。

## 判定规则

对照本条 publish 清单里的 `策略` 列与 `落点` 列。

- 策略只填：复用 / 调整 / 新增
- 落点只填：① / ② / ③（① 框架 / ② 系列 / ③ 玩法）
- 复用=基线已有只引用，不写蓝图。调整=同符号取值/语义变。新增=基线没有
- 调整 / 新增写蓝图。落哪一层认 input how，本文件不复述

## 产物规则

- 禁止「同上 / 见上 / 同某某 / 并入上组」。每格写全。
- publish 的 `>` 行，落盘整行删除。产物只留标题 / 表 / 格子 / 禁令。
- 只填本 type publish 已有章节和列。禁止模板外章节、禁止自造表头。
- 已有非空：只修 prompt 所贴报告失败点。无报告且文件缺失或空：才按 publish Write 整份。禁止按闸门判定反推符号。重派同一口径。
- 需求依据填写 `hld_flow` 焊环步骤链中的原卡 ID；复用行也要引用原卡，不另发编号。
- 落点只填：① / ② / ③（框架 / 系列 / 玩法）。
- Step 行的 `策略` / `落点` / `系列类` / `玩法类` / `派生依据` **照抄** `step_strategy.md` 对账单字面。禁止空、禁止另编号、禁止自造依据。本篇禁止自己判某个 Step 要不要派生。对账单策略列是「未产出」= 该行详设还没落盘：这一行不焊、不标复用，StepKey 记入 `blueprint/runtime/step_repair_rounds.md`。禁止从本篇再派 Step。其余行照抄。对账单没有的步骤链行不叫未产出：按 how 默认 ① 写入，禁止空回。
- §2 蓝图的组数、范围、标题格式一律认本条 publish。本文件只管：禁止「见账本 / 细则不展开」；划边界必须点名函数或另一份 dd_*。
- §2 蓝图只给焊装表每个 ②/③ 具名类各写一组 `###`（标题带该行「符号」列 ident），① 不写蓝图；每格写全 = 本组 `CreateStep` + Init 入口差异。焊装表是 `AddNext` / `AddNexts` 唯一出处，禁止在格子里再抄边。行牌钩子正文禁止进本格。
- 焊装「一句话」里的创建写成 `符号 = CreateStep<类>(gi)`。「符号」列与等号左边的变量同名，后面的 `AddNext` / `AddNexts` / `SetFirstStep` / `SetResultStep` 用这个变量。禁止只写裸的 `CreateStep<类>(gi)`。
- `派生依据` 逐字抄 `step_strategy.md` 对账单该行；禁止空 / `—` / 原子项 ID / 步骤链「序」。复用写本行 `XxxStep::Method`（HuChoose 写 `CheckIsEndGame`）；`ResultStep` 不走这条。Step 行的 `策略` / `落点` / `系列类` / `玩法类` 只抄对账单字面。

## 状态键硬卡

- §1 清单与焊装表的每个 `CreateStep<T>` 行必须填 `state_key`，且全表唯一；禁止两个 Step 共用同一 state。
- `state_key` 必须与对应 `dd_step_*` 的 `state_key` 逐字一致。

## 落盘顺序

- 第一刀从 `step_strategy` 抄目标文件。
- 同一 Agent。按刀口写，禁止另派 Agent。未打满刀口禁止打印 ✅。第一刀、第二刀落盘后禁止打印 ✅；第三刀 §3 落完才打印 ✅。禁止把第一刀 Write 当成交卷
- **12000 / 只追加**：只约束第一刀之后。禁止整份重写已落盘的 Step 行 / 焊装
- 本回合只构思本刀。禁止在 reasoning 预写后续刀或全文
- 第一刀之后只用 **StrReplace** 追加。禁止整份覆盖
- 每刀落盘后再写下一切。没有落盘禁止打印 ✅
- 刀口：
  1. **第一刀（焊环）** 只准读：本条 publish / rules、焊环对照用的 `knowledge/`、`step_strategy`、`hld_flow`。有步骤链且对账单没有策略列「未产出」= 本刀有出处，必须立刻 Write：对账单抄下来的 Step 行 + 步骤链多出来的基类行 + 整表焊装（`CreateStep` / `AddNext` / `AddNexts`）。禁止用组墙 / 挂番 / `InitSuits` / 后刀对照卡停写。编号抄 `hld_flow` 焊环步骤链「序」列；StepKey 抄该表 Step 字面。后一步是单名 → 清单下一跳抄该名，焊装 `from->AddNext(后继)`。后一步是 `hub {闭集}` → 清单下一跳空或「焊装花括号」，焊装 `from->AddNexts(hub, {闭集})`。后一步是 `—` → 清单下一跳空，该行只 `CreateStep`，禁止给 Action / HuChoose 写 `AddNext` / `AddNexts`。禁止带 §2。禁止写组墙 / `AddFanType` / `InitFanType` 行。禁止 Read `input_files` 里路径含 `blueprint/server/dd_` 的文件、各 `dd_step` 正文、整份账本。对账单里「未产出」的 StepKey 不写进行、不 CreateStep，前后步指向它的不写 AddNext；其余行照写。缺的 StepKey 追加进 `blueprint/runtime/step_repair_rounds.md`，禁止从本篇再派 Step。禁止空返回
  2. **第二刀（组墙 / 挂番进 §1）** 第一刀文件已在磁盘上才读。邻篇 `dd_data` / `dd_fantype` / `dd_config` 缺出处再读，把组墙 / `AddFanType` / `InitFanType` 行追加进 §1。禁止翻 `dd_step` 正文
  3. **第三刀（§2 / §3）** 按已落盘焊装表调整 / 新增行数 M 分片补 §2，每批最多 2 只，批数 = M÷2 向上取整，按表序连续切片。最后 Write §3 禁令
- 重派同一口径：对账单没有「未产出」且文件缺 / 空 → 仍只写第一刀，禁止顺手补第二 / 三刀

## 交卷硬卡

- 每个焊装行只出现一次；父类 / 钩子名认代码与 dd_step。
- 标题层级照 publish；按本条刀口顺序落盘。
- 禁止新起类名。

## 生成硬卡（防复发）

- `策略 / 落点 / 系列类 / 玩法类 / 派生依据` 必须逐字抄 `step_strategy.md`；禁止 `CommonCommonGameX`、禁止把 `CommonGameAction` 写成 `CommonCommonGameAction`。
- 挂番 ident 必须逐字抄 `contract/hld_fan.md` 冻结表；禁止脚手架旧拼（如冻结 `kGftidPengPengHu` 时不得写 `kGftidPengpengHu`）。
- 每个 `unit_inputs` 原子项必须在本篇 §1/§2 点名，禁止漏项。

## 归属硬卡（生成前）

- 读 `blueprint/runtime/code_ownership.yaml`：`writable` 才允许落实现，`readonly` 禁止设计成要改的落点。
- `series_state=existing` 时系列公共层只读：落点 ② 只允许「复用」；「调整 / 新增」必须落 ③（玩法目录）。`series_state=new` 时 ② 才可调整/新增。
- 框架或只读层没有这段行为：在 writable 的玩法目录继承重写，不停。玩法目录也没有可覆写的钩子：才停这一条并写缺口 / `upstream_blocked`，禁止在 blueprint 临场扩权，禁止询问。

## 规则目标

- 一个 Agent 只写本 type。禁止写另一 type、另开章节、另开产物文件。
- 禁止读另一 type 的 publish/rules。input 只认本条 yaml `input_files`。原卡、协议和基线只按本 yaml `lookup_paths` 检索：原卡按 ID，协议按消息短名，基线按符号。不整包读取，不另开路径。
- 源码只准 how-readonly 白名单里的 `*.h`。禁止读他系列当抄本。
- 禁止 AskQuestion。含糊按 input how + 本条详设拍板并落盘。

框架/写法口径认本条 `input_files` 里的 how/fact。本文件不复述。

## 判定规则

对照本条 publish 清单里的 `策略` 列与 `落点` 列。

- 策略只填一个词：复用、调整、新增。禁止并写。
- 落点只填：① / ② / ③（① 框架 / ② 系列 / ③ 玩法）
- 复用：基线里已经有本玩法要求的行为。本篇只引用，不写蓝图。调整：基线有这个符号，但这段行为基线里没有。本篇写蓝图。新增：基线没有这个符号。本篇写蓝图。
- ①/②/③ 是落点，禁止抄进策略格。上游标了调整或新增时，本篇必须相同，禁止改成复用。上游标了复用，只说明概要写成了复用。基线里没有这段行为时，本篇自己写成调整并写蓝图。不改概要产物，也不因这一列停步。不提供=不落实现并登记。
- 调整 / 新增写蓝图。落哪一层认 input how，本文件不复述

## 产物规则

- 禁止「同上 / 见上 / 同某某 / 并入上组」。每格写全。
- publish 的 `>` 行，落盘整行删除。产物只留标题 / 表 / 格子 / 禁令。
- 只填本 type publish 已有章节和列。禁止模板外章节、禁止自造表头。
- 已有非空：只修 prompt 所贴报告失败点。无报告且文件缺失或空：才按 publish Write 整份。禁止按闸门判定反推符号。重派同一口径。
- 需求依据填写原卡 ID；复用行也要引用原卡，不另发编号。
- 落点只填：① / ② / ③（框架 / 系列 / 玩法）。
- §2 标题格式照本条 publish 落，禁止另立。复用不写蓝图。禁止「见 spec / 细则不展开」。划边界必须点名函数或另一份 `dd_*`。
- `LoadBox` / `LoadGold` 格子每个已冻 JSON key 必须出现 `contains("该key")` 字面（引号内等于该 key；「不另开 key」除外）。禁止 `contains("<key>")` 后顿号清单当过。禁止只举几个当代表。
- LoadBox / LoadGold 格子禁止字面 `SetXxx`（有无括号）/ `<key>` / `<fan_key>` / `kGftid*` 占位；每个已冻 key 写真实 contains 与真实 setter / ident。
- Logic §2 格子禁止出现 CreateStep / AddNext / InitSuits / AddFanType。

## 落盘顺序

- 同一 Agent。按刀口写，禁止另派 Agent。未打满刀口禁止打印 ✅
- **12000 / 只追加**：只约束第一刀之后。禁止整份重写已落盘的 §1
- 本回合只构思本刀。禁止在 reasoning 预写后续刀或全文
- 第一刀之后只用 **StrReplace** 追加。禁止整份覆盖
- 每刀落盘后再写下一切。没有落盘禁止打印 ✅
- 刀口：
  1. **第一刀（§1）** 只准读：本条 publish / rules、本条 `knowledge/`、账本 / 概要。立刻 Write 完整 §1。符号抄本条 knowledge 做法里的方法闭集；编号抄账本字面。禁止带 §2 格子。禁止 Read `input_files` 里路径含 `blueprint/server/dd_` 的文件。禁止空返回
  2. **第二刀（非 Load 的 §2）** 第一刀文件已在磁盘上才读。邻篇 `dd_define` / `dd_data` / `dd_config` 缺出处再读。按已落盘 §1 里不是 `LoadBoxJsonConfig` / `LoadGoldJsonConfig` 的调整 / 新增行写 §2。禁止写两只 Load 格子
  3. **第三刀（Load）** 再读 `dd_config`（已冻 key）与缺出处的 `dd_data`。只追加两只 Load 格子，按 key 分片，每批最多 8 个 `contains`。最后 Write §3 禁令
- 重派同一口径：文件缺 / 空 → 仍只写第一刀，禁止顺手补第二 / 三刀

## 交卷硬卡

- 每个 Load / 逻辑行只出现一次；key 认 dd_config。
- 标题层级照 publish；按本条刀口顺序落盘。
- 禁止新起 key。
- 逻辑入口若派发事件，步骤里写 `hld_define.md` 的事件名，以及 `hld_proto.md`「事件与消息」表的触发阶段、短消息名和字段。消息名必须在协议冻结表中。没有事件写无。不采用协议清单里的全限定名。

## 生成硬卡（防复发）

- 番型 ident 必须逐字抄 `contract/hld_fan.md` 冻结表；禁止脚手架旧拼（如冻结 `kGftidPengPengHu` 时不得写 `kGftidPengpengHu`）。
- LoadBox/LoadGold 的 setter 与 ident 必须来自冻结 key / 冻结表；禁止写占位或旧拼。
- 类名与 `step_strategy.md` 字面一致，禁止 `CommonCommonGameX` 双前缀。

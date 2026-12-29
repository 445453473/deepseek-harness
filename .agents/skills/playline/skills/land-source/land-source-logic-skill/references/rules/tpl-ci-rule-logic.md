## 规则目标

- 一个 Agent 只写本 type。禁止写另一 type、另开章节、另开产物文件。
- 禁止读另一 type 的 publish/rules。整份只认本条 yaml `input_files`。`lookup_paths` 只按符号检索，禁止整份读取。
- 源码只准 how-readonly 白名单里的 `*.h`。写码禁止为找落点而搜。禁止读他系列当抄本。
- 禁止 AskQuestion。格子已写的步骤必须落成代码，禁止另造。格子没有的口按 input how + 本条详设补并落盘。

框架/写法口径认本条 `input_files` 里的 how/fact。本文件不复述。

## 跨约束与规则账本

- 配置解析与跨约束写法按本条 `input_files` 中对应知识卡和详设执行。
- `blueprint/runtime/rule_ledger.yaml` 只读 `rules[].asserts[]`：`file` 是要改的代码文件、`pattern` 是改完后必须命中的写法、`expect` 是 present / absent。`landing` 只说明这条规则由哪篇详设承接，不指导写码。

## 判定规则

对照本条详设产物的 `策略` 与 `落点` 列。策略只填 ①/②/③，定义固定：

- ① 复用=基线已有只引用
- ② 调整=同符号取值/语义变
- ③ 新增=基线没有
- 不按详设写代码只有一处：详设策略是复用，也就是上面的①，并且父类方法体没有详设点名的行为。此时只在玩法目录新增子类覆写，不改框架，不改已有系列文件。行为只抄详设已点名的句子。详设没点名的不编，这一口记入报告，停这一口的下游，同 type 其他符号继续。其余仍只按详设写。

## 产物规则

- 写码路径 = publish + 本条详设落点。禁止 yaml 写死业务路径。
- 只用 Grep/Glob，最多 3 次，满了必须写盘。禁止 Shell、Read `*.cpp`、Read 目录、git 当落盘证据。
- 落盘不认文件非空。缺失/空、本条 how 判定仍是脚手架、或落点仍含 how 反例：按本条落盘顺序刀口 Write，禁止整份一次写完 Load。已按 how 落盘、只漏符号：只修缺口。禁止把脚手架当交卷。
- 禁止自己探 spec / hld。格子缺出处才读本条已灌邻篇；详设已立项的禁止拿 spec 另造。蓝图每步必须有代码。UTF-8。注释禁止 `???`。
- 清单 ②/③ 行每个 `符号` 在落点代码里有对应；① 不要求符号出现。编号对不上的不写。

## 落盘顺序

- 同一 Agent。先声明 + 非 Load 函数体 + Load 函数壳，再分批往壳里补 contains，最后核落点齐。禁止另派 Agent。未打满刀口禁止打印 ✅。第一刀落盘后禁止打印 ✅；Load 批数打满才打印 ✅。禁止把读完 input 当成交卷
- **12000 / 只追加**：只约束往 Load 壳里补 contains。禁止整份重写已落盘的声明 / 非 Load 函数体 / Load 函数壳
- 本回合只构思本切片。禁止在 reasoning 预写后续切片或全文
- 补片只用 **StrReplace** 追加或替换本批 `contains`。禁止整份覆盖
- 每批落盘后再写下一批。没有落盘禁止打印 ✅
- 刀口：
  1. **第一刀（声明 + 非 Load + Load 壳）** 只读本条 publish / rules、本条对应写法知识卡、详设及定义篇、落点已有 `*.h`（路径认 publish + 本条详设落点，禁止 Glob 找文件）。读完立刻 Write：`.h` 全部 ②/③ 声明 + `.cpp` 非 Load overlay + Load 函数壳。父类调用按已注入知识卡与详设，壳里不写 `contains`。禁止 Read 邻篇配置 / 数据详设。禁止 Grep/Glob/Shell。禁止空返回
  2. **第二刀（Load contains，按批）** 第一刀文件已在磁盘上才读。邻篇 `dd_config`（已冻 key）与缺出处的 `dd_data`。how-readonly 白名单头文件。只往已落盘 Load 壳里 StrReplace 追加 `contains`，禁止重写函数壳 / 父类调用。按已冻 key 分片：每批最多 8 个 `contains`，批数 = M÷8 向上取整。先 Box 后 Gold。按表序连续切片，禁止跳着挑，禁止一轮构思完全部 contains。每批落盘前报「Load 第 k/n 批，本批 X 个 contains」；本批 StrReplace 落盘后才构思下一批。无 Load ②/③ 行则本刀跳过
  3. 最后核落点齐。不另开产物
- 重派同一口径：文件缺 / 空 / 仍是脚手架 → 先写第一刀（含 Load 壳），同一 Agent 再按批打满第二刀。禁止第一刀没落就写 contains，禁止重派时把全部 contains 一次写完

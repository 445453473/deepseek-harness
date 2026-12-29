# promote 回写标准（防写乱 / 写错 / 写冗）

**唯一 home**：回写规则以本文为准；`rules.md`「promote」与本 skill 步骤只指针到此。
目标：用例绿且证据齐时，把**已验证差分**写回 KB，且不破坏「一事一地」与**卡格式标准**。
KB 读序 / 角色：`_common/README.md` 学习脊柱；`index`=登记表、`ladder-map`=挂阶差分、`CONSUME`/families=附录生成物（禁手改）。

## 一句话

只回写 **scenario → `*/data/<kb_id>.md` 的 Index段 + 场景体**；`index.md` 只动**登记列**；其余文件**默认不动**。
回写后的卡必须符合该类型 `_common/<feature>/rules/data-schema.md`（`kb --check` 绿）。

## 卡格式标准（写前 / 写后必认）

| 块 | 内容 | 真源 |
| --- | --- | --- |
| **Index段** | `语义定义` → `验什么` → `限制` → 可选 `改什么（相对基于阶）` → 有差异时必填 `配置变更`（6 列） | data-schema；FAN/OP 同序 |
| **场景体** | `<N> 人`（手牌/Action[/终局]）→ 期望（OP）→ `断言` | 同 |
| **kb_id** | 命中类型 `case_id.pattern`（见下） | config.yaml + `ids.kb_id_problem` |
| **用例维度** | `名` 或 `名：功能项`；与登记表同句 | promote「名和功能」 |

**kb_id 标准**

| 类型 | 合法形态 | 例 |
| --- | --- | --- |
| 操作 | `{MODE}-{CHI\|PENG\|GANG\|…}-{nnn}` 或本游 `{MODE}-OP-{SEMANTIC}` | `NJ-CHI-001`、`YN-OP-AN-GANG` |
| 番型 | `{MODE}-FAN-{语义键}`[+方法/重复后缀] | `YN-FAN-MENQING` |

禁止：`-M01` 进 kb_id；管线 CASE_ID；把 settlement 字段写进 data。

新卡 / `fix`/`add` 正文：**验什么、限制必填**（Index段）；禁止「验证点/场景流程」进语义表；禁止机读番型 ID 进 Index段。
scenario 已有非空 `## 配置变更`（6 列）时：`fix`/`add` **必须原样保留**该节写入 KB；丢节或漏键 = 本卡 opt-in 静默依赖（禁止）。类型级测试取值写 2-common，不靠本闸冒充卡级声明。无差异时不造空节。

## 与 KB 优先对齐

| 用例态 | promote | 禁止 |
| --- | --- | --- |
| base/reuse + **exact** | 只 `confirm`（不改卡） | `add`/`fix` 覆盖同卡 |
| base/reuse + **exact**（内容覆盖用 fix） | `fix`（仅本模块基座卡） | 改他游库 |
| 派生 **new**（无同名同功能） | **仅全绿后** `add` 到**本游戏库**；维度 `原名：功能项` | 指定前先落未验证卡；派生表挂 exact 再假装 add |
| 派生 + exact | **先**改覆盖为复用/基座并迁 base-cases（`derived_exact` 硬红） | 带着双轨 `--apply` |

`--apply` 成功后若返回 `coverage_tips`：按 tip 改 3-req「覆盖」为复用/基座，用例在 base-cases，再 `cases scaffold`/`check`——**禁止**下局仍当派生缺口。

## 一事一地（写前必认）

| 事实 | 唯一 home | promote 可否写 |
| --- | --- | --- |
| 验什么 / 限制 / 改什么（相对基于阶） / 配置变更 | `data/<kb_id>.md` **Index段** | `fix`/`add`：从 scenario 合并；非空 `配置变更` 必须保留；**禁止**塞进 index 列 |
| 牌面 / 步骤 / 断言档 | 同卡场景体 | `fix`/`add`：覆盖或新建 data 卡 |
| 登记行 | `index.md` | `add` 必写一行；`fix` 仅当登记错才改；**无**验什么/限制/类型插件ID列 |
| 用途（下一局按这句话选卡） | 卡内 `用例维度`，登记表有该列时写同一句 | `fix`/`add`：本阶缺口有用途就写成这句；`confirm` 不新造用途 |
| 机读类型插件ID / 期望结算 | `settlement/<kb_id>.md` | **禁止** promote 写 |
| 类型插件倍数/条件表 | `knowledge.md` | **禁止** |
| 语义键/组合认类型 | `composition.md` | **禁止**（须改时走设计面/kb 工具，不经 promote） |
| 挂阶/不启用裁定 | `ladder-map.md` | **仅** `add` 且有明确挂阶意图时写差分行；禁止抄全表、禁止写实跑证据 |
| 跨基座入口/清单 | `CONSUME.md` / catalog / families | **禁止手改**；`--apply` 后由 `kb --check` / catalog 刷新 |
| 实跑证据 / SO / replay | 验证面 runtime | **禁止**进 KB |

## 种类硬卡（防写错）

| kind | 允许动作 | 禁止 |
| --- | --- | --- |
| `confirm` | 不改任何 KB 文件 | 假装「确认」却改卡；为本游 `add` 镜像 |
| `fix` | 备份后覆盖**本模块基座**已有 `data` 卡；可选修正错误登记行 | 改他游库；无备份硬盖；把 settlement/knowledge 写进 data；缺 Index段 |
| `add` | 新 `data`（齐 Index段+场景体）+ `index` 一行；可选 ladder-map **样例牌**挂阶。同名、功能项不同时加进**本游戏库**，用例维度写成 `原名：功能项`；kb_id 须过 `kb_id_problem` | 同名同功能再开一张；正文与已有卡全同仍 add；无功能项差；`kb_id` 带 `-M` 或不合 pattern；目标卡已存在仍 add |
| `pending` | 不写盘 | 证据不齐却 `--apply` |

共同前置（缺一不可）：`passed` + 实跑全 pass + 正式 SO + `live_run=true` + scenario 相对 promote 指纹**未变**。

没有 `--kind` 不生成计划。`pending` 不进入 `--apply`，也不算回写失败。

## 名和功能

选卡、去重清单、回写定种用这一条。先认名，再认功能项。两边都取所引卡和已通过场景。

| | 取什么 | 写成 | 不算 |
| --- | --- | --- | --- |
| 名 | `用例维度` 冒号前。没有这格时用番型名或动作 | 冒号前原样留下 | 标题里的牌面故事、`-M01` 后缀 |
| 功能项 | 自己摸打行有没有「过」；有没有 `replace=`；余牌门槛；`验什么` 的规则句 | 冒号后这一句 | 来源措辞；手牌张序；`验什么` 没变的牌面重排 |

同名且功能项相同：过滤。选库里那张。正文一致 → `confirm`，不写库。`--apply` 遇到已有的同名同功能卡，不再开卡。
同名且功能项不同：不过滤。本游戏库没有这句功能 → `add` 到本游戏库，不改通用基座。用例维度写成 `原名：功能项`，登记表同一句。下次按这句选卡。

**不算功能项差（禁止据此另开卡 / 禁止当 add 理由）**：结算分差、倍数、`fan_points`/净分、断言松核对拍字段；仅 `cancel`/自回合无「过」、牌面张序、验什么措辞重排。功能项只认规则句（选补、余牌门槛、漏碰、番型名本身等）。

杠里已经分开的功能项：

| 卡 | 名 | 功能项 |
| --- | --- | --- |
| YN-GANG-012 | 吃碰杠操作-吃碰杠选择 | 直杠后从墙尾两张里选补 |
| YN-GANG-013 | 杠操作-单杠选择 | 补杠被抢杠胡 |
| YN-GANG-016 | 杠操作-单杠选择 | 有杠权直接出牌 |

再进来一张，名和其中一项都对上，就过滤掉。功能项不同的留着。去重清单只在这时标 `identical`。

## 防写冗（最小充分）

回写正文**只保留**卡契约需要的分节（见 `_common/*/rules/data-schema.md`）。禁止塞入：

- 验证面路径、模块 case_id、`based_on` 管线号、SO 名、replay 摘要
- 「本轮 harness / Agent 备注」、重复的验什么（index 与 Index段各写一遍）
- 与基座卡正文全同的本游镜像（应 `confirm`/`fix`，不 `add`）
- 基础番同名同功能（平胡 / 七对 / 对对胡·大对 / 杠上花等）再 `add` 本游 `YN-FAN-*`；须 `exact` 指向 `10001` `NJ-FAN-*`
- 未变更的 `knowledge`/`composition`/`families` 段落

`index_row`：一行、登记列齐、与卡「语义定义」/用例维度一致；说不清就 `pending`，不准猜。

## Agent 回写清单（完成条件）

**`--apply` 前**

1. 定种能一句话说清；说不清 → `pending`。
2. `add`：已按名和功能项对过各基座同 feature 的卡。同名同功能不另开。`kb_id` 过类型标准。
3. scenario 无类型插件ID/`期望结算` 残留（有则脚本也会拒）；Index段字段可合并进卡。
4. `index_row`（若需要）仅为登记列。
5. 无「派生+exact」双轨未收口。

**`--apply` 后**

1. `cli.py kb --check` 无 `[kb]` 红。
2. 打开刚写的 `data/<kb_id>.md`：Index段存在且无管线垃圾字段；分节顺序合 data-schema；scenario 有非空 `配置变更` 则卡内同在。本阶有用途时，`用例维度` 就是这句用途。
3. `index.md` 无新增验什么/限制/类型插件ID列。登记表已有用例维度列时，该格与卡内是同一句。
4. `settlement/`、`knowledge.md`、`composition.md` **未**被本次 promote 改动。
5. 操作卡：catalog 维度不无依据双镜像；类型插件卡：不落与基座全同镜像。
6. 若有 `coverage_tips`：已改 3-req 覆盖并迁表（或记下下一局必做）。

## 失败时

跳过原因写入 promote 报告 / harness `report-queue`；**禁止**手工改 KB「凑绿」。用例问题回 `case_defect` 自修；程序问题走 `program-defects-report.md` → `fixcode`，不经 promote 改 SO。

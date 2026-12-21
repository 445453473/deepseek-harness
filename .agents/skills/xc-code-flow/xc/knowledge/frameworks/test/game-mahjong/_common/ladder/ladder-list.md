# 阶梯清单（逐阶递进）

> 阶段、套状态、依赖（含跨类型依赖）的唯一来源；`xc-test` 直接解析本表派生 `1-sources/ladder.yaml`。分类方法见 `operation-stages.md` / `fan-stages.md`；覆盖口径见 `req-coverage.md`。闸 / 维度 / ID 常量只认 `xc-test core/pipeline/ids.py` 与设计包 `test-design-skill/references/rules.md`（**不**再读外部契约 md）。

## 0. 套

| 类型 | 套 | 名称 | 状态 | 结案模板 |
| --- | --- | --- | --- | --- |
| OP | NJ | 通用操作 | enabled | — |
| OP | GJ | 固定财神操作 | enabled | — |
| OP | FJ | 翻财神替换 | deferred | — |
| FAN | NJ | 通用自摸 | enabled | FAN-NJ-PINGHU、FAN-NJ-DADUI、FAN-NJ-MIANZI、FAN-NJ-QIDUI |
| FAN | GJ | 固定财神自摸 | enabled | FAN-GJ-BAOTOU、FAN-GJ-PIAO-1 |
| FAN | DP | 点炮派生 | deferred | — |
| FAN | FJ | 翻财神派生 | deferred | — |

- 阶的类型、套取自阶 ID（`OP-{套}-…` / `FAN-{套}-…`）；`deferred` 套的阶保留定义，不进执行序。

## 0.1 列定义

| 列 | 含义 | 模块取用 |
| --- | --- | --- |
| 基于阶 | **锚点用例**的数据从哪一阶的用例改出；单值；`—` = 起点或叉入口 | 锚点 `based_on` 取该阶任一用例（不限维度）；`—` 时优先本阶基准例；**无 ladder 基准例 → 不阻断**：先扫本游/基座 `data/`，有同名同功能 → 覆盖=复用/基座、`exact`；**仅无可用卡**才覆盖派生、`知识库匹配=new`（只认 `exact`|`new`；见 [`req-coverage.md`](./req-coverage.md) §1/§3、[`new-game-onboarding.md`](./new-game-onboarding.md)） |
| 改什么 | 基于阶 → 本阶，`项：前 → 后`；**单差分**（同小类升档只改一项；`mode-mark`/`stack-bonus` 约束见 `fan-stages.md`） | 锚点用例「改什么」（再叠加阶段「更改点」） |
| 必须看见 | 本阶通过判据 | 阶段「验什么」草稿 |
| 不要夹带 | 本阶数据禁止出现 | 阶段「不要夹带」草稿；用例「限制 · 禁止」 |
| 必需依赖 | 须全部 `passed` 才可执行本阶；只写阶 ID，不写区间、缩写、变量、通配 | `order.md` 依赖阶段 |
| 建议依赖 | 不阻断 | 仅提示 |
| 财 | `forbid` / `optional` / `require`；操作阶 `—` | 用例「限制 · 必须」 |
| 维度 | 最低必做维度；本游可加。机读 `POS`/`BND`/`MULTI`…；挂阶表中文写 `正向`/`边界`/`多候选`。无窗/禁手用 `POS`/`BND` + `no_window`（真实权限断言后退出），**禁止**再写 `NEG`；`NEG` 只解析存量 CASE_ID | 需求用例维度下限 |
| 无能力 | `waive_when`；只用 §0.2 词表 | 需求状态 `waived` |
| 组合签名 | 番型阶：`语义键`：`组合谓词子集`（写法见 `_common/fan/composition-vocab.md`，须规范）；NJ/GJ 不另写胡法 `src`（组合蕴含的除外），DP 写 `src=discard` | 挂阶 = 签名 ⊆ 需求组合中最具体的阶；同一基座 `ladder-map` 不得同时启用签名相同的两阶 |

- 基准例：`{base}/{type}/ladder-map.md`「挂阶」中阶ID = 本阶且基准例 = 是的用例。
- 基于阶必须在必需依赖的传递闭包内。
- 同阶其他变体（如被拦动作不同）是非锚点用例，由模块 Agent 从锚点或依赖闭包内用例派生，不在本表展开。
- `optional` 阶：最低必过用无财数据；带财变体另加用例。
- `deferred` 行保留定义，不进执行序。

## 0.2 无能力词表

> `无能力` 列只用本表词；新词先登记再用。

| 词 | 含义 |
| --- | --- |
| `no_gang` | 无杠（明 / 补 / 暗杠） |
| `no_ting` | 无报听 |
| `no_replace_pick` | 杠后补牌无候选可选 |
| `no_piao` | 无飘财 |
| `no_cai` | 无财神 |
| `no_fan_in_stage` | 本游无番落入本阶 |
| `no_pinghu` | 无平胡 |
| `no_dadui` | 无大对子（由平胡升档） |
| `no_duidui` | 无对对胡入口番 |
| `no_qingyise` | 无清一色 |
| `no_qidui_nocai` | 无无财清七对系 |
| `no_qidui` | 无通用七对（不限花色） |
| `no_qidui_cai` | 无带财七对系 |
| `no_fulu` | 无满副露番 |
| `no_tianhu` | 无天胡 |
| `no_dihu` | 无地胡 |
| `no_special_hu` | 无特殊胡 |
| `no_shifeng` | 无十风 |
| `no_shifeng_chupai` | 无出牌即胡十风 |
| `no_shisanyao_chupai` | 无出牌型十三幺 |
| `no_shoutishisanyao` | 无手提十三幺 |
| `no_luanfeng` | 无乱风 |
| `no_zhengfeng` | 无正风 |
| `no_qing_dadui` | 无清大对 |
| `no_hunyise` | 无混一色 |
| `no_yitiaolong` | 无一条龙 |
| `no_longbeizhua` | 无龙背爪 |
| `no_dasanyuan` | 无大三元 |
| `no_hunsanyuan` | 无混三元 |
| `no_xinglan` | 无星烂牌 |
| `no_dianpao` | 无点炮胡 |
| `no_fan_cai` | 无翻财神 |
| `no_guo_hu` | 无过胡锁（放过胡后不限制同巡再胡） |
| `no_mode_mark` | 无局规标记加减番维（鸡/花/醒等 `mode_mark`） |
| `no_menqing` | 无门清叠加番 |
| `no_ziyise` | 无字一色 |
| `no_sixiaoji` | 无四小鸡入口 |
| `no_dasixi` | 无大四喜 |
| `no_wumeihua` | 无杠上五梅花 |
| `no_gangshangpao` | 无杠上炮 |
| `no_shuanggang` | 无双杠结算番 |
| `no_hunqidui` | 无混七对（七对+字） |
| `no_qianggang_bonus` | 无抢杠胡额外加番（非胡法能力本身） |

## 1. 操作（OP）

| 序 | 阶ID | 大类/小类 | 名称 | 基于阶 | 改什么 | 必须看见 | 不要夹带 | 必需依赖 | 建议依赖 | 财 | 维度 | 无能力 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | OP-NJ-DRAW | main-chain/draw | 摸牌出牌过 | — | 起点：四人摸、打、过 | 摸、打、过走完 | 吃碰杠窗；任何胡 | — | — | — | FLOW | — |
| 2 | OP-NJ-CHI | main-chain/chi | 单吃与不可吃 | OP-NJ-DRAW | 弃牌：无人可用 → 上家打出可组顺张 | 上家出〔吃,过〕并吃成功；非上家无吃窗后退出 | 多按钮；杠；点胡 | OP-NJ-DRAW | — | — | POS,BND | — |
| 3 | OP-NJ-PENG | main-chain/peng | 单碰 | OP-NJ-DRAW | 手牌：无对 → 有对且他家打出同张 | 〔碰,过〕；碰成功并出牌 | 漏碰；点胡 | OP-NJ-DRAW | OP-NJ-CHI | — | POS | — |
| 4 | OP-NJ-WINDOW | main-chain/window | 多按钮同窗 | OP-NJ-PENG | 同窗按钮：单一 → 多种非胡 | 同窗只选吃/碰/杠/过之一成功 | 以点胡过关 | OP-NJ-CHI、OP-NJ-PENG | — | — | WIN | — |
| 5 | OP-NJ-MING-GANG | main-chain/gang | 直杠与补牌 | OP-NJ-PENG | 手牌：对子 → 暗刻；动作：碰 → 直杠+补牌 | 直杠 → 补牌 → 出牌 | 暗杠；补杠；飘；胡 | OP-NJ-PENG | OP-NJ-WINDOW | — | POS | no_gang |
| 6 | OP-NJ-BU-GANG | main-chain/gang | 补杠与补牌 | OP-NJ-PENG | 碰后：无 → 摸到第 4 张补杠 | 碰 → 补杠 → 补牌 | 用直杠冒充；抢杠胡成功 | OP-NJ-PENG | OP-NJ-MING-GANG | — | POS | no_gang |
| 7 | OP-NJ-AN-GANG | main-chain/gang | 暗杠与补牌 | OP-NJ-DRAW | 起点扩展：手中四张 → 暗杠+补牌+出牌 | 暗杠 → 补牌 → 出牌 | 明杠链；胡 | OP-NJ-DRAW | OP-NJ-BU-GANG、OP-NJ-MING-GANG | — | POS | no_gang |
| 8 | OP-NJ-LIAN-GANG | main-chain/gang | 多杠选择与连杠 | OP-NJ-AN-GANG | 杠候选：1 → 多；或连杠次数：1 → 2 | 多候选选一组成功；或补张后再杠 | 同时改飘/报听；胡 | OP-NJ-AN-GANG | — | — | MULTI,BND | no_gang |
| 9 | OP-NJ-TING | main-chain/ting | 报听 | OP-NJ-DRAW | 手牌：未听 → 听牌；动作：+报听 | 报听成功 | 未听报听；报听后胡 | OP-NJ-DRAW | OP-NJ-LIAN-GANG | — | POS | no_ting |
| 10 | OP-NJ-LOU-JIN | boundary-lou-jin | 漏碰与吃禁手 | OP-NJ-PENG | 漏碰：放过 → 同面再打出无碰窗（吃碰次数为非锚点，基于 OP-NJ-CHI 用例：造到第三次后退出，第三次无吃碰） | 漏碰后同面无碰窗并退出；吃碰造到第三次后退出，第三次无吃碰。traceRounds 该步无吃碰即通过 | 杠上开花；胡；第三次吃碰；禁打失败步 | OP-NJ-CHI、OP-NJ-PENG | OP-NJ-TING | — | BND | — |
| 11 | OP-NJ-YUPAI | boundary-yupai | 余牌 / 抢杠关 / 流局 | OP-NJ-MING-GANG | 牌墙：充足 → 末局；抢杠开关：开 → 关 | 末局杠补 → 流局；关抢杠无窗 | 末张自摸胡；抢杠胡成功 | OP-NJ-MING-GANG、OP-NJ-BU-GANG | — | — | BND,POS | no_gang |
| 20 | OP-NJ-HOLD | main-chain/gang | 补牌候选不可打 / 不可凑暗杠 | OP-NJ-AN-GANG | 补牌候选：选走一张 → 未选候选不在可打范围，也不能凑暗杠窗 | 未选候选无出牌权、无暗杠窗，断言无窗后退出 | 胡；飘；失败打牌 | OP-NJ-AN-GANG、OP-NJ-MING-GANG | — | — | POS | no_gang, no_replace_pick |
| 21 | OP-NJ-GUO-HU | boundary-guo-hu | 过胡锁 | OP-NJ-PENG | 过：放过碰 → 放过点炮胡（记过胡）；期望：同巡他家再打出不高于所过番值的胡张 → 无胡窗 | 过胡后同巡点炮/抢杠胡窗不出（不高于所过番值）；真实摸牌或吃碰杠成功后胡窗恢复 | 自摸成功作锚点；高番胡张放行与自摸不受限只作非锚点；飘；结算番值 | OP-NJ-PENG、OP-NJ-BU-GANG | OP-NJ-LOU-JIN、OP-NJ-YUPAI | — | POS,BND | no_guo_hu |
| 12 | OP-GJ-PIAO | cai-piao | 飘财限制成立 | OP-NJ-CHI | 出牌：普通张 → 先打出财神；期望：可吃 → 无吃窗后退出（无碰 / 无直杠窗为非锚点，分别基于 OP-NJ-PENG、OP-NJ-MING-GANG 用例） | 打出财神后无吃/碰/直杠窗，直接退出 | 财飘番倍数；飘后胡；失败请求 | OP-NJ-TING、OP-NJ-CHI、OP-NJ-PENG、OP-NJ-MING-GANG | — | require | POS | no_piao, no_cai（整套 GJ） |
| 13 | OP-GJ-PIAO-OFF | cai-piao | 飘限制解除 | OP-GJ-PIAO | 解除条件：未触发 → 触发；期望：被拦 → 恢复 | 解除后吃（或声明动作）恢复 | 同时改补杠规则 | OP-GJ-PIAO | — | require | POS | no_piao, no_cai |
| 14 | OP-GJ-PIAO-BU-GANG | cai-piao | 受限下仍可补杠 | OP-GJ-PIAO | 动作：吃/碰/直杠 → 补杠（或允许的暗杠）；期望：被拦 → 仍可 | 受限下补杠仍可 | 当作限制不存在 | OP-GJ-PIAO、OP-NJ-BU-GANG | — | require | POS | no_piao, no_cai |
| 15 | OP-FJ-TISHEN-CHI | replace-core | 替身吃 | OP-NJ-CHI | 财神：固定 → 翻出牌；白板 → 翻出牌替身 | 白板当翻出牌替身吃成功 | 重造 NJ 吃链；FJ 胡牌 | OP-NJ-CHI | — | require | POS | deferred |
| 16 | OP-FJ-TISHEN-NO-PENG | replace-core | 翻出财神不可碰 | OP-NJ-PENG | 同 15 替换维 | 翻出财神不可碰 | 用 FJ 冒充 OP-NJ-PENG | OP-NJ-PENG | — | require | POS | deferred |
| 17 | OP-FJ-TISHEN-NO-GANG | replace-core | 翻出财神不可直杠 | OP-NJ-MING-GANG | 同 15 替换维 | 翻出财神不可直杠 | 用 FJ 冒充 OP-NJ-MING-GANG | OP-NJ-MING-GANG | — | require | POS | deferred |
| 18 | OP-FJ-TISHEN-PIAO | replace-delta | FJ 下飘限制差 | OP-GJ-PIAO | 同 15 替换维 | FJ 相对 GJ 的飘限制差 | 未过 GJ 开本阶 | OP-GJ-PIAO、OP-FJ-TISHEN-CHI、OP-FJ-TISHEN-NO-PENG、OP-FJ-TISHEN-NO-GANG | — | require | POS | deferred |
| 19 | OP-FJ-TISHEN-JIN | replace-delta | FJ 下禁张/替身差 | OP-NJ-LOU-JIN | 同 15 替换维 | FJ 下禁张/替身关系差 | 未过 OP-NJ-LOU-JIN | OP-NJ-LOU-JIN、OP-FJ-TISHEN-CHI | — | require | POS | deferred |

## 2. 番型（FAN）

### 2.1 NJ · 通用自摸

| 序 | 阶ID | 大类/小类 | 名称 | 基于阶 | 改什么 | 必须看见 | 不要夹带 | 必需依赖 | 建议依赖 | 财 | 维度 | 无能力 | 组合签名 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | FAN-NJ-PINGHU | main-chain | 平胡·自摸 | — | 起点：混色四面子一将有顺，自摸 | 平胡混色有顺；自摸 | 豪华七对；报听；飘；杠开花 | OP-NJ-DRAW | — | optional | POS | no_pinghu, no_fan_in_stage | `pinghu`：`shape=3n2; shun>=1` |
| 2 | FAN-NJ-DADUI | main-chain | 大对子·自摸 | FAN-NJ-PINGHU | 面子：有顺 → 全刻 | 全刻无顺 | 有顺冒充 | FAN-NJ-PINGHU | — | optional | POS | no_dadui, no_fan_in_stage | `duidui`：`shape=3n2; shun=0` |
| 3 | FAN-NJ-MIANZI | qing-yise/fork-mianzi | 清一色·自摸 | FAN-NJ-PINGHU | 花色：混色 → 同一门 | 同一门四面子一将 | 全字当清一色 | FAN-NJ-DADUI | — | optional | POS | no_qingyise, no_fan_in_stage | `qingyise`：`shape={3n2,7pair}; suit=1; honor=none` |
| 4 | FAN-NJ-QIDUI | qing-yise/fork-qidui-nocai | 清七对·自摸 | —（叉入口，用本阶基准例） | 叉入口：七对∧同一门∧无财∧门清 | 七对∧清一色∧无财∧门清 | 一上来豪华；手里有财 | FAN-NJ-DADUI | — | forbid | POS | no_qidui_nocai, no_fan_in_stage | `qingqidui`：`shape=7pair; quad=0; suit=1; honor=none; cai=0` |
| 5 | FAN-NJ-DADIAO | fulu-manzhang | 大吊车 | FAN-NJ-PINGHU | 门清 → 满四副露+单吊 | 满四副露+单吊 | 无副露冒充；当主链/杠链 | FAN-NJ-DADUI、OP-NJ-BU-GANG | — | optional | POS | no_fulu, no_fan_in_stage | `dadiao`：`shape=3n2; meld=4; wait=dandiao` |
| 6 | FAN-NJ-MING-1 | gang-chain/ming-gang | 杠上开花·自摸 | FAN-NJ-PINGHU | 胡张来源：普通摸 → 明杠补牌；连杠：0 → 1 | 明杠补牌自摸 | 暗杠；飘 | FAN-NJ-DADUI、OP-NJ-MING-GANG | FAN-NJ-DADIAO | optional | POS | no_gang, no_fan_in_stage | `gangkai-ming-1`：`shape=3n2; meld>=1; src=self; kong_win=yes; kong_seq=1; kong_kind=all_ming` |
| 7 | FAN-NJ-MING-2 | gang-chain/ming-gang | 二连杠·自摸 | FAN-NJ-MING-1 | 连杠：1 → 2 | 连杠 2 次后开花 | 暗杠；同时加飘 | FAN-NJ-MING-1 | — | optional | POS | no_gang | `gangkai-ming-2`：`shape=3n2; meld>=2; src=self; kong_win=yes; kong_seq=2; kong_kind=all_ming` |
| 8 | FAN-NJ-MING-3 | gang-chain/ming-gang | 三连杠·自摸 | FAN-NJ-MING-2 | 连杠：2 → 3 | 连杠 3 次后开花 | 同上 | FAN-NJ-MING-2 | — | optional | POS | no_gang | `gangkai-ming-3`：`shape=3n2; meld>=3; src=self; kong_win=yes; kong_seq=3; kong_kind=all_ming` |
| 9 | FAN-NJ-MING-4 | gang-chain/ming-gang | 四连杠·自摸 | FAN-NJ-MING-3 | 连杠：3 → 4 | 连杠 4 次后开花 | 同上 | FAN-NJ-MING-3 | — | optional | POS | no_gang | `gangkai-ming-4`：`shape=3n2; meld=4; src=self; kong_win=yes; kong_seq=4; kong_kind=all_ming` |
| 10 | FAN-NJ-QIDUI-H1 | qing-yise/fork-qidui-nocai | 豪华清七对·自摸 | FAN-NJ-QIDUI | 四张组：0 → 1 | 只多一组四张 | 手里有财；有副露 | FAN-NJ-QIDUI | — | forbid | POS | no_qidui_nocai | `qingqidui-h1`：`shape=7pair; quad=1; suit=1; honor=none; cai=0` |
| 11 | FAN-NJ-QIDUI-H2 | qing-yise/fork-qidui-nocai | 双豪华清七对·自摸 | FAN-NJ-QIDUI-H1 | 四张组：1 → 2 | 同上 | 同上 | FAN-NJ-QIDUI-H1 | — | forbid | POS | no_qidui_nocai | `qingqidui-h2`：`shape=7pair; quad=2; suit=1; honor=none; cai=0` |
| 12 | FAN-NJ-QIDUI-H3 | qing-yise/fork-qidui-nocai | 三豪华清七对·自摸 | FAN-NJ-QIDUI-H2 | 四张组：2 → 3 | 同上 | 同上 | FAN-NJ-QIDUI-H2 | — | forbid | POS | no_qidui_nocai | `qingqidui-h3`：`shape=7pair; quad=3; suit=1; honor=none; cai=0` |
| 13 | FAN-NJ-HAO-1 | gang-chain/hao-gang | 豪杠开·自摸 | FAN-NJ-MING-1 | 杠类型：明杠 → 暗杠 | 暗杠补牌自摸 | 爆头；飘 | OP-NJ-AN-GANG、FAN-NJ-MING-1 ⚠ | — | optional | POS | no_gang, no_fan_in_stage | `gangkai-an-1`：`shape=3n2; meld>=1; src=self; kong_win=yes; kong_seq=1; kong_kind=has_an` |
| 14 | FAN-NJ-HAO-2 | gang-chain/hao-gang | 双豪杠开·自摸 | FAN-NJ-HAO-1 | 暗杠次数：1 → 2 | 只改档 | 同时要爆头或飘 | FAN-NJ-HAO-1 | — | optional | POS | no_gang | `gangkai-an-2`：`shape=3n2; meld>=2; src=self; kong_win=yes; kong_seq=2; kong_kind=has_an` |
| 15 | FAN-NJ-HAO-3 | gang-chain/hao-gang | 三豪杠开·自摸 | FAN-NJ-HAO-2 | 暗杠次数：2 → 3 | 同上 | 同上 | FAN-NJ-HAO-2 | — | optional | POS | no_gang | `gangkai-an-3`：`shape=3n2; meld>=3; src=self; kong_win=yes; kong_seq=3; kong_kind=has_an` |
| 16 | FAN-NJ-HAO-4 | gang-chain/hao-gang | 四豪杠开·自摸 | FAN-NJ-HAO-3 | 暗杠次数：3 → 4 | 同上 | 同上 | FAN-NJ-HAO-3 | — | optional | POS | no_gang | `gangkai-an-4`：`shape=3n2; meld=4; src=self; kong_win=yes; kong_seq=4; kong_kind=has_an` |
| 17 | FAN-NJ-TIANDI-TIAN | special-hu/tiandi | 天胡·自摸 | FAN-NJ-PINGHU | 时机：中途自摸 → 庄家起手即胡 | 天胡专用过程；期望独占 | 叠爆头；杠开花 | FAN-NJ-DADUI | — | optional | POS | no_tianhu, no_special_hu, no_fan_in_stage | `tianhu`：`shape={3n2,7pair}; meld=0; timing=tian` |
| 18 | FAN-NJ-TIANDI-DI | special-hu/tiandi | 地胡·自摸 | FAN-NJ-TIANDI-TIAN | 胡者：庄家起手 → 闲家首摸 | 地胡专用过程；期望独占 | 同上 | FAN-NJ-TIANDI-TIAN | — | optional | POS | no_dihu, no_special_hu, no_fan_in_stage | `dihu`：`shape={3n2,7pair}; meld=0; timing=di` |
| 19 | FAN-NJ-SHIFENG | special-hu/shifeng | 十风·自摸 | FAN-NJ-PINGHU | 过程：普通摸打 → 连打字牌后自摸 | 十风专用过程；期望独占 | 同上 | FAN-NJ-DADUI | — | optional | POS | no_shifeng, no_special_hu, no_fan_in_stage | `shifeng-zimo`：`shape=3n2; run=honor10` |
| 20 | FAN-NJ-LUANFENG | special-hu/luanfeng-zhengfeng | 乱风·自摸 | FAN-NJ-PINGHU | 手牌：数牌 → 全字（或含财神） | 全字成胡 | 同上 | FAN-NJ-DADUI | — | optional | POS | no_luanfeng, no_special_hu, no_fan_in_stage | `luanfeng`：`shun=0; suit=0; meld=0; cai_use={natural,sub}` |
| 21 | FAN-NJ-ZHENGFENG | special-hu/luanfeng-zhengfeng | 正风·自摸 | FAN-NJ-LUANFENG | 拆法：任意 → 能拆大对 | 全字且能拆大对 | 同上 | FAN-NJ-LUANFENG | — | optional | POS | no_zhengfeng, no_special_hu, no_fan_in_stage | `zhengfeng`：`shape=3n2; shun=0; suit=0; meld=0` |
| 22 | FAN-NJ-DUIDUI | main-chain | 对对胡·自摸 | —（与 FAN-NJ-PINGHU 同级起点，用本阶基准例） | 起点：四面子一对、无顺子，自摸 | 全刻 / 杠一对；自摸 | 有顺；七对；单一花色；杠后补牌 | OP-NJ-DRAW | FAN-NJ-PINGHU | optional | POS | no_duidui, no_fan_in_stage | `duidui`：`shape=3n2; shun=0` |
| 23 | FAN-NJ-HUN-QIDUI | main-chain | 七对·自摸 | —（同上） | 起点：门清七对，不限花色，财神可替，自摸 | 14 张七对；自摸 | 单一花色；四张组；副露；杠后补牌 | OP-NJ-DRAW | FAN-NJ-PINGHU | optional | POS | no_qidui, no_fan_in_stage | `qidui`：`shape=7pair` |
| 24 | FAN-NJ-QING-DADUI | qing-yise | 清大对·自摸 | FAN-NJ-DADUI | 花色：混色 → 同一门数牌（四刻一将） | 同一门数牌四刻一将；期望取清大对，不另计清一色、大对子 | 字牌；顺子；七对 | FAN-NJ-DADUI、FAN-NJ-MIANZI | — | optional | POS | no_qing_dadui, no_fan_in_stage | `qingdadui`：`shape=3n2; shun=0; suit=1; honor=none` |
| 25 | FAN-NJ-HUNYISE | qing-yise | 混一色·自摸 | FAN-NJ-MIANZI | 花色：同一门 → 一门数牌加字牌 | 一门数牌 + 字牌成胡 | 全字；无字牌（清一色） | FAN-NJ-MIANZI | — | optional | POS | no_hunyise, no_fan_in_stage | `hunyise`：`suit=1; honor=some` |
| 26 | FAN-NJ-YITIAOLONG | main-chain | 一条龙·自摸 | FAN-NJ-PINGHU | 顺子：任意 → 同一门 123、456、789 | 同一门一条龙成胡；期望叠加平胡 | 七对；全刻 | FAN-NJ-PINGHU | — | optional | POS | no_yitiaolong, no_fan_in_stage | `yitiaolong`：`shape=3n2; tiles=long19` |
| 27 | FAN-NJ-LONGBEIZHUA | qidui-variant | 龙背爪·自摸 | FAN-NJ-HUN-QIDUI | 胡张：任意 → 某数牌第 4 张（四张按本张成两对） | 胡第 4 张成龙背爪；期望龙背爪替代七对 | 副露；杠 | FAN-NJ-HUN-QIDUI | — | optional | POS | no_longbeizhua, no_fan_in_stage | `longbeizhua`：`shape=7pair; quad>=1; wait=fourth` |
| 28 | FAN-NJ-DASANYUAN | special-hu/sanyuan | 大三元·自摸 | FAN-NJ-PINGHU | 刻子：任意 → 中发白各一刻 | 中发白三刻 + 一面子一将 | 其余数牌同一门（混三元）；七对 | FAN-NJ-DADUI | — | optional | POS | no_dasanyuan, no_special_hu, no_fan_in_stage | `dasanyuan`：`shape=3n2; tiles=dragon_ke3` |
| 29 | FAN-NJ-HUNSANYUAN | special-hu/sanyuan | 混三元·自摸 | FAN-NJ-DASANYUAN | 其余数牌与将：混色 → 同一门 | 中发白三刻 + 其余同一门；期望混三元替代大三元、混一色 | 七对；其余混色 | FAN-NJ-DASANYUAN | FAN-NJ-HUNYISE | optional | POS | no_hunsanyuan, no_special_hu, no_fan_in_stage | `hunsanyuan`：`shape=3n2; suit=1; honor=some; tiles=dragon_ke3` |
| 30 | FAN-NJ-SHIFENG-CHUPAI | special-hu/shifeng | 十风·出牌即胡 | — | 起点：连续 10 张字牌打出即胡 | 连续 10 字牌打出即胡；独占 | 吃碰杠；自摸冒充；与自摸十风阶混测 | FAN-NJ-PINGHU | — | optional | POS | no_shifeng_chupai, no_special_hu, no_fan_in_stage | `shifeng_chupai`：`meld=0; src=none; run=honor10` |
| 31 | FAN-NJ-SHISANYAO-CHUPAI | special-hu/shifeng | 十三幺·出牌即胡 | FAN-NJ-SHIFENG-CHUPAI | 连打：10 张字牌 → 13 张幺九 | 连续 13 张幺九打出即胡；期望独占 | 吃碰杠；手提十三幺冒充 | FAN-NJ-SHIFENG-CHUPAI | — | optional | POS | no_shisanyao_chupai, no_special_hu, no_fan_in_stage | `shisanyao_chupai`：`meld=0; src=none; run=yaojiu13` |
| 311 | FAN-NJ-SHISANYAO | special-hu/shisanyao | 手提十三幺·自摸 | FAN-NJ-PINGHU | 起点：全幺九字含对、门清；硬麻将不开放 | 手提十三幺成胡；期望独占 | 出牌型十三幺冒充；副露；非幺九 | FAN-NJ-PINGHU | — | require | POS | no_shoutishisanyao, no_cai, no_special_hu, no_fan_in_stage | `shisanyao`：`shape=13yao; tiles=yaojiu_all; meld=0; src=self` |
| 32 | FAN-NJ-XINGLAN-5 | special-hu/xinglan | 五星烂牌·自摸 | —（起点阶，用本阶基准例） | 起点：5 种字牌 + 9 张数牌烂牌 | 五星烂牌成胡 | 对子；副露；六 / 七星 | FAN-NJ-DADUI | — | optional | POS | no_xinglan, no_special_hu, no_fan_in_stage | `xinglan5`：`shape=lan; star=5; meld=0` |
| 33 | FAN-NJ-XINGLAN-6 | special-hu/xinglan | 六星烂牌·自摸 | FAN-NJ-XINGLAN-5 | 星数：5 → 6（6 种字牌 + 8 张数牌） | 六星烂牌成胡；期望只取最高星档 | 对子；副露；七星 | FAN-NJ-XINGLAN-5 | — | optional | POS | no_xinglan | `xinglan6`：`shape=lan; star=6; meld=0` |
| 34 | FAN-NJ-XINGLAN-7 | special-hu/xinglan | 七星烂牌·自摸 | FAN-NJ-XINGLAN-6 | 星数：6 → 7（7 种字牌各一） | 七星烂牌成胡；期望只取最高星档 | 对子；副露 | FAN-NJ-XINGLAN-6 | — | optional | POS | no_xinglan | `xinglan7`：`shape=lan; star=7; meld=0` |
| 35 | FAN-NJ-HUNQIDUI | qidui-variant | 混七对·自摸 | FAN-NJ-HUN-QIDUI | 字牌：不限 → honor=some（数牌+字七对） | 混七对成胡；期望混七对 | 清七对；龙背爪同时保留混七对 | FAN-NJ-HUN-QIDUI | — | optional | POS | no_hunqidui, no_fan_in_stage | `hunqidui`：`shape=7pair; honor=some` |
| 36 | FAN-NJ-ZIYISE | special-hu/ziyise | 字一色·自摸 | FAN-NJ-PINGHU | 花色：有数牌 → 全字（成牌+副露） | 字一色成胡；期望计字一色 | 乱风过程冒充；有数牌 | FAN-NJ-DADUI | — | optional | POS | no_ziyise, no_special_hu, no_fan_in_stage | `ziyise`：`shape=3n2; shun=0; suit=0` |
| 37 | FAN-NJ-SIXIAOJI | special-hu/xiaoji | 四小鸡·自摸 | FAN-NJ-PINGHU | 进入手持四张模式标记牌入口 | 四小鸡用牌检查通过并成胡 | 吃进一条凑四张；门清未过仍以四小鸡胡 | FAN-NJ-DADUI | — | optional | POS | no_sixiaoji, no_special_hu, no_fan_in_stage | `sixiaoji`：`tiles=cai4_in_hand` |
| 38 | FAN-NJ-DASIXI | special-hu/dasixi | 大四喜·自摸 | FAN-NJ-PINGHU | 刻集：任意 → 东南西北各一刻 | 大四喜成胡；期望替代大对/字一色/混一色 | 正风/乱风冒充 | FAN-NJ-DADUI | — | optional | POS | no_dasixi, no_special_hu, no_fan_in_stage | `dasixi`：`shape=3n2; tiles=wind_ke4` |
| 39 | FAN-NJ-GANG-WUMEIHUA | gang-chain/ming-gang | 杠上五梅花·自摸 | FAN-NJ-MING-1 | 胡张：任意补牌 → 五筒（含癞子替五筒） | 杠后补五筒自摸；加五梅花 | 改连杠次数冒充；非五筒 | FAN-NJ-MING-1 | — | optional | POS | no_wumeihua, no_gang, no_fan_in_stage | `gang-wumeihua`：`tiles=win_5tong; src=self; kong_win=yes` |
| 40 | FAN-NJ-GANGSHANGPAO | gang-chain/ming-gang | 杠上炮 | FAN-NJ-MING-1 | 胡张来源：杠后补牌自摸 → 杠后首弃被接炮 | 杠上炮加番成立 | 抢补杠冒充杠上炮 | FAN-NJ-MING-1、OP-NJ-MING-GANG | — | optional | POS | no_gangshangpao, no_gang, no_fan_in_stage | `gangshangpao`：`src=discard; after_kong_discard=yes` |
| 41 | FAN-NJ-SHUANGGANG | gang-chain/ming-gang | 双杠·自摸 | FAN-NJ-MING-2 | 结算：二连杠开花期望外另计双杠 +1（只计一次） | 第 2+ 次杠后补牌胡另计双杠 1 番 | 用三/四连杠再累加双杠；无杠后补牌胡 | FAN-NJ-MING-2 | — | optional | POS | no_shuanggang, no_gang, no_fan_in_stage | `shuanggang`：`src=self; kong_win=yes; kong_seq>=2` |
| 42 | FAN-NJ-MENQING | stack-bonus/menqing | 全门清·自摸平胡 | FAN-NJ-PINGHU | 叠加：有公开副露或暗杠 → 无任何成组（meld=0）且自摸平胡 | 全门清 +1；点炮平胡不加 | 点炮加门清；有吃碰明补暗；写成可暗杠门清 | FAN-NJ-PINGHU | — | optional | POS | no_menqing, no_fan_in_stage | `menqing`：`meld=0` |
| 421 | FAN-NJ-MENQING-AN | stack-bonus/menqing-an | 可暗杠门清·自摸平胡 | FAN-NJ-PINGHU | 叠加：有公开副露 → open_meld=0（允许暗杠）且自摸平胡 | 可暗杠门清 +1；点炮平胡不加 | 点炮加门清；有公开副露；写成全门清（禁暗杠） | FAN-NJ-PINGHU | — | optional | POS | no_menqing, no_fan_in_stage | `menqing-an-ok`：`open_meld=0` |
| 43 | FAN-NJ-QIANGGANG | stack-bonus/qianggang-bonus | 抢杠加番 | FAN-NJ-PINGHU | 叠加：无抢杠加番 → src=rob 且额外 +1 | 抢补杠胡在主番外加抢杠番 | 当成唯一胡型；非抢补杠；与胡法键 `qianggang` 混用 | FAN-NJ-PINGHU、OP-NJ-BU-GANG | — | optional | POS | no_qianggang_bonus, no_fan_in_stage | `qianggang-bonus`：`src=rob` |
| 44 | FAN-NJ-WUJI | mode-mark | 无鸡 | FAN-NJ-PINGHU | 标记：不限 → mode_mark=none | 平胡套无本模式标记物加无鸡 | shape+mode_mark 冒充；非平胡套乱加 | FAN-NJ-PINGHU | — | optional | POS | no_mode_mark, no_fan_in_stage | `wuji`：`mode_mark=none` |
| 45 | FAN-NJ-YOUXIAOJI | mode-mark | 有小鸡 | FAN-NJ-PINGHU | 标记：不限 → mode_mark=some（减番） | 大胡含标记物减番；平胡不减 | 平胡减番；无标记物仍减 | FAN-NJ-PINGHU | — | optional | POS | no_mode_mark, no_fan_in_stage | `youxiaoji`：`mode_mark=some` |
| 46 | FAN-NJ-JIGUIWEI | mode-mark | 鸡归位 | FAN-NJ-PINGHU | 标记：不限 → mode_mark=win_natural | 胡张为标记物且按本张成平胡加归位 | 副露标记物冒充归位；替张不算本张 | FAN-NJ-PINGHU | — | optional | POS | no_mode_mark, no_fan_in_stage | `jiguiwei`：`mode_mark=win_natural` |

NJ 最小结案集 = FAN-NJ-PINGHU、FAN-NJ-DADUI、FAN-NJ-MIANZI、FAN-NJ-QIDUI（无能力项 waived 后剔除）。

### 2.2 GJ · 固定财神自摸

| 序 | 阶ID | 大类 | 名称 | 基于阶 | 改什么 | 必须看见 | 不要夹带 | 必需依赖 | 建议依赖 | 财 | 维度 | 无能力 | 组合签名 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 30 | FAN-GJ-BAOTOU | cai-main | 爆头·自摸 | FAN-NJ-PINGHU | 将：无财 → 带财；+报听；未飘 | 报听；将带财；未飘 | 已飘；未报听；杠链 | FAN-NJ-PINGHU、FAN-NJ-DADUI、FAN-NJ-MIANZI、FAN-NJ-QIDUI、OP-NJ-TING | — | require | POS | no_ting, no_cai, no_fan_in_stage | `baotou`：`shape={3n2,7pair}; cai>=1; cai_use=jiang; ting=yes; piao=0` |
| 31 | FAN-GJ-PIAO-1 | cai-main | 财飘·自摸 | FAN-GJ-BAOTOU | 飘：0 → 1 | 只增加飘次数 | 同时改杠或牌型 | FAN-GJ-BAOTOU、OP-GJ-PIAO | — | require | POS | no_piao, no_cai, no_fan_in_stage | `caipiao-1`：`shape={3n2,7pair}; cai>=1; cai_use=jiang; ting=yes; piao=1` |
| 32 | FAN-GJ-PIAO-2 | cai-main | 双财飘·自摸 | FAN-GJ-PIAO-1 | 飘：1 → 2 | 同上 | 同上 | FAN-GJ-PIAO-1 | — | require | POS | no_piao | `caipiao-2`：`shape={3n2,7pair}; cai>=1; cai_use=jiang; ting=yes; piao=2` |
| 33 | FAN-GJ-PIAO-3 | cai-main | 三财飘·自摸 | FAN-GJ-PIAO-2 | 飘：2 → 3 | 同上 | 同上 | FAN-GJ-PIAO-2 | — | require | POS | no_piao | `caipiao-3`：`shape={3n2,7pair}; cai>=1; cai_use=jiang; ting=yes; piao=3` |
| 34 | FAN-GJ-GANGPIAO | yi-gang-yi-piao | 杠飘·自摸 | FAN-GJ-PIAO-1 | 明杠：0 → 1（先杠后飘） | 一杠一飘，先杠后飘 | 暗杠；改连杠次数 | FAN-GJ-PIAO-1、FAN-NJ-MING-1、OP-NJ-MING-GANG、OP-GJ-PIAO | — | require | POS | no_gang, no_piao | `gangpiao`：`shape=3n2; meld>=1; kong_kind=all_ming; kong_total>=1; cai>=1; cai_use=jiang; ting=yes; piao=1; order=gang_first` |
| 35 | FAN-GJ-PIAOGANG | yi-gang-yi-piao | 飘杠·自摸 | FAN-GJ-GANGPIAO | 顺序：先杠后飘 → 先飘后杠 | 只改先后 | 同上 | FAN-GJ-GANGPIAO | — | require | POS | no_gang, no_piao | `piaogang`：`shape=3n2; meld>=1; kong_kind=all_ming; kong_total>=1; cai>=1; cai_use=jiang; ting=yes; piao=1; order=piao_first` |
| 36 | FAN-GJ-QIDUI | qidui-family | 七对·自摸 | FAN-GJ-BAOTOU | 拆法：四面子一将 → 七对（门清；至少一财；报听；非清一色） | 带财七对 | 有副露；无财冒充；清一色 | OP-NJ-TING、FAN-GJ-BAOTOU ⚠ | — | require | POS | no_qidui_cai, no_fan_in_stage | `qidui-cai`：`shape=7pair; quad=0; cai>=1; ting=yes` |
| 37 | FAN-GJ-QIDUI-H1 | qidui-family | 豪华七对·自摸 | FAN-GJ-QIDUI | 四张组：0 → 1 | 只改四张组 | 同上 | FAN-GJ-QIDUI | — | require | POS | no_qidui_cai | `qidui-cai-h1`：`shape=7pair; quad=1; cai>=1; ting=yes` |
| 38 | FAN-GJ-QIDUI-H2 | qidui-family | 双豪华七对·自摸 | FAN-GJ-QIDUI-H1 | 四张组：1 → 2 | 同上 | 同上 | FAN-GJ-QIDUI-H1 | — | require | POS | no_qidui_cai | `qidui-cai-h2`：`shape=7pair; quad=2; cai>=1; ting=yes` |
| 39 | FAN-GJ-QIDUI-H3 | qidui-family | 三豪华七对·自摸 | FAN-GJ-QIDUI-H2 | 四张组：2 → 3 | 同上 | 同上 | FAN-GJ-QIDUI-H2 | — | require | POS | no_qidui_cai | `qidui-cai-h3`：`shape=7pair; quad=3; cai>=1; ting=yes` |
| 40 | FAN-GJ-HAOBAO | gang-x-cai | 豪杠爆·自摸 | FAN-NJ-HAO-1 | 将：无财 → 带财+报听（只并爆头） | 豪杠开+爆头 | 一次并多项 | FAN-NJ-HAO-1、FAN-GJ-BAOTOU | — | require | POS | no_gang, no_cai | `haogangbao-1`：`shape=3n2; meld>=1; src=self; kong_win=yes; kong_seq=1; kong_kind=has_an; cai>=1; cai_use=jiang; ting=yes; piao=0` |
| 41 | FAN-GJ-HAOPIAO | gang-x-cai | 豪杠飘·自摸 | FAN-GJ-HAOBAO | 爆头 → 财飘 | 豪杠开+财飘 | 同上 | FAN-NJ-HAO-1、FAN-GJ-PIAO-1、FAN-GJ-HAOBAO ⚠ | — | require | POS | no_gang, no_piao | `haogangpiao`：`shape=3n2; meld>=1; kong_kind=has_an; kong_total>=1; cai>=1; cai_use=jiang; ting=yes; piao=1; order=gang_first` |
| 42 | FAN-GJ-HAOPIAOGANG | gang-x-cai | 豪飘杠·自摸 | FAN-GJ-HAOPIAO | 顺序：先豪杠后飘 → 先飘后豪杠 | 只改先后 | 同上 | FAN-GJ-HAOPIAO | — | require | POS | no_gang, no_piao | `haopiaogang`：`shape=3n2; meld>=1; kong_kind=has_an; kong_total>=1; cai>=1; cai_use=jiang; ting=yes; piao=1; order=piao_first` |

GJ 最小结案集 = FAN-GJ-BAOTOU、FAN-GJ-PIAO-1（无飘时 PIAO-* waived）。

### 2.3 DP · 点炮派生（deferred）

统一改什么：`胡张来源：自摸 → 点炮`；组成与财档同基于阶。

| 序 | 阶ID | 大类/小类 | 名称 | 基于阶 | 必需依赖 | 无能力 | 组合签名 |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 50 | FAN-DP-PINGHU | main-dianpao | 平胡·点炮 | FAN-NJ-PINGHU | FAN-NJ-PINGHU、OP-NJ-DRAW | no_dianpao | `pinghu`：`shape=3n2; shun>=1; src=discard` |
| 51 | FAN-DP-DADUI | main-dianpao | 大对子·点炮 | FAN-NJ-DADUI | FAN-DP-PINGHU、FAN-NJ-DADUI | no_dianpao | `duidui`：`shape=3n2; shun=0; src=discard` |
| 52 | FAN-DP-MIANZI | qing-yise-dianpao/fork-mianzi | 清一色·点炮 | FAN-NJ-MIANZI | FAN-DP-DADUI、FAN-NJ-MIANZI | no_dianpao | `qingyise`：`shape={3n2,7pair}; suit=1; honor=none; src=discard` |
| 53 | FAN-DP-QIDUI | qing-yise-dianpao/fork-qidui-nocai | 清七对·点炮 | FAN-NJ-QIDUI | FAN-DP-DADUI、FAN-NJ-QIDUI | no_dianpao | `qingqidui`：`shape=7pair; quad=0; suit=1; honor=none; src=discard; cai=0` |
| 54 | FAN-DP-DADIAO | fulu-manzhang-dianpao | 大吊车·点炮 | FAN-NJ-DADIAO | FAN-DP-DADUI、FAN-NJ-DADIAO | no_dianpao | `dadiao`：`shape=3n2; meld=4; wait=dandiao; src=discard` |
| 55 | FAN-DP-QIDUI-H1 | qing-yise-dianpao/fork-qidui-nocai | 豪华清七对·点炮 | FAN-NJ-QIDUI-H1 | FAN-DP-QIDUI、FAN-NJ-QIDUI-H1 | no_dianpao | `qingqidui-h1`：`shape=7pair; quad=1; suit=1; honor=none; src=discard; cai=0` |
| 56 | FAN-DP-QIDUI-H2 | qing-yise-dianpao/fork-qidui-nocai | 双豪华清七对·点炮 | FAN-NJ-QIDUI-H2 | FAN-DP-QIDUI-H1、FAN-NJ-QIDUI-H2 | no_dianpao | `qingqidui-h2`：`shape=7pair; quad=2; suit=1; honor=none; src=discard; cai=0` |
| 57 | FAN-DP-QIDUI-H3 | qing-yise-dianpao/fork-qidui-nocai | 三豪华清七对·点炮 | FAN-NJ-QIDUI-H3 | FAN-DP-QIDUI-H2、FAN-NJ-QIDUI-H3 | no_dianpao | `qingqidui-h3`：`shape=7pair; quad=3; suit=1; honor=none; src=discard; cai=0` |

不建点炮阶：爆头、财飘系、明杠链、一杠一飘、七对族、豪杠链、杠链×财神、特殊胡。

### 2.4 FJ · 翻财神派生（deferred）

统一改什么：`财神：固定 → 翻出牌替身`；组成与财档同基于阶。全部另需 OP-FJ-TISHEN-CHI、OP-FJ-TISHEN-NO-PENG、OP-FJ-TISHEN-NO-GANG。

| 序 | 阶ID | 大类 | 名称 | 基于阶 | 必需依赖（另加上述 OP-FJ） | 无能力 | 组合签名 |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 60 | FAN-FJ-PINGHU | main-fan | 平胡·翻 | FAN-NJ-PINGHU | FAN-NJ-PINGHU | no_fan_cai | `pinghu`：`shape=3n2; shun>=1` |
| 61 | FAN-FJ-DADUI | main-fan | 大对子·翻 | FAN-NJ-DADUI | FAN-FJ-PINGHU、FAN-NJ-DADUI | no_fan_cai | `duidui`：`shape=3n2; shun=0` |
| 62 | FAN-FJ-MIANZI | qing-yise-fan | 清一色·翻 | FAN-NJ-MIANZI | FAN-FJ-DADUI、FAN-NJ-MIANZI | no_fan_cai | `qingyise`：`shape={3n2,7pair}; suit=1; honor=none` |
| 63 | FAN-FJ-QIDUI | qing-yise-fan | 清七对·翻 | FAN-NJ-QIDUI | FAN-FJ-DADUI、FAN-NJ-QIDUI | no_fan_cai | `qingqidui`：`shape=7pair; quad=0; suit=1; honor=none; cai=0` |
| 64 | FAN-FJ-BAOTOU | cai-main-fan | 爆头·翻 | FAN-GJ-BAOTOU | FAN-FJ-MIANZI、FAN-FJ-QIDUI、FAN-GJ-BAOTOU | no_fan_cai | `baotou`：`shape={3n2,7pair}; cai>=1; cai_use=jiang; ting=yes; piao=0` |
| 65 | FAN-FJ-PIAO | cai-main-fan | 财飘·翻 | FAN-GJ-PIAO-1 | FAN-FJ-BAOTOU、FAN-GJ-PIAO-1 | no_fan_cai | `caipiao-1`：`shape={3n2,7pair}; cai>=1; cai_use=jiang; ting=yes; piao=1` |
| 66 | FAN-FJ-MING | ming-gang-fan | 杠上开花·翻 | FAN-NJ-MING-1 | FAN-FJ-QIDUI、FAN-NJ-MING-1 | no_fan_cai | `gangkai-ming-1`：`shape=3n2; meld>=1; src=self; kong_win=yes; kong_seq=1; kong_kind=all_ming` |
| 67 | FAN-FJ-REST-PASSED | rest-passed-fan | 大吊车·翻 | FAN-NJ-DADIAO | FAN-FJ-QIDUI、FAN-NJ-DADIAO | no_fan_cai | `dadiao`：`shape=3n2; meld=4; wait=dandiao` |
| 68 | FAN-FJ-DIANPAO-SUBSET | dianpao-fan | 平胡点炮·翻 | FAN-DP-PINGHU | FAN-FJ-QIDUI、FAN-DP-MIANZI、FAN-DP-QIDUI | no_fan_cai | `pinghu`：`shape=3n2; shun>=1; src=discard` |

FJ 开放时：飘档升档、明杠链升档、其余已过类（豪华清七对系、豪杠链、特殊胡、七对族、一杠一飘、杠链×财神）、其余点炮翻须各拆独立阶并登记 taxonomy，禁止用一行通配。

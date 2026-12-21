# 阶梯大类 / 小类登记

> ladder-list.md 的 `大类/小类` 只取本表登记值；`cli.py sources` 派生 `1-sources/taxonomy.yaml`。套状态只在 ladder-list.md §0。

## operation

### 大类

| 大类ID | 名称 | 套 | 释义 |
| --- | --- | --- | --- |
| main-chain | 通用主链 | NJ | 摸打与吃碰杠报听主链 |
| boundary-lou-jin | 漏碰与吃禁手 | NJ | — |
| boundary-yupai | 余牌/抢杠关/流局 | NJ | — |
| boundary-guo-hu | 过胡锁 | NJ | 放过胡后同巡同/低番点炮、抢杠胡被锁；摸牌或吃碰杠成功解锁 |
| cai-piao | 飘限制 | GJ | — |
| replace-core | 翻替身核心 | FJ | — |
| replace-delta | 翻替身差别 | FJ | — |

### 小类

| 大类ID | 小类ID | 名称 |
| --- | --- | --- |
| main-chain | draw | 摸打过 |
| main-chain | chi | 吃 |
| main-chain | peng | 碰 |
| main-chain | window | 多按钮同窗 |
| main-chain | gang | 杠与补牌 |
| main-chain | ting | 报听 |

> `main-chain` 内小类为**并列能力叉**（跨游稳定线名）；线内串行只认硬 `requires`，不以教学序强制线性。

## fan

### 大类

| 大类ID | 名称 | 套 | 释义 |
| --- | --- | --- | --- |
| main-chain | 主链 | NJ | 基础胡型入口：平胡 / 对对胡 / 七对同级起点，及只改顺 / 刻的升档（大对子、一条龙） |
| qing-yise | 清一色 | NJ | — |
| fulu-manzhang | 副露满张 | NJ | — |
| gang-chain | 杠链 | NJ | — |
| special-hu | 特殊胡 | NJ | 专用成牌/独占过程（非局规加减、非无关标记叠加） |
| mode-mark | 局规标记 | NJ | 模式牌标记加减番（键 `mode_mark`，家族 FI） |
| stack-bonus | 叠加番 | NJ | 与模式牌无关的 ±N |
| cai-main | 财神主链 | GJ | — |
| yi-gang-yi-piao | 一杠一飘 | GJ | — |
| qidui-family | 七对族 | GJ | 带财七对系（GJ）；不含清一色要求 |
| qidui-variant | 七对变体 | NJ | 通用套七对变体（以七对入口为基、改胡张 / 四张组）；不含清七对、带财七对 |
| gang-x-cai | 杠链×财神 | GJ | — |
| main-dianpao | 主链点炮 | DP | — |
| qing-yise-dianpao | 清一色点炮 | DP | — |
| fulu-manzhang-dianpao | 副露满张点炮 | DP | — |
| main-fan | 主链翻 | FJ | — |
| qing-yise-fan | 清一色翻 | FJ | — |
| cai-main-fan | 财神主链翻 | FJ | — |
| ming-gang-fan | 明杠链翻 | FJ | — |
| rest-passed-fan | 其余已过类翻 | FJ | — |
| dianpao-fan | 点炮翻 | FJ | — |

### 小类

| 大类ID | 小类ID | 名称 |
| --- | --- | --- |
| qing-yise | fork-mianzi | 叠四面子 |
| qing-yise | fork-qidui-nocai | 叠七对无财 |
| gang-chain | ming-gang | 明杠链 |
| gang-chain | hao-gang | 豪杠链 |
| special-hu | tiandi | 天地胡类 |
| special-hu | shifeng | 十风类 |
| special-hu | shisanyao | 十三幺类 |
| special-hu | luanfeng-zhengfeng | 乱风正风类 |
| special-hu | sanyuan | 三元类 |
| special-hu | xinglan | 星烂类 |
| special-hu | ziyise | 字一色类 |
| special-hu | xiaoji | 四小鸡/手持标记牌入口 |
| special-hu | dasixi | 大四喜/四风刻 |
| stack-bonus | menqing | 全门清 |
| stack-bonus | menqing-an | 可暗杠门清 |
| stack-bonus | qianggang-bonus | 抢杠加番 |
| qing-yise-dianpao | fork-mianzi | 叠四面子 |
| qing-yise-dianpao | fork-qidui-nocai | 叠七对无财 |

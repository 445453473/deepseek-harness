# 番型组合词表

> **SoT**：键 / 域 / 蕴含 / 家族判别 / 关系形 / 关系靶。主维与分阶在 `ladder/fan-stages.md`。
> 机读：`kb --check` / `fan-match` / `req_ready`。禁止番型 ID。`families.md` = `kb --write` 生成物。

## 写法
| 序 | 规则 |
| --- | --- |
| 1 | 一格一串 `键运算值`，分隔固定 `; `（分号 + 一个空格），无首尾空格 |
| 2 | 键序固定为「键」表序；只用表内键与域内值 |
| 3 | 运算只用 `=v`、`={a,b}`（多值按域序）、`>=n`（到域上限）、`<=n`（从域下限起）、`=a-b`（中段）；单值写 `=n` |
| 4 | 省略 = 不限；禁止 `=*` 与等于全域的值 |
| 5 | 被前面键蕴含的值不写 |
| 6 | 校验：解析 → 规范化（蕴含）→ 重渲染，必须与原文逐字相同；不同即报错并给出规范写法 |
| 7 | 只写决定是不是这一番的条件；能被配置关掉的门槛写 `HUP-*`；配置分档一档一行，语义键后缀 `@<CFG>=<值>` |
| 8 | 模块无财神：比较时双方收窄 `cai=0` |
| 9 | 语义键 `[a-z0-9_-]+`，按组合含义取拼音（允许 `_` 与数字，如 `shifeng_chupai`、`xinglan5`）；规范组合相同 ⇔ 语义键相同（跨基座同构同键，名不同登记别名） |

## 键
| 序 | 键名 | 含义 | 类型 | 域 |
| --- | --- | --- | --- | --- |
| 1 | shape | 胡型 | 枚举 | 3n2、7pair、13yao、lan、other |
| 2 | shun | 顺子数（含吃）；没有吃 / 全刻写 shun=0 | 整数 | 0-4 |
| 3 | ke | 刻子数（含碰、杠） | 整数 | 0-4 |
| 4 | quad | 七对内同牌四张组数 | 整数 | 0-3 |
| 5 | star | 烂牌星数（字牌种数） | 整数 | 5-7 |
| 6 | suit | 数牌门数（按替后牌面） | 整数 | 0-3 |
| 7 | honor | 字牌 | 枚举 | none、some、all |
| 8 | tiles | 指定牌集（见「牌集」） | 枚举 | dragon_ke3、dragon_ke2_pair1、wind_ke4、long19、yaojiu_all、jiang258、win_5tong、cai4_in_hand |
| 9 | meld | 胡前已成组数（吃碰明补暗）；全门清 = `meld=0` | 整数 | 0-4 |
| 10 | meld_kind | 可计入的成组种类 | 枚举 | chi、peng、ming、bu、an |
| 11 | wait | 胡张形态 | 枚举 | dandiao、kan、bian、fourth、other |
| 12 | src | 胡张来源；rob 只写在抢杠胡；none = 出牌即胡 | 枚举 | self、discard、rob、none |
| 13 | kong_win | 胡张是杠后补牌 | 枚举 | yes、no |
| 14 | kong_seq | 与胡相连杠段杠数 | 整数 | 0-4 |
| 15 | kong_kind | 杠段明暗 | 枚举 | all_ming、has_an |
| 16 | kong_total | 本局成功杠数 | 整数 | 0-4 |
| 17 | after_kong_discard | 胡张是他家杠后第一张弃牌 | 枚举 | yes、no |
| 18 | cai | 手中财神数（无财神系统 = 0） | 整数 | 0-4 |
| 19 | cai_use | 财神用法 | 枚举 | jiang、natural、sub |
| 20 | ting | 报听 / 敲响 | 枚举 | yes、no |
| 21 | piao | 飘财次数 | 整数 | 0-4 |
| 22 | order | 杠飘先后 | 枚举 | gang_first、piao_first |
| 23 | timing | 时机 | 枚举 | none、tian、di、haidi |
| 24 | run | 出牌序列 | 枚举 | none、honor10、yaojiu13 |
| 25 | mode_mark | 局规标记（鸡/花/醒等）；加减番组合只写本键→家族 FI | 枚举 | none、some、win_natural |
| 26 | open_meld | 公开副露数（吃碰明补，不含暗）；可暗杠门清 = `open_meld=0` | 整数 | 0-4 |

## 牌集
| 取值 | 含义 |
| --- | --- |
| dragon_ke3 | 中发白各一刻 |
| dragon_ke2_pair1 | 两元刻一元将 |
| wind_ke4 | 四风各一刻 |
| long19 | 同门 123、456、789 |
| yaojiu_all | 全幺九字 |
| jiang258 | 二五八将 |
| win_5tong | 胡张作五筒 |
| cai4_in_hand | 手持四张指定财神牌 |

## 蕴含
> 前件成立 = 组合中该键取值 ⊆ 前件取值。收窄：推出键取交集；不适用：推出键不参与比较、不写。
| 前件 | 类型 | 推出 |
| --- | --- | --- |
| shape=7pair | 收窄 | shun=0; ke=0; meld=0; kong_total=0; kong_win=no |
| shape={3n2,13yao,lan,other} | 不适用 | quad |
| shape={3n2,7pair,13yao,other} | 不适用 | star |
| suit=0 | 收窄 | honor=all; shun=0 |
| honor=all | 收窄 | suit=0 |
| kong_win=yes | 收窄 | src=self; kong_seq>=1 |
| kong_seq>=1 | 收窄 | kong_total>=1 |
| kong_seq>=2 | 收窄 | kong_total>=2 |
| kong_seq>=3 | 收窄 | kong_total>=3 |
| kong_seq=4 | 收窄 | kong_total=4 |
| after_kong_discard=yes | 收窄 | src=discard |
| meld=0 | 收窄 | open_meld=0 |
| cai=0 | 不适用 | cai_use、piao |

## 家族
> 家族 = 判别成立的最高优先家族（优先级自上而下），只用于取候选，不等于阶梯大类。判别：` 或 ` 分子句，子句内 `; ` 为且；`键…` 成立 = 该键受限且取值 ⊆ 判别值；`only={…}` = 组合只写这些键；`@X` / `!@X` = 家族 X 判别成立 / 不成立。候选池 = 判别需求家族成立的全部知识库番。
| 优先级 | 家族ID | 家族 | 判别 | 例 |
| --- | --- | --- | --- | --- |
| 1 | FS | 清一色类（一门数牌、不带字牌） | suit=1; honor=none | qingyise、qingqidui |
| 2 | FR | 出牌序列类 | run={honor10,yaojiu13} | shifeng-zimo |
| 3 | FX | 时机类 | timing={tian,di,haidi} | tianhu、dihu |
| 4 | FO | 来源类 | only={src} | zimo、dianpao、qianggang |
| 5 | FZ | 杠×财飘复合类 | @FP; @FK | gangpiao、haogangbao-1 |
| 6 | FP | 财飘类 | cai_use=jiang 或 piao>=1 | baotou、caipiao-1 |
| 7 | FK | 杠类 | kong_win=yes 或 kong_kind={all_ming,has_an} 或 kong_total>=1 或 after_kong_discard=yes | gangkai-ming-1、gangkai-an-1 |
| 8 | FC | 财神状态类 | only={cai,cai_use} | — |
| 9 | FW | 胡张类 | wait={kan,bian,fourth} | — |
| 10 | FQ | 七对类 | shape=7pair | qidui、qidui-cai |
| 11 | FY | 幺九类 | shape=13yao 或 tiles=yaojiu_all | — |
| 12 | FL | 烂牌类 | shape=lan | — |
| 13 | FT | 牌集类（限定用牌范围） | tiles={dragon_ke3,dragon_ke2_pair1,wind_ke4,long19,win_5tong,cai4_in_hand} 或 suit<=1; !@FS | luanfeng、zhengfeng、sixiaoji |
| 14 | FM | 副露类 | meld=4; wait=dandiao 或 meld=0; only={meld,meld_kind,src} 或 open_meld=0; only={open_meld,meld_kind,src} | dadiao、menqing、menqing-an-ok |
| 15 | FD | 碰碰类 | shape=3n2; shun=0 | duidui |
| 16 | FB | 基本胡型 | shape=3n2 | pinghu |
| 17 | FI | 局规标记类 | only={mode_mark} | wuji、youxiaoji、jiguiwei |

## 关系
> 只用于结算期望，不参与匹配；多段以 `; ` 分隔。
| 写法 | 键名 | 含义 |
| --- | --- | --- |
| 叠加: | stack | 同时计番（`叠加:键,键`） |
| 替代: | replace | 本番成立时不再计（`替代:键,键`） |
| 合成: | compose | 由两番交集构成（`合成:键+键`），候选含两番交集 |
| 独占 | exclusive | 只计本番 |
| 标记 | mark | 只标记方式，不参与两番交集 |
| 减番: | malus | 本番成立时从总番减去（`减番:靶`）；`番型分` 可写负值 |

## 关系靶
> 关系 `:` 后的引用：语义键（`[a-z0-9_-]+`，与组合表一致）或下表登记靶。禁止中文别名（如「双杠上花」须写 `gangkai-ming-2`）。
| 靶 | 含义 |
| --- | --- |
| 主型 | 当次主番（叠加对象；非组合语义键） |
| dahufen | 每个保留的基础大胡各减 1（最低见本游结算；有小鸡等） |
| duidui | 对对/大对语义键（跨游名异键同） |

## 牌面记号
> 基座卡 `### 终局` 下 `组成：` 一行的记号，供牌面检查。
| 键 | 值 |
| --- | --- |
| win_prefix | 胡牌 |
| meld_sep | \| |
| group_sep | + |
| times | × |
| joker | 财 |

## 数字白名单
> `_common` 中允许出现、且与某基座番型 ID 同形的非番型数字（按原文片段登记）。
| 值 | 说明 |
| --- | --- |
| kind=1001 | 财神声明码 |
| joker_declaration_kind: 1001 | 财神声明码配置 |

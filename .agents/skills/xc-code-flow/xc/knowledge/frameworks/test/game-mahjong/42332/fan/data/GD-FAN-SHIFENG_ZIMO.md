# GD-FAN-SHIFENG_ZIMO 十风

## 语义定义

| 项 | 值 |
| --- | --- |
| 用例ID | GD-FAN-SHIFENG_ZIMO |
| 语义键 | shifeng-zimo |
| 番型名 | 十风 |
| 胡法 | 自摸 |
| 模式 | 固定财神 |
| 边界 | 正向 |
| 来源 | — |

## 验什么

A 连摸打10张字牌→摸5万自摸；验证十风字牌连打胡

## 限制

- 必须：连打10字牌后自摸；萧山十风；结算出现十风
- 禁止：与其它特殊胡混测冒充

## 改什么（相对基于阶）

| 项 | 基于阶 | 本用例 | 出处 |
| --- | --- | --- | --- |
| 牌型/过程 | ladder FAN-NJ-SHIFENG | A 手牌：123条 456条 789条 234条 5万×2；A 连摸打10张字牌→摸5万自摸（组成：胡牌 123条 + 456条 + 789条 + 234条 +… | Agent |

## 配置变更

| 配置项 | 默认值 | 选用值 | 变更原因 | 影响 | 验证点 |
| --- | --- | --- | --- | --- | --- |
| cai_shen_type | 0 | 0 | 固定财神/白板 | 财神牌值 83 | 财神模式 |
| first_banker_level_type | 1 | 1 | 3 牢基线 | 牢庄倍率 8 | 结算倍率 |
| base_score | 1 | 1 | 底分 1 | 赔付基数 | 结算 |
| max_mult | 0 | 0 | 无封顶 | 无 | 结算 |
| cai_min_two_fan | 1 | 0 | 番型判定需越过起胡门槛 | 平胡类可胡 | 胡权 |
| must_bao_tou_with_cai | 1 | 0 | 番型判定需越过敲响拒胡门槛 | 带财族可自摸胡 | 胡权 |
| rob_kong | 0 | 0 | 不抢杠 | 点炮仅普通放铳 | 胡法 |

## 4 人

### 初始手牌

```text
A：5万 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条
B：1万 4万 7万 1条 4条 7条 1筒 4筒 7筒 西 北 中 发
C：2万 8万 2条 5条 8条 2筒 5筒 8筒 东 南 北 中 发
D：3万 6万 9万 3条 6条 9条 3筒 6筒 9筒 东 南 西 发
```

### Action步骤

```text
1 A: take=西; play=西
    cards=5万 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条 西;
    play_check=西: none;
2 B: take=4万; play=4万
    cards=1万 4万×2 7万 1条 4条 7条 1筒 4筒 7筒 西 北 中 发;
    play_check=4万: none;
3 C: take=发; play=发
    cards=2万 8万 2条 5条 8条 2筒 5筒 8筒 东 南 北 中 发×2;
    play_check=发: none;
4 D: take=3筒; play=3筒
    cards=3万 6万 9万 3条 6条 9条 3筒×2 6筒 9筒 东 南 西 发;
    play_check=3筒: none;
5 A: take=北; play=北
    cards=5万 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条 北;
    play_check=北: none;
6 B: take=2筒; play=2筒
    cards=1万 4万 7万 1条 4条 7条 1筒 2筒 4筒 7筒 西 北 中 发;
    play_check=2筒: none;
7 C: take=5筒; play=5筒
    cards=2万 8万 2条 5条 8条 2筒 5筒×2 8筒 东 南 北 中 发;
    play_check=5筒: none;
8 D: take=7万; play=7万
    cards=3万 6万 7万 9万 3条 6条 9条 3筒 6筒 9筒 东 南 西 发;
    play_check=7万: none;
9 A: take=中; play=中
    cards=5万 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条 中;
    play_check=中: none;
10 B: take=7筒; play=7筒
    cards=1万 4万 7万 1条 4条 7条 1筒 4筒 7筒×2 西 北 中 发;
    play_check=7筒: none;
11 C: take=6筒; play=6筒
    cards=2万 8万 2条 5条 8条 2筒 5筒 6筒 8筒 东 南 北 中 发;
    play_check=6筒: none;
12 D: take=3万; play=3万
    cards=3万×2 6万 9万 3条 6条 9条 3筒 6筒 9筒 东 南 西 发;
    play_check=3万: none;
13 A: take=南; play=南
    cards=5万 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条 南;
    play_check=南: none;
14 B: take=4万; play=4万
    cards=1万 4万×2 7万 1条 4条 7条 1筒 4筒 7筒 西 北 中 发;
    play_check=4万: none;
15 C: take=1筒; play=1筒
    cards=2万 8万 2条 5条 8条 1筒 2筒 5筒 8筒 东 南 北 中 发;
    play_check=1筒: none;
16 D: take=6万; play=6万
    cards=3万 6万×2 9万 3条 6条 9条 3筒 6筒 9筒 东 南 西 发;
    play_check=6万: none;
17 A: take=中; play=中
    cards=5万 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条 中;
    play_check=中: none;
18 B: take=2筒; play=2筒
    cards=1万 4万 7万 1条 4条 7条 1筒 2筒 4筒 7筒 西 北 中 发;
    play_check=2筒: none;
19 C: take=7筒; play=7筒
    cards=2万 8万 2条 5条 8条 2筒 5筒 7筒 8筒 东 南 北 中 发;
    play_check=7筒: none;
20 D: take=6筒; play=6筒
    cards=3万 6万 9万 3条 6条 9条 3筒 6筒×2 9筒 东 南 西 发;
    play_check=6筒: none;
21 A: take=北; play=北
    cards=5万 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条 北;
    play_check=北: none;
22 B: take=6筒; play=6筒
    cards=1万 4万 7万 1条 4条 7条 1筒 4筒 6筒 7筒 西 北 中 发;
    play_check=6筒: none;
23 C: take=8筒; play=8筒
    cards=2万 8万 2条 5条 8条 2筒 5筒 8筒×2 东 南 北 中 发;
    play_check=8筒: none;
24 D: take=9筒; play=9筒
    cards=3万 6万 9万 3条 6条 9条 3筒 6筒 9筒×2 东 南 西 发;
    play_check=9筒: none;
25 A: take=西; play=西
    cards=5万 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条 西;
    play_check=西: none;
26 B: take=6万; play=6万
    cards=1万 4万 6万 7万 1条 4条 7条 1筒 4筒 7筒 西 北 中 发;
    play_check=6万: none;
27 C: take=3万; play=3万
    cards=2万 3万 8万 2条 5条 8条 2筒 5筒 8筒 东 南 北 中 发;
    play_check=3万: none;
28 D: take=1筒; play=1筒
    cards=3万 6万 9万 3条 6条 9条 1筒 3筒 6筒 9筒 东 南 西 发;
    play_check=1筒: none;
29 A: take=东; play=东
    cards=5万 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条 东;
    play_check=东: none;
30 B: take=2筒; play=2筒
    cards=1万 4万 7万 1条 4条 7条 1筒 2筒 4筒 7筒 西 北 中 发;
    play_check=2筒: none;
31 C: take=8筒; play=8筒
    cards=2万 8万 2条 5条 8条 2筒 5筒 8筒×2 东 南 北 中 发;
    play_check=8筒: none;
32 D: take=7筒; play=7筒
    cards=3万 6万 9万 3条 6条 9条 3筒 6筒 7筒 9筒 东 南 西 发;
    play_check=7筒: none;
33 A: take=南; play=南
    cards=5万 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条 南;
    play_check=南: none;
34 B: take=8万; play=8万
    cards=1万 4万 7万 8万 1条 4条 7条 1筒 4筒 7筒 西 北 中 发;
    play_check=8万: none;
35 C: take=5筒; play=5筒
    cards=2万 8万 2条 5条 8条 2筒 5筒×2 8筒 东 南 北 中 发;
    play_check=5筒: none;
36 D: take=9筒; play=9筒
    cards=3万 6万 9万 3条 6条 9条 3筒 6筒 9筒×2 东 南 西 发;
    play_check=9筒: none;
37 A: take=东; play=东
    cards=5万 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条 东;
    play_check=东: none;
38 B: take=1筒; play=1筒
    cards=1万 4万 7万 1条 4条 7条 1筒×2 4筒 7筒 西 北 中 发;
    play_check=1筒: none;
39 C: take=7万; play=7万
    cards=2万 7万 8万 2条 5条 8条 2筒 5筒 8筒 东 南 北 中 发;
    play_check=7万: none;
40 D: take=9万; play=9万
    cards=3万 6万 9万×2 3条 6条 9条 3筒 6筒 9筒 东 南 西 发;
    play_check=9万: none;
41 A: take=5万; power=[胡,出牌,过]; hu=[5万]; choose=胡:5万; result=ok
    cards=5万×2 1条 2条×2 3条×2 4条×2 5条 6条 7条 8条 9条
```

### 终局

组成：胡牌 123条 + 456条 + 789条 + 234条 + 5万×2
胡张：5万

## 断言

settlement_full

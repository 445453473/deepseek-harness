# GD-FAN-GANGKAI_MING_4 四连杠

## 语义定义

| 项 | 值 |
| --- | --- |
| 用例ID | GD-FAN-GANGKAI_MING_4 |
| 语义键 | gangkai-ming-4 |
| 番型名 | 四连杠 |
| 胡法 | 自摸 |
| 模式 | 固定财神 |
| 边界 | 正向 |
| 来源 | — |

## 验什么

A 摸打安全牌→碰齐补杠牌→明杠 1万×4 / 补杠 2万×4 / 补杠 3筒×4 / 补杠 4条×4→连杠补牌→摸5万自摸；验证杠型识别与杠分结算；验证杠后补牌自摸

## 限制

- 必须：全明四连杠开花；结算出现四连杠
- 禁止：夹带其它档位

## 改什么（相对基于阶）

| 项 | 基于阶 | 本用例 | 出处 |
| --- | --- | --- | --- |
| 牌型/过程 | ladder FAN-NJ-MING-4 | A 手牌：5万×2；A 摸打安全牌→碰齐补杠牌→明杠 1万×4 / 补杠 2万×4 / 补杠 3筒×4 / 补杠 4条×4→连杠补牌→摸5万自摸（组成：胡牌 5… | Agent |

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
A：1万×3 2万×2 5万 4条×2 7条 3筒×2 4筒 6筒
B：4万 7万 1条 7条 1筒 4筒 7筒 东 南 西 北 中 发
C：3万 8万 2条 5条 8条 2筒 5筒 8筒 东 南 西 北 中
D：3万 6万 9万 3条 6条 9条 1筒 6筒 9筒 南 北 中 发
```

### Action步骤

```text
1 A: take=7筒; play=7筒
    cards=1万×3 2万×2 5万 4条×2 7条 3筒×2 4筒 6筒 7筒;
    play_check=7筒: none;
2 B: take=8条; play=8条
    cards=4万 7万 1条 7条 8条 1筒 4筒 7筒 东 南 西 北 中 发;
    play_check=8条: none;
3 C: take=9筒; play=9筒
    cards=3万 8万 2条 5条 8条 2筒 5筒 8筒 9筒 东 南 西 北 中;
    play_check=9筒: none;
4 D: take=2万; play=2万
    cards=2万 3万 6万 9万 3条 6条 9条 1筒 6筒 9筒 南 北 中 发;
    play_check=2万: A=[碰];
5 A: power=[碰,过]; peng=[2万]; choose=碰:2万
    cards=1万×3 2万×2 5万 4条×2 7条 3筒×2 4筒 6筒
6 A: action=碰; meld=2万×3; result=ok; play=4筒
    cards=1万×3 5万 4条×2 7条 3筒×2 4筒 6筒｜副露：2万×3;
    play_check=4筒: none;
7 B: take=西; play=西
    cards=4万 7万 1条 7条 1筒 4筒 7筒 东 南 西×2 北 中 发;
    play_check=西: none;
8 C: take=8条; play=8条
    cards=3万 8万 2条 5条 8条×2 2筒 5筒 8筒 东 南 西 北 中;
    play_check=8条: none;
9 D: take=3筒; play=3筒
    cards=3万 6万 9万 3条 6条 9条 1筒 3筒 6筒 9筒 南 北 中 发;
    play_check=3筒: A=[碰];
10 A: power=[碰,过]; peng=[3筒]; choose=碰:3筒
    cards=1万×3 5万 4条×2 7条 3筒×2 6筒｜副露：2万×3
11 A: action=碰; meld=3筒×3; result=ok; play=7条
    cards=1万×3 5万 4条×2 7条 6筒｜副露：2万×3 3筒×3;
    play_check=7条: none;
12 B: take=8筒; play=8筒
    cards=4万 7万 1条 7条 1筒 4筒 7筒 8筒 东 南 西 北 中 发;
    play_check=8筒: none;
13 C: take=西; play=西
    cards=3万 8万 2条 5条 8条 2筒 5筒 8筒 东 南 西×2 北 中;
    play_check=西: none;
14 D: take=4条; play=4条
    cards=3万 6万 9万 3条 4条 6条 9条 1筒 6筒 9筒 南 北 中 发;
    play_check=4条: A=[碰];
15 A: power=[碰,过]; peng=[4条]; choose=碰:4条
    cards=1万×3 5万 4条×2 6筒｜副露：2万×3 3筒×3
16 A: action=碰; meld=4条×3; result=ok; play=6筒
    cards=1万×3 5万 6筒｜副露：2万×3 3筒×3 4条×3;
    play_check=6筒: none;
17 B: take=8万; play=8万
    cards=4万 7万 8万 1条 7条 1筒 4筒 7筒 东 南 西 北 中 发;
    play_check=8万: none;
18 C: take=7筒; play=7筒
    cards=3万 8万 2条 5条 8条 2筒 5筒 7筒 8筒 东 南 西 北 中;
    play_check=7筒: none;
19 D: take=1万; play=1万
    cards=1万 3万 6万 9万 3条 6条 9条 1筒 6筒 9筒 南 北 中 发;
    play_check=1万: A=[碰,杠];
20 A: power=[碰,杠,过]; peng=[1万]; gang=[1万]; choose=杠:1万
    cards=1万×3 5万｜副露：2万×3 3筒×3 4条×3
21 A: action=杠; kong=明杠; meld=1万×4; result=ok
    cards=5万｜副露：2万×3 3筒×3 4条×3 1万×4（明杠）
22 A: take=2万; power=[出牌,杠,过]; gang=[2万]; choose=杠:2万
    cards=2万 5万｜副露：2万×3 3筒×3 4条×3 1万×4（明杠）;
23 A: action=杠; kong=补杠; meld=2万×4; result=ok
    cards=5万｜副露：2万×3 3筒×3 4条×3 1万×4（明杠） 2万×4（补杠）
24 A: take=3筒; power=[出牌,杠,过]; gang=[3筒]; choose=杠:3筒
    cards=5万 3筒｜副露：2万×3 3筒×3 4条×3 1万×4（明杠） 2万×4（补杠）;
25 A: action=杠; kong=补杠; meld=3筒×4; result=ok
    cards=5万｜副露：2万×3 3筒×3 4条×3 1万×4（明杠） 2万×4（补杠） 3筒×4（补杠）
26 A: take=4条; power=[出牌,杠,过]; gang=[4条]; choose=杠:4条
    cards=5万 4条｜副露：2万×3 3筒×3 4条×3 1万×4（明杠） 2万×4（补杠） 3筒×4（补杠）;
27 A: action=杠; kong=补杠; meld=4条×4; result=ok
    cards=5万｜副露：2万×3 3筒×3 4条×3 1万×4（明杠） 2万×4（补杠） 3筒×4（补杠） 4条×4（补杠）
28 A: take=5万; power=[胡,出牌,过]; hu=[5万]; choose=胡:5万; result=ok
    cards=5万×2｜副露：2万×3 3筒×3 4条×3 1万×4（明杠） 2万×4（补杠） 3筒×4（补杠） 4条×4（补杠）
```

### 终局

组成：胡牌 5万×2 | 1万×3 + 2万×3 + 3筒×3 + 4条×3
副露：明杠 1万×4 / 补杠 2万×4 / 补杠 3筒×4 / 补杠 4条×4
胡张：5万

## 断言

settlement_full

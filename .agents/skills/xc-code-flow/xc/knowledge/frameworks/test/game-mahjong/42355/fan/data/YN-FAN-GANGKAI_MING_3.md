# YN-FAN-GANGKAI_MING_3 三杠上开花

## 语义定义

| 项 | 值 |
| --- | --- |
| 用例ID | YN-FAN-GANGKAI_MING_3 |
| 语义键 | gangkai-ming-3 |
| 番型名 | 三杠上开花 |
| 胡法 | 自摸 |
| 模式 | 无财神 |
| 边界 | 正向 |
| 来源 | 连杠 3 次后开花；三杠上开花 |

## 验什么

连续三次明杠后墙尾补牌自摸；结算命中三杠上开花

## 限制

- 必须：kong_seq=3、kong_total>=3、all_ming、meld>=3；正常流程跑完后 settlement.json 的 traceRounds 每步状态与期望一致即通过
- 禁止：暗杠；同时加飘

## 改什么（相对基于阶）

| 项 | 基于阶 | 本用例 | 出处 |
| --- | --- | --- | --- |
| 连杠次数 | YN-FAN-GANGKAI_MING_2 | kong_seq 由 2 收紧为 3（三连明杠） | Agent |
| 副露与杠总量 | YN-FAN-GANGKAI_MING_2 | meld>=3 且 kong_total>=3 | Agent |
| 补牌来源 | YN-FAN-GANGKAI_MING_2 | kong.draw.from=tail（墙尾） | 更改点 |

## 4 人

| 用例维度 | 三杠上开花：kong_seq=3 |

### 初始手牌

```text
A：1万 2万 3万 9万×3 2条×3 5筒×2 7筒 8筒
B：1万 2万 5万 6万 5条×2 6条×2 7条 8条 3筒 北 发
C：1万 2万×2 4万 7万 7条 8条 9条×2 7筒 9筒 北 中
D：1万 6万 1条×2 3条 4条 8条 2筒×2 4筒 9筒×2 发
```

### Action步骤

```text
1 A: take=1筒; play=1筒
    cards=1万 2万 3万 9万×3 2条×3 1筒 5筒×2 7筒 8筒
2 B: take=5筒; play=5筒
    cards=1万 2万 5万 6万 5条×2 6条×2 7条 8条 3筒 5筒 北 发;
    play_check=5筒: A=[碰]
3 A: power=[碰,过]; peng=[5筒]; choose=碰:5筒
    cards=1万 2万 3万 9万×3 2条×3 5筒×2 7筒 8筒
4 A: action=碰; meld=5筒×3; result=ok; play=8筒
    cards=1万 2万 3万 9万×3 2条×3 7筒 8筒｜副露：5筒×3
5 B: take=南; play=南
    cards=1万 2万 5万 6万 5条×2 6条×2 7条 8条 3筒 南 北 发
6 C: take=西; play=西
    cards=1万 2万×2 4万 7万 7条 8条 9条×2 7筒 9筒 西 北 中
7 D: take=9万; play=9万
    cards=1万 6万 9万 1条×2 3条 4条 8条 2筒×2 4筒 9筒×2 发;
    play_check=9万: A=[碰,杠]
8 A: power=[碰,杠,过]; peng=[9万]; gang=[9万]; choose=杠:9万
    cards=1万 2万 3万 9万×3 2条×3 7筒｜副露：5筒×3
9 A: action=杠; kong=明杠; meld=9万×4; result=ok
    cards=1万 2万 3万 2条×3 7筒｜副露：5筒×3 9万×4（明杠）
10 A: replace=[东,4条]; take=东; play=东
    cards=1万 2万 3万 2条×3 7筒 东｜副露：5筒×3 9万×4（明杠）
11 B: take=中; play=中
    cards=1万 2万 5万 6万 5条×2 6条×2 7条 8条 3筒 北 中 发
12 C: take=2条; play=2条
    cards=1万 2万×2 4万 7万 2条 7条 8条 9条×2 7筒 9筒 北 中;
    play_check=2条: A=[碰,杠]
13 A: power=[碰,杠,过]; peng=[2条]; gang=[2条]; choose=杠:2条
    cards=1万 2万 3万 2条×3 7筒｜副露：5筒×3 9万×4（明杠）
14 A: action=杠; kong=明杠; meld=2条×4; result=ok
    cards=1万 2万 3万 7筒｜副露：5筒×3 9万×4（明杠） 2条×4（明杠）
15 A: replace=[5筒,4条]; take=5筒; power=[出牌,杠]; gang=[5筒]; choose=杠:5筒
    cards=1万 2万 3万 5筒 7筒｜副露：5筒×3 9万×4（明杠） 2条×4（明杠）;
    self_check=[出牌,杠:5筒]
16 A: action=杠; kong=补杠; meld=5筒×4; result=ok
    cards=1万 2万 3万 7筒｜副露：5筒×4（补杠） 9万×4（明杠） 2条×4（明杠）
17 A: replace=[7筒,4条]; take=7筒; power=[胡,出牌]; hu=[7筒]; choose=胡:7筒; result=ok
    cards=1万 2万 3万 7筒×2｜副露：5筒×4（补杠） 9万×4（明杠） 2条×4（明杠）
```

### 终局

组成：胡牌 123万 + 7筒×2 | 5筒×4 + 9万×4 + 2条×4
副露：补杠 5筒×4；明杠 9万×4；明杠 2条×4
胡张：7筒

## 断言

settlement_full

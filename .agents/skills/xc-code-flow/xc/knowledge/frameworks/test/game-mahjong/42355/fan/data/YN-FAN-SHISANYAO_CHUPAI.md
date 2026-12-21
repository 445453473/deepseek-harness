# YN-FAN-SHISANYAO_CHUPAI 出牌十三幺

## 语义定义

| 项 | 值 |
| --- | --- |
| 用例ID | YN-FAN-SHISANYAO_CHUPAI |
| 语义键 | shisanyao_chupai |
| 番型名 | 出牌十三幺 |
| 胡法 | 自摸 |
| 模式 | 无财神 |
| 边界 | 正向 |
| 来源 | 引擎首 13 张弃牌均为幺九/字 → DirectOut；他家各持同型至多 1 防碰 |

## 验什么

连续 13 张幺九打出即胡；期望独占

## 限制

- 必须：连续 13 张幺九打出即胡；期望独占
- 禁止：吃碰杠；手提十三幺冒充

## 改什么（相对基于阶）

| 项 | 基于阶 | 本用例 | 出处 |
| --- | --- | --- | --- |
| 过程 | 手提十三幺 | 连续 13 张幺九弃牌触发出牌型 | Agent |

## 4 人

### 初始手牌

```text
A：1万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
B：1万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
C：1万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
D：1万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
```

### Action步骤

```text
1 A: take=2万; play=1万
    cards=1万 2万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
2 B: take=5万; play=5万
    cards=1万 5万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
3 C: take=5万; play=5万
    cards=1万 5万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
4 D: take=5万; play=5万
    cards=1万 5万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
5 A: take=2万; play=9万
    cards=2万×2 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
6 B: take=6万; play=6万
    cards=1万 6万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
7 C: take=6万; play=6万
    cards=1万 6万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
8 D: take=6万; play=6万
    cards=1万 6万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
9 A: take=2万; play=1条
    cards=2万×3 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
10 B: take=6万; play=6万
    cards=1万 6万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
11 C: take=7万; play=7万
    cards=1万 7万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
12 D: take=7万; play=7万
    cards=1万 7万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
13 A: take=2万; power=[出牌,杠]; gang=[2万]; choose=出牌; play=9条
    cards=2万×4 9条 1筒 9筒 东 南 西 北 中 发 白板;
    self_check=[出牌,杠:2万]
14 B: take=7万; play=7万
    cards=1万 7万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
15 C: take=7万; play=7万
    cards=1万 7万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
16 D: take=8万; play=8万
    cards=1万 8万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
17 A: take=3万; power=[出牌,杠]; gang=[2万]; choose=出牌; play=1筒
    cards=2万×4 3万 1筒 9筒 东 南 西 北 中 发 白板;
    self_check=[出牌,杠:2万]
18 B: take=8万; play=8万
    cards=1万 8万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
19 C: take=8万; play=8万
    cards=1万 8万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
20 D: take=8万; play=8万
    cards=1万 8万 9万 1条 9条 1筒 9筒 东 南 西 北 中 发 白板
21 A: take=3万; power=[出牌,杠]; gang=[2万]; choose=出牌; play=9筒
    cards=2万×4 3万×2 9筒 东 南 西 北 中 发 白板;
    self_check=[出牌,杠:2万]
22 B: take=2条; play=2条
    cards=1万 9万 1条 2条 9条 1筒 9筒 东 南 西 北 中 发 白板
23 C: take=2条; play=2条
    cards=1万 9万 1条 2条 9条 1筒 9筒 东 南 西 北 中 发 白板
24 D: take=2条; play=2条
    cards=1万 9万 1条 2条 9条 1筒 9筒 东 南 西 北 中 发 白板
25 A: take=3万; power=[出牌,杠]; gang=[2万]; choose=出牌; play=东
    cards=2万×4 3万×3 东 南 西 北 中 发 白板;
    self_check=[出牌,杠:2万]
26 B: take=2条; play=2条
    cards=1万 9万 1条 2条 9条 1筒 9筒 东 南 西 北 中 发 白板
27 C: take=3条; play=3条
    cards=1万 9万 1条 3条 9条 1筒 9筒 东 南 西 北 中 发 白板
28 D: take=3条; play=3条
    cards=1万 9万 1条 3条 9条 1筒 9筒 东 南 西 北 中 发 白板
29 A: take=3万; power=[出牌,杠]; gang=[2万,3万]; choose=出牌; play=南
    cards=2万×4 3万×4 南 西 北 中 发 白板;
    self_check=[出牌,杠:2万,3万]
30 B: take=3条; play=3条
    cards=1万 9万 1条 3条 9条 1筒 9筒 东 南 西 北 中 发 白板
31 C: take=3条; play=3条
    cards=1万 9万 1条 3条 9条 1筒 9筒 东 南 西 北 中 发 白板
32 D: take=4条; play=4条
    cards=1万 9万 1条 4条 9条 1筒 9筒 东 南 西 北 中 发 白板
33 A: take=4万; power=[出牌,杠]; gang=[2万,3万]; choose=出牌; play=西
    cards=2万×4 3万×4 4万 西 北 中 发 白板;
    self_check=[出牌,杠:2万,3万]
34 B: take=4条; play=4条
    cards=1万 9万 1条 4条 9条 1筒 9筒 东 南 西 北 中 发 白板
35 C: take=4条; play=4条
    cards=1万 9万 1条 4条 9条 1筒 9筒 东 南 西 北 中 发 白板
36 D: take=4条; play=4条
    cards=1万 9万 1条 4条 9条 1筒 9筒 东 南 西 北 中 发 白板
37 A: take=4万; power=[出牌,杠]; gang=[2万,3万]; choose=出牌; play=北
    cards=2万×4 3万×4 4万×2 北 中 发 白板;
    self_check=[出牌,杠:2万,3万]
38 B: take=5条; play=5条
    cards=1万 9万 1条 5条 9条 1筒 9筒 东 南 西 北 中 发 白板
39 C: take=5条; play=5条
    cards=1万 9万 1条 5条 9条 1筒 9筒 东 南 西 北 中 发 白板
40 D: take=5条; play=5条
    cards=1万 9万 1条 5条 9条 1筒 9筒 东 南 西 北 中 发 白板
41 A: take=4万; power=[出牌,杠]; gang=[2万,3万]; choose=出牌; play=中
    cards=2万×4 3万×4 4万×3 中 发 白板;
    self_check=[出牌,杠:2万,3万]
42 B: take=5条; play=5条
    cards=1万 9万 1条 5条 9条 1筒 9筒 东 南 西 北 中 发 白板
43 C: take=6条; play=6条
    cards=1万 9万 1条 6条 9条 1筒 9筒 东 南 西 北 中 发 白板
44 D: take=6条; play=6条
    cards=1万 9万 1条 6条 9条 1筒 9筒 东 南 西 北 中 发 白板
45 A: take=4万; power=[出牌,杠]; gang=[2万,3万,4万]; choose=出牌; play=发
    cards=2万×4 3万×4 4万×4 发 白板;
    self_check=[出牌,杠:2万,3万,4万]
46 B: take=6条; play=6条
    cards=1万 9万 1条 6条 9条 1筒 9筒 东 南 西 北 中 发 白板
47 C: take=6条; play=6条
    cards=1万 9万 1条 6条 9条 1筒 9筒 东 南 西 北 中 发 白板
48 D: take=7条; play=7条
    cards=1万 9万 1条 7条 9条 1筒 9筒 东 南 西 北 中 发 白板
49 A: take=5万; power=[出牌,杠]; gang=[2万,3万,4万]; choose=出牌; play=白板
    cards=2万×4 3万×4 4万×4 5万 白板;
    self_check=[出牌,杠:2万,3万,4万]
```

### 终局

组成：出牌即胡 十三幺出牌型
胡张：白

## 断言

settlement_full

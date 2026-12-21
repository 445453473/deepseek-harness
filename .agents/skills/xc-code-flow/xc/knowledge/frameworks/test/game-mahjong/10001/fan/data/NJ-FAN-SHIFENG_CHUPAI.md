# NJ-FAN-SHIFENG_CHUPAI 十风

## 语义定义

| 项 | 值 |
| --- | --- |
| 用例ID | NJ-FAN-SHIFENG_CHUPAI |
| 语义键 | shifeng_chupai |
| 番型名 | 十风 |
| 胡法 | 自摸 |
| 模式 | 无财神 |
| 边界 | 正向 |
| 来源 | A 首 10 张出牌全为字牌（对子先出、单张字牌留到最后，全程不听牌），第 10 张打出即胡；他家摸切无认领 |

## 验什么

连续 10 字牌打出即胡；独占

## 限制

- 必须：连续 10 字牌打出即胡；独占
- 禁止：吃碰杠；自摸冒充；与自摸十风阶混测

## 改什么（相对基于阶）

| 项 | 基于阶 | 本用例 | 出处 |
| --- | --- | --- | --- |
| 过程 | 普通摸打 | 连续打出 10 张字牌后胡 | Agent |

## 4 人

### 初始手牌

```text
A：东 东 南 南 西 西 北 中 发 白 1万 2万 3万
B：4万 4万 6万 7万 7万 2条 4条 6条 7条 8条 3筒 9筒 9筒
C：2万 2万 6万 8万 9万 2条 4条 5条 7条 4筒 6筒 7筒 9筒
D：3万 5万 7万 9万 9万 2条 2条 3条 4条 5条 5条 8筒 9筒
```

### Action步骤

```text
1 A: take=1万; play=东
2 B: take=9条; play=9条
3 C: take=2筒; play=2筒
4 D: take=7筒; play=7筒
5 A: take=2万; play=东
6 B: take=7条; play=7条
7 C: take=发; play=发
8 D: take=7条; play=7条
9 A: take=3万; play=南
10 B: take=1筒; play=1筒
11 C: take=北; play=北
12 D: take=9条; play=9条
13 A: take=4万; play=南
14 B: take=9条; play=9条
15 C: take=5筒; play=5筒
16 D: take=1筒; play=1筒
17 A: take=5万; play=西
18 B: take=8条; play=8条
19 C: take=中; play=中
20 D: take=6筒; play=6筒
21 A: take=6万; play=西
22 B: take=南; play=南
23 C: take=发; play=发
24 D: take=7筒; play=7筒
25 A: take=7万; play=北
26 B: take=南; play=南
27 C: take=8条; play=8条
28 D: take=3筒; play=3筒
29 A: take=8万; play=中
30 B: take=8筒; play=8筒
31 C: take=5筒; play=5筒
32 D: take=3条; play=3条
33 A: take=9万; play=发
34 B: take=4条; play=4条
35 C: take=东; play=东
36 D: take=北; play=北
37 A: take=1万; play=白
```

### 终局

组成：出牌即胡（A 连续打出 10 张字牌）
胡张：白

## 断言

settlement_full

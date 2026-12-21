# NJ-FAN-DADIAO 全求人

## 语义定义

| 项 | 值 |
| --- | --- |
| 用例ID | NJ-FAN-DADIAO |
| 语义键 | dadiao |
| 番型名 | 全求人 |
| 胡法 | 点炮 |
| 模式 | 无财神 |
| 边界 | 正向 |
| 来源 | 引擎 QuanQiuRen 要求 hu_type=点炮、hands=1、meld≥4 |

## 验什么

满四副露+单吊点炮成胡

## 限制

- 必须：满四副露+单吊；点炮
- 禁止：无副露冒充；当主链/杠链

## 改什么（相对基于阶）

| 项 | 基于阶 | 本用例 | 出处 |
| --- | --- | --- | --- |
| 副露 | 门清 | 四碰后单吊点炮 | Agent |

## 4 人

### 初始手牌

```text
A：1万×2 3万×2 5万×2 7万×2 9万 2条 4条 6条 8条
B：1万 2万×4 3万 4万×3 5万 6万 7万 9万
C：1条×4 3条×4 5条×4 7条
D：9条×4 1筒×4 3筒×4 8筒
```

### Action步骤

```text
1 B: take=发; power=[出牌,杠]; gang=[2万]; choose=出牌; play=1万
    cards=1万 2万×4 3万 4万×3 5万 6万 7万 9万 发;
    self_check=[出牌,杠:2万];
    play_check=1万: A=[碰]
2 A: power=[碰,过]; peng=[1万]; choose=碰:1万
    cards=1万×2 3万×2 5万×2 7万×2 9万 2条 4条 6条 8条
3 A: action=碰; meld=1万×3; result=ok; play=2条
    cards=3万×2 5万×2 7万×2 9万 2条 4条 6条 8条｜副露：1万×3
4 B: take=白板; power=[出牌,杠]; gang=[2万]; choose=出牌; play=3万
    cards=2万×4 3万 4万×3 5万 6万 7万 9万 发 白板;
    self_check=[出牌,杠:2万];
    play_check=3万: A=[碰]
5 A: power=[碰,过]; peng=[3万]; choose=碰:3万
    cards=3万×2 5万×2 7万×2 9万 4条 6条 8条｜副露：1万×3
6 A: action=碰; meld=3万×3; result=ok; play=4条
    cards=5万×2 7万×2 9万 4条 6条 8条｜副露：1万×3 3万×3
7 B: take=中; power=[出牌,杠]; gang=[2万]; choose=出牌; play=5万
    cards=2万×4 4万×3 5万 6万 7万 9万 中 发 白板;
    self_check=[出牌,杠:2万];
    play_check=5万: A=[碰]
8 A: power=[碰,过]; peng=[5万]; choose=碰:5万
    cards=5万×2 7万×2 9万 6条 8条｜副露：1万×3 3万×3
9 A: action=碰; meld=5万×3; result=ok; play=6条
    cards=7万×2 9万 6条 8条｜副露：1万×3 3万×3 5万×3
10 B: take=南; power=[出牌,杠]; gang=[2万]; choose=出牌; play=7万
    cards=2万×4 4万×3 6万 7万 9万 南 中 发 白板;
    self_check=[出牌,杠:2万];
    play_check=7万: A=[碰]
11 A: power=[碰,过]; peng=[7万]; choose=碰:7万
    cards=7万×2 9万 8条｜副露：1万×3 3万×3 5万×3
12 A: action=碰; meld=7万×3; result=ok; play=8条
    cards=9万 8条｜副露：1万×3 3万×3 5万×3 7万×3
13 B: take=西; power=[出牌,杠]; gang=[2万]; choose=出牌; play=9万
    cards=2万×4 4万×3 6万 9万 南 西 中 发 白板;
    self_check=[出牌,杠:2万];
    play_check=9万: A=[胡]
14 A: power=[胡,过]; hu=[9万]; choose=胡:9万; result=ok
    cards=9万｜副露：1万×3 3万×3 5万×3 7万×3
```

### 终局

组成：胡牌 9万×2
副露：碰 1万×3；碰 3万×3；碰 5万×3；碰 7万×3
胡张：9万

## 断言

settlement_full

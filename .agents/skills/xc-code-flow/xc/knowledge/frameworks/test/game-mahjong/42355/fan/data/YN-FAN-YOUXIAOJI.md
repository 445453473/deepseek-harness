# YN-FAN-YOUXIAOJI 有小鸡

## 语义定义

| 项 | 值 |
| --- | --- |
| 用例ID | YN-FAN-YOUXIAOJI |
| 语义键 | youxiaoji |
| 番型名 | 有小鸡 |
| 胡法 | 自摸 |
| 模式 | 固定财神 |
| 边界 | 正向 |
| 来源 | 大胡含小鸡标记减番 |

## 验什么

大胡终局含本模式小鸡标记时减番；平胡路径不因有小鸡减番

## 限制

- 必须：大胡路径 mode_mark=some 且结算可见减番；正常流程跑完后 settlement.json 的 traceRounds 每步状态与期望一致即通过
- 禁止：平胡减番；无标记物仍减

## 改什么（相对基于阶）

| 项 | 基于阶 | 本用例 | 出处 |
| --- | --- | --- | --- |
| 局规标记 | 基于阶可达态 | mode_mark 由 none 改为 some（含小鸡） | Agent |
| 结算绑定 | 基于阶可达态 | 大胡含小鸡走减番；平胡不减 | Agent |

## 4 人

| 用例维度 | 有小鸡：mode_mark=some |

### 初始手牌

```text
A：1万×3 5万×3 1条×3 9条×3 7筒
B：2万×4 3万×4 4万×4 6万
C：7万×4 8万×4 9万×4 3条
D：4条×4 5条×4 6条×4 7条
```

### Action步骤

```text
1 A: take=发; play=发
    cards=1万×3 5万×3 1条×3 9条×3 7筒 发
2 B: take=西; power=[出牌,杠]; gang=[2万,3万,4万]; choose=出牌; play=西
    cards=2万×4 3万×4 4万×4 6万 西;
    self_check=[出牌,杠:2万,3万,4万]
3 C: take=2条; power=[出牌,杠]; gang=[7万,8万,9万]; choose=出牌; play=2条
    cards=7万×4 8万×4 9万×4 2条 3条;
    self_check=[出牌,杠:7万,8万,9万]
4 D: take=南; power=[出牌,杠]; gang=[4条,5条,6条]; choose=出牌; play=南
    cards=4条×4 5条×4 6条×4 7条 南;
    self_check=[出牌,杠:4条,5条,6条]
5 A: take=7筒; power=[胡,出牌]; hu=[7筒]; choose=胡:7筒; result=ok
    cards=1万×3 5万×3 1条×3 9条×3 7筒×2
```

### 终局

组成：胡牌 1万×3 + 5万×3 + 9条×3 + 1条×3 + 7筒×2
胡张：7筒
财神：1条为小鸡标记

## 断言

settlement_full

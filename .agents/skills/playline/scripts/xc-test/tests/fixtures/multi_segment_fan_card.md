# NJ-FAN-MULTI-SEG 多段样板

## 语义定义

| 项 | 值 |
| --- | --- |
| 用例ID | NJ-FAN-MULTI-SEG |
| 语义键 | multi_seg |
| 番型名 | 样板 |
| 胡法 | 自摸 |
| 模式 | 无财神 |
| 边界 | 正向 |

## 验什么

多段 Action 用于 scripted 单段校验

## 限制

- 必须：测试用
- 禁止：—

## 4 人

### 初始手牌

```text
A：1万 2万 3万 4万 5万 6万 7条 8条 9条 1筒 2筒 3筒 5筒
B：1万 2万 4万×2 6万 4条 1筒 4筒×2 6筒 东×2 南 中
C：3万 6万 9万 3条 4条 5条 8条×2 4筒 7筒 东×2 西
D：1万 5万 6万 9万 3条 5条 7条 8条 9条 1筒 2筒 8筒 北
```

### Action步骤

```text
【自摸】
1 A: take=5筒; power=[胡,出牌]; hu=[5筒]; choose=胡:5筒; result=ok
【点炮】
1 B: play=5筒
2 A: power=[胡]; hu=[5筒]; choose=胡:5筒; result=ok
```

### 终局

组成：样板

## 断言

settlement_full

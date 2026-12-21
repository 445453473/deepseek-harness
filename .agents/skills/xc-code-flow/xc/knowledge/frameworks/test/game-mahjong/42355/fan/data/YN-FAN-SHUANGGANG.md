# YN-FAN-SHUANGGANG 双杠

## 语义定义

| 项 | 值 |
| --- | --- |
| 用例ID | YN-FAN-SHUANGGANG |
| 语义键 | shuanggang |
| 番型名 | 双杠 |
| 胡法 | 自摸 |
| 模式 | 无财神 |
| 边界 | 正向 |
| 来源 | 第二及以上杠补牌自摸另计双杠 |

## 验什么

第二及以上次杠后补牌自摸成胡；结算另计双杠 1 番（不靠三/四连杠累加）

## 限制

- 必须：kong_seq>=2 且杠后补牌自摸；正常流程跑完后 settlement.json 的 traceRounds 每步状态与期望一致即通过
- 禁止：用三/四连杠再累加双杠；无杠后补牌胡

## 改什么（相对基于阶）

| 项 | 基于阶 | 本用例 | 出处 |
| --- | --- | --- | --- |
| 结算绑定 | YN-FAN-GANGKAI_MING_2 | 二连杠上花主型 → 另计双杠番（>=2 杠补牌胡） | Agent |
| 连杠门槛 | YN-FAN-GANGKAI_MING_2 | kong_seq/kong_total 收紧为 >=2 | Agent |
| 副露计数 | YN-FAN-GANGKAI_MING_2 | meld 张数不绑定（相对 >=1 放宽） | Agent |

## 4 人

| 用例维度 | 双杠：kong_seq>=2 |

### 初始手牌

```text
A：1万 2万 3万 9万×3 4条 5条 5筒×2 7筒 8筒 9筒
B：1万 2万 5万 6万 2条 5条×2 6条×2 7条 8条 3筒 发
C：1万 2万×2 4万 7万 2条 7条 8条 9条×2 7筒 9筒 北
D：1万 6万 1条×2 3条 4条 8条 2筒×2 4筒 9筒×2 发
```

### Action步骤

```text
1 A: take=1筒; play=1筒
    cards=1万 2万 3万 9万×3 4条 5条 1筒 5筒×2 7筒 8筒 9筒
2 B: take=5筒; play=5筒
    cards=1万 2万 5万 6万 2条 5条×2 6条×2 7条 8条 3筒 5筒 发;
    play_check=5筒: A=[碰]
3 A: power=[碰,过]; peng=[5筒]; choose=碰:5筒
    cards=1万 2万 3万 9万×3 4条 5条 5筒×2 7筒 8筒 9筒
4 A: action=碰; meld=5筒×3; result=ok; play=4条
    cards=1万 2万 3万 9万×3 4条 5条 7筒 8筒 9筒｜副露：5筒×3
5 B: take=西; play=西
    cards=1万 2万 5万 6万 2条 5条×2 6条×2 7条 8条 3筒 西 发
6 C: take=白板; play=白板
    cards=1万 2万×2 4万 7万 2条 7条 8条 9条×2 7筒 9筒 北 白板
7 D: take=9万; play=9万
    cards=1万 6万 9万 1条×2 3条 4条 8条 2筒×2 4筒 9筒×2 发;
    play_check=9万: A=[碰,杠]
8 A: power=[碰,杠,过]; peng=[9万]; gang=[9万]; choose=杠:9万
    cards=1万 2万 3万 9万×3 5条 7筒 8筒 9筒｜副露：5筒×3
9 A: action=杠; kong=明杠; meld=9万×4; result=ok
    cards=1万 2万 3万 5条 7筒 8筒 9筒｜副露：5筒×3 9万×4（明杠）
10 A: replace=[5筒,2条]; take=5筒; power=[出牌,杠]; gang=[5筒]; choose=杠:5筒
    cards=1万 2万 3万 5条 5筒 7筒 8筒 9筒｜副露：5筒×3 9万×4（明杠）;
    self_check=[出牌,杠:5筒]
11 A: action=杠; kong=补杠; meld=5筒×4; result=ok
    cards=1万 2万 3万 5条 7筒 8筒 9筒｜副露：5筒×4（补杠） 9万×4（明杠）
12 A: replace=[5条,2条]; take=5条; power=[胡,出牌]; hu=[5条]; choose=胡:5条; result=ok
    cards=1万 2万 3万 5条×2 7筒 8筒 9筒｜副露：5筒×4（补杠） 9万×4（明杠）
```

### 终局

组成：胡牌 123万 + 5条×2 + 789筒 | 5筒×4 + 9万×4
副露：补杠 5筒×4；明杠 9万×4
胡张：5条

## 断言

settlement_full

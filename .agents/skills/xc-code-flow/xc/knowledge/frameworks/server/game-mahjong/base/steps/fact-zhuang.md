# 阶段机基线（fact-zhuang）

见对照。

## 1. 对照

- 对照：首局定庄来源、换庄规则、连庄、末局判定、整场收口。
- 不对照：`ZhuangStep` 的写法与调用签名；本局配置 key 名。

## 2. 做法

### 首局定庄

- 框架首局从在座玩家中随机定庄并记录首庄；不同定庄方式按需求扩展。

### 换庄

- 框架依据上局结果判断是否换庄；换庄时按配置轮到下一座或选胡牌座。具体玩法的换庄规则按需求确定。

### 连庄

- 框架未换庄时增加连庄计数；连庄条件和上限按需求确定。

### 末局

- 末局由当前局数与总局数确定。

### 收口

- 结算包**必须**先发完再结束对局，禁止先结束再补结算尾包。

### 与步骤链

- 未打满：下一局从 Start 重新进入；打满：走整场出口。
- 庄家首摸走 ZhuangSelfTake，**禁止**与定庄合并成一步。

## 3. 符号

- `ZhuangStep`、`JudgeZhuang`、`ChangeZhuang`、`GetZhuangType`、`GetLastEndType`、`SendEndGame`。
- `ju_data` 的 `zhuang` / `lian_zhuang` / `ju_count` / `men_feng`。

## 4. 反例

1. 每局都按首局逻辑重新随机定庄。
2. 把某玩法的换庄与连庄规则当成所有玩法默认规则。
3. 先结束对局再补发结算。

## 5. `RC-*`

一类：`RC-ZHUANG-FIRST`。一类：`RC-ZHUANG-NEXT`。一类：`RC-ZHUANG-LIAN`。一类：`RC-ZHUANG-END`。

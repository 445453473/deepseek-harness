# 牌值编码（how-tile-encode）

见对照。

## 1. 对照

- 对照：牌值、面值、花色、颜色、王霸的编码与换算。
- 不对照：牌型判定算法、发牌流程。

## 2. 做法

1. **牌值 `CardValue`**：`kCvNone=0`；小字 `1..10`；大字 `11..20`；`kCvWang=21`；`kCvBack=22`。
2. **面值 `TFace`**：`1..10`；小字面值 = 牌值；大字面值 = 牌值 − 10。
3. **花色 `TSuit`**：`kSuitSmall=1` / `kSuitBig=2`；由牌值范围判断。
4. **颜色 `TColor`**：红字 2、7、10；其余黑字；王霸视为红色，有王不能组成黑胡。
5. **王霸**：`kCvWang` 可替代同面同色牌；无王玩法不发王。
6. **比较**：用 `CardValue` 枚举或工具函数，禁止写裸数字；`kCvNone`（无牌）≠ 空花色（`kSuitNone`）。
7. **牌集合**：`TCards = std::vector<TCard>`；计数用 `TCardCount`（`std::array<int32_t, kCvCount>`）。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `CardValue` | 牌值枚举 |
| `TFace` | 面值 1..10 |
| `TSuit` | 小字/大字 |
| `TColor` | 红/黑 |
| `kCvWang` | 王霸 |
| `TCards` / `TCardCount` | 牌集合 / 计数 |

## 4. 反例

1. 用 `11` 表示“小字一”。
2. 大字面值不减去 10。
3. 把 `kCvNone` 当普通牌参与组合。
4. 红黑判断写死数字。

## 5. RC-*

一类：`RC-ZIPAI-TILE-ENCODE`。

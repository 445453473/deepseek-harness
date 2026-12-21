# 牌值 = 花色×16+点数

见对照。

## 1. 对照

- 对照：编码公式；具体牌 / 无牌 / 花色怎么写；花色坐标系怎么 `==`。
- 不对照：墙有多少张；听牌 / 拆牌怎么算。

## 2. 做法

1. **编码公式**：`牌值 = 花色编号 × 16 + 点数`（框架宏 `MAH_DIVIDED=16`）。数牌点数 1–9；风/箭点数走同一公式，不要另写区间。编号只给人看公式，比较用左列枚举，不要把数字抄进条件。

| 花色 | 枚举 | 编号 | 值域 | 牌值宏示例 |
| --- | --- | --- | --- | --- |
| 空 | `kMSNone` | 0 | — | 空花色，不是无牌 |
| 万 | `kMSWan` | 1 | 17–25 | `MV_YI_WAN` … `MV_JIU_WAN` |
| 条 | `kMSTiao` | 2 | 33–41 | `MV_YI_TIAO` … `MV_JIU_TIAO` |
| 筒 | `kMSTong` | 3 | 49–57 | `MV_YI_TONG` … `MV_JIU_TONG` |
| 风 | `kMSFeng` | 4 | 65–68 | 东南西北 |
| 箭 | `kMSJian` | 5 | 81–83 | 中发白 |

2. **怎么取（闭集）**：写码只用下表。点数没有枚举。工程 include 走既有路径即可，**禁止**再去翻头文件当第二份名单。

| 需求 | 必须 | 禁止 |
| --- | --- | --- |
| 具体牌 | `MV_*` 宏 | `== 33` / `== 56` 等魔数 |
| 无牌 / 未翻开 | `MV_NONE` | 座位式 `-1`；牌值比较写裸 `0`；自造 `GetJokerMah()→-1` |
| 牌背 / 空白面 | `MV_BACK` / `MV_FACE` | 当成 `MV_NONE` |
| 花色未定 / 空 | `kMSNone` | 裸 `0`、`suit != 0` |
| 具体花色 | `kMSWan` / `kMSTiao` / `kMSTong`；风/箭 `kMSFeng` / `kMSJian` | 裸 `1` / `2` / `3` / `4` / `5` |
| 取花色 | `Algorithm::GetSuit(mah)`；数牌也可用 `mah / MAH_DIVIDED` | `card>=21`、`mah>=65`、`mah >> 4` 自推 |
| 是否数牌 | `IsWan` / `IsTiao` / `IsTong` / `IsXu`（**Xu = 万条筒**，不是第四色） | 自推区间 |
| 点数 | `Algorithm::GetNum(mah)`；一条龙用 `n1 == 1/4/7` | `card - 10`、自己 `mah % 16` |

`MV_NONE` 比牌值，`kMSNone` 比花色，数值都是 0 也不许混用。风/箭同样走 `GetSuit`/`GetNum`，不要第二套值域判断。

3. **花色坐标系唯一**：框架只承认一套花色——空是 `kMSNone`，万/条/筒是 `kMSWan` / `kMSTiao` / `kMSTong`（编号只看上表，比较不要抄数字）。`Algorithm::GetSuit(mah)` 与数牌上的 `mah / MAH_DIVIDED` **已落在该空间**。凡把「牌面花色」与「存储/协议里的 suit 整数」比较，必须 **同一坐标系直接 `==`**，禁止脑补第二套编号。

| 取牌面花色 | 与存储/协议 suit |
| --- | --- |
| `Algorithm::GetSuit(mah)` | 直接 `==`（优先） |
| `mah / MAH_DIVIDED`（数牌） | 直接 `==`；**禁止**再 `+1` / `-1` 换算 |

**禁止**：默认假设「牌面 0 基、协议 1 基」而写 `(mah/MAH_DIVIDED)+1`；只写「mah 花色 == 某 suit 字段」却不钉 `GetSuit` / `mah/MAH_DIVIDED`；多处旁路各抄一套换算（有 Data 派生查询则复用）。玩法字段名（`ding_que_suit` / 鸡牌花色 / 其它 `*_suit`）属玩法实例，不进本一类正文。

4. **日志易错**：看到数字先对表：`22`=六万，`33`=一条，`56`=八筒——**不是**「二条/二筒」直觉。日志里的数字不要抄回比较条件。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `MAH_DIVIDED` | 花色间隔 16 |
| `MV_*` / `MV_NONE` / `MV_BACK` / `MV_FACE` | 具体牌 / 无牌 / 牌背 / 空白面 |
| `kMSNone` / `kMSWan` / `kMSTiao` / `kMSTong` / `kMSFeng` / `kMSJian` | 花色；禁止裸 `0`–`5` |
| `Algorithm::GetSuit` / `GetNum` | 取花色 / 点数 |
| `IsWan` / `IsTiao` / `IsTong` / `IsXu` | 是否数牌；`IsXu` = 万条筒 |

## 4. 反例

1. `== 33` 魔数。
2. `(mah/MAH_DIVIDED)+1`。
3. 自推 `card>=21` / `mah>=65` / `mah >> 4`。
4. 无牌写成座位式 `-1`。
5. 花色空写成裸 `0`。
6. 具体花色写成裸 `1/2/3`。
7. 为查名字去翻 `macros.h`。
8. 协议花色注成 `0万 1条 2筒`，或按那套换算再赋 `kMS*`。

## 5. RC-*

一类：`RC-TILE-SUIT`。一类禁绑玩法：字段名随需求。

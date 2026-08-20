<!--
@xc.asset id: fw-mah-tile-encode-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: tile encode short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 牌值编码（短卡片）

写任何涉及牌张比较 / 花色 / 点数的代码时强制。

## 1. 编码公式

`牌值 = 花色编号 × 16 + 点数(1–9)`（框架宏 `MAH_DIVIDED=16`）。

| 花色 | 编号 | 值域 | 宏前缀示例 |
| --- | --- | --- | --- |
| 万 | 1 | 17–25 | `MV_YI_WAN` … `MV_JIU_WAN` |
| 条 | 2 | 33–41 | `MV_YI_TIAO` … `MV_JIU_TIAO` |
| 筒 | 3 | 49–57 | `MV_YI_TONG` … `MV_JIU_TONG` |
| 风 | 4 | 65–68 | 东南西北 |
| 箭 | 5 | 81–83 | 中发白 |

## 2. 强制 API

| 需求 | 必须 | 禁止 |
| --- | --- | --- |
| 具体牌 | `MV_*` 宏 | `== 33` / `== 56` 等魔数 |
| 花色 | `Algorithm::GetSuit(mah)` / `IsWan`/`IsTiao`/`IsTong`/`IsXu` | `card>=21` 自推 |
| 点数 | `Algorithm::GetNum(mah)` | `card - 10` 自减 |

使用前：`#include` 框架 `macros.h` / `algorithm.h`（按工程既有路径）。

## 3. 花色坐标系唯一（强制 · RC-TILE-SUIT）

**模式（一类）**：框架只承认一套花色编号——`kMSNone=0`，玩法花色从 1 起（万/条/筒=1/2/3…）。
`Algorithm::GetSuit(mah)` 与数牌上的 `mah / MAH_DIVIDED` **已落在该空间**。
凡把「牌面花色」与「存储/协议里的 suit 整数」比较，必须 **同一坐标系直接 `==`**，禁止脑补第二套编号。

| 取牌面花色 | 与存储/协议 suit |
| --- | --- |
| `Algorithm::GetSuit(mah)` | 直接 `==`（优先） |
| `mah / MAH_DIVIDED`（数牌） | 直接 `==`；**禁止**再 `+1` / `-1` 换算 |

**禁止（结构形，非玩法清单）**：

- 默认假设「牌面 0 基、协议 1 基」而写 `(mah/MAH_DIVIDED)+1`
- 详设/任务只写「mah 花色 == 某 suit 字段」却不钉 `GetSuit` / `mah/MAH_DIVIDED`
- 多处旁路各抄一套换算；有 Data 派生查询则复用

玩法字段名（`ding_que_suit` / 鸡牌花色 / 其它 `*_suit`）属 **SPEC/design 实例**，不进本一类正文。

一类：`RC-TILE-SUIT`（`fw-meta-rule-layering`）。闸门：`G8_SUIT_OFF_BY_ONE`。元纪律：`HC-G6`。

## 4. 日志易错

看到数字先对表：`22`=六万，`33`=一条，`56`=八筒——**不是**「二条/二筒」直觉。

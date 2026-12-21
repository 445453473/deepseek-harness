# Logic / Init 开局顺序（fact-arch）

见对照。

## 1. 对照

- 对照：开局谁先跑；`OnGameStart` 到 `DragonMah::Start()` 这一条链；`InitData` 有没有走到 `InitSuits`；Init 只灌默认。
- 不对照：阶段机全序、类地图；各 Step 钩子；整场打满怎么出口。

## 2. 做法

1. 开局顺序是这一条，不许插别的入口：

```
OnGameStart
  → OnResetGameStart
  → InitTableData
  → InitConfigByBox|Gold（只默认，无 JSON）
    → LoadBoxJsonConfig / LoadGoldJsonConfig
  → InitData（含 SetPlayerCount，且必须调 InitSuits）
  → InitStep
  → InitAlgorithm
  → DragonMah::Start()
```

2. Init 只灌默认，不读 JSON。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `OnGameStart` / `OnResetGameStart` / `InitTableData` | Logic 入口；先 Reset 再抄桌数据进 Data |
| `InitConfigByBox` / `ByGold` | 只默认，无 JSON |
| `LoadBoxJsonConfig` / `LoadGoldJsonConfig` | JSON 在 Logic |
| `InitData` / `InitSuits` / `InitStep` / `InitAlgorithm` | Init 三段；`InitData` 必须走到 `InitSuits` |
| `DragonMah::Start()` | 链尾入环 |

## 4. 反例

1. Init 里读 JSON。
2. `OnGameStart` 跳过 `Load*Json` 直接 `InitStep`。
3. `InitData` 不调 `InitSuits`。
4. 在 Logic 里焊环。

# 需求分类到设计产物落点与冻结（ref-design-route）

> 本表只登记两件事：需求分类 →（概要 → 详设 → 写码）的落点；各冻结名在哪一层冻结、下游禁止重判。产物内部怎么写认对应写法卡，本表不复述。

## 1. 分类 → 落点

| 需求分类 | 概要落点 | 详设落点 | 写码落点 |
| --- | --- | --- | --- |
| `basic` 基础 | — | define / 各 Step | define.h / Step |
| `config` 创房 | 创房配置 | define / config | define.h / server_config |
| `flow` 流程 | 流程宏 + 焊环步骤链 | init / 各 Step | game_init + 各 Step |
| `play` 局内操作 | 流程宏 | play Step | 对应 Step |
| `hu` 胡 | 流程宏 | hu / huchoose Step | 对应 Step |
| `fan` 番 | 番型枚举 | fantype | game_fan_type |
| `settle` 结算 | 番 / 创房 | data / result Step | server_data / result |
| 协议 | 协议 | context / data / config | `*.proto` + context |

- 推荐及超时代选各按需求、基线判断；需要算法推荐时将对应原卡同时路由到 algorithm 与调用步骤。候选下发或协议字段不单独决定算法职责；依据不足时登记缺口，不猜策略。

## 2. 存量与新建

- **已有对应游戏 / 系列**：按当前需求做增量优化。先读已落盘 proto、配置头、define、Step 与番型；需求没改的名字、号、字段一律保留，只落需求差异。
- **没有对应游戏 / 系列**：全量重新生成，按当前需求重新定义，不迁就脚手架。
- 判据：本玩法已有实质业务实现才算存量；只有目录、脚手架、`game_simple` 拷贝或零差异改名不算。
- 脚手架是从 `game_simple` 拷来的基础框架副本，可删可重建；对应系列游戏是 `game_<series>` 里已有实质业务实现的代码，属于存量，禁止当脚手架删除或覆盖。

## 3. 冻结点

| 冻结点 | 冻结层 | 下游 |
| --- | --- | --- |
| 创房键 | 概要 | 详设 → 写码 setter |
| 流程阶段宏 `GameState` | 概要（登记表） | 详设 init / Step → 写码 |
| 番型枚举 | 概要 | 详设 fantype → 写码 |
| XYID / 消息 | 概要 | 详设 context 等 |
| 落点 `①` / `②` / `③` | 详设 | 写码只执行 |
| 本局差量 Y（差哪个条件、落哪一口） | 详设对应 Step | 写码照已冻 Y 写 |

下游只消费已冻的名与落点，禁止重判。
## 4. 基线扫描（硬卡）

- 概要生成前只准扫 `code_root` 现有实现（协议消息、Step 类、Data/Config、番型枚举、状态宏）；`profile.reference_root` 仅限仓库内参考目录且只读。禁止外部仓库/外部路径。结论落 `2-arch/runtime/baseline_scan.md`。
- 现有实现已有且满足 → 沿用名字/号/字段，只补差异；禁止另造平行协议、平行 Step、重复 Data 袋。
- 现有链上的 Step 与已存在的模式分支必须保留，缺环以现有实现为准；具体阶段清单与模式分支按基线事实和需求确定，本卡不列玩法专属 Step 名，也不预判是否存在金币场。

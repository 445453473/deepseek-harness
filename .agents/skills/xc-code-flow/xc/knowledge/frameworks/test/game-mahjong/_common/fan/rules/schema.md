# fan schema（index 登记列说明）

**机读真源**：`config.yaml` → `rules.schema.index_columns`。本文只做人读说明。
卡内分节 → `data-schema.md`。番型ID/结算 → `settlement/`，不在 index。
**角色**：`<base>/fan/index.md` = **登记表（6 列）**；挂阶差分 → `ladder-map.md`；业务全文 → `data/` Index段。脊柱：`_common/README.md`。

## KB index（6 列登记）

`用例ID | 模式 | 语义键 | 番型名 | 胡法 | 边界`

- 一行一张终局手牌卡；`胡法` 取值：`自摸` / `点炮` / `自摸、点炮` / `抢杠`。
- `边界` 中文：`正向` / `边界` / `多候选`（脚手架读成 `POS` / `BND` / `MULTI`）；**禁止**写 `负向`。
- `用例ID` = `{MODE}-FAN-{语义键大写}`（例 `NJ-FAN-PINGHU`）；同语义多卡加 `-SELF|-DISCARD|-ROB` 或 `-nn`。匹配/认番仍以 `语义键` 为准，不靠文件名。
- `语义键` 与 `data/<case_id>.md`「语义定义」一致；跨游 exact 只读 data。
- **不登记**机读 `番型ID`：本游 ID 与期望结算只在 `settlement/<case_id>.md`（模块出稿为 `settlement.md`）；读 ID 走 settlement 或 scenario 绑定，不经 index。
- 卡内业务可读性在 **Index段**（验什么/限制/改什么相对基于阶）+ `4 人`/`终局`；分节细则见 `data-schema.md`。`xc-test kb --check` 校验登记列与卡 `语义定义` 重叠列一致。

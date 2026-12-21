# 操作知识库 schema

> 本文件定义 `<base>/operation/index.md` 的登记列；卡内分节见 `data-schema.md`。下游只通过 `1-sources/feature-rules/operation.yaml#docs.schema` 读取，不直接解析 KB。
> **角色**：`index.md` = **登记表**；挂阶差分 → `ladder-map.md`；场景/验什么 → `data/`。脊柱：`_common/README.md`。

## 1. index.md 登记列

列取自 规则包 `schema.index_columns`（`config.yaml`），顺序不得调整：

```text
用例ID | 模式 | 动作 | 边界 | 用例维度 | 按钮权限 | 场景范围
```

列口径：

- `用例ID`：标准见 `data-schema.md`「case_id」——默认 `<MODE>-<CHI|PENG|GANG|…>-<NNN>`；本游语义缺口 `<MODE>-OP-<SEMANTIC>`。与 `data/<case_id>.md` 文件名一致；不带基座号、不带 `-M`。
- `模式`：`无财神|固定财神|翻财神`；adapter 内部映射为 `none|fixed|fan`。
- `动作`：`吃|碰|杠|胡|…`。
- `边界`：登记列保留。取值中文：`正向` / `边界` / `多候选`（挂阶与脚手架分别读成 `POS` / `BND` / `MULTI`）。用例流程不再按正负向分流；新卡写 `正向`（边界支写 `边界`，多杠候选写 `多候选`）；**禁止**写 `负向`。无窗场景：真实权限 + 空候选 → 退出（`no_window`），边界列仍写 `正向` 或 `边界`，断言档写无权限窗。通过以跑完后 `settlement.json` 的 `traceRounds` 每步状态与期望一致为准。
- `用例维度`：与卡内 `## 4 人` 的 `用例维度` 一致。
- `按钮权限`：`{吃,过}` 这类集合，可附 `→ 选组`、`吃后 {杠,过}` 等备注；不可操作写 `无`。
- `场景范围`：`partial|full`。
- 验什么、限制写在卡内对应分节，不进 index，也不进语义定义。语义定义只留用例ID、动作、模式、边界。`xc-test kb --check` 校验登记列与卡一致（模式/动作/边界/用例维度）。
- 默认人数写在标题下说明行；不设 `来源`、`状态` 列。

## 2. 示例

```markdown
| 用例ID | 模式 | 动作 | 边界 | 用例维度 | 按钮权限 | 场景范围 |
| --- | --- | --- | --- | --- | --- | --- |
| GD-CHI-001 | 固定财神 | 吃 | 正向 | 吃操作-单吃选择 | {吃,过} | partial |
```

## 禁止

- 禁止新增/删除列或改列序；禁止把 operation 专属列写进其他 feature。
- 禁止 index 登记列与 `data/<case_id>.md` 不一致。
- 禁止编造 `用例ID`、牌值或番型。
- 禁止在 KB 写测试方法、模块产物或 fixture JSON。

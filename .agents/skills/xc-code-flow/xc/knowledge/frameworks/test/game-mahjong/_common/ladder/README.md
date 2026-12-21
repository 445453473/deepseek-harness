# ladder 契约

| 文件 | 唯一职责（禁止跨文件复述业务细则） |
| --- | --- |
| `ladder-list.md` | 阶段清单：套、阶、基于阶、改什么、必须看见、不要夹带、依赖、财、维度、无能力、组合签名 |
| `taxonomy.md` | `class_id` / `subclass_id` 登记（短释义） |
| `req-coverage.md` | 3-req/4-case **覆盖范围**、一次导出字段、抽取单填法、分类挂阶；不写组合键/主维细则 |
| `new-game-onboarding.md` | **新游戏接入（KB 优先，已对齐）**：有卡 exact 验证；仅缺口派生造数 |
| `fan-stages.md` | 番型**分类方法**：主维、交点、门清二定义、单差分、抢杠两义、财档、waived |
| `operation-stages.md` | 操作分类方法 |
| `../fan/composition-vocab.md` | 组合键/蕴含/家族判别/关系形/关系靶 |
| `../fan/rules/families.md` | **生成物**（`kb --write`），判别以词表为准 |
| （本 README） | 分工索引 |

**阶 ID**：`OP-{套}-{功能slug}` / `FAN-{套}-{功能slug}[-档]`。

## 三套身份（勿混用）

| 身份 | 形态 | 职责 | 例 |
| --- | --- | --- | --- |
| **阶 ID** | `FAN-{套}-{功能slug}` | 挂阶 / based_on / 依赖 | `FAN-NJ-DADUI`、`FAN-NJ-MIANZI`、`FAN-NJ-XINGLAN-5` |
| **语义键** | 小写 `[a-z0-9_]+` | composition / fan-match / 认番 | `duidui`、`qingyise`、`xinglan5` |
| **KB case_id** | `{MODE}-FAN-{语义键大写}` | 卡文件 / `kb_ref` | `NJ-FAN-DUIDUI`、`NJ-FAN-QINGYISE`、`YN-FAN-XINGLAN5` |

**易混对照（10001 / 42355 / 42332）**

| 阶 ID | 语义键 | KB case_id | 备注 |
| --- | --- | --- | --- |
| `FAN-NJ-DADUI` | `duidui` | `NJ-FAN-DUIDUI` | 10001 番型挂阶表空；DADUI 为不启用互斥阶；卡名对对胡；**勿**造 `NJ-FAN-DADUI` |
| `FAN-NJ-DUIDUI` | `duidui` | 同上 | 与 DADUI 同签名；10001 未挂该卡 |
| `FAN-NJ-MIANZI` | `qingyise` | `NJ-FAN-QINGYISE` | 阶 slug=面子叉，语义=清一色 |
| `FAN-NJ-QIDUI` | `qingqidui` | `NJ-FAN-QINGQIDUI` | 清七对叉；普通七对阶见 `FAN-NJ-HUN-QIDUI` → `qidui` / `NJ-FAN-QIDUI` |
| `FAN-NJ-XINGLAN-5/6/7` | `xinglan5/6/7` | `YN-FAN-XINGLAN5/6/7` | 42355 云南引擎独有；组合签名与语义键同形（旧 `wuxinglan` 等已弃） |
| `FAN-NJ-SHIFENG-CHUPAI` | `shifeng_chupai` | `NJ-FAN-SHIFENG_CHUPAI` | 出牌即胡（飞小鸡口径） |
| `FAN-NJ-SHIFENG` | `shifeng-zimo` | `GD-FAN-SHIFENG_ZIMO` | 42332 萧山：连打后自摸 |
| `FAN-NJ-QIDUI-H1/H2/H3` | `qingqidui-h1/h2/h3` | `GD-FAN-QINGQIDUI_H*` | 42332；龙背爪另挂 `LONGBEIZHUA` |
| `FAN-NJ-HAO-1～4` | `gangkai-an-1～4` | `GD-FAN-GANGKAI_AN_*` | 42332 豪杠开系列 |
| `FAN-NJ-MING-4` | `gangkai-ming-4` | `GD-FAN-GANGKAI_MING_4` | 42332 四连杠 |
| `FAN-NJ-TIANDI-TIAN/DI` | `tianhu` / `dihu` | `GD-FAN-TIANHU` / `GD-FAN-DIHU` | 42332 |
| `FAN-NJ-LUANFENG` / `ZHENGFENG` | `luanfeng` / `zhengfeng` | `GD-FAN-LUANFENG` / `GD-FAN-ZHENGFENG` | 42332 |
| `FAN-NJ-SHISANYAO` | `shisanyao` | `YN-FAN-SHISANYAO` | 42355 云南引擎独有；手提；出牌型见 `shisanyao_chupai` |
| `FAN-NJ-WUJI` 等 | `wuji`… | `YN-FAN-WUJI`… | 42355 overlay：基座番复用 `NJ-FAN-*`，overlay 与云南引擎独有番型用 `YN-FAN-*` |

**模块读取**：只经 `1-sources/ladder.yaml` + `taxonomy.yaml`（`sources` 派生）；不回读 stages 原文做机读。

**治理**：live = `10001` + `42355` + `42332` + `_common`；禁止 zip 全量覆盖；`ladder-map` 可空。

# GM 活动配置表格式规范

GM 活动配置以 Excel 表格为编辑载体，导入后由系统解析为结构化配置。**第 1～4 行为表头，第 5 行起为数据行**。设计文档与配置表编写须遵守本规范，避免导入失败或运行时字段缺失。

完整可导入案例见 **`knowledge/frameworks/gm/config/example_taskConfig.xlsx`**（第七节逐项说明）。

---

## 一、表头与数据行结构

| 行 | 含义 | A 列示例 | B 列示例 | C 列示例 |
|---|---|---|---|---|
| 第 1 行 | 字段名 | `taskId` | `name` | `remark` |
| 第 2 行 | 类型 | `int64` | `string` | `string` |
| 第 3 行 | 分类 | `key` | `server` | `null` |
| 第 4 行 | 描述 | 任务 ID | 名称 | 中文说明，便于维护 |
| 第 5 行起 | 数据 | `1001` | 示例名称 | — |

各行职责：

- **第 1 行（字段名）**：列的唯一标识，导入后作为配置 JSON / 内存结构的 key；须与代码、proto、设计文档中的字段名一致。
- **第 2 行（类型）**：该列数据类型，导入时做类型校验；取值见第四节「支持的数据类型」。
- **第 3 行（分类）**：列在系统中的参与方式，取值仅允许 `key` / `server` / `client` / `all` / `null`（见第二节）。
- **第 4 行（描述）**：中文说明，仅供策划与开发维护，不参与运行时逻辑。
- **第 5 行起（数据）**：配置记录；每行一条，以 key 列值作为行主键；**key 为空的行会被跳过**。

> **注意**：表头固定占 4 行，不得插入空行或合并单元格破坏四行表头结构；数据区从第 5 行开始连续填写。

---

## 二、列分类（第 3 行）

| 分类（第 3 行） | 说明 |
|---|---|
| key | 主键列，全表唯一；key 为空的行会被跳过 |
| `server` | 服务端字段 |
| `client` | 客户端字段 |
| `all` | 双端共用字段 |
| `null` | 备注列，便于维护；**不参与系统功能** |

分类约束：

- **A 列第 3 行必须为 `key`**；**全表只能有一列 `key`**。
- `key` 列类型一般为整数或字符串；非空行的 `key` 值须唯一。
- 至少应有一列 `server` / `client` / `all`，否则导入后无业务字段可用。
- `null` 列可有多列（如 `remark`、维护说明），仅供预览与导出，**代码不得读取**。
- `server` 仅下发服务端；`client` 仅下发客户端；`all` 双端均可消费。

示例（与第一节表头一致）：

```text
A 列：taskId  / int64  / key    / 任务 ID
B 列：name    / string / server / 名称
C 列：remark  / string / null   / 中文说明，便于维护
```

---

## 三、Excel 批注

- **第 1 行（字段名行）**单元格可添加 Excel 批注；导入后**保留**，用于补充字段含义、取值范围或与代码的对应关系。
- **数据行（第 5 行起）不支持批注**；若误加，导入/导出行为未定义，策划应把说明写在 `null` 列或第 4 行描述中。
- **表格预览**：表头悬停可见批注内容。
- **导出**：批注会写回 Excel 第 1 行对应单元格。

设计文档中若某字段规则较复杂，应同时在第 1 行批注与第 4 行描述中简要说明，便于预览与导出一致。

---

## 四、支持的数据类型（第 2 行）

第 2 行类型须与数据区实际填写一致，导入时校验失败则整表或该行报错（以 GM 工具行为为准）。

| 类型（第 2 行） | 单元格示例 | 说明 |
|---|---|---|
| `int` / `int32` / `int64` | `1001` | 整数；`int32` 须在 int32 范围内 |
| `float` / `float32` / `float64` / `double` | `1.5` | 浮点数 |
| `bool` | `true` / `false` / `1` / `0` | 布尔值 |
| `string` | 普通文本 | 字符串 |
| `json` | JSON 对象字面量 | 仅 JSON 对象，不支持根级数组 |
| 一维整型数组 | 一维整数数组 | Excel 第 2 行填 int 一维数组类型名；单元格为 JSON 整数列表 |
| 字符串数组 | 字符串数组 | Excel 第 2 行填 string 数组类型名；单元格为 JSON 字符串列表 |
| 二维整型数组 | 二维整数数组 | Excel 第 2 行填 int 二维数组类型名；单元格为 JSON 嵌套整数数组 |
| `sheet` | rewards1001 / rewards | 见下方「sheet 类型说明」 |

> Excel 第 2 行数组类型名示例：一维整型（int / int32 / int64 数组）、字符串数组、二维整型数组；具体字面量以 GM 工具类型枚举为准。

### sheet 类型说明

`sheet` 用于主表引用独立子 Sheet 的配置块，命名与编译规则如下：

- **非空单元格**：值为「列字段名 + 行 key」，例如列字段名为 `rewards`、行 key 为 `1001` 时，子 Sheet 名为 `rewards1001`。
- **空单元格**：编译为空对象；可从旧配置回填，或须上传**默认子表**（Sheet 名 = 列字段名，如 rewards）。
- **新增列约束**：本组新增 sheet 列时，须**至少提供一个子表**（默认子表或任一行对应的「列名+key」子表）。
- **子表表头**：同一 `sheet` 列引用的各子 Sheet，**表头（第 1～4 行）须一致**。
- **嵌套限制**：`sheet` 类型**仅主表可用**；子表须有 `key` 列，且**不能再嵌套 `sheet` 列**。

数组 / JSON 类型在单元格内填写合法 JSON 文本；二维整型数组等与 activity-go 发奖配置对齐时，须在批注或设计文档中注明字段用途。

---

## 五、设计输出要求

活动技术设计涉及 GM 配置表时，须写清：

- 表名 / Sheet 名及与 ActivityKey.xlsx 或配置 key 的对应关系。
- 各列字段名、类型、分类（`key` / `server` / `client` / `all` / `null`）及第 4 行描述含义。
- `key` 列取值规则（是否连续、是否与 activityId / taskId 等对齐）；哪些行可能因 `key` 为空被跳过。
- 各 `server` / `client` / `all` 列被哪一端 logic 或 UI 读取（查询、发奖、展示等）。
- 哪些列为 `null` 仅作维护备注，**代码不得依赖**。
- 需在字段名行批注中说明的特殊格式或枚举取值。
- sheet 列：子 Sheet 命名规则（列名+key / 默认列名）、各子表字段及表头是否与默认子表一致。

---

## 六、禁止写法

- A 列第 3 行分类不是 `key`，或全表存在多列 `key`。
- 将业务必需字段标为 `null`（不参与下发）；或将仅服务端使用的字段标为 `client` / 仅客户端使用的标为 `server`（应使用 `server` / `client` / `all` 正确分流）。
- 表头不足 4 行，或在第 1～4 行之间插入数据行。
- 字段名与代码 / proto 不一致，导致导入 key 与 logic 引用脱节。
- 在数据行依赖 Excel 批注传递业务规则（数据行不支持批注）。
- `key` 列出现重复值（破坏行主键唯一性）；或在数据区误留 `key` 为空的半成品行（会被跳过，易造成漏配）。
- json 类型使用根级数组，应改用一维整型数组等类型。
- 子表使用 `sheet` 类型或缺少 `key` 列。
- 主表新增 sheet 列但未提供任何子表（默认子表或「列名+key」子表）。
- 同一 `sheet` 列下各子 Sheet 表头不一致。

---

## 七、配置案例（example_taskConfig.xlsx）

示例文件路径：`knowledge/frameworks/gm/config/example_taskConfig.xlsx`

含 **1 张主表 + 2 张子表**，覆盖 key / server / all / client / null 分类，以及 bool、二维整型数组、sheet 类型。

### 7.1 主表 taskConfig

```text
行        taskId  name      open   reward           rewards      remark
第 1 行   taskId  name      open   reward           rewards      remark
第 2 行   int64   string    bool   int二维数组        sheet        string
第 3 行   key     server    server all              client       null
第 4 行   任务 ID 任务名称  是否开启 奖励 ID 列表   奖励明细子表 备注
第 5 行   1001    每日登录  true   101,102 二维数组   rewards1001  仅说明
第 6 行   1002    完成对局  true   201,202 二维数组   rewards1002  不进配置
```

字段说明：

| 字段 | 分类 | 类型 | 要点 |
|---|---|---|---|
| `taskId` | `key` | `int64` | A 列主键；`1001` / `1002` 各对应一行任务 |
| `name` | `server` | `string` | 仅服务端可读的任务名称 |
| `open` | `server` | `bool` | 是否开启，单元格填 `true` / `false` |
| reward | all | 二维整型数组 | 双端共用的奖励 ID 二维数组（Excel 单元格填 JSON 二维数组） |
| rewards | client | sheet | 客户端子表引用；子 Sheet 名 = 列名 rewards + 行 key（如 rewards1001） |
| `remark` | `null` | `string` | 策划备注（如「仅说明」「不进配置」），**不参与下发** |

### 7.2 子表 `rewards1001` / `rewards1002`

主表 rewards 列非空时，子 Sheet 名 = 列字段名 + 行 key：

- 任务 `1001` → 子表 **`rewards1001`**
- 任务 `1002` → 子表 **`rewards1002`**

两子表表头一致（同列 `sheet` 引用须保持表头相同）：

| 行 | rewardId | count |
|---|---|---|
| 第 1 行 | `rewardId` | `count` |
| 第 2 行 | `int64` | `int32` |
| 第 3 行 | `key` | `all` |
| 第 4 行 | 奖励 ID | 数量 |

`rewards1001` 数据：

| rewardId | count |
|---|---|
| `101` | `10` |
| `102` | `20` |

`rewards1002` 数据：

| rewardId | count |
|---|---|
| `201` | `20` |
| `202` | `30` |

子表约束（本案例符合）：

- 子表 A 列为 `key`，**不再嵌套 `sheet` 列**。
- 子表字段 `count` 标为 `all`，客户端展示明细时可读取。

### 7.3 案例对照要点

- 主表一行任务 = 一个 key；reward（all）与 rewards（client + sheet）可并存，分别服务双端数组与子表明细。
- `remark`（`null`）仅便于维护，导入后不进配置 JSON。
- 新建活动配置时可复制本文件改 Sheet 名 / 字段名，保留四行表头结构。

---

## 八、参考样例

| 项 | 说明 |
|---|---|
| **完整 Excel 案例** | `knowledge/frameworks/gm/config/example_taskConfig.xlsx`（见第七节） |
| 表头四行 + 数据从第 5 行起 | 见本文「一、表头与数据行结构」 |
| `key` + `server` / `client` / `all` + `null` 混排 | 见本文「二、列分类」示例 |
| 字段名行批注 | 第 1 行单元格批注，预览悬停可见，导出写回 |
| sheet 子表引用 | 主表单元格 rewards1001 对应子 Sheet rewards1001；空单元格编译为空对象或默认子表 rewards |
| 数组 / JSON 单元格 | 合法 JSON 文本（如一维数组、二维数组、json 对象，见第四节类型表） |

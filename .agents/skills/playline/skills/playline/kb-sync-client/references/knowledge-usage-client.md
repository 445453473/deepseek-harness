<!--
@xc.asset id: knowledge-usage-client
@layer: meta
@stage: -
@profile: game-mahjong
@purpose: 客户端 skill 流程使用知识库的边界与清单：哪些步骤读哪些卡、注入还是按需
@consumers: blueprint/land-source client skill、kb-sync 维护
-->

# 客户端 skill 流程 × 知识库使用清单

> 知识库只提供**规范 / 方法 / 流程 / 功能说明 / 编码规范**，不提供代码事实。
> 代码事实（符号归属、基线清单、文件哈希）一律以 `blueprint/runtime/client_baseline_index.json` 与 land-source 快照为准。
> 本清单是**人读的映射**；机器可读源是各 skill `bundle.yaml` 的 `input_files` 与 `lookup_paths`。

## 1. 两种使用方式

| 方式 | 键 | 含义 | 适用 |
| --- | --- | --- | --- |
| **必读** | `input_files` | 逻辑卡路径写在本键，`resolve` 按层链展开成实际文件，Agent 必须 Read | land-source 写码（编码规则） |
| **按题检索** | `lookup_paths` | 同样按层链展开；路径必须存在；写到该题才打开，不整份读 | blueprint 各步、land-source 排障 |

两种方式都只给**列出的卡**；禁止把整个知识库目录、`read_order` 全量、`manifest.json` 当 skill 输入。

## 2. blueprint（`lookup_paths`，按题检索）

> 下表是**使用范围**；`bundle.yaml` 的 `lookup_paths` 是可由 resolver 自动定位的最小集合，其余卡用 `tool-common-knowledge-resolve.py lookup` 按需查。

| 步骤 | 用到的卡 | 用途 |
| --- | --- | --- |
| 0-stage | `fw-client-guide.md`、`step/fw-step-class-map.md`、`step/fw-step-event.md`、`step/fw-step-protocol.md`、`step/fw-step-view.md`、`data/fw-data-model.md`、`config/fw-config-*.md`、`rules/fw-rules-naming.md`、`<baseline>/client-delta.md` | 链路表、事件/协议/字段命名、类落点核对；新 View 读 `fw-step-view.md`「新界面加载登记」 |
| 1-define | `config/fw-config-define.md`、`config/fw-config-sound.md`、`rules/fw-rules-naming.md` | 常量/音效配置落点 |
| 2-game-data | `data/fw-data-model.md`、`rules/fw-rules-coding.md` §三 | 字段形态、可空容器判定 |
| 3-protocol | `step/fw-step-protocol.md`、`rules/fw-rules-new-struct.md` | 协议枚举/结构体落点 |
| 4-fgui | `fgui/fw-fgui-guide.md`、`fgui/fw-fgui-view-*.md` | View 分层、控件命名 |
| 5-cmd | `rules/fw-rules-cmd.md` | Cmd 注册、下行路由 |
| 6-interaction | `rules/fw-rules-view-bind.md`、`rules/fw-rules-coding.md` §3.7、`step/fw-step-event.md`、`fgui/fw-fgui-mah-control.md` | 按钮/事件/赋值边界、监听时序、可调用入口 |
| 7-check | 无 | 只看覆盖度与缺口 |

## 3. land-source（编码规则注入）

| 步骤 | 写入 `input_files` 的卡 | 用途 |
| --- | --- | --- |
| 0-check | 无 | 只校验输入，不写码 |
| 1-define | `rules/fw-rules-coding.md`、`rules/fw-rules-eslint.md`、`rules/fw-rules-naming.md`、`rules/fw-rules-new-enum.md` | 枚举/常量写法、命名、lint |
| 2-game-data | `rules/fw-rules-coding.md`、`rules/fw-rules-eslint.md`、`rules/fw-rules-naming.md`、`rules/fw-rules-new-struct.md` | 字段/结构体、赋值形态 |
| 3-protocol | 无 | `tool-proto-ts.py` 全自动生成，不读卡 |
| 4-cmd | `rules/fw-rules-coding.md`、`rules/fw-rules-eslint.md`、`rules/fw-rules-naming.md`、`rules/fw-rules-cmd.md` | `dealData` 赋值、可空容器、同名方法 |
| 5-interaction | `rules/fw-rules-coding.md`、`rules/fw-rules-eslint.md`、`rules/fw-rules-naming.md`、`rules/fw-rules-view-bind.md`、`fgui/fw-fgui-mah-control.md` | View 赋值、按钮绑定、监听同名、可调用方法 |
| 6-req-regression | `rules/fw-rules-coding.md`、`rules/fw-rules-eslint.md`、`rules/fw-rules-naming.md`、`rules/fw-rules-view-bind.md` | 按原卡把客户端链路走通，修未实现、写错、用错、听错、断路、未清理 |
| 7-check-fix | 按 finding code 查 `rules/fw-rules-coding.md`（`NULL_01` → §3.2、`RU_01/02` → §五、`DUP_*` → §四） | 修码依据 |

知识卡的解析规则：

1. 逻辑卡路径（如 `rules/fw-rules-coding.md`）直接写在 `input_files` 或 `lookup_paths`，不写层目录，不另设知识键。
2. 解析器按 `kb.yaml` 的 `extends` 从基座层往上找，**子层 override 优先**；所以 `fw-rules-eslint` / `fw-rules-naming` 取基座层（`<baseline_game_id>`）版本，`fw-rules-coding` 取 10001 版本。
3. 卡不存在 → `resolve` 报 `PROBLEM`，不许开跑。
4. 只注入列出的卡；Agent 不得顺手读 `read_order` 或整个知识库。

## 4. 其他

| 阶段 | 使用 |
| --- | --- |
| accept-build | 不读知识库；验证以产物与断言为准 |
| kb-sync（按需） | 维护全部卡；不参与 blueprint / land-source 流程闸门 |

## 5. 新增/调整规则时改哪里

| 变更 | 改哪里 |
| --- | --- |
| 新增一条编码规范 | `10001/rules/fw-rules-coding.md` + `10001/capability.yaml` 的 `CAP-RULES-CODING`（已有则只改卡） |
| 某步需要多读一张卡 | 该 skill 的 `references/yaml/bundle.yaml`：必读进 `input_files`，检索进 `lookup_paths` |
| 某个玩法改写规则 | 该层 `<layer>/rules/fw-rules-*.md` + `capability.yaml` 的 `override`；不需要改 land-source bundle |
| 新增知识卡 | 同步 `capability.yaml`，并把基础层 `kb.yaml` 的 `expected_domains` 加 1 |

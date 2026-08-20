<!--
@xc.asset id: tpl-dd-rule-02-client-overview
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: tpl-dd-rule-02-client-overview
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# game-mahjong 客户端详细设计通则

> 与 `rules/server/tpl-dd-rule-01-server-overview.md` 互补：本文件只约束 **客户端**（`--lane client`）产物，为 **客户端独占**（放在 `rules/client/`，文件名亦含 `-client`）。
> 契约事实源仍是 `hld.md` + 已落盘 proto；**逻辑侧**实现细节以 `design_server.md` / `design/server/` 为对照（有则对齐，无则只吃 hld）。
> **当前阶段**：客户端函数级设计**未强制**；`design/client/README.md` 仅预留占位，不阻断逻辑侧 `--lane server`。
> 路径中 `<module>` 为运行期动态占位：`module_dir` = `.xflow/xc/xtemp/<module>/`。
> 文件归属与"谁能改哪个文件"见 `rules/tpl-dd-rule-00-file-ownership.md`（**禁止**在本文件改动任何 `-server` 文件或 `bundle.server.yaml`）。

## 0. 边界

- **做**：UI/模块落点、交互流程、协议收发与本地状态、创房配置展示、规则相关表现；每项标 **来源**（框架已有/项目已有/新增）与 **策略**（①复用 / ②扩展重写 / ③新建）。
- **不做**：改 hld / proto / 逻辑侧 Step·Algorithm；不发明与 hld 冲突的 cmd；**禁止**把逻辑侧类路径 / Step 实现抄进客户端正文。
- 公共约定（消息名、字段、错误码、创房 key）**只消费**概要设计产物，不在客户端 design 重定义。
- **目录预留**：`module_dir/design/client/`（与逻辑 `design/server/` 并列）；启用 `4-design-detail --lane client` 后再写 `M-*.md`。
- 跨端依赖由 `bundle.client.yaml` 的 `input_files` /（若声明）`depends_on` 决定；缺逻辑侧产物时文首注明并以 hld 为准。

## 1. 强制增量清单（与逻辑侧同级要求）

| 清单 | 必须回答 |
| --- | --- |
| 界面/模块落点 | 哪些屏/组件；路径；①复用大厅/牌桌壳 / ②改皮 / ③新建 |
| 协议对接表 | 每个相关 Msg/XYID：发/收、本地更新、与 hld 对齐；来源=契约已有 |
| 本地状态/模型 | 手牌/出牌/操作掩码等：已有 model ① 还是新增字段 ③ |
| 创房/配置 UI | 每个 hld 配置 key：展示控件、默认值、是否只读；父级已有选项① vs 新增③ |
| 交互流程 | 出牌/吃碰杠胡/重连等 mermaid；与 hld §5 时序一致 |
| 表现节点 | 仅规则相关动画/特效；外围 UI 不扩 |

## 2. 与逻辑侧 design 的关系

- `lane=both` 同轮：优先读已生成的 `design_server.md` 对齐字段名与消息，**禁止**抄逻辑侧 Step/类路径进客户端正文。
- `lane=client` 单独跑：允许仅凭 `hld` + proto；缺 `design_server` 须在文首注明，字段以 hld 为准。
- 跨端不一致 → blocked 或显式「以 hld 为准并报差异」，禁止默默改契约。

## 3. 闸门

```bash
py -3 .xflow/xc/tools/design-detail/tool-dd-check-design-md.py \
  --module-dir … --lane client
```

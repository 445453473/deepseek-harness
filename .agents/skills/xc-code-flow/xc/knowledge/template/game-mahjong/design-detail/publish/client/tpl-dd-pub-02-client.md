<!--
@xc.asset id: tpl-dd-pub-02-client
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: tpl-dd-pub-02-client
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# {玩法名} 客户端详细设计

> 契约：`hld.md` + 落盘 proto。对照：`design_server.md`（若有）。
> 每张表标 **来源**（框架已有 / 项目已有 / 契约已有 / 新增）与 **策略**（①复用 / ②扩展 / ③新建）。
> **禁止**改写 hld 消息/字段；禁止把服务端 Step/Algorithm 路径当客户端落点。

## 1. 范围与依赖

| 项 | 内容 |
| --- | --- |
| 玩法key | {playKey} |
| 上游契约 | `hld.md` §3–§5（配置/协议/流程） |
| 对齐服务端 | `design_server.md`（有则对齐命名；无则注明） |
| 客户端框架基线 | `frameworks/client/game-mahjong/` |

## 2. 界面 / 模块落点增量清单（强制）

| 界面/模块 | 职责 | 建议路径 | 来源 | 策略①②③ | 大体方案 |
| --- | --- | --- | --- | --- | --- |
| 牌桌主界面 | 桌面/座位/牌墙 | … | 框架已有 / 新增 | ①/②/③ | … |
| 手牌区 | 展示/选中/出牌 | … | … | … | … |
| 操作面板 | 吃碰杠胡过 | … | … | … | … |
| 创房/规则页 | 选项展示 | … | … | … | … |

## 3. 交互主流程（强制 · mermaid）

> 与 hld §5 打牌时序对齐；含重连补场景（若契约有）。

```mermaid
sequenceDiagram
  autonumber
  participant U as 用户
  participant C as 客户端
  participant S as 对局服
  Note over U,S: 消息名 = hld / proto 全限定名
```

## 4. 协议对接增量清单（强制）

| Msg / XYID | 方向 | 来源 | 策略 | 本地更新 | 对应 UI/Model | SPEC |
| --- | --- | --- | --- | --- | --- | --- |
| `lml_protocol.MsgXxx` | S→C / C→S | 契约已有 | ① | … | … | … |
| 系列/玩法增量 Msg | … | 契约已有 | ①对接 | … | … | … |

**禁止**：客户端私造与 hld 不一致的 cmd 名。

## 5. 本地状态 / Model 增量清单（强制）

| 状态语义 | 字段/结构 | 来源 | 策略①②③ | 落点 | 与服务端字段对齐 |
| --- | --- | --- | --- | --- | --- |
| 手牌 | … | 项目已有 / 新增 | ①/③ | … | hld / design_server |
| 可操作掩码 | … | … | … | … | … |

## 6. 创房 / 配置 UI 增量清单（强制）

| 配置key | hld | 展示控件 | 来源 | 策略①②③ | 默认/校验 | 同步 |
| --- | --- | --- | --- | --- | --- | --- |
| base_score 等 | … | … | 契约已有→控件常① | ①复用壳 / ③新选项 | … | 创房下发 |
| 玩法特色开关 | … | … | 新增 | ③ | … | … |

与逻辑 Config 全表 **key 对齐**（名称一致）；展示层不改契约语义。

## 7. 规则相关表现

| 节点 | 触发消息/事件 | 来源 | 策略 | 备注 |
| --- | --- | --- | --- | --- |
| 胡牌/财神等 | … | … | ①/③ | 不扩外围运营 UI |

## 8. 风险与 blocked

| 项 | 说明 | 建议 |
| --- | --- | --- |
| … | … | … |

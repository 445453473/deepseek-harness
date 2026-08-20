<!--
@xc.asset id: tpl-dd-xspec-02-client
@layer: tpl
@stage: dd
@profile: game-mahjong
@purpose: tpl-dd-xspec-02-client
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 抽取要点：客户端详细设计（game-mahjong）

从 `hld.md` + `spec_*.md` +（若有）`design_server.md` + 交付图抽取（遵守 `rules/client/tpl-dd-rule-02-client-overview.md`）：

1. **界面/模块落点增量清单**：每屏/组件标来源与①复用壳 / ②改皮 / ③新建 + 路径 + 大体方案
2. **交互主流程** mermaid：与 hld §5 消息名一致（含重连若有）
3. **协议对接增量清单**：每个相关 Msg/XYID 的收发、本地更新；来源=契约已有；禁止私造 cmd
4. **本地状态/Model 增量清单**：已有① vs 新增③；与服务端/hld 字段对齐
5. **创房/配置 UI 增量清单**：hld 每个配置 key 的控件与策略；和逻辑 Config 全表 key 同名
6. 规则相关表现节点（不扩外围 UI）
7. 与 `design_server`：只对齐命名/消息，不抄 Step/Algorithm 路径

`lane=client` 且无 `design_server` 时：文首注明「仅 hld」；字段以契约为准。
禁止改写 hld；路径无证据则 blocked 或按 `frameworks/client/.../naming` 推断并注明。

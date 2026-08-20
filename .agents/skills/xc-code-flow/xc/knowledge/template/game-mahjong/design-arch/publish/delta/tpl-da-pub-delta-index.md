<!--
@xc.asset id: tpl-da-pub-delta-index
@layer: tpl
@stage: da
@profile: game-mahjong
@purpose: tpl-da-pub-delta-index
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# {类名} 增量分析（{playKey}）

> 中间件。判定：复用 / 调整 / 新增。协议影响供 Phase B 合并；**本文件不写完整 proto**。

## 1. 对照表

| 需求编号 | 基线项 | 判定 | 说明 | 协议影响 |
| --- | --- | --- | --- | --- |
| `{PREFIX}-001` | `{基线字段或动作}` | 复用 / 调整 / 新增 | {差异} | 无 / 扩展… / 新 XYID… |

## 2. 协议影响汇总（供合并）

| 优先级 | 需求编号 | 建议消息/扩展点 | 方向 | 理由 |
| --- | --- | --- | --- | --- |
| — | — | — | — | 无则空表 |

## 3. 写入 hld 的要点

- 复用：…
- 调整：…
- 新增：…

### 不得丢（闸门）

| SPEC | 落点 | 事实 |
| --- | --- | --- |
| `{PREFIX}-00N` | §5 | {hld 必须出现的词，顿号分隔} |
| `{PREFIX}-00N` | §3.2 | {线上 int 枚举：score_type / kXxx=N；禁标 M-flow} |
| `{PREFIX}-00N` | M-flow | {详设必须出现的词，如 AddNexts} |

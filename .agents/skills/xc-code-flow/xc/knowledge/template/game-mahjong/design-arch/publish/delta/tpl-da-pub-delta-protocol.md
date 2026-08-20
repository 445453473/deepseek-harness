<!--
@xc.asset id: tpl-da-pub-delta-protocol
@layer: tpl
@stage: da
@profile: game-mahjong
@purpose: tpl-da-pub-delta-protocol
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 协议合并结果（{playKey}）

> 可选过程物（与 hld / proto 由**同一** Phase B Agent 写出）。
> **全文**以 `protocol/<series>_protocol.proto` + `protocol/{playKey|_game}_protocol.proto` 为准；本文件仅备查判定表。

## 1. 节点 → 协议判定

| 流程/动作节点 | 判定 | 协议 | 方向 |
| --- | --- | --- | --- |
| {开局/发牌/摸打…} | 复用（①父类） | `lml_protocol.MsgXxx` | {方向} |
| {重连} | 复用（①/②） | `common_protocol.MsgRelinkOnXxx` / 系列扩展 | S→C |
| {基线无 · 系列共享} | 新增（②） | `{series}_protocol.MsgXxx` | {方向} |
| {系列也无} | 新增（③） | `{playKey}_protocol.MsgXxx` | {方向} |

## 2. 专属号段与消息清单

| 项 | 值 |
| --- | --- |
| 落盘（②系列） | `protocol/<series>_protocol.proto` |
| 落盘（③玩法） | `protocol/{playKey|_game}_protocol.proto` |
| FIRST ~ LAST | {起} ~ {止} |

| XYID | 消息 | 方向 | 一句话职责 |
| --- | --- | --- | --- |
| `{n}` | `MsgXxx` | {方向} | {职责} |

## 3. 冲突消解

| 冲突 | 裁定 |
| --- | --- |
| {同义双提} | {保留复用 / 合并为一个新增} |

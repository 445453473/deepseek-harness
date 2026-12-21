# 协议分层事实（fact-protocol）

见对照。

## 1. 对照

- 对照：字牌协议分几层、每层管什么、号段与重连消息在哪。
- 不对照：某个消息字段怎么排、客户端怎么渲染。

## 2. 做法

1. **三层协议**：
   - `zi_frame/protocol/base_protocol.proto`（`package base_protocol`）：开局、手牌、权限、动作、结算等通用字牌协议；`BP_XYID` 号段 `768..851`。
   - `game_paohuzi/common_game/protocol/gm_protocol.proto`（`package gm_protocol`）：洗牌、虚拟分、重连场景；`GMXY_XYID` 号段 `1280..1536`。
   - `games/<game>_server/protocol/<key>_protocol.proto`：本玩法扩展；从 `1536` 起。
2. **方向后缀**：`MsgXxxC` = C→S；`MsgXxxS` = S→C；`BP_*` / `GMXY_*` 是消息号常量。
3. **入口**：`GameLogic::HandleMessage` → `GameContext` / `BaseContext::HandleMessage` → 当前 `Step::HandleMessage`；动作包由 `ActionStep` 统一收。
4. **出口**：`BaseContext::Send*` / `FillMsg*`；重连按 `SendSceneOnRelink*` 组装场景。
5. **重连号段**：`GMXY_RELINK_ON_*`（1450..1469）与 `BaseContext` / `CommGameContext` 的 `SendSceneOnRelink*` 一一对应。
6. **协议唯一事实源是 `.proto`**；C++ 类型与客户端映射都从它派生，禁止另写一份字段清单。

## 3. 符号

| 符号 | 用法 |
| --- | --- |
| `base_protocol` / `BP_XYID` | 框架协议 |
| `gm_protocol` / `GMXY_XYID` | 公共扩展协议 |
| `<key>_protocol` | 玩法协议 |
| `MsgXxxC` / `MsgXxxS` | 方向后缀 |
| `SendSceneOnRelink*` | 重连场景 |

## 4. 反例

1. 在玩法 proto 里重复定义 `MsgPlayC`。
2. 新协议号落进已占用号段。
3. 动作消息绕过 `ActionStep` 自己收。
4. 重连自己拼消息，不复用 `SendSceneOnRelink*`。

## 5. RC-*

一类：`RC-ZIPAI-PROTO-LAYER`。一类：`RC-ZIPAI-PROTO-ID`。

> 协议渲染 / Relink 校验口径见同目录 `ref-protocol-render.yaml`（step_stem / snapshot_stems / required_by_stem）。

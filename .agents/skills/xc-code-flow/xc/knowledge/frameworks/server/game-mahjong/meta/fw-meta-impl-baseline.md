<!--
@xc.asset id: fw-meta-impl-baseline
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: impl baseline
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

# 实现基线（mah_frame + game_simple）

> 服务端代码分层与拷贝约定。工程路径相对 `Logic/mahjong_server/src/`。

## 1. 分层

| 层 | 路径 | 约束 |
| --- | --- | --- |
| 底座 | `mah_frame/` | **禁止修改** |
| 拷贝源 | `game_simple/` | 新玩法从此目录拷贝起步 |
| 本玩法 | `<play_dir>/`（由拷贝改名得到） | 只在本层做玩法增量 |

```
mah_frame          ← 不可改：lml_protocol / BaseConfig / 牌桌状态机 / 摸打碰杠胡
    ↑ 依赖
game_simple        ← 拷贝起点：common_game + simple_server
    ↑ 拷贝后改
<play 目录>        ← 创房规则 / 差异 proto / 玩法逻辑
```

## 2. mah_frame（底座）

- 协议：`mah_frame/protocol/lml_protocol.proto`
- 配置基类：`mah_frame/base/base_config.h`
- 定义：`mah_frame/base/base_define.h`（含 `ActionFlag`）
- 牌桌：状态机、行牌权限、通用结算辅助、Step 基类（`com_basic/*`）

可复用报文见 [`../base/fw-mah-protocol-lml.md`](../base/fw-mah-protocol-lml.md)；
协议分层见 [`../base/fw-mah-protocol.md`](../base/fw-mah-protocol.md)；
类/Step 地图见 [`../base/fw-mah-class-map.md`](../base/fw-mah-class-map.md)。

**写码**：验收以 `code-implement` 短卡为准；`game_gzmj/common_game` 仅为 oracle（抽检），勿当设计/任务必读。

## 3. game_simple（拷贝起点）

| 子目录 | 用途 |
| --- | --- |
| `common_game/` | 公共逻辑、`LoadBoxJsonConfig`、`common_protocol.proto` |
| `simple_server/` | 玩法壳：`ServerConfig` / `GameLogic` / `simple_protocol.proto` |

典型落地步骤：拷贝 `game_simple` → 新目录；**不改** `mah_frame`；在拷贝目录扩展创房、proto 与规则。

创房字段见 [`../base/fw-mah-config.md`](../base/fw-mah-config.md)。

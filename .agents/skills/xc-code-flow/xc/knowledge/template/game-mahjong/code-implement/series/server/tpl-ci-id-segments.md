<!--
@xc.asset id: tpl-ci-id-segments
@layer: tpl
@stage: ci
@profile: game-mahjong
@purpose: tpl-ci-id-segments
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

﻿# ID 段摘要（短卡片）

1. **权威机读**：`template/game-mahjong/code-implement/series/server/id_registry.yaml`（由脚本同步，**禁止手改业务 proto/define「补登记」**）。
2. 番型 / GameStateEx / 流水 / 协议段：**一律以 registry 中该 `series` 行为准**；子游戏每游戏预留段见 registry 注释。
3. **禁止** `game_id×1000`；禁止把其他系列公共段抄成本系列登记段交差。
4. **作者态在 design-arch**（`3-design-arch` Phase B 登记；task/implement 只预检）：

```bash
py -3 .xflow/xc/tools/design-arch/tool-da-ensure-id-registry.py \
  --series <series> --repo-root <code_root> --apply
```

5. 闸门：`check_gates` → **G4_ID_REGISTRY**（缺登记 / 残留「段位待登记」→ 回 design-arch 补登，禁止手改生成物注释）。

<!--
@xc.asset id: fw-mah-frame-readonly-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: frame readonly short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

﻿# frame-readonly-short — Frame 只读

1. 默认禁止修改 `src/mah_frame/**`（须用户本轮明确授权）。
2. 玩法差异优先 `<game>_server` 子类；少改系列 `common_game`。
3. Step 不直接发包；Algorithm/Fan 无副作用。

<!--
@xc.asset id: fw-mah-naming-layer-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: naming layer short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

﻿# naming-layer-short — 命名与分层

1. 继承不跳层：`mah_frame` → 系列 `common_game` → `<game>_server`。
2. 文件/类命名跟系列既有约定；新 ID 查 Pack `tpl-ci-id-segments.md`。
3. Task Card 的 `forbidden` 至少包含 `src/mah_frame/**`（除非用户授权）。

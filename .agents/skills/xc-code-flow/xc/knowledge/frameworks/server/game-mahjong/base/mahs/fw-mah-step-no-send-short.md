<!--
@xc.asset id: fw-mah-step-no-send-short
@layer: fw
@stage: -
@profile: game-mahjong
@purpose: step no send short
@consumers: design-arch-skill, design-detail-skill, task-skill, code-implement-skill
-->

﻿# step-no-send-short — Step 不发包

1. Step `Execute`：改数据 + 调 `GetContext()->SendXxx()`。
2. 禁止在 Step 内直接构造 proto / 调 `SendMessage`。
3. Context 只负责「怎么填/发」，不负责「该不该发」。

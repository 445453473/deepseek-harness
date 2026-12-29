---
name: freeze-contract-scaffold-skill
description: 执行双端骨架脚本并返回结果。用于 contract 第 2 步、创建双端骨架。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


> `<profile>` 取 `req/xc_spce_info.json` 的 `project_profile`；须与 `run/change.yaml` 的 `project_profile` 一致，缺失或不一致即停。读取 `packs/<profile>/stage-yaml/<本skill目录名>/scaffold.yaml`。


# contract-scaffold-skill

执行脚本，返回结果。

客户端脚手架读取 `run/change.yaml` 的 `project_info.baseline_game_id`（缺失/空 → `10001`），源模板取：

- `assets/<template_id>` + `<template_id>.meta`
- `fgui_game/fgui_game_<template_id>`

对应资源不存在时各自降级到 `10001`；目标始终落 `assets/<client_res_id>` / `fgui_game/fgui_game_<client_res_id>`（`client_res_id` 取 `run/change.yaml game_info.client_res_id`；play_mode 变体与 `game_id` 不同，不得新建 `assets/<game_id>`）。`code_root` 优先取 `run/change.yaml project_info.client_code_root`。客户端类名 token 取 `play_key`（缺省才 PascalCase(`game_key`)）；服务端脚手架仍用 `logic_series` / `logic_game`，不跟 `play_key`。

```bash
py -3 <技能包根>/skills/freeze-contract/freeze-contract-scaffold-skill/scripts/tool-da-scaffold-server.py
py -3 <技能包根>/skills/freeze-contract/freeze-contract-scaffold-skill/scripts/tool-da-scaffold-client.py
```

完成后在 `/playline` 中调用 `tool-common-flow-log.py emit`：`stage=contract`、`lane=shared`、`skill=freeze-contract-scaffold-skill`，填写结论与逐项证据路径。

---
name: poco-script-gen-skill
description: >
  分析客户端 UI 代码提取按钮名和操作映射，生成配置驱动的 poco 打牌脚本到
  run/test-verify-run/ 下。用于换三张/定缺 UI 改为动态生成后，
  自动适配新按钮名，不依赖写死。test-verify-skill 可通过 --auto-script
  参数调用生成的脚本。触发：poco-gen / 生成打牌脚本 / poco 脚本生成。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# Poco Script Gen Skill

## Overview

当换三张/定缺等阶段 UI 从 FairyGUI 预制组件改为运行时动态生成后，
`MahjongPocoAgent.ts` 中写死的按钮名（如 `KW_BTN_HSZ`、`KW_BTN_Wan` 等）
可能找不到节点，导致自动打牌卡住。

本 skill 通过分析客户端 UI 代码，提取实际按钮名和操作映射，生成：
- `poco_config.json`：按钮名映射配置
- `auto_play_generated.py`：配置驱动的自动打牌脚本

`MahjongPocoAgent.ts` 增加了 `setPocoConfig` RPC 方法，运行时从配置读取按钮名，
配置缺失时回退到默认值（向后兼容）。

## When to Use

- `poco-gen`：分析 UI 代码并生成脚本
- `生成打牌脚本`：生成 poco 自动打牌脚本
- `poco 脚本生成`：同上
- UI 代码改了之后需要重新生成

## Input / Output

| 输入 | 路径 |
|------|------|
| 客户端 UI 代码 | `xcodeDev/game/client/assets/{玩法包}/` |
| Poco 代理 | `assets/Poco/MahjongPocoAgent.ts` |
| 配置模板 | `references/config-template.json` |

| 输出 | 路径 |
|------|------|
| 配置文件 | `run/test-verify-run/poco_config.json` |
| 生成脚本 | `run/test-verify-run/auto_play_generated.py` |

## Workflow

```
poco-script-gen-skill [--game-id 10000] [--client-dir <dir>]
```

### Step 1 — 分析 UI 代码

脚本生成器 `gen_poco_script.py` 扫描玩法包 TS 文件：
- 换三张：从 `huanStart` / `onBtnHsz` 提取 `KW_BTN_HSZ` 引用
- 定缺：从 `dingQueStart` / `onBtnWan/Tiao/Tong` 提取按钮名
- 手牌区：从手牌操作提取 `KW_HandMah_*` 容器名
- 操作按钮：提取 `KW_BTN_Hu/Guo/Peng/Gang/Chi`

### Step 2 — 生成配置文件

按 `config-template.json` 结构生成 `poco_config.json`。

### Step 3 — 生成 Python 脚本

基于 `auto_play_once.py` 逻辑生成 `auto_play_generated.py`，
在游戏端连接后先调 `setPocoConfig` 注入配置，再走正常打牌流程。

### Step 4 — 验证配置

打印提取到的按钮名映射，人工确认后可用。

## Notes / Constraints

1. 生成的脚本复用 `poco_bridge.py` 公共逻辑，只增加配置注入步骤。
2. `MahjongPocoAgent.ts` 的 `setConfig` 方法接收部分配置，缺失项用默认值兜底。
3. 配置按 `game_id` 区分，不同玩法包独立生成。
4. 如果静态分析提取不到（动态拼接按钮名），需人工补充配置。

## 资源

| 路径 | 用途 |
|------|------|
| `references/config-template.json` | 配置文件模板 |
| `scripts/poco/gen_poco_script.py` | 脚本生成器 |
| `scripts/poco/poco_bridge.py` | Python RPC 公共逻辑 |
| `assets/Poco/MahjongPocoAgent.ts` | TS 端纯 UI 代理（已增加配置读取） |
| `assets/Poco/Poco.ts` | RPC 服务入口（已注册 setPocoConfig） |

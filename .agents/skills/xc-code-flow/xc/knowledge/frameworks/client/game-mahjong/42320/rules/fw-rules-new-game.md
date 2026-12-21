<!--
@xc.asset id: fw-rules-new-game
@layer: fw
@stage: 2-arch,3-design,4-code
@profile: game-mahjong
@variant: hzmj
@canonical: true
@base: ../../10001/rules/fw-rules-new-game.md
@delta: override
@source: assets/42320/**, fgui_game/fgui_game_42320/**, doc/xc_spce_info.json
@purpose: 杭州麻将新增变体/新玩法/新客户端模板的接入清单与落点
@consumers: client 2-arch/3-design/4-code
-->

# 新增变体 / 新玩法（杭州麻将 42320）

> 先判断是「服务端新 game_id 复用 42320 客户端」还是「新建一套客户端模板」。
> 当前 42320 客户端不感知 42331/42332 等变体；变体差异由服务端字段驱动。

## 1. 适用范围

- 新增一个复用 42320 资源的服务端玩法 / 变体。
- 复制 42320 新建独立客户端模板（如另一个 gameId）。
- 排查「新变体资源不对」「GameID / bundle 错位」「类名前缀不对」。

## 2. 两种接入方式

| 方式 | 适用 | 客户端改动 |
|---|---|---|
| A. 复用 42320 | 服务端新 `game_id`（如 42332 萧山），客户端资源仍 `client_res_id=42320` | 通常不改代码；差异走服务端字段 / 规则 |
| B. 复制新模板 | 需要独立资源 / 独立类名 / 独立协议系列 | 复制 `assets/42320` + `fgui_game_42320`，改身份、类名、包、协议 |

## 3. 方式 A：复用 42320

1. 确认 `project_info.baseline_game_id = "42320"`、`game_info.client_res_id = "42320"`。
2. 确认服务端下发字段能覆盖差异（如 `banker_level`、`extra_score.type`、房规开关）。
3. 客户端只做通用展示；不新增 `42331/42332` 分支、不新增 `Xsmj*` 类。
4. 若差异需要新 UI / 新交互，先在 42320 里加通用能力，再由服务端开关驱动。
5. 验证：变体房间进入、发牌、行牌、结算、重连。

> 当前 `xc_spce_info.json` 的 `game_id` 可以是 42332（萧山），但客户端仍走 42320 模板；不要用 `game_id` 覆盖 `GameID`。

## 4. 方式 B：复制新模板

### 4.1 复制

- `assets/42320/` → `assets/<newId>/`
- `fgui_game/fgui_game_42320/` → `fgui_game/fgui_game_<newId>/`
- 保留 `base_mahjong/` 目录（copy-in 基座）。

### 4.2 必改项

| 项 | 位置 | 说明 |
|---|---|---|
| `GameID` | `script/config/HangzhouMahjongGameDefine.ts` | 新 gameId |
| `ResBundle` | 同上 | 新 gameId 字符串 |
| `PlayKey` | 同上 | 新玩法 key（PascalCase） |
| 模块名 | `script/Game42320.ts` 的 `@gf.module({name})` | `Game<PlayKey>` |
| 入口类 / 全局 | 同上 | `<PlayKey>View` / `window.Game<newId>` |
| 类名前缀 | controller/data/view/cmd | `HangzhouMahjong*` → `<PlayKey>*` |
| FGUI 包名 | `HangzhouMahjongViewPackage` + 各 `package.xml` | `hangzhoumahjong_mah_*` → `<newkey>_mah_*` |
| 包 ID | FGUI 工程 | 重新分配，避免与 42320 包 ID 重复 |
| 协议系列 | `script/protocol/hzmj_protocol.ts` | 新系列 proto / `HZMJ_XYID` 替换 |
| 音效路径 | `HangzhouMahjongGameSoundConfig` | 新 bundle / 资源 |
| Android/iOS 配置 | `settings/` / `project.config.json` | 新 bundle 名 |
| 目录 meta | `assets/42320.meta` | 同步新目录 meta |

### 4.3 不改项

- 共享 `mahModule` / `gameBaseModule` / `common_game` / `kiwi`。
- 公共结算壳 `box_room_mah_result_new`。
- 2D 共享包 `game_mah`（除非确实需要新牌桌）。

## 5. 落点与步骤

1. 先确认服务端 `game_id`、`client_res_id`、房规字段。
2. 选方式 A / B；方式 B 再复制资源。
3. 改身份常量 / 模块名 / 类名前缀 / 包名 / 协议系列。
4. 发布 FGUI，确认新包名 / 包 ID / 声明。
5. 跑通：进入房间 → 背景 / 底分 → 发牌 → 行牌 → 胡牌 → 结算 → 重连 / 回放。

## 6. 真相源

- `assets/42320/script/Game42320.ts`
- `assets/42320/script/config/HangzhouMahjongGameDefine.ts`
- `fgui_game/fgui_game_42320/Game42320.fairy`
- `doc/xc_spce_info.json`
- `assets/10001/`、`assets/10002/`、`assets/42324/`（独立模板参考）

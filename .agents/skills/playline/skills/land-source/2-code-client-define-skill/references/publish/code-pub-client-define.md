<!--
@xc.asset id: code-pub-client-define
@layer: tpl
@stage: code
@profile: game-mahjong
@purpose: 从 M-client-define.md 生成 {PlayKey}GameDefine.ts
@consumers: code-skill, code-client-define-skill
-->

# {PlayKey}GameDefine.ts 代码生成

> 输入：`blueprint/client/M-client-define.md`
> 落点：`assets/{client_res_id}/script/config/{PlayKey}GameDefine.ts`
> `client_res_id` 取 `run/change.yaml game_info.client_res_id`（客户端 bundle=ResBundle），禁止用服务端 `game_id`。
> 规则：`fw-rules-new-enum.md`（枚举落点）、`fw-config-define.md`（结构约束）

## 1. 文件头

```typescript
/**
 * {PlayKey}GameDefine.ts
 * 客户端玩法常量 / 枚举 / 番型映射 / 事件定义
 */
```

## 2. 玩法常量

从 `M-client-define.md` §1 逐行提取，生成：

```typescript
export const GameID = {值};
export const ResBundle = "{值}";
export const PlayKey = "{值}";
```

### 2.1 共享包守卫常量

如果设计文本在 Cmd/View 中使用 `Is<Game>Game` 形式的共享包守卫，必须在 Define 中生成同名常量；禁止在 Cmd/View 内联 `GameID === <id>`：

```typescript
/** 本玩法 game_id（共享包内判定用） */
const {PLAY_KEY_UPPER}_GAME_ID = {GameID 值};
/** 是否本玩法包（共享包被基座复用时按 GameID 判定） */
export const Is<Game>Game = GameID === {PLAY_KEY_UPPER}_GAME_ID;
```

- 常量名以设计文本实际使用的 `Is...` 为准；不得在业务文件里重复定义。
- 守卫只用于共享包分支，不得改变基座 `<baseline_game_id>` 的默认行为。

## 3. 游戏状态枚举 `{PlayKey}MahGameState`

从 `M-client-define.md` §2 枚举表逐行提取，按表中数值生成 enum。③新建项按注释标注来源。

```typescript
export enum {PlayKey}MahGameState {
  NONE = 1,
  START = 2,
  // … 按表逐行
  // HUAN_ZHANG = 8,  // ③新建，换张阶段
  // DING_QUE = 9,    // ③新建，定缺阶段
  // …
}
```

## 4. 番型映射 `HuFanId2String`

从 `M-client-define.md` §3 逐行提取，生成 `Record<number, string>`：

```typescript
export const HuFanId2String: Record<number, string> = {
  {fanId}: "{番型名称}",
  // …
};
```

## 5. 事件枚举 `{PlayKey}GameEvent`

从 `M-client-define.md` §4 逐行提取，仅 ② 系列。成员名 `{PlayKey}{语义}`，值 `"{PlayKey}{语义}"`。

```typescript
export enum {PlayKey}GameEvent {
  {PlayKey}GameConfig = "{PlayKey}GameConfig",
  // …
}
```

**符号写法（强制）**：文件 `{PlayKey}GameDefine.ts` 不导出名为 `{PlayKey}GameDefine` 的类/枚举/常量。change set / action plan 的目标必须是 `{PlayKey}GameEvent.{成员}`（事件）、`{PlayKey}MahGameState.{成员}`（状态）、`HuFanId2String.{fanId}`（番型）或 `GameID`/`ResBundle`/`PlayKey`（常量）；禁止 `{PlayKey}GameDefine.{符号}`。写了后者，`tool-client-action.py change-check` 会报 `change_symbol_missing`。

## 6. 方位映射：contract 的 `client.framework.symbols.game_required`

①复用框架标准，**必须生成** contract 声明的 `game_required` 常量。从 `manifest.contract.client.framework.symbols.game_required` 读取常量名，复制模板 `assets/<template_id>/script/config/XxxGameDefine.ts` 中同名常量全文（含 2/3/4 人全部分支），禁止改动节点名。`<template_id>` 取 `manifest.contract.client.knowledge.default_template_id`，缺失时按 `project_info.baseline_game_id` 回退。

## 禁令

- **禁止漏掉 contract 的 `client.framework.symbols.game_required`**：game-mahjong profile 下必须包含该框架常量；其他 profile 以该 profile 的 contract 为准
- 枚举值严格按 `M-client-define.md` 表中的数值，禁止自算
- 禁止添加 ① 框架事件到 `{PlayKey}GameEvent`
- 禁止私造番型 ID 或番型名称
- 禁止修改该常量内的 `desk_light_*` 节点名
- 无 TBD / ??? / 待补充 / 待确认（TypeScript 可选属性 `?` 合法）

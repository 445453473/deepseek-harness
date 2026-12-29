<!--
@xc.asset id: code-pub-client-gameData
@layer: tpl
@stage: code
@profile: game-mahjong
@purpose: 从 M-client-game-data.md 生成 {PlayKey}GameData.ts
@consumers: code-skill, code-client-game-data-skill
-->

# {PlayKey}GameData.ts 代码生成

> 输入：`blueprint/client/M-client-game-data.md`
> 落点：`assets/{client_res_id}/script/data/{PlayKey}GameData.ts`
> `client_res_id` 取 `run/change.yaml game_info.client_res_id`（客户端 bundle=ResBundle），禁止用服务端 `game_id`。
> 规则：`fw-rules-new-struct.md`（结构约束）、`fw-data-model.md`（BaseMahGameData 字段全表）

## 1. 文件头 + import

```typescript
import { BaseMahGameData } from "../../base_mahjong/data/BaseMahGameData";
import { {PlayKey}GameEvent } from "../config/{PlayKey}GameDefine";
```

## 2. 类声明

从 `M-client-game-data.md` §1 提取类名和父类：

```typescript
export class {PlayKey}GameData extends BaseMahGameData {
```

## 3. 新增字段

从 `M-client-game-data.md` §2 逐行提取，类型按表中 TypeScript 类型（`number`/`number[]`/`boolean`/`I*` 接口）。注释标注来源。

```typescript
  /** 缺门花色，下标=座位；0=万/1=筒/2=条；未定缺=-1 */
  public queMenColor: number[] = [];
  // …
```

## 4. 重写方法

从 `M-client-game-data.md` §3 逐行提取：只有 `策略=②重写` 的已有基类方法写 `override`；`策略=③新增` 只写新方法，**不得**写 `override`。方法体按设计文档描述实现。

```typescript
  override calcCanTingInfo(): void {
    super.calcCanTingInfo();
    // ② 重写：缺一门检查
  }

  // ③ 新增：无 override
  calcNewRule(): void {
    // ...
  }
```

## 5. 辅助接口

从 `M-client-game-data.md` §4 逐行提取，每个 interface 独立定义，字段按表中类型。

```typescript
export interface I{PlayKey}GameConfig {
  baseScore: number;
  maxMult: number;
  roundCount: number;
  // …
}
```

## 禁令

- 禁止重复定义 `BaseMahGameData` 已有字段
- 禁止修改父类方法签名
- 禁止私造字段名或类型
- 无 TBD / ??? / 待补充 / 待确认（TypeScript 可选属性 `?` 合法）

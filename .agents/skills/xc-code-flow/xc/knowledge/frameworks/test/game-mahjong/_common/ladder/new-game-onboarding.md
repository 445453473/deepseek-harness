# 新游戏接入：正确逻辑（KB 优先）

> **目标态**：已有**同名同功能**可跑卡 → `exact` 直接引用；**否则一律 `new`（派生）**；近邻只作 `based_on` 种子；**仅全绿后** promote 回写 KB。
> **适用范围**：全部用例类型（FAN / OP / 后续插件）。
> 配套：[`req-coverage.md`](req-coverage.md)；回写 → `7-test-kb-evolve-skill` / `promote-writeback.md`。

## 身份（硬）

判定单位只有一对：

| 概念 | 是什么 |
| --- | --- |
| **名** | 用例维度冒号前；无维度时用番型名 / 动作名 |
| **功能项** | 冒号后规则句；无维度时用验什么规则句 |

**`名：功能项` 相同 = 同一句功能。功能项不同 = 不一样（即便同名）。**

不算功能项差（仍可 `exact`）：来源措辞、手牌张序、验什么没变的牌面重排、`2-common` 测试取值 alone、出稿规则改过/禁打。

## 一句话

```text
需求挂阶 → 按「名 + 功能项」查库（全类型）
  ├─ 有同名同功能卡 → exact → 覆盖=基座/复用 → base-cases → 程序复制验证
  └─ 否则（无卡 / 仅同名不同功能 / 仅异名近邻）→ new → 覆盖=派生 → derived-cases
       └─ 近邻或同名旧卡可 based_on 作种子；匹配仍是 new，不是「改写旧句」
```

**禁止**：同名不同功能复用旧卡差分冒充同一句。
**禁止**：异名近邻当 exact。
**禁止**：有同名同功能卡仍再开派生 POS。
**禁止**：未绿先落未验证 KB 卡凑 `exact`。
**禁止**：用结算分差、倍数、牌面张序、自回合无「过」当新功能另开卡。

**只认 `exact`|`new`**：表上若仍写 `adapt`/`-Mnn`/`按本游戏改写` → 闸门硬红，迁成 exact 或 new。

## 总览

```text
0. 身份    game_id / baseline / test-config / sources 锁
1. 范围    各类型设计枚举/能力单 → 3-req 挂阶去向
2. 选卡    名+功能项 × 本游库优先 → 基座库；kb_match ∈ {exact, new}
3. 用例表  exact → base-cases；new → derived-cases（可 based_on）
4. 设计    仅 new 写必须看见/改什么；exact 不重写场景故事
5. 验证    exact 复制 KB；new 自写（可基于种子）后再跑
6. 回写    全绿后 promote：confirm 有卡；add 仅新句进本游戏库
7. 下局    同名同功能 → exact 本库；功能不同 → 仍是另一句 new/add
```

## 1. 识别判定流程（唯一顺序）

```text
① 抽出「名」「功能项」
② 全库按「名 + 功能项」查卡（本游 → 基座链 → 链外；本游有同句只认本游）
③ 定匹配（二选一）
   ├─ 找到同名同功能卡 → exact
   └─ 否则 → new
       · 同名但功能不同 → new（可 based_on 那张同名卡）
       · 异名近邻 / 同家族组合近 → new（可 based_on 近邻）
       · 完全无卡 → new
④ 定覆盖
   exact → 基座或复用
   new   → 派生
⑤ 定落表
   exact → base-cases.md（kb_ref=该卡；改什么=—）
   new   → derived-cases.md（挂启用阶；kb_ref 通常 —；基于用例可填种子）
⑥ 需求状态（正交）
   要测 → in；明确不做 → waived（禁止「没卡」当 waived）；无阶 → unstaged
```

### 选卡表

| 库里情况 | kb_match | 覆盖 | 4-case | 验证 |
| --- | --- | --- | --- | --- |
| 本游或基座链有**同名同功能** | `exact` | 基座/复用 | base + `kb_ref` | 程序复制 |
| 链外他游有**同名同功能** | `exact` | 复用 | base（来源=复用） | 同上 |
| 同名但功能不同 | `new` | 派生 | derived；`based_on` 可指同名旧卡 | 自写 → `add` |
| 仅异名近邻 / 组合近邻 | `new` | 派生 | derived；`based_on` 可指近邻 | 自写 → `add` |
| 任何库都无可用句 | `new` | 派生 | derived；依据写无可用卡 | 自写 → `add` |

**本游库优先**：同名同功能本游与基座都有 → 只 exact 本游卡。

## 2. 3-req

| 列 | 正确 |
| --- | --- |
| 阶段ID | 按设计枚举 / 能力挂启用阶 |
| 组合匹配 | `fan-match --apply`；机械建议须服从「同名同功能才 exact，否则 new」；异名近邻 → `new` 并写来源理由 |
| 覆盖 | exact → 基座/复用；new → 派生 |
| waived | 仅本游明确不做；禁止「库里暂时没卡」 |

FAN：枚举 N 项且库有 N 张**同名同功能**卡 → N 行 exact，派生=0。功能不同的项进派生/new。
OP：能 exact 的不进派生；本游独有功能 → new 一次。

## 3. 4-case

| 来源 | 文件 | 何时 |
| --- | --- | --- |
| 基座 / 复用 | `base-cases.md` | 库存回归 + 本局 `exact` |
| 派生 | `derived-cases.md` | **仅** `new` |

- 派生锚点 `new`：已确认无同名同功能。
- 有同名同功能 → 改 `exact`，覆盖回基座/复用，删对应派生 POS。
- `based_on` **只服务 new**（种子）；exact 不锁基于阶实跑。
- 禁止派生表挂 `exact`；只认 exact|new。

## 4. 设计 / 验证

| 匹配 | 设计 | 造数 | 验证 |
| --- | --- | --- | --- |
| exact | 不写业务「改什么」 | 脚本复制 KB | fixtures → run |
| new | 必须看见 / 改什么写全；可声明 based_on | xtemp 自写（不先落 KB） | 全绿后 `add` |

## 5. promote

| kind | 何时 |
| --- | --- |
| `confirm` | 跑的就是库卡且正文一致 |
| `add` | 新句（`new` 全绿）进本游戏库 |
| `fix` | 修本模块基座卡错误（少用） |
| `pending` | 说不清功能项 |

## 6. 检查清单

1. `sources` 锁齐。
2. 3-req：先按名+功能项选卡，再填覆盖；`fan-match` 与「同名同功能」冲突时改 `new`。
3. 4-case：派生行数 ≈ 真正 new 数。
4. 验证：exact 复制；new 自写。
5. 全绿 promote；`kb --check`。
6. 下局：同名同功能优先 exact 本库。

## 7. 反模式

| 错 | 对 |
| --- | --- |
| 同名不同功能 | **new** + 派生；可 based_on 同名旧卡 |
| 异名近邻 | **new** + based_on 近邻 |
| 同家族组合有差 | 无同名同功能 → **new** |
| 没卡 → waived | in + 派生/new |
| 有同名同功能仍派生 | exact + base |
| 挂阶一律派生 | 有同名同功能 ⇒ exact |

## 已对齐（须同步改的实现）

1. `req-coverage.md`：与本文同一判定。
2. `fan_composition.suggest`：只建议 `exact`|`new`；有组合差或异名 → `new`；`kb_ref` 仅 exact。
3. `case_scaffold`：只产 exact|new；功能差需求进派生 new。
4. 设计面 `rules.md`：匹配分流仅 exact|new。
5. 表上若仍有 `adapt`/`-Mnn`：立即迁 exact 或 new，否则 `case_ready` 硬红。

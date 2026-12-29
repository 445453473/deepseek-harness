---
name: 3-test-data-skill
description: 按匹配分流与造数序出稿或渲染 scenario/settlement 与 limits。exact 复制知识库；new 自写/基于种子。触发：造数、draft、limits。
user-invocable: false
---

> DSH：本技能由大步骤内部调用，不出现在斜杠菜单。技能包根是含 `scripts` 与 `SKILL.md` 的 `playline` 真实目录。本文件若从 `.dshhome/skills/` 联接加载，先解析真实路径再向上查找；禁止把 `.dshhome` 或 `.dshhome/skills` 当成技能包根。
> 实施目录是当前会话工作区。身份文件路径是当前会话工作区的 `run/change.yaml`。`packs/`、`req/`、`run/`、`xcodeDev/`、日志都写在工作区，禁止写进技能包或 harness 的 `packages/`。
> 脚本：`py -3 <技能包根>/scripts/...`。执行时 cwd 保持会话工作区，不要 cd 进技能包。


# 3-test-data-skill

**匹配分流** → `blueprint/test/test-design-skill/references/rules.md`「匹配分流」
**造数序 / data_ready** → `../test-gamelogic-rule-skill/references/rules.md`「造数序」
前置：`data --draft` / limits **不依赖** env；**run** 前才要 env + so-prep。

## 步骤与完成条件

1. **先选卡**，再按匹配出稿（下表）→ scenario 齐；启用结算则 settlement 绑定非空。绑定为空时，用 `3-req/upstream.md` 的 `fan_id` 按本阶来源或名称补上，已有编号不改。
2. limits → `data_ready` 可过。
3. 跟 `check` → `schedule.wave_pool` 中 `kind=execute` 且缺 scenario 的线头（或 `[execute] data`）；已 `fixture_ready` 则勿再排 draft。

选卡认名和功能项（`../7-test-kb-evolve-skill/references/policies/promote-writeback.md`「名和功能」）。名 = 用例维度冒号前（没有这格时用番型名或动作）。功能项 = 冒号后。

| 库里的卡 | 出稿 |
| --- | --- |
| 名和功能项都相同 | `kb_ref` 指这张，`exact`，程序复制 |
| 只同名，本游戏库已有 `原名：功能项` | `kb_ref` 改指这张，`exact`。不再从通用基座重造 |
| 只同名，本游戏库还没有这句功能 | `new`（可 `based_on` 同名旧卡）。通用基座卡不动。全绿后 promote `add` |
| 只改来源措辞、手牌张序，或验什么没变的牌面重排 | 仍算同功能，走上一行的 exact |

| 匹配 | 脚本 | Agent |
| --- | --- | --- |
| **exact** | 程序复制选中的 KB `*/data` → scenario；settlement 从 KB 样板出稿并按本游 `能力 settlement 计分能力` 改写 point/净分 | 核对名和功能项、绑定/ID 与 limits |
| **new** | CLI 可从 based_on 占位；无卡时 Agent 自写 | run 自写 scenario[/settlement]；**全绿后** promote `add`（`原名：功能项`）。禁止指定前先落未验证 KB |

```bash
py -3 <技能包根>/scripts/xc-test/cli.py data --module <module> --case <case_id> --draft|--render
py -3 <技能包根>/scripts/xc-test/cli.py limits --module <module> --case <case_id> --results <json>
```

FAN 写卡 → `_common/fan/rules/case-authoring.md`；清库重生 → `fan-regen-skill`。

## Agent 适配核对（overlay / new，目标游戏ID 类）

出稿或修红时逐项过；漏一项就会 live fail 或 `data_ready` 卡死：

1. **座位序**：peng/kong后下一摸是下家，不是抢权座位；dealer弃牌后下一摸是dealer下家。缺中间draw-discard要补全再 `--render`。
2. **TailFlip 连kong**：第二次 `replace` 必须含第一次未选候选 + refill；勿把已拿走的 take 再写成候选。对齐本游 live 过的 KB 多kong卡（如 样例卡号）。
3. **`能力 kong 余牌能力=摸牌计数键`**：基座「余 0 / 余 2」流局卡要改成「摸后余 > 摸牌计数键 可kong，补后 ≤ 阈值荒庄」（例：余 22 → kong后余 20）。
4. **OP `new` 无 kb_ref**：先按名和功能项找本游戏库的卡。对上了就把 `kb_ref` 指过去，按 exact 出稿。没有这句功能时，`data --draft` 会抄 based_on 场景，按本阶功能项改写。通用基座卡不动。
5. **操作未出现（HOLD / 未选候选 / 不可声明的操作）**：正常流程跑完，`settlement.json` 的 `traceRounds` 该步无对应操作即通过。不写 `result=fail`，不尝试打出未选张或被禁牌。
6. **limits**：每次 `--render` / 改 index 后重跑 `limits`；否则 `limits-check 过期`。`source=base/reuse`（知识库来源）用例不适用 limits：CLI 返回 `skipped`/exit 0，`data_ready` 由 data-schema + 锁放行。
7. **fixtures**：`--no-check` 生成后，本阶 status 的 `fixture_ready` 会就地刷新；仍建议失败时再 `check` 看 `next:`。
8. **clean-loop exact KB**：strip 后只把名和功能项都与 fan-match 一致的 overlay 卡（`data/`+`settlement/`）拷回 → `kb --write` → `sources`，再 draft。功能项不同的卡留在本游戏库，不覆盖通用基座。缺卡时 `fan_kb_required` / catalog 会红。
9. **`draft --fill-defaults`**：Agent 规格已齐时不要盲跑；有占位才填。元信息与 4-case 不一致时工具只补元信息表，不冲正文。
10. **OP new 上游链**：`based_on` 无 kb_ref 须等上游 `run` passed 后再 render/limits/fixtures；按 `requires` 链解锁（PENG→MING/BU/GUO→AN→LIAN/HOLD），不是 order 位次挡旁路。
11. **出稿退出码**：只有「settlement 已按本游…改写」「番型ID 按本游番表…改为」「已按本阶改什么重写」时退出码 0。缺 KB settlement 样板时写占位并回报「无胡法数据行」（exit 1，不中断批处理），手填 settlement 后再 `check`。退出码 2 是 scenario 已在（显式单 case）；批 `--draft --stage` 会跳过已有 scenario 继续补缺。「须改 new」仍是失败。
12. **番型ID**：绑定必须是本游番表里「番型名」的枚举。基于用例带进来的别的番编号，出稿会按番型名改掉，再 `--render`。对不上名字就不动。
13. **改什么**：本游戏库已有这句功能项时，出稿复制那张卡，不再按 based_on 重写。还没有时，差分必须出现在 Action 步骤里。步骤与基于用例逐字相同，且功能项还没成立，就按本阶功能项重写。功能项已经写在这些步骤里，可以保留。
14. **limits**：条目来自用例 index，或番型知识库卡 `## 限制`（按 `；` 在括号外切开）。证据引用终局或 Action。不要求正文里出现「Action步骤」这四个字。

## 硬边界

- scenario 不写机读类型插件ID/`期望结算`；不手改 exact 冒充 copy。
- 有 kb_ref 不锁 based_on run；无 kb_ref 遗留链才等上游 passed。
- 禁止脚本自动接受 delta / 自动补轮。

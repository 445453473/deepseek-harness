# FAN 写卡业务知识（牌面 / 开关 / 结算）

> 领域规则：写对 `scenario.md` / `settlement.md` 与 KB `fan/data`。
> **流程**（清理后重生、闸、CLI 序）不在此文 → 验证面 `fan-regen-skill`。
> **KB 读序 / 一事一地**：`_common/README.md` 学习脊柱；回写 → `promote-writeback.md`；选招 → `core.pipeline.repair`（勿另写方法序）。
> 配套：[`scope.md`](scope.md)、[`data-schema.md`](data-schema.md)、[`fixture.md`](fixture.md)。

## 1. 纳入什么卡

| 写 | 不写 |
| --- | --- |
| 本游 `hld_fan` 冻结枚举对应的 `in` 需求 | ladder 模板多余阶（`no_fan_in_stage` / `waived`） |
| 被替代功能的**现挂阶**（`DADUI` 非 `DUIDUI`；`MENQING-AN` 非 `MENQING`） | 旧名 waived 阶的镜像卡 |
| 开关差分的第二 POS（如双杠上花开/关） | 需求未 `in` 的 NEG/点炮全家桶 |

## 2. 牌张预算

- 四人初始各 13 + 全部 `take=`（含杠 `replace` 进墙）按牌面合计 **≤4**。
- 主角成胡占用的刻/杠（发×3、东×3 等）→ BCD **不得再持同面**；垫牌 `take` 也避开。
- **字一色 / 大四喜**：BCD **零风牌**；垫牌用中张数牌或未占用的字。
- **大三元 / 混三元**：BCD 勿再持中/发/白（主角已 ×3 时墙侧 `take=发` 再 play 掉的除外，须计入总数 ≤4）。

## 3. 垫牌与窗口

- 他人 `play=X`：他家持 X&lt;2（防碰）；X 不是主角听牌面（防点炮）。
- **手提十三幺**：起手 13 幺九字齐；任一幺九/字被垫出都可能点炮。垫牌 **只用 2–8 数牌**。主角第一手 `take` 禁止摸成将对（会提前胡）。
- **固定财神 / 小鸡·鸡归位（42355 实锤）**：旁家（BCD）**禁止**持癞子本张（如一条）`×3`/`×4` 当「废垫」。主角中途 `play` 后旁家会因癞子刻/杠弹出非本案 `power`（常见 `815 rejected` / `no settlement`）。旁家刻杠垫牌改用**非癞子面**（如 `1筒×4`），或对该步写清 `power` + `choose=出牌/过`。
- **禁止**用「旁家空手摸切」掩盖未声明认领窗；可构成碰/杠/吃的弃牌下一步必须有对应座位 `power` 行（口径同 operation `data-schema`「认领窗须声明」）。
- 过程窗只在「必须看见」时写 `play_check` / `power` / `choose`；意外窗改牌面，不靠连环 `过`。

## 4. 模式与配置变更

| 业务需要 | 语义定义.模式 | `配置变更` / 效果 |
| --- | --- | --- |
| 无癞子即可 | `无财神` | `wan_fa_mo_shi=3` |
| 无鸡 / 有小鸡 / 鸡归位等 | `固定财神` | `wan_fa_mo_shi=0`（癞子=一条等，按 game def） |
| 手提十三幺 | **必须** `固定财神` | `shou_ti_shi_san=2` 或 `4`。硬麻将（无财神）下开关无效，无胡权 |
| 双杠上花两档 | 随卡 | 两 POS：`shuang_gang_shang_hua` 与需求条件一致 |
| 四小鸡门清档 | 随卡 | `si_xiao_ji_men` 与需求条件一致 |

`rule` 合成：game def 默认 ← 规则包 `case_config` ← 卡内 `配置变更`。只改 scenario/KB，禁止手改 `4-fixtures`。

## 5. 结算表

- `settlement.md`：**至少一行**期望结算；`胡法` ∈ {自摸, 点炮, 抢杠} 与场景一致。
- 空表或胡法错 → 编码/`data_ready` 失败。
- **检查**：`data --draft` 后立刻打开 `settlement.md`；若期望表空，多半是脏 `verified/` 盖住 KB 样板 → 删 scenario/`verified` 后 `data --draft`，或补胡法行后再 `--render`。
- `settlement_full` 比较层：硬断言成胡即可；**不对拍** `fan_ids` / point / 净分（见 [`fixture.md`](fixture.md)）。表仍须非空以便 encode。

## 6. Action 形态

| 类型 | 最小形态 |
| --- | --- |
| 普通自摸认番 | A 废牌摸打 → BCD 安全垫一轮 → A `take=胡张; power=[胡,出牌]; choose=胡` |
| 抢杠 / 杠上炮 / 连杠开花 / 出牌十三幺·十风 | 按阶「必须看见」写全链；禁止缩成假自摸冒充过程番 |
| 双杠 / 连明杠开花 | **每一段**触发弃牌 + 杠 +（选）补牌 `replace`/`take` 逐步写齐；禁止只写终局胡、省略中间 `play=杠张`（缺步 → 回放卡在认领窗 / `815` / `no settlement`） |
| 多段 TailFlip 声明 | `decls.cards` 多张时，每段应答须能对上当时候选池；禁止生成侧假定永远用 `cards[0]` |

## 7. 业务诊断（log → 改牌/改开关）

| 现象 | 业务含义 | 改什么 |
| --- | --- | --- |
| encode 超张 | 牌墙面预算破 4 | §2 减 BCD 或垫牌占用 |
| `815 rejected` + 中途碰/胡/杠窗 | 垫牌不安全或认领窗未声明 | §3 换非癞子面 / 补 `power`+过；检查旁家是否持癞子×3/×4 |
| `815` + 连杠中段 | Action 缺触发弃牌或 fixture 与 scenario 不同步 | §6 补全链；`fixtures` 重生后再 `--rerun` |
| `shim done failure: no settlement` 且未到胡 | 中途窗卡死或服务端未给胡权 | 先按上两行排用例；仍红再分程序缺陷 |
| 摸胡张仅 `power=4` | 胡型未开放或自摸胡张未并入判定 | §4 模式+开关；十三幺须固定财神+`shou_ti_shi_san`；若牌面/开关已齐仍 `TestHu=0` → 程序缺陷，勿改期望 |
| fixtures 缺胡法行 / 期望表空 | 结算表与胡法不一致或 verified 脏稿 | §5 补行或 `--force` 回落 KB |
| 已成胡但对拍番分失败 | 断言口径忽略表字段 | 勿为对拍改 SO |

流程侧归类 / rerun / blocked 决策 → `fan-regen-skill` + `6-test-fixed-skill`。

## 8. 生成禁止清单（写卡 / draft 自检）

生成或改 FAN 卡时，下列任一条命中即 **禁止出稿/禁止当 exact 盲拷**：

1. 固定财神下，BCD 持癞子本张 ×3/×4 且主角会对弃牌（未写该座 `power` 处置）。
2. 十三幺过程垫牌含幺九/字。
3. `settlement.md` 无胡法行或胡法与语义定义不一致。
4. 连杠/双杠链缺少中间弃牌或杠后 `replace`/`take`（选补牌游戏）。
5. 仅改 `3-data` 牌面、不同步本库 KB / 不 `--render`（exact 改牌）。

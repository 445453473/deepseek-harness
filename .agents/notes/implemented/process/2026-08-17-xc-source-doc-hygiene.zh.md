# Agent Note: xc-flow 需求原文卫生闸门

Status: implemented

[English](2026-08-17-xc-source-doc-hygiene.md) | 中文

## Problem

xc-flow 的需求原文开始带上流水线产物编号（`CFG-018`、`FAN-`、`SRC-06.4-R03`）和线上 JSON/proto 字段名（反引号包裹的 snake_case，如 `cha_jiao_type`，以及「对齐线上 `字段`」）。这些名字属于更后的阶段：编号由 `1-spec-clarify` 分配，JSON key 在 `3-design-arch` 冻结。把它们留在 `--input` / `source_doc.md` / `doc/<play>/` 里，会使策划文档变成提取器输出的副本，也让后续闸门写死玩法专属编号。

## Decision

需求原文只写业务规则。硬闸门 `xc/tools/spec-clarify/check_source_hygiene.py` 拒绝流水线编号（`CFG-` / `FAN-` / `BASE-` / `FLOW-` / `OP-` / `HU-` / `SETTLE-` / `REQ-` / `ENTER-` / `RULE-` / `STATE-` / `REWARD-` / `UI-` / `TRACK-` 加三位数字，以及 `SRC-…-Rnn`）和线上字段名；原文自己的编号如 `X01` / `T03` 仍允许。`extract_l0_slices.py` 在 `layout_path` 之后扫描，切段前以退出码 2 失败。`0-init-env` 对 `xc/xtemp/source_doc.md` 跑同一 CLI。spec-check 把 change 级 `source_doc.md` 标为软项 `SC-MECH-SOURCE-HYGIENE`，且不得把这些写法回写进需求原文。spec、HLD、详设和任务文件不在禁列。原则校验 Art06 在「未进 HLD」声明的 ±240 字符窗口里，若任一 SPEC 编号已出现在 `hld.md` 则判报告过期，不再写死某条玩法编号。详设 blocked 继承匹配不再以 `BASE-031` 或 `CFG-002` 为条件。

## Alternatives considered

**把同样的禁式扩到 spec、HLD、详设和任务文件。** 那些产物正是流水线编号和冻结字段名的落点；全库禁止会让流水线自己的输出失败。

**只在 spec-check 做软检查。** 那时 L0 切片已经从脏原文切出，污染已经进入提取轨迹。

**继续用玩法专属编号作为原则校验和详设的触发条件。** 写死 `CFG-019`、`FAN-038`、`BASE-031` 或 `CFG-002` 的条件无法带到其他玩法，也会漏掉同一类过期或未继承问题。

**把需求原文里的反引号 snake_case 当对齐提示留下。** 这会把协议字段名抄进策划源，使 HLD 冻结变成复制而不是命名决策。

## Consequences

策划写业务名（查叫类型、默认开），可以说对齐线上血战 scmj 而不写出字段名。提取阶段分配 `CFG-` / `FAN-`；HLD 冻结 JSON key。脏原文在 L0 前失败。spec-check 仍会报告残留的 `source_doc.md`，但不阻断该节点。原先点名某一玩法编号的闸门改为匹配模式。

## Testing

`xc/tools/spec-clarify/test_check_source_hygiene.py` 覆盖产物编号与线上字段命中，以及 `extract_l0_slices` 拒绝脏输入。spec-check 的 `test_tpl_sc_check_refs.py` 从 change 级 `source_doc.md` 报告 `SC-MECH-SOURCE-HYGIENE`。原则校验的 `test_tpl_pc_probes.py` 覆盖 Art06 窗口编号，不写死玩法专属编号。

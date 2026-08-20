# Gate 协议

```yaml
gate_result:
  gate_id: G0b   # G0 Schema / G0b Coverage / G1..G8 / G10；G9 终检另跑
  status: PASS | FAIL | SKIP
  task_id: null
  errors: []
  next_action: continue | fix_task | split_task | human_required | apply_decisions | rewrite_task
```

- Spec 覆盖差集、phase、G1–G3：硬阻断
- **规则分层（HC-G5）**：闸口 = 一类问题的**探针**（不全覆盖）；一类正文在短卡 / `meta/fw-meta-rule-layering.md`（`RC-*`）。本文件不枚举符号名单。
- **G3** `RC-PROTO-OUTLET`（context-shape，`gate-g3-context-shape.py`；**不是**下面的编译烟雾检查）· **G5** `RC-CFG-ATOMIC`（LoadBox 须 `contains` hld §3.1 JSON key，`G5_JSON_KEY_MISSING`）· **G6** `RC-FAN-WELD`（胡资格禁进 `IsFanType*`；发权须 `TestHu`，禁 `Judge*`→`CheckHu`；展示向叠乘禁旁路 `G6_FAN_DISPLAY_BYPASS`；多响禁 `SetDuoXiang(false)`→`G6_DUO_XIANG_FORBIDDEN`）· **G6** `RC-SETTLE-AXIS`（冻结轴下声明不成立的分项须分支→`G6_SETTLE_AXIS_NO_BRANCH`） · **G7** accessors · **G8** 卫生/连边/`RC-API-ARITY`/`RC-HDR-CPP`/`RC-TILE-SUIT`/`RC-STEP-IDENTITY`/`RC-DATA-RESET-OFFLINE`/`RC-SETTLE-ASSEMBLE`/`G8_INITSTEP_ORPHAN_OVERRIDE` · **G10** `RC-POWER-LAYER` → FAIL 时 `rewrite_task`（具体码见 CI scripts README「缺陷模式」表）
- **G3S**（烟雾检查 `tool-ci-check-unit-smoke.py`：touched 文件存在非空 + 可选 compile-cmd）与 **G3**（context-shape）是两个不同闸门，`gate_id` 已拆开，禁止再混用 "G3" 指代烟雾检查。
- 节点 2 语义校验：软（可产 decisions）；高危开放问题可挡进入节点 3/4

# 阶段聚合闸门

一条命令跑完某阶段的全部收口检查；全绿才允许写 phase。

```bash
py -3 <技能包根>/scripts/common/tool-common-preflight.py --module <id> --stage blueprint --lane server
py -3 <技能包根>/scripts/common/tool-common-phase-gate.py --module <id> --stage blueprint --lane server
py -3 <技能包根>/scripts/common/tool-common-phase-gate.py --module <id> --stage land-source --lane both --set-phase
```

- 清单：`phase_gates/<stage>.yaml`（`brief / contract / blueprint / land-source / accept-build`）。`replay-table` 不写 phase，不占本清单。
- 每项：`id / lanes / cmd / report / inputs / hint`；`inputs` 比 `report` 新即判 stale。
- `--lane server|client|both`（缺省 `both`）：只跑与所选端有交集的项；未写 `lanes` 视为双端都跑。
- `require_files`：阶段必须存在的产物，缺文件或空文件直接红；支持 `path + lanes` 形式。`path` 可写 glob，命中任一非空文件即过。
- 结果：`run/<id>/runtime/phase_gate/<stage>.json|.md`；`preflight` 在 `run/<id>/runtime/preflight.json|.md`。
- `--set-phase`：聚合全绿才调 `tool-common-change-phase.py --set`；否则拒绝。
- `--strict`：warn / stale 也判失败。
- `blueprint` 收口要求测试设计 `cli.py check` 通过，且 `blueprint/test/7-check/PLAN.md`、`blueprint/runtime/test/7-check/status.json` 在。双端收口仍不重跑端检查，但会再核 specified。
- `blueprint` 客户端正式收口须有本轮完整 `client_verify_design.json` 通过记录，且输入与产物快照未变；交卷内的预检查允许交卷步骤自身仍在计时，正式收口仍检查所有步骤结束。
- `accept-build` 收口要求 `replay-table/1-so/` 下 debug Logic `.so`、`replay-table/runtime/state.json`、`replay-table/5-run/report.md`。
- `land-source` 先有编译证据，再出覆盖报告并核对报告章节。

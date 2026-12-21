# 阶段聚合闸门

一条命令跑完某阶段的全部收口检查；全绿才允许写 phase。

```bash
py -3 <技能包根>/xc/tools/common/tool-common-preflight.py --module <id> --stage 3-design --lane server
py -3 <技能包根>/xc/tools/common/tool-common-phase-gate.py --module <id> --stage 3-design --lane server
py -3 <技能包根>/xc/tools/common/tool-common-phase-gate.py --module <id> --stage 4-code --lane both --set-phase
```

- 清单：`phase_gates/<stage>.yaml`（`1-spec / 2-arch / 3-design / 4-code / 6-test-verify`）。`5-test-rule` 不写 phase，不占本清单。
- 每项：`id / lanes / cmd / report / inputs / hint`；`inputs` 比 `report` 新即判 stale。
- `--lane server|client|both`（缺省 `both`）：只跑与所选端有交集的项；未写 `lanes` 视为双端都跑。
- `require_files`：阶段必须存在的产物，缺文件或空文件直接红；支持 `path + lanes` 形式。`path` 可写 glob，命中任一非空文件即过。
- 结果：`xtemp/<id>/runtime/phase_gate/<stage>.json|.md`；`preflight` 在 `xtemp/<id>/runtime/preflight.json|.md`。
- `--set-phase`：聚合全绿才调 `tool-common-change-phase.py --set`；否则拒绝。
- `--strict`：warn / stale 也判失败。
- `3-design` 收口要求测试设计 `cli.py check` 通过，且 `3-design/test/7-check/PLAN.md`、`3-design/runtime/test/7-check/status.json` 在。双端收口仍不重跑端检查，但会再核 specified。
- `3-design` 客户端正式收口须有本轮完整 `client_verify_design.json` 通过记录，且输入与产物快照未变；交卷内的预检查允许交卷步骤自身仍在计时，正式收口仍检查所有步骤结束。
- `6-test-verify` 收口要求 `5-test-rule/1-so/` 下 debug Logic `.so`、`5-test-rule/runtime/state.json`、`5-test-rule/5-run/report.md`。
- `4-code` 先有编译证据，再出覆盖报告并核对报告章节。

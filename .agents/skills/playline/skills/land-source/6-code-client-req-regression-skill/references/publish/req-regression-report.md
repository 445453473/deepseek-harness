# 需求回归报告

子 Agent 只写本组文件。主 Agent 只写汇总，不改子文件结论。

## 分组文件

`land-source/runtime/client_req_regression/<原文件名>__<首卡号>.json`

```json
{
  "source": "ST-000-阶段.md",
  "cards": [
    {
      "id": "R-EXAMPLE-01",
      "status": "pass",
      "fields": ["验收", "结果"],
      "chain": ["FooCmd.onX", "FooView.onX", "FooView.clearPanel"],
      "defects": [],
      "files": [],
      "note": ""
    }
  ]
}
```

`status` 只允许 `pass`、`fixed`、`gap`、`skipped`。核对 Agent 只写 `pass`、`gap`、`skipped`。修复 Agent 才把已改好的卡写成 `fixed`。`pass` / `fixed` 的 `chain` 按调用顺序列出 `类.方法`，不能为空。`defects` 只填 `unimplemented`、`wrong_impl`、`wrong_use`、`wrong_listen`、`broken_chain`、`stale`。`fixed` 的 `files` 写改过的客户端路径。`gap` 的 `chain` 写下核对时走过的 `类.方法`，`note` 写缺少或写反的行为，并写要改的那一个 `类.方法`。没有 `chain` 的 `gap` 不算查过。文案格式、节点名、FGUI 资源名、文件层级不能作为 `gap` 的理由。`fields` 只填本卡实际核对过的行为。`skipped` 的 `chain` 为空，`note` 写明这张卡没有客户端行为，或创房不在对局客户端回归。

## 汇总

`land-source/runtime/client_req_regression.json`

```json
{
  "version": 1,
  "status": "pass",
  "source_dir": "",
  "counts": {"pass": 0, "fixed": 0, "gap": 0, "skipped": 0},
  "gaps": []
}
```

`status` 为 `pass` 当且仅当没有 `gap`。`gaps` 每项含 `id`、`source`、`note`。

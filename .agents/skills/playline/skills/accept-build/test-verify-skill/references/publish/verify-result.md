# verify-result 标准结果模板

所有验证子 Agent 按此模板写 JSON 结果文件。主 Agent 和 report-aggregator 读此文件汇总。

## JSON 结构

```json
{
  "type": "server_compile | client | server_runtime | client_runtime | localdev_sync | server_selftest",
  "lane": "server | client",
  "status": "pass | fail | skip",
  "hard_block": false,
  "hard_block_reason": "",
  "sticky_failure": false,
  "fix_rounds": 0,
  "started_at": "ISO8601 北京时间",
  "finished_at": "ISO8601 北京时间",
  "duration_sec": 0,
  "steps": [
    {
      "name": "stack_register | compile | doctor | open | previewscene | browserlogs | game_over | docker_logs | docker_repair",
      "status": "pass | fail | skip",
      "duration_sec": 0,
      "detail": "简述结果",
      "fix_rounds": 0,
      "fix_summary": "本轮改了什么（无修复则空）"
    }
  ],
  "findings": [
    {
      "severity": "CRITICAL | HIGH | MEDIUM | LOW",
      "title": "错误标题",
      "location": "文件:行号",
      "description": "错误描述",
      "impact": "影响",
      "fix": "已修复/未修复的说明"
    }
  ],
  "artifacts": [
    "runtime/gates/server/verify/compile-log-*.json",
    "runtime/gates/server/verify/docker-analysis-*.json"
  ]
}
```

## 字段规则

| 字段 | 必填 | 说明 |
|---|---|---|
| `type` | 是 | 模块类型，与 verify.yaml 一致 |
| `lane` | 是 | 所属 lane |
| `status` | 是 | 只允许 pass / fail / skip；Hard Block 用 `hard_block=true` + `status=fail` 表示 |
| `hard_block` | 是 | 默认 false；Hard Block 时 true |
| `hard_block_reason` | 否 | hard_block=true 时必填 |
| `sticky_failure` | 否 | compile 达上限仍有 error 时 true；后续步骤即使 pass 也不能覆盖 |
| `fix_rounds` | 是 | 实际修复轮数（0 = 无修复） |
| `started_at` / `finished_at` | 是 | 北京时间 ISO8601 |
| `duration_sec` | 是 | 总耗时秒 |
| `steps` | 是 | 每个子步骤一条 |
| `findings` | 否 | 发现的问题列表 |
| `artifacts` | 是 | 产物 JSON 路径（相对仓库根） |

## 附加结果节（Phase 1.7 / 4.5）

### protocol_sync（localdev_sync）

写 `runtime/gates/localdev/sync/sync-result.json`：

```json
{
  "type": "localdev_sync",
  "lane": "server",
  "status": "pass | fail | skip",
  "needs_sync": true,
  "changed_files": ["local-dev/mock-server/proto/scmj_protocol.proto"],
  "build_ok": true,
  "report_path": "runtime/gates/localdev/sync/sync-adapt-report.md",
  "gap_unresolved": [],
  "snapshot_mismatch": [],
  "out_of_scope": [],
  "problems": [],
  "started_at": "ISO8601 北京时间",
  "finished_at": "ISO8601 北京时间"
}
```

| 字段 | 说明 |
|---|---|
| `needs_sync` | 三端与当轮协议是否一致；false 时其余数组留空 |
| `report_path` | 人读适配报告路径（必填，即使 needs_sync=false 也要落盘） |
| `gap_unresolved` / `out_of_scope` | 非空 → `hard_block=true` |
| `snapshot_mismatch` | 非空 → `status=fail`，不阻断 |

### selftest（server_selftest）

写 `runtime/gates/server/verify/server-selftest-result.json`：

```json
{
  "type": "server_selftest",
  "lane": "server",
  "status": "pass | fail | skip",
  "bot_ok": true,
  "coverage": 0.83,
  "phases": [
    { "phase": "开局", "keywords": ["发牌"], "hit": true, "evidence": "..." }
  ],
  "problems": [],
  "started_at": "ISO8601 北京时间",
  "finished_at": "ISO8601 北京时间"
}
```

| 字段 | 说明 |
|---|---|
| `bot_ok` | protocol-bot 冒烟是否 SMOKE OK（超时先停容器再记 false） |
| `phases` | 覆盖表；关键词必须当轮现推，`hit=true` 必须带 `evidence` |
| `coverage` | 命中阶段 / 总阶段 |
| 判定 | 失败**计入 full gate**（phase 落 `verify_failed`）；流程性未达需在 problems 与代码缺陷区分 |

## 约束

- Hard Block 不新增第四种 status；用 `hard_block=true` + `status=fail`
- sticky_failure=true 时，主 Agent 不得将 lane_result 判为 pass
- 跳过的步骤 status=skip，detail 写明跳过原因（如 Hard Block 导致未执行）
- artifacts 路径必须相对仓库根，不以 `./` 开头

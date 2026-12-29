# report-meta 报告数据模板

report-aggregator 按此模板写 `report_meta.json`。主 Agent 读此文件调 `generate_report_md.py` + `generate_report_html.py`。

## JSON 结构

```json
{
  "meta": {
    "date": "ISO8601 北京时间",
    "module": "模块名",
    "profile": "game-mahjong | activity-go",
    "lane": "server | client | both",
    "start_ts": "ISO8601"
  },
  "summary": {
    "total_steps": 0,
    "passed": 0,
    "failed": 0,
    "skipped": 0,
    "result": "PASS | FAIL",
    "phase_written": "verified | verify_failed | unchanged",
    "exit_code": 0,
    "phase_reason": "判定原因",
    "hard_block": false,
    "hard_block_reason": ""
  },
  "steps": [
    {
      "name": "步骤名",
      "lane": "server | client",
      "status": "pass | fail | skip",
      "duration_sec": 0,
      "detail": "结果描述",
      "fix_rounds": 0
    }
  ],
  "findings": [
    {
      "severity": "CRITICAL | HIGH | MEDIUM | LOW",
      "title": "标题",
      "location": "文件:行号",
      "description": "描述",
      "impact": "影响",
      "fix": "修复建议"
    }
  ],
  "recommendations": [
    {
      "priority": "Immediate | High | Medium | Low",
      "text": "建议内容"
    }
  ],
  "signoff": [
    {
      "item": "检查项",
      "checked": true
    }
  ],
  "artifacts": {
    "server_compile_log": "runtime/gates/server/verify/compile-log-*.json",
    "server_docker_analysis": "runtime/gates/server/verify/docker-analysis-*.json",
    "client_compile_log": "<dir>/.cocoscli/logs/compile/compile-log-*.json",
    "client_browserlogs": "<dir>/.cocoscli/logs/browserlogs/browserlogs-*.json",
    "client_game_history": "runtime/gates/client/verify/game_history.json",
    "client_runtime_acceptance": "runtime/gates/client/verify/runtime-acceptance-result.json",
    "client_runtime_acceptance_static": "../../land-source/runtime/client_runtime_acceptance.json"
  }
}
```

## 字段规则

| 字段 | 必填 | 说明 |
|---|---|---|
| `meta` | 是 | 报告元信息 |
| `summary` | 是 | 汇总统计；hard_block / hard_block_reason 仅 hard_block=true 时填 |
| `steps` | 是 | 所有子 Agent 的步骤汇总 |
| `findings` | 是 | 所有问题列表 |
| `recommendations` | 是 | 修复建议 |
| `signoff` | 是 | 验收清单 |
| `artifacts` | 是 | 5 个产物 JSON 路径（相对仓库根）；缺失则填空字符串 |

## 约束

- 字段不得自行增删；新增字段需先改此模板再改报告脚本
- artifacts 产物缺失则对应值为空字符串，不阻断报告生成
- hard_block=true 时 client 段标记"未执行"、docker 段标记"跳过"
- sticky_failure=true 的步骤即使后续 pass，summary.result 仍为 FAIL
- 与现有 `generate_report_md.py` / `generate_report_html.py` 字段完全兼容

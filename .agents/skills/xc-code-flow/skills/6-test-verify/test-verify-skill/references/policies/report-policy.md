# Report Policy

6-test-verify 的报告生成策略。主 Agent 写 `report_meta.json`，两个脚本从 meta + 5 artifacts JSON 渲染 md + HTML。

## 两份报告

1. **md 报告**（`test_verify_report.md`）— 给下游程序读。调 `generate_report_md.py` 套用 `test_verify_report.md.tmpl` 模板渲染。
2. **HTML 报告**（`test_verify_report.html`）— 给人看，浏览器打开。调 `generate_report_html.py` 渲染单文件自包含 HTML（CSS 变量 light/dark、sticky 导航、timeline、filter cards、可搜索错误表、牌局历史含 MahjongTiles 牌面图片），自动用默认浏览器打开。

## 生成命令

```bash
# 1. md 报告（读模板 + meta + artifacts → test_verify_report.md）
py -3 <技能包根>/xc/tools/test-verify/generate_report_md.py \
  --module-dir xtemp/<module>

# 2. HTML 报告（读 meta + artifacts → test_verify_report.html + 浏览器打开）
py -3 <技能包根>/xc/tools/test-verify/generate_report_html.py \
  --module-dir xtemp/<module>
```

两个脚本共享同一份 `report_meta.json` + artifacts，保证 md 与 HTML 内容一致。
`--module-dir` 自动找 `<module-dir>/report_meta.json`；也支持 `--meta` / `--out` /
`--repo-root` 显式覆盖；md 脚本额外支持 `--template` 指定模板路径。

## report_meta.json 字段

`report_meta.json` 是 md + HTML 两个报告脚本的**唯一数据源**（与 md 同目录）。

| 字段 | 必填 | 说明 |
|------|------|------|
| `meta` | 是 | { date, module, profile, lane, start_ts } |
| `summary` | 是 | { total_steps, passed, failed, skipped, result, phase_written, exit_code, phase_reason, hard_block?, hard_block_reason? } |
| `steps` | 是 | [{ name, lane, status(pass/fail/skip), duration_sec, detail, fix_rounds? }] |
| `findings` | 是 | [{ severity(CRITICAL/HIGH/MEDIUM/LOW), title, location, description, impact, fix }] |
| `recommendations` | 是 | [{ priority(Immediate/High/Medium/Low), text }] |
| `signoff` | 是 | [{ item, checked(bool) }] |
| `artifacts` | 是 | { server_compile_log, server_docker_analysis, client_compile_log, client_browserlogs, client_game_history, client_runtime_acceptance, client_runtime_acceptance_static } 产物 JSON 路径（相对仓库根） |

## artifacts 去重

两脚本读取 meta + 5 个 artifacts JSON，自动去重：
- compile 按 `file+line+code` 去重
- browserlogs 按 `message` 去重

artifacts 产物缺失则该段显示「[产物缺失]」，不阻断生成。

## hard_block 渲染

`hard_block=true` 时：
- md/html 报告顶部红条标「[硬阻断] server lane 配置错误」
- client 段显示「未执行」
- docker 段显示「跳过」

下游脚本识别 `hard_block=true` 自动跳过对应渲染。

`client_game_history` 缺失时 HTML 牌局历史段显示「无牌局历史数据」。

## 模板

md 模板文件 `test_verify_report.md.tmpl` 位于脚本同目录，用 `{{key}}` 占位符。
修改报告结构时改模板即可，无需改 Python。

## 修复建议

任一 lane FAIL → 报告末尾给出修复建议：
- server：编译 error 在 Step 2a.1 修复循环处理；docker error 在 Step 2c.1 修复循环处理；仍未修复的 error 列于本报告
- client：参考 [`cocoscli-verify-flow.md`](cocoscli-verify-flow.md) §常见问题

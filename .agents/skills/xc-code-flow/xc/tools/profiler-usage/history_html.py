#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
历史分析 HTML — 自包含零依赖中文 HTML
读取 runs.jsonl，渲染统计卡片 + 比较表 + 时间线。

用法:
  py -3 xc/tools/profiler-usage/history_html.py <runs.jsonl>
"""

import html as _html
import json
import os
import sys
import statistics
from datetime import datetime, timezone, timedelta

# 北京时间 UTC+8
_BJT = timezone(timedelta(hours=8))


def esc(text):
    if text is None:
        return ""
    return _html.escape(str(text), quote=True)


def fmt_ms(ms):
    if not ms:
        return "-"
    if ms < 60000:
        return f"{ms/1000:.1f}秒"
    return f"{ms/60000:.1f}分"


def fmt_tokens(t):
    if not t:
        return "0"
    if t >= 1000000:
        return f"{t/1000000:.1f}M"
    if t >= 1000:
        return f"{t/1000:.1f}K"
    return str(t)


def fmt_ts(ts):
    if not ts:
        return "-"
    dt = datetime.fromtimestamp(ts / 1000, tz=_BJT)
    return dt.strftime("%m-%d %H:%M")


def percentile(data, p):
    if not data:
        return 0
    s = sorted(data)
    k = (len(s) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(s) - 1)
    if f == c:
        return s[f]
    return s[f] + (s[c] - s[f]) * (k - f)


def load_runs(path):
    runs = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                runs.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return runs


CSS = """
:root {
  --bg: #fafaf9; --surface: #fff; --text: #1c1917; --muted: #78716c;
  --border: #e7e5e4; --accent: #2563eb; --accent-light: #eff6ff;
  --success: #16a34a; --success-light: #dcfce7;
  --warning: #d97706; --warning-light: #fef3c7;
  --danger: #dc2626; --danger-light: #fef2f2;
  --purple: #7c3aed; --purple-light: #ede9fe;
  --cyan: #0891b2; --cyan-light: #ecfeff;
  --radius: 8px; --shadow: 0 1px 3px rgba(0,0,0,0.08);
  --font: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  --mono: "SF Mono", "Fira Code", Menlo, Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root { --bg: #0f0f0f; --surface: #1a1a1a; --text: #e5e5e5; --muted: #a3a3a3; --border: #333; --accent-light: #1e293b; --success-light: #052e16; --warning-light: #451a03; --danger-light: #450a0a; --purple-light: #1e1040; --cyan-light: #082f33; }
}
*, *::before, *::after { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: var(--font); background: var(--bg); color: var(--text); line-height: 1.6; }
.top-nav { position: sticky; top: 0; z-index: 100; background: var(--surface); border-bottom: 1px solid var(--border); padding: 0.75rem 2rem; backdrop-filter: blur(12px); }
.top-nav .logo { font-weight: 700; font-size: 1.05rem; }
.hero { padding: 2rem 2rem 1rem; max-width: 1200px; margin: 0 auto; }
.hero h1 { font-size: 1.65rem; font-weight: 800; margin-bottom: 0.3rem; }
.hero .subtitle { color: var(--muted); font-size: 0.88rem; }
.section { max-width: 1200px; margin: 0 auto; padding: 1.5rem 2rem; }
.section-header { display: flex; align-items: baseline; gap: 0.75rem; margin-bottom: 1rem; }
.section-header h2 { font-size: 1.2rem; font-weight: 700; }
.tag { font-size: 0.68rem; padding: 2px 8px; border-radius: 4px; font-weight: 600; }
.tag-flow { background: var(--accent-light); color: var(--accent); }
table { width: 100%; border-collapse: collapse; font-size: 0.84rem; margin-bottom: 1rem; }
th { text-align: left; padding: 0.5rem 0.75rem; border-bottom: 2px solid var(--border); font-weight: 700; color: var(--muted); font-size: 0.72rem; }
td { padding: 0.5rem 0.75rem; border-bottom: 1px solid var(--border); }
tr:hover td { background: var(--accent-light); }
.mono { font-family: var(--mono); font-size: 0.82rem; }
.num-r { text-align: right; font-variant-numeric: tabular-nums; }
.card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 1rem; margin-bottom: 1rem; }
.stat-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 1rem; box-shadow: var(--shadow); }
.stat-card h3 { font-size: 0.95rem; font-weight: 700; margin-bottom: 0.5rem; }
.stat-card .stat-row { display: flex; justify-content: space-between; font-size: 0.82rem; padding: 0.15rem 0; }
.stat-card .stat-row .label { color: var(--muted); }
.stat-card .stat-row .value { font-weight: 600; font-family: var(--mono); }
.stat-card .stat-row .value.good { color: var(--success); }
.stat-card .stat-row .value.warn { color: var(--warning); }
.stat-card .stat-row .value.bad { color: var(--danger); }
.bar-container { height: 8px; background: var(--border); border-radius: 4px; overflow: hidden; margin: 0.2rem 0; }
.bar-fill { height: 100%; border-radius: 4px; }
"""


def render_flow_card(flow_type, stats, max_duration, max_tokens):
    dur_pct = (stats["duration_avg"] / max_duration * 100) if max_duration else 0
    tok_pct = (stats["tokens_avg"] / max_tokens * 100) if max_tokens else 0
    return f'''<div class="stat-card">
      <h3>{esc(flow_type)} <span style="color:var(--muted);font-size:0.8rem">({stats["count"]} 次)</span></h3>
      <div class="stat-row"><span class="label">时长 P50</span><span class="value">{fmt_ms(stats["duration_p50"])}</span></div>
      <div class="stat-row"><span class="label">时长 P95</span><span class="value warn">{fmt_ms(stats["duration_p95"])}</span></div>
      <div class="stat-row"><span class="label">平均时长</span><span class="value">{fmt_ms(stats["duration_avg"])}</span></div>
      <div class="bar-container"><div class="bar-fill" style="width:{dur_pct:.1f}%;background:var(--accent)"></div></div>
      <div class="stat-row"><span class="label">Token P50</span><span class="value">{fmt_tokens(stats["tokens_p50"])}</span></div>
      <div class="stat-row"><span class="label">平均 Token</span><span class="value">{fmt_tokens(stats["tokens_avg"])}</span></div>
      <div class="bar-container"><div class="bar-fill" style="width:{tok_pct:.1f}%;background:var(--purple)"></div></div>
      <div class="stat-row"><span class="label">平均推理时长</span><span class="value">{fmt_ms(stats["reasoning_avg"])}</span></div>
      <div class="stat-row"><span class="label">平均工具数</span><span class="value">{stats["tool_avg"]:.1f}</span></div>
      <div class="stat-row"><span class="label">平均步骤数</span><span class="value">{stats["step_avg"]:.1f}</span></div>
      <div class="stat-row"><span class="label">最近运行</span><span class="value mono">{fmt_ts(stats["last_ts"])}</span></div>
    </div>'''


def generate(runs, flow_type_filter=None, include_unknown=False):
    # 过滤 unknown 条目（默认排除无 flow_type 的噪音数据）
    if flow_type_filter:
        runs = [r for r in runs if (r.get("flow_type") or "unknown") == flow_type_filter]
    elif not include_unknown:
        runs = [r for r in runs if r.get("flow_type") and r.get("flow_type") != "unknown"]

    if not runs:
        return """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8"><title>历史分析</title></head>
<body style="font-family:sans-serif;padding:2rem;color:#78716c">
<p>无符合条件的运行记录</p>
</body></html>"""

    groups = {}
    for r in runs:
        ft = r.get("flow_type") or "unknown"
        if ft not in groups:
            groups[ft] = []
        groups[ft].append(r)

    all_stats = {}
    all_durations = []
    all_tokens = []
    for ft, group_runs in groups.items():
        durations = [r.get("duration_ms", 0) for r in group_runs]
        tokens_list = [sum(r.get("tokens", {}).values()) for r in group_runs]
        reasoning = [r.get("reasoning_ms", 0) for r in group_runs]
        tools = [r.get("tool_count", 0) for r in group_runs]
        steps = [r.get("llm_steps", 0) for r in group_runs]
        s = {
            "count": len(group_runs),
            "duration_p50": percentile(durations, 50),
            "duration_p95": percentile(durations, 95),
            "duration_avg": statistics.mean(durations) if durations else 0,
            "tokens_p50": percentile(tokens_list, 50),
            "tokens_avg": statistics.mean(tokens_list) if tokens_list else 0,
            "reasoning_avg": statistics.mean(reasoning) if reasoning else 0,
            "tool_avg": statistics.mean(tools) if tools else 0,
            "step_avg": statistics.mean(steps) if steps else 0,
            "last_ts": max(r.get("ts", 0) for r in group_runs),
        }
        all_stats[ft] = s
        all_durations.extend(durations)
        all_tokens.extend(tokens_list)

    max_duration = max(all_durations) if all_durations else 1
    max_tokens = max(all_tokens) if all_tokens else 1
    sorted_stats = sorted(all_stats.items(), key=lambda x: x[1]["count"], reverse=True)

    cards = "".join(render_flow_card(ft, s, max_duration, max_tokens) for ft, s in sorted_stats)

    comparison_rows = ""
    for ft, s in sorted_stats:
        comparison_rows += f"""<tr>
          <td class="mono">{esc(ft)}</td>
          <td class="num-r">{s['count']}</td>
          <td class="num-r mono">{fmt_ms(s['duration_p50'])}</td>
          <td class="num-r mono">{fmt_ms(s['duration_p95'])}</td>
          <td class="num-r mono">{fmt_ms(s['duration_avg'])}</td>
          <td class="num-r mono">{fmt_tokens(s['tokens_p50'])}</td>
          <td class="num-r mono">{fmt_tokens(s['tokens_avg'])}</td>
          <td class="num-r mono">{fmt_ms(s['reasoning_avg'])}</td>
          <td class="num-r">{s['tool_avg']:.1f}</td>
          <td class="num-r">{s['step_avg']:.1f}</td>
          <td class="mono">{fmt_ts(s['last_ts'])}</td>
        </tr>"""

    recent_all = sorted(runs, key=lambda r: r.get("ts", 0), reverse=True)[:20]

    # P2.13: 跨运行 regression — 按 flow_type 分组按 ts 排序，
    # 为每个 run 找到同 flow_type 的上一次 run，用于 delta 对比
    prev_by_trace_id = {}
    for ft, group_runs in groups.items():
        sorted_group = sorted(group_runs, key=lambda r: r.get("ts", 0))
        for i, r in enumerate(sorted_group):
            if i > 0:
                prev_by_trace_id[r.get("trace_id")] = sorted_group[i - 1]

    def fmt_delta(cur, prev, fmt_func=fmt_ms, lower_is_better=True):
        """格式化 delta：cur vs prev，显示 +/- 和颜色"""
        if prev is None or prev == 0 or cur is None:
            return '<span style="color:var(--muted)">-</span>'
        diff = cur - prev
        if diff == 0:
            return '<span style="color:var(--muted)">±0</span>'
        pct = abs(diff) / prev * 100 if prev > 0 else 0
        # lower_is_better: 变小=good(绿)，变大=bad(红)
        is_better = (diff < 0) if lower_is_better else (diff > 0)
        color = "var(--success)" if is_better else "var(--danger)"
        sign = "+" if diff > 0 else ""
        return f'<span style="color:{color}">{sign}{fmt_func(abs(diff))} ({pct:.0f}%)</span>'

    status_map = {"completed": ("good", "完成"), "failed": ("bad", "失败"), "aborted": ("bad", "中止")}
    timeline_rows = ""
    for r in recent_all:
        tid = r.get("trace_id", "?")
        ft = r.get("flow_type") or "unknown"
        st = r.get("status", "?")
        st_cls, st_zh = status_map.get(st, ("warn", st))
        dur = r.get("duration_ms", 0)
        tok = sum(r.get("tokens", {}).values())
        rms = r.get("reasoning_ms", 0)
        tc = r.get("tool_count", 0)
        cmd = r.get("command", "")
        # P2.13: delta vs 上次同 flow_type run
        prev = prev_by_trace_id.get(tid)
        dur_delta = fmt_delta(dur, prev.get("duration_ms") if prev else None) if prev else '<span style="color:var(--muted)">首次</span>'
        tok_delta = fmt_delta(tok, sum(prev.get("tokens", {}).values()) if prev else 0, fmt_tokens) if prev else '<span style="color:var(--muted)">首次</span>'
        tc_delta = fmt_delta(tc, prev.get("tool_count") if prev else None, lambda x: str(int(x))) if prev else '<span style="color:var(--muted)">首次</span>'
        timeline_rows += f"""<tr>
          <td class="mono" style="font-size:0.72rem">{esc(tid)}</td>
          <td class="mono">{esc(ft)}</td>
          <td>{esc(cmd)}</td>
          <td class="value {st_cls}">{st_zh}</td>
          <td class="num-r mono">{fmt_ms(dur)}<br><span style="font-size:0.68rem">{dur_delta}</span></td>
          <td class="num-r mono">{fmt_tokens(tok)}<br><span style="font-size:0.68rem">{tok_delta}</span></td>
          <td class="num-r mono">{fmt_ms(rms)}</td>
          <td class="num-r">{tc}<br><span style="font-size:0.68rem">{tc_delta}</span></td>
          <td class="mono">{fmt_ts(r.get('ts', 0))}</td>
        </tr>"""

    filter_note = ""
    if flow_type_filter:
        filter_note = f"（仅 {flow_type_filter}）"
    elif not include_unknown:
        filter_note = "（已排除 unknown）"

    html = f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>历史分析</title>
<style>{CSS}</style>
</head>
<body>

<div class="top-nav"><div class="logo">流程性能分析器 — 历史分析</div></div>

<div class="hero">
  <h1>历史分析</h1>
  <div class="subtitle">共 {len(runs)} 次运行，{len(all_stats)} 种流程类型{filter_note} &middot; 生成于 {datetime.now(tz=_BJT).strftime('%Y-%m-%d %H:%M:%S')}</div>
</div>

<div class="section">
  <div class="section-header"><h2>流程类型统计</h2><span class="tag tag-flow">P50 / P95 / 平均</span></div>
  <div class="card-grid">{cards}</div>
</div>

<div class="section">
  <div class="section-header"><h2>跨流程比较</h2><span class="tag tag-flow">{len(sorted_stats)} 种</span></div>
  <table>
    <thead><tr>
      <th>流程类型</th><th class="num-r">次数</th>
      <th class="num-r">P50 时长</th><th class="num-r">P95 时长</th><th class="num-r">平均时长</th>
      <th class="num-r">P50 Token</th><th class="num-r">平均 Token</th>
      <th class="num-r">平均推理</th><th class="num-r">平均工具</th><th class="num-r">平均步骤</th>
      <th>最近运行</th>
    </tr></thead>
    <tbody>{comparison_rows}</tbody>
  </table>
</div>

<div class="section">
  <div class="section-header"><h2>最近运行</h2><span class="tag tag-flow">最近 {len(recent_all)} 次 + 回归 delta</span></div>
  <div style="font-size:0.75rem;color:var(--muted);margin-bottom:0.5rem">P2.13: 时长/Token/工具 列下方显示 vs 同流程上次运行的 delta。绿色=变快/变少（好），红色=变慢/变多（差），「首次」=该流程首次记录。</div>
  <table>
    <thead><tr>
      <th>追踪ID</th><th>流程</th><th>命令</th><th>状态</th>
      <th class="num-r">时长 vs 上次</th><th class="num-r">Token vs 上次</th><th class="num-r">推理</th>
      <th class="num-r">工具 vs 上次</th><th>时间</th>
    </tr></thead>
    <tbody>{timeline_rows}</tbody>
  </table>
</div>

</body>
</html>"""
    return html


def main():
    # 解析参数
    args = sys.argv[1:]
    flow_type_filter = None
    include_unknown = False
    no_open = False
    path = None

    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--flow-type" and i + 1 < len(args):
            flow_type_filter = args[i + 1]
            i += 2
        elif arg == "--include-unknown":
            include_unknown = True
            i += 1
        elif arg == "--no-open":
            no_open = True
            i += 1
        elif not arg.startswith("--") and path is None:
            path = arg
            i += 1
        else:
            i += 1

    if path is None:
        path = "xtemp/profiler-usage-result/runs.jsonl"
    if not os.path.exists(path):
        print(f"[错误] {path} 不存在")
        sys.exit(1)
    runs = load_runs(path)
    if not runs:
        print(f"[错误] {path} 中无运行记录")
        sys.exit(1)
    html_content = generate(runs, flow_type_filter, include_unknown)
    out_dir = os.path.dirname(path)
    out_path = os.path.join(out_dir, "history.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"[OK] {out_path} ({len(runs)} 次运行)")
    if not no_open:
        import webbrowser
        webbrowser.open(f"file:///{out_path.replace(os.sep, '/')}")
        print("[INFO] 已在浏览器打开")


if __name__ == "__main__":
    main()

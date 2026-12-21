#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
flow-profiler trace.html 生成器 — 自包含零依赖 HTML
读取 trace.json，渲染单文件中文 HTML。

用法:
  py -3 xc/tools/profiler-usage/generate_trace_html.py <报告目录>
"""

import html as _html
import json
import os
import sys
import webbrowser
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
    if ms < 1000:
        return f"{ms}毫秒"
    if ms < 60000:
        return f"{ms/1000:.1f}秒"
    return f"{ms/60000:.1f}分"


def fmt_ts(ts):
    if not ts:
        return "-"
    dt = datetime.fromtimestamp(ts / 1000, tz=_BJT)
    return dt.strftime("%H:%M:%S.") + f"{ts % 1000:03d}"


def fmt_tokens(t):
    if not t:
        return "0"
    if t >= 1000000:
        return f"{t/1000000:.1f}M"
    if t >= 1000:
        return f"{t/1000:.1f}K"
    return str(t)


def status_class(status):
    return {"completed": "st-pass", "failed": "st-fail", "aborted": "st-fail", "active": "st-warn"}.get(status, "st-warn")


def render_css():
    return """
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
  :root {
    --bg: #0f0f0f; --surface: #1a1a1a; --text: #e5e5e5; --muted: #a3a3a3;
    --border: #333; --accent-light: #1e293b;
    --success-light: #052e16; --warning-light: #451a03;
    --danger-light: #450a0a; --purple-light: #1e1040; --cyan-light: #082f33;
  }
}
*, *::before, *::after { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: var(--font); background: var(--bg); color: var(--text); line-height: 1.6; }
.top-nav { position: sticky; top: 0; z-index: 100; background: var(--surface); border-bottom: 1px solid var(--border); padding: 0.75rem 2rem; display: flex; align-items: center; gap: 1.5rem; flex-wrap: wrap; backdrop-filter: blur(12px); }
.top-nav .logo { font-weight: 700; font-size: 1.05rem; }
.top-nav a { padding: 0.35rem 0.75rem; border-radius: 6px; font-size: 0.82rem; color: var(--muted); transition: all 150ms; }
.top-nav a:hover { background: var(--accent-light); color: var(--accent); text-decoration: none; }
.hero { padding: 2.5rem 2rem 1rem; max-width: 1100px; margin: 0 auto; }
.hero h1 { font-size: 1.65rem; font-weight: 800; margin-bottom: 0.3rem; }
.hero .subtitle { color: var(--muted); font-size: 0.88rem; margin-bottom: 1rem; font-family: var(--mono); }
.st-badge { display: inline-block; font-size: 0.75rem; padding: 2px 10px; border-radius: 4px; font-weight: 700; }
.st-pass { background: var(--success-light); color: var(--success); }
.st-fail { background: var(--danger-light); color: var(--danger); }
.st-warn { background: var(--warning-light); color: var(--warning); }
.hero-stats { display: flex; gap: 2.2rem; flex-wrap: wrap; margin: 1.25rem 0; }
.hero-stat .num { font-size: 1.7rem; font-weight: 800; line-height: 1.1; }
.hero-stat .label { font-size: 0.72rem; color: var(--muted); }
.section { max-width: 1100px; margin: 0 auto; padding: 1.5rem 2rem; }
.section-header { display: flex; align-items: baseline; gap: 0.75rem; margin-bottom: 1rem; }
.section-header h2 { font-size: 1.2rem; font-weight: 700; }
.tag { font-size: 0.68rem; padding: 2px 8px; border-radius: 4px; font-weight: 600; }
.tag-span { background: var(--accent-light); color: var(--accent); }
.tag-tokens { background: var(--purple-light); color: var(--purple); }
.tag-steps { background: var(--cyan-light); color: var(--cyan); }
.tag-tools { background: var(--warning-light); color: var(--warning); }
.token-bar { display: flex; height: 28px; border-radius: 6px; overflow: hidden; margin: 0.5rem 0 1rem; border: 1px solid var(--border); }
.token-seg { display: flex; align-items: center; justify-content: center; font-size: 0.72rem; font-weight: 700; color: #fff; min-width: 2px; }
.token-legend { display: flex; justify-content: center; gap: 1.2rem; flex-wrap: wrap; font-size: 0.78rem; color: var(--muted); margin-bottom: 1rem; }
.token-legend .dot { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 4px; vertical-align: middle; }
.gantt { margin: 0.5rem 0 1rem; }
.gantt-row { display: flex; align-items: center; margin-bottom: 0.4rem; }
.gantt-label { width: 180px; font-size: 0.8rem; font-family: var(--mono); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding-right: 0.75rem; }
.gantt-track { flex: 1; height: 24px; background: var(--border); border-radius: 4px; position: relative; overflow: hidden; }
.gantt-bar { position: absolute; top: 0; bottom: 0; border-radius: 3px; display: flex; align-items: center; padding: 0 6px; font-size: 0.68rem; font-weight: 600; color: #fff; white-space: nowrap; overflow: hidden; }
.gantt-time { width: 70px; text-align: right; font-size: 0.72rem; color: var(--muted); padding-left: 0.5rem; }
table { width: 100%; border-collapse: collapse; font-size: 0.84rem; margin-bottom: 1rem; }
th { text-align: left; padding: 0.5rem 0.75rem; border-bottom: 2px solid var(--border); font-weight: 700; color: var(--muted); font-size: 0.72rem; }
td { padding: 0.5rem 0.75rem; border-bottom: 1px solid var(--border); }
tr:hover td { background: var(--accent-light); }
.mono { font-family: var(--mono); font-size: 0.82rem; }
.num-r { text-align: right; font-variant-numeric: tabular-nums; }
.t-pass { color: var(--success); font-weight: 600; }
.t-fail { color: var(--danger); font-weight: 600; }
.t-incomplete { color: var(--warning); font-weight: 600; }
.group-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 0.75rem; margin-bottom: 1rem; }
.group-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 0.85rem; box-shadow: var(--shadow); }
.group-card h3 { font-size: 0.88rem; font-weight: 700; margin-bottom: 0.4rem; }
.group-card .g-stats { display: flex; gap: 1rem; font-size: 0.78rem; color: var(--muted); }
.group-card .g-stats span { font-weight: 600; color: var(--text); }
.integrity-banner { background: var(--danger-light); color: var(--danger); border: 1px solid var(--danger); border-radius: var(--radius); padding: 0.75rem 1rem; margin: 0 auto 1rem; max-width: 1100px; font-weight: 700; font-size: 0.92rem; }
.integrity-banner.ok { background: var(--success-light); color: var(--success); border-color: var(--success); }
.integrity-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 0.5rem; margin-bottom: 1rem; }
.integrity-cell { display: flex; align-items: center; gap: 0.5rem; padding: 0.5rem 0.75rem; border: 1px solid var(--border); border-radius: 6px; font-size: 0.82rem; }
.integrity-cell .dot { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }
.integrity-cell .dot.ok { background: var(--success); }
.integrity-cell .dot.fail { background: var(--danger); }
.integrity-cell .name { font-family: var(--mono); flex: 1; }
.integrity-cell .values { color: var(--muted); font-size: 0.75rem; font-family: var(--mono); }
/* P2.9: Time Breakdown stacked bar */
.breakdown-bar { display: flex; height: 32px; border-radius: 6px; overflow: hidden; margin: 0.5rem 0 1rem; border: 1px solid var(--border); }
.breakdown-seg { display: flex; align-items: center; justify-content: center; font-size: 0.72rem; font-weight: 700; color: #fff; min-width: 2px; }
.breakdown-legend { display: flex; justify-content: center; gap: 1.2rem; flex-wrap: wrap; font-size: 0.78rem; color: var(--muted); margin-bottom: 1rem; }
.breakdown-legend .dot { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 4px; vertical-align: middle; }
/* P2.10: 上下文足迹 */
.context-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 0.75rem; margin-bottom: 1rem; }
.context-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 0.75rem; box-shadow: var(--shadow); }
.context-card .num { font-size: 1.3rem; font-weight: 800; }
.context-card .label { font-size: 0.72rem; color: var(--muted); }
.context-sparkline { display: flex; align-items: flex-end; gap: 2px; height: 60px; margin: 0.5rem 0 1rem; border-bottom: 1px solid var(--border); padding-bottom: 2px; }
.context-sparkline .bar { flex: 1; background: var(--accent); border-radius: 2px 2px 0 0; min-height: 2px; position: relative; }
.context-sparkline .bar.growth { background: var(--warning); }
.context-sparkline .axis { font-size: 0.68rem; color: var(--muted); font-family: var(--mono); }
/* P2.11: Slowest Top3 */
.slowest-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.75rem; margin-bottom: 1rem; }
.slowest-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 0.75rem; box-shadow: var(--shadow); }
.slowest-card h3 { font-size: 0.88rem; font-weight: 700; margin-bottom: 0.5rem; }
.slowest-item { display: flex; justify-content: space-between; padding: 0.3rem 0; border-bottom: 1px solid var(--border); font-size: 0.82rem; }
.slowest-item:last-child { border-bottom: none; }
.slowest-item .name { font-family: var(--mono); flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding-right: 0.5rem; }
.slowest-item .val { font-weight: 700; font-family: var(--mono); color: var(--danger); }
/* P2.12: Nested session timeline */
.timeline-nested { margin: 0.5rem 0 1rem; }
.timeline-row { display: flex; align-items: center; margin-bottom: 0.4rem; }
.timeline-label { font-size: 0.8rem; font-family: var(--mono); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding-right: 0.75rem; }
.timeline-track { flex: 1; height: 20px; background: var(--border); border-radius: 4px; position: relative; overflow: hidden; }
.timeline-bar { position: absolute; top: 0; bottom: 0; border-radius: 3px; display: flex; align-items: center; padding: 0 6px; font-size: 0.66rem; font-weight: 600; color: #fff; white-space: nowrap; overflow: hidden; }
.timeline-time { width: 70px; text-align: right; font-size: 0.72rem; color: var(--muted); padding-left: 0.5rem; }
/* Expandable detail rows */
.detail-toggle { cursor: pointer; color: var(--accent); font-size: 0.72rem; font-weight: 600; user-select: none; white-space: nowrap; }
.detail-toggle:hover { text-decoration: underline; }
tr.detail-row td { background: var(--bg); padding: 0.75rem 1rem; border-bottom: 1px solid var(--border); }
tr.detail-row[hidden] { display: none; }
.detail-box { display: flex; flex-direction: column; gap: 0.5rem; }
.detail-item { border: 1px solid var(--border); border-radius: 6px; overflow: hidden; }
.detail-item-hdr { display: flex; align-items: center; gap: 0.5rem; padding: 0.4rem 0.6rem; background: var(--surface); border-bottom: 1px solid var(--border); font-size: 0.78rem; }
.detail-item-hdr .tool-name { font-family: var(--mono); font-weight: 700; }
.detail-item-hdr .tool-status { font-size: 0.68rem; padding: 1px 6px; border-radius: 3px; font-weight: 600; }
.detail-item-body { padding: 0; }
.detail-pre { margin: 0; padding: 0.5rem 0.6rem; font-family: var(--mono); font-size: 0.72rem; line-height: 1.5; white-space: pre-wrap; word-break: break-all; max-height: 320px; overflow: auto; background: var(--surface); }
.detail-label { font-size: 0.68rem; font-weight: 700; color: var(--muted); padding: 0.3rem 0.6rem 0; text-transform: uppercase; letter-spacing: 0.5px; }
"""


def render_integrity(integrity):
    """P0.4: Trace Integrity 面板 — 自检 reconcile 后一致性"""
    if not integrity:
        return ''
    ok = integrity.get("ok", False)
    checks = integrity.get("checks", []) or []
    banner_cls = "ok" if ok else ""
    banner_icon = "[OK]" if ok else "[FAIL]"
    banner_text = "所有指标一致，trace 数据可信" if ok else "检测到不一致：见下方红色标记，trace 数据可能不可信"
    banner = f'<div class="integrity-banner {banner_cls}"><strong>{banner_icon}</strong> {banner_text}</div>'

    cells_html = ""
    for c in checks:
        c_ok = c.get("ok", False)
        dot_cls = "ok" if c_ok else "fail"
        name = esc(c.get("name", "?"))
        # 优先展示关键字段：aggregate vs parts_sum / expected vs actual / terminal_records 等
        values_parts = []
        if "expected" in c and "actual" in c:
            values_parts.append(f"expected={c.get('expected')} actual={c.get('actual')}")
        if "aggregate" in c and "parts_sum" in c:
            values_parts.append(f"aggregate={c.get('aggregate')} parts_sum={c.get('parts_sum')}")
        if "aggregate" in c and "terminal_records" in c:
            values_parts.append(f"aggregate={c.get('aggregate')} terminal={c.get('terminal_records')} non_terminal={c.get('non_terminal_records', 0)}")
        if "root" in c and "session_sum" in c:
            values_parts.append(f"root={c.get('root')} session_sum={c.get('session_sum')}")
        if "aggregate" in c and "span_sum" in c:
            values_parts.append(f"aggregate={c.get('aggregate')} span_sum={c.get('span_sum')}")
        if "trace_ms" in c:
            values_parts.append(f"trace_ms={c.get('trace_ms')}")
        values = esc(" | ".join(values_parts))
        cells_html += f'<div class="integrity-cell"><span class="dot {dot_cls}"></span><span class="name">{name}</span><span class="values">{values}</span></div>'

    # 如果有 non_terminal_sample 且整体不 ok，额外展示前几条卡住的 tool
    sample_html = ""
    if not ok:
        sample_blocks = []
        for c in checks:
            sample = c.get("non_terminal_sample") or []
            if sample:
                sample_blocks.append(f'<div style="margin-top:0.75rem;font-size:0.78rem;color:var(--danger)"><strong>{esc(c.get("name"))} 样本（卡在非终态的 tool）:</strong></div>')
                for s in sample:
                    sample_blocks.append(f'<div class="mono" style="font-size:0.74rem;color:var(--muted);padding-left:1rem">- status={esc(s.get("status"))} tool={esc(s.get("tool"))} call_id={esc(s.get("call_id"))}</div>')
        sample_html = "".join(sample_blocks)

    section = f'''
<div class="section" id="integrity">
  <div class="section-header"><h2>Trace Integrity</h2><span class="tag tag-tools">{"全通过" if ok else "有不一致"}</span></div>
  {banner}
  <div class="integrity-grid">{cells_html}</div>
  {sample_html}
</div>
'''
    return section


def compute_span_range(spans):
    """计算 span 活跃范围（首个 span start 到末个 span end）"""
    if not spans:
        return 0, 0
    starts = [s.get("start", 0) or 0 for s in spans]
    ends = [s.get("end", 0) or 0 for s in spans]
    return min(starts), max(ends)


def render_time_breakdown(tb, mask_gap=False):
    """P2.9: Time Breakdown — 把 trace 总耗时拆成 LLM 墙钟 / Reasoning / Tool / Gap
    mask_gap=True 时屏蔽 Gap 段，堆叠条总量 = LLM 墙钟"""
    if not tb:
        return '<div style="color:var(--muted)">无 Time Breakdown 数据（旧 trace.json）</div>'
    total_full = tb.get("total_ms", 0) or 1
    llm_wall = tb.get("llm_wall_ms", 0)
    reasoning = tb.get("reasoning_ms", 0)
    tool = tb.get("tool_ms", 0)
    gap = tb.get("gap_ms", 0)
    api_other = max(0, llm_wall - reasoning - tool)
    if mask_gap:
        total = llm_wall if llm_wall > 0 else 1
        segs = [
            ("Reasoning", reasoning, "var(--purple)"),
            ("Tool", tool, "var(--warning)"),
            ("API/Other", api_other, "var(--muted)"),
        ]
        hint = '<div style="font-size:0.75rem;color:var(--muted);margin-bottom:0.5rem">已屏蔽 Gap（{}，占总耗时 {:.1f}%）。堆叠条总量 = LLM 墙钟。Tool 通常在 LLM step 内执行，是 llm_wall 的子集。</div>'.format(fmt_ms(gap), gap / total_full * 100)
        summary = f'<div style="font-size:0.82rem;color:var(--muted);margin-top:0.5rem"><strong>活跃时长:</strong> {fmt_ms(llm_wall)} &nbsp; <strong>Reasoning:</strong> {fmt_ms(reasoning)} ({reasoning / total * 100:.1f}%) &nbsp; <strong>Tool:</strong> {fmt_ms(tool)} ({tool / total * 100:.1f}%) &nbsp; <strong>API/Other:</strong> {fmt_ms(api_other)} ({api_other / total * 100:.1f}%)</div>'
    else:
        total = total_full
        segs = [
            ("Reasoning", reasoning, "var(--purple)"),
            ("Tool", tool, "var(--warning)"),
            ("API/Other", api_other, "var(--muted)"),
            ("Gap", gap, "var(--border)"),
        ]
        hint = '<div style="font-size:0.75rem;color:var(--muted);margin-bottom:0.5rem">LLM 墙钟含 Reasoning + Tool + API/网络开销；Gap = 步骤间空隙。Tool 通常在 LLM step 内执行，是 llm_wall 的子集。</div>'
        summary = f'<div style="font-size:0.82rem;color:var(--muted);margin-top:0.5rem"><strong>总耗时:</strong> {fmt_ms(total)} &nbsp; <strong>LLM 墙钟:</strong> {fmt_ms(llm_wall)} ({llm_wall / total * 100:.1f}%) &nbsp; <strong>Gap:</strong> {fmt_ms(gap)} ({gap / total * 100:.1f}%)</div>'
    bar = '<div class="breakdown-bar">'
    legend = '<div class="breakdown-legend">'
    for name, ms, color in segs:
        pct = ms / total * 100 if total > 0 else 0
        bar += f'<div class="breakdown-seg" style="width:{max(pct,0.5):.1f}%;background:{color}">{fmt_ms(ms) if pct > 8 else ""}</div>'
        legend += f'<span><span class="dot" style="background:{color}"></span>{name} {fmt_ms(ms)}</span>'
    bar += '</div>'
    legend += '</div>'
    return hint + bar + legend + summary


def render_context_footprint(cf, steps):
    """P2.10: 上下文足迹 — 模型 context 膨胀趋势"""
    if not cf:
        return '<div style="color:var(--muted)">无上下文足迹数据（旧 trace.json）</div>'
    # 指标卡片
    cards = [
        ("峰值上下文", fmt_tokens(cf.get("peak_context", 0)), "var(--accent)"),
        ("平均上下文", fmt_tokens(cf.get("avg_context", 0)), "var(--cyan)"),
        ("新增输入", fmt_tokens(cf.get("fresh_input", 0)), "var(--success)"),
        ("缓存上下文", fmt_tokens(cf.get("cached_context", 0)), "var(--cyan)"),
        ("缓存命中率", f"{cf.get('cache_hit_ratio', 0)*100:.1f}%", "var(--purple)"),
        ("上下文增长", f"+{fmt_tokens(cf.get('context_growth', 0))}", "var(--warning)"),
    ]
    cards_html = '<div class="context-grid">'
    for label, num, color in cards:
        cards_html += f'<div class="context-card"><div class="num" style="color:{color}">{num}</div><div class="label">{label}</div></div>'
    cards_html += '</div>'
    # per-step context sparkline
    sparkline = '<div class="context-sparkline">'
    max_ctx = max((s.get("context_tokens", 0) for s in steps), default=1) or 1
    for s in steps:
        ctx_t = s.get("context_tokens", 0)
        h = ctx_t / max_ctx * 100 if max_ctx > 0 else 0
        growth = s.get("context_growth", 0)
        cls = " growth" if growth > 1000 else ""
        sparkline += f'<div class="bar{cls}" style="height:{h:.1f}%" title="步骤 {s.get("step_index","?")}: {fmt_tokens(ctx_t)} (增长 {growth:+})"></div>'
    sparkline += '</div>'
    sparkline_axis = '<div style="display:flex;justify-content:space-between;font-size:0.68rem;color:var(--muted);font-family:var(--mono);margin-bottom:0.5rem"><span>步骤 1</span><span>上下文膨胀趋势（黄条 = 增量超 1K）</span><span>步骤 N</span></div>'
    largest = cf.get("largest_growth_step")
    largest_html = ""
    if largest:
        largest_html = f'<div style="font-size:0.82rem;color:var(--muted)"><strong>最大膨胀步:</strong> 步骤 #{largest.get("step_index","?")} (+{fmt_tokens(largest.get("growth",0))})</div>'
    return cards_html + sparkline_axis + sparkline + largest_html


def render_session_timeline(sessions, trace_start, trace_end, mask_gap=False):
    """P2.12: Main Agent + SubAgent 嵌套时间线"""
    if not sessions:
        return '<div style="color:var(--muted)">无 session 数据</div>'
    if mask_gap:
        span_starts = [s.get("start_ts") or trace_start for s in sessions]
        span_ends = [s.get("end_ts") or trace_end for s in sessions]
        chart_start = min(span_starts) if span_starts else (trace_start or 0)
        chart_end = max([e or 0 for e in span_ends]) if span_ends else (trace_end or 0)
        total = (chart_end - chart_start) or 1
    else:
        total = (trace_end or 1) - (trace_start or 0) or 1
        chart_start = trace_start
    # 按 start_ts 排序，root 在前，child 按 start_ts 紧跟其 parent
    sorted_sess = sorted(sessions, key=lambda s: (s.get("start_ts") or 0, 0 if s.get("role") == "main" else 1))
    colors = ["var(--accent)", "var(--purple)", "var(--cyan)", "var(--warning)", "var(--success)"]
    html = '<div class="timeline-nested">'
    for i, s in enumerate(sorted_sess):
        sid = s.get("sessionId", s.get("session_id", "?"))
        role = s.get("role", "?")
        start = s.get("start_ts") or s.get("start_ts") or trace_start
        end = s.get("end_ts") or trace_end
        dur = (end or start) - start
        if dur <= 0:
            dur = 0
        left_pct = (start - chart_start) / total * 100 if chart_start else 0
        width_pct = dur / total * 100 if total else 0
        color = colors[i % len(colors)]
        role_zh = {"main": "主", "child": "子"}.get(role, role)
        title = s.get("title") or ""
        indent = 0 if role == "main" else 2
        label = f'{"&nbsp;" * indent}[{role_zh}] {esc(str(sid)[-16:])}'
        if title:
            label += f' <span style="color:var(--muted)">{esc(title[:20])}</span>'
        tool_count = s.get("toolCount", s.get("tool_count", 0))
        html += f'<div class="timeline-row"><div class="timeline-label" style="width:200px" title="{esc(sid)}">{label}</div><div class="timeline-track"><div class="timeline-bar" style="left:{left_pct:.1f}%;width:{max(width_pct,1):.1f}%;background:{color}">{fmt_ms(dur)} | {tool_count} tool</div></div><div class="timeline-time">{fmt_ms(dur)}</div></div>'
    html += '</div>'
    gap_note = ""
    if mask_gap:
        gap_note = f'<div style="font-size:0.75rem;color:var(--muted);margin-top:0.25rem">已屏蔽 Gap，时间线范围 = session 活跃区间（{fmt_ms(total)}）</div>'
    hint = '<div style="font-size:0.75rem;color:var(--muted);margin-bottom:0.5rem">主 Agent（[主]）在顶部，子 Agent（[子]）缩进排列。条形长度 = session 活跃时长。</div>'
    return hint + html + gap_note


def render_slowest(steps, tools, spans):
    """P2.11: Slowest Top3 — 慢 LLM step / 慢 tool / 慢 span"""
    # Slowest LLM steps by wall_ms
    slow_steps = sorted(steps, key=lambda s: -(s.get("wall_ms", 0) or (s.get("end_observed", 0) - s.get("start_observed", 0))))[:3]
    steps_html = ""
    for s in slow_steps:
        wall = s.get("wall_ms")
        if wall is None:
            wall = (s.get("end_observed", 0) - s.get("start_observed", 0)) if s.get("end_observed") else 0
        reason = (s.get("reason") or "-")[:24]
        steps_html += f'<div class="slowest-item"><span class="name">#{s.get("step_index","?")} {esc(reason)}</span><span class="val">{fmt_ms(wall)}</span></div>'

    # Slowest tools by duration_ms
    tool_list = []
    for t in tools:
        tool = t.get("tool", t)
        dur = tool.get("duration_ms")
        if dur is None:
            tm = (tool.get("state") or {}).get("time") or {}
            dur = (tm.get("end", 0) - tm.get("start", 0)) if tm.get("start") and tm.get("end") else 0
        tool_list.append((tool.get("tool", "?"), dur, (tool.get("state") or {}).get("status", "?")))
    slow_tools = sorted(tool_list, key=lambda x: -x[1])[:3]
    tools_html = ""
    for name, dur, status in slow_tools:
        tools_html += f'<div class="slowest-item"><span class="name">{esc(name[:20])}</span><span class="val">{fmt_ms(dur)}</span></div>'

    # Slowest spans by wall_ms
    span_list = []
    for s in spans:
        wall = (s.get("end", 0) or 0) - (s.get("start", 0) or 0)
        span_list.append((s.get("name", "?"), wall))
    slow_spans = sorted(span_list, key=lambda x: -x[1])[:3]
    spans_html = ""
    for name, wall in slow_spans:
        spans_html += f'<div class="slowest-item"><span class="name">{esc(name[:24])}</span><span class="val">{fmt_ms(wall)}</span></div>'

    return f'''
<div class="slowest-grid">
  <div class="slowest-card"><h3>慢 LLM 步骤 (wall)</h3>{steps_html}</div>
  <div class="slowest-card"><h3>慢工具 (duration)</h3>{tools_html}</div>
  <div class="slowest-card"><h3>慢 Span (wall)</h3>{spans_html}</div>
</div>
'''


def render_token_breakdown(tokens):
    t = tokens or {}
    total = sum([t.get("input", 0), t.get("output", 0), t.get("reasoning", 0), t.get("cache_read", 0), t.get("cache_write", 0)])
    if total == 0:
        return '<div style="color:var(--muted)">无 Token 数据</div>'
    segs = [("输入", t.get("input", 0), "#2563eb"), ("输出", t.get("output", 0), "#16a34a"),
            ("推理", t.get("reasoning", 0), "#7c3aed"), ("缓存读取", t.get("cache_read", 0), "#0891b2"),
            ("缓存写入", t.get("cache_write", 0), "#d97706")]
    bar = '<div class="token-bar">'
    legend = '<div class="token-legend">'
    for name, val, color in segs:
        if val <= 0:
            continue
        pct = val / total * 100
        bar += f'<div class="token-seg" style="width:{pct:.1f}%;background:{color}" title="{name}: {fmt_tokens(val)}">{fmt_tokens(val) if pct > 8 else ""}</div>'
        legend += f'<span><span class="dot" style="background:{color}"></span>{name}: <strong>{fmt_tokens(val)}</strong></span>'
    bar += '</div></div>'
    legend += '</div>'
    return bar + legend


def render_span_gantt(spans, trace_start, trace_end, mask_gap=False):
    if not spans:
        return '<div style="color:var(--muted)">无 Span 记录</div>'
    if mask_gap:
        span_start, span_end = compute_span_range(spans)
        total = (span_end or 0) - (span_start or 0)
        chart_start = span_start
    else:
        total = (trace_end or 0) - (trace_start or 0)
        chart_start = trace_start
    if total <= 0:
        return '<div style="color:var(--muted)">无效时长</div>'
    colors = ["#2563eb", "#16a34a", "#7c3aed", "#0891b2", "#d97706", "#dc2626", "#7c3aed", "#0891b2"]
    html = '<div class="gantt">'
    for i, s in enumerate(spans):
        name = s.get("name", "?")
        group = s.get("group", "default")
        start = s.get("start", 0)
        end = s.get("end", start)
        dur = (end or start) - start
        if dur <= 0:
            dur = 0
        left_pct = (start - chart_start) / total * 100 if chart_start else 0
        width_pct = dur / total * 100 if total else 0
        color = colors[i % len(colors)]
        html += f'<div class="gantt-row"><div class="gantt-label" title="{esc(name)}">{esc(name)}</div><div class="gantt-track"><div class="gantt-bar" style="left:{left_pct:.1f}%;width:{max(width_pct,1):.1f}%;background:{color}">{fmt_ms(dur)}</div></div><div class="gantt-time">{fmt_ms(dur)}</div></div>'
    html += '</div>'
    if mask_gap:
        html += f'<div style="font-size:0.75rem;color:var(--muted);margin-top:0.25rem">已屏蔽 Gap，甘特图范围 = span 活跃区间（{fmt_ms(total)}）</div>'
    return html


def render_group_cards(span_groups):
    if not span_groups:
        return '<div style="color:var(--muted)">无 Span 分组</div>'
    html = '<div class="group-grid">'
    for g in span_groups:
        name = g.get("group", "default")
        html += f'<div class="group-card"><h3>{esc(name)}</h3><div class="g-stats"><span>{g.get("span_count", 0)}</span> 个 span <span>{fmt_ms(g.get("wall_ms", 0))}</span> 总时长 <span>{g.get("tool_calls", 0)}</span> 次工具 <span>{fmt_ms(g.get("reasoning_ms", 0))}</span> 推理</div></div>'
    html += '</div>'
    return html


def _format_tool_detail(tool_entry, idx):
    """渲染单个 tool 的 input/output 详情块"""
    tool = tool_entry.get("tool", tool_entry)
    name = tool.get("tool", "?")
    state = tool.get("state", {})
    if not isinstance(state, dict):
        state = {}
    status = state.get("status", "?")
    st_cls = {"completed": "t-pass", "error": "t-fail", "incomplete": "t-incomplete"}.get(status, "t-incomplete")
    st_zh = {"completed": "完成", "error": "失败", "incomplete": "未完成"}.get(status, "未完成")
    dur = tool.get("duration_ms")
    if dur is None:
        time = state.get("time", {})
        if isinstance(time, dict) and time.get("start") and time.get("end"):
            dur = time["end"] - time["start"]
        else:
            dur = 0
    call_id = tool.get("callID", tool.get("call_id", "-"))
    title = state.get("title", "")
    # input
    inp = state.get("input", tool.get("args", ""))
    if isinstance(inp, (dict, list)):
        inp_str = json.dumps(inp, ensure_ascii=False, indent=2)
    else:
        inp_str = str(inp) if inp else ""
    # output
    out = state.get("output", "")
    out_str = str(out) if out else ""
    html = f'<div class="detail-item">'
    hdr = f'<div class="detail-item-hdr"><span class="tool-name">{esc(name)}</span><span class="tool-status {st_cls}">{st_zh}</span><span style="color:var(--muted)">{fmt_ms(dur)}</span>'
    if title:
        hdr += f'<span style="color:var(--muted);font-size:0.72rem">{esc(title[:60])}</span>'
    hdr += f'<span style="color:var(--muted);font-size:0.68rem;margin-left:auto">{esc(str(call_id)[-16:])}</span></div>'
    html += hdr
    html += '<div class="detail-item-body">'
    if inp_str:
        html += f'<div class="detail-label">Input</div><pre class="detail-pre">{esc(inp_str)}</pre>'
    if out_str:
        html += f'<div class="detail-label">Output</div><pre class="detail-pre">{esc(out_str)}</pre>'
    if not inp_str and not out_str:
        html += '<div class="detail-label">无输入输出数据</div>'
    html += '</div></div>'
    return html


def render_llm_steps(steps, tools=None):
    if not steps:
        return '<div style="color:var(--muted)">无 LLM 步骤</div>'
    # 按 step_index 排序，确保顺序
    steps = sorted(steps, key=lambda s: s.get("step_index", 0))
    # 按 messageID 建索引，方便关联 tool
    tool_by_msg = {}
    if tools:
        for t in tools:
            tool = t.get("tool", t)
            mid = tool.get("messageID", "")
            if mid:
                tool_by_msg.setdefault(mid, []).append(t)
    html = '<table><thead><tr><th>#</th><th>原因</th><th>模型</th><th class="num-r">LLM 响应耗时</th><th class="num-r">Reasoning</th><th class="num-r">输入</th><th class="num-r">输出</th><th class="num-r">缓存读取</th><th class="num-r">成本</th><th></th></tr></thead><tbody>'
    for s in steps:
        idx = s.get("step_index", "?")
        reason = s.get("reason", "-")
        model = s.get("model_id", "-")
        tokens = s.get("tokens", {}) or {}
        wall_ms = s.get("wall_ms")
        if wall_ms is None:
            wall_ms = (s.get("end_observed", 0) - s.get("start_observed", 0)) if s.get("end_observed") else 0
        reasoning_ms = s.get("reasoning_ms") or 0
        cost = s.get("cost", 0)
        cache_read = tokens.get("cache", {}).get("read", 0) if isinstance(tokens.get("cache"), dict) else 0
        mid = s.get("message_id", "")
        linked = tool_by_msg.get(mid, [])
        toggle_cell = ""
        detail_row = ""
        if linked:
            row_id = f'llm-step-{idx}-detail'
            toggle_cell = f'<td><span class="detail-toggle" data-target="{row_id}" onclick="toggleDetail(\'{row_id}\')">展开</span></td>'
            detail_html = '<div class="detail-box">'
            for ti, t in enumerate(linked):
                detail_html += _format_tool_detail(t, ti)
            detail_html += '</div>'
            detail_row = f'<tr class="detail-row" id="{row_id}" hidden><td colspan="10">{detail_html}</td></tr>'
        else:
            toggle_cell = '<td style="color:var(--muted);font-size:0.72rem">-</td>'
        html += f'<tr id="llm-step-{idx}"><td class="mono">{idx}</td><td>{esc(reason)}</td><td class="mono">{esc(model)}</td><td class="num-r mono">{fmt_ms(wall_ms)}</td><td class="num-r mono" style="color:var(--purple)">{fmt_ms(reasoning_ms)}</td><td class="num-r mono">{fmt_tokens(tokens.get("input", 0))}</td><td class="num-r mono">{fmt_tokens(tokens.get("output", 0))}</td><td class="num-r mono">{fmt_tokens(cache_read)}</td><td class="num-r mono">{cost}</td>{toggle_cell}</tr>'
        html += detail_row
    html += '</tbody></table>'
    return html


def render_tools(tools):
    if not tools:
        return '<div style="color:var(--muted)">无工具调用</div>'
    html = '<table><thead><tr><th>工具名</th><th>状态</th><th class="num-r">耗时</th><th>时序源</th><th>调用ID</th></tr></thead><tbody>'
    for t in tools:
        tool = t.get("tool", t)
        name = tool.get("tool", "?")
        state = tool.get("state", {})
        status = state.get("status", "?")
        # P1.8: 优先用 reconcile 算好的 duration_ms（含 fallback 逻辑）；旧 trace.json 没有则 fallback 到 state.time
        dur = tool.get("duration_ms")
        dur_source = tool.get("duration_source", "")
        if dur is None:
            time = state.get("time", {}) if isinstance(state, dict) else {}
            dur = 0
            if isinstance(time, dict) and time.get("start") and time.get("end"):
                dur = time["end"] - time["start"]
            dur_source = "state.time" if dur else "none"
        call_id = tool.get("callID", tool.get("call_id", "-"))
        st_cls = {"completed": "t-pass", "error": "t-fail", "incomplete": "t-incomplete"}.get(status, "t-incomplete")
        st_zh = {"completed": "完成", "error": "失败", "incomplete": "未完成"}.get(status, "未完成")
        # 时序源标记：state.time = source 时间（精确）；profiler_observed = fallback（近似）；none = 无数据
        src_cls = {"state.time": "t-pass", "profiler_observed": "t-incomplete", "none": "t-fail"}.get(dur_source, "t-incomplete")
        src_zh = {"state.time": "source", "profiler_observed": "近似", "none": "-"}.get(dur_source, "?")
        html += f'<tr><td class="mono">{esc(name)}</td><td class="{st_cls}">{st_zh}</td><td class="num-r mono">{fmt_ms(dur)}</td><td class="{src_cls}" style="font-size:0.72rem">{src_zh}</td><td class="mono" style="font-size:0.72rem">{esc(str(call_id)[-12:])}</td></tr>'
    html += '</tbody></table>'
    return html


def render_sessions(sessions):
    if not sessions:
        return '<div style="color:var(--muted)">无会话（单会话追踪）</div>'
    html = '<table><thead><tr><th>会话ID</th><th>角色</th><th>标题</th><th class="num-r">步骤</th><th class="num-r">Token</th><th class="num-r">成本</th><th class="num-r">工具</th><th class="num-r">推理</th><th>状态</th></tr></thead><tbody>'
    for s in sessions:
        sid = s.get("sessionId", s.get("session_id", "?"))
        role = s.get("role", "?")
        title = s.get("title") or "-"
        tokens = s.get("tokens", {})
        total_t = sum(tokens.values()) if isinstance(tokens, dict) else 0
        is_idle = s.get("isIdle", s.get("is_idle", False))
        st_label = "空闲" if is_idle else "活跃"
        st_cls = "t-pass" if is_idle else "t-incomplete"
        r_cls = "t-pass" if role == "main" else "t-incomplete"
        role_zh = {"main": "主", "child": "子"}.get(role, role)
        html += f'<tr><td class="mono" style="font-size:0.72rem">{esc(str(sid)[-16:])}</td><td class="{r_cls}">{role_zh}</td><td>{esc(title)}</td><td class="num-r mono">{s.get("llmSteps", s.get("llm_steps", 0))}</td><td class="num-r mono">{fmt_tokens(total_t)}</td><td class="num-r mono">{s.get("cost", 0)}</td><td class="num-r mono">{s.get("toolCount", s.get("tool_count", 0))}</td><td class="num-r mono">{fmt_ms(s.get("reasoningMs", s.get("reasoning_ms", 0)))}</td><td class="{st_cls}">{st_label}</td></tr>'
    html += '</tbody></table>'
    return html


def generate(trace, mask_gap=False):
    trace = trace if isinstance(trace, dict) else {}
    tid = trace.get("trace_id", "?")
    status = trace.get("status", "?")
    t = trace.get("time", {})
    dur = t.get("duration_ms", 0)
    totals = trace.get("totals", {})
    env = trace.get("environment", {})
    tokens = totals.get("tokens", {})
    # 过滤调试/插件基础设施 span（phase.mark / command.complete），只保留业务 span
    _EXCLUDE_SPANS = {"phase.mark", "command.complete"}
    _EXCLUDE_GROUPS = {"phase", "command"}
    spans = [s for s in trace.get("spans", []) if s.get("name") not in _EXCLUDE_SPANS]
    span_groups = [g for g in trace.get("span_groups", []) if g.get("group") not in _EXCLUDE_GROUPS]
    sessions = trace.get("sessions", [])
    steps = trace.get("llm_steps", [])
    # 过滤 trace_mark 工具调用（profiler 基础设施，不是业务工具），从 LLM 步骤详情和慢工具 Top3 中排除
    _raw_tools = trace.get("tools", [])
    tools = []
    for t in _raw_tools:
        tool = t.get("tool", t) if isinstance(t, dict) else t
        name = tool.get("tool", "?") if isinstance(tool, dict) else "?"
        if name != "trace_mark":
            tools.append(t)

    # 过滤纯 trace_mark 的 LLM 步骤（所有 tool 都是 trace_mark 的步骤无业务价值）
    _any_tool_mids = set()   # 有任何 tool 的 message_id
    _real_tool_mids = set()  # 有非 trace_mark tool 的 message_id
    for t in _raw_tools:
        inner = t.get("tool", t) if isinstance(t, dict) else {}
        mid = inner.get("messageID", "") if isinstance(inner, dict) else ""
        name = inner.get("tool", "?") if isinstance(inner, dict) else "?"
        if mid:
            _any_tool_mids.add(mid)
            if name != "trace_mark":
                _real_tool_mids.add(mid)
    _trace_only_mids = _any_tool_mids - _real_tool_mids
    steps = [s for s in trace.get("llm_steps", []) if s.get("message_id", "") not in _trace_only_mids]
    integrity = trace.get("integrity")  # P0.4: reconcile 后自检结果（旧 trace.json 可能没有）
    model = env.get("root_model", {})
    model_str = f"{model.get('providerID', '?')}/{model.get('modelID', '?')}" if model else "-"
    flow_type = trace.get("flow_type", "unknown")
    command = trace.get("command", "")
    status_zh = {"completed": "已完成", "failed": "失败", "aborted": "已中止", "active": "进行中"}.get(status, status)

    # mask_gap: hero 显示活跃时长而非总耗时
    tb = totals.get("time_breakdown", {})
    hero_dur = tb.get("llm_wall_ms", dur) if mask_gap else dur
    hero_dur_label = "活跃时长" if mask_gap else "总时长"
    mask_badge = '<span class="st-badge st-warn" style="margin-left:0.5rem">已屏蔽 Gap</span>' if mask_gap else ''

    html = f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>追踪报告 {esc(tid)}</title>
<style>{render_css()}</style>
</head>
<body>

<nav class="top-nav">
  <div class="logo">流程性能分析器</div>
  <div class="nav-links">
    <a href="#overview">概览</a>
    <a href="#integrity">Trace Integrity</a>
    <a href="#time-breakdown">耗时拆解</a>
    <a href="#context">上下文</a>
    <a href="#tokens">Token 分布</a>
    <a href="#spans">语义时间线</a>
    <a href="#groups">Span 分组</a>
    <a href="#sessions">会话列表</a>
    <a href="#timeline">嵌套时间线</a>
    <a href="#slowest">慢点 Top3</a>
    <a href="#steps">LLM 步骤</a>
    <a href="#tools">工具调用</a>
  </div>
</nav>

<div class="hero">
  <h1>追踪报告</h1>
  <div class="subtitle">{esc(tid)}</div>
  <span class="st-badge {status_class(status)}">{status_zh}</span>
  {f'<span class="st-badge st-warn" style="margin-left:0.5rem">{esc(flow_type)}</span>' if flow_type != "unknown" else ''}
  {mask_badge}
  {f'<span style="font-size:0.8rem;color:var(--muted);margin-left:0.5rem">{esc(command)}</span>' if command else ''}
  <div class="hero-stats">
    <div class="hero-stat"><div class="num">{fmt_ms(hero_dur)}</div><div class="label">{hero_dur_label}</div></div>
    <div class="hero-stat"><div class="num">{len(steps)}</div><div class="label">LLM 步骤</div></div>
    <div class="hero-stat"><div class="num" style="color:var(--purple)">{fmt_ms(totals.get('reasoning_ms', 0))}</div><div class="label">推理时长</div></div>
    <div class="hero-stat"><div class="num" style="color:var(--warning)">{len(tools)}</div><div class="label">工具调用</div></div>
    <div class="hero-stat"><div class="num" style="color:var(--accent)">{fmt_tokens(sum(tokens.values()))}</div><div class="label">Token 总量</div></div>
    <div class="hero-stat"><div class="num" style="color:var(--cyan)">{len(sessions)}</div><div class="label">会话数</div></div>
  </div>
  <div style="font-size:0.82rem;color:var(--muted)">
    <strong>模型:</strong> <span class="mono">{esc(model_str)}</span>
    &nbsp; <strong>会话:</strong> <span class="mono">{esc(trace.get("session_id", "-"))}</span>
    &nbsp; <strong>开始:</strong> <span class="mono">{fmt_ts(t.get("start"))}</span>
    &nbsp; <strong>结束:</strong> <span class="mono">{fmt_ts(t.get("end"))}</span>
  </div>
</div>

{render_integrity(integrity)}

<div class="section" id="time-breakdown">
  <div class="section-header"><h2>耗时拆解</h2><span class="tag tag-span">Time Breakdown</span></div>
  {render_time_breakdown(totals.get("time_breakdown"), mask_gap)}
</div>

<div class="section" id="context">
  <div class="section-header"><h2>上下文足迹</h2><span class="tag tag-tokens">膨胀趋势</span></div>
  {render_context_footprint(totals.get("context_footprint"), steps)}
</div>

<div class="section" id="tokens">
  <div class="section-header"><h2>Token 分布</h2><span class="tag tag-tokens">占比</span></div>
  {render_token_breakdown(tokens)}
</div>

<div class="section" id="spans">
  <div class="section-header"><h2>语义时间线</h2><span class="tag tag-span">甘特图</span></div>
  {render_span_gantt(spans, t.get("start"), t.get("end"), mask_gap)}
</div>

<div class="section" id="groups">
  <div class="section-header"><h2>Span 分组</h2><span class="tag tag-span">聚合统计</span></div>
  {render_group_cards(span_groups)}
</div>

<div class="section" id="sessions">
  <div class="section-header"><h2>会话列表</h2><span class="tag tag-span">{len(sessions)} 个会话</span></div>
  {render_sessions(sessions)}
</div>

<div class="section" id="timeline">
  <div class="section-header"><h2>嵌套时间线</h2><span class="tag tag-span">Main + Sub Agent</span></div>
  {render_session_timeline(sessions, t.get("start"), t.get("end"), mask_gap)}
</div>

<div class="section" id="slowest">
  <div class="section-header"><h2>慢点 Top3</h2><span class="tag tag-tools">性能瓶颈</span></div>
  {render_slowest(steps, tools, spans)}
</div>

<div class="section" id="steps">
  <div class="section-header"><h2>LLM 步骤</h2><span class="tag tag-steps">{len(steps)} 步</span></div>
  {render_llm_steps(steps, tools)}
</div>

<div class="section" id="tools">
  <div class="section-header"><h2>工具调用</h2><span class="tag tag-tools">{len(tools)} 个工具</span></div>
  {render_tools(tools)}
</div>

<script>
function toggleDetail(id) {{
  var row = document.getElementById(id);
  if (!row) return;
  var hidden = row.hasAttribute('hidden');
  if (hidden) {{ row.removeAttribute('hidden'); }} else {{ row.setAttribute('hidden', ''); }}
  var toggle = document.querySelector('[data-target="' + id + '"]');
  if (toggle) {{ toggle.textContent = hidden ? '收起' : '展开'; }}
}}
</script>
</body>
</html>"""
    return html


def main():
    if len(sys.argv) < 2:
        print("用法: py -3 generate_trace_html.py <报告目录> [--show-gap] [--no-open]")
        sys.exit(1)
    trace_dir = sys.argv[1]
    mask_gap = "--show-gap" not in sys.argv
    trace_path = os.path.join(trace_dir, "trace.json")
    if not os.path.exists(trace_path):
        print(f"[错误] {trace_path} 不存在（先跑 rebuild.py）")
        sys.exit(1)
    with open(trace_path, "r", encoding="utf-8") as f:
        trace = json.load(f)
    html_content = generate(trace, mask_gap=mask_gap)
    out_path = os.path.join(trace_dir, "trace.html")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    mode = "含 Gap" if not mask_gap else "已屏蔽 Gap"
    print(f"[OK] {out_path}（{mode}）")
    if "--no-open" not in sys.argv:
        webbrowser.open(f"file:///{out_path.replace(os.sep, '/')}")
        print("[INFO] 已在浏览器打开")


if __name__ == "__main__":
    main()

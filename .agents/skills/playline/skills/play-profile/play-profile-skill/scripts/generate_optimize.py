# -*- coding: utf-8 -*-
"""
play-profile-skill optimize 主脚本

基于 report 生成的 HTML 报告（解析内嵌 profile-meta JSON）或直接读 trace 目录的
trace.json，分析性能瓶颈、耗时占比、历史回归（vs runs.jsonl 同 flow_type P50/P95），
按规则生成优化建议，套用 optimize.html.template 渲染优化分析 HTML。

用法:
  # input 可选；不传时自动扫 reports/ 找最新 *-report-*.html
  py -3 generate_optimize.py [--out <path>] [--no-open]
  # 显式指定 input（HTML 报告路径 或 trace 目录名）
  py -3 generate_optimize.py <报告.html | trace目录名> [--out <path>] [--no-open]
  py -3 generate_optimize.py accept-build-report-20260825-100000.html
  py -3 generate_optimize.py testverify_2026082401
"""

import argparse
import glob
import json
import os
import re
import statistics
import sys
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common

_BJT = timezone(timedelta(hours=8))

META_RE = re.compile(r'<script[^>]*id="profile-meta"[^>]*>(.*?)</script>', re.DOTALL)


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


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


def load_meta_from_html(path):
    """从 report HTML 解析内嵌 profile-meta JSON。返回 (data, error)。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            html = f.read()
    except Exception as e:
        return None, "读取 HTML 失败 %s: %s" % (path, e)
    m = META_RE.search(html)
    if not m:
        return None, "HTML 中未找到内嵌 profile-meta JSON（该报告可能非 play-profile report 生成）"
    try:
        return json.loads(m.group(1)), None
    except json.JSONDecodeError as e:
        return None, "解析 profile-meta JSON 失败: %s" % e


def load_meta_from_dir(name):
    """从 trace 目录名读 trace.json 提取 meta。返回 (data, dir_path, error)。"""
    d = name if os.path.isabs(name) else os.path.join(common.PROFILER_BASE, name)
    if not os.path.isdir(d):
        # 尝试当作相对路径拼
        d2 = os.path.join(os.getcwd(), name)
        if os.path.isdir(d2):
            d = d2
        else:
            return None, None, "目录不存在: %s" % name
    tj = os.path.join(d, "trace.json")
    trace, err = common.load_trace_json(tj)
    if err:
        return None, d, err
    # 从 trace 构造 meta（与 common.build_context 的 meta_json 对齐）
    t = trace.get("time", {}) or {}
    totals = trace.get("totals", {}) or {}
    tokens = totals.get("tokens", {}) or {}
    spans = common._filter_spans(trace.get("spans", []))
    steps = trace.get("llm_steps", []) or []
    # P3.1: 给每个 step 注入 session_id / session_role / session_title（兼容老 trace fallback）
    common._attach_session_to_steps(steps, trace)
    # 计价：从 trace.json 现算（HTML 解析时使用 build_context 已写入的 cost_detail）
    pricing = common.load_pricing()
    cost_data = common.calc_trace_cost(trace, pricing, steps_override=steps) if pricing else None
    if cost_data and cost_data.get("configured"):
        cost_val = cost_data.get("total", 0)
        cost_detail_obj = {
            "total": cost_data.get("total", 0),
            "input_cost": cost_data.get("input_cost", 0),
            "cache_read_cost": cost_data.get("cache_read_cost", 0),
            "cache_write_cost": cost_data.get("cache_write_cost", 0),
            "output_cost": cost_data.get("output_cost", 0),
            "configured": True,
            "exchange_rate": cost_data.get("exchange_rate", 1.0),
            "by_model": {k: {"total": v.get("total", 0), "input": v.get("input", 0),
                              "output": v.get("output", 0), "reasoning": v.get("reasoning", 0),
                              "cache_read": v.get("cache_read", 0), "cache_write": v.get("cache_write", 0)}
                          for k, v in (cost_data.get("by_model") or {}).items()},
        }
    else:
        cost_val = totals.get("cost", 0)
        cost_detail_obj = {
            "total": 0, "input_cost": 0, "cache_read_cost": 0, "cache_write_cost": 0,
            "output_cost": 0, "configured": False, "exchange_rate": 1.0,
        }
    meta = {
        "trace_id": trace.get("trace_id", "?"),
        "flow_type": trace.get("flow_type", "unknown"),
        "status": trace.get("status", "?"),
        "command": trace.get("command", ""),
        "duration_ms": t.get("duration_ms", 0),
        "totals": {
            "llm_steps": totals.get("llm_steps", len(steps)),
            "reasoning_ms": totals.get("reasoning_ms", 0),
            "tool_count": totals.get("tool_count", 0),
            "tool_ms": totals.get("tool_ms", 0),
            "tokens": tokens,
            "cost": cost_val,
            "cost_detail": cost_detail_obj,
            "retry_count": totals.get("retry_count", 0),
            "compaction_count": totals.get("compaction_count", 0),
            "time_breakdown": totals.get("time_breakdown", {}) or {},
            "context_footprint": totals.get("context_footprint", {}) or {},
        },
        "phase": trace.get("command", "") or trace.get("flow_type", "unknown"),
        "spans": [{"name": s.get("name"), "start": s.get("start"), "end": s.get("end"),
                   "tool_calls": s.get("tool_calls", 0), "reasoning_ms": s.get("reasoning_ms", 0)}
                  for s in spans],
        "slowest_steps": [{"step_index": s.get("step_index"), "reason": s.get("reason"),
                            "wall_ms": s.get("wall_ms") or ((s.get("end_observed", 0) - s.get("start_observed", 0)) if s.get("end_observed") else 0),
                            "session_id": s.get("session_id"),
                            "session_role": s.get("session_role"),
                            "session_title": s.get("session_title")}
                           for s in sorted(steps, key=lambda x: -(x.get("wall_ms", 0) or ((x.get("end_observed", 0) - x.get("start_observed", 0)) if x.get("end_observed") else 0)))[:3]],
        "src_dirs": os.path.basename(d),
    }
    return meta, d, None


# ==================== 分析 ====================

def compute_history(meta):
    """读 runs.jsonl，取同 flow_type 的 P50/P95/Avg 做历史回归。"""
    runs = common.load_runs()
    ft = meta.get("flow_type", "unknown")
    group = [r for r in runs if r.get("flow_type") == ft]
    if len(group) < 2:
        return None
    durations = [r.get("duration_ms", 0) for r in group]
    tokens_list = [sum(r.get("tokens", {}).values()) for r in group]
    reasoning = [r.get("reasoning_ms", 0) for r in group]
    tools = [r.get("tool_count", 0) for r in group]
    return {
        "flow_type": ft,
        "count": len(group),
        "dur_p50": percentile(durations, 50),
        "dur_p95": percentile(durations, 95),
        "dur_avg": statistics.mean(durations) if durations else 0,
        "tok_avg": statistics.mean(tokens_list) if tokens_list else 0,
        "reasoning_avg": statistics.mean(reasoning) if reasoning else 0,
        "tool_avg": statistics.mean(tools) if tools else 0,
        "last_ts": max(r.get("ts", 0) for r in group),
    }


def analyze(meta, hist):
    """瓶颈 + 占比 + 规则式建议。返回 context dict。"""
    totals = meta.get("totals", {}) or {}
    dur = meta.get("duration_ms", 0) or 0
    tb = totals.get("time_breakdown", {}) or {}
    cf = totals.get("context_footprint", {}) or {}
    tokens = totals.get("tokens", {}) or {}
    reasoning_ms = totals.get("reasoning_ms", 0)
    tool_ms = totals.get("tool_ms", 0)
    tool_count = totals.get("tool_count", 0)
    llm_steps = totals.get("llm_steps", 0)
    retry_count = totals.get("retry_count", 0)
    compaction_count = totals.get("compaction_count", 0)
    cost = totals.get("cost", 0)
    cost_detail = totals.get("cost_detail") or {}
    if cost_detail.get("configured"):
        cost_total_str = common.fmt_money(cost_detail.get("total", 0))
    elif cost:
        cost_total_str = common.fmt_money(cost)
    else:
        cost_total_str = "¥—"

    total_full = tb.get("total_ms", dur) or 1
    llm_wall = tb.get("llm_wall_ms", dur) or 0
    gap = tb.get("gap_ms", 0) or 0
    api_other = max(0, llm_wall - reasoning_ms - tool_ms)

    reasoning_pct = reasoning_ms / total_full * 100 if total_full else 0
    tool_pct = tool_ms / total_full * 100 if total_full else 0
    gap_pct = gap / total_full * 100 if total_full else 0
    api_pct = api_other / total_full * 100 if total_full else 0
    tokens_total = sum(tokens.values()) if isinstance(tokens, dict) else 0
    context_growth = cf.get("context_growth", 0) or 0

    # 慢点 Top3
    slow_steps = meta.get("slowest_steps", []) or []
    slow_spans = sorted(meta.get("spans", []) or [],
                        key=lambda s: -((s.get("end", 0) or 0) - (s.get("start", 0) or 0)))[:3]

    # 历史回归
    hist_html = ""
    regression_note = ""
    if hist:
        dur_p50 = hist["dur_p50"]
        dur_p95 = hist["dur_p95"]
        # delta vs P50
        if dur_p50:
            dur_delta_pct = (dur - dur_p50) / dur_p50 * 100
            cls = "var(--success)" if dur_delta_pct < 0 else "var(--danger)"
            reg_label = "优于 P50" if dur_delta_pct < 0 else "劣于 P50"
            reg_delta = "%+.1f%%" % dur_delta_pct
        else:
            cls = "var(--muted)"
            reg_label = "无对比"
            reg_delta = "-"
        regression_note = "vs 同 flow_type（%s）历史 %d 次：P50=%s / P95=%s / Avg=%s；本次 %s %s" % (
            hist["flow_type"], hist["count"], common.fmt_ms(dur_p50),
            common.fmt_ms(dur_p95), common.fmt_ms(hist["dur_avg"]), reg_label, reg_delta)
        hist_html = '''<table><thead><tr><th>指标</th><th class="num-r">本次</th><th class="num-r">P50</th><th class="num-r">P95</th><th class="num-r">平均</th><th>判定</th></tr></thead><tbody>
<tr><td>总耗时</td><td class="num-r mono">%s</td><td class="num-r mono">%s</td><td class="num-r mono">%s</td><td class="num-r mono">%s</td><td style="color:%s">%s</td></tr>
<tr><td>Token 总量</td><td class="num-r mono">%s</td><td class="num-r mono">-</td><td class="num-r mono">-</td><td class="num-r mono">%s</td><td>-</td></tr>
<tr><td>工具数</td><td class="num-r">%d</td><td class="num-r mono">-</td><td class="num-r mono">-</td><td class="num-r mono">%.1f</td><td>-</td></tr>
<tr><td>推理时长</td><td class="num-r mono">%s</td><td class="num-r mono">-</td><td class="num-r mono">-</td><td class="num-r mono">%s</td><td>-</td></tr>
</tbody></table>''' % (
            common.fmt_ms(dur), common.fmt_ms(dur_p50), common.fmt_ms(dur_p95), common.fmt_ms(hist["dur_avg"]),
            cls, reg_delta,
            common.fmt_tokens(tokens_total), common.fmt_tokens(hist["tok_avg"]),
            tool_count, hist["tool_avg"],
            common.fmt_ms(reasoning_ms), common.fmt_ms(hist["reasoning_avg"]))
    else:
        regression_note = "runs.jsonl 中无同 flow_type（%s）的足够历史记录（需 ≥2 次），无法做历史回归" % meta.get("flow_type", "unknown")
        hist_html = '<div class="desc">%s</div>' % common.esc(regression_note)

    # 规则式建议
    recs = []
    if retry_count > 0:
        recs.append(("Immediate", "检测到 %d 次重试（retry_count），排查不稳定工具调用，检查网络/参数合法性" % retry_count,
                     "减少重试可降低 %s 量级耗时" % common.fmt_ms(retry_count * 5000)))
    if gap_pct > 30:
        recs.append(("High", "Gap 占比 %.1f%%（步骤间等待过多），排查阶段间空转、子 Agent 串行化可并行项" % gap_pct,
                     "并行化可节省 ~%s" % common.fmt_ms(gap * 0.5)))
    if reasoning_pct > 60:
        recs.append(("High", "Reasoning 占比 %.1f%%（推理过重），精简 prompt、拆分大步骤、减少无效上下文" % reasoning_pct,
                     "精简 prompt 可减少 ~%s 推理" % common.fmt_ms(reasoning_ms * 0.2)))
    if tool_count > 50:
        recs.append(("Medium", "工具调用 %d 次（偏多），合并同类工具、减少重复 read/grep" % tool_count,
                     "合并可减少 ~%d 次调用" % (tool_count // 5)))
    if context_growth > 50000:
        recs.append(("Medium", "上下文增长 %s（膨胀明显），启用 compaction、分段处理、压缩历史步骤" % common.fmt_tokens(context_growth),
                     "压缩可降低后续步骤 token 成本"))
    if compaction_count > 0:
        recs.append(("Low", "已发生 %d 次 compaction，注意上下文压缩可能丢失关键信息，复盘被压缩内容" % compaction_count,
                     "信息完整性需人工复核"))
    for s in slow_steps[:1]:
        wall = s.get("wall_ms", 0) or 0
        if wall > 120000:
            recs.append(("Medium", "最慢 LLM 步骤 #%s（%s）耗时 %s，拆分该步骤或优化其 prompt" % (
                s.get("step_index", "?"), common.esc((s.get("reason") or "-")[:20]), common.fmt_ms(wall)),
                         "拆分可降单步耗时"))
    for s in slow_spans[:1]:
        wall = (s.get("end", 0) or 0) - (s.get("start", 0) or 0)
        if wall > 60000:
            recs.append(("High", "最慢 span「%s」耗时 %s，定位该阶段瓶颈（工具/编译/网络）" % (
                common.esc((s.get("name") or "?")), common.fmt_ms(wall)),
                         "优化该 span 可直接缩短总耗时"))
    if hist and dur > hist["dur_p95"]:
        recs.append(("High", "本次耗时 %s 劣于历史 P95（%s），存在回归，对比近期变更定位劣化点" % (
            common.fmt_ms(dur), common.fmt_ms(hist["dur_p95"])),
                     "定位回归可恢复到 P95 水平"))
    # 占比堆叠条
    segs = [("Reasoning", reasoning_ms, "var(--purple)"),
            ("Tool", tool_ms, "var(--warning)"),
            ("API/Other", api_other, "var(--muted)"),
            ("Gap", gap, "var(--border)")]
    bar = '<div class="bar-container">'
    legend = '<div class="bar-legend">'
    for name, ms, color in segs:
        pct = ms / total_full * 100 if total_full else 0
        bar += '<div class="bar-seg" style="width:%.1f%%;background:%s">%s</div>' % (max(pct, 0.5), color, common.fmt_ms(ms) if pct > 8 else "")
        legend += '<span><span class="dot" style="background:%s"></span>%s %s (%.1f%%)</span>' % (color, name, common.fmt_ms(ms), pct)
    bar += '</div>'
    legend += '</div>'

    # 成本洞察 section
    cost_insight_html = ""
    cost_rec_added = False
    if cost_detail.get("configured"):
        cd_total = cost_detail.get("total", 0)
        cd_input = cost_detail.get("input_cost", 0)
        cd_cache_read = cost_detail.get("cache_read_cost", 0)
        cd_cache_write = cost_detail.get("cache_write_cost", 0)
        cd_output = cost_detail.get("output_cost", 0)
        rate = cost_detail.get("exchange_rate", 1.0)
        # 缓存命中率（来自 tokens）
        total_input = float(tokens.get("input", 0) or 0)
        total_cache_read = float(tokens.get("cache_read", 0) or 0)
        sum_in = total_input + total_cache_read
        cache_ratio = (total_cache_read / sum_in * 100) if sum_in else 0
        # 无缓存估算：把 cache_read 当 input 全价计费
        p_input = cd_input / total_input if total_input else 0  # 推算单价（人民币/1M）
        # 用单价反算
        # 直接用 no_cache_input = (total_input + total_cache_read) * p_input / 1M
        no_cache_input = (total_input + total_cache_read) * (cd_input * 1000000.0 / total_input if total_input else 0) / 1000000.0
        no_cache_total = no_cache_input + cd_cache_write + cd_output
        saved = no_cache_total - cd_total
        # 历史对比
        cost_hist_note = ""
        if hist and "cost_avg" in hist and hist.get("cost_avg"):
            cost_delta_pct = (cd_total - hist["cost_avg"]) / hist["cost_avg"] * 100 if hist["cost_avg"] else 0
            cls_c = "var(--success)" if cost_delta_pct < 0 else "var(--danger)"
            cost_hist_note = ('<div class="desc" style="margin-top:0.5rem">vs 同 flow_type 历史平均 %s：本次 %s（%+.1f%%）</div>' % (
                common.fmt_money(hist["cost_avg"]), common.fmt_money(cd_total), cost_delta_pct))
        cost_insight_html = '''<div class="context-grid">
<div class="context-card"><div class="num" style="color:var(--danger)">%s</div><div class="label">实际成本</div></div>
<div class="context-card"><div class="num" style="color:var(--success)">%s</div><div class="label">无缓存估算</div></div>
<div class="context-card"><div class="num" style="color:var(--success)">%s</div><div class="label">缓存为您省下</div></div>
<div class="context-card"><div class="num" style="color:var(--purple)">%.1f%%</div><div class="label">缓存命中率</div></div>
</div>
<table><thead><tr><th>项目</th><th class="num-r">金额</th><th class="num-r">占比</th></tr></thead><tbody>
<tr><td>输入</td><td class="num-r mono">%s</td><td class="num-r mono">%.1f%%</td></tr>
<tr><td>缓存读</td><td class="num-r mono">%s</td><td class="num-r mono">%.1f%%</td></tr>
<tr><td>缓存写</td><td class="num-r mono">%s</td><td class="num-r mono">%.1f%%</td></tr>
<tr><td>输出（含 reasoning）</td><td class="num-r mono">%s</td><td class="num-r mono">%.1f%%</td></tr>
<tr style="border-top:2px solid var(--border)"><td><strong>合计</strong></td><td class="num-r mono" style="color:var(--danger);font-weight:700">%s</td><td class="num-r mono">100%%</td></tr>
</tbody></table>
<p class="desc" style="margin-top:0.5rem">汇率 1 USD = %.2f CNY；数据源 pricing.yaml。reasoning 按输出价计费。</p>
%s''' % (
            common.fmt_money(cd_total), common.fmt_money(no_cache_total), common.fmt_money(saved), cache_ratio,
            common.fmt_money(cd_input), (cd_input / cd_total * 100) if cd_total else 0,
            common.fmt_money(cd_cache_read), (cd_cache_read / cd_total * 100) if cd_total else 0,
            common.fmt_money(cd_cache_write), (cd_cache_write / cd_total * 100) if cd_total else 0,
            common.fmt_money(cd_output), (cd_output / cd_total * 100) if cd_total else 0,
            common.fmt_money(cd_total), rate, cost_hist_note)
        # 成本相关规则建议
        if saved > 10:
            recs.append(("Low", "缓存为您省下 %s（命中率 %.1f%%），保持现有 prompt 缓存策略" % (
                common.fmt_money(saved), cache_ratio), "持续监控缓存命中率"))
            cost_rec_added = True
        if cd_total > 50:
            recs.append(("Medium", "本次成本 %s 偏高，考虑切换更便宜模型（如 BF_ULTRA 私有部署 ¥1.008/1M）或精简 prompt" % common.fmt_money(cd_total),
                         "换 BF_ULTRA 可降本 ~%.0f%%" % ((1 - 1.008 / 10.08) * 100)))
            cost_rec_added = True
    else:
        cost_insight_html = '<div class="desc">未配置 pricing.yaml 或模型未命中价格，跳过成本洞察。配置路径：skills/play-profile/play-profile-skill/config/pricing.yaml</div>'

    # 渲染建议列表（cost recs 已在 cost_insight 块内 append，统一渲染）
    if not recs:
        recs.append(("Low", "未触发任何规则阈值，当前性能处于正常区间", "保持现状，持续监控"))
    prio_zh = {"Immediate": "紧急", "High": "高", "Medium": "中", "Low": "低"}
    rec_html = '<div class="rec-list">'
    for prio, text, est in recs:
        rec_html += '<div class="rec-item rec-%s"><span class="rec-prio">%s</span><span class="rec-text">%s</span><div class="rec-est">预期收益：%s</div></div>' % (
            prio, prio_zh.get(prio, prio), common.esc(text), common.esc(est))
    rec_html += '</div>'

    # 慢点 Top3 渲染
    steps_html = ""
    for s in slow_steps:
        wall = s.get("wall_ms", 0) or 0
        # P3.1: 加 session 标签（如果 meta 带 session_title / session_role）
        sess_label = common._short_session_title(s.get("session_title"), s.get("session_role"), max_len=16) if s.get("session_title") or s.get("session_role") else ""
        sess_tag = '<span style="color:var(--muted);font-size:0.68rem;margin-left:0.3rem">[%s]</span>' % common.esc(sess_label) if sess_label else ''
        steps_html += '<div class="slowest-item"><span class="name">#%s %s%s</span><span class="val">%s</span></div>' % (
            s.get("step_index", "?"), common.esc((s.get("reason") or "-")[:24]), sess_tag, common.fmt_ms(wall))
    if not steps_html:
        steps_html = '<div class="desc">无</div>'
    spans_html = ""
    for s in slow_spans:
        wall = (s.get("end", 0) or 0) - (s.get("start", 0) or 0)
        spans_html += '<div class="slowest-item"><span class="name">%s</span><span class="val">%s</span></div>' % (
            common.esc((s.get("name") or "?")[:24]), common.fmt_ms(wall))
    if not spans_html:
        spans_html = '<div class="desc">无</div>'

    flow_type = meta.get("flow_type", "unknown")
    phase = meta.get("phase", flow_type)
    tid = meta.get("trace_id", "?")
    status = meta.get("status", "?")
    status_zh = {"completed": "已完成", "failed": "失败", "aborted": "已中止", "active": "进行中"}.get(status, status)
    src = meta.get("src_dirs", tid)

    return {
        "css": common.render_css(),
        "phase": phase,
        "flow_type": flow_type,
        "tid": tid,
        "status": status,
        "status_zh": status_zh,
        "status_cls": common._status_class(status),
        "src": src,
        "duration": common.fmt_ms(dur),
        "duration_ms": dur,
        "llm_steps": llm_steps,
        "reasoning_ms": common.fmt_ms(reasoning_ms),
        "reasoning_pct": "%.1f%%" % reasoning_pct,
        "tool_count": tool_count,
        "tool_pct": "%.1f%%" % tool_pct,
        "gap_pct": "%.1f%%" % gap_pct,
        "api_pct": "%.1f%%" % api_pct,
        "tokens_total": common.fmt_tokens(tokens_total),
        "cost": cost_total_str,
        "cost_total": cost_total_str,
        "cost_insight": cost_insight_html,
        "context_growth": common.fmt_tokens(context_growth),
        "regression_note": common.esc(regression_note),
        "history_table": hist_html,
        "breakdown_bar": bar + legend,
        "slowest_steps_html": '<div class="slowest-card"><h3>慢 LLM 步骤</h3>%s</div>' % steps_html,
        "slowest_spans_html": '<div class="slowest-card"><h3>慢 Span</h3>%s</div>' % spans_html,
        "recommendations": rec_html,
        "gen_time": common.now_full(),
        "meta_json": json.dumps(meta, ensure_ascii=False),
    }


def _find_latest_report():
    """扫 reports/ 目录下 *-report-*.html，按 mtime 取最新。

    返回最新报告的绝对路径；若无匹配，返回 None。
    """
    reports_dir = common.PROFILER_BASE  # run/profiler-usage-result/
    if not os.path.isdir(reports_dir):
        return None
    # reports 子目录或同目录（兼容旧版直接放 profiler-usage-result/ 下）
    candidates = []
    for sub in (os.path.join(reports_dir, "reports"), reports_dir):
        if not os.path.isdir(sub):
            continue
        for p in glob.glob(os.path.join(sub, "*-report-*.html")):
            # 跳过已有的 optimize 报告（避免 optimize 自己的输出被当成 input）
            if p.lower().endswith("-optimize.html"):
                continue
            try:
                mtime = os.path.getmtime(p)
            except OSError:
                continue
            candidates.append((mtime, p))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0])
    return candidates[-1][1]


def main():
    parser = argparse.ArgumentParser(description="play-profile 优化分析生成器")
    parser.add_argument("input", nargs="?", default=None,
                        help="report 生成的 HTML 报告路径 或 trace 目录名；不传则自动扫 reports/ 找最新 *-report-*.html")
    parser.add_argument("--out", default=None, help="输出 HTML 路径，缺省输入同目录 <原名>-optimize.html")
    parser.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args()

    # 识别输入（不传时自动找最新 report）
    inp = args.input
    if not inp:
        latest = _find_latest_report()
        if not latest:
            print("[错误] 未指定 input，且 reports/ 目录下无 *-report-*.html 报告", file=sys.stderr)
            print("[提示] 先跑: py -3 skills/play-profile/play-profile-skill/scripts/generate_report.py <1-7>", file=sys.stderr)
            return 1
        inp = latest
        print("[input] (auto) 使用最新报告: %s" % inp)
    is_html = inp.lower().endswith(".html") or inp.lower().endswith(".htm")
    input_dir = None
    if is_html:
        html_path = inp if os.path.isabs(inp) else os.path.join(os.getcwd(), inp)
        if not os.path.exists(html_path):
            print("[错误] HTML 报告不存在: %s" % html_path, file=sys.stderr)
            return 1
        meta, err = load_meta_from_html(html_path)
        if err:
            print("[错误] %s" % err, file=sys.stderr)
            return 1
        input_dir = os.path.dirname(os.path.abspath(html_path))
        base_name = os.path.splitext(os.path.basename(html_path))[0]
    else:
        meta, d, err = load_meta_from_dir(inp)
        if err:
            print("[错误] %s" % err, file=sys.stderr)
            print("[提示] 若 trace.json 缺失，跑: py -3 scripts/profiler-usage/rebuild.py <events.jsonl>", file=sys.stderr)
            return 1
        input_dir = d
        base_name = os.path.basename(d.rstrip(os.sep))

    # 历史回归
    hist = compute_history(meta)

    # 分析
    ctx = analyze(meta, hist)

    # 模板
    template_path = os.path.join(common.TEMPLATES_DIR, "optimize.html.template")
    if not os.path.exists(template_path):
        print("[错误] 模板缺失: %s" % template_path, file=sys.stderr)
        return 1

    try:
        html_str = common.render_template(template_path, ctx)
    except FileNotFoundError as e:
        print("[错误] %s" % e, file=sys.stderr)
        return 1

    # 输出
    if args.out:
        out_path = args.out if os.path.isabs(args.out) else os.path.join(os.getcwd(), args.out)
    else:
        out_path = os.path.join(input_dir, "%s-optimize.html" % base_name)
    out_dir = os.path.dirname(out_path)
    if out_dir and not os.path.isdir(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_str)

    print("[完成] 优化分析报告已生成: %s" % out_path)
    print("[指标] %s | %s | Reasoning %s | Tool %s | Gap %s" % (
        ctx["flow_type"], ctx["duration"], ctx["reasoning_pct"], ctx["tool_pct"], ctx["gap_pct"]))
    if hist:
        print("[历史] vs P50/P95（%d 次）" % hist["count"])
    if not args.no_open:
        if common.open_in_browser(out_path):
            print("[完成] 已用默认浏览器打开")
    return 0


if __name__ == "__main__":
    _reconfigure_stdio()
    sys.exit(main())

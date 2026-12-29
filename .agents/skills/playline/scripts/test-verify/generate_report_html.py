# -*- coding: utf-8 -*-
"""
accept-build HTML 报告生成器

读取 report_meta.json + 各 verify 产物 JSON (compile-log / browserlogs /
docker-analysis), 渲染单文件自包含 HTML, 用默认浏览器打开。

设计借鉴 html-effectiveness-skill: 单文件零依赖、CSS 变量 light/dark、
sticky 导航、timeline、filter cards、可搜索错误表、打印样式。

用法:
  py -3 scripts/test-verify/generate_report_html.py \
    --meta run/<module>/report_meta.json \
    [--out <path>] [--repo-root <path>] [--no-open]

输出:
  <meta 同目录>/test_verify_report.html (缺省)
"""
import argparse
import datetime
import html as _html
import json
import os
import re
import sys
import webbrowser


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def esc(text):
    """HTML 转义, None 安全。"""
    if text is None:
        return ""
    return _html.escape(str(text), quote=True)


# lane 字段值 (server/client) 为数据契约, 显示时映射成中文; CSS class 仍用英文值。
LANE_ZH = {"server": "服务器", "client": "客户端"}


def load_json_safe(path, repo_root):
    """安全加载 JSON, 返回 (data_or_None, error_msg_or_None)。"""
    if not path:
        return None, "未指定路径"
    full = path if os.path.isabs(path) else os.path.join(repo_root, path)
    full = os.path.normpath(full)
    if not os.path.exists(full):
        return None, "文件不存在: %s" % full
    try:
        with open(full, "r", encoding="utf-8") as f:
            return json.load(f), None
    except Exception as e:
        return None, "读取失败 %s: %s" % (full, e)


def dedup_compile_errors(errors):
    """按 (file, line, code) 去重, 保留首次出现的 message/column。"""
    seen = set()
    out = []
    for e in errors:
        key = (e.get("file", ""), e.get("line", 0), e.get("code", ""))
        if key in seen:
            continue
        seen.add(key)
        out.append(e)
    return out


def dedup_browserlogs(logs):
    """按 text 去重, 返回 (deduped_list, total_count)。"""
    seen = {}
    order = []
    total = 0
    for log in logs:
        total += 1
        text = log.get("text", "")
        if text not in seen:
            seen[text] = {"text": text, "source": log.get("source", ""), "count": 1}
            order.append(text)
        else:
            seen[text]["count"] += 1
    return [seen[t] for t in order], total


def render_css():
    return """
:root {
  --bg: #fafaf9; --surface: #ffffff; --text: #1c1917; --muted: #78716c;
  --border: #e7e5e4; --accent: #2563eb; --accent-light: #eff6ff;
  --success: #16a34a; --success-light: #dcfce7;
  --warning: #d97706; --warning-light: #fef3c7;
  --danger: #dc2626; --danger-light: #fef2f2;
  --purple: #7c3aed; --purple-light: #ede9fe;
  --radius: 8px; --shadow: 0 1px 3px rgba(0,0,0,0.08);
  --shadow-hover: 0 4px 16px rgba(0,0,0,0.12);
  --font: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif;
  --mono: "SF Mono", "Fira Code", "Fira Mono", Menlo, Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0f0f0f; --surface: #1a1a1a; --text: #e5e5e5; --muted: #a3a3a3;
    --border: #333; --accent-light: #1e293b;
    --success-light: #052e16; --warning-light: #451a03;
    --danger-light: #450a0a; --purple-light: #1e1040;
  }
}
*, *::before, *::after { margin: 0; padding: 0; box-sizing: border-box; }
body { font-family: var(--font); background: var(--bg); color: var(--text); line-height: 1.6; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }

.top-nav {
  position: sticky; top: 0; z-index: 100;
  background: var(--surface); border-bottom: 1px solid var(--border);
  padding: 0.75rem 2rem; display: flex; align-items: center; gap: 1.5rem;
  backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
  flex-wrap: wrap;
}
.top-nav .logo { font-weight: 700; font-size: 1.05rem; white-space: nowrap; }
.top-nav .nav-links { display: flex; gap: 0.5rem; flex-wrap: wrap; }
.top-nav a {
  padding: 0.35rem 0.75rem; border-radius: 6px; font-size: 0.82rem;
  color: var(--muted); transition: all 150ms ease;
}
.top-nav a:hover { background: var(--accent-light); color: var(--accent); text-decoration: none; }

.hero { padding: 2.5rem 2rem 1.5rem; max-width: 1100px; margin: 0 auto; }
.hero h1 { font-size: 1.85rem; font-weight: 800; letter-spacing: -0.02em; margin-bottom: 0.4rem; }
.hero .subtitle { color: var(--muted); font-size: 0.95rem; margin-bottom: 1.25rem; }
.hero-stats { display: flex; gap: 2rem; flex-wrap: wrap; margin-bottom: 1.25rem; }
.hero-stat { text-align: left; }
.hero-stat .num { font-size: 1.8rem; font-weight: 800; line-height: 1.1; }
.hero-stat .label { font-size: 0.75rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
.num-pass { color: var(--success); }
.num-fail { color: var(--danger); }
.num-total { color: var(--accent); }

.phase-banner {
  padding: 0.85rem 1.25rem; border-radius: var(--radius); margin-bottom: 1rem;
  border: 1px solid; font-size: 0.9rem;
}
.phase-ok { background: var(--success-light); border-color: var(--success); color: #166534; }
.phase-fail { background: var(--danger-light); border-color: var(--danger); color: #991b1b; }
.phase-banner strong { font-weight: 700; }

.section { max-width: 1100px; margin: 0 auto; padding: 2rem; }
.section-header { display: flex; align-items: baseline; gap: 0.75rem; margin-bottom: 1.25rem; }
.section-header h2 { font-size: 1.3rem; font-weight: 700; }
.section-header .tag {
  font-size: 0.7rem; padding: 2px 8px; border-radius: 4px; font-weight: 600;
  text-transform: uppercase; letter-spacing: 0.05em;
}
.tag-timeline { background: var(--success-light); color: var(--success); }
.tag-findings { background: var(--danger-light); color: var(--danger); }
.tag-server { background: var(--accent-light); color: var(--accent); }
.tag-client { background: var(--purple-light); color: var(--purple); }
.tag-perf { background: var(--warning-light); color: var(--warning); }
.tag-rec { background: var(--accent-light); color: var(--accent); }
.tag-opt { background: var(--warning-light); color: var(--warning); }
.tag-signoff { background: var(--success-light); color: var(--success); }
.desc { color: var(--muted); font-size: 0.88rem; margin-bottom: 1.25rem; }

.timeline { position: relative; padding-left: 2.5rem; }
.timeline::before { content: ""; position: absolute; left: 11px; top: 0; bottom: 0; width: 2px; background: var(--border); }
.tl-item { position: relative; margin-bottom: 1.5rem; }
.tl-item::before {
  content: ""; position: absolute; left: -2.5rem; top: 6px;
  width: 12px; height: 12px; border-radius: 50%;
  border: 2px solid var(--accent); background: var(--bg); z-index: 1;
}
.tl-item.pass::before { background: var(--success); border-color: var(--success); }
.tl-item.fail::before { background: var(--danger); border-color: var(--danger); }
.tl-item.skip::before { background: var(--border); border-color: var(--muted); }
.tl-head { display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.2rem; flex-wrap: wrap; }
.tl-title { font-weight: 600; font-size: 0.95rem; }
.tl-tag {
  display: inline-block; font-size: 0.65rem; padding: 1px 6px; border-radius: 3px;
  font-weight: 600;
}
.tl-tag-pass { background: var(--success-light); color: #166534; }
.tl-tag-fail { background: var(--danger-light); color: #991b1b; }
.tl-tag-skip { background: var(--border); color: var(--muted); }
.nb-badge { display: inline-block; font-size: 0.65rem; padding: 1px 6px; border-radius: 3px; font-weight: 600; background: var(--warning-light); color: var(--warning); margin-left: 0.4rem; }
.nb-row { opacity: 0.6; }
.nb-row .msg-cell, .nb-row .code-cell { color: var(--muted); }
.tl-lane {
  font-size: 0.65rem; padding: 1px 6px; border-radius: 3px; font-weight: 600;
  background: var(--accent-light); color: var(--accent);
}
.tl-lane.server { background: var(--accent-light); color: var(--accent); }
.tl-lane.client { background: var(--purple-light); color: var(--purple); }
.tl-body { font-size: 0.85rem; color: var(--muted); margin-top: 0.15rem; }
.tl-dur { font-size: 0.72rem; color: var(--muted); font-weight: 600; margin-left: 0.5rem; }

.filter-bar { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 1.25rem; }
.filter-btn {
  padding: 0.4rem 1rem; border-radius: 20px; border: 1px solid var(--border);
  background: var(--surface); font-size: 0.8rem; cursor: pointer; color: var(--muted);
  transition: all 150ms ease; font-family: var(--font);
}
.filter-btn:hover { border-color: var(--accent); color: var(--accent); }
.filter-btn.active { background: var(--accent); color: white; border-color: var(--accent); }

.cards-grid {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 1rem;
}
.finding-card {
  background: var(--surface); border: 1px solid var(--border); border-left-width: 4px;
  border-radius: var(--radius); padding: 1.1rem 1.25rem;
  transition: transform 150ms ease, box-shadow 150ms ease;
}
.finding-card:hover { transform: translateY(-2px); box-shadow: var(--shadow-hover); }
.finding-card.hidden { display: none; }
.fc-sev-CRITICAL { border-left-color: var(--danger); }
.fc-sev-HIGH { border-left-color: var(--warning); }
.fc-sev-MEDIUM { border-left-color: var(--accent); }
.fc-sev-LOW { border-left-color: var(--muted); }
.fc-sev-OPT { border-left-color: var(--warning); }
.fc-head { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; margin-bottom: 0.5rem; flex-wrap: wrap; }
.fc-title { font-weight: 600; font-size: 0.92rem; }
.fc-sev-badge {
  font-size: 0.65rem; padding: 2px 8px; border-radius: 10px; font-weight: 700; text-transform: uppercase;
}
.fc-sev-CRITICAL-badge, .fc-sev-badge { background: var(--danger-light); color: #991b1b; }
.fc-sev-HIGH .fc-sev-badge { background: var(--warning-light); color: #92400e; }
.fc-sev-CRITICAL .fc-sev-badge { background: var(--danger-light); color: #991b1b; }
.fc-sev-MEDIUM .fc-sev-badge { background: var(--accent-light); color: var(--accent); }
.fc-sev-LOW .fc-sev-badge { background: var(--border); color: var(--muted); }
.fc-sev-OPT .fc-sev-badge { background: var(--warning-light); color: #92400e; }
.fc-row { font-size: 0.82rem; margin-top: 0.35rem; }
.fc-row .label { color: var(--muted); font-weight: 600; margin-right: 0.3rem; }
.fc-row .val { color: var(--text); }
.fc-row .val code {
  background: var(--bg); padding: 0.1em 0.35em; border-radius: 3px;
  font-family: var(--mono); font-size: 0.82em; word-break: break-all;
}

.table-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; margin-bottom: 1rem; }
.err-table { width: 100%; border-collapse: collapse; font-size: 0.82rem; min-width: 600px; }
.err-table th, .err-table td { padding: 0.5rem 0.75rem; text-align: left; border-bottom: 1px solid var(--border); vertical-align: top; }
.err-table thead th {
  font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.05em;
  color: var(--muted); font-weight: 600; position: sticky; top: 0; background: var(--surface);
}
.err-table tbody tr { transition: background 150ms ease; }
.err-table tbody tr:hover { background: var(--accent-light); }
.err-table .file-cell { font-family: var(--mono); font-size: 0.78rem; word-break: break-all; }
.err-table .code-cell { font-family: var(--mono); font-size: 0.75rem; white-space: nowrap; }
.err-table .msg-cell { max-width: 420px; }
.err-table tr.hidden { display: none; }

.search-box { position: relative; margin-bottom: 0.85rem; }
.search-box input {
  width: 100%; padding: 0.55rem 1rem 0.55rem 2.4rem;
  border: 1px solid var(--border); border-radius: var(--radius);
  background: var(--surface); color: var(--text); font-size: 0.85rem;
  font-family: var(--font); outline: none; transition: border-color 150ms ease;
}
.search-box input:focus { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-light); }
.search-box input::placeholder { color: var(--muted); }
.search-box::before {
  content: ""; position: absolute; left: 0.85rem; top: 50%; transform: translateY(-50%);
  width: 14px; height: 14px; border: 2px solid var(--muted); border-radius: 50%; opacity: 0.6;
}
.search-box::after {
  content: ""; position: absolute; left: 1.6rem; top: calc(50% + 4px); width: 6px; height: 6px;
  border-right: 2px solid var(--muted); border-bottom: 2px solid var(--muted);
  transform: rotate(45deg); opacity: 0.6;
}

.subhead { font-weight: 600; font-size: 0.95rem; margin: 1rem 0 0.5rem; }
.empty-note { color: var(--muted); font-size: 0.85rem; padding: 0.5rem 0; }
.meta-line { font-size: 0.78rem; color: var(--muted); margin-bottom: 0.75rem; font-family: var(--mono); }

.perf-table { width: 100%; border-collapse: collapse; font-size: 0.88rem; }
.perf-table th, .perf-table td { padding: 0.5rem 0.75rem; text-align: left; border-bottom: 1px solid var(--border); }
.perf-table thead th { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); font-weight: 600; }
.perf-table tfoot td { font-weight: 700; border-top: 2px solid var(--border); background: var(--accent-light); }

.rec-list { display: flex; flex-direction: column; gap: 0.75rem; }
.rec-item {
  background: var(--surface); border: 1px solid var(--border); border-left-width: 4px;
  border-radius: var(--radius); padding: 0.85rem 1.1rem;
}
.rec-Immediate { border-left-color: var(--danger); }
.rec-High { border-left-color: var(--warning); }
.rec-Medium { border-left-color: var(--accent); }
.rec-Low { border-left-color: var(--muted); }
.rec-prio { font-size: 0.7rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; margin-right: 0.5rem; }
.rec-Immediate .rec-prio { color: var(--danger); }
.rec-High .rec-prio { color: var(--warning); }
.rec-Medium .rec-prio { color: var(--accent); }
.rec-Low .rec-prio { color: var(--muted); }
.rec-text { font-size: 0.88rem; color: var(--text); }

.signoff-list { display: flex; flex-direction: column; gap: 0.5rem; }
.signoff-item {
  display: flex; align-items: flex-start; gap: 0.6rem;
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 0.65rem 1rem; font-size: 0.88rem;
}
.so-check {
  width: 22px; height: 22px; border-radius: 4px; border: 2px solid var(--border);
  display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0;
  position: relative;
}
.so-check.checked { background: var(--success); border-color: var(--success); }
.so-check.checked::after {
  content: ""; width: 6px; height: 11px;
  border: solid white; border-width: 0 2px 2px 0;
  transform: rotate(45deg) translateY(-1px);
}
.so-check.unchecked { background: var(--surface); border-color: var(--danger); }
.so-check.unchecked::after {
  content: ""; width: 10px; height: 2px; background: var(--danger); border-radius: 1px;
}

.divider { max-width: 1100px; margin: 0 auto; border: none; border-top: 1px solid var(--border); }
footer { max-width: 1100px; margin: 0 auto; padding: 1.5rem 2rem; text-align: center; color: var(--muted); font-size: 0.78rem; }
footer .art-path { font-family: var(--mono); font-size: 0.72rem; display: block; margin-top: 0.3rem; word-break: break-all; }

@media (max-width: 640px) {
  .top-nav { padding: 0.5rem 1rem; gap: 0.75rem; }
  .hero { padding: 1.5rem 1rem 1rem; }
  .hero h1 { font-size: 1.4rem; }
  .hero-stats { gap: 1.25rem; }
  .hero-stat .num { font-size: 1.4rem; }
  .section { padding: 1.25rem 1rem; }
  .cards-grid { grid-template-columns: 1fr; }
}
@media print {
  .top-nav { position: static; }
  .finding-card.hidden, .err-table tr.hidden { display: block !important; }
  .filter-bar, .search-box { display: none; }
}
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: var(--muted); }
/* 牌局历史 */
.tag-history { background: #e6f4ff; color: #0958d9; }
.hand-tiles { display: flex; flex-wrap: wrap; gap: 4px; margin: 8px 0; }
.tile { display: inline-block; min-width: 28px; padding: 4px 6px; background: #fafafa; border: 1px solid #d9d9d9; border-radius: 4px; text-align: center; font-weight: 600; font-size: 13px; }
.tile-img { height: 56px; width: auto; border: 1px solid #d9d9d9; border-radius: 4px; object-fit: contain; }
.tile-img-sm { height: 40px; width: auto; vertical-align: middle; border: 1px solid #e4e4e4; border-radius: 3px; object-fit: contain; }
.tile-img-xs { height: 22px; width: auto; border: 1px solid #ececec; border-radius: 2px; object-fit: contain; margin: 1px; }
.hand-mini { display: flex; flex-wrap: wrap; gap: 1px; max-width: 240px; }
.history-table { width: 100%; border-collapse: collapse; margin: 8px 0; }
.history-table th, .history-table td { padding: 6px 10px; border-bottom: 1px solid #f0f0f0; text-align: left; font-size: 13px; }
.history-table th { background: #fafafa; font-weight: 600; }
.act-tag { display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 12px; font-weight: 600; }
.act-play { background: #f6ffed; color: #389e0d; }
.act-pass { background: #f5f5f5; color: #8c8c8c; }
.act-hu { background: #fff1f0; color: #cf1322; }
.act-mo { background: #e6f4ff; color: #0958d9; }
.history-result { margin-bottom: 12px; font-size: 14px; }
.history-result strong { font-size: 15px; }
.result-hu { color: #cf1322; }
.result-gameover { color: #389e0d; }
.result-timeout { color: #d48806; }
.history-block { margin-bottom: 20px; }
.history-block h3 { margin: 0 0 6px 0; font-size: 14px; color: #595959; }
"""


def render_nav(meta):
    return """
<nav class="top-nav" role="navigation" aria-label="报告导航">
  <span class="logo">accept-build 验收报告</span>
  <div class="nav-links">
    <a href="#summary">概览</a>
    <a href="#scope">执行检查流程</a>
    <a href="#findings">问题清单</a>
    <a href="#server">服务器</a>
    <a href="#client">客户端</a>
    <a href="#atom">原子校对</a>
    <a href="#history">牌局历史</a>
    <a href="#perf">耗时</a>
    <a href="#rec">修复建议</a>
    <a href="#opt">优化建议</a>
    <a href="#signoff">验收清单</a>
  </div>
</nav>
"""


def render_hero(meta, summary):
    m = meta.get("meta", {})
    s = summary or {}
    result = s.get("result", "")
    result_cls = "num-pass" if "通过" in str(result) and "部分" not in str(result) else (
        "num-fail" if "失败" in str(result) else "num-total"
    )
    passed = s.get("passed", 0)
    failed = s.get("failed", 0)
    total = s.get("total_steps", 0)
    skipped = s.get("skipped", 0)
    phase_written = s.get("phase_written", False)
    exit_code = s.get("exit_code", "")
    phase_reason = s.get("phase_reason", "")
    hard_block = s.get("hard_block", False)
    hard_block_reason = s.get("hard_block_reason", "")
    passed = s.get("passed", 0)
    failed = s.get("failed", 0)
    if hard_block:
        banner_cls = "phase-fail"
        banner_txt = "[硬阻断] server lane 配置错误，已跳过 client lane + docker 日志获取"
        if hard_block_reason:
            banner_txt += "：%s" % hard_block_reason
        banner_txt += "（phase=build_accepted 未写入，退出码 %s）" % exit_code
        reason_extra = phase_reason
    elif failed == 0 and passed > 0:
        banner_cls = "phase-ok"
        banner_txt = "逻辑通过（优化问题不阻断）"
        if not phase_written:
            banner_txt += "；phase=build_accepted 实际未写入（退出码 %s）" % exit_code
        reason_extra = ""
    elif phase_written:
        banner_cls = "phase-ok"
        banner_txt = "phase=build_accepted 已写入（全量通过）"
        reason_extra = phase_reason
    else:
        banner_cls = "phase-fail"
        banner_txt = "phase=build_accepted 未写入（退出码 %s）" % exit_code
        reason_extra = phase_reason
    banner = '<div class="phase-banner %s"><strong>%s</strong>%s</div>' % (
        banner_cls, esc(banner_txt),
        ("<br>" + esc(reason_extra)) if reason_extra else ""
    )
    return """
<header class="hero" id="summary">
  <h1>验收报告：accept-build</h1>
  <p class="subtitle">日期：%s | 模块：%s | profile：%s | lane：%s | 开始时间：%s</p>
  <div class="hero-stats">
    <div class="hero-stat"><div class="num num-pass">%s</div><div class="label">通过</div></div>
    <div class="hero-stat"><div class="num num-fail">%s</div><div class="label">失败</div></div>
    <div class="hero-stat"><div class="num num-total">%s</div><div class="label">总步骤</div></div>
    <div class="hero-stat"><div class="num">%s</div><div class="label">跳过</div></div>
    <div class="hero-stat"><div class="num %s">%s</div><div class="label">结果</div></div>
  </div>
  %s
</header>
""" % (
        esc(m.get("date", "")), esc(m.get("module", "")), esc(m.get("profile", "")),
        esc(m.get("lane", "")), esc(m.get("start_ts", "")),
        passed, failed, total, skipped,
        result_cls, esc(result),
        banner
    )


def render_timeline(steps):
    if not steps:
        return '<p class="empty-note">无步骤数据</p>'
    items = []
    for st in steps:
        status = st.get("status", "skip")
        name = st.get("name", "")
        lane = st.get("lane", "")
        dur = st.get("duration_sec", 0)
        detail = st.get("detail", "")
        fix_rounds = st.get("fix_rounds")
        tag = {"pass": "通过", "fail": "失败", "skip": "跳过"}.get(status, status)
        fix_str = (" (修复 %d 轮)" % fix_rounds) if fix_rounds is not None else ""
        items.append("""
    <div class="tl-item %s">
      <div class="tl-head">
        <span class="tl-lane %s">%s</span>
        <span class="tl-title">%s</span>
        <span class="tl-tag tl-tag-%s">%s</span>
        <span class="tl-dur">%d 秒</span>
      </div>
      <div class="tl-body">%s</div>
    </div>
""" % (status, esc(lane), esc(LANE_ZH.get(lane, lane)), esc(name), status, esc(tag) + fix_str, dur, esc(detail)))
    return '<div class="timeline">%s</div>' % "".join(items)


def render_findings(findings):
    if not findings:
        return '<p class="empty-note">无问题</p>'
    sevs = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "OPT"]
    sev_zh = {"CRITICAL": "严重", "HIGH": "高", "MEDIUM": "中", "LOW": "低", "OPT": "优化"}
    counts = {sv: sum(1 for f in findings if f.get("severity", "").upper() == sv) for sv in sevs}
    buttons = ['<button class="filter-btn active" data-filter="all">全部 (%d)</button>' % len(findings)]
    for sv in sevs:
        if counts[sv] > 0:
            buttons.append('<button class="filter-btn" data-filter="%s">%s (%d)</button>' % (sv, sev_zh[sv], counts[sv]))
    cards = []
    for f in findings:
        sev = f.get("severity", "LOW").upper()
        title = f.get("title", "")
        loc = f.get("location", "")
        desc = f.get("description", "")
        impact = f.get("impact", "")
        fix = f.get("fix", "")
        cards.append("""
    <div class="finding-card fc-sev-%s" data-severity="%s">
      <div class="fc-head">
        <span class="fc-title">%s</span>
        <span class="fc-sev-badge">%s</span>
      </div>
      <div class="fc-row"><span class="label">位置：</span><span class="val"><code>%s</code></span></div>
      <div class="fc-row"><span class="label">描述：</span><span class="val">%s</span></div>
      <div class="fc-row"><span class="label">影响：</span><span class="val">%s</span></div>
      <div class="fc-row"><span class="label">修复：</span><span class="val">%s</span></div>
    </div>
""" % (sev, sev, esc(title), sev_zh.get(sev, sev), esc(loc), esc(desc), esc(impact), esc(fix)))
    return """
<div class="filter-bar" role="group" aria-label="按严重程度过滤">%s</div>
<div class="cards-grid">%s</div>
""" % ("".join(buttons), "".join(cards))


def render_err_table(errors, kind):
    """kind: 'compile' | 'docker' | 'browserlogs'"""
    if not errors:
        return '<p class="empty-note">无错误</p>'
    if kind == "browserlogs":
        rows = []
        for e in errors:
            src = e.get("source", "")
            msg = e.get("text", "")
            cnt = e.get("count", 1)
            rows.append('<tr><td class="file-cell">%s</td><td class="msg-cell">%s</td><td>%d</td></tr>' % (
                esc(src), esc(msg), cnt))
        return """
<div class="table-wrap">
<table class="err-table" role="table">
  <thead><tr><th>来源</th><th>消息</th><th>次数</th></tr></thead>
  <tbody>%s</tbody>
</table>
</div>
<p class="meta-line">共 %d 条，去重后 %d 条（相同 message 只列一次）</p>
""" % ("".join(rows), sum(e.get("count", 1) for e in errors), len(errors))
    if kind == "docker":
        rows = []
        for e in errors:
            svc = e.get("service", "")
            msg = e.get("message", "")
            rows.append('<tr><td class="file-cell">%s</td><td class="msg-cell">%s</td></tr>' % (
                esc(svc), esc(msg)))
        return """
<div class="table-wrap">
<table class="err-table" role="table">
  <thead><tr><th>来源（service）</th><th>消息</th></tr></thead>
  <tbody>%s</tbody>
</table>
</div>
<p class="meta-line">共 %d 条，去重后 %d 条（相同 message 只列一次）</p>
""" % ("".join(rows), len(errors), len(errors))
    # compile: 按 message 分组, 相同 message 合并一行, line 列显示多个行号
    groups = {}
    order = []
    for e in errors:
        msg = e.get("message", "")
        if msg not in groups:
            groups[msg] = []
            order.append(msg)
        groups[msg].append(e)
    codes = {}
    for msg in order:
        seen_codes = set()
        for e in groups[msg]:
            c = e.get("code", "")
            if c not in seen_codes:
                seen_codes.add(c)
                codes[c] = codes.get(c, 0) + 1
    code_buttons = ['<button class="filter-btn active" data-code="all">全部 (%d)</button>' % len(order)]
    for c, n in sorted(codes.items(), key=lambda x: -x[1]):
        code_buttons.append('<button class="filter-btn" data-code="%s">%s (%d)</button>' % (esc(c), esc(c), n))
    rows = []
    for msg in order:
        grp = groups[msg]
        files = list(dict.fromkeys(e.get("file", "") for e in grp))
        lines = [str(e.get("line", "")) for e in grp]
        code_list = list(dict.fromkeys(e.get("code", "") for e in grp))
        code_attr = " ".join(esc(c) for c in code_list)
        code_display = ", ".join(esc(c) for c in code_list)
        file_display = "<br>".join(esc(f) for f in files)
        line_display = ", ".join(esc(l) for l in lines)
        rows.append('<tr data-code="%s"><td class="file-cell">%s</td><td>%s</td><td class="code-cell">%s</td><td class="msg-cell">%s</td></tr>' % (
            code_attr, file_display, line_display, code_display, esc(msg)))
    return """
<div class="filter-bar" role="group" aria-label="按错误码过滤">%s</div>
<div class="search-box"><input type="text" placeholder="按文件名或消息搜索..." aria-label="搜索错误"></div>
<div class="table-wrap">
<table class="err-table" role="table">
  <thead><tr><th>文件</th><th>行</th><th>错误码</th><th>消息</th></tr></thead>
  <tbody>%s</tbody>
</table>
</div>
<p class="meta-line">共 %d 条原始错误，按消息分组后 %d 条（相同 message 合并，行号列显示多个）</p>
""" % ("".join(code_buttons), "".join(rows), len(errors), len(order))


def render_server(meta, server_compile, docker_analysis):
    sc_data, sc_err = server_compile
    da_data, da_err = docker_analysis
    parts = []
    # 配置预检硬阻断的特殊渲染（failure_type=config_error）
    if sc_data is not None and sc_data.get("failure_type") == "config_error":
        parts.append('<div class="subhead">编译检查（配置预检硬阻断）</div>')
        parts.append('<p class="meta-line">ok=%s, failure_type=%s, exit_code=%s</p>' % (
            esc(str(sc_data.get("ok", False))),
            esc(sc_data.get("failure_type", "")),
            esc(str(sc_data.get("exit_code", "")))))
        parts.append('<p class="meta-line">hint：%s</p>' % esc(sc_data.get("hint", "")))
        registered = sc_data.get("registered_gameids", []) or []
        if registered:
            parts.append('<p class="meta-line">已注册 gameid（共 %d 个）：%s</p>' % (
                len(registered), esc(", ".join(registered))))
        parts.append('<p class="empty-note">server lane 配置错误硬阻断，未调 compile_game.py 编译，无 gcc/cmake error 表。</p>')
        parts.append('<div class="subhead">服务器运行日志（logic-host + mock-server）</div>')
        parts.append('<p class="empty-note">[硬阻断跳过] server lane 配置错误，未进入 docker 日志收集阶段。</p>')
        return "".join(parts)
    parts.append('<div class="subhead">编译检查（docker compose build）</div>')
    if sc_data is not None:
        errs = sc_data.get("errors", []) or []
        cnt = sc_data.get("errorCount", len(errs))
        ok = sc_data.get("ok", cnt == 0)
        parts.append('<p class="meta-line">ok=%s, errorCount=%d, service=%s, generated_at=%s</p>' % (
            esc(str(ok)), cnt, esc(sc_data.get("service", "")), esc(sc_data.get("generated_at", ""))))
        parts.append(render_err_table(errs, "compile"))
    else:
        parts.append('<p class="empty-note">[产物缺失] %s</p>' % esc(sc_err or ""))
    parts.append('<div class="subhead">服务器运行日志（logic-host + mock-server）</div>')
    if da_data is not None:
        errs = da_data.get("errors", []) or []
        cnt = da_data.get("errorCount", len(errs))
        parts.append('<p class="meta-line">ok=%s, errorCount=%d, line_count=%s, since=%s, services=%s</p>' % (
            esc(str(da_data.get("ok", cnt == 0))), cnt, esc(str(da_data.get("line_count", ""))),
            esc(da_data.get("since", "")), esc(", ".join(da_data.get("services", []) or []))))
        parts.append(render_err_table(errs, "docker"))
    else:
        parts.append('<p class="empty-note">[产物缺失] %s</p>' % esc(da_err or ""))
    return "".join(parts)


def render_client(meta, client_compile, client_browserlogs, m):
    cc_data, cc_err = client_compile
    bl_data, bl_err = client_browserlogs
    parts = []
    # 硬阻断时 client lane 未执行，直接显示提示
    summary = meta.get("summary", {}) or {}
    hard_block = summary.get("hard_block", False)
    hard_block_reason = summary.get("hard_block_reason", "")
    if hard_block:
        msg = "server lane 配置错误，client lane 未执行"
        if hard_block_reason:
            msg += "：%s" % hard_block_reason
        parts.append('<p class="empty-note">[硬阻断] %s</p>' % esc(msg))
        return "".join(parts)
    parts.append('<p class="meta-line">profile：%s | 目录：%s | 场景：%s</p>' % (
        esc(m.get("profile", "")), esc("xcodeDev/game/client"),
        esc("loading-quick")))
    parts.append('<div class="subhead">检查编译错误（cocoscli compile，tsc --noEmit 语义）</div>')
    if cc_data is not None:
        errs = cc_data.get("errors", []) or []
        noise_summary = cc_data.get("noiseSummary", {}) or {}
        excluded = cc_data.get("excludedCount", 0)
        parts.append('<p class="meta-line">errorCount=%d, noise=%d (已折叠), excluded=%d, mcpPort=%s</p>' % (
            cc_data.get("errorCount", len(errs)),
            noise_summary.get("total", 0), excluded,
            esc(str(cc_data.get("mcpPort", "")))))
        deduped = dedup_compile_errors(errs)
        parts.append(render_err_table(deduped, "compile"))
    else:
        parts.append('<p class="empty-note">[产物缺失] %s</p>' % esc(cc_err or ""))
    parts.append('<div class="subhead">检查客户端浏览器运行日志错误（CDP console error）</div>')
    if bl_data is not None:
        logs = bl_data.get("logs", []) or []
        deduped, total = dedup_browserlogs(logs)
        parts.append('<p class="meta-line">count=%d, page=%s, type=%s</p>' % (
            bl_data.get("count", total), esc(bl_data.get("page", "")), esc(bl_data.get("type", ""))))
        parts.append(render_err_table(deduped, "browserlogs"))
    else:
        parts.append('<p class="empty-note">[产物缺失] %s</p>' % esc(bl_err or ""))
    return "".join(parts)


ATOM_STATUS_ZH = {
    "passed": "已验证",
    "failed": "失败",
    "not_covered": "未覆盖",
    "not_observable": "不可观测",
    "inconclusive": "证据冲突",
    "not_applicable": "不适用",
    "blocked": "阻断",
}


def render_atom_audit(meta_dir):
    """渲染原子需求运行时校对 section（读 atom-runtime-result.json，缺失时给提示）。"""
    if not meta_dir:
        return '<p class="empty-note">[未产出] 未指定模块目录，无法定位 atom-runtime-result.json。</p>'
    result_path = os.path.join(
        meta_dir, "runtime", "gates", "atom-runtime", "atom-runtime-result.json")
    data, _err = load_json_safe(result_path, "")
    if data is None:
        return ('<p class="empty-note">[未产出] 原子需求运行时校对'
                '（场景卡缺失或节点未执行时整轮跳过）。</p>')

    status = str(data.get("status") or "skip")
    stats = data.get("stats") or {}
    parts = ['<p class="meta-line">status=%s | lanes=%s | 证据文件=%s | since=%s | '
             '详细报告：atom-runtime-repair-report.md</p>' % (
                 esc(status),
                 esc(", ".join(data.get("effective_lanes") or []) or "-"),
                 esc(str(data.get("evidence_count", 0))),
                 esc(str(data.get("since") or "未限制")))]
    cls_path = os.path.join(
        meta_dir, "runtime", "gates", "atom-runtime", "atom-runtime-classification.md")
    if os.path.isfile(cls_path):
        parts.append('<p class="meta-line">失败分类：runtime/gates/atom-runtime/'
                     'atom-runtime-classification.md</p>')

    if status == "skip":
        parts.append('<p class="empty-note">本轮跳过：%s</p>' % esc(
            data.get("reason") or "无场景卡或当前 lane 无可审计条目"))
        return "".join(parts)

    config_errors = data.get("config_errors") or []
    if config_errors:
        parts.append('<div class="subhead">场景卡配置错误（整轮无效，禁止当作通过）</div>')
        for e in config_errors:
            parts.append('<p class="meta-line">- %s</p>' % esc(str(e)))

    cols = ("passed 已验证", "failed 失败", "not covered 未覆盖", "not observable 不可观测",
            "inconclusive 证据冲突", "not applicable 不适用", "blocked")
    keys = ("passed", "failed", "not_covered", "not_observable",
            "inconclusive", "not_applicable", "blocked")
    parts.append('<table class="err-table" role="table"><thead><tr>')
    for c in cols:
        parts.append('<th>%s</th>' % esc(c))
    parts.append('</tr></thead><tbody><tr>')
    for k in keys:
        parts.append('<td>%s</td>' % stats.get(k, 0))
    parts.append('</tr></tbody></table>')

    atoms = data.get("atoms") or []
    parts.append('<div class="subhead">原子明细</div>')
    if atoms:
        parts.append('<table class="err-table" role="table">')
        parts.append('<thead><tr><th>AT</th><th>场景</th><th>状态</th><th>原因 / 证据缺口</th></tr></thead>')
        parts.append('<tbody>')
        for row in atoms:
            row_status = str(row.get("status") or "")
            tag_cls = {"passed": "pass", "failed": "fail"}.get(row_status, "skip")
            detail = str(row.get("reason") or "")
            exp_missing = (row.get("expected") or {}).get("missing") or []
            neg_hits = (row.get("negative") or {}).get("hits") or []
            extra = "; ".join(str(x) for x in (exp_missing + neg_hits))
            if extra:
                detail = (detail + "：" + extra)[:200]
            parts.append('<tr><td class="file-cell">%s</td><td>%s</td>'
                         '<td><span class="tl-tag tl-tag-%s">%s</span></td><td class="msg-cell">%s</td></tr>' % (
                             esc(str(row.get("atom_id") or "")),
                             esc(str(row.get("scenario_id") or "-")),
                             tag_cls,
                             esc(ATOM_STATUS_ZH.get(row_status, row_status)),
                             esc(detail)))
        parts.append('</tbody></table>')
    else:
        parts.append('<p class="empty-note">无可审计原子。</p>')
    parts.append('<p class="empty-note">口径：failed=场景已覆盖但正向证据缺失或反向命中；'
                 'not_covered 不计失败；not_observable 与 inconclusive 不计通过；本节不参与 full gate。</p>')
    return "".join(parts)


def render_performance(steps):
    if not steps:
        return '<p class="empty-note">无耗时数据</p>'
    rows = []
    total = 0
    for st in steps:
        name = st.get("name", "")
        dur = st.get("duration_sec", 0)
        total += dur
        lane_val = st.get("lane", "")
        rows.append('<tr><td>%s</td><td>%s</td><td>%d 秒</td></tr>' % (
            esc(LANE_ZH.get(lane_val, lane_val)), esc(name), dur))
    return """
<div class="table-wrap">
<table class="perf-table" role="table">
  <thead><tr><th>通道</th><th>步骤</th><th>耗时(秒)</th></tr></thead>
  <tbody>%s</tbody>
  <tfoot><tr><td colspan="2">总耗时</td><td>%ds</td></tr></tfoot>
</table>
</div>
""" % ("".join(rows), total)


def render_recommendations(recs):
    if not recs:
        return '<p class="empty-note">无建议</p>'
    PRIO_ZH = {"Immediate": "紧急", "High": "高", "Medium": "中", "Low": "低"}
    items = []
    for r in recs:
        prio = r.get("priority", "Low")
        text = r.get("text", "")
        items.append('<div class="rec-item rec-%s"><span class="rec-prio">%s</span><span class="rec-text">%s</span></div>' % (
            esc(prio), esc(PRIO_ZH.get(prio, prio)), esc(text)))
    return '<div class="rec-list">%s</div>' % "".join(items)


def mah_value_to_tile_img(mah):
    """mahValue → MahjongTiles 图片相对路径 (相对于 HTML 同目录), 无法匹配时返回 None。"""
    try:
        v = int(mah)
    except (TypeError, ValueError):
        return None
    if 17 <= v <= 25:
        return "MahjongTiles/Characters/suit_symbols_%d.png" % (v - 16)
    if 33 <= v <= 41:
        return "MahjongTiles/Bamboos/suit_bamboos_%d.png" % (v - 32)
    if 49 <= v <= 57:
        return "MahjongTiles/Dots/suit_dots_%d.png" % (v - 48)
    winds = {65: "wind_east", 66: "wind_south", 67: "wind_west", 68: "wind_north"}
    if v in winds:
        return "MahjongTiles/Winds/%s.png" % winds[v]
    dragons = {81: "dragon_red", 82: "dragon_green", 83: "dragon_white"}
    if v in dragons:
        return "MahjongTiles/Dragons/%s.png" % dragons[v]
    seasons = {97: "season_spring", 98: "season_summer", 99: "season_autum", 100: "season_winter"}
    if v in seasons:
        return "MahjongTiles/Seasons/%s.png" % seasons[v]
    flowers = {101: "flower_plum", 102: "flower_orchid", 103: "flower_bamboo", 104: "flower_chrysanthemum"}
    if v in flowers:
        return "MahjongTiles/Flowers/%s.png" % flowers[v]
    return None


def _tile_img_html(mah, cls="tile-img"):
    """渲染单张麻将牌图片, 无匹配时回退为数字 span。"""
    img = mah_value_to_tile_img(mah)
    if img:
        return '<img class="%s" src="%s" alt="%s" title="%s">' % (cls, esc(img), esc(str(mah)), esc(str(mah)))
    return '<span class="tile">%s</span>' % esc(mah)


def render_game_history(history):
    """渲染牌局历史 section (初始手牌 + 操作时间线 + 结局)。"""
    data = history[0] if history and history[0] is not None else None
    if not data:
        return '<p class="empty-note">无牌局历史数据</p>'
    initial = data.get("initial_hand", [])
    actions = data.get("actions", [])
    result = data.get("result", "")
    type_zh = {"play": "出牌", "pass": "过", "hu": "胡", "mo": "摸牌"}
    result_zh = {"hu": "胡牌", "gameover": "牌局结束", "timeout": "超时"}
    result_html = '<div class="history-result">结局: <strong class="result-%s">%s</strong></div>' % (
        esc(result), esc(result_zh.get(result, result or "未知")))
    if initial:
        tiles = "".join(_tile_img_html(v) for v in initial)
        hand_html = '<div class="hand-tiles">%s</div>' % tiles
    else:
        hand_html = '<p class="empty-note">未记录初始手牌</p>'
    if actions:
        rows = []
        for a in actions:
            seq = a.get("seq", "")
            t = a.get("time", "")
            atype = a.get("type", "")
            card = a.get("card", "")
            detail = a.get("detail", "")
            hand = a.get("hand", [])
            if card != "":
                card_html = _tile_img_html(card, cls="tile-img-sm")
            else:
                card_html = "-"
            if hand:
                hand_imgs = "".join(_tile_img_html(v, cls="tile-img-xs") for v in hand)
                hand_cell = '<div class="hand-mini">%s</div>' % hand_imgs
            else:
                hand_cell = "-"
            rows.append(
                '<tr><td>%s</td><td>%s</td><td><span class="act-tag act-%s">%s</span></td><td>%s</td><td>%s</td><td>%s</td></tr>'
                % (esc(seq), esc(t), esc(atype), esc(type_zh.get(atype, atype)),
                   card_html, hand_cell, esc(detail)))
        table = (
            '<table class="history-table"><thead><tr><th>序号</th><th>时间</th><th>操作</th><th>牌值</th><th>手牌</th><th>详情</th></tr></thead><tbody>%s</tbody></table>'
            % "".join(rows))
    else:
        table = '<p class="empty-note">无操作记录</p>'
    return """
    %s
    <div class="history-block">
      <h3>初始手牌 (%d 张)</h3>
      %s
    </div>
    <div class="history-block">
      <h3>操作记录 (%d 步)</h3>
      %s
    </div>
    """ % (result_html, len(initial), hand_html, len(actions), table)


def render_signoff(signoff):
    if not signoff:
        return '<p class="empty-note">无验收项</p>'
    items = []
    for s in signoff:
        item = s.get("item", "")
        checked = s.get("checked", False)
        cls = "checked" if checked else "unchecked"
        items.append('<div class="signoff-item"><span class="so-check %s"></span><span>%s</span></div>' % (
            cls, esc(item)))
    return '<div class="signoff-list">%s</div>' % "".join(items)


def render_footer(meta, artifacts_status):
    m = meta.get("meta", {})
    gen_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    paths = []
    for k, v in artifacts_status.items():
        paths.append("%s: %s" % (k, v[2] if len(v) > 2 else v))
    return """
<footer>
  <p>accept-build 验收报告 | 生成于 %s | 单文件零依赖 HTML</p>
  <p class="art-path">%s</p>
</footer>
""" % (esc(gen_ts), esc(" | ".join(paths) if paths else ""))


def render_html(meta, repo_root, meta_dir=""):
    m = meta.get("meta", {})
    summary = meta.get("summary", {})
    steps = meta.get("steps", [])
    findings = meta.get("findings", [])
    recs = meta.get("recommendations", [])
    signoff = meta.get("signoff", [])
    artifacts = meta.get("artifacts", {}) or {}

    # 加载 5 个产物 JSON
    sc_path = artifacts.get("server_compile_log", "")
    da_path = artifacts.get("server_docker_analysis", "")
    cc_path = artifacts.get("client_compile_log", "")
    bl_path = artifacts.get("client_browserlogs", "")
    gh_path = artifacts.get("client_game_history", "")

    server_compile = load_json_safe(sc_path, repo_root)
    docker_analysis = load_json_safe(da_path, repo_root)
    client_compile = load_json_safe(cc_path, repo_root)
    client_browserlogs = load_json_safe(bl_path, repo_root)
    game_history = load_json_safe(gh_path, repo_root)

    client_compile_errors = []
    if client_compile[0] is not None:
        client_compile_errors = client_compile[0].get("errors", []) or []
    bl_logs = []
    if client_browserlogs[0] is not None:
        bl_logs = client_browserlogs[0].get("logs", []) or []

    # adj_steps + adjusted summary (基于 steps 的 status 重算 passed/failed/skipped)
    adj_steps = steps
    passed_adj = sum(1 for st in adj_steps if st.get("status") == "pass")
    failed_adj = sum(1 for st in adj_steps if st.get("status") == "fail")
    skipped_adj = sum(1 for st in adj_steps if st.get("status") == "skip")
    adjusted_summary = dict(summary)
    adjusted_summary["passed"] = passed_adj
    adjusted_summary["failed"] = failed_adj
    adjusted_summary["skipped"] = skipped_adj
    if failed_adj == 0:
        adjusted_summary["result"] = "通过"
    elif passed_adj > 0:
        adjusted_summary["result"] = "部分通过"
    else:
        adjusted_summary["result"] = "失败"

    artifacts_status = {
        "server_compile_log": (server_compile[0], server_compile[1], sc_path),
        "server_docker_analysis": (docker_analysis[0], docker_analysis[1], da_path),
        "client_compile_log": (client_compile[0], client_compile[1], cc_path),
        "client_browserlogs": (client_browserlogs[0], client_browserlogs[1], bl_path),
        "client_game_history": (game_history[0], game_history[1], gh_path),
    }

    html_doc = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>accept-build 验收报告 | %s | %s</title>
<style>%s</style>
</head>
<body>
%s
%s
<hr class="divider">
<section id="scope" class="section">
  <div class="section-header"><h2>执行检查流程</h2><span class="tag tag-timeline">时间线</span></div>
  <p class="desc">按步骤展示 server / client 两 lane 的执行状态与耗时。</p>
  %s
</section>
<hr class="divider">
<section id="findings" class="section">
  <div class="section-header"><h2>问题清单</h2><span class="tag tag-findings">交互报告</span></div>
  <p class="desc">按严重程度过滤；compile/browserlogs 错误同时列入下方错误表。</p>
  %s
</section>
<hr class="divider">
<section id="server" class="section">
  <div class="section-header"><h2>服务器</h2><span class="tag tag-server">服务器</span></div>
  %s
</section>
<hr class="divider">
<section id="client" class="section">
  <div class="section-header"><h2>客户端</h2><span class="tag tag-client">客户端</span></div>
  %s
</section>
<hr class="divider">
<section id="atom" class="section">
  <div class="section-header"><h2>原子需求校对</h2><span class="tag tag-rec">原子校对</span></div>
  <p class="desc">把 AT 原子需求对到本轮 docker / browserlogs / selftest 证据（只读，不参与 full gate）。</p>
  %s
</section>
<hr class="divider">
<section id="history" class="section">
  <div class="section-header"><h2>牌局历史</h2><span class="tag tag-history">牌局</span></div>
  <p class="desc">自动对局的初始手牌、每步操作与结局 (数据来源 auto_play_once.py)。</p>
  %s
</section>
<hr class="divider">
<section id="perf" class="section">
  <div class="section-header"><h2>耗时统计</h2><span class="tag tag-perf">耗时</span></div>
  %s
</section>
<hr class="divider">
<section id="rec" class="section">
  <div class="section-header"><h2>修复建议</h2><span class="tag tag-rec">修复建议</span></div>
  %s
</section>
<hr class="divider">
<section id="signoff" class="section">
  <div class="section-header"><h2>验收清单</h2><span class="tag tag-signoff">验收清单</span></div>
  %s
</section>
<hr class="divider">
%s
<script>
document.querySelectorAll('.top-nav a[href^="#"]').forEach(a => {
  a.addEventListener('click', e => {
    e.preventDefault();
    const t = document.querySelector(a.getAttribute('href'));
    if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
});
document.querySelectorAll('.filter-bar').forEach(bar => {
  const btns = bar.querySelectorAll('.filter-btn');
  btns.forEach(btn => {
    btn.addEventListener('click', () => {
      btns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const sec = bar.closest('section') || document;
      if (btn.dataset.filter) {
        sec.querySelectorAll('.finding-card').forEach(c => {
          if (btn.dataset.filter === 'all' || c.dataset.severity === btn.dataset.filter) {
            c.classList.remove('hidden');
          } else { c.classList.add('hidden'); }
        });
      }
      if (btn.dataset.code) {
        sec.querySelectorAll('.err-table tbody tr').forEach(tr => {
          if (btn.dataset.code === 'all' || (tr.dataset.code && tr.dataset.code.split(' ').includes(btn.dataset.code))) {
            tr.classList.remove('hidden');
          } else { tr.classList.add('hidden'); }
        });
      }
    });
  });
});
document.querySelectorAll('.search-box input').forEach(inp => {
  inp.addEventListener('input', e => {
    const q = e.target.value.toLowerCase();
    const sec = inp.closest('section');
    if (!sec) return;
    sec.querySelectorAll('.err-table tbody tr').forEach(tr => {
      const text = tr.textContent.toLowerCase();
      tr.style.display = (!q || text.includes(q)) ? '' : 'none';
    });
  });
});
</script>
</body>
</html>
""" % (
        esc(m.get("module", "")), esc(m.get("date", "")),
        render_css(),
        render_nav(meta),
        render_hero(meta, adjusted_summary),
        render_timeline(adj_steps),
        render_findings(findings),
        render_server(meta, server_compile, docker_analysis),
        render_client(meta, client_compile, client_browserlogs, m),
        render_atom_audit(meta_dir),
        render_game_history(game_history),
        render_performance(steps),
        render_recommendations(recs),
        render_signoff(signoff),
        render_footer(meta, artifacts_status),
    )
    return html_doc


def open_in_browser(path):
    """用默认浏览器打开 HTML。"""
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)
        elif sys.platform == "darwin":
            import subprocess
            subprocess.Popen(["open", path])
        else:
            webbrowser.open(path)
        return True
    except Exception as e:
        print("[警告] 无法自动打开浏览器: %s" % e, file=sys.stderr)
        return False


def main():
    parser = argparse.ArgumentParser(description="accept-build HTML 报告生成器")
    parser.add_argument("--module-dir", help="产物目录 (run/<module>), 自动找 report_meta.json + 输出 test_verify_report.html")
    parser.add_argument("--meta", help="report_meta.json 路径 (显式覆盖 --module-dir 的默认查找)")
    parser.add_argument("--out", help="输出 HTML 路径, 缺省 <module-dir 或 meta 同目录>/test_verify_report.html")
    parser.add_argument("--repo-root", default=None, help="仓库根 (解析 artifacts 相对路径), 缺省 cwd")
    parser.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args()

    if not args.module_dir and not args.meta:
        parser.error("--module-dir 或 --meta 至少指定一个")

    repo_root = args.repo_root or os.getcwd()

    if args.meta:
        meta_path = args.meta if os.path.isabs(args.meta) else os.path.join(os.getcwd(), args.meta)
    else:
        mod_dir = args.module_dir if os.path.isabs(args.module_dir) else os.path.join(os.getcwd(), args.module_dir)
        meta_path = os.path.join(mod_dir, "report_meta.json")
    if not os.path.exists(meta_path):
        print("[错误] meta 文件不存在: %s" % meta_path, file=sys.stderr)
        return 1
    try:
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
    except Exception as e:
        print("[错误] 读取 meta 失败: %s" % e, file=sys.stderr)
        return 1

    html_str = render_html(meta, repo_root, os.path.dirname(os.path.abspath(meta_path)))

    import shutil
    if args.out:
        # 显式指定 --out: 沿用原路径, 不创建历史子目录
        out_path = args.out if os.path.isabs(args.out) else os.path.join(os.getcwd(), args.out)
        out_dir = os.path.dirname(out_path)
        archive_meta = False
    else:
        # 自动创建历史报告子目录 report-<date>-<NN>, 不覆盖之前的报告
        base_dir = os.path.dirname(os.path.abspath(meta_path))
        today = datetime.datetime.now().strftime("%Y-%m-%d")
        seq = 1
        while os.path.exists(os.path.join(base_dir, "report-%s-%02d" % (today, seq))):
            seq += 1
        out_dir = os.path.join(base_dir, "report-%s-%02d" % (today, seq))
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, "test_verify_report.html")
        archive_meta = True
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_str)

    # 归档 report_meta.json 到历史子目录 (自动模式)
    if archive_meta:
        meta_dst = os.path.join(out_dir, "report_meta.json")
        shutil.copy2(meta_path, meta_dst)
        print("[完成] report_meta.json 已归档到: %s" % meta_dst)

    # 复制 MahjongTiles 牌面图片到 HTML 同目录 (相对路径引用)
    tiles_src = os.path.join(repo_root, "scripts", "test-verify", "MahjongTiles")
    tiles_dst = os.path.join(out_dir, "MahjongTiles")
    if os.path.isdir(tiles_src):
        if os.path.isdir(tiles_dst):
            shutil.rmtree(tiles_dst)
        shutil.copytree(tiles_src, tiles_dst)
        print("[完成] MahjongTiles 已复制到: %s" % tiles_dst)

    print("[完成] HTML 报告已生成: %s" % out_path)
    if not args.no_open:
        if open_in_browser(out_path):
            print("[完成] 已用默认浏览器打开")
    return 0


if __name__ == "__main__":
    _reconfigure_stdio()
    sys.exit(main())

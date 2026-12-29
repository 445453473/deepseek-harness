# -*- coding: utf-8 -*-
"""
play-profile-skill 共享模块

提供：
- 阶段映射表 PHASES（数字 → flow_type / 阶段名 / 目录前缀 / 预期 span）
- 北京时间 _BJT + 格式化函数
- HTML 转义 esc
- render_css() 完整 CSS（light/dark 变量，复用 generate_trace_html.py 风格）
- load_trace_json / find_trace_dirs / resolve_trace_source 数据源解析
- build_context 构建占位符字典
- render_span_timeline / render_llm_steps_table / render_tools_table /
  render_slowest / render_time_breakdown / render_context_footprint /
  render_phase_diagnosis 各 section 渲染
- render_template 模板占位符替换
- open_in_browser
"""

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import html as _html
import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta

# 北京时间 UTC+8
_BJT = timezone(timedelta(hours=8))

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(SCRIPT_DIR)
TEMPLATES_DIR = os.path.join(SKILL_DIR, "templates")
CONFIG_DIR = os.path.join(SKILL_DIR, "config")
PRICING_FILE = os.path.join(CONFIG_DIR, "pricing.yaml")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(SKILL_DIR)))  # skills/ ->  -> repo
PROFILER_BASE = os.path.join(str(workspace_root() / "run"), "profiler-usage-result")
REPORTS_DIR = os.path.join(PROFILER_BASE, "reports")
RUNS_FILE = os.path.join(PROFILER_BASE, "runs.jsonl")


# ==================== 阶段映射 ====================

PHASES = {
    1: {
        "num": 1,
        "name": "brief",
        "flow": "spec.clarify",
        "dir_prefix": "specclarify",
        "spans": ["spec.clarify", "spec.extract", "spec.compile", "phase.mark"],
        "title": "需求澄清",
    },
    3: {
        "num": 3,
        "name": "contract",
        "flow": "design.arch",
        "dir_prefix": "designarch",
        "spans": ["design.arch", "design.arch.tool", "phase.mark"],
        "title": "技术架构",
    },
    4: {
        "num": 4,
        "name": "write-blueprint",
        "flow": "design.detail",
        "dir_prefix": "designdetail",
        "spans": ["design.detail", "design.detail.tool", "phase.mark"],
        "title": "详细设计",
    },
    5: {
        "num": 5,
        "name": "5-task",
        "flow": "task",
        "dir_prefix": "task",
        "spans": ["task.split", "task.tool", "task.check", "phase.mark"],
        "title": "任务拆解",
    },
    6: {
        "num": 6,
        "name": "land-source",
        "flow": "code.implement",
        "dir_prefix": "codeimplement",
        "spans": ["code.implement", "code.gate", "code.fix", "phase.mark"],
        "title": "编码实现",
    },
    7: {
        "num": 7,
        "name": "accept-build",
        "flow": "test.verify",
        "dir_prefix": "testverify",
        "spans": [
            "test.prepare", "server.compile", "client.install_cocoscli", "client.doctor",
            "client.open", "client.wait_mcp_ready", "client.compile", "client.compile.fix",
            "client.preview_auto", "client.browserlogs", "client.runtime",
            "docker.logs", "report.generate", "phase.mark",
        ],
        "title": "验收验证",
    },
}


def get_phase(num):
    """数字 → 阶段信息 dict；非法返回 None。"""
    n = int(num)
    return PHASES.get(n)


# ==================== 格式化 ====================

def esc(text):
    """HTML 转义，None 安全。"""
    if text is None:
        return ""
    return _html.escape(str(text), quote=True)


def fmt_ms(ms):
    if not ms:
        return "-"
    if ms < 1000:
        return "%d 毫秒" % ms
    if ms < 60000:
        return "%.1f 秒" % (ms / 1000)
    return "%.1f 分" % (ms / 60000)


def fmt_tokens(t):
    if not t:
        return "0"
    if t >= 1000000:
        return "%.1fM" % (t / 1000000)
    if t >= 1000:
        return "%.1fK" % (t / 1000)
    return str(t)


def fmt_ts(ts):
    """毫秒时间戳 → 北京时间 HH:MM:SS.mmm。"""
    if not ts:
        return "-"
    dt = datetime.fromtimestamp(ts / 1000, tz=_BJT)
    return dt.strftime("%H:%M:%S.") + ("%03d" % (ts % 1000))


def fmt_ts_full(ts):
    """毫秒时间戳 → 北京时间 YYYY-MM-DD HH:MM:SS。"""
    if not ts:
        return "-"
    dt = datetime.fromtimestamp(ts / 1000, tz=_BJT)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def now_stamp():
    """当前北京时间戳，用于报告文件名 YYYYMMDD-HHMMSS。"""
    return datetime.now(tz=_BJT).strftime("%Y%m%d-%H%M%S")


def now_full():
    return datetime.now(tz=_BJT).strftime("%Y-%m-%d %H:%M:%S")


# ==================== CSS ====================

def render_css():
    """完整 CSS（light/dark 变量，复用 generate_trace_html.py 风格，精简）。"""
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
  --shadow-hover: 0 4px 16px rgba(0,0,0,0.12);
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
a { color: var(--accent); text-decoration: none; }
.top-nav { position: sticky; top: 0; z-index: 100; background: var(--surface); border-bottom: 1px solid var(--border); padding: 0.75rem 2rem; display: flex; align-items: center; gap: 1.5rem; flex-wrap: wrap; backdrop-filter: blur(12px); }
.top-nav .logo { font-weight: 700; font-size: 1.05rem; }
.top-nav a { padding: 0.35rem 0.75rem; border-radius: 6px; font-size: 0.82rem; color: var(--muted); transition: all 150ms; }
.top-nav a:hover { background: var(--accent-light); color: var(--accent); text-decoration: none; }
.hero { padding: 2.5rem 2rem 1.25rem; max-width: 1100px; margin: 0 auto; }
.hero h1 { font-size: 1.75rem; font-weight: 800; letter-spacing: -0.02em; margin-bottom: 0.4rem; }
.hero .subtitle { color: var(--muted); font-size: 0.88rem; margin-bottom: 0.5rem; font-family: var(--mono); }
.st-badge { display: inline-block; font-size: 0.75rem; padding: 2px 10px; border-radius: 4px; font-weight: 700; }
.st-pass { background: var(--success-light); color: var(--success); }
.st-fail { background: var(--danger-light); color: var(--danger); }
.st-warn { background: var(--warning-light); color: var(--warning); }
.hero-stats { display: flex; gap: 2rem; flex-wrap: wrap; margin: 1.25rem 0; }
.hero-stat .num { font-size: 1.7rem; font-weight: 800; line-height: 1.1; }
.hero-stat .label { font-size: 0.72rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
.num-pass { color: var(--success); }
.num-fail { color: var(--danger); }
.num-total { color: var(--accent); }
.section { max-width: 1100px; margin: 0 auto; padding: 1.5rem 2rem; }
.section-header { display: flex; align-items: baseline; gap: 0.75rem; margin-bottom: 1rem; }
.section-header h2 { font-size: 1.2rem; font-weight: 700; }
.tag { font-size: 0.68rem; padding: 2px 8px; border-radius: 4px; font-weight: 600; }
.tag-span { background: var(--accent-light); color: var(--accent); }
.tag-tokens { background: var(--purple-light); color: var(--purple); }
.tag-steps { background: var(--cyan-light); color: var(--cyan); }
.tag-tools { background: var(--warning-light); color: var(--warning); }
.tag-diag { background: var(--success-light); color: var(--success); }
.session-group-row td { border-bottom: 2px solid var(--accent) !important; }
.llm-child-row td { background: rgba(255, 200, 100, 0.06); }
.desc { color: var(--muted); font-size: 0.85rem; margin-bottom: 1rem; }
table { width: 100%; border-collapse: collapse; font-size: 0.84rem; margin-bottom: 1rem; }
th { text-align: left; padding: 0.5rem 0.75rem; border-bottom: 2px solid var(--border); font-weight: 700; color: var(--muted); font-size: 0.72rem; }
td { padding: 0.5rem 0.75rem; border-bottom: 1px solid var(--border); vertical-align: top; }
tr:hover td { background: var(--accent-light); }
.mono { font-family: var(--mono); font-size: 0.82rem; }
.num-r { text-align: right; font-variant-numeric: tabular-nums; }
.t-pass { color: var(--success); font-weight: 600; }
.t-fail { color: var(--danger); font-weight: 600; }
.t-warn { color: var(--warning); font-weight: 600; }
.gantt { margin: 0.5rem 0 1rem; }
.gantt-row { display: flex; align-items: center; margin-bottom: 0.4rem; }
.gantt-label { width: 200px; font-size: 0.8rem; font-family: var(--mono); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding-right: 0.75rem; }
.gantt-track { flex: 1; height: 24px; background: var(--border); border-radius: 4px; position: relative; overflow: hidden; }
.gantt-bar { position: absolute; top: 0; bottom: 0; border-radius: 3px; display: flex; align-items: center; padding: 0 6px; font-size: 0.68rem; font-weight: 600; color: #fff; white-space: nowrap; overflow: hidden; }
.gantt-time { width: 70px; text-align: right; font-size: 0.72rem; color: var(--muted); padding-left: 0.5rem; }
.bar-container { height: 28px; border-radius: 6px; overflow: hidden; margin: 0.5rem 0 1rem; border: 1px solid var(--border); display: flex; }
.bar-seg { display: flex; align-items: center; justify-content: center; font-size: 0.72rem; font-weight: 700; color: #fff; min-width: 2px; }
.bar-legend { display: flex; justify-content: center; gap: 1.2rem; flex-wrap: wrap; font-size: 0.78rem; color: var(--muted); margin-bottom: 1rem; }
.bar-legend .dot { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 4px; vertical-align: middle; }
.context-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 0.75rem; margin-bottom: 1rem; }
.context-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 0.75rem; box-shadow: var(--shadow); }
.context-card .num { font-size: 1.3rem; font-weight: 800; }
.context-card .label { font-size: 0.72rem; color: var(--muted); }
.context-sparkline { display: flex; align-items: flex-end; gap: 2px; height: 60px; margin: 0.5rem 0 1rem; border-bottom: 1px solid var(--border); padding-bottom: 2px; }
.context-sparkline .bar { flex: 1; background: var(--accent); border-radius: 2px 2px 0 0; min-height: 2px; }
.context-sparkline .bar.growth { background: var(--warning); }
.slowest-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.75rem; margin-bottom: 1rem; }
.slowest-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 0.75rem; box-shadow: var(--shadow); }
.slowest-card h3 { font-size: 0.88rem; font-weight: 700; margin-bottom: 0.5rem; }
.slowest-item { display: flex; justify-content: space-between; padding: 0.3rem 0; border-bottom: 1px solid var(--border); font-size: 0.82rem; }
.slowest-item:last-child { border-bottom: none; }
.slowest-item .name { font-family: var(--mono); flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding-right: 0.5rem; }
.slowest-item .val { font-weight: 700; font-family: var(--mono); color: var(--danger); }
.diag-table th, .diag-table td { font-size: 0.82rem; }
.diag-missing { color: var(--danger); font-weight: 600; }
.diag-ok { color: var(--success); font-weight: 600; }
.rec-list { display: flex; flex-direction: column; gap: 0.75rem; }
.rec-item { background: var(--surface); border: 1px solid var(--border); border-left-width: 4px; border-radius: var(--radius); padding: 0.85rem 1.1rem; }
.rec-Immediate { border-left-color: var(--danger); }
.rec-High { border-left-color: var(--warning); }
.rec-Medium { border-left-color: var(--accent); }
.rec-Low { border-left-color: var(--muted); }
.rec-prio { font-size: 0.7rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em; margin-right: 0.5rem; }
.rec-Immediate .rec-prio { color: var(--danger); }
.rec-High .rec-prio { color: var(--warning); }
.rec-Medium .rec-prio { color: var(--accent); }
.rec-Low .rec-prio { color: var(--muted); }
.rec-text { font-size: 0.88rem; }
.rec-est { font-size: 0.78rem; color: var(--muted); margin-top: 0.25rem; }
.divider { max-width: 1100px; margin: 0 auto; border: none; border-top: 1px solid var(--border); }
footer { max-width: 1100px; margin: 0 auto; padding: 1.5rem 2rem; text-align: center; color: var(--muted); font-size: 0.78rem; }
footer .src { font-family: var(--mono); font-size: 0.72rem; display: block; margin-top: 0.3rem; word-break: break-all; }
@media (max-width: 640px) {
  .top-nav { padding: 0.5rem 1rem; gap: 0.75rem; }
  .hero { padding: 1.5rem 1rem 1rem; }
  .hero h1 { font-size: 1.4rem; }
  .hero-stats { gap: 1.25rem; }
  .hero-stat .num { font-size: 1.4rem; }
  .section { padding: 1.25rem 1rem; }
  .slowest-grid { grid-template-columns: 1fr; }
  .gantt-label { width: 120px; }
}
@media print { .top-nav { position: static; } }
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: var(--muted); }

/* Expandable detail rows (LLM 步骤展开查看工具调用详情) */
.detail-toggle { cursor: pointer; color: var(--accent); font-size: 0.72rem; font-weight: 600; user-select: none; white-space: nowrap; }
.detail-toggle:hover { text-decoration: underline; }
tr.detail-row td { background: var(--bg); padding: 0.75rem 1rem; border-bottom: 1px solid var(--border); }
tr.detail-row[hidden] { display: none; }
.detail-box { display: flex; flex-direction: column; gap: 0.5rem; }
.detail-item { border: 1px solid var(--border); border-radius: 6px; overflow: hidden; }
.detail-item-hdr { display: flex; align-items: center; gap: 0.5rem; padding: 0.4rem 0.6rem; background: var(--surface); border-bottom: 1px solid var(--border); font-size: 0.78rem; }
.detail-item-hdr .tool-name { font-family: var(--mono); font-weight: 700; }
.detail-item-hdr .tool-status { font-size: 0.68rem; padding: 1px 6px; border-radius: 3px; font-weight: 600; }
.detail-item-hdr .tool-status.t-pass { background: var(--success-light); color: var(--success); }
.detail-item-hdr .tool-status.t-fail { background: var(--danger-light); color: var(--danger); }
.detail-item-hdr .tool-status.t-incomplete { background: var(--warning-light); color: var(--warning); }
.detail-item-body { padding: 0; }
.detail-pre { margin: 0; padding: 0.5rem 0.6rem; font-family: var(--mono); font-size: 0.72rem; line-height: 1.5; white-space: pre-wrap; word-break: break-word; max-height: 400px; overflow-y: auto; background: var(--surface); }
.detail-label { font-size: 0.68rem; font-weight: 700; color: var(--muted); padding: 0.3rem 0.6rem 0; text-transform: uppercase; letter-spacing: 0.5px; }
"""


# ==================== 数据源解析 ====================

def load_trace_json(path):
    """加载 trace.json，返回 (data, error)。"""
    if not os.path.exists(path):
        return None, "文件不存在: %s" % path
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f), None
    except Exception as e:
        return None, "读取失败 %s: %s" % (path, e)


def find_trace_dirs(flow_type):
    """找所有匹配 flow_type 的 trace 目录，按目录名排序（序号小→大）。
    flow_type 如 'test.verify'；目录名前缀为去点形式 'testverify'。
    返回绝对路径列表。
    """
    prefix = flow_type.replace(".", "")
    if not os.path.isdir(PROFILER_BASE):
        return []
    matches = []
    for name in os.listdir(PROFILER_BASE):
        full = os.path.join(PROFILER_BASE, name)
        if not os.path.isdir(full):
            continue
        # 目录名形如 testverify_2026082401 或 specclarify_2026082501
        if name.startswith(prefix + "_") or name == prefix:
            # 再校验内部 trace.json 的 flow_type 字段（防止前缀误匹配）
            tj = os.path.join(full, "trace.json")
            if os.path.exists(tj):
                data, _ = load_trace_json(tj)
                if data and data.get("flow_type") == flow_type:
                    matches.append(full)
                elif data is None:
                    # trace.json 损坏也收录，后续报错
                    matches.append(full)
    # 按目录名排序（序号自然递增）
    matches.sort(key=lambda p: os.path.basename(p))
    return matches


def resolve_trace_source(phase_info, trace_dir=None, aggregate=False):
    """解析数据源。
    返回 (list_of_trace_data, list_of_dir_paths, error)。
    - trace_dir 显式指定：单目录
    - aggregate：所有匹配目录
    - 默认：序号最大那个
    """
    if trace_dir:
        td = trace_dir if os.path.isabs(trace_dir) else os.path.join(PROFILER_BASE, trace_dir)
        if not os.path.isdir(td):
            return None, None, "trace 目录不存在: %s" % td
        data, err = load_trace_json(os.path.join(td, "trace.json"))
        if err:
            return None, [td], err
        return [data], [td], None
    dirs = find_trace_dirs(phase_info["flow"])
    if not dirs:
        return None, None, "无匹配 flow_type=%s 的 trace 目录（先跑 %s 命令产生 trace）" % (
            phase_info["flow"], phase_info["name"])
    if aggregate:
        traces = []
        used = []
        for d in dirs:
            data, err = load_trace_json(os.path.join(d, "trace.json"))
            if err:
                continue
            traces.append(data)
            used.append(d)
        if not traces:
            return None, dirs, "所有匹配目录的 trace.json 均不可读"
        return traces, used, None
    # 默认取最新（序号最大）
    latest = dirs[-1]
    data, err = load_trace_json(os.path.join(latest, "trace.json"))
    if err:
        return None, [latest], err
    return [data], [latest], None


def load_runs():
    """加载 runs.jsonl，返回 list。"""
    if not os.path.exists(RUNS_FILE):
        return []
    runs = []
    with open(RUNS_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                runs.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return runs


# ==================== 计价 ====================
# 读取 config/pricing.yaml，按汇率把美金换算成人民币；遍历 llm_steps + totals 算费用。
# 失败/缺失时不阻断报告生成，cost 占位符填占位符或 ¥0.00。

_PRICING_CACHE = None  # 模块级缓存，避免重复读盘


def load_pricing():
    """加载 pricing.yaml，返回 dict。缺失或语法错误返回 None（不阻断）。"""
    global _PRICING_CACHE
    if _PRICING_CACHE is not None:
        return _PRICING_CACHE
    if not os.path.exists(PRICING_FILE):
        return None
    try:
        import yaml
    except ImportError:
        print("[警告] PyYAML 未安装，跳过计价", file=sys.stderr)
        return None
    try:
        with open(PRICING_FILE, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception as e:
        print("[警告] pricing.yaml 读取失败: %s（跳过计价）" % e, file=sys.stderr)
        return None
    if not isinstance(data, dict):
        return None
    # 兼容字段名：默认 *_usd，旧式直接人民币字段（input/output/cache_read/cache_write）也支持
    _PRICING_CACHE = data
    return data


def get_model_price(pricing, provider_id, model_id):
    """按优先级匹配模型价格，返回 dict（人民币单价）。
    优先级：provider:model_id > model_id > default。
    返回字段：input / output / cache_read / cache_write / reasoning_as_output / context / configured
    缺失字段按 0 处理。
    """
    if not pricing or not isinstance(pricing, dict):
        return {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0,
                "reasoning_as_output": True, "context": "-", "configured": False}
    rate = float(pricing.get("exchange_rate_usd_to_cny", 1.0) or 1.0)
    models = pricing.get("models", {}) or {}
    default = pricing.get("default", {}) or {}

    matched = None
    if provider_id and model_id:
        key = "%s:%s" % (provider_id, model_id)
        if key in models:
            matched = models[key]
    if matched is None and model_id and model_id in models:
        matched = models[model_id]
    if matched is None:
        matched = default

    def _val(d, field):
        """优先 *_usd 字段 × 汇率；缺失时回退到人民币字段（不带 _usd 后缀）。"""
        if not isinstance(d, dict):
            return 0.0
        usd = d.get(field + "_usd")
        if usd is not None:
            try:
                return float(usd) * rate
            except (TypeError, ValueError):
                return 0.0
        # 旧式直接人民币字段
        v = d.get(field)
        if v is not None:
            try:
                return float(v)
            except (TypeError, ValueError):
                return 0.0
        return 0.0

    configured = matched is not None and matched is not default
    # default 全 0 也算未配置
    if matched is default:
        configured = (_val(default, "input") + _val(default, "output") +
                     _val(default, "cache_read") + _val(default, "cache_write")) > 0
    return {
        "input": _val(matched, "input"),
        "output": _val(matched, "output"),
        "cache_read": _val(matched, "cache_read"),
        "cache_write": _val(matched, "cache_write"),
        "reasoning_as_output": bool(matched.get("reasoning_as_output", True) if isinstance(matched, dict) else True),
        "context": (matched.get("context", "-") if isinstance(matched, dict) else "-"),
        "configured": configured,
    }


def calc_step_cost(tokens, price):
    """计算单步费用（人民币元）。
    tokens 形如 {input, output, reasoning, cache: {read, write}}。
    返回 (input_cost, cache_read_cost, cache_write_cost, output_cost, total)。
    """
    if not isinstance(tokens, dict):
        tokens = {}
    cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}
    inp = float(tokens.get("input", 0) or 0)
    out = float(tokens.get("output", 0) or 0)
    reasoning = float(tokens.get("reasoning", 0) or 0)
    cache_read = float(cache.get("read", 0) or 0)
    cache_write = float(cache.get("write", 0) or 0)

    unit = 1000000.0
    p_input = float(price.get("input", 0) or 0)
    p_output = float(price.get("output", 0) or 0)
    p_cache_read = float(price.get("cache_read", 0) or 0)
    p_cache_write = float(price.get("cache_write", 0) or 0)
    reasoning_as_output = bool(price.get("reasoning_as_output", True))

    input_cost = inp * p_input / unit
    cache_read_cost = cache_read * p_cache_read / unit
    cache_write_cost = cache_write * p_cache_write / unit
    if reasoning_as_output:
        output_cost = (out + reasoning) * p_output / unit
    else:
        # reasoning 算输入价
        output_cost = out * p_output / unit
        input_cost = input_cost + reasoning * p_input / unit
    total = input_cost + cache_read_cost + cache_write_cost + output_cost
    return (input_cost, cache_read_cost, cache_write_cost, output_cost, total)


def calc_trace_cost(trace, pricing, steps_override=None):
    """遍历 llm_steps + totals，返回汇总结构（见执行文档 §2.2）。
    steps_override 可选：传入已 attach 过 session_id 的 steps（用于 generate_optimize 直读 trace 时）；
    若不传则从 trace.llm_steps 取（build_context 已就地 attach 过，引用同一数组）。
    """
    empty = {
        "total": 0.0, "input_cost": 0.0, "cache_read_cost": 0.0,
        "cache_write_cost": 0.0, "output_cost": 0.0,
        "by_model": {}, "by_session": {}, "steps_cost": [], "price_used": {},
        "configured": False, "exchange_rate": 1.0,
    }
    if not isinstance(trace, dict):
        return empty
    env = trace.get("environment", {}) or {}
    root_model = env.get("root_model", {}) or {}
    root_provider = root_model.get("providerID", "")
    root_model_id = root_model.get("modelID", "")
    price = get_model_price(pricing, root_provider, root_model_id)

    if not pricing or not price.get("configured"):
        # 未配置价格：返回零值 + price_used，但 steps_cost 列表为空（render_llm_steps_table fallback 到原 cost）
        empty["price_used"] = price
        empty["configured"] = False
        empty["exchange_rate"] = float(pricing.get("exchange_rate_usd_to_cny", 1.0)) if pricing else 1.0
        return empty

    # P3.1: 用 sessions 反查 step 的 session 元信息（兼容老 trace fallback）
    sessions = trace.get("sessions", []) or []
    sess_by_id = {}
    for s in sessions:
        if isinstance(s, dict):
            sid = s.get("sessionId") or s.get("session_id")
            if sid:
                sess_by_id[sid] = s

    steps = steps_override if steps_override is not None else (trace.get("llm_steps", []) or [])
    by_model = {}
    by_session = {}
    steps_cost = []
    sum_input = sum_cache_read = sum_cache_write = sum_output = 0.0

    for s in steps:
        s_tokens = s.get("tokens", {}) or {}
        # 单步模型优先于 root_model
        s_provider = s.get("provider_id", "") or root_provider
        s_model_id = s.get("model_id", "") or root_model_id
        if s_model_id and (s_model_id != root_model_id):
            s_price = get_model_price(pricing, s_provider, s_model_id)
        else:
            s_price = price
        ic, crc, cwc, oc, tot = calc_step_cost(s_tokens, s_price)
        steps_cost.append(tot)
        sum_input += ic
        sum_cache_read += crc
        sum_cache_write += cwc
        sum_output += oc
        # by_model 累计（保留兼容）
        mk = s_model_id or root_model_id or "?"
        bm = by_model.setdefault(mk, {
            "input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0,
            "input_cost": 0.0, "cache_read_cost": 0.0, "cache_write_cost": 0.0, "output_cost": 0.0, "total": 0.0,
            "price": s_price,
        })
        st_cache = s_tokens.get("cache") if isinstance(s_tokens.get("cache"), dict) else {}
        bm["input"] += float(s_tokens.get("input", 0) or 0)
        bm["output"] += float(s_tokens.get("output", 0) or 0)
        bm["reasoning"] += float(s_tokens.get("reasoning", 0) or 0)
        bm["cache_read"] += float(st_cache.get("read", 0) or 0)
        bm["cache_write"] += float(st_cache.get("write", 0) or 0)
        bm["input_cost"] += ic
        bm["cache_read_cost"] += crc
        bm["cache_write_cost"] += cwc
        bm["output_cost"] += oc
        bm["total"] += tot
        # P3.1: by_session 累计（按子 Agent 拆分成本，更直观）
        sid = s.get("session_id") or ""
        if not sid:
            continue  # 老 trace 无 session_id 字段时跳过 by_session（by_model 仍生效）
        sess_ag = sess_by_id.get(sid) or {}
        bs = by_session.setdefault(sid, {
            "session_id": sid,
            "session_role": s.get("session_role") or sess_ag.get("role") or "",
            "session_title": s.get("session_title") or sess_ag.get("title") or "",
            "input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0,
            "input_cost": 0.0, "cache_read_cost": 0.0, "cache_write_cost": 0.0, "output_cost": 0.0,
            "total": 0.0, "step_count": 0,
        })
        bs["input"] += float(s_tokens.get("input", 0) or 0)
        bs["output"] += float(s_tokens.get("output", 0) or 0)
        bs["reasoning"] += float(s_tokens.get("reasoning", 0) or 0)
        bs["cache_read"] += float(st_cache.get("read", 0) or 0)
        bs["cache_write"] += float(st_cache.get("write", 0) or 0)
        bs["input_cost"] += ic
        bs["cache_read_cost"] += crc
        bs["cache_write_cost"] += cwc
        bs["output_cost"] += oc
        bs["total"] += tot
        bs["step_count"] += 1

    # 同时校验 totals.tokens（防止 llm_steps 缺失时仍能用 totals 算）
    totals = trace.get("totals", {}) or {}
    t_tokens = totals.get("tokens", {}) or {}
    if not steps:
        # 无步骤数据，用 totals 直接算
        t_cache = {"read": t_tokens.get("cache_read", 0), "write": t_tokens.get("cache_write", 0)}
        syn_tokens = {
            "input": t_tokens.get("input", 0), "output": t_tokens.get("output", 0),
            "reasoning": t_tokens.get("reasoning", 0), "cache": t_cache,
        }
        ic, crc, cwc, oc, tot = calc_step_cost(syn_tokens, price)
        sum_input, sum_cache_read, sum_cache_write, sum_output = ic, crc, cwc, oc
        by_model[root_model_id or "?"] = {
            "input": syn_tokens["input"], "output": syn_tokens["output"],
            "reasoning": syn_tokens["reasoning"], "cache_read": t_cache["read"],
            "cache_write": t_cache["write"], "input_cost": ic, "cache_read_cost": crc,
            "cache_write_cost": cwc, "output_cost": oc, "total": tot, "price": price,
        }
        steps_cost = [tot]

    total = sum_input + sum_cache_read + sum_cache_write + sum_output
    return {
        "total": total,
        "input_cost": sum_input,
        "cache_read_cost": sum_cache_read,
        "cache_write_cost": sum_cache_write,
        "output_cost": sum_output,
        "by_model": by_model,
        "by_session": by_session,
        "steps_cost": steps_cost,
        "price_used": price,
        "configured": True,
        "exchange_rate": float(pricing.get("exchange_rate_usd_to_cny", 1.0) if pricing else 1.0),
    }


def fmt_money(yuan):
    """格式化金额：¥0.9774 / ¥1.2345 / ¥0.00（<0.01 显示 ¥0.00）。"""
    try:
        v = float(yuan)
    except (TypeError, ValueError):
        return "¥0.00"
    if v == 0:
        return "¥0.00"
    if v < 0.01:
        return "¥%.4f" % v
    return "¥%.4f" % v


def _fmt_price_unit(yuan_per_m):
    """单价格式化：¥10.08 / 1M。"""
    try:
        v = float(yuan_per_m)
    except (TypeError, ValueError):
        v = 0.0
    if v == 0:
        return "¥0.00 / 1M"
    if v < 0.01:
        return "¥%.4f / 1M" % v
    if v < 1:
        return "¥%.4f / 1M" % v
    return "¥%.2f / 1M" % v


def render_pricing_detail(cost_data, pricing):
    """渲染计价明细 section HTML。"""
    if not pricing:
        return '<div class="desc">未配置 pricing.yaml（路径：skills/play-profile/play-profile-skill/config/pricing.yaml），跳过计价。</div>'
    if not cost_data.get("configured"):
        price = cost_data.get("price_used") or {}
        return ('<div class="desc">未命中模型价格（pricing.yaml 中无匹配 model_id），跳过计价。'
                '请在 pricing.yaml 的 models 节添加该模型，价格参考 aimeter 模型广场。</div>')
    price = cost_data.get("price_used") or {}
    rate = cost_data.get("exchange_rate", 1.0)

    # 模型表
    by_model = cost_data.get("by_model", {}) or {}
    model_rows = ""
    for mk, bm in by_model.items():
        p = bm.get("price") or {}
        model_rows += ('<tr><td class="mono">%s</td><td>%s</td>'
                       '<td class="num-r mono">%s</td><td class="num-r mono">%s</td>'
                       '<td class="num-r mono">%s</td><td class="num-r mono">%s</td>'
                       '<td class="num-r mono" style="color:var(--warning);font-weight:700">%s</td></tr>') % (
            esc(mk), esc(p.get("context", "-")),
            _fmt_price_unit(p.get("input", 0)), _fmt_price_unit(p.get("output", 0)),
            _fmt_price_unit(p.get("cache_read", 0)), _fmt_price_unit(p.get("cache_write", 0)),
            fmt_money(bm.get("total", 0)))
    model_html = ('<table><thead><tr><th>模型</th><th>上下文</th>'
                  '<th class="num-r">输入单价</th><th class="num-r">输出单价</th>'
                  '<th class="num-r">缓存读单价</th><th class="num-r">缓存写单价</th>'
                  '<th class="num-r">小计</th></tr></thead><tbody>%s</tbody></table>') % model_rows

    # P3.1: 按会话拆分（main + 各子 Agent）— 比 by_model 更直观（单模型 trace 时 by_model 只 1 行）
    by_session = cost_data.get("by_session", {}) or {}
    session_rows = ""
    # 按 main 在前、child 按 step_count 倒序排
    def _sort_key(item):
        sid, bs = item
        return (0 if bs.get("session_role") == "main" else 1, -bs.get("step_count", 0))
    for sid, bs in sorted(by_session.items(), key=_sort_key):
        role = bs.get("session_role", "?")
        role_label = "主" if role == "main" else "子"
        role_cls = "t-pass" if role == "main" else "t-warn"
        short_t = _short_session_title(bs.get("session_title", ""), role)
        session_rows += ('<tr><td><span class="%s">[%s]</span> %s</td>'
                         '<td class="num-r mono">%d</td>'
                         '<td class="num-r mono">%s</td><td class="num-r mono">%s</td>'
                         '<td class="num-r mono" style="color:var(--warning);font-weight:700">%s</td></tr>') % (
            role_cls, esc(role_label), esc(short_t),
            bs.get("step_count", 0),
            fmt_tokens(bs.get("input", 0) + bs.get("cache_read", 0)),
            fmt_tokens(bs.get("output", 0) + bs.get("reasoning", 0)),
            fmt_money(bs.get("total", 0)))
    if session_rows:
        session_html = ('<table><thead><tr><th>会话</th><th class="num-r">步骤</th>'
                        '<th class="num-r">输入 Token</th><th class="num-r">输出 Token</th>'
                        '<th class="num-r">小计</th></tr></thead><tbody>%s</tbody></table>') % session_rows
    else:
        session_html = '<div class="desc">无 session 关联（trace 缺 session_id 字段，需重采集或老 trace 走 part_id 反查）</div>'

    # 明细行：单价 × 数量 = 小计
    # 算 tokens 总量
    total_input = total_output_raw = total_reasoning = total_cache_read = total_cache_write = 0
    for bm in by_model.values():
        total_input += bm.get("input", 0)
        total_output_raw += bm.get("output", 0)
        total_reasoning += bm.get("reasoning", 0)
        total_cache_read += bm.get("cache_read", 0)
        total_cache_write += bm.get("cache_write", 0)
    output_for_cost = total_output_raw + (total_reasoning if price.get("reasoning_as_output", True) else 0)

    p_input = float(price.get("input", 0) or 0)
    p_output = float(price.get("output", 0) or 0)
    p_cache_read = float(price.get("cache_read", 0) or 0)
    p_cache_write = float(price.get("cache_write", 0) or 0)

    # 无缓存估算成本：把 cache_read 当成 input 全价计费
    no_cache_input_cost = (total_input + total_cache_read) * p_input / 1000000.0
    no_cache_total = no_cache_input_cost + cost_data.get("cache_write_cost", 0) + cost_data.get("output_cost", 0)
    actual_total = cost_data.get("total", 0)
    saved = no_cache_total - actual_total

    rows = [
        ("输入", total_input, p_input, cost_data.get("input_cost", 0), "var(--accent)"),
        ("缓存读", total_cache_read, p_cache_read, cost_data.get("cache_read_cost", 0), "var(--purple)"),
        ("缓存写", total_cache_write, p_cache_write, cost_data.get("cache_write_cost", 0), "var(--cyan)"),
        ("输出 (含 reasoning %s)" % ("+reasoning" if price.get("reasoning_as_output", True) else ""),
         output_for_cost, p_output, cost_data.get("output_cost", 0), "var(--warning)"),
    ]
    detail_rows = ""
    for name, qty, unit_price, subtotal, color in rows:
        detail_rows += ('<tr><td>%s</td><td class="num-r mono">%s</td>'
                        '<td class="num-r mono">%s</td>'
                        '<td class="num-r mono" style="color:%s;font-weight:700">%s</td></tr>') % (
            name, fmt_tokens(qty), _fmt_price_unit(unit_price), color, fmt_money(subtotal))
    detail_rows += ('<tr style="border-top:2px solid var(--border)"><td><strong>合计</strong></td>'
                    '<td class="num-r mono">—</td><td class="num-r mono">—</td>'
                    '<td class="num-r mono" style="color:var(--danger);font-weight:700;font-size:1.05rem">%s</td></tr>') % fmt_money(actual_total)
    detail_html = ('<table><thead><tr><th>项目</th><th class="num-r">Token 数量</th>'
                   '<th class="num-r">单价</th><th class="num-r">小计</th></tr></thead>'
                   '<tbody>%s</tbody></table>') % detail_rows

    # 缓存价值对比
    cache_ratio = (total_cache_read / (total_input + total_cache_read) * 100) if (total_input + total_cache_read) else 0
    cache_html = ('<div class="context-card" style="margin:0.75rem 0">'
                  '<div class="num" style="color:var(--success)">%s</div>'
                  '<div class="label">无缓存估算成本（cache_read 全价计费）</div></div>'
                  '<div class="context-card" style="margin:0.75rem 0">'
                  '<div class="num" style="color:var(--danger)">%s</div>'
                  '<div class="label">实际成本（缓存命中率 %.1f%%）</div></div>'
                  '<div class="context-card" style="margin:0.75rem 0;border-left:4px solid var(--success)">'
                  '<div class="num" style="color:var(--success)">%s</div>'
                  '<div class="label">缓存为您省下</div></div>') % (
        fmt_money(no_cache_total), fmt_money(actual_total), cache_ratio, fmt_money(saved))

    return ('<p class="desc">汇率 1 USD = %.2f CNY；单价单位：每 1M token。</p>'
            '<h3 style="margin:0.75rem 0 0.4rem;font-size:0.95rem">命中模型</h3>%s'
            '<h3 style="margin:1rem 0 0.4rem;font-size:0.95rem">按会话拆分</h3>%s'
            '<h3 style="margin:1rem 0 0.4rem;font-size:0.95rem">费用拆解</h3>%s'
            '<h3 style="margin:1rem 0 0.4rem;font-size:0.95rem">缓存价值</h3>%s') % (
        rate, model_html, session_html, detail_html, cache_html)


# ==================== section 渲染 ====================

def _attach_session_to_steps(steps, trace):
    """给每个 LlmStep 内存层注入 session_id / session_role / session_title。
    新 trace（profiler-usage）push 时已塞 session_id，直接用；
    老 trace 无此字段，用 step.part_id 反查 parts[].part.sessionID + sessions[] 反查 role/title。
    就地修改 steps 对象，不写回 trace.json（仅内存层）。
    """
    if not steps:
        return
    parts = trace.get("parts", []) or []
    sessions = trace.get("sessions", []) or []
    # 建 part_id -> sessionID 反查表
    part_to_sid = {}
    for pe in parts:
        p = pe.get("part", pe) if isinstance(pe, dict) else {}
        if isinstance(p, dict):
            pid = p.get("id")
            sid = p.get("sessionID") or p.get("__sessionID")
            if pid and sid:
                part_to_sid[pid] = sid
    # 建 sessionId -> SessionAgg 映射（兼容 camelCase 与 snake_case）
    sess_by_id = {}
    for s in sessions:
        if isinstance(s, dict):
            sid = s.get("sessionId") or s.get("session_id")
            if sid:
                sess_by_id[sid] = s
    # 给每个 step 注入（缺失时用 fallback）
    for step in steps:
        if not isinstance(step, dict):
            continue
        sid = step.get("session_id")
        if not sid:
            pid = step.get("part_id", "")
            sid = part_to_sid.get(pid)
            if sid:
                step["session_id"] = sid
        if sid:
            sess = sess_by_id.get(sid)
            if sess:
                if not step.get("session_role"):
                    step["session_role"] = sess.get("role")
                if not step.get("session_title"):
                    step["session_title"] = sess.get("title")


def _short_session_title(title, role, max_len=20):
    """缩略 session 标题用于表格显示。main 返回 'main'，child 截断到 max_len。"""
    if role == "main":
        return "main"
    if not title:
        return "child"
    t = str(title)
    # 去掉常见后缀 "(@general subagent)"
    t = re.sub(r"\s*\(?\s*@[\w\s]+subagent\)?\s*$", "", t, flags=re.IGNORECASE).strip()
    if len(t) > max_len:
        t = t[:max_len - 1] + "…"
    return t


def _status_class(status):
    return {"completed": "st-pass", "failed": "st-fail", "aborted": "st-fail", "active": "st-warn"}.get(status, "st-warn")


def _filter_spans(spans):
    """过滤调试/基础设施 span（phase.mark / command.complete）。"""
    exclude = {"phase.mark", "command.complete"}
    return [s for s in (spans or []) if s.get("name") not in exclude]


def render_span_timeline(spans, expected):
    """span 甘特图（按预期 span 顺序高亮，缺失标红）。"""
    spans = _filter_spans(spans)
    if not spans:
        return '<div class="desc">无 span 记录</div>'
    starts = [s.get("start", 0) or 0 for s in spans]
    ends = [s.get("end", 0) or 0 for s in spans]
    chart_start = min(starts) if starts else 0
    total = (max(ends) if ends else 0) - chart_start
    if total <= 0:
        return '<div class="desc">无效时长</div>'
    colors = ["#2563eb", "#16a34a", "#7c3aed", "#0891b2", "#d97706", "#dc2626"]
    # 按 expected 顺序排，expected 中缺失的 span 也列出标红
    by_name = {}
    for s in spans:
        by_name.setdefault(s.get("name", "?"), []).append(s)
    ordered_names = []
    for e in expected:
        if e not in [n for n, _ in by_name.items()]:
            ordered_names.append((e, True))  # 缺失
    for n in by_name:
        ordered_names.append((n, False))
    html = '<div class="gantt">'
    for i, (name, missing) in enumerate(ordered_names):
        if missing:
            html += '<div class="gantt-row"><div class="gantt-label" title="%s">%s</div><div class="gantt-track"><span class="diag-missing" style="font-size:0.78rem;padding-left:6px">[缺失]</span></div><div class="gantt-time">-</div></div>' % (
                esc(name), esc(name))
            continue
        color = colors[i % len(colors)]
        for s in by_name[name]:
            start = s.get("start", 0)
            end = s.get("end", start)
            dur = (end or start) - start
            left_pct = (start - chart_start) / total * 100 if chart_start else 0
            width_pct = dur / total * 100 if total else 0
            tc = s.get("tool_calls", 0)
            html += '<div class="gantt-row"><div class="gantt-label" title="%s">%s</div><div class="gantt-track"><div class="gantt-bar" style="left:%.1f%%;width:%.1f%%;background:%s">%s</div></div><div class="gantt-time">%s</div></div>' % (
                esc(name), esc(name), left_pct, max(width_pct, 1), color, fmt_ms(dur), fmt_ms(dur))
            if tc:
                html = html[:-12] + ' · %d tool</div></div><div class="gantt-time">%s</div></div>' % (tc, fmt_ms(dur)) if False else html
    html += '</div>'
    return html


def _format_tool_detail(tool_entry, idx):
    """渲染单个 tool 的 input/output 详情（移植自 generate_trace_html.py）。"""
    tool = tool_entry.get("tool", tool_entry)
    if not isinstance(tool, dict):
        return ""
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
        try:
            inp_str = json.dumps(inp, ensure_ascii=False, indent=2)
        except Exception:
            inp_str = str(inp)
    else:
        inp_str = str(inp) if inp else ""
    # output
    out = state.get("output", "")
    if isinstance(out, (dict, list)):
        try:
            out_str = json.dumps(out, ensure_ascii=False, indent=2)
        except Exception:
            out_str = str(out)
    else:
        out_str = str(out) if out else ""
    html = '<div class="detail-item">'
    hdr = ('<div class="detail-item-hdr">'
           '<span class="tool-name">%s</span>'
           '<span class="tool-status %s">%s</span>'
           '<span style="color:var(--muted);font-size:0.78rem">%s</span>') % (
        esc(name), st_cls, st_zh, fmt_ms(dur))
    if title:
        hdr += '<span style="color:var(--muted);font-size:0.72rem">%s</span>' % esc(title[:80])
    hdr += ('<span style="color:var(--muted);font-size:0.68rem;margin-left:auto">%s</span>'
            '</div>') % esc(str(call_id)[-16:])
    html += hdr
    html += '<div class="detail-item-body">'
    if inp_str:
        html += '<div class="detail-label">Input</div><pre class="detail-pre">%s</pre>' % esc(inp_str)
    if out_str:
        html += '<div class="detail-label">Output</div><pre class="detail-pre">%s</pre>' % esc(out_str)
    if not inp_str and not out_str:
        html += '<div class="detail-label">无 input/output 数据</div>'
    html += '</div></div>'
    return html


def render_llm_steps_table(steps, tools=None, steps_cost=None):
    if not steps:
        return '<div class="desc">无 LLM 步骤</div>'
    steps = sorted(steps, key=lambda s: s.get("step_index", 0))
    tool_by_msg = {}
    if tools:
        for t in tools:
            tool = t.get("tool", t) if isinstance(t, dict) else t
            mid = tool.get("messageID", "") if isinstance(tool, dict) else ""
            if mid:
                tool_by_msg.setdefault(mid, []).append(t)
    # 按 session_id 分组（缺失 session_id 的归到 "unknown" 组）
    groups = []  # [(sid, role, title, [step_indices])]
    sid_to_group = {}
    for s_idx, s in enumerate(steps):
        sid = s.get("session_id") or "unknown"
        if sid not in sid_to_group:
            role = s.get("session_role") or ("main" if sid == "unknown" else "child")
            title = s.get("session_title") or ""
            g = {"sid": sid, "role": role, "title": title, "step_indices": []}
            sid_to_group[sid] = g
            groups.append(g)
        sid_to_group[sid]["step_indices"].append(s_idx)
    # 表头加「会话」列（12 列），colspan 同步改为 12
    html = '<table><thead><tr><th>#</th><th>会话</th><th>原因</th><th>模型</th><th class="num-r">墙钟</th><th class="num-r">推理</th><th class="num-r">输入</th><th class="num-r">输出</th><th class="num-r">缓存读</th><th class="num-r">成本</th><th>工具</th><th>详情</th></tr></thead><tbody>'
    has_detail = False
    for g in groups:
        # 分组分隔行：显示 session 标题 + 该组 step 数 + 小计成本
        group_step_count = len(g["step_indices"])
        group_cost = 0.0
        group_wall_ms = 0
        for si in g["step_indices"]:
            if steps_cost and si < len(steps_cost):
                group_cost += steps_cost[si]
            s = steps[si]
            wm = s.get("wall_ms")
            if wm is None:
                wm = (s.get("end_observed", 0) - s.get("start_observed", 0)) if s.get("end_observed") else 0
            group_wall_ms += wm
        short_t = _short_session_title(g["title"], g["role"])
        role_label = "主 Agent" if g["role"] == "main" else "子 Agent"
        role_cls = "t-pass" if g["role"] == "main" else "t-warn"
        html += '<tr class="session-group-row"><td colspan="12" style="background:var(--accent-light);font-weight:700;font-size:0.85rem;padding:0.6rem 0.75rem"><span class="%s">[%s]</span> %s <span style="color:var(--muted);font-weight:400;font-size:0.78rem;margin-left:0.5rem">%d 步 · %s · %s</span></td></tr>' % (
            role_cls, esc(role_label), esc(short_t), group_step_count, fmt_ms(group_wall_ms), fmt_money(group_cost))
        # 该组所有 step 行
        for s_idx in g["step_indices"]:
            s = steps[s_idx]
            idx = s.get("step_index", "?")
            reason = s.get("reason", "-") or "-"
            model = s.get("model_id", "-") or "-"
            tokens = s.get("tokens", {}) or {}
            wall_ms = s.get("wall_ms")
            if wall_ms is None:
                wall_ms = (s.get("end_observed", 0) - s.get("start_observed", 0)) if s.get("end_observed") else 0
            reasoning_ms = s.get("reasoning_ms") or 0
            # 优先用 steps_cost[i]（pricing 算出的人民币金额），否则回退原 cost 字段
            if steps_cost and s_idx < len(steps_cost):
                cost_str = fmt_money(steps_cost[s_idx])
            else:
                cv = s.get("cost", 0)
                try:
                    cv = float(cv) if cv else 0
                except (TypeError, ValueError):
                    cv = 0
                cost_str = fmt_money(cv) if cv > 0 else "¥0.00"
            cache_read = 0
            cache = tokens.get("cache")
            if isinstance(cache, dict):
                cache_read = cache.get("read", 0)
            mid = s.get("message_id", "")
            linked = tool_by_msg.get(mid, [])
            tool_cell = '<span class="mono">%d</span>' % len(linked) if linked else '<span class="desc">-</span>'
            # 会话列：子 agent 显示缩略标题，主 Agent 显示 main（淡灰）
            sess_cell = '<span class="mono" style="font-size:0.7rem;color:var(--muted)">%s</span>' % esc(short_t)
            # 子 agent 步骤行背景色淡黄
            row_cls = 'llm-child-row' if g["role"] == "child" else ''
            # 展开 toggle（仅当该步骤有工具调用时）
            toggle_cell = '<span class="desc">-</span>'
            detail_row = ""
            if linked:
                has_detail = True
                row_id = 'llm-step-%s-detail' % idx
                toggle_cell = '<span class="detail-toggle" data-target="%s" onclick="toggleDetail(\'%s\')">展开</span>' % (row_id, row_id)
                detail_html = '<div class="detail-box">'
                for ti, t in enumerate(linked):
                    detail_html += _format_tool_detail(t, ti)
                detail_html += '</div>'
                detail_row = '<tr class="detail-row" id="%s" hidden><td colspan="12">%s</td></tr>' % (row_id, detail_html)
            html += '<tr id="llm-step-%s" class="%s"><td class="mono">%s</td><td>%s</td><td>%s</td><td class="mono">%s</td><td class="num-r mono">%s</td><td class="num-r mono" style="color:var(--purple)">%s</td><td class="num-r mono">%s</td><td class="num-r mono">%s</td><td class="num-r mono">%s</td><td class="num-r mono">%s</td><td>%s</td><td>%s</td></tr>' % (
                esc(idx), row_cls, esc(idx), sess_cell, esc(reason), esc(model), fmt_ms(wall_ms), fmt_ms(reasoning_ms),
                fmt_tokens(tokens.get("input", 0)), fmt_tokens(tokens.get("output", 0)),
                fmt_tokens(cache_read), cost_str, tool_cell, toggle_cell)
            html += detail_row
    html += '</tbody></table>'
    # 仅当至少有一个步骤含工具详情时注入 toggleDetail JS（避免无意义脚本）
    if has_detail:
        html += """
<script>
function toggleDetail(id) {
  var row = document.getElementById(id);
  if (!row) return;
  var hidden = row.hasAttribute('hidden');
  if (hidden) { row.removeAttribute('hidden'); } else { row.setAttribute('hidden', ''); }
  var toggle = document.querySelector('[data-target="' + id + '"]');
  if (toggle) { toggle.textContent = hidden ? '展开' : '收起'; }
}
</script>
"""
    return html


def render_tools_table(tools):
    if not tools:
        return '<div class="desc">无工具调用</div>'
    # 过滤 trace_mark
    tools = [t for t in tools if (t.get("tool", t).get("tool", "?") if isinstance(t.get("tool", t), dict) else "?") != "trace_mark"]
    if not tools:
        return '<div class="desc">无业务工具调用（已排除 trace_mark）</div>'
    html = '<table><thead><tr><th>工具名</th><th>状态</th><th class="num-r">耗时</th><th>调用ID</th></tr></thead><tbody>'
    for t in tools:
        tool = t.get("tool", t) if isinstance(t, dict) else t
        if not isinstance(tool, dict):
            continue
        name = tool.get("tool", "?")
        state = tool.get("state", {}) if isinstance(tool.get("state"), dict) else {}
        status = state.get("status", "?")
        dur = tool.get("duration_ms")
        if dur is None:
            tm = state.get("time", {}) if isinstance(state.get("time"), dict) else {}
            dur = (tm.get("end", 0) - tm.get("start", 0)) if tm.get("start") and tm.get("end") else 0
        call_id = tool.get("callID", tool.get("call_id", "-"))
        st_cls = {"completed": "t-pass", "error": "t-fail", "incomplete": "t-warn"}.get(status, "t-warn")
        st_zh = {"completed": "完成", "error": "失败", "incomplete": "未完成"}.get(status, status)
        html += '<tr><td class="mono">%s</td><td class="%s">%s</td><td class="num-r mono">%s</td><td class="mono" style="font-size:0.72rem">%s</td></tr>' % (
            esc(name), st_cls, st_zh, fmt_ms(dur), esc(str(call_id)[-12:]))
    html += '</tbody></table>'
    return html


def render_slowest(steps, tools, spans):
    """慢点 Top3：LLM step / tool / span。"""
    # LLM steps
    slow_steps = sorted(steps or [], key=lambda s: -(s.get("wall_ms", 0) or (s.get("end_observed", 0) - s.get("start_observed", 0)) if s.get("end_observed") else 0))[:3]
    steps_html = ""
    for s in slow_steps:
        wall = s.get("wall_ms")
        if wall is None:
            wall = (s.get("end_observed", 0) - s.get("start_observed", 0)) if s.get("end_observed") else 0
        reason = (s.get("reason") or "-")[:24]
        # P3.1: 加 session 标签，便于看出慢点属于哪个子 Agent
        sess_label = _short_session_title(s.get("session_title"), s.get("session_role"), max_len=16)
        sess_tag = '<span style="color:var(--muted);font-size:0.68rem;margin-left:0.3rem">[%s]</span>' % esc(sess_label) if sess_label else ''
        steps_html += '<div class="slowest-item"><span class="name">#%s %s%s</span><span class="val">%s</span></div>' % (
            esc(s.get("step_index", "?")), esc(reason), sess_tag, fmt_ms(wall))
    if not steps_html:
        steps_html = '<div class="desc">无</div>'
    # tools
    tool_list = []
    for t in (tools or []):
        tool = t.get("tool", t) if isinstance(t, dict) else t
        if not isinstance(tool, dict):
            continue
        name = tool.get("tool", "?")
        if name == "trace_mark":
            continue
        dur = tool.get("duration_ms")
        if dur is None:
            tm = (tool.get("state", {}) or {}).get("time", {}) if isinstance((tool.get("state", {}) or {}).get("time"), dict) else {}
            dur = (tm.get("end", 0) - tm.get("start", 0)) if tm.get("start") and tm.get("end") else 0
        tool_list.append((name, dur))
    slow_tools = sorted(tool_list, key=lambda x: -x[1])[:3]
    tools_html = ""
    for name, dur in slow_tools:
        tools_html += '<div class="slowest-item"><span class="name">%s</span><span class="val">%s</span></div>' % (
            esc(name[:20]), fmt_ms(dur))
    if not tools_html:
        tools_html = '<div class="desc">无</div>'
    # spans
    span_list = []
    for s in _filter_spans(spans or []):
        wall = (s.get("end", 0) or 0) - (s.get("start", 0) or 0)
        span_list.append((s.get("name", "?"), wall))
    slow_spans = sorted(span_list, key=lambda x: -x[1])[:3]
    spans_html = ""
    for name, wall in slow_spans:
        spans_html += '<div class="slowest-item"><span class="name">%s</span><span class="val">%s</span></div>' % (
            esc(name[:24]), fmt_ms(wall))
    if not spans_html:
        spans_html = '<div class="desc">无</div>'
    return '''<div class="slowest-grid">
  <div class="slowest-card"><h3>慢 LLM 步骤</h3>%s</div>
  <div class="slowest-card"><h3>慢工具</h3>%s</div>
  <div class="slowest-card"><h3>慢 Span</h3>%s</div>
</div>''' % (steps_html, tools_html, spans_html)


def render_time_breakdown(tb):
    if not tb:
        return '<div class="desc">无 Time Breakdown 数据（旧 trace.json）</div>'
    total = tb.get("total_ms", 0) or 1
    llm_wall = tb.get("llm_wall_ms", 0)
    reasoning = tb.get("reasoning_ms", 0)
    tool = tb.get("tool_ms", 0)
    gap = tb.get("gap_ms", 0)
    api_other = max(0, llm_wall - reasoning - tool)
    segs = [
        ("Reasoning", reasoning, "var(--purple)"),
        ("Tool", tool, "var(--warning)"),
        ("API/Other", api_other, "var(--muted)"),
        ("Gap", gap, "var(--border)"),
    ]
    bar = '<div class="bar-container">'
    legend = '<div class="bar-legend">'
    for name, ms, color in segs:
        pct = ms / total * 100 if total > 0 else 0
        bar += '<div class="bar-seg" style="width:%.1f%%;background:%s">%s</div>' % (max(pct, 0.5), color, fmt_ms(ms) if pct > 8 else "")
        legend += '<span><span class="dot" style="background:%s"></span>%s %s</span>' % (color, name, fmt_ms(ms))
    bar += '</div>'
    legend += '</div>'
    summary = '<div class="desc"><strong>总耗时:</strong> %s · <strong>LLM 墙钟:</strong> %s (%.1f%%) · <strong>Gap:</strong> %s (%.1f%%)</div>' % (
        fmt_ms(total), fmt_ms(llm_wall), llm_wall / total * 100 if total else 0, fmt_ms(gap), gap / total * 100 if total else 0)
    return bar + legend + summary


def render_context_footprint(cf, steps):
    if not cf:
        return '<div class="desc">无上下文足迹数据（旧 trace.json）</div>'
    cards = [
        ("峰值上下文", fmt_tokens(cf.get("peak_context", 0)), "var(--accent)"),
        ("平均上下文", fmt_tokens(cf.get("avg_context", 0)), "var(--cyan)"),
        ("新增输入", fmt_tokens(cf.get("fresh_input", 0)), "var(--success)"),
        ("缓存命中率", "%.1f%%" % (cf.get("cache_hit_ratio", 0) * 100), "var(--purple)"),
        ("上下文增长", "+" + fmt_tokens(cf.get("context_growth", 0)), "var(--warning)"),
    ]
    cards_html = '<div class="context-grid">'
    for label, num, color in cards:
        cards_html += '<div class="context-card"><div class="num" style="color:%s">%s</div><div class="label">%s</div></div>' % (color, num, label)
    cards_html += '</div>'
    sparkline = '<div class="context-sparkline">'
    max_ctx = max((s.get("context_tokens", 0) for s in (steps or [])), default=1) or 1
    for s in (steps or []):
        ctx_t = s.get("context_tokens", 0)
        h = ctx_t / max_ctx * 100 if max_ctx > 0 else 0
        growth = s.get("context_growth", 0)
        cls = " growth" if growth > 1000 else ""
        sparkline += '<div class="bar%s" style="height:%.1f%%" title="步骤 %s: %s (增长 %+d)"></div>' % (
            cls, h, s.get("step_index", "?"), fmt_tokens(ctx_t), growth)
    sparkline += '</div>'
    return cards_html + sparkline


def render_phase_diagnosis(trace, phase_info):
    """阶段诊断：对照预期 span 清单，显示每个 span 是否出现、耗时、tool_calls。"""
    expected = phase_info["spans"]
    spans = _filter_spans(trace.get("spans", []))
    by_name = {}
    for s in spans:
        n = s.get("name", "?")
        if n not in by_name:
            by_name[n] = s
        else:
            # 合并同名
            prev = by_name[n]
            prev_dur = (prev.get("end", 0) or 0) - (prev.get("start", 0) or 0)
            cur_dur = (s.get("end", 0) or 0) - (s.get("start", 0) or 0)
            if cur_dur > prev_dur:
                by_name[n] = s
    missing = [n for n in expected if n not in by_name]
    html = '<table class="diag-table"><thead><tr><th>预期 Span</th><th>状态</th><th class="num-r">耗时</th><th class="num-r">工具调用</th><th class="num-r">推理</th></tr></thead><tbody>'
    for n in expected:
        if n in by_name:
            s = by_name[n]
            dur = (s.get("end", 0) or 0) - (s.get("start", 0) or 0)
            tc = s.get("tool_calls", 0)
            rms = s.get("reasoning_ms", 0)
            html += '<tr><td class="mono">%s</td><td class="diag-ok">[出现]</td><td class="num-r mono">%s</td><td class="num-r">%d</td><td class="num-r mono">%s</td></tr>' % (
                esc(n), fmt_ms(dur), tc, fmt_ms(rms))
        else:
            html += '<tr><td class="mono">%s</td><td class="diag-missing">[缺失]</td><td>-</td><td>-</td><td>-</td></tr>' % esc(n)
    html += '</tbody></table>'
    if missing:
        html += '<div class="desc" style="color:var(--danger)">缺失 %d 个预期 span：%s（可能该阶段未完整执行或 trace_mark 未覆盖）</div>' % (
            len(missing), ", ".join(missing))
    else:
        html += '<div class="desc" style="color:var(--success)">所有预期 span 均已出现</div>'
    return html


# ==================== context 构建 ====================

def build_context(trace, phase_info, trace_dirs=None, aggregate=False):
    """构建占位符字典（供模板替换）。"""
    trace = trace if isinstance(trace, dict) else {}
    t = trace.get("time", {}) or {}
    totals = trace.get("totals", {}) or {}
    env = trace.get("environment", {}) or {}
    tokens = totals.get("tokens", {}) or {}
    model = env.get("root_model", {}) or {}
    model_str = "%s/%s" % (model.get("providerID", "?"), model.get("modelID", "?")) if model else "-"
    spans = trace.get("spans", []) or []
    span_groups = trace.get("span_groups", []) or []
    # 过滤 phase/command 基础设施 group
    span_groups = [g for g in span_groups if g.get("group") not in ("phase", "command")]
    sessions = trace.get("sessions", []) or []
    steps = trace.get("llm_steps", []) or []
    # 过滤纯 trace_mark 步骤
    _raw_tools = trace.get("tools", []) or []
    _real_tool_mids = set()
    _any_tool_mids = set()
    for tk in _raw_tools:
        inner = tk.get("tool", tk) if isinstance(tk, dict) else {}
        mid = inner.get("messageID", "") if isinstance(inner, dict) else ""
        name = inner.get("tool", "?") if isinstance(inner, dict) else "?"
        if mid:
            _any_tool_mids.add(mid)
            if name != "trace_mark":
                _real_tool_mids.add(mid)
    _trace_only_mids = _any_tool_mids - _real_tool_mids
    steps = [s for s in steps if s.get("message_id", "") not in _trace_only_mids]
    tools = [t for t in _raw_tools if (t.get("tool", t).get("tool", "?") if isinstance(t.get("tool", t), dict) else "?") != "trace_mark"]
    # P3.1: 给每个 step 注入 session_id / session_role / session_title（兼容老 trace fallback 反查）
    _attach_session_to_steps(steps, trace)
    tb = totals.get("time_breakdown", {}) or {}
    cf = totals.get("context_footprint", {}) or {}
    status = trace.get("status", "?")
    status_zh = {"completed": "已完成", "failed": "失败", "aborted": "已中止", "active": "进行中"}.get(status, status)
    flow_type = trace.get("flow_type", "unknown")
    tid = trace.get("trace_id", "?")
    command = trace.get("command", "") or ""
    tokens_total = sum(tokens.values()) if isinstance(tokens, dict) else 0

    # 计价：加载 pricing.yaml，按 token 算费用
    pricing = load_pricing()
    cost_data = calc_trace_cost(trace, pricing) if pricing else None
    if cost_data:
        cost_total_str = fmt_money(cost_data.get("total", 0)) if cost_data.get("configured") else "¥—"
        cost_input_str = fmt_money(cost_data.get("input_cost", 0)) if cost_data.get("configured") else "¥—"
        cost_cache_read_str = fmt_money(cost_data.get("cache_read_cost", 0)) if cost_data.get("configured") else "¥—"
        cost_cache_write_str = fmt_money(cost_data.get("cache_write_cost", 0)) if cost_data.get("configured") else "¥—"
        cost_output_str = fmt_money(cost_data.get("output_cost", 0)) if cost_data.get("configured") else "¥—"
        exchange_rate = cost_data.get("exchange_rate", 1.0)
        pricing_configured = "true" if cost_data.get("configured") else "false"
        cost_configured_badge = "" if cost_data.get("configured") else ' <span style="font-size:0.7rem;color:var(--muted)">[未配置价格]</span>'
        pricing_detail_html = render_pricing_detail(cost_data, pricing)
        steps_cost = cost_data.get("steps_cost") or []
    else:
        cost_total_str = "¥—"
        cost_input_str = cost_cache_read_str = cost_cache_write_str = cost_output_str = "¥—"
        exchange_rate = 1.0
        pricing_configured = "false"
        cost_configured_badge = ' <span style="font-size:0.7rem;color:var(--muted)">[无 pricing.yaml]</span>'
        pricing_detail_html = '<div class="desc">未配置 pricing.yaml（路径：skills/play-profile/play-profile-skill/config/pricing.yaml），跳过计价。</div>'
        steps_cost = []

    # span 分组卡
    sg_html = ""
    if span_groups:
        sg_html = '<div class="context-grid">'
        for g in span_groups:
            sg_html += '<div class="context-card"><div class="num" style="color:var(--accent)">%d</div><div class="label">%s · %s</div></div>' % (
                g.get("span_count", 0), esc(g.get("group", "default")), fmt_ms(g.get("wall_ms", 0)))
        sg_html += '</div>'
    else:
        sg_html = '<div class="desc">无 span 分组</div>'

    # session 表
    sess_html = ""
    if sessions:
        sess_html = '<table><thead><tr><th>会话</th><th>角色</th><th>标题</th><th class="num-r">步骤</th><th class="num-r">Token</th><th class="num-r">工具</th><th>状态</th></tr></thead><tbody>'
        for s in sessions:
            sid = s.get("sessionId", s.get("session_id", "?"))
            role = s.get("role", "?")
            title = s.get("title") or "-"
            role_zh = {"main": "主", "child": "子"}.get(role, role)
            is_idle = s.get("isIdle", s.get("is_idle", False))
            st_label = "空闲" if is_idle else "活跃"
            st_cls = "t-pass" if is_idle else "t-warn"
            tk = s.get("tokens", {}) if isinstance(s.get("tokens"), dict) else {}
            tt = sum(tk.values()) if tk else 0
            sess_html += '<tr><td class="mono" style="font-size:0.72rem">%s</td><td>%s</td><td>%s</td><td class="num-r mono">%d</td><td class="num-r mono">%s</td><td class="num-r">%d</td><td class="%s">%s</td></tr>' % (
                esc(str(sid)[-16:]), role_zh, esc(title), s.get("llmSteps", s.get("llm_steps", 0)),
                fmt_tokens(tt), s.get("toolCount", s.get("tool_count", 0)), st_cls, st_label)
        sess_html += '</tbody></table>'
    else:
        sess_html = '<div class="desc">无会话（单会话追踪）</div>'

    src_dirs = trace_dirs or []
    src_str = " + ".join(os.path.basename(d) for d in src_dirs) if src_dirs else tid
    agg_note = "（最新 trace；来源 %d 个）" % len(src_dirs) if aggregate and len(src_dirs) > 1 else ""

    ctx = {
        "css": render_css(),
        "phase_num": phase_info["num"],
        "phase_name": phase_info["name"],
        "phase_title": phase_info["title"],
        "flow_type": flow_type,
        "tid": tid,
        "status": status,
        "status_zh": status_zh,
        "status_cls": _status_class(status),
        "command": command,
        "agg_note": agg_note,
        "model": model_str,
        "session_id": trace.get("session_id", "-"),
        "start_ts": fmt_ts_full(t.get("start")),
        "end_ts": fmt_ts_full(t.get("end")),
        "duration": fmt_ms(t.get("duration_ms", 0)),
        "duration_ms": t.get("duration_ms", 0),
        "llm_steps": len(steps),
        "reasoning_ms": fmt_ms(totals.get("reasoning_ms", 0)),
        "tool_count": totals.get("tool_count", len(tools)),
        "tokens_total": fmt_tokens(tokens_total),
        "cost": cost_total_str,
        "cost_total": cost_total_str,
        "cost_input": cost_input_str,
        "cost_cache_read": cost_cache_read_str,
        "cost_cache_write": cost_cache_write_str,
        "cost_output": cost_output_str,
        "exchange_rate": "%.2f" % exchange_rate,
        "pricing_configured": pricing_configured,
        "cost_configured_badge": cost_configured_badge,
        "pricing_detail": pricing_detail_html,
        "sessions": len(sessions),
        "gen_time": now_full(),
        "src_dirs": src_str,
        "span_timeline": render_span_timeline(spans, phase_info["spans"]),
        "span_groups": sg_html,
        "llm_steps_table": render_llm_steps_table(steps, tools, steps_cost=steps_cost),
        "tools_table": render_tools_table(tools),
        "slowest": render_slowest(steps, tools, spans),
        "time_breakdown": render_time_breakdown(tb),
        "context_footprint": render_context_footprint(cf, steps),
        "phase_diagnosis": render_phase_diagnosis(trace, phase_info),
        "sessions_table": sess_html,
    }
    # 供 optimize 内嵌的指标 JSON（精简，只含关键指标）
    ctx["meta_json"] = json.dumps({
        "trace_id": tid,
        "flow_type": flow_type,
        "status": status,
        "command": command,
        "duration_ms": t.get("duration_ms", 0),
        "totals": {
            "llm_steps": len(steps),
            "reasoning_ms": totals.get("reasoning_ms", 0),
            "tool_count": totals.get("tool_count", len(tools)),
            "tool_ms": totals.get("tool_ms", 0),
            "tokens": tokens,
            "cost": cost_data.get("total", 0) if cost_data and cost_data.get("configured") else 0,
            "cost_detail": {
                "total": cost_data.get("total", 0) if cost_data else 0,
                "input_cost": cost_data.get("input_cost", 0) if cost_data else 0,
                "cache_read_cost": cost_data.get("cache_read_cost", 0) if cost_data else 0,
                "cache_write_cost": cost_data.get("cache_write_cost", 0) if cost_data else 0,
                "output_cost": cost_data.get("output_cost", 0) if cost_data else 0,
                "configured": bool(cost_data and cost_data.get("configured")),
                "exchange_rate": exchange_rate,
            },
            "retry_count": totals.get("retry_count", 0),
            "compaction_count": totals.get("compaction_count", 0),
            "time_breakdown": tb,
            "context_footprint": cf,
        },
        "phase": phase_info["name"],
        "spans": [{"name": s.get("name"), "start": s.get("start"), "end": s.get("end"),
                   "tool_calls": s.get("tool_calls", 0), "reasoning_ms": s.get("reasoning_ms", 0)}
                  for s in _filter_spans(spans)],
        "slowest_steps": [{"step_index": s.get("step_index"), "reason": s.get("reason"),
                            "wall_ms": s.get("wall_ms") or ((s.get("end_observed", 0) - s.get("start_observed", 0)) if s.get("end_observed") else 0),
                            "session_id": s.get("session_id"),
                            "session_role": s.get("session_role"),
                            "session_title": s.get("session_title")}
                           for s in sorted(steps, key=lambda x: -(x.get("wall_ms", 0) or ((x.get("end_observed", 0) - x.get("start_observed", 0)) if x.get("end_observed") else 0)))[:3]],
        "src_dirs": src_str,
    }, ensure_ascii=False)
    return ctx


# ==================== 模板渲染 ====================

def render_template(template_path, context):
    """读模板，替换所有 {{key}} 占位符。"""
    if not os.path.exists(template_path):
        raise FileNotFoundError("模板不存在: %s" % template_path)
    with open(template_path, "r", encoding="utf-8") as f:
        tmpl = f.read()
    for key, val in context.items():
        tmpl = tmpl.replace("{{%s}}" % key, str(val))
    return tmpl


def open_in_browser(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)
        elif sys.platform == "darwin":
            import subprocess
            subprocess.Popen(["open", path])
        else:
            import webbrowser
            webbrowser.open(path)
        return True
    except Exception as e:
        print("[警告] 无法自动打开浏览器: %s" % e, file=sys.stderr)
        return False

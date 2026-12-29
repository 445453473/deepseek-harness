# -*- coding: utf-8 -*-
"""
accept-build Markdown 报告生成器

读取 report_meta.json + 各 verify 产物 JSON (compile-log / browserlogs /
docker-analysis), 套用 test_verify_report.md.tmpl 模板, 渲染输出
test_verify_report.md。

与 generate_report_html.py 共享同一份 report_meta.json + artifacts 数据源,
保证 md 与 HTML 报告内容一致。

用法:
  py -3 scripts/test-verify/generate_report_md.py \
    --module-dir run/<module>
  py -3 scripts/test-verify/generate_report_md.py \
    --meta run/<module>/report_meta.json \
    [--out <path>] [--repo-root <path>] [--template <path>]

输出:
  <meta 同目录>/test_verify_report.md (缺省)
"""
import argparse
import datetime
import json
import os
import re
import sys


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


_BJT = datetime.timezone(datetime.timedelta(hours=8))

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TEMPLATE = os.path.join(SCRIPT_DIR, "test_verify_report.md.tmpl")


# ── JSON 加载 ──────────────────────────────────────────────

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


# ── 去重 (与 generate_report_html.py 保持一致) ──────────────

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


def dedup_docker_errors(errors):
    """按 message 去重, 保留首次出现的 source。"""
    seen = set()
    out = []
    for e in errors:
        key = e.get("message", "")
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


# ── Markdown 转义 ───────────────────────────────────────────

def md_cell(text):
    """转义 markdown 表格单元格内的 | 和换行。"""
    if text is None:
        return ""
    s = str(text)
    s = s.replace("|", "\\|")
    s = s.replace("\n", " ")
    s = s.replace("\r", "")
    return s


# ── Step 查找 ──────────────────────────────────────────────

def find_step(steps, *keywords):
    """按 name 子串匹配找 step (大小写不敏感, 需同时包含所有 keywords)。"""
    kws = [k.lower() for k in keywords]
    for st in steps:
        name = (st.get("name") or "").lower()
        if all(k in name for k in kws):
            return st
    return None


def step_mark(steps, *keywords):
    """返回 'x' (pass) 或 ' ' (非 pass / 未找到)。"""
    st = find_step(steps, *keywords)
    if st and st.get("status") == "pass":
        return "x"
    return " "


# ── 各 section 渲染 ─────────────────────────────────────────

def render_findings(findings):
    """渲染 Findings section, 按 severity 分组。"""
    if not findings:
        return "> 无\n"
    sevs = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "OPT"]
    sev_zh = {"CRITICAL": "严重", "HIGH": "高", "MEDIUM": "中", "LOW": "低", "OPT": "优化"}
    parts = []
    for sv in sevs:
        group = [f for f in findings if (f.get("severity") or "").upper() == sv]
        if not group:
            continue
        parts.append("### [%s] %s（%d 条）\n" % (sv, sev_zh.get(sv, sv), len(group)))
        for f in group:
            parts.append("- **%s**" % md_cell(f.get("title") or ""))
            loc = f.get("location")
            if loc:
                parts.append("  - **Location**: `%s`" % md_cell(loc))
            desc = f.get("description")
            if desc:
                parts.append("  - **Description**: %s" % md_cell(desc))
            impact = f.get("impact")
            if impact:
                parts.append("  - **Impact**: %s" % md_cell(impact))
            fix = f.get("fix")
            if fix:
                parts.append("  - **Fix**: %s" % md_cell(fix))
        parts.append("")
    return "\n".join(parts) + "\n"


def _compile_err_table(errors, source_label):
    """渲染 compile 错误 markdown 表格。errors 已去重。"""
    if not errors:
        return "> 无\n"
    lines = [
        "| file | line | column | code | message |",
        "|---|---|---|---|---|",
    ]
    for e in errors:
        lines.append("| %s | %s | %s | %s | %s |" % (
            md_cell(e.get("file", "")),
            md_cell(e.get("line", "")),
            md_cell(e.get("column", "")),
            md_cell(e.get("code", "")),
            md_cell(e.get("message", "")),
        ))
    lines.append("")
    lines.append("> 来源：%s" % source_label)
    return "\n".join(lines) + "\n"


def _docker_err_table(errors, source_label):
    """渲染 docker 错误 markdown 表格。errors 已去重。"""
    if not errors:
        return "> 无\n"
    lines = [
        "| 来源 | message |",
        "|---|---|",
    ]
    for e in errors:
        lines.append("| %s | %s |" % (
            md_cell(e.get("source", e.get("service", ""))),
            md_cell(e.get("message", "")),
        ))
    lines.append("")
    lines.append("> 来源：%s" % source_label)
    return "\n".join(lines) + "\n"


def _browserlogs_err_table(logs, source_label):
    """渲染 browserlogs 错误 markdown 表格。logs 为 dedup 后的 list。"""
    if not logs:
        return "> 无\n"
    lines = [
        "| 来源 | message | 次数 |",
        "|---|---|---|",
    ]
    for e in logs:
        lines.append("| %s | %s | %d |" % (
            md_cell(e.get("source", "")),
            md_cell(e.get("text", "")),
            e.get("count", 1),
        ))
    lines.append("")
    lines.append("> 来源：%s" % source_label)
    return "\n".join(lines) + "\n"


def _step_detail_line(steps, *keywords, label):
    """渲染单步状态行: '- <label>: <detail or status>'。"""
    st = find_step(steps, *keywords)
    if st is None:
        return "- %s: [未执行]" % label
    status = st.get("status", "skip")
    tag = {"pass": "通过", "fail": "失败", "skip": "跳过"}.get(status, status)
    detail = st.get("detail") or ""
    fix_rounds = st.get("fix_rounds")
    fix_str = " (修复 %d 轮)" % fix_rounds if fix_rounds else ""
    if detail:
        return "- %s: [%s]%s %s" % (label, tag, fix_str, md_cell(detail))
    return "- %s: [%s]%s" % (label, tag, fix_str)


def _lane_conclusion(steps, lane, *keyword_groups):
    """基于 step 状态算 lane 结论。keyword_groups 为多组 keywords, 每组匹配一个关键 step。
    全 pass → 通过; 部分 pass → 部分通过; 全非 pass → 失败; 无匹配 step → 失败。"""
    if not keyword_groups:
        # 退化为: 该 lane 的所有 step 全 pass
        lane_steps = [s for s in steps if s.get("lane") == lane]
        if not lane_steps:
            return "失败"
        if all(s.get("status") == "pass" for s in lane_steps):
            return "通过"
        if any(s.get("status") == "pass" for s in lane_steps):
            return "部分通过"
        return "失败"
    oks = []
    for kws in keyword_groups:
        st = find_step(steps, *kws)
        oks.append(st is not None and st.get("status") == "pass")
    if all(oks):
        return "通过"
    if any(oks):
        return "部分通过"
    return "失败"


def _derive_client_dir(artifacts):
    """从 client_compile_log 路径推导 client code root (去掉 .cocoscli/logs/... 后缀)。
    不硬编码 game-mahjong 路径。"""
    p = artifacts.get("client_compile_log", "") or ""
    if not p:
        return ""
    norm = p.replace("\\", "/")
    idx = norm.find("/.cocoscli/")
    if idx >= 0:
        return norm[:idx]
    return ""


def render_server_section(server_compile, docker_analysis, steps):
    """渲染 server lane section。"""
    parts = []
    sc_data, sc_err = server_compile
    da_data, da_err = docker_analysis

    # 配置预检硬阻断的特殊渲染（failure_type=config_error）
    if sc_data is not None and sc_data.get("failure_type") == "config_error":
        parts.append(_step_detail_line(steps, "compile", label="编译检查（配置预检）"))
        parts.append("  - ok=%s, failure_type=%s, exit_code=%s" % (
            sc_data.get("ok", False),
            sc_data.get("failure_type", ""),
            sc_data.get("exit_code", "")))
        parts.append("  - hint: %s" % md_cell(sc_data.get("hint", "")))
        registered = sc_data.get("registered_gameids", []) or []
        if registered:
            parts.append("  - 已注册 gameid（共 %d 个）: %s" % (
                len(registered), ", ".join(registered)))
        parts.append("")
        parts.append("> server lane 配置错误硬阻断，未调 compile_game.py 编译，无 gcc/cmake error 表。")
        parts.append("")

        # docker 日志段（hard_block 时未收集）
        parts.append(_step_detail_line(steps, "docker", label="docker 日志获取（logic-host + mock-server）"))
        parts.append("  - [硬阻断跳过] server lane 配置错误，未进入 docker 日志收集阶段。")
        parts.append("")

        conclusion = _lane_conclusion(steps, "server", ("compile",), ("docker",))
        parts.append("- 结论: %s（配置错误，非编译 error）" % conclusion)
        return "\n".join(parts) + "\n"

    # 编译检查
    parts.append(_step_detail_line(steps, "编译检查", label="编译检查（docker compose build）"))
    if sc_data is not None:
        errs = dedup_compile_errors(sc_data.get("errors", []) or [])
        cnt = sc_data.get("errorCount", len(errs))
        ok = sc_data.get("ok", cnt == 0)
        parts.append("  - ok=%s, errorCount=%d, service=%s" % (
            ok, cnt, md_cell(sc_data.get("service", ""))))
        parts.append("")
        parts.append("#### server compile 错误（去重后，相同 file+line+code 只列一次）")
        parts.append(_compile_err_table(
            errs, "runtime/gates/server/verify/compile-log-*.json"))
    else:
        parts.append("  - [产物缺失] %s" % md_cell(sc_err or ""))
        parts.append("")

    # docker 日志
    parts.append(_step_detail_line(steps, "docker", "日志", label="docker 日志获取（logic-host + mock-server）"))
    if da_data is not None:
        errs = dedup_docker_errors(da_data.get("errors", []) or [])
        cnt = da_data.get("errorCount", len(errs))
        ok = da_data.get("ok", cnt == 0)
        parts.append("  - ok=%s, errorCount=%d, line_count=%s, since=%s" % (
            ok, cnt, md_cell(da_data.get("line_count", "")),
            md_cell(da_data.get("since", ""))))
        parts.append("")
        parts.append("#### docker 错误（去重后，相同 message 只列一次）")
        parts.append(_docker_err_table(
            errs, "runtime/gates/server/verify/docker-analysis-*.json"))
    else:
        parts.append("  - [产物缺失] %s" % md_cell(da_err or ""))
        parts.append("")

    # 结论 (基于 step 状态, 不依赖 artifact 是否存在)
    conclusion = _lane_conclusion(steps, "server", ("编译检查",), ("docker",))
    parts.append("- 结论: %s" % conclusion)
    return "\n".join(parts) + "\n"


def render_runtime_acceptance(artifacts, repo_root):
    """P0 运行时验收 section：静态 / 运行时证据分开显示。"""
    result, _ = load_json_safe(artifacts.get("client_runtime_acceptance", ""), repo_root)
    static, _ = load_json_safe(artifacts.get("client_runtime_acceptance_static", ""), repo_root)
    data = result or static
    parts = ["## 运行时验收（P0）", ""]
    if not data:
        parts.append("> [产物缺失] client_runtime_acceptance；静态通过不等于运行时验收。")
        return "\n".join(parts) + "\n"
    items = data.get("items") or []
    if not items:
        parts.append("> [空] 未登记 P0 原子。")
        return "\n".join(parts) + "\n"
    counts = {}
    for item in items:
        status = str(item.get("runtime_status") or "NOT_RUN")
        counts[status] = counts.get(status, 0) + 1
    parts.append("| 原子 | 优先级 | 静态 | 运行时 | 证据 | 备注 |")
    parts.append("| --- | --- | --- | --- | --- | --- |")
    for item in items:
        evidence = "<br>".join(md_cell(x) for x in (item.get("evidence") or [])) or "-"
        parts.append("| `%s` | %s | %s | %s | %s | %s |" % (
            md_cell(str(item.get("atom") or item.get("id") or "")),
            md_cell(str(item.get("priority") or "")),
            md_cell(str(item.get("static_status") or "NOT_CHECKED")),
            md_cell(str(item.get("runtime_status") or "NOT_RUN")),
            evidence,
            md_cell(str(item.get("notes") or "")),
        ))
    parts.append("")
    parts.append("> `STATIC_PASS` 只代表静态检查通过；`NOT_RUN` 表示没有运行时证据，不能写成 PASS。")
    parts.append("> 运行时统计：%s" % "，".join("%s=%d" % (k, v) for k, v in sorted(counts.items())))
    return "\n".join(parts) + "\n"


def render_client_section(meta, client_compile, client_browserlogs, steps, artifacts):
    """渲染 client lane section。"""
    parts = []
    m = meta.get("meta", {})
    profile = m.get("profile", "")
    lane = m.get("lane", "")
    scene = m.get("scene", "")
    summary = meta.get("summary", {}) or {}
    hard_block = summary.get("hard_block", False)
    hard_block_reason = summary.get("hard_block_reason", "")

    # client lane 未执行时显示提示
    if hard_block:
        msg = "> [硬阻断] server lane 配置错误，client lane 未执行"
        if hard_block_reason:
            msg += "：%s" % hard_block_reason
        return msg + "。\n"
    if lane == "server":
        return "> lane=server, 未执行 client lane。\n"

    parts.append("- profile: %s" % md_cell(profile))
    client_dir = _derive_client_dir(artifacts)
    parts.append("- dir: `%s`" % md_cell(client_dir) if client_dir else "- dir: (未指定)")
    parts.append("- scene: `%s`" % md_cell(scene) if scene else "- scene: (未指定)")
    parts.append("")

    # 各步状态
    parts.append(_step_detail_line(steps, "doctor", label="doctor"))
    parts.append(_step_detail_line(steps, "open", label="open"))
    parts.append(_step_detail_line(steps, "compile", label="compile"))
    parts.append(_step_detail_line(steps, "preview", label="previewscene + auto_play"))
    parts.append(_step_detail_line(steps, "browserlogs", label="browserlogs"))
    parts.append(_step_detail_line(steps, "牌局结束", label="测试牌局结束"))
    parts.append("")

    cc_data, cc_err = client_compile
    bl_data, bl_err = client_browserlogs

    # compile 错误表
    parts.append("#### compile 错误（去重后，相同 file+line+code 只列一次）")
    if cc_data is not None:
        errs = dedup_compile_errors(cc_data.get("errors", []) or [])
        cnt = cc_data.get("errorCount", len(errs))
        excluded = cc_data.get("excludedCount", 0)
        parts.append("> errorCount=%d, excluded=%d" % (cnt, excluded))
        parts.append(_compile_err_table(
            errs, ".cocoscli/logs/compile/compile-log-*.json"))
    else:
        parts.append("> [产物缺失] %s" % md_cell(cc_err or ""))
    parts.append("")

    # browserlogs 错误表
    parts.append("#### browserlogs 错误（去重后，相同 message 只列一次）")
    if bl_data is not None:
        logs = bl_data.get("logs", []) or []
        deduped, total = dedup_browserlogs(logs)
        parts.append("> count=%d (去重后 %d), page=%s, type=%s" % (
            total, len(deduped),
            md_cell(bl_data.get("page", "")),
            md_cell(bl_data.get("type", ""))))
        parts.append(_browserlogs_err_table(
            deduped, ".cocoscli/logs/browserlogs/browserlogs-*.json"))
    else:
        parts.append("> [产物缺失] %s" % md_cell(bl_err or ""))
    parts.append("")

    # 结论 (基于 step 状态, 不依赖 artifact 是否存在)
    conclusion = _lane_conclusion(
        steps, "client",
        ("doctor",), ("open",), ("compile",), ("preview",),
        ("browserlogs",), ("牌局结束",))
    parts.append("- 结论: %s" % conclusion)
    return "\n".join(parts) + "\n"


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
    parts = ["## 原子需求运行时校对", ""]
    if not meta_dir:
        parts.append("> [未产出] 未指定模块目录，无法定位 atom-runtime-result.json。")
        return "\n".join(parts) + "\n"
    result_path = os.path.join(
        meta_dir, "runtime", "gates", "atom-runtime", "atom-runtime-result.json")
    data, _err = load_json_safe(result_path, "")
    if data is None:
        parts.append("> [未产出] 原子需求运行时校对（场景卡缺失或节点未执行时整轮跳过）。")
        return "\n".join(parts) + "\n"

    status = str(data.get("status") or "skip")
    stats = data.get("stats") or {}
    parts.append("- 状态: %s | lanes: %s | 证据文件: %s | 时间窗: %s" % (
        status,
        ", ".join(data.get("effective_lanes") or []) or "-",
        data.get("evidence_count", 0),
        data.get("since") or "未限制"))
    links = ["详细报告: `atom-runtime-repair-report.md`"]
    cls_path = os.path.join(
        meta_dir, "runtime", "gates", "atom-runtime", "atom-runtime-classification.md")
    if os.path.isfile(cls_path):
        links.append("失败分类: `runtime/gates/atom-runtime/atom-runtime-classification.md`")
    parts.append("- " + " | ".join(links))
    parts.append("")

    if status == "skip":
        parts.append("> 本轮跳过：%s" % md_cell(data.get("reason") or "无场景卡或当前 lane 无可审计条目"))
        return "\n".join(parts) + "\n"

    config_errors = data.get("config_errors") or []
    if config_errors:
        parts.append("### 场景卡配置错误（整轮无效，禁止当作通过）")
        parts.append("")
        for e in config_errors:
            parts.append("- %s" % md_cell(e))
        parts.append("")

    cols = ("passed", "failed", "not_covered", "not_observable",
            "inconclusive", "not_applicable", "blocked")
    parts.append("| passed 已验证 | failed 失败 | not covered 未覆盖 | "
                 "not observable 不可观测 | inconclusive 证据冲突 | not applicable 不适用 | blocked |")
    parts.append("| --- | --- | --- | --- | --- | --- | --- |")
    parts.append("| " + " | ".join(str(stats.get(c, 0)) for c in cols) + " |")
    parts.append("")

    atoms = data.get("atoms") or []
    if atoms:
        parts.append("| AT | 场景 | 状态 | 原因 / 证据缺口 |")
        parts.append("| --- | --- | --- | --- |")
        for row in atoms:
            detail = str(row.get("reason") or "")
            exp_missing = (row.get("expected") or {}).get("missing") or []
            neg_hits = (row.get("negative") or {}).get("hits") or []
            extra = "; ".join(str(x) for x in (exp_missing + neg_hits))
            if extra:
                detail = (detail + "：" + extra)[:200]
            parts.append("| `%s` | %s | %s | %s |" % (
                md_cell(row.get("atom_id") or ""),
                md_cell(row.get("scenario_id") or "-"),
                ATOM_STATUS_ZH.get(str(row.get("status")), str(row.get("status"))),
                md_cell(detail)))
    else:
        parts.append("> 无可审计原子。")
    parts.append("")
    parts.append("> 口径：`failed`=场景已覆盖但正向证据缺失或反向命中；`not_covered` 不计失败；"
                 "`not_observable`/`inconclusive` 不计通过；本节不参与 full gate。")
    return "\n".join(parts) + "\n"


def render_perf_table(steps):
    """渲染耗时表。"""
    if not steps:
        return "> 无耗时数据\n"
    lane_zh = {"server": "server", "client": "client"}
    lines = [
        "| 步骤 | lane | 耗时(秒) |",
        "|------|------|----------|",
    ]
    total = 0
    for st in steps:
        name = st.get("name", "")
        dur = st.get("duration_sec", 0) or 0
        total += dur
        lane = st.get("lane", "")
        lines.append("| %s | %s | %d |" % (
            md_cell(name), lane_zh.get(lane, lane), dur))
    lines.append("| **总耗时** | | **%d** |" % total)
    return "\n".join(lines) + "\n"


def render_recommendations(recs):
    """渲染修复建议。"""
    if not recs:
        return "> 无\n"
    lines = []
    for i, r in enumerate(recs, 1):
        priority = r.get("priority", "")
        text = r.get("text", "")
        lines.append("%d. **[%s]** %s" % (i, md_cell(priority), md_cell(text)))
    return "\n".join(lines) + "\n"


def render_signoff(signoff):
    """渲染验收清单。"""
    if not signoff:
        return "> 无\n"
    lines = []
    for item in signoff:
        checked = item.get("checked", False)
        mark = "x" if checked else " "
        text = item.get("item", "")
        lines.append("- [%s] %s" % (mark, md_cell(text)))
    return "\n".join(lines) + "\n"


# ── Context 构建 ────────────────────────────────────────────

def build_context(meta, repo_root, steps, meta_dir=""):
    """组装模板占位符 -> 值 的 dict。meta_dir 为 report_meta.json 所在目录（模块目录）。"""
    m = meta.get("meta", {})
    summary = meta.get("summary", {})
    findings = meta.get("findings", []) or []
    recs = meta.get("recommendations", []) or []
    signoff = meta.get("signoff", []) or []
    artifacts = meta.get("artifacts", {}) or {}

    # 加载 5 个产物 JSON
    sc = load_json_safe(artifacts.get("server_compile_log", ""), repo_root)
    da = load_json_safe(artifacts.get("server_docker_analysis", ""), repo_root)
    cc = load_json_safe(artifacts.get("client_compile_log", ""), repo_root)
    bl = load_json_safe(artifacts.get("client_browserlogs", ""), repo_root)
    # game_history 不在 md 报告里渲染 (HTML 专属), 不加载

    # 调整 summary (基于 steps 的 status 重算)
    passed_adj = sum(1 for st in steps if st.get("status") == "pass")
    failed_adj = sum(1 for st in steps if st.get("status") == "fail")
    skipped_adj = sum(1 for st in steps if st.get("status") == "skip")
    if failed_adj == 0:
        result_adj = "通过"
    elif passed_adj > 0:
        result_adj = "部分通过"
    else:
        result_adj = "失败"

    phase_written = summary.get("phase_written", False)
    exit_code = summary.get("exit_code", "")
    phase_reason = summary.get("phase_reason", "")
    # 硬阻断 banner（server lane 配置错误，跳过 client lane + docker logs）
    hard_block = summary.get("hard_block", False)
    hard_block_reason = summary.get("hard_block_reason", "")
    if phase_written:
        phase_line = "phase=build_accepted 已写入（全量通过）"
    else:
        phase_line = "phase=build_accepted 未写入（退出码 %s）" % exit_code
    if phase_reason:
        phase_line += " | %s" % phase_reason
    if hard_block:
        hb = "[硬阻断] server lane 配置错误，已跳过 client lane + docker 日志获取"
        if hard_block_reason:
            hb += "：%s" % hard_block_reason
        phase_line = hb + " | " + phase_line

    lane = m.get("lane", "")

    ctx = {
        # 头部
        "date": m.get("date", ""),
        "module": m.get("module", ""),
        "profile": m.get("profile", ""),
        "lane": lane,
        "start_ts": m.get("start_ts", ""),
        # Summary 表
        "total_steps": summary.get("total_steps", len(steps)),
        "passed": summary.get("passed", passed_adj),
        "failed": summary.get("failed", failed_adj),
        "skipped": summary.get("skipped", skipped_adj),
        "result": summary.get("result", result_adj),
        "phase_line": phase_line,
        # Test Scope 复选框
        "sv_compile_mark": step_mark(steps, "编译检查") if lane in ("server", "both") else " ",
        "sv_docker_mark": step_mark(steps, "docker") if lane in ("server", "both") else " ",
        "cl_doctor_mark": step_mark(steps, "doctor") if lane in ("client", "both") else " ",
        "cl_open_mark": step_mark(steps, "open") if lane in ("client", "both") else " ",
        "cl_compile_mark": step_mark(steps, "compile") if lane in ("client", "both") else " ",
        "cl_preview_mark": step_mark(steps, "preview") if lane in ("client", "both") else " ",
        "cl_browserlogs_mark": step_mark(steps, "browserlogs") if lane in ("client", "both") else " ",
        "cl_gameend_mark": step_mark(steps, "牌局结束") if lane in ("client", "both") else " ",
        # 各 section
        "findings_section": render_findings(findings),
        "server_section": render_server_section(sc, da, steps),
        "client_section": render_client_section(meta, cc, bl, steps, artifacts),
        "runtime_acceptance_section": render_runtime_acceptance(artifacts, repo_root),
        "atom_audit_section": render_atom_audit(meta_dir),
        "perf_table": render_perf_table(steps),
        "rec_section": render_recommendations(recs),
        "signoff_section": render_signoff(signoff),
    }
    return ctx


# ── 模板渲染 ────────────────────────────────────────────────

_PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\}\}")


def render_template(template_path, context):
    """读取模板, 替换 {{key}} 占位符, 返回渲染后的字符串。"""
    with open(template_path, "r", encoding="utf-8") as f:
        tmpl = f.read()

    def repl(match):
        key = match.group(1)
        if key in context:
            return str(context[key])
        # 未匹配到的占位符保留原样, 方便调试
        return match.group(0)

    return _PLACEHOLDER_RE.sub(repl, tmpl)


# ── main ────────────────────────────────────────────────────

def main():
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(description="accept-build Markdown 报告生成器")
    parser.add_argument("--module-dir", help="产物目录 (run/<module>), 自动找 report_meta.json")
    parser.add_argument("--meta", help="report_meta.json 路径 (显式覆盖 --module-dir)")
    parser.add_argument("--out", help="输出 md 路径, 缺省 <module-dir 或 meta 同目录>/test_verify_report.md")
    parser.add_argument("--repo-root", default=None, help="仓库根 (解析 artifacts 相对路径), 缺省 cwd")
    parser.add_argument("--template", default=DEFAULT_TEMPLATE, help="模板文件路径 (缺省脚本同目录 test_verify_report.md.tmpl)")
    args = parser.parse_args()

    if not args.module_dir and not args.meta:
        parser.error("--module-dir 或 --meta 至少指定一个")

    repo_root = args.repo_root or os.getcwd()

    # 解析 meta 路径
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

    # 模板路径
    template_path = args.template if os.path.isabs(args.template) else os.path.join(os.getcwd(), args.template)
    if not os.path.exists(template_path):
        print("[错误] 模板文件不存在: %s" % template_path, file=sys.stderr)
        return 1

    # 输出路径
    if args.out:
        out_path = args.out if os.path.isabs(args.out) else os.path.join(os.getcwd(), args.out)
    else:
        out_dir = os.path.dirname(os.path.abspath(meta_path))
        out_path = os.path.join(out_dir, "test_verify_report.md")

    steps = meta.get("steps", []) or []
    meta_dir = os.path.dirname(os.path.abspath(meta_path))
    context = build_context(meta, repo_root, steps, meta_dir)
    md_str = render_template(template_path, context)

    out_dir = os.path.dirname(out_path)
    if out_dir and not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(md_str)

    print("[完成] Markdown 报告已生成: %s" % out_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

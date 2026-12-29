# -*- coding: utf-8 -*-
"""
play-profile-skill report 主脚本

读取 profiler-usage-result 下对应阶段（1-7）的 trace.json，套用阶段 HTML 模板，
渲染阶段报告 HTML，输出到 reports/ 子目录并用浏览器打开。

用法:
  py -3 generate_report.py <1-7> [--trace-dir <dir>] [--all] [--out <path>] [--no-open]
  py -3 generate_report.py 7
  py -3 generate_report.py 3 --trace-dir designarch_2026082501
  py -3 generate_report.py 7 --all
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def main():
    parser = argparse.ArgumentParser(description="play-profile 阶段报告生成器")
    parser.add_argument("phase", type=int, choices=[1, 2, 3, 4, 5, 6, 7],
                        help="阶段号 1-7")
    parser.add_argument("--trace-dir", default=None,
                        help="显式指定 trace 目录（相对 profiler-usage-result/ 或绝对路径）")
    parser.add_argument("--all", action="store_true",
                        help="扫描该阶段所有 trace 目录；报告取最新 trace 并列出全部来源（不合并数值）")
    parser.add_argument("--out", default=None,
                        help="输出 HTML 路径，缺省 reports/<phase>-report-<ts>.html")
    parser.add_argument("--no-open", action="store_true",
                        help="不自动打开浏览器")
    args = parser.parse_args()

    phase_info = common.get_phase(args.phase)
    if not phase_info:
        print("[错误] 非法阶段号：%s（应为 1-7）" % args.phase, file=sys.stderr)
        return 1

    # 数据源解析
    traces, dirs, err = common.resolve_trace_source(
        phase_info, trace_dir=args.trace_dir, aggregate=args.all)
    if err:
        print("[错误] %s" % err, file=sys.stderr)
        if dirs:
            print("[提示] 检查目录: %s" % " | ".join(os.path.basename(d) for d in dirs), file=sys.stderr)
        print("[提示] 若 trace.json 缺失，跑: py -3 scripts/profiler-usage/rebuild.py <events.jsonl>", file=sys.stderr)
        return 1

    # --all：扫描全部来源，取最新 trace 生成报告；不合并数值，明确标注来源数
    aggregate = args.all and len(traces) > 1
    main_trace = traces[-1] if aggregate else traces[0]
    ctx = common.build_context(main_trace, phase_info, trace_dirs=dirs, aggregate=aggregate)

    # 模板
    template_path = os.path.join(common.TEMPLATES_DIR, "%s.html.template" % phase_info["name"])
    if not os.path.exists(template_path):
        print("[错误] 模板缺失: %s" % template_path, file=sys.stderr)
        print("[提示] 检查 play-profile-skill 安装完整性（templates/ 下应有 1-7 阶段模板）", file=sys.stderr)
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
        if not os.path.isdir(common.REPORTS_DIR):
            os.makedirs(common.REPORTS_DIR, exist_ok=True)
        out_path = os.path.join(common.REPORTS_DIR, "%s-report-%s.html" % (phase_info["name"], common.now_stamp()))
    out_dir = os.path.dirname(out_path)
    if out_dir and not os.path.isdir(out_dir):
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html_str)

    print("[完成] 阶段报告已生成: %s" % out_path)
    print("[指标] %s | %s | %s | LLM 步骤 %s | 工具 %s | Token %s | 成本 %s" % (
        phase_info["name"], ctx["status_zh"], ctx["duration"],
        ctx["llm_steps"], ctx["tool_count"], ctx["tokens_total"], ctx["cost"]))
    if dirs:
        print("[数据源] %s" % " | ".join(os.path.basename(d) for d in dirs))
    if not args.no_open:
        if common.open_in_browser(out_path):
            print("[完成] 已用默认浏览器打开")
    return 0


if __name__ == "__main__":
    _reconfigure_stdio()
    sys.exit(main())

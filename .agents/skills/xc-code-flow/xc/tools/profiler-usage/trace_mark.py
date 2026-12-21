#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
trace_mark.py — shell fallback for trace_mark custom tool (#31354)
用法: py -3 trace_mark.py --step client.compile.fix --round 1 --phase start

profiler 通过 shell 命令模式匹配检测 span 边界（TRACE_MARK_PATTERN），
此脚本本身只输出确认信息。当自定义 tool 不可见时用此 fallback。
"""
import argparse
import sys

parser = argparse.ArgumentParser(description="Mark a semantic span boundary for flow-profiler")
parser.add_argument("--step", required=True, help="Span name, e.g. client.compile.fix")
parser.add_argument("--round", type=int, default=None, help="Round number")
parser.add_argument("--phase", default="start", choices=["start", "end"], help="Phase")

args = parser.parse_args()
print(f"[flow-profiler] trace_mark: {args.step} round={args.round or '?'} phase={args.phase}")

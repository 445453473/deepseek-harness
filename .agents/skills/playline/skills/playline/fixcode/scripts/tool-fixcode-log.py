#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对话修复日志。每次调用先 start，结束时 finish。不写阶段产物。"""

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
import argparse
import sys
from datetime import datetime
from pathlib import Path


def find_repo():
    here = Path(__file__).resolve()
    for parent in here.parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()) and (parent / "skills").is_dir():
            return parent
    raise SystemExit("找不到仓库根")


REPO = find_repo()
LOG_DIR = workspace_root() / "run" / "logs" / "fixcode"
REQ_DIFF_DIR = workspace_root() / "run" / "fixcode" / "req-diff"
NORM_DIR = workspace_root() / "run" / "fixcode" / "norm-check"


def stamp_path(directory, suffix):
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = directory / ("%s%s" % (stamp, suffix))
    if path.exists():
        path = directory / ("%s-%s%s" % (stamp, datetime.now().strftime("%f"), suffix))
    return path


def start(args):
    path = stamp_path(LOG_DIR, ".md")
    text = "\n".join([
        "# 对话修复",
        "",
        "- 时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "- 模块：%s" % (args.module or "未填"),
        "- 状态：进行中",
        "- 请求：%s" % (args.request or ""),
        "",
    ])
    path.write_text(text, encoding="utf-8")
    print(path)


def finish(args):
    path = Path(args.log)
    if not path.is_file():
        raise SystemExit("找不到日志: %s" % path)
    lines = path.read_text(encoding="utf-8").splitlines()
    replaced = False
    for i, line in enumerate(lines):
        if line.startswith("- 状态："):
            lines[i] = "- 状态：%s" % args.status
            replaced = True
            break
    if not replaced:
        raise SystemExit("日志里没有状态行: %s" % path)
    extra = [
        "",
        "## 依据",
        "",
        "- 第 1 步需求：%s" % (args.requirements or "未填"),
        "- 知识库：%s" % (args.knowledge or "未填"),
        "- 需求偏差记录：%s" % (args.req_diff or "无"),
        "- 拉取日志：%s" % (args.log_pull or "未拉"),
        "- 改动文件：%s" % (args.files or "无"),
        "",
    ]
    path.write_text("\n".join(lines).rstrip() + "\n" + "\n".join(extra), encoding="utf-8")
    print(path)


def req_diff(args):
    path = stamp_path(REQ_DIFF_DIR, ".md")
    text = "\n".join([
        "# 需求偏差",
        "",
        "- 时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "- 模块：%s" % (args.module or "未填"),
        "- 调用日志：%s" % (args.call_log or "未填"),
        "- 需求文件：%s" % (args.requirement or "未填"),
        "",
        "## 需求怎么写",
        "",
        args.requirement_text or "未填",
        "",
        "## 这次实际改法",
        "",
        args.change or "未填",
        "",
        "## 改动文件",
        "",
        args.files or "无",
        "",
        "这条只作记录。需求对不上时先询问，选定之后才改代码。",
        "",
    ])
    path.write_text(text, encoding="utf-8")
    print(path)


def norm_check(args):
    path = stamp_path(NORM_DIR, ".md")
    text = "\n".join([
        "# 规范校验",
        "",
        "- 时间：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "- 模块：%s" % (args.module or "未填"),
        "- profile：%s" % (args.profile or "未填"),
        "- 知识库索引：%s" % (args.knowledge or "未填"),
        "- 检查范围：%s" % (args.scope or "未填"),
        "",
        "## 不符合",
        "",
        args.findings or "无",
        "",
    ])
    path.write_text(text, encoding="utf-8")
    print(path)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    start_cmd = sub.add_parser("start")
    start_cmd.add_argument("--module", default="")
    start_cmd.add_argument("--request", default="")
    finish_cmd = sub.add_parser("finish")
    finish_cmd.add_argument("--log", required=True)
    finish_cmd.add_argument("--status", required=True, choices=("完成", "拒绝", "待确认"))
    finish_cmd.add_argument("--requirements", default="")
    finish_cmd.add_argument("--knowledge", default="")
    finish_cmd.add_argument("--req-diff", default="")
    finish_cmd.add_argument("--log-pull", default="")
    finish_cmd.add_argument("--files", default="")
    diff_cmd = sub.add_parser("req-diff")
    diff_cmd.add_argument("--module", default="")
    diff_cmd.add_argument("--call-log", default="")
    diff_cmd.add_argument("--requirement", default="")
    diff_cmd.add_argument("--requirement-text", default="")
    diff_cmd.add_argument("--change", default="")
    diff_cmd.add_argument("--files", default="")
    check_cmd = sub.add_parser("norm-check")
    check_cmd.add_argument("--module", default="")
    check_cmd.add_argument("--profile", default="")
    check_cmd.add_argument("--knowledge", default="")
    check_cmd.add_argument("--scope", default="")
    check_cmd.add_argument("--findings", default="")
    args = parser.parse_args()
    if args.cmd == "start":
        start(args)
    elif args.cmd == "finish":
        finish(args)
    elif args.cmd == "req-diff":
        req_diff(args)
    else:
        norm_check(args)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    main()

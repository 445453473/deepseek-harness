# -*- coding: utf-8 -*-
"""强制 Python 3 启动约定：一律 `py -3`（勿用裸 python / sys.executable）。

本文件保持 Python 2.7 可解析，供 launcher 与各 skill 子进程共用。
"""
from __future__ import print_function

import os
import subprocess
import sys

# 仓库内所有工具脚本的唯一解释器前缀
PY3 = ("py", "-3")


def py3_cmd(*args):
    """返回 ['py', '-3', ...] 列表。"""
    return list(PY3) + [str(a) for a in args]


def run_py3(script, argv_tail=None):
    """用 py -3 执行 script，返回退出码。"""
    tail = list(argv_tail or [])
    return subprocess.call(py3_cmd(script, *tail))


def ensure_interpreter():
    """若当前不是 Python 3，则用 py -3 重跑本脚本；已是 3 则直接返回。

    注意：含 Py3 专用语法的 .py 在被 python2 解析时会先 SyntaxError，
    因此入口文件应尽量薄（见 check_phase.py / change_phase.py）。
    """
    if sys.version_info[0] >= 3:
        return
    script = os.path.abspath(sys.argv[0])
    rc = subprocess.call(py3_cmd(script, *sys.argv[1:]))
    sys.exit(rc)

# -*- coding: utf-8 -*-
"""强制 Python 3 解释器入口约定：内部子进程优先使用当前解释器 `sys.executable`，
只有在 Python 2 下才回退探测 `py -3` / `python3` / `python`。

本文件可被 Python 2.7 加载，因此保持 py2 兼容语法。
"""
from __future__ import print_function

import os
import subprocess
import sys

_PROBE = ["-c", "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)"]


def _works(cmd):
    try:
        with open(os.devnull, "wb") as devnull:
            return subprocess.call(list(cmd) + _PROBE, stdout=devnull, stderr=devnull) == 0
    except OSError:
        return False


def _resolve_py3():
    # 已在 Python 3：直接用当前解释器，不依赖 PATH 里的 py / python3 名称
    if sys.version_info[0] >= 3:
        return (sys.executable,)
    for candidate in (("py", "-3"), ("python3",), ("python",)):
        if _works(candidate):
            return candidate
    return ("py", "-3")


# 仓库所有内部工具脚本的唯一解释器前缀
PY3 = _resolve_py3()


def py3_cmd(*args):
    """返回解释器 + 参数列表。"""
    return list(PY3) + [str(a) for a in args]


def run_py3(script, argv_tail=None):
    """用 Python 3 执行 script，返回退出码。"""
    tail = list(argv_tail or [])
    return subprocess.call(py3_cmd(script, *tail))


def ensure_interpreter():
    """若当前不是 Python 3，用探测到的 Python 3 重新执行本脚本。"""
    if sys.version_info[0] >= 3:
        return
    script = os.path.abspath(sys.argv[0])
    rc = subprocess.call(py3_cmd(script, *sys.argv[1:]))
    sys.exit(rc)

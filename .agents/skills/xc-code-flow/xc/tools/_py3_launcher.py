# -*- coding: utf-8 -*-
"""Python2/3 兼容入口：强制用 `py -3` 执行 *_impl.py。

本文件必须保持 Python 2.7 可解析（无 f-string / print(file=) / 注解）。
"""
from __future__ import print_function

import os
import subprocess
import sys

from py3_cmd import PY3, py3_cmd  # noqa: E402


def run_impl(impl_basename, here=None):
    if here is None:
        here = os.path.dirname(os.path.abspath(__file__))
    impl = os.path.join(here, impl_basename)
    if not os.path.isfile(impl):
        sys.stderr.write("ERROR: missing impl: %s\n" % impl)
        return 1

    if sys.version_info[0] >= 3:
        # 当前已是 Py3：直接加载实现
        import importlib.util

        spec = importlib.util.spec_from_file_location("_xc_phase_impl", impl)
        if spec is None or spec.loader is None:
            sys.stderr.write("ERROR: cannot load %s\n" % impl)
            return 1
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if hasattr(mod, "main"):
            return int(mod.main())
        return 0

    # 误用 python2：强制转调 py -3
    try:
        return subprocess.call(py3_cmd(impl, *sys.argv[1:]))
    except (OSError, EnvironmentError):
        sys.stderr.write(
            "ERROR: need Python 3 via `py -3`. "
            "PATH 'python' is often 2.7 and cannot parse these tools.\n"
            "Install Python 3 / ensure `py -3` works. Tried prefix: %s\n"
            % (PY3,)
        )
        return 1

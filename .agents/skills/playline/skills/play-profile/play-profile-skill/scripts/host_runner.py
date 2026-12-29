# -*- coding: utf-8 -*-
"""本机执行器。网页在容器里只写控制请求，运行目录在这里准备。阶段由当前 DSH 会话执行。"""

from __future__ import annotations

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

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
from flow_console import Console


def main() -> int:
    repo = Path(common.REPO_ROOT)
    jobs = workspace_root() / "run" / "flow-console" / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    console = Console(repo, jobs, repo, role="local")
    print("[完成] 本机执行器已启动。代码目录在本机，不在容器里。阶段请在当前 DSH 会话执行。", flush=True)
    print("[说明] 任务目录 %s" % jobs, flush=True)
    try:
        while True:
            console.drain()
            time.sleep(0.4)
    except KeyboardInterrupt:
        print("\n[完成] 本机执行器已停止", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

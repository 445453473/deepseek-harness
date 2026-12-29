# -*- coding: utf-8 -*-
"""
accept-build 阶段收尾：把 phase 写为 build_accepted 或 verify_failed。

full_gate（lane==both 无 --cards 无 --no-phase）时：
  PASS → build_accepted（默认）
  FAIL / Hard Block → verify_failed（--set verify_failed）
非 full gate 不调用本脚本（phase 不变）。

用法:
  py -3 mark_phase.py --path run/change.yaml                          # 默认 build_accepted
  py -3 mark_phase.py --set verify_failed --path run/change.yaml      # FAIL / Hard Block
  py -3 mark_phase.py run/<module>   # 旧调用兼容，改写到新落点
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
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
CHANGE_PHASE = os.path.join(REPO_ROOT, "scripts", "change_phase.py")
CHANGE_YAML = os.path.join(str(workspace_root() / "run"), "change.yaml")


def main():
    if len(sys.argv) < 2:
        print(
            "用法: py -3 mark_phase.py [--set build_accepted|verify_failed] [--path run/change.yaml]",
            file=sys.stderr,
        )
        sys.exit(2)

    change_yaml = CHANGE_YAML
    phase_value = "build_accepted"  # 默认 build_accepted，FAIL/Hard Block 时传 verify_failed
    i = 1
    while i < len(sys.argv):
        a = sys.argv[i]
        if a == "--path" and i + 1 < len(sys.argv):
            change_yaml = os.path.abspath(sys.argv[i + 1])
            i += 2
            continue
        if a == "--set" and i + 1 < len(sys.argv):
            phase_value = sys.argv[i + 1]
            i += 2
            continue
        # 位置参：忽略具体值，统一写新落点
        change_yaml = CHANGE_YAML
        i += 1

    if not os.path.exists(CHANGE_PHASE):
        print(f"[失败] 找不到 helper：{CHANGE_PHASE}", file=sys.stderr)
        sys.exit(1)

    rc = subprocess.call(
        ["py", "-3", CHANGE_PHASE, "--set", phase_value, "--path", change_yaml]
    )
    if rc == 0:
        print(f"   阶段 accept-build：phase={phase_value} 写入 {change_yaml}")
    return rc


if __name__ == "__main__":
    sys.exit(main())

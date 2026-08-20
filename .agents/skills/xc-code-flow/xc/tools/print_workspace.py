# -*- coding: utf-8 -*-
"""Print the workspace root and the four data trees.

Skill-owned files stay in the skill. Inputs / artifacts / clones live here.

Usage:
  py -3 xc/tools/print_workspace.py
"""
from __future__ import annotations

import sys
from pathlib import Path

_COMMON = Path(__file__).resolve().parent / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import WORKSPACE_TREES, workspace_dir, workspace_root  # noqa: E402


def main() -> int:
    root = workspace_root()
    print("workspace %s" % root.as_posix())
    for name in sorted(WORKSPACE_TREES):
        print("%-9s %s" % (name, workspace_dir(name).as_posix()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

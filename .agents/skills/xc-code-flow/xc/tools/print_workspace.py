# -*- coding: utf-8 -*-
"""Print the skill package root and the selected workspace."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "common"))
from bootstrap import skill_root, workspace_root  # noqa: E402

print("skill:", skill_root())
print("workspace:", workspace_root())
for name in ("doc", "xtemp", "xcodeDev", "xref"):
    print(f"{name}:", workspace_root() / name)

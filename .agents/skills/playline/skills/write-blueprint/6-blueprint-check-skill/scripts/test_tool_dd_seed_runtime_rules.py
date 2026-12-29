#!/usr/bin/env python3
"""tool-dd-seed-runtime-rules 的契约测试：settle 骨架必须带 machine 字段闭集与布尔 cap。"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import yaml

SCRIPT = Path(__file__).with_name("tool-dd-seed-runtime-rules.py")


def test_settle_seed_has_schema_and_bool_cap(tmp_path: Path) -> None:
    module = tmp_path / "42324"
    design = module / "blueprint"
    server = design / "server"
    server.mkdir(parents=True)
    (server / "dd_define.md").write_text(
        "enum SettleItemType { kSettleItemHu = 0, kSettleItemKong = 1 };", encoding="utf-8"
    )
    arch = module / "contract"
    arch.mkdir(parents=True)
    (arch / "hld_flow.md").write_text(
        "# flow\n\n| 序 | 阶段 | 说明 |\n| --- | --- | --- |\n| 1 | 1 | start |\n",
        encoding="utf-8",
    )
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(module)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert r.returncode == 0, r.stdout + r.stderr
    seed = yaml.safe_load(
        (design / "runtime" / "settle_matrix.seed.yaml").read_text(encoding="utf-8")
    )
    assert seed["schema"]["payers"] == ["all_except_self", "fixed", "scope", "single"]
    assert seed["schema"]["relation"] == ["add", "main", "standalone"]
    assert all(item["cap"] is False for item in seed["items"])
    windows = yaml.safe_load((design / "runtime/window_matrix.seed.yaml").read_text(encoding="utf-8"))
    assert windows["windows"] == []


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        test_settle_seed_has_schema_and_bool_cap(Path(d))
        print("PASS settle seed schema")

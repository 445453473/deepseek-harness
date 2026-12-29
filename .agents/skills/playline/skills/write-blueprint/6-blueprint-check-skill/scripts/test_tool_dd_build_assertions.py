#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build-assertions 契约：由结算/窗口/配置矩阵生成断言文件。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

SCRIPT = Path(__file__).with_name("tool-dd-build-assertions.py")


def _setup(root: Path) -> Path:
    module = root / "42324"
    d_runtime = module / "blueprint" / "runtime"
    a_runtime = module / "contract" / "runtime"
    d_runtime.mkdir(parents=True)
    a_runtime.mkdir(parents=True)
    (d_runtime / "settle_matrix.yaml").write_text(
        yaml.safe_dump(
            {
                "items": [
                    {"id": "kSettleItemHu", "cap": True, "payers": "scope", "mult_source": "fan_point"},
                    {"id": "kSettleItemPiao", "cap": False, "payers": "scope", "mult_source": "fan_point"},
                ]
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (d_runtime / "window_matrix.yaml").write_text(
        yaml.safe_dump({"windows": [{"id": "hu", "priority": 1}]}, allow_unicode=True),
        encoding="utf-8",
    )
    (a_runtime.parent / "hld_config.md").write_text(
        "| 原卡 ID | JSON 字段名 | 类型 |\n| --- | --- | --- |\n| R-X-01 | max_mult | int |\n", encoding="utf-8")
    return module


def test_config_assertions_read_hld(tmp_path):
    module = _setup(tmp_path)
    result = subprocess.run([sys.executable, str(SCRIPT), "--module-dir", str(module)], capture_output=True)
    assert result.returncode == 0
    doc = yaml.safe_load((module / "blueprint/runtime/assertions.yaml").read_text(encoding="utf-8"))
    assert next(row for row in doc["assertions"] if row["id"] == "A-CONFIG-CLOSURE")["params"]["keys"] == ["max_mult"]
    (module / "contract/hld_config.md").unlink()
    assert subprocess.run([sys.executable, str(SCRIPT), "--module-dir", str(module)], capture_output=True).returncode != 0


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d))
        r = subprocess.run(
            [sys.executable, str(SCRIPT), "--module-dir", str(module)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        assert r.returncode == 0, r.stdout + r.stderr
        out = module / "blueprint" / "runtime" / "assertions.yaml"
        assert out.is_file()
        data = yaml.safe_load(out.read_text(encoding="utf-8"))
        ids = [a.get("id") for a in data.get("assertions") or []]
        assert "A-ITEM-COVERAGE" in ids, ids
        assert "A-CAP-SCOPE" in ids, ids
        print("PASS build assertions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

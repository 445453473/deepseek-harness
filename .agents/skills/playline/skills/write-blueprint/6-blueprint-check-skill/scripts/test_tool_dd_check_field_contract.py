#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""field-contract 契约：字段必须在冻结协议里，且本节要有取值口。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-dd-check-field-contract.py")

PROTO = """
syntax = "proto3";
message MsgDemo {
    int32 askid = 1;   // 询问序号
    int32 flag = 2;    // 标志
}
"""


def _setup(root: Path, dd: str) -> Path:
    module = root / "42324"
    (module / "contract").mkdir(parents=True)
    (module / "contract" / "hld_proto.md").write_text(
        "## 字段字典\n| 消息 | 层 | 字段 | 类型 | 含义 |\n| --- | --- | --- | --- | --- |\n"
        "| MsgDemo | ③ | askid | int32 | 询问序号 |\n| MsgDemo | ③ | flag | int32 | 标志 |\n", encoding="utf-8")
    (module / "blueprint" / "server").mkdir(parents=True)
    (module / "blueprint" / "server" / "dd_context.md").write_text(dd, encoding="utf-8")
    return module


def test_frozen_hld_field_contract(tmp_path):
    good = "## 2. 蓝图\n### `SendDemo`\n1. `msg->set_askid(GetSvrData()->GetAskId());`\n"
    module = _setup(tmp_path, good)
    result = _run(module)
    assert result.returncode == 0, result.stdout + result.stderr
    target = module / "blueprint/server/dd_context.md"
    target.write_text(good.replace("set_askid", "set_missing"), encoding="utf-8")
    result = _run(module)
    assert result.returncode == 1 and "missing" in result.stdout
    (module / "contract/hld_proto.md").write_text("# 空概要\n", encoding="utf-8")
    assert _run(module).returncode == 2


def _run(module: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(module)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def main() -> int:
    good = """# Context

## 2. 函数蓝图

### `SendDemo`

1. `msg->set_askid(GetSvrData()->GetAskId());`
2. `msg->set_flag(1);`
"""
    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), good)
        r = _run(module)
        assert r.returncode == 0, r.stdout + r.stderr

    bad_field = good.replace("set_flag", "set_not_exist")
    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), bad_field)
        r = _run(module)
        assert r.returncode == 1
        assert "not_exist" in r.stdout + r.stderr

    no_source = """# Context

## 2. 函数蓝图

### `SendDemo`

1. `msg->set_askid(0);`
"""
    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), no_source)
        r = _run(module)
        # 常量 0 不满足取值口口径 → 阻断
        assert r.returncode == 1
        assert "取值口" in r.stdout + r.stderr

    print("PASS field contract")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

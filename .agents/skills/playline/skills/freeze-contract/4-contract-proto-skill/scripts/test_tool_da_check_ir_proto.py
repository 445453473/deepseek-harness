#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ir-proto 契约：②/③ 消息字段必须在 proto 落地。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-da-check-ir-proto.py")

PROTO = """
syntax = "proto3";
message MsgDemo {
    int32 flag = 1;
}
"""


def _setup(root: Path, ir_fields: list[str]) -> Path:
    module = root / "42324"
    arch = module / "contract"
    runtime = arch / "runtime"
    runtime.mkdir(parents=True)
    (arch / "protocol").mkdir(parents=True)
    (arch / "protocol" / "demo.proto").write_text(PROTO, encoding="utf-8")
    _hld(arch, "MsgDemo", "②", ir_fields)
    return module


def _hld(arch: Path, name: str, layer: str, fields: list[str]) -> None:
    (arch / "hld_proto.md").write_text(
        "## 协议冻结\n| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        f"| {name} | 800 | S→C | {layer} | state | {', '.join(fields)} |\n", encoding="utf-8")


def _run(module: Path) -> tuple[int, str]:
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(module)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    rep = module / "contract" / "runtime" / "ir_proto_check.md"
    return r.returncode, r.stdout + r.stderr + (rep.read_text(encoding="utf-8") if rep.is_file() else "")


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        rc, out = _run(_setup(Path(d), ["flag"]))
        assert rc == 0, out

    with tempfile.TemporaryDirectory() as d:
        rc, out = _run(_setup(Path(d), ["flag", "nope"]))
        assert rc == 1 and "nope" in out, out

    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), ["start_game"])
        _hld(module / "contract", "MsgRelinkOnStart", "③", ["start_game"])
        (module / "contract" / "protocol" / "demo.proto").write_text(
            "message MsgRelinkOnStart {\n  MsgStartGame start_game = 1;\n  MsgOther other = 2;\n}\n",
            encoding="utf-8")
        rc, out = _run(module)
        assert rc == 1 and "MsgOther" in out and "冻结表" in out, out

    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), ["flag"])
        (module / "contract" / "hld_proto.md").unlink()
        rc, out = _run(module)
        assert rc == 1 and "hld_proto.md" in out, out

    print("PASS ir proto")
    return 0


def test_registry_proto_contract():
    assert main() == 0


def test_relink_scalar_fields_must_match_both_directions(tmp_path):
    module = _setup(tmp_path, ["flag"])
    _hld(module / "contract", "MsgRelinkOnStart", "③", ["flag"])
    (module / "contract/protocol/demo.proto").write_text(
        "message MsgRelinkOnStart {\n int32 flag = 1;\n int32 extra = 2;\n}\n", encoding="utf-8")
    rc, out = _run(module)
    assert rc == 1 and "extra" in out


def test_reused_baseline_fields_are_checked_not_skipped(tmp_path):
    module = _setup(tmp_path, ["missing_field"])
    (tmp_path / "change.yaml").write_text("logic_series: hzmj\n", encoding="utf-8")
    stable = tmp_path / "stable/hzmj" / module.name
    stable.mkdir(parents=True)
    (stable / "proto_baseline.json").write_text(
        '{"version":1,"series":"hzmj","messages":{"MsgDemo":["flag"]}}', encoding="utf-8")
    rc, out = _run(module)
    assert rc == 1 and "missing_field" in out


if __name__ == "__main__":
    raise SystemExit(main())

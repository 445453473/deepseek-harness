#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""settle-shape 契约：模块目录归一。

组合闸门（--group proto）以模块根作 --module-dir，脚本须归一到 <module>/contract
后再读 protocol/*.proto 与 runtime/settle_shape.yaml，禁止静默 rows=0 通过。
覆盖：模块根/已带 contract 两种入参、好/坏结构、两族 profile（麻将启用 / 字牌禁用）。
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-da-check-settle-shape.py")

GOOD_PROTO = """syntax = "proto3";
message MsgSettle {
    int32 end_type = 1;
    int32 type = 2;
}
"""

BAD_PROTO = """syntax = "proto3";
message MsgSettle {
    int32 hu_mah = 1;
    int32 hu_type = 2;
}
"""

CONTRACT_NESTED = "settle_shape: nested\nallow_flat: []\n"


def _module(root: Path, proto: str, contract: str = CONTRACT_NESTED) -> Path:
    module = root / "42324"
    arch = module / "contract"
    (arch / "runtime").mkdir(parents=True)
    (arch / "runtime" / "settle_shape.yaml").write_text(contract, encoding="utf-8")
    (arch / "protocol").mkdir()
    (arch / "protocol" / "demo.proto").write_text(proto, encoding="utf-8")
    return module


def _run(target: Path, *, profile: str = "game-mahjong", gate: bool = True) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPT), "--module-dir", str(target)]
    if profile:
        cmd += ["--profile", profile]
    if gate:
        cmd += ["--gate"]
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def test_module_root_reads_arch_and_passes() -> None:
    # 模块根作 --module-dir：必须读到 contract/protocol，不再 rows=0 静默通过
    with tempfile.TemporaryDirectory() as d:
        module = _module(Path(d), GOOD_PROTO)
        r = _run(module)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "rows=1" in r.stdout, r.stdout + r.stderr


def test_module_root_bad_structure_fails_gate() -> None:
    # 反例：根目录传入不再静默通过，构造的错误结构应被判出
    with tempfile.TemporaryDirectory() as d:
        module = _module(Path(d), BAD_PROTO)
        r = _run(module)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "rows=0" not in r.stdout, r.stdout + r.stderr
        assert "errors=1" in r.stdout, r.stdout + r.stderr


def test_explicit_arch_dir_behavior_unchanged() -> None:
    # 旧的 --module-dir <module>/contract 行为不变
    with tempfile.TemporaryDirectory() as d:
        module = _module(Path(d), BAD_PROTO)
        r = _run(module / "contract")
        assert r.returncode == 1, r.stdout + r.stderr
        assert "errors=1" in r.stdout, r.stdout + r.stderr


def test_explicit_arch_dir_good_passes() -> None:
    with tempfile.TemporaryDirectory() as d:
        module = _module(Path(d), GOOD_PROTO)
        r = _run(module / "contract")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "rows=1" in r.stdout, r.stdout + r.stderr


def test_zipai_family_disabled_skips() -> None:
    # 字牌 profile 的 settle_shape.enabled: false → 显式跳过，非静默 rows=0
    with tempfile.TemporaryDirectory() as d:
        module = _module(Path(d), BAD_PROTO)
        r = _run(module, profile="game-zipai")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "skipped" in r.stdout, r.stdout + r.stderr


def main() -> int:
    test_module_root_reads_arch_and_passes()
    test_module_root_bad_structure_fails_gate()
    test_explicit_arch_dir_behavior_unchanged()
    test_explicit_arch_dir_good_passes()
    test_zipai_family_disabled_skips()
    print("PASS settle-shape module-dir normalization")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

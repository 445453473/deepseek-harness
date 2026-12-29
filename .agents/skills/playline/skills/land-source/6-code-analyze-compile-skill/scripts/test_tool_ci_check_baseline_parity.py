#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""baseline parity 契约：参考缺失失败；waiver 生效/过期；冻结回归拒绝收缩。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-ci-check-baseline-parity.py")
SERIES = "test"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build_fixture(root: Path, with_mix: bool, waiver: str = "") -> Path:
    base = root / "code" / "src" / "game_simple" / "common_game"
    target = root / "code" / "src" / ("game_%s" % SERIES) / "common_game"
    write(base / "common_game_init.cpp", "auto a = CreateStep<CommonGameMixCard>(gi);\n")
    write(base / "common_game_context.h", "void SendMixCard(int16_t seat);\n")
    write(base / "com_game" / "step.cpp",
          "void X::E(){ GetContext()->SendMixCard(0); common_protocol::MsgMixCard m; }\n")
    write(base / "protocol" / "common_protocol.proto", "message MsgMixCard { }\n")
    write(target / "common_game_init.cpp",
          "auto a = CreateStep<CommonGameMixCard>(gi);\n" if with_mix
          else "auto a = CreateStep<CommonGameStart>(gi);\n")
    write(target / "common_game_context.h",
          "void SendMixCard(int16_t seat);\n" if with_mix else "void SendStart();\n")
    write(target / "com_game" / "step.cpp", "")
    write(target / "protocol" / "test_protocol.proto",
          "message MsgMixCard { }\n" if with_mix else "message MsgStart { }\n")
    module = root / "module"
    (module / "land-source" / "runtime").mkdir(parents=True, exist_ok=True)
    if waiver:
        write(module / "land-source" / "runtime" / "waivers.yaml", waiver)
    return module


def run(module: Path, root: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--module-dir", str(module),
         "--code-root", str(root / "code"), "--series", SERIES,
         "--base-series", "game_simple", *extra],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def test_foreign_series_name_gap_is_not_a_failure(tmp_path: Path) -> None:
    module = build_fixture(tmp_path, with_mix=False)
    proc = run(module, tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = (module / "land-source" / "runtime" / "baseline_parity_check.md").read_text(encoding="utf-8")
    assert "对账标准只认本系列 game_%s" % SERIES in report
    assert "game_simple 不参与类名或协议对账" in report
    assert "init:CommonGameMixCard" not in report


def test_restored_capability_passes(tmp_path: Path) -> None:
    module = build_fixture(tmp_path, with_mix=True)
    proc = run(module, tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_foreign_series_does_not_need_name_waiver(tmp_path: Path) -> None:
    module = build_fixture(tmp_path, with_mix=False)
    proc = run(module, tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = (module / "land-source" / "runtime" / "baseline_parity_check.md").read_text(encoding="utf-8")
    assert "init:CommonGameMixCard" not in report
    assert "context:SendMixCard" not in report
    assert "proto:MsgMixCard" not in report


def test_freeze_then_regression_fails(tmp_path: Path) -> None:
    module = build_fixture(tmp_path, with_mix=True)
    frozen = run(module, tmp_path, "--freeze")
    assert frozen.returncode == 0, frozen.stderr
    target_init = tmp_path / "code" / "src" / ("game_%s" % SERIES) / "common_game" / "common_game_init.cpp"
    write(target_init, "auto a = CreateStep<CommonGameStart>(gi);\n")
    proc = run(module, tmp_path)
    assert proc.returncode == 1
    assert "baseline:init_steps:CommonGameMixCard" in proc.stdout


def test_legacy_waiver_file_fails(tmp_path: Path) -> None:
    waiver = (
        "version: 1\nwaivers:\n"
        "  - id: init:CommonGameMixCard\n"
        "    reason: 本玩法明确不提供洗牌能力\n"
        "    scope: capability\n"
    )
    module = build_fixture(tmp_path, with_mix=False, waiver=waiver)
    write(module / "land-source" / "runtime" / "baseline_parity_waiver.yaml",
          "version: 1\nwaivers:\n  - id: init:CommonGameMixCard\n    reason: 本玩法明确不提供洗牌能力\n")
    proc = run(module, tmp_path)
    assert proc.returncode == 1
    report = (module / "land-source" / "runtime" / "baseline_parity_check.md").read_text(encoding="utf-8")
    assert "旧 waiver 文件" in report


def test_bad_snapshot_schema_fails(tmp_path: Path) -> None:
    module = build_fixture(tmp_path, with_mix=True)
    assert run(module, tmp_path, "--freeze").returncode == 0
    snapshot = tmp_path / "stable" / SERIES / "module" / "baseline_capabilities.json"
    write(snapshot, '{"schema": "v0", "series": "test"}')
    proc = run(module, tmp_path)
    assert proc.returncode == 1
    assert "baseline snapshot schema" in proc.stdout


def test_freeze_refuses_shrink(tmp_path: Path) -> None:
    module = build_fixture(tmp_path, with_mix=True)
    assert run(module, tmp_path, "--freeze").returncode == 0
    target_init = tmp_path / "code" / "src" / ("game_%s" % SERIES) / "common_game" / "common_game_init.cpp"
    write(target_init, "auto a = CreateStep<CommonGameStart>(gi);\n")
    proc = run(module, tmp_path, "--freeze")
    assert proc.returncode == 1
    assert "BASELINE_REGRESSION" in proc.stderr

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reference_scan 契约：只提符号；diff 只报消失，不报新增。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import reference_scan as scan  # noqa: E402


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def build(root: Path) -> Path:
    series = root / "src" / "game_test"
    common = series / "common_game"
    write(common / "common_game_init.cpp", "auto a = CreateStep<CommonGameMixCard>(gi);\n")
    write(common / "common_game_context.h", "void SendMixCard(int16_t seat);\nvoid FillMix();\n")
    write(common / "com_game" / "step.cpp", "void X::E(){ GetContext()->SendMixCard(0); }\n")
    write(common / "common_game_server_data.h", "AutoProperty(int32_t, ren_shu);\n")
    write(common / "protocol" / "test_protocol.proto",
          "message MsgMixCard {\n  int32 seat = 1;\n}\n")
    return series


def test_scan_contract_collects_symbols(tmp_path: Path) -> None:
    series = build(tmp_path)
    data = scan.scan_contract(series)
    assert data["init_steps"] == ["CommonGameMixCard"]
    assert "SendMixCard" in data["context_methods"]
    assert "FillMix" in data["context_methods"]
    assert data["protocol_messages"] == ["MsgMixCard"]
    assert data["protocol_fields"]["MsgMixCard"] == ["seat"]
    assert data["data_config_props"] == ["ren_shu"]


def test_diff_only_reports_removed(tmp_path: Path) -> None:
    series = build(tmp_path)
    old = scan.scan_contract(series)
    write(series / "common_game" / "common_game_init.cpp", "auto a = CreateStep<CommonGameStart>(gi);\n")
    write(series / "common_game" / "protocol" / "test_protocol.proto", "message MsgNew { }\n")
    new = scan.scan_contract(series)
    lost = scan.diff_contract(old, new)
    assert lost["init_steps"] == ["CommonGameMixCard"]
    assert lost["protocol_messages"] == ["MsgMixCard"]
    assert scan.flatten_lost(lost)

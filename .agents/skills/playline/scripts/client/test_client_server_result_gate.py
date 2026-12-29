# -*- coding: utf-8 -*-
"""0-stage 服务端结果型需求门禁测试。"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import client_stage_lib as S  # noqa: E402


def _atom(fields=None, chain=None, contract_steps=None, blocked_by=None):
    return {
        "fields": fields or {},
        "how": [],
        "chain": chain or [],
        "contract_steps": contract_steps or [],
        "blocked_by": blocked_by or [],
    }


def test_server_result_atom_new_state_is_gap():
    atom = _atom(
        fields={"客户端交互": "只按服务端结果展示"},
        chain=[{"attr": "新增", "modules": "game-data"}],
    )
    gaps = S._server_result_gaps("spec_stage_ST-002.md", "AT-ST-002-001", {"duty": "both"}, atom)
    assert "stage_server_result_client_state" in {g["kind"] for g in gaps}


def test_display_only_atom_without_new_rows_passes():
    atom = _atom(fields={"客户端交互": "只按服务端结果展示"})
    gaps = S._server_result_gaps("spec_stage_ST-002.md", "AT-ST-002-002", {"duty": "both"}, atom)
    assert gaps == []


def test_speculative_state_field_is_gap():
    atom = _atom(
        blocked_by=["contract"],
        contract_steps=[{
            "action": "edit",
            "current_state": "absent",
            "category": "game-data",
            "target": {"symbol": "HangzhouMahjongGameData.tuoDiTriggered"},
            "field_writes": [{"field": "HangzhouMahjongGameData.tuoDiTriggered", "source": ""}],
        }],
    )
    gaps = S._server_result_gaps("spec_stage_ST-015.md", "AT-ST-015-005", {"duty": "client"}, atom)
    assert "stage_speculative_client_state" in {g["kind"] for g in gaps}


def test_blocked_atom_with_write_contract_is_gap():
    atom = _atom(
        blocked_by=["contract"],
        contract_steps=[{
            "action": "edit",
            "current_state": "absent",
            "category": "interaction",
            "target": {"symbol": "FooView.onTest"},
            "field_writes": [],
        }],
    )
    gaps = S._server_result_gaps("spec_stage_ST-015.md", "AT-ST-015-005", {"duty": "client"}, atom)
    assert "stage_blocked_client_code" in {g["kind"] for g in gaps}

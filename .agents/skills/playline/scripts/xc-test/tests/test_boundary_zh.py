# -*- coding: utf-8 -*-
"""边界中文（正向/边界/多候选）↔ 机读 POS/BND/MULTI 全链路识别。"""
from __future__ import annotations

from core import kb_catalog, paths
from core.pipeline import case_scaffold, ids


def test_ladder_read_maps_zh_boundary():
    table = kb_catalog._LADDER_READ["boundary"]
    assert table["正向"] == "POS"
    assert table["边界"] == "BND"
    assert table["多候选"] == "MULTI"
    assert table["多个"] == "MULTI"
    assert table["负向"] == "POS"


def test_dim_token_roundtrip_zh():
    assert ids.dim_token("正向") == "POS"
    assert ids.dim_token("边界") == "BND"
    assert ids.dim_token("多候选") == "MULTI"
    assert ids.dim_token("负向") == "POS"
    assert ids.show("POS", ids.DIM_LABEL) == "正向"
    assert ids.show("BND", ids.DIM_LABEL) == "边界"
    assert ids.show("MULTI", ids.DIM_LABEL) == "多候选"


def test_boundary_ok_accepts_zh_and_en():
    assert case_scaffold._boundary_ok("正向", "POS")
    assert case_scaffold._boundary_ok("边界", "BND")
    assert case_scaffold._boundary_ok("多候选", "MULTI")
    assert case_scaffold._boundary_ok("POS", "POS")
    assert case_scaffold._boundary_ok("BND", "BND")
    assert not case_scaffold._boundary_ok("正向", "BND")
    assert not case_scaffold._boundary_ok("边界", "POS")


def test_card_dim_from_zh_boundary():
    assert case_scaffold._card_dim({"boundary": "正向"}) == "POS"
    assert case_scaffold._card_dim({"boundary": "边界"}) == "BND"
    assert case_scaffold._card_dim({"boundary": "多候选"}) == "MULTI"
    assert case_scaffold._card_dim({"boundary": "负向"}) == "POS"
    assert case_scaffold._card_dim({"boundary": ""}) == "POS"


def test_live_42355_ladder_map_zh_boundaries():
    """挂阶表写中文后，解析结果须为机读维，且与阶维度可匹配。"""
    doc = kb_catalog.ladder_map(paths.KB_ROOT / "42355" / "operation")
    assert doc.get("cases"), "42355 operation ladder-map 须有挂阶行"
    by = {c["case_id"]: c for c in doc["cases"]}
    assert by["YN-OP-MING-GANG"]["boundary"] == "POS"
    assert by["YN-OP-LIAN-BND"]["boundary"] == "BND"
    assert by["YN-OP-LIAN-MULTI"]["boundary"] == "MULTI"
    assert by["YN-OP-LOU-JIN-CAP"]["boundary"] == "POS"
    # 中文原文经 _boundary_ok 也能对上机读维
    assert case_scaffold._boundary_ok("正向", "POS")
    assert case_scaffold._boundary_ok(by["YN-OP-LIAN-BND"]["boundary"], "BND")

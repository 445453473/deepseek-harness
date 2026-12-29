# -*- coding: utf-8 -*-
"""fan-match：需求行机械建议 + case_ready「知识库匹配 / 组合差异」一致性。"""
from __future__ import annotations

from types import SimpleNamespace

from core import fan_composition as fc
from core.pipeline import fan_match, gates


def _case(cid, typ, match, diff="—", basis="", req="REQ-FAN-X-01"):
    return {"case_id": cid, "type": typ, "case_status": "in", "req_id": req, "kb_match": match,
            "comp_diff": diff, "basis": basis}


def _doc(suggestion="new", diff_text="quad: 0→*（放宽）"):
    return {"inputs_sha": "x", "requirements_sha": "y",
            "rows": [{"req_id": "REQ-FAN-X-01", "suggestion": suggestion, "diff_text": diff_text}]}


def _run(monkeypatch, cases, doc):
    monkeypatch.setattr(fan_match, "compute", lambda module: doc)
    monkeypatch.setattr(fan_match, "stale", lambda module, d: "")
    ctx = SimpleNamespace(module="99001", all_cases=cases)
    return {(i["id"], i["rule"], i["status"]) for i in gates.fan_match_items(ctx)}


def test_fan_type_from_vocab_dir():
    assert fan_match.fan_type() == "FAN"


def test_case_must_follow_fan_match_or_give_reason(monkeypatch):
    ok = _case("A", "FAN", "new", "quad: 0→*（放宽）")
    wrong = _case("B", "FAN", "exact", "—")
    reason = _case("C", "FAN", "exact", "—", basis="牌面不可复用")
    op = _case("D", "OP", "exact", "shape: x")
    got = _run(monkeypatch, [ok, wrong, reason, op], _doc())
    assert got == {("B", "fan_match", "fail"), ("D", "comp_diff", "fail")}


def _req(rid, match, source="", composition="shape=3n2", status="in"):
    return {"req_id": rid, "type": "FAN", "status": status, "match": match,
            "composition": composition, "source": source}


def test_req_must_follow_fan_match_or_give_source(monkeypatch):
    from features.fan import hooks
    doc = {"inputs_sha": "x", "requirements_sha": "y", "rows": [
        {"req_id": "REQ-FAN-X-01", "suggestion": "new", "diff_text": "—"},
        {"req_id": "REQ-FAN-X-02", "suggestion": "new", "diff_text": "—"},
        {"req_id": "REQ-FAN-X-03", "suggestion": "new", "diff_text": "—"},
    ]}
    monkeypatch.setattr(fan_match, "compute", lambda module: doc)
    monkeypatch.setattr(fan_match, "stale", lambda module, d: "")
    ctx = SimpleNamespace(module="99001", reqs=[
        _req("REQ-FAN-X-01", "new"),
        _req("REQ-FAN-X-02", "exact"),
        _req("REQ-FAN-X-03", "exact", source="基座牌面不可复用，保持 exact"),
        {"req_id": "REQ-OP-X-01", "type": "OP", "status": "in", "match": "exact",
         "composition": "x", "source": ""},
    ])
    items = hooks.req_gate_items(ctx, gates._item)
    got = {(i["id"], i["rule"], i["status"]) for i in items}
    assert got == {("REQ-FAN-X-02", "fan_match", "fail")}


def test_exact_needs_empty_diff(monkeypatch):
    got = _run(monkeypatch, [_case("A", "FAN", "exact", "—"), _case("B", "FAN", "exact", "src: x")],
               _doc("exact", "—"))
    assert got == {("B", "fan_match", "fail")}


def test_load_table_falls_back_to_source_card_ids():
    rows, _ = fc.load_table("10001")
    by_key = {r["semantic_key"]: r for r in rows}
    assert "NJ-FAN-SHIFENG_CHUPAI" in by_key["shifeng_chupai"]["cards"]
    assert "NJ-FAN-DADIAO" in by_key["dadiao"]["cards"]
    assert "shisanyao" not in by_key
    yn = {r["semantic_key"]: r for r in fc.load_table("42355")[0]}
    assert "YN-FAN-SHISANYAO" in yn["shisanyao"]["cards"]


def test_candidates_prefer_tighten_over_conflict():
    """冲突键少于差异条数时，不得把明杠需求配到暗杠卡。"""
    v = fc.vocab()
    req, probs = fc.parse("shape=3n2; meld>=1; src=self; kong_win=yes; kong_seq=1; kong_kind=all_ming", v)
    assert not probs
    rows, _ = fc.all_rows(v)
    cands = fc.candidates(req, "FK", rows, own_base="10001", no_cai=False, composite=False, v=v)
    same = [c for c in cands if c["family"] == "FK"]
    assert same
    best = same[0]
    assert not any(d["kind"] == "冲突" for d in best["diff"]), best["diff"]
    cards = [cid for row in best["rows"] for cid in row.get("cards") or []]
    assert "GD-FAN-GANGKAI_AN_1" not in cards


def test_suggest_new_when_named_cards_missing():
    """composition 点名但 data 卡已清掉 → 不得 exact 到幽灵 kb_ref。"""
    v = fc.vocab()
    raw, probs = fc.parse("mode_mark=none", v)
    assert not probs
    ghost = {
        "base": "42355",
        "semantic_key": "wuji",
        "fan_id": "2001",
        "fan_name": "无鸡",
        "family": "FI",
        "raw": raw,
        "norm": fc.normalize(raw, v),
        "cards": ["YN-FAN-MISSING-GHOST"],
        "relation": "—",
    }
    out = fc.suggest(raw, "FI", "无鸡", "—", [ghost], own_base="10001", no_cai=False, v=v)
    assert out["suggestion"] == "new"
    assert out["kb_ref"] == ""


def test_suggest_prefers_same_name_among_isomorphic_rows():
    """同构候选并列时取同名卡（本游库同名同功能 → exact）；只有异名卡仍 new。"""
    v = fc.vocab()
    raw, probs = fc.parse("shape=3n2; shun=0; src={self,discard}", v)
    assert not probs

    def row(base, fan_name, card):
        return {"base": base, "semantic_key": "duidui", "fan_id": "1", "fan_name": fan_name, "family": "FD",
                "raw": raw, "norm": fc.normalize(raw, v), "cards": [card], "relation": "—"}

    other = row("10001", "对对胡", "NJ-FAN-DUIDUI")
    own = row("42355", "大对子", "YN-FAN-DUIDUI")
    out = fc.suggest(raw, "FD", "大对子", "—", [other, own], own_base="10001", no_cai=False, v=v)
    assert out["suggestion"] == "exact" and out["kb_ref"] == "YN-FAN-DUIDUI"
    out = fc.suggest(raw, "FD", "大对子", "—", [other], own_base="10001", no_cai=False, v=v)
    assert out["suggestion"] == "new"


def test_match_row_reports_noncanonical_and_family():
    kb_rows, _ = fc.all_rows()
    row = fc.match_row({"req_id": "R", "family": "FB", "composition": "shape=7pair; shun=0"}, kb_rows,
                       own_base="10001", no_cai=True)
    assert row["problems"] and "规范" in row["problems"][0]
    row = fc.match_row({"req_id": "R", "family": "FB", "composition": "shape=7pair"}, kb_rows,
                       own_base="10001", no_cai=True)
    assert any("FQ" in p for p in row["problems"])
    row = fc.match_row({"req_id": "R", "family": "FQ", "composition": "shape=7pair; src={self,discard}"}, kb_rows,
                       own_base="10001", no_cai=True)
    assert row["suggestion"] == "exact" and row["kb_ref"] == "NJ-FAN-QIDUI" and row["face"] == "有"


def test_fan_match_json_lives_in_runtime(tmp_path, monkeypatch):
    from core import artifacts, paths
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    p = fan_match.path("99001")
    assert p == paths.design_runtime("99001", "3-req", "fan-match.json")
    assert "blueprint/runtime/test/3-req" in p.as_posix() and paths.design_dir("99001") not in p.parents
    doc = {"inputs_sha": "x", "requirements_sha": "y"}
    assert "缺失" in fan_match.stale("99001", doc)
    artifacts.write_json(p, doc)
    assert fan_match.stale("99001", doc) == ""
    assert "过期" in fan_match.stale("99001", {**doc, "inputs_sha": "z"})


def test_set_match_cells_only_updates_match_column():
    from core.pipeline import docs
    cols = list(docs.REQ_COLUMNS)

    def row(rid, match):
        cells = ["—"] * len(cols)
        cells[0], cells[9] = rid, match
        cells[1], cells[15], cells[16] = "番型", "派生", "in"
        return "| " + " | ".join(cells) + " |"

    text = "| " + " | ".join(cols) + " |\n| " + " | ".join(["---"] * len(cols)) + " |\n"
    text += row("REQ-A-01", "new") + "\n" + row("REQ-B-01", "new") + "\n"
    out, n = fan_match._set_match_cells(text, {"REQ-A-01": "exact"})
    assert n == 1
    a_cells = [c.strip() for c in out.splitlines()[2].strip("|").split("|")]
    b_cells = [c.strip() for c in out.splitlines()[3].strip("|").split("|")]
    assert a_cells[0] == "REQ-A-01" and a_cells[9] == "原样沿用"
    assert b_cells[0] == "REQ-B-01" and b_cells[9] == "new"

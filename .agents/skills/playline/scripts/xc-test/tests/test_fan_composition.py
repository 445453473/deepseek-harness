# -*- coding: utf-8 -*-
"""组合词表 / 写法 / 比较 / 建议（番型组合方案 §4，金标 = req-samples × 42320 的 match-report §1）。"""
import re
from pathlib import Path

import pytest

from core import fan_composition as fc, markdown
from tests.kb_env import skip_unless_base

SAMPLES = Path(__file__).parent / "fixtures" / "fan-req-samples.md"
GOLD = {  # 番型名 → (建议, 引用语义键, 牌面)；仅同名同功能 exact，其余 new（refs 空）
    ("42355", "平胡"): ("exact", "pinghu", "有"),
    ("42355", "大对子"): ("exact", "duidui", "有"),
    ("42355", "七对"): ("new", "", "—"),
    ("42355", "清七对"): ("new", "", "—"),
    ("42355", "清大对"): ("new", "", "—"),
    ("42355", "字一色"): ("new", "", "—"),
    ("42355", "全求人"): ("new", "", "—"),
    ("42355", "十风"): ("new", "", "—"),
    ("42355", "杠上开花@C-DGANG-01=on"): ("new", "", "—"),
    ("42332", "清七对"): ("exact", "qingqidui", "有"),
    ("42332", "大吊车"): ("exact", "dadiao", "有"),
    ("42332", "三财飘"): ("new", "", "—"),
    ("42324", "碰碰胡"): ("exact", "duidui", "有"),
    ("42324", "龙七对"): ("new", "", "—"),
    ("42272", "对对胡"): ("exact", "duidui", "有"),
    ("42272", "清七对"): ("exact", "qingqidui", "有"),
}


@pytest.fixture(scope="module")
def v():
    return fc.vocab()


def test_vocab_has_26_keys_and_17_families(v):
    assert len(v.keys) == 26 and {"star", "after_kong_discard", "mode_mark", "open_meld"} <= set(v.keys)
    assert v.domain["star"] == [5, 6, 7] and v.domain["after_kong_discard"] == ["yes", "no"]
    assert v.domain["mode_mark"] == ["none", "some", "win_natural"]
    assert v.domain["open_meld"] == list(range(0, 5))
    assert len(v.families) == 17 and v.family_ids[0] == "FS" and v.family_ids[-1] == "FI"
    assert "减番:" in v.relations
    assert {"主型", "dahufen", "duidui"} <= v.relation_targets


@pytest.mark.parametrize("text,frag", [
    ("src=self; shape=3n2", "顺序"),
    ("shape=3n2; chi=0", "词表"),
    ("shape=*", "=*"),
    ("shape=3n2; shun=0-4", "应为"),           # 全域
    ("shape=7pair; shun=0", "应为"),           # 被蕴含
    ("honor=all", "应为 `shun=0; suit=0`"),
    ("cai=0; cai_use=jiang", "应为 `cai=0`"),
    ("src={discard,self}", "应为 `src={self,discard}`"),
    ("shape=3n2；shun=0", "全角"),
    ("star=4", "词表外值"),
])
def test_form_rejects(v, text, frag):
    probs = fc.form_problems(text, v)
    assert probs and any(frag in p for p in probs), probs


def test_form_accepts_canonical(v):
    for text in ("shape=3n2; shun>=1; src={self,discard}", "shape=lan; star=7; meld=0",
                 "src=discard; after_kong_discard=yes", "meld>=1; src=self; kong_win=yes", "piao<=2"):
        assert fc.form_problems(text, v) == [], text


def test_family_judgement(v):
    fam = lambda t: fc.family_of(fc.parse(t, v)[0], v)  # noqa: E731
    assert fam("shape=7pair; suit=1; honor=none") == "FS"
    assert fam("shape={3n2,7pair}; suit=0") == "FT"
    assert fam("src=self") == "FO"
    assert fam("src=discard; after_kong_discard=yes") == "FK"
    assert fam("shape=lan; star=5") == "FL"
    assert fam("mode_mark=none") == "FI"
    assert fam("mode_mark=some") == "FI"
    assert fam("mode_mark=win_natural") == "FI"
    # 叠加番不得写成 shape+mode_mark（否则落 FB）
    assert fam("shape=3n2; shun>=1; mode_mark=none") == "FB"
    assert fam("tiles=cai4_in_hand") == "FT"
    assert "FQ" in fc.families_of(fc.parse("shape=7pair; quad=0; suit=1; honor=none; cai=0", v)[0], v)


def test_mode_mark_form_and_malus_relation(v):
    for text in ("mode_mark=none", "mode_mark=some", "mode_mark=win_natural",
                 "shape=3n2; shun>=1; mode_mark=none"):
        assert fc.form_problems(text, v) == [], text
    assert fc.relation_problems("叠加:pinghu", v) == []
    assert fc.relation_problems("减番:dahufen", v) == []
    assert fc.relation_problems("叠加:主型", v) == []
    assert fc.relation_problems("叠加:gangkai-ming-2", v) == []
    assert fc.relation_problems("叠加:双杠上花", v)  # 中文别名拒绝
    assert fc.form_problems("shape=7pair; honor=some", v) == []
    assert fc.form_problems("open_meld=0", v) == []
    assert fc.form_problems("meld=0", v) == []
    assert fc.family_of(fc.parse("open_meld=0", v)[0], v) == "FM"
    assert fc.family_of(fc.parse("meld=0", v)[0], v) == "FM"


def test_kb_tables_canonical_family_and_faces(v):
    rows, probs = fc.all_rows(v)
    assert not probs and rows
    for r in rows:
        assert fc.form_problems(r["composition"], v) == [], r["semantic_key"]
        assert fc.family_of(r["raw"], v) == r["family"], r["semantic_key"]
        for cid in r["cards"]:
            path = fc.card_path(r["base"], cid)
            if not path.is_file():
                continue
            src = str(r.get("source") or "")
            if "待 face" in src or "face 解析" in src:
                continue
            assert fc.face_problems(path, r["norm"], v) == [], cid


@skip_unless_base("42320")
def test_golden_samples_against_42320(v):
    kb, _ = fc.load_table("42320", v)
    rows = markdown.parse_tables(SAMPLES.read_text(encoding="utf-8"))[0]
    tally = {"exact": 0, "adapt": 0, "new": 0}
    for r in rows:
        req = {"req_id": r["键"], "name": r["番型名"], "family": r["家族"], "composition": r["组合"],
               "relation": r["关系"]}
        m = fc.match_row(req, kb, own_base="42320", no_cai=r["模块"] in ("42324", "42272"), v=v)
        sug, key, face = GOLD[(r["模块"], r["番型名"])]
        assert not m.get("problems"), m
        assert m["suggestion"] != "adapt", m
        assert (m["suggestion"], "+".join(x["semantic_key"] for x in m["refs"]), m["face"]) == (sug, key, face), r
        tally[m["suggestion"]] += 1
    assert tally == {"exact": 7, "adapt": 0, "new": 9}


@skip_unless_base("42320")
def test_ziyise_suit0_implies_shun0_and_matches_zhengfeng(v):
    norm = fc.normalize(fc.parse("shape=3n2; suit=0", v)[0], v)
    assert norm["shun"] == {0} and norm["honor"] == {"all"}
    assert fc.render(norm, v) == "shape=3n2; shun=0; suit=0"
    kb, _ = fc.load_table("42320", v)
    for name, comp in (("字一色", "shape=3n2; shun=0; suit=0; src={self,discard}"),
                       ("大四喜", "shape=3n2; tiles=wind_ke4; src={self,discard}")):
        m = fc.match_row({"name": name, "family": "FT", "composition": comp, "relation": "—"}, kb,
                         own_base="42320", no_cai=False, v=v)
        assert not m.get("problems"), m
        assert m["refs"][0]["semantic_key"] == "zhengfeng" and m["kb_ref"] == "GD-FAN-027", m


@skip_unless_base("42320")
def test_relation_does_not_change_exact(v):
    kb, _ = fc.load_table("42320", v)
    a = fc.match_row({"name": "x", "family": "FB", "composition": "shape=3n2; shun>=1; src={self,discard}",
                      "relation": "叠加:zimo"}, kb, own_base="42320", no_cai=False, v=v)
    b = fc.match_row({"name": "x", "family": "FB", "composition": "shape=3n2; shun>=1; src={self,discard}",
                      "relation": "独占"}, kb, own_base="42320", no_cai=False, v=v)
    assert a["suggestion"] == b["suggestion"] == "exact"


def test_compare_kinds(v):
    n = lambda t: fc.normalize(fc.parse(t, v)[0], v)  # noqa: E731
    kinds = {d["key"]: d["kind"] for d in fc.compare(n("shun=0; src=self; piao=1-2"), n("shun>=1; src=self; piao=2-3"), v)}
    assert kinds == {"shun": "冲突", "piao": "交叉"}
    assert fc.empty(fc.intersect(n("shun=0"), n("shun>=1")))


def test_signature_fit_menqing_two_stages(v):
    """全门清 req 须挂 MENQING；可暗杠 req 不得挂 MENQING；挂 AN 于全门清算非最具体。"""
    covering = [
        ("FAN-NJ-MENQING", "meld=0"),
        ("FAN-NJ-MENQING-AN", "open_meld=0"),
    ]
    assert fc.signature_fit_problems("meld=0", "FAN-NJ-MENQING", "meld=0",
                                     covering=covering, v=v) == []
    assert any("⊈" in p for p in fc.signature_fit_problems(
        "open_meld=0", "FAN-NJ-MENQING", "meld=0", covering=covering, v=v))
    assert any("最具体" in p for p in fc.signature_fit_problems(
        "meld=0", "FAN-NJ-MENQING-AN", "open_meld=0", covering=covering, v=v))
    assert fc.signature_fit_problems("open_meld=0", "FAN-NJ-MENQING-AN", "open_meld=0",
                                     covering=covering, v=v) == []


def test_stage_relation_forbids_fo_key_on_bonus():
    assert fc.stage_relation_key_problems({"qianggang-bonus"}, "叠加:主型") == []
    assert any("qianggang" in p for p in fc.stage_relation_key_problems(
        {"qianggang-bonus"}, "叠加:qianggang"))
    assert fc.stage_relation_key_problems({"menqing"}, "叠加:qianggang") == []


def test_vocab_path_is_fan_hardcoded():
    p = fc.vocab_path()
    assert p is not None and p.as_posix().endswith("_common/fan/composition-vocab.md")
    assert fc.feature_dir() == "fan"


def test_kb_composition_checks_clean_and_families_without_ids():
    from features.fan import catalog
    assert catalog.composition_problems() == []
    rows, problems = catalog.fan_rows()
    text = catalog.render_families(rows)
    assert not problems and "| 番型ID |" not in text
    assert not re.search(r"(?<![0-9])(2[34]\d\d|10\d\d|110\d)(?![0-9])", text)
    assert "| 优先级 | 家族ID | 家族 | 判别 | 例 | 成员数 | 说明 |" in text
    assert "suit=1; honor=none" in text and "only={src}" in text
    assert "兄弟边界" in text and "互斥，非包含" in text
    empty = [r for r in rows if not r["members"]]
    assert empty and all(r.get("empty_reason") for r in empty)
    assert "无成员（现有基座 composition 尚无命中该判别的语义键；非漏挂阶）" in text
    assert "## FS " in text and "## FO " in text
    fo = next(r for r in rows if r["family"] == "FO")
    assert fo["predicate"] == "only={src}" and len(fo["members"]) == 3
    assert fo["priority"] == 4 and "FS" in fo["above"]

import importlib.util
import json
from pathlib import Path


def load():
    path = Path(__file__).with_name("tool-client-req-regression.py")
    spec = importlib.util.spec_from_file_location("req_regression", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_check_groups_follow_card_order(tmp_path):
    mod = load()
    spec = tmp_path / "spec"
    spec.mkdir()
    (spec / "ST-001.md").write_text(
        "#### R-A-01 甲\n\n#### R-A-02 乙\n\n#### R-A-03 丙\n\n#### R-A-04 丁\n\n#### R-A-05 戊\n",
        encoding="utf-8",
    )
    (spec / "index.md").write_text("#### R-SKIP-01\n", encoding="utf-8")
    ids = mod.card_ids(spec / "ST-001.md")
    assert ids == ["R-A-01", "R-A-02", "R-A-03", "R-A-04", "R-A-05"]
    assert mod.chunks(ids) == [["R-A-01", "R-A-02", "R-A-03", "R-A-04"], ["R-A-05"]]


def test_repair_pool_serializes_same_source(tmp_path):
    mod = load()
    report_dir = tmp_path / "land-source" / "runtime" / "client_req_regression"
    report_dir.mkdir(parents=True)
    (report_dir / "ST-001.md__R-A-01.json").write_text(json.dumps({
        "source": "ST-001.md",
        "cards": [
            {"id": "R-A-01", "status": "gap"},
            {"id": "R-A-02", "status": "pass"},
            {"id": "R-A-03", "status": "gap"},
        ],
    }), encoding="utf-8")
    (report_dir / "ST-002.md__R-B-01.json").write_text(json.dumps({
        "source": "ST-002.md",
        "cards": [{"id": "R-B-01", "status": "gap"}],
    }), encoding="utf-8")
    pool = mod.repair_pool(tmp_path)
    assert pool["concurrency"] == 8
    keys = [item["key"] for item in pool["items"]]
    assert keys == ["ST-001__R-A-01", "ST-002__R-B-01"]
    same = [item for item in pool["items"] if item["source"] == "ST-001.md"]
    assert same[0]["card_ids"] == ["R-A-01", "R-A-03"]
    assert same[0]["files"] == ["land-source/runtime/client_req_regression/ST-001.md__R-A-01.json"]

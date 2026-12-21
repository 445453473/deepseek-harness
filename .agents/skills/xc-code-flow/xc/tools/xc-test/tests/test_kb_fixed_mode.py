# -*- coding: utf-8 -*-
"""42320 固定财神基座能力回归：飘财用例可解析、可编码，且无指纹碰撞。"""
from core import artifacts, paths, markdown
from adapters import kb as kb_adapter, feature_rules as feature_rules_adapter
from features.operation import codec
from tests.kb_env import skip_unless_base

pytestmark = skip_unless_base("42320")

GD_CASES = ("GD-CHI-016", "GD-PENG-017",
            "GD-GANG-019", "GD-PENG-018")
# 42320 仅保留 10001 未覆盖的独有维度（解除恢复-吃、自回合）；拦截三件套由 42320 通用集承担。
PIAO_42320 = ("GD-CHI-015", "GD-PENG-016")

# 10001 可选固定财神的游戏形态（固定白板）；与模块无关，仅用于编码回归。
GAME_DEF = {
    "identity": {"game_id": "10001", "name": "fixed-joker-shape", "players": 4, "variant": "hzmj"},
    "tiles": {"pool": {"suits": ["wan", "tiao", "tong", "feng", "jian"],
                       "copies_per_tile": 4, "total": 136}},
    "deal": {"hand": 13, "banker_seat": 0, "wall": 84},
    "capabilities": {"wildcard": {"type": "fixed", "tile": "白板"}},
}


def _rules() -> dict:
    return feature_rules_adapter.load("10001", "operation")["rules"]


def _game():
    tiles_doc = artifacts.read_yaml(paths.TOOL_ROOT / "vendor/game_format/mahjong/tiles.yaml")
    return codec.build_game_ctx(
        {"status": "ok", "game_def": GAME_DEF, "rules": {}},
        {"commit": "test", "sha256": {}}, tiles_doc, _rules())


def _cases(base: str) -> dict:
    _, cases, problems = kb_adapter.parse(base, ["operation"])
    assert problems == []
    return {case.case_id: case for case in cases}


def _fingerprint(case) -> tuple:
    return (str(case.op), str(case.point), str(case.scene), str(case.buttons))


def test_fixed_mode_registered():
    rules = _rules()
    assert rules["modes"] == {"none": "无财神", "fixed": "固定财神", "flip": "翻财神"}
    assert rules["case_id"]["mode_tokens"]["GD"] == "fixed"
    assert rules["mode_map"]["cai_shen_type"]["0"] == ["none", "fixed"]


def test_piao_cases_parse_as_fixed():
    by_id = _cases("42320")
    for case_id in GD_CASES:
        case = by_id[case_id]
        assert case.mode == "fixed"
        assert case.data_path, case_id
    assert by_id["GD-CHI-016"].op == "chi"
    assert by_id["GD-GANG-019"].op == "gang"
    assert by_id["GD-PENG-017"].boundary == "negative"
    assert by_id["GD-PENG-018"].boundary == "positive"


def test_piao_cases_encode_with_fixed_joker():
    game = _game()
    by_id = _cases("42320")
    joker = game.catalog.value("白板")
    for case_id in GD_CASES:
        case = by_id[case_id]
        data = artifacts.read_text(paths.base_dir(case.base) / case.data_path)
        parsed = codec.parse_case_data(data, game.catalog)
        profile = markdown.section_text(data, "断言").strip() or "window"
        kind = "错误用例" if profile in ("no_window", "reject") else "正确用例"
        scenario, expect = codec.encode_case(
            case.case_id, case.scene, case.op, case.mode, kind, parsed, game,
            base=case.base, format_sha256=game.format_sha256,
            assertion_profile=profile,
            scenario_scope=str(case.extra.get("场景范围") or "partial"))
        assert scenario["initial_data"]["joker"] == joker
        assert scenario["actions"], case_id
        items = [item for step in expect.get("actions") or [] for item in step.get("action_items") or []]
        fails = [item for item in items if str(item.get("result") or "") == "fail"]
        if profile == "reject":
            assert fails, case_id
        if profile == "no_window":
            assert not fails and any(not item.get("card_values") for item in items), case_id


def test_piao_fingerprints_do_not_collide_with_existing():
    new = {_fingerprint(_cases("42320")[case_id]) for case_id in GD_CASES}
    old = {_fingerprint(_cases("42320")[case_id]) for case_id in PIAO_42320}
    assert not new & old

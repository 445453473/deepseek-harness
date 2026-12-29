# -*- coding: utf-8 -*-
"""回放通道静态检查：系列根内的核心流程，不扫同级玩法。"""
from __future__ import annotations

from pathlib import Path

from core import artifacts, paths
from core.pipeline import replay_ready


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _item(doc: dict, item_id: str) -> dict:
    return next(item for item in doc["items"] if item["id"] == item_id)


def _write_passing(root: Path, *, code_root: Path | None = None, series_dir: str = "game_demo") -> None:
    for rel in (
        "common_ai_model/scenario",
        "common_ai_model/replay",
        "ai_model_game/scenario",
        "ai_model_game/replay",
    ):
        (root / rel).mkdir(parents=True, exist_ok=True)
    _write(root, "common_game/common_game_logic.h", """
class CommonGameLogic {
public:
    IAIModelInInterface* GetAIModelLogic() override;
    IScenarioInInterface* GetScenarioLogic() override;
};
""")
    _write(root, "common_game/common_game_logic.cpp", """
void CommonGameLogic::InitBase() {
    GetAIModelLogic()->SetGameInterface(this);
    auto* sc = GetScenarioLogic();
    if (sc != nullptr) {
        sc->SetGameInterface(this);
    }
}
void CommonGameLogic::OnGameStart() {
    bool enabled = GetScenarioLogic()->IsEnabled() || GetAIModelLogic()->IsEnabled();
    GetSvrData()->SetIsAIModel(enabled);
    if (enabled) {
        SetQuickEndCallback([this]() { OnGameEnd(INVALID_ID, kQuick); });
        SetOperationTraceEnabled(true);
    }
}
void CommonGameLogic::SendMessage() {
    if (GetIsAIModel()) {
        if (GetScenarioLogic()->OnHandleServerMessage(msg)) {
            return;
        }
    }
}
void CommonGameInit::InitStep() {
    bool is_ai_model = GetSvrData()->GetIsAIModel();
    auto* banker = is_ai_model ? CreateStep<AiZhuang>() : CreateStep<Zhuang>();
    (void)banker;
}
""")
    _write(root, "common_ai_model/scenario/scenario_logic.cpp", """
bool CommonGameScenarioLogic::OnHandleServerMessage(const Msg& msg) {
    return false;
}
void CommonGameScenarioLogic::OnEnable() {
    if (IsEnabled()) {
        SetOperationTraceEnabled(true);
    }
}
void CommonGameScenarioLogic::Record() {
    RecordHuSettlement(seat);
}
""")
    if code_root is not None:
        cmake = code_root / "CMakeLists.txt"
        cmake.write_text(
            "set(UNIFIED_DIR ${SRC}/%s)\nelseif(series_name STREQUAL \"%s\")\n" % (series_dir, series_dir),
            encoding="utf-8",
        )


def test_initstep_missing_getisaimodel_fails(tmp_path: Path):
    root = tmp_path / "game_demo"
    _write(root, "common_game/init.cpp", "void CommonGameInit::InitStep() {\n    CreateStep();\n}\n")
    doc = replay_ready.scan_replay_ready("99001", series_root=root, framework_roots=[])
    assert doc["status"] == "fail"
    assert _item(doc, "L2")["status"] == "fail"
    assert any(item["id"] == "L2" for item in doc["defects"])


def test_initstep_uses_getisaimodel(tmp_path: Path):
    root = tmp_path / "game_demo"
    _write(root, "common_game/init.cpp", """
void CommonGameInit::InitStep() {
    bool ai = GetSvrData()->GetIsAIModel();
    if (ai) {
        CreateStep<AiZhuang>();
    }
}
""")
    doc = replay_ready.scan_replay_ready("99001", series_root=root, framework_roots=[])
    assert _item(doc, "L2")["status"] == "pass"

    unused = tmp_path / "unused"
    _write(unused, "init.cpp", "void InitStep() {\n    GetIsAIModel();\n}\n")
    unused_doc = replay_ready.scan_replay_ready("99001", series_root=unused, framework_roots=[])
    assert _item(unused_doc, "L2")["status"] == "fail"

    tern = tmp_path / "ternary"
    _write(tern, "init.cpp", "void InitStep() {\n    auto* step = GetIsAIModel() ? CreateStep<A>() : CreateStep<B>();\n}\n")
    tern_doc = replay_ready.scan_replay_ready("99001", series_root=tern, framework_roots=[])
    assert _item(tern_doc, "L2")["status"] == "pass"

    used_only = tmp_path / "used_only"
    _write(used_only, "init.cpp", """
void InitStep() {
    if (GetIsAIModel()) {
        OpenAi();
    }
}
""")
    used_doc = replay_ready.scan_replay_ready("99001", series_root=used_only, framework_roots=[])
    assert _item(used_doc, "L2")["status"] == "soft"
    assert "L2" not in {d["id"] for d in used_doc["defects"]}


def test_minimal_series_passes_and_skips_missing_framework(tmp_path: Path):
    root = tmp_path / "src" / "game_demo"
    code_root = tmp_path
    _write_passing(root, code_root=code_root, series_dir="game_demo")
    doc = replay_ready.scan_replay_ready(
        "99001",
        series_root=root,
        code_root=code_root,
        framework_roots=[],
        series_dir="game_demo",
    )
    assert doc["status"] == "pass"
    assert [item["id"] for item in doc["items"]] == [
        "L0", "L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9",
    ]
    assert _item(doc, "L7")["status"] == "skip"
    assert _item(doc, "L9")["status"] == "pass"
    assert all(item["status"] in ("pass", "skip") for item in doc["items"])
    assert doc["defects"] == []


def test_l5_ctor_enable_fails(tmp_path: Path):
    root = tmp_path / "game_demo"
    _write_passing(root)
    # 去掉门控打开，只留构造写死 → L5 应 hard fail
    _write(root, "common_game/common_game_logic.cpp", """
void CommonGameLogic::InitBase() {
    GetAIModelLogic()->SetGameInterface(this);
    GetScenarioLogic()->SetGameInterface(this);
}
void CommonGameLogic::OnGameStart() {
    bool enabled = GetScenarioLogic()->IsEnabled() || GetAIModelLogic()->IsEnabled();
    GetSvrData()->SetIsAIModel(enabled);
    if (enabled) {
        SetQuickEndCallback([this]() { OnGameEnd(INVALID_ID, kQuick); });
    }
}
void CommonGameLogic::SendMessage() {
    if (GetIsAIModel()) {
        GetScenarioLogic()->OnHandleServerMessage(msg);
    }
}
void CommonGameInit::InitStep() {
    bool is_ai_model = GetSvrData()->GetIsAIModel();
    auto* banker = is_ai_model ? CreateStep<AiZhuang>() : CreateStep<Zhuang>();
    (void)banker;
}
""")
    _write(root, "common_ai_model/scenario/scenario_logic.h", """
class CommonGameScenarioLogic {
public:
    CommonGameScenarioLogic() { SetOperationTraceEnabled(true); }
};
""")
    _write(root, "common_ai_model/scenario/scenario_logic.cpp", """
bool CommonGameScenarioLogic::OnHandleServerMessage(const Msg& msg) {
    return false;
}
void CommonGameScenarioLogic::Record() {
    RecordHuSettlement(seat);
}
""")
    doc = replay_ready.scan_replay_ready("99001", series_root=root, framework_roots=[])
    assert _item(doc, "L5")["status"] == "fail"
    assert doc["status"] == "fail"


def test_l5_gated_assign_passes(tmp_path: Path):
    root = tmp_path / "game_demo"
    _write_passing(root)
    _write(root, "common_ai_model/scenario/scenario_logic.cpp", """
bool CommonGameScenarioLogic::OnHandleServerMessage(const Msg& msg) {
    return false;
}
void CommonGameScenarioLogic::OnEnable() {
    if (IsEnabled()) {
        operation_trace_enabled_ = true;
    }
}
void CommonGameScenarioLogic::Record() {
    RecordHuSettlement(seat);
}
""")
    doc = replay_ready.scan_replay_ready("99001", series_root=root, framework_roots=[])
    assert _item(doc, "L5")["status"] == "pass"


def test_l6_ungated_callback_fails(tmp_path: Path):
    root = tmp_path / "game_demo"
    _write_passing(root)
    _write(root, "common_game/common_game_logic.cpp", """
void CommonGameLogic::InitBase() {
    GetAIModelLogic()->SetGameInterface(this);
    GetScenarioLogic()->SetGameInterface(this);
}
void CommonGameLogic::Init() {
    SetQuickEndCallback([this]() { OnGameEnd(INVALID_ID, kQuick); });
}
void CommonGameLogic::OnGameStart() {
    GetSvrData()->SetIsAIModel(GetScenarioLogic()->IsEnabled());
}
void CommonGameLogic::SendMessage() {
    if (GetIsAIModel()) {
        GetScenarioLogic()->OnHandleServerMessage(msg);
    }
}
void CommonGameInit::InitStep() {
    auto* s = GetIsAIModel() ? CreateStep<A>() : CreateStep<B>();
    (void)s;
}
""")
    doc = replay_ready.scan_replay_ready("99001", series_root=root, framework_roots=[])
    assert _item(doc, "L6")["status"] == "fail"
    assert doc["status"] == "fail"


def test_series_scope_ignores_sibling(tmp_path: Path):
    _write_passing(tmp_path / "src" / "game_other")
    series = tmp_path / "src" / "game_demo"
    _write(series, "common_game/init.cpp", "void InitStep() {\n    CreateStep();\n}\n")
    doc = replay_ready.scan_replay_ready("99001", series_root=series, framework_roots=[])
    assert _item(doc, "L0")["status"] == "fail"
    assert _item(doc, "L2")["status"] == "fail"
    assert _item(doc, "L8")["status"] == "fail"


def test_framework_path_and_series_antipattern(tmp_path: Path):
    series = tmp_path / "game_demo"
    code_root = tmp_path
    _write_passing(series, code_root=code_root)
    fw = tmp_path / "ai_model"
    _write(fw, "logic.cpp", """
void AIModelLogic::Dispatch(int id) {
    if (id == MsgEndGame) FinalizeAndReport();
}
""")
    ok = replay_ready.scan_replay_ready(
        "99001", series_root=series, code_root=code_root, framework_roots=[fw], series_dir="game_demo",
    )
    assert _item(ok, "L7")["status"] == "pass"
    assert ok["status"] == "pass"

    _write(series, "common_game/end.cpp", "void Series::OnGameEnd(int, int) {\n    FinalizeAndReport();\n}\n")
    bad = replay_ready.scan_replay_ready(
        "99001", series_root=series, code_root=code_root, framework_roots=[fw], series_dir="game_demo",
    )
    assert _item(bad, "L7")["status"] == "fail"
    assert bad["status"] == "fail"


def test_l9_cmake_soft_when_missing(tmp_path: Path):
    series = tmp_path / "src" / "game_demo"
    code_root = tmp_path
    _write_passing(series)
    (code_root / "CMakeLists.txt").write_text("set(OTHER 1)\n", encoding="utf-8")
    doc = replay_ready.scan_replay_ready(
        "99001",
        series_root=series,
        code_root=code_root,
        framework_roots=[],
        series_dir="game_demo",
    )
    assert _item(doc, "L9")["status"] == "soft"
    assert doc["status"] == "pass"


def test_resolve_scan_roots_finds_framework(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    monkeypatch.setattr(paths, "CHANGE", tmp_path / "change.yaml")
    code_root = tmp_path / "srv"
    (code_root / "src" / "ai_model").mkdir(parents=True)
    (code_root / "src" / "game_demo").mkdir(parents=True)
    artifacts.write_yaml(paths.CHANGE, {
        "project_profile": "game-mahjong",
        "game_info": {"game_id": "99001", "logic_series": "demo", "logic_game": "demo"},
        "project_info": {"server_code_root": str(code_root)},
    })
    build_ai = (
        paths.module_dir("99001") / "land-source" / "runtime" / "build_context"
        / "server" / "Logic" / "srv" / "src" / "ai_model"
    )
    build_ai.mkdir(parents=True)
    found = replay_ready.resolve_scan_roots("99001")
    assert found["series_root"].resolve() == (code_root / "src" / "game_demo").resolve()
    assert found["framework_root"].resolve() == (code_root / "src" / "ai_model").resolve()
    assert {path.resolve() for path in found["framework_roots"]} == {
        (code_root / "src" / "ai_model").resolve(),
        build_ai.resolve(),
    }
    assert [p.resolve() for p in found["framework_extras"]] == [build_ai.resolve()]

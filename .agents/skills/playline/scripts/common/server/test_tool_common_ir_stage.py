import importlib.util
import json
from pathlib import Path


def load_checker():
    path = Path(__file__).with_name("tool-common-ir-check.py")
    spec = importlib.util.spec_from_file_location("ir_stage", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_projection_from_hld_when_ir_absent(tmp_path):
    checker = load_checker()
    arch = tmp_path / "contract"
    arch.mkdir(parents=True)
    (arch / "hld_flow.md").write_text(
        "| 序 | Step | state_key | 前一步 | 后一步 |\n| --- | --- | --- | --- | --- |\n"
        "| 1 | start | kGameStateStart | — | zhuang |\n"
        "| 2 | zhuang | kGameStateBanker | start | — |\n", encoding="utf-8")
    (arch / "hld_config.md").write_text(
        "| 原卡 ID | JSON 字段名 | 类型 | 代码字段 |\n| --- | --- | --- | --- |\n"
        "| R-X-01 | mode | enum | mode |\n", encoding="utf-8")
    (arch / "hld_proto.md").write_text(
        "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
        "| MsgA | 1 | S→C | ② | state | value |\n", encoding="utf-8")
    model = checker.project_from_hld(tmp_path)
    assert [s["id"] for s in model["steps"]] == ["start", "zhuang"]
    assert model["config"]["keys"][0]["key"] == "mode"
    assert model["protocol"]["messages"][0]["id"] == "MsgA"


def test_projection_empty_without_hld_is_not_accepted(tmp_path):
    checker = load_checker()
    (tmp_path / "contract").mkdir()
    assert checker.project_from_hld(tmp_path)["steps"] == []


def test_strict_passes_with_hld_projection_when_ir_absent(tmp_path, capsys):
    checker = load_checker()
    arch = tmp_path / "contract"
    arch.mkdir(parents=True)
    (arch / "hld_flow.md").write_text(
        "| 序 | Step | state_key | 前一步 | 后一步 |\n| --- | --- | --- | --- | --- |\n"
        "| 1 | start | kGameStateStart | — | zhuang |\n"
        "| 2 | zhuang | kGameStateBanker | start | — |\n", encoding="utf-8")
    result = checker.main(["--module-dir", str(tmp_path), "--stage", "contract", "--strict", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert result == 0 and report["errors"] == []


def test_strict_fails_on_broken_projection_ref(tmp_path, capsys):
    checker = load_checker()
    arch = tmp_path / "contract"
    arch.mkdir(parents=True)
    (arch / "hld_flow.md").write_text(
        "| 序 | Step | state_key | 前一步 | 后一步 |\n| --- | --- | --- | --- | --- |\n"
        "| 1 | start | kGameStateStart | — | ghost |\n", encoding="utf-8")
    result = checker.main(["--module-dir", str(tmp_path), "--stage", "contract", "--strict", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert result == 1 and any("ghost" in e for e in report["errors"])


def test_stage_ignores_downstream_artifacts(tmp_path, capsys):
    checker = load_checker()
    arch = tmp_path / "contract" / "ir"
    arch.mkdir(parents=True)
    (arch / "model.yaml").write_text("steps:\n  - id: root\n", encoding="utf-8")
    design = tmp_path / "blueprint" / "ir"
    design.mkdir(parents=True)
    (design / "frozen.yaml").write_text("decisions:\n  - id: Y1\n    status: wrong\n", encoding="utf-8")
    code = tmp_path / "land-source" / "ir"
    code.mkdir(parents=True)
    (code / "patch_plan.yaml").write_text("steps:\n  ghost:\n    op: new\n    status: done\n", encoding="utf-8")
    def run(stage):
        result = checker.main(["--module-dir", str(tmp_path), "--stage", stage, "--strict", "--json"])
        return result, json.loads(capsys.readouterr().out)
    assert run("brief")[0] == 0
    assert run("contract")[0] == 0
    result, report = run("blueprint")
    assert result == 1 and any("frozen" in e for e in report["errors"])
    assert not any("patch_plan" in e for e in report["errors"])
    result, report = run("land-source")
    assert result == 1 and any("patch_plan" in e for e in report["errors"])

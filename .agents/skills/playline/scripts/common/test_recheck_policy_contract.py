from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SKILLS = [
    ROOT / "skills/freeze-contract/5-contract-gate-skill/SKILL.md",
    ROOT / "skills/write-blueprint/6-blueprint-check-skill/SKILL.md",
]


def test_both_skills_use_same_limit_and_record_contract():
    for index, skill in enumerate(SKILLS):
        text = skill.read_text(encoding="utf-8-sig")
        assert ("contract/runtime/code_ownership.yaml" if index == 0 else "blueprint/runtime/code_ownership.yaml") in text
        assert "limits.recheck_rounds" in text
        assert "首次分析不计轮" in text
        assert "ts>=started_at" in text
        assert "相同 `owner`" in text
        assert "上限为 0 或达到上限仍失败则报告原因并升级处理" in text


def test_exhausted_repair_reports_failure_and_finishes_step():
    text = SKILLS[1].read_text(encoding="utf-8-sig")
    assert "记录未解决 type / 符号 / reason 和已完成项" in text
    assert "继续本阶段不依赖该闸门的检查与诊断" in text
    assert "最后汇总全部卡点并报告失败" in text
    assert "不进写码" in text


def test_design_repair_waves_are_five():
    check = SKILLS[1].read_text(encoding="utf-8-sig")
    step = (ROOT / "skills/write-blueprint/write-blueprint-step-skill/SKILL.md").read_text(encoding="utf-8-sig")
    assert "最多补跑 5 波" in check
    assert "最多 5 波" in step
    assert "最多补跑 3 波" not in check
    assert "最多 3 波" not in step


def test_logic_inputs_include_registered_unit_for_both_families():
    import yaml
    import sys
    sys.path.insert(0, str(ROOT / "scripts/common"))
    from bootstrap import workspace_root
    expected = "run/<module>/blueprint/server/unit_logic.md"
    for family in ("game-mahjong", "game-zipai"):
        data = yaml.safe_load((workspace_root() / "packs" / family / "stage-yaml" / "4-blueprint-logic-skill" / "logic.yaml").read_text(encoding="utf-8-sig"))
        row = next(item for item in data["modules"] if item["type"] == "logic")
        assert expected in row["input_files"]
        assert expected not in next(item for item in data["modules"] if item["type"] == "init")["input_files"]

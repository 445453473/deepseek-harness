#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""skill 配置 loader 回归：modules[] 归一、output/outputs/dynamic、全仓一致性。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PATH = Path(__file__).resolve().with_name("tool-client-skill-config.py")
spec = importlib.util.spec_from_file_location("tool_client_skill_config", PATH)
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)


def test_module_outputs_accepts_str_list_and_dynamic():
    assert C.module_outputs({"output": "a.md"}) == ["a.md"]
    assert C.module_outputs({"outputs": ["a.md", "b.md"]}) == ["a.md", "b.md"]
    assert C.module_outputs({"output": "dynamic"}) == []
    assert C.module_outputs({"output": "dynamic", "outputs": ["a.md"]}) == ["a.md"]
    assert C.module_outputs({}) == []
    assert C.module_dynamic({"output": "dynamic"}) is True
    assert C.module_dynamic({"outputs": ["a.md"]}) is False


def test_list_skills_design_has_outputs_from_bundle():
    result = C.list_skills("design")
    assert not result["problems"], result["problems"]
    names = [row["skill"] for row in result["skills"]]
    assert names[0] == "0-blueprint-client-stage-skill"
    assert "1-blueprint-client-define-skill" in names
    outputs = {row["skill"]: row["outputs"] for row in result["skills"]}
    assert outputs["1-blueprint-client-define-skill"] == ["blueprint/client/M-client-define.md"]
    assert outputs["7-blueprint-client-check-skill"] == [
        "blueprint/runtime/client_check_gaps.md"]


def test_list_skills_code_has_outputs():
    result = C.list_skills("code")
    assert not result["problems"], result["problems"]
    outputs = {row["skill"]: row["outputs"] for row in result["skills"]}
    assert outputs["0-code-client-input-check-skill"] == ["land-source/runtime/client_input_check.md"]
    assert outputs["7-code-client-check-fix-skill"] == ["land-source/runtime/client_verify_code.json"]
    # 动态落点的 skill 允许没有固定产物
    assert outputs["5-code-client-interaction-skill"] == []


def test_repo_bundles_are_consistent():
    """全仓校验：无孤儿 bundle、模板存在、flow 与硬编码数组一致。"""
    problems, _warnings = C.check_all()
    assert problems == []


def test_orchestrator_mention_of_child_bundle_is_not_own_config():
    text = (
        "非 0 即停：bundle.yaml 与 SKILL.md / flow-client.yaml 不一致。\n"
        "各 skill `bundle.yaml` 的 input_files 经 resolve 展开。\n"
    )
    assert C.claims_own_bundle(text) is False
    assert C.claims_own_bundle("字段与清单以 `bundle.yaml` 为准。") is True
    assert C.claims_own_bundle("读 `references/yaml/bundle.yaml` 的 input_files。") is True


def test_design_outputs_are_module_relative():
    """bundle 的 output 相对 module 根；拼错基准会出现 blueprint/blueprint。"""
    result = C.list_skills("design")
    for row in result["skills"]:
        for out in row["outputs"]:
            assert out.startswith("blueprint/"), (row["skill"], out)
            assert not out.startswith("blueprint/blueprint/"), (row["skill"], out)


def test_workspace_paths_are_not_knowledge_cards():
    assert C._is_knowledge_card("run/42355/contract/hld_config.md") is False
    assert C._is_knowledge_card("req/xc_spce_info.json") is False
    assert C._is_knowledge_card("xcodeDev/game/client/assets/10001") is False
    assert C._is_knowledge_card("step/fw-step-event.md") is True
    assert C._is_knowledge_card("fw-client-guide.md") is True


def test_resolve_stage0_lists_module_scoped_inputs(tmp_path):
    skill = ROOT / "skills/write-blueprint/0-blueprint-client-stage-skill"
    module_dir = tmp_path / "42332"
    module_dir.mkdir()
    result = C.resolve_skill(skill, module_dir)
    assert result["problems"] == []
    assert not any("知识卡不存在：run/" in p for p in result["problems"])
    module = result["modules"][0]
    paths = [item["path"] for item in module["input_files"]]
    assert any("/42332/" in p or p.startswith("run/42332/") for p in paths)
    assert module["outputs"] == ["blueprint/client/stages/spec_stage_*.md"]


def test_knowledge_refs_prefer_layer_override():
    """逻辑卡 → 实际卡：子层 override 优先，未 override 的回到 10001。"""
    tokens = C.env_tokens()
    tokens["{project_profile}"] = "game-mahjong"
    tokens["{baseline_game_id}"] = "42320"
    files, problems, _warnings = C.resolve_knowledge_refs(
        ["rules/fw-rules-coding.md", "rules/fw-rules-eslint.md"], tokens)
    assert problems == []
    by_ref = {item["ref"]: item for item in files}
    assert by_ref["rules/fw-rules-coding.md"]["layer"] == "10001"
    assert by_ref["rules/fw-rules-eslint.md"]["layer"] == "42320"
    for item in files:
        assert item["exists"] and item["bytes"] > 0
        assert item["path"].endswith(item["ref"])


def test_knowledge_refs_missing_is_problem():
    files, problems, _warnings = C.resolve_knowledge_refs(
        ["rules/no-such-card.md"], C.env_tokens())
    assert files[0]["exists"] is False
    assert any("知识卡不存在" in p for p in problems)


def test_define_bundle_injects_knowledge_rules(tmp_path):
    skill = ROOT / "skills/land-source/2-code-client-define-skill"
    module_dir = tmp_path / "42332"
    module_dir.mkdir()
    result = C.resolve_skill(skill, module_dir)
    assert result["problems"] == []
    module = result["modules"][0]
    assert "knowledge_files" not in module
    refs = {item["ref"] for item in module["input_files"] if item.get("ref")}
    assert refs == {
        "rules/fw-rules-coding.md",
        "rules/fw-rules-eslint.md",
        "rules/fw-rules-naming.md",
        "rules/fw-rules-new-enum.md",
    }
    assert module["input_bytes"] > 0


def test_knowledge_files_are_markdown_cards(tmp_path):
    """注入的只能是知识卡，不能把代码/生成物当知识输入。"""
    skill = ROOT / "skills/land-source/2-code-client-define-skill"
    module_dir = tmp_path / "42332"
    module_dir.mkdir()
    result = C.resolve_skill(skill, module_dir)
    cards = [item for item in result["modules"][0]["input_files"] if item.get("ref")]
    assert cards
    for item in cards:
        assert item["path"].endswith(".md")
        assert "/knowledge/frameworks/client/" in item["path"]
        assert item["layer"] in ("10001", "42320")


def test_design_bundle_puts_cards_in_lookup_paths(tmp_path):
    """blueprint 知识卡在 lookup_paths，按题检索，不进必读。"""
    skill = ROOT / "skills/write-blueprint/0-blueprint-client-stage-skill"
    module_dir = tmp_path / "42332"
    module_dir.mkdir()
    result = C.resolve_skill(skill, module_dir)
    assert result["problems"] == []
    module = result["modules"][0]
    assert module["lookup_paths"]
    assert all(item["exists"] for item in module["lookup_paths"])
    assert not any(item.get("ref") for item in module["input_files"])


def test_env_tokens_prefers_module_change(tmp_path):
    """回放/归档模块优先读模块级 change.yaml；没有才回退全局。"""
    module = tmp_path / "99999_replay"
    module.mkdir()
    (module / "change.yaml").write_text(
        "project_profile: test-profile\n"
        "game_info:\n"
        "  game_id: '99999'\n"
        "  client_res_id: '88888'\n"
        "  play_key: 'Demo'\n"
        "project_info:\n"
        "  client_code_root: '/tmp/demo'\n"
        "  knowledge_root_path: '/tmp/kb'\n"
        "  baseline_game_id: '77777'\n",
        encoding="utf-8")
    tokens = C.env_tokens(module)
    assert tokens["<client_res_id>"] == "88888"
    assert tokens["{project_profile}"] == "test-profile"
    assert tokens["{knowledge_root_path}"] == "/tmp/kb"
    assert tokens["{baseline_game_id}"] == "77777"

    empty = tmp_path / "no-module-change"
    empty.mkdir()
    assert C.env_tokens(empty)["{project_profile}"] == C.env_tokens()["{project_profile}"]


def _tmp_skill(tmp_path, key: str, placeholder: bool) -> Path:
    skill = tmp_path / ("tmp-%s-%s" % (key, placeholder))
    (skill / "references/yaml").mkdir(parents=True)
    (skill / "references/agents").mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: tmp-skill\n---\n", encoding="utf-8")
    (skill / "references/yaml/bundle.yaml").write_text(
        "version: 1\n"
        "agent: references/agents/a.md\n"
        "modules:\n"
        "  - type: t\n"
        "    output: out.md\n"
        "    %s:\n"
        "      - rules/fw-rules-coding.md\n" % key,
        encoding="utf-8")
    token = "{input_files}" if key == "input_files" else "{lookup_paths}"
    (skill / "references/agents/a.md").write_text(
        "- %s：%s\n" % (key, token) if placeholder else "- 无\n",
        encoding="utf-8")
    return skill


def test_input_files_card_needs_agent_placeholder(tmp_path):
    module = tmp_path / "42332"
    module.mkdir()
    skill = _tmp_skill(tmp_path, "input_files", False)
    result = C.resolve_skill(skill, module)
    assert any("缺 {input_files}" in p for p in result["problems"])

    (skill / "references/agents/a.md").write_text(
        "- input_files：{input_files}\n", encoding="utf-8")
    result = C.resolve_skill(skill, module)
    assert not any("缺 {input_files}" in p for p in result["problems"])


def test_lookup_paths_need_agent_placeholder(tmp_path):
    module = tmp_path / "42332"
    module.mkdir()
    skill = _tmp_skill(tmp_path, "lookup_paths", False)
    result = C.resolve_skill(skill, module)
    assert any("缺 {lookup_paths}" in p for p in result["problems"])

    (skill / "references/agents/a.md").write_text(
        "- lookup_paths：{lookup_paths}\n", encoding="utf-8")
    result = C.resolve_skill(skill, module)
    assert not any("缺 {lookup_paths}" in p for p in result["problems"])


def test_banned_knowledge_keys(tmp_path):
    module = tmp_path / "42332"
    module.mkdir()
    skill = tmp_path / "tmp-banned"
    (skill / "references/yaml").mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: tmp-skill\n---\n", encoding="utf-8")
    (skill / "references/yaml/bundle.yaml").write_text(
        "version: 1\nmodules:\n  - type: t\n    knowledge_refs:\n      - rules/fw-rules-coding.md\n",
        encoding="utf-8")
    result = C.resolve_skill(skill, module)
    assert any("禁止 knowledge_refs" in p for p in result["problems"])

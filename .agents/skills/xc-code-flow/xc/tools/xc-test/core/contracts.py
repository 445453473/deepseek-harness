# -*- coding: utf-8 -*-
"""机读产物 schema 必填字段与 fixture 对校验；只校格式，不做业务判定。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from core import artifacts
from core.pipeline import ids

SCHEMAS: dict[str, tuple[str, ...]] = {
    "xflow-source-module": ("schema_version", "module", "base", "players", "modes", "features"),
    "xflow-source-format": ("schema_version", "status", "commit", "files", "sha256"),
    "xflow-source-spec": ("schema_version", "status", "source_format", "requirements", "settlement_defs"),
    "xflow-source-arch": ("schema_version", "config_keys", "fans", "flow"),
    "xflow-source-kb": ("schema_version", "base", "extends_chain", "cases"),
    "xflow-source-kb-catalog": ("schema_version", "generated_at", "bases",
                                "fan_families", "operation_dimensions"),
    "xflow-source-feature-rules": ("schema_version", "module", "base", "feature",
                                   "extends_chain", "rules", "docs"),
    "xflow-source-assets": ("schema_version", "status"),
    "xflow-inputs-lock": ("schema_version", "module", "format_commit", "sources", "parser_versions"),
    "xflow-test-scenario": ("schema_version", "id", "feature", "scenario_kind", "scenario_scope",
                            "assertion_profile", "players", "rule", "initial_data", "actions", "source"),
    "xflow-test-expect": ("schema_version", "assertion_profile", "actions"),
}

def _read(path: Path) -> Any:
    if path.suffix == ".json":
        return artifacts.read_json(path)
    return artifacts.read_yaml(path)


def check_file(path: Path, schema: str) -> list[str]:
    if not path.is_file():
        return ["缺失: %s" % path]
    doc = _read(path)
    if not isinstance(doc, dict):
        return ["%s 不是对象" % path]
    actual = str(doc.get("schema_version") or "")
    if actual != schema:
        return ["%s schema_version=%r，期望 %s" % (path.name, actual, schema)]
    missing = [key for key in SCHEMAS.get(schema, ()) if key not in doc]
    if missing:
        return ["%s 缺字段: %s" % (path.name, missing)]
    return []


def validate_fixture_pair(scenario: Any, expect: Any) -> list[str]:
    problems: list[str] = []
    if not isinstance(scenario, dict):
        return ["scenario 不是对象"]
    if not isinstance(expect, dict):
        return ["expect 不是对象"]
    for key in SCHEMAS["xflow-test-scenario"]:
        if key not in scenario:
            problems.append("scenario 缺字段 %s" % key)
    for key in SCHEMAS["xflow-test-expect"]:
        if key not in expect:
            problems.append("expect 缺字段 %s" % key)
    if scenario.get("schema_version") != "xflow-test-scenario":
        problems.append("scenario schema_version 非法")
    if expect.get("schema_version") != "xflow-test-expect":
        problems.append("expect schema_version 非法")
    if not isinstance(scenario.get("actions"), list):
        problems.append("scenario.actions 必须为数组")
    if not isinstance(expect.get("actions"), list):
        problems.append("expect.actions 必须为数组")
    if scenario.get("id") and expect.get("assertion_profile") != scenario.get("assertion_profile"):
        problems.append("scenario/expect assertion_profile 不一致")
    profile = str(expect.get("assertion_profile") or "")
    if profile in ids.SETTLEMENT_PROFILES:
        settlement = expect.get("settlement")
        if not isinstance(settlement, dict):
            problems.append("%s 期望缺 settlement 对象" % profile)
        else:
            required = ("end_type", "hu_results", "win_results") if profile == ids.SETTLEMENT_FULL \
                else ("end_type", "hu_results")
            for key in required:
                if key not in settlement:
                    problems.append("settlement 缺字段 %s" % key)
            hu_rows = settlement.get("hu_results")
            if isinstance(hu_rows, list):
                for i, row in enumerate(hu_rows):
                    if not isinstance(row, dict):
                        problems.append("settlement.hu_results[%d] 不是对象" % i)
                    elif "fan_ids" not in row:
                        problems.append("settlement.hu_results[%d] 缺 fan_ids" % i)
            if not isinstance(expect.get("actions"), list) or expect.get("actions"):
                problems.append("%s 期望 actions 应为空数组（不比对窗口）" % profile)
    return problems

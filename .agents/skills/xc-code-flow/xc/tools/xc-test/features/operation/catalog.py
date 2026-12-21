# -*- coding: utf-8 -*-
"""吃碰杠操作去重清单（`_common/operation/rules/catalog.md`）；经 hooks.catalog 供 core.kb_catalog 汇总。"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from adapters import feature_rules
from adapters import kb as kb_adapter
from adapters.kb import split_name_function

FEATURE = "operation"
CATALOG_DOC = "_common/operation/rules/catalog.md"
ACTIONS = (("chi", "吃"), ("peng", "碰"), ("gang", "杠"))
RELATIONS = ("identical", "mode_variant", "diverged", "unique")


def collapse_same_function(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """同动作、同名、同功能项的多行并成一条 identical。功能项不同的留在原行。"""
    buckets: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    for i, row in enumerate(rows):
        name, fn = split_name_function(str(row.get("dimension") or ""))
        if not fn:
            continue
        buckets[(str(row.get("action") or ""), name, fn)].append(i)
    drop: set[int] = set()
    for idxs in buckets.values():
        if len(idxs) < 2:
            continue
        head = rows[idxs[0]]
        group: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        buttons: list[str] = []
        for i in idxs:
            button = str(rows[i].get("buttons") or "")
            if button and button not in buttons:
                buttons.append(button)
            for item in rows[i].get("group") or []:
                key = (str(item.get("base") or ""), str(item.get("case_id") or ""))
                if key in seen:
                    continue
                seen.add(key)
                group.append(item)
        group.sort(key=lambda c: (str(c.get("base") or ""), str(c.get("case_id") or "")))
        head["group"] = group
        head["representative_case"] = group[0]["case_id"]
        head["buttons"] = "、".join(buttons) if len(buttons) > 1 else (buttons[0] if buttons else head.get("buttons"))
        head["relation"] = "identical"
        drop.update(idxs[1:])
    return [row for i, row in enumerate(rows) if i not in drop]


def operation_rows() -> tuple[list[dict[str, Any]], list[str]]:
    from core.kb_catalog import feature_bases
    problems: list[str] = []
    grouped: dict[tuple[str, str, str], list[Any]] = defaultdict(list)
    codes = {code for code, _ in ACTIONS}
    for base in feature_bases(FEATURE):
        rule_doc = feature_rules.load(base, FEATURE)
        rules = rule_doc["rules"]
        cases, issues = kb_adapter._parse_index(base, FEATURE, rule_doc)
        problems.extend("%s/%s: %s" % (base, FEATURE, issue) for issue in issues)
        for case in cases:
            if case.op not in codes:
                continue
            grouped[(case.op, case.dimension or "—", case.buttons or "—")].append(case)
        if not rules.get("actions"):
            problems.append("%s/%s: rules.actions 缺失" % (base, FEATURE))

    rows: list[dict[str, Any]] = []
    for (op, dimension, buttons), cases in sorted(grouped.items()):
        fingerprints = {(c.point, c.scene, c.buttons) for c in cases}
        modes = {c.mode for c in cases}
        _name, fn = split_name_function(dimension)
        if len(cases) > 1 and fn:
            relation = "identical"
        elif len(cases) > 1:
            if len(modes) > 1 and len(fingerprints) == 1:
                relation = "mode_variant"
            else:
                relation = "diverged"
        else:
            relation = "unique"
        cases = sorted(cases, key=lambda c: (c.base, c.case_id))
        representative = cases[0]
        rows.append({
            "action": op,
            "dimension": dimension,
            "buttons": buttons,
            "polarity": representative.boundary or "",
            "representative_case": representative.case_id,
            "group": [{"base": c.base, "case_id": c.case_id, "mode": c.mode,
                       "boundary": c.boundary} for c in cases],
            "relation": relation,
        })
    return collapse_same_function(rows), problems


def render_catalog(rows: list[dict[str, Any]]) -> str:
    from core.kb_catalog import link, md_cell
    lines = [
        "# 吃碰杠操作去重清单",
        "",
        "> **生成清单，勿当教材。** 由 `xc-test kb --write` 生成，禁止手改。"
        "学习脊柱：`_common/README.md`；跨基座发现附录：`_common/CONSUME.md`。  ",
        "> 数据来自各游戏 operation index/data；`identical`=同名且同功能才过滤，"
        "`mode_variant`=仅模式/财神不同，`diverged`=同名但功能不同，`unique`=独有。"
        "名=用例维度冒号前，功能=冒号后的功能项。",
        "",
        "## 概览",
        "",
        "| 动作 | 维度数 | identical | mode_variant | diverged | unique |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for op, _ in ACTIONS:
        subset = [r for r in rows if r["action"] == op]
        counts = {key: sum(1 for r in subset if r["relation"] == key) for key in RELATIONS}
        lines.append("| %s | %d | %d | %d | %d | %d |" % (
            op, len(subset), counts["identical"], counts["mode_variant"],
            counts["diverged"], counts["unique"]))
    for op, label in ACTIONS:
        lines.extend(["", "## %s" % label, "",
                      "| 用例维度 | 按钮权限 | 边界 | 代表用例 | 同组用例 | 关系 |",
                      "| --- | --- | --- | --- | --- | --- |"])
        for row in [r for r in rows if r["action"] == op]:
            rep = row["representative_case"]
            rep_base = next(item["base"] for item in row["group"] if item["case_id"] == rep)
            rep_text = "[%s](%s)" % (rep, link(rep_base, FEATURE, rep))
            others = [item for item in row["group"] if item["case_id"] != rep]
            other_text = "、".join(
                "%s(%s/%s)" % (item["case_id"], item["base"], item["mode"] or "—")
                for item in others) or "—"
            lines.append("| %s | %s | %s | %s | %s | %s |" % (
                md_cell(row["dimension"]), md_cell(row["buttons"]),
                md_cell(row["polarity"]), rep_text, md_cell(other_text),
                row["relation"]))
    return "\n".join(lines) + "\n"


def catalog() -> dict[str, Any]:
    rows, problems = operation_rows()
    return {"docs": {CATALOG_DOC: render_catalog(rows)},
            "json": {"operation_dimensions": rows},
            "problems": problems}

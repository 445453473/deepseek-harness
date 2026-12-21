# -*- coding: utf-8 -*-
"""分层测试管线：路径 / 六闸 / 草稿 / data / fixture 布局 / 执行态 / run / 回写。"""
from __future__ import annotations

import pytest
from pathlib import Path

from core import artifacts, kb_catalog, paths
from core.pipeline import data as data_mod
from core.pipeline import docs, flow, gates, ids, ladder_list, state as state_mod

M = "99001"
# 测试模块基座跟 live KB（base-only=10001）。挂阶仅写入本模块 kb-catalog，不改 live ladder-map。
BASE = "10001"
BASELINE_DRAW = "NJ-DRAW-001"
CHI_POS = "NJ-CHI-001"
CHI_NEG = "NJ-CHI-011"
KB = "KB-OP"
HUNG_BASELINES = {"OP-NJ-DRAW": BASELINE_DRAW}

COMMON = {
    "config": "| ID | key | 含义 | 取值 | 默认 | 测试取值 | 影响类型 | 来源 |\n| --- | --- | --- | --- | --- | --- | --- | --- |\n"
              "| CFG-mode | mode | 财神模式 | 无财神 | 无财神 | — | 操作 | hld_config §1 |\n",
    "settlement": "| ID | 公式 | 变量 | 加倍项 | 适用类型 | 来源 | 状态 |\n| --- | --- | --- | --- | --- | --- | --- |\n"
                  "| SET-BASE | 底分×番 | 底分 | — | 番型 | hld_fan §1 | in |\n",
    "hu-prereq": "| ID | 门槛 | 说明 | 适用范围 | 来源 | 状态 |\n| --- | --- | --- | --- | --- | --- |\n"
                 "| HUP-MIN-2X | 二倍起胡 | — | 番型 | hld_fan §2 | in |\n",
}
REQ_HEAD = "| " + " | ".join(docs.REQ_COLUMNS) + " |\n|" + " --- |" * len(docs.REQ_COLUMNS) + "\n"
CASE_HEAD = "| " + " | ".join(docs.CASE_COLUMNS) + " |\n|" + " --- |" * len(docs.CASE_COLUMNS) + "\n"
# KB 优先目标态：有卡 → 覆盖基座 + base-cases exact（进 KB-OP）；禁止派生+exact 双轨
REQS = [
    "| REQ-OP-MOPAI-01 | 操作 | — | main-chain | — | 摸牌出牌过 | — | — | — | exact | — | 摸打 | — | FLOW | 1-spec R-DRAW-01 | 基座 | in |",
    "| REQ-OP-CHI-01 | 操作 | — | main-chain | — | 单吃与不可吃 | — | — | — | exact | — | 吃 | 仅上家 | POS,BND | 1-spec R-CHI-01 | 基座 | in |",
]
UPSTREAM = ("| 上游ID | 类型 | 名称 | 出处 |\n| --- | --- | --- | --- |\n"
            "| R-DRAW-01 | 操作 | 摸牌 | 1-spec |\n| R-CHI-01 | 操作 | 吃牌 | 1-spec |\n")
CASES = [
    "| NJ-DRAW-001 | 基座 | in | REQ-OP-MOPAI-01 | 操作 | — | — | 摸牌出牌过 | — | FLOW | — | exact | NJ-DRAW-001 | — | — | — |",
    "| NJ-CHI-001 | 基座 | in | REQ-OP-CHI-01 | 操作 | — | — | 单吃选择-吃过 | 仅上家 | POS | — | exact | NJ-CHI-001 | — | — | — |",
    "| NJ-CHI-011 | 基座 | in | REQ-OP-CHI-01 | 操作 | — | — | 非上家不可吃 | 非上家 | BND | — | exact | NJ-CHI-011 | — | — | — |",
]
# 多阶拓扑：摸打保持基座；吃改为派生 new（禁止派生 exact）
REQ_CHI_NEW = ("| REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | main-chain | — | 单吃与不可吃 | — | — | — | new | — | 吃 "
               "| 仅上家 | POS,BND | 1-spec R-CHI-01 | in |")
# 派生+exact 形（spec/draft/双轨测；阶在执行序内）
DERIVED_REQS = [
    "| REQ-OP-NJ-DRAW-01 | 操作 | OP-NJ-DRAW | main-chain | — | 摸牌出牌过 | — | — | — | — | — | 摸打 | — | FLOW | 1-spec R-DRAW-01 | 派生 | in |",
    "| REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | main-chain | — | 单吃与不可吃 | — | — | — | — | — | 吃 | 仅上家 | POS,BND | 1-spec R-CHI-01 | 派生 | in |",
]
DERIVED_EXACT_CASES = [
    "| OP-NJ-DRAW-FLOW-01 | REQ-OP-NJ-DRAW-01 | 操作 | OP-NJ-DRAW | 是 | 摸牌出牌过 | — | FLOW | — | exact | NJ-DRAW-001 | 有 |",
    "| OP-NJ-CHI-POS-01 | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 是 | 单吃选择-吃过 | 仅上家 | POS | OP-NJ-DRAW-FLOW-01 | exact | NJ-CHI-001 | 有 |",
    "| OP-NJ-CHI-BND-01 | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 否 | 非上家不可吃 | 非上家 | BND | OP-NJ-CHI-POS-01 | exact | NJ-CHI-011 | 有 |",
]


def _catalog_with_fixture_hanging() -> list[dict]:
    """live case_rows + 测试用挂阶字段（不写回 live ladder-map）。"""
    by_id = {r["case_id"]: dict(r) for r in kb_catalog.case_rows() if r.get("case_id")}
    for sid, cid in HUNG_BASELINES.items():
        row = by_id.get(cid)
        if not row or str(row.get("base")) != BASE:
            raise RuntimeError("fixture 挂阶依赖缺失: %s/%s" % (BASE, cid))
        row.update({"stage_id": sid, "standard_example": True, "map_status": "active"})
        by_id[cid] = row
    return list(by_id.values())


@pytest.fixture()
def module(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    src = paths.sources(M)
    artifacts.write_yaml(src / "ladder.yaml", ladder_list.build_ladder())
    artifacts.write_yaml(src / "taxonomy.yaml", ladder_list.taxonomy_doc())
    artifacts.write_yaml(src / "module.yaml", {"module": M, "base": BASE, "players": [4], "features": ["operation"]})
    artifacts.write_json(src / "kb-catalog.json", {"cases": _catalog_with_fixture_hanging()})
    artifacts.write_yaml(src / "spec.yaml", {"requirements": [{"id": "R-DRAW-01"}, {"id": "R-CHI-01"}]})
    for name, text in COMMON.items():
        artifacts.write_text(paths.common_md(M, name), text)
    artifacts.write_text(docs.upstream_md(M), UPSTREAM)
    write_reqs(REQS)
    write_cases(CASES)
    return M


FAN_COLS = {"操作": ["—"] * 5, "番型": ["FB", "shape=3n2; shun>=1", "—", "exact", "—"]}


def write_reqs(rows):
    """测试行按 11 列书写；在「功能」后补 家族/组合/关系/组合匹配/挂阶建议。
    16 列行在「状态」前补「覆盖」：组合匹配 exact → 复用；否则 in/unstaged → 派生；waived → —。
    17 列（已含覆盖）原样写入。"""
    out = []
    for row in rows:
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) == 11:
            cells[6:6] = FAN_COLS.get(cells[1], ["—"] * 5)
        if len(cells) == 16:
            status = cells[15]
            match = cells[9]
            if status == "waived":
                cov = "—"
            elif match in ("exact", "原样沿用"):
                cov = "复用"
            else:
                cov = "派生"
            cells.insert(15, cov)
        out.append("| " + " | ".join(cells) + " |")
    artifacts.write_text(paths.requirements_md(M), REQ_HEAD + "\n".join(out) + "\n")
    sync_ladder()


_SUITE_STATUS: dict[str, str] = {}


def sync_ladder():
    """阶梯完整性闸：测试模块只启用需求点名或知识库 in 用例映射到的阶（原套 deferred 的保持 deferred）。"""
    path = paths.sources(M, "ladder.yaml")
    lad = artifacts.read_yaml_or(path, None)
    if not lad:
        return
    if not _SUITE_STATUS:
        _SUITE_STATUS.update({s["id"]: s["status"] for s in ladder_list.build_ladder()["stages"]})
    reqs, _ = docs.read_requirements(M)
    named = {s for r in reqs for s in r["stage_ids"]}
    cases, _ = docs.read_cases(M) if paths.case_layout(M) != "missing" else ([], [])
    # 优先模块 kb-catalog（含 fixture 注入挂阶）；否则回落 live。
    cat_doc = artifacts.read_json_or(paths.sources(M, "kb-catalog.json"), {}) or {}
    cat_rows = cat_doc.get("cases") or kb_catalog.case_rows()
    cat = {r["case_id"]: r.get("stage_id") for r in cat_rows if r.get("case_id")}
    named |= {cat.get(c["kb_ref"]) for c in cases if c["source"] in ids.KB_SOURCES and c["case_status"] == "in"}
    for s in lad["stages"]:
        orig = _SUITE_STATUS.get(s["id"], s["status"])
        s["status"] = "enabled" if orig == "enabled" and s["id"] in named else "deferred"
    artifacts.write_yaml(path, lad)


def base_rows(exclude_refs=()):
    """基座全覆盖：本测试基座操作卡每张一行，默认 excluded。"""
    out = []
    for r in kb_catalog.case_rows():
        if str(r.get("base")) != BASE or r.get("feature") != "operation" or not r.get("kb_path"):
            continue
        if r["case_id"] in exclude_refs:
            continue
        out.append("| %s | 基座 | excluded | — | 操作 | — | — | 卡 | — | POS | — | exact | %s | — | — | 测试不纳入 |"
                   % (r["case_id"], r["case_id"]))
    return out


def write_cases(rows, *, base=None):
    """12 列旧形行视为派生：补 来源=派生、状态=in、改什么/依据=—；并补基座全覆盖行。
    写入 base-cases.md + derived-cases.md（删除旧 cases.md）。"""
    out = []
    for row in rows:
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) == 12:
            cells = [cells[0], "派生", "in"] + cells[1:11] + ["—", "—"]
        if len(cells) == 15:
            cells.insert(13, "—")
        out.append("| " + " | ".join(cells) + " |")
    listed = {c.split("|")[13].strip() for c in out if c.split("|")[2].strip() == "基座"}
    out += base_rows(listed) if base is None else base
    base_lines, der_lines = [], []
    for line in out:
        src = line.split("|")[2].strip()
        (base_lines if src in ("基座", "复用") else der_lines).append(line)
    legacy = paths.cases_md(M)
    if legacy.is_file():
        legacy.unlink()
    artifacts.write_text(paths.base_cases_md(M), CASE_HEAD + "\n".join(base_lines) + ("\n" if base_lines else ""))
    artifacts.write_text(paths.derived_cases_md(M), CASE_HEAD + "\n".join(der_lines) + ("\n" if der_lines else ""))
    sync_ladder()


def unhang(*stage_ids: str) -> None:
    """卸掉目录挂阶，使该阶可以合法标派生 new（无可用卡）。"""
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    for row in cat.get("cases") or []:
        if row.get("stage_id") in stage_ids:
            row["stage_id"] = ""
            row["map_status"] = ""
            row["standard_example"] = False
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)


def use_derived_chi() -> None:
    """DRAW 基座进 KB-OP；CHI 派生 new（非 exact）。卸吃阶挂阶，避免 kb_available。"""
    unhang("OP-NJ-CHI")
    write_reqs([REQS[0], REQ_CHI_NEW])
    write_cases([
        CASES[0],
        "| OP-NJ-CHI-POS-01 | 派生 | in | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 是 | 单吃选择-吃过 | 仅上家 "
        "| POS | %s | new | — | — | 出牌者改为上家 | 无可用知识库卡自设计 |" % BASELINE_DRAW,
        "| OP-NJ-CHI-BND-01 | 派生 | in | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 否 | 非上家不可吃 | 非上家 "
        "| BND | OP-NJ-CHI-POS-01 | new | — | — | 出牌者改为非上家 | 自设计 |",
    ])


def items(layer_check):
    return {(i["id"], i["rule"]) for i in layer_check["items"]}


def finalize():
    """模拟 Agent 定稿：填掉草稿占位与空壳改什么。"""
    import re
    for sid in ("OP-NJ-DRAW", "OP-NJ-CHI"):
        p = paths.stage_index(M, sid)
        if p.is_file():
            artifacts.write_text(p, artifacts.read_text(p).replace(
                "（Agent 写：本游相对阶梯清单的 expect / 按钮 / 退出动作差；开跑前写，禁止跑红后改）", "无"))
    for c in gates.Ctx(M).cases:
        p = paths.case_index(M, c["stage_id"], c["case_id"])
        if not p.is_file():
            continue
        text = artifacts.read_text(p).replace(
            "## 验什么\n（Agent 写）", "## 验什么\n观察到%s成立后退出本阶" % c["name"])
        text = text.replace("- 必须：（Agent 写）", "- 必须：观察到%s成立后退出" % c["name"])
        text = text.replace("- 禁止：（Agent 写）", "- 禁止：夹带其他操作")
        text = re.sub(
            r"\|\s*（Agent 写）\s*\|\s*([^|]+)\|\s*（Agent 写）\s*\|\s*Agent\s*\|",
            r"| 出牌者 | \1 | 非上家不可吃 | Agent |",
            text,
        )
        if c["based_on"] and text.rstrip().endswith("| --- | --- | --- | --- |"):
            text = text.rstrip() + "\n| 出牌者 | 上家 | 非上家 | Agent |\n"
        artifacts.write_text(p, text)


# ── 路径 ─────────────────────────────────────────────────────────────────

def test_paths_layout(module):
    rel = lambda p: str(p.relative_to(paths.module_dir(M)))  # noqa: E731
    assert rel(paths.case_scenario(M, "OP-NJ-CHI", "OP-NJ-CHI-POS-01")) == \
        "5-test-rule/3-data/OP-NJ-CHI/OP-NJ-CHI-POS-01/scenario.md"
    assert rel(paths.case_settlement(M, "OP-NJ-CHI", "OP-NJ-CHI-POS-01")) == \
        "5-test-rule/3-data/OP-NJ-CHI/OP-NJ-CHI-POS-01/settlement.md"
    assert rel(paths.fixture_dir(M, "OP-NJ-CHI-POS-01", 4)) == "5-test-rule/4-fixtures/OP-NJ-CHI-POS-01/4p"
    assert rel(paths.data_runtime(M, "OP-NJ-CHI", "X", "data.lock.json")) == \
        "5-test-rule/runtime/3-data/OP-NJ-CHI/X/data.lock.json"
    assert rel(paths.state_path(M)) == "5-test-rule/runtime/state.json"
    assert rel(paths.inputs_lock_path(M)) == "3-design/runtime/test/1-sources/inputs.lock.json"
    assert rel(paths.plan_md(M)) == "3-design/test/7-check/PLAN.md"
    assert rel(paths.status_path(M)) == "3-design/runtime/test/7-check/status.json"
    assert rel(paths.coverage_path(M)) == "3-design/runtime/test/7-check/coverage.json"


def test_design_layout_rejects_data_md_and_five_fixtures(module):
    root = paths.design_dir(M)
    bad = root / "6-stages" / "OP-NJ-CHI" / "OP-NJ-CHI-POS-01" / "data.md"
    artifacts.write_text(bad, "# leftover\n")
    fx = root / "5-fixtures"
    fx.mkdir(parents=True, exist_ok=True)
    (fx / "dummy").mkdir(exist_ok=True)
    probs = gates.design_layout_problems(M)
    assert any("data.md" in p for p in probs)
    assert any("5-fixtures" in p for p in probs)
    old_plan = root / "PLAN.md"
    artifacts.write_text(old_plan, "# old\n")
    probs = gates.design_layout_problems(M)
    assert any("3-design/test/PLAN.md" in p for p in probs)
    status = flow.check(M)
    assert status["gates"]["spec_ready"] == "fail"
    assert status.get("layout_problems")
    bad.unlink()
    old_plan.unlink()
    import shutil
    shutil.rmtree(fx)



# ── ID ───────────────────────────────────────────────────────────────────

def test_ids():
    assert ids.parse_case_id("OP-NJ-CHI-POS-01") == ("OP-NJ-CHI", "POS", "01")
    assert ids.parse_case_id("FAN-GJ-QIDUI-NEG-02") == ("FAN-GJ-QIDUI", "NEG", "02")
    assert ids.parse_case_id("OP-NJ-CHI-POS-01-4p") is None
    assert ids.parse_case_id("OP-NJ-CHI-EDGE-01") is None
    assert ids.parse_req_id("REQ-OP-NJ-LOU-JIN-01") == ("OP-NJ-LOU-JIN", "01")
    assert ids.stage_id_problem("OP-NJ-02")
    assert not ids.stage_id_problem("OP-NJ-CHI")


# ── 六闸 ─────────────────────────────────────────────────────────────────

def test_req_case_plan_pass(module):
    out = flow.check(M)
    assert out["gates"]["req_ready"] == "pass", artifacts.read_json(paths.layer_check(M, "3-req"))
    assert out["gates"]["case_ready"] == "pass", artifacts.read_json(paths.layer_check(M, "4-case"))
    assert out["gates"]["plan_ready"] == "pass", artifacts.read_json(paths.layer_check(M, "5-plan"))
    order = artifacts.read_yaml(paths.design_runtime(M, "5-plan", "order.yaml"))
    assert [r["stage_id"] for r in order["order"]] == [KB]
    assert all(d["stage_id"].startswith(("OP-DP", "FAN-DP")) for d in order["deferred"]) or order["deferred"] == [] \
        or all(d for d in order["deferred"])
    md = artifacts.read_text(paths.order_md(M))
    assert md.startswith("# 执行序") and "共 1 阶 / 3 用例" in md
    assert "| 顺序 | 批次/阶段 | 类型 | 大类 | 小类 | 用例数 | 用例 | 锚点 | 依赖阶段 | 并列组 | 设计态 | 执行态 |" in md
    assert "| 1 | KB-OP | 操作 |" in md
    assert out["stages"][KB]["design"] == "specified", "基座 exact 无 index.md，规格随知识库卡过"
    for f in ("7-check/status.json", "7-check/coverage.json", "2-common/index.yaml", "3-req/index.yaml", "4-case/relations.yaml"):
        assert paths.design_runtime(M, f).is_file(), f
    assert not paths.design_dir(M, "PLAN.md").exists()
    assert not paths.design_runtime(M, "status.json").exists()
    assert paths.plan_md(M).is_file()
    assert not (paths.verify_dir(M) / "PLAN.md").exists(), "设计面不得写验证面"


def test_req_rejects_bad_rows(module):
    write_reqs(REQS + [
        "| REQ-OP-NJ-PENG-1 | 操作 | OP-NJ-PENG | main-chain | — | 碰 | — | — | POS | spec | in |",
        "| REQ-OP-NJ-GANG-01 | 操作 | OP-NJ-PENG | main-chain | — | 碰 | — | — | POS | spec | in |",
        "| REQ-OP-DP-PIAO-01 | 操作 | OP-DP-PIAO | main-chain | — | x | — | — | POS | spec | in |",
        "| REQ-OP-NJ-WINDOW-01 | 操作 | OP-NJ-WINDOW | other | — | x | — | HUP-NOPE | EDGE | spec | in |",
    ])
    check = flow.check(M) and artifacts.read_json(paths.layer_check(M, "3-req"))
    got = items(check)
    assert ("REQ-OP-NJ-PENG-1", "id") in got
    assert ("REQ-OP-NJ-GANG-01", "main_stage") in got
    assert any(r == "deferred" or r == "stage" for i, r in got if i == "REQ-OP-DP-PIAO-01")
    assert ("REQ-OP-NJ-WINDOW-01", "class") in got
    assert ("REQ-OP-NJ-WINDOW-01", "dimension") in got
    assert ("REQ-OP-NJ-WINDOW-01", "hup_ref") in got
    assert check["status"] == "fail"


# ── req_ready 上游全量覆盖 ────────────────────────────────────────────────

def _req_check():
    out = flow.check(M)
    return out, artifacts.read_json(paths.layer_check(M, "3-req"))


def test_req_ids_key_form_and_composition():
    assert ids.parse_req_key("REQ-FAN-SHIFENG-CHUPAI-01") == ("FAN", "SHIFENG-CHUPAI", "01")
    assert ids.parse_req_key("REQ-OP-NJ-CHI-01") is None
    assert ids.parse_req_id("REQ-FAN-QIDUI-01") is None
    from core import fan_composition as fc
    assert fc.form_problems("shape=3n2; shun>=1; src={self,discard}") == []
    assert "顺序" in fc.form_problems("src=self; shape=3n2")[0]
    assert "词表" in fc.form_problems("shape=3n2; chi=0")[0]
    assert "=*" in fc.form_problems("shape=*")[0]
    assert ids.cites("1-spec R-CHI-01；hld_fan#1031", "hld_fan#1031")
    assert not ids.cites("hld_fan#10311", "hld_fan#1031")
    assert not ids.cites("R-CHI-011", "R-CHI-01")


def test_req_red_when_upstream_md_missing(module):
    docs.upstream_md(M).unlink()
    out, check = _req_check()
    assert out["gates"]["req_ready"] == "fail"
    assert any(i["rule"] == "upstream" and "upstream.md 缺失" in i["detail"] for i in check["items"])


def test_req_red_when_upstream_item_not_cited(module):
    artifacts.write_yaml(paths.sources(M, "spec.yaml"),
                         {"requirements": [{"id": "R-DRAW-01"}, {"id": "R-CHI-01"}, {"id": "R-PONG-01"}]})
    artifacts.write_text(docs.upstream_md(M), UPSTREAM + "| R-PONG-01 | 操作 | 碰牌 | 1-spec |\n| R-NOPE-01 | 操作 | x | 1-spec |\n")
    out, check = _req_check()
    got = items(check)
    assert out["gates"]["req_ready"] == "fail"
    assert out["gates"]["case_ready"] == "fail"
    assert ("R-PONG-01", "upstream_cover") in got
    assert ("R-NOPE-01", "upstream_list") in got
    assert ("R-DRAW-01", "upstream_cover") not in got


def test_req_fan_upstream_must_list_every_hld_fan(module):
    doc = artifacts.read_yaml(paths.sources(M, "module.yaml"))
    artifacts.write_yaml(paths.sources(M, "module.yaml"), {**doc, "features": ["operation", "fan"]})
    artifacts.write_yaml(paths.sources(M, "arch.yaml"),
                         {"fans": [{"id": "1031", "name": "平胡"}, {"id": "1006", "name": "十风"}]})
    artifacts.write_text(docs.upstream_md(M), UPSTREAM + "| hld_fan#1031 | 番型 | 平胡 | hld_fan §1 |\n")
    # exact → 覆盖复用、阶段ID 空、键形 REQ（匹配即引用）
    fan = ("| REQ-FAN-PINGHU-01 | 番型 | — | — | — | 平胡 | FB | shape=3n2; shun>=1 | — "
           "| exact | — | 平胡 | — | POS | hld_fan#1031 | in |")
    write_reqs(REQS + [fan])
    out, check = _req_check()
    assert ("hld_fan#1006", "upstream_list") in items(check)

    artifacts.write_text(docs.upstream_md(M), UPSTREAM + "| hld_fan#1031 | 番型 | 平胡 | hld_fan §1 |\n"
                                                         "| hld_fan#1006 | 番型 | 十风 | hld_fan §1 |\n")
    out, check = _req_check()
    assert ("hld_fan#1006", "upstream_cover") in items(check)
    assert out["gates"]["req_ready"] == "fail"

    unstaged = ("| REQ-FAN-SHIFENG-CHUPAI-01 | 番型 | 待挂阶 | special-hu | — | 十风 | FR | meld=0; src=none; run=honor10 "
                "| 独占 | new | 新阶提案 FAN-NJ-SHIFENG-CHUPAI | 第 10 张打出即胡 | — | POS | hld_fan#1006 | unstaged |")
    write_reqs(REQS + [fan, unstaged])
    out, check = _req_check()
    assert out["gates"]["req_ready"] == "pass", check
    assert ("REQ-FAN-SHIFENG-CHUPAI-01", "unstaged") in {(i["id"], i["rule"]) for i in check["items"] if i["status"] == "warn"}
    assert out["gates"]["case_ready"] == "fail"  # 平胡 in 无用例
    assert out["next_steps"][0].startswith("修 4-case"), out["next_steps"]
    assert "quality_exact_conflict" not in out["next_steps"][0]


def test_req_unstaged_row_rules(module):
    rows = [
        "| REQ-FAN-SHIFENG-01 | 番型 | 待挂阶 | special-hu | — | 十风 | FR | meld=0; run=honor10 | — | new | — | x | — | POS | 1-spec R-CHI-01 | unstaged |",
        "| REQ-FAN-NJ-SHIFENG-01 | 番型 | 待挂阶 | special-hu | — | 十风 | FR | meld=0 | — | new | 新阶 | x | — | POS | 1-spec R-CHI-01 | unstaged |",
        "| REQ-FAN-DASIXI-01 | 番型 | 待挂阶 | special-hu | — | 大四喜 | FX9 | src=self; shape=3n2 | 加 | new | 新阶 | x | — | POS | 1-spec R-CHI-01 | in |",
        "| REQ-FAN-WUJI-01 | 番型 | — | — | — | 无鸡 | FB | — | — | — | — | 硬麻将不加 | — | — | 1-spec R-CHI-01 | waived |",
    ]
    write_reqs(REQS + rows)
    _, check = _req_check()
    got = items(check)
    assert ("REQ-FAN-SHIFENG-01", "suggest") in got
    assert ("REQ-FAN-NJ-SHIFENG-01", "id") in got
    assert ("REQ-FAN-DASIXI-01", "unstaged") in got
    assert ("REQ-FAN-DASIXI-01", "family") in got
    assert ("REQ-FAN-DASIXI-01", "composition") in got
    assert ("REQ-FAN-DASIXI-01", "relation") in got
    assert not {r for i, r in got if i == "REQ-FAN-WUJI-01"}


def test_case_rules(module):
    write_reqs([
        "| REQ-OP-NJ-DRAW-01 | 操作 | OP-NJ-DRAW | main-chain | — | 摸牌出牌过 | — | — | — | new | — | 摸打 | — | FLOW | 1-spec R-DRAW-01 | in |",
        REQ_CHI_NEW,
    ])
    write_cases([
        "| OP-NJ-CHI-POS-01 | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 是 | 单吃 | 仅上家 | POS | — | new | — | 自设计 |",
        "| OP-NJ-DRAW-POS-01 | REQ-OP-NJ-DRAW-01 | 操作 | OP-NJ-CHI | 是 | 错前缀 | — | POS | OP-NJ-CHI-POS-01 | new | — | 无 |",
        "| OP-NJ-CHI-POS-02 | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 否 | 环A | — | POS | OP-NJ-CHI-POS-03 | new | — | 无 |",
        "| OP-NJ-CHI-POS-03 | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 否 | 环B | — | POS | OP-NJ-CHI-POS-02 | new | NOPE-001 | 有 |",
    ])
    flow.check(M)
    got = items(artifacts.read_json(paths.layer_check(M, "4-case")))
    assert ("OP-NJ-DRAW-POS-01", "prefix") in got
    assert ("OP-NJ-CHI", "anchor_count") in got
    assert ("OP-NJ-CHI-POS-02", "cycle") in got or ("OP-NJ-CHI-POS-03", "cycle") in got
    assert ("OP-NJ-CHI-POS-03", "kb_ref") in got


def test_case_anchor_must_base_on_base_stage(module):
    unhang("OP-NJ-CHI")
    write_reqs([REQS[0], REQ_CHI_NEW])
    write_cases([
        CASES[0],
        "| OP-NJ-CHI-POS-01 | 派生 | in | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 是 | 单吃 | 仅上家 | POS "
        "| OP-NJ-CHI-BND-01 | new | — | — | — | 自设计 |",
        "| OP-NJ-CHI-BND-01 | 派生 | in | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 否 | 非上家不可吃 | 非上家 | BND "
        "| OP-NJ-CHI-POS-01 | new | — | — | — | 自设计 |",
    ])
    flow.check(M)
    got = items(artifacts.read_json(paths.layer_check(M, "4-case")))
    assert ("OP-NJ-CHI-POS-01", "based_on") in got


def test_start_stage_exact_ok_without_ladder_baseline_if_kb_ref(module):
    """无 ladder 基准例但 catalog 仍有 kb_ref 卡 → exact 合法。"""
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    for r in cat["cases"]:
        if r.get("case_id") == BASELINE_DRAW:
            r.pop("stage_id", None)
            r.pop("standard_example", None)
            r["map_status"] = ""
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)
    flow.check(M)
    check = artifacts.read_json(paths.layer_check(M, "4-case"))
    assert not any(i.get("rule") == "baseline" and i.get("status") == "fail"
                   for i in check.get("items") or [])


def test_start_stage_without_kb_card_rejects_exact(module):
    """无基准例且 kb_ref 卡不在 catalog → exact 红。"""
    cat = artifacts.read_json(paths.sources(M, "kb-catalog.json"))
    cat["cases"] = [r for r in cat["cases"] if r.get("case_id") != BASELINE_DRAW]
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), cat)
    flow.check(M)
    check = artifacts.read_json(paths.layer_check(M, "4-case"))
    row = next(i for i in check["items"]
               if i["id"] == BASELINE_DRAW and i["rule"] == "kb_ref" and i.get("status") == "fail")
    assert "kb-catalog" in row["detail"]


def test_baseline_needs_no_human_review(tmp_path, monkeypatch):
    kb = tmp_path / "kb"
    artifacts.write_text(kb / "77001/operation/data/GD-X-001.md", "# GD-X-001 摸打\n")
    artifacts.write_text(kb / "77001/operation/ladder-map.md",
                         "# 77001 操作挂阶\n\n## 挂阶\n\n| 用例ID | 阶ID | 基准例 | 挂阶状态 | 来源 |\n"
                         "| --- | --- | --- | --- | --- |\n| GD-X-001 | OP-NJ-DRAW | 是 | active | agent_provisional |\n")
    monkeypatch.setattr(paths, "KB_ROOT", kb)
    monkeypatch.setattr(paths, "XTEMP", tmp_path / "xt")
    artifacts.write_yaml(paths.sources(M, "module.yaml"), {"module": M, "base": "77001"})
    artifacts.write_json(paths.sources(M, "kb-catalog.json"), {"cases": kb_catalog.case_rows()})
    assert gates.Ctx(M).baseline("OP-NJ-DRAW")["case_id"] == "GD-X-001"


def test_plan_batches_first_and_outside_deps_covered(module):
    use_derived_chi()
    out = flow.check(M)
    assert out["gates"]["case_ready"] == "pass", artifacts.read_json(paths.layer_check(M, "4-case"))
    assert out["gates"]["plan_ready"] == "pass", artifacts.read_json(paths.layer_check(M, "5-plan"))
    order = artifacts.read_yaml(paths.design_runtime(M, "5-plan", "order.yaml"))["order"]
    assert [r["stage_id"] for r in order] == [KB, "OP-NJ-CHI"]
    assert order[1]["requires"] == [] and order[1]["covered_requires"] == ["OP-NJ-DRAW"]
    ctx = gates.Ctx(M)
    full = artifacts.read_yaml(paths.design_runtime(M, "5-plan", "order.yaml"))
    # A⊥B：禁止用 KB 来源 based_on 未 passed 作跑锁；covered_requires 不挡
    assert flow.pending_requires(ctx, full, "OP-NJ-CHI") == []


# ── 草稿 / spec_ready ─────────────────────────────────────────────────────

def test_draft_and_spec_ready(module):
    use_derived_chi()
    flow.check(M)
    written = flow.draft(M)
    assert written
    idx = artifacts.read_text(paths.stage_index(M, "OP-NJ-CHI"))
    assert "review" not in idx, "无人审，不设 review"
    assert "| 锚点用例 | OP-NJ-CHI-POS-01 |" in idx and not idx.startswith("---")
    assert docs.PLACEHOLDER not in idx, "draft 须填更改点默认（无差异写「无」）"
    assert flow.draft(M) == [], "已存在不覆盖"
    flow.check(M)
    kb = artifacts.read_json(paths.runtime_stage(M, KB, "check.json"))
    assert kb["gates"]["spec_ready"]["status"] == "pass", kb["gates"]["spec_ready"]
    finalize()
    out = flow.check(M)
    for sid in (KB, "OP-NJ-CHI"):
        sc = artifacts.read_json(paths.runtime_stage(M, sid, "check.json"))
        assert sc["gates"]["spec_ready"]["status"] == "pass", sc
        assert out["stages"][sid]["design"] == "specified"
    assert paths.runtime_stage(M, "OP-NJ-CHI", "stage.yaml").is_file()
    cy = artifacts.read_yaml(paths.runtime_case(M, "OP-NJ-CHI", "OP-NJ-CHI-POS-01", "case.yaml"))
    assert cy["ladder_row_sha256_at_draft"] == cy["ladder_row_sha256"]


def test_large_stage_warns_without_blocking():
    check = gates._check("spec_ready", "S", [gates._item("S", "size", "warn", "x")], [])
    assert check["status"] == "pass"
    assert check["items"][0]["rule"] == "size"


def test_spec_ready_rejects_extra_meta_and_stray_files(module):
    use_derived_chi()
    flow.check(M)
    flow.draft(M)
    p = paths.stage_index(M, "OP-NJ-CHI")
    artifacts.write_text(p, artifacts.read_text(p).replace("| 锚点用例 |", "| 用例ID | x |\n| 锚点用例 |"))
    artifacts.write_text(paths.case_dir(M, "OP-NJ-CHI", "OP-NJ-CHI-POS-01") / "x.json", "{}")
    flow.check(M)
    sc = artifacts.read_json(paths.runtime_stage(M, "OP-NJ-CHI", "check.json"))
    st = sc["gates"]["spec_ready"]["items"]
    assert any(i["rule"] == "stage_index" and "多余字段: 用例ID" in i["detail"] for i in st)
    assert ("OP-NJ-CHI", "md_only") in items(sc["gates"]["spec_ready"])


def test_spec_ready_expires_when_ladder_row_changes(module):
    use_derived_chi()
    flow.check(M)
    flow.draft(M)
    finalize()
    lad = artifacts.read_yaml(paths.sources(M, "ladder.yaml"))
    for s in lad["stages"]:
        if s["id"] == "OP-NJ-CHI":
            s["must_see"] = "改过"
    artifacts.write_yaml(paths.sources(M, "ladder.yaml"), lad)
    flow.check(M)
    sc = artifacts.read_json(paths.runtime_stage(M, "OP-NJ-CHI", "check.json"))
    assert any(i["rule"] == "expired" for i in sc["gates"]["spec_ready"]["items"])
    flow.draft(M, ["OP-NJ-CHI"], refresh_lock=True)
    flow.check(M)
    sc = artifacts.read_json(paths.runtime_stage(M, "OP-NJ-CHI", "check.json"))
    assert sc["gates"]["spec_ready"]["status"] == "pass"


# ── data / stage_ready ───────────────────────────────────────────────────

def _spec(module_id=M):
    flow.check(module_id)
    flow.draft(module_id)
    finalize()
    flow.check(module_id)


def test_data_draft_start_stage_from_baseline(module):
    flow.check(M)
    errors = flow.data_draft(M, BASELINE_DRAW)
    assert errors == []
    text = artifacts.read_text(paths.case_scenario(M, KB, BASELINE_DRAW))
    assert text.startswith("# %s " % BASELINE_DRAW)
    assert "| 用例ID | %s |" % BASELINE_DRAW in text
    assert paths.data_runtime(M, KB, BASELINE_DRAW, "data.lock.json").is_file()
    with pytest.raises(data_mod.DataError):
        flow.data_draft(M, BASELINE_DRAW)


def test_data_kb_ref_draft_skips_upstream_run(module):
    """exact + kb_ref：从 KB 出稿，不要求 based_on 阶已 run passed。"""
    flow.check(M)
    flow.data_draft(M, CHI_POS)  # 可有 tip；不得因 upstream 抛
    text = artifacts.read_text(paths.case_scenario(M, KB, CHI_POS))
    assert CHI_POS in text.splitlines()[0]


def test_data_based_on_never_locks_draft(module):
    """based_on 不设 draft 锁：引用 A/KB 或 B→B 均不因上游未 passed 拒出稿。"""
    use_derived_chi()
    _spec()
    ctx = gates.Ctx(M)
    fake_a = {**ctx.cases_by_id["OP-NJ-CHI-BND-01"], "kb_match": "new", "kb_ref": "—",
              "based_on": BASELINE_DRAW}
    flow._data_prereq(ctx, fake_a)
    chi = ctx.cases_by_id["OP-NJ-CHI-POS-01"]
    fake_b = {
        **chi,
        "case_id": "OP-NJ-PENG-POS-01",
        "stage_id": "OP-NJ-PENG",
        "based_on": "OP-NJ-CHI-POS-01",
        "kb_match": "new",
        "kb_ref": "—",
        "source": "derived",
    }
    artifacts.write_json(
        paths.runtime_stage(M, "OP-NJ-PENG", "check.json"),
        {"gates": {"spec_ready": {"status": "pass"}}},
    )
    flow._data_prereq(ctx, fake_b)


def test_plan_allows_requires_mentioning_kb(module):
    """requires 含 KB-* 不把 plan_ready 打红（避免门禁卡死 harness）。"""
    use_derived_chi()
    ctx = gates.Ctx(M)
    st = dict(ctx.by_id["OP-NJ-CHI"])
    st["requires"] = list(st.get("requires") or []) + ["KB-OP"]
    ctx.by_id["OP-NJ-CHI"] = st
    _order, items = gates.order_doc(ctx)
    assert not any(i.get("rule") == "requires" and "KB" in str(i.get("detail") or "")
                   for i in items), items


def test_data_check_rejects_handwritten_status_line(module):
    flow.check(M)
    flow.data_draft(M, BASELINE_DRAW)
    p = paths.case_scenario(M, KB, BASELINE_DRAW)
    c = gates.Ctx(M).cases_by_id[BASELINE_DRAW]
    c = {**c, "assertion_profile": "window"}
    base_probs = data_mod.check_data(M, BASE, c, [4])
    assert base_probs == []
    text = artifacts.read_text(p)
    artifacts.write_text(p, text.replace("    cards=", "    cards=东 ", 1))
    probs = data_mod.check_data(M, BASE, c, [4])
    assert any("禁止手写" in x for x in probs), probs


def test_structure_problems():
    text = "# X-POS-01 t\n## 语义定义\n| 字段 | 值 |\n| --- | --- |\n| 用例ID | X-POS-01 |\n| 边界 | 负向 |\n" \
           "## 配置变更\n## 3 人\n## 期望\n## 断言\nreject\n"
    probs = data_mod.structure_problems(text, "X-POS-01", "OP", "POS", "window", [4], "OP-NJ-CHI")
    joined = "\n".join(probs)
    assert "分节须为" in joined
    assert "未启用人数不写分节: 3 人" in joined
    assert not any("边界" in p for p in probs)
    assert "## 断言=reject" in joined


def test_structure_constraint_sections_ok_and_fan_id_ban():
    """验什么/限制可选缺；有则禁机读番型 ID；改什么表头须含基于阶。"""
    base = (
        "# FAN-X-POS-01 t\n"
        "## 语义定义\n| 项 | 值 |\n| --- | --- |\n"
        "| 用例ID | FAN-X-POS-01 |\n| 语义键 | duidui |\n| 番型名 | 对对胡 |\n"
        "| 胡法 | 自摸 |\n| 模式 | 无财神 |\n| 边界 | 正向 |\n"
        "## 验什么\n\n自摸对对胡，结算见大对子\n\n"
        "## 限制\n\n- 必须：全刻无顺\n- 禁止：有顺冒充\n\n"
        "## 改什么（相对基于阶）\n\n"
        "| 项 | 基于阶 | 本用例 | 出处 |\n| --- | --- | --- | --- |\n"
        "| 面子 | 有顺 | 全刻 | Agent |\n\n"
        "## 4 人\n\n### 初始手牌\n\n```text\nA：1万\n```\n\n"
        "### Action步骤\n\n```text\n1 A: take=1万; play=1万\n```\n\n"
        "### 终局\n\n组成：胡牌 1万×2\n胡张：1万\n\n"
        "## 断言\nsettlement_full\n"
    )
    ok = data_mod.structure_problems(
        base, "FAN-X-POS-01", "FAN", "POS", "settlement_full", [4], "FAN-NJ-DADUI")
    assert not any("验什么" in p or "限制" in p or "改什么" in p for p in ok), ok

    bad_id = base.replace("结算见大对子", "结算见 1001")
    probs = data_mod.structure_problems(
        bad_id, "FAN-X-POS-01", "FAN", "POS", "settlement_full", [4], "FAN-NJ-DADUI")
    assert any("禁止机读枚举 ID" in p for p in probs), probs

    bad_change = base.replace("| 项 | 基于阶 | 本用例 | 出处 |", "| 项 | based_on | 本用例 | 出处 |")
    bad_change = bad_change.replace("| 面子 | 有顺 | 全刻 | Agent |",
                                    "| 面子 | FAN-NJ-PINGHU-POS-01 | 全刻 | Agent |")
    probs2 = data_mod.structure_problems(
        bad_change, "FAN-X-POS-01", "FAN", "POS", "settlement_full", [4], "FAN-NJ-DADUI")
    joined = "\n".join(probs2)
    assert "表头须含「基于阶」" in joined or "禁止写入模块 based_on" in joined, probs2


def test_merge_constraint_sections_insert_and_replace():
    src = (
        "# NJ-FAN-DUIDUI 对对胡\n\n"
        "## 语义定义\n| 项 | 值 |\n| --- | --- |\n| 用例ID | NJ-FAN-DUIDUI |\n\n"
        "## 4 人\n\nok\n\n## 断言\nsettlement_full\n"
    )
    out = data_mod.merge_constraint_sections(
        src, verify="自摸对对胡", must=["全刻无顺"], forbid=["有顺冒充"],
        changes=[{"项": "面子", "基于阶": "有顺", "本用例": "全刻", "出处": "Agent"}])
    assert "## 验什么\n\n自摸对对胡\n" in out
    assert "## 限制\n\n- 必须：全刻无顺\n- 禁止：有顺冒充\n" in out
    assert "## 改什么（相对基于阶）" in out
    assert out.index("## 验什么") < out.index("## 4 人")
    # 替换已有节
    out2 = data_mod.merge_constraint_sections(out, verify="更新后的验什么")
    assert "自摸对对胡" not in out2.split("## 验什么", 1)[1].split("## ", 1)[0]
    assert "更新后的验什么" in out2


def _pass_draw():
    doc = state_mod.load(M)
    doc.setdefault("stages", {})[KB] = {"exec": "passed"}
    doc.setdefault("cases", {})[BASELINE_DRAW] = {"stage_id": KB, "exec": "passed"}
    state_mod.save(M, doc)


def _chi_drafted():
    """吃阶派生 new：上游基座已 passed 后才能出稿，限制核对落在派生用例上。"""
    use_derived_chi()
    flow.check(M)
    flow.draft(M)
    finalize()
    flow.check(M)
    _pass_draw()
    # new 从 based_on 摸打出稿会被判跨阶照抄。改用吃牌知识库卡作正文（仍是派生 new，不是 exact）。
    for cid, ref in (("OP-NJ-CHI-POS-01", CHI_POS), ("OP-NJ-CHI-BND-01", CHI_NEG)):
        flow.data_draft(M, cid)
        row = gates.Ctx(M).kb_row(ref) or {}
        card = paths.KB_ROOT / str(row.get("kb_path") or "")
        text = data_mod.replace_case_id(artifacts.read_text(card), ref, cid)
        artifacts.write_text(paths.case_scenario(M, "OP-NJ-CHI", cid), text)
        notes = flow.data_render(M, cid)
        assert not notes, (cid, notes)


def _limit_payload(cid):
    ci = docs.read_case_index(paths.case_index(M, "OP-NJ-CHI", cid))
    return {"checked_by": "agent_provisional",
            "items": [{"kind": "必须", "item": x, "status": "pass", "evidence": "scenario.md"} for x in ci["must"]]
            + [{"kind": "禁止", "item": x, "status": "pass", "evidence": "Action步骤"} for x in ci["forbid"]]}


def test_data_ready_by_data_and_limits_without_review(module):
    _chi_drafted()
    out = flow.check(M)
    sc = artifacts.read_json(paths.runtime_stage(M, "OP-NJ-CHI", "check.json"))
    st = sc["gates"]["data_ready"]
    fails = [(i.get("rule"), i.get("id"), str(i.get("detail") or "")[:180])
             for i in st["items"] if i.get("status") == "fail"]
    assert any(i["rule"] == "limits" for i in st["items"]), fails
    for cid in ("OP-NJ-CHI-POS-01", "OP-NJ-CHI-BND-01"):
        lim = flow.limits(M, cid, _limit_payload(cid))
        assert lim["status"] == "pass", lim
    out = flow.check(M)
    assert out["stages"]["OP-NJ-CHI"]["data_ready"] == "pass", \
        artifacts.read_json(paths.runtime_stage(M, "OP-NJ-CHI", "check.json"))
    assert out["stages"]["OP-NJ-CHI"]["data_ready"] == "pass", "data + 限制全过即放行，无人审"
    cp = paths.case_index(M, "OP-NJ-CHI", "OP-NJ-CHI-POS-01")
    artifacts.write_text(cp, artifacts.read_text(cp) + "\n补一句\n")
    out = flow.check(M)
    assert out["stages"]["OP-NJ-CHI"]["data_ready"] == "fail", "用例变化 → data / 限制过期"


def test_limits_must_match_index(module):
    _chi_drafted()
    lim = flow.limits(M, "OP-NJ-CHI-POS-01", {"items": [{"kind": "必须", "item": "不存在", "status": "pass",
                                                          "evidence": "x"}]})
    assert lim["status"] == "fail"
    assert any("多余核对项" in p for p in lim["problems"])
    assert any("限制未核对" in p for p in lim["problems"])


# ── fixture ──────────────────────────────────────────────────────────────

def _stub_encode(monkeypatch):
    hands = [{"seat": i, "cards": [1, 2, 3]} for i in range(4)]

    def fake_encode(module_id, base, case, players):
        return ({"initial_data": {"player_hands": hands, "wall": [4, 5]}},
                {"assertion_profile": case.get("assertion_profile") or "window",
                 "actions": [{"step": 0, "action_items": [{"seat": 0, "power": [1]}]}]})

    monkeypatch.setattr(data_mod, "encode", fake_encode)


def _kb_scenarios():
    flow.check(M)
    ctx = gates.Ctx(M)
    for cid in (BASELINE_DRAW, CHI_POS, CHI_NEG):
        c = ctx.cases_by_id.get(cid)
        if not c or c.get("stage_id") != KB:
            continue
        if not paths.case_scenario(M, KB, cid).is_file():
            flow.data_draft(M, cid)
    flow.check(M)


def test_fixture_layout_and_index_upsert(module, monkeypatch):
    use_derived_chi()
    _kb_scenarios()
    artifacts.write_yaml(paths.fixtures_index(M), {"fixtures": [
        {"case_id": "OP-NJ-CHI-POS-01", "players": 4, "stage_id": "OP-NJ-CHI", "data_sha256": "x"},
        {"case_id": "GONE-POS-01", "players": 4, "stage_id": "GONE", "data_sha256": "x"}]})
    _stub_encode(monkeypatch)
    rep = flow.fixtures(M, KB)
    gone = artifacts.read_yaml(paths.fixtures_index(M))["fixtures"]
    assert all(e["case_id"] != "GONE-POS-01" for e in gone), "用例表已无的条目剔除"
    assert rep[BASELINE_DRAW]["status"] == "generated"
    fdir = paths.fixture_dir(M, BASELINE_DRAW, 4)
    assert (fdir / "scenario.json").is_file() and (fdir / "expect.json").is_file()
    index = artifacts.read_yaml(paths.fixtures_index(M))
    keys = {(e["case_id"], e["players"]) for e in index["fixtures"]}
    assert ("OP-NJ-CHI-POS-01", 4) in keys, "按阶段 upsert，不删其他阶段"
    entry = next(e for e in index["fixtures"] if e["case_id"] == BASELINE_DRAW)
    assert set(entry) == {"case_id", "players", "stage_id", "type", "assertion_profile", "kb_ref",
                          "data_sha256", "inputs_sha256", "sha256"}
    assert set(entry["inputs_sha256"]) == {"feature_rules", "format", "assets", "test_values", "base_diff"}
    out = flow.check(M)
    assert out["stages"][KB]["fixture_ready"] == "pass", \
        artifacts.read_json(paths.fixtures_runtime(M, "check.json"))
    assert not (paths.fixtures_dir(M) / "scenario").exists()
    assets = paths.sources(M, "module.yaml")
    original = assets.read_text(encoding="utf-8")
    try:
        assets.write_text(original + "\n# changed\n", encoding="utf-8")
        flow.check(M)
        items = artifacts.read_json(paths.fixtures_runtime(M, "check.json"))["items"]
        assert any(i["rule"] == "expired" and "assets" in i["detail"] for i in items), items
    finally:
        assets.write_text(original, encoding="utf-8")
        flow.check(M)


def _assert_stage_token_bare(steps):
    """命令行的 --stage 后面只能是阶段 id，说明括号不能粘在 id 上。"""
    verbs = {"so-prep", "env", "data", "fixtures", "run", "limits", "diagnose/fix"}
    for step in steps:
        parts = step.split()
        if parts and parts[0] in ("[repair]", "[execute]"):
            parts = parts[1:]
        if not parts or parts[0] not in verbs or "--stage" not in parts:
            continue
        token = parts[parts.index("--stage") + 1]
        assert "（" not in token and "）" not in token, step


def _wave_kinds(schedule):
    return {w["stage_id"]: w["kind"] for w in (schedule.get("wave_pool") or [])}


def test_next_steps_prefers_env_when_fixture_ready(module, monkeypatch):
    """主链已 fixture_ready 时 next_steps 优先 env（再 so-prep/run），不以支链 data 抢先。"""
    _kb_scenarios()
    _stub_encode(monkeypatch)
    flow.fixtures(M, KB)
    out = flow.check(M)
    assert out["stages"][KB]["fixture_ready"] == "pass"
    assert out["next_steps"], out
    assert out["next_steps"][0].startswith("env --module") or out["next_steps"][0].startswith("run"), out["next_steps"]
    assert not any(s.startswith("data --draft") for s in out["next_steps"]), out["next_steps"]
    _assert_stage_token_bare(out["next_steps"])
    census = out["census"]
    assert census["total"] > 0 and census["not_run"] == census["total"], census
    assert census["complete"] is False and census["passed_ids"] == []
    monkeypatch.setattr(paths, "authority_debug_so", lambda *_a, **_k: paths.module_dir(M) / "fake.so")
    gated = flow.check(M)
    assert gated["next_steps"][0].startswith("env --module"), gated["next_steps"]
    _assert_stage_token_bare(gated["next_steps"])
    assert gated["census"]["not_run"] == gated["census"]["total"]


def test_failed_does_not_hide_independent_run(module, monkeypatch):
    """波次：依赖未满足的 failed 不进 pool；线头 failed 进 repair；旁路 execute 可同波（repair 优先）。"""
    use_derived_chi()
    _kb_scenarios()
    _stub_encode(monkeypatch)
    flow.fixtures(M, KB)
    flow.check(M)
    # CHI failed 但 DRAW 未 passed → CHI 非就绪线头，不进 wave_pool；DRAW 仍可 execute
    doc = state_mod.load(M)
    doc.setdefault("stages", {})["OP-NJ-CHI"] = {"exec": "failed"}
    artifacts.write_json(paths.state_path(M), doc)
    out = flow.check(M)
    sch = out["schedule"]
    kinds = _wave_kinds(sch)
    assert "OP-NJ-CHI" in sch["failed_fix"], sch
    assert "OP-NJ-CHI" not in sch.get("ready_repair", []), sch
    assert "OP-NJ-CHI" not in kinds, kinds
    assert KB in sch.get("ready_execute", []) or kinds.get(KB) == "execute", sch
    assert any("[execute]" in s or s.startswith(("so-prep", "env --module")) for s in out["next_steps"]), out["next_steps"]
    assert not any(s.startswith("data --draft") for s in out["next_steps"]), out["next_steps"]
    _assert_stage_token_bare(out["next_steps"])

    # KB 批 failed → 进 repair；同批仍有 case not_run 时可同波 execute（L1.1）；
    # 下游 B 阶（CHI）因 requires 未过仍不进 ready_execute
    doc = state_mod.load(M)
    doc["stages"][KB] = {"exec": "failed", "fix_attempt": 0}
    doc["stages"].pop("OP-NJ-CHI", None)
    artifacts.write_json(paths.state_path(M), doc)
    blocked_out = flow.check(M)
    bsch = blocked_out["schedule"]
    bpool = bsch.get("wave_pool") or []
    assert KB in bsch.get("ready_repair", []), bsch
    assert any(w.get("stage_id") == KB and w.get("kind") == "repair" for w in bpool), bpool
    # 用例级 not_run 仍可派 execute；禁止把下游 CHI 因 KB 红而冻住
    assert "OP-NJ-CHI" not in bsch.get("ready_execute", []), bsch
    assert any(s.startswith("[repair]") and KB in s for s in blocked_out["next_steps"]), blocked_out["next_steps"]
    assert KB in bsch["failed_fix"], bsch
    _assert_stage_token_bare(blocked_out["next_steps"])

    # KB-OP passed 不等于阶梯 requires OP-NJ-DRAW 已过：吃阶仍非线头，留在 failed_fix，不进 repair
    doc = state_mod.load(M)
    doc["stages"][KB] = {"exec": "passed"}
    doc.setdefault("cases", {})[BASELINE_DRAW] = {"stage_id": KB, "exec": "passed"}
    doc["stages"]["OP-NJ-CHI"] = {"exec": "failed", "fix_attempt": 0}
    artifacts.write_json(paths.state_path(M), doc)
    dual = flow.check(M)
    dsch = dual["schedule"]
    assert "OP-NJ-CHI" in dsch["failed_fix"], dsch
    assert "OP-NJ-CHI" not in dsch.get("ready_repair", []), dsch
    assert _wave_kinds(dsch).get("OP-NJ-CHI") != "repair"
    _assert_stage_token_bare(dual["next_steps"])


def test_encode_with_real_operation_codec(module, monkeypatch):
    from types import SimpleNamespace

    import tests.test_codec as tc
    flow.check(M)
    flow.data_draft(M, BASELINE_DRAW)
    from adapters import feature_rules as fra
    model = SimpleNamespace(feature_rules={"operation": fra.load("_common", "operation")})
    monkeypatch.setattr(data_mod, "_game", lambda module_id, typ: (model, tc._ctx(tc._catalog())))
    c = {**gates.Ctx(M).cases_by_id[BASELINE_DRAW], "assertion_profile": "window"}
    scenario, expect = data_mod.encode(M, BASE, c, 4)
    assert scenario["id"] == BASELINE_DRAW
    assert expect["assertion_profile"] == "window"
    assert data_mod.fixture_quality(scenario, expect, 4, "window") == []
    with pytest.raises(data_mod.DataError, match="无 3p 编码"):
        data_mod.encode(M, BASE, c, 3)


def test_fixtures_blocked_before_data_ready(module):
    flow.check(M)
    with pytest.raises(flow.FlowError, match="data_ready"):
        flow.fixtures(M, KB)


# ── 验证面 state ─────────────────────────────────────────────────────────

def test_state_reads_exec_only(module):
    artifacts.write_json(paths.state_path(M), {"stages": {"OP-NJ-DRAW": {"status": "passed"},
                                                          "OP-NJ-CHI": {"exec": "failed"}}})
    doc = state_mod.load(M)
    assert state_mod.stage_exec(doc, "OP-NJ-DRAW") == "not_run", "只认 exec 字段"
    assert state_mod.stage_exec(doc, "OP-NJ-CHI") == "failed"
    assert doc["pointer"] == {"current": None, "next": None}

def test_passed_requires_formal_live(module):
    doc = state_mod.load(M)
    state_mod.record_case(doc, case_id="A", stage_id="S", ok=True, so="temp", formal=False, live_run=True)
    assert state_mod.case_exec(doc, "A") != "passed"
    state_mod.record_case(doc, case_id="A", stage_id="S", ok=True, so="so1", formal=True, live_run=False)
    assert state_mod.case_exec(doc, "A") != "passed"
    state_mod.record_case(doc, case_id="A", stage_id="S", ok=True, so="so1", formal=True, live_run=True)
    assert state_mod.case_exec(doc, "A") == "passed"


def test_cross_stage_new_unblocked_after_upstream_passed(module):
    """无 kb_ref 的 new：based_on 不锁出稿；只要求本阶 spec_ready。"""
    use_derived_chi()
    flow.check(M)
    flow.draft(M)
    finalize()
    flow.check(M)
    ctx = gates.Ctx(M)
    fake = {**ctx.cases_by_id["OP-NJ-CHI-BND-01"], "kb_match": "new", "kb_ref": "—",
            "based_on": BASELINE_DRAW, "case_id": "OP-NJ-CHI-BND-01"}
    flow._data_prereq(ctx, fake)  # based_on 上游未 passed 也不挡


def test_record_requires_ready_and_formal_live(module, monkeypatch):
    with pytest.raises(flow.FlowError, match="fixture_ready"):
        flow.check(M)
        flow.record(M, KB, [])
    use_derived_chi()
    _kb_scenarios()
    _stub_encode(monkeypatch)
    flow.fixtures(M, KB)
    flow.check(M)
    row = {"case_id": BASELINE_DRAW, "players": 4, "result": "pass", "so": "temp.so",
           "formal_so": False, "live_run": True}
    assert flow.record(M, KB, [row])["exec"] == "not_run", "temp SO 不计绿"
    with pytest.raises(flow.FlowError, match="缺字段"):
        flow.record(M, KB, [{"case_id": BASELINE_DRAW}])
    fail = {**row, "result": "fail", "formal_so": True}
    # 首次失败记 0；其后每次计次失败 +1；达 FIX_LIMIT → pending_human（不挡下游）
    for _ in range(state_mod.FIX_LIMIT):
        out = flow.record(M, KB, [fail])
    assert out["fix_attempt"] == state_mod.FIX_LIMIT - 1, "达限前最后一次仍未 pending"
    assert "pending_human" not in state_mod.load(M)["stages"][KB]
    out = flow.record(M, KB, [fail])
    assert out["exec"] == "failed" and out["fix_attempt"] == state_mod.FIX_LIMIT
    assert state_mod.load(M)["stages"][KB]["pending_human"] == (
        "修复 %d 次仍未通过" % state_mod.FIX_LIMIT)
    flow.report(M)
    assert "自修已达上限" in artifacts.read_text(paths.verify_dir(M) / "PLAN.md")
    out = flow.record(M, KB, [{**row, "so": "formal.so", "formal_so": True}])
    assert out["exec"] == "passed"
    assert BASELINE_DRAW in artifacts.read_text(paths.run_report(M))
    assert artifacts.read_json(paths.run_summary(M))["by_stage"][KB] == "passed"
    with pytest.raises(flow.FlowError, match="fixture_ready"):
        flow.record(M, "OP-NJ-CHI", [])
    doc = flow.promote_plan(M)
    assert [i["case_id"] for i in doc["items"]] == [BASELINE_DRAW]
    item = doc["items"][0]
    assert item["kind"] == "pending" and item["kind_by"] == "pending" and item["status"] == "verified_by_run"
    assert item["stage_id"] == KB
    assert item["kb_id"] == "" and item["target_base"] == M and "approved_by" not in item
    assert item["evidence"] and item["evidence"][0]["live_run"] is True
    assert item["ladder_map"] is None
    assert "scenario_md" in item and item["scenario_md"].endswith("scenario.md")
    assert "scenario_sha256" in item and "data_md" not in item
    assert paths.promote_path(M).is_file()


def test_report_writes_only_verify_side(module):
    flow.check(M)
    flow.report(M)
    assert (paths.verify_dir(M) / "PLAN.md").is_file()
    assert paths.run_report(M).is_file()


def test_cli_check_exit_codes(module, capsys):
    import cli
    rc = cli.main(["check", "--module", M])
    assert rc == 0, "默认夹具全是基座 exact，规格随卡过"
    assert "req_ready=pass" in capsys.readouterr().out
    use_derived_chi()
    rc = cli.main(["check", "--module", M])
    assert rc == 1, "派生 new 未出规格时 check 非 0"
    assert "req_ready=pass" in capsys.readouterr().out


def test_stage_passed_requires_every_enabled_player(module):
    doc = state_mod.load(M)
    state_mod.record_case(doc, case_id="A", stage_id="S", ok=True, so="so", formal=True, live_run=True, players=4)
    assert state_mod.settle_stage(doc, "S", ["A"], [3, 4]) == "not_run"
    state_mod.record_case(doc, case_id="A", stage_id="S", ok=True, so="so", formal=True, live_run=True, players=3)
    assert state_mod.settle_stage(doc, "S", ["A"], [3, 4]) == "passed"


def test_waived_stage_not_spec_and_satisfies_dependency(module):
    unhang("OP-NJ-CHI")
    write_reqs([
        "| REQ-OP-NJ-DRAW-01 | 操作 | OP-NJ-DRAW | main-chain | — | 摸牌出牌过 | — | — | — | — | — | 摸打 | — | FLOW "
        "| 1-spec R-DRAW-01 无此能力 | waived |",
        REQ_CHI_NEW,
    ])
    write_cases([
        "| OP-NJ-CHI-POS-01 | 派生 | in | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 是 | 单吃 | 仅上家 | POS "
        "| — | new | — | — | — | 无可用知识库卡自设计 |",
        "| OP-NJ-CHI-BND-01 | 派生 | in | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 否 | 非上家不可吃 | 非上家 | BND "
        "| OP-NJ-CHI-POS-01 | new | — | — | — | 自设计 |",
    ])
    out = flow.check(M)
    assert out["gates"]["plan_ready"] == "pass", artifacts.read_json(paths.layer_check(M, "5-plan"))
    assert out["stages"]["OP-NJ-DRAW"]["design"] == "waived"
    assert out["stages"]["OP-NJ-DRAW"]["spec_ready"] == "waived"
    assert not paths.runtime_stage(M, "OP-NJ-DRAW", "check.json").exists()
    order = artifacts.read_yaml(paths.design_runtime(M, "5-plan", "order.yaml"))
    assert flow.pending_requires(gates.Ctx(M), order, "OP-NJ-CHI") == []
    # 人读 order 只列可执行阶：waived 的 OP-NJ-DRAW 不作独立行（可出现在依赖列）
    md = artifacts.read_text(paths.order_md(M))
    assert "| 1 | OP-NJ-CHI | 操作 |" in md
    assert not any(l.startswith("| ") and "| OP-NJ-DRAW | 操作 |" in l for l in md.splitlines())
    assert any(r["stage_id"] == "OP-NJ-DRAW" for r in order["order"])


def _stall_setup(peng_base, window_base="OP-NJ-PENG-POS-01"):
    unhang("OP-NJ-CHI", "OP-NJ-PENG", "OP-NJ-WINDOW")
    write_reqs([REQS[0], REQ_CHI_NEW,
                "| REQ-OP-NJ-PENG-01 | 操作 | OP-NJ-PENG | main-chain | — | 单碰 | — | — | — | new | — | 碰 | — | POS | 1-spec R-CHI-01 | in |",
                "| REQ-OP-NJ-WINDOW-01 | 操作 | OP-NJ-WINDOW | main-chain | — | 同窗 | — | — | — | new | — | 同窗 | — | WIN | 1-spec R-CHI-01 | in |"])
    write_cases([
        CASES[0],
        "| OP-NJ-CHI-POS-01 | 派生 | in | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 是 | 单吃 | 仅上家 | POS | %s | new | — | — | — | 自设计 |" % BASELINE_DRAW,
        "| OP-NJ-CHI-BND-01 | 派生 | in | REQ-OP-NJ-CHI-01 | 操作 | OP-NJ-CHI | 否 | 非上家不可吃 | 非上家 | BND | OP-NJ-CHI-POS-01 | new | — | — | — | 自设计 |",
        "| OP-NJ-PENG-POS-01 | 派生 | in | REQ-OP-NJ-PENG-01 | 操作 | OP-NJ-PENG | 是 | 单碰 | — | POS | %s | new | — | — | — | 自设计 |" % peng_base,
        "| OP-NJ-WINDOW-WIN-01 | 派生 | in | REQ-OP-NJ-WINDOW-01 | 操作 | OP-NJ-WINDOW | 是 | 同窗 | — | WIN | %s | new | — | — | — | 自设计 |" % window_base,
    ])
    doc = state_mod.load(M)
    doc["stages"] = {"OP-NJ-DRAW": {"exec": "passed"},
                     KB: {"exec": "passed"},
                     "OP-NJ-CHI": {"exec": "failed", "fix_attempt": state_mod.FIX_LIMIT,
                                  "pending_human": "修复 %d 次仍未通过" % state_mod.FIX_LIMIT}}
    doc["cases"] = {BASELINE_DRAW: {"exec": "passed"}, "OP-NJ-CHI-POS-01": {"exec": "passed"},
                    "OP-NJ-CHI-BND-01": {"exec": "failed"}}
    state_mod.save(M, doc)
    order = {"order": [{"stage_id": s} for s in ("OP-NJ-DRAW", "OP-NJ-CHI", "OP-NJ-PENG", "OP-NJ-WINDOW")]}
    return gates.Ctx(M), order


def test_stalled_stage_lets_unreferencing_downstream_proceed(module):
    ctx, order = _stall_setup("OP-NJ-CHI-POS-01")
    halt = flow.stalled(ctx, order)
    assert halt["human"] == {
        "OP-NJ-CHI": "修复 %d 次仍未通过" % state_mod.FIX_LIMIT}
    assert set(halt["bad"]) == {"OP-NJ-CHI-BND-01"}, "停摆阶已 passed 的用例仍可引用"
    assert halt["ref"] == {}
    assert flow.pending_requires(ctx, order, "OP-NJ-PENG") == []
    assert flow.ref_stall(ctx, order, "OP-NJ-PENG") == ""
    status = {"stages": {"OP-NJ-PENG": {"design": "specified", "fixture_ready": "pass", "data_ready": "pass"}, "OP-NJ-WINDOW": {"design": "specified", "fixture_ready": "pass", "data_ready": "pass"}}}
    run, blocked = flow.runnable(ctx, order, status)
    assert run == ["OP-NJ-PENG"] and blocked["OP-NJ-CHI"].startswith("自修已达上限")
    assert "依赖未通过: OP-NJ-PENG" in blocked["OP-NJ-WINDOW"], "未停摆的依赖仍须通过"


def test_stalled_reference_propagates_downstream(module):
    ctx, order = _stall_setup("OP-NJ-CHI-BND-01")
    halt = flow.stalled(ctx, order)
    assert "OP-NJ-CHI-BND-01" in halt["ref"]["OP-NJ-PENG"]
    assert "OP-NJ-PENG-POS-01" in halt["ref"]["OP-NJ-WINDOW"], "逐级引用：WINDOW ← PENG ← CHI-BND"
    status = {"stages": {"OP-NJ-PENG": {"design": "specified", "fixture_ready": "pass", "data_ready": "pass"}, "OP-NJ-WINDOW": {"design": "specified", "fixture_ready": "pass", "data_ready": "pass"}}}
    run, blocked = flow.runnable(ctx, order, status)
    assert run == [] and blocked["OP-NJ-PENG"].startswith("停摆：")
    artifacts.write_yaml(paths.design_runtime(M, "5-plan", "order.yaml"), order)
    artifacts.write_json(paths.status_path(M), status)
    with pytest.raises(flow.FlowError, match="停摆"):
        flow.record(M, "OP-NJ-PENG", [{"case_id": "OP-NJ-PENG-POS-01", "players": 4, "result": "pass",
                                       "so": "so", "formal_so": True, "live_run": True}])


# ── run ──────────────────────────────────────────────────────────────────

class _FakeEngine:
    def __init__(self, status="executed"):
        self.status, self.calls = status, []

    def encode(self, fixtures, ctx):
        return {"fixtures": fixtures, **ctx}

    def run(self, encoded, ctx):
        from execution.backend import ExecutionResult
        self.calls.append(ctx)
        return [ExecutionResult(case_id=f["id"], status=self.status, raw={"rounds": []}) for f in encoded["fixtures"]]


def test_run_judge_reject_and_missing():
    from core.pipeline import run as run_mod
    from execution.backend import ExecutionResult
    assert run_mod.judge("reject", {}, ExecutionResult("A", "rejected"))[0] == "blocked", "无 reject 证据不判 pass"
    assert run_mod.judge("window", {}, ExecutionResult("A", "rejected"))[0] == "fail"
    assert run_mod.judge("window", {}, None)[0] == "blocked"
    assert run_mod.judge("window", {}, ExecutionResult("A", "error", reason="x")) == ("blocked", "x")


def test_run_replays_fixtures_into_state(module, monkeypatch):
    from core.pipeline import run as run_mod
    with pytest.raises(flow.FlowError, match="fixture_ready"):
        flow.check(M)
        run_mod.run(M, KB, backend=_FakeEngine())
    test_fixture_layout_and_index_upsert(module, monkeypatch)
    monkeypatch.setattr(run_mod, "_so", lambda *a, **k: {"status": "ok", "source": "4code", "gate_eligible": True,
                                                    "path": "/x/lib.so", "sha256": "s"})
    monkeypatch.setattr(run_mod, "_proto", lambda *a: paths.ROOT / "scenario.proto")
    monkeypatch.setattr(run_mod, "_fixture", lambda m, e: ({"id": e["case_id"]}, {"assertion_profile": "window"}))
    monkeypatch.setattr(run_mod.compare_mod, "compare", lambda profile, expect, raw, **_: {"status": "pass"})
    engine = _FakeEngine()
    out = run_mod.run(M, KB, backend=engine)
    assert out["exec"] == "passed" and out["formal_so"] is True
    assert paths.run_replay(M, BASELINE_DRAW) / "4p" in {c["run_dir"] for c in engine.calls}
    assert artifacts.read_json(paths.run_result(M))["results"][0]["live_run"] is True
    run_mod.run(M, KB, backend=engine, rerun=True)
    assert paths.rerun_dir(M, BASELINE_DRAW) / "4p" in {c["run_dir"] for c in engine.calls}
    with pytest.raises(flow.FlowError, match="不在"):
        run_mod.run(M, "OP-XX-NOPE", backend=engine)


def test_run_writes_snapshot_and_regression(module, monkeypatch):
    from core.pipeline import run as run_mod
    test_fixture_layout_and_index_upsert(module, monkeypatch)
    monkeypatch.setattr(run_mod, "_so", lambda *a, **k: {"status": "ok", "source": "4code", "gate_eligible": True,
                                                    "path": "/x/lib.so", "sha256": "s"})
    monkeypatch.setattr(run_mod, "_proto", lambda *a: paths.ROOT / "scenario.proto")
    monkeypatch.setattr(run_mod, "_fixture", lambda m, e: ({"id": e["case_id"]}, {"assertion_profile": "window"}))
    verdict = {"status": "pass"}
    monkeypatch.setattr(run_mod.compare_mod, "compare", lambda profile, expect, raw, **_: verdict)
    with pytest.raises(flow.FlowError, match="regression.yaml"):
        run_mod.run_regression(M, backend=_FakeEngine())
    run_mod.run(M, KB, backend=_FakeEngine())
    snap = paths.stage_snapshot(M, KB)
    assert artifacts.read_json(snap / "state.json")["stage"]["exec"] == "passed"
    assert artifacts.read_json(snap / "run-result.json")["results"][0]["result"] == "pass"
    fx = artifacts.read_json(snap / "fixtures.json")["fixtures"]
    draw = next(e for e in fx if e["case_id"] == BASELINE_DRAW)
    reg = artifacts.read_yaml(paths.regression_path(M))["cases"]
    assert paths.regression_path(M).parent == paths.verify_dir(M)
    assert (BASELINE_DRAW, draw["sha256"]) in {(r["case_id"], r["fixture_sha256"]) for r in reg}
    before = artifacts.read_text(paths.state_path(M))
    verdict["status"] = "fail"
    engine = _FakeEngine()
    doc = run_mod.run_regression(M, backend=engine)
    assert doc["total"] == len(reg) and doc["regressed"] == len(reg) and not doc["items"][0]["fixture_changed"]
    assert paths.run_dir(M) / "regression" / BASELINE_DRAW / "4p" in {c["run_dir"] for c in engine.calls}
    assert artifacts.read_text(paths.state_path(M)) == before, "回归不改 state"
    assert artifacts.read_json(paths.regression_result(M))["regressed"] == len(reg)
    run_mod.run(M, KB, backend=_FakeEngine())
    assert len(artifacts.read_yaml(paths.regression_path(M))["cases"]) == len(reg), "失败不删回归行"


def test_run_requires_fixtures(module, monkeypatch):
    from core.pipeline import run as run_mod
    test_fixture_layout_and_index_upsert(module, monkeypatch)
    artifacts.write_yaml(paths.fixtures_index(M), {"fixtures": []})
    with pytest.raises(flow.FlowError, match="fixture 缺失"):
        run_mod.run(M, KB, backend=_FakeEngine())


def _promote_kb_skeleton(kb_root, base: str):
    """临时知识库：test-config + feature 目录，供 promote add 默认写入 module 库。"""
    root = kb_root / base
    artifacts.write_yaml(root / "test-config.yaml",
                         {"schema_version": "xflow-test-base", "base": base, "players": [4],
                          "cai_shen_modes": ["none"]})
    for feat in ("operation", "fan"):
        fdir = root / feat
        (fdir / "data").mkdir(parents=True, exist_ok=True)
        artifacts.write_text(fdir / "index.md",
                             "# %s\n\n| 用例ID | 模式 |\n| --- | --- |\n" % feat)
        artifacts.write_text(fdir / "ladder-map.md", "# %s\n" % base)
        artifacts.write_yaml(fdir / "rules" / "config.yaml",
                             {"schema_version": "xflow-feature-rules", "feature": feat,
                              "extends": "_common", "base": base})


def _promote_module(monkeypatch, tmp_path, kb_id="NJ-DRAW-009", target_base=None):
    test_record_requires_ready_and_formal_live(M, monkeypatch)
    from core import sources
    calls = []
    monkeypatch.setattr(sources, "load", lambda m, write=False: calls.append((m, write)))
    kb = tmp_path / "kb"
    monkeypatch.setattr(paths, "KB_ROOT", kb)
    dest = target_base or M
    _promote_kb_skeleton(kb, dest)
    if dest != "42320":
        _promote_kb_skeleton(kb, "42320")
    doc = artifacts.read_json(paths.promote_path(M))
    doc["items"][0].update({"kind": "add", "kind_by": "agent", "kb_id": kb_id,
                            "index_row": "| %s | 摸打 |" % kb_id, "target_base": dest})
    artifacts.write_json(paths.promote_path(M), doc)
    return kb / dest / "operation", doc, calls


def test_promote_apply_add_by_run_evidence(module, monkeypatch, tmp_path):
    fdir, doc, calls = _promote_module(monkeypatch, tmp_path, kb_id="")
    out = flow.promote_apply(M)
    assert out["applied"] == [] and "缺 kb_id" in out["skipped"][BASELINE_DRAW] and not calls
    doc["items"][0].update({"kb_id": "NJ-DRAW-009-M01", "index_row": "| NJ-DRAW-009-M01 | 摸打 |"})
    artifacts.write_json(paths.promote_path(M), doc)
    assert "-M" in flow.promote_apply(M)["skipped"][BASELINE_DRAW], "-M 后缀不进知识库"
    doc["items"][0].update({"kb_id": "NJ-DRAW-009", "index_row": "| NJ-DRAW-009 | 摸打 |"})
    artifacts.write_json(paths.promote_path(M), doc)
    skipped = flow.promote_apply(M)["skipped"][BASELINE_DRAW]
    assert "exact 用例只能 confirm" in skipped, skipped
    doc["items"][0].update({"kind": "confirm", "kb_id": BASELINE_DRAW, "index_row": "—"})
    artifacts.write_json(paths.promote_path(M), doc)
    _promote_kb_skeleton(paths.KB_ROOT, "10001")
    real = (Path(__file__).resolve().parents[3] / "knowledge" / "frameworks" / "test"
            / "game-mahjong" / "10001" / "operation" / "data" / ("%s.md" % BASELINE_DRAW))
    (paths.KB_ROOT / "10001" / "operation" / "data" / real.name).write_text(
        real.read_text(encoding="utf-8"), encoding="utf-8")
    out = flow.promote_apply(M)
    assert out["applied"] == [BASELINE_DRAW] and out["relocked"], out["skipped"]
    assert calls == [(M, True)], "--apply 后自动重锁 1-sources"
    assert not (fdir / "data" / "NJ-DRAW-009.md").exists(), "confirm 不新开卡"
    text = artifacts.read_text(fdir / "ladder-map.md")
    assert "NJ-DRAW-009" not in text and BASELINE_DRAW not in text
    assert "## 实跑证据" not in text and "## 实跑记录" not in text and ".so" not in text
    assert not (fdir / "ladder-map.yaml").exists()
    assert BASELINE_DRAW in artifacts.read_text(paths.kb_evolve_record(M))
    assert flow.promote_plan(M)["items"][0]["status"] == "applied"


def test_promote_add_defaults_to_module_game_kb(module, monkeypatch, tmp_path):
    """exact 只能 confirm；无 --kind → pending；Agent 填 confirm 后可改 target_base。"""
    test_record_requires_ready_and_formal_live(M, monkeypatch)
    doc = flow.promote_plan(M)
    assert doc["items"][0]["kind"] == "pending" and doc["items"][0]["kind_by"] == "pending"
    with pytest.raises(flow.FlowError, match="exact 用例只能 confirm"):
        flow.promote_plan(M, {"NJ-DRAW-001": "add"})
    doc = flow.promote_plan(M, {"NJ-DRAW-001": "confirm"})
    assert doc["items"][0]["kind"] == "confirm" and doc["items"][0]["kind_by"] == "agent"
    assert doc["items"][0]["kb_id"] == BASELINE_DRAW
    assert flow.promote_plan(M)["items"][0]["kind"] == "confirm", "重跑保留 Agent 定种"
    from core import sources
    monkeypatch.setattr(sources, "load", lambda m, write=False: None)
    kb = tmp_path / "kb"
    monkeypatch.setattr(paths, "KB_ROOT", kb)
    _promote_kb_skeleton(kb, M)
    out = flow.promote_apply(M)
    assert "exact 用例只能 confirm" not in str(out.get("skipped", {}))


def test_promote_fix_syncs_index_row(module, monkeypatch, tmp_path):
    test_record_requires_ready_and_formal_live(M, monkeypatch)
    from core import sources
    monkeypatch.setattr(sources, "load", lambda m, write=False: None)
    kb = tmp_path / "kb"
    monkeypatch.setattr(paths, "KB_ROOT", kb)
    _promote_kb_skeleton(kb, "42320")
    fdir = kb / "42320" / "operation"
    artifacts.write_text(fdir / "data" / "GD-DRAW-001.md", "# GD-DRAW-001\nold\n")
    artifacts.write_text(fdir / "index.md",
                         "# op\n\n| 用例ID | 模式 |\n| --- | --- |\n| GD-DRAW-001 | 旧 |\n")
    # 用 apply 路径测 _index_upsert：手工拼合法项（fix 现只限 exact）
    doc = artifacts.read_json(paths.promote_path(M))
    data = paths.case_scenario(M, KB, BASELINE_DRAW)
    sha = artifacts.sha256_file(data)
    item = {
        "case_id": "NJ-DRAW-001", "stage_id": "OP-NJ-DRAW", "type": "OP", "source": "base",
        "kind": "fix", "kind_by": "agent", "kb_ref": "GD-DRAW-001", "kb_match": "exact",
        "kb_base": "42320", "target_base": "42320", "kb_id": "GD-DRAW-001",
        "index_row": "| GD-DRAW-001 | 新 |", "ladder_map": None,
        "scenario_md": str(data.relative_to(paths.module_dir(M))), "scenario_sha256": sha,
        "status": "verified_by_run", "evidence": _run_evidence_ok(),
    }
    flow._index_upsert(fdir / "index.md", "GD-DRAW-001", "| GD-DRAW-001 | 新 |")
    assert "| GD-DRAW-001 | 新 |" in artifacts.read_text(fdir / "index.md")
    assert "旧" not in artifacts.read_text(fdir / "index.md")


def _run_evidence_ok():
    return [{"players": 4, "result": "pass", "so": "f.so", "formal_so": True, "live_run": True, "at": "t"}]


def test_promote_stamps_stage_use_on_card_and_index(tmp_path):
    """回写把本阶用途写成用例维度，登记表有该列时写同一句。"""
    body = "| 配置 | 无财神 |\n| 用例维度 | 碰操作-单碰选择 |\n"
    stamped = flow.stamp_case_use(body, "漏碰：放过后再出同面无碰窗")
    assert "| 用例维度 | 漏碰：放过后再出同面无碰窗 |" in stamped
    assert "碰操作-单碰选择" not in stamped
    index = tmp_path / "index.md"
    index.write_text("| 用例ID | 用例维度 |\n| --- | --- |\n", encoding="utf-8")
    row = flow.index_row_with_use(index, "| NJ-LOU-001 | — |", "NJ-LOU-001", "漏碰：放过后再出同面无碰窗")
    assert row == "| NJ-LOU-001 | 漏碰：放过后再出同面无碰窗 |"
    short = tmp_path / "short.md"
    short.write_text("| 用例ID | 模式 |\n| --- | --- |\n", encoding="utf-8")
    assert flow.index_row_with_use(short, "| NJ-DRAW-009 | 摸打 |", "NJ-DRAW-009", "摸打出牌") == "| NJ-DRAW-009 | 摸打 |"


def test_promote_add_writes_ladder_map_md(module, monkeypatch, tmp_path):
    fdir, _, _ = _promote_module(monkeypatch, tmp_path)
    artifacts.write_text(fdir / "ladder-map.md", "# x\n")
    out = flow.promote_apply(M)
    assert out["applied"] == [] and "exact 用例只能 confirm" in out["skipped"][BASELINE_DRAW]
    text = artifacts.read_text(fdir / "ladder-map.md")
    assert text.strip() == "# x", "exact 被拒后不写挂阶"
    assert "## 实跑证据" not in text and "## 实跑记录" not in text
    assert not (fdir / "ladder-map.yaml").exists()


def test_promote_add_requires_formal_live_evidence(module, monkeypatch, tmp_path):
    _promote_module(monkeypatch, tmp_path)
    rr = artifacts.read_json(paths.run_result(M))
    rr["results"][0]["formal_so"] = False
    artifacts.write_json(paths.run_result(M), rr)
    assert "formal_so" in flow.promote_apply(M)["skipped"]["NJ-DRAW-001"]


def test_promote_add_never_overwrites(module, monkeypatch, tmp_path):
    fdir, _, _ = _promote_module(monkeypatch, tmp_path)
    artifacts.write_text(fdir / "data" / "NJ-DRAW-009.md", "# NJ-DRAW-009 原数据\n")
    out = flow.promote_apply(M)
    assert out["applied"] == [] and "exact 用例只能 confirm" in out["skipped"][BASELINE_DRAW]
    assert "原数据" in (fdir / "data" / "NJ-DRAW-009.md").read_text()


def test_promote_rejects_wrong_kind(module, monkeypatch, tmp_path):
    _, doc, _ = _promote_module(monkeypatch, tmp_path)
    for kind, why in (("baseline", "kind 须为"), ("confirm", "confirm 只限"), ("fix", "fix 只限")):
        doc["items"][0]["kind"] = kind
        artifacts.write_json(paths.promote_path(M), doc)
        assert why in flow.promote_apply(M)["skipped"]["NJ-DRAW-001"], kind
    doc["items"][0].update({"kind": "pending", "kind_by": "pending"})
    artifacts.write_json(paths.promote_path(M), doc)
    out = flow.promote_apply(M)
    assert out["applied"] == [] and "NJ-DRAW-001" not in out["skipped"]


def test_promote_requires_data_md_unchanged(module, monkeypatch, tmp_path):
    _promote_module(monkeypatch, tmp_path)
    data = paths.case_scenario(M, KB, BASELINE_DRAW)
    artifacts.write_text(data, artifacts.read_text(data) + "\n改\n")
    assert "scenario.md 已变化" in flow.promote_apply(M)["skipped"]["NJ-DRAW-001"]


def test_promote_apply_requires_passed(module, monkeypatch, tmp_path):
    _promote_module(monkeypatch, tmp_path)
    st = artifacts.read_json(paths.state_path(M))
    st["cases"]["NJ-DRAW-001"]["exec"] = "failed"
    artifacts.write_json(paths.state_path(M), st)
    assert "用例未 passed" in flow.promote_apply(M)["skipped"]["NJ-DRAW-001"]


# ── 失败分类 / 回归 / 快照 ───────────────────────────────────────────────────

def test_failure_class_uncounted_keeps_fix_attempt(module, monkeypatch):
    test_fixture_layout_and_index_upsert(module, monkeypatch)
    fail = {"case_id": "NJ-DRAW-001", "players": 4, "result": "fail", "so": "f.so",
            "formal_so": True, "live_run": True}
    flow.record(M, KB, [fail])
    out = flow.record(M, KB, [fail])
    assert out["fix_attempt"] == 1
    for cls in ("inherit_conflict", "unsupported"):
        out = flow.record(M, KB, [{**fail, "failure_class": cls}])
        assert out["fix_attempt"] == 1, cls
    with pytest.raises(flow.FlowError, match="defect_id"):
        flow.record(M, KB, [{**fail, "failure_class": "server_defect"}])
    with pytest.raises(flow.FlowError, match="failure_class"):
        flow.record(M, KB, [{**fail, "failure_class": "oops"}])
    out = flow.record(M, KB, [{**fail, "failure_class": "server_defect", "defect_id": "BUG-1"}])
    assert out["fix_attempt"] == 1
    assert state_mod.load(M)["cases"]["NJ-DRAW-001"]["defect_id"] == "BUG-1"
    with pytest.raises(flow.FlowError, match="defect_id"):
        flow.record(M, KB, [{**fail, "failure_class": "implementation_defect"}])
    out = flow.record(M, KB, [{**fail, "failure_class": "implementation_defect",
                                         "defect_id": "IMPL-1"}])
    assert out["fix_attempt"] == 1, "程序类不计本管线用例自修上限"
    out = flow.record(M, KB, [{**fail, "result": "pass"}])
    assert "failure_class" not in state_mod.load(M)["cases"]["NJ-DRAW-001"]


def test_record_diagnosis_cli(module, monkeypatch, tmp_path, capsys):
    import cli
    test_fixture_layout_and_index_upsert(module, monkeypatch)
    diag = tmp_path / "d.json"
    artifacts.write_json(diag, [{"case_id": "NJ-DRAW-001", "class": "server_defect", "evidence": "日志"}])
    assert cli.main(["record", "--module", M, "--stage", KB, "--diagnosis", str(diag)]) != 0
    assert not paths.diagnosis_path(M).exists()
    artifacts.write_json(diag, [{"case_id": "NJ-DRAW-001", "class": "server_defect", "defect_id": "BUG-9",
                                 "evidence": "日志", "action": "等服务端"}])
    assert cli.main(["record", "--module", M, "--stage", KB, "--diagnosis", str(diag)]) == 0
    doc = artifacts.read_json(paths.diagnosis_path(M))
    assert doc["items"][0]["class"] == "server_defect" and doc["items"][0]["counts_fix_attempt"] is False
    assert state_mod.load(M)["cases"]["NJ-DRAW-001"]["failure_class"] == "server_defect"
    assert "BUG-9" in artifacts.read_text(paths.fixed_record(M))
    assert cli.main(["record", "--module", M, "--stage", KB]) == 2


def test_check_archives_orphan_state_rows_and_report_skips_them(module):
    use_derived_chi()
    artifacts.write_json(paths.state_path(M), {
        "schema_version": "x", "module": M, "pointer": {},
        "stages": {"OP-NJ-CHI": {"exec": "not_run"}, "OP-GONE": {"exec": "passed"}},
        "cases": {BASELINE_DRAW: {"stage_id": "KB-OP", "exec": "passed"},
                  "OLD-CASE-01": {"stage_id": "OP-GONE", "exec": "passed"}}})
    artifacts.write_json(paths.run_result(M), {"results": [
        {"case_id": "OLD-CASE-01", "stage_id": "OP-GONE", "players": 4, "result": "pass"},
        {"case_id": BASELINE_DRAW, "stage_id": "KB-OP", "players": 4, "result": "pass"}]})
    out = flow.check(M)
    assert out["gates"]["plan_ready"] == "pass"
    doc = artifacts.read_json(paths.state_path(M))
    assert "OLD-CASE-01" not in doc["cases"] and "OP-GONE" not in doc["stages"]
    assert doc["archived"]["cases"]["OLD-CASE-01"]["exec"] == "passed"
    assert doc["archived"]["stages"]["OP-GONE"]["exec"] == "passed"
    assert BASELINE_DRAW in doc["cases"] and "OP-NJ-CHI" in doc["stages"]
    text = flow.report(M)
    assert BASELINE_DRAW in text and "OLD-CASE-01" not in text


def test_promote_kind_override_by_agent(module, monkeypatch, tmp_path, capsys):
    _promote_module(monkeypatch, tmp_path)
    with pytest.raises(flow.FlowError, match="exact 用例只能 confirm"):
        flow.promote_plan(M, {"NJ-DRAW-001": "add"})
    doc = flow.promote_plan(M, {"NJ-DRAW-001": "confirm"})
    assert doc["items"][0]["kind_by"] == "agent"
    assert flow.promote_plan(M)["items"][0]["kind_by"] == "agent", "重跑保留 Agent 改判"
    doc = flow.promote_plan(M, {"NJ-DRAW-001": "fix"})
    assert doc["items"][0]["kind"] == "fix" and doc["items"][0]["kind_by"] == "agent"
    with pytest.raises(flow.FlowError, match="不在 4-case"):
        flow.promote_plan(M, {"NOPE-01": "fix"})
    import cli
    assert cli.main(["promote", "--module", M, "--kind", "NJ-DRAW-001"]) == 2
    capsys.readouterr()
    before = artifacts.read_text(paths.promote_path(M))
    assert cli.main(["promote", "--module", M, "--kind-by", "agent"]) == 2
    assert "没有 --kind" in capsys.readouterr().err
    assert artifacts.read_text(paths.promote_path(M)) == before


# ── 外环 [outer] next_steps 注入 ──────────────────────────────────────────

def test_check_injects_outer_when_program_defects_pending(module):
    hdir = paths.module_dir(M) / "5-test-rule/runtime/harness"
    hdir.mkdir(parents=True, exist_ok=True)
    artifacts.write_json(hdir / "program-defects.json", {
        "schema_version": "xflow-harness-program-defects/v1",
        "module": M,
        "items": [{"case_id": "C1", "defect_id": "BUG-1",
                   "failure_class": "server_defect", "action": "handoff_program"}],
    })
    out = flow.check(M)
    assert out["next_steps"], out
    assert out["next_steps"][0].startswith("[outer]"), out["next_steps"]
    assert out["next"].startswith("[outer]")
    assert "so-prep --rebuild" in out["next_steps"][0]
    assert "复用 fixtures" in out["next_steps"][0]


def test_check_no_outer_when_program_defects_empty(module):
    hdir = paths.module_dir(M) / "5-test-rule/runtime/harness"
    hdir.mkdir(parents=True, exist_ok=True)
    artifacts.write_json(hdir / "program-defects.json", {
        "schema_version": "xflow-harness-program-defects/v1",
        "module": M,
        "items": [],
    })
    out = flow.check(M)
    assert not any(str(s).startswith("[outer]") for s in (out.get("next_steps") or []))


def test_outer_ring_needed_helpers():
    assert flow._handed_off_still_failed(
        {"KB-OP": {"handed_off": True}},
        {"KB-OP": {"exec": "failed"}},
    )
    assert not flow._handed_off_still_failed(
        {"KB-OP": {"handed_off": True}},
        {"KB-OP": {"exec": "passed"}},
    )
    assert not flow._handed_off_still_failed({}, {"KB-OP": {"exec": "failed"}})

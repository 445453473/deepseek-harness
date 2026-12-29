# -*- coding: utf-8 -*-
"""用例 scenario.md / settlement.md 与 4-fixtures。

- 出稿：复制上游场景为 `scenario.md`；游戏绑定结算写入 `settlement.md`（从一体卡拆出或占位）。
- 校验：场景分节 +（若类型声明 settlement）结算稿；exact 只比 scenario 与知识库卡。
- 编码：合并 scenario + settlement 后交 codec → `{case_id}/{N}p/`。
"""
from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import dataclasses
import re
from pathlib import Path
from typing import Any

from core import artifacts, markdown, paths, registry
from core.pipeline import ids

# 分节 / 子节 / 语义定义字段 / 模式名取插件 feature.yaml（data_sections、data_subsections、semantic_keys、modes）
# 场景/结算拆合含业务词的实现在插件 hooks（L2），L1 只经 registry 转发。


def _spec(typ: str, key: str) -> list[str]:
    return [str(x) for x in registry.plugin(typ).get(key) or []]


def uses_settlement(typ: str) -> bool:
    return bool(registry.plugin(typ).get("settlement_sections"))


def _settlement_typ() -> str | None:
    for doc in registry.plugins():
        if doc.get("settlement_sections"):
            return str(doc.get("type") or "")
    return None


def _settle_call(name: str, *args, default=None):
    typ = _settlement_typ()
    if not typ:
        return default
    return registry.call_hook(typ, name, *args, default=default)


class DataError(RuntimeError):
    pass


def split_scenario_settlement(text: str, case_id: str) -> tuple[str, str]:
    """一体卡 → (scenario, settlement)。业务拆合由声明 settlement_sections 的插件实现。"""
    out = _settle_call("split_scenario_settlement", text, case_id, default=None)
    return out if out is not None else (text, "")


def merge_scenario_settlement(scenario: str, settlement: str) -> str:
    """编码用：合并场景与结算；无插件时原样返回 scenario。"""
    out = _settle_call("merge_scenario_settlement", scenario, settlement, default=None)
    return scenario if out is None else out


def load_encode_text(module: str, stage_id: str, case_id: str) -> str:
    scenario = artifacts.read_text(paths.case_scenario(module, stage_id, case_id))
    sp = paths.case_settlement(module, stage_id, case_id)
    settlement = artifacts.read_text(sp) if sp.is_file() else ""
    return merge_scenario_settlement(scenario, settlement)


def load_kb_feature_text(base: str | int, feature: str, case_id: str) -> str:
    """知识库场景卡 + 可选同 feature settlement 样板 → 编码用合并正文。"""
    scenario = artifacts.read_text(paths.kb_scenario(base, feature, case_id))
    sp = paths.kb_settlement(base, feature, case_id)
    settlement = artifacts.read_text(sp) if sp.is_file() else ""
    return merge_scenario_settlement(scenario, settlement)


def _h2_titles(text: str) -> list[str]:
    return [ln[3:].strip() for ln in text.splitlines() if ln.startswith("## ")]


def _player_sections(text: str) -> list[int]:
    return [int(m.group(1)) for m in re.finditer(r"^## (\d+) 人\s*$", text, re.M)]


# 可缺省 H2：迁移期；新卡 / promote 应写「验什么」「限制」。
_OPTIONAL_H2 = frozenset({"配置变更", "验什么", "限制", "改什么（相对基于阶）"})
_CONSTRAINT_H2 = ("验什么", "限制")
_CHANGE_H2 = "改什么（相对基于阶）"
# 机读四位 1xxx ID；约束节禁止出现，结算绑定才写。
_FAN_ID_RE = re.compile(r"(?<!\d)1\d{3}(?!\d)")


def replace_case_id(text: str, old: str, new: str) -> str:
    lines = text.splitlines()
    if lines and lines[0].startswith("# "):
        lines[0] = re.sub(r"^# \S+", "# %s" % new, lines[0], count=1)
    out = "\n".join(lines) + ("\n" if text.endswith("\n") else "")
    return re.sub(r"^\| 用例ID \| [^|\n]*\|", "| 用例ID | %s |" % new, out, count=1, flags=re.M)


def structure_problems(text: str, case_id: str, typ: str, _dimension: str,
                       assertion_profile: str, players: list[int], stage_id: str) -> list[str]:
    """data-schema 结构校验（与知识库 `_common/{type}/rules/data-schema.md` 同口径）。"""
    problems: list[str] = []
    first = text.splitlines()[0] if text else ""
    if not first.startswith("# %s " % case_id) and first.strip() != "# %s" % case_id:
        problems.append("标题须为 `# %s <验证点>`" % case_id)
    titles = _h2_titles(text)
    expect = []
    for name in _spec(typ, "data_sections"):
        if name == "<N> 人":
            expect.extend("%d 人" % n for n in players)
        elif name in _OPTIONAL_H2 and name not in titles:
            continue
        else:
            expect.append(name)
    if titles != expect:
        problems.append("分节须为 %s，实际 %s" % (" → ".join(expect), " → ".join(titles)))
    present = _player_sections(text)
    for n in present:
        if n not in players:
            problems.append("未启用人数不写分节: %d 人" % n)
    sem = markdown.kv_table(markdown.section_text(text, "语义定义"))
    for key in _spec(typ, "semantic_keys"):
        if key not in sem:
            problems.append("语义定义缺字段: %s" % key)
    if sem.get("用例ID") and sem.get("用例ID") != case_id:
        problems.append("语义定义.用例ID=%s ≠ %s" % (sem.get("用例ID"), case_id))
    problems.extend(_constraint_section_problems(text))
    assertion = markdown.section_text(text, "断言").strip()
    if assertion != str(assertion_profile or ""):
        problems.append("## 断言=%s ≠ assertion_profile=%s" % (assertion, assertion_profile))
    allowed = [str(x) for x in registry.plugin(typ).get("allowed_assertion_profiles") or []]
    if allowed and assertion_profile not in allowed:
        problems.append("%s assertion_profile 只能是 %s" % (registry.plugin(typ).get("display") or typ,
                                                          " / ".join(allowed)))
    problems.extend(registry.call_hook(typ, "structure_problems", text, sem, _suite_name(stage_id),
                                       default=[]))
    subsections = _spec(typ, "data_subsections")
    for n in players:
        block = markdown.section_text(text, "%d 人" % n)
        subs = [ln[4:].strip() for ln in block.splitlines() if ln.startswith("### ")]
        if subs != subsections:
            problems.append("%d 人 子节须为 %s，实际 %s" % (n, " / ".join(subsections), " / ".join(subs)))
    return problems


def _constraint_section_problems(text: str) -> list[str]:
    """验什么 / 限制 / 改什么（相对基于阶）：有则校验；禁机读枚举 ID。"""
    problems: list[str] = []
    for name in _CONSTRAINT_H2:
        body = markdown.section_text(text, name).strip()
        if not body:
            continue
        if _FAN_ID_RE.search(body):
            problems.append("## %s 禁止机读枚举 ID（写语义名；ID 只在 settlement 绑定）" % name)
        if name == "验什么" and len(body) < (3 + 2):
            problems.append("## 验什么 过短")
        if name == "限制":
            if "必须" not in body and "禁止" not in body:
                problems.append("## 限制 须含「必须」或「禁止」条目")
    change = markdown.section_text(text, _CHANGE_H2).strip()
    if change:
        if _FAN_ID_RE.search(change):
            problems.append("## %s 禁止机读枚举 ID" % _CHANGE_H2)
        header = next((ln for ln in change.splitlines() if ln.startswith("|") and "项" in ln), "")
        if "基于阶" not in header:
            problems.append("## %s 表头须含「基于阶」（勿写模块 based_on 用例 ID）" % _CHANGE_H2)
        if "based_on" in change or re.search(r"FAN-[A-Z]+-[A-Z0-9-]+-POS-\d+", change):
            problems.append("## %s 禁止写入模块 based_on 用例 ID" % _CHANGE_H2)
    return problems


def merge_constraint_sections(scenario: str, *, verify: str = "", must: list[str] | None = None,
                              forbid: list[str] | None = None,
                              changes: list[dict[str, str]] | None = None) -> str:
    """把验什么/限制[/改什么相对基于阶]写入场景正文（promote / 样例补全）。

    整块按固定顺序插在「语义定义」之后（先剥旧节再写入，避免逐节前置倒序）。
    changes 行键：项/基于阶/本用例/出处。
    """
    text = scenario
    bodies: dict[str, str] = {}
    if verify.strip():
        bodies["验什么"] = verify.strip() + "\n"
    must = [str(x).strip() for x in (must or []) if str(x).strip()]
    forbid = [str(x).strip() for x in (forbid or []) if str(x).strip()]
    if must or forbid:
        lines = []
        if must:
            lines.append("- 必须：" + "；".join(must))
        if forbid:
            lines.append("- 禁止：" + "；".join(forbid))
        bodies["限制"] = "\n".join(lines) + "\n"
    if changes:
        rows = ["| 项 | 基于阶 | 本用例 | 出处 |", "| --- | --- | --- | --- |"]
        for row in changes:
            rows.append("| %s | %s | %s | %s |" % (
                row.get("项") or row.get("item") or "",
                row.get("基于阶") or row.get("base") or "",
                row.get("本用例") or row.get("now") or "",
                row.get("出处") or row.get("source") or "Agent"))
        bodies[_CHANGE_H2] = "\n".join(rows) + "\n"
    if not bodies:
        return text
    # 剥旧约束节，再按 schema 顺序整块插入
    for name in ("验什么", "限制", _CHANGE_H2):
        text = _strip_h2_section(text, name)
    ordered = [("验什么", bodies["验什么"])] if "验什么" in bodies else []
    if "限制" in bodies:
        ordered.append(("限制", bodies["限制"]))
    if _CHANGE_H2 in bodies:
        ordered.append((_CHANGE_H2, bodies[_CHANGE_H2]))
    block = "\n".join(
        "## %s\n\n%s" % (name, body if body.endswith("\n") else body + "\n")
        for name, body in ordered)
    return _insert_after_semantic(text, block)


def _strip_h2_section(text: str, name: str) -> str:
    pattern = re.compile(r"^## %s\s*$.*?(?=^## |\Z)" % re.escape(name), re.M | re.S)
    return pattern.sub("", text, count=1)


def _insert_after_semantic(text: str, block: str) -> str:
    """把 block 插在语义定义之后；无语义定义则插在标题后。"""
    m = re.search(r"^## 语义定义\s*$.*?(?=^## |\Z)", text, re.M | re.S)
    if m:
        insert_at = m.end()
        return text[:insert_at].rstrip() + "\n\n" + block.rstrip() + "\n\n" + text[insert_at:].lstrip()
    lines = text.splitlines(keepends=True)
    if lines and lines[0].startswith("# "):
        return lines[0] + "\n" + block.rstrip() + "\n\n" + "".join(lines[1:]).lstrip()
    return block.rstrip() + "\n\n" + text.lstrip()


def _upsert_h2_section(text: str, name: str, body: str) -> str:
    """替换或插入单个 `## name` 节（兼容调用方）；多节写入请用 merge_constraint_sections。"""
    pattern = re.compile(r"^## %s\s*$.*?(?=^## |\Z)" % re.escape(name), re.M | re.S)
    section = "## %s\n\n%s" % (name, body if body.endswith("\n") else body + "\n")
    if pattern.search(text):
        return pattern.sub(section + "\n", text, count=1)
    return _insert_after_semantic(text, section)


def _suite_name(stage_id: str) -> str:
    """方法口径用阶名称（不用套名泛称，避免误裁段）。"""
    from core.pipeline import ladder_list
    row = next((r for r in ladder_list.parse() if r.get("id") == stage_id), None) or {}
    name = str(row.get("name") or "").strip()
    if name:
        return name
    suite = ladder_list.suites().get((ids.stage_type(stage_id), ids.stage_suite(stage_id))) or {}
    return str(suite.get("name") or "")


def _feature_ctx(base: str, typ: str):
    from features.shared import kb_ctx
    return kb_ctx.build_kb_ctx(str(base), registry.plugin(typ)["name"])


def _module_game(module: str | None, typ: str):
    """模块 GameCtx（自回合口径）；sources 未就绪时返回 None，回落 KB 口径。"""
    if not module:
        return None
    try:
        return _game(module, typ)[1]
    except Exception:  # noqa: BLE001
        return None


def cardgen_apply(path: Path, base: str, typ: str, *, check_only: bool,
                  module: str | None = None) -> tuple[bool, list[str]]:
    """调插件钩子 `apply_card`（features/<name>/cardgen）：(changed, errors)。"""
    try:
        ctx = _feature_ctx(base, typ)
        return registry.hook(typ, "apply_card")(path, ctx, check_only, game=_module_game(module, typ))
    except SystemExit as exc:
        return False, ["cardgen: %s" % exc]
    except Exception as exc:  # noqa: BLE001
        return False, ["cardgen: %s" % str(exc)[:200]]


def stage_purpose(module: str, stage_id: str) -> str:
    """本阶缺口用途。模块尚未成型时为空，不当成匹配失败。"""
    try:
        from core.pipeline import case_scaffold, gates
        return case_scaffold.gap_use(gates.Ctx(module), stage_id)
    except Exception:  # noqa: BLE001
        return ""


def bound_card(module: str, case: dict[str, Any]) -> dict[str, Any] | None:
    """缺口用途对上的知识库卡。已挂 exact、或来源就是知识库时不改挂。"""
    if case.get("source") in ids.KB_SOURCES or case.get("kb_match") == "exact":
        return None
    purpose = stage_purpose(module, str(case.get("stage_id") or ""))
    if not purpose:
        return None
    try:
        from core.pipeline import case_scaffold, gates
        ctx = gates.Ctx(module)
    except Exception:  # noqa: BLE001
        return None
    dim = str(case.get("dimension") or "")
    hits = [r for r in ctx.kb_cases()
            if r.get("kb_path") and r.get("case_id")
            and case_scaffold.use_matches(str(r.get("use") or ""), purpose)
            and case_scaffold._boundary_ok(str(r.get("boundary") or ""), dim)
            and not (r.get("stage_id") and r.get("stage_id") != case.get("stage_id")
                     and r.get("map_status") == "active")]
    hits.sort(key=lambda r: (str(r.get("base")) != module, not r.get("standard_example")))
    return hits[0] if hits else None


def apply_use_binding(module: str, case: dict[str, Any]) -> dict[str, Any]:
    """不再静默升档。用途对上卡时仅供 check 报错提示；匹配须在 4-case 写 exact + kb_ref。"""
    return case


def use_binding_problems(module: str, case: dict[str, Any]) -> list[str]:
    """表仍 new 但用途已对上可用卡 → 硬红（禁止造数旁路升 exact）。"""
    if case.get("kb_match") == "exact":
        return []
    row = bound_card(module, case)
    if not row:
        return []
    return ["用途已对上知识库卡 %s：4-case 须改 exact 并写 kb_ref，禁止静默升档"
            % row.get("case_id")]


def check_data(module: str, base: str, case: dict[str, Any], players: list[int]) -> list[str]:
    """场景结构 + cardgen；启用结算的类型还要有 settlement.md。"""
    sid, cid = case["stage_id"], case["case_id"]
    problems = list(use_binding_problems(module, case))
    path = paths.case_scenario(module, sid, cid)
    if not path.is_file():
        return problems + ["scenario.md 缺失"]
    text = artifacts.read_text(path)
    typ = ids.stage_type(sid)
    problems += structure_problems(text, cid, typ, case.get("dimension", ""),
                                   case.get("assertion_profile", ""), players, sid)
    problems.extend(list(_settle_call("scenario_bind_problems", text, default=[]) or []))
    changed, errors = cardgen_apply(path, base, typ, check_only=True, module=module)
    problems.extend(errors)
    # 凡 exact（含派生）scenario 须与 kb_ref 卡一致（派生允许 CASE_ID 替换）。
    # 卡原文和生成器的牌序排版可以不同；对上卡就不再要求先 render。
    exact_card = ""
    if case.get("kb_match") == "exact":
        card = kb_card(case)
        ref = str(case.get("kb_ref") or "")
        if card is None:
            problems.append("exact 用例知识库卡缺失: %s" % (ref or "—"))
        else:
            raw = artifacts.read_text(card)
            expect = raw if (not ref or ref == cid) else replace_case_id(raw, ref, cid)
            expect_scen, _ = split_scenario_settlement(expect, cid)
            exact_card = expect_scen.strip()
            if text.strip() not in (exact_card, expect.strip()):
                problems.append("exact 用例 scenario.md 须与知识库卡 %s 一致（要改就转 new；卡变了重跑 draft）"
                                % ref)
    if changed and not errors and text.strip() != exact_card:
        problems.append("Action步骤 状态行与生成器不一致（禁止手写；跑 data --render）")
    if uses_settlement(typ):
        sp = paths.case_settlement(module, sid, cid)
        if not sp.is_file():
            problems.append("settlement.md 缺失（本游结算）")
        else:
            _settle_call("complete_fan_id", module, case, text, default=None)
            problems.extend(list(_settle_call("settlement_problems", artifacts.read_text(sp), default=[]) or []))
    copied = cross_stage_copy(module, case, text)
    if copied:
        problems.append(copied)
    if not problems:
        problems.extend(plugin_problems(module, base, typ, load_encode_text(module, sid, cid)))
    return problems


def _action_block(text: str) -> str:
    blocks = markdown.fenced_blocks(markdown.sub_section(text, "Action步骤"))
    return blocks[0].strip() if blocks else ""


def cross_stage_copy(module: str, case: dict[str, Any], text: str) -> str:
    """派生 new 的 Action步骤与另一阶 based_on 逐字相同：照抄不算覆盖。exact（挂了本阶卡）不查。

    本阶用途已经对上知识库卡时，沿用那张卡，不把正文判成照抄。
    有用途但没有对上的卡时，记用途未匹配，不要求按上游重写。
    """
    if bound_card(module, case):
        return ""
    based = str(case.get("based_on") or "").strip()
    if not based or based in ("—", "-", "无") or case.get("kb_match") == "exact":
        return ""
    if case.get("source") in ids.KB_SOURCES:
        return ""
    from core.pipeline import docs
    rows, _ = docs.read_cases(module)
    src = next((r for r in rows if r.get("case_id") == based), None)
    if not src or src.get("stage_id") == case.get("stage_id"):
        return ""
    path = paths.case_scenario(module, src["stage_id"], based)
    if not path.is_file():
        return ""
    got, ref = _action_block(text), _action_block(artifacts.read_text(path))
    if got and got == ref:
        if _delta_already_in_action(module, case, got):
            return ""
        purpose = stage_purpose(module, str(case.get("stage_id") or ""))
        if purpose:
            return ("用途未匹配：本阶用途「%s」没有用例维度相符的知识库卡" % purpose)
        return ("派生跨阶照抄：Action步骤与基于用例 %s（%s）相同。改什么还没出现在这些步骤里就按本阶重写；改什么已经成立才保留步骤" % (based, src["stage_id"]))
    return ""


def _delta_already_in_action(module: str, case: dict[str, Any], action: str) -> bool:
    """改什么里的牌名已经出现在 Action 中：差分成立，保留步骤。纯数字（连杠次数）不算。"""
    idx = paths.case_index(module, str(case.get("stage_id") or ""), str(case.get("case_id") or ""))
    if not idx.is_file():
        return False
    from core.pipeline import docs

    ci = docs.read_case_index(idx)
    trans = str.maketrans("一二三四五六七八九", "123456789")
    norm_action = action.translate(trans)
    for row in ci.get("changes") or []:
        now = str(row.get("本用例") or "").translate(trans)
        tiles = re.findall(r"[1-9][万条筒]", now)
        if tiles and all(tile in norm_action for tile in tiles):
            return True
    return False


def plugin_problems(module: str, base: str, typ: str, text: str) -> list[str]:
    """插件 `data_problems`（编码前置 / 质量）：data 校验与 `data --render` 同口径。"""
    assets = artifacts.read_yaml_or(paths.sources(module, "assets.yaml"), None) or {}
    sem = markdown.kv_table(markdown.section_text(text, "语义定义"))
    return list(registry.call_hook(
        typ, "data_problems", text, sem, _feature_ctx(base, typ), assets.get("game_def") or {},
        lambda: _game(module, typ)[1], default=[]) or [])


def _reconcile_named_fan(module: str, settlement: str, scenario: str) -> tuple[str, str]:
    """出稿时按本游番表把番型名对上番型ID。基于用例带进来的别的番编号在这里改掉。"""
    if "番型名" not in (scenario or "") or not (settlement or "").strip():
        return settlement, ""
    from features.fan import hooks as fan_hooks
    from features.fan import scenario_settle
    fans = fan_hooks.parse_arch_entries(paths.module_dir(module) / "contract")
    if not fans:
        return settlement, ""
    return scenario_settle.reconcile_named_fan(settlement, scenario, fans)


def kb_card(case: dict[str, Any]) -> Path | None:
    rel = case.get("kb_path")
    path = paths.KB_ROOT / rel if rel else None
    return path if path and path.is_file() else None


def _kb_settlement_seed(src: Path, case: dict[str, Any], old_id: str, cid: str) -> str:
    """从 KB `settlement/` 样板取结算种子。

    `src` 可能是 `…/data/*.md`，也可能是本游 `…/verified/*.md` overlay；
    verified 缺独立 settlement 时回落到 kb_ref 卡旁的 settlement 样板，避免期望表空。
    """
    candidates: list[Path] = []
    if src.parent.name == "data":
        candidates.append(src.parent.parent / "settlement" / src.name)
    card = kb_card(case)
    if card is not None and card.parent.name == "data":
        candidates.append(card.parent.parent / "settlement" / card.name)
    seen: set[Path] = set()
    for path in candidates:
        key = path.resolve() if path.exists() else path
        if key in seen:
            continue
        seen.add(key)
        if path.is_file():
            return replace_case_id(artifacts.read_text(path), old_id, cid)
    return ""


def verified_scenario_path(module: str, case: dict[str, Any]) -> Path | None:
    """本游戏已通过、且和所引卡不同的场景。出稿优先用它，避免重出稿回到他库卡。"""
    cid = str(case.get("case_id") or "")
    typ = ids.stage_type(str(case.get("stage_id") or ""))
    feature = registry.type_feature().get(str(typ or ""))
    if not cid or not feature:
        return None
    return paths.base_dir(module) / feature / "verified" / ("%s.md" % cid)


def _card_owned(module: str, card: Path) -> bool:
    try:
        card.resolve().relative_to(paths.base_dir(module).resolve())
    except ValueError:
        return False
    return card.parent.name == "data"


def remember_verified(module: str, case: dict[str, Any], text: str) -> str:
    """已通过的非原样沿用：本库卡与场景对齐；他库卡的差别另存 verified，不改他库。"""
    if case.get("kb_match") == "exact":
        return ""
    card = kb_card(case)
    if card is None:
        return ""
    cited = replace_case_id(artifacts.read_text(card), str(case.get("kb_ref") or ""), str(case.get("case_id") or ""))
    path = verified_scenario_path(module, case)
    if path is None:
        return ""
    if cited == text:
        if path.is_file():
            path.unlink()
        return ""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file() or artifacts.read_text(path) != text:
        artifacts.write_text(path, text)
    return "verified"


def clear_verified(module: str, case: dict[str, Any]) -> None:
    """正文未过数据闸时丢掉已存稿，重出稿回到所引卡并套用规则差别。"""
    path = verified_scenario_path(module, case)
    if path is not None and path.is_file():
        path.unlink()


def draft_from_kb_ref(case: dict[str, Any]) -> bool:
    """派生 exact，或 new_requires_kb 类型 new 已挂 kb_ref → 从 KB 出稿。"""
    ref = str(case.get("kb_ref") or "").strip()
    if not ref or ref in ("—", "-", "无"):
        return False
    match = case.get("kb_match")
    if match == "exact":
        return True
    if match != "new":
        return False
    from core import registry
    from core.pipeline import ids
    typ = str(case.get("type") or "")
    code = ids.TYPE_FROM_CN.get(typ) or ids.stage_type(str(case.get("stage_id") or "")) or typ
    return bool(code and registry.new_requires_kb(code))


def source_for_draft(module: str, case: dict[str, Any], cases_by_id: dict[str, dict[str, Any]],
                     baseline: dict[str, Any] | None) -> tuple[Path, str]:
    """(源 scenario.md, 源用例ID)。

    - 基座/复用：kb_ref 卡
    - 派生 exact + kb_ref：同样从 KB 卡（匹配分流快路径；based_on 只表阶梯拓扑）
    - 派生 new / 无 kb_ref：based_on 模块场景，或起点 baseline
    """
    if case.get("source") in ids.KB_SOURCES or draft_from_kb_ref(case):
        if case.get("kb_match") != "exact":
            overlay = verified_scenario_path(module, case)
            if overlay is not None and overlay.is_file():
                return overlay, str(case["case_id"])
        card = kb_card(case)
        if card is None:
            raise DataError("知识库卡缺失: %s" % case.get("kb_ref"))
        return card, str(case["kb_ref"])
    based = case.get("based_on")
    if based:
        src_case = cases_by_id.get(based)
        if not src_case:
            raise DataError("based_on 未登记: %s" % based)
        return paths.case_scenario(module, src_case["stage_id"], based), based
    if not baseline or not baseline.get("kb_path"):
        raise DataError(
            "起点阶无基座基准例且无 based_on：new 用例由 Agent 按 data-schema 自写 scenario（%s），CLI 不出稿"
            % case["stage_id"])
    return paths.KB_ROOT / baseline["kb_path"], str(baseline["case_id"])


def _allow_force_redraft(case: dict[str, Any]) -> bool:
    """禁止 --force 覆盖已有 scenario。"""
    return False


def draft(module: str, base: str, case: dict[str, Any], cases_by_id: dict[str, dict[str, Any]],
          baseline: dict[str, Any] | None, players: list[int], *, force: bool = False) -> list[str]:
    """出稿：写 scenario.md；结算类型另写 settlement.md。

    默认已存在拒覆盖。`--force` 已取消；须删 scenario 后 draft。
    settlement 从 KB 样板出稿，再按本游 settlement.point 改写 point/净分。
    """
    bind_probs = use_binding_problems(module, case)
    if bind_probs:
        raise DataError(bind_probs[0])
    sid, cid = case["stage_id"], case["case_id"]
    dst = paths.case_scenario(module, sid, cid)
    if dst.is_file():
        if not force:
            raise DataError("scenario.md 已存在（出稿后归 Agent，CLI 不覆盖）: %s" % dst)
        if not _allow_force_redraft(case):
            raise DataError("--force 已取消；请删 scenario 后 draft，或改 new 自写: %s" % cid)
        dst.unlink()
        sp0 = paths.case_settlement(module, sid, cid)
        if sp0.is_file():
            sp0.unlink()
        # --force：丢掉脏 verified，避免缺 settlement 的旧稿再次盖住 KB 样板（B1/C1）
        clear_verified(module, case)
    src, old_id = source_for_draft(module, case, cases_by_id, baseline)
    if not src.is_file():
        raise DataError("出稿源缺失: %s" % src)
    # based_on 模块场景 / 同基座 KB settlement 样板 → 结算稿（exact 不盲 copy）
    raw = artifacts.read_text(src)
    src_settle = ""
    exact = case.get("kb_match") == "exact"
    if not exact and case.get("based_on") and case.get("source") not in ids.KB_SOURCES:
        sp = paths.case_settlement(module, cases_by_id[case["based_on"]]["stage_id"], case["based_on"])
        if sp.is_file():
            src_settle = replace_case_id(artifacts.read_text(sp), old_id, cid)
    if not src_settle:
        # 知识库 settlement 样板作出稿种子；随后按本游 settlement.point 改写分数。
        # verified  overlay 的父目录不是 data，须回落到 kb_card 旁路 settlement/（B1/C1）。
        src_settle = _kb_settlement_seed(src, case, old_id, cid)
    text = replace_case_id(raw, old_id, cid)
    for n in _player_sections(text):
        if n not in players:
            text = re.sub(r"^## %d 人\s*$.*?(?=^## |\Z)" % n, "", text, flags=re.M | re.S)
    typ = ids.stage_type(sid)
    # exact 须与 KB 卡一致；new 可走 draft_module_rules 能力改写（模块规则差分）
    if exact:
        text, notes = text, []
    else:
        text, notes = registry.call_hook(typ, "draft_module_rules", text, _module_game(module, typ),
                                        default=(text, []))
        notes = list(notes or [])
        text, extra = prepare_derived_text(module, case, text)
        notes.extend(extra)
    scenario, settlement = split_scenario_settlement(text, cid)
    if src_settle and not settlement.strip():
        settlement = src_settle
    artifacts.write_text(dst, scenario)
    if uses_settlement(typ) or settlement.strip():
        placeholder = _settle_call("empty_settlement", cid, default="# %s 结算\n" % cid)
        body = settlement or placeholder
        stamped = _settle_call("bind_from_upstream", module, case, body, scenario, default=None)
        if stamped:
            body = stamped
        body, named = _reconcile_named_fan(module, body, scenario)
        if named:
            notes.append(named)
        assets = artifacts.read_yaml_or(paths.sources(module, "assets.yaml"), None) or {}
        mode = registry.capability((assets.get("game_def") or {}).get("capabilities"), "settlement.point")
        if body.strip() and mode:
            rewritten = _settle_call("rewrite_expected_points", body, mode, default=None)
            if rewritten and rewritten != body:
                body = rewritten
                notes.append("settlement 已按本游 settlement.point=%s 改写 point/净分" % mode)
        # C1：禁止静默只写表头；无胡法数据行时写占位并回报错误（Agent 手填或补 KB settlement 后再 check）
        settle_probs = list(_settle_call("settlement_problems", body, default=[]) or [])
        empty_rows = [p for p in settle_probs if "无数据行" in p]
        artifacts.write_text(paths.case_settlement(module, sid, cid), body)
        if empty_rows:
            notes.append("settlement 期望结算无胡法数据行（勿只留表头；补 KB settlement 样板或 Agent 手填后再 check）: %s"
                         % cid)
    # exact 是 KB 卡的程序复制：生成器只做校验，不重排版覆写已复制正文（否则相对 KB 原文红）
    _, errors = cardgen_apply(dst, base, typ, check_only=exact, module=module)
    out = notes + [e for e in errors if not (notes and "须单段编排" in e)]
    # 基座/复用 exact：出稿后若本游 assets 类 schema 红 → 明示改 new（派生 exact 不在此提示，避免档位未填误报）
    if exact and case.get("source") in ids.KB_SOURCES:
        # 用插件 data_problems（含尾补/禁过），避开档位未写入时的结构误报
        asset_probs = plugin_problems(module, base, typ, load_encode_text(module, sid, cid))
        from core import spec_quality_data

        keys = spec_quality_data.data_schema_hint_keys()
        schema_probs = [p for p in asset_probs if any(k in p for k in keys)]
        if not schema_probs:
            # 再扫 check_data，仍过滤档位/结算类噪音
            skip = ("须与知识库卡", "settlement.md 缺失", "assertion_profile", "## 断言=")
            schema_probs = [p for p in check_data(module, base, case, players)
                            if any(k in p for k in keys) and not any(s in p for s in skip)]
        if schema_probs:
            tip = ("exact 出稿未过本游 schema，须改 new（覆盖=派生，可 based_on；"
                   "删本目录后按 new 自写/draft）: %s" % "；".join(schema_probs[:3]))
            out.insert(0, tip)
    return out


def _set_h2_body(text: str, name: str, body: str) -> str:
    pattern = re.compile(r"^## %s\s*\n.*?(?=^## |\Z)" % re.escape(name), re.M | re.S)
    repl = "## %s\n\n%s\n\n" % (name, body.strip())
    if pattern.search(text):
        return pattern.sub(lambda _match: repl, text, count=1)
    return text.rstrip() + "\n\n" + repl


def prepare_derived_text(module: str, case: dict[str, Any], text: str) -> tuple[str, list[str]]:
    """派生新稿若只是上游步骤的副本：按用例 index 的改什么改写正文，并换上本阶验什么 / 断言。"""
    # exact 必须与所引卡一致。new 按用例 index 的改什么改写，避免和 based_on 逐字相同。
    if case.get("source") in ids.KB_SOURCES or case.get("kb_match") == "exact":
        return text, []
    idx = paths.case_index(module, str(case.get("stage_id") or ""), str(case.get("case_id") or ""))
    if not idx.is_file():
        return text, []
    from core.pipeline import docs

    ci = docs.read_case_index(idx)
    fm = ci.get("fm") or {}
    now = " ".join(str(row.get("本用例") or "") for row in ci.get("changes") or [])
    must = " ".join(str(item) for item in ci.get("must") or [])
    profile = ids.human_token(str(fm.get("assertion_profile") or ""), ids.PROFILE_LABEL)
    title = (artifacts.read_text(idx).splitlines() or [""])[0]
    brief = {
        "now": now, "must": must, "profile": profile, "title": title,
        "verify": str((ci.get("sections") or {}).get("验什么") or ""),
        "changes": [{
            "项": str(row.get("项") or ""),
            "based_on": str(row.get("based_on") or row.get("基于阶") or ""),
            "本用例": str(row.get("本用例") or ""),
        } for row in ci.get("changes") or []],
    }
    typ = ids.stage_type(str(case.get("stage_id") or ""))
    new, notes = registry.call_hook(
        typ, "diverge_cross_stage", text, brief, _module_game(module, typ), default=(text, []))
    notes = list(notes or [])
    if new == text:
        return text, notes
    verify = str((ci.get("sections") or {}).get("验什么") or "").strip()
    changes = [{
        "项": row.get("项") or "",
        "基于阶": row.get("基于阶") or row.get("based_on") or "",
        "本用例": row.get("本用例") or "",
        "出处": row.get("出处") or "",
    } for row in ci.get("changes") or []]
    new = merge_constraint_sections(
        new, verify=verify, must=list(ci.get("must") or []),
        forbid=list(ci.get("forbid") or []), changes=changes or None)
    if profile:
        new = _set_h2_body(new, "断言", profile)
    if verify and ids.stage_type(str(case.get("stage_id") or "")) != "FAN":
        new = _set_h2_body(new, "期望", verify)
    if verify:
        lines = new.splitlines()
        if lines and lines[0].startswith("# "):
            lines[0] = "# %s %s" % (case.get("case_id") or "", " ".join(verify.split()))
            new = "\n".join(lines) + ("\n" if new.endswith("\n") else "")
    dim = ids.show(fm.get("dimension"), ids.DIM_LABEL)
    if dim and dim != "—":
        new = re.sub(r"^\| 边界 \| [^|\n]*\|", "| 边界 | %s |" % dim, new, count=1, flags=re.M)
    notes.append("已按本阶改什么重写 Action步骤")
    if not new.endswith("\n"):
        new += "\n"
    return new, notes


def realign_derived(module: str, case: dict[str, Any]) -> tuple[bool, list[str]]:
    """已写出的场景若仍是上游副本，就地改写。未改返回 changed=False。"""
    path = paths.case_scenario(module, str(case.get("stage_id") or ""), str(case.get("case_id") or ""))
    if not path.is_file():
        return False, ["scenario.md 缺失"]
    text = artifacts.read_text(path)
    new, notes = prepare_derived_text(module, case, text)
    if new == text:
        return False, notes
    artifacts.write_text(path, new)
    return True, notes


def render(module: str, base: str, case: dict[str, Any]) -> list[str]:
    """Agent 修订牌面后重渲染状态行（生成器唯一写 Action步骤）。"""
    path = paths.case_scenario(module, case["stage_id"], case["case_id"])
    if not path.is_file():
        return ["scenario.md 缺失"]
    typ = ids.stage_type(case["stage_id"])
    exact = case.get("kb_match") == "exact"
    _, errors = cardgen_apply(path, base, typ, check_only=exact, module=module)
    return errors or plugin_problems(module, base, typ, load_encode_text(module, case["stage_id"], case["case_id"]))


def _plain(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj):
        return {k: _plain(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_plain(v) for v in obj]
    return obj


def parse_data(module: str, base: str, case: dict[str, Any], players: list[int]) -> dict[str, Any]:
    """codec 解析合并稿 → runtime 文档（按人数分键）。"""
    sid, cid = case["stage_id"], case["case_id"]
    text = load_encode_text(module, sid, cid)
    typ = ids.stage_type(sid)
    parsed = registry.hook(typ, "parse_case")(text, _feature_ctx(base, typ))
    sp = paths.case_settlement(module, sid, cid)
    return {"schema_version": "xflow-test-case-data", "case_id": cid,
            "stage_id": sid, "type": typ,
            "scenario_sha256": artifacts.sha256_file(paths.case_scenario(module, sid, cid)),
            "settlement_sha256": artifacts.sha256_file(sp) if sp.is_file() else "",
            "players": {str(n): _plain(parsed) for n in players}}


def lock_doc(module: str, case: dict[str, Any], cases_by_id: dict[str, dict[str, Any]],
             ladder_row_sha: str) -> dict[str, Any]:
    sid, cid = case["stage_id"], case["case_id"]
    idx = paths.case_index(module, sid, cid)
    scenario = paths.case_scenario(module, sid, cid)
    settlement = paths.case_settlement(module, sid, cid)
    typ = ids.stage_type(sid)
    finger = {
        "case_index_sha256": artifacts.sha256_file(idx) if idx.is_file() else "",
        "scenario_sha256": artifacts.sha256_file(scenario) if scenario.is_file() else "",
    }
    if uses_settlement(typ):
        finger["settlement_sha256"] = (
            artifacts.sha256_file(settlement) if settlement.is_file() else "missing")
    if case.get("source") in ids.KB_SOURCES:
        card = kb_card(case)
        finger["kb_card_sha256"] = artifacts.sha256_file(card) if card else "missing"
        return finger
    based = case.get("based_on")
    based_sha = ""
    if based and based in cases_by_id:
        bpath = paths.data_runtime(module, cases_by_id[based]["stage_id"], based, "data.yaml")
        based_sha = artifacts.sha256_file(bpath) if bpath.is_file() else "missing"
    finger["based_on_data_yaml_sha256"] = based_sha
    finger["ladder_row_sha256"] = ladder_row_sha
    return finger


def limits_from_agent(module: str, case_idx: dict[str, Any], results: dict[str, Any]) -> dict[str, Any]:
    """Agent 逐条核对「限制」的结果 → limits-check.json；条目须与 index.md 限制逐条对应。"""
    fm = case_idx["fm"]
    sid, cid = fm["stage_id"], fm["case_id"]
    want = [("必须", x) for x in case_idx["must"]] + [("禁止", x) for x in case_idx["forbid"]]
    got = {(str(i.get("kind")), str(i.get("item"))): i for i in results.get("items") or []}
    items, problems = [], []
    for kind, text in want:
        row = got.pop((kind, text), None)
        if row is None:
            problems.append("限制未核对: %s：%s" % (kind, text))
            continue
        status = str(row.get("status") or "")
        if status not in ("pass", "fail"):
            problems.append("限制状态须为 pass/fail: %s" % text)
        if not str(row.get("evidence") or "").strip():
            problems.append("限制缺证据: %s" % text)
        items.append({"kind": kind, "item": text, "status": status, "evidence": row.get("evidence")})
    problems.extend("多余核对项（index.md 无此限制）: %s：%s" % k for k in got)
    data_yaml = paths.data_runtime(module, sid, cid, "data.yaml")
    case_yaml = paths.runtime_case(module, sid, cid, "case.yaml")
    status = "fail" if problems or any(i["status"] != "pass" for i in items) else "pass"
    return {"schema_version": "xflow-test-limits-check", "case_id": cid, "status": status,
            "checked_by": str(results.get("checked_by") or "agent_provisional"),
            "inputs_sha256": {"data.yaml": artifacts.sha256_file(data_yaml) if data_yaml.is_file() else "",
                              "case.yaml": artifacts.sha256_file(case_yaml) if case_yaml.is_file() else ""},
            "items": items, "problems": problems}


# ── fixture ──────────────────────────────────────────────────────────────

def _game(module: str, typ: str):
    from core import feature_rules, sources
    from features.shared.game_ctx import GameCtxError, build_game_ctx
    model = sources.load_model_from_sources(module)
    tiles_file = paths.sources(module, "format", "tiles.yaml")
    if not tiles_file.is_file():
        raise DataError("format tiles.yaml 缺失（先跑 sources）: %s" % tiles_file)
    feature = registry.plugin(typ)["name"]
    try:
        game = build_game_ctx(model.assets, model.format, artifacts.read_yaml(tiles_file),
                              rules=feature_rules.rules(model, feature))
    except GameCtxError as exc:
        raise DataError(str(exc)) from exc
    values = module_test_values(module, typ)
    unknown = sorted(k for k in values if k not in (game.rule or {}))
    if unknown:
        raise DataError("_common/config.md 测试取值键不在模块规则: %s" % unknown)
    if values:
        game = dataclasses.replace(game, rule={**(game.rule or {}), **values})
    scope = getattr(getattr(model, "module", None), "scope", None)
    if scope:
        game = dataclasses.replace(game, scope=dict(scope))
    return model, game


def module_test_values(module: str, typ: str | None = None) -> dict[str, int]:
    """`_common/config.md` 测试取值（按「影响类型」过滤）：scenario.rule 叠加链第二层
    （模块规则 ← 测试取值 ← 规则包 case_config ← 卡配置变更）。"""
    from core.pipeline import docs
    return docs.test_values(docs.read_common(module), typ)


def config_overrides(module: str, case: dict[str, Any]) -> list[str]:
    """知识库来源卡未在 `配置变更` 声明、却被测试取值（按影响类型）改离模块默认的规则键。

    返回 ["key=测试值（默认 d）"]；`gates.config_override_items` 据此报 info
    （类型级 home=2-common）。本卡 opt-in 键须写在卡内「配置变更」，见 data-schema。"""
    from core.pipeline import docs
    if case.get("source") not in ids.KB_SOURCES:
        return []
    path = paths.case_scenario(module, case["stage_id"], case["case_id"])
    if not path.is_file():
        return []
    common = docs.read_common(module)
    values = docs.test_values(common, ids.stage_type(case["stage_id"]))
    if not values:
        return []
    defaults = {}
    for r in docs.test_value_rows(common):
        try:
            defaults[str(r.get("key") or "").strip()] = docs.config_value(r.get("默认"))
        except ValueError:
            continue
    text = artifacts.read_text(path)
    declared = set()
    for table in markdown.parse_tables(markdown.section_text(text, "配置变更")):
        for row in table:
            key = str(row.get("配置项") or "").strip()
            declared.add(key[4:] if key.startswith("CFG-") else key)
    return ["%s=%s（默认 %s）" % (k, v, defaults[k]) for k, v in sorted(values.items())
            if k not in declared and k in defaults and defaults[k] != v]


def test_values_sha(module: str, typ: str | None = None) -> str:
    values = module_test_values(module, typ)
    return artifacts.sha256_text(artifacts.dumps_readable(values)) if values else ""


_XTEMP_REL = workspace_root() / "run"


def _rel(f: Path) -> str:
    """指纹用路径：模块内文件按 `run/<module>/…` 记（模块整体拷贝到他处指纹不变）。"""
    if f.is_relative_to(paths.XTEMP):
        return str(_XTEMP_REL / f.relative_to(paths.XTEMP))
    return str(f.relative_to(paths.ROOT) if f.is_relative_to(paths.ROOT) else f)


def _sha_tree(*targets: Path) -> str:
    rows = []
    for t in targets:
        files = sorted(f for f in t.rglob("*") if f.is_file()) if t.is_dir() else ([t] if t.is_file() else [])
        rows += [[_rel(f), artifacts.sha256_file(f)] for f in files]
    return artifacts.sha256_text(artifacts.dumps_readable(rows)) if rows else ""


FIXTURE_INPUTS = ("feature_rules", "format", "assets", "test_values", "base_diff")


def base_diff_sha(module: str, case: dict[str, Any] | None = None) -> str:
    """base-diff 指纹：按卡取命中行（影响卡含 CASE_ID / kb_ref，或 4-case 改什么 / 依据引用的 BD）的
    差异 / 依据 / 改法（影响卡列只决定命中，增删别的卡不波及本卡）；未给卡或解析有问题时退回整文件（保守）。"""
    from core.pipeline import docs
    whole = _sha_tree(docs.base_diff_md(module))
    if case is None or not whole:
        return whole
    rows, problems = docs.read_base_diff(module)
    if problems:
        return whole
    keys = {str(case.get(k)) for k in ("case_id", "kb_ref") if case.get(k)}
    cited = set(docs.bd_refs(case.get("change")) + docs.bd_refs(case.get("basis")))
    hit = [{k: r[k] for k in ("bd_id", "diff", "basis", "method")}
           for r in rows if keys & set(r["cards"]) or r["bd_id"] in cited]
    return artifacts.sha256_text(artifacts.dumps_readable(hit)) if hit else ""


def fixture_inputs_sha(module: str, typ: str, case: dict[str, Any] | None = None) -> dict[str, str]:
    """fixture 编码输入指纹：feature_rules / format / assets（游戏定义 + rule json + 模块 scope）/ 测试取值 /
    base-diff（给 case 时只取命中该卡的行）。"""
    feature = registry.plugin(typ)["name"]
    src = paths.sources_dir(module)
    return {
        "feature_rules": _sha_tree(src / "feature-rules" / ("%s.yaml" % feature), src / "feature-rules" / feature),
        "format": _sha_tree(src / "format.yaml", src / "format"),
        "assets": _sha_tree(src / "assets.yaml", src / "module.yaml"),
        "test_values": test_values_sha(module, typ),
        "base_diff": base_diff_sha(module, case),
    }


def stale_fixture_inputs(module: str, case: dict[str, Any], recorded: dict[str, Any]) -> list[str]:
    """已记录指纹与当前不符的输入键；base_diff 兼容旧记录（整文件指纹且文件未变视为未变）。"""
    current = fixture_inputs_sha(module, case["type"], case)
    out = []
    for k in FIXTURE_INPUTS:
        got = str(recorded.get(k) or "") if k in recorded else None
        if got == current[k]:
            continue
        if k == "base_diff" and got is not None and got == base_diff_sha(module):
            continue
        out.append(k)
    return out


def encode(module: str, base: str, case: dict[str, Any], players: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """scenario.md + settlement.md → (scenario_json, expect)；插件钩子 `encode`。"""
    from core import feature_rules
    from features.shared import game_ctx
    sid, cid = case["stage_id"], case["case_id"]
    typ = ids.stage_type(sid)
    text = load_encode_text(module, sid, cid)
    model, game = _game(module, typ)
    if int(players) != game.players:
        raise DataError("游戏定义人数 %d，无 %dp 编码" % (game.players, players))
    sem = markdown.kv_table(markdown.section_text(text, "语义定义"))
    mode = registry.mode_token(sem.get("模式", ""))
    game = game_ctx.for_mode(game, mode)
    rules = feature_rules.rules(model, registry.plugin(typ)["name"])
    return registry.hook(typ, "encode")(text, sem, case, rules, game, mode, base)


def fixture_quality(scenario: dict[str, Any], expect: dict[str, Any], players: int,
                    assertion_profile: str, copies: int | None = None) -> list[str]:
    from features.shared import kb_ctx
    copies = int(copies or kb_ctx.tiles_doc().get("copies_per_tile") or 0)
    problems: list[str] = []
    init = scenario.get("initial_data") or {}
    hands = init.get("player_hands") or []
    if len(hands) != players:
        problems.append("座位数 %d ≠ %d" % (len(hands), players))
    seats = sorted(int(h.get("seat", -1)) for h in hands)
    if seats != list(range(players)):
        problems.append("座位不合法: %s" % seats)
    total = sum(len(h.get("cards") or []) for h in hands) + len(init.get("wall") or [])
    counts: dict[int, int] = {}
    for h in hands:
        for c in h.get("cards") or []:
            counts[int(c)] = counts.get(int(c), 0) + 1
    for c in init.get("wall") or []:
        counts[int(c)] = counts.get(int(c), 0) + 1
    over = sorted(k for k, v in counts.items() if v > copies)
    if over:
        problems.append("牌数守恒失败（单张超 %d）: %s" % (copies, over[:5]))
    if total <= 0:
        problems.append("牌数为 0")
    if assertion_profile in ("window", "no_window", "reject") and not expect.get("actions"):
        problems.append("%s 档 expect.actions 为空（无可断言项）" % assertion_profile)
    if str(expect.get("assertion_profile") or "") != str(assertion_profile or ""):
        problems.append("expect.assertion_profile=%s ≠ %s" % (expect.get("assertion_profile"), assertion_profile))
    return problems

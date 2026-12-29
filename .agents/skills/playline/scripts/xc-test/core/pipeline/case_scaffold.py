# -*- coding: utf-8 -*-
"""4-case 脚手架：基座全覆盖 + 派生维表（baseline / fan-match / assets 差异）。

Skill 仍定写序与禁止项；本模块只做可机械完成的表行，避免 Agent 手填漏卡 / 盲目 new。
"""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from core import artifacts, paths, type_plugins
from core.pipeline import docs, gates, ids
from features.shared import scaffold_rules

CASE_HEAD = "| " + " | ".join(docs.CASE_COLUMNS) + " |\n|" + " --- |" * len(docs.CASE_COLUMNS) + "\n"
DIM_RANK = {"FLOW": 0, "POS": 1, "WIN": 2, "MULTI": 3, "BND": 4, "NEG": 5}


class ScaffoldError(RuntimeError):
    pass


def module_deltas(ctx: gates.Ctx) -> list[dict[str, Any]]:
    return scaffold_rules.module_deltas(ctx)


def stage_change_text(ctx: gates.Ctx, sid: str) -> str:
    return scaffold_rules.stage_change_text(ctx, sid)


# compute 失败时置位；write() 带回 tips，禁止默默当新鲜建议
_FAN_MATCH_STALE: dict[str, str] = {}


def _fan_match_map(module: str) -> dict[str, dict[str, str]]:
    """优先现场 compute；失败则读已落盘 fan-match.json，并记 stale tip。"""
    from core.pipeline import fan_match
    doc: dict[str, Any] = {}
    _FAN_MATCH_STALE.pop(module, None)
    try:
        doc = fan_match.compute(module)
    except Exception as exc:  # noqa: BLE001
        doc = artifacts.read_json_or(paths.design_runtime(module, "3-req", "fan-match.json"), {}) or {}
        _FAN_MATCH_STALE[module] = "fan-match compute 失败，沿用磁盘旧建议（勿默默当新鲜）: %s" % str(exc)[:120]
    out: dict[str, dict[str, str]] = {}
    for row in doc.get("rows") or []:
        rid = row.get("req_id")
        if not rid:
            continue
        sug = row.get("suggestion") or ""
        ref = row.get("kb_ref") or ""
        diff = row.get("diff_text") or ""
        if sug in ids.KB_MATCH:
            out[str(rid)] = {
                "match": sug,
                "kb_ref": ref if sug != "new" else "",
                "diff_text": "" if diff in ("", "—") else diff,
            }
    return out


def _kb_source_row(seed: dict[str, str], ctx: gates.Ctx) -> dict[str, str]:
    """派生种子 exact → 基座/复用行（阶段/锚点/based_on 清空）。"""
    ref = str(seed.get("kb_ref") or "").strip()
    row = ctx.kb_row(ref) if ref else None
    own = bool(row and str(row.get("base") or "") in set(ctx.inventory_bases()))
    return {
        "case_id": ref, "source": "基座" if own else "复用", "status": "in",
        "req_id": seed.get("req_id") or "—", "type": seed.get("type") or "",
        "stage_id": "—", "anchor": "—", "name": seed.get("name") or ref,
        "condition": seed.get("condition") or "—", "dimension": seed.get("dimension") or "POS",
        "based_on": "—", "kb_match": "exact", "kb_ref": ref or "—",
        "comp_diff": seed.get("comp_diff") or "—",
        "change": "—", "basis": "—",
    }


def split_derived_kb_seeds(
    base_rows: list[dict[str, str]], der_rows: list[dict[str, str]], ctx: gates.Ctx,
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[str]]:
    """exact 有卡种子迁入 base；new 留派生。若表上仍写 adapt 一律改 new。返回 (base, derived, tips)。"""
    tips: list[str] = []
    keep_der: list[dict[str, str]] = []
    extra: list[dict[str, str]] = []
    by_ref = {str(r.get("kb_ref") or r.get("case_id")): r for r in base_rows}
    for seed in der_rows:
        match = seed.get("kb_match") or ""
        ref = str(seed.get("kb_ref") or "").strip()
        if match == "adapt":
            fixed = dict(seed)
            fixed["kb_match"] = "new"
            if ref and ref not in ("—", "-", "无"):
                if fixed.get("based_on") in ("", "—", "-", None):
                    fixed["based_on"] = ref
                fixed["kb_ref"] = "—"
            tips.append("%s：adapt 已废除 → 已改 new（可 based_on）" % seed.get("req_id"))
            keep_der.append(fixed)
            continue
        if match == "exact" and ref and ref not in ("—", "-", "无"):
            promoted = _kb_source_row(seed, ctx)
            key = promoted["kb_ref"]
            existing = by_ref.get(key)
            if existing:
                existing["status"] = "in"
                if seed.get("req_id") and seed["req_id"] not in ("—", ""):
                    existing["req_id"] = seed["req_id"]
                tips.append("%s：有卡 → 已挂 base（覆盖须改基座/复用）" % seed.get("req_id"))
            else:
                extra.append(promoted)
                by_ref[key] = promoted
                tips.append("%s：有卡 → 写入 base（覆盖须改基座/复用）" % seed.get("req_id"))
            continue
        keep_der.append(seed)
    return base_rows + extra, keep_der, tips


def _needs_module_rewrite(card: dict[str, Any], deltas: list[dict[str, Any]],
                      module: str = "") -> dict[str, str] | None:
    return scaffold_rules.needs_module_rewrite(card, deltas, module=module)


def _tail_num(case_id: str) -> str:
    import re
    matched = re.search(r"(\d+)$", str(case_id or ""))
    return matched.group(1) if matched else ""


def _covered_parents(ctx: gates.Ctx) -> set[str]:
    """本游戏库已有同名功能项时，对应父卡不再出 -M 行。

    对得上的两种情况：编号末段相同，或功能项写在父卡标题里。对上多张时不猜。
    """
    from adapters.kb import split_name_function
    games = []
    for row in ctx.kb_cases():
        if str(row.get("base") or "") != ctx.module or not row.get("case_id"):
            continue
        name, fn = split_name_function(str(row.get("use") or ""))
        if fn:
            games.append((row, name, fn))
    if not games:
        return set()
    out: set[str] = set()
    for parent in ctx.base_cards():
        if str(parent.get("base") or "") == ctx.module:
            continue
        pname, _fn = split_name_function(str(parent.get("use") or ""))
        if not pname or pname == "—":
            continue
        blob = str(parent.get("summary") or "")
        pnum = _tail_num(str(parent.get("case_id") or ""))
        hits: list[tuple[int, dict]] = []
        for row, name, fn in games:
            if name != pname or str(row.get("feature") or "") != str(parent.get("feature") or ""):
                continue
            gnum = _tail_num(str(row.get("case_id") or ""))
            if pnum and gnum == pnum:
                hits.append((2, row))
            elif fn in blob:
                hits.append((1, row))
        if not hits:
            continue
        best = max(score for score, _row in hits)
        chosen = [row for score, row in hits if score == best]
        if len(chosen) == 1:
            out.add(str(parent["case_id"]))
    return out


def _superseded(ctx: gates.Ctx) -> set[str]:
    """父卡不再单独出基座行：本模块卡写了镜像自，或本游戏库已有同名功能项。"""
    out: set[str] = set()
    for row in ctx.kb_cases():
        if str(row.get("base") or "") != ctx.module:
            continue
        mir = str(row.get("mirror_of") or "")
        if "/" in mir:
            out.add(mir.split("/", 1)[1])
    out |= _covered_parents(ctx)
    return out


def use_matches(card_use: str, stage_use: str) -> bool:
    """同名且同功能才对上。只同名、功能项不同的卡不拿来顶这个用途。

    阶缺口用途可含多段（全角/半角分号分隔，如漏碰；吃次禁张）；卡对上任一段即命中。
    """
    from adapters.kb import same_name_and_function
    card = str(card_use or "").strip()
    stage = str(stage_use or "").strip()
    if not card or not stage:
        return False
    if same_name_and_function(card, stage):
        return True
    parts = [p.strip() for p in stage.replace(";", "；").split("；") if p.strip()]
    if len(parts) <= 1:
        return False
    return any(same_name_and_function(card, part) for part in parts)


def gap_use(ctx: gates.Ctx, sid: str) -> str:
    """缺口行上的本阶用途。没有挂卡时，用它去对登记表的用例维度。"""
    from core import kb_catalog
    feature = ids.TYPE_FEATURE.get(ids.stage_type(sid)) or ""
    if not feature:
        return ""
    bases = list(ctx.inventory_bases())
    if ctx.base and ctx.base not in bases:
        bases.append(ctx.base)
    for base in bases:
        doc = kb_catalog.ladder_map(paths.base_dir(base) / feature)
        for gap in doc.get("gaps") or []:
            if str(gap.get("stage_id") or "") == sid and str(gap.get("use") or "").strip():
                return str(gap["use"]).strip()
    return ""


def _boundary_ok(raw: str, dim: str) -> bool:
    from core import kb_catalog
    text = str(raw or "").strip()
    if not text:
        return True
    if text == dim:
        return True
    mapped = kb_catalog._LADDER_READ["boundary"].get(text, text)
    if mapped == dim:
        return True
    # 挂阶表常把摸打/同窗基准例写成正向；需求维用 FLOW / WIN
    if dim in ("FLOW", "WIN") and mapped in ("POS", "正向", dim):
        return True
    return False


def card_for_dim(ctx: gates.Ctx, sid: str, dim: str) -> str:
    """本阶可引用卡（本模块优先）：挂阶 active → 同阶已挂 → 缺口用途对未挂/data 卡。

    有阶用途（gap_use）时，挂阶卡也须同名同功能，避免错卡 exact。
    """
    def _pref(rows: list[dict[str, Any]]) -> str:
        rows = [r for r in rows if r.get("case_id") and r.get("kb_path")]
        rows.sort(key=lambda r: (str(r.get("base")) != ctx.module, not r.get("standard_example")))
        return str(rows[0]["case_id"]) if rows else ""

    def _use_ok(row: dict[str, Any], use: str) -> bool:
        if not use:
            return True
        card_use = str(row.get("use") or "").strip()
        if not card_use:
            return True  # 无用途列时不挡挂阶卡
        return use_matches(card_use, use)

    use = gap_use(ctx, sid)
    hits = [r for r in ctx.kb_cases()
            if r.get("stage_id") == sid and r.get("map_status") == "active"
            and _boundary_ok(str(r.get("boundary") or ""), dim)
            and _use_ok(r, use)]
    got = _pref(hits)
    if got:
        return got
    # 同阶已登记但未标 active（含未挂行带 stage_id）
    hung = [r for r in ctx.kb_cases()
            if r.get("stage_id") == sid and _boundary_ok(str(r.get("boundary") or ""), dim)
            and _use_ok(r, use)]
    got = _pref(hung)
    if got:
        return got
    if not use:
        return ""
    matched = [r for r in ctx.kb_cases()
               if r.get("kb_path") and r.get("case_id")
               and not (r.get("stage_id") and r.get("stage_id") != sid and r.get("map_status") == "active")
               and _boundary_ok(str(r.get("boundary") or ""), dim)
               and use_matches(str(r.get("use") or ""), use)]
    return _pref(matched)


def _card_dim(card: dict[str, Any]) -> str:
    """卡边界 → 冻结维度；无边界时默认 POS。"""
    from core import kb_catalog
    raw = str(card.get("boundary") or "").strip()
    if raw in ids.DIMENSIONS:
        return raw
    mapped = kb_catalog._LADDER_READ["boundary"].get(raw, "")
    return mapped if mapped in ids.DIMENSIONS else "POS"


def scaffold_base_rows(ctx: gates.Ctx) -> list[dict[str, str]]:
    deltas = module_deltas(ctx)
    rows: list[dict[str, str]] = []
    rank = {base: i for i, base in enumerate(ctx.inventory_bases())}
    skip = _superseded(ctx)
    for card in sorted(ctx.base_cards(), key=lambda r: (
            rank.get(str(r.get("base")), len(rank)), r.get("feature") or "", r["case_id"])):
        ref = str(card["case_id"])
        if ref in skip:
            continue
        typ = ids.TYPES[ids.FEATURE_TYPE[card["feature"]]]
        dim = _card_dim(card)
        name = (card.get("summary") or ref).replace("|", "/")[:40]
        # 库存行只 exact：模块规则差分 ≠ 同名同功能，对应需求走派生 new（可 based_on 本卡）
        delta = _needs_module_rewrite(card, deltas, ctx.module)
        basis = "—"
        if delta:
            basis = "模块差分须派生 new（可 based_on %s）" % ref
        rows.append({
            "case_id": ref, "source": "基座", "status": "in", "req_id": "—",
            "type": typ, "stage_id": "—", "anchor": "—", "name": name, "condition": "—",
            "dimension": dim, "based_on": "—", "kb_match": "exact", "kb_ref": ref,
            "comp_diff": "—", "change": "—", "basis": basis,
        })
    return rows


def bind_kb_coverage_reqs(base_rows: list[dict[str, str]], ctx: gates.Ctx) -> list[str]:
    """不挂阶的基座/复用需求：按 fan-match / 同名 waived 挂阶卡，把 REQ_ID·维度挂到 base 行。"""
    tips: list[str] = []
    fan_map = _fan_match_map(ctx.module)

    def _rows_for_ref(ref: str) -> list[dict[str, str]]:
        return [r for r in base_rows if str(r.get("kb_ref") or "") == ref]

    def _bind(ref: str, req_id: str, dim: str, *, match: str = "") -> bool:
        ref = str(ref or "").strip()
        if not ref:
            return False
        # 1) 未挂 REQ 的现有行（不覆盖已有 exact/new 判定）
        for row in _rows_for_ref(ref):
            cur = str(row.get("req_id") or "").strip()
            if cur in ("", "—", "-", req_id):
                row["req_id"] = req_id
                if dim in ids.DIMENSIONS:
                    row["dimension"] = dim
                return True
        # 2) 同父卡已被别的需求占用 → 提示走派生 new
        existing = _rows_for_ref(ref)
        if existing:
            tips.append("%s：父卡 %s 已被占用，功能不同须派生 new（based_on=%s）"
                        % (req_id, ref, ref))
            return False
        return False

    def _bind_by_function(req_name: str, req_id: str, dim: str) -> bool:
        """本游未挂行：名称/摘要含需求功能项则挂上（维度须一致，避免同名多卡串维）。"""
        if not req_name:
            return False
        for row in base_rows:
            cur = str(row.get("req_id") or "").strip()
            if cur not in ("", "—", "-"):
                continue
            row_dim = str(row.get("dimension") or "").strip()
            if dim in ids.DIMENSIONS and row_dim in ids.DIMENSIONS and row_dim != dim:
                continue
            blob = "%s %s" % (row.get("name") or "", row.get("case_id") or "")
            if req_name in blob:
                row["req_id"] = req_id
                if dim in ids.DIMENSIONS:
                    row["dimension"] = dim
                return True
        return False

    for req in ctx.reqs:
        if req["status"] != "in":
            continue
        cov = ids.SOURCES.get(req["coverage"], req["coverage"])
        if cov not in ids.KB_SOURCES:
            continue
        if req.get("stage_ids"):
            continue  # 挂阶需求由派生种子路径覆盖
        dims = list(req.get("dimensions") or ["POS"])
        name = str(req.get("name") or "").strip()
        hint = fan_map.get(req["req_id"]) or {}
        bound = 0
        # 先本游功能名命中（YN-FAN-GANG_WUMEIHUA 等）
        dim0 = dims[0] if dims else "POS"
        if _bind_by_function(name, req["req_id"], dim0):
            bound += 1
        if bound < len(dims) and hint.get("kb_ref"):
            if _bind(str(hint["kb_ref"]), req["req_id"], dim0,
                     match=str(hint.get("match") or "")):
                bound += 1
        if bound < len(dims):
            stages: list[str] = []
            for other in ctx.reqs:
                if other["status"] != "waived":
                    continue
                if str(other.get("name") or "").strip() != name:
                    continue
                stages.extend(other.get("stage_ids") or [])
            for dim in dims:
                if any(c.get("req_id") == req["req_id"] and c.get("dimension") == dim
                       for c in base_rows):
                    continue
                picked = ""
                for sid in stages:
                    picked = card_for_dim(ctx, sid, dim)
                    if picked:
                        break
                    if dim in ("FLOW", "POS", "WIN"):
                        bl = ctx.baseline(sid)
                        if bl and bl.get("case_id"):
                            picked = str(bl["case_id"])
                    if not picked and dim in ("BND", "NEG") and sid == scaffold_rules.chi_stage_id():
                        # 吃阶无窗（非上家不可吃）：旧 NEG / 现 BND 同一张卡
                        neg = scaffold_rules.neg_chi_kb_ref(ctx)
                        if neg:
                            picked = neg
                    if picked:
                        break
                if picked and _bind(picked, req["req_id"], dim):
                    bound += 1
        if bound:
            tips.append("%s：已挂 %d 维到 base-cases" % (req["req_id"], bound))
    return tips


def _seed_for_req(req: dict[str, Any], sid: str, dim: str, ctx: gates.Ctx,
                  fan_map: dict[str, dict[str, str]], *, is_anchor: bool
                  ) -> tuple[str, str, str, str]:
    """→ (kb_match, kb_ref, basis, comp_diff).

    KB 优先：同名同功能 → exact；否则 new（可 based_on 近邻）。
    """
    bl = ctx.baseline(sid)
    base_stage = ctx.stage(sid).get("base_stage") or None
    if base_stage and ctx.waived(base_stage):
        base_stage = None
    hint = fan_map.get(req["req_id"]) or {}
    match = req.get("match") or ""
    hint_m = hint.get("match") or ""
    # 表上/hint 若仍写 adapt 一律改 new；exact 优先；否则 fan-match
    if match == "adapt" or hint_m == "adapt":
        sug = "new"
    elif match == "exact" or hint_m == "exact":
        sug = "exact"
    elif match in ids.KB_MATCH:
        sug = match
    else:
        sug = hint_m if hint_m in ids.KB_MATCH else ""
    if sug == "adapt":
        sug = "new"
    ref = hint.get("kb_ref") or ""
    diff = hint.get("diff_text") or ""

    picked = card_for_dim(ctx, sid, dim)
    # 本游卡优先：仅当裁定 exact（同名同功能）时用 picked
    if picked and sug != "new":
        own = str((ctx.kb_row(picked) or {}).get("base") or "") == ctx.module
        if own or not (is_anchor and bl and dim in ("FLOW", "POS", "WIN")):
            return "exact", picked, "—", "—"

    if sug != "new" and bl and dim in ("FLOW", "POS", "WIN") and is_anchor:
        return "exact", str(bl["case_id"]), "—", "—"
    if sug != "new" and sid == scaffold_rules.chi_stage_id() and dim in ("BND", "NEG"):
        neg = scaffold_rules.neg_chi_kb_ref(ctx)
        if neg:
            return "exact", neg, "—", "—"

    if sug == "exact" and ref:
        return "exact", ref, "—", (diff or "—")
    if sug == "new":
        basis = "功能不同或无同名同功能，派生 new"
        if ref and ctx.kb_row(ref):
            basis = "功能不同，派生 new（可 based_on %s）" % ref
        elif diff and diff not in ("", "—", "-"):
            basis = "组合有差→new（%s）" % diff
        use = gap_use(ctx, sid)
        if use and basis.startswith("功能不同或无"):
            basis = use
        return "new", "—", basis, diff or "—"
    if ref and ctx.kb_row(ref):
        return "exact", ref, "—", (diff or "—")

    use = gap_use(ctx, sid)
    if use:
        return "new", "—", use, diff or "—"
    if is_anchor and not base_stage and not bl:
        return "new", "—", "无可用知识库卡，按本阶必须看见自设计", diff or "—"
    return "new", "—", "待 Agent 自设计（派生 new）", diff or "—"


def scaffold_derived_rows(ctx: gates.Ctx) -> list[dict[str, str]]:
    fan_map = _fan_match_map(ctx.module)
    stage_dims: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for r in ctx.reqs:
        if r["status"] != "in":
            continue
        cov = ids.SOURCES.get(r["coverage"], r["coverage"])
        if cov != "derived":
            continue
        for sid in r["stage_ids"]:
            if not ctx.enabled(sid) or ids.is_batch(sid):
                continue
            for dim in r["dimensions"]:
                stage_dims[sid].append((r["req_id"], dim, r.get("name") or r["req_id"]))

    enabled = set(stage_dims)
    indeg = {s: 0 for s in enabled}
    edges: dict[str, list[str]] = defaultdict(list)
    for s in enabled:
        bs = ctx.stage(s).get("base_stage")
        if bs and bs in enabled:
            edges[bs].append(s)
            indeg[s] += 1
    q = deque([s for s in enabled if indeg[s] == 0])
    order: list[str] = []
    while q:
        u = q.popleft()
        order.append(u)
        for v in edges[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    for s in enabled:
        if s not in order:
            order.append(s)

    anchor_of: dict[str, str] = {}
    rows: list[dict[str, str]] = []
    req_by_id = {r["req_id"]: r for r in ctx.reqs}

    for sid in order:
        items = sorted(stage_dims[sid], key=lambda x: (DIM_RANK.get(x[1], 9), x[0]))
        typ = ids.TYPES[ids.stage_type(sid)]
        base_stage = ctx.stage(sid).get("base_stage") or None
        counters: dict[str, int] = defaultdict(int)
        first = True
        for req_id, dim, rname in items:
            counters[dim] += 1
            cid = "%s-%s-%02d" % (sid, dim, counters[dim])
            is_anchor = first
            first = False
            if is_anchor:
                anchor_of[sid] = cid

            req = req_by_id[req_id]
            if is_anchor:
                kb_match, kb_ref, basis, comp = _seed_for_req(
                    req, sid, dim, ctx, fan_map, is_anchor=True)
                if base_stage and base_stage in anchor_of:
                    based = anchor_of[base_stage]
                elif base_stage and ctx.baseline(base_stage):
                    based = str(ctx.baseline(base_stage)["case_id"])
                else:
                    based = "—"
                if (kb_match == "new" and based != "—" and "待 Agent" not in basis
                        and basis != gap_use(ctx, sid)):
                    basis = "待 Agent 自设计（派生 new；基于阶锚点）"
                if not base_stage and kb_match == "exact":
                    based = "—"
            else:
                based = anchor_of[sid]
                kb_match, kb_ref, basis, comp = _seed_for_req(
                    req, sid, dim, ctx, fan_map, is_anchor=False)

            name = ("%s-%s" % (rname, ids.DIM_LABEL.get(dim, dim)))[:36]
            if ids.stage_type(sid) != type_plugins.fan_type():
                comp = "—"
            change = "—"
            if kb_match == "new" and basis == gap_use(ctx, sid):
                change = basis
            rows.append({
                "case_id": cid, "source": "派生", "status": "in", "req_id": req_id,
                "type": typ, "stage_id": sid, "anchor": "是" if is_anchor else "否",
                "name": name, "condition": "—", "dimension": dim,
                "based_on": based, "kb_match": kb_match, "kb_ref": kb_ref or "—",
                "comp_diff": comp or "—", "change": change, "basis": basis,
            })
    return rows


def _line(row: dict[str, str]) -> str:
    cols = ("case_id", "source", "status", "req_id", "type", "stage_id", "anchor", "name",
            "condition", "dimension", "based_on", "kb_match", "kb_ref", "comp_diff", "change", "basis")
    shown = dict(row)
    shown["kb_match"] = ids.kb_match_label(row.get("kb_match", ""))
    shown["dimension"] = ids.show(row.get("dimension", ""), ids.DIM_LABEL)
    shown["status"] = ids.show(row.get("status", ""), ids.CASE_STATUS_LABEL)
    shown["name"] = ids.label_dim_suffix(row.get("name", ""))
    return "| " + " | ".join(shown[k] for k in cols) + " |"


def render(base_rows: list[dict[str, str]], der_rows: list[dict[str, str]]) -> tuple[str, str]:
    base_md = "# 基座 / 复用用例\n\n" + CASE_HEAD + "\n".join(_line(r) for r in base_rows) + ("\n" if base_rows else "")
    der_md = "# 派生用例\n\n" + CASE_HEAD + "\n".join(_line(r) for r in der_rows) + ("\n" if der_rows else "")
    return base_md, der_md


def write(module: str, *, force: bool = False) -> dict[str, Any]:
    """写入 base-cases.md + derived-cases.md。已存在且非 force → ScaffoldError。"""
    base_path, der_path = paths.base_cases_md(module), paths.derived_cases_md(module)
    legacy = paths.cases_md(module)
    if legacy.is_file():
        raise ScaffoldError("存在旧布局 cases.md，先迁移或删除后再 scaffold")
    if not force and (base_path.is_file() or der_path.is_file()):
        raise ScaffoldError("4-case 已存在；覆盖请加 --force")
    ctx = gates.Ctx(module)
    if ctx.req_problems:
        raise ScaffoldError("3-req 解析失败: %s" % "；".join(ctx.req_problems[:3]))
    # Ctx 在无 4-case 时 case_problems 含缺失——scaffold 前可忽略
    base_rows = scaffold_base_rows(ctx)
    der_rows = scaffold_derived_rows(ctx)
    base_rows, der_rows, promote_tips = split_derived_kb_seeds(base_rows, der_rows, ctx)
    bind_tips = bind_kb_coverage_reqs(base_rows, ctx)
    tips = list(promote_tips) + list(bind_tips)
    stale = _FAN_MATCH_STALE.get(module)
    if stale:
        tips.append(stale)
    base_md, der_md = render(base_rows, der_rows)
    artifacts.write_text(base_path, base_md)
    artifacts.write_text(der_path, der_md)
    return {
        "module": module,
        "base_rows": len(base_rows),
        "derived_rows": len(der_rows),
        "deltas": [d["id"] for d in module_deltas(ctx)],
        "paths": [str(base_path), str(der_path)],
        "tips": tips,
    }

# -*- coding: utf-8 -*-
"""六闸机械校验，写各层 check.json / status.json / coverage.json。

语义（归属、排除、知识库匹配、造数）不在此判断；只核对 Agent 写下的内容是否合规、一致、未过期。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from core import artifacts, paths, registry, spec_quality_data, type_plugins
from core.pipeline import docs, ids, ladder_list, state as state_mod


# ── 上下文 ────────────────────────────────────────────────────────────────

class Ctx:
    def __init__(self, module: str):
        self.module = str(module)
        self.ladder = artifacts.read_yaml_or(paths.sources(module, "ladder.yaml"), None) or {}
        self.by_id = {s["id"]: s for s in self.ladder.get("stages") or []}
        self.module_doc = artifacts.read_yaml_or(paths.sources(module, "module.yaml"), None) or {}
        self.catalog = artifacts.read_json_or(paths.sources(module, "kb-catalog.json"), {}) or {}
        self.base = str(self.module_doc.get("base") or "")
        self.players = [int(x) for x in (self.module_doc.get("players") or [4])]
        self.state = read_state(module)
        self.common = docs.read_common(module)
        self.assets = artifacts.read_yaml_or(paths.sources(module, "assets.yaml"), None) or {}
        self.module_rule = dict(self.assets.get("rules") or {})
        self.base_diff, self.base_diff_problems = docs.read_base_diff(module)
        self.reqs, self.req_problems = docs.read_requirements(module)
        self.all_cases, self.case_problems = docs.read_cases(module)
        self.cases = [c for c in self.all_cases if c["case_status"] != "excluded"]
        self.cases_by_id = {c["case_id"]: c for c in self.cases}
        for c in self.all_cases:
            # 基座/复用 + 派生 exact：凡有 kb_ref 都解析 kb_path（供从 KB 出稿）
            if c.get("kb_ref") and str(c.get("kb_ref")) not in ("", "—", "-", "无"):
                c["kb_path"] = (self.kb_row(c["kb_ref"]) or {}).get("kb_path")
        for typ, bid in ids.BATCH_IDS.items():
            self.by_id[bid] = {"id": bid, "type": typ, "status": "enabled", "class_id": "kb", "subclass_id": None,
                               "name": "知识库批次（基座 + 复用）", "requires": [], "base_stage": None,
                               "batch": True}

    def stage(self, sid: str) -> dict[str, Any]:
        return self.by_id.get(sid) or {}

    def enabled(self, sid: str) -> bool:
        return self.stage(sid).get("status") == "enabled"

    def stage_cases(self, sid: str) -> list[dict[str, Any]]:
        return [c for c in self.cases if c["stage_id"] == sid]

    def waived(self, sid: str) -> bool:
        """阶在本模块不做：未启用，或需求 waived 挂此阶（主阶或其余挂阶，逐阶计）且无用例。"""
        if not self.enabled(sid):
            return True
        hit = sid in waived_stage_ids(self.reqs)
        return hit and not self.stage_cases(sid)

    def kb_cases(self) -> list[dict[str, Any]]:
        return [r for r in self.catalog.get("cases") or [] if r.get("case_id")]

    def inventory_bases(self) -> list[str]:
        """库存链：模块自己有知识库（extends 父库）时从模块走到父库，否则用 module.yaml 的 base。父库在前。"""
        from adapters import kb as kb_ad
        leaf = self.module if kb_ad.load_test_config(self.module) else self.base
        if not leaf:
            return []
        return [str(x) for x in kb_ad.resolve_chain(leaf)]

    def baseline(self, sid: str) -> dict[str, Any] | None:
        """当前基座的基准例优先；没有时用链上父库的基准例。"""
        for base in reversed(self.inventory_bases()):
            for row in self.kb_cases():
                if (str(row.get("base")) == base and row.get("stage_id") == sid
                        and row.get("standard_example") and row.get("map_status") == "active"
                        and row.get("kb_path")):
                    return row
        return None

    def kb_bases(self) -> list[str]:
        """kb_ref 允许的基座：库存链 + 其余游戏库（供 reuse；D37）。链以当前 extends 为准。"""
        from adapters import kb as kb_ad
        out = list(self.inventory_bases())
        if self.base and self.base not in out:
            out.append(self.base)
        for b in kb_ad.other_bases(self.base):
            if b not in out:
                out.append(b)
        return out

    def kb_row(self, ref: str) -> dict[str, Any] | None:
        return next((r for r in self.kb_cases() if str(r.get("case_id")) == ref and r.get("kb_path")), None)

    def base_cards(self) -> list[dict[str, Any]]:
        """基座全覆盖范围：库存链上的基座、启用类型、有卡的全部知识库用例。"""
        feats = set(self.module_doc.get("features") or registry.names())
        bases = set(self.inventory_bases())
        return [r for r in self.kb_cases() if str(r.get("base")) in bases and r.get("kb_path")
                and r.get("feature") in feats]

    def kb_ref_problem(self, ref: str) -> str:
        rows = [r for r in self.kb_cases() if str(r.get("case_id")) == ref and r.get("kb_path")]
        if not rows:
            return "kb_ref 不在 kb-catalog.json: %s" % ref
        bases = self.kb_bases()
        if not any(str(r.get("base")) in bases for r in rows):
            return "kb_ref %s 属基座 %s，不在本模块基座 %s" % (
                ref, "、".join(sorted({str(r.get("base")) for r in rows})), "、".join(bases))
        return ""

    def plan_stages(self) -> list[str]:
        doc = artifacts.read_yaml_or(paths.design_runtime(self.module, "5-plan", "order.yaml"), None) or {}
        return [r["stage_id"] for r in doc.get("order") or []]

    def stage_exec(self, sid: str) -> str:
        return state_mod.stage_exec(self.state, sid)

    def case_exec(self, cid: str) -> str:
        return state_mod.case_exec(self.state, cid)

    def based_on_chain(self, cid: str) -> list[str]:
        """cid 的 based_on 逐级上溯（不含自身；成环即停）。"""
        chain: list[str] = []
        cur = (self.cases_by_id.get(cid) or {}).get("based_on")
        while cur and cur in self.cases_by_id and cur not in chain and cur != cid:
            chain.append(cur)
            cur = self.cases_by_id[cur].get("based_on")
        return chain


def read_state(module: str) -> dict[str, Any]:
    """设计面只读验证面执行态。"""
    return artifacts.read_json_or(paths.state_path(module), {}) or {}


def ladder_row_sha(ctx: Ctx, sid: str) -> str:
    row = {k: ctx.stage(sid).get(k) for k in ("id",) + ladder_list.FIELDS}
    return artifacts.sha256_text(artifacts.dumps_readable(row))


def _check(gate: str, scope: str, items: list[dict[str, Any]], inputs: list[Path]) -> dict[str, Any]:
    if any(i["status"] == "fail" for i in items):
        status = "fail"
    elif any(i["status"] == "pending" for i in items):
        status = "pending"
    else:
        status = "pass"
    return {"gate": gate, "scope": scope, "status": status,
            "inputs_sha256": {str(p.relative_to(paths.ROOT)) if p.is_absolute() and paths.ROOT in p.parents else str(p):
                              artifacts.sha256_file(p) for p in inputs if p.is_file()},
            "items": [i for i in items if i["status"] != "pass"]}


INFO = "info"  # 只提示：留在 items，不影响闸状态（fail / pending 才影响）


def _item(id_: str, rule: str, status: str, detail: str = "", stage: str | None = None) -> dict[str, Any]:
    item = {"id": id_, "rule": rule, "status": status, "detail": detail}
    if stage:
        item["stage"] = stage
    return item


# ── req_ready ────────────────────────────────────────────────────────────

def gate_req(ctx: Ctx) -> tuple[dict[str, Any], dict[str, Any]]:
    """(_common check, 3-req check)。"""
    citems: list[dict[str, Any]] = []
    if not ctx.by_id:
        citems.append(_item("1-sources", "ladder", "fail", "1-sources/ladder.yaml 缺失（先跑 sources）"))
    citems += [_item("2-common", "files", "fail", p) for p in ctx.common["problems"]]
    seen: set[str] = set()
    for row in ctx.common["rows"]:
        rid = row.get("ID", "")
        prefix = docs.COMMON_PREFIX[row["file"]]
        if not ids.COMMON_RE.match(rid) or not rid.startswith(prefix + "-"):
            citems.append(_item(rid or "?", "id", "fail", "%s.md 行 ID 须为 %s-*" % (row["file"], prefix)))
        if rid in seen:
            citems.append(_item(rid, "unique", "fail", "ID 重复"))
        seen.add(rid)
        if ids.is_empty(row.get("来源", "")):
            citems.append(_item(rid, "source", "fail", "来源为空"))
        st_raw = row.get("状态")
        if st_raw is not None and row["file"] != "config":
            st = ids.human_token(str(st_raw).strip(), ids.REQ_STATUS_LABEL)
            if st not in ids.COMMON_STATUS:
                citems.append(_item(rid, "status", "fail", "状态非法: %s（纳入 / 不做）" % st_raw))
    mode_key = registry.mode_config_key(ctx.assets.get("game_def"))
    for row in docs.test_value_rows(ctx.common):
        citems += [_item(row.get("ID") or "?", "test_value", "fail", p)
                   for p in docs.test_value_problems(row, ctx.module_rule, mode_key)]
    citems += capability_switch_test_value_items(ctx, _item)
    hup = {r.get("ID") for r in ctx.common["rows"] if r["file"] == "hu-prereq"}
    common_inputs = list(ctx.common["files"].values())
    common_check = _check("req_ready", "2-common", citems, common_inputs)

    items: list[dict[str, Any]] = [_item("3-req", "parse", "fail", p) for p in ctx.req_problems]
    seen = set()
    for r in ctx.reqs:
        rid = r["req_id"]
        parsed = ids.parse_req_id(rid)
        keyed = ids.parse_req_key(rid)
        if not parsed and not keyed:
            items.append(_item(rid or "?", "id", "fail", "REQ_ID 须为 REQ-{主阶段ID}-{nn} 或 REQ-{类型}-{键}-{nn}"))
        if keyed and keyed[0] != r["type"]:
            items.append(_item(rid, "type", "fail", "REQ_ID 类型段 %s ≠ 类型列 %s" % (keyed[0], r["type"])))
        if rid in seen:
            items.append(_item(rid, "unique", "fail", "REQ_ID 重复"))
        seen.add(rid)
        if r["status"] not in ids.REQ_STATUS:
            items.append(_item(rid, "status", "fail", "状态非法: %s（in / waived / unstaged）" % r["status"]))
        if r["status"] == "waived" and ids.is_empty(r["source"]):
            items.append(_item(rid, "waived", "fail", "waived 须写依据（来源列）"))
        items += [x for _, fn in registry.all_hooks("req_row_items") for x in fn(r, _item)]
        cov = ids.SOURCES.get(r["coverage"], r["coverage"])
        if r["status"] == "waived":
            if cov:
                items.append(_item(rid, "coverage", "fail", "waived 覆盖写 —"))
        elif cov not in ids.SOURCES.values():
            items.append(_item(rid, "coverage", "fail", "覆盖须为 基座/复用/派生: %s" % (r["coverage"] or "—")))
        elif r["status"] == "unstaged" and cov != "derived":
            items.append(_item(rid, "coverage", "fail", "待挂阶只用于派生"))
        if cov in ids.KB_SOURCES and r["status"] == "in":
            if r["stage_ids"] or r["unstaged"]:
                items.append(_item(rid, "stage", "fail", "覆盖=%s 不挂阶（阶段ID 写 —）" % r["coverage"]))
            if parsed:
                items.append(_item(rid, "id", "fail", "不挂阶需求须用键形 REQ-{类型}-{键}-{nn}"))
            bad_dim = [d for d in r["dimensions"] if d not in ids.DIMENSIONS]
            if bad_dim:
                items.append(_item(rid, "dimension", "fail", "维度不在冻结枚举: %s" % bad_dim))
            continue
        if r["unstaged"] != (r["status"] == "unstaged"):
            items.append(_item(rid, "unstaged", "fail", "阶段ID「%s」与状态 unstaged 须同时出现" % ids.UNSTAGED))
        if r["unstaged"]:
            if parsed:
                items.append(_item(rid, "id", "fail", "待挂阶需求须用键形 REQ-{类型}-{键}-{nn}"))
            if not r["suggest"]:
                items.append(_item(rid, "suggest", "fail", "待挂阶须写挂阶建议（新阶提案或映射现有阶）"))
            items.append(_item(rid, "unstaged", "warn", "待挂阶：%s" % (r["suggest"] or "—")))
            continue
        if not r["stage_ids"]:
            if r["status"] != "waived" or parsed:
                items.append(_item(rid, "stage", "fail", "阶段ID 为空（无阶只允许键形 waived 或待挂阶）"))
            continue
        main = r["stage_ids"][0]
        if parsed and parsed[0] != main:
            items.append(_item(rid, "main_stage", "fail", "REQ_ID 主阶段 %s ≠ 阶段ID 首值 %s" % (parsed[0], main)))
        for sid in r["stage_ids"]:
            prob = ids.stage_id_problem(sid)
            if prob:
                items.append(_item(rid, "stage", "fail", prob))
                continue
            st = ctx.stage(sid)
            if not st:
                items.append(_item(rid, "stage", "fail", "阶段不在阶梯清单: %s" % sid))
            elif not ctx.enabled(sid):
                items.append(_item(rid, "deferred", "fail", "禁用套阶段不入表: %s" % sid))
        st = ctx.stage(main)
        if st:
            if r["type"] != ids.stage_type(main):
                items.append(_item(rid, "type", "fail", "类型 %s ≠ 阶段类型 %s" % (r["type"], ids.stage_type(main))))
            # 大类必须一致；需求未写小类时不挡（兼容旧表）；写了则必须与阶梯一致。
            st_sub = st.get("subclass_id") or None
            req_sub = r["subclass_id"] or None
            cls_ok = r["class_id"] == st.get("class_id") and (req_sub is None or req_sub == st_sub)
            if not cls_ok:
                items.append(_item(rid, "class", "fail", "大类/小类须与阶梯清单一致（%s/%s）"
                                   % (st.get("class_id"), st_sub or "—")))
            bad_dim = [d for d in r["dimensions"] if d not in ids.DIMENSIONS]
            if bad_dim:
                items.append(_item(rid, "dimension", "fail", "维度不在冻结枚举: %s" % bad_dim))
            missing = [d for d in st.get("dimensions") or [] if d not in r["dimensions"]]
            if missing and r["status"] == "in":
                items.append(_item(rid, "dimension_floor", "fail", "用例维度须 ⊇ 阶梯清单维度，缺 %s" % missing))
        for token in ids.split_ids(r["condition"]):
            if token.startswith("HUP-") and token not in hup:
                items.append(_item(rid, "hup_ref", "fail", "HUP 引用不存在: %s" % token))
    items += upstream_items(ctx)
    items += [x for _, fn in registry.all_hooks("req_gate_items") for x in fn(ctx, _item)]
    items += coverage_match_items(ctx)
    items += ladder_cover_items(ctx)
    items += base_diff_items(ctx)
    items += [i for i in citems if i["status"] != "pass"]
    req_check = _check("req_ready", "3-req", items, [paths.requirements_md(ctx.module), docs.upstream_md(ctx.module),
                                                     docs.base_diff_md(ctx.module), *paths.case_table_paths(ctx.module),
                                                     paths.sources(ctx.module, "kb-catalog.json")]
                       + common_inputs
                       + [paths.sources(ctx.module, n)
                          for n in ("ladder.yaml", "taxonomy.yaml", "arch.yaml", "spec.yaml", "assets.yaml")])
    return common_check, req_check


def ladder_cover_items(ctx: Ctx) -> list[dict[str, Any]]:
    """阶梯完整性：本模块启用类型的每个启用阶须有去向。

    去向 = 需求「阶段ID」列写了它（in / waived / unstaged 任一；unstaged 看挂阶建议），
    或 base-cases.md 知识库来源 in 用例的卡映射到它且维度 ⊇ 阶维度。缺维度 / 无去向 → fail；
    卡可映射但 base-cases.md 尚无行 → pending。
    """
    feats = set(ctx.module_doc.get("features") or registry.names())
    named: set[str] = set()
    for r in ctx.reqs:
        named.update(r["stage_ids"])
        if r["unstaged"]:
            named.update(s for s in ctx.by_id if ids.cites(r["suggest"], s))
    bases = set(ctx.kb_bases())
    mappable = {str(r.get("stage_id")) for r in ctx.kb_cases()
                if r.get("stage_id") and str(r.get("base")) in bases and r.get("kb_path")}
    kb_dims: dict[str, set[str]] = {}
    for c in ctx.cases:
        if c["source"] in ids.KB_SOURCES:
            sid = (ctx.kb_row(c["kb_ref"]) or {}).get("stage_id")
            if sid:
                kb_dims.setdefault(str(sid), set()).add(c["dimension"])
    out: list[dict[str, Any]] = []
    for st in ctx.ladder.get("stages") or []:
        sid = st["id"]
        if (st.get("status") != "enabled" or sid in named
                or registry.type_feature().get(ids.stage_type(sid)) not in feats):
            continue
        hint = "需求「阶段ID」列写此阶（in / waived 写依据 / 待挂阶）"
        if sid in kb_dims:
            miss = [d for d in st.get("dimensions") or [] if d not in kb_dims[sid]]
            if miss:
                out.append(_item(sid, "ladder_cover", "fail", "启用阶 %s 的知识库用例缺维度 %s：%s"
                                 % (sid, "、".join(miss), hint)))
        elif sid in mappable and not ctx.all_cases:
            out.append(_item(sid, "ladder_cover", "pending", "启用阶 %s 有知识库卡，待 base-cases.md 落行后复核" % sid))
        else:
            out.append(_item(sid, "ladder_cover", "fail", "启用阶 %s 无去向：%s，或纳入映射到它的知识库卡" % (sid, hint)))
    return out


def base_diff_items(ctx: Ctx) -> list[dict[str, Any]]:
    """`3-req/base-diff.md`（可选）：BD_ID 形如 BD-01 且唯一；各列非空；影响卡在 kb-catalog。"""
    out = [_item("3-req", "parse", "fail", p) for p in ctx.base_diff_problems]
    seen: set[str] = set()
    for r in ctx.base_diff:
        bid = r["bd_id"]
        if not docs.BD_ID_RE.match(bid):
            out.append(_item(bid or "?", "base_diff", "fail", "BD_ID 须形如 BD-01: %s" % (bid or "—")))
        if bid in seen:
            out.append(_item(bid, "base_diff", "fail", "BD_ID 重复"))
        seen.add(bid)
        for key, label in (("diff", "差异"), ("basis", "依据"), ("method", "改法")):
            if ids.is_empty(r[key]):
                out.append(_item(bid, "base_diff", "fail", "%s 为空" % label))
        if not r["cards"]:
            out.append(_item(bid, "base_diff", "fail", "影响卡为空"))
        out += [_item(bid, "base_diff", "fail", "影响卡不在 kb-catalog.json: %s" % card)
                for card in r["cards"] if not ctx.kb_row(card)]
    return out


def base_diff_case_items(ctx: Ctx) -> list[dict[str, Any]]:
    """case_ready：影响卡在 4-case 用例表（CASE_ID 或知识库引用）；改什么 / 依据引用的 BD-* 须已登记。"""
    known = {r["bd_id"] for r in ctx.base_diff}
    out: list[dict[str, Any]] = []
    for r in ctx.base_diff:
        for card in r["cards"]:
            rows = [c for c in ctx.all_cases if card in (c["case_id"], c["kb_ref"])]
            if not rows:
                out.append(_item(r["bd_id"], "base_diff", "fail", "影响卡 %s 不在 4-case 用例表" % card))
            elif all(c["kb_match"] == "exact" for c in rows if c["case_status"] == "in"):
                out.append(_item(r["bd_id"], "base_diff", "warn", "影响卡 %s 在 4-case 用例表无对应 new/exact 行" % card))
    for c in ctx.all_cases:
        bad = sorted({b for b in docs.bd_refs(c["change"]) + docs.bd_refs(c["basis"]) if b not in known})
        if bad:
            out.append(_item(c["case_id"], "base_diff_ref", "fail", "引用的 BD 未在 base-diff.md 登记: %s"
                             % "、".join(bad)))
    return out


def bd_ref_problems(ctx: Ctx, changes: list[dict[str, str]]) -> list[str]:
    """用例 index.md「改什么」表引用的 BD-* 须在 base-diff.md 登记。"""
    known = {r["bd_id"] for r in ctx.base_diff}
    refs = {b for row in changes for v in row.values() for b in docs.bd_refs(v)}
    return ["改什么引用的 BD 未在 base-diff.md 登记: %s" % b for b in sorted(refs - known)]


def spec_origin_problems(ctx: Ctx, changes: list[dict[str, str]]) -> list[str]:
    """改什么出处写 brief 规则 ID 时须在模块 1-sources/spec.yaml（brief 原卡）中有定义。"""
    spec = artifacts.read_yaml_or(paths.sources(ctx.module, "spec.yaml"), None) or {}
    known = {str(r.get("id")) for r in spec.get("requirements") or []}
    return ["改什么出处 %s 不在模块 brief（1-sources/spec.yaml）" % t
            for t in sorted(set(docs.spec_origins(changes)) - known)]


def upstream_items(ctx: Ctx) -> list[dict[str, Any]]:
    """3-req 对上游全量覆盖：清单与 1-sources 机械对齐，且每个上游ID 至少被一行「来源」引用。"""
    rows, probs = docs.read_upstream(ctx.module)
    out = [_item("3-req", "upstream", "fail", p) for p in probs]
    listed: dict[str, dict[str, str]] = {}
    for row in rows:
        uid = row.get("上游ID", "").strip()
        if uid in listed:
            out.append(_item(uid or "?", "upstream_unique", "fail", "上游ID 重复"))
        listed[uid] = row
    feats = ctx.module_doc.get("features") or []
    for typ, fn in registry.all_hooks("upstream_items"):
        if registry.type_feature().get(typ) in feats:
            out += fn(ctx, listed, _item)
    spec = artifacts.read_yaml_or(paths.sources(ctx.module, "spec.yaml"), None) or {}
    spec_ids = {str(r.get("id")) for r in spec.get("requirements") or []}
    for uid in sorted(u for u in listed if not u.startswith(ids.UPSTREAM_FAN_PREFIX) and u not in spec_ids):
        out.append(_item(uid, "upstream_list", "fail", "上游ID 不在 1-sources/spec.yaml"))
    for uid, row in listed.items():
        if uid and not any(ids.cites(r["source"], uid) for r in ctx.reqs):
            out.append(_item(uid, "upstream_cover", "fail", "上游 %s（%s）未被 3-req「来源」引用" % (uid, row.get("名称", ""))))
    return out


# ── case_ready ───────────────────────────────────────────────────────────

def based_on_cycles(cases_by_id: dict[str, dict[str, Any]]) -> list[list[str]]:
    cycles: list[list[str]] = []
    for start in cases_by_id:
        chain, cur = [], start
        while cur and cur in cases_by_id:
            if cur in chain:
                cyc = chain[chain.index(cur):]
                if min(cyc) == start:
                    cycles.append(cyc)
                break
            chain.append(cur)
            cur = cases_by_id[cur].get("based_on")
    return cycles


MODULE_CASE_RULES = ("parse", "unique", "cycle", "upstream")


def case_blocked(ctx: Ctx, case_check: dict[str, Any]) -> tuple[bool, dict[str, str]]:
    """(模块级失败, {被阻断阶: 原因})：case_ready 失败项按阶归属，只阻断该阶与其必需依赖下游。"""
    fails = [i for i in case_check["items"] if i["status"] == "fail"]
    if any(not i.get("stage") for i in fails):
        return True, {}
    blocked: dict[str, str] = {}
    for i in fails:
        blocked.setdefault(i["stage"], "case_ready：%s" % i["detail"])
    roots = sorted(blocked)
    for sid in sorted(ctx.by_id):
        if sid in blocked:
            continue
        hit = [u for u in ladder_list.upstream(ctx.by_id, sid) if u in roots]
        if hit:
            blocked[sid] = "依赖阶 %s 被 case_ready 阻断" % "、".join(sorted(hit))
    return False, blocked


def gate_case(ctx: Ctx) -> dict[str, Any]:
    items: list[dict[str, Any]] = [_item("4-case", "parse", "fail", p) for p in ctx.case_problems]
    if paths.case_layout(ctx.module) == "legacy":
        items.append(_item("4-case", "layout", "fail", "旧布局 cases.md 已停用，改用 base-cases.md + derived-cases.md"))
    reqs = {r["req_id"]: r for r in ctx.reqs}
    seen: set[str] = set()
    for c in ctx.all_cases:
        cid = c["case_id"]
        if cid in seen:
            items.append(_item(cid, "unique", "fail", "CASE_ID 重复"))
        seen.add(cid)
        if c["source"] not in ids.SOURCES.values():
            items.append(_item(cid or "?", "source", "fail", "来源须为 基座/复用/派生: %s" % (c["source"] or "—")))
            continue
        if c["case_status"] not in ids.CASE_STATUS:
            items.append(_item(cid, "case_status", "fail", "状态须为 in/excluded: %s" % c["case_status"]))
        if c["case_status"] == "excluded":
            if c["source"] != "base":
                items.append(_item(cid, "excluded", "fail", "只有基座用例可 excluded"))
            if not c["basis"]:
                items.append(_item(cid, "excluded", "fail", "excluded 须写依据（冲突需求 / 未启用模式）"))
        if c["dimension"] not in ids.DIMENSIONS:
            items.append(_item(cid, "dimension", "fail", "维度不在冻结枚举: %s" % c["dimension"]))
        if c["source"] in ids.KB_SOURCES:
            _kb_case_items(ctx, c, reqs, items)
            if (c["case_status"] == "in" and c["kb_match"] == "exact"
                    and ((ctx.state.get("cases") or {}).get(cid) or {}).get("failure_class") == "inherit_conflict"):
                items.append(_item(cid, "inherit_conflict", "fail",
                                   "实跑判 inherit_conflict：改判 excluded 或转 new（派生）"))
        elif c["case_status"] == "in":
            _derived_case_items(ctx, c, reqs, items)
    from core.pipeline.case_scaffold import _superseded
    superseded = _superseded(ctx)
    for row in ctx.base_cards():
        ref = str(row["case_id"])
        if ref in superseded:
            continue
        rows = [c for c in ctx.all_cases if c["source"] == "base" and c["kb_ref"] == ref]
        if not rows:
            items.append(_item(ref, "base_cover", "fail", "基座卡 %s 未列入 base-cases.md（纳入或 excluded）" % ref))
        elif len(rows) > 1 and any(c["case_status"] == "excluded" for c in rows):
            items.append(_item(ref, "base_cover", "fail", "基座卡 %s 已 excluded 又纳入" % ref))
    items += base_order_items(ctx)
    for sid in sorted({c["stage_id"] for c in ctx.cases if c["source"] == "derived"}):
        anchors = [c["case_id"] for c in ctx.stage_cases(sid) if c["anchor"]]
        if len(anchors) != 1:
            items.append(_item(sid, "anchor_count", "fail", "每阶恰好一个锚点，实际 %d" % len(anchors)))
    for r in ctx.reqs:
        if r["status"] != "in":
            continue
        mine = [c for c in ctx.cases if c["req_id"] == r["req_id"]]
        for dim in r["dimensions"]:
            if not any(c["dimension"] == dim for c in mine):
                items.append(_item(r["req_id"], "coverage", "fail", "需求 × %s 无用例" % dim))
        cov = ids.SOURCES.get(r["coverage"], r["coverage"])
        if cov and mine and not any(c["source"] == cov for c in mine):
            # 基座/extends 链内卡在 4-case 来源统一写「基座」（见 onboarding「覆盖复用≠来源复用」）；
            # 覆盖写「复用」表示复用本游或链内既有功能，不应因来源=基座而误判。
            if cov == "reuse" and any(c["source"] == "base" for c in mine):
                continue
            items.append(_item(r["req_id"], "coverage", "fail",
                               "覆盖=%s 但无对应来源用例（链内卡来源写基座、链外写复用）" % r["coverage"]))
    for cyc in based_on_cycles(ctx.cases_by_id):
        items.append(_item(cyc[0], "cycle", "fail", "based_on 成环: %s" % " → ".join(cyc + [cyc[0]])))
    items += fan_match_items(ctx)
    items += derived_exact_items(ctx)
    items += base_diff_case_items(ctx)
    items += quality_case_items(ctx)
    req_main = {r["req_id"]: r["stage_ids"][0] for r in ctx.reqs if r["stage_ids"]}
    for i in items:
        if i["rule"] in MODULE_CASE_RULES:
            continue
        sid = ((ctx.cases_by_id.get(i["id"]) or {}).get("stage_id")
               or (i["id"] if i["id"] in ctx.by_id else None)
               or (req_main.get(i["id"]) if i["rule"] == "coverage" else None))
        if sid:
            i["stage"] = sid
    return _check("case_ready", "4-case", items,
                  paths.case_table_paths(ctx.module) + [paths.requirements_md(ctx.module), docs.base_diff_md(ctx.module),
                   paths.sources(ctx.module, "ladder.yaml"), paths.sources(ctx.module, "kb-catalog.json")])


def quality_case_items(ctx: Ctx) -> list[dict[str, Any]]:
    """用例质量：new 占比等仍 warn；assets 与 exact 冲突 → fail（挡 case_ready）。"""
    from core.pipeline import case_scaffold
    out: list[dict[str, Any]] = []
    derived = [c for c in ctx.cases if c["source"] == "derived"]
    if len(derived) >= 5:
        new_n = sum(1 for c in derived if c["kb_match"] == "new")
        ratio = new_n / len(derived)
        if ratio >= 0.7:
            out.append(_item("4-case", "quality_new_ratio", "warn",
                             "派生用例 new 占比 %.0f%%（%d/%d）；有 baseline / fan-match 同名同功能时优先 exact"
                             % (ratio * 100, new_n, len(derived))))
    # assets 与 exact 冲突：质量硬红（曾仅 warn，导致盲 copy 后 data_schema 批量红）
    from features.shared import scaffold_rules
    deltas = case_scaffold.module_deltas(ctx)
    hits: dict[str, dict[str, Any]] = {}
    for c in ctx.all_cases:
        if c["case_status"] != "in" or c["kb_match"] != "exact":
            continue
        cid = c.get("case_id") or ""
        ref = c.get("kb_ref") or cid
        row = ctx.kb_row(ref) or {}
        if not row:
            continue
        card = {**row, "case_id": ref, "summary": row.get("summary") or c.get("name") or ""}
        matched = scaffold_rules.module_delta_for_card(card, deltas, module=ctx.module)
        if not matched:
            continue
        bucket = hits.setdefault(str(matched.get("id")), {"delta": matched, "cases": []})
        bucket["cases"].append(cid)
    for did, bucket in hits.items():
        cases = bucket["cases"]
        out.append(_item("4-case", "quality_exact_conflict", "fail",
                         "assets/%s（%s）迫使改数据，但仍 exact：%s（须改 new，禁止盲 copy；含派生表）"
                         % (did, bucket["delta"].get("change") or "—", "、".join(cases[:8]))))
    return out


def coverage_match_items(ctx: Ctx) -> list[dict[str, Any]]:
    """跨类型 KB 优先：组合匹配已填时 exact ↔ 复用/基座；new ↔ 派生。

    另：覆盖=派生、尚无用例、各维 card_for_dim 均命中 → 覆盖须改复用/基座（不限 OP/FAN）。
    """
    from core.pipeline import case_scaffold
    out: list[dict[str, Any]] = []
    for r in ctx.reqs:
        if r["status"] != "in":
            continue
        # 类型关闭 kb_first 时跳过（默认开启）
        typ_code = ids.TYPE_FROM_CN.get(r.get("type") or "") or ""
        if typ_code and not registry.kb_first(typ_code):
            continue
        match = str(r.get("match") or "").strip()
        cov = ids.SOURCES.get(r["coverage"], r["coverage"])
        if match in ids.KB_MATCH:
            if match == "exact" and cov == "derived":
                out.append(_item(r["req_id"], "coverage_match", "fail",
                                 "组合匹配=%s 时覆盖须为基座/复用（匹配即引用，勿挂派生）" % match))
            elif match == "new" and cov in ids.KB_SOURCES:
                out.append(_item(r["req_id"], "coverage_match", "fail",
                                 "组合匹配=new 时覆盖须为派生"))
        if cov != "derived":
            continue
        mine = [c for c in ctx.cases if c.get("req_id") == r["req_id"] and c.get("case_status") == "in"]
        # 已有用例且全是 exact → 与 derived_exact 同旨，覆盖须改（匹配空时也能挡）
        if mine and all(c.get("kb_match") == "exact" and c.get("kb_ref") for c in mine):
            out.append(_item(r["req_id"], "kb_cover", "fail",
                             "用例已 exact：覆盖须为复用/基座并迁 base-cases（全类型 KB 优先）"))
            continue
        if mine:
            continue
        dims_ok = False
        for sid in r.get("stage_ids") or []:
            for dim in r.get("dimensions") or []:
                dims_ok = True
                if not case_scaffold.card_for_dim(ctx, sid, dim):
                    dims_ok = False
                    break
            if not dims_ok:
                break
        if dims_ok:
            out.append(_item(r["req_id"], "kb_cover", "fail",
                             "各维均有可用知识库卡：覆盖须为复用/基座，勿标派生（全类型 KB 优先）"))
    return out


def derived_exact_items(ctx: Ctx) -> list[dict[str, Any]]:
    """派生挂 exact：kb_first 类型硬红（须改覆盖为复用/基座并迁 base-cases）。"""
    out: list[dict[str, Any]] = []
    hits = []
    for c in ctx.cases:
        if c["source"] != "derived" or c["case_status"] != "in":
            continue
        if c["kb_match"] != "exact":
            continue
        typ = c.get("type") or ids.stage_type(str(c.get("stage_id") or ""))
        if typ and not registry.kb_first(str(typ)):
            continue
        hits.append(c["case_id"])
    if hits:
        out.append(_item("4-case", "derived_exact", "fail",
                         "派生表挂 exact %d 条（%s…）：覆盖改复用/基座，用例迁 base-cases；"
                         "禁止派生+引用双轨（全类型 KB 优先）"
                         % (len(hits), "、".join(hits[:4]))))
    return out


def quality_spec_stage_items(ctx: Ctx, sid: str, text: str) -> list[dict[str, Any]]:
    """更改点写「无」但 assets 对该阶有差异 → fail（造数前必须看见本游差）。"""
    from core.pipeline import case_scaffold
    import re
    m = re.search(r"## 更改点\n([^\n]*)", text)
    if not m:
        return []
    got = m.group(1).strip()
    expect = case_scaffold.stage_change_text(ctx, sid)
    if expect != "无" and got == "无":
        return [_item(sid, "quality_change", "fail",
                      "更改点为「无」，但 assets 差异须写入：%s" % expect)]
    return []


# CLI 曾用的维度套话 / 空壳改什么 —— 进 spec_ready 会污染 limits 与造数（词表见 assets/spec_quality）
# 用例「改什么」贴进 KB 场景体语法 → 明确越权（非模糊抄牌相似度）
_SCENE_LEAK_RE = re.compile(r"(?:take|play|power|choose|cards)\s*=|组成\s*[:：]")


def _thin_change_text(now: str, item: str) -> bool:
    thin = spec_quality_data.thin_change()
    substr = spec_quality_data.thin_change_substr()
    if now in thin or now in ("（Agent 写）", "—", "-", ""):
        return True
    if item in ("（Agent 写）", "维度差分", "负向不可达", "正向触发", "边界条件", "多候选", "同窗多按钮", "闭环", "差分"):
        if any(s in now for s in substr) or len(now) < 12:
            return True
    if docs.PLACEHOLDER in now or docs.PLACEHOLDER in item:
        return True
    if any(s in now for s in substr):
        return True
    return False


def quality_spec_case_items(ctx: Ctx, c: dict[str, Any], ci: dict[str, Any]) -> list[dict[str, Any]]:
    """用例规格内容质量（fail）：挡套话必须 / 空壳改什么，避免浅规格进造数。"""
    cid = c["case_id"]
    out: list[dict[str, Any]] = []
    inherit = bool(ci.get("inherits_kb_index")) or docs.inherits_kb_index(c)
    typ_code = ids.TYPE_FROM_CN.get(str(c.get("type") or "")) or ids.stage_type(str(c.get("stage_id") or ""))
    if (typ_code and registry.new_requires_kb(typ_code)
            and c.get("kb_match") == "new" and not docs.inherits_kb_index(c)):
        out.append(_item(cid, "kb_required", "fail",
                         "本类型 new 须先补 KB 卡（Index段+场景体）再挂管线；禁止无 kb_ref 写满业务牌"
                         "（feature.yaml new_requires_kb）"))
    if not inherit:
        for m in ci.get("must") or []:
            s = str(m).strip()
            if s in spec_quality_data.boiler_must() or s.startswith("本阶目标"):
                out.append(_item(cid, "limits_quality", "fail",
                                 "「必须」为套话，须写本阶可核对条件（优先阶梯必须看见 / Agent 实写）: %s" % s[:40]))
    if c.get("based_on"):
        for row in ci.get("changes") or []:
            now = str(row.get("本用例") or "").strip()
            item = str(row.get("项") or "").strip()
            if _SCENE_LEAK_RE.search(now) or _SCENE_LEAK_RE.search(item):
                out.append(_item(cid, "changes_quality", "fail",
                                 "「改什么」禁止贴 Action DSL（take=/play=/…）或「组成：」（场景体属 KB）"))
                break
            # exact 免定义：仅放行「本维度原样沿用…」/空；其它模板句仍挡
            if c.get("kb_match") == "exact" and (
                    "本维度原样沿用" in now or now in ("—", "-", "")):
                continue
            if _thin_change_text(now, item):
                out.append(_item(cid, "changes_quality", "fail",
                                 "「改什么」须写相对 based_on/kb_ref 的管线差分（座位/按钮/补牌/本游绑定），禁止维度模板句"))
                break
    if not inherit:
        verify = (ci.get("sections") or {}).get("验什么", "").strip()
        if verify and verify not in ("—", "-") and docs.PLACEHOLDER not in verify:
            name = (c.get("name") or "").strip()
            if verify == name or (len(verify) < 6 and verify == c["case_id"]):
                out.append(_item(cid, "verify_quality", "fail",
                                 "「验什么」过浅（勿只抄用例名），须写本用例可观察结果"))
    return out
def fan_match_items(ctx: Ctx) -> list[dict[str, Any]]:
    """插件钩子 `case_items`：类型专属的用例行校验。"""
    return [x for _, fn in registry.all_hooks("case_items") for x in fn(ctx, _item)]


def _kb_case_items(ctx: Ctx, c: dict[str, Any], reqs: dict[str, Any], items: list[dict[str, Any]]) -> None:
    """基座 / 复用：知识库卡直接用（exact）；不挂阶、无锚点、无 based_on。"""
    cid, ref = c["case_id"], c["kb_ref"] or ""
    if c["stage_raw"] or c["anchor_raw"] not in ("", "—", "-", "否") or c["based_on"]:
        items.append(_item(cid, "kb_stage", "fail", "知识库来源用例不写阶段ID / 锚点 / 基于用例"))
    prob = ids.kb_case_id_problem(cid, ref, c["kb_match"])
    if prob:
        items.append(_item(cid, "id", "fail", prob))
    row = ctx.kb_row(ref) if ref else None
    if not row:
        items.append(_item(cid, "kb_ref", "fail", "kb_ref 不在 kb-catalog.json: %s" % (ref or "—")))
        return
    if c["type"] != ids.FEATURE_TYPE.get(row.get("feature"), ""):
        items.append(_item(cid, "type", "fail", "类型与知识库卡类型不符"))
    own = str(row.get("base")) in set(ctx.inventory_bases())
    if c["source"] == "base" and not own:
        items.append(_item(cid, "kb_ref", "fail", "基座用例须取本模块基座链 %s 的卡"
                           % "、".join(ctx.inventory_bases())))
    if c["source"] == "reuse" and own:
        items.append(_item(cid, "kb_ref", "fail", "基座链上的卡走「基座」，不走复用"))
    if c["case_status"] == "excluded":
        return
    if c["kb_match"] == "adapt":
        items.append(_item(cid, "kb_match", "fail", "禁止 adapt（只认 exact|new）"))
    if c["kb_match"] == "exact" and c["change"]:
        items.append(_item(cid, "change", "fail", "exact 不写改什么（要改就 new）"))
    if c["kb_match"] not in ids.KB_MATCH:
        items.append(_item(cid, "kb_match", "fail", "知识库匹配非法: %s（只认 exact|new）" % c["kb_match"]))
    if c["source"] == "reuse" or c["req_id"]:
        req = reqs.get(c["req_id"])
        if not req:
            items.append(_item(cid, "req", "fail", "REQ_ID 不存在: %s" % (c["req_id"] or "—")))
        elif req["status"] != "in":
            items.append(_item(cid, "req", "fail", "REQ_ID %s 状态 %s：知识库行只挂 in 需求（可为派生需求）"
                               % (c["req_id"], req["status"])))


def _derived_case_items(ctx: Ctx, c: dict[str, Any], reqs: dict[str, Any], items: list[dict[str, Any]]) -> None:
    cid, sid = c["case_id"], c["stage_id"]
    parsed = ids.parse_case_id(cid)
    if not parsed:
        items.append(_item(cid or "?", "id", "fail", "派生 CASE_ID 须为 {阶段ID}-{维度}-{nn}"))
    elif parsed[0] != sid:
        items.append(_item(cid, "prefix", "fail", "CASE_ID 前缀 %s ≠ 阶段ID %s" % (parsed[0], sid)))
    elif parsed[1] != c["dimension"]:
        items.append(_item(cid, "dimension", "fail", "CASE_ID 维度 %s ≠ 维度列 %s" % (parsed[1], c["dimension"])))
    if c["anchor_raw"] not in ("是", "否"):
        items.append(_item(cid, "anchor", "fail", "锚点须为 是/否"))
    req = reqs.get(c["req_id"])
    if not req:
        items.append(_item(cid, "req", "fail", "REQ_ID 不存在: %s" % c["req_id"]))
    elif sid not in req["stage_ids"]:
        items.append(_item(cid, "req_stage", "fail", "阶段ID 不在需求阶段列: %s" % sid))
    if c["type"] != ids.stage_type(sid) or ids.is_batch(sid):
        items.append(_item(cid, "type", "fail", "类型与阶段不符"))
    if not ctx.enabled(sid) or ids.is_batch(sid):
        items.append(_item(cid, "stage", "fail", "阶段未启用或未登记: %s" % sid))
    if c["kb_match"] not in ids.KB_MATCH:
        items.append(_item(cid, "kb_match", "fail", "知识库匹配非法: %s" % c["kb_match"]))
    kb_prob = ctx.kb_ref_problem(c["kb_ref"]) if c["kb_ref"] else ""
    if kb_prob:
        items.append(_item(cid, "kb_ref", "fail", kb_prob))
    if c["kb_match"] == "exact" and not c["kb_ref"]:
        items.append(_item(cid, "kb_ref", "fail", "exact 须写知识库引用"))
    if c["kb_match"] == "adapt":
        items.append(_item(cid, "kb_match", "fail", "禁止 adapt（只认 exact|new）"))
    if c["kb_match"] == "new":
        from core.pipeline import case_scaffold
        picked = case_scaffold.card_for_dim(ctx, sid, c.get("dimension") or "POS")
        if picked:
            items.append(_item(cid, "kb_available", "fail",
                               "知识库已有可用卡 %s：不得标 new，改为 exact；功能不同才 new；见 req-coverage §3"
                               % picked))
    _based_on_items(ctx, c, items)


def _based_on_items(ctx: Ctx, c: dict[str, Any], items: list[dict[str, Any]]) -> None:
    cid, sid, based = c["case_id"], c["stage_id"], c["based_on"]
    st = ctx.stage(sid)
    base_stage = st.get("base_stage")
    src = ctx.cases_by_id.get(based) if based else None
    if based and not src:
        items.append(_item(cid, "based_on", "fail", "based_on 不存在: %s" % based))
        return
    if c["anchor"]:
        if base_stage and not ctx.waived(base_stage):
            if not src or (src["stage_id"] != base_stage and src["source"] not in ids.KB_SOURCES):
                items.append(_item(cid, "based_on", "fail", "锚点 based_on 须取基于阶 %s 的用例或知识库来源用例" % base_stage))
        elif c["kb_match"] == "new":
            _new_start_items(ctx, c, base_stage, items)
        else:
            if based:
                items.append(_item(cid, "based_on", "fail", "起点阶锚点 based_on 须留空"))
            if c["kb_match"] != "exact":
                items.append(_item(cid, "kb_match", "fail",
                                   "起点阶锚点知识库匹配只能 exact|new（见 ladder/req-coverage）"))
                return
            ref = str(c.get("kb_ref") or "").strip()
            row = ctx.kb_row(ref) if ref and hasattr(ctx, "kb_row") else None
            bl = ctx.baseline(sid)
            if row:
                pass  # 本游/基座 data 可引用，不要求 ladder 基准例
            elif bl:
                if ref and ref != bl["case_id"]:
                    items.append(_item(cid, "baseline", "fail",
                                       "起点阶锚点 kb_ref 须为基准例 %s 或其它已存在知识库卡" % bl["case_id"]))
            else:
                items.append(_item(cid, "baseline", "fail",
                                   "起点阶 %s 无可用知识库卡：exact 须写有效 kb_ref，或改 new 并写依据"
                                   % sid))
        return
    if not based:
        items.append(_item(cid, "based_on", "fail", "非锚点须写基于用例"))
        return
    allowed = {sid} | set(ladder_list.upstream(ctx.by_id, sid))
    if src["stage_id"] not in allowed and src["source"] not in ids.KB_SOURCES:
        items.append(_item(cid, "based_on", "fail", "based_on 须为同阶段或必需依赖闭包内用例: %s" % based))


def _new_start_items(ctx: Ctx, c: dict[str, Any], base_stage: str | None, items: list[dict[str, Any]]) -> None:
    """无可用卡 / 超基座起点锚点 `new`：允许空 based_on（Agent 自设计）；有 based_on 须存在；依据必填。

    口径见 KB `_common/ladder/req-coverage.md`（不在此内嵌类型业务规则）。
    """
    cid, sid, based = c["case_id"], c["stage_id"], c["based_on"]
    bl = None if base_stage else ctx.baseline(sid)
    if bl:
        items.append(_item(cid, "kb_match", "fail",
                           "起点阶 %s 在基座有基准例 %s：锚点用 exact，不用 new" % (sid, bl["case_id"])))
    elif hasattr(ctx, "kb_cases"):
        from core.pipeline import case_scaffold
        picked = case_scaffold.card_for_dim(ctx, sid, c.get("dimension") or "POS")
        if picked:
            items.append(_item(cid, "kb_match", "fail",
                               "起点阶 %s 有可用知识库卡 %s：锚点用 exact，不用 new" % (sid, picked)))
    if based and based == cid:
        items.append(_item(cid, "based_on", "fail", "new 起点锚点 based_on 不得自指"))
    if not c["basis"]:
        items.append(_item(cid, "basis", "fail",
                           "new 起点锚点须在依据写理由（无可用知识库卡自设计 / 基座不可复用）"))


def relations_doc(ctx: Ctx) -> dict[str, Any]:
    req_cases: dict[str, list[str]] = {}
    for c in ctx.cases:
        req_cases.setdefault(c["req_id"], []).append(c["case_id"])
    chains, cross = {}, {}
    for c in ctx.cases:
        chain, cur = [], c["based_on"]
        while cur and cur in ctx.cases_by_id and cur not in chain:
            chain.append(cur)
            cur = ctx.cases_by_id[cur]["based_on"]
        chains[c["case_id"]] = chain
        src = ctx.cases_by_id.get(c["based_on"]) if c["based_on"] else None
        cross[c["case_id"]] = src["stage_id"] if src and src["stage_id"] != c["stage_id"] else None
    return {"schema_version": "xflow-test-relations", "req_cases": req_cases,
            "based_on_chain": chains, "cross_stage_upstream": cross,
            "cycles": based_on_cycles(ctx.cases_by_id)}


# ── plan_ready ───────────────────────────────────────────────────────────

ACTION_ORDER = ("DRAW", "CHI", "PENG", "GANG")


def kb_group(kb_ref: str) -> str:
    """知识库ID 的动作段（`XX-ACT-001` → `ACT`）；只作批次内分组排序。"""
    parts = str(kb_ref or "").split("-")
    return "-".join(parts[1:-1]) if len(parts) >= 3 else str(kb_ref or "")


def _group_rank(group: str) -> tuple[int, str]:
    head = group.split("-")[0]
    return (ACTION_ORDER.index(head) if head in ACTION_ORDER else len(ACTION_ORDER), group)


def _card_base(ctx: Ctx, case: dict[str, Any]) -> str:
    return str((ctx.kb_row(str(case.get("kb_ref") or "")) or {}).get("base") or "")


def confirm_phases(ctx: Ctx, sid: str) -> list[list[str]]:
    """知识库批次的确认段：库存链按父到子，复用最后。基座链只有一段时整批一段。"""
    cases = ctx.stage_cases(sid)
    all_ids = [c["case_id"] for c in cases]
    chain = ctx.inventory_bases()
    if not ids.is_batch(sid) or len(chain) <= 1:
        return [all_ids] if all_ids else []
    phases: list[list[str]] = []
    for base in chain:
        ids_ = [c["case_id"] for c in cases
                if c["source"] == "base" and _card_base(ctx, c) == base]
        if ids_:
            phases.append(ids_)
    reuse = [c["case_id"] for c in cases if c["source"] == "reuse"]
    if reuse:
        phases.append(reuse)
    return phases or ([all_ids] if all_ids else [])


def open_confirm_ids(ctx: Ctx, sid: str) -> list[str]:
    """当前可回放的确认段。前一段未全部 passed 时，后一段不开放。"""
    phases = confirm_phases(ctx, sid)
    if len(phases) <= 1:
        return list(phases[0]) if phases else []
    for phase in phases:
        if any(ctx.case_exec(cid) != "passed" for cid in phase):
            return list(phase)
    return list(phases[-1])


def confirm_block(ctx: Ctx, case: dict[str, Any]) -> str:
    """后一段用例在前一段未全部 passed 前不可确认。空串 = 可确认。"""
    sid = str(case.get("stage_id") or "")
    phases = confirm_phases(ctx, sid)
    if len(phases) <= 1:
        return ""
    cid = str(case.get("case_id") or "")
    for i, phase in enumerate(phases):
        if cid not in phase:
            continue
        pending = [x for prev in phases[:i] for x in prev if ctx.case_exec(x) != "passed"]
        if pending:
            return "须先确认前序基座用例: %s" % "、".join(pending[:8])
        return ""
    return ""


def base_order_items(ctx: Ctx) -> list[dict[str, Any]]:
    """base-cases.md 的基座行须按库存链从父库到当前基座排列。"""
    rank = {base: i for i, base in enumerate(ctx.inventory_bases())}
    if len(rank) <= 1:
        return []
    seen = -1
    out: list[dict[str, Any]] = []
    for c in ctx.all_cases:
        if c["source"] != "base":
            continue
        base = _card_base(ctx, c)
        if base not in rank:
            continue
        if rank[base] < seen:
            out.append(_item(c["case_id"], "base_order", "fail",
                             "基座行须先列父库再列当前基座 %s" % ctx.base))
            break
        seen = max(seen, rank[base])
    return out


def batch_rows(ctx: Ctx) -> list[dict[str, Any]]:
    rows = []
    chain = ctx.inventory_bases()
    rank = {base: i for i, base in enumerate(chain)}
    for typ, bid in ids.BATCH_IDS.items():
        cases = sorted(ctx.stage_cases(bid), key=lambda c: (
            rank.get(_card_base(ctx, c), len(rank)) if c["source"] == "base" else len(rank) + 1,
            _group_rank(kb_group(c["kb_ref"])), c["case_id"]))
        if not cases:
            continue
        groups: dict[str, list[str]] = {}
        for c in cases:
            groups.setdefault(kb_group(c["kb_ref"]), []).append(c["case_id"])
        rows.append({"stage_id": bid, "type": typ, "class_id": "kb", "subclass_id": None, "batch": True,
                     "case_ids": [c["case_id"] for c in cases], "groups": groups, "anchor_case": None,
                     "requires": [], "parallel_group": None, "waived": False})
    return rows


def waived_stage_ids(reqs: list[dict[str, Any]]) -> set[str]:
    """waived 需求挂的全部阶（不只主阶）；有用例的阶仍按用例执行（调用方再判无用例）。"""
    return {sid for r in reqs if r["status"] == "waived" for sid in r["stage_ids"]}


def order_doc(ctx: Ctx) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """执行序：知识库批次（KB-OP → KB-FAN）在前，再按阶梯拓扑序排派生阶。"""
    items: list[dict[str, Any]] = []
    stages: list[str] = []
    for r in ctx.reqs:
        cov = ids.SOURCES.get(r["coverage"], r["coverage"])
        if r["status"] == "waived" or (r["status"] == "in" and cov == "derived"):
            stages += [s for s in r["stage_ids"] if s not in stages]
    stages += [c["stage_id"] for c in ctx.cases if c["source"] == "derived" and c["stage_id"] not in stages]
    waived = waived_stage_ids(ctx.reqs)
    for sid in stages:
        if sid not in ctx.by_id:
            items.append(_item(sid, "unknown", "fail", "阶段未登记"))
        elif not ctx.enabled(sid):
            items.append(_item(sid, "deferred", "fail", "禁用套阶段进入执行序"))
    known = [s for s in stages if s in ctx.by_id]
    full, cyc = ladder_list.topo_order(ctx.by_id, ladder_list.closure(ctx.by_id, known))
    items += [_item("5-plan", "cycle", "fail", p) for p in cyc]
    order = [s for s in full if s in known]
    rows = batch_rows(ctx)
    for sid in order:
        st = ctx.stage(sid)
        cases = ctx.stage_cases(sid)
        anchor = next((c["case_id"] for c in cases if c["anchor"]), None)
        requires = list(st.get("requires") or [])
        # 不因 requires 含 KB-* 拒 plan：调度层 A⊥B 分席即可，避免门禁卡死 harness 自跑
        gap = any(c.get("kb_match") == "new" for c in cases)
        rows.append({"stage_id": sid, "type": ids.stage_type(sid), "class_id": st.get("class_id"),
                     "subclass_id": st.get("subclass_id"), "case_ids": [c["case_id"] for c in cases],
                     "anchor_case": anchor, "requires": [u for u in requires if u in order],
                     "covered_requires": [u for u in requires if u not in order],
                     "parallel_group": st.get("parallel_group"), "waived": sid in waived and not cases,
                     "gap": gap})
        if not cases and sid not in waived:
            items.append(_item(sid, "cases", "fail", "执行序阶段无用例"))
    for i, row in enumerate(rows, 1):
        row["seq"] = i
    deferred = [{"stage_id": s["id"], "type": s["type"], "class_id": s.get("class_id"),
                 "subclass_id": s.get("subclass_id")}
                for s in ctx.ladder.get("stages") or [] if s.get("status") == "deferred"]
    # 并行线：执行序内非批次阶；校验失败写入 plan_ready
    ladder_ids = [r["stage_id"] for r in rows if not ids.is_batch(r["stage_id"])]
    lanes = ladder_list.derive_lanes(ctx.by_id, ladder_ids)
    for msg in ladder_list.lane_problems(ctx.by_id, lanes, ladder_ids):
        items.append(_item("5-plan", "lanes", "fail", msg))
    return {"schema_version": "xflow-test-order", "order": rows, "deferred": deferred,
            "lanes": lanes}, items


# ── spec_ready / data_ready ─────────────────────────────────────────────

def gate_spec_batch(ctx: Ctx, sid: str) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, dict[str, Any]]]:
    """知识库批次：无阶段规格；只认 exact（不写 index.md）。禁止 adapt。"""
    items: list[dict[str, Any]] = []
    cases = ctx.stage_cases(sid)
    want_ids = [c["case_id"] for c in cases]
    case_docs: dict[str, dict[str, Any]] = {}
    sdir = paths.stage_dir(ctx.module, sid)
    subdirs = sorted(p.name for p in sdir.iterdir() if p.is_dir()) if sdir.is_dir() else []
    orphans = [d for d in subdirs if d not in want_ids]
    if orphans:
        items.append(_item(sid, "subdirs", "fail", "子目录不在批次用例: %s" % orphans))
    for p in sdir.rglob("*") if sdir.is_dir() else []:
        if p.is_file() and p.suffix != ".md":
            items.append(_item(sid, "md_only", "fail", "批次目录只放 md: %s" % p.name))
    for c in cases:
        cid = c["case_id"]
        cpath = paths.case_index(ctx.module, sid, cid)
        doc = {"schema_version": "xflow-test-case", "case_id": cid, "source": c["source"], "kb_ref": c["kb_ref"],
               "kb_match": c["kb_match"], "dimension": c["dimension"], "changes": []}
        if c["kb_match"] != "exact":
            items.append(_item(cid, "kb_match", "fail", "知识库批次只认 exact（禁止 adapt/new）: %s" % c["kb_match"]))
            case_docs[cid] = doc
            continue
        if cpath.is_file():
            items.append(_item(cid, "case_index", "fail", "exact 不写 index.md（scenario.md 直接复制知识库卡）"))
        case_docs[cid] = doc
    stage_doc = {"schema_version": "xflow-test-stage", "stage_id": sid, "type": ids.stage_type(sid),
                 "batch": True, "case_ids": want_ids}
    inputs = [paths.case_index(ctx.module, sid, c) for c in want_ids]
    return _check("spec_ready", sid, items, inputs), stage_doc, case_docs


def gate_spec(ctx: Ctx, sid: str) -> tuple[dict[str, Any], dict[str, Any] | None, dict[str, dict[str, Any]]]:
    """(check, stage.yaml, {case_id: case.yaml})。"""
    if ids.is_batch(sid):
        return gate_spec_batch(ctx, sid)
    items: list[dict[str, Any]] = []
    idx_path = paths.stage_index(ctx.module, sid)
    cases = ctx.stage_cases(sid)
    want_ids = [c["case_id"] for c in cases]
    case_docs: dict[str, dict[str, Any]] = {}
    if not idx_path.is_file():
        items.append(_item(sid, "stage_index", "fail", "6-stages/%s/index.md 缺失（draft）" % sid))
        return _check("spec_ready", sid, items, []), None, case_docs
    stage = docs.read_stage_index(idx_path)
    fm = stage["fm"]
    items += [_item(sid, "stage_index", "fail", p) for p in stage["problems"]]
    if docs.PLACEHOLDER in stage["text"]:
        items.append(_item(sid, "placeholder", "fail", "阶段 index.md 草稿占位未填（更改点无差异写「无」）"))
    items += quality_spec_stage_items(ctx, sid, stage["text"])
    if fm.get("stage_id") != sid:
        items.append(_item(sid, "stage_id", "fail", "元信息 阶段ID ≠ 目录名"))
    if fm.get("type") != ids.stage_type(sid):
        items.append(_item(sid, "type", "fail", "元信息 类型须为 %s" % ids.stage_type(sid)))
    if fm.get("class_id") != ctx.stage(sid).get("class_id"):
        items.append(_item(sid, "class_id", "fail", "class_id 须与阶梯清单一致"))
    if list(fm.get("case_ids") or []) != want_ids:
        items.append(_item(sid, "case_ids", "fail", "case_ids 须等于 4-case 本阶用例 %s" % want_ids))
    anchor = next((c["case_id"] for c in cases if c["anchor"]), None)
    if fm.get("anchor_case") != anchor:
        items.append(_item(sid, "anchor_case", "fail", "anchor_case 须为 %s" % anchor))
    sdir = paths.stage_dir(ctx.module, sid)
    subdirs = sorted(p.name for p in sdir.iterdir() if p.is_dir()) if sdir.is_dir() else []
    if subdirs != sorted(want_ids):
        items.append(_item(sid, "subdirs", "fail", "子目录集合 %s ≠ case_ids" % subdirs))
    for p in sdir.rglob("*") if sdir.is_dir() else []:
        if p.is_file() and p.suffix != ".md":
            items.append(_item(sid, "md_only", "fail", "阶段目录只放 md: %s" % p.name))
    if len(want_ids) > 10:
        items.append(_item(sid, "size", "warn", "单阶段用例超过 10 个，检查是否按小类拆阶段"))
    row_sha = ladder_row_sha(ctx, sid)
    for c in cases:
        cid = c["case_id"]
        cpath = paths.case_index(ctx.module, sid, cid)
        if not cpath.is_file():
            items.append(_item(cid, "case_index", "fail", "用例 index.md 缺失"))
            continue
        ci = docs.read_case_index(cpath)
        items += [_item(cid, "case_index", "fail", p) for p in ci["problems"]]
        if docs.PLACEHOLDER in ci["text"]:
            items.append(_item(cid, "placeholder", "fail", "用例 index.md 草稿占位未填"))
        if c["based_on"] and not ci["changes"]:
            items.append(_item(cid, "changes", "fail", "有 based_on 时「改什么」至少一行"))
        items += [_item(cid, "base_diff_ref", "fail", p) for p in bd_ref_problems(ctx, ci["changes"])]
        items += [_item(cid, "spec_origin", "fail", p) for p in spec_origin_problems(ctx, ci["changes"])]
        inherit = bool(ci.get("inherits_kb_index")) or docs.inherits_kb_index(c)
        if not inherit and not ci["must"] and not ci["forbid"]:
            items.append(_item(cid, "limits", "fail", "「限制」无必须 / 禁止条目"))
        items += quality_spec_case_items(ctx, c, ci)
        cfm = ci["fm"]
        expect = {"case_id": cid, "req_id": c["req_id"], "stage_id": sid, "anchor": c["anchor"],
                  "dimension": c["dimension"], "based_on": c["based_on"], "kb_ref": c["kb_ref"]}
        for key, val in expect.items():
            got = cfm.get(key)
            if (got in ("", "—") and val is None) or got == val:
                continue
            items.append(_item(cid, "fm_%s" % key, "fail", "%s=%r 须与 4-case 用例表一致（%r）" % (key, got, val)))
        if not cfm.get("assertion_profile"):
            items.append(_item(cid, "assertion_profile", "fail", "assertion_profile 为空"))
        cfg_ids = {r.get("ID") for r in ctx.common["rows"] if r["file"] == "config"}
        refs = cfm.get("config") or []
        bad_cfg = [x for x in ([refs] if isinstance(refs, str) else refs) if str(x) not in cfg_ids]
        if bad_cfg:
            items.append(_item(cid, "config", "fail", "config 引用不在 _common/config.md: %s" % bad_cfg))
        prev = artifacts.read_yaml_or(paths.runtime_case(ctx.module, sid, cid, "case.yaml"), None) or {}
        draft_sha = prev.get("ladder_row_sha256_at_draft") or row_sha
        if draft_sha != row_sha:
            items.append(_item(cid, "expired", "fail", "阶梯清单行已变化，草稿过期（Agent 复核后 draft --refresh-lock）"))
        case_docs[cid] = {"schema_version": "xflow-test-case", **cfm,
                          "must": ci["must"], "forbid": ci["forbid"], "changes": ci["changes"],
                          "index_sha256": artifacts.sha256_file(cpath),
                          "ladder_row_sha256_at_draft": draft_sha, "ladder_row_sha256": row_sha}
    stage_doc = {"schema_version": "xflow-test-stage", **fm,
                 "content_sha256": artifacts.sha256_text(stage["text"])}
    inputs = [idx_path] + [paths.case_index(ctx.module, sid, c["case_id"]) for c in cases]
    return _check("spec_ready", sid, items, inputs), stage_doc, case_docs


def gate_stage(ctx: Ctx, sid: str, case_docs: dict[str, dict[str, Any]],
               spec_status: str, data_problems: dict[str, list[str]]) -> tuple[dict[str, Any], dict[str, bool]]:
    """(check, {designed})。data_problems 由调用方用 data.check_data 计算；无人审，data + 限制全过即 designed。"""
    items: list[dict[str, Any]] = []
    if spec_status != "pass":
        items.append(_item(sid, "spec_ready", "fail", "spec_ready 未通过"))
    cases = ctx.stage_cases(sid)
    # based_on 不设 data_ready 锁（只读引用；harness 出稿→跑→再修）。kb_ref / requires 另管。
    designed = True
    for c in cases:
        cid = c["case_id"]
        probs = data_problems.get(cid, ["scenario.md 未校验"])
        if probs:
            designed = False
            items += [_item(cid, "data_schema", "fail", p) for p in probs]
            continue
        lock = artifacts.read_json_or(paths.data_runtime(ctx.module, sid, cid, "data.lock.json"), None)
        cur = lock_now(ctx, c)
        if not lock or {k: lock.get(k) for k in cur} != cur:
            designed = False
            items.append(_item(cid, "expired", "fail", "data.lock 与当前输入不符（上游变化，scenario.md 过期）；%s"
                               % rewalk(ctx.module, sid, cid, "data", kb=c["source"] in ids.KB_SOURCES)))
        if c["source"] in ids.KB_SOURCES:
            continue
        lim = artifacts.read_json_or(paths.data_runtime(ctx.module, sid, cid, "limits-check.json"), None)
        if not lim:
            designed = False
            items.append(_item(cid, "limits", "fail", "限制未核对（limits）；%s" % rewalk(ctx.module, sid, cid, "limits")))
        else:
            want = {"data.yaml": _sha(paths.data_runtime(ctx.module, sid, cid, "data.yaml")),
                    "case.yaml": _sha(paths.runtime_case(ctx.module, sid, cid, "case.yaml"))}
            if lim.get("inputs_sha256") != want:
                designed = False
                items.append(_item(cid, "limits", "fail", "limits-check 过期（data.yaml / case.yaml 已变）；%s"
                                   % rewalk(ctx.module, sid, cid, "limits")))
            elif lim.get("status") != "pass":
                designed = False
                items.append(_item(cid, "limits", "fail", "限制未全过"))
    items += config_override_items(ctx, sid, cases)
    items += inert_field_items(ctx, sid, cases)
    idx = paths.stage_index(ctx.module, sid)
    return _check("data_ready", sid, items, [idx]), {"designed": designed}


REWALK = ("data", "limits", "check", "fixtures", "run")


def rewalk(module: str, sid: str, cid: str, start: str, kb: bool = False) -> str:
    """过期项的固定重走序（改 index.md / base-diff / scenario.md 后）：从 start 起 render → limits → check → fixtures → run；
    知识库来源用例无 limits；run 只跑本卡（fixtures 只作废内容变了的用例的旧结果）。"""
    cmds = {"data": "data --module %s --case %s --render" % (module, cid),
            "limits": "limits --module %s --case %s --results <json>" % (module, cid),
            "check": "check --module %s" % module,
            "fixtures": "fixtures --module %s --stage %s" % (module, sid),
            "run": "run --module %s --stage %s --case %s" % (module, sid, cid)}
    seq = [k for k in REWALK[REWALK.index(start):] if not (kb and k == "limits")]
    return "下一步：" + " → ".join(cmds[k] for k in seq)


def capability_switch_test_value_items(ctx: Ctx, item_fn) -> list[dict[str, Any]]:
    """assets action.switches 默认关时：阶梯启用相关阶须在 _common/config.md 打开测试取值。"""
    gd = (ctx.assets or {}).get("game_def") or {}
    switches = ((gd.get("capabilities") or {}).get("action") or {}).get("switches") or {}
    key = switches.get("chi")
    if not key:
        return []
    from core.pipeline import ladder_ids

    chi_stages = [sid for sid in (ctx.by_id or {}) if ladder_ids.token_in_stage(sid, "CHI")
                  and ctx.enabled(sid) and not ctx.waived(sid)]
    if not chi_stages:
        return []
    # 仅当模块规则显式关闭该开关时强制测试取值；键缺失不挡
    rule = ctx.module_rule or {}
    if key not in rule:
        return []
    try:
        default_on = int(rule[key]) == 1
    except (TypeError, ValueError):
        default_on = bool(rule[key])
    if default_on:
        return []
    values = docs.test_values(ctx.common, type_plugins.op_type())
    if int(values.get(key) or 0) == 1:
        return []
    return [item_fn("CFG-%s" % key.upper().replace("_", "-"), "capability_switch", "fail",
                    "阶梯启用 %s，但 %s 默认关且测试取值未开；"
                    "在 _common/config.md 将测试取值设为 true（影响类型=操作），否则相关窗用例会无权限"
                    % ("、".join(chi_stages[:4]), key))]


def config_override_items(ctx: Ctx, sid: str, cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """模块级测试取值叠到知识库卡、卡内未再声明 → info（不挡闸）。

    类型级声明 home = `2-common/config.md` 测试取值（如 chi_pai）。
    本卡 opt-in（相对规则包默认、仅该卡需要，如 is_guo_shou_hu）必须写在卡/scenario
    「配置变更」6 列表；由 data-schema / promote-writeback 约束，缺节不得静默依赖。"""
    from core.pipeline import data as data_mod
    hit: dict[str, list[str]] = {}
    for c in cases:
        for o in data_mod.config_overrides(ctx.module, c):
            hit.setdefault(o, []).append(c["case_id"])
    return [_item(sid, "config_override", "info",
                  "模块测试取值 %s 叠到知识库卡（%d 张：%s）；"
                  "类型级已在 2-common 声明。本卡独有非默认键仍须在「配置变更」写 6 列"
                  % (o, len(cids), "、".join(cids))) for o, cids in sorted(hit.items())]


def inert_field_items(ctx: Ctx, sid: str, cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """插件钩子 `inert_fields`：scenario.md 写了但编码 / 断言不读的说明性字段 → 按字段聚合报「未生效」（info 提示：
    字段由 data-schema 要求保留作人读摘要，不挡闸；断言以 Action步骤 为准）。"""
    hit: dict[str, list[str]] = {}
    for c in cases:
        path = paths.case_scenario(ctx.module, sid, c["case_id"])
        if path.is_file():
            for name in registry.call_hook(ids.stage_type(sid), "inert_fields", artifacts.read_text(path),
                                           default=[]) or []:
                hit.setdefault(name, []).append(c["case_id"])
    return [_item(sid, "inert_field", "info",
                  "「%s」未生效：编码 / 断言不读该字段，断言以 Action步骤 为准（%d 张：%s）"
                  % (name, len(cids), "、".join(cids))) for name, cids in sorted(hit.items())]


def _sha(path: Path) -> str:
    return artifacts.sha256_file(path) if path.is_file() else ""


def lock_now(ctx: Ctx, case: dict[str, Any]) -> dict[str, Any]:
    from core.pipeline import data as data_mod
    return data_mod.lock_doc(ctx.module, case, ctx.cases_by_id, ladder_row_sha(ctx, case["stage_id"]))


# ── fixture_ready ────────────────────────────────────────────────────────

def gate_fixtures(ctx: Ctx, stages: list[str]) -> tuple[dict[str, Any], dict[str, bool]]:
    items: list[dict[str, Any]] = []
    index = artifacts.read_yaml_or(paths.fixtures_index(ctx.module), None) or {}
    entries = {(e.get("case_id"), int(e.get("players") or 0)): e for e in index.get("fixtures") or []}
    report = artifacts.read_json_or(paths.fixtures_runtime(ctx.module, "compile-report.json"), {}) or {}
    quality = artifacts.read_json_or(paths.fixtures_runtime(ctx.module, "quality.json"), {}) or {}
    ready: dict[str, bool] = {}
    from core.pipeline import data as data_mod
    if paths.authority_debug_so(ctx.module) is None:
        items.append(_item("4-fixtures", "so_prep", "pending",
                           "缺 2-so debug SO；编码可先 fixtures，回放前须 env → so-prep；"
                           "下一步：env --module %s → so-prep" % ctx.module))
    if not stages and not entries:
        items.append(_item("4-fixtures", "empty", "pending", "无 data_ready 阶，未编码；"
                           "data_ready 阶下一步：fixtures --module %s --stage <sid>" % ctx.module))
    elif stages and not entries:
        items.append(_item("4-fixtures", "encode", "pending",
                           "data_ready 已过但未编码；下一步：fixtures --module %s --stage %s"
                           % (ctx.module, stages[0])))
    for sid in stages:
        ok = True
        for c in ctx.stage_cases(sid):
            cid = c["case_id"]
            rep = (report.get("cases") or {}).get(cid) or {}
            if rep.get("status") != "generated":
                ok = False
                items.append(_item(cid, "compile", "fail", "编码未生成: %s" % (rep.get("error") or "未编码")))
            data_yaml = _sha(paths.data_runtime(ctx.module, sid, cid, "data.yaml"))
            for n in ctx.players:
                e = entries.get((cid, n))
                fdir = paths.fixture_dir(ctx.module, cid, n)
                if not e or not (fdir / "scenario.json").is_file() or not (fdir / "expect.json").is_file():
                    ok = False
                    items.append(_item(cid, "fixture", "fail", "%dp fixture 缺失" % n))
                    continue
                if e.get("data_sha256") != data_yaml:
                    ok = False
                    items.append(_item(cid, "expired", "fail", "%dp fixture 与 data.yaml 不一致；%s"
                                       % (n, rewalk(ctx.module, sid, cid, "fixtures"))))
                else:
                    stale = data_mod.stale_fixture_inputs(ctx.module, c, e.get("inputs_sha256") or {})
                    if stale:
                        ok = False
                        items.append(_item(cid, "expired", "fail", "%dp fixture 编码输入已变: %s；%s"
                                           % (n, ", ".join(stale), rewalk(ctx.module, sid, cid, "fixtures"))))
                q = (quality.get("cases") or {}).get("%s/%dp" % (cid, n)) or {}
                if q.get("status") != "pass":
                    ok = False
                    items.append(_item(cid, "quality", "fail", "%dp 质量未过: %s" % (n, q.get("problems") or "未检")))
        ready[sid] = ok
    known = {c["case_id"] for c in ctx.cases}
    for (cid, n) in entries:
        if cid not in known:
            items.append(_item(str(cid), "orphan", "fail", "fixture 无对应用例"))
    return _check("fixture_ready", "4-fixtures", items,
                  [paths.fixtures_index(ctx.module), paths.common_md(ctx.module, "config")]), ready


# ── 汇总 ─────────────────────────────────────────────────────────────────

def design_state(spec: str) -> str:
    """设计终态只到 specified（spec_ready 过）。data/fixture 见验证闸。"""
    return "specified" if spec == "pass" else "todo"


VERIFY_STALE_DIRS = ("test", "1-data", "2-fixtures", "3-run", "4-fixed", "6-env")


def verify_layout_problems(module: str) -> list[str]:
    """验证面目录序号须与 SKILL 步骤一致；旧目录不得残留。"""
    root = paths.verify_dir(module)
    runtime = paths.verify_runtime(module)
    out: list[str] = []
    for name in VERIFY_STALE_DIRS:
        if (root / name).exists():
            out.append("验证面旧目录须迁走: replay-table/%s" % name)
        if (runtime / name).exists():
            out.append("验证面旧目录须迁走: replay-table/runtime/%s" % name)
    return out


DESIGN_STALE_DIRS = ("_common", "0-sources", "1-req", "2-case", "3-plan", "4-stages")
DESIGN_STALE_FILES = (
    ("blueprint/test/PLAN.md", ("test", "PLAN.md")),
    ("blueprint/runtime/test/status.json", ("runtime", "status.json")),
    ("blueprint/runtime/test/coverage.json", ("runtime", "coverage.json")),
)


def design_layout_problems(module: str) -> list[str]:
    """设计人读面不得残留出稿 / fixtures（真相在 verify 3-data / 4-fixtures）。"""
    root = paths.design_dir(module)
    runtime = paths.design_runtime(module)
    out: list[str] = []
    for name in DESIGN_STALE_DIRS:
        if (root / name).exists():
            out.append("设计面旧目录须迁走: blueprint/test/%s" % name)
        if (runtime / name).exists():
            out.append("设计面旧目录须迁走: blueprint/runtime/test/%s" % name)
    for label, (face, name) in DESIGN_STALE_FILES:
        base = root if face == "test" else runtime
        if (base / name).exists():
            out.append("设计面旧文件须迁到 7-check: %s" % label)
    fx = root / "5-fixtures"
    if fx.is_dir():
        out.append("设计面禁止 5-fixtures/（应在 replay-table/4-fixtures）")
    for p in sorted(root.rglob("data.md")):
        out.append("设计面禁止 data.md（出稿为 3-data/.../scenario.md[+settlement.md]）: %s"
                   % p.relative_to(root).as_posix())
    return out

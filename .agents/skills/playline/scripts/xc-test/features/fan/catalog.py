# -*- coding: utf-8 -*-
"""番型家族目录（`_common/fan/rules/families.md`）+ 组合校验；经 hooks.catalog 供 core.kb_catalog 汇总。"""
from __future__ import annotations

import re
from typing import Any

from adapters import feature_rules
from core import fan_composition, paths

FAMILIES_DOC = "_common/fan/rules/families.md"
EMPTY_REASON = "无成员（现有基座 composition 尚无命中该判别的语义键；非漏挂阶）"


def _index_lists_case(base: str, case_id: str) -> bool:
    index = paths.base_dir(base) / fan_composition.feature_dir() / "index.md"
    if not index.is_file():
        return False
    text = index.read_text(encoding="utf-8")
    return ("| %s |" % case_id) in text or text.strip().startswith("| %s " % case_id)


def fan_rows() -> tuple[list[dict[str, Any]], list[str]]:
    """家族 → 成员（语义键）：由各基座 composition.md 派生，家族集合与序取 composition-vocab.md。"""
    v = fan_composition.vocab()
    rows, problems = fan_composition.all_rows(v)
    out: dict[str, dict[str, Any]] = {}
    for fam in v.families:
        fid = fam["id"]
        higher = [x["id"] for x in v.families if int(x["priority"]) < int(fam["priority"])]
        out[fid] = {
            "family": fid,
            "description": fam["name"],
            "priority": int(fam["priority"]),
            "predicate": fam["predicate"],
            "example": fam.get("example") or "",
            "above": higher,
            "members": [],
        }
    for r in rows:
        fam = out.get(r.get("family", ""))
        if fam is None:
            continue
        fam["members"].append({"base": r["base"], "semantic_key": r.get("semantic_key", ""),
                               "fan_name": r.get("fan_name", ""), "composition": r.get("composition", ""),
                               "case_ids": r["cards"], "example": (r["cards"] or [""])[0]})
    for fam in out.values():
        fam["members"].sort(key=lambda m: (m["semantic_key"], m["base"]))
        fam["empty_reason"] = "" if fam["members"] else EMPTY_REASON
    return list(out.values()), problems


def render_families(rows: list[dict[str, Any]]) -> str:
    from core.kb_catalog import link
    fdir = fan_composition.feature_dir()
    lines = [
        "# 番型家族目录",
        "",
        "> **生成索引，勿当教材。** 由 `xc-test kb --write` 生成，禁止手改。  ",
        "> 学习请读：`%s/composition-vocab.md` + 各基座 `%s/composition.md`（语义键，无番型 ID）。"
        "脊柱入口：`_common/README.md`。" % (fdir, fdir),
        "> **区分**：每族有判别谓词 + 优先级；组合归入「判别成立的最高优先家族」"
        "（与兄弟族互斥，非包含）。成员数=0 = 现有基座 composition 未覆盖该判别，不是漏挂阶。",
        "",
        "## 总览",
        "",
        "| 优先级 | 家族ID | 家族 | 判别 | 例 | 成员数 | 说明 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        note = row.get("empty_reason") or "—"
        lines.append("| %s | %s | %s | %s | %s | %d | %s |" % (
            row.get("priority", ""), row["family"], row["description"],
            row.get("predicate") or "—", row.get("example") or "—",
            len(row["members"]), note))
    for row in rows:
        above = row.get("above") or []
        above_text = ("优先于本族：%s" % "、".join(above)) if above else "无（最高优先）"
        lines += ["", "## %s %s" % (row["family"], row["description"]), "",
                  "| 项 | 内容 |", "| --- | --- |",
                  "| 优先级 | %s |" % row.get("priority", ""),
                  "| 判别 | %s |" % (row.get("predicate") or "—"),
                  "| 例 | %s |" % (row.get("example") or "—"),
                  "| 上压 | %s |" % above_text,
                  "| 兄弟边界 | 同时满足更高优先家族判别时归他族；本族为最高成立者独占候选（互斥，非包含） |"]
        if not row["members"]:
            lines += ["| 成员 | %s |" % (row.get("empty_reason") or EMPTY_REASON)]
            continue
        lines += ["", "| 语义键 | 基座 | 番型名 | 组合 | 案例 |",
                  "| --- | --- | --- | --- | --- |"]
        for m in row["members"]:
            ex = m.get("example") or ""
            case_text = "[%s](%s)" % (ex, link(m["base"], fdir, ex)) if ex else "—"
            lines.append("| %s | %s | %s | %s | %s |" % (m["semantic_key"], m["base"], m["fan_name"],
                                                       m["composition"] or "—", case_text))
    return "\n".join(lines) + "\n"


_NUM_RE = re.compile(r"(?<![0-9])[0-9]{4}(?![0-9])")


def _parent_bases(base: str) -> set[str]:
    from adapters import kb as kb_ad
    try:
        return {str(b) for b in kb_ad.resolve_chain(base)} - {str(base)}
    except Exception:  # noqa: BLE001 - 链损坏由 kb 目录检查另报
        return set()


def composition_problems() -> list[str]:
    """kb --check：组合写法逐字、家族判别、语义键唯一 / 同构同键、关系引用、卡与牌面、规则条件一致、_common 无游戏 ID。"""
    try:
        v = fan_composition.vocab()
    except (FileNotFoundError, ValueError) as e:
        return ["组合词表: %s" % e]
    rows, problems = fan_composition.all_rows(v)
    by_canon: dict[str, tuple[str, str]] = {}
    by_key: dict[str, tuple[str, str]] = {}
    fan_ids: set[str] = set()
    for base in fan_composition.bases():
        mine = [r for r in rows if r["base"] == base]
        keys = [r.get("semantic_key", "") for r in mine]
        chain_keys = set(keys) | {r.get("semantic_key", "") for r in rows if r["base"] in _parent_bases(base)}
        ids_ = [r.get("fan_id", "") for r in mine]
        problems += ["%s: 语义键重复 %s" % (base, k) for k in sorted({k for k in keys if keys.count(k) > 1})]
        problems += ["%s: ID 重复 %s" % (base, k) for k in sorted({k for k in ids_ if k and ids_.count(k) > 1})]
        try:
            rules = feature_rules.load(base, fan_composition.feature_dir())["rules"]
        except (FileNotFoundError, ValueError):
            rules = {}
        names = {str(k): str(x) for k, x in (rules.get("fan_names") or {}).items()}
        conds = rules.get("fan_conditions") or {}
        fan_ids |= set(names) | {str(k) for k in (rules.get("fan_id_aliases") or {})} | set(ids_)
        for r in mine:
            key, tag = r.get("semantic_key", ""), "%s/%s" % (base, r.get("semantic_key", ""))
            if not fan_composition._KEY_RE.match(key):
                problems.append("%s: 语义键须为 [a-z0-9_-]+（可带 @CFG=值）" % tag)
            if r["norm"] is None:
                continue
            problems += ["%s: %s" % (tag, p) for p in fan_composition.form_problems(r["composition"], v)]
            judged = fan_composition.family_of(r["raw"], v)
            if r.get("family") != judged:
                problems.append("%s: 家族须为判别最高优先家族 %s（现 %s）" % (tag, judged or "—", r.get("family")))
            problems += ["%s: %s" % (tag, p) for p in fan_composition.relation_problems(r.get("relation", ""), v)]
            for ref in fan_composition.relation_refs(r.get("relation", "")):
                if ref in chain_keys or ref in v.relation_targets:
                    continue
                problems.append("%s: 关系引用的语义键不在本基座及其继承链: %s" % (tag, ref))
            if names and names.get(str(r.get("fan_id"))) != r.get("fan_name"):
                problems.append("%s: ID / 名称与规则包 fan_names 不一致" % tag)
            for cid in r["cards"]:
                card = fan_composition.card_path(base, cid)
                if not card.is_file():
                    # overlay 清洁跑：composition 仍登记语义键，卡待写回；index 已点名却缺卡才红。
                    from core import baseline_kb

                    if base != baseline_kb.game_id() and not _index_lists_case(base, cid):
                        continue
                    problems.append("%s: 案例卡不存在 %s" % (tag, cid))
                    continue
                src = str(r.get("source") or "")
                if "待 face" not in src and "face 解析" not in src:
                    problems += ["%s: 卡 %s 牌面不满足组合 %s" % (tag, cid, p)
                                 for p in fan_composition.face_problems(card, r["norm"], v)]
            cond = conds.get(r.get("fan_name")) or {}
            if cond:
                no_cai = r["norm"].get("cai") == {0}
                same_suit = r["norm"].get("suit") == {1} and r["norm"].get("honor") == {"none"}
                if bool(cond.get("no_cai")) != no_cai:
                    problems.append("%s: 规则条件 no_cai 须与组合 cai=0 一致" % tag)
                if no_cai and bool(cond.get("same_suit")) != same_suit:
                    problems.append("%s: 规则条件 same_suit 须与组合 suit=1; honor=none 一致" % tag)
            canon = fan_composition.render(r["norm"], v)
            stem = key.split("@")[0]
            if canon in by_canon and by_canon[canon][1].split("@")[0] != stem:
                problems.append("%s: 组合与 %s/%s 相同，语义键须相同" % ((tag,) + by_canon[canon]))
            by_canon.setdefault(canon, (base, key))
            if key in by_key and by_key[key][0] != base:
                other = next(x for x in rows if x["base"] == by_key[key][0] and x.get("semantic_key") == key)
                if other["norm"] is not None and fan_composition.render(other["norm"], v) != canon:
                    problems.append("%s: 与 %s/%s 同语义键但组合不同" % ((tag,) + by_key[key]))
            by_key.setdefault(key, (base, key))
    common = paths.KB_ROOT / "_common"
    for p in sorted(common.rglob("*")) if common.is_dir() else []:
        if not p.is_file() or p.suffix not in (".md", ".yaml", ".yml"):
            continue
        text = p.read_text(encoding="utf-8")
        for frag in v.number_whitelist:
            text = text.replace(frag, "")
        hits = sorted({m.group(0) for m in _NUM_RE.finditer(text) if m.group(0) in fan_ids})
        if hits:
            problems.append("_common 不得出现游戏 ID: %s（%s）" % (p.relative_to(paths.KB_ROOT), "、".join(hits)))
    return problems


def catalog() -> dict[str, Any]:
    families, problems = fan_rows()
    vp = fan_composition.vocab_path()
    from core import artifacts
    return {
        "docs": {FAMILIES_DOC: render_families(families)},
        "json": {"fan_families": families, "fans": fan_composition.fan_entries(),
                 "vocab_sha": artifacts.sha256_file(vp) if vp else ""},
        "problems": problems + composition_problems(),
    }

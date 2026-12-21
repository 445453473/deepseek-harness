# -*- coding: utf-8 -*-
"""公共目录生成：各类型插件 `catalog` 钩子产出的人读目录 + `1-sources/kb-catalog.json`（机器读）。

唯一事实源是各基座 rules/index/data；本模块只汇总，不新增业务判断。
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from adapters import feature_rules
from core import artifacts, fan_composition, kbmd, markdown, paths, registry

SCHEMA = "xflow-source-kb-catalog"
# 人读说法 → 机读词。表里写中文，读回来仍是原来的词。
_LADDER_READ = {
    "map_status": {"已挂上": "active"},
    "assertion_profile": {"有权限窗": "window", "无权限窗": "no_window", "应被拒绝": "reject"},
    # 负向→POS：无窗/禁手按真实权限断言，不再产 NEG 维；NEG 只解析存量 CASE_ID
    "boundary": {
        "正向": "POS", "负向": "POS", "边界": "BND",
        "多个": "MULTI", "多候选": "MULTI",
    },
}
_PROVENANCE_READ = {"待人工确认": "agent_provisional"}


def _game_bases() -> list[str]:
    out: list[str] = []
    if not paths.KB_ROOT.is_dir():
        return out
    for path in sorted(paths.KB_ROOT.iterdir()):
        if not path.is_dir() or path.name.startswith("_"):
            continue
        if (path / "test-config.yaml").is_file():
            out.append(path.name)
    return out


def _feature_bases(feature: str) -> list[str]:
    return [base for base in _game_bases()
            if (paths.base_dir(base) / feature / "index.md").is_file()]


def game_bases() -> list[str]:
    return _game_bases()


def feature_bases(feature: str) -> list[str]:
    return _feature_bases(feature)


def link(base: str, feature: str, case_id: str) -> str:
    # 文档位于 _common/<feature>/rules/ → 回到知识库根
    return "../../../%s/%s/data/%s.md" % (base, feature, case_id)


def md_cell(value: Any) -> str:
    return str(value or "—").replace("|", "／").replace("\n", " ").strip()


# --------------------------------------------------------------------- public

LADDER_MAP = "ladder-map.md"


def ladder_map(fdir: Path) -> dict[str, Any]:
    """`<base>/<feature>/ladder-map.md` → {cases, gaps, disabled, deferred}
    （`## 挂阶` / `## 缺口` / `## 不启用` / `## 未挂`）。"""
    path = fdir / LADDER_MAP
    if not path.is_file():
        return {}
    doc = kbmd.parse(artifacts.read_text(path))
    cases = []
    for r in kbmd.table(doc, "挂阶", required=False, columns=("case_id", "stage_id")):
        row = {k: v for k, v in r.items() if k != "source"}
        row["standard_example"] = r.get("standard_example") == "是"
        for field, table in _LADDER_READ.items():
            if row.get(field):
                row[field] = table.get(str(row[field]).strip(), row[field])
        if r.get("source"):
            row["provenance"] = _PROVENANCE_READ.get(str(r["source"]).strip(), r["source"])
        if r.get("card"):
            row["kb_path"] = row.pop("card")
        cases.append(row)
    gaps = [{"stage_id": r.get("stage_id"), "use": r.get("use") or "",
             "refs": kbmd.multi(r.get("refs")), "status": r.get("status")}
            for r in kbmd.table(doc, "缺口", required=False)]
    disabled = [{"stage_id": r.get("stage_id"), "note": r.get("note", "")}
                for r in kbmd.table(doc, "不启用", required=False)]
    deferred = [{"case_id": r.get("case_id"), "note": r.get("note", "")}
                for r in kbmd.table(doc, "未挂", required=False, columns=("case_id",))
                if r.get("case_id")]
    return {"cases": cases, "gaps": gaps, "disabled": disabled, "deferred": deferred}


def ladder_map_problems() -> list[str]:
    """ladder-map.md：挂阶 / 不启用的阶须在阶梯清单；不启用的阶不得挂；同组合签名的阶同一基座只启用一个。"""
    from core.pipeline import ladder_list
    problems = list(ladder_list.ladder_problems())
    by_id = {s["id"]: s for s in ladder_list.build_ladder()["stages"]}
    v = fan_composition.vocab()
    for fdir in sorted(paths.KB_ROOT.glob("*/*/")):
        if fdir.parent.name.startswith("_") or not (fdir / LADDER_MAP).is_file():
            continue
        tag = "%s/%s/%s" % (fdir.parent.name, fdir.name, LADDER_MAP)
        try:
            doc = ladder_map(fdir)
        except kbmd.KbmdError as e:
            problems.append("%s: %s" % (tag, e))
            continue
        active = {str(c.get("stage_id")) for c in doc["cases"] if c.get("map_status") == "active"}
        listed = active | {str(g.get("stage_id")) for g in doc["gaps"]} | {str(d.get("stage_id")) for d in doc["disabled"]}
        problems += ["%s: 阶不在阶梯清单: %s" % (tag, sid) for sid in sorted(listed) if sid not in by_id]
        problems += ["%s: 不启用的阶仍有挂阶: %s" % (tag, d["stage_id"]) for d in doc["disabled"]
                     if d["stage_id"] in active]
        seen: dict[str, str] = {}
        for sid in sorted(active):
            sig = (by_id.get(sid) or {}).get("signature")
            if not sig:
                continue
            raw, probs = fan_composition.parse(sig["composition"], v)
            canon = sig["composition"] if probs else fan_composition.render(fan_composition.normalize(raw, v), v)
            if canon in seen:
                problems.append("%s: %s 与 %s 组合签名相同，同一基座只启用一个" % (tag, sid, seen[canon]))
            seen.setdefault(canon, sid)
        hung = {str(c.get("case_id")) for c in doc["cases"] if c.get("case_id")}
        deferred = {str(d.get("case_id")) for d in doc.get("deferred") or [] if d.get("case_id")}
        data_ids = {p.stem for p in (fdir / "data").glob("*.md")} if (fdir / "data").is_dir() else set()
        problems += ["%s: 未挂无 data 卡: %s" % (tag, cid) for cid in sorted(deferred - data_ids)]
        problems += ["%s: 同时出现在挂阶与未挂: %s" % (tag, cid) for cid in sorted(hung & deferred)]
        problems += ["%s: data 卡既未挂阶也未登记未挂: %s" % (tag, cid)
                     for cid in sorted(data_ids - hung - deferred)]
        for gap in doc.get("gaps") or []:
            sid = str(gap.get("stage_id") or "")
            if not str(gap.get("use") or "").strip():
                problems.append("%s: 缺口缺用途: %s" % (tag, sid))
            for ref in gap.get("refs") or []:
                if ref not in data_ids:
                    problems.append("%s: 缺口参考用例无卡: %s → %s" % (tag, sid, ref))
    return problems


def _index_fields(fdir: Path) -> dict[str, dict[str, str]]:
    """index.md 边界与用例维度。边界常空时脚手架回落登记表；用例维度是这张卡的用途。"""
    idx = fdir / "index.md"
    if not idx.is_file():
        return {}
    out: dict[str, dict[str, str]] = {}
    for table in markdown.parse_tables(artifacts.read_text(idx)):
        if not table or "用例ID" not in table[0]:
            continue
        for row in table:
            cid = str(row.get("用例ID") or "").strip()
            if not cid:
                continue
            out[cid] = {
                "boundary": str(row.get("边界") or "").strip(),
                "use": str(row.get("用例维度") or "").strip(),
            }
    return out


def case_rows() -> list[dict[str, Any]]:
    """全部基座卡（data/*.md）+ ladder-map 挂阶 / 基准例标记；供 kb_ref 存在性与起点阶基准例校验。"""
    rows: list[dict[str, Any]] = []
    if not paths.KB_ROOT.is_dir():
        return rows
    for base_dir in sorted(p for p in paths.KB_ROOT.iterdir() if p.is_dir() and not p.name.startswith("_")):
        base = base_dir.name
        for feature in registry.names():
            fdir = base_dir / feature
            if not fdir.is_dir():
                continue
            mapped: dict[str, list[dict[str, Any]]] = defaultdict(list)
            doc = ladder_map(fdir)
            indexed = _index_fields(fdir)
            for row in doc.get("cases") or []:
                mapped[str(row.get("case_id") or "")].append(row)
            ids_seen: set[str] = set()
            for data in sorted((fdir / "data").glob("*.md")) if (fdir / "data").is_dir() else []:
                cid = data.stem
                ids_seen.add(cid)
                card_text = data.read_text(encoding="utf-8")
                head = next((ln[2:].strip() for ln in card_text.splitlines() if ln.startswith("# ")), "")
                card_use = ""
                for ln in card_text.splitlines():
                    if ln.startswith("| 用例维度 |"):
                        card_use = ln.strip().strip("|").split("|")[1].strip()
                        break
                maps = mapped.get(cid) or [{}]
                for m in maps:
                    rows.append({
                        "base": base, "feature": feature, "case_id": cid,
                        "kb_path": "%s/%s/data/%s.md" % (base, feature, cid),
                        "summary": head,
                        "stage_id": m.get("stage_id"),
                        "standard_example": bool(m.get("standard_example")),
                        "map_status": m.get("map_status"),
                        "boundary": m.get("boundary") or (indexed.get(cid) or {}).get("boundary") or "",
                        "use": (indexed.get(cid) or {}).get("use") or card_use,
                        "mirror_of": m.get("mirror_of") or "",
                    })
            for cid, maps in mapped.items():
                if cid and cid not in ids_seen:
                    for m in maps:
                        rows.append({"base": base, "feature": feature, "case_id": cid, "kb_path": None,
                                     "summary": "", "stage_id": m.get("stage_id"),
                                     "standard_example": bool(m.get("standard_example")),
                                     "map_status": m.get("map_status"),
                                     "boundary": m.get("boundary") or (indexed.get(cid) or {}).get("boundary") or "",
                                     "use": (indexed.get(cid) or {}).get("use") or "",
                                     "missing_data": True})
            for gap in doc.get("gaps") or []:
                rows.append({"base": base, "feature": feature, "case_id": None, "kb_path": None,
                             "summary": "", "stage_id": gap.get("stage_id"), "standard_example": False,
                             "map_status": gap.get("status") or "gap", "gap": True,
                             "use": gap.get("use") or ""})
    return rows


NON_MD_WHITELIST = ("*/test-config.yaml", "*/*/rules/%s" % feature_rules.CONFIG)
EMBED_DOC_WHITELIST = ("_common/*/rules/fixture.md",)
_EMBED_RE = re.compile(r"^```\s*(yaml|yml|json)\b", re.M)


def format_problems() -> list[str]:
    """全 md 化守门：非 md 只许白名单文件；config.yaml 键白名单与 knowledge.md 节/列登记；md 不嵌 yaml/json 数据块。"""
    problems: list[str] = []
    root = paths.KB_ROOT
    for path in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix != ".md"):
        rel = path.relative_to(root)
        if not any(rel.match(pat) and len(rel.parts) == len(pat.split("/")) for pat in NON_MD_WHITELIST):
            problems.append("非 md 文件不在白名单: %s" % rel)
    for cfg in sorted(root.glob("*/*/rules/%s" % feature_rules.CONFIG)):
        owner, feature = cfg.parts[-4], cfg.parts[-3]
        try:
            feature_rules._load_chain(owner, feature)
        except (ValueError, FileNotFoundError, kbmd.KbmdError) as e:
            problems.append("%s: %s" % (cfg.relative_to(root), e))
    for md in sorted(root.rglob("*.md")):
        rel = md.relative_to(root)
        if any(rel.match(pat) for pat in EMBED_DOC_WHITELIST):
            continue
        for m in _EMBED_RE.finditer(md.read_text(encoding="utf-8")):
            problems.append("%s: md 内嵌 %s 数据块（改为表格或 config.yaml）" % (rel, m.group(1)))
    return problems


CONSUME_DOC = "_common/CONSUME.md"


def global_case_id_problems(rows: list[dict[str, Any]] | None = None) -> list[str]:
    """kb_id（case_id）跨基座必须全局唯一：`kb_row(ref)` 仅按 case_id 解析。"""
    by_id: dict[str, list[str]] = defaultdict(list)
    for r in rows if rows is not None else case_rows():
        cid = str(r.get("case_id") or "")
        if not cid or not r.get("kb_path"):
            continue
        base = str(r.get("base") or "")
        if base and base not in by_id[cid]:
            by_id[cid].append(base)
    return ["全局 kb_id 冲突 %s：基座 %s" % (cid, "、".join(bases))
            for cid, bases in sorted(by_id.items()) if len(bases) > 1]


def case_id_form_problems(rows: list[dict[str, Any]] | None = None) -> list[str]:
    """kb_id 须合类型标准（Index 卡契约的编号面）；见 ids.kb_id_problem。"""
    from core.pipeline import ids as pipe_ids
    out: list[str] = []
    for r in rows if rows is not None else case_rows():
        cid = str(r.get("case_id") or "")
        if not cid or not r.get("kb_path"):
            continue
        feat = str(r.get("feature") or "")
        typ = pipe_ids.FEATURE_TYPE.get(feat) or feat
        bad = pipe_ids.kb_id_problem(cid, typ)
        if bad:
            out.append("%s/%s/%s: %s" % (r.get("base"), feat, cid, bad))
    return out


def index_section_problems(rows: list[dict[str, Any]] | None = None) -> list[str]:
    """每张 data 卡须有 Index段：语义定义 / 验什么 / 限制。"""
    from core import markdown
    out: list[str] = []
    need = ("语义定义", "验什么", "限制")
    for r in rows if rows is not None else case_rows():
        rel = r.get("kb_path")
        cid = str(r.get("case_id") or "")
        if not rel or not cid:
            continue
        path = paths.KB_ROOT / str(rel)
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        titles = [ln[3:].strip() for ln in text.splitlines() if ln.startswith("## ")]
        for name in need:
            if name not in titles:
                out.append("%s/%s/%s: 缺 Index段 ## %s" % (r.get("base"), r.get("feature"), cid, name))
        sem = markdown.section_text(text, "语义定义")
        if "验证点" in sem or "场景流程" in sem:
            out.append("%s/%s/%s: 语义定义禁含「验证点/场景流程」" % (
                r.get("base"), r.get("feature"), cid))
    return out


def render_consume(parts: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    """跨基座消费**附录**（非学习脊柱入口）：去重清单 / 家族 / 阶梯 / catalog。

    学习脊柱真源：`_common/README.md`。手改本文件会被 `kb --write` 覆盖。
    """
    n_cards = sum(1 for r in rows if r.get("kb_path"))
    # 路径与标签由插件目录拼出，避免 L1 写死类型字面量
    entry_rows: list[str] = []
    scale_rows: list[str] = ["| 有卡用例 | %d |" % n_cards]
    for plug in registry.plugins():
        name = str(plug.get("_dir") or plug.get("name") or "")
        if not name:
            continue
        common = paths.KB_ROOT / "_common" / name / "rules"
        if (common / "catalog.md").is_file():
            entry_rows.append(
                "| %s 去重清单 | `_common/%s/rules/catalog.md` | 同名且同功能才过滤；新卡先查再造 |"
                % (name, name))
            scale_rows.append("| %s 清单行 | %d |" % (
                name, len(parts.get("%s_dimensions" % name) or [])))
        if (common / "families.md").is_file():
            entry_rows.append(
                "| %s 家族目录 | `_common/%s/rules/families.md` | 语义键 × 家族；跨基座选型 |"
                % (name, name))
            scale_rows.append("| %s 家族 | %d |" % (
                name, len(parts.get("%s_families" % name) or [])))
    # 插件未写出清单或家族行时，用钩子汇总的计数补规模表
    if not any("清单行" in r for r in scale_rows):
        scale_rows.append("| 维度清单行 | %d |" % len(parts.get("operation_dimensions") or []))
    if not any("家族 |" in r for r in scale_rows):
        scale_rows.append("| 家族 | %d |" % len(parts.get("fan_families") or []))
    scale_rows.append("| 游戏基座 | %d |" % len(_game_bases()))
    lines = [
        "# 知识库消费面（跨基座 · **附录**）",
        "",
        "> 本文件由 `xc-test kb --write` 生成，禁止手改。  ",
        "> **不是**学习脊柱入口：Agent 先读 `_common/README.md` 脊柱，再用本文做跨基座发现/去重。"
        "卡仍分仓 `<base>/<feature>/data`。",
        "",
        "## 入口（附录索引）",
        "",
        "| 面 | 路径 | 用途 |",
        "| --- | --- | --- |",
        *entry_rows,
        "| 阶梯清单 | `_common/ladder/ladder-list.md` | 各类型阶与依赖（唯一来源） |",
        "| 需求覆盖口径 | `_common/ladder/req-coverage.md` | 3-req 导出/抽取/分类 + 按类型挂阶（非阶段清单） |",
        "| 大类登记 | `_common/ladder/taxonomy.md` | 阶大类 / 小类词表 |",
        "| 类型分类方法 | `_common/ladder/fan-stages.md` | 主维 / 门清分阶 / 单差分 |",
        "| 组合词表 | `_common/<feature>/composition-vocab.md` | 键 / 家族 / 关系靶 |",
        "| 机读目录 | 模块 `1-sources/kb-catalog.json` | 全基座卡 + 挂阶；`sources` / `kb --write` 写出 |",
        "",
        "## 规模（生成时快照）",
        "",
        "| 项 | 数 |",
        "| --- | ---: |",
        *scale_rows,
        "",
        "## 回写后必做",
        "",
        "标准清单：`skills/"
        "gamelogic/7-test-kb-evolve-skill/references/policies/promote-writeback.md`"
        "（一事一地；禁止手改本文件）。",
        "",
        "1. `cli.py kb --write`（或 `sources` / promote `--apply`）刷新本文件与 catalog/families；",
        "2. `cli.py kb --check`：目录新鲜、全局 kb_id 不冲突、编号合类型标准、Index段齐；",
        "3. 新卡：清单有条目；分节合 data-schema；挂阶只写 `ladder-map` **差分行**（不抄全表）；",
        "4. 读 warn：未挂阶 / 挂阶无卡 / identical 同名同功能 → 禁止再开一张。",
        "",
    ]
    return "\n".join(lines)


def _deferred_case_ids() -> set[tuple[str, str, str]]:
    """`(base, feature, case_id)` 已在 ladder-map `## 未挂` 显式登记。"""
    out: set[tuple[str, str, str]] = set()
    if not paths.KB_ROOT.is_dir():
        return out
    for base_dir in sorted(p for p in paths.KB_ROOT.iterdir() if p.is_dir() and not p.name.startswith("_")):
        for feature in registry.names():
            fdir = base_dir / feature
            for row in (ladder_map(fdir).get("deferred") or []):
                cid = row.get("case_id")
                if cid:
                    out.add((base_dir.name, feature, str(cid)))
    return out


def warn_items(parts: dict[str, Any] | None = None,
               rows: list[dict[str, Any]] | None = None) -> list[str]:
    """明确 warn（不红）：未挂阶（且未登记「未挂」）、挂阶无卡、操作清单 identical 同名同功能。"""
    rows = rows if rows is not None else case_rows()
    deferred = _deferred_case_ids()
    warns: list[str] = []
    unmapped = ["%s/%s/%s" % (r.get("base"), r.get("feature"), r.get("case_id"))
                for r in rows
                if r.get("kb_path") and r.get("case_id") and not r.get("stage_id")
                and not r.get("gap")
                and (r.get("base"), r.get("feature"), r.get("case_id")) not in deferred]
    if unmapped:
        sample = "、".join(unmapped[:8]) + ("…" if len(unmapped) > 8 else "")
        warns.append("未挂 ladder-map：%d 张（%s）" % (len(unmapped), sample))
    overlay_empty = []
    from core import baseline_kb

    if paths.KB_ROOT.is_dir():
        base_id = baseline_kb.game_id()
        for base_dir in sorted(p for p in paths.KB_ROOT.iterdir() if p.is_dir() and not p.name.startswith("_")):
            if base_dir.name == base_id:
                continue
            for feature in registry.names():
                fdir = base_dir / feature
                if not (fdir / "index.md").is_file():
                    continue
                data_ids = list((fdir / "data").glob("*.md")) if (fdir / "data").is_dir() else []
                if not data_ids:
                    overlay_empty.append("%s/%s" % (base_dir.name, feature))
    if overlay_empty:
        warns.append("overlay 无用例（清洁跑或待 promote）：%s" % "、".join(overlay_empty))
    missing = ["%s/%s/%s→%s" % (r.get("base"), r.get("feature"), r.get("case_id"), r.get("stage_id"))
               for r in rows if r.get("missing_data") and r.get("case_id")]
    if missing:
        sample = "、".join(missing[:8]) + ("…" if len(missing) > 8 else "")
        warns.append("挂阶无 data 卡：%d（%s）" % (len(missing), sample))
    if parts is None:
        _docs, parts, _probs = build_parts()
    for row in parts.get("operation_dimensions") or []:
        if row.get("relation") == "identical" and len(row.get("group") or []) > 1:
            ids = "、".join("%s/%s" % (g.get("base"), g.get("case_id")) for g in row["group"])
            warns.append("操作清单 identical（同名同功能）: %s | %s" % (
                row.get("dimension") or "—", ids))
    return warns


def build_parts() -> tuple[dict[str, str], dict[str, Any], list[str]]:
    """插件 catalog 钩子汇总（不含 ladder/format/全局 ID/消费面）。"""
    docs: dict[str, str] = {}
    parts: dict[str, Any] = {}
    problems: list[str] = []
    for _typ, fn in registry.all_hooks("catalog"):
        out = fn() or {}
        docs.update(out.get("docs") or {})
        parts.update(out.get("json") or {})
        problems += list(out.get("problems") or [])
    return docs, parts, problems


def build() -> tuple[dict[str, str], dict[str, Any], list[str]]:
    docs, parts, problems = build_parts()
    rows = case_rows()
    docs[CONSUME_DOC] = render_consume(parts, rows)
    problems = (list(problems) + ladder_map_problems() + format_problems()
                + global_case_id_problems(rows) + case_id_form_problems(rows)
                + index_section_problems(rows))
    json_doc = {
        "schema_version": SCHEMA,
        "generated_at": artifacts.now_iso(),
        "bases": _game_bases(),
        **parts,
        "cases": rows,
    }
    return docs, json_doc, problems


def check() -> list[str]:
    docs, _json_doc, problems = build()
    problems = list(problems)
    for rel, text in docs.items():
        path = paths.KB_ROOT / rel
        if not path.is_file():
            problems.append("目录文档缺失: %s" % rel)
            continue
        if path.read_text(encoding="utf-8").strip() != text.strip():
            problems.append("目录文档未更新: %s（运行 xc-test kb --write）" % rel)
    return problems


def warnings() -> list[str]:
    """kb --check / promote 后打印；不计入 fail。"""
    _docs, parts, _probs = build_parts()
    return warn_items(parts, case_rows())


def write(module: str | None = None) -> list[str]:
    docs, json_doc, problems = build()
    for rel, text in docs.items():
        path = paths.KB_ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    if module:
        artifacts.write_json(paths.sources_dir(module) / "kb-catalog.json", json_doc)
    return list(problems)


def validate_source(path: Path) -> list[str]:
    """1-sources/kb-catalog.json 契约校验。"""
    from core import contracts
    return contracts.check_file(path, SCHEMA)

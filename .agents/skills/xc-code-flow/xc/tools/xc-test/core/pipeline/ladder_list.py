# -*- coding: utf-8 -*-
"""阶梯清单 `ladder-list.md` 解析 + `1-sources/ladder.yaml` 派生。

只做机械解析：md 表格 → 套 / 阶行；派生机读；闭包 / 拓扑序 / 并列组。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from core import artifacts, fan_composition, kbmd, markdown, paths, registry
from core.pipeline import ids

LADDER_LIST = "ladder-list.md"
TAXONOMY = "taxonomy.md"
WAIVE_SECTION = "0.2 无能力词表"
_SIG_RE = re.compile(r"^`?([a-z0-9_-]+)`：`([^`]+?)`?$")
FIELDS = (("base_stage", "change", "must_see", "forbid", "requires", "suggests")
          + tuple(registry.ladder_columns()) + ("dimensions", "waive_when"))


def ladder_list_path() -> Path:
    return paths.ladder_common_dir() / LADDER_LIST


def _col(row: dict[str, str], *names: str) -> str:
    for name in names:
        for key, value in row.items():
            if key == name or key.startswith(name):
                return value
    return ""


def _waive(cell: str, prev: list[str]) -> list[str]:
    text = re.sub(r"（[^）]*）|\([^)]*\)", "", str(cell or "")).strip()
    if text in ("同上",):
        return list(prev)
    if ids.is_empty(text) or text == "deferred":
        return []
    return [t for t in ids.split_ids(text) if re.fullmatch(r"[a-z_]+", t)]


DITTO = "同上"
DITTO_COLUMNS = (("change", "改什么"), ("must_see", "必须看见"), ("forbid", "不要夹带"))


def _ditto(cell: str, prev: str | None) -> str:
    """单元格整格「同上」→ 同表上一阶行已展开的值（无上一行则原样保留，由 ladder_problems 报错）。"""
    return prev if str(cell or "").strip() == DITTO and prev is not None else cell


def signature(cell: str) -> dict[str, str] | None:
    """`语义键`：`组合` → {semantic_key, composition}；空 → None；写法错 → {error}。"""
    text = str(cell or "").strip()
    if ids.is_empty(text):
        return None
    m = _SIG_RE.match(text)
    if not m:
        return {"error": "组合签名须为 `语义键`：`组合`: %s" % text}
    return {"semantic_key": m.group(1), "composition": m.group(2)}


def _base_stage(cell: str) -> str | None:
    text = str(cell or "").strip()
    m = ids.STAGE_RE.match(text.split("（")[0].strip())
    return m.group(0) if m else None


def _sections(text: str) -> list[tuple[str, str]]:
    """按 `## ` / `### ` 切段：[(标题, 正文)]。"""
    out: list[tuple[str, str]] = []
    title, buf = "", []
    for line in text.splitlines():
        if line.startswith("## ") or line.startswith("### "):
            out.append((title, "\n".join(buf)))
            title, buf = line.lstrip("#").strip(), []
        else:
            buf.append(line)
    out.append((title, "\n".join(buf)))
    return out


def parse(text: str | None = None) -> list[dict[str, Any]]:
    """ladder-list.md → 行（按出现顺序）。"""
    if text is None:
        text = artifacts.read_text(ladder_list_path())
    rows: list[dict[str, Any]] = []
    for title, body in _sections(text):
        unified_change = ""
        m = re.search(r"统一改什么：`([^`]+)`", body)
        if m:
            unified_change = m.group(1)
        extra_req: list[str] = []
        m = re.search(r"全部另需\s*([A-Z0-9、\-，, ]+)", body)
        if m:
            extra_req = [x for x in ids.split_ids(m.group(1)) if ids.STAGE_RE.match(x)]
        for table in markdown.parse_tables(body):
            if not table or "阶ID" not in table[0]:
                continue
            prev_waive: list[str] = []
            prev_text: dict[str, str] = {}
            for raw in table:
                sid = raw.get("阶ID", "").strip("*").strip()
                if not ids.STAGE_RE.match(sid):
                    continue
                cls = _col(raw, "大类/小类", "大类")
                class_id, _, subclass_id = cls.partition("/")
                requires = [x for x in ids.split_ids(_col(raw, "必需依赖")) if ids.STAGE_RE.match(x)]
                if "另加" in "".join(raw.keys()):
                    requires = requires + [x for x in extra_req if x not in requires]
                waive = _waive(_col(raw, "无能力"), prev_waive)
                prev_waive = waive
                text_cols = {key: _ditto(_col(raw, cn), prev_text.get(key)) for key, cn in DITTO_COLUMNS}
                text_cols["change"] = text_cols["change"] or unified_change
                prev_text = text_cols
                extra = {key: _col(raw, cn) for key, cn in registry.ladder_columns().items()}
                rows.append({
                    "id": sid,
                    "section": title,
                    "order": int(raw.get("序") or 0) if str(raw.get("序") or "").isdigit() else 0,
                    "class_id": class_id.strip(),
                    "subclass_id": subclass_id.strip() or None,
                    "name": raw.get("名称", ""),
                    "base_stage": _base_stage(_col(raw, "基于阶")),
                    **text_cols,
                    "requires": requires,
                    "suggests": [x for x in ids.split_ids(_col(raw, "建议依赖")) if ids.STAGE_RE.match(x)],
                    **{key: None if ids.is_empty(v) else v for key, v in extra.items()},
                    "dimensions": [d for d in ids.split_ids(_col(raw, "维度")) if d in ids.DIMENSIONS],
                    "waive_when": waive,
                    "deferred_marker": _col(raw, "无能力").strip() == "deferred",
                    "signature": signature(_col(raw, "组合签名")),
                })
    return rows


def suites(text: str | None = None) -> dict[tuple[str, str], dict[str, Any]]:
    """`## 0. 套` 表 → {(类型, 套): {status, closure_template}}。"""
    if text is None:
        text = artifacts.read_text(ladder_list_path())
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for table in markdown.parse_tables(text):
        if not table or "套" not in table[0] or "阶ID" in table[0]:
            continue
        for raw in table:
            kind, suite = raw.get("类型", "").strip(), raw.get("套", "").strip()
            if not kind or not suite:
                continue
            closure = _col(raw, "结案模板")
            out[(kind, suite)] = {
                "name": raw.get("名称", "").strip(),
                "status": "deferred" if raw.get("状态", "").strip().startswith("deferred") else "enabled",
                "closure_template": [] if ids.is_empty(closure) else
                [x for x in ids.split_ids(closure) if ids.STAGE_RE.match(x)],
            }
    return out


def _suite_of(sid: str) -> str:
    parts = sid.split("-")
    return parts[1] if len(parts) > 1 else ""


def taxonomy_path() -> Path:
    return paths.ladder_common_dir() / TAXONOMY


def _taxonomy(feature: str) -> dict[str, Any]:
    """taxonomy.md `## <feature>` → {feature, classes: [{class_id, name, suite, desc?, subclasses?}]}。"""
    path = taxonomy_path()
    if not path.is_file():
        return {}
    doc = kbmd.parse(artifacts.read_text(path))
    if feature not in doc["sections"]:
        return {}
    classes = []
    for r in kbmd.table(doc, feature, "大类", columns=("class_id", "name", "suites")):
        c = {"class_id": r["class_id"], "name": r.get("name", ""), "suite": r.get("suites", "")}
        if r.get("desc"):
            c["desc"] = r["desc"]
        classes.append(c)
    by_id = {c["class_id"]: c for c in classes}
    for r in kbmd.table(doc, feature, "小类", required=False):
        if r.get("class_id") in by_id:
            by_id[r["class_id"]].setdefault("subclasses", []).append(
                {"subclass_id": r.get("subclass_id", ""), "name": r.get("name", "")})
    return {"feature": feature, "classes": classes}


def waive_vocab(text: str | None = None) -> dict[str, str]:
    """ladder-list.md §0.2 无能力词表 → {词: 含义}。"""
    if text is None:
        text = artifacts.read_text(ladder_list_path())
    for title, body in _sections(text):
        if title == WAIVE_SECTION:
            for table in markdown.parse_tables(body):
                return {r.get("词", "").strip("` "): r.get("含义", "") for r in table if r.get("词")}
    return {}


def build_ladder() -> dict[str, Any]:
    """`ladder-list.md` → ladder.yaml 文档（按插件注册顺序分类型，类型内按表内顺序）。"""
    text = artifacts.read_text(ladder_list_path())
    suite_map = suites(text)
    rows = parse(text)
    stages: list[dict[str, Any]] = []
    for kind in registry.types():
        for row in rows:
            sid = row["id"]
            if ids.stage_type(sid) != kind:
                continue
            suite = _suite_of(sid)
            stages.append({
                "id": sid,
                "type": kind,
                "suite": suite,
                "order": row["order"],
                "class_id": row["class_id"],
                "subclass_id": row["subclass_id"],
                "name": row["name"],
                "status": (suite_map.get((kind, suite)) or {}).get("status", "enabled"),
                **{k: row.get(k) for k in FIELDS},
            })
            if row.get("signature") and "error" not in row["signature"]:
                stages[-1]["signature"] = row["signature"]
    by_id = {s["id"]: s for s in stages}
    groups = parallel_groups(by_id)
    for s in stages:
        s["parallel_group"] = groups.get(s["id"])
    return {"schema_version": "xflow-test-ladder", "stages": stages}


def taxonomy_doc() -> dict[str, Any]:
    return {"schema_version": "xflow-test-taxonomy", **{name: _taxonomy(name) for name in registry.names()}}


def closure(by_id: dict[str, dict[str, Any]], roots: list[str]) -> list[str]:
    """必需依赖传递闭包（含 roots 自身）。"""
    seen: list[str] = []
    stack = list(roots)
    while stack:
        sid = stack.pop()
        if sid in seen:
            continue
        seen.append(sid)
        stack.extend((by_id.get(sid) or {}).get("requires") or [])
    return seen


def upstream(by_id: dict[str, dict[str, Any]], sid: str) -> list[str]:
    """不含自身的必需依赖闭包。"""
    return [x for x in closure(by_id, [sid]) if x != sid]


def topo_order(by_id: dict[str, dict[str, Any]], subset: list[str]) -> tuple[list[str], list[str]]:
    """(顺序, 成环/缺依赖问题)；同层按 (插件注册顺序, order) 稳定排序。"""
    pending = set(subset)
    done: list[str] = []
    problems: list[str] = []
    rank = {t: i for i, t in enumerate(registry.types())}
    while pending:
        ready = [s for s in pending
                 if all(d in done or d not in pending for d in (by_id.get(s) or {}).get("requires") or [])]
        if not ready:
            problems.append("依赖成环: %s" % ",".join(sorted(pending)))
            break
        ready.sort(key=lambda s: (rank.get(ids.stage_type(s), 9), (by_id.get(s) or {}).get("order") or 0, s))
        for s in ready:
            done.append(s)
            pending.discard(s)
    return done, problems


def parallel_groups(by_id: dict[str, dict[str, Any]]) -> dict[str, str]:
    """同一 (类型, 依赖集合) 且多于一阶 → 并列组 `P-<首阶>`。"""
    buckets: dict[tuple[str, tuple[str, ...]], list[str]] = {}
    for sid, row in by_id.items():
        reqs = tuple(sorted(row.get("requires") or []))
        if not reqs:
            continue
        buckets.setdefault((ids.stage_type(sid), reqs), []).append(sid)
    out: dict[str, str] = {}
    for members in buckets.values():
        if len(members) < 2:
            continue
        members.sort(key=lambda s: ((by_id.get(s) or {}).get("order") or 0, s))
        for sid in members:
            out[sid] = "P-%s" % members[0]
    return out


def _stage_leaf(sid: str) -> str:
    m = ids.STAGE_RE.match(str(sid or ""))
    return (m.group(3) if m else str(sid or "")).lower()


def _order_key(by_id: dict[str, dict[str, Any]], sid: str) -> tuple:
    st = by_id.get(sid) or {}
    return (st.get("order") or 0, sid)


def _partition_line_stages(by_id: dict[str, dict[str, Any]], members: list[str]) -> list[list[str]]:
    """子图内拆线：硬 requires 边串行；多后继分叉；多前驱汇合另起线。"""
    member_set = set(members)
    preds = {s: [r for r in (by_id.get(s) or {}).get("requires") or [] if r in member_set]
             for s in members}
    succs: dict[str, list[str]] = {s: [] for s in members}
    for s, ps in preds.items():
        for p in ps:
            succs.setdefault(p, []).append(s)
    for s in succs:
        succs[s].sort(key=lambda x: _order_key(by_id, x))

    def follow(start: str, assigned: set[str]) -> list[str]:
        path = [start]
        cur = start
        while True:
            # 只跟「唯一前驱=当前」的后继；汇合点（多前驱）不并入
            kids = [c for c in succs.get(cur) or []
                    if c not in assigned and c not in path and preds.get(c) == [cur]]
            # 多个独占后继 → 分叉，各起新线
            if len(kids) != 1:
                break
            path.append(kids[0])
            cur = kids[0]
        return path

    assigned: set[str] = set()
    lines: list[list[str]] = []
    # 先处理入口/汇合点；再扫漏网（分叉后继）
    seeds = [s for s in members if len(preds[s]) != 1]
    seeds += [s for s in members if len(preds[s]) == 1]
    for start in sorted(seeds, key=lambda s: _order_key(by_id, s)):
        if start in assigned:
            continue
        # 单前驱且前驱未入线：等前驱 follow 带走；若前驱已入线但未带走，则本节点为分叉线头
        if len(preds[start]) == 1:
            parent = preds[start][0]
            if parent not in assigned:
                continue
        path = follow(start, assigned)
        for sid in path:
            assigned.add(sid)
        lines.append(path)
    for start in sorted(members, key=lambda s: _order_key(by_id, s)):
        if start in assigned:
            continue
        path = follow(start, assigned)
        for sid in path:
            assigned.add(sid)
        lines.append(path)
    return lines


def derive_lanes(by_id: dict[str, dict[str, Any]],
                 stage_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """并行线划分（跨游通用）：L1=class_id，线内硬 requires 串行；line_slug 优先 subclass+首阶。"""
    want = [s for s in (stage_ids if stage_ids is not None else list(by_id))
            if s in by_id and not ids.is_batch(s)]
    want = [s for s in want if (by_id[s].get("status") or "enabled") == "enabled"]
    buckets: dict[tuple[str, str, str], list[str]] = {}
    for sid in want:
        st = by_id[sid]
        typ = str(st.get("type") or ids.stage_type(sid))
        suite = str(st.get("suite") or "")
        class_id = str(st.get("class_id") or "")
        buckets.setdefault((typ, suite, class_id), []).append(sid)

    lanes: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for (typ, suite, class_id) in sorted(buckets, key=lambda k: (
            list(registry.types()).index(k[0]) if k[0] in registry.types() else 9, k[1], k[2])):
        members = buckets[(typ, suite, class_id)]
        by_sub: dict[str | None, list[str]] = {}
        for sid in members:
            by_sub.setdefault(by_id[sid].get("subclass_id"), []).append(sid)
        for sub in sorted(by_sub, key=lambda x: (x is None, x or "")):
            for stages in _partition_line_stages(by_id, by_sub[sub]):
                head = stages[0]
                leaf = _stage_leaf(head)
                slug = "%s-%s" % (sub, leaf) if sub else leaf
                lane_id = "%s-%s-%s-%s" % (typ, suite, class_id, slug)
                base = lane_id
                n = 2
                while lane_id in seen_ids:
                    lane_id = "%s-%d" % (base, n)
                    n += 1
                seen_ids.add(lane_id)
                stage_set = set(stages)
                external = sorted({
                    r for sid in stages for r in (by_id[sid].get("requires") or [])
                    if r not in stage_set
                })
                lanes.append({
                    "lane_id": lane_id,
                    "type": typ,
                    "suite": suite,
                    "class_id": class_id,
                    "subclass_id": sub,
                    "stages": stages,
                    "external_waits": external,
                })
    return lanes


def lanes_doc(by_id: dict[str, dict[str, Any]],
              stage_ids: list[str] | None = None) -> dict[str, Any]:
    return {"schema_version": "xflow-test-lanes", "lanes": derive_lanes(by_id, stage_ids)}


def lane_problems(by_id: dict[str, dict[str, Any]],
                  lanes: list[dict[str, Any]],
                  stage_ids: list[str] | None = None) -> list[str]:
    """lanes 覆盖 / 互斥 / 线内序 / 无空线。"""
    want = [s for s in (stage_ids if stage_ids is not None else list(by_id))
            if s in by_id and not ids.is_batch(s)
            and (by_id[s].get("status") or "enabled") == "enabled"]
    problems: list[str] = []
    seen: dict[str, str] = {}
    covered: set[str] = set()
    for lane in lanes:
        lid = str(lane.get("lane_id") or "")
        stages = list(lane.get("stages") or [])
        if not lid:
            problems.append("lane 缺 lane_id")
            continue
        if not stages:
            problems.append("%s 无 stages" % lid)
            continue
        for sid in stages:
            if sid not in by_id:
                problems.append("%s 含未登记阶 %s" % (lid, sid))
                continue
            if sid in seen:
                problems.append("%s 与 %s 重复覆盖 %s" % (lid, seen[sid], sid))
            seen[sid] = lid
            covered.add(sid)
        # 线内序须满足：若 A、B 同线且 B requires A，则 A 在 B 前
        idx = {s: i for i, s in enumerate(stages)}
        for sid in stages:
            for dep in (by_id[sid].get("requires") or []):
                if dep in idx and idx[dep] > idx[sid]:
                    problems.append("%s 线内序违反: %s 须在 %s 前" % (lid, dep, sid))
    missing = [s for s in want if s not in covered]
    if missing:
        problems.append("lanes 未覆盖: %s" % ",".join(sorted(missing)[:12]))
    extra = [s for s in covered if s not in want]
    if extra:
        problems.append("lanes 多出非执行阶: %s" % ",".join(sorted(extra)[:12]))
    return problems


def lane_heads(lanes: list[dict[str, Any]], passed: set[str], waived: set[str] | None = None,
               by_id: dict[str, dict[str, Any]] | None = None,
               terminal: set[str] | None = None) -> list[str]:
    """每线第一个未通过、未 waived、未卡死的阶。

    terminal：卡死/耗尽/handed_off 的阶——不独占线头；硬 requires 视其已终态（门控满足，
    不等于通过）。未卡死的 failed 仍作线头（供 repair）。
    """
    skip = set(waived or ())
    term = set(terminal or ())
    done = set(passed) | skip | term
    heads: list[str] = []
    for lane in lanes:
        for sid in lane.get("stages") or []:
            if sid in skip or sid in passed:
                continue
            if sid in term:
                continue  # 卡死：放行同线后续
            if by_id is not None:
                reqs = (by_id.get(sid) or {}).get("requires") or []
                if any(r not in done for r in reqs):
                    break  # 线头未就绪，本线本波次不进 ready
            heads.append(sid)
            break
    return heads


def ladder_problems() -> list[str]:
    """ladder-list.md 自洽校验：ID 唯一、套登记、大类在 taxonomy、依赖存在、基于阶在闭包内、无环。"""
    problems: list[str] = []
    rows = parse()
    seen: set[str] = set()
    for row in rows:
        if row["id"] in seen:
            problems.append("阶 ID 重复: %s" % row["id"])
        seen.add(row["id"])
    suite_map = suites()
    # OP/FAN 可共用 class_id 名（如 main-chain）；按类型分别对照 taxonomy，禁止混表覆盖。
    classes_by_type: dict[str, dict[str, set[str]]] = {}
    for typ, feature in registry.type_feature().items():
        bucket: dict[str, set[str]] = {}
        for c in _taxonomy(feature).get("classes") or []:
            bucket[str(c.get("class_id"))] = {str(s.get("subclass_id")) for s in c.get("subclasses") or []}
        classes_by_type[typ] = bucket
    ladder = build_ladder()
    by_id = {s["id"]: s for s in ladder["stages"]}
    for sid, s in by_id.items():
        if (s["type"], s["suite"]) not in suite_map:
            problems.append("%s 的套未在 §0 登记: %s/%s" % (sid, s["type"], s["suite"]))
        classes = classes_by_type.get(s["type"]) or {}
        if s["class_id"] not in classes:
            problems.append("%s.class_id 未在 taxonomy 登记: %s" % (sid, s["class_id"]))
        elif s.get("subclass_id") and s["subclass_id"] not in classes[s["class_id"]]:
            problems.append("%s.subclass_id 未在 taxonomy 登记: %s" % (sid, s["subclass_id"]))
        for dep in list(s.get("requires") or []) + list(s.get("suggests") or []):
            if dep not in by_id:
                problems.append("%s 依赖未登记阶: %s" % (sid, dep))
        base = s.get("base_stage")
        if base and base not in upstream(by_id, sid):
            problems.append("%s.base_stage=%s 不在必需依赖闭包内" % (sid, base))
    _, cyc = topo_order(by_id, list(by_id))
    problems.extend(cyc)
    vocab = waive_vocab()
    for row in rows:
        problems += ["%s 无能力词未在 §0.2 登记: %s" % (row["id"], w) for w in row["waive_when"] if w not in vocab]
        problems += ["%s「%s」写同上但同表无上一阶行可展开" % (row["id"], cn)
                     for key, cn in DITTO_COLUMNS if str(row.get(key) or "").strip() == DITTO]
        sig = row.get("signature")
        if ids.TYPE_FEATURE.get(ids.stage_type(row["id"])) == fan_composition.feature_dir() and not sig:
            problems.append("%s 缺组合签名" % row["id"])
        elif sig and "error" in sig:
            problems.append("%s %s" % (row["id"], sig["error"]))
        elif sig:
            problems += ["%s 组合签名: %s" % (row["id"], p)
                         for p in fan_composition.form_problems(sig["composition"])]
    return problems

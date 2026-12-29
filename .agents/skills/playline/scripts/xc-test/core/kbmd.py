# -*- coding: utf-8 -*-
"""知识库 / 模块机读 md（全md化 §4.1）：`# 标题` + `> 用途`；`##` 节一节一表（子表用 `###`）；
中文表头 ↔ 机读键只在 HEADERS / META_KEYS；空值 `—`；多值 `、`；`## 元信息` 为 `| 键 | 值 |` 两列表。
表格词法复用 core.markdown。"""
from __future__ import annotations

from typing import Any, Iterable

from core import markdown, registry

EMPTY = "—"
MULTI = "、"
META_SECTION = "元信息"
NOTES_SECTION = "说明"

# 中文表头 → 机读键（记录表）。新增机读表只在这里登记。
HEADERS: dict[str, str] = {
    # 通用
    "键": "key", "值": "value", "类型": "type", "名称": "name", "状态": "status", "来源": "source", "备注": "note",
    "说明": "desc", "序": "seq", "规则": "rule",
    # taxonomy.md
    "大类ID": "class_id", "小类ID": "subclass_id", "套": "suites", "执行状态": "exec_status", "释义": "desc",
    # ladder-map.md
    "用例ID": "case_id", "阶ID": "stage_id", "基准例": "standard_example", "挂阶状态": "map_status",
    "断言档位": "assertion_profile", "边界": "boundary", "卡路径": "card", "镜像自": "mirror_of",
    "需要": "need", "阻塞原因": "blocker", "参考用例": "refs", "用途": "use", "理由": "note",
    "模块": "module", "模块用例": "module_case",
    "scenario.md sha256": "scenario_sha256", "data.md sha256": "data_sha256", "卡 sha256": "card_sha256",
    "时间": "at", "人数": "players", "结果": "result", "SO": "so", "正式SO": "formal_so", "live_run": "live_run",
    # composition-vocab.md / composition.md
    "键名": "key", "含义": "meaning", "域": "domain", "取值": "value", "前件": "premise", "推出": "implies",
    "家族ID": "family_id", "家族": "family", "判别": "predicate", "优先级": "priority", "例": "example",
    "语义键": "semantic_key", "组合": "composition", "关系": "relation",
    "描述": "desc", "案例": "cards", "写法": "form", "靶": "target",
}
# 插件专属表头（feature.yaml `kb_headers`）
for _doc in registry.plugins():
    HEADERS.update({str(k): str(v) for k, v in (_doc.get("kb_headers") or {}).items()})
KEYS: dict[str, str] = {}
for _cn, _key in HEADERS.items():
    KEYS.setdefault(_key, _cn)

# `## 元信息` 键（中文）→ (机读键, 类型)；类型 str / list / bool。
META_KEYS: dict[str, tuple[str, str]] = {
    "批次ID": ("batch_id", "str"), "阶段ID": ("stage_id", "str"), "类型": ("type", "str"),
    "大类": ("class_id", "str"), "用例": ("case_ids", "list"), "锚点用例": ("anchor_case", "str"),
    "用例ID": ("case_id", "str"), "需求ID": ("req_id", "str"), "来源": ("source", "str"),
    "锚点": ("anchor", "bool"), "维度": ("dimension", "str"), "基于用例": ("based_on", "str"),
    "知识库引用": ("kb_ref", "str"), "断言档位": ("assertion_profile", "str"), "配置引用": ("config", "list"),
    "基座": ("base", "str"), "备注": ("note", "str"),
}
META_CN = {v[0]: k for k, v in META_KEYS.items()}


class KbmdError(ValueError):
    pass


def is_empty(cell: Any) -> bool:
    return str(cell if cell is not None else "").strip() in ("", EMPTY)


def multi(cell: Any) -> list[str]:
    return [] if is_empty(cell) else [x.strip() for x in str(cell).split(MULTI) if x.strip()]


def cell(value: Any) -> str:
    """机读值 → 单元格：None / 空 → `—`；list → `、`；bool → 是 / 否；竖线转义。"""
    if value is None or value == "" or value == []:
        return EMPTY
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (list, tuple)):
        return MULTI.join(cell(v) for v in value) if value else EMPTY
    return str(value).replace("|", "\\|")


def parse(text: str) -> dict[str, Any]:
    """→ {title, purpose, sections: {名: {notes, tables, subs: {名: {notes, tables}}}}}；`## 说明` 跳过。"""
    out: dict[str, Any] = {"title": "", "purpose": "", "sections": {}}
    sec: dict[str, Any] | None = None
    cur: dict[str, Any] | None = None
    buf: list[str] = []

    def flush() -> None:
        if cur is not None:
            cur["tables"] = [t for t in markdown.parse_tables("\n".join(buf))]
            cur["notes"] = [ln[1:].strip() for ln in buf if ln.startswith(">")]
        buf.clear()

    for line in (text or "").splitlines():
        if line.startswith("# ") and not out["title"] and sec is None:
            out["title"] = line[2:].strip()
            continue
        if line.startswith("> ") and sec is None and not out["purpose"]:
            out["purpose"] = line[2:].strip()
            continue
        if line.startswith("## "):
            flush()
            sec = {"notes": [], "tables": [], "subs": {}}
            out["sections"][line[3:].strip()] = sec
            cur = sec
            continue
        if line.startswith("### ") and sec is not None:
            flush()
            cur = {"notes": [], "tables": []}
            sec["subs"][line[4:].strip()] = cur
            continue
        if cur is not None:
            buf.append(line)
    flush()
    out["sections"].pop(NOTES_SECTION, None)
    return out


def _translate(rows: list[dict[str, str]], where: str) -> list[dict[str, str]]:
    out = []
    for row in rows:
        rec: dict[str, str] = {}
        for h, v in row.items():
            if h not in HEADERS:
                raise KbmdError("%s: 未知表头 %s（登记到 kbmd.HEADERS）" % (where, h))
            if not is_empty(v):
                rec[HEADERS[h]] = v.replace("\\|", "|")
        out.append(rec)
    return out


def _one_table(node: dict[str, Any] | None, where: str, required: bool) -> list[dict[str, str]]:
    if node is None:
        if required:
            raise KbmdError("%s: 缺节" % where)
        return []
    tables = node["tables"]
    if len(tables) > 1:
        raise KbmdError("%s: 一节只能一张表（现 %d 张）" % (where, len(tables)))
    if not tables:
        if required:
            raise KbmdError("%s: 缺表" % where)
        return []
    return _translate(tables[0], where)


def table(text_or_doc: str | dict[str, Any], section: str, sub: str | None = None, *,
          required: bool = True, columns: Iterable[str] | None = None) -> list[dict[str, str]]:
    """一节一表 → 机读键记录列表（空格不生成键）；columns 给出必需机读键。"""
    doc = parse(text_or_doc) if isinstance(text_or_doc, str) else text_or_doc
    node = doc["sections"].get(section)
    where = "## %s" % section
    if sub is not None:
        node = (node or {}).get("subs", {}).get(sub) if node else None
        where += " / ### %s" % sub
    rows = _one_table(node, where, required)
    if columns and node and node["tables"]:
        heads = {HEADERS.get(h) for h in node["tables"][0][0]} if node["tables"][0] else set()
        missing = [KEYS.get(c, c) for c in columns if c not in heads]
        if missing and rows:
            raise KbmdError("%s: 表头缺列 %s" % (where, "、".join(missing)))
    return rows


def kv(text_or_doc: str | dict[str, Any], section: str, *, required: bool = True) -> dict[str, str]:
    """`| 键 | 值 |` 两列表 → {键: 值}（键保持原文）。"""
    doc = parse(text_or_doc) if isinstance(text_or_doc, str) else text_or_doc
    rows = _one_table(doc["sections"].get(section), "## %s" % section, required)
    return {r["key"]: r.get("value", "") for r in rows if r.get("key")}


def meta(text: str) -> tuple[dict[str, Any], list[str]]:
    """`## 元信息` → ({机读键: 值}, problems)；`—` 为 None / []；不认识旧 frontmatter。"""
    if (text or "").startswith("---"):
        return {}, ["旧 frontmatter 格式，需迁移为 ## 元信息 表"]
    doc = parse(text)
    if META_SECTION not in doc["sections"]:
        return {}, ["缺分节: ## %s" % META_SECTION]
    try:
        pairs = kv(doc, META_SECTION)
    except KbmdError as e:
        return {}, [str(e)]
    out: dict[str, Any] = {}
    problems: list[str] = []
    for k, v in pairs.items():
        if k not in META_KEYS:
            problems.append("元信息未知键: %s" % k)
            continue
        key, typ = META_KEYS[k]
        if typ == "list":
            out[key] = multi(v)
        elif typ == "bool":
            if v not in ("是", "否"):
                problems.append("元信息 %s 须为 是/否: %s" % (k, v))
            out[key] = v == "是"
        else:
            value = None if is_empty(v) else v.replace("\\|", "|")
            if key == "dimension" and value:
                from core.pipeline import ids
                value = ids.human_token(str(value), ids.DIM_LABEL)
            elif key == "assertion_profile" and value:
                from core.pipeline import ids
                value = ids.human_token(str(value), ids.PROFILE_LABEL)
            out[key] = value
    return out, problems


def render_table(columns: list[str], rows: Iterable[Iterable[Any]]) -> list[str]:
    lines = ["| %s |" % " | ".join(columns), "| %s |" % " | ".join("---" for _ in columns)]
    lines += ["| %s |" % " | ".join(cell(v) for v in r) for r in rows]
    return lines


def render_records(keys: list[str], rows: Iterable[dict[str, Any]]) -> list[str]:
    """机读键记录 → 表（表头取 KEYS 中文）。"""
    return render_table([KEYS[k] for k in keys], ([r.get(k) for k in keys] for r in rows))


def render_meta(items: Iterable[tuple[str, Any]]) -> list[str]:
    """[(机读键, 值)] → `## 元信息` 节。"""
    return ["## %s" % META_SECTION] + render_table(["键", "值"], ([META_CN[k], v] for k, v in items))

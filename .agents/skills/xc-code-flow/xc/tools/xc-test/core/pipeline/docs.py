# -*- coding: utf-8 -*-
"""人读 md 解析：只转写，不推断。"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from core import artifacts, kbmd, markdown, paths, type_plugins
from core.pipeline import ids

COMMON_COLUMNS = {
    "config": ("ID", "key", "含义", "取值", "默认", "测试取值", "影响类型", "来源"),
    "settlement": ("ID", "公式", "变量", "加倍项", "适用类型", "来源", "状态"),
    "hu-prereq": ("ID", "门槛", "说明", "适用范围", "来源", "状态"),
}
COMMON_PREFIX = {"config": "CFG", "settlement": "SET", "hu-prereq": "HUP"}
REQ_COLUMNS = ("REQ_ID", "类型", "阶段ID", "大类", "小类", "功能", "家族", "组合", "关系", "组合匹配", "挂阶建议",
               "需求说明", "条件", "用例维度", "来源", "覆盖", "状态")
UPSTREAM_COLUMNS = ("上游ID", "类型", "名称", "出处", "fan_id")
CASE_COLUMNS = ("CASE_ID", "来源", "状态", "REQ_ID", "类型", "阶段ID", "锚点", "用例名称", "条件", "维度",
                "基于用例", "知识库匹配", "知识库引用", "组合差异", "改什么", "依据")
KB_CASE_FM = ("case_id", "source", "kb_ref", "config")
BATCH_FM = ("batch_id", "type", "case_ids")
KB_CHANGE_SECTION = "改什么（相对 kb_ref）"
STAGE_FM = ("stage_id", "type", "class_id", "case_ids", "anchor_case")
STAGE_SECTIONS = ("验什么", "不要夹带", "更改点", "用例")
CASE_FM = ("case_id", "req_id", "stage_id", "anchor", "dimension", "based_on", "kb_ref",
           "assertion_profile", "config")
CASE_SECTIONS = ("验什么", "限制", "改什么（相对 based_on）")
CHANGE_COLUMNS = ("项", "based_on", "本用例", "出处")
CHANGE_ORIGINS = ("阶梯清单", "更改点", "Agent")
SPEC_ID_RE = re.compile(r"^[A-Z]{1,2}-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d{2,}$")
BD_RE = re.compile(r"(?<![A-Za-z0-9-])BD-\d{2,}(?![0-9])")
BD_ID_RE = re.compile(r"^BD-\d{2,}$")
BASE_DIFF_COLUMNS = ("BD_ID", "差异", "影响卡", "依据", "改法")
SWITCH_TRUE = ("true", "是", "开", "开启")
SWITCH_FALSE = ("false", "否", "关", "关闭")
PLACEHOLDER = "（Agent 写"
_EMPTY_REF = frozenset({"", "—", "-", "无", "None"})


def inherits_kb_index(fm_or_case: dict[str, Any]) -> bool:
    """有效 kb_ref 且类型声明继承 Index段 → 验什么/限制以 KB 为准，用例 index 可不写这两节。

    判定：feature.yaml `inherits_kb_index` 或遗留 `new_requires_kb`（有 kb_ref 才继承；不绑死类型）。
    """
    from core import registry
    sid = str(fm_or_case.get("stage_id") or "")
    typ = str(fm_or_case.get("type") or "")
    if not typ and sid:
        typ = ids.stage_type(sid)
    ref = str(fm_or_case.get("kb_ref") or "").strip()
    if ref in _EMPTY_REF:
        return False
    code = ids.TYPE_FROM_CN.get(typ) or typ or ids.stage_type(sid)
    if not code:
        return False
    try:
        doc = registry.plugin(code)
    except registry.RegistryError:
        return False
    return bool(doc.get("new_requires_kb") or doc.get("inherits_kb_index"))


def meta(text: str, allowed: tuple[str, ...]) -> tuple[dict[str, Any], list[str]]:
    """`## 元信息` 表 → 英文键 dict + 问题（缺字段 / 多余字段 / 旧 frontmatter）。"""
    fm, problems = kbmd.meta(text)
    if problems and not fm:
        return fm, problems
    problems += ["元信息缺字段: %s" % kbmd.META_CN.get(k, k) for k in allowed if k not in fm]
    problems += ["元信息多余字段: %s（只有 %s，删掉该行）" % (kbmd.META_CN.get(k, k),
                                                     "/".join(kbmd.META_CN.get(a, a) for a in allowed))
                 for k in fm if k not in allowed]
    return fm, problems


def h2_sections(body: str) -> dict[str, str]:
    out: dict[str, str] = {}
    title, buf = None, []
    for line in body.splitlines():
        if line.startswith("## "):
            if title is not None:
                out[title] = "\n".join(buf).strip()
            title, buf = line[3:].strip(), []
        elif title is not None:
            buf.append(line)
    if title is not None:
        out[title] = "\n".join(buf).strip()
    return out


def _table(text: str, columns: tuple[str, ...]) -> tuple[list[dict[str, str]], list[str]]:
    for table in markdown.parse_tables(text):
        if table and list(table[0].keys())[: len(columns)] == list(columns):
            return table, []
    for table in markdown.parse_tables(text):
        if table and columns[0] in table[0]:
            missing = [c for c in columns if c not in table[0]]
            return table, ["表头缺列: %s" % ",".join(missing)] if missing else []
    # 允许仅表头无数据行（scaffold 全量迁 base 后 derived 可空）
    header = "| " + " | ".join(columns) + " |"
    if header in text:
        return [], []
    return [], ["未找到表格（表头须为 %s）" % " | ".join(columns)]


def read_common(module: str) -> dict[str, Any]:
    out: dict[str, Any] = {"files": {}, "rows": [], "problems": []}
    for name, cols in COMMON_COLUMNS.items():
        path = paths.common_md(module, name)
        if not path.is_file():
            out["problems"].append("2-common/%s.md 缺失" % name)
            continue
        out["files"][name] = path
        rows, probs = _table(artifacts.read_text(path), cols)
        out["problems"].extend("2-common/%s.md: %s" % (name, p) for p in probs)
        for row in rows:
            out["rows"].append({"file": name, **row})
    return out


def config_value(raw: Any) -> int:
    """配置单元格 → 规则值：开关写 true/false（或 是/否、开/关），数值写整数；非法抛 ValueError。"""
    text = str(raw if raw is not None else "").strip().lower()
    if text in SWITCH_TRUE:
        return 1
    if text in SWITCH_FALSE:
        return 0
    return int(text)


def test_value_rows(common: dict[str, Any]) -> list[dict[str, str]]:
    """`2-common/config.md` 测试取值非空的行（`—` = 用默认，不叠加）。"""
    return [r for r in common.get("rows") or []
            if r.get("file") == "config" and not ids.is_empty(r.get("测试取值", ""))]


def test_value_problems(row: dict[str, str], rule: dict[str, Any], mode_key: str = "") -> list[str]:
    """测试取值：键在模块规则内、值可转写、取值列枚举时须为其一；模式轴配置键由用例模式决定，不写测试取值。"""
    key, raw = str(row.get("key") or "").strip(), str(row.get("测试取值") or "").strip()
    if mode_key and key == mode_key:
        return ["测试取值: %s 是模式轴配置键（由用例模式决定），写 —" % key]
    if key not in rule:
        return ["测试取值: 键 %s 不在模块规则（游戏定义 rule.file）" % (key or "—")]
    try:
        value = config_value(raw)
    except ValueError:
        return ["测试取值: %s=%s 非法（开关写 true/false，数值写整数）" % (key, raw)]
    options = [x.strip() for x in str(row.get("取值") or "").split("/") if x.strip()]
    if len(options) > 1:
        try:
            allowed = {config_value(x) for x in options}
        except ValueError:
            allowed = set()
        if allowed and value not in allowed:
            return ["测试取值: %s=%s 不在取值 %s" % (key, raw, row.get("取值"))]
    return []


def affects(row: dict[str, str], typ: str) -> bool:
    """`影响类型` 列（类型码 / 中文显示名 / feature 名，多值）含 typ；空写 `—` = 全部类型。"""
    cell = row.get("影响类型", "")
    if ids.is_empty(cell):
        return True
    tokens: set[str] = set()
    for x in ids.split_ids(cell):
        tokens.add(ids.TYPE_FROM_CN.get(x, x))
        tokens.add(ids.FEATURE_TYPE.get(x, x))
        tokens.add(x)
    return typ in tokens


def test_values(common: dict[str, Any], typ: str | None = None) -> dict[str, int]:
    """测试取值 → {规则键: 值}（模块测试配置基线，叠加在模块规则之上）；给 typ 时只取影响该类型的行。"""
    out: dict[str, int] = {}
    for r in test_value_rows(common):
        if typ and not affects(r, typ):
            continue
        try:
            out[str(r.get("key") or "").strip()] = config_value(r.get("测试取值"))
        except ValueError:
            continue
    return out


def base_diff_md(module: str) -> Path:
    return paths.requirements_md(module).with_name("base-diff.md")


def read_base_diff(module: str) -> tuple[list[dict[str, Any]], list[str]]:
    """`3-req/base-diff.md`（可选）→ [{bd_id, diff, cards, basis, method}]；文件不存在返回空。"""
    path = base_diff_md(module)
    if not path.is_file():
        return [], []
    rows, probs = _table(artifacts.read_text(path), BASE_DIFF_COLUMNS)
    out = [{"bd_id": r.get("BD_ID", "").strip(), "diff": r.get("差异", "").strip(),
            "cards": ids.split_ids(r.get("影响卡", "")), "basis": r.get("依据", "").strip(),
            "method": r.get("改法", "").strip()} for r in rows]
    return out, ["base-diff.md: %s" % p for p in probs]


def bd_refs(text: str) -> list[str]:
    return BD_RE.findall(str(text or ""))


def spec_origins(changes: list[dict[str, str]]) -> list[str]:
    """改什么「出处」列里的 1-spec 规则 ID（形如 R-DRAW-01；BD-* 除外）。"""
    return [t for row in changes for t in ids.split_ids(row.get("出处", ""))
            if SPEC_ID_RE.match(t) and not BD_RE.fullmatch(t)]


def read_requirements(module: str) -> tuple[list[dict[str, Any]], list[str]]:
    path = paths.requirements_md(module)
    if not path.is_file():
        return [], ["3-req/requirements.md 缺失"]
    rows, probs = _table(artifacts.read_text(path), REQ_COLUMNS)
    out = []
    for row in rows:
        unstaged = row.get("阶段ID", "").strip() == ids.UNSTAGED
        cell = lambda k: "" if ids.is_empty(row.get(k, "")) else row.get(k, "").strip()  # noqa: E731
        out.append({
            "req_id": row.get("REQ_ID", ""),
            "type": ids.type_token(row.get("类型", "")),
            "stage_ids": [] if unstaged else ids.split_ids(row.get("阶段ID", "")),
            "unstaged": unstaged,
            "class_id": ids.human_token(row.get("大类", "").strip(), ids.CLASS_LABEL) or row.get("大类", ""),
            "subclass_id": cell("小类"),
            "name": row.get("功能", ""),
            "family": ids.family_token(cell("家族")),
            "composition": cell("组合"),
            "relation": cell("关系"),
            "match": ids.kb_match_token(cell("组合匹配")),
            "suggest": cell("挂阶建议"),
            "desc": row.get("需求说明", ""),
            "condition": row.get("条件", ""),
            "dimensions": [ids.dim_token(d) for d in ids.split_ids(row.get("用例维度", ""))],
            "source": row.get("来源", ""),
            "coverage": cell("覆盖"),
            "status": ids.human_token(row.get("状态", "").strip(), ids.REQ_STATUS_LABEL),
        })
    return out, ["requirements.md: %s" % p for p in probs]


def _fmt_req_cell(key: str, raw: str) -> str:
    """人读表单元格：家族/维度/状态/大类/匹配写成中文。"""
    text = str(raw or "").strip()
    if key == "家族":
        return ids.family_label(text) if text not in ("", "—", "-") else "—"
    if key == "用例维度":
        if text in ("", "—", "-"):
            return "—"
        return "、".join(ids.show(ids.dim_token(d), ids.DIM_LABEL) for d in ids.split_ids(text))
    if key == "状态":
        tok = ids.human_token(text, ids.REQ_STATUS_LABEL)
        return ids.show(tok, ids.REQ_STATUS_LABEL)
    if key == "大类":
        if text in ("", "—", "-"):
            return "—"
        return ids.show(ids.human_token(text, ids.CLASS_LABEL) or text, ids.CLASS_LABEL)
    if key == "组合匹配":
        return ids.kb_match_label(ids.kb_match_token(text)) if text not in ("", "—", "-") else "—"
    if key == "类型":
        return ids.type_label(text) or text
    return text if text not in ("",) else "—"


def normalize_requirements_md(module: str) -> int:
    """把 requirements.md 英文码改中文，标题写 `# 需求（N）`。返回行数；文件不在则 0。"""
    path = paths.requirements_md(module)
    if not path.is_file():
        return 0
    text = artifacts.read_text(path)
    rows, probs = _table(text, REQ_COLUMNS)
    if probs and not rows:
        return 0
    head = "| " + " | ".join(REQ_COLUMNS) + " |"
    sep = "|" + " --- |" * len(REQ_COLUMNS)
    body = [head, sep]
    for row in rows:
        cells = [_fmt_req_cell(c, row.get(c, "")) for c in REQ_COLUMNS]
        body.append("| " + " | ".join(cells) + " |")
    n = len(rows)
    artifacts.write_text(path, "# 需求（%d）\n\n%s\n" % (n, "\n".join(body)))
    return n


def upstream_md(module: str) -> Path:
    return paths.requirements_md(module).with_name("upstream.md")


def normalize_upstream_md(module: str) -> int:
    """标题写 `# 上游（N）`；类型列中文。返回行数。"""
    path = upstream_md(module)
    if not path.is_file():
        return 0
    text = artifacts.read_text(path)
    # 兼容无 fan_id 的旧表
    rows, probs = _table(text, UPSTREAM_COLUMNS)
    if probs:
        rows, probs = _table(text, ("上游ID", "类型", "名称", "出处"))
        cols = ("上游ID", "类型", "名称", "出处")
    else:
        cols = UPSTREAM_COLUMNS
    if probs and not rows:
        return 0
    head = "| " + " | ".join(cols) + " |"
    sep = "|" + " --- |" * len(cols)
    body = [head, sep]
    for row in rows:
        cells = []
        for c in cols:
            val = str(row.get(c, "") or "").strip() or "—"
            if c == "类型":
                val = ids.type_label(val) or val
            cells.append(val)
        body.append("| " + " | ".join(cells) + " |")
    n = len(rows)
    artifacts.write_text(path, "# 上游（%d）\n\n%s\n" % (n, "\n".join(body)))
    return n


def read_upstream(module: str) -> tuple[list[dict[str, str]], list[str]]:
    """Agent 列的上游清单（各类型取数范围见插件 skill）。"""
    path = upstream_md(module)
    if not path.is_file():
        return [], ["3-req/upstream.md 缺失（Agent 列上游清单）"]
    rows, probs = _table(artifacts.read_text(path), UPSTREAM_COLUMNS)
    if probs:
        rows2, probs2 = _table(artifacts.read_text(path), ("上游ID", "类型", "名称", "出处"))
        if not probs2:
            return rows2, []
    return rows, ["upstream.md: %s" % p for p in probs]


def _parse_case_rows(path: Path, label: str) -> tuple[list[dict[str, Any]], list[str]]:
    rows, probs = _table(artifacts.read_text(path), CASE_COLUMNS)
    out: list[dict[str, Any]] = []
    for row in rows:
        based = row.get("基于用例", "")
        typ = ids.type_token(row.get("类型", ""))
        source = ids.SOURCES.get(row.get("来源", "").strip(), row.get("来源", "").strip())
        stage_raw = "" if ids.is_empty(row.get("阶段ID", "")) else row.get("阶段ID", "").strip()
        out.append({
            "case_id": row.get("CASE_ID", ""),
            "source": source,
            "case_status": ids.human_token(row.get("状态", "").strip(), ids.CASE_STATUS_LABEL),
            "change": "" if ids.is_empty(row.get("改什么", "")) else row.get("改什么", "").strip(),
            "basis": "" if ids.is_empty(row.get("依据", "")) else row.get("依据", "").strip(),
            "stage_raw": stage_raw,
            "req_id": "" if ids.is_empty(row.get("REQ_ID", "")) else row.get("REQ_ID", ""),
            "type": typ,
            "stage_id": ids.BATCH_IDS.get(typ, "") if source in ids.KB_SOURCES else stage_raw,
            "anchor": row.get("锚点", "") == "是",
            "anchor_raw": row.get("锚点", ""),
            "name": row.get("用例名称", ""),
            "condition": row.get("条件", ""),
            "dimension": ids.dim_token(row.get("维度", "").strip()),
            "based_on": None if ids.is_empty(based) else based,
            "kb_match": ids.kb_match_token(row.get("知识库匹配", "")),
            "kb_ref": None if ids.is_empty(row.get("知识库引用", "")) else row.get("知识库引用", ""),
            "comp_diff": row.get("组合差异", "").strip(),
        })
    return out, ["%s: %s" % (label, p) for p in probs]


def read_cases(module: str) -> tuple[list[dict[str, Any]], list[str]]:
    """读 4-case 人读表。只接受 base-cases.md + derived-cases.md。"""
    layout = paths.case_layout(module)
    if layout == "missing":
        return [], ["4-case 用例表缺失（需要 base-cases.md + derived-cases.md）"]
    if layout == "conflict":
        return [], ["禁止 cases.md 与 base-cases.md/derived-cases.md 并存"]

    if layout == "legacy":
        return [], ["旧布局 cases.md 已停用，改用 base-cases.md + derived-cases.md"]

    base_path = paths.base_cases_md(module)
    der_path = paths.derived_cases_md(module)
    probs: list[str] = []
    if not base_path.is_file():
        probs.append("base-cases.md 缺失（新布局须两文件皆在，允许空表）")
    if not der_path.is_file():
        probs.append("derived-cases.md 缺失（新布局须两文件皆在，允许空表）")
    if probs:
        return [], probs

    base_rows, base_probs = _parse_case_rows(base_path, "base-cases.md")
    der_rows, der_probs = _parse_case_rows(der_path, "derived-cases.md")
    probs = base_probs + der_probs
    for c in base_rows:
        if c["source"] not in ids.KB_SOURCES:
            probs.append("base-cases.md: %s 来源须为 基座/复用，实际 %s"
                         % (c["case_id"] or "?", c["source"] or "—"))
    for c in der_rows:
        if c["source"] != "derived":
            probs.append("derived-cases.md: %s 来源须为 派生，实际 %s"
                         % (c["case_id"] or "?", c["source"] or "—"))
    seen: set[str] = set()
    for c in base_rows + der_rows:
        cid = c["case_id"]
        if not cid:
            continue
        if cid in seen:
            probs.append("CASE_ID 跨文件重复: %s" % cid)
        seen.add(cid)
    return base_rows + der_rows, probs


def read_stage_index(path: Path) -> dict[str, Any]:
    text = artifacts.read_text(path)
    fm, problems = meta(text, STAGE_FM)
    sections = h2_sections(text)
    rows, _ = _table(sections.get("用例", ""), ("CASE_ID",))
    return {"path": path, "text": text, "fm": fm, "sections": sections,
            "case_rows": rows,
            "problems": problems + ["缺分节: ## %s" % s for s in STAGE_SECTIONS if s not in sections]}


def _bullets(text: str, label: str) -> list[str]:
    out: list[str] = []
    for line in text.splitlines():
        m = re.match(r"^\s*-\s*%s[：:]\s*(.*)$" % re.escape(label), line)
        if m:
            out.extend(x.strip() for x in split_top(m.group(1)) if x.strip())
    return out


_OPEN, _CLOSE = "[（(【{「", "]）)】}」"


def split_top(text: str) -> list[str]:
    """按 `;` / `；` 切分，括号与反引号内的分号不切（如 `power=[]; hu=[]` 不拆开）。"""
    parts, buf, depth, tick = [], [], 0, False
    for ch in text:
        if ch == "`":
            tick = not tick
        elif not tick and ch in _OPEN:
            depth += 1
        elif not tick and ch in _CLOSE and depth:
            depth -= 1
        elif ch in ";；" and not tick and not depth:
            parts.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    parts.append("".join(buf))
    return parts


def read_kb_case_index(path: Path) -> dict[str, Any]:
    """知识库来源用例 index.md（历史解析）：`## 元信息` + 「改什么（相对 kb_ref）」。"""
    text = artifacts.read_text(path)
    fm, problems = meta(text, KB_CASE_FM)
    sections = h2_sections(text)
    change_text = sections.get(KB_CHANGE_SECTION, "")
    changes, probs = _table(change_text, ("项", "kb_ref", "本用例", "出处")) if change_text else ([], [])
    if KB_CHANGE_SECTION not in sections:
        problems.append("缺分节: ## %s" % KB_CHANGE_SECTION)
    problems += ["改什么: %s" % p for p in probs]
    return {"path": path, "text": text, "fm": fm, "sections": sections, "changes": changes, "problems": problems}


def read_case_index(path: Path) -> dict[str, Any]:
    text = artifacts.read_text(path)
    fm, problems = meta(text, CASE_FM)
    sections = h2_sections(text)
    limits = sections.get("限制", "")
    change_text = next((v for k, v in sections.items() if k.startswith("改什么")), "")
    changes, change_probs = _table(change_text, CHANGE_COLUMNS) if change_text else ([], [])
    if change_probs and re.search(r"^\|\s*项\s*\|\s*based_on\s*\|\s*本用例\s*\|\s*出处\s*\|", change_text, re.M):
        change_probs = []
    inherit = inherits_kb_index(fm)
    if not inherit:
        problems += ["缺分节: ## %s" % s for s in ("验什么", "限制") if s not in sections]
    if not any(k.startswith("改什么") for k in sections):
        problems.append("缺分节: ## 改什么（相对 based_on）")
    problems += ["改什么: %s" % p for p in change_probs]
    for row in changes:
        tokens = ids.split_ids(row.get("出处", ""))
        bad = [t for t in tokens if t not in CHANGE_ORIGINS and not BD_RE.fullmatch(t) and not SPEC_ID_RE.match(t)]
        if not tokens or bad:
            problems.append("改什么行出处非法: %s（阶梯清单 / 更改点 / Agent / BD-* / 1-spec 规则 ID）"
                            % row.get("出处", ""))
    return {"path": path, "text": text, "fm": fm, "sections": sections,
            "must": _bullets(limits, "必须"), "forbid": _bullets(limits, "禁止"),
            "changes": changes, "problems": problems, "inherits_kb_index": inherit}

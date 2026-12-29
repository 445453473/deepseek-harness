# -*- coding: utf-8 -*-
"""番型 scenario / settlement 拆合（插件层；框架 L1 不得含番型业务词）。"""
from __future__ import annotations

import re

from core import artifacts, markdown, paths

SETTLEMENT_H2 = "期望结算"
BIND_ID = "番型ID"
SEMANTIC = "语义键"
FAN_NAME = "番型名"


def _cut_h2(text: str, heading: str) -> tuple[str, str]:
    lines = text.splitlines(keepends=True)
    start = end = None
    for i, ln in enumerate(lines):
        if ln.startswith("## ") and ln[3:].strip() == heading:
            start = i
            continue
        if start is not None and ln.startswith("## ") and i > start:
            end = i
            break
    if start is None:
        return text, ""
    if end is None:
        end = len(lines)
    return "".join(lines[:start] + lines[end:]), "".join(lines[start:end])


def _h2_titles(text: str) -> list[str]:
    return [ln[3:].strip() for ln in text.splitlines() if ln.startswith("## ")]


def split_scenario_settlement(text: str, case_id: str) -> tuple[str, str]:
    rest, settle_sec = _cut_h2(text, SETTLEMENT_H2)
    kv = markdown.kv_table(markdown.section_text(rest, "语义定义"))
    bind_id = str(kv.get(BIND_ID) or "").strip()
    semantic = str(kv.get(SEMANTIC) or kv.get(FAN_NAME) or "").strip()
    lines_out: list[str] = []
    for ln in rest.splitlines(keepends=True):
        if re.match(r"^\|\s*%s\s*\|" % re.escape(BIND_ID), ln):
            continue
        lines_out.append(ln)
    rest = "".join(lines_out)
    if semantic and ("| %s |" % SEMANTIC) not in rest:
        rest = re.sub(
            r"(\|\s*用例ID\s*\|\s*[^|\n]+\|\n)",
            r"\1| %s | %s |\n" % (SEMANTIC, semantic),
            rest, count=1)
    if bind_id or settle_sec:
        bind = ["# %s 结算" % case_id, "", "## 绑定", "", "| 项 | 值 |", "| --- | --- |"]
        if bind_id:
            bind.append("| %s | %s |" % (BIND_ID, bind_id))
        if semantic:
            bind.append("| %s | %s |" % (SEMANTIC, semantic))
        bind.append("")
        settlement = "\n".join(bind) + ("\n" + settle_sec if settle_sec else "\n")
    else:
        settlement = ""
    scenario, _ = _cut_h2(rest, SETTLEMENT_H2)
    return scenario, settlement


def merge_scenario_settlement(scenario: str, settlement: str) -> str:
    if not settlement.strip():
        return scenario
    bind = markdown.kv_table(markdown.section_text(settlement, "绑定"))
    text = scenario
    bind_id = str(bind.get(BIND_ID) or "").strip()
    marker = "| %s |" % BIND_ID
    if bind_id and marker not in text:
        text = re.sub(
            r"(\|\s*用例ID\s*\|\s*[^|\n]+\|\n)",
            r"\1| %s | %s |\n" % (BIND_ID, bind_id),
            text, count=1)
    settle_body = markdown.section_text(settlement, SETTLEMENT_H2)
    if settle_body.strip() and SETTLEMENT_H2 not in _h2_titles(text):
        titles = _h2_titles(text)
        if "断言" in titles:
            text, assert_sec = _cut_h2(text, "断言")
            text = text.rstrip() + "\n\n## %s\n\n%s\n\n%s" % (
                SETTLEMENT_H2, settle_body.strip(), assert_sec.lstrip())
        else:
            text = text.rstrip() + "\n\n## %s\n\n%s\n" % (SETTLEMENT_H2, settle_body.strip())
    return text


def empty_settlement(case_id: str) -> str:
    return (
        "# %s 结算\n\n## 绑定\n\n| 项 | 值 |\n| --- | --- |\n| %s |  |\n| %s |  |\n\n"
        "## %s\n\n| 胡法 | 赢家 | 放铳 | 番型ID列表 | 番型分 | point | 逐座位净分 | 文案 |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
        % (case_id, BIND_ID, SEMANTIC, SETTLEMENT_H2)
    )


def scenario_bind_problems(text: str) -> list[str]:
    out = []
    if SETTLEMENT_H2 in _h2_titles(text):
        out.append("scenario.md 不得含「%s」（写入 settlement.md）" % SETTLEMENT_H2)
    if ("| %s |" % BIND_ID) in text:
        out.append("scenario.md 不得含%s（写入 settlement.md 绑定）" % BIND_ID)
    return out


_NAME_ALIASES = {
    "对对胡": "大对子",
    "杠上花": "杠上开花",
    "十三幺": "手提十三幺",
    "出牌十三幺": "出牌型十三幺",
}


def reconcile_named_fan(text: str, scenario: str, fans: list) -> tuple[str, str]:
    """番型名对上本游番表时，覆盖基于用例带进来的番型ID，并把期望结算行改到这个番。

    对不上名字就原样返回。负倍率（有小鸡 ×-1）不改番型分。只在出稿时调用。
    """
    name = str(markdown.kv_table(markdown.section_text(scenario, "语义定义")).get("番型名") or "").strip()
    if not name:
        return text, ""
    target = _NAME_ALIASES.get(name, name)
    hit = [fan for fan in fans if str(getattr(fan, "name", "") or "") == target]
    if len(hit) != 1:
        return text, ""
    fan_id = str(getattr(hit[0], "id", "") or "").strip()
    if not fan_id:
        return text, ""
    current = str(markdown.kv_table(markdown.section_text(text, "绑定")).get("番型ID") or "").strip()
    if current == fan_id:
        return text, ""
    updated = _force_bind_id(text, fan_id)
    exp = getattr(hit[0], "multiplier_value", None)
    if isinstance(exp, int) and exp >= 0:
        updated = _retarget_expected_fan(updated, fan_id, exp, target)
    return updated, "settlement 番型ID 按本游番表 %s 改为 %s" % (name, fan_id)


def _force_bind_id(text: str, fan_id: str) -> str:
    pattern = re.compile(r"^(\|\s*番型ID\s*\|)([^|\n]*)(\|)\s*$", re.M)

    def repl(match: re.Match) -> str:
        return "%s %s %s" % (match.group(1), fan_id, match.group(3))

    if pattern.search(text):
        return pattern.sub(repl, text, count=1)
    return text


def _retarget_expected_fan(text: str, fan_id: str, exp: int, name: str = "") -> str:
    """期望结算里还没出现这个番型ID的数据行，改成单番 [id] / [指数]。point 留给 rewrite_expected_points。"""
    lines = text.splitlines()
    out: list[str] = []
    header: list[str] | None = None
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")] if line.startswith("|") else []
        if line.startswith("|") and "番型ID列表" in line and "番型分" in line:
            header = cells
            out.append(line)
            continue
        if header and line.startswith("|") and not set(line.replace("|", "").replace("-", "").replace(":", "").replace(" ", "")):
            out.append(line)
            continue
        if header and line.startswith("|") and len(cells) >= len(header):
            row = dict(zip(header, cells))
            listed = re.findall(r"\d+", row.get("番型ID列表") or "")
            if fan_id in listed:
                out.append(line)
            else:
                row["番型ID列表"] = "[%s]" % fan_id
                row["番型分"] = "[%d]" % exp
                caption = row.get("文案") or ""
                method = row.get("胡法") or ""
                if name and name not in caption:
                    row["文案"] = "%s%s" % (name, method)
                out.append("| " + " | ".join(row.get(col, "") for col in header) + " |")
            continue
        if line.startswith("## "):
            header = None
        out.append(line)
    suffix = "\n" if text.endswith("\n") else ""
    return "\n".join(out) + suffix


def stamp_bind_id(text: str, fan_id: str) -> str:
    """绑定里的编号为空时写入；已有编号不改。"""
    fan_id = str(fan_id or "").strip()
    if not fan_id or not text:
        return text
    bind = markdown.kv_table(markdown.section_text(text, "绑定"))
    if str(bind.get(BIND_ID) or "").strip():
        return text
    pattern = re.compile(r"^(\|\s*%s\s*\|\s*)([^|\n]*)(\|)\s*$" % re.escape(BIND_ID), re.M)

    def _repl(match: re.Match[str]) -> str:
        if match.group(2).strip():
            return match.group(0)
        return "| %s | %s |" % (BIND_ID, fan_id)

    if pattern.search(text):
        return pattern.sub(_repl, text, count=1)
    return text


def resolve_fan_id(rows: list[dict[str, str]], requirements: list[dict],
                   *, stage_id: str = "", fan_name: str = "") -> str:
    """上游清单的 fan_id。列空时用上游ID 里的编号。本阶来源优先，其次唯一的番型名。"""
    from core.pipeline import ids

    index: list[tuple[str, str, str]] = []
    for row in rows:
        uid = str(row.get("上游ID") or "").strip()
        if not uid.startswith(ids.UPSTREAM_FAN_PREFIX):
            continue
        fid = str(row.get("fan_id") or "").strip()
        if not fid:
            fid = uid[len(ids.UPSTREAM_FAN_PREFIX):]
        if not fid.isdigit():
            continue
        index.append((uid, str(row.get("名称") or "").strip(), fid))
    for req in requirements:
        stages = req.get("stage_ids") or []
        if stage_id and stage_id not in stages:
            continue
        source = str(req.get("source") or "")
        for uid, _name, fid in index:
            if ids.cites(source, uid):
                return fid
        req_name = str(req.get("name") or "").strip()
        hits = [fid for _uid, name, fid in index if name and name == req_name]
        if len(set(hits)) == 1:
            return hits[0]
    if fan_name:
        hits = [fid for _uid, name, fid in index if name == fan_name]
        if len(set(hits)) == 1:
            return hits[0]
    return ""


def bind_from_upstream(module: str, case: dict, settlement: str, scenario: str = "") -> str:
    """按 3-req/upstream.md 补结算绑定编号。"""
    from core.pipeline import docs

    rows, _probs = docs.read_upstream(module)
    reqs, _req_probs = docs.read_requirements(module)
    name = str(markdown.kv_table(markdown.section_text(scenario, "语义定义")).get(FAN_NAME) or "").strip()
    if not name:
        path = paths.case_scenario(module, str(case.get("stage_id") or ""), str(case.get("case_id") or ""))
        if path.is_file():
            name = str(markdown.kv_table(
                markdown.section_text(artifacts.read_text(path), "语义定义")).get(FAN_NAME) or "").strip()
    fid = resolve_fan_id(rows, reqs, stage_id=str(case.get("stage_id") or ""), fan_name=name)
    return stamp_bind_id(settlement, fid)


def complete_fan_id(module: str, case: dict, scenario: str = "") -> str:
    """已落盘的结算绑定为空时补编号，并写回。"""
    sid, cid = str(case.get("stage_id") or ""), str(case.get("case_id") or "")
    sp = paths.case_settlement(module, sid, cid)
    if not sp.is_file():
        return ""
    text = artifacts.read_text(sp)
    new = bind_from_upstream(module, case, text, scenario)
    if new != text:
        artifacts.write_text(sp, new)
    return ""


def settlement_problems(text: str) -> list[str]:
    out = []
    bind = markdown.kv_table(markdown.section_text(text, "绑定"))
    if not str(bind.get(BIND_ID) or "").strip():
        out.append("settlement.md 绑定缺%s" % BIND_ID)
    section = markdown.section_text(text, SETTLEMENT_H2).strip()
    if not section:
        out.append("settlement.md 缺%s" % SETTLEMENT_H2)
        return out
    rows = markdown.first_table(section, ["胡法"])
    data = [r for r in rows if str(r.get("胡法") or "").strip()]
    if not data:
        out.append("期望结算胡法表无数据行（须至少一行胡法，勿只留表头）")
    return out


def _scale_nets(raw: str, old_point: int, new_point: int) -> str:
    """按新旧 point 比例缩放逐座位净分；杠分等相对 point 的附加量一并缩放。"""
    if not raw or old_point <= 0 or new_point == old_point:
        return raw
    parts = []
    for item in raw.split(","):
        seat, _, score = item.partition(":")
        if not seat or score == "":
            parts.append(item)
            continue
        try:
            val = int(score)
        except ValueError:
            parts.append(item)
            continue
        parts.append("%s:%d" % (seat, int(round(val * new_point / old_point))))
    return ",".join(parts)


def rewrite_expected_points(text: str, mode: str | None) -> str:
    """按本游 `settlement.point` 改写期望结算 point / 逐座位净分；无口径或番型分未声明则原样。"""
    from features.fan import codec as fan_codec
    from features.fan import settlement as settle
    rule = settle.POINT_MODES.get(str(mode or ""))
    if not rule or not text:
        return text
    lines = text.splitlines()
    out: list[str] = []
    header: list[str] | None = None
    for ln in lines:
        if ln.startswith("|") and "胡法" in ln and "point" in ln and "番型分" in ln:
            header = [c.strip() for c in ln.strip("|").split("|")]
            out.append(ln)
            continue
        if header and ln.startswith("|") and not set(ln.replace("|", "").replace("-", "").replace(" ", "")):
            out.append(ln)
            continue
        if header and ln.startswith("|"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) < len(header):
                out.append(ln)
                continue
            row = dict(zip(header, cells))
            try:
                pts = fan_codec._points_parse(row.get("番型分"))
                old_point = int(str(row.get("point") or "").strip())
            except (TypeError, ValueError):
                out.append(ln)
                continue
            if not pts:
                out.append(ln)
                continue
            new_point = int(rule([int(p) for p in pts]))
            row["point"] = str(new_point)
            if row.get("逐座位净分"):
                row["逐座位净分"] = _scale_nets(row["逐座位净分"], old_point, new_point)
            caption = row.get("文案") or ""
            if caption.endswith("自摸") and "各付" not in caption:
                row["文案"] = "%s，三家各付 %d" % (caption, new_point)
            elif caption.endswith("点炮") and "各付" not in caption:
                row["文案"] = "%s，放铳者付 %d" % (caption, new_point)
            out.append("| " + " | ".join(row.get(h, "") for h in header) + " |")
            continue
        header = None if ln.startswith("## ") else header
        out.append(ln)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def promote_refuse_reason(body: str) -> str | None:
    if ("| %s |" % BIND_ID) in body or ("## %s" % SETTLEMENT_H2) in body:
        return "promote 只回写 scenario；场景仍含%s/%s" % (BIND_ID, SETTLEMENT_H2)
    return None


def load_kb_text(base: str | int, case_id: str) -> str:
    feature = "fan"
    scenario = artifacts.read_text(paths.kb_scenario(base, feature, case_id))
    sp = paths.kb_settlement(base, feature, case_id)
    settlement = artifacts.read_text(sp) if sp.is_file() else ""
    return merge_scenario_settlement(scenario, settlement)

# -*- coding: utf-8 -*-
# @xc.asset id: dd-wiring
# @purpose: 读取详设 dd_init.md 的焊装与直接跳转声明，只解析结构，不判断业务。

from __future__ import annotations

import re
from pathlib import Path

CREATE_RE = re.compile(r"(\w+)\s*=\s*(?:[^;=]*?\?\s*)?CreateStep\s*<\s*([A-Za-z_][\w:]*)\s*>")
CREATE_ANY_RE = re.compile(r"CreateStep\s*<\s*([A-Za-z_][\w:]*)\s*>")
ADD_NEXT_RE = re.compile(r"(\w+)\s*->\s*AddNext\s*\(\s*(\w+)\s*\)")
ADD_NEXTS_RE = re.compile(
    r"(\w+)\s*->\s*AddNexts\s*\(\s*(\w+)\s*," r"\s*(?:std::vector\s*<\s*Step\s*\*\s*>\s*)?\{([^}]*)\}"
)
FIRST_RE = re.compile(r"\bSetFirstStep\s*\(\s*([A-Za-z_]\w*)\s*\)")
RESULT_RE = re.compile(r"\bSetResultStep\s*\(\s*([A-Za-z_]\w*)\s*\)")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig") if path.is_file() else ""


def _section(text: str, title: str) -> str:
    marker = "### " + title
    if marker not in text:
        raise ValueError(f"dd_init.md 缺 {title}")
    body = text.split(marker, 1)[1]
    return re.split(r"(?m)^#{1,3}\s+", body, maxsplit=1)[0]


def _rows(section: str, required: tuple[str, ...]) -> list[dict[str, str]]:
    lines = [line.strip() for line in section.splitlines() if line.strip().startswith("|")]
    if len(lines) < 3:
        raise ValueError("表为空")
    header = [cell.strip().strip("`") for cell in lines[0].strip("|").split("|")]
    for col in required:
        if col not in header:
            raise ValueError(f"缺列 {col}")
    out = []
    for line in lines[2:]:
        cells = [cell.strip().strip("`") for cell in line.strip("|").split("|")]
        if len(cells) != len(header):
            raise ValueError("列数错误")
        out.append(dict(zip(header, cells)))
    return out


def parse_jumps(path: Path) -> dict[str, list[str]]:
    section = _section(read_text(path), "直接跳转")
    if re.search(r"(?m)^\s*无\s*$", section) and not any(
        line.strip().startswith("|") for line in section.splitlines()
    ):
        return {}
    out: dict[str, list[str]] = {}
    for row in _rows(section, ("来源类", "目标步骤变量")):
        cls, target = row["来源类"], row["目标步骤变量"]
        if not re.fullmatch(r"[A-Za-z_]\w*", cls) or not re.fullmatch(r"[A-Za-z_]\w*", target):
            raise ValueError("直接跳转表含无法解析的类或目标")
        if target in out.setdefault(cls, []):
            raise ValueError("直接跳转表有重复项")
        out[cls].append(target)
    return out


def load(path: Path) -> dict:
    """解析焊装表与直接跳转；结构不闭合即失败。"""
    if not path.is_file():
        raise ValueError("缺 dd_init.md")
    text = read_text(path)
    rows = _rows(_section(text, "焊装"), ("一句话",))
    wiring = "\n".join(row["一句话"] for row in rows)
    matches = list(CREATE_RE.finditer(wiring))
    classes = {m.group(1): m.group(2) for m in matches}
    if len(classes) != len(matches):
        raise ValueError("详设步骤变量重复创建")
    bound = len(matches)
    for row in rows:
        sentence = row["一句话"]
        if CREATE_RE.search(sentence) or not CREATE_ANY_RE.search(sentence):
            continue
        var = (row.get("符号") or "").strip()
        klass = CREATE_ANY_RE.search(sentence).group(1)
        if not re.fullmatch(r"[A-Za-z_]\w*", var):
            raise ValueError("存在未声明步骤变量的 CreateStep")
        if var in classes:
            raise ValueError("详设步骤变量重复创建")
        classes[var] = klass
        bound += 1
    if not classes:
        raise ValueError("焊装表未声明可解析的 CreateStep")
    if len(CREATE_ANY_RE.findall(wiring)) != bound:
        raise ValueError("存在未声明步骤变量的 CreateStep")
    if "ChangeNextStep" in wiring:
        raise ValueError("焊装表不得写 ChangeNextStep，直接跳转写入直接跳转表")
    for token, pattern in (("AddNexts", ADD_NEXTS_RE), ("AddNext", ADD_NEXT_RE)):
        if len(re.findall(r"\b" + token + r"\s*\(", wiring)) != len(pattern.findall(wiring)):
            raise ValueError(f"焊装表含无法解析的 {token} 调用")
    edges = {var: {"next": [], "next_set": []} for var in classes}
    for m in ADD_NEXT_RE.finditer(wiring):
        if m.group(1) not in classes or m.group(2) not in classes:
            raise ValueError("焊装边引用未声明的步骤变量")
        edges[m.group(1)]["next"].append(m.group(2))
    for m in ADD_NEXTS_RE.finditer(wiring):
        src, hub = m.group(1), m.group(2)
        targets = [item.strip() for item in m.group(3).split(",") if item.strip()]
        if src not in classes or hub not in classes or any(item not in classes for item in targets):
            raise ValueError("焊装候选引用未声明的步骤变量")
        edges[src]["next"].append(hub)
        edges[src]["next_set"].extend(targets)
    if len(classes) > 1 and not any(edge["next"] or edge["next_set"] for edge in edges.values()):
        raise ValueError("焊装表未声明步骤之间的边")
    first = FIRST_RE.findall(wiring)
    if len(first) != 1 or first[0] not in classes:
        raise ValueError("缺唯一有效的首步骤")
    result = RESULT_RE.findall(wiring)
    if len(result) != 1 or result[0] not in classes:
        raise ValueError("缺唯一有效的结果步骤")
    jumps = parse_jumps(path)
    jumps_by_node: dict[str, list[str]] = {node: [] for node in classes}
    for cls, targets in jumps.items():
        sources = [node for node, klass in classes.items() if klass == cls]
        if len(sources) != 1:
            raise ValueError("直接跳转来源类无法唯一定位：" + cls)
        if any(target not in classes for target in targets):
            raise ValueError("直接跳转引用未声明的步骤变量")
        jumps_by_node[sources[0]].extend(targets)
    reachable, pending = set(), [first[0]]
    while pending:
        node = pending.pop()
        if node in reachable:
            continue
        reachable.add(node)
        pending.extend(edges[node]["next"] + edges[node]["next_set"] + jumps_by_node[node])
    if set(classes) - reachable:
        raise ValueError("详设步骤不可达：" + ", ".join(sorted(set(classes) - reachable)))
    return {"classes": classes, "edges": edges, "first": first[0], "result": result[0], "jumps": jumps}


def compare_design(expected: dict, actual_classes: dict, actual_edges: dict) -> list[str]:
    errors = []
    for name in sorted(set(expected["classes"]) - set(actual_classes)):
        errors.append("缺步骤变量: " + name)
    for name in sorted(set(actual_classes) - set(expected["classes"])):
        errors.append("多余步骤变量: " + name)
    for name in sorted(set(expected["classes"]) & set(actual_classes)):
        if expected["classes"][name] != actual_classes[name]:
            errors.append(f"{name} 类不一致：{expected['classes'][name]} != {actual_classes[name]}")
        for key in ("next", "next_set"):
            if sorted(expected["edges"][name][key]) != sorted(actual_edges[name][key]):
                errors.append(f"{name}.{key} 不一致")
    return errors


def _single(pattern: re.Pattern, text: str, label: str) -> str:
    found = re.findall(pattern, _strip(text))
    if len(found) != 1:
        raise ValueError(f"{label}声明缺失或不唯一")
    return found[0]


def _strip(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def compare_code(design: dict, code_text: str, code_classes: dict, code_edges: dict, code_jumps: dict) -> list[str]:
    errors = compare_design(design, code_classes, code_edges)
    if _single(FIRST_RE, code_text, "代码首步骤") != design["first"]:
        errors.append(f"首步骤不一致：详设={design['first']}")
    if _single(RESULT_RE, code_text, "代码结果步骤") != design["result"]:
        errors.append(f"结果步骤不一致：详设={design['result']}")
    for cls in sorted(set(design["jumps"]) | set(code_jumps)):
        if sorted(design["jumps"].get(cls, [])) != sorted(code_jumps.get(cls, [])):
            errors.append(f"{cls} 直接跳转不一致")
    return errors

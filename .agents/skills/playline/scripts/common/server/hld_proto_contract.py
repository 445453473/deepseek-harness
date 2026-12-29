# -*- coding: utf-8 -*-
# @xc.asset id: hld-proto-contract
# @purpose: 读取 HLD 协议冻结和编号卡承接，不判断业务语义。
from __future__ import annotations

import re


def tables(text):
    lines = text.splitlines()
    index = 0
    while index + 1 < len(lines):
        if not lines[index].strip().startswith("|") or not re.fullmatch(r"\s*\|[\s:|\-]+\|\s*", lines[index + 1]):
            index += 1
            continue
        header = [cell.strip().strip("`").replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", lines[index].strip().strip("|"))]
        relevant = ({"原卡 ID", "协议处置", "消息", "依据"}.issubset(header)
                     or {"消息", "XYID", "方向", "层", "角色", "字段"}.issubset(header)
                     or {"消息", "XYID", "枚举类型", "常量", "值"}.issubset(header)
                     or {"JSON 字段名", "类型"}.issubset(header)
                     or {"原卡 ID", "触发阶段/条件", "事件", "消息", "字段", "本地触发依据", "来源依据"}.issubset(header)
                     or {"原卡 ID", "变体", "提交消息", "提交字段", "依据"}.issubset(header))
        index += 2
        rows = []
        while index < len(lines) and lines[index].strip().startswith("|"):
            cells = [cell.strip().strip("`").replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", lines[index].strip().strip("|"))]
            if relevant and len(cells) != len(header):
                raise ValueError(f"冻结表第 {index + 1} 行列数不一致")
            if len(cells) == len(header):
                rows.append(dict(zip(header, cells)))
            index += 1
        yield header, rows


def split_values(value):
    return [item.strip().strip("`") for item in re.split(r"[,，、]", value) if item.strip().strip("`") not in {"", "—", "-"}]


def parse(text):
    result = {"bindings": {}, "dispositions": {}, "evidence": {}, "duties": {}, "messages": {}, "rows": [], "freeze_table": False}
    for header, rows in tables(text):
        if {"原卡 ID", "协议处置", "消息", "依据"}.issubset(header):
            for row in rows:
                for card in split_values(row["原卡 ID"]):
                    result["rows"].append({"card": card, "disposition": row["协议处置"], "messages": split_values(row["消息"])})
                    result["bindings"].setdefault(card, [])
                    result["dispositions"].setdefault(card, []).append(row["协议处置"])
                    result["duties"].setdefault(card, []).append(row.get("承接端", ""))
                    result["evidence"].setdefault(card, []).append(row["依据"])
                    for message in split_values(row["消息"]):
                        if message not in result["bindings"][card]:
                            result["bindings"][card].append(message)
        if {"消息", "XYID", "方向", "层", "角色", "字段"}.issubset(header):
            result["freeze_table"] = True
            for row in rows:
                name = row["消息"]
                if name in result["messages"]:
                    raise ValueError("协议消息重复: " + name)
                result["messages"][name] = {"xyid": row["XYID"], "direction": row["方向"],
                                             "layer": row["层"], "role": row["角色"],
                                             "fields": split_values(row["字段"]),
                                             "source": row.get("来源依据", "")}
    return result


def issues(result, card_ids):
    errors = []
    if not result["freeze_table"]:
        errors.append("缺协议冻结表")
    numbers = {}
    for name, message in result["messages"].items():
        if not re.fullmatch(r"[A-Za-z_]\w*", name):
            errors.append(f"协议消息名无效: {name}")
        number = message["xyid"]
        if not number.isdigit():
            errors.append(f"{name}: XYID 无效")
        elif number in numbers:
            errors.append(f"XYID 重复: {number} ({numbers[number]} / {name})")
        else:
            numbers[number] = name
        if message["direction"] not in {"C→S", "S→C"}:
            errors.append(f"{name}: 方向无效")
        if message["layer"] not in {"①", "②", "③"}:
            errors.append(f"{name}: 层无效")
        if message["role"] not in {"request", "success", "error", "no_response", "state"}:
            errors.append(f"{name}: 角色无效")
        if message["layer"] in {"②", "③"} and not message["fields"]:
            errors.append(f"{name}: 缺冻结字段")
    bindings = result["bindings"]
    referenced = {name for names in bindings.values() for name in names}
    for name, message in result["messages"].items():
        if message["layer"] != "①" and name not in referenced and message["source"].strip() in {"", "—", "-"}:
            errors.append(f"{name}: 缺原卡来源或基线依据")
    for card in sorted(card_ids - set(bindings)):
        errors.append("原卡未承接: " + card)
    for card in sorted(set(bindings) - card_ids):
        errors.append("未知原卡: " + card)
    for row in result["rows"]:
        card, disposition, messages = row["card"], row["disposition"], row["messages"]
        if disposition not in {"无", "仅本地", "仅展示", "要提交"}:
            errors.append(f"{card}: 协议处置无效 {disposition}")
        elif disposition in {"无", "仅本地"} and messages:
            errors.append(f"{card}: {disposition} 不应绑定消息")
        elif disposition in {"仅展示", "要提交"} and not messages:
            errors.append(f"{card}: {disposition} 缺消息")
        elif disposition == "仅展示" and messages and all(
                result["messages"].get(name, {}).get("direction") != "S→C" for name in messages):
            errors.append(f"{card}: 仅展示缺 S→C 消息")
    for card, messages in bindings.items():
        declared = set(result["duties"].get(card, []))
        if not declared or len(declared) != 1 or not declared.issubset({"server", "client", "both", "room", "framework"}):
            errors.append(f"{card}: 承接端缺失、冲突或无效")
        for message in messages:
            if message not in result["messages"]:
                errors.append(f"{card}: 未冻结消息 {message}")
        if "要提交" in result["dispositions"].get(card, []):
            rows = [result["messages"][name] for name in messages if name in result["messages"]]
            if not any(row["direction"] == "C→S" for row in rows):
                errors.append(f"{card}: 要提交缺 C→S")
            if not any(row["direction"] == "S→C" and row["role"] in {"success", "state"} for row in rows) and not any(row["direction"] == "C→S" and row["role"] == "no_response" for row in rows):
                errors.append(f"{card}: 要提交缺成功响应或无回包声明")
        if not messages and not any(e.strip() not in {"", "—", "-"} for e in result["evidence"][card]):
            errors.append(f"{card}: 无消息且缺依据")
    return errors


def event_issues(define_text, proto_text, result, card_ids):
    marker = re.search(r"(?m)^##\s+(?:\d+\.\s*)?事件枚举\s*$", define_text)
    if not marker:
        return ["缺 define 事件枚举章节"]
    end = re.search(r"(?m)^##\s+", define_text[marker.end():])
    section = define_text[marker.end():marker.end() + end.start()] if end else define_text[marker.end():]
    declared = {}
    for header, rows in tables(section):
        if "事件名" in header:
            for row in rows:
                if row["事件名"]:
                    declared[row["事件名"]] = row.get("触发时机", row.get("触发条件", ""))
    if not declared and "本玩法无" not in section:
        return ["define 事件枚举为空且无声明"]
    mapping = re.search(r"(?m)^##\s+(?:\d+\.\s*)?事件与消息\s*$", proto_text)
    if not mapping:
        return ["缺事件与消息章节"]
    end = re.search(r"(?m)^##\s+", proto_text[mapping.end():])
    section = proto_text[mapping.end():mapping.end() + end.start()] if end else proto_text[mapping.end():]
    needed = {"原卡 ID", "触发阶段/条件", "事件", "消息", "字段", "本地触发依据", "来源依据"}
    groups = [rows for header, rows in tables(section) if needed.issubset(header)]
    if not groups:
        return [] if not declared and "本玩法无事件映射" in section else ["缺事件与消息映射表"]
    errors, seen = [], set()
    for row in (row for group in groups for row in group):
        event = row["事件"]
        seen.add(event)
        if event not in declared:
            errors.append(f"未知事件: {event}")
        if not row["触发阶段/条件"] or row["触发阶段/条件"] in {"—", "-"}:
            errors.append(f"{event}: 缺触发阶段/条件")
        source_cards = split_values(row["原卡 ID"])
        if not source_cards and row["来源依据"] in {"", "—", "-"}:
            errors.append(f"{event}: 缺原卡引用或基线依据")
        for card in source_cards:
            if card not in card_ids:
                errors.append(f"{event}: 未知原卡 {card}")
        names, fields = split_values(row["消息"]), split_values(row["字段"])
        if names and not fields:
            errors.append(f"{event}: 缺消息字段")
        if not names:
            if not row["本地触发依据"].strip() or row["本地触发依据"] in {"—", "-"}:
                errors.append(f"{event}: 缺本地触发依据")
            if fields:
                errors.append(f"{event}: 无消息却声明字段")
        for name in names:
            if name not in result["messages"]:
                errors.append(f"{event}: 未冻结消息 {name}")
            elif any(field not in result["messages"][name]["fields"] for field in fields):
                errors.append(f"{event}: 消息 {name} 缺对应字段")
            for card in source_cards:
                if name not in result["bindings"].get(card, []):
                    errors.append(f"{event}: 原卡 {card} 与消息 {name} 未关联")
    for event in sorted(set(declared) - seen):
        errors.append(f"事件未承接: {event}")
    return errors


def load(arch_dir, card_ids):
    path = arch_dir / "hld_proto.md"
    result = parse(path.read_text(encoding="utf-8-sig"))
    errors = issues(result, card_ids)
    if errors:
        raise ValueError("；".join(errors))
    return result

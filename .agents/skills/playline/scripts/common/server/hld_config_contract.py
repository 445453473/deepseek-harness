# -*- coding: utf-8 -*-
# @xc.asset id: hld-config-contract
# @purpose: 解析配置概要，供各阶段检查使用，不作业务裁定。
import re


def parse(text):
    required = {"原卡 ID", "JSON 字段名", "类型", "合法取值", "默认", "说明", "配置来源",
                "作用域", "配置类别", "key 来源", "key 依据", "代码字段"}
    lines, tables, i = text.splitlines(), [], 0
    while i + 1 < len(lines):
        if not lines[i].strip().startswith("|") or not re.fullmatch(r"\s*\|[\s:|\-]+\|\s*", lines[i + 1]):
            i += 1
            continue
        def columns(line):
            return [v.strip().replace("\\|", "|").replace("<br>", "\n").strip("`")
                    for v in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        header, rows = columns(lines[i]), []
        i += 2
        while i < len(lines) and lines[i].strip().startswith("|"):
            values = columns(lines[i])
            if len(values) != len(header):
                raise ValueError("配置概要表列数不一致")
            rows.append(dict(zip(header, values)))
            i += 1
        tables.append((set(header), rows))

    def table(columns):
        found = [rows for header, rows in tables if columns.issubset(header)]
        if len(found) != 1:
            raise ValueError("配置概要表缺失或重复: " + ",".join(sorted(columns)))
        return found[0]

    def clean(value):
        return "" if value in ("", "—", "-") else value

    def atoms(value):
        return [v.strip().strip("`") for v in re.split(r"[,，、]", value) if v.strip().strip("`") not in ("", "—", "-")]

    def sources(value):
        rows, baseline = [], []
        for part in value.split("；"):
            part = part.strip()
            if part in ("", "—", "-"):
                continue
            match = re.fullmatch(r"(.+):表(\d+):行(\d+):([^:]+):([^:]+)", part)
            if match:
                rows.append({"path": match[1], "table_line": int(match[2]), "line": int(match[3]),
                             "item": match[4], "scope": match[5]})
            else:
                baseline.append(part)
        return rows, "；".join(baseline)

    data = {"items": [], "excluded": [], "self_check": {}}
    for row in table(required):
        if clean(row.get("处置")) == "排除":
            continue
        source_rows, baseline = sources(row["配置来源"])
        default = clean(row["默认"])
        if row["类型"] == "bool" and default.lower() in ("true", "false", "是", "否"):
            default = default.lower() in ("true", "是")
        item = {"key": clean(row["JSON 字段名"]), "name": clean(row["说明"]), "type": clean(row["类型"]),
                "options": clean(row["合法取值"]), "default": default, "scope": clean(row["作用域"]),
                "category": clean(row["配置类别"]), "atoms": atoms(row["原卡 ID"]), "source_rows": source_rows,
                "baseline_evidence": baseline, "key_source": clean(row["key 来源"]),
                "key_ref": clean(row["key 依据"]), "config_field": clean(row["代码字段"])}
        if not item["key"]:
            raise ValueError("配置概要缺 key")
        data["items"].append(item)
    for row in table({"名称", "原卡 ID", "配置来源", "排除原因"}):
        source_rows, baseline = sources(row["配置来源"])
        data["excluded"].append({"name": clean(row["名称"]), "atoms": atoms(row["原卡 ID"]),
                                 "source_rows": source_rows, "baseline_evidence": baseline,
                                 "reason": clean(row["排除原因"])})
    for row in table({"项", "内容"}):
        if row["项"] in data["self_check"]:
            raise ValueError("自检项重复: " + row["项"])
        data["self_check"][row["项"]] = clean(row["内容"])
    return data

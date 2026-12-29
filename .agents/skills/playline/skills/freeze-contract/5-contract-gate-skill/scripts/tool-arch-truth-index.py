# -*- coding: utf-8 -*-
"""contract 真值索引：把本轮冻结的名字登记成唯一来源，并做跨文件闭合校验。

只读本轮 contract 产物（hld_proto / proto / hld_config / slot_vocab / hld_flow），
不读任何历史产物，也不和上一轮比较。

用法：
  py -3 .../tool-arch-truth-index.py --module-dir run/<module> [--check]

产物：contract/runtime/truth_index.yaml + contract/runtime/truth_index_check.md
"""

import argparse
import glob
import io
import os
import re
import sys
from pathlib import Path

import yaml

_COMMON = next((p / "scripts" / "common" for p in
                __import__("pathlib").Path(__file__).resolve().parents
                if (p / "scripts" / "common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from tool_da_common import baseline_messages  # noqa: E402
from server import hld_proto_contract  # noqa: E402

MSG_RE = re.compile(r"^\s*message\s+([A-Za-z_]\w*)\s*\{", re.M)
FIELD_RE = re.compile(r"^\s*(?:repeated\s+|optional\s+)?[\w.:<>]+\s+([a-z_][\w]*)\s*=\s*\d+", re.M)
ID_RE = re.compile(r"ID\s*=\s*(\d+)")


def read(path):
    if not os.path.isfile(path):
        return ""
    return io.open(path, encoding="utf-8-sig", errors="replace").read()


def load(path):
    text = read(path)
    return (yaml.safe_load(text) or {}) if text else {}


def series_baseline_names(module_dir):
    """系列已有实质协议冻结的消息名（归档/临时基线，经 tool_da_common 单一来源）。"""
    return set(baseline_messages(module_dir))


def proto_messages(proto_dir, issues=None):
    out = {}
    for path in sorted(glob.glob(os.path.join(proto_dir, "*.proto"))):
        text = read(path)
        for m in MSG_RE.finditer(text):
            name = m.group(1)
            if name in out:
                if issues is not None:
                    issues.append("proto 消息重名 %s：%s / %s" % (name, out[name]["file"], os.path.basename(path)))
                continue
            start = m.start()
            nxt = text.find("\nmessage ", start + 1)
            body = text[start:nxt if nxt > 0 else len(text)]
            xyid = ID_RE.search(body)
            out[name] = {
                "file": os.path.basename(path),
                "xyid": int(xyid.group(1)) if xyid else 0,
                "fields": FIELD_RE.findall(body),
            }
    return out


def _cells(line):
    return [c.strip().strip("`") for c in line.strip().strip("|").split("|")]


def flow_steps(flow_path):
    """按表头「序 / Step」取步骤。当前表是原卡、序、Step；旧表在序前面还有两列。"""
    lines = read(flow_path).splitlines()
    header_at = None
    col = {}
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        cells = _cells(line)
        if "序" in cells and "Step" in cells:
            header_at = i
            col = {"序": cells.index("序"), "Step": cells.index("Step")}
            break
    steps = []
    if header_at is not None:
        for line in lines[header_at + 2:]:
            if not line.strip().startswith("|"):
                break
            cells = _cells(line)
            if len(cells) <= col["Step"] or not re.fullmatch(r"\d+", cells[col["序"]]):
                continue
            name = cells[col["Step"]]
            if name and name not in steps:
                steps.append(name)
        return steps
    for line in lines:
        cells = _cells(line)
        if len(cells) < 6 or not re.fullmatch(r"\d+", cells[2]):
            continue
        if cells[3] and cells[3] not in steps:
            steps.append(cells[3])
    return steps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--gate", action="store_true", help="有 issues 时 exit 1；默认只报告")
    ap.add_argument("--check", action="store_true", help="只校验不重写（默认同时重写）")
    ap.add_argument("--report-dir", default="", help="报告目录；缺省写 contract/runtime")
    ap.add_argument("--verify-dir", action="append", default=[],
                    help="下游文档目录（可多次）；其中的 MSG-* 引用必须在本轮索引内")
    args = ap.parse_args()

    arch = os.path.join(args.module_dir, "contract")
    runtime = os.path.join(arch, "runtime")
    proto_dir = os.path.join(arch, "protocol")
    vocab = load(os.path.join(runtime, "slot_vocab.yaml"))
    steps = flow_steps(os.path.join(arch, "hld_flow.md"))
    issues = []
    try:
        frozen = hld_proto_contract.parse(Path(arch, "hld_proto.md").read_text(encoding="utf-8-sig"))
        if not frozen["freeze_table"]:
            raise ValueError("缺协议冻结表")
        messages = frozen["messages"]
    except (OSError, ValueError) as exc:
        issues.append("hld_proto.md 不可读取：%s" % exc)
        messages = {}
    protos = proto_messages(proto_dir, issues)
    baseline = baseline_messages(args.module_dir)

    msgs = {}
    for name, row in messages.items():
        layer = row.get("layer")
        p = protos.get(name) or {}
        if layer == "①":
            fields, source = list(row.get("fields") or []), "hld_proto"
            p = {}
        elif p:
            fields, source = p.get("fields", []), "proto:%s" % p["file"]
        elif layer == "②" and name in baseline:
            fields, source = list(baseline[name] or []), "series_baseline"
        else:
            fields, source = list(row.get("fields") or []), "hld_proto"
        msgs[name] = {
            "id": name,
            "layer": row.get("layer"),
            "role": row.get("role"),
            "xyid": row.get("xyid"),
            "proto_file": p.get("file", ""),
            "fields": fields,
            "fields_source": source,
        }

    config_keys = []
    config_scopes = {}
    try:
        config_text = Path(arch, "hld_config.md").read_text(encoding="utf-8-sig")
        config_tables = [rows for header, rows in hld_proto_contract.tables(config_text)
                         if {"JSON 字段名", "类型"}.issubset(header)]
        if len(config_tables) != 1:
            raise ValueError("配置冻结表缺失或重复")
        for row in config_tables[0]:
            key = row["JSON 字段名"].strip().strip("`")
            if key in {"", "—", "-"}:
                continue
            scope = (row.get("作用域") or "").strip().strip("`")
            if "排除" in (row.get("处置") or ""):
                if scope == "both":
                    issues.append("排除项不能标作用域 both：%s" % key)
                continue
            config_keys.append(key)
            config_scopes[key] = scope or "both"
        if len(config_keys) != len(set(config_keys)):
            raise ValueError("配置 key 重复")
    except (OSError, ValueError) as exc:
        issues.append("hld_config.md 不可读取：%s" % exc)
    stages = list(vocab.get("relink_order") or []) or list(steps)

    index = {
        "version": 1,
        "source": "contract（本轮冻结，不读历史产物）",
        "messages": msgs,
        "fields": {},
        "config_keys": config_keys,
        "stages": stages,
        "flow_steps": steps,
    }
    for name, info in msgs.items():
        for f in info.get("fields") or []:
            index["fields"]["%s.%s" % (name, f)] = name

    warnings = []
    series_baseline = set(baseline)
    flow_text = read(os.path.join(arch, "hld_flow.md"))
    if flow_text and "操作优先级全序" not in flow_text:
        warnings.append("hld_flow 未写操作优先级全序（只报告）")
    for name, info in msgs.items():
        if info.get("layer") == "①":
            # ① = 复用框架消息（定义在 frame，不在本模块 proto），不与同名系列消息比号
            info["proto_file"] = "(framework)"
            continue
        if not info["proto_file"]:
            # ② = 系列已落实质协议：定义在 code_root 系列 proto，本模块不复写，按冻结基线视为存在
            if info.get("layer") == "②" and name in series_baseline:
                info["proto_file"] = "(series)"
                continue
            issues.append("消息 %s 在 proto 中不存在（概要有名、协议无定义）" % name)
            continue
        if str(info["xyid"]).isdigit() and protos[name]["xyid"] and int(info["xyid"]) != int(protos[name]["xyid"]):
            issues.append("消息 %s 的 XYID 不一致：hld_proto=%s proto=%s" % (name, info["xyid"], protos[name]["xyid"]))

    bag_fields: set[str] = set()
    for _name, _info in msgs.items():
        if _name.endswith("Config"):
            bag_fields |= set(_info.get("fields") or [])
    if bag_fields:
        missing = [k for k in config_keys
                   if config_scopes.get(k, "both") in {"panel", "both"} and k not in bag_fields]
        if missing:
            issues.append("配置 key 未进配置袋：%s" % ", ".join(missing))
    if not stages:
        issues.append("阶段顺序为空（slot_vocab.relink_order 与 hld_flow 步骤表均无）")
    if not steps:
        issues.append("hld_flow 步骤表为空")

    # 下游文档引用校验：MSG-* 必须是本轮冻结的 id
    known_ids = set(messages)
    for d in args.verify_dir:
        for path in sorted(glob.glob(os.path.join(d, "*.md"))):
            text = read(path)
            for lineno, line in enumerate(text.splitlines(), start=1):
                for ref in re.findall(r"\bMSG-[A-Z0-9_]+\b", line):
                    if ref not in known_ids:
                        issues.append("%s:%d 引用未登记消息 %s" % (os.path.basename(path), lineno, ref))

    out_index = os.path.join(runtime, "truth_index.yaml")
    if args.check:
        if not os.path.isfile(out_index):
            issues.append("缺真值索引：%s" % out_index)
        else:
            try:
                existing = load(out_index)
            except (OSError, yaml.YAMLError) as exc:
                issues.append("真值索引无法读取：%s" % exc)
            else:
                if existing != index:
                    issues.append("真值索引与当前产物不一致，需重新生成并重跑受影响分析")
    else:
        io.open(out_index, "w", encoding="utf-8", newline="\n").write(
            yaml.safe_dump(index, allow_unicode=True, sort_keys=False))
    report_dir = args.report_dir or runtime
    os.makedirs(report_dir, exist_ok=True)
    report = os.path.join(report_dir, "truth_index_check.md")
    lines = ["# 真值索引校验\n", "\n| 指标 | 数量 |\n| --- | --- |\n",
             "| 消息 | %d |\n| 字段 | %d |\n| 配置 key | %d |\n| 阶段 | %d |\n| 问题 | %d |\n"
             % (len(msgs), len(index["fields"]), len(config_keys), len(stages), len(issues)),
             "\n## 问题\n\n"]
    lines.extend("- %s\n" % x for x in issues) if issues else lines.append("- 无\n")
    if warnings:
        lines.extend(["\n## 提醒（不阻断）\n\n"] + ["- %s\n" % x for x in warnings])
    io.open(report, "w", encoding="utf-8", newline="\n").write("".join(lines))
    print("[%s] messages=%d fields=%d keys=%d stages=%d issues=%d warn=%d report=%s"
          % ("FAIL" if (issues and args.gate) else "OK", len(msgs), len(index["fields"]), len(config_keys), len(stages), len(issues), len(warnings), report))
    return 1 if (issues and args.gate) else 0


if __name__ == "__main__":
    raise SystemExit(main())

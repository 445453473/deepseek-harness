#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""协议冻结表 ↔ proto 对账：重连双向严格，普通消息冻结字段 ⊆ proto。"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_DA_COMMON_DIR = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents if (p / "xc" / "tools" / "common").is_dir()), None)
if _DA_COMMON_DIR and str(_DA_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_DA_COMMON_DIR))
from tool_da_common import read_text, baseline_messages, series_proto_messages  # noqa: E402
from bootstrap import workspace_root  # noqa: E402
from server import hld_proto_contract  # noqa: E402


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir() or (parent / "opencode.json").is_file():
            return parent
    return here.parents[4]
def camel(key: str) -> str:
    return "".join(p[:1].upper() + p[1:].lower() for p in key.split("_") if p)


def ir_name(msg_id: str) -> str:
    return "Msg" + camel(msg_id[len("MSG-"):])


def proto_messages(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in re.finditer(r"message\s+(\w+)\s*\{", text):
        name = m.group(1)
        i = m.end()
        depth = 1
        while i < len(text) and depth:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        out[name] = text[m.end(): i - 1]
    return out


def outer_types(body: str) -> set[str]:
    body = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", body, flags=re.S)
    types = set()
    for m in re.finditer(
        r"^\s*(?:repeated\s+)?([\w.]+)\s+\w+\s*=\s*\d+\s*;", body, re.M
    ):
        types.add(m.group(1).split(".")[-1])
    return types


def field_names(body: str) -> set[str]:
    body = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", body, flags=re.S)
    return {
        m.group(1)
        for m in re.finditer(r"^\s*(?:repeated\s+)?[\w.]+\s+(\w+)\s*=\s*\d+\s*;", body, re.M)
    }
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", default=None)
    args = ap.parse_args()

    data_root = workspace_root()
    arch = Path(args.module_dir) if args.module_dir else data_root / "xtemp"
    arch = arch if arch.name == "2-arch" else arch / "2-arch"
    if not arch.is_absolute():
        arch = (data_root / arch).resolve()
    runtime = arch / "runtime"
    proto_dir = arch / "protocol"
    errs: list[str] = []

    hld_path = arch / "hld_proto.md"
    try:
        frozen = hld_proto_contract.parse(hld_path.read_text(encoding="utf-8-sig"))
        if not frozen["freeze_table"]:
            raise ValueError("缺协议冻结表")
    except (OSError, ValueError) as exc:
        errs.append("协议概要不可读取：%s" % exc)
    protos = sorted(proto_dir.glob("*.proto")) if proto_dir.is_dir() else []
    if not protos:
        errs.append("缺协议文件：%s/*.proto" % proto_dir)
    if errs:
        return report(runtime, errs, {})

    rows = frozen["messages"]
    ir_msgs = {mid: r.get("fields") or [] for mid, r in rows.items()}
    layer = {mid: str(r.get("layer") or "").strip() for mid, r in rows.items()}
    name_of = {name: name for name in rows}

    protos_msgs: dict[str, str] = {}
    for p in protos:
        protos_msgs.update(proto_messages(read_text(p)))

    checked_relink = 0
    checked_ordinary = 0
    reused = dict(baseline_messages(arch))
    for name, fields in series_proto_messages(arch).items():
        reused.setdefault(name, fields)
    for msg_id, fields in ir_msgs.items():
        msg_id = str(msg_id).strip()
        if layer.get(msg_id) not in ("②", "③"):
            continue
        name = name_of.get(msg_id) or ir_name(msg_id)
        # 复用消息以冻结基线字段核对，不能只凭消息名放行。
        if name in reused and layer.get(msg_id) != "③":
            missing = sorted(set(fields) - set(reused[name]))
            if missing:
                errs.append("%s: 基线消息 %s 缺字段 %s" % (msg_id, name, ", ".join(missing)))
            continue
        body = protos_msgs.get(name)
        if body is None:
            errs.append("%s: proto 缺 %s" % (msg_id, name))
            continue
        fields = [str(f).strip() for f in (fields or []) if str(f).strip()]
        if "Relink" in name:
            checked_relink += 1
            proto_types = {t for t in outer_types(body) if t.startswith("Msg")}
            scalars = field_names(body)
            def _match_type(field: str) -> str | None:
                cand = "Msg" + camel(field)
                if cand in proto_types:
                    return cand
                # ③ 玩法层消息可能带 Msg<玩法Token> 前缀；按语义后缀匹配
                for t in proto_types:
                    if t.endswith(camel(field)):
                        return t
                return None

            ir_types: set[str] = set()
            scalar_missing = [f for f in fields
                              if _match_type(f) is None and f not in scalars]
            for f in fields:
                cand = _match_type(f)
                if cand:
                    ir_types.add(cand)
            if scalar_missing:
                errs.append("%s: IR 有 { %s }，proto %s 未落（嵌入消息与标量均未找到）"
                            % (msg_id, ", ".join(scalar_missing), name))
            extra_fields = sorted(scalars - set(fields))
            if extra_fields:
                errs.append("%s: proto %s 多出字段 { %s }，冻结表未登记"
                            % (msg_id, name, ", ".join(extra_fields)))
            missing = sorted(ir_types - proto_types)
            extra = sorted(proto_types - ir_types)
            if missing:
                errs.append("%s: IR 有 { %s }，proto %s 未嵌（补 proto 或收 IR）"
                            % (msg_id, ", ".join(missing), name))
            if extra:
                errs.append("%s: proto %s 多嵌 { %s }，冻结表未登记（补冻结表或删 proto）"
                            % (msg_id, name, ", ".join(extra)))
            continue

        checked_ordinary += 1
        # 行消息可能是独立 message 被引用，按可达类型展开后再找字段
        seen: set[str] = set()
        stack = [name]
        blobs: list[str] = []
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            b = protos_msgs.get(cur)
            if b is None:
                continue
            blobs.append(b)
            for t in outer_types(b):
                if t in protos_msgs:
                    stack.append(t)
        blob = "\n".join(blobs)
        flat = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", blob, flags=re.S)
        for f in fields:
            if re.search(r"(?:repeated\s+)?[\w.]+\s+%s\s*=\s*\d+\s*;" % re.escape(f), flat):
                continue
            if ("Msg" + camel(f)) in blob:
                continue
            errs.append("%s: IR 字段 %s 在 proto %s 未落（标量与嵌入消息均未找到）"
                        % (msg_id, f, name))

    return report(runtime, errs, {"relink_messages": checked_relink,
                                  "ordinary_messages": checked_ordinary})


def report(runtime: Path, errors: list[str], stats: dict) -> int:
    runtime.mkdir(parents=True, exist_ok=True)
    path = runtime / "ir_proto_check.md"
    lines = ["# IR ↔ proto 对账", "", "结果：%s" % ("通过" if not errors else "失败"), ""]
    if stats:
        lines.extend(["| 指标 | 数量 |", "| --- | --- |"])
        lines.extend("| %s | %s |" % (k, v) for k, v in stats.items())
        lines.append("")
    if errors:
        lines.append("## 问题")
        lines.append("")
        lines.extend("- %s" % e for e in errors)
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    if errors:
        print("FAIL %d issue(s)" % len(errors))
        for e in errors:
            print("- %s" % e)
    else:
        print("OK relink=%s ordinary=%s" % (stats.get("relink_messages", 0),
                                            stats.get("ordinary_messages", 0)))
    print("report=%s" % path)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

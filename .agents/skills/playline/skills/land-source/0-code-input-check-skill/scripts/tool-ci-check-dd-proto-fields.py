#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""详设 -> proto 字段对账：dd_*.md 里对 proto 消息的 set/mutable/add/has 取值口，
必须能在本轮 .proto 的 message 字段里找到。

只用本模块 blueprint/server/dd_*.md 与本轮 proto；不读代码、不改产物。
退出码：缺文件或缺冻结表返回 1；字段对不上只写报告并返回 0（报告 <module>/land-source/runtime/dd_proto_fields_check.md）。
"""

from __future__ import annotations

import argparse
import sys
import re
from pathlib import Path

import yaml

_COMMON = next(
    (x / 'scripts' / 'common' for x in Path(__file__).resolve().parents
     if (x / 'scripts' / 'common').is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import file_path, layout_path, resolve_skill_yaml  # noqa: E402
from server import hld_proto_contract  # noqa: E402
from text_scan import walk_strings as _walk_strings  # noqa: E402

ACCESSORS = ("set_", "mutable_", "add_", "has_", "clear_")


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse_proto_fields(path: Path) -> dict[str, set[str]]:
    text = read_text(path)
    out: dict[str, set[str]] = {}
    for m in re.finditer(r"\bmessage\s+(\w+)\s*\{", text):
        name = m.group(1)
        i, depth = m.end(), 1
        while i < len(text) and depth:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        body = text[m.end(): i - 1]
        body = re.sub(r"\benum\s+\w+\s*\{[^}]*\}", "", body, flags=re.S)
        fields = set(re.findall(r"^\s*(?:repeated\s+|optional\s+)?[\w.]+\s+(\w+)\s*=\s*\d+\s*;",
                                body, re.M))
        out.setdefault(name, set()).update(fields)
    return out


def dd_files(dd_dir: Path) -> list[Path]:
    return sorted(dd_dir.glob("dd_*.md"))


DECL_RE = re.compile(r"\b(?:(\w+_protocol)::)?([A-Z]\w*)\s*\*?\s*([a-z_]\w*)\s*(?=[`;=,)])")
CALL_RE = re.compile(r"\b(\w+)\s*(?:\.|->)\s*(set_|mutable_|add_|has_|clear_)(\w+)\s*\(")


def check_dd_proto_fields(path: Path, fields: dict[str, set[str]]) -> list[str]:
    errors: list[str] = []
    var_type: dict[str, str] = {}
    for lineno, line in enumerate(read_text(path).splitlines(), 1):
        if re.match(r"^\s*#{1,6}\s", line):
            var_type.clear()
        for match in DECL_RE.finditer(line):
            var_type[match.group(3)] = match.group(2)
        for match in CALL_RE.finditer(line):
            var, acc, field = match.group(1), match.group(2), match.group(3)
            msg = var_type.get(var)
            if not msg:
                continue
            if msg not in fields:
                errors.append("%s:%d 消息 %s 不在本轮 proto" % (path.name, lineno, msg))
                var_type.pop(var, None)
            elif field not in fields[msg]:
                errors.append("%s:%d %s.%s%s() 字段不存在" % (path.name, lineno, var, acc, field))
    return errors



def check_inputs(repo: Path, module: Path) -> list:
    """写码输入边界与齐备性：yaml 不引需求账本视图，名册/绑定/单元详设齐全。"""
    cfg = yaml.safe_load(read_text(
        Path(__file__).resolve().parents[1] / "references" / "yaml" / "check.yaml"
    )) or {}
    errors: list[str] = []
    for entry in cfg.get("yamls") or []:
        if ":" in entry:
            skill, name = entry.split(":", 1)
            path = resolve_skill_yaml(repo / "skills/land-source" / skill, name)
        else:
            path = repo / entry
        if not path.is_file():
            errors.append("缺 yaml：%s" % entry)
            continue
        data = yaml.safe_load(read_text(path)) or {}
        for value in _walk_strings(data):
            if "brief" in value or re.search(r"/spec_[a-z]+\.md", value):
                errors.append("%s: 输入含需求账本视图 %s" % (entry, value))

    for raw in cfg.get("required") or []:
        rel = raw.replace("<module>", module.name)
        marker = "run/%s/" % module.name
        path = module / rel.split(marker, 1)[1] if marker in rel else repo / rel
        if not path.is_file():
            errors.append("缺文件：%s" % rel)

    hld = module / "contract" / "hld_proto.md"
    if hld.is_file():
        try:
            if not hld_proto_contract.parse(hld.read_text(encoding="utf-8-sig"))["freeze_table"]:
                errors.append("协议概要缺冻结表：%s" % hld)
        except (OSError, ValueError) as exc:
            errors.append("协议概要无法读取：%s" % exc)

    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", default="")
    ap.add_argument("--game", default="")
    args = ap.parse_args()

    module = Path(args.module_dir)
    code_root = Path(args.code_root)
    repo = next(
        (x for x in Path(__file__).resolve().parents if (x / "scripts" / "common").is_dir()),
        Path(__file__).resolve().parents[4],
    )
    input_errors = check_inputs(repo, module)
    runtime = module / "land-source" / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    if input_errors:
        report = runtime / "input_check.md"
        report.write_text(
            "# 写码输入检查\n\n结果：失败\n\n" + "\n".join("- " + e for e in input_errors) + "\n",
            encoding="utf-8",
        )
        print("FAIL %d input issue(s) report=%s" % (len(input_errors), report))
        for e in input_errors:
            print("- %s" % e)
        return 1
    dd_dir = module / "blueprint" / "server"
    series = args.series or guess_series(module)

    proto_paths: list[Path] = []
    if series:
        base = layout_path(code_root, "series_dir", series=series) or (code_root / "src")
        proto_paths.extend(sorted(base.rglob("*_protocol.proto")))
    frame_proto = layout_path(code_root, "frame_dir") or (code_root / "src")
    frame_proto = frame_proto / "protocol"
    proto_paths.extend(sorted(frame_proto.glob("*.proto")))
    proto_paths.extend(sorted((code_root / "src" / "ai_model").rglob("*.proto")))

    fields: dict[str, set[str]] = {}
    for p in proto_paths:
        for name, fs in parse_proto_fields(p).items():
            fields.setdefault(name, set()).update(fs)

    errors: list[str] = []
    scanned = 0
    for path in dd_files(dd_dir):
        scanned += 1
        errors.extend(check_dd_proto_fields(path, fields))

    report = module / "land-source" / "runtime" / "dd_proto_fields_check.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# 详设 → proto 字段对账", "",
             "结果：%s" % ("通过" if not errors else "失败"), "",
             "- dd_files: %d" % scanned,
             "- proto_files: %d" % len(proto_paths),
             "- messages: %d" % len(fields), ""]
    lines += ["- %s" % e for e in errors] if errors else ["- 无"]
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if errors:
        print("REPORT %d issue(s); 字段对账不阻断写码" % len(errors))
        for e in errors[:20]:
            print("- %s" % e)
        print("report=%s" % report)
        return 0
    print("OK dd_files=%d messages=%d report=%s" % (scanned, len(fields), report))
    return 0


def guess_series(module: Path) -> str:
    for parent in [module] + list(module.parents):
        change = parent / "change.yaml"
        if change.is_file():
            m = re.search(r"logic_series:\s*\"?(\w+)", read_text(change))
            return m.group(1) if m else ""
    return ""


if __name__ == "__main__":
    raise SystemExit(main())

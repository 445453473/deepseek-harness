#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""系列共享保留闸门：对照参考工程实际引用的系列消息，列出新生成 proto 缺的只。

用法：
  py -3 tool-da-check-series-shared.py --module-dir <2-arch> [--ref-root <src>] [--strict]
  --ref-root 缺省时只报 SKIP（本仓 code_root 是脚手架，不能代表其它变体）。
"""

from __future__ import annotations

import argparse
import sys
import re
import sys
from pathlib import Path

_COMMON = next(
    (x / 'xc' / 'tools' / 'common' for x in Path(__file__).resolve().parents
     if (x / 'xc' / 'tools' / 'common').is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import layout_path  # noqa: E402

import yaml

_DA_COMMON_DIR = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents if (p / "xc" / "tools" / "common").is_dir()), None)
if _DA_COMMON_DIR and str(_DA_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_DA_COMMON_DIR))
from tool_da_common import read_text  # noqa: E402
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir() or (parent / "opencode.json").is_file():
            return parent
    return here.parents[4]
def series_dir(src_root: Path, series: str) -> Path:
    return layout_path(src_root.parent, "series_dir", series=series) or (src_root / ("game_%s" % series))


def series_of(repo: Path) -> tuple[str, str]:
    change = workspace_root() / "xtemp/change.yaml"
    text = read_text(change) if change.is_file() else ""
    series = re.search(r"logic_series:\s*\"?([\w]+)", text)
    game = re.search(r"logic_game:\s*\"?([\w]+)", text)
    return (series.group(1) if series else "", game.group(1) if game else "")


def proto_messages(proto_dir: Path) -> set[str]:
    names: set[str] = set()
    if not proto_dir.is_dir():
        return names
    for path in proto_dir.glob("*.proto"):
        names.update(re.findall(r"message\s+(\w+)\s*\{", read_text(path)))
    return names


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--ref-root", default=None)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    repo = repo_root()
    arch = Path(args.module_dir)
    arch = arch if arch.name == "2-arch" else arch / "2-arch"
    if not arch.is_absolute():
        arch = resolve_workspace_path(str(arch)).resolve()
    runtime = arch / "runtime"
    series, game = series_of(repo)

    report = runtime / "series_shared_check.md"
    header = "# 系列共享保留校验\n\n"
    if not series:
        text = header + "结果：跳过（change.yaml 缺 logic_series）\n"
        report.write_text(text, encoding="utf-8")
        print("SKIP 缺 logic_series")
        return 1 if args.strict else 0
    if not args.ref_root:
        if args.strict:
            report.write_text(
                header + "结果：失败（--strict 下未给 --ref-root；共享层不得跳过）\n",
                encoding="utf-8",
            )
            print("FAIL 未给 --ref-root（--strict）")
            return 1
        report.write_text(
            header + "结果：跳过（未给 --ref-root；本仓 code_root 为脚手架，不能代表其它变体）\n",
            encoding="utf-8",
        )
        print("SKIP 未给 --ref-root")
        return 0

    ref = Path(args.ref_root)
    if not ref.is_absolute():
        ref = resolve_workspace_path(str(ref)).resolve()
    base = series_dir(ref, series)
    if not base.is_dir():
        base = ref
    if not base.is_dir():
        report.write_text(header + "结果：失败\n\n- 参考工程缺 %s\n" % base, encoding="utf-8")
        print("FAIL 参考工程缺 %s" % base)
        return 1

    ref_proto = base / "common_game" / "protocol" / ("%s_protocol.proto" % series)
    ref_names = set(re.findall(r"message\s+(\w+)\s*\{", read_text(ref_proto))) if ref_proto.is_file() else set()
    used: dict[str, set[str]] = {}
    pattern = re.compile(r"%s_protocol::(Msg\w+)" % re.escape(series))
    for path in base.rglob("*"):
        if path.suffix not in {".h", ".cpp"}:
            continue
        text = read_text(path)
        for name in pattern.findall(text):
            if ref_names and name not in ref_names:
                continue
            used.setdefault(name, set()).add(path.parent.name)

    have = proto_messages(arch / "protocol")
    missing = {name: owners for name, owners in used.items() if name not in have}

    lines = [header.rstrip(), "", "结果：%s" % ("通过" if not missing else "有缺口"), ""]
    lines.append("| 指标 | 数量 |")
    lines.append("| --- | --- |")
    lines += ["| 参考引用消息 | %d |" % len(used), "| 新 proto 消息 | %d |" % len(have), "| 缺失 | %d |" % len(missing), ""]
    lines.append("## 缺失（参考工程仍引用）")
    lines.append("")
    if missing:
        for name in sorted(missing):
            owners = ",".join(sorted(missing[name]))
            lines.append("- `%s`（%s）" % (name, owners or "系列"))
    else:
        lines.append("- 无")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if missing:
        print("MISS %d shared message(s)" % len(missing))
        for name in sorted(missing):
            print("- %s" % name)
        print("report=%s" % report)
        return 1 if args.strict else 0
    print("OK shared=%d" % len(used))
    print("report=%s" % report)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print("FAIL %s" % exc)
        sys.exit(1)

#!/usr/bin/env python3
"""系列共享 proto 主体保护：冻结基线 / 只增不削校验（默认不启用）。"""
import argparse
import json
import re
import sys
from pathlib import Path

import yaml

for _p in Path(__file__).resolve().parents:
    _c = _p / "xc" / "tools" / "common"
    if _c.is_dir():
        sys.path.insert(0, str(_c))
        break
from tool_da_common import active_proto_baseline, proto_baseline_locations  # noqa: E402
from profile_yaml import file_path  # noqa: E402


def parse_proto(text: str):
    msgs, enums = {}, set()
    stack = []
    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r"message\s+(\w+)\s*\{", line)
        if m:
            stack.append(m.group(1))
            msgs.setdefault(m.group(1), [])
            continue
        m = re.match(r"enum\s+(\w+)\s*\{", line)
        if m:
            enums.add(m.group(1))
            stack.append("__enum__")
            continue
        if line.startswith("}"):
            if stack:
                stack.pop()
            continue
        if not stack or stack[-1] == "__enum__":
            continue
        m = re.match(r"(?:repeated\s+)?[\w.]+(?:\s*<[^>]*>)?\s+(\w+)\s*=\s*\d+\s*;", line)
        if m:
            msgs[stack[-1]].append(m.group(1))
    return {"messages": msgs, "enums": sorted(enums)}


def proto_path(code_root: Path, series: str) -> Path:
    path = file_path(code_root, "common_proto", series=series)
    if path is None:
        raise ValueError("缺 profile.files.common_proto")
    return path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True, help="<module>/2-arch")
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--action", choices=["freeze", "refresh", "check"], default="check")
    ap.add_argument("--change-yaml", default="")
    ap.add_argument("--waiver", default="")
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args()
    try:
        source_proto = proto_path(Path(args.code_root), args.series)
    except ValueError as exc:
        print("FAIL %s" % exc, file=sys.stderr)
        return 2

    module_dir = Path(args.module_dir)
    code_root = Path(args.code_root)
    module_id = module_dir.parent.name
    loc = proto_baseline_locations(module_dir)
    staging = loc["staging"]
    baseline = active_proto_baseline(module_dir)
    candidate = module_dir / "protocol" / f"{args.series}_protocol.proto"
    change_yaml = Path(args.change_yaml) if args.change_yaml else module_dir.parent.parent / "change.yaml"

    variant = base_module = ""
    if change_yaml.is_file():
        cfg = yaml.safe_load(change_yaml.read_text(encoding="utf-8")) or {}
        variant = str(cfg.get("variant") or "")
        base_module = str(cfg.get("base_module") or "")

    if args.action in ("freeze", "refresh"):
        src = source_proto
        if not src.is_file():
            print(f"SKIP baseline source missing: {src}")
            return 0
        data = parse_proto(src.read_text(encoding="utf-8"))
        data["version"] = 1
        data["series"] = args.series
        staging.parent.mkdir(parents=True, exist_ok=True)
        staging.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"OK {args.action} -> {staging}")
        return 0

    if baseline is None or not baseline.is_file():
        src = source_proto
        if src.is_file():
            data = parse_proto(src.read_text(encoding="utf-8"))
            data["version"] = 1
            data["series"] = args.series
            staging.parent.mkdir(parents=True, exist_ok=True)
            staging.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            baseline = staging
            print(f"OK auto-freeze <- {src}")
        elif not variant and not base_module:
            print("SKIP 无基线且无已落盘系列 proto，按全量流程")
            return 0
        else:
            print(f"FAIL 缺基线：{baseline}（先 --action freeze）")
            return 1
    # 系列已有实质协议：本模块不写系列 proto；出现窗空壳即违规（sync 会覆盖现网系列）
    src = proto_path(code_root, args.series)
    src_has_messages = src.is_file() and bool(parse_proto(src.read_text(encoding="utf-8")).get("messages"))
    if candidate.is_file():
        cand_messages = bool(parse_proto(candidate.read_text(encoding="utf-8")).get("messages"))
        if not cand_messages and src_has_messages:
            lines = ["# 系列 proto 主体校验", "", f"- 候选：`{candidate}`",
                     "- 结论：失败：模块系列 proto 为窗空壳，禁止同步覆盖现网系列",
                     "- 处理：删除该文件；系列已有实质协议时只写 play proto（emit 用 --play-only --code-root）", ""]
            out = module_dir / "runtime" / "proto_baseline_check.md"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text("\n".join(lines), encoding="utf-8")
            print(f"FAIL module series proto is window shell: {candidate} report={out}")
            return 1
        if cand_messages:
            candidate = candidate
        elif src.is_file():
            candidate = src
        else:
            print(f"FAIL 缺候选 proto：{candidate}")
            return 1
    elif src.is_file():
        candidate = src
    else:
        print(f"FAIL 缺候选 proto：{candidate}")
        return 1

    old = json.loads(baseline.read_text(encoding="utf-8"))
    new = parse_proto(candidate.read_text(encoding="utf-8"))
    waiver_path = Path(args.waiver) if args.waiver else next(
        (p for p in (loc["waiver_durable"], loc["waiver_staging"], loc["waiver_legacy"])
         if p is not None and p.is_file()),
        loc["waiver_legacy"],
    )
    allowed = []
    if waiver_path.is_file():
        w = yaml.safe_load(waiver_path.read_text(encoding="utf-8")) or {}
        allowed = [str(x) for x in (w.get("allow_remove") or [])]

    def waived(name):
        return name in allowed

    msg_removed = [m for m in old["messages"] if m not in new["messages"] and not waived(m)]
    enum_removed = [e for e in old["enums"] if e not in new["enums"] and not waived(e)]
    field_removed = []
    for msg, fields in old["messages"].items():
        if msg in new["messages"]:
            cur = set(new["messages"][msg])
            for f in fields:
                if f not in cur and not waived(f"{msg}.{f}"):
                    field_removed.append(f"{msg}.{f}")

    lines = ["# 系列 proto 主体校验", "", f"- 基线：`{baseline}`", f"- 候选：`{candidate}`", ""]
    for title, items in [("删除消息", msg_removed), ("删除枚举", enum_removed), ("删除字段", field_removed)]:
        lines.append(f"- {title}：{len(items)}")
        lines += [f"  - {x}" for x in items]
    blocked = msg_removed or enum_removed or field_removed
    lines += ["", "## 结论", "失败：主体只增不削，需变更单豁免。" if blocked else "通过：主体只增不削。", ""]
    out = module_dir / "runtime" / "proto_baseline_check.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"{'FAIL' if blocked else 'OK'} removals={len(msg_removed) + len(enum_removed) + len(field_removed)} report={out}")
    if args.gate and blocked:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

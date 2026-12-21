#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-kb-sync
# @layer: tool
# @stage: dd
# @profile: -
# @purpose: 客户端知识库文档层同步：层间父哈希漂移、父哈希登记、层间影响计划
# @owners: tools

"""客户端知识库文档层同步工具。

边界：知识库只承载规范 / 方法 / 流程 / 功能说明 / 编码规范，不存代码。
本工具不读代码、不做符号对账；代码事实以 `client_baseline_index.json` 为准。

子命令：
  sync-check   能力 parent_hash 漂移（inherit_review / base_drift）
  accept       复核后登记能力 parent_hash
  plan         输出层间受影响能力/卡

用法：
  py -3 xc/tools/common/tool-common-kb-sync.py sync-check --module-dir <module> --strict
  py -3 xc/tools/common/tool-common-kb-sync.py accept --module-dir <module> --all
  py -3 xc/tools/common/tool-common-kb-sync.py plan --module-dir <module> --from 10001 --to 42320
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "client"))
import client_scope_lib as L  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "knowledge_resolve", HERE / "tool-common-knowledge-resolve.py")
R = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(R)


def _report_paths(mod: Path) -> dict:
    runtime = R.paths(mod)["runtime"]
    return {
        "sync": runtime / "kb_sync_check.md",
        "plan": runtime / "knowledge_sync_plan.md",
    }


def _sidecar(layer_dir: Path) -> dict:
    return L.read_yaml(layer_dir / "capability_accept.yaml")


def _write_sidecar(layer_dir: Path, data: dict) -> None:
    R._dump(layer_dir / "capability_accept.yaml", data)


def sync_gaps(mod: Path) -> tuple[list[dict], dict, dict]:
    result, resolve_gaps = R.resolve(mod, strict=False)
    gaps = list(resolve_gaps)
    by_id = {c["id"]: c for c in result["capabilities"]}
    layer_dirs = {layer["template_id"]: Path(layer["dir"]) for layer in result["layers"]}
    for cap in result["capabilities"]:
        parent_id = cap.get("parent")
        if not parent_id:
            continue
        parent = by_id.get(parent_id)
        if not parent:
            continue
        side = _sidecar(layer_dirs.get(cap.get("owner_layer"), Path()))
        stored = str((side.get(cap["id"]) or {}).get("parent_hash")
                     or cap.get("declared_parent_hash") or "")
        actual = str(cap.get("parent_hash_at_load") or "")
        if not stored:
            gaps.append({"kind": "inherit_review",
                         "detail": "%s 未登记父哈希（%s）" % (cap["id"], parent_id)})
        elif not actual:
            gaps.append({"kind": "inherit_review",
                         "detail": "%s 找不到父能力（%s）" % (cap["id"], parent_id)})
        elif stored != actual:
            gaps.append({"kind": "base_drift",
                         "detail": "%s parent=%s stored=%s actual=%s"
                                   % (cap["id"], parent_id, stored, actual)})
    seen = set()
    uniq = []
    for gap in gaps:
        key = (gap["kind"], gap.get("detail", ""))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(gap)
    meta = {"module": result["identity"].get("game_id"),
            "layers": " → ".join(layer["template_id"] for layer in reversed(result["layers"]))}
    return uniq, meta, result


def cmd_sync_check(args) -> int:
    mod = L.module_dir(args.module_dir)
    gaps, meta, _ = sync_gaps(mod)
    rp = _report_paths(mod)
    lines = ["# 客户端知识库层间同步", "", "- 模块: `%s`" % meta.get("module"),
             "- 层链: %s" % meta.get("layers"), "- 缺口: %d" % len(gaps), ""]
    if gaps:
        for gap in gaps:
            lines.append("- `%s` %s" % (gap["kind"], gap.get("detail", "")))
    else:
        lines.append("无缺口")
    L.write_text(rp["sync"], "\n".join(lines) + "\n")
    print("READ %s" % rp["sync"])
    for gap in gaps:
        print("  GAP %s  %s" % (gap["kind"], gap.get("detail", "")))
    return 1 if (args.strict and gaps) else 0


def cmd_accept(args) -> int:
    mod = L.module_dir(args.module_dir)
    result, _ = R.resolve(mod, strict=False)
    layer_dirs = {layer["template_id"]: Path(layer["dir"]) for layer in result["layers"]}
    by_id = {c["id"]: c for c in result["capabilities"]}
    targets = list(by_id.values()) if args.all else [by_id.get(args.capability)]
    targets = [c for c in targets if c and c.get("parent")]
    if not targets:
        print("[ERROR] 没有可登记的能力")
        return 2
    count = 0
    for cap in targets:
        layer_dir = layer_dirs.get(cap.get("owner_layer"))
        if not layer_dir:
            continue
        side = _sidecar(layer_dir)
        side[cap["id"]] = {
            "parent": cap.get("parent"),
            "parent_hash": cap.get("parent_hash_at_load") or "",
            "accepted_at": datetime.now().isoformat(timespec="seconds"),
        }
        _write_sidecar(layer_dir, side)
        count += 1
        print("ACCEPT %s -> %s %s" % (cap["id"], cap.get("parent"),
                                      cap.get("parent_hash_at_load") or ""))
    print("登记 %d 个能力" % count)
    return 0


def cmd_plan(args) -> int:
    mod = L.module_dir(args.module_dir)
    result, gaps = R.resolve(mod, strict=False)
    from_layer = args.from_layer
    to_layer = args.to_layer
    lines = ["# 知识库层间同步计划", "",
             "- 模块: `%s`" % result["identity"].get("game_id"),
             "- 范围: `%s` → `%s`" % (from_layer, to_layer), ""]
    caps = [c for c in result["capabilities"]
            if c.get("owner_layer") in (from_layer, to_layer)]
    lines.append("## 受影响能力")
    lines.append("")
    for cap in caps:
        lines.append("- `%s` [%s/%s] %s → `%s`" % (
            cap["id"], cap.get("owner_layer"), cap.get("relation"),
            cap.get("name", ""), cap.get("local_card") or "-"))
    lines += ["", "## 处置", "",
              "1. 对 `override/extend/add` 能力，核对 `local_card` 对应章节。",
              "2. 运行 `sync-check --strict`，`base_drift` 能力必须逐条 review。",
              "3. review 后运行 `accept --all` 登记父哈希。"]
    L.write_text(_report_paths(mod)["plan"], "\n".join(lines) + "\n")
    print("READ %s" % _report_paths(mod)["plan"])
    for gap in gaps:
        print("  GAP %s  %s" % (gap["kind"], gap.get("detail", "")))
    return 0


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="客户端知识库文档层同步")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("sync-check")
    sp.add_argument("--module-dir", required=True)
    sp.add_argument("--strict", action="store_true")

    sp = sub.add_parser("accept")
    sp.add_argument("--module-dir", required=True)
    sp.add_argument("--capability", default="")
    sp.add_argument("--all", action="store_true")

    sp = sub.add_parser("plan")
    sp.add_argument("--module-dir", required=True)
    sp.add_argument("--from", dest="from_layer", required=True)
    sp.add_argument("--to", dest="to_layer", required=True)

    args = p.parse_args(argv)
    if args.cmd == "sync-check":
        return cmd_sync_check(args)
    if args.cmd == "accept":
        return cmd_accept(args)
    if args.cmd == "plan":
        return cmd_plan(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())

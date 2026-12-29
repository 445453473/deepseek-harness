#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-symbol-lookup
# @layer: tool
# @stage: contract
# @profile: -
# @purpose: contract 只读符号查询：统一查 baseline_manifest 与 truth_index，替代整份读大索引

"""contract 只读符号查询。

一个入口，两个后端：
- baseline：基线符号事实（contract/runtime/baseline_manifest.yaml，缺则回落 brief/runtime 与 stable/<series>/<module>）
- truth：本轮冻结符号（contract/runtime/truth_index.yaml）

只读，不写任何文件。供语义分析按符号检索，替代整份读取大索引。

用法：
  py -3 .../tool-da-symbol-lookup.py --module-dir run/<module> --symbol <名>
  py -3 .../tool-da-symbol-lookup.py --module-dir run/<module> --prefix <前缀> --json
"""

from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import argparse
import json
import sys
from pathlib import Path

import yaml

_COMMON = next((p / "scripts" / "common" for p in Path(__file__).resolve().parents
                if (p / "scripts" / "common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from tool_da_common import module_root, read_text  # noqa: E402

ROOT = _COMMON.parents[2] if _COMMON else Path.cwd()


def load_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(read_text(path))
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def baseline_path(module: Path) -> Path:
    copied = module / "contract" / "runtime" / "baseline_manifest.yaml"
    if copied.is_file():
        return copied
    legacy = module / "brief" / "runtime" / "baseline_manifest.yaml"
    if legacy.is_file():
        return legacy
    change = load_yaml(module / "change.yaml") if (module / "change.yaml").is_file() else {}
    info = change.get("game_info") or {}
    series = str(info.get("logic_series") or "").strip()
    game = str(info.get("game_id") or module.name).strip()
    if series and game:
        return workspace_root() / "run" / "stable" / series / game / "baseline_manifest.yaml"
    return legacy


def baseline_entries(manifest: dict) -> list[dict]:
    rows = []
    for cap in manifest.get("capabilities") or []:
        if not isinstance(cap, dict):
            continue
        symbol = str(cap.get("symbol") or "").strip()
        cid = str(cap.get("id") or "").strip()
        if not symbol and not cid:
            continue
        rows.append({
            "source": "baseline",
            "kind": str(cap.get("kind") or ""),
            "name": symbol or cid,
            "file": str(cap.get("file") or ""),
            "detail": "id=%s;role=%s" % (cid, str(cap.get("role") or "")),
            "id": cid,
        })
        meta = cap.get("meta") if isinstance(cap.get("meta"), dict) else {}
        owner = symbol or cid
        for method in meta.get("methods") or []:
            name = str(method).strip()
            if not name:
                continue
            rows.append({
                "source": "baseline",
                "kind": "method",
                "name": name,
                "file": str(cap.get("file") or ""),
                "detail": "owner=%s" % owner,
                "id": cid,
            })
    return rows


def truth_entries(index: dict) -> list[dict]:
    rows = []
    for name, info in (index.get("messages") or {}).items():
        info = info if isinstance(info, dict) else {}
        rows.append({
            "source": "truth",
            "kind": "message",
            "name": str(name),
            "file": str(info.get("proto_file") or "(truth_index)"),
            "detail": "layer=%s;role=%s;xyid=%s" % (
                info.get("layer") or "", info.get("role") or "", info.get("xyid") or ""),
        })
    for field in (index.get("fields") or {}):
        rows.append({"source": "truth", "kind": "field", "name": str(field),
                     "file": "(truth_index)", "detail": "owner=%s" % (index["fields"][field])})
    for key in index.get("config_keys") or []:
        rows.append({"source": "truth", "kind": "config", "name": str(key),
                     "file": "(truth_index)", "detail": "frozen config key"})
    for stage in index.get("stages") or []:
        rows.append({"source": "truth", "kind": "stage", "name": str(stage),
                     "file": "(truth_index)", "detail": "frozen stage"})
    for step in index.get("flow_steps") or []:
        rows.append({"source": "truth", "kind": "flow_step", "name": str(step),
                     "file": "(truth_index)", "detail": "frozen flow step"})
    return rows


def is_match(query: str, name: str, exact: bool, ignore_case: bool) -> bool:
    if not name:
        return False
    left, right = (name.lower(), query.lower()) if ignore_case else (name, query)
    return left == right if exact else left.startswith(right)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="contract 只读符号查询（baseline + truth）")
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--symbol", action="append", default=[], help="精确/前缀符号名，可多次")
    ap.add_argument("--prefix", action="append", default=[], help="前缀，可多次")
    ap.add_argument("--kind", default="", help="仅 baseline：过滤 kind，逗号分隔")
    ap.add_argument("--scope", choices=("baseline", "truth", "all"), default="all")
    ap.add_argument("--exact", action="store_true", help="只精确匹配（默认前缀）")
    ap.add_argument("--ignore-case", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    queries = [q for q in args.symbol + args.prefix if str(q).strip()]
    if not queries:
        print("FAIL 至少给 --symbol 或 --prefix")
        return 2

    module = module_root(ROOT, args.module_dir)
    if not module.is_dir():
        print("FAIL 模块目录不存在：%s" % module)
        return 2

    rows: list[dict] = []
    if args.scope in ("baseline", "all"):
        rows.extend(baseline_entries(load_yaml(baseline_path(module))))
    if args.scope in ("truth", "all"):
        rows.extend(truth_entries(load_yaml(module / "contract" / "runtime" / "truth_index.yaml")))

    kinds = {k.strip() for k in str(args.kind or "").split(",") if k.strip()}
    if kinds:
        rows = [row for row in rows if row["kind"] in kinds]

    hits = [row for row in rows
            if any(is_match(q, row["name"], args.exact, args.ignore_case) for q in queries)]
    hits.sort(key=lambda row: (row["source"], row["kind"], row["name"]))

    if args.json:
        print(json.dumps({"queries": queries, "count": len(hits), "matches": hits},
                         ensure_ascii=False, indent=2))
    else:
        for row in hits:
            print("%s\t%s\t%s\t%s\t%s" % (row["source"], row["kind"], row["name"],
                                          row["file"], row["detail"]))
        print("count=%d" % len(hits))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
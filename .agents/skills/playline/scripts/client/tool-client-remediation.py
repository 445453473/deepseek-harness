#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-client-remediation
# @layer: tool
# @stage: code
# @profile: -
# @purpose: 把 land-source verify 的多份报告聚合成按文件/符号排序的 remediation 清单
# @owners: tools

"""land-source 修复清单生成器（只读报告，不改代码）。

输入（存在才读）：
  land-source/runtime/client_verify_code.json
  land-source/runtime/client_change_check.json
  land-source/runtime/client_ownership_check.json
  land-source/runtime/client_dup_symbol_check.json
  land-source/runtime/client_eslint_check.json
  blueprint/runtime/client_change_set.yaml

输出：
  land-source/runtime/client_remediation.md
  land-source/runtime/client_remediation.json

用法：
  py -3 scripts/client/tool-client-remediation.py \
      --module-dir run/<module> [--top 20]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts/client"))
import client_scope_lib as L  # noqa: E402

RE_FINDING_TARGET = re.compile(r"(assets/[^\s#]+|(?:script|base_mahjong)/[^\s#]+)#(\S+)")
RE_FILE = re.compile(r"(assets/[^\s#]+|(?:script|base_mahjong)/[^\s#]+)")


def _load_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return data if isinstance(data, dict) else {}


def _load_yaml(path: Path) -> dict:
    if yaml is None or not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return data if isinstance(data, dict) else {}


def _rel_file(raw: str, res: str = "") -> str:
    """报告里的文件 → 模块内统一形式（assets/<res>/...）。"""
    text = str(raw or "").strip()
    if not text:
        return ""
    if text.startswith("assets/"):
        return text
    if text.startswith("script/") or text.startswith("base_mahjong/"):
        return "assets/%s/%s" % (res or "<res>", text)
    return text


def _abs_to_rel(raw: str, root: Path) -> str:
    path = Path(str(raw or ""))
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except Exception:  # noqa: BLE001
        return str(raw)


def change_index(change_set: dict) -> dict[str, dict]:
    """target symbol / file → change set row。"""
    out: dict[str, dict] = {}
    for row in change_set.get("changes") or []:
        if not isinstance(row, dict):
            continue
        ref = row.get("target_ref") or {}
        symbol = str(ref.get("symbol") or "")
        target = str(row.get("target") or "")
        parsed = RE_FINDING_TARGET.search(target)
        if parsed:
            symbol = symbol or parsed.group(2)
        for key in (symbol, target):
            if key:
                out.setdefault(key, row)
    return out


def _row_meta(row: dict) -> dict:
    return {
        "atom": row.get("atom") or "",
        "stage": row.get("stage") or "",
        "change_action": row.get("action") or "",
        "change": row.get("change") or "",
        "how": str(row.get("how") or "")[:160],
    }


def _action(kind: str, row: dict | None, detail: str = "") -> str:
    if kind.startswith("change_symbol_missing"):
        return "补代码（change set 已声明）"
    if kind.startswith("change_event_listen_missing"):
        return "补/合并监听（stacked-listen 单实现）"
    if kind in ("DUP_02_undeclared", "DUP_02_duplicate"):
        if "stacked-listen" in detail or "onJuData" in detail:
            return "合并为单方法 + 多事件（stacked-listen）"
        return "补 merge_mode 或改名/合并"
    if kind.startswith("undeclared") or kind == "base_mahjong_change_undeclared":
        return "补 change set/plan 行，或回退未声明改动"
    if kind.startswith("baseline_"):
        return "恢复基线符号，或把修改补进 design/plan"
    if kind in ("TS2339", "TS2393", "TS2345", "TS2322"):
        return "修类型/重复实现"
    if kind in ("eslint", "rule"):
        return "按 lint 修（注释/常量/复杂度）"
    if kind.startswith("preserve_") or kind in ("value_equals", "event_dispatch", "event_listen"):
        return "按断言修代码；target_missing 先补符号"
    return "按报告修"


def collect(module: Path) -> dict:
    rt3 = module / "blueprint/runtime"
    rt4 = module / "land-source/runtime"
    ident = L.identity(module)
    res = str(ident.get("client_res_id") or "")
    client_root = Path(str(ident.get("client_code_root") or ""))
    if not client_root.is_absolute():
        client_root = Path(ident.get("client_code_root") or client_root)
    change_set = _load_yaml(rt3 / "client_change_set.yaml")
    index = change_index(change_set)
    files: dict[str, list[dict]] = defaultdict(list)
    totals: Counter = Counter()

    def add(file: str, kind: str, symbol: str, detail: str, row: dict | None = None) -> None:
        file = _rel_file(file, res)
        if not file and row:
            ref = row.get("target_ref") or {}
            file = _rel_file(str(ref.get("file") or ""), res)
        item = {
            "file": file,
            "symbol": symbol,
            "kind": kind,
            "detail": detail,
            "action": _action(kind, row, detail),
        }
        if row:
            item.update(_row_meta(row))
        files[file or "(unknown)"].append(item)
        totals[kind] += 1

    # change-check
    data = _load_json(rt4 / "client_change_check.json")
    for gap in data.get("gaps") or []:
        detail = str(gap.get("detail") or "")
        parsed = RE_FINDING_TARGET.search(detail)
        file = parsed.group(1) if parsed else ""
        symbol = parsed.group(2) if parsed else ""
        add(file, str(gap.get("kind") or ""), symbol, detail, index.get(symbol))

    # dup
    data = _load_json(rt4 / "client_dup_symbol_check.json")
    for row in data.get("findings") or []:
        add(str(row.get("file") or ""), str(row.get("kind") or ""),
            str(row.get("symbol") or ""), str(row.get("detail") or ""),
            index.get(str(row.get("symbol") or "")))

    # ownership
    data = _load_json(rt4 / "client_ownership_check.json")
    for row in data.get("violations") or []:
        detail = str(row.get("detail") or "")
        parsed = RE_FINDING_TARGET.search(detail)
        file = parsed.group(1) if parsed else ""
        symbol = parsed.group(2) if parsed else ""
        if not file:
            found = RE_FILE.search(detail)
            file = found.group(1) if found else ""
        add(file, str(row.get("kind") or ""), symbol, detail, index.get(symbol))

    # eslint
    data = _load_json(rt4 / "client_eslint_check.json")
    for row in data.get("remaining") or []:
        file = _abs_to_rel(str(row.get("file") or ""), client_root)
        msg = str(row.get("message") or "").split("\n")[0][:120]
        add(file, "eslint", "", "%s:%s %s" % (file, row.get("line") or "", msg))

    for rows in files.values():
        rows.sort(key=lambda r: (r["kind"], r["symbol"]))
    ordered = dict(sorted(files.items(), key=lambda kv: (-len(kv[1]), kv[0])))
    return {
        "module": module.name,
        "files": ordered,
        "totals": dict(totals),
        "change_rows": len(change_set.get("changes") or []),
        "sources": {
            "change_check": bool((rt4 / "client_change_check.json").is_file()),
            "ownership": bool((rt4 / "client_ownership_check.json").is_file()),
            "dup": bool((rt4 / "client_dup_symbol_check.json").is_file()),
            "eslint": bool((rt4 / "client_eslint_check.json").is_file()),
        },
    }


def render(result: dict, top: int = 20) -> str:
    lines = ["# land-source 修复清单", ""]
    lines.append("- 模块: `%s`" % result["module"])
    lines.append("- change set 行数: %d" % result["change_rows"])
    lines.append("- 共 %d 项，按文件分组" % sum(result["totals"].values()))
    lines += ["", "## 分类计数", ""]
    for kind, count in sorted(result["totals"].items(), key=lambda kv: -kv[1]):
        lines.append("- `%s`: %d" % (kind, count))
    lines += ["", "## 按文件", ""]
    for file, rows in list(result["files"].items())[:max(1, top)]:
        lines.append("### `%s`（%d 项）" % (file, len(rows)))
        lines.append("")
        for row in rows:
            symbol = (" `%s`" % row["symbol"]) if row["symbol"] else ""
            atom = (" [%s]" % row["atom"]) if row.get("atom") else ""
            lines.append("- `%s`%s%s → %s" % (row["kind"], symbol, atom, row["action"]))
            if row.get("detail"):
                lines.append("  - %s" % row["detail"][:220])
        lines.append("")
    if len(result["files"]) > top:
        lines.append("> 其余 %d 个文件见 JSON。" % (len(result["files"]) - top))
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="land-source 修复清单生成器")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--out", default="")
    p.add_argument("--json-out", default="")
    p.add_argument("--top", type=int, default=20)
    args = p.parse_args(argv)

    module = Path(args.module_dir)
    if not module.is_absolute():
        module = L.module_dir(str(module))
    if not module.is_dir():
        print("[ERROR] 模块目录不存在: %s" % module)
        return 2
    result = collect(module)
    out = Path(args.out) if args.out else module / "land-source/runtime/client_remediation.md"
    if not out.is_absolute():
        out = module / out if not Path(out).is_absolute() else out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(result, args.top), encoding="utf-8")
    json_out = Path(args.json_out) if args.json_out else module / "land-source/runtime/client_remediation.json"
    if not json_out.is_absolute():
        json_out = module / json_out if not Path(json_out).is_absolute() else json_out
    json_out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("READ %s" % out)
    print("  %d 项 / %d 个文件" % (sum(result["totals"].values()), len(result["files"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

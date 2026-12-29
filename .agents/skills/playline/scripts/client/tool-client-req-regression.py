#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""客户端需求回归派发清单：按原卡分组，修复按原文件互斥。

核对继续只读原始需求和已生成代码，不读 blueprint。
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
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402

import argparse
import json
import re
import sys
from pathlib import Path

CARD_RE = re.compile(r"(?m)^####\s+(\S+)")
GROUP = 4


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


_utf8()


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    raise SystemExit("FAIL 找不到仓库根")


def spec_dir(root: Path) -> Path:
    change = workspace_root() / "run" / "change.yaml"
    text = change.read_text(encoding="utf-8-sig") if change.is_file() else ""
    match = re.search(r"(?m)^\s*spec_path:\s*(.+?)\s*$", text)
    if not match:
        raise SystemExit("FAIL change.yaml 缺 spec_info.spec_path")
    raw = match.group(1).strip().strip("'\"")
    path = Path(raw)
    if not path.is_absolute():
        path = resolve_workspace_path(raw)
    if not path.is_dir():
        raise SystemExit("FAIL 需求目录不存在：%s" % path)
    return path


def card_ids(path: Path) -> list[str]:
    return CARD_RE.findall(path.read_text(encoding="utf-8-sig"))


def chunks(ids: list[str], size: int = GROUP) -> list[list[str]]:
    return [ids[i:i + size] for i in range(0, len(ids), size)]


def check_pool(root: Path, module_dir: Path) -> dict:
    source = spec_dir(root)
    items = []
    for path in sorted(source.glob("*.md")):
        if path.name.lower() == "index.md":
            continue
        ids = card_ids(path)
        if not ids:
            continue
        for group in chunks(ids):
            report = "land-source/runtime/client_req_regression/%s__%s.json" % (path.name, group[0])
            items.append({
                "key": "%s__%s" % (path.stem, group[0]),
                "source": path.name,
                "source_path": str(path),
                "card_ids": group,
                "files": [report],
                "report": report,
            })
    return {
        "version": 1,
        "phase": "client-req-regression-check",
        "concurrency": 8,
        "group_size": GROUP,
        "items": items,
    }


def repair_pool(module_dir: Path) -> dict:
    report_dir = module_dir / "land-source" / "runtime" / "client_req_regression"
    by_source: dict[str, list[dict]] = {}
    if report_dir.is_dir():
        for path in sorted(report_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                continue
            source = str(data.get("source") or path.name.split("__", 1)[0])
            gaps = [card for card in (data.get("cards") or [])
                    if isinstance(card, dict) and card.get("status") == "gap" and card.get("id")]
            if not gaps:
                continue
            by_source.setdefault(source, []).append({
                "report": "land-source/runtime/client_req_regression/%s" % path.name,
                "cards": gaps,
            })
    items = []
    for source, rows in by_source.items():
        gap_ids = [str(card["id"]) for row in rows for card in row["cards"]]
        reports = [row["report"] for row in rows]
        for group in chunks(gap_ids):
            items.append({
                "key": "%s__%s" % (Path(source).stem, group[0]),
                "source": source,
                "card_ids": group,
                "reports": reports,
                # 同一原文件共用报告路径，池化时不能并行改同一份脚本。
                "files": reports,
            })
    return {
        "version": 1,
        "phase": "client-req-regression-repair",
        "concurrency": 8,
        "group_size": GROUP,
        "items": items,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("check-pool", "repair-pool"))
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    root = repo_root()
    module_dir = Path(args.module_dir)
    if not module_dir.is_absolute():
        module_dir = resolve_workspace_path(str(module_dir))
    payload = check_pool(root, module_dir) if args.action == "check-pool" else repair_pool(module_dir)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.write:
        out = module_dir / "land-source" / "runtime" / ("client_req_regression_%s.json" % args.action.replace("-", "_"))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(out.as_posix())
    print("items=%d concurrency=%d" % (len(payload["items"]), payload["concurrency"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成/校验 blueprint/runtime/client_assertions.yaml。

输入：blueprint/client/stages/*.md（断言与依赖）、client_change_set.yaml
输出：client_assertions.yaml，带 change_set/stage 哈希；供 land-source 断言检查器消费。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None

REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO_ROOT / "scripts/client"))
import client_stage_lib as S  # noqa: E402


def _sha256(path: Path) -> str:
    if not path.is_file():
        return ""
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def _stage_hash(mod: Path) -> str:
    h = hashlib.sha256()
    for path in sorted((mod / "blueprint/client/stages").glob("spec_stage_*.md")):
        h.update(path.name.encode("utf-8"))
        h.update(path.read_bytes())
    return h.hexdigest()


def _write_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if yaml is not None:
        path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=140),
                        encoding="utf-8", newline="\n")
    else:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")


def build(mod: Path) -> tuple[dict, list[dict]]:
    change_path = mod / "blueprint/runtime/client_change_set.yaml"
    assertions = S.collect_code_assertions(mod)
    change_set = S.L.read_yaml(change_path)
    change_assertions = change_set.get("code_assertions") or []
    # 以 stage 解析结果为准；change set 有而 stage 没有的，视为不一致。
    stage_ids = {a.get("id") for a in assertions if a.get("id")}
    change_ids = {a.get("id") for a in change_assertions if a.get("id")}
    gaps: list[dict] = []
    for aid in sorted(change_ids - stage_ids):
        gaps.append({"kind": "assertion_in_change_set_only", "detail": aid})
    for aid in sorted(stage_ids - change_ids):
        gaps.append({"kind": "assertion_in_stage_only", "detail": aid})
    existing = S.L.read_yaml(mod / "blueprint/runtime/client_assertions.yaml")
    manual = [a for a in (existing.get("assertions") or []) if a.get("manual")]
    by_id = {a.get("id"): a for a in assertions if a.get("id")}
    for item in manual:
        by_id.setdefault(item.get("id"), item)
    data = {
        "version": 2,
        "module": mod.name,
        "client_res_id": S.L.identity(mod).get("client_res_id") or "",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "generated_by": "tool-client-build-assertions",
        "source": {
            "change_set_sha256": _sha256(change_path),
            "stage_contract_sha256": _stage_hash(mod),
        },
        # 兼容旧读取方；新代码只读 source。
        "change_set_sha256": _sha256(change_path),
        "stage_sha256": _stage_hash(mod),
        "assertions": list(by_id.values()),
        "gaps": gaps,
    }
    return data, gaps


def main() -> int:
    parser = argparse.ArgumentParser(description="构建/校验 client_assertions.yaml")
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--check", action="store_true", help="只校验，不写文件")
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    mod = S.L.module_dir(args.module_dir)
    data, gaps = build(mod)
    out = Path(args.out) if args.out else mod / "blueprint/runtime/client_assertions.yaml"
    if args.check:
        existing = S.L.read_yaml(out)
        stale = []
        old_source = existing.get("source") or {}
        new_source = data.get("source") or {}
        for key in ("change_set_sha256", "stage_contract_sha256"):
            if old_source.get(key) != new_source.get(key):
                stale.append("source.%s" % key)
        # 兼容 v1：旧文件没有 source 时比较顶层字段。
        if not old_source:
            if existing.get("change_set_sha256") != data["change_set_sha256"]:
                stale.append("change_set_sha256")
            if existing.get("stage_sha256") != data["stage_sha256"]:
                stale.append("stage_sha256")
        for key in stale:
            gaps.append({"kind": "assertion_stale", "detail": key})
        print(json.dumps({"ok": not gaps, "gaps": gaps}, ensure_ascii=False, indent=2))
        return 1 if gaps else 0
    _write_yaml(out, data)
    print("断言表: %s (%d 条)" % (out, len(data["assertions"])))
    for gap in gaps:
        print("  (WARN) %s: %s" % (gap["kind"], gap["detail"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

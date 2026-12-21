#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""承载闸门：核对概要声明的变体提交消息及字段。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

_DA_COMMON_DIR = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents if (p / "xc" / "tools" / "common").is_dir()), None)
if _DA_COMMON_DIR and str(_DA_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_DA_COMMON_DIR))
from tool_da_common import read_text, write_report  # noqa: E402
from bootstrap import workspace_root  # noqa: E402
from server import hld_proto_contract  # noqa: E402
import requirement_cards as cards  # noqa: E402


def capacity_issues(text: str, card_ids: set[str], expected: dict[tuple[str, str], set[str]] | None = None) -> list[str]:
    required = {"原卡 ID", "变体", "提交消息", "提交字段", "依据"}
    errors = []
    try:
        frozen = hld_proto_contract.parse(text)
        if not frozen["freeze_table"]:
            return ["缺协议冻结表"]
        tables = [rows for header, rows in hld_proto_contract.tables(text) if required.issubset(header)]
    except ValueError as exc:
        return [str(exc)]
    if len(tables) != 1:
        return ["缺变体提交表或表重复"]
    covered: dict[tuple[str, str], set[str]] = {}
    for row in tables[0]:
        ids = hld_proto_contract.split_values(row["原卡 ID"])
        if not ids:
            errors.append("变体提交缺原卡")
        for atom in ids:
            covered.setdefault((atom, row["提交消息"]), set()).update(hld_proto_contract.split_values(row["提交字段"]))
            if atom not in card_ids:
                errors.append("未知原卡：%s" % atom)
        name = row["提交消息"]
        fields = hld_proto_contract.split_values(row["提交字段"])
        if row["变体"] in {"", "—", "-"} or row["依据"] in {"", "—", "-"}:
            errors.append("变体或依据缺失")
        if name not in frozen["messages"]:
            errors.append("提交消息未冻结：%s" % name)
            continue
        msg = frozen["messages"][name]
        if msg["direction"] != "C→S":
            errors.append("提交消息方向错误：%s" % name)
        if not fields:
            errors.append("提交字段缺失：%s" % name)
        missing = sorted(set(fields) - set(msg["fields"]))
        if missing:
            errors.append("提交字段未承载：%s %s" % (name, ",".join(missing)))
        for atom in ids:
            if name not in frozen["bindings"].get(atom, []):
                errors.append("提交消息未关联原卡：%s %s" % (atom, name))
    for (atom, message), fields in sorted((expected or {}).items()):
        if (atom, message) not in covered:
            errors.append("变体提交未承接：%s %s" % (atom, message))
        else:
            missing = sorted(fields - covered[(atom, message)])
            if missing:
                errors.append("变体提交缺字段：%s %s %s" % (atom, message, ",".join(missing)))
    return errors


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir() or (parent / "opencode.json").is_file():
            return parent
    return here.parents[4]
def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", default=None)
    args = parser.parse_args()
    data_root = workspace_root()
    arch = Path(args.module_dir) if args.module_dir else data_root / "xtemp"
    arch = arch if arch.name == "2-arch" else arch / "2-arch"
    if not arch.is_absolute():
        arch = (data_root / arch).resolve()
    runtime = arch / "runtime"
    slots_dir, reg_path = runtime / "slots.yaml", runtime / "registry.yaml"
    errors: list[str] = []
    if not (slots_dir.is_file() and reg_path.is_file()):
        try:
            docs = cards.read_delivery(arch.parent / "1-spec")
            ids = {card["id"] for doc in docs for card in doc["cards"]}
            errors = capacity_issues((arch / "hld_proto.md").read_text(encoding="utf-8-sig"), ids)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            errors = ["概要输入不可读取：%s" % exc]
        return report(runtime, errors, {})
    atoms = (yaml.safe_load(read_text(slots_dir)) or {}).get("atoms") or {}
    registry = yaml.safe_load(read_text(reg_path)) or {}
    by_name = {str(r.get("name")): r for r in (registry.get("protocol") or [])}
    expected: dict[tuple[str, str], set[str]] = {}
    for atom, rec in atoms.items():
        if str((rec or {}).get("disposition") or "") != "要提交":
            continue
        for slot in (rec or {}).get("slots") or []:
            parts = str(slot).split(":")
            if len(parts) == 3 and parts[0] == "variant" and parts[2] == "c":
                name = "Msg%sC" % "".join(p[:1].upper() + p[1:] for p in parts[1].split("_") if p)
                expected.setdefault((str(atom), name), set()).update(str(field) for field in ((rec or {}).get("fields") or {}).get(str(slot), []))
    try:
        docs = cards.read_delivery(arch.parent / "1-spec")
        ids = {card["id"] for doc in docs for card in doc["cards"]}
        errors.extend(capacity_issues((arch / "hld_proto.md").read_text(encoding="utf-8-sig"), ids, expected))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        errors.append("概要输入不可读取：%s" % exc)
    checked = 0
    for atom, rec in atoms.items():
        slots = [str(s) for s in (rec.get("slots") or [])]
        variants = [s for s in slots if s.startswith("variant:")]
        if not variants:
            continue
        c_slots = [s for s in variants if s.endswith(":c")]
        if not c_slots:
            if str(rec.get("disposition") or "") == "要提交" and "notify:MsgCancel" not in slots:
                checked += 1
                errors.append("%s: 要提交的变体必须显式声明 variant:*:c（禁止默认复用原 C）" % atom)
            continue
        checked += 1
        fields = rec.get("fields") or {}
        for slot in c_slots:
            act = slot.split(":")[1]
            msg = "Msg%sC" % "".join(p[:1].upper() + p[1:] for p in act.split("_") if p)
            row = by_name.get(msg)
            if not row:
                errors.append("%s: %s 未落到 registry（C 消息缺失）" % (atom, slot))
                continue
            have = {str(x) for x in (row.get("fields") or [])}
            want = {str(x) for x in (fields.get(slot) or [])}
            if not want:
                errors.append("%s: %s 未声明提交字段" % (atom, slot))
                continue
            missing = sorted(want - have)
            if missing:
                errors.append("%s: %s 字段装不进 %s：%s" % (atom, slot, msg, ",".join(missing)))
    return report(runtime, errors, {"variant_atoms": checked})


def report(runtime: Path, errors: list[str], stats: dict) -> int:
    path = write_report(runtime / "slot_capacity_check.md", "承载能力校验", errors, stats)
    if errors:
        print("FAIL %d issue(s)" % len(errors))
        for e in errors:
            print("- %s" % e)
        print("report=%s" % path)
        return 1
    print("OK variant_atoms=%s" % stats.get("variant_atoms"))
    print("report=%s" % path)
    return 0



if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print("FAIL %s" % exc)
        sys.exit(1)

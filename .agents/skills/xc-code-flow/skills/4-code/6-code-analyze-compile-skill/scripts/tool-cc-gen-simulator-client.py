# -*- coding: utf-8 -*-
"""Generate simulator_client.json auto_reply from module proto Rec/C pairs."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

MSG_START_RE = re.compile(r"message\s+(\w+)\s*\{")
FIELD_RE = re.compile(r"(repeated\s+)?([A-Za-z0-9_.]+)\s+([a-z_][a-z0-9_]*)\s*=\s*\d+\s*;")
SCALAR = {"int32", "int64", "uint32", "uint64", "sint32", "sint64", "bool", "float", "double"}
SKIP_REPLY = {"askid", "seat", "flag", "cancel_flag"}


def parse(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    out = {}
    for m in MSG_START_RE.finditer(text):
        name = m.group(1)
        start = text.find("{", m.start())
        depth = 0
        end = start
        while end < len(text):
            if text[end] == "{":
                depth += 1
            elif text[end] == "}":
                depth -= 1
                if depth == 0:
                    break
            end += 1
        body = text[start + 1:end]
        fields = []
        for rep, typ, fname in FIELD_RE.findall(body):
            fields.append({"name": fname, "type": typ.split(".")[-1], "repeated": bool(rep)})
        out[name] = fields
    return out


def build(messages: dict) -> list[dict]:
    entries = []
    for rec_name, rec_fields in sorted(messages.items()):
        if not rec_name.endswith("Rec"):
            continue
        reply_name = rec_name[:-3] + "C"
        if reply_name not in messages:
            continue
        rec_by = {f["name"]: f for f in rec_fields}
        if "askid" not in rec_by:
            continue
        reply_fields = messages[reply_name]
        entry = {"rec": rec_name, "reply": reply_name, "copy_askid": True}
        if "seat" in rec_by:
            entry["seat_field"] = "seat"
        int_fields = []
        copy_repeated = []
        repeated = [f["name"] for f in rec_fields if f["repeated"] and f["type"] in SCALAR]
        for f in reply_fields:
            name = f["name"]
            if name in SKIP_REPLY:
                continue
            if f["repeated"]:
                # repeated scalar 只能用 copy_repeated（add_），且源必须是同型 repeated 标量
                src_field = rec_by.get(name)
                if (
                    src_field
                    and src_field.get("repeated")
                    and src_field.get("type") in SCALAR
                    and src_field.get("type") == f["type"]
                ):
                    copy_repeated.append({"name": name, "from": name})
                continue
            if f["type"] not in SCALAR:
                continue
            src = None
            if name in rec_by:
                src = name
            else:
                stem = re.sub(r"_(value|type|count|mode)$", "", name)
                for cand in (f"recommend_{stem}", f"rec_{stem}"):
                    if cand in rec_by:
                        src = cand
                        break
            if not src and name.endswith("_value") and repeated:
                src = repeated[0]
            if not src:
                continue
            item = {"name": name, "from": src, "default": 0, "repeated": bool(f["repeated"])}
            src_field = rec_by.get(src or "")
            if src_field and src_field.get("repeated"):
                # 源字段是 repeated：单值目标取首个，数组目标按循环 add_
                item["from"] = None
                item["from_first"] = src
                if src_field.get("type") not in SCALAR:
                    # 源是 repeated message：取该 message 的首个 scalar 字段作为取值口径
                    for sub in messages.get(src_field["type"], []):
                        if sub["type"] in SCALAR:
                            item["from_first_sub"] = sub["name"]
                            break
            elif name.endswith("_value") and repeated:
                item["from_first"] = repeated[0]
            int_fields.append(item)
        if int_fields:
            entry["int_fields"] = int_fields
        if copy_repeated:
            entry["copy_repeated"] = copy_repeated
        entries.append(entry)
    return entries


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    module = Path(args.module_dir).resolve()
    code_root = Path(args.code_root).resolve()
    protos = []
    for name in (f"{args.series}_protocol.proto", f"{args.game}_protocol.proto"):
        p = module / "protocol" / name
        if p.is_file():
            protos.append(p)
    if not protos:
        print("[ERR] no protocol under %s/protocol" % module, flush=True)
        return 2

    messages = {}
    package = ""
    for p in protos:
        text = p.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^\s*package\s+(\w+)\s*;", text, re.M)
        if m and not package:
            package = m.group(1)
        messages.update(parse(p))

    entries = build(messages)
    dest = (code_root / "proj_win32" / "simulator" / "config" / args.series
            / ("%s_server" % args.game) / "simulator_client.json")
    payload = {
        "namespace": package or f"{args.series}_protocol",
        "header": f"{args.series}_protocol.pb.h",
        "auto_reply": entries,
    }
    if dest.is_file():
        try:
            old = json.loads(dest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        if isinstance(old, dict) and "messages" in old:
            payload["messages"] = old["messages"]
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.dry_run:
        print("[DRY] %s auto_reply=%d" % (dest, len(entries)), flush=True)
        return 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.read_text(encoding="utf-8", errors="replace") == text:
        print("[OK] unchanged %s auto_reply=%d" % (dest, len(entries)), flush=True)
        return 0
    dest.write_text(text, encoding="utf-8")
    print("[OK] wrote %s auto_reply=%d" % (dest, len(entries)), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

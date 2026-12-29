# -*- coding: utf-8 -*-
"""两轮 contract 的逻辑等价对账：完整度 + 角色签名（忽略命名）。"""

from __future__ import annotations

import argparse
import difflib
import io
import json
import os
import re

import yaml

ATOM = re.compile(r"AT-ST-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")


def read(p):
    return io.open(p, encoding="utf-8-sig", errors="replace").read()


def load(p):
    return yaml.safe_load(read(p)) or {}


def norm_words(name: str) -> str:
    s = re.sub(r"^Msg", "", name or "")
    s = re.sub(r"(Rec|S|C)$", "", s)
    s = re.sub(r"(?<!^)(?=[A-Z])", " ", s).lower()
    return " ".join(sorted(w for w in s.split() if w))


def proto_msgs(arch):
    out = {}
    for fn in ("whmj_protocol.proto", "kwx_protocol.proto"):
        t = read(os.path.join(arch, "protocol", fn))
        for m in re.finditer(r"message\s+(\w+)\s*\{", t):
            name = m.group(1)
            i = m.end()
            d = 1
            j = i
            while j < len(t) and d:
                if t[j] == "{":
                    d += 1
                elif t[j] == "}":
                    d -= 1
                j += 1
            body = t[i:j - 1]
            fields = {f[1] for f in re.findall(r"^\s*(repeated\s+)?([\w.]+)\s+(\w+)\s*=\s*\d+\s*;", body, re.M)}
            out[name] = fields
    return out


def signature(arch):
    reg = load(os.path.join(arch, "runtime", "registry.yaml"))
    bind = (load(os.path.join(arch, "runtime", "bindings.yaml")).get("atoms") or {})
    msgs = proto_msgs(arch)
    rows = {}
    for r in reg.get("protocol") or []:
        rid = r.get("id")
        atoms = sorted(a for a, v in bind.items() if rid in (v.get("registry") or []))
        stages = sorted({a.split("-")[2] for a in atoms})
        name = str(r.get("name") or "")
        role = str(r.get("role") or "")
        direction = str(r.get("direction") or "")
        layer = str(r.get("layer") or "")
        fields = msgs.get(name, set())
        relink = "relink" if "Relink" in name else "ordinary"
        rows[rid] = {
            "id": rid,
            "name": name,
            "words": norm_words(name),
            "layer": layer,
            "relink": relink,
            "direction": direction,
            "role": role,
            "stages": stages,
            "fields": fields,
            "atoms": atoms,
        }
    return rows


def coverage(arch):
    module = os.path.dirname(arch)
    spec = os.path.join(module, "brief")
    atoms = set()
    for p in sorted(os.listdir(os.path.join(spec, "stages"))):
        atoms |= set(ATOM.findall(read(os.path.join(spec, "stages", p))))
    disp = (load(os.path.join(arch, "runtime", "disposition.yaml")).get("atoms") or {})
    bind = (load(os.path.join(arch, "runtime", "bindings.yaml")).get("atoms") or {})
    missing_disp = sorted(a for a in atoms if a not in disp)
    missing_bind = sorted(a for a in atoms if a not in bind)
    cfg_keys = re.findall(r"\|\s*`([a-z][a-z0-9_]*)`\s*\|\s*(?:int32|int64|bool|enum|string|int)", read(os.path.join(arch, "hld_config.md")))
    fans = re.findall(r"`(kGftid\w+)`", read(os.path.join(arch, "hld_fan.md")))
    return {
        "atoms": len(atoms),
        "missing_disposition": missing_disp,
        "missing_binding": missing_bind,
        "config_keys": sorted(set(cfg_keys)),
        "fan_enums": sorted(set(fans)),
    }


def match(a_rows, b_rows):
    pairs = []
    used = set()
    cand = []
    for ka, ra in a_rows.items():
        for kb, rb in b_rows.items():
            sim = difflib.SequenceMatcher(None, ra["words"], rb["words"]).ratio()
            jac = 0.0
            if ra["fields"] or rb["fields"]:
                jac = len(ra["fields"] & rb["fields"]) / len(ra["fields"] | rb["fields"])
            score = sim * 0.45 + jac * 0.35
            if ra["direction"] == rb["direction"]:
                score += 0.1
            if ra["role"] == rb["role"]:
                score += 0.1
            cand.append((score, ka, kb))
    for score, ka, kb in sorted(cand, reverse=True):
        if score < 0.55 or ka in used:
            continue
        if any(p[2] == kb for p in pairs):
            continue
        used.add(ka)
        pairs.append((score, ka, kb))
    return pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    A, B = args.a, args.b
    ra, rb = signature(A), signature(B)
    pairs = match(ra, rb)
    matched_a = {p[1] for p in pairs}
    matched_b = {p[2] for p in pairs}
    missing = [ra[k] for k in ra if k not in matched_a]
    added = [rb[k] for k in rb if k not in matched_b]

    field_diffs = []
    for score, ka, kb in pairs:
        fa, fb = ra[ka]["fields"], rb[kb]["fields"]
        if fa - fb:
            field_diffs.append((ka, ra[ka]["name"], sorted(fa - fb)))
        if fb - fa:
            field_diffs.append((kb, rb[kb]["name"], sorted(fb - fa)))

    ca, cb = coverage(A), coverage(B)
    ok = (
        not missing
        and not added
        and not ca["missing_disposition"]
        and not cb["missing_disposition"]
        and not ca["missing_binding"]
        and not cb["missing_binding"]
    )
    lines = [
        "# 两轮逻辑等价对账",
        "",
        "结果：%s" % ("PASS（功能等价）" if ok else "FAIL"),
        "",
        "## 完整度",
        "",
        "| 项 | 第一轮 | 第二轮 |",
        "| --- | --- | --- |",
        "| 原子项总数 | %d | %d |" % (ca["atoms"], cb["atoms"]),
        "| 缺处置 | %d | %d |" % (len(ca["missing_disposition"]), len(cb["missing_disposition"])),
        "| 缺绑定 | %d | %d |" % (len(ca["missing_binding"]), len(cb["missing_binding"])),
        "| 配置 key | %d | %d |" % (len(ca["config_keys"]), len(cb["config_keys"])),
        "| 番型枚举 | %d | %d |" % (len(ca["fan_enums"]), len(cb["fan_enums"])),
        "",
        "## 配置 key 差异",
        "",
        "- 仅第一轮：%s" % (", ".join(sorted(set(ca["config_keys"]) - set(cb["config_keys"]))) or "无"),
        "- 仅第二轮：%s" % (", ".join(sorted(set(cb["config_keys"]) - set(ca["config_keys"]))) or "无"),
        "",
        "## 番型差异",
        "",
        "- 仅第一轮：%s" % (", ".join(sorted(set(ca["fan_enums"]) - set(cb["fan_enums"]))) or "无"),
        "- 仅第二轮：%s" % (", ".join(sorted(set(cb["fan_enums"]) - set(ca["fan_enums"]))) or "无"),
        "",
        "## 消息对齐（%d 对，忽略命名）" % len(pairs),
        "",
        "| 相似度 | 第一轮 | 第二轮 |",
        "| --- | --- | --- |",
    ]
    for score, ka, kb in sorted(pairs, key=lambda x: -x[0]):
        lines.append("| %.2f | %s | %s |" % (score, ra[ka]["name"], rb[kb]["name"]))
    lines += ["", "## 只在一轮出现的消息（功能缺口）", ""]
    lines += ["- 仅第一轮：`%s`（%s，%s）" % (m["name"], m["direction"], m["role"]) for m in missing] or ["- 仅第一轮：无"]
    lines += ["- 仅第二轮：`%s`（%s，%s）" % (m["name"], m["direction"], m["role"]) for m in added] or ["- 仅第二轮：无"]
    lines += ["", "## 字段差异（语义级）", ""]
    if field_diffs:
        lines += ["| 消息 | 差异字段 |", "| --- | --- |"]
        lines += ["| %s | %s |" % (n, ", ".join(f)) for _, n, f in field_diffs]
    else:
        lines.append("- 无")
    out = args.out or os.path.join(os.path.dirname(B), "logic_equivalence.md")
    io.open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("OK %s messages_a=%d messages_b=%d pairs=%d missing=%d added=%d" % (
        "PASS" if ok else "FAIL", len(ra), len(rb), len(pairs), len(missing), len(added)))
    print("report=%s" % out)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数值来源闸门：配置默认值必须具体；番型倍率只认配置登记，两篇数字不得互相矛盾。

只做机械判定，不判业务：
1. `dd_config.md` 的默认值列不得为空或占位（TBD/待定/按需求/见上/同上）；
2. `SetFanMult(枚举, 数值)` 是倍率登记处；
3. `dd_fantype.md` 的倍率列与配置登记必须一致；有倍率但配置未登记即缺口。
"""

from __future__ import annotations

import argparse
import glob
import re

import yaml
import sys
from pathlib import Path

_COMMON = next(
    (p / "scripts" / "common" for p in Path(__file__).resolve().parents
     if (p / "scripts" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from tool_da_common import read_text, cells  # noqa: E402
from server import hld_proto_contract  # noqa: E402

PLACEHOLDER = re.compile(r"TBD|待定|待确认|按需求|按配置|见上|同上|待补|TODO|\?\?\?", re.I)
NUM = re.compile(r"^-?\d+$")
DEFAULTS = {
    "registry": r"SetFanMult\s*\(\s*([A-Za-z_]\w*)\s*,\s*(-?\d+)\s*\)",
    "columns": {"default": "默认", "mult": "倍率", "source": "倍率来源"},
    "source_value": r"(?:固定|配置|基线)\s*[:：]\s*(-?\d+)",
}


def load_rule(module: Path) -> dict:
    """从 profile 的知识库读取登记口径；缺失则回退到 DEFAULTS 并保持可用。"""
    rule = dict(DEFAULTS)
    change = module.parent / "change.yaml"
    if not change.is_file():
        return rule
    try:
        info = yaml.safe_load(read_text(change)) or {}
    except Exception:  # noqa: BLE001
        return rule
    profile = str(info.get("project_profile") or "")
    if not profile:
        return rule
    repo = None
    for parent in Path(__file__).resolve().parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            repo = parent
            break
    if repo is None:
        return rule
    import sys
    sys.path.insert(0, str(repo / "scripts" / "common"))
    from pack import knowledge_root, profile_yaml_path

    prof = profile_yaml_path(profile)
    try:
        pdoc = yaml.safe_load(read_text(prof)) or {}
    except Exception:  # noqa: BLE001
        return rule
    kb = str((pdoc.get("common") or {}).get("knowledge_root") or "")
    if not kb:
        return rule
    ref = knowledge_root(profile) / "frameworks" / "server" / "base" / "algo" / "ref-fan-mult.yaml"
    if not ref.is_file():
        return rule
    try:
        doc = yaml.safe_load(read_text(ref)) or {}
    except Exception:  # noqa: BLE001
        return rule
    for key in ("registry", "source_value"):
        if doc.get(key):
            rule[key] = str(doc[key])
    cols = doc.get("columns") or {}
    for key in ("default", "mult", "source"):
        if cols.get(key):
            rule["columns"][key] = str(cols[key])
    return rule


def find_table(text: str, must_have: tuple[str, ...]) -> tuple[list[str], list[list[str]]] | None:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        if not s.startswith("|"):
            continue
        head = cells(s)
        if all(any(k in c for c in head) for k in must_have):
            rows: list[list[str]] = []
            j = i + 1
            while j < len(lines) and lines[j].strip().startswith("|"):
                row = cells(lines[j])
                j += 1
                if all(set(c) <= set("-: ") for c in row):
                    continue
                rows.append(row)
            return head, rows
    return None


def config_default_issues(text: str, name: str, rule: dict | None = None) -> list[str]:
    rule = rule or DEFAULTS
    col = rule["columns"]["default"]
    found = find_table(text, (col,))
    if not found:
        return []
    head, rows = found
    idx = next(i for i, c in enumerate(head) if col in c)
    issues: list[str] = []
    for row in rows:
        if len(row) <= idx:
            continue
        value = row[idx].strip().strip("`")
        if not value:
            issues.append("%s 默认值为空（行：%s）" % (name, row[0]))
        elif PLACEHOLDER.search(value):
            issues.append("%s 默认值含占位：%s" % (name, value))
    return issues


def fantype_mult_rows(text: str, known: set[str] | None = None, rule: dict | None = None) -> dict[str, str]:
    rule = rule or DEFAULTS
    col = rule["columns"]["mult"]
    found = find_table(text, (col,))
    if not found:
        return {}
    head, rows = found
    idx = next(i for i, c in enumerate(head) if col in c)
    out: dict[str, str] = {}
    FIXED = re.compile(rule.get("source_value") or DEFAULTS["source_value"])
    for row in rows:
        if len(row) <= idx:
            continue
        value = row[idx].replace("×", "").strip().strip("`")
        if not NUM.match(value):
            fixed = FIXED.search(" ".join(row))
            if not fixed:
                continue
            value = fixed.group(1)
        joined = " ".join(row)
        tokens = [tok for tok in re.findall(r"[A-Za-z_]\w{2,}", joined)
                  if (known and tok in known) or (not known and tok.startswith("k"))]
        if tokens:
            out[tokens[0]] = value
    return out



def load_config_keys(module: Path) -> list[str]:
    path = module / "contract" / "hld_config.md"
    if not path.is_file():
        raise ValueError("缺配置概要：%s" % path)
    for header, rows in hld_proto_contract.tables(read_text(path)):
        if "JSON 字段名" in header:
            return [row["JSON 字段名"].strip().strip("`") for row in rows
                    if row["JSON 字段名"].strip().strip("`") not in {"", "—", "-"}]
    raise ValueError("配置概要缺字段清单")


def unused_config_keys(keys: list[str], texts: dict[str, str]) -> list[str]:
    """配置 key 必须被非 config/data 篇读取；否则视为没有消费方。"""
    outs = []
    for key in keys:
        camel = "".join(part[:1].upper() + part[1:] for part in key.split("_") if part)
        pats = ("Get" + camel, key)
        if any(pat in text for text in texts.values() for pat in pats):
            continue
        outs.append(key)
    return outs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--block-unused-config", action="store_true")
    args = ap.parse_args()

    module = Path(args.module_dir)
    server = module / "blueprint" / "server"
    runtime = module / "blueprint" / "runtime"
    cfg_path = server / "dd_config.md"
    fan_path = server / "dd_fantype.md"
    issues: list[str] = []
    rule = load_rule(module)
    fan_re = re.compile(rule["registry"])

    cfg_text = read_text(cfg_path) if cfg_path.is_file() else ""
    if cfg_text:
        issues.extend(config_default_issues(cfg_text, "dd_config.md", rule))
    registered = {m.group(1): m.group(2) for m in fan_re.finditer(cfg_text)}

    if fan_path.is_file():
        for token, value in fantype_mult_rows(read_text(fan_path), set(registered), rule).items():
            if token not in registered:
                issues.append("倍率未在配置登记：dd_fantype 的 %s=%s 未出现在 dd_config 的 SetFanMult" % (token, value))
            elif registered[token] != value:
                issues.append("倍率口径不一致：%s dd_fantype=%s / dd_config=%s" % (token, value, registered[token]))

    warns: list[str] = []
    keys = load_config_keys(module)
    texts = {}
    for path in sorted(glob.glob(str(server / "dd_*.md"))):
        base = Path(path).name
        if base in ("dd_config.md", "dd_data.md"):
            continue
        texts[base] = read_text(Path(path))
    for key in unused_config_keys(keys, texts):
        warns.append("配置项无消费方：%s（非 config/data 篇未见 Get/字段引用）" % key)
    if warns and args.block_unused_config:
        issues.extend(warns)

    runtime.mkdir(parents=True, exist_ok=True)
    report = runtime / "value_source_check.md"
    lines = ["# 数值来源校验", "", "结果：%s" % ("通过" if not issues else "失败"), "",
             "| 指标 | 数量 |", "| --- | --- |",
             "| 配置倍率登记 | %d |" % len(registered), "| 问题 | %d |" % len(issues),
             "| 提醒 | %d |" % len(warns), ""]
    lines += ["## 问题", ""] + ([f"- {x}" for x in issues] if issues else ["- 无"])
    lines += ["", "## 提醒", ""] + ([f"- {x}" for x in warns] if warns else ["- 无"])
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if issues:
        print("FAIL %d issue(s)" % len(issues))
        for x in issues[:30]:
            print("- " + x)
        print("report=%s" % report)
        return 1 if args.gate else 0
    print("OK fanmult=%d report=%s" % (len(registered), report))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print("FAIL %s" % exc)
        sys.exit(1)

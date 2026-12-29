# -*- coding: utf-8 -*-
"""blueprint 语义断言表：把本局口径变成可执行断言（只转写，不做语义判断）。

输入：blueprint/runtime 下的 settle_matrix / window_matrix，以及 hld_config.md
输出：blueprint/runtime/assertions.yaml（land-source 执行）

断言的取值全部来自已冻结的口径表；表里没有的口径不生成断言，禁止脚本臆造。
"""

import argparse
import io
import os
import sys
from pathlib import Path

import yaml

_COMMON = next((p / "scripts/common" for p in Path(__file__).resolve().parents
                if (p / "scripts/common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from server import hld_proto_contract  # noqa: E402


def read(path):
    if not os.path.isfile(path):
        return ""
    return io.open(path, encoding="utf-8-sig", errors="replace").read()


def load(path):
    text = read(path)
    return (yaml.safe_load(text) or {}) if text else {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    args = ap.parse_args()

    runtime = os.path.join(args.module_dir, "blueprint", "runtime")
    settle = load(os.path.join(runtime, "settle_matrix.yaml"))
    window = load(os.path.join(runtime, "window_matrix.yaml"))
    config_path = Path(args.module_dir) / "contract" / "hld_config.md"
    if not config_path.is_file():
        print("FAIL 缺配置概要：%s" % config_path)
        return 1
    keys = None
    for header, rows in hld_proto_contract.tables(config_path.read_text(encoding="utf-8-sig")):
        if "JSON 字段名" in header:
            keys = [row["JSON 字段名"].strip().strip("`") for row in rows
                    if row["JSON 字段名"].strip().strip("`") not in {"", "—", "-"}]
            break
    if keys is None:
        print("FAIL 配置概要缺字段清单")
        return 1

    items = [i for i in (settle.get("items") or []) if isinstance(i, dict) and i.get("id")]

    assertions = []
    if items:
        assertions.append({
            "id": "A-ITEM-COVERAGE",
            "kind": "item_coverage",
            "params": {"ids": [i["id"] for i in items]},
            "via": "代码 token",
        })
        capped = [i["id"] for i in items if i.get("cap") is True]
        excluded = [i["id"] for i in items if i.get("cap") is False]
        method = str(settle.get("cap_method") or "").strip()
        entry = {
            "id": "A-CAP-SCOPE",
            "kind": "cap_scope",
            "params": {"capped": capped, "excluded": excluded, "method": method},
            "via": "封顶函数体",
        }
        if not method:
            entry["status"] = "needs_method"
            entry["note"] = "settle_matrix 未给 cap_method，枚举层由契约 invariant 覆盖"
        assertions.append(entry)
    if keys:
        assertions.append({
            "id": "A-CONFIG-CLOSURE",
            "kind": "config_closure",
            "params": {"keys": keys},
            "via": "配置 key 或 Set/Get 访问器",
        })
    slots = []
    for w in window.get("windows") or []:
        for k in ("submit_message", "result_message"):
            if isinstance(w, dict) and w.get(k) and w[k] not in ("—", "-"):
                slots.append(w[k])
    if slots:
        assertions.append({
            "id": "A-WINDOW-SLOT",
            "kind": "window_slot",
            "params": {"slots": sorted(set(slots))},
            "via": "协议消息名",
        })

    # 保留手工补充的断言（id 不在本次生成集合内）
    out = os.path.join(runtime, "assertions.yaml")
    generated = {a["id"] for a in assertions}
    old = load(out)
    if isinstance(old.get("assertions"), list):
        for a in old["assertions"]:
            if isinstance(a, dict) and a.get("id") and a["id"] not in generated:
                assertions.append(a)

    doc = {"version": 1, "source": "blueprint/runtime 口径表", "assertions": assertions}
    io.open(out, "w", encoding="utf-8", newline="\n").write(
        yaml.safe_dump(doc, allow_unicode=True, sort_keys=False))
    print("OK assertions=%d -> %s" % (len(assertions), out))


if __name__ == "__main__":
    raise SystemExit(main())

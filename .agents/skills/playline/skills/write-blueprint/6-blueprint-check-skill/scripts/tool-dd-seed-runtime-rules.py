# -*- coding: utf-8 -*-
"""阶段口径表骨架生成（只转写候选，不做语义判断）。

从 dd_define.md 抽分项枚举、从 hld_flow.md 抽阶段，
生成 settle_matrix / zhuang_fsm / window_matrix 的 .seed.yaml 骨架。
已存在的正式表不覆盖。
"""

import argparse
import glob
import io
import os
import re

import yaml


def read(path):
    if not os.path.isfile(path):
        return ""
    return io.open(path, encoding="utf-8-sig", errors="replace").read()


def write_if_absent(path, text):
    if os.path.isfile(path):
        return False
    io.open(path, "w", encoding="utf-8", newline="\n").write(text)
    return True


def step_names(flow_path):
    out = []
    for line in read(flow_path).splitlines():
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if len(cells) < 6 or not re.fullmatch(r"\d+", cells[2]):
            continue
        if cells[3] and cells[3] not in out:
            out.append(cells[3])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--enum-source", default=None, help="缺省 blueprint/server/dd_define.md")
    ap.add_argument("--enum-prefix", default="kSettleItem")
    args = ap.parse_args()

    arch = os.path.join(args.module_dir, "contract")
    design = os.path.join(args.module_dir, "blueprint")
    runtime = os.path.join(design, "runtime")
    os.makedirs(runtime, exist_ok=True)

    enum_src = args.enum_source or os.path.join(design, "server", "dd_define.md")
    tokens = sorted(set(re.findall(re.escape(args.enum_prefix) + r"[A-Za-z0-9_]+", read(enum_src))))

    made = []
    settle_path = os.path.join(runtime, "settle_matrix.yaml")
    doc = {
        "version": 1,
        "enum_source": os.path.relpath(enum_src, args.module_dir).replace("\\", "/") if tokens else "blueprint/server/dd_define.md",
        "enum_prefix": args.enum_prefix,
        "excluded": [],
        "schema": {
            "payers": ["all_except_self", "fixed", "scope", "single"],
            "mult_source": ["fan_point", "config:<key>", "fixed:<n>"],
            "cap": [True, False],
            "relation": ["add", "main", "standalone"],
            "notes": "说明口径写散文；上面四个 machine 字段只填闭集取值",
        },
        "items": [{"id": t, "name": "", "payers": "", "mult_source": "", "cap": False, "relation": "", "notes": ""} for t in tokens],
    }
    if write_if_absent(settle_path.replace(".yaml", ".seed.yaml"),
                       yaml.safe_dump(doc, allow_unicode=True, sort_keys=False)):
        made.append("settle_matrix.seed.yaml")

    flow = os.path.join(arch, "hld_flow.md")
    steps = step_names(flow)
    zhuang_doc = {
        "version": 1,
        "inherits": "base/steps/fact-zhuang",
        "overrides": {
            "first": {"source": "", "config_key": ""},
            "next": {"rule": ""},
            "lian_zhuang": {"condition": "", "max": 0},
        },
    }
    if write_if_absent(os.path.join(runtime, "zhuang_fsm.seed.yaml"),
                       yaml.safe_dump(zhuang_doc, allow_unicode=True, sort_keys=False)):
        made.append("zhuang_fsm.seed.yaml")

    window_doc = {
        "version": 1,
        "windows": [],
    }
    win_path = os.path.join(runtime, "window_matrix.seed.yaml")
    header = "# 阶段候选：%s；窗口由设计者依据概要填写\n" % (", ".join(steps) or "—")
    if write_if_absent(win_path, header + yaml.safe_dump(window_doc, allow_unicode=True, sort_keys=False)):
        made.append("window_matrix.seed.yaml")

    print("OK seed -> %s（分项枚举 %d，阶段 %d）" % (", ".join(made) or "无（正式表已存在）", len(tokens), len(steps)))


if __name__ == "__main__":
    main()

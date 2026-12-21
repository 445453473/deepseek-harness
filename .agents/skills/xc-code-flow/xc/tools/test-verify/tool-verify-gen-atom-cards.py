#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-verify-gen-atom-cards
# @layer: tool
# @stage: 6-test-verify
# @profile: -
# @purpose: 从需求账本 + 原子绑定批量生成场景卡骨架与待补证据清单（不覆盖现有卡片）
# @owners: tools/test-verify

"""原子场景卡骨架生成器。

背景：原子校对是「读卡判定」能力，但流水线里没有任何环节产出场景卡
（`3-design/runtime/atom_runtime_cards.yaml`）。本工具补生成环节，把可自动
推导的字段批量填好，把只能靠业务知识判断的证据断言列为待补清单。

  spec_items.json + bindings.yaml
        |
        v
  derive_card()      编号/场景/端/归属单元/模式 全部可推导
        |
        +--> atom-cards-skeleton.yaml   全量骨架（expected 留 TODO）
        +--> atom-cards-ready.yaml      可直接启用（no_code 类，无需证据）
        +--> atom-card-plan.md          待补清单（按端分组 + 协议线索）

设计约束：
  - 绝不写入 3-design/runtime/atom_runtime_cards.yaml（避免空 expected 污染审计）
  - 输出全部落在 <module>/runtime/gates/atom-runtime/，人工确认后再并入
  - 骨架里 mode=runtime 的条目 expected 为空会被审计判 error，属预期（未补齐）

用法：
  py -3 xc/tools/test-verify/tool-verify-gen-atom-cards.py \
    --module-dir xtemp/<module> [--lane server|client] [--json]

输出：
  <module>/runtime/gates/atom-runtime/atom-cards-skeleton.yaml
  <module>/runtime/gates/atom-runtime/atom-cards-ready.yaml
  <module>/runtime/gates/atom-runtime/atom-card-plan.md
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

_BJT = timezone(timedelta(hours=8))

OUT_REL = Path("runtime") / "gates" / "atom-runtime"
SPEC_REL = Path("1-spec") / "runtime" / "spec_items.json"
BIND_REL = Path("3-design") / "runtime" / "bindings.yaml"
CARDS_REL = Path("3-design") / "runtime" / "atom_runtime_cards.yaml"

SKELETON_NAME = "atom-cards-skeleton.yaml"
READY_NAME = "atom-cards-ready.yaml"
PLAN_NAME = "atom-card-plan.md"

MODES = ("runtime", "ui", "config", "manual", "no_code")


def now_bjt() -> str:
    return datetime.now(tz=_BJT).strftime("%Y-%m-%d %H:%M:%S CST")


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, ValueError):
        return {}


def read_yaml(path: Path) -> dict:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, yaml.YAMLError):
        return {}


def derive_lane(item: dict, binding: dict) -> str:
    """端推导：duty 显式值优先；both 时按「权威在服务端」默认 server。

    both 表示双端都有职责，但审计的 lane 是单值。取 server 是因为服务端
    下发权威值，客户端多为表现；展示/动画类需求可在补齐时人工改为 client。
    """
    duty = str(item.get("duty") or "").strip().lower()
    if duty in ("server", "client"):
        return duty
    return "server"


def derive_mode(item: dict, binding: dict) -> str:
    """模式推导：bindings 标 no_code 即免代码；其余一律 runtime（可用日志/探针观测）。

    config / manual 需人工判断（本工具不猜），留待补齐时改。
    """
    if binding.get("no_code"):
        return "no_code"
    return "runtime"


def derive_scenario(item: dict) -> str:
    """场景名取 cond（触发条件）；无 cond 回退 summary 首句。"""
    cond = str(item.get("cond") or "").strip()
    if cond:
        return cond
    summary = str(item.get("summary") or "").strip()
    return summary.split("。")[0] if summary else ""


def derive_owner(item: dict, binding: dict) -> str:
    units = [str(u) for u in (binding.get("units") or []) if str(u).strip()]
    return units[0] if units else ""


def build_cards(items: list[dict], bindings: dict, existing: dict, lane_filter: str) -> list[dict]:
    """逐条推导卡片；返回结构化记录（含 was_covered 标记）。"""
    rows: list[dict] = []
    for item in items:
        atom_id = str(item.get("id") or "").strip()
        if not atom_id:
            continue
        binding = bindings.get(atom_id) or {}
        lane = derive_lane(item, binding)
        if lane_filter and lane != lane_filter:
            continue
        rows.append({
            "atom_id": atom_id,
            "lane": lane,
            "mode": derive_mode(item, binding),
            "owner_unit": derive_owner(item, binding),
            "scenario": derive_scenario(item),
            "summary": str(item.get("summary") or "").strip(),
            "cond": str(item.get("cond") or "").strip(),
            "registry": [str(r) for r in (binding.get("registry") or [])],
            "no_code": bool(binding.get("no_code")),
            "no_code_reason": str(binding.get("no_code") or ""),
            "was_covered": atom_id in existing,
            "existing_status": (existing.get(atom_id) or {}).get("mode", ""),
        })
    return rows


def render_skeleton(rows: list[dict], module: str) -> str:
    lines = [
        "# 原子场景卡骨架（自动生成，勿直接覆盖线上卡片）",
        "# 生成时间：%s" % now_bjt(),
        "# module：%s" % module,
        "#",
        "# 用法：",
        "#   1) 本文件全部条目 expected.all 为空，直接启用会让审计判 error（预期行为）",
        "#   2) 逐条补齐 expected.all 后，把该条拷入 3-design/runtime/atom_runtime_cards.yaml",
        "#   3) 无需证据的条目已在 atom-cards-ready.yaml 里，可直接并入",
        "#",
        "# 证据类型参考（详见 references/policies/atom-runtime-audit-policy.md）：",
        "#   docker_regex   服务端日志正则，pattern 必须按当轮真实日志定稿",
        "#   selftest_phase 服务端自测阶段断言（phase + hit）",
        "#   ui_probe       页面探针，当前状态用 selector，瞬时表现用 ever:selector",
        "#   result_step    结果 JSON 的步骤状态",
        "version: 1",
        "atoms:",
    ]
    for row in rows:
        if row["mode"] == "no_code":
            continue  # 免代码条目走 ready 文件
        lines.append("  %s:" % row["atom_id"])
        lines.append("    mode: %s" % row["mode"])
        lines.append("    lane: %s" % row["lane"])
        if row["owner_unit"]:
            lines.append("    owner_unit: %s" % row["owner_unit"])
        lines.append("    scenario: %s" % json.dumps(row["scenario"], ensure_ascii=False))
        lines.append("    # 需求：%s" % row["summary"][:80])
        if row["registry"]:
            lines.append("    # 相关协议：%s" % ", ".join(row["registry"][:6]))
        lines.append("    expected:")
        lines.append("      all: []   # TODO 补证据，例如 - kind: docker_regex / pattern: 'xxx'")
        lines.append("    repair_targets: []")
    return "\n".join(lines) + "\n"


def render_ready(rows: list[dict], module: str) -> str:
    """免代码条目：无 expected 要求，可直接并入线上卡片。"""
    ready = [r for r in rows if r["mode"] == "no_code"]
    lines = [
        "# 可直接启用的原子卡片（免代码类，无需证据）",
        "# 生成时间：%s" % now_bjt(),
        "# module：%s" % module,
        "# 用法：把 atoms 下的条目并入 3-design/runtime/atom_runtime_cards.yaml",
        "version: 1",
        "atoms:",
    ]
    if not ready:
        lines.append("  {}")
    for row in ready:
        lines.append("  %s:" % row["atom_id"])
        lines.append("    mode: no_code")
        lines.append("    lane: %s" % row["lane"])
        lines.append("    # 需求：%s" % row["summary"][:80])
        lines.append("    # 免代码依据：%s" % (row["no_code_reason"] or "bindings 标 no_code"))
        lines.append("    repair_targets: []")
    return "\n".join(lines) + "\n"


def render_plan(rows: list[dict], module: str, total: int) -> str:
    covered = [r for r in rows if r["was_covered"]]
    todo = [r for r in rows if not r["was_covered"] and not r["no_code"]]
    ready = [r for r in rows if r["no_code"]]

    def table(items: list[dict], with_registry: bool = True) -> list[str]:
        if not items:
            return ["无", ""]
        head = "| 原子 | 需求摘要 | 触发条件 | 归属单元 |"
        sep = "| --- | --- | --- | --- |"
        if with_registry:
            head += " 相关协议 |"
            sep += " --- |"
        out = [head, sep]
        for r in items:
            cells = [
                "`%s`" % r["atom_id"],
                r["summary"][:40].replace("|", "\\|"),
                r["cond"][:30].replace("|", "\\|"),
                r["owner_unit"] or "-",
            ]
            if with_registry:
                cells.append(", ".join(r["registry"][:3]) or "-")
            out.append("| " + " | ".join(cells) + " |")
        out.append("")
        return out

    lines = [
        "# 原子场景卡待补清单",
        "",
        "- 生成时间：%s" % now_bjt(),
        "- module：%s" % module,
        "",
        "## 覆盖现状",
        "",
        "| 项 | 数量 |",
        "| --- | --- |",
        "| 需求账本总数 | %d |" % total,
        "| 已写卡片 | %d |" % len(covered),
        "| 免代码可直接启用 | %d |" % len(ready),
        "| 待补证据 | %d |" % len(todo),
        "| 当前覆盖率 | %.1f%% |" % (100.0 * len(covered) / total if total else 0.0),
        "| 启用免代码后覆盖率 | %.1f%% |"
        % (100.0 * (len(covered) + len(ready)) / total if total else 0.0),
        "",
        "> 覆盖率 = 有卡片的原子 / 需求总数。未写卡片的原子不会被审计测到，",
        "> 报告里的通过率只反映「已写卡片」内部的比例，两者不要混淆。",
        "",
        "## 免代码条目（可直接并入，见 atom-cards-ready.yaml）",
        "",
    ]
    lines += table(ready, with_registry=False)
    for lane in ("server", "client"):
        group = [r for r in todo if r["lane"] == lane]
        lane_covered = [r for r in covered if r["lane"] == lane]
        lines.append("## %s 端待补（%d 条，已覆盖 %d 条）" % (lane, len(group), len(lane_covered)))
        lines.append("")
        lines += table(group)

    lines += [
        "## 建议补齐顺序",
        "",
        "1. 先并入免代码条目（无需证据，立即可判）",
        "2. 再补阶段/结果类断言（selftest_phase、result_step），不依赖日志关键词",
        "3. 再按「相关协议」列定位服务端日志，定稿 docker_regex pattern（必须以当轮真实日志为准）",
        "4. 最后补 UI 类（ui_probe），瞬时表现用 ever: 前缀读历史",
        "",
        "## 注意",
        "",
        "- 骨架文件 expected.all 为空，未补齐就并入会让审计判 error，属预期行为",
        "- pattern 禁止抄历史清单或文档，必须从当轮日志确认",
        "- 一条卡片可挂多条证据（expected.all 全中才算通过）",
        "",
    ]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="生成原子场景卡骨架与待补清单")
    ap.add_argument("--module-dir", required=True, help="模块目录 xtemp/<module>")
    ap.add_argument("--lane", default="", choices=("", "server", "client"),
                    help="只处理指定端（缺省全部）")
    ap.add_argument("--json", action="store_true", help="输出机器可读摘要")
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir).resolve()
    if not module_dir.is_dir():
        print("[失败] 模块目录不存在: %s" % module_dir, file=sys.stderr)
        return 2

    spec = read_json(module_dir / SPEC_REL)
    items = [i for i in (spec.get("items") or []) if isinstance(i, dict)]
    if not items:
        print("[失败] 需求账本为空或缺失: %s" % (module_dir / SPEC_REL), file=sys.stderr)
        return 2

    bindings = (read_yaml(module_dir / BIND_REL).get("atoms") or {})
    existing = (read_yaml(module_dir / CARDS_REL).get("atoms") or {})

    rows = build_cards(items, bindings, existing, args.lane)
    if not rows:
        print("[失败] 推导结果为空（lane=%s）" % (args.lane or "all"), file=sys.stderr)
        return 2

    out_dir = module_dir / OUT_REL
    out_dir.mkdir(parents=True, exist_ok=True)
    module = module_dir.name

    (out_dir / SKELETON_NAME).write_text(render_skeleton(rows, module), encoding="utf-8")
    (out_dir / READY_NAME).write_text(render_ready(rows, module), encoding="utf-8")
    plan = render_plan(rows, module, len(items))
    (out_dir / PLAN_NAME).write_text(plan, encoding="utf-8")

    covered = sum(1 for r in rows if r["was_covered"])
    ready = sum(1 for r in rows if r["no_code"])
    todo = len(rows) - covered - ready
    summary = {
        "module": module,
        "generated_at": now_bjt(),
        "total": len(items),
        "rows": len(rows),
        "covered": covered,
        "ready": ready,
        "todo": todo,
        "coverage_pct": round(100.0 * covered / len(items), 1) if items else 0.0,
        "coverage_after_ready_pct": round(100.0 * (covered + ready) / len(items), 1) if items else 0.0,
        "outputs": {
            "skeleton": str(out_dir / SKELETON_NAME),
            "ready": str(out_dir / READY_NAME),
            "plan": str(out_dir / PLAN_NAME),
        },
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False))
    else:
        print("[完成] 原子卡片骨架已生成 module=%s" % module)
        print("  需求总数: %d | 已覆盖: %d | 免代码可启用: %d | 待补证据: %d"
              % (len(items), covered, ready, todo))
        print("  当前覆盖率: %.1f%% -> 启用免代码后: %.1f%%"
              % (summary["coverage_pct"], summary["coverage_after_ready_pct"]))
        print("  骨架: %s" % summary["outputs"]["skeleton"])
        print("  可启用: %s" % summary["outputs"]["ready"])
        print("  清单: %s" % summary["outputs"]["plan"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fan KB data 卡生成：按 plan 渲染 `### 初始手牌` 与 `### Action步骤` 两节。

用法：
  xc-test kb --check|--write [--base <base>] [--feature fan]

--check 仅校验（差异/缺失即 exit 1，不写文件）。
幂等：重复执行只替换已有两节，不改变其它内容。
"""
from __future__ import annotations

import re
from pathlib import Path

from core import paths
from features.fan import codec as fan_codec
from features.shared import kb_ctx
from features.shared import steps as step_fmt

METHOD_CN = {"self": "自摸", "discard": "点炮", "rob": "抢杠"}
SECTION_TITLES = ("初始手牌", "Action步骤")


def build_ctx(base: str):
    return kb_ctx.build_kb_ctx(base, "fan")


def render_sections(fc, ctx) -> str:
    """两节文本（多方法卡片按【自摸】/【点炮】分块）。"""
    # 只渲染有期望结算行且可编排的胡法（无期望行的方法无数据可枚举）
    methods = [m for m in fc.methods
               if m in METHOD_CN and (fc.expected or {}).get(m)]
    blocks_hands, blocks_steps = [], []
    for method in methods:
        hands = fc.abcd_hands_text(method, ctx)
        steps = fc.action_steps_text(method, ctx)
        if not hands or not steps:
            raise ValueError("%s/%s plan 渲染为空（禁止写入空分节）"
                             % (fc.case_id, method))
        if len(methods) > 1:
            blocks_hands.append("【%s】\n%s" % (METHOD_CN[method], hands))
            blocks_steps.append("【%s】\n%s" % (METHOD_CN[method], steps))
        else:
            blocks_hands.append(hands)
            blocks_steps.append(steps)
    hands_body = "\n\n".join(b for b in blocks_hands if b)
    steps_body = "\n\n".join(b for b in blocks_steps if b)
    return ("### 初始手牌\n\n```text\n%s\n```\n\n"
            "### Action步骤\n\n```text\n%s\n```\n" % (hands_body, steps_body))


def _existing_section(text: str, title: str) -> str:
    m = re.search(r"^### %s\n+(.*?)(?=^###? |\Z)" % re.escape(title), text, re.M | re.S)
    return (m.group(0).rstrip() + "\n") if m else ""


def sealed_sections(src: str) -> str | None:
    """实跑回写密封卡：已有非空手牌/步骤且 planner 无法重渲时，保留原文两节。"""
    hands = _existing_section(src, "初始手牌")
    steps = _existing_section(src, "Action步骤")
    if "```" in hands and "```" in steps and hands.strip() and steps.strip():
        return hands + "\n" + steps
    return None


def strip_sections(text: str) -> str:
    """移除既有 初始手牌/Action步骤 两节（到下一个 ### 或 ## 为止）。"""
    pattern = re.compile(r"^### (?:初始手牌|Action步骤)\n(?:.|\n)*?(?=^###? |\Z)", re.M)
    return pattern.sub("", text)


def injection_point(text: str, players: int) -> int:
    """插入点：`## <N> 人` 之后第一个 `### ` 之前（无 subsection 则块尾）。"""
    m4 = re.search(r"^## %d 人 *$" % int(players), text, re.M)
    if not m4:
        raise SystemExit("卡片缺少 `## %d 人` 节" % int(players))
    rest = text[m4.end():]
    m3 = re.search(r"^### ", rest, re.M)
    if m3:
        return m4.end() + m3.start()
    return len(text)


def _meta_texts(fc, ctx) -> tuple[str, str]:
    """语义定义行：验证点 / 场景流程（operation 紧凑口径，多胡法分块）。"""
    cond_all = (ctx.rules or {}).get("fan_conditions") or {}
    fc.condition_values = dict(cond_all.get(fc.fan_name) or {})
    fc.condition_keys = sorted(fc.condition_values)
    fc.fan_names = dict((ctx.rules or {}).get("fan_names") or {})
    methods = [m for m in fc.methods if m in METHOD_CN and (fc.expected or {}).get(m)]
    flows = [fc.scene_flow(m) for m in methods]
    verifies = [fc.verify_point(m) for m in methods]
    sep = "‖【点炮】"
    flow = sep.join(flows) if len(flows) > 1 else (flows[0] if flows else "—")
    verify = sep.join(verifies) if len(verifies) > 1 else (verifies[0] if verifies else "—")
    return verify.replace("|", "／"), flow.replace("|", "／")


def apply_card(path: Path, ctx, check_only: bool) -> bool:
    src = path.read_text()
    common = (ctx.rules or {}).get("case_config")
    fc = fan_codec.parse_case_data(src, ctx.catalog, config_defaults=common)
    fc.bind_ctx(ctx)
    cond_all = (ctx.rules or {}).get("fan_conditions") or {}
    fc.condition_values = dict(cond_all.get(fc.fan_name) or {})
    fc.condition_keys = sorted(fc.condition_values)
    fc.fan_names = dict((ctx.rules or {}).get("fan_names") or {})
    # 场景卡（无期望结算）：不重渲；有密封手牌/步骤即视为干净
    if not (fc.expected or {}):
        if not sealed_sections(src):
            raise ValueError("%s 场景卡缺初始手牌/Action步骤（或合并 settlement 后再 kb --write）"
                             % (fc.case_id or path.name))
        return False
    try:
        sections = render_sections(fc, ctx)
        sealed = False
    except ValueError as exc:
        if "plan 渲染为空" not in str(exc):
            raise
        sealed = sealed_sections(src)
        if not sealed:
            raise
        sections = sealed
    base = strip_sections(src)
    pos = injection_point(base, ctx.players)
    head, tail = base[:pos].rstrip("\n") + "\n\n", base[pos:].lstrip("\n")
    new_text = head + sections + ("\n" + tail if tail else "")
    new_text = step_fmt.normalize_config_section(new_text, common)
    # 语义定义不再写验证点/场景流程（人读改 ## 验什么）；密封卡亦不回填这两行
    changed = new_text.strip() != src.strip()
    if changed and not check_only:
        path.write_text(new_text)
    return changed


def main(argv: list[str]) -> int:
    check_only = "--check" in argv
    if "--base" not in argv:
        print("cardgen: 缺 --base")
        return 2
    base = argv[argv.index("--base") + 1]
    ctx = build_ctx(base)
    data_dir = paths.base_dir(base) / "fan" / "data"
    cards = sorted(data_dir.glob("*-FAN-*.md"))
    changed, failed = [], []
    for card in cards:
        try:
            if apply_card(card, ctx, check_only):
                changed.append(card.name)
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001
            failed.append((card.name, str(exc)[:80]))
    print("cards=%d changed=%d failed=%d%s" % (
        len(cards), len(changed), len(failed), "（check 模式）" if check_only else ""))
    for name, err in failed:
        print("  FAIL", name, err)
    if failed:
        return 2
    if check_only and changed:
        print("  待更新:", ", ".join(changed[:5]), "..." if len(changed) > 5 else "")
        return 1
    return 0

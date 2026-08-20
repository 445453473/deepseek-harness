# -*- coding: utf-8 -*-

# @xc.asset id: tpl-dd-script-scaffold-l0-from-hld
# @layer: tpl
# @stage: dd
# @profile: game-mahjong
# @purpose: tpl-dd-script-scaffold-l0-from-hld
# @owners: template/game-mahjong

"""从 hld.md 投影冻结表骨架（消息/配置），供 L1 Agent 填差异列（省 token）。

麻将专属：`MODULE_SHELLS`（M-* 模块清单）+ hld §4.1/§3.1 章节解析假设。

注意：`design_server.md` 已改为**纯模块索引**——本投影**不要合并进 L0**；
Agent 在写 `M-context` / `M-data-config` 时对照本文件，禁止手抄 key/XYID。

产出（默认不覆盖已有 design 正文）：
  .xflow/xc/xtemp/<module>/runtime/scaffold/l0_from_hld.md
    - 消息冻结投影（自 hld §4.1）
    - Config 冻结投影（自 hld §3.1）
  .xflow/xc/xtemp/<module>/design/server/M-*.md 空壳（仅当文件不存在）

Usage:
  py -3 .xflow/xc/tools/design-detail/tool-dd-scaffold-l0-from-hld.py \\
    --module-dir .xflow/xc/xtemp/<module>
  py -3 …/scaffold_l0_from_hld.py --module-dir … --force-modules

Exit: 0 ok; 2 missing hld/parse fail.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Tuple

MODULE_SHELLS = [
    ("M-context.md", "M-context", "Context Send/Fill/Relink"),
    ("M-flow.md", "M-flow", "Logic/Init/开局链"),
    ("M-data-config.md", "M-data-config", "Data/Config/LoadJson"),
    ("M-algorithm.md", "M-algorithm", "Algorithm API"),
    ("M-fantype.md", "M-fantype", "IsFanType* / 番注册"),
    ("M-settle.md", "M-settle", "结算 CalcWinLost 等"),
    ("M-step-start.md", "M-step-start", "Start / TakeFirst / Joker"),
    ("M-step-take.md", "M-step-take", "SelfTake"),
    ("M-step-fw-mah-play.md", "M-step-play", "Play"),
    ("M-step-action.md", "M-step-action", "Action 分发"),
    ("M-step-chow.md", "M-step-chow", "Chow（无吃可删）"),
    ("M-step-pung.md", "M-step-pung", "Pung"),
    ("M-step-kong.md", "M-step-kong", "Kong 三型"),
    ("M-step-fw-mah-hu.md", "M-step-hu", "Hu"),
    ("M-step-hu-choose.md", "M-step-hu-choose", "HuChoose"),
    ("M-step-result.md", "M-step-result", "Result / 大结算"),
]


def _section(text: str, start: str, ends: List[str]) -> str:
    m = re.search(start, text, re.I | re.M)
    if not m:
        return ""
    end = len(text)
    for ep in ends:
        nm = re.search(ep, text[m.end() :], re.I | re.M)
        if nm:
            end = min(end, m.end() + nm.start())
    return text[m.start() : end]


def _table_rows(section: str) -> List[List[str]]:
    rows: List[List[str]] = []
    for line in section.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        if re.match(r"^\|\s*-+", s):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not cells:
            continue
        # skip header-ish
        head = "".join(cells).lower()
        if "json" in head and "字段" in head:
            continue
        if "xyid" in head and "消息" in head:
            continue
        if cells[0] in ("项", "XYID", "JSON 字段名"):
            continue
        rows.append(cells)
    return rows


def parse_msg_freeze(hld: str) -> List[Tuple[str, str, str, str, str, str]]:
    sec = _section(
        hld,
        r"#{1,4}\s*4\.1|消息冻结|协议清单",
        [r"#{1,4}\s*4\.2", r"#{1,4}\s*5[\.\s]", r"打牌完整流程"],
    )
    out = []
    for cells in _table_rows(sec):
        if len(cells) < 3:
            continue
        xyid, msg = cells[0], cells[1]
        if not re.search(r"\d{3,5}|—|-", xyid):
            continue
        if "Msg" not in msg and "protocol" not in msg.lower():
            continue
        direction = cells[2] if len(cells) > 2 else ""
        layer = cells[3] if len(cells) > 3 else ""
        phase = cells[4] if len(cells) > 4 else ""
        note = cells[5] if len(cells) > 5 else ""
        out.append((xyid, msg, direction, layer, phase, note))
    return out


def parse_cfg_freeze(hld: str) -> List[Tuple[str, str, str, str, str]]:
    sec = _section(
        hld,
        r"#{1,4}\s*3\.1|配置\s*key\s*冻结|字段清单",
        [r"#{1,4}\s*3\.2", r"#{1,4}\s*4[\.\s]", r"协议设计"],
    )
    out = []
    for cells in _table_rows(sec):
        if len(cells) < 2:
            continue
        key = cells[0]
        # allow non-backtick keys / 常量行
        if key in ("JSON 字段名",):
            continue
        # find CFG-* in row
        joined = " | ".join(cells)
        cfg_m = re.search(r"CFG-[\d/]+", joined)
        cfg = cfg_m.group(0) if cfg_m else ""
        typ = cells[2] if len(cells) > 2 else ""
        default = cells[4] if len(cells) > 4 else (cells[3] if len(cells) > 3 else "")
        judge = ""
        for c in cells:
            if c in ("复用", "调整", "新增") or re.match(r"复用|调整|新增", c):
                judge = c
                break
        out.append((key, cfg, typ, default, judge or joined[-40:]))
    return out


def render_l0_md(module: str, msgs, cfgs) -> str:
    lines = [
        f"# L0 投影骨架（自 hld · `{module}`）",
        "",
        "> **脚本生成**：`tools/design-detail/tool-dd-scaffold-l0-from-hld.py`",
        "> **勿合并进** `design_server.md`（L0 只做模块索引）。",
        "> Agent 写 `M-context` / `M-data-config` 时对照本表填差异列；",
        "> **禁止**改 XYID / 消息名 / JSON 字段名（冻结契约）。",
        "> 本文件可随重跑覆盖。",
        "",
        "## 消息冻结投影（自 hld §4.1 → 供 M-context）",
        "",
        "| XYID | 消息（∈ hld §4.1） | 方向 | 来源层 | 主流程阶段 | 策略①②③ | L0摘要 | FN锚点 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for xyid, msg, direction, layer, phase, note in msgs:
        # strip backticks for cleaner merge; keep as-is if present
        lines.append(
            f"| {xyid} | {msg} | {direction} | {layer} | {phase} | "
            f"{'①复用' if '①' in layer or 'lml_' in msg else '②/③'} | "
            f"{note[:40] if note else '对齐冻结表'} | （待填） |"
        )
    lines += [
        "",
        f"> 共 {len(msgs)} 行消息冻结投影。",
        "",
        "## Config 冻结投影（自 hld §3.1 → 供 M-data-config）",
        "",
        "| 配置key（=hld §3.1） | SPEC | 类型/默认 | 判定 | 已覆盖冻结? | 父类是否已有 | 策略①②③ | 声明/用法 | 默认谁设 | JSON 谁消费 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for key, cfg, typ, default, judge in cfgs:
        key_cell = key if key.startswith("`") or key.startswith("（") else f"`{key}`"
        # unwrap if already has prose
        if key.startswith("（"):
            key_cell = key
        lines.append(
            f"| {key_cell} | {cfg or '—'} | {typ}/{default} | {judge} | "
            f"待勾 | 待判 | 待填 | 待填 | InitConfig 默认 | LoadBox*/LoadGold* |"
        )
    lines += [
        "",
        f"> 共 {len(cfgs)} 行配置冻结投影（含常量/非 JSON 行）。",
        "",
        "## Agent 填表提示",
        "",
        "1. `design_server.md` 只写模块索引，禁止把本投影整表抄进去。",
        "2. 清单与 FN 写在 `design/server/M-*.md`（环件/焊装/mermaid → M-flow）。",
        "3. 写码排期留给 `5-task`。",
        "",
    ]
    return "\n".join(lines)


def module_shell(mid: str, title: str) -> str:
    return (
        f"# {title}（`{mid}`）\n\n"
        f"> 空壳由 `scaffold_l0_from_hld.py` 创建；Agent 按 "
        f"`publish/server/tpl-dd-pub-server-module.md` + 通则 §15b **人机分层**填写。\n"
        f"> 契约：`hld.md` + `design_server.md` L0 锚点。\n\n"
        f"## 0. 人读摘要\n\n"
        f"- **职责**：（待填一句话）\n"
        f"- **相对框架差异**：（无差异写①全复用；有差异列 3～8 条）\n"
        f"- **下钻**：（有 FN 写见 §2；①模块写无 FN）\n\n"
        f"## 1. 清单\n\n"
        f"### 模块范围\n\n"
        f"| 项 | 内容 |\n| --- | --- |\n"
        f"| ModuleId | `{mid}` |\n"
        f"| 主要 SPEC | （待填） |\n"
        f"| 关联 L0 | `design_server.md` |\n\n"
        f"### 函数清单\n\n"
        f"> 使用标题：`### FN-<module>-<nn> \\`Class::Method\\``（仅②/③）\n\n"
        f"## 2. 函数蓝图\n\n"
        f"> （待填 ②/③ FN；① 不开 FN）\n\n"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--hld", default="hld.md")
    ap.add_argument(
        "--force-modules",
        action="store_true",
        help="overwrite empty-ish M-*.md shells (dangerous if filled)",
    )
    args = ap.parse_args(argv)

    root = Path(args.module_dir)
    hld_path = root / args.hld
    if not hld_path.is_file():
        print("[ERR] missing hld: %s" % hld_path.as_posix(), flush=True)
        return 2

    hld = hld_path.read_text(encoding="utf-8", errors="replace")
    msgs = parse_msg_freeze(hld)
    cfgs = parse_cfg_freeze(hld)
    if not msgs and not cfgs:
        print("[ERR] parse empty: no §4.1 msgs and no §3.1 cfgs", flush=True)
        return 2

    out_dir = root / "runtime" / "scaffold"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_md = out_dir / "l0_from_hld.md"
    module = root.name
    out_md.write_text(render_l0_md(module, msgs, cfgs), encoding="utf-8")
    print(
        "[OK] wrote %s (msgs=%d cfgs=%d)"
        % (out_md.as_posix(), len(msgs), len(cfgs)),
        flush=True,
    )

    # ensure dirs + shells
    server = root / "design" / "server"
    server.mkdir(parents=True, exist_ok=True)
    created = 0
    for fname, mid, title in MODULE_SHELLS:
        path = server / fname
        if path.is_file() and not args.force_modules:
            continue
        if path.is_file() and args.force_modules:
            old = path.read_text(encoding="utf-8", errors="replace")
            if "### FN-" in old:
                print("[SKIP] has FN bodies: %s" % path.as_posix(), flush=True)
                continue
        path.write_text(module_shell(mid, title), encoding="utf-8")
        created += 1
        print("[OK] module shell %s" % path.as_posix(), flush=True)

    print(
        "[OK] scaffold_l0_from_hld done; new_module_shells=%d" % created,
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

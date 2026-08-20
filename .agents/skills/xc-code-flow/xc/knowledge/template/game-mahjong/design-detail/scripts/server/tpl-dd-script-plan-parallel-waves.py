# -*- coding: utf-8 -*-

# @xc.asset id: tpl-dd-script-plan-parallel-waves
# @layer: tpl
# @stage: dd
# @profile: game-mahjong
# @purpose: tpl-dd-script-plan-parallel-waves
# @owners: template/game-mahjong

"""把逻辑侧详细设计切成可多 Agent 并行的波次（按 M-* 模块）。

麻将专属：`PARALLEL_UNITS`（M-* 模块并行分片元数据/依赖拓扑）。

输出：
  .xflow/xc/xtemp/<module>/runtime/design/parallel_waves.yaml
  .xflow/xc/xtemp/<module>/runtime/design/parallel_waves.md

波次拓扑（game-mahjong · server）：
  W0 serial  — tools 建目录/scaffold + L0 + M-flow + M-data-config（地基）
  W1 parallel— Context / Algorithm / FanType / 各 M-step-*（按 --max-parallel 切子波）
  W2 parallel— M-settle + code_tree
  W3 serial  — README 对齐 + check_design_md（主 Agent；不改 M-flow）

Usage:
  py -3 .xflow/xc/tools/design-detail/tool-dd-plan-parallel-waves.py --module-dir …
  py -3 …/plan_parallel_waves.py --module-dir … --max-parallel 8
  py -3 …/plan_parallel_waves.py --module-dir … --serial

Exit: 0 ok; 2 bad module-dir.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Set

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

# 相对 knowledge 根（xc-flow: .xflow/xc/ ；DSH: resourceBase）解析；禁止把短卡全文贴进 prompt
_CARD = "knowledge/frameworks/server/game-mahjong/base/mahs/"
CLOSING_CARD = _CARD + "fw-mah-dd-closing-short.md"


def _cards(*names: str) -> List[str]:
    if len(names) > 2:
        raise ValueError("domain_cards max 2, got %s" % (names,))
    return [_CARD + n for n in names]


# 同波可并行的零件模块（输出文件互斥）
PARALLEL_UNITS: List[Dict[str, Any]] = [
    {
        "unit_id": "M-context",
        "outputs": ["design/server/M-context.md"],
        "must_read": [
            "hld.md",
            "design_server.md",
            "runtime/scaffold/l0_from_hld.md",
            "design/server/M-flow.md",
            "design/server/M-data-config.md",
        ],
        "domain_cards": _cards(
            "fw-mah-context-short.md", "fw-mah-step-no-send-short.md"
        ),
        "focus": (
            "Send*/Fill*/Relink*；人机分层 §0→§1→§2；必须 Read hld.md §4.1 冻结表（offset/limit），禁止整本展开；"
            "FillMsg/Send 方法名跟冻结 Msg 逐字（有 MsgGameState 用 FillMsgGameState，禁止自造 FillMsgMidState）"
        ),
    },
    {
        "unit_id": "M-algorithm",
        "outputs": ["design/server/M-algorithm.md"],
        "must_read": [
            "hld.md",
            "spec_fan.md",
            "spec_hu.md",
            "design/server/M-flow.md",
        ],
        "domain_cards": _cards(
            "fw-mah-algorithm-short.md", "fw-mah-fantype-short.md"
        ),
        "focus": "NewFanFuncParams 工厂；TestFan 四段；§0 先写；命名抄 hld/delta 已钉算法符号；② FN 5～15 行",
    },
    {
        "unit_id": "M-fantype",
        "outputs": ["design/server/M-fantype.md"],
        "must_read": [
            "spec_fan.md",
            "design/server/M-algorithm.md",
            "design/server/M-flow.md",
        ],
        "domain_cards": _cards("fw-mah-fantype-short.md"),
        "focus": (
            "IsFanType*/AddFanType；fan_id→*_fan_type.h；禁 HuTypeEx 番语义；"
            "同构 IsFanType* 合并为 ≤12 条 FN（模板+差异列），禁止一潘一长 FN；"
            "每条 ② FN 5～15 行或清单+谓词步骤"
        ),
    },
    {
        "unit_id": "M-step-start",
        "outputs": ["design/server/M-step-start.md"],
        "must_read": ["design/server/M-flow.md", "spec_flow.md", "spec_basic.md"],
        "domain_cards": _cards("fw-mah-step-types-short.md"),
        "focus": "Start/Zhuang；开局链序抄 hld；仅②/③ FN；5～15 行",
    },
    {
        "unit_id": "M-step-take",
        "outputs": ["design/server/M-step-take.md"],
        "must_read": ["design/server/M-flow.md", "spec_play.md", "spec_flow.md"],
        "domain_cards": _cards("fw-mah-step-types-short.md"),
        "focus": "SelfTake/NextTake；流局 IsDrawn；仅②/③ FN 写 5～15 行",
    },
    {
        "unit_id": "M-step-play",
        "outputs": ["design/server/M-step-fw-mah-play.md"],
        "must_read": ["design/server/M-flow.md", "spec_play.md"],
        "domain_cards": _cards("fw-mah-step-types-short.md"),
        "focus": (
            "Play/Wait；SPEC/hld 已声明的出牌限制走 ②；"
            "未声明的钩子禁止当本玩法差异启用；仅②/③ FN 写 5～15 行"
        ),
    },
    {
        "unit_id": "M-step-action",
        "outputs": ["design/server/M-step-action.md"],
        "must_read": ["design/server/M-flow.md", "spec_play.md"],
        "domain_cards": _cards("fw-mah-step-types-short.md"),
        "focus": (
            "Action；轴 A duo_xiang；DealTimeOutAction；仅②/③ FN 写 5～15 行；"
            "单动作权限判定（碰/杠/吃限制）不归本文件，本文件禁止开 "
            "JudgePung/JudgeKong/JudgeChow 等方法——那些落 M-step-pung/"
            "M-step-kong/M-step-chow 各自的 *Step::Judge"
        ),
    },
    {
        "unit_id": "M-step-chow",
        "outputs": ["design/server/M-step-chow.md"],
        "must_read": ["design/server/M-flow.md", "spec_play.md"],
        "domain_cards": _cards("fw-mah-step-types-short.md"),
        "focus": (
            "Chow Judge/Execute；无差异则①无override，禁止硬开 FN；"
            "本文件是吃权限判定唯一落点，若 M-step-action 已误写同类 Judge 仍以本文件②为准"
        ),
    },
    {
        "unit_id": "M-step-pung",
        "outputs": ["design/server/M-step-pung.md"],
        "must_read": ["design/server/M-flow.md", "spec_play.md"],
        "domain_cards": _cards("fw-mah-step-types-short.md"),
        "focus": (
            "Pung；SPEC 已声明的碰限制 → ② Judge（禁止 ① 吞掉）；未声明禁止脑补；"
            "仅②/③ FN 写 5～15 行；本文件是碰权限判定唯一落点，"
            "若 M-step-action 已误写同类 Judge 仍以本文件②为准"
        ),
    },
    {
        "unit_id": "M-step-kong",
        "outputs": ["design/server/M-step-kong.md"],
        "must_read": ["design/server/M-flow.md", "spec_play.md"],
        "domain_cards": _cards("fw-mah-step-types-short.md"),
        "focus": (
            "杠三型 CreateStep×3；SPEC 已声明的杠限制 → ② Judge（禁止 ① 内联）；"
            "未声明禁止当本玩法差异启用；仅②/③ FN 写 5～15 行；"
            "本文件是杠权限判定唯一落点，若 M-step-action 已误写同类 Judge 仍以本文件②为准"
        ),
    },
    {
        "unit_id": "M-step-hu",
        "outputs": ["design/server/M-step-fw-mah-hu.md"],
        "must_read": [
            "design/server/M-flow.md",
            "spec_hu.md",
            "design/server/M-step-hu-choose.md",
        ],
        "domain_cards": _cards(
            "fw-mah-algorithm-short.md", "fw-mah-step-types-short.md"
        ),
        "focus": (
            "发权=TestHu；落地=CheckHu；SPEC/hld 已声明的胡权限制落 TestHu；"
            "禁止合成 HuStep::Judge；须 JudgeSelf/JudgeDiscard/JudgeRobKong 或 TestHu/CheckHu；"
            "禁止 Judge* 改调 CheckHu；禁 HuTypeEx 番语义；② FN 5～15 行"
        ),
    },
    {
        "unit_id": "M-step-hu-choose",
        "outputs": ["design/server/M-step-hu-choose.md"],
        "must_read": ["design/server/M-flow.md", "spec_flow.md"],
        "domain_cards": _cards("fw-mah-step-types-short.md"),
        "focus": "轴 B 抄 hld（续打须改 CheckIsEndGame；仅 hld 写即终局才①无override）；焊 HuChoose 环；②则 5～15 行",
    },
    {
        "unit_id": "M-step-result",
        "outputs": ["design/server/M-step-result.md"],
        "must_read": ["design/server/M-flow.md", "spec_settle.md", "spec_flow.md"],
        "domain_cards": _cards("fw-mah-inherit-priority-short.md"),
        "focus": "OnResult；RoundSettle→EndGame 当局尾包（禁仅大结算）；结算触发桥；② FN 5～15 行",
    },
]


def planned_design_relpaths() -> Set[str]:
    """L0 模块表允许索引的 design/server 相对路径（波次已宣告）。"""
    out: Set[str] = {
        "design/server/M-flow.md",
        "design/server/M-data-config.md",
        "design/server/M-settle.md",
        "design/server/code_tree.md",
        "design/server/README.md",
    }
    for u in PARALLEL_UNITS:
        out.update(u.get("outputs") or [])
    return out


def _chunk(items: List[Dict[str, Any]], n: int) -> List[List[Dict[str, Any]]]:
    if n <= 0:
        n = 1
    return [items[i : i + n] for i in range(0, len(items), n)]


def build_waves(max_parallel: int, serial: bool) -> List[Dict[str, Any]]:
    waves: List[Dict[str, Any]] = []

    waves.append(
        {
            "wave_id": "W0",
            "mode": "serial",
            "description": "地基：目录/scaffold + L0 + M-flow + M-data-config",
            "units": [
                {
                    "unit_id": "bootstrap-tools",
                    "kind": "tools",
                    "cmds": [
                        "py -3 .xflow/xc/tools/design-detail/tool-dd-ensure-design-dirs.py --module-dir <module-dir>",
                        "py -3 .xflow/xc/tools/design-detail/tool-dd-scaffold-l0-from-hld.py --module-dir <module-dir>",
                    ],
                },
                {
                    "unit_id": "L0",
                    "kind": "agent",
                    "outputs": ["design_server.md"],
                    "must_read": [
                        "hld.md",
                        "runtime/scaffold/l0_from_hld.md",
                        "spec_check_report.md",
                        "spec_index.md",
                    ],
                    "focus": (
                        "薄索引：范围/模块表/指针/纠偏/blocked；"
                        "禁止 HU-002～012 整表标①；①父类覆盖只写指针；"
                        "必须 Read hld.md 章节锚点（offset/limit），禁展开全表；"
                        "纠偏对照 spec_index 轴A（多响/单响）与轴B（续打/即终局），"
                        "禁止把通则卫生句 SetDuoXiang(false) 写成与 spec 相反的玩法默认；"
                        "模块表只索引波次已宣告的 M-* 且文件必须落盘；"
                        "禁止另造 M-step-huan-zhang/ding-que（换张/定缺 FN 落 M-flow）"
                    ),
                },
                {
                    "unit_id": "M-flow",
                    "kind": "agent",
                    "outputs": ["design/server/M-flow.md"],
                    "must_read": [
                        "hld.md",
                        "design_server.md",
                        "spec_flow.md",
                        "spec_play.md",
                        "runtime/scaffold/l0_from_hld.md",
                    ],
                    "domain_cards": _cards(
                        "fw-mah-step-types-short.md", "fw-mah-logic-short.md"
                    ),
                    "focus": (
                        "§0+Step全表+焊装+mermaid；必须 Read hld.md §5："
                        "EndGame当局尾包、发牌后换张、轴B续打/即终局；"
                        "SPEC 已声明的动作限制必须进对应 Step 分层（禁止 W0 标①吞掉）；"
                        "进 Action 的边必须 AddNexts 非空候选（禁 AddNext(src, action)）；"
                        "第一拍以 hld/delta 不得丢为准；"
                        "换张/定缺 FN 落本文件（波次无独立 M-step-huan-zhang/ding-que）"
                    ),
                },
                {
                    "unit_id": "M-data-config",
                    "kind": "agent",
                    "outputs": ["design/server/M-data-config.md"],
                    "must_read": [
                        "hld.md",
                        "design_server.md",
                        "spec_config.md",
                        "runtime/scaffold/l0_from_hld.md",
                    ],
                    "domain_cards": _cards("fw-mah-data-config-short.md"),
                    "focus": (
                        "Config/Data 全表；§0 先写；必须 Read hld.md §3.1；"
                        "JSON key 逐字复制冻结表/MsgGameConfig，禁止另起一名；"
                        "首款类名 CommonGame*，禁止玩法前缀 *ServerData 当③实装；"
                        "SetDuoXiang(false) 仅当 spec/hld 明确单响；"
                        "Data 用途对照 spec 一人一胡/续打，禁止写可多次胡除非 spec 血流；"
                        "无冻结 max_mult 不写 clamp"
                    ),
                },
            ],
        }
    )

    pack = 1 if serial else max(1, max_parallel)
    for i, group in enumerate(_chunk(PARALLEL_UNITS, pack)):
        wid = "W1" if len(_chunk(PARALLEL_UNITS, pack)) == 1 else "W1.%d" % (i + 1)
        waves.append(
            {
                "wave_id": wid,
                "mode": "serial" if serial else "parallel",
                "description": "零件模块并行（Context/Algorithm/Fan/Steps）",
                "max_parallel": len(group) if not serial else 1,
                "units": [{"kind": "agent", **u} for u in group],
            }
        )

    waves.append(
        {
            "wave_id": "W2",
            "mode": "serial" if serial else "parallel",
            "description": "结算 + 目录树",
            "max_parallel": 1 if serial else 2,
            "units": [
                {
                    "unit_id": "M-settle",
                    "kind": "agent",
                    "outputs": ["design/server/M-settle.md"],
                    "must_read": [
                        "hld.md",
                        "spec_settle.md",
                        "design/server/M-step-result.md",
                        "design/server/M-data-config.md",
                    ],
                    "domain_cards": _cards("fw-mah-inherit-priority-short.md"),
                    "focus": (
                        "CalcWinLost/FillMsgSettleEx + 数值例；Fill 落 GameContext；"
                        "spec_settle 已声明的退税/查花猪/查大叫/杠分/呼叫转移须在公式具名，禁止只埋进一句 CalcWinLost；"
                        "以 spec_settle/hld 已声明为准，未声明禁止脑补；② FN 5～15 行"
                    ),
                },
                {
                    "unit_id": "code_tree",
                    "kind": "agent",
                    "outputs": ["design/server/code_tree.md"],
                    "must_read": ["design_server.md", "design/server/M-flow.md"],
                    "focus": "相对 code_root 的预期 .h/.cpp 落点树",
                },
            ],
        }
    )

    waves.append(
        {
            "wave_id": "W3",
            "mode": "serial",
            "description": "收口：README 阅读顺序 + 闸门",
            "units": [
                {
                    "unit_id": "readme-gate",
                    "kind": "main_agent",
                    "outputs": ["design/server/README.md"],
                    "cmds": [
                        "py -3 .xflow/xc/tools/design-detail/tool-dd-check-design-md.py "
                        "--module-dir <module-dir> --lane server",
                    ],
                    "focus": "对齐 §0 阅读入口；只跑闸门，不改 M-flow / M-step-*；闸门非 0 不得 mark_phase，冲突回主 Agent 重跑 W0",
                }
            ],
        }
    )
    return waves


def _to_md(waves: List[Dict[str, Any]], module: str) -> str:
    lines = [
        f"# 详细设计并行波次（`{module}` · server）",
        "",
        "> 由 `tools/design-detail/tool-dd-plan-parallel-waves.py` 生成。",
        "> **同波**：各 unit 各派 1 个 Agent（`general`），只写本 unit `outputs`。",
        "> **波间**：严格串行；W0 未完成不得开 W1。",
        "",
    ]
    for w in waves:
        mode = w.get("mode", "serial")
        lines.append(f"## {w['wave_id']} · {mode}")
        lines.append("")
        lines.append(str(w.get("description") or ""))
        lines.append("")
        for u in w.get("units") or []:
            outs = ", ".join(u.get("outputs") or []) or "(tools)"
            lines.append(f"- `{u.get('unit_id')}` → `{outs}`")
            if u.get("focus"):
                lines.append(f"  - focus: {u['focus']}")
            cards = u.get("domain_cards") or []
            if cards:
                lines.append("  - domain_cards: " + ", ".join("`%s`" % c for c in cards))
        lines.append("")
    lines.append("## 编排提示")
    lines.append("")
    lines.append("1. 每个 agent unit：先写 `## 0. 人读摘要`，再清单/FN。")
    lines.append("2. 禁止改他模块文件（跨波亦然）；`M-flow` 只由 W0 写。冲突回主 Agent 仲裁，重跑 W0，禁止 W3 回写。")
    lines.append("3. 全波结束后跑 `check_design_md`（W3）。")
    lines.append("4. 禁止把 shared_rules 全文贴进子任务；只贴本 unit `domain_cards` 路径（≤2）+ `designer.md` 收尾硬卡。")
    lines.append("5. 再贴 plan `closing_card` 原文（profile 关键点；唯一允许全文贴的短卡）。")
    lines.append("6. ②/③ FN 每条 ≥5 行实现步骤，否则 W3 闸门 FAIL。")
    lines.append(
        "7. 单动作权限判定（碰/杠/吃限制）唯一落点是各自 M-step-pung/kong/chow"
        "（各自 *Step::Judge）；M-step-action 禁止开 JudgePung/JudgeKong/JudgeChow"
        "（RC-FN-STEP-MATCH 会在 W3 拦，但请生成前先避免）。"
    )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--max-parallel", type=int, default=8)
    ap.add_argument(
        "--serial",
        action="store_true",
        help="force 1 unit per wave (legacy slow path)",
    )
    args = ap.parse_args(argv)

    root = Path(args.module_dir)
    if not root.is_dir():
        print("[ERR] module-dir not found: %s" % root, flush=True)
        return 2
    if yaml is None:
        print("[ERR] PyYAML required", flush=True)
        return 2

    waves = build_waves(args.max_parallel, args.serial)
    out_dir = root / "runtime" / "design"
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": 1,
        "module": root.name,
        "lane": "server",
        "max_parallel": 1 if args.serial else args.max_parallel,
        "serial": bool(args.serial),
        "closing_card": CLOSING_CARD,
        "waves": waves,
    }
    yml = out_dir / "parallel_waves.yaml"
    md = out_dir / "parallel_waves.md"
    yml.write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    md.write_text(_to_md(waves, root.name), encoding="utf-8")
    n_units = sum(len(w.get("units") or []) for w in waves)
    print(
        "[OK] design parallel waves → %s (waves=%d units=%d max_parallel=%d%s)"
        % (
            yml.as_posix(),
            len(waves),
            n_units,
            payload["max_parallel"],
            " serial" if args.serial else "",
        ),
        flush=True,
    )
    print("[OK] %s" % md.as_posix(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

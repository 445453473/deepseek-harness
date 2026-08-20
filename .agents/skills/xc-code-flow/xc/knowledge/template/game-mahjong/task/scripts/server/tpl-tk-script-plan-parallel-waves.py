# -*- coding: utf-8 -*-

# @xc.asset id: tpl-tk-script-plan-parallel-waves
# @layer: tpl
# @stage: tk
# @profile: game-mahjong
# @purpose: tpl-tk-script-plan-parallel-waves
# @owners: template/game-mahjong

"""把 5-task server 填卡切成可多 Agent 并行的波次（按 design M-* 分片）。

麻将专属：`KNOWN_M_META`/`FALLBACK_SHARDS`/`BASE_SHARDS`（M-* 模块分片元数据）。

避免多 Agent 同写 `task_server.md`：并行阶段只写
  runtime/tasks/server/shards/<shard_id>.md
主 Agent 在收口波合并进 `task_server.md` 的 AGENT 区块。

输出：
  .xflow/xc/xtemp/<module>/runtime/tasks/server/parallel_waves.yaml
  .xflow/xc/xtemp/<module>/runtime/tasks/server/parallel_waves.md

波次：
  W0 serial  — scaffold_task_server（骨架）
  W1 parallel— 按 M-* / 阶段填 shard（发现 design/server/M-*.md 时按模块切）
  W2 serial  — 合并 shard → task_server.md + 焊装/收尾卡细化 + check_task_md

Usage:
  py -3 .xflow/xc/tools/task/tool-tk-plan-parallel-waves.py --module-dir … --lane server
  py -3 …/plan_parallel_waves.py --module-dir … --max-parallel 8
  py -3 …/plan_parallel_waves.py --module-dir … --serial

Exit: 0 ok; 2 bad args/dir.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

def _find_common(start: Path) -> Path:
    for p in [start, *start.parents]:
        for cand in (
            p / ".xflow" / "xc" / "tools" / "common",
            p / "tools" / "common",
        ):
            if (cand / "lane_lib.py").is_file():
                return cand
    raise FileNotFoundError("tools/common not found from %s" % start)


_COMMON = _find_common(Path(__file__).resolve())
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

from lane_lib import norm_lane, runtime_tasks_dir  # noqa: E402

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

# 相对 knowledge 根解析；禁止把短卡全文贴进 prompt
_CARD = "knowledge/frameworks/server/game-mahjong/base/mahs/"
CLOSING_CARD = _CARD + "fw-mah-tk-closing-short.md"


def _cards(*names: str) -> List[str]:
    if len(names) > 2:
        raise ValueError("domain_cards max 2, got %s" % (names,))
    return [_CARD + n for n in names]


def _domain_cards_for_stem(stem: str) -> List[str]:
    sl = (stem or "").lower()
    if "hu" in sl and "choose" not in sl:
        return _cards("fw-mah-algorithm-short.md", "fw-mah-step-types-short.md")
    if "kong" in sl:
        return _cards("fw-mah-step-types-short.md")
    if "settle" in sl or "result" in sl:
        return _cards("fw-mah-inherit-priority-short.md")
    if "algorithm" in sl:
        return _cards("fw-mah-algorithm-short.md", "fw-mah-fantype-short.md")
    if "fantype" in sl:
        return _cards("fw-mah-fantype-short.md")
    if "context" in sl:
        return _cards("fw-mah-context-short.md")
    if "data-config" in sl or "data_config" in sl:
        return _cards("fw-mah-data-config-short.md")
    if "flow" in sl:
        return _cards("fw-mah-logic-short.md", "fw-mah-step-types-short.md")
    if sl.startswith("m-step-") or "p0-e" in sl:
        return _cards("fw-mah-step-types-short.md")
    return _cards("fw-mah-inherit-priority-short.md")


# 无 design/server/M-* 时的阶段级退化分片
FALLBACK_SHARDS: List[Dict[str, Any]] = [
    {
        "unit_id": "fill-P0-b",
        "shard_id": "P0-b",
        "stage": "阶段 1：定义 / 数据 / 配置（P0-b）",
        "design_anchors": [
            "design/server/M-data-config.md",
            "runtime/scaffold/l0_from_hld.md",
        ],
        "focus": "填骨架 AGENT：define/Data/Config 零件卡；挂齐 M-data-config FN；P0/P1",
        "domain_cards": _cards("fw-mah-data-config-short.md"),
    },
    {
        "unit_id": "fill-P0-c",
        "shard_id": "P0-c",
        "stage": "阶段 2：Context（P0-c）",
        "design_anchors": ["design/server/M-context.md"],
        "focus": "按 M-context FN 填 Context 卡；depends→proto",
        "domain_cards": _cards("fw-mah-context-short.md"),
    },
    {
        "unit_id": "fill-P0-d",
        "shard_id": "P0-d",
        "stage": "阶段 3：Logic/Init/Algorithm/Fan（P0-d）",
        "design_anchors": [
            "design/server/M-algorithm.md",
            "design/server/M-fantype.md",
            "design/server/M-flow.md",
        ],
        "focus": "Algorithm/Fan/Logic/Init 零件卡；禁全挂 server；FN 全挂",
        "domain_cards": _cards("fw-mah-algorithm-short.md", "fw-mah-logic-short.md"),
    },
    {
        "unit_id": "fill-P0-e",
        "shard_id": "P0-e",
        "stage": "阶段 4：common Step（P0-e）",
        "design_anchors": [
            "design/server/M-flow.md",
            "design/server/M-step-*.md",
        ],
        "focus": "各 Step 卡；契约 depends: T020；Hu 卡完成标准须含 TestHu 发权（禁只写 CheckHu）；HuChoose①无空壳卡乱堆 FN",
        "domain_cards": _cards("fw-mah-step-types-short.md"),
    },
    {
        "unit_id": "fill-P0-settle",
        "shard_id": "P0-settle",
        "stage": "结算相关卡（可挂 P0-d/e 邻近）",
        "design_anchors": [
            "design/server/M-settle.md",
            "design/server/M-step-result.md",
        ],
        "focus": "CalcWinLost/FillMsgSettleEx/Result 卡；组包落 GameContext；以 design/spec_settle 已声明为准",
        "domain_cards": _cards("fw-mah-inherit-priority-short.md"),
    },
]

# 固定地基分片（始终有）；其余按 M-* 展开
BASE_SHARDS: List[Dict[str, Any]] = [
    {
        "unit_id": "fill-data-config",
        "shard_id": "M-data-config",
        "stage": "P0-b · Data/Config/define",
        "design_anchors": [
            "design/server/M-data-config.md",
            "runtime/scaffold/l0_from_hld.md",
        ],
        "focus": "define/Data/Config 零件；挂齐本 M 全部 FN；覆盖 CFG-*",
        "domain_cards": _cards("fw-mah-data-config-short.md"),
    },
    {
        "unit_id": "fill-context",
        "shard_id": "M-context",
        "stage": "P0-c · Context",
        "design_anchors": ["design/server/M-context.md"],
        "focus": "Context Send*/Fill*/Relink；depends→proto；FN 全挂",
        "domain_cards": _cards("fw-mah-context-short.md"),
    },
]

# M-* stem → 填卡元数据（未列出的 M-step-* 自动生成）
KNOWN_M_META: Dict[str, Dict[str, str]] = {
    "M-flow": {
        "stage": "P0-d · Logic/Init（M-flow）",
        "focus": "Logic/Init/LoadBox 零件卡；InitSuits/WallAll；挂齐本 M FN",
    },
    "M-algorithm": {
        "stage": "P0-d · Algorithm",
        "focus": "Algorithm 契约/实现；MakeFanFuncParams/TestFan；FN 全挂；完成标准≤5条≤180字",
    },
    "M-fantype": {
        "stage": "P0-d · FanType",
        "focus": "FanType 分组卡 + stub；禁一张胖卡；FN 全挂（含枚举/焊装锚点）",
    },
    "M-settle": {
        "stage": "P0-e/settle · 结算",
        "focus": "Settle/Result/FillMsgSettleEx；组包落 GameContext；以 design/spec_settle 已声明为准；FN 全挂",
    },
}

SKIP_M_STEMS = {
    "M-data-config",
    "M-context",
    # code_tree / README 不是任务分片
    "M-code-tree",
}


def _chunk(items: List[Dict[str, Any]], n: int) -> List[List[Dict[str, Any]]]:
    if n <= 0:
        n = 1
    return [items[i : i + n] for i in range(0, len(items), n)]


def _discover_m_files(module_dir: Path) -> List[str]:
    server = module_dir / "design" / "server"
    if not server.is_dir():
        return []
    stems: List[str] = []
    for p in sorted(server.glob("M-*.md")):
        stem = p.stem
        if stem in SKIP_M_STEMS:
            continue
        if stem.startswith("M-"):
            stems.append(stem)
    return stems


def _step_focus(stem: str) -> str:
    sl = stem.lower()
    if "hu" in sl and "choose" not in sl:
        return (
            "发权=TestHu 须进完成标准；落地=CheckHu；Judge* 禁改调 CheckHu；"
            "胡权限制以 design FN 为准；完成标准≤5条≤180字；本文件 FN 全挂；depends: T020"
        )
    if "kong" in sl:
        return (
            "杠三型；SPEC/design 已声明的杠限制须保留 ② Judge（禁止压成 ① 空卡）；"
            "未声明禁止写入完成标准；"
            "完成标准≤5条≤180字；本文件 FN 全挂；depends: T020"
        )
    return (
        "按 %s FN 填 Step 卡；契约 depends: T020；"
        "完成标准从 FN 压缩≤5条≤180字；禁止漏挂本文件 FN" % stem
        if stem.startswith("M-step-")
        else "按 %s FN 填零件卡；P0/P1 切分；禁止漏挂本文件 FN" % stem
    )


def build_server_shards(module_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """有 L1 M-* 时按模块切；否则退回阶段级 FALLBACK_SHARDS。"""
    stems = _discover_m_files(module_dir) if module_dir else []
    if not stems and not (module_dir and (module_dir / "design" / "server").is_dir()):
        return list(FALLBACK_SHARDS)
    # 有 design/server 目录但尚无 M-*：仍用 fallback
    if not stems:
        # 若连 data-config/context 文件都没有，fallback
        server = module_dir / "design" / "server" if module_dir else None
        if server and not any(server.glob("M-*.md")):
            return list(FALLBACK_SHARDS)

    shards: List[Dict[str, Any]] = list(BASE_SHARDS)
    # 保证 BASE 对应文件存在时才保留；缺失时仍保留（scaffold 阶段可读空）
    for stem in stems:
        meta = KNOWN_M_META.get(stem) or {}
        if stem.startswith("M-step-"):
            stage = meta.get("stage") or ("P0-e · %s" % stem)
            focus = meta.get("focus") or _step_focus(stem)
        else:
            stage = meta.get("stage") or ("零件 · %s" % stem)
            focus = meta.get("focus") or _step_focus(stem)
        # settle 与 step-result 可并存；result 并入 settle 焦点时仍单独分片以免冲突
        shards.append(
            {
                "unit_id": "fill-%s" % stem,
                "shard_id": stem,
                "stage": stage,
                "design_anchors": ["design/server/%s.md" % stem],
                "focus": focus,
                "domain_cards": _domain_cards_for_stem(stem),
            }
        )
    return shards


def build_server_waves(
    max_parallel: int,
    serial: bool,
    module_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    waves: List[Dict[str, Any]] = []
    waves.append(
        {
            "wave_id": "W0",
            "mode": "serial",
            "description": "骨架：scaffold_task_server → task_server.md",
            "units": [
                {
                    "unit_id": "scaffold",
                    "kind": "tools",
                    "cmds": [
                        "py -3 .xflow/xc/tools/task/tool-tk-scaffold-task-server.py "
                        "--module-dir <module-dir> --apply",
                    ],
                    "outputs": [
                        "task_server.md",
                        "runtime/scaffold/task_server.skeleton.md",
                    ],
                    "focus": "固定 P0-a…卡 + depends；禁止改 T000–T002/T010–T012/T020 方向",
                }
            ],
        }
    )

    shards = build_server_shards(module_dir)
    pack = 1 if serial else max(1, max_parallel)
    groups = _chunk(shards, pack)
    for i, group in enumerate(groups):
        wid = "W1" if len(groups) == 1 else "W1.%d" % (i + 1)
        units = []
        for s in group:
            shard_rel = "runtime/tasks/server/shards/%s.md" % s["shard_id"]
            units.append(
                {
                    "unit_id": s["unit_id"],
                    "kind": "agent",
                    "shard_id": s["shard_id"],
                    "stage": s["stage"],
                    "outputs": [shard_rel],
                    "must_read": [
                        "task_server.md",
                        *list(s.get("design_anchors") or []),
                    ],
                    "domain_cards": s.get("domain_cards")
                    or _domain_cards_for_stem(str(s.get("shard_id") or "")),
                    "focus": s["focus"],
                    "write_rules": [
                        "只写本 shard 文件，禁止直接改 task_server.md",
                        "输出可粘贴进骨架 AGENT/FILL 区块的任务卡正文",
                        "遵守 task/rules 弱模型约束（P0/P1、depends、验收预算）",
                        "本 shard design_anchors 内每个 FN-* 须挂到至少一张卡的设计锚点",
                    ],
                }
            )
        waves.append(
            {
                "wave_id": wid,
                "mode": "serial" if serial else "parallel",
                "description": "并行填 M-*/阶段分片（shards）",
                "max_parallel": len(units) if not serial else 1,
                "units": units,
            }
        )

    waves.append(
        {
            "wave_id": "W2",
            "mode": "serial",
            "description": "合并分片 + 焊装/收尾 + 闸门",
            "units": [
                {
                    "unit_id": "merge-and-gate",
                    "kind": "main_agent",
                    "inputs": ["runtime/tasks/server/shards/*.md", "task_server.md"],
                    "outputs": ["task_server.md"],
                    "cmds": [
                        "py -3 .xflow/xc/tools/task/tool-tk-merge-task-shards.py "
                        "--module-dir <module-dir> --ensure-markers",
                        "py -3 .xflow/xc/tools/task/tool-tk-check-task-md.py "
                        "--module-dir <module-dir> --lane server",
                    ],
                    "focus": (
                        "先 merge_task_shards 焊入 FILL 区块；"
                        "再人工补焊装 depends / 收尾；确认 design FN 全覆盖；"
                        "跑闸门；不得手改交差"
                    ),
                }
            ],
        }
    )
    return waves


def _to_md(waves: List[Dict[str, Any]], module: str, lane: str) -> str:
    lines = [
        f"# 任务拆解并行波次（`{module}` · {lane}）",
        "",
        "> 由 `tools/task/tool-tk-plan-parallel-waves.py` 生成。",
        "> **并行填卡只写 shards**；合并由 W2 主 Agent 完成，避免同文件冲突。",
        "> 有 `design/server/M-*.md` 时按模块分片；否则退回 P0-b…阶段分片。",
        "",
    ]
    for w in waves:
        lines.append(f"## {w['wave_id']} · {w.get('mode')}")
        lines.append("")
        lines.append(str(w.get("description") or ""))
        lines.append("")
        for u in w.get("units") or []:
            outs = ", ".join(u.get("outputs") or []) or "(tools)"
            lines.append(f"- `{u.get('unit_id')}` → `{outs}`")
            if u.get("stage"):
                lines.append(f"  - stage: {u['stage']}")
            if u.get("focus"):
                lines.append(f"  - focus: {u['focus']}")
            cards = u.get("domain_cards") or []
            if cards:
                lines.append("  - domain_cards: " + ", ".join("`%s`" % c for c in cards))
        lines.append("")
    lines.append("## 编排提示")
    lines.append("")
    lines.append("1. 每个 shard 派 `xc_tasker`；禁止把 rules/hld/design 全文贴进 prompt。")
    lines.append("2. 只贴本 shard `domain_cards` 路径（≤2）+ `tasker.md` 收尾硬卡。")
    lines.append("3. 再贴 plan `closing_card` 原文（profile 关键点；唯一允许全文贴的短卡）。")
    lines.append("4. 胡分片完成标准必须含 TestHu 发权。")
    lines.append("")
    if lane == "both":
        lines.append("## lane=both 额外")
        lines.append("")
        lines.append("- server 波次按本文件；client 清单可与 server **W1 并行**另派 1 Agent。")
        lines.append("- `integration.md` 仅在两端清单就绪后由主 Agent 串行写。")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--lane", default="server")
    ap.add_argument("--max-parallel", type=int, default=8)
    ap.add_argument("--serial", action="store_true")
    args = ap.parse_args(argv)

    root = Path(args.module_dir)
    if not root.is_dir():
        print("[ERR] module-dir not found: %s" % root, flush=True)
        return 2
    if yaml is None:
        print("[ERR] PyYAML required", flush=True)
        return 2

    try:
        lane = norm_lane(args.lane)
    except ValueError as e:
        print("[ERR] %s" % e, flush=True)
        return 2

    waves = build_server_waves(args.max_parallel, args.serial, module_dir=root)
    out_dir = runtime_tasks_dir(root, "server")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "shards").mkdir(parents=True, exist_ok=True)

    payload = {
        "version": 1,
        "module": root.name,
        "lane": lane,
        "plan_for": "server",
        "max_parallel": 1 if args.serial else args.max_parallel,
        "serial": bool(args.serial),
        "shard_dir": "runtime/tasks/server/shards",
        "shard_mode": "m-module" if _discover_m_files(root) else "stage-fallback",
        "closing_card": CLOSING_CARD,
        "waves": waves,
        "notes": [
            "parallel agents write only shard files",
            "W2 main agent merges into task_server.md",
            "each design FN-* in shard must be hung on a task card",
            "lane=both: client task_client.md may run parallel to server W1",
        ],
    }
    yml = out_dir / "parallel_waves.yaml"
    md = out_dir / "parallel_waves.md"
    yml.write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    md.write_text(_to_md(waves, root.name, lane), encoding="utf-8")
    n_units = sum(len(w.get("units") or []) for w in waves)
    print(
        "[OK] task parallel waves → %s (waves=%d units=%d max_parallel=%d mode=%s%s)"
        % (
            yml.as_posix(),
            len(waves),
            n_units,
            payload["max_parallel"],
            payload["shard_mode"],
            " serial" if args.serial else "",
        ),
        flush=True,
    )
    print("[OK] %s" % md.as_posix(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

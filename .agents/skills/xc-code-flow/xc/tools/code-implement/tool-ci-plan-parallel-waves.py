# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-plan-parallel-waves
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: tool-ci-plan-parallel-waves
# @owners: tools

"""按 阶段优先级 + depends + may_edit 路径冲突，把待写码任务切成可并行波次。

输出：
  .xflow/xc/xtemp/<module>/runtime/tasks/<lane>/parallel_waves.yaml
  .xflow/xc/xtemp/<module>/runtime/tasks/<lane>/parallel_waves.md

优先级（从高到低硬约束）：
  1. **接口/阶段层**：`## 阶段 N`（P0-a…）未完成的更低层任务会挡住高层
     （例外：低层卡 `depends` 显式依赖本卡时，允许本卡提前——如 stub 被 Init 引用）
  2. **调用 depends**：任务卡 `depends:` 未完成 → 不能进当前波
  3. **路径互斥**：同波 `may_edit` 相交 → 不能并行
  4. 默认每波最多 --max-parallel（默认 **8**）；--serial 强制每波 1 张。
默认允许「相邻阶段」同波打包（--strict-layers 可关）。

Usage:
  py -3 .xflow/xc/tools/code-implement/tool-ci-plan-parallel-waves.py \\
    --module-dir .xflow/xc/xtemp/<module> --lane server
  py -3 …/plan_parallel_waves.py --module-dir … --lane server --range T050-T056
  py -3 …/plan_parallel_waves.py --module-dir … --serial
  py -3 …/plan_parallel_waves.py --module-dir … --strict-layers

Exit: 0 ok; 2 missing task; 3 cycle / unscheduled.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

_COMMON = Path(__file__).resolve().parents[1] / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

from lane_lib import expand_lanes, norm_lane, resolve_task_file, runtime_tasks_dir  # noqa: E402
from task_id_lib import TASK_LINE_RE, norm_tid as _norm_tid, parse_range  # noqa: E402
from bootstrap import profile_scripts_dir, read_project_profile  # noqa: E402

STAGE_HEAD_RE = re.compile(r"^#{1,4}\s*阶段\s*(\d+)\b")

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


def _load_export_mod(profile: str | None = None):
    """按需借用 profile 侧 `tpl-ci-script-export-task-cards.py` 的 task.md 解析函数
    （`parse_task_md`/`_paths_from_goal`）；只在还没导出 Task Cards 时的兜底路径用到。
    """
    profile = profile or read_project_profile()
    if not profile:
        raise SystemExit(
            "[ERR] plan_parallel_waves: need --profile or change.yaml project_profile "
            "to locate tpl-ci-script-export-task-cards.py"
        )
    path = profile_scripts_dir(profile, "code-implement") / "tpl-ci-script-export-task-cards.py"
    if not path.is_file():
        raise SystemExit("[ERR] profile script missing: %s" % path.as_posix())
    spec = importlib.util.spec_from_file_location("tpl_export_task_cards", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _norm_path(p: str) -> str:
    return str(p or "").replace("\\", "/").strip().lstrip("./")


def _load_yaml(path: Path) -> dict:
    if yaml is None:
        raise RuntimeError("PyYAML required")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        return {}
    return data


def _tasks_from_cards(cards_dir: Path) -> List[dict]:
    items: List[dict] = []
    for path in sorted(cards_dir.glob("T*.yaml")):
        if path.name.startswith("parallel"):
            continue
        card = _load_yaml(path)
        tid = _norm_tid(str(card.get("task_id") or path.stem))
        status = str(card.get("status") or "todo").lower()
        items.append(
            {
                "task_id": tid,
                "status": "done" if status in ("done", "pass", "completed") else "todo",
                "depends": [_norm_tid(d) for d in (card.get("depends") or [])],
                "may_edit": [_norm_path(p) for p in (card.get("may_edit") or []) if p],
                "mode": str(card.get("mode") or "implement"),
                "dispatch_ready": bool(card.get("dispatch_ready", True)),
                "same_file_prev": card.get("same_file_prev"),
                "goal": str(card.get("goal") or ""),
            }
        )
    return items


def _tasks_from_md(task_md: Path, export_mod) -> List[dict]:
    text = task_md.read_text(encoding="utf-8", errors="replace")
    raw = export_mod.parse_task_md(text)
    items = []
    for it in raw:
        items.append(
            {
                "task_id": _norm_tid(it["task_id"]),
                "status": it.get("status") or "todo",
                "depends": [_norm_tid(d) for d in (it.get("depends") or [])],
                "may_edit": [
                    _norm_path(p)
                    for p in (
                        it.get("may_edit")
                        or export_mod._paths_from_goal(it.get("goal") or "")
                    )
                    if p
                ],
                "mode": "implement",
                "dispatch_ready": True,
                "same_file_prev": None,
                "goal": it.get("goal") or "",
            }
        )
    return items


def _path_keys(paths: Set[str]) -> Set[Tuple[str, str]]:
    """(parent, stem) — so foo.h / foo.cpp of same file conflict."""
    keys: Set[Tuple[str, str]] = set()
    for raw in paths:
        p = Path(_norm_path(raw))
        parent = str(p.parent).replace("\\", "/").lower()
        keys.add((parent, p.stem.lower()))
    return keys


def _path_conflict(a: dict, b: dict) -> bool:
    """True = must not share a wave.

    Rules (tightened for speed, still safe):
    - exact may_edit intersection → conflict
    - same dir + same stem (.h/.cpp twins) → conflict
    - same_file_prev chain → conflict
    - both empty may_edit → conflict (焊装/元卡互斥)
    - one empty + one scoped path → OK（空 path 不再拖死整波）
    - rewrite vs any intersecting twin/path → conflict
    """
    pa = {p for p in a.get("may_edit") or [] if p}
    pb = {p for p in b.get("may_edit") or [] if p}
    if a.get("same_file_prev") and _norm_tid(a["same_file_prev"]) == b["task_id"]:
        return True
    if b.get("same_file_prev") and _norm_tid(b["same_file_prev"]) == a["task_id"]:
        return True
    if not pa and not pb:
        return True
    if not pa or not pb:
        return False
    if pa & pb:
        return True
    if _path_keys(pa) & _path_keys(pb):
        return True
    return False


def _infer_layer(tid: str) -> int:
    """Fallback when ## 阶段 missing: align task-skill P0-a…g id bands."""
    m = re.match(r"^T(\d{3})", tid, re.I)
    if not m:
        return 99
    n = int(m.group(1))
    if n <= 2:
        return 0  # proto
    if n < 20:
        return 1  # define/data/config
    if n < 28:
        return 2  # context
    if n < 40:
        return 3  # logic/init/algorithm/fan
    if n < 50 or (60 <= n < 70):
        return 4  # step parts
    if n < 60:
        return 5  # server stubs
    if n < 79:
        return 6  # weld
    if n == 79:
        return 7  # cmake
    return 8  # smoke/尾


def _stage_map_from_md(task_md: Path) -> Dict[str, int]:
    if not task_md.is_file():
        return {}
    text = task_md.read_text(encoding="utf-8", errors="replace")
    stage = 0
    out: Dict[str, int] = {}
    for line in text.splitlines():
        sm = STAGE_HEAD_RE.match(line.strip())
        if sm:
            stage = int(sm.group(1))
            continue
        tm = TASK_LINE_RE.match(line)
        if tm:
            out[_norm_tid(tm.group("id"))] = stage
    return out


def _annotate_layers(items: List[dict], task_md: Optional[Path]) -> None:
    stage_map = _stage_map_from_md(task_md) if task_md else {}
    for it in items:
        tid = it["task_id"]
        if "layer" in it and it["layer"] is not None:
            continue
        if tid in stage_map:
            it["layer"] = stage_map[tid]
        else:
            it["layer"] = _infer_layer(tid)


def _blocked_by_layer(
    tid: str,
    remaining: Set[str],
    by_id: Dict[str, dict],
    *,
    strict_layers: bool,
) -> bool:
    """Higher stage waits for lower stages, unless pulled by depends.

    Non-strict (default): only blocked by layers more than 1 below (adjacent
    stages may become ready together → denser waves).
    """
    my = int(by_id[tid].get("layer") or 0)
    lower = [
        t
        for t in remaining
        if t != tid and int(by_id[t].get("layer") or 0) < my
    ]
    if not lower:
        return False
    for t in lower:
        deps = by_id[t].get("depends") or []
        if tid in deps:
            return False  # call-edge pulls this card early
    if not strict_layers:
        deep = [
            t
            for t in lower
            if int(by_id[t].get("layer") or 0) < my - 1
        ]
        if not deep:
            return False  # only adjacent lower remains → allow ready
        lower = deep
    return True


def plan_waves(
    items: List[dict],
    *,
    max_parallel: int = 8,
    include_done: bool = False,
    require_dispatch_ready: bool = False,
    strict_layers: bool = False,
) -> Tuple[List[List[str]], List[str]]:
    """Return (waves, errors). Each wave is a list of task_ids to run in parallel."""
    errors: List[str] = []
    by_id = {it["task_id"]: it for it in items}
    order = [it["task_id"] for it in items]

    remaining: Set[str] = set()
    for it in items:
        if it["status"] == "done" and not include_done:
            continue
        if require_dispatch_ready and not it.get("dispatch_ready", True):
            continue
        remaining.add(it["task_id"])

    done: Set[str] = {
        it["task_id"] for it in items if it["status"] == "done"
    } - remaining

    waves: List[List[str]] = []
    guard = 0
    while remaining:
        guard += 1
        if guard > len(items) + 5:
            errors.append("wave planning exceeded iteration guard (cycle?)")
            break

        ready: List[str] = []
        for tid in order:
            if tid not in remaining:
                continue
            deps = by_id[tid].get("depends") or []
            # deps outside plan set count as satisfied; deps still remaining block
            if any(d in remaining for d in deps):
                continue
            if _blocked_by_layer(
                tid, remaining, by_id, strict_layers=strict_layers
            ):
                continue
            ready.append(tid)

        if not ready:
            errors.append(
                "no ready tasks; remaining=%s (depends cycle or layer deadlock)"
                % ",".join(sorted(remaining)[:20])
            )
            break

        # Prefer packing lowest layer first, then fill with adjacent/higher ready
        min_ready_layer = min(int(by_id[t].get("layer") or 0) for t in ready)
        ready_primary = [
            t for t in ready if int(by_id[t].get("layer") or 0) == min_ready_layer
        ]
        ready_adj = [
            t
            for t in ready
            if int(by_id[t].get("layer") or 0) == min_ready_layer + 1
        ]
        ready_early = [
            t for t in ready if t not in ready_primary and t not in ready_adj
        ]
        pack_order = ready_primary + ready_adj + ready_early

        batch: List[str] = []
        for tid in pack_order:
            if len(batch) >= max_parallel:
                break
            cand = by_id[tid]
            if any(_path_conflict(cand, by_id[x]) for x in batch):
                continue
            batch.append(tid)

        if not batch:
            batch = [pack_order[0]]

        waves.append(batch)
        for tid in batch:
            remaining.discard(tid)
            done.add(tid)

    return waves, errors


def _render_md(
    waves: List[List[str]],
    by_id: Dict[str, dict],
    *,
    max_parallel: int,
    lane: str,
) -> str:
    lines = [
        f"# parallel waves (lane={lane}, max_parallel={max_parallel})",
        "",
        "> 由 `plan_parallel_waves.py` 生成。同波内可多 Agent 并行；波与波之间串行。",
        "> 优先级：阶段层（接口顺序）→ `depends`（调用边）→ `may_edit` 路径互斥。",
        "",
    ]
    for i, batch in enumerate(waves, 1):
        layers = sorted({int(by_id[t].get("layer") or 0) for t in batch})
        lines.append(
            f"## Wave {i}（并行 ×{len(batch)} · layer={layers}）"
        )
        lines.append("")
        lines.append("| task_id | layer | mode | may_edit | depends |")
        lines.append("| --- | --- | --- | --- | --- |")
        for tid in batch:
            it = by_id[tid]
            may = ", ".join(it.get("may_edit") or []) or "—"
            deps = ", ".join(it.get("depends") or []) or "—"
            lines.append(
                f"| {tid} | {it.get('layer', '?')} | {it.get('mode') or 'implement'} "
                f"| `{may}` | {deps} |"
            )
        lines.append("")
        lines.append(
            "派发：对本波每个 task_id 各派 1 个 `implementer`（并行），"
            "全部完成后再逐卡 `check_gates`，再进下一波。"
        )
        lines.append("")
    lines.append(f"合计：{sum(len(w) for w in waves)} 卡 / {len(waves)} 波")
    lines.append("")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Plan parallel implement waves")
    ap.add_argument("--module-dir", required=True)
    ap.add_argument(
        "--profile",
        default=None,
        help="仅在 --prefer-md 兜底解析 task.md 时用（定位 tpl-ci-script-export-task-cards.py）；"
        "默认取 change.yaml.project_profile",
    )
    ap.add_argument("--lane", default="server")
    ap.add_argument("--range", default=None, help="T001-T020 or T003,T012a")
    ap.add_argument("--max-parallel", type=int, default=8)
    ap.add_argument(
        "--serial",
        action="store_true",
        help="force max-parallel=1 (legacy sequential)",
    )
    ap.add_argument(
        "--strict-layers",
        action="store_true",
        help="old behavior: higher stage waits for ALL lower stages",
    )
    ap.add_argument(
        "--prefer-md",
        action="store_true",
        help="parse task_*.md even if yaml cards exist",
    )
    ap.add_argument(
        "--require-dispatch-ready",
        action="store_true",
        help="skip cards with dispatch_ready=false",
    )
    ap.add_argument(
        "--include-done",
        action="store_true",
        help="include already-done cards in the plan",
    )
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir)
    try:
        lane = norm_lane(args.lane)
    except ValueError as e:
        print("[ERR] %s" % e, flush=True)
        return 1
    if lane == "both":
        # plan each concrete lane
        rc = 0
        for ln in expand_lanes(lane):
            rc = max(rc, main([
                "--module-dir", str(module_dir),
                *(["--profile", args.profile] if args.profile else []),
                "--lane", ln,
                *(["--range", args.range] if args.range else []),
                "--max-parallel", str(1 if args.serial else args.max_parallel),
                *(["--prefer-md"] if args.prefer_md else []),
                *(["--require-dispatch-ready"] if args.require_dispatch_ready else []),
                *(["--include-done"] if args.include_done else []),
                *(["--strict-layers"] if args.strict_layers else []),
                *(["--serial"] if args.serial else []),
            ]))
        return rc
    if lane not in ("server", "client"):
        print("[ERR] lane must be server|client|both", flush=True)
        return 1

    max_parallel = 1 if args.serial else max(1, int(args.max_parallel))
    cards_dir = runtime_tasks_dir(module_dir, lane)
    items: List[dict] = []
    source = ""
    if not args.prefer_md and cards_dir.is_dir() and list(cards_dir.glob("T*.yaml")):
        items = _tasks_from_cards(cards_dir)
        source = cards_dir.as_posix()
    else:
        task_md = resolve_task_file(module_dir, lane)
        if not task_md.is_file():
            print("[ERR] missing task file: %s" % task_md.as_posix(), flush=True)
            return 2
        export_mod = _load_export_mod(args.profile)
        items = _tasks_from_md(task_md, export_mod)
        source = task_md.as_posix()

    allow = parse_range(args.range) if args.range else None
    if allow is not None:
        allow_n = {_norm_tid(x) for x in allow}
        items = [it for it in items if it["task_id"] in allow_n]

    if not items:
        print("[ERR] no tasks to plan", flush=True)
        return 2

    task_md = resolve_task_file(module_dir, lane)
    _annotate_layers(items, task_md if task_md.is_file() else None)
    by_id = {it["task_id"]: it for it in items}
    waves, errors = plan_waves(
        items,
        max_parallel=max_parallel,
        include_done=args.include_done,
        require_dispatch_ready=args.require_dispatch_ready,
        strict_layers=bool(args.strict_layers),
    )

    out_dir = cards_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    payload: Dict[str, Any] = {
        "lane": lane,
        "source": source,
        "max_parallel": max_parallel,
        "strict_layers": bool(args.strict_layers),
        "priority": ["stage_layer_soft", "depends", "may_edit_path_twins"],
        "wave_count": len(waves),
        "task_count": sum(len(w) for w in waves),
        "waves": [
            {
                "wave": i,
                "parallel": batch,
                "size": len(batch),
                "layers": sorted(
                    {int(by_id[t].get("layer") or 0) for t in batch}
                ),
            }
            for i, batch in enumerate(waves, 1)
        ],
        "errors": errors,
    }
    yml = out_dir / "parallel_waves.yaml"
    md = out_dir / "parallel_waves.md"
    if yaml is None:
        print("[ERR] PyYAML required to write parallel_waves.yaml", flush=True)
        return 1
    yml.write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    md.write_text(_render_md(waves, by_id, max_parallel=max_parallel, lane=lane), encoding="utf-8")

    print(
        "[OK] waves=%d tasks=%d max_parallel=%d → %s"
        % (len(waves), payload["task_count"], max_parallel, yml.as_posix()),
        flush=True,
    )
    # preview first few waves
    for w in payload["waves"][:8]:
        print(
            "  wave %d (×%d): %s" % (w["wave"], w["size"], ", ".join(w["parallel"])),
            flush=True,
        )
    if len(payload["waves"]) > 8:
        print("  … %d more waves" % (len(payload["waves"]) - 8), flush=True)
    if errors:
        for e in errors:
            print("[FAIL] %s" % e, flush=True)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

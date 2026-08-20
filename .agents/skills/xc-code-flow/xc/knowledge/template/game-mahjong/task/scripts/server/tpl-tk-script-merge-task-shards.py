# -*- coding: utf-8 -*-

# @xc.asset id: tpl-tk-script-merge-task-shards
# @layer: tpl
# @stage: tk
# @profile: game-mahjong
# @purpose: tpl-tk-script-merge-task-shards
# @owners: template/game-mahjong

"""把 runtime/tasks/server/shards/*.md 焊入 task_server.md 的 FILL 区块。

麻将专属：`SHARD_TO_SLOT`（M-* shard → FILL slot 映射）+ `DEFAULT_MARKERS`（阶段标题锚点）。

约定：
  - 骨架含 `<!-- BEGIN FILL:<slot> -->` … `<!-- END FILL:<slot> -->`
  - 每个 shard 文件名 stem = shard_id（如 M-context.md / P0-d.md）
  - shard 正文为可粘贴的任务卡（`- [ ] Tnnn …`）
  - 同 ID：shard 覆盖骨架原卡；新 ID：写入映射的 FILL slot
  - FILL:P0-e 若已有真实 Step 卡，自动去掉占位 T040

Usage:
  py -3 merge_task_shards.py --module-dir .xflow/xc/xtemp/<module>
  py -3 merge_task_shards.py --module-dir … --dry-run
  py -3 merge_task_shards.py --module-dir … --check
  py -3 merge_task_shards.py --module-dir … --ensure-markers

Exit: 0 ok; 2 bad args/missing; 3 check failed.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

def _find_common(start: Path) -> Path:
    for p in [start, *start.parents]:
        cand = p / "tools" / "common"
        if (cand / "bootstrap.py").is_file():
            return cand
    raise FileNotFoundError("tools/common not found from %s" % start)


_COMMON = _find_common(Path(__file__).resolve())
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import repo_root as _repo_root, xflow_xc  # noqa: E402
from lane_lib import runtime_tasks_dir  # noqa: E402
from task_id_lib import TASK_LINE_RE, norm_tid  # noqa: E402

_REPO = _repo_root()
_CHECK_TASK_MD_LAUNCHER = xflow_xc() / "tools" / "task" / "tool-tk-check-task-md.py"

BEGIN_RE = re.compile(r"<!--\s*BEGIN FILL:([A-Za-z0-9_.-]+)\s*-->")
END_RE = re.compile(r"<!--\s*END FILL:([A-Za-z0-9_.-]+)\s*-->")
HEADING_RE = re.compile(r"^##\s+")
PLACEHOLDER_T040_RE = re.compile(
    r"T040\b.*(?:占位|Box\*\s*Step|com_game/`\s*$)", re.I
)

# shard_id → FILL slot
SHARD_TO_SLOT: Dict[str, str] = {
    "M-data-config": "M-data-config",
    "P0-b": "M-data-config",
    "M-context": "M-context",
    "P0-c": "M-context",
    "M-algorithm": "P0-d",
    "M-fantype": "P0-d",
    "M-flow": "P0-d",
    "P0-d": "P0-d",
    "M-settle": "M-settle",
    "P0-settle": "M-settle",
    "M-step-result": "M-settle",
    "P0-e": "P0-e",
    "stub-extra": "stub-extra",
    "weld": "weld",
    "P0-f": "weld",
}

DEFAULT_MARKERS: List[Tuple[str, str, str]] = [
    # (slot, after_heading_contains, hint_comment)
    ("M-data-config", "阶段 1", "shard: M-data-config / P0-b"),
    ("M-context", "阶段 2", "shard: M-context / P0-c"),
    ("P0-d", "阶段 3", "shards: M-flow / M-algorithm / M-fantype"),
    ("P0-e", "阶段 4", "shards: M-step-* / P0-e"),
    ("M-settle", "阶段 4", "shards: M-settle / M-step-result"),
    ("stub-extra", "阶段 5", "玩法独有覆写 T057…"),
    ("weld", "阶段 6", "焊装卡细化"),
]


def _slot_for_shard(shard_id: str) -> str:
    if shard_id in SHARD_TO_SLOT:
        return SHARD_TO_SLOT[shard_id]
    if shard_id.startswith("M-step-"):
        return "P0-e"
    if shard_id.startswith("M-"):
        return "P0-d"
    return "P0-d"


def _parse_task_cards(text: str) -> List[Tuple[str, str]]:
    """Return [(tid, card_text_with_trailing_newline), ...] in order."""
    lines = text.splitlines(keepends=True)
    cards: List[Tuple[str, str]] = []
    i = 0
    while i < len(lines):
        m = TASK_LINE_RE.match(lines[i].rstrip("\n"))
        if not m:
            i += 1
            continue
        tid = norm_tid(m.group("id"))
        buf = [lines[i]]
        i += 1
        while i < len(lines):
            nxt = lines[i]
            if TASK_LINE_RE.match(nxt.rstrip("\n")):
                break
            if HEADING_RE.match(nxt) or BEGIN_RE.search(nxt) or END_RE.search(nxt):
                break
            if nxt.strip() == "---" and i + 1 < len(lines) and HEADING_RE.match(lines[i + 1]):
                break
            buf.append(nxt)
            i += 1
        # trim trailing blank lines inside card, keep one newline at end
        body = "".join(buf).rstrip() + "\n"
        cards.append((tid, body))
    return cards


def _strip_html_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def _extract_fill_regions(text: str) -> Dict[str, str]:
    """slot -> inner content (between BEGIN/END, exclusive)."""
    out: Dict[str, str] = {}
    for m in BEGIN_RE.finditer(text):
        slot = m.group(1)
        end_m = END_RE.search(text, m.end())
        if not end_m or end_m.group(1) != slot:
            continue
        out[slot] = text[m.end() : end_m.start()]
    return out


def _replace_fill(text: str, slot: str, inner: str) -> str:
    begin = re.compile(
        r"<!--\s*BEGIN FILL:%s\s*-->" % re.escape(slot)
    )
    end = re.compile(r"<!--\s*END FILL:%s\s*-->" % re.escape(slot))
    bm = begin.search(text)
    if not bm:
        return text
    em = end.search(text, bm.end())
    if not em:
        return text
    body = inner
    if body and not body.startswith("\n"):
        body = "\n" + body
    if body and not body.endswith("\n"):
        body = body + "\n"
    return text[: bm.end()] + body + text[em.start() :]


def _has_fill(text: str, slot: str) -> bool:
    return bool(
        re.search(r"<!--\s*BEGIN FILL:%s\s*-->" % re.escape(slot), text)
    )


def ensure_markers(text: str) -> Tuple[str, List[str]]:
    """若缺 FILL 锚点，在对应阶段末插入空壳（不破坏已有正文）。"""
    notes: List[str] = []
    out = text
    for slot, heading_key, hint in DEFAULT_MARKERS:
        if _has_fill(out, slot):
            continue
        # insert before next ## after the matching heading
        hm = re.search(
            r"(^##\s*[^\n]*%s[^\n]*\n)" % re.escape(heading_key),
            out,
            re.M,
        )
        if not hm:
            notes.append("skip ensure %s: heading `%s` not found" % (slot, heading_key))
            continue
        # find next ## after this heading
        rest_start = hm.end()
        nm = re.search(r"^##\s+", out[rest_start:], re.M)
        insert_at = rest_start + (nm.start() if nm else len(out[rest_start:]))
        # for M-settle prefer just before stage 5 if after stage 4
        block = (
            "\n<!-- BEGIN FILL:%s -->\n"
            "<!-- %s -->\n"
            "<!-- END FILL:%s -->\n"
            % (slot, hint, slot)
        )
        out = out[:insert_at] + block + out[insert_at:]
        notes.append("inserted FILL:%s" % slot)
    return out, notes


def _is_placeholder_t040(tid: str, body: str) -> bool:
    if tid != "T040":
        return False
    first = body.splitlines()[0] if body else ""
    return bool(
        PLACEHOLDER_T040_RE.search(first)
        or re.search(r"占位|Box\*\s*Step", first)
        or re.search(r"com_game/`\s*$", first)
    )


def _filter_placeholder_t040(cards: List[Tuple[str, str]]) -> List[Tuple[str, str]]:
    """只去掉骨架占位 T040；真实 Take/Step 契约 T040 保留。"""
    return [(tid, body) for tid, body in cards if not _is_placeholder_t040(tid, body)]


def _render_slot_cards(
    skeleton_inner: str,
    shard_cards: List[Tuple[str, str]],
    *,
    drop_t040: bool,
) -> str:
    skel_cards = _parse_task_cards(_strip_html_comments(skeleton_inner))
    # keep leading HTML comment hints from skeleton
    hints = []
    for line in skeleton_inner.splitlines(keepends=True):
        if "<!--" in line and "BEGIN" not in line and "END" not in line:
            if TASK_LINE_RE.match(line.strip()):
                break
            hints.append(line if line.endswith("\n") else line + "\n")
        elif line.strip() == "":
            if hints:
                hints.append(line if line.endswith("\n") else line + "\n")
        elif TASK_LINE_RE.match(line.rstrip("\n")):
            break
        elif line.strip().startswith("<!--"):
            hints.append(line if line.endswith("\n") else line + "\n")

    by_id: Dict[str, str] = {tid: body for tid, body in skel_cards}
    order: List[str] = [tid for tid, _ in skel_cards]
    for tid, body in shard_cards:
        if tid in by_id:
            by_id[tid] = body
        else:
            by_id[tid] = body
            order.append(tid)

    merged = [(tid, by_id[tid]) for tid in order if tid in by_id]
    if drop_t040:
        merged = _filter_placeholder_t040(merged)

    parts: List[str] = []
    if hints:
        # de-dupe trailing blanks
        h = "".join(hints).rstrip() + "\n"
        parts.append(h)
    for _, body in merged:
        parts.append(body if body.endswith("\n") else body + "\n")
        parts.append("\n")
    return "".join(parts).rstrip() + ("\n" if parts else "")


def _rewrite_stats(text: str) -> str:
    cards = _parse_task_cards(text)
    p0 = p1 = p2 = 0
    for tid, body in cards:
        first = body.splitlines()[0] if body else ""
        m2 = re.match(
            r"^\s*-\s*\[[ xX]\]\s*%s\s+(P[012])\b" % re.escape(tid),
            first,
            re.I,
        )
        pri = (m2.group(1).upper() if m2 else "P0")
        if pri == "P1":
            p1 += 1
        elif pri == "P2":
            p2 += 1
        else:
            p0 += 1
    total = p0 + p1 + p2
    table = (
        "## 统计\n\n"
        "| 优先级 | 数量 |\n"
        "| --- | --- |\n"
        "| P0 | %d |\n"
        "| P1 | %d |\n"
        "| P2 | %d |\n"
        "| **合计** | **%d** |\n"
    ) % (p0, p1, p2, total)

    # 删光所有旧「## 统计」段，再插到「## 自检」前（避免 CRLF / 重复段）
    cleaned = re.sub(
        r"^##\s*统计\s*$(?:\n|\r\n).*?(?=^##\s|\Z)",
        "",
        text,
        flags=re.M | re.S,
    )
    m = re.search(r"^##\s*自检\s*$", cleaned, re.M)
    if m:
        return cleaned[: m.start()] + table + "\n" + cleaned[m.start() :]
    return cleaned.rstrip() + "\n\n" + table + "\n"


def load_shards(shard_dir: Path) -> Dict[str, List[Tuple[str, str]]]:
    """slot -> list of (tid, body) from all shards mapping to that slot (order by filename)."""
    by_slot: Dict[str, List[Tuple[str, str]]] = {}
    if not shard_dir.is_dir():
        return by_slot
    for path in sorted(shard_dir.glob("*.md")):
        shard_id = path.stem
        slot = _slot_for_shard(shard_id)
        text = path.read_text(encoding="utf-8", errors="replace")
        cards = _parse_task_cards(text)
        if not cards:
            print("[warn] empty shard (no task lines): %s" % path, flush=True)
            continue
        by_slot.setdefault(slot, []).extend(cards)
        print(
            "[shard] %s → FILL:%s (%d cards)" % (path.name, slot, len(cards)),
            flush=True,
        )
    return by_slot


def merge(task_text: str, by_slot: Dict[str, List[Tuple[str, str]]]) -> str:
    regions = _extract_fill_regions(task_text)
    out = task_text
    # Also allow same-ID replace outside fill for cards appearing in shards
    global_override: Dict[str, str] = {}
    for cards in by_slot.values():
        for tid, body in cards:
            global_override[tid] = body

    for slot, shard_cards in by_slot.items():
        if not _has_fill(out, slot):
            print(
                "[warn] missing FILL:%s — cards (%d) not merged; run --ensure-markers"
                % (slot, len(shard_cards)),
                flush=True,
            )
            continue
        inner = regions.get(slot, "")
        drop = slot in ("P0-e", "M-settle")
        rendered = _render_slot_cards(inner, shard_cards, drop_t040=drop)
        out = _replace_fill(out, slot, rendered)
        regions = _extract_fill_regions(out)

    # Replace same-ID cards that sit outside FILL regions (e.g. T012 refined in shard)
    if global_override:
        out = _replace_outside_fill_cards(out, global_override)

    out = _rewrite_stats(out)
    return out


def _replace_outside_fill_cards(text: str, overrides: Dict[str, str]) -> str:
    """Replace task cards whose ID is in overrides but currently outside any FILL."""
    spans: List[Tuple[int, int]] = []
    for m in BEGIN_RE.finditer(text):
        em = END_RE.search(text, m.end())
        if em and em.group(1) == m.group(1):
            spans.append((m.start(), em.end()))

    def in_fill(pos: int) -> bool:
        return any(a <= pos < b for a, b in spans)

    parts: List[str] = []
    last = 0
    for m in re.finditer(
        r"(?m)^-\s*\[[ xX]\]\s*(%s)\b.*$" % r"[TI]\d+[a-zA-Z]?",
        text,
    ):
        tid = norm_tid(m.group(1))
        if tid not in overrides or in_fill(m.start()):
            continue
        end = m.end()
        rest = text[end:]
        consumed = 0
        for line in rest.splitlines(keepends=True):
            if TASK_LINE_RE.match(line.rstrip("\n")):
                break
            if HEADING_RE.match(line) or BEGIN_RE.search(line) or END_RE.search(line):
                break
            if line.strip() == "---":
                break
            consumed += len(line)
        card_end = end + consumed
        parts.append(text[last : m.start()])
        body = overrides[tid]
        parts.append(body if body.endswith("\n") else body + "\n")
        last = card_end
    parts.append(text[last:])
    return "".join(parts)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Merge task shards into task_server.md")
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--lane", default="server")
    ap.add_argument(
        "--task-file",
        default="",
        help="override task md path (default task_server.md)",
    )
    ap.add_argument(
        "--shard-dir",
        default="",
        help="override shards dir (default runtime/tasks/server/shards)",
    )
    ap.add_argument(
        "--ensure-markers",
        action="store_true",
        help="insert missing BEGIN/END FILL markers before merge",
    )
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--check",
        action="store_true",
        help="run check_task_md.py --lane server after merge",
    )
    args = ap.parse_args(argv)

    root = Path(args.module_dir)
    if not root.is_dir():
        print("[ERR] module-dir not found: %s" % root, flush=True)
        return 2

    task_path = Path(args.task_file) if args.task_file else root / "task_server.md"
    if not task_path.is_file():
        print("[ERR] missing %s (run scaffold --apply first)" % task_path, flush=True)
        return 2

    shard_dir = (
        Path(args.shard_dir)
        if args.shard_dir
        else runtime_tasks_dir(root, "server") / "shards"
    )

    text = task_path.read_text(encoding="utf-8")
    if args.ensure_markers:
        text, notes = ensure_markers(text)
        for n in notes:
            print("[ensure] %s" % n, flush=True)

    by_slot = load_shards(shard_dir)
    if not by_slot:
        print("[ERR] no shard cards under %s" % shard_dir, flush=True)
        return 2

    merged = merge(text, by_slot)
    n_cards = len(_parse_task_cards(merged))
    print(
        "[OK] merge → %s (tasks=%d slots=%d)%s"
        % (
            task_path.as_posix(),
            n_cards,
            len(by_slot),
            " dry-run" if args.dry_run else "",
        ),
        flush=True,
    )

    if not args.dry_run:
        task_path.write_text(merged, encoding="utf-8")

    if args.check:
        check = _CHECK_TASK_MD_LAUNCHER
        cmd = [
            "py",
            "-3",
            str(check),
            "--module-dir",
            str(root),
            "--lane",
            "server",
        ]
        print("[check] " + " ".join(cmd), flush=True)
        # check against written file; for dry-run write temp
        if args.dry_run:
            tmp = root / "runtime" / "tasks" / "server" / "_merge_dryrun_task_server.md"
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(merged, encoding="utf-8")
            cmd.extend(["--task-file", str(tmp)])
        rc = subprocess.call(cmd)
        return 0 if rc == 0 else 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

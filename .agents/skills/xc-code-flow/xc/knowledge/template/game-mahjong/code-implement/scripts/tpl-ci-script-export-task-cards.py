# @xc.asset id: tpl-ci-script-export-task-cards
# @layer: tpl
# @stage: ci
# @profile: game-mahjong
# @purpose: tpl-ci-script-export-task-cards
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""从 task.md 导出 / 补齐 Task Cards 到 .xflow/xc/xtemp/<module>/runtime/tasks/（麻将专属实现）。

由通用 launcher 调用：
  py -3 .xflow/xc/tools/code-implement/tool-ci-export-task-cards.py --module-dir … [--profile game-mahjong]

麻将专属之处（治理约束见 AGENTS.md §3.8，本文件属于专用层，允许存在）：
  - `_BP_ANCHOR_RE`：麻将 API 锚点（`IsFanType*`/`MakeFanFuncParams`/`AddFanType` 等）
  - `_blueprint_for`：蓝本系列固定取 `game_gzmj`（既有系列蓝本约定）
  - `default_card` 的 `forbidden` 默认清单：`mah_frame` / `game_gzmj` / `game_scmj` 只读
  - `_resolve_code_root` 的兜底路径：`xcodeDev/game-mahjong/server/Logic/mahjong_server`
  - `_write_ctx_md` 里写进 ctx.md 的继承/系列只读提示文案

增强（根因修复）：
  - 解析主行反引号路径 → 填充 may_edit（不强行捆绑 .h/.cpp 双胞胎）
  - 解析「完成标准」→ acceptance[]（按；/;/。拆分，最多 8 条）
  - 解析「覆盖」→ spec_refs
  - 按 template/.../code-implement/pack/server/domain_cards_map.yaml 分配 domain_cards（仍 ≤2）
  - 短卡正文：frameworks/.../base/mahs/
  - 空 may_edit/acceptance 的新建卡会尽量填满；已有卡仅在对应字段为空时回填
  - 写出 runtime/tasks/<id>.ctx.md；蓝本只写 <id>.bp.md 摘录（禁止整文件进 must_read）
  - 胖卡机器拒派：acceptance>5 / may_edit>2 / goal 过长 / 多 IsFanType
  - 弱模型 budget：max_files_read=4，max_tokens_hint=6000
  - --rewrite：强制 status=todo、mode=rewrite（按任务重生成非标代码）
"""
from __future__ import annotations

import argparse
import re
import sys
from functools import lru_cache
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

def _find_common(start: Path) -> Path:
    for p in [start, *start.parents]:
        cand = p / "tools" / "common"
        if (cand / "bootstrap.py").is_file():
            return cand
    raise FileNotFoundError("tools/common not found from %s" % start)


_COMMON = _find_common(Path(__file__).resolve())
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import repo_root as _repo_root, resolve_layout_path, xflow_xc  # noqa: E402
from task_id_lib import (  # noqa: E402
    TASK_LINE_RE,
    norm_tid as _norm_tid,
    parse_range,
    split_depends,
)
from knowledge_paths import domain_cards_map_path, task_card_template_path  # noqa: E402

_REPO = _repo_root()

PATH_RE = re.compile(r"`([^`]+)`")
FIELD_RE = re.compile(
    r"^\s*(depends|完成标准|覆盖|约束|切面|设计锚点)\s*[:：]\s*(.+?)\s*$"
)
FN_ID_RE = re.compile(r"\b(FN-[A-Za-z0-9_-]+)\b")
FN_BLOCK_HEAD_RE = re.compile(
    r"^(#{2,4})\s*(FN-[A-Za-z0-9_-]+)\b[^\n]*$",
    re.M,
)
_GAME_SERIES_RE = re.compile(r"(?:^|/)game_([a-z0-9]+)/")

_DOMAIN_MAP_PATH = domain_cards_map_path()

# 弱模型胖卡阈值（超限 → dispatch_ready=false，强制上游 split）
MAX_ACCEPTANCE = 5
MAX_MAY_EDIT = 2
MAX_GOAL_CHARS = 160
MAX_ISFANTYPE_IN_GOAL = 3
MAX_MUST_READ = 4
MAX_BP_EXCERPT_LINES = 36
MAX_CTX_CHARS = 4500

_BP_ANCHOR_RE = re.compile(
    r"\b("
    r"class\s+\w+|struct\s+\w+|"
    r"MakeFanFuncParams|NewFanFuncParams|TestFan|SetBasicFanIds|SetAddonFanIds|"
    r"SortFansByMult|Send\w+|FillMsg\w+|IsFanType\w+|AutoProperty|AutoPropertyBySeat|"
    r"OnGameStart|HandleMessage|AddFanType|AddFan\b|CreateStep|InitStep|ResetRound"
    r")\b"
)


def _load_yaml(path: Path):
    if yaml is None:
        raise SystemExit("⛔ 需要 PyYAML：pip install pyyaml")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _dump_yaml(path: Path, data: dict) -> None:
    if yaml is None:
        raise SystemExit("⛔ 需要 PyYAML：pip install pyyaml")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


def _split_acceptance(text: str) -> list[str]:
    parts = re.split(r"[；;。]\s*", text.strip())
    out = []
    for p in parts:
        p = p.strip().strip("、,").strip()
        if not p:
            continue
        out.append(p)
        if len(out) >= MAX_ACCEPTANCE:
            break
    return out


def _paths_from_goal(goal: str) -> list[str]:
    """主行反引号路径 → may_edit。

    弱模型细拆：主行写哪个文件就只改哪个；不再自动把 .h/.cpp 双胞胎塞进 may_edit
    （邻接 .h 由 must_read / ctx 提供只读对照）。
    若主行显式列出两个路径，则两者都进 may_edit。
    """
    paths = []
    for raw in PATH_RE.findall(goal or ""):
        p = raw.replace("\\", "/").strip().lstrip("./")
        if not p or p in paths:
            continue
        paths.append(p)
    return paths


@lru_cache(maxsize=4)
def _load_domain_cards_map() -> dict:
    if not _DOMAIN_MAP_PATH.is_file() or yaml is None:
        return {}
    try:
        return yaml.safe_load(_DOMAIN_MAP_PATH.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _domain_cards_for(goal: str, profile: str) -> list[str]:
    """从 profile 的 domain_cards_map.yaml 分配短卡；默认全局上限，规则可用 max_cards 覆盖。

    不对 profile 名字做字面判断——`domain_cards_map_path()` 已按当前 profile 解析路径；
    若该 profile 未提供 domain_cards_map.yaml，`_load_domain_cards_map()` 返回空 dict，
    本函数自然退化为空短卡列表，无需在此写死某个 profile 名称。
    """
    cfg = _load_domain_cards_map()
    if not cfg:
        return []
    global_max = int(cfg.get("max_cards") or 2)
    default = list(
        cfg.get("default") or ["inherit-priority-short", "frame-readonly-short"]
    )[:global_max]
    goal_s = goal or ""
    g = goal_s.lower()
    for rule in cfg.get("rules") or []:
        exclude = rule.get("exclude_lower") or []
        if exclude and any(x in g for x in exclude):
            continue
        hit = False
        for k in rule.get("match") or []:
            if k and k in goal_s:
                hit = True
                break
        if not hit:
            for k in rule.get("match_lower") or []:
                if k and k in g:
                    hit = True
                    break
        if hit:
            rule_max = int(rule.get("max_cards") or global_max)
            cards = list(rule.get("cards") or [])[:rule_max]
            return cards or default
    return default


def parse_task_md(text: str) -> list[dict]:
    """解析 task.md：主行 + 后续缩进字段。"""
    items: list[dict] = []
    cur: dict | None = None

    def flush():
        nonlocal cur
        if cur:
            items.append(cur)
            cur = None

    for line in text.splitlines():
        m = TASK_LINE_RE.match(line)
        if m:
            flush()
            goal = m.group("goal").strip()
            cur = {
                "task_id": _norm_tid(m.group("id")),
                "goal": goal,
                "status": "done" if m.group("done").lower() == "x" else "todo",
                "depends": [],
                "acceptance": _split_acceptance("") ,  # placeholder
                "spec_refs": [],
                "design_anchors": [],
                "may_edit": _paths_from_goal(goal),
                "_std_raw": "",
            }
            cur["acceptance"] = []
            continue
        if cur is None:
            continue
        fm = FIELD_RE.match(line)
        if not fm:
            # 非字段缩进行忽略
            continue
        key, val = fm.group(1), fm.group(2).strip()
        if key == "depends":
            cur["depends"] = split_depends(val)
        elif key == "完成标准":
            cur["acceptance"] = _split_acceptance(val)
            cur["_std_raw"] = val
        elif key == "覆盖":
            # 拆 SPEC 编号
            refs = re.findall(r"[A-Z]+-\d+(?:~\d+)?", val)
            if not refs:
                refs = [val] if val else []
            cur["spec_refs"] = refs
        elif key == "设计锚点":
            cur["design_anchors"] = FN_ID_RE.findall(val)
        # 约束/切面暂挂 goal 旁注，不进卡片必填

    flush()
    for it in items:
        it.pop("_std_raw", None)
    return items


def _module_dir_from_tasks_out(out_dir: Path) -> Path | None:
    """runtime/tasks[/server] → module dir."""
    p = out_dir.resolve()
    # …/<module>/runtime/tasks/server or …/<module>/runtime/tasks
    for _ in range(4):
        if (p / "design_server.md").is_file() or (p / "design").is_dir():
            return p
        if p.name in ("tasks", "server", "runtime"):
            p = p.parent
            continue
        break
    # walk up looking for design_server.md
    cur = out_dir.resolve()
    for _ in range(6):
        if (cur / "design_server.md").is_file() or (cur / "spec_index.md").is_file():
            return cur
        cur = cur.parent
    return None


def _load_design_corpus(module_dir: Path | None) -> str:
    if not module_dir:
        return ""
    parts: list[str] = []
    main = module_dir / "design_server.md"
    if main.is_file():
        parts.append(main.read_text(encoding="utf-8", errors="replace"))
    server = module_dir / "design" / "server"
    if server.is_dir():
        for fp in sorted(server.rglob("*.md")):
            try:
                parts.append(fp.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
    return "\n\n".join(parts)


def _extract_fn_blocks(corpus: str, anchors: list[str]) -> str:
    """Slice ### FN-xxx blocks from design corpus."""
    if not corpus or not anchors:
        return ""
    matches = list(FN_BLOCK_HEAD_RE.finditer(corpus))
    if not matches:
        return ""
    by_id = {}
    for i, m in enumerate(matches):
        fid = m.group(2)
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(corpus)
        by_id[fid] = corpus[start:end].strip()
    chunks = []
    for a in anchors:
        if a in by_id:
            chunks.append(by_id[a])
        else:
            chunks.append("### %s\n\n（未在 design_server.md / design/server/** 找到该 FN 块）" % a)
    return "\n\n".join(chunks)


def _is_stub_goal(goal: str) -> bool:
    g = goal or ""
    return any(k in g for k in ("stub", "Stub", "空派生", "空继承"))


def _file_line_count(path: Path) -> int:
    try:
        return path.read_text(encoding="utf-8", errors="replace").count("\n") + 1
    except OSError:
        return 10**9


def _blueprint_for(
    may_edit: list, code_root: Path | None, goal: str = ""
) -> tuple[str | None, str | None]:
    """非 gzmj → game_gzmj 蓝本路径。返回 (rel_path, policy_note)。

    stub 卡：只接受 gyzjmj_server 空 stub 或极短文件；禁止把 common 千行实装当蓝本全文。
    """
    if not code_root or not code_root.is_dir():
        return None, None
    stub = _is_stub_goal(goal)
    for rel in may_edit or []:
        p = str(rel).replace("\\", "/")
        m = _GAME_SERIES_RE.search(p)
        if not m:
            continue
        series = m.group(1)
        if series == "gzmj":
            continue
        bp = p.replace(f"/game_{series}/", "/game_gzmj/").replace(
            f"src/game_{series}/", "src/game_gzmj/"
        )
        alt = re.sub(r"/game_gzmj/[^/]+_server/", "/game_gzmj/gyzjmj_server/", bp)
        if alt != bp and (code_root / alt).is_file():
            return alt, None
        if stub:
            # stub：禁止退回 common 大实装；仅当目标文件本身极短才可用
            if (code_root / bp).is_file() and _file_line_count(code_root / bp) <= 40:
                return bp, None
            return None, "stub_empty_only"
        if (code_root / bp).is_file():
            return bp, None
        # 优先同名 .h（签名锚点），再 .cpp
        bp_h = str(Path(bp).with_suffix(".h")).replace("\\", "/")
        if (code_root / bp_h).is_file():
            return bp_h, None
        base = Path(p).name
        common_h = f"src/game_gzmj/common_game/{Path(base).stem}.h"
        if (code_root / common_h).is_file():
            return common_h, None
        common = f"src/game_gzmj/common_game/{base}"
        if (code_root / common).is_file():
            return common, None
    return None, ("stub_empty_only" if stub else None)


def _extract_blueprint_excerpt(code_root: Path, bp_rel: str) -> list[str]:
    """从蓝本抽签名/锚点行，禁止整文件进上下文。"""
    path = code_root / bp_rel
    if not path.is_file():
        return []
    # .cpp 优先抽同名 .h
    src = path
    if path.suffix.lower() == ".cpp":
        h = path.with_suffix(".h")
        if h.is_file():
            src = h
    text = src.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    picked: list[str] = []
    seen = set()
    for i, line in enumerate(lines):
        if not _BP_ANCHOR_RE.search(line):
            continue
        for j in range(max(0, i - 0), min(len(lines), i + 2)):
            if j in seen:
                continue
            seen.add(j)
            picked.append(lines[j].rstrip())
            if len(picked) >= MAX_BP_EXCERPT_LINES:
                return picked
    if not picked:
        # 退化：文件头 24 行
        picked = [ln.rstrip() for ln in lines[:24]]
    return picked[:MAX_BP_EXCERPT_LINES]


def _write_bp_excerpt_md(
    out_dir: Path, tid: str, code_root: Path | None, bp_rel: str | None
) -> Path | None:
    if not code_root or not bp_rel:
        return None
    excerpt = _extract_blueprint_excerpt(code_root, bp_rel)
    if not excerpt:
        return None
    path = out_dir / f"{tid}.bp.md"
    body = [
        f"# {tid} blueprint 摘录（禁止通读完整蓝本文件）",
        "",
        f"- source: `{bp_rel}`（及同名 .h 优先）",
        "- 用途：对照 API/分层；**禁止**把蓝本业务逻辑整段搬进 may_edit",
        "",
        "```cpp",
        *excerpt,
        "```",
        "",
    ]
    path.write_text("\n".join(body), encoding="utf-8")
    return path


def _needs_design_anchor(card: dict) -> bool:
    """业务实现卡需要设计锚点；登记/proto/cmake/stub 豁免。"""
    goal = (card.get("goal") or "") + " " + " ".join(card.get("may_edit") or [])
    if re.search(
        r"id_registry|ensure_id_registry|CMakeLists|\.proto\b|stub|空派生|"
        r"RegisterAllFans|焊装|CreateStep|冒烟",
        goal,
        re.I,
    ):
        return False
    if re.search(
        r"com_hu|com_result|com_action|fan_type|server_data|server_config|"
        r"game_context|CheckHu|CalcWinLost|LoadBoxJson",
        goal,
        re.I,
    ):
        return True
    return False


def _dispatch_block_reasons(card: dict) -> list[str]:
    """空槽 + 弱模型胖卡阈值。"""
    reasons: list[str] = []
    may = list(card.get("may_edit") or [])
    ac = list(card.get("acceptance") or [])
    goal = card.get("goal") or ""
    if not may:
        reasons.append("empty_may_edit")
    if not ac:
        reasons.append("empty_acceptance")
    if len(ac) > MAX_ACCEPTANCE:
        reasons.append("fat_acceptance_gt5_split_task")
    if len(may) > MAX_MAY_EDIT:
        reasons.append("fat_may_edit_gt2_split_task")
    if len(goal) > MAX_GOAL_CHARS:
        reasons.append("fat_goal_len_split_task")
    if len(re.findall(r"IsFanType\w+", goal)) > MAX_ISFANTYPE_IN_GOAL:
        reasons.append("fat_many_fantypes_split_task")
    anchors = list(card.get("design_anchors") or [])
    if _needs_design_anchor(card) and not anchors:
        reasons.append("missing_design_anchor_FN")
    return reasons


def _apply_dispatch_ready(card: dict) -> None:
    reasons = _dispatch_block_reasons(card)
    card["dispatch_ready"] = len(reasons) == 0
    if reasons:
        card["dispatch_block_reason"] = reasons
    else:
        card.pop("dispatch_block_reason", None)


def _write_ctx_md(out_dir: Path, card: dict, module_dir: Path | None = None) -> Path:
    """窄读摘录：供 implementer 替代整本 design/hld/task。"""
    tid = card.get("task_id") or "T000"
    ac = card.get("acceptance") or []
    refs = card.get("spec_refs") or []
    may = card.get("may_edit") or []
    deps = card.get("depends") or []
    mode = card.get("mode") or "implement"
    bp = card.get("blueprint") or ""
    dcs = list(card.get("domain_cards") or [])
    anchors = list(card.get("design_anchors") or [])
    lines = [
        f"# {tid} ctx（窄读，禁止再打开整本 design/hld/task）",
        "",
        f"- goal: {card.get('goal') or ''}",
        f"- mode: {mode}",
        f"- depends: {', '.join(deps) if deps else '—'}",
        f"- may_edit: {', '.join(may[:MAX_MAY_EDIT])}",
        f"- domain_cards: {', '.join(dcs)}",
        f"- design_anchors: {', '.join(anchors) if anchors else '—'}",
    ]
    if bp:
        lines.append(f"- blueprint_path: {bp}（**禁止全文通读**；只看同目录 `{tid}.bp.md` 摘录）")
    if card.get("blueprint_policy") == "stub_empty_only":
        lines.append(
            "- blueprint_policy: stub_empty_only → **仅空派生** "
            "`class GameXxx : public CommonGameXxx {};`，禁止对照/抄 common 实装正文"
        )
    lines.extend(["", "## acceptance"])
    for a in ac[:MAX_ACCEPTANCE]:
        lines.append(f"- {a}")
    if not ac:
        lines.append("- （空：禁止派发）")
    lines.append("")
    lines.append("## spec_refs")
    lines.append(", ".join(refs[:5]) if refs else "—")
    lines.append("")
    # 方案 A：需求正文 = FN 切片
    md = module_dir or _module_dir_from_tasks_out(out_dir)
    fn_body = _extract_fn_blocks(_load_design_corpus(md), anchors)
    lines.append("## design_fn_slice（写码需求正文 · 来自 design/server）")
    if fn_body:
        lines.append(fn_body)
    elif anchors:
        lines.append("（锚点已声明但未切到 FN 块：检查 design/server/M-*.md）")
    else:
        lines.append("—（无设计锚点；登记/脚手架卡可豁免，业务卡应补 `设计锚点: FN-…`）")
    lines.append("")
    lines.append("## notes")
    if len(dcs) >= 2:
        lines.append(
            f"- 双卡边界：本卡只改 may_edit；`{dcs[0]}` 与 `{dcs[1]}` 只约束写法，"
            "禁止改对端模块文件（如 fantype 卡不改 algorithm）。"
        )
    if card.get("same_file_prev"):
        lines.append(
            f"- 同文件增量：前卡 `{card['same_file_prev']}` 已写过本 path；"
            "**mode=implement**，禁止整文件 rewrite，只追加/改本卡 acceptance 范围。"
        )
    if card.get("force_rewrite_deferred"):
        lines.append("- " + str(card["force_rewrite_deferred"]))
    if mode == "rewrite":
        lines.append(
            "- **rewrite**：按 acceptance+domain_cards+`.bp.md` 摘录 **整文件重写** may_edit；"
            "禁止在非标旧代码上打补丁；**禁止**把 may_edit 旧文件当范本照抄。"
        )
    if any("context" in str(m).lower() for m in may):
        lines.append(
            "- Context 必须是协议出口（GetSvrData/Send*/Fill*/Relink+pb.h）；"
            "禁止 wall/seat/dice 缓存袋。"
        )
    lines.append("- 只改 may_edit（且须落在本系列 `src/game_<series>/**`）；不足则 split_task。")
    lines.append(
        "- 禁止改：mah_frame、他系列蓝本、`code_root/.cursor/**`（仓库内嵌 skill）。"
    )
    lines.append(
        "- 继承找爸爸：先 CommonGameXxx，再 mah_frame BaseXxx；禁止跳层。"
        "已有系列（scmj/gzmj）禁改 common_game，只写 <game>_server。"
    )
    lines.append("- 禁止加读全手册 / 完整蓝本 .cpp。")
    if card.get("force_rewrite_reason"):
        lines.append("- force_rewrite: " + str(card.get("force_rewrite_reason")))
    if card.get("dispatch_block_reason"):
        lines.append(
            "- dispatch_blocked: "
            + ", ".join(card["dispatch_block_reason"])
            + " → 上游 split_task 后再 export"
        )
    text = "\n".join(lines)
    if len(text) > MAX_CTX_CHARS:
        text = text[: MAX_CTX_CHARS - 10] + "\n…"
    path = out_dir / f"{tid}.ctx.md"
    path.write_text(text + "\n", encoding="utf-8")
    return path


def _ensure_must_read(
    card: dict, ctx_rel: str, bp_excerpt_rel: str | None = None
) -> None:
    must = list(card.get("must_read") or [])
    banned_sub = (
        "design_server.md",
        "design_client.md",
        "hld.md",
        "task.md",
        "task_server.md",
        "task_client.md",
    )
    must = [
        m
        for m in must
        if not any(b in str(m).replace("\\", "/") for b in banned_sub)
    ]
    may_set = {str(p).replace("\\", "/") for p in (card.get("may_edit") or [])}
    must = [m for m in must if str(m).replace("\\", "/") not in may_set]
    # 剥离历史误挂的完整蓝本源码路径（.cpp/.h 在 src/ 下）
    cleaned = []
    for m in must:
        s = str(m).replace("\\", "/")
        if "/src/" in s or s.startswith("src/"):
            continue
        if s.endswith((".cpp", ".cc", ".cxx", ".h", ".hpp")) and "runtime/" not in s:
            continue
        cleaned.append(m)
    must = cleaned
    if ctx_rel not in must:
        must.insert(0, ctx_rel)
    if bp_excerpt_rel and bp_excerpt_rel not in must:
        must.append(bp_excerpt_rel)
    card["must_read"] = must[:MAX_MUST_READ]


def _file_looks_cache_context(path: Path) -> bool:
    """磁盘上的 Context 仍是 wall/seat/dice 袋且无协议出口 → 非标。"""
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    cache = len(
        re.findall(
            r"\b(SetWall|GetWall|GetDicePoints|ResetDice|GetDealerSeat|ResetContext)\b",
            text,
        )
    )
    outlet = len(
        re.findall(
            r"\b(SendSceneOnRelink|SendNotify|SendDeal|FillMsg|GetSvrData)\w*\b", text
        )
    )
    bad_doc = bool(
        re.search(r"仅运行时上下文容器|骰子缓存|不含状态机判定", text)
    )
    return (cache >= 3 and outlet == 0) or (bad_doc and outlet == 0)


def _file_looks_cmdid_in_logic(path: Path) -> bool:
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    return bool(
        re.search(r"enum\s+\w*CmdId|kRequestId\w*Enter\s*=\s*1001", text)
    )


def _needs_force_rewrite(card: dict, code_root: Path | None) -> str | None:
    """若 may_edit 磁盘文件已是已知非标形态，强制 mode=rewrite。返回原因或 None。"""
    if not code_root:
        return None
    for rel in card.get("may_edit") or []:
        p = code_root / str(rel).replace("\\", "/")
        name = p.name.lower()
        if "context" in name and _file_looks_cache_context(p):
            return "nonstandard Context cache-bag on disk → force rewrite"
        if "logic" in name and name.endswith(".h") and _file_looks_cmdid_in_logic(p):
            return "CmdId table in logic.h on disk → force rewrite"
    return None


def _apply_rewrite(card: dict, rewrite: bool) -> None:
    if rewrite:
        card["mode"] = "rewrite"
        card["status"] = "todo"
        # 弱模型重生成：丢掉历史 must_read 脏路径（整本 spec/design 等）
        card["must_read"] = []
    else:
        card.setdefault("mode", "implement")


def _attach_blueprint(card: dict, profile: str, code_root: Path | None) -> None:
    if profile != "game-mahjong":
        return
    bp, policy = _blueprint_for(
        card.get("may_edit") or [], code_root, card.get("goal") or ""
    )
    if bp:
        card["blueprint"] = bp
    else:
        card.pop("blueprint", None)
    if policy:
        card["blueprint_policy"] = policy
    else:
        card.pop("blueprint_policy", None)


def default_card(
    template: dict, item: dict, profile: str, *, rewrite: bool, code_root: Path | None
) -> dict:
    card = dict(template)
    for k, v in item.items():
        if k.startswith("_"):
            continue
        card[k] = v
    card["task_id"] = item["task_id"]
    card["goal"] = item.get("goal") or ""
    card["status"] = item.get("status") or "todo"
    if profile == "game-mahjong":
        # 只写本系列；框架 / code_root 内嵌 skill / 蓝本系列只读
        card["forbidden"] = card.get("forbidden") or [
            "src/mah_frame/**",
            "**/mah_frame/**",
            ".cursor/**",
            "src/game_gzmj/**",
            "src/game_scmj/**",
        ]
        card["domain_cards"] = _domain_cards_for(card["goal"], profile)
    else:
        card.setdefault("forbidden", [])
        card.setdefault("domain_cards", [])
    card["must_read"] = list(card.get("must_read") or [])
    card["may_edit"] = list(item.get("may_edit") or card.get("may_edit") or [])
    card["acceptance"] = list(item.get("acceptance") or card.get("acceptance") or [])
    card["spec_refs"] = list(item.get("spec_refs") or card.get("spec_refs") or [])
    card["design_anchors"] = list(
        item.get("design_anchors") or card.get("design_anchors") or []
    )
    card.setdefault(
        "budget",
        {"max_files_read": MAX_MUST_READ, "max_tokens_hint": 6000},
    )
    if isinstance(card.get("budget"), dict):
        card["budget"]["max_files_read"] = MAX_MUST_READ
        hint = int(card["budget"].get("max_tokens_hint") or 6000)
        if hint > 6000:
            card["budget"]["max_tokens_hint"] = 6000
    _apply_rewrite(card, rewrite)
    _attach_blueprint(card, profile, code_root)
    _apply_dispatch_ready(card)
    return card


def _backfill(
    existing: dict,
    item: dict,
    profile: str,
    *,
    rewrite: bool,
    code_root: Path | None,
) -> dict:
    """保留人工字段；空槽用 task.md 解析结果回填。"""
    existing["goal"] = item["goal"]
    if rewrite:
        existing["status"] = "todo"
    elif item["status"] == "done":
        existing["status"] = "done"
    elif existing.get("status") not in ("done", "deferred"):
        existing["status"] = item["status"]

    if not existing.get("may_edit") or rewrite:
        existing["may_edit"] = list(item.get("may_edit") or existing.get("may_edit") or [])
    if not existing.get("acceptance") or rewrite:
        existing["acceptance"] = list(
            item.get("acceptance") or existing.get("acceptance") or []
        )
    if not existing.get("spec_refs") or rewrite:
        existing["spec_refs"] = list(item.get("spec_refs") or existing.get("spec_refs") or [])
    if not existing.get("design_anchors") or rewrite:
        existing["design_anchors"] = list(
            item.get("design_anchors") or existing.get("design_anchors") or []
        )
    dc = existing.get("domain_cards") or []
    # 旧默认名（无 -short / naming-layer）视为未分配，重新推断
    _legacy_defaults = {
        ("frame-readonly", "naming-layer"),
        ("inherit-priority-short", "frame-readonly"),
        ("inherit-priority-short", "frame-readonly-short"),
    }
    dc_t = tuple(dc) if isinstance(dc, list) else ()
    if profile == "game-mahjong" and (
        not dc or dc_t in _legacy_defaults or rewrite
    ):
        inferred = _domain_cards_for(item["goal"], profile)
        _default_now = ("inherit-priority-short", "frame-readonly-short")
        if tuple(inferred) != _default_now or not dc or rewrite or dc_t in _legacy_defaults:
            existing["domain_cards"] = inferred

    _apply_rewrite(existing, rewrite)
    _attach_blueprint(existing, profile, code_root)
    _apply_dispatch_ready(existing)
    bud = existing.get("budget")
    if not isinstance(bud, dict):
        existing["budget"] = {
            "max_files_read": MAX_MUST_READ,
            "max_tokens_hint": 6000,
        }
    else:
        bud["max_files_read"] = MAX_MUST_READ
        if int(bud.get("max_tokens_hint") or 6000) > 6000:
            bud["max_tokens_hint"] = 6000
    return existing


def _resolve_code_root(
    module_dir: Path, profile: str, lane: str = "server"
) -> Path | None:
    repo = _REPO
    bundle = (
        xflow_xc(repo)
        / "knowledge"
        / "template"
        / profile
        / "code-implement"
        / "bundle.yaml"
    )
    cr = None
    if bundle.is_file() and yaml is not None:
        data = yaml.safe_load(bundle.read_text(encoding="utf-8")) or {}
        entry = (data.get("lanes") or {}).get(lane) or {}
        cr = entry.get("code_root") or data.get("code_root")
    if cr:
        rel = str(cr).replace("\\", "/").lstrip("./")
        root = resolve_layout_path(rel, repo)
        if root.is_dir():
            return root
    if profile == "game-mahjong" and lane == "server":
        root = (
            xflow_xc(repo)
            / "xcodeDev"
            / "game-mahjong"
            / "server"
            / "Logic"
            / "mahjong_server"
        )
        return root if root.is_dir() else None
    return None


def _export_one_lane(
    module_dir: Path,
    *,
    lane: str,
    profile: str,
    range_s: str | None,
    template: dict,
    rewrite: bool,
    require_ready: bool,
) -> int:
    from lane_lib import resolve_task_file, runtime_tasks_dir

    task_md = resolve_task_file(module_dir, lane)
    if not task_md.is_file():
        print("[ERR] missing %s (lane=%s)" % (task_md, lane), flush=True)
        return 2

    text = task_md.read_text(encoding="utf-8")
    if "兼容壳" in text or "任务索引" in text:
        print("[ERR] %s is index shell; need task_server.md / task_client.md" % task_md, flush=True)
        return 2

    items = parse_task_md(text)
    if not items:
        print("[ERR] no task lines in %s" % task_md, flush=True)
        return 2

    allow = parse_range(range_s)
    if allow is not None:
        expanded = set(allow)
        for x in list(allow):
            expanded.add(_norm_tid(x))
        items = [it for it in items if it["task_id"] in expanded]

    code_root = _resolve_code_root(module_dir, profile, lane)
    out_dir = runtime_tasks_dir(module_dir, lane)
    out_dir.mkdir(parents=True, exist_ok=True)
    # ctx relative from module dir
    if lane in ("server", "client"):
        ctx_prefix = "runtime/tasks/%s" % lane
    else:
        ctx_prefix = "runtime/tasks"

    written = 0
    blocked = 0
    # 同 may_edit path：文档序第一张才允许 rewrite，后续强制 implement 增量
    seen_paths: dict[str, str] = {}
    for item in items:
        path = out_dir / f"{item['task_id']}.yaml"
        peek_may = [
            str(raw).replace("\\", "/")
            for raw in (
                item.get("may_edit") or _paths_from_goal(item.get("goal") or "")
            )
        ]
        same_file_prev = None
        for mp in peek_may:
            if mp in seen_paths:
                same_file_prev = seen_paths[mp]
                break
        card_rewrite = bool(rewrite) and not same_file_prev
        if path.is_file():
            existing = _load_yaml(path)
            card = _backfill(
                existing,
                item,
                profile,
                rewrite=card_rewrite,
                code_root=code_root,
            )
        else:
            card = default_card(
                template,
                item,
                profile,
                rewrite=card_rewrite,
                code_root=code_root,
            )
        card["lane"] = lane
        if same_file_prev:
            card["same_file_prev"] = same_file_prev
            card["mode"] = "implement"
            card.pop("force_rewrite_reason", None)
            print(
                "SAME-FILE implement %s (after %s)"
                % (item["task_id"], same_file_prev),
                flush=True,
            )
        reason = _needs_force_rewrite(card, code_root)
        if reason and not same_file_prev:
            card["force_rewrite_reason"] = reason
            _apply_rewrite(card, True)
            print(
                "FORCE rewrite %s: %s" % (item["task_id"], reason),
                flush=True,
            )
        elif reason and same_file_prev:
            card["force_rewrite_deferred"] = (
                "nonstandard on disk but same-file after %s → implement only"
                % same_file_prev
            )
        for mp in card.get("may_edit") or peek_may:
            seen_paths.setdefault(str(mp).replace("\\", "/"), item["task_id"])
        _apply_dispatch_ready(card)
        ctx_path = _write_ctx_md(out_dir, card, module_dir=module_dir)
        ctx_rel = "%s/%s" % (ctx_prefix, ctx_path.name)
        bp_ex = _write_bp_excerpt_md(
            out_dir,
            item["task_id"],
            code_root,
            card.get("blueprint"),
        )
        bp_rel = None
        if bp_ex is not None:
            bp_rel = "%s/%s" % (ctx_prefix, bp_ex.name)
        _ensure_must_read(card, ctx_rel, bp_rel)
        _dump_yaml(path, card)
        written += 1
        if card.get("status") == "todo" and not card.get("dispatch_ready"):
            blocked += 1
            print(
                "WARN %s not dispatch_ready: %s"
                % (item["task_id"], card.get("dispatch_block_reason")),
                flush=True,
            )

    mode = "rewrite" if rewrite else "mixed/implement"
    print(
        "OK export lane=%s %d card(s) mode=%s → %s (blocked=%d)"
        % (lane, written, mode, out_dir, blocked),
        flush=True,
    )
    if require_ready and blocked:
        return 3
    return 0


def main(argv: list[str] | None = None) -> int:
    from lane_lib import expand_lanes, norm_lane

    p = argparse.ArgumentParser(description="Export Task Cards from lane task md")
    p.add_argument("--module-dir", required=True, help=".xflow/xc/xtemp/<module>")
    p.add_argument("--profile", default="game-mahjong")
    p.add_argument(
        "--lane",
        default="server",
        help="server|client|both (default server; both exports each lane)",
    )
    p.add_argument("--range", default=None, help="T001-T005 or T001,T002")
    p.add_argument("--template", default=None)
    p.add_argument(
        "--rewrite",
        action="store_true",
        help="弱模型重生成：status=todo, mode=rewrite，刷新 acceptance/may_edit",
    )
    p.add_argument(
        "--require-dispatch-ready",
        action="store_true",
        help="若存在未就绪且 status=todo 的卡则退出码 3",
    )
    args = p.parse_args(argv)

    module_dir = Path(args.module_dir)
    try:
        lane = norm_lane(args.lane)
    except ValueError as e:
        print("[ERR] %s" % e, flush=True)
        return 1

    # 单张 task_card.yaml 模板当前对全部 lane 通用；lane=both 时按 server 探测（客户端落地
    # 前模板内容仍是逻辑侧默认值），lane=server/client 时各自探测 templates/<lane>/。
    _tmpl_lane = lane if lane in ("server", "client") else "server"
    tmpl_path = (
        Path(args.template)
        if args.template
        else task_card_template_path(args.profile, lane=_tmpl_lane)
    )
    template = _load_yaml(tmpl_path) if tmpl_path.is_file() else {}

    concretes = expand_lanes(lane)
    if not concretes:
        print("[ERR] lane=%s cannot export task cards" % lane, flush=True)
        return 1

    worst = 0
    for ln in concretes:
        rc = _export_one_lane(
            module_dir,
            lane=ln,
            profile=args.profile,
            range_s=args.range,
            template=template,
            rewrite=args.rewrite,
            require_ready=args.require_dispatch_ready,
        )
        if rc != 0:
            worst = rc
    return worst


if __name__ == "__main__":
    raise SystemExit(main())

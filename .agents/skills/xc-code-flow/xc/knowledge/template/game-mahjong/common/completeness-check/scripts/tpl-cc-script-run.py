# -*- coding: utf-8 -*-

# @xc.asset id: tpl-cc-script-run
# @layer: tpl
# @stage: common/cc
# @profile: game-mahjong
# @purpose: completeness-check CLI (landing only, no online ref)
# @owners: template/game-mahjong

"""completeness-check runner for game-mahjong.

Read-only on spec/design/task/code. Write only runtime/completeness_check/.
Does not call or modify G1–G10. Does not compare against online code.

Usage:
  py -3 .xflow/xc/tools/common/tool-common-completeness-run.py --module <module>
  py -3 …/common/completeness-check/scripts/tpl-cc-script-run.py --module-dir .xflow/xc/xtemp/<module>
"""
from __future__ import annotations

import argparse
import datetime as _dt
import importlib.util
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

_HERE = Path(__file__).resolve().parent


def _bootstrap():
    p = Path(__file__).resolve()
    for parent in p.parents:
        cand = parent / "tools" / "common"
        if (cand / "bootstrap.py").is_file():
            if str(cand) not in sys.path:
                sys.path.insert(0, str(cand))
            import bootstrap as b

            return b
    return None


def _load_score():
    path = _HERE / "tpl-cc-score.py"
    spec = importlib.util.spec_from_file_location("tpl_cc_score", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tpl_cc_score"] = mod
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _repo_from_here() -> Path:
    p = Path(__file__).resolve()
    for parent in p.parents:
        if (parent / ".xflow" / "xc" / "knowledge").is_dir():
            return parent
    return p.parents[8]


DEFAULT_EXCLUDE_SUBDIRS = ["gan_yu", "common_ai_model", "ai_model_game", "version"]
DEFAULT_EXCLUDE_SUFFIXES = [".pb.cc", ".pb.h"]


def _parse_bundle_lite(text: str) -> Dict[str, Any]:
    data: Dict[str, Any] = {"scan": {}, "exempt": []}
    m = re.search(r"^  code_root:\s+(\S+)", text, re.M)
    if m:
        data["scan"]["code_root"] = m.group(1).strip().strip("'\"")
    extras: List[str] = []
    ex_block = re.search(r"^  extra_roots:\n((?:    - .+\n)+)", text, re.M)
    if ex_block:
        extras = re.findall(r"    - (.+)", ex_block.group(1))
        data["scan"]["extra_roots"] = [x.strip() for x in extras]
    subs: List[str] = []
    sub_block = re.search(r"^  exclude_subdirs:\n((?:    - .+\n)+)", text, re.M)
    if sub_block:
        subs = re.findall(r"    - (.+)", sub_block.group(1))
        data["scan"]["exclude_subdirs"] = [x.strip() for x in subs]
    suf_block = re.search(r"^  exclude_suffixes:\n((?:    - .+\n)+)", text, re.M)
    if suf_block:
        data["scan"]["exclude_suffixes"] = [
            x.strip() for x in re.findall(r"    - (.+)", suf_block.group(1))
        ]
    return data


def _read_yaml(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text)
        if isinstance(data, dict):
            return data
    except ImportError:
        print("[WARN] PyYAML missing; using lite bundle parser", flush=True)
    return _parse_bundle_lite(text)


def _bundle_path(repo: Path, profile: str) -> Path:
    return (
        repo
        / ".xflow"
        / "xc"
        / "knowledge"
        / "template"
        / profile
        / "common"
        / "completeness-check"
        / "bundle.yaml"
    )


def _parse_exempt(bundle: Dict[str, Any]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    raw = bundle.get("exempt") or []
    if isinstance(raw, dict):
        for k, v in raw.items():
            out[str(k)] = str(v)
        return out
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and item.get("id"):
                out[str(item["id"])] = str(item.get("reason") or "exempt")
            elif isinstance(item, str):
                out[item] = "exempt"
    return out


def _scan_cfg(bundle: Dict[str, Any]) -> Dict[str, Any]:
    scan = bundle.get("scan") if isinstance(bundle.get("scan"), dict) else {}
    extras = list(scan.get("extra_roots") or [])
    subs = list(scan.get("exclude_subdirs") or [])
    sufs = list(scan.get("exclude_suffixes") or [])
    for d in DEFAULT_EXCLUDE_SUBDIRS:
        if d not in subs:
            subs.append(d)
    for s in DEFAULT_EXCLUDE_SUFFIXES:
        if s not in sufs:
            sufs.append(s)
    return {
        "code_root": scan.get("code_root") or bundle.get("code_root") or "",
        "extra_roots": extras,
        "exclude_subdirs": subs,
        "exclude_suffixes": sufs,
    }


def _resolve_code_root(repo: Path, raw: str) -> Path:
    p = Path(raw)
    if not p.is_absolute():
        p = repo / p
    return p


def _task_path(mod: Path) -> Path:
    for name in ("task_server.md", "task.md"):
        p = mod / name
        if p.is_file():
            return p
    return mod / "task_server.md"


def _avg_attr(items, attr: str):
    counted = [i for i in items if not i.exempt and getattr(i, "source", "") != "gap"]
    if not counted:
        return None
    return sum(getattr(i, attr) for i in counted) / len(counted)


def _yaml_num(key: str, val) -> str:
    if val is None:
        return "%s: null" % key
    return "%s: %.1f" % (key, val)


def _write_outputs(
    dest: Path,
    module: str,
    profile: str,
    items,
    by_prefix: Dict[str, Any],
    meta: Dict[str, str],
    body_lines: List[str],
) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    counted = [i for i in items if not i.exempt and getattr(i, "source", "") != "gap"]
    landing = by_prefix.get("ALL")
    depth = _avg_attr(items, "depth_pct")
    gap_n = sum(1 for i in items if getattr(i, "source", "") == "gap")
    full = sum(1 for i in counted if i.pct >= 99.9)
    part = sum(1 for i in counted if 0 < i.pct < 99.9)
    miss = sum(1 for i in counted if i.pct <= 0)
    lines = [
        "# %s 完整度分析报告（completeness-check）" % module,
        "",
        "> 横切（common）：麻将通用代码落点完整度。不对照线上实现，不替代 G1–G10。默认不阻断 mark_phase。",
        "",
        "## 0. 元信息",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| module | `%s` |" % module,
        "| profile | `%s` |" % profile,
        "| series | `%s` |" % (meta.get("series") or "—"),
        "| game | `%s` |" % (meta.get("game") or "—"),
        "| code_root | `%s` |" % (meta.get("code_root") or "—"),
        "| 时间 | `%s` |" % now,
        "",
    ]
    lines.extend(body_lines)
    dest.write_text("\n".join(lines), encoding="utf-8")

    score = dest.with_name("score.yaml")
    score_lines = [
        "module: %s" % module,
        "profile: %s" % profile,
        "series: %s" % (meta.get("series") or ""),
        "game: %s" % (meta.get("game") or ""),
        _yaml_num("landing", landing),
        _yaml_num("depth", depth),
        "gap: %d" % gap_n,
        "full: %d" % full,
        "partial: %d" % part,
        "missing: %d" % miss,
        "exempt: %d" % sum(1 for i in items if i.exempt),
        "counted: %d" % len(counted),
    ]
    for pre in ("CFG", "BASE", "FLOW", "OP", "FAN", "HU", "SETTLE"):
        val = by_prefix.get(pre)
        if val is not None:
            score_lines.append("%s: %.1f" % (pre.lower(), val))
    score_lines.append("")
    score.write_text("\n".join(score_lines), encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="game-mahjong completeness-check")
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--profile", default="game-mahjong")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--series", default="")
    ap.add_argument("--game", default="")
    ap.add_argument("--repo", default="")
    ap.add_argument("--no-ai-report", action="store_true")
    args = ap.parse_args(argv)

    repo = Path(args.repo).resolve() if args.repo else _repo_from_here()
    b = _bootstrap()
    if args.module_dir:
        mod = b.layout_path(args.module_dir) if b is not None else Path(args.module_dir)
        if not mod.is_absolute():
            mod = repo / mod
    elif args.module:
        if b is not None:
            mod = b.workspace_dir("xtemp") / args.module
        else:
            mod = repo / ".xflow" / "xc" / "xtemp" / args.module
    else:
        print("[ERR] need --module or --module-dir", flush=True)
        return 2
    module = args.module or mod.name
    if not mod.is_dir():
        print("[ERR] module-dir missing: %s" % mod.as_posix(), flush=True)
        return 2

    score_mod = _load_score()
    bundle = _read_yaml(_bundle_path(repo, args.profile))
    scan = _scan_cfg(bundle)
    code_root_raw = args.code_root or scan["code_root"]
    if not code_root_raw:
        print("[ERR] need --code-root or bundle.scan.code_root", flush=True)
        return 2
    code_root = _resolve_code_root(repo, code_root_raw)

    series = args.series or None
    game = args.game or None
    if not series or not game:
        inf_s, inf_g = score_mod.infer_series_game(mod)
        series = series or inf_s
        game = game or inf_g
    if not series or not game:
        inf_s, inf_g = score_mod.infer_series_game_from_hld(mod / "hld.md")
        series = series or inf_s
        game = game or inf_g

    spec_index = mod / "spec_index.md"
    design_dir = mod / "design" / "server"
    task_path = _task_path(mod)
    titles = score_mod.parse_spec_index(spec_index)
    if not titles:
        print("[ERR] spec_index.md has no SPEC rows: %s" % spec_index.as_posix(), flush=True)
        return 2

    known = set(titles)
    design_ev, design_ev_weak = score_mod.extract_design_evidence_split(design_dir, known)
    task_cov, task_checked = score_mod.parse_task_coverage(task_path, known)
    roots = score_mod.resolve_scan_roots(
        code_root=code_root,
        series=series,
        game=game,
        extra_roots=scan["extra_roots"],
        exclude_subdirs=scan["exclude_subdirs"],
    )
    haystack = score_mod.load_haystack(
        roots,
        exclude_subdirs=scan["exclude_subdirs"],
        exclude_suffixes=scan["exclude_suffixes"],
    )
    items, by_prefix = score_mod.score_specs(
        titles=titles,
        design_ev=design_ev,
        task_cov=task_cov,
        haystack=haystack,
        exempt=_parse_exempt(bundle),
        gen_root=code_root,
        task_checked=task_checked,
        design_ev_weak=design_ev_weak,
    )
    meta = {
        "module": module,
        "series": series or "",
        "game": game or "",
        "code_root": code_root.as_posix(),
    }
    dby = score_mod.depth_by_prefix(items)
    body = score_mod.render_completeness(items, by_prefix, meta=None, depth_map=dby)
    dest = mod / "runtime" / "completeness_check" / "report.md"
    _write_outputs(dest, module, args.profile, items, by_prefix, meta, body)
    if not args.no_ai_report:
        ai_body = score_mod.render_completeness_ai(
            items, by_prefix, meta=meta, depth_map=dby
        )
        ai_dest = dest.with_name("report_ai.md")
        now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        ai_lines = [
            "# %s 完整度（AI 精简）" % module,
            "",
            "> 只列未齐套。人读完整版见同目录 `report.md`。",
            "",
            "| 项 | 值 |",
            "| --- | --- |",
            "| module | `%s` |" % module,
            "| 时间 | `%s` |" % now,
            "",
        ]
        ai_lines.extend(ai_body)
        ai_dest.write_text("\n".join(ai_lines), encoding="utf-8")

    counted = [i for i in items if not i.exempt and getattr(i, "source", "") != "gap"]
    landing = by_prefix.get("ALL")
    depth = dby.get("ALL")
    gap_n = sum(1 for i in items if getattr(i, "source", "") == "gap")
    miss = sum(1 for i in counted if i.pct <= 0)
    if landing is None:
        print(
            "[ERR] %s no design anchors (gap=%d counted=0); landing/depth are undefined, not 100%% report=%s"
            % (module, gap_n, dest.as_posix()),
            flush=True,
        )
        return 1
    print(
        "[completeness-check] %s landing=%.1f%% depth=%.1f%% gap=%d counted=%d missing=%d series=%s game=%s report=%s"
        % (
            module,
            landing,
            depth if depth is not None else 0.0,
            gap_n,
            len(counted),
            miss,
            series or "-",
            game or "-",
            dest.as_posix(),
        ),
        flush=True,
    )
    if not series:
        print("[WARN] series/game not inferred; pass --series/--game to bound scan roots", flush=True)
    if not roots:
        print("[WARN] no scan roots resolved under %s" % code_root.as_posix(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

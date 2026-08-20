# -*- coding: utf-8 -*-

# @xc.asset id: tpl-sc-script-check-refs
# @layer: tpl
# @stage: spec-check
# @profile: game-mahjong
# @purpose: mechanical spec consistency probes (class rules live in rules/)
# @owners: template/game-mahjong

"""Soft-mode mechanical checks for 2-spec-check.

Does not block mark_phase. Writes runtime/spec_check/mechanical.md.
Does not call or modify G1–G10.

Usage:
  py -3 …/spec-check/scripts/tpl-sc-script-check-refs.py --module-dir .xflow/xc/xtemp/<module>
"""
from __future__ import annotations

import argparse
import datetime as _dt
import importlib.util
import re
from pathlib import Path

REQ_RE = re.compile(r"\b((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d{3})\b")
INDEX_TICK_ROW = re.compile(
    r"^\|\s*`((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d{3})`\s*\|"
)
INDEX_BARE_ROW = re.compile(
    r"^\|\s*((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d{3})\s*\|"
)
TBD_RE = re.compile(r"\bTBD\b|待定|待补|见文档|\{[^}]{1,40}\}")
SKIP_NAMES = {
    "spec_source.md",
    "spec_index.md",
    "spec_check_report.md",
    "spec_decisions.yaml",
}


def _read(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _ids(text: str) -> set[str]:
    return set(REQ_RE.findall(text))


def _index_missing_backticks(index_text: str) -> list[str]:
    ids: list[str] = []
    for line in index_text.splitlines():
        s = line.strip()
        if INDEX_TICK_ROW.match(s):
            continue
        m = INDEX_BARE_ROW.match(s)
        if m:
            ids.append(m.group(1))
    return ids


def check_refs(mod: Path) -> list[dict]:
    out: list[dict] = []
    index_text = _read(mod / "spec_index.md")
    index_ids = _ids(index_text)
    bare = _index_missing_backticks(index_text)
    if bare:
        out.append(
            {
                "code": "SC-MECH-INDEX-NO-BACKTICK",
                "level": "P1",
                "where": "spec_index.md",
                "msg": "编号列缺反引号 %d 条：%s（完整度/G9 分母只认 `CFG-001` 形）"
                % (
                    len(bare),
                    ", ".join(bare[:16]) + ("…" if len(bare) > 16 else ""),
                ),
            }
        )
    spec_files = sorted(
        p
        for p in mod.glob("spec_*.md")
        if p.name not in SKIP_NAMES and p.name != "spec_index.md"
    )
    spec_text = ""
    for path in spec_files:
        body = _read(path)
        spec_text += "\n" + body
        for i, line in enumerate(body.splitlines(), 1):
            if TBD_RE.search(line) and "待确认" not in line:
                out.append(
                    {
                        "code": "SC-MECH-TBD",
                        "level": "P1",
                        "where": "%s:%d" % (path.name, i),
                        "msg": "模糊词/占位：%s" % line.strip()[:120],
                    }
                )
    spec_ids = _ids(spec_text)
    dangling = sorted(spec_ids - index_ids)
    if dangling:
        out.append(
            {
                "code": "SC-MECH-DANGLING",
                "level": "P1",
                "where": "spec_*.md",
                "msg": "悬空引用 %d 条：%s"
                % (
                    len(dangling),
                    ", ".join(dangling[:16]) + ("…" if len(dangling) > 16 else ""),
                ),
            }
        )
    missing = sorted(index_ids - spec_ids)
    if missing:
        out.append(
            {
                "code": "SC-MECH-INDEX-GAP",
                "level": "P1",
                "where": "spec_index.md",
                "msg": "index 有、明细无 %d 条：%s"
                % (
                    len(missing),
                    ", ".join(missing[:16]) + ("…" if len(missing) > 16 else ""),
                ),
            }
        )
    required = (
        "spec_config.md",
        "spec_basic.md",
        "spec_flow.md",
        "spec_play.md",
        "spec_fan.md",
        "spec_hu.md",
        "spec_settle.md",
        "spec_index.md",
    )
    for name in required:
        if not (mod / name).is_file():
            out.append(
                {
                    "code": "SC-MECH-MISSING-FILE",
                    "level": "P1",
                    "where": name,
                    "msg": "缺少需求类文件 %s" % name,
                }
            )
    out.extend(_source_hygiene(mod))
    return out


def _load_hygiene():
    here = Path(__file__).resolve()
    rels = (
        (".opencode", "skills", "spec-clarify-skill", "scripts", "check_source_hygiene.py"),
        ("xc", "tools", "spec-clarify", "check_source_hygiene.py"),
        ("tools", "spec-clarify", "check_source_hygiene.py"),
    )
    for parent in here.parents:
        for parts in rels:
            cand = parent.joinpath(*parts)
            if cand.is_file():
                spec = importlib.util.spec_from_file_location(
                    "check_source_hygiene", cand
                )
                hyg = importlib.util.module_from_spec(spec)
                assert spec.loader is not None
                spec.loader.exec_module(hyg)
                return hyg
    return None


def _source_hygiene(mod: Path) -> list[dict]:
    """Soft: 扫 change 级 source_doc.md（需求原文，不是 spec_*）。"""
    src = mod.parent / "source_doc.md"
    hyg = _load_hygiene()
    if hyg is None or not src.is_file():
        return []
    out: list[dict] = []
    for hit in hyg.scan_path(src):
        out.append(
            {
                "code": "SC-MECH-SOURCE-HYGIENE",
                "level": "P1",
                "where": hit["where"],
                "msg": hit["msg"],
            }
        )
    return out


def _write_report(dest: Path, module: str, findings: list[dict]) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        "# %s 需求校验机械探针（软模式）" % module,
        "",
        "> 不阻断 `mark_phase`。人读四维仍由 reviewer 出 `spec_check_report.md`。",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| module | `%s` |" % module,
        "| 时间 | `%s` |" % now,
        "| 条数 | %d |" % len(findings),
        "",
        "## 清单",
        "",
        "| 序号 | 码 | 级 | 定位 | 问题 |",
        "| --- | --- | --- | --- | --- |",
    ]
    if not findings:
        lines.append("| — | — | — | — | 无 |")
    else:
        for i, f in enumerate(findings, 1):
            lines.append(
                "| %d | `%s` | %s | `%s` | %s |"
                % (i, f["code"], f["level"], f["where"], f["msg"])
            )
    lines.append("")
    dest.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="game-mahjong spec-check mechanical refs")
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--repo", default="")
    args = ap.parse_args(argv)

    if args.module_dir:
        mod = Path(args.module_dir)
    elif args.module:
        repo = Path(args.repo) if args.repo else Path.cwd()
        mod = repo / ".xflow" / "xc" / "xtemp" / args.module
    else:
        print("[ERR] need --module or --module-dir", flush=True)
        return 2
    if not mod.is_absolute():
        mod = Path.cwd() / mod
    findings = check_refs(mod)
    dest = mod / "runtime" / "spec_check" / "mechanical.md"
    _write_report(dest, mod.name, findings)
    print(
        "[spec-check-mech] %s n=%d report=%s"
        % (mod.name, len(findings), dest.as_posix()),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

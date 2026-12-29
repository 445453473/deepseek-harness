# -*- coding: utf-8 -*-
"""Report gameplay-family literals/branches left in engine skills/scripts."""
from __future__ import annotations

import argparse
import re
from pathlib import Path

TOKENS = ("mahjong", "zipai", "paohuzi", "whmj", "mah_frame", "zi_frame")  # generic-ok


def registered_profiles(root: Path) -> set[str]:
    del root
    try:
        import sys
        common = Path(__file__).resolve().parents[3] / "scripts" / "common"
        if str(common) not in sys.path:
            sys.path.insert(0, str(common))
        from pack import discover_types
        return set(discover_types())
    except Exception:
        return set()


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    return Path.cwd()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="")
    ap.add_argument("--out", default="run/governance/engine_family_check.md")
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args()
    root = Path(args.root).resolve() if args.root else repo_root()
    base = root / "skills"
    profiles = registered_profiles(root)
    hits: list[str] = []
    scanned = 0
    hit_files = 0
    for path in sorted(base.rglob("*")):
        if not path.is_file() or path.suffix not in {".py", ".md", ".yaml"}:
            continue
        if path.suffix == ".md" and path.name != "SKILL.md":
            continue
        rel = path.relative_to(root).as_posix()
        if any("/references/yaml/%s/" % name in rel for name in profiles):
            continue
        if "/blueprint/client/" in rel or "/land-source/client/" in rel:
            continue  # 客户端 lane 当前不在服务端治理范围
        if "/replay-table/" in rel or "/accept-build/" in rel:
            continue  # 本地环境/验证工具属环境资产
        if path.name.startswith("test"):  # tests may name fixtures
            continue
        if path.name.startswith("tpl-"):  # family template assets
            continue
        scanned += 1
        text = path.read_text(encoding="utf-8", errors="replace").lower()
        if not any(t in text for t in TOKENS):
            continue
        hit_files += 1
        for lineno, line in enumerate(text.splitlines(), 1):
            low = line.lower()
            if "yaml 按玩法族取" in line:
                continue
            if any(t in low for t in TOKENS):
                hits.append(f"{rel}:{lineno}: {line.strip()[:120]}")

    common = next(p / "scripts" / "common" for p in Path(__file__).resolve().parents if (p / "scripts" / "common").is_dir())
    import sys
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import workspace_root
    out = Path(args.out)
    report = out if out.is_absolute() else workspace_root() / out
    report.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# 引擎家族硬编码检查", "", "| 指标 | 数量 |", "| --- | --- |", f"| 扫描文件 | {scanned} |", f"| 命中文件 | {hit_files} |", f"| 命中行 | {len(hits)} |", ""]
    lines.extend("- " + h for h in hits[:200]) if hits else lines.append("通过")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{'FAIL' if hits else 'OK'} scanned={scanned} hit_files={hit_files} lines={len(hits)} report={report}")
    return 1 if (hits and args.gate) else 0


if __name__ == "__main__":
    raise SystemExit(main())

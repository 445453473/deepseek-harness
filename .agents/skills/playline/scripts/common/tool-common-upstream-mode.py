# -*- coding: utf-8 -*-
"""只读探测上游系列代码状态，供命令决定“复用系列 / 补 common / 用 game_simple”。

只输出证据与候选模式，不做语义判定；不修改任何源码。
"""
from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

REPO = Path(__file__).resolve().parents[2]
CHANGE = workspace_root() / "run" / "change.yaml"
SUFFIX = {".h", ".hpp", ".cpp", ".cc", ".proto"}
TOKENS = ("game_simple", "simple_server", "simple_protocol", "common_protocol")


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _files(root: Path) -> dict[str, str]:
    if not root.is_dir():
        return {}
    out = {}
    for p in root.rglob("*"):
        if p.is_file() and p.suffix.lower() in SUFFIX:
            out[str(p.relative_to(root)).replace("\\", "/")] = _sha(p)
    return out


def _norm(text: str, series: str, game: str) -> str:
    out = text
    for old, new in (
        ("game_simple", "game_%s" % series),
        ("simple_server", "%s_server" % game),
        ("simple_protocol", "%s_protocol" % game),
        ("common_protocol", "%s_protocol" % series),
    ):
        out = out.replace(old, new)
    return out


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _profile_paths(series: str, game: str) -> tuple[Path | None, Path | None, dict]:
    try:
        import sys as _sys

        common = REPO / "scripts" / "common"
        if str(common) not in _sys.path:
            _sys.path.insert(0, str(common))
        from profile_yaml import file_path, layout_path, profile_data

        data = profile_data()
        raw = str(data.get("code_root") or "").strip()
        if not raw:
            return None, None, {}
        code_root = Path(raw)
        if not code_root.is_absolute():
            code_root = resolve_workspace_path(str(code_root))
        series_dir = layout_path(code_root, "series_dir", series=series) or (
            code_root / "src" / ("game_%s" % series)
        )
        game_dir = layout_path(code_root, "game_dir", series=series, game=game) or (
            series_dir / ("%s_server" % game)
        )
        info = {"common_proto": file_path(code_root, "common_proto", series=series, game=game)}
        return series_dir, game_dir, info
    except Exception:  # noqa: BLE001
        return None, None, {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="只读探测上游系列代码状态")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--series", default="")
    ap.add_argument("--game", default="")
    ap.add_argument("--module", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)

    change = {}
    if yaml is not None and CHANGE.is_file():
        try:
            change = yaml.safe_load(CHANGE.read_text(encoding="utf-8")) or {}
        except ValueError:
            change = {}
    gi = change.get("game_info") or {}
    series = (args.series or gi.get("logic_series") or "").strip()
    game = (args.game or gi.get("logic_game") or "").strip()
    module = (args.module or gi.get("game_id") or "_upstream").strip()

    code_root = Path(args.code_root) if args.code_root else None
    if code_root is None:
        series_dir, game_dir, info = _profile_paths(series, game)
        if series_dir is None:
            print("[ERR] 无法解析 code_root（传 --code-root 或检查 profile）", file=sys.stderr)
            return 2
        code_root = series_dir.parents[1]
    else:
        series_dir = code_root / "src" / ("game_%s" % series)
        game_dir = series_dir / ("%s_server" % game)
        info = {}

    template_dir = code_root / "src" / "game_simple"
    common_dir = series_dir / "common_game"
    series_files = _files(series_dir)
    common_files = _files(common_dir)
    template_common = _files(template_dir / "common_game")

    same = 0
    diff = 0
    for rel, h in common_files.items():
        t = template_common.get(rel)
        if t is None:
            diff += 1
        elif _norm(_read(common_dir / rel), series, game) == _norm(_read(template_dir / "common_game" / rel), series, game):
            same += 1
        else:
            diff += 1

    if not series_dir.is_dir():
        mode = "series_missing"
        rec = "use_game_simple_template"
    elif not common_files:
        mode = "series_common_missing"
        rec = "complete_series_common"
    elif template_common and diff == 0 and same > 0:
        mode = "series_scaffold_like"
        rec = "complete_series_common"
    else:
        mode = "series_present"
        rec = "prefer_series_reuse"

    protocol_dir = common_dir / "protocol"
    protocols = sorted(p.name for p in protocol_dir.glob("*.proto")) if protocol_dir.is_dir() else []
    payload = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "candidate",
        "module": module,
        "series": series,
        "game": game,
        "code_root": str(code_root),
        "series_dir": str(series_dir),
        "game_dir": str(game_dir),
        "template_dir": str(template_dir),
        "mode_candidate": mode,
        "recommendation": rec,
        "evidence": {
            "series_dir_exists": series_dir.is_dir(),
            "common_exists": common_dir.is_dir(),
            "common_files": len(common_files),
            "template_common_files": len(template_common),
            "same_as_template": same,
            "diff_from_template": diff,
            "series_files": len(series_files),
            "protocols": protocols,
            "profile_common_proto": str(info.get("common_proto")) if info.get("common_proto") else "",
        },
    }
    out = Path(args.out) if args.out else (
        workspace_root() / "run" / module / "runtime" / "upstream_mode.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

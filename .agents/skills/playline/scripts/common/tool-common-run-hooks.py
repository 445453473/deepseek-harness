# -*- coding: utf-8 -*-
"""Run profile-declared check plugins for one stage/hook."""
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
import importlib.util
import json
import sys
from pathlib import Path

_COMMON = Path(__file__).resolve().parent
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import profile_data, repo_root  # noqa: E402

STAGE_DIR = {
    "brief": "brief",
    "2-spec-check": "brief",
    "contract": "contract",
    "blueprint": "blueprint",
    "land-source": "land-source",
    "replay-table": "replay-table",
    "accept-build": "accept-build",
}


def load_plugin(entry: Path):
    spec = importlib.util.spec_from_file_location("xc_hook_%s" % entry.stem, entry)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load %s" % entry)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_change(root: Path) -> dict:
    path = workspace_root() / "run" / "change.yaml"
    if not path.is_file():
        return {}
    data = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if ":" not in s:
            continue
        key, value = s.split(":", 1)
        if key.strip() in {"game_id", "logic_series", "logic_game", "project_profile"}:
            data[key.strip()] = value.strip().strip("'\"")
    return data


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True)
    ap.add_argument("--hook", required=True)
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--require-selected", action="store_true", help="声明 hook 但选中 0 个插件时失败")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    root = repo_root()
    profile_data_value = profile_data(root)
    profile = str(profile_data_value.get("profile") or "")
    change = read_change(root)
    module = args.module or change.get("game_id", "")
    module_dir = Path(args.module_dir).resolve() if args.module_dir else (
        workspace_root() / "run" / module
    )
    code_root = profile_data_value.get("code_root") or ""
    ctx = {
        "module_dir": str(module_dir),
        "code_root": str(resolve_workspace_path(code_root) if code_root and not Path(code_root).is_absolute() else code_root),
        "series": change.get("logic_series", ""),
        "game": change.get("logic_game", ""),
        "profile": profile,
        "stage": args.stage,
        "hook": args.hook,
    }

    plugins = ((profile_data_value.get("plugins") or {}).get("checks") or [])
    selected = []
    for item in plugins:
        if not isinstance(item, dict):
            continue
        if not item.get("enabled", True):
            continue
        if str(item.get("stage") or "") != args.stage:
            continue
        if str(item.get("hook") or "stage_close") != args.hook:
            continue
        selected.append(item)
    selected.sort(key=lambda x: int(x.get("order") or 100))

    findings = []
    for item in selected:
        entry = Path(str(item.get("entry") or ""))
        if not entry.is_absolute():
            entry = root / entry
        label = str(item.get("id") or entry.stem)
        if not entry.is_file():
            findings.append({"plugin": label, "severity": "P0", "message": "entry missing: %s" % entry})
            continue
        try:
            mod = load_plugin(entry)
            run = getattr(mod, "run", None)
            if not callable(run):
                findings.append({"plugin": label, "severity": "P0", "message": "missing run(ctx)"})
                continue
            result = run(ctx) or []
            for f in result:
                f = dict(f)
                f.setdefault("plugin", label)
                findings.append(f)
        except Exception as exc:  # noqa: BLE001
            findings.append({"plugin": label, "severity": "P0", "message": "plugin error: %s" % exc})

    if args.require_selected and not selected:
        findings.append({"plugin": "-", "severity": "P0", "message": "no plugin selected for stage=%s hook=%s" % (args.stage, args.hook)})

    out_dir = module_dir / STAGE_DIR.get(args.stage, args.stage) / "runtime"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / ("hooks_%s.md" % args.hook)
    lines = ["# 插件检查（%s/%s）" % (args.stage, args.hook), "", "| 插件 | 严重度 | 位置 | 说明 |", "| --- | --- | --- | --- |"]
    for f in findings:
        lines.append("| %s | %s | %s | %s |" % (f.get("plugin", ""), f.get("severity", ""), f.get("file", ""), f.get("message", "")))
    if not findings:
        lines.append("| - | - | - | 无 |")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    blocking = [f for f in findings if str(f.get("severity")) == "P0"]
    if args.json:
        print(json.dumps({"selected": len(selected), "findings": findings}, ensure_ascii=False, indent=2))
    else:
        print("hooks=%d findings=%d report=%s" % (len(selected), len(findings), report))
    return 1 if blocking else 0


if __name__ == "__main__":
    raise SystemExit(main())

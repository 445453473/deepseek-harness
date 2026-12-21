# -*- coding: utf-8 -*-
"""Copy missing default workspace files, then report anything the user must fill.

Existing workspace files are left unchanged. Defaults come from the skill
package ``xc/doc`` tree.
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
from bootstrap import (  # noqa: E402
    default_doc_root,
    resolve_workspace_path,
    skill_root,
    workspace_root,
)

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

SKIP_DIRS = frozenset({"设计文档"})
CONFIRM_NAME = ".xc-init-config-confirmed"


def copy_missing(src_root: Path, dest_root: Path) -> tuple[list[str], list[str], list[str]]:
    copied: list[str] = []
    kept: list[str] = []
    skipped: list[str] = []
    if not src_root.is_dir():
        return copied, kept, skipped
    for src in sorted(src_root.rglob("*")):
        if not src.is_file():
            continue
        rel = src.relative_to(src_root)
        label = (Path("doc") / rel).as_posix()
        if SKIP_DIRS.intersection(rel.parts):
            skipped.append(label)
            continue
        dest = dest_root / rel
        if dest.exists():
            kept.append(label)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        copied.append(label)
    return copied, kept, skipped


def remove_design_docs(workspace: Path) -> bool:
    target = workspace / "doc" / "设计文档"
    if not target.exists():
        return False
    shutil.rmtree(target)
    return True


def load_config(path: Path) -> tuple[dict | None, str]:
    if not path.is_file():
        return None, "缺少 %s" % path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, "无法读取 %s: %s" % (path, exc)
    if not isinstance(data, dict):
        return None, "%s 不是 JSON 对象" % path
    return data, ""


def check_workspace() -> list[str]:
    missing: list[str] = []
    workspace = workspace_root()
    config_path = workspace / "doc" / "xc_spce_info.json"
    config, error = load_config(config_path)
    if error:
        missing.append(error)
        return missing

    profile = str(config.get("project_profile") or "").strip()
    game_id = str(config.get("game_id") or (config.get("game_info") or {}).get("game_id") or "").strip()
    spec_path = str((config.get("spec_info") or {}).get("spec_path") or "").strip()
    if not profile:
        missing.append("doc/xc_spce_info.json 缺少 project_profile")
    if not game_id:
        missing.append("doc/xc_spce_info.json 缺少 game_id")
    if not spec_path:
        missing.append("doc/xc_spce_info.json 缺少 spec_info.spec_path")

    if profile:
        profile_yaml = skill_root() / "xc" / "profiles" / profile / "profile.yaml"
        if not profile_yaml.is_file():
            missing.append("技能包没有 profile: %s" % profile)
        if game_id:
            game_yaml = skill_root() / "xc" / "profiles" / profile / "games" / ("%s.yaml" % game_id)
            if not game_yaml.is_file():
                missing.append("技能包没有玩法配置: xc/profiles/%s/games/%s.yaml" % (profile, game_id))

    if spec_path:
        spec_dir = resolve_workspace_path(spec_path)
        if not spec_dir.is_dir():
            missing.append("需求目录不存在: %s" % spec_path)
        elif not any(spec_dir.glob("*.md")):
            missing.append("需求目录没有 Markdown 文件: %s" % spec_path)
    return missing


def confirm_marker(workspace: Path) -> Path:
    return workspace / "xtemp" / CONFIRM_NAME


def config_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def print_config(config: dict) -> None:
    spec = config.get("spec_info") or {}
    print("[config] project_profile: %s" % config.get("project_profile", ""))
    print("[config] game_id: %s" % config.get("game_id", ""))
    print("[config] spec_path: %s" % spec.get("spec_path", ""))


def main() -> int:
    parser = argparse.ArgumentParser(description="补齐工作区默认配置，并等待确认后再继续")
    parser.add_argument(
        "--config-confirmed",
        action="store_true",
        help="用户已确认当前 doc/xc_spce_info.json。未确认时退出码为 3。",
    )
    args = parser.parse_args()

    workspace = workspace_root()
    defaults = default_doc_root()
    if not defaults.is_dir():
        print("ERROR: 技能包缺少默认配置目录 %s" % defaults, file=sys.stderr)
        return 2

    if not args.config_confirmed and confirm_marker(workspace).is_file():
        confirm_marker(workspace).unlink()

    removed = remove_design_docs(workspace)
    copied, kept, skipped = copy_missing(defaults, workspace / "doc")
    print("[seed] workspace: %s" % workspace)
    if removed:
        print("[seed] removed: doc/设计文档")
    print("[seed] copied: %d" % len(copied))
    for item in copied:
        print("  + %s" % item)
    print("[seed] kept: %d" % len(kept))
    for item in kept:
        print("  = %s" % item)
    if skipped:
        print("[seed] skipped: %d" % len(skipped))

    missing = check_workspace()
    if missing:
        print("[seed] missing:")
        for item in missing:
            print("  ! %s" % item)
        print("请补齐上述缺失项后继续。已有文件不会被默认配置覆盖。")
        return 2

    config_path = workspace / "doc" / "xc_spce_info.json"
    config, _error = load_config(config_path)
    print_config(config or {})
    if not args.config_confirmed:
        print("[seed] confirm: 请确认当前配置是否已经修改完成。确认前不要拉工程、不要生成 change.yaml。")
        return 3

    marker = confirm_marker(workspace)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(config_digest(config_path) + "\n", encoding="utf-8")
    print("[seed] confirmed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

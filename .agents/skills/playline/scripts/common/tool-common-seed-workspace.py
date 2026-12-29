# -*- coding: utf-8 -*-
"""Copy missing default workspace files, then report anything the user must fill.

Existing workspace files are left unchanged. Defaults come from the skill
package ``defaults`` tree.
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
        label = (Path("req") / rel).as_posix()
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
    target = workspace / "req" / "设计文档"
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
    config_path = workspace / "req" / "xc_spce_info.json"
    config, error = load_config(config_path)
    if error:
        missing.append(error)
        return missing

    profile = str(config.get("project_profile") or "").strip()
    game_id = str(config.get("game_id") or (config.get("game_info") or {}).get("game_id") or "").strip()
    spec_path = str((config.get("spec_info") or {}).get("spec_path") or "").strip()
    game_name = str(config.get("game_name") or (config.get("game_info") or {}).get("game_name") or "").strip()
    server = config.get("server") if isinstance(config.get("server"), dict) else {}
    client = config.get("client") if isinstance(config.get("client"), dict) else {}
    game_info = config.get("game_info") if isinstance(config.get("game_info"), dict) else {}
    logic_series = str(server.get("logic_series") or game_info.get("logic_series") or "").strip()
    logic_game = str(server.get("logic_game") or game_info.get("logic_game") or "").strip()
    play_key = str(client.get("play_key") or game_info.get("play_key") or "").strip()
    if not profile:
        missing.append("req/xc_spce_info.json 缺少 project_profile")
    if not game_id:
        missing.append("req/xc_spce_info.json 缺少 game_id")
    if not game_name:
        missing.append("req/xc_spce_info.json 缺少 game_name")
    if not logic_series:
        missing.append("req/xc_spce_info.json 缺少 server.logic_series")
    if not logic_game:
        missing.append("req/xc_spce_info.json 缺少 server.logic_game")
    if not play_key:
        missing.append("req/xc_spce_info.json 缺少 play_key")
    if not spec_path:
        missing.append("req/xc_spce_info.json 缺少 spec_info.spec_path")

    if profile:
        from pack import check_pack, pack_root

        pack = pack_root(profile)
        pack_errors = check_pack(pack)
        if pack_errors:
            missing.append("内容包不符合规范: packs/%s/" % profile)
            missing.extend(pack_errors)

    if spec_path:
        spec_dir = resolve_workspace_path(spec_path)
        has_cards = spec_dir.is_dir() and any(spec_dir.glob("ST-*.md"))
        if not has_cards:
            source = None
            for folder in (workspace / "req" / "source", workspace / "source"):
                for name in ("requirement.md", "requirement.txt"):
                    candidate = folder / name
                    if candidate.is_file():
                        source = candidate
                        break
                if source:
                    break
            if source:
                print("[seed] spec cards missing; original requirement found: %s" % source.relative_to(workspace).as_posix())
            elif not spec_dir.is_dir():
                missing.append("需求目录不存在: %s" % spec_path)
            else:
                missing.append("需求目录没有 Markdown 文件: %s" % spec_path)
    return missing


def confirm_marker(workspace: Path) -> Path:
    return workspace / "run" / CONFIRM_NAME


def config_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def print_config(config: dict) -> None:
    spec = config.get("spec_info") or {}
    server = config.get("server") if isinstance(config.get("server"), dict) else {}
    print("[config] project_profile: %s" % config.get("project_profile", ""))
    print("[config] game_id: %s" % config.get("game_id", ""))
    print("[config] game_name: %s" % (config.get("game_name") or ""))
    print("[config] logic_series: %s" % (server.get("logic_series") or ""))
    print("[config] logic_game: %s" % (server.get("logic_game") or ""))
    print("[config] spec_path: %s" % spec.get("spec_path", ""))


def main() -> int:
    parser = argparse.ArgumentParser(description="补齐工作区默认配置，并等待确认后再继续")
    parser.add_argument(
        "--config-confirmed",
        action="store_true",
        help="用户已确认当前 req/xc_spce_info.json。未确认时退出码为 3。",
    )
    args = parser.parse_args()

    workspace = workspace_root()
    defaults = default_doc_root()
    if not defaults.is_dir():
        print("ERROR: 技能包缺少默认配置目录 %s" % defaults, file=sys.stderr)
        return 2
    identity = defaults / "xc_spce_info.json"
    dest_identity = workspace / "req" / "xc_spce_info.json"
    if identity.is_file() and not dest_identity.exists():
        dest_identity.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(identity, dest_identity)
        print("[seed] copied empty identity: req/xc_spce_info.json")

    removed = remove_design_docs(workspace)
    copied, kept, skipped = copy_missing(defaults, workspace / "req")
    print("[seed] workspace: %s" % workspace)
    if removed:
        print("[seed] removed: req/设计文档")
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

    config_path = workspace / "req" / "xc_spce_info.json"
    config, _error = load_config(config_path)
    print_config(config or {})
    marker = confirm_marker(workspace)
    digest = config_digest(config_path)
    already = marker.is_file() and marker.read_text(encoding="utf-8").strip() == digest
    if not args.config_confirmed and not already:
        print("[seed] confirm: 请确认当前配置是否已经修改完成。确认前不要拉工程、不要生成 change.yaml。")
        return 3

    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(digest + "\n", encoding="utf-8")
    print("[seed] confirmed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

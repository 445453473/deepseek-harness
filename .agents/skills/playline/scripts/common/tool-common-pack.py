# -*- coding: utf-8 -*-
"""Workspace content packs: fixed path, typed by directory name.

Layout:
  <workspace>/packs/<type>/
    pack.yaml
    README.md
    profile.yaml
    frameworks/
    specs/
    template/
    stage-yaml/<skill-dir>/*.yaml
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from bootstrap import skill_root, workspace_root

PACKS_DIR = "packs"
STANDARD_VERSION = 1
TYPE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
REQUIRED_FILES = ("pack.yaml", "README.md", "profile.yaml")
REQUIRED_DIRS = ("frameworks", "specs", "template", "stage-yaml")


def packs_root(workspace: Path | None = None) -> Path:
    return (workspace or workspace_root()) / PACKS_DIR


def pack_root(profile: str, workspace: Path | None = None) -> Path:
    name = str(profile or "").strip()
    if not TYPE_RE.fullmatch(name):
        raise ValueError("内容包类型无效: %s" % profile)
    return packs_root(workspace) / name


def _load_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _load_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        import yaml
    except ImportError:  # pragma: no cover
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def active_profile(workspace: Path | None = None) -> str:
    ws = workspace or workspace_root()
    change = _load_yaml(ws / "run" / "change.yaml")
    profile = str(change.get("project_profile") or "").strip()
    if profile:
        return profile
    spce = _load_json(ws / "req" / "xc_spce_info.json")
    return str(spce.get("project_profile") or "").strip()


def knowledge_root(profile: str | None = None, workspace: Path | None = None) -> Path:
    """Content pack root. Relative knowledge paths resolve here, never in the skill pack."""
    ws = workspace or workspace_root()
    name = str(profile or active_profile(ws) or "").strip()
    if not name:
        raise FileNotFoundError(
            "缺少 project_profile。先在工作区 req/xc_spce_info.json 写明类型，"
            "内容包固定放在 packs/<type>/。"
        )
    root = pack_root(name, ws)
    if not root.is_dir():
        raise FileNotFoundError(
            "内容包不存在: %s。按技能包 pack-standard/STANDARD.md 放到工作区 packs/%s/。"
            % (root, name)
        )
    return root


def profile_dir(profile: str | None = None, workspace: Path | None = None) -> Path:
    return knowledge_root(profile, workspace)


def profile_yaml_path(profile: str | None = None, workspace: Path | None = None) -> Path:
    return profile_dir(profile, workspace) / "profile.yaml"


def stage_yaml_path(skill_dir: Path, name: str, profile: str | None = None) -> Path:
    return knowledge_root(profile) / "stage-yaml" / skill_dir.name / name


FRAMEWORK_LANES = ("server", "client", "test", "shared")


def framework_lane_root(
    lane: str, profile: str | None = None, workspace: Path | None = None
) -> Path:
    """`<pack>/frameworks/<lane>/`. The pack directory is already the type."""
    name = str(lane or "").strip()
    if name not in FRAMEWORK_LANES:
        raise ValueError("framework lane 无效: %s" % lane)
    return knowledge_root(profile, workspace) / "frameworks" / name


def flatten_pack_rel(rel: str, profile: str | None = None) -> str:
    """Drop the redundant type folder under frameworks/<lane>/ and template/."""
    text = str(rel or "").replace("\\", "/").lstrip("./")
    for prefix in ("knowledge/", "kb/"):
        if text.startswith(prefix):
            text = text[len(prefix) :]
            break
    name = str(profile or active_profile() or "").strip()
    if not name:
        return text
    for lane in FRAMEWORK_LANES:
        nested = "frameworks/%s/%s/" % (lane, name)
        if text.startswith(nested):
            return "frameworks/%s/" % lane + text[len(nested) :]
        if text == "frameworks/%s/%s" % (lane, name):
            return "frameworks/%s" % lane
    nested_tpl = "template/%s/" % name
    if text.startswith(nested_tpl):
        return "template/" + text[len(nested_tpl) :]
    if text == "template/%s" % name:
        return "template"
    return text


def discover_types(workspace: Path | None = None) -> list[str]:
    root = packs_root(workspace)
    if not root.is_dir():
        return []
    found = []
    for child in sorted(root.iterdir()):
        if child.is_dir() and (child / "pack.yaml").is_file() and TYPE_RE.fullmatch(child.name):
            found.append(child.name)
    return found


def _lanes(pack: Path) -> dict:
    profile = _load_yaml(pack / "profile.yaml")
    common = profile.get("common") if isinstance(profile.get("common"), dict) else {}
    lanes = common.get("lanes") if isinstance(common.get("lanes"), dict) else profile.get("lanes")
    return lanes if isinstance(lanes, dict) else {}


def check_pack(pack: Path) -> list[str]:
    errors: list[str] = []
    if not pack.is_dir():
        return ["内容包目录不存在: %s" % pack]
    if not TYPE_RE.fullmatch(pack.name):
        errors.append("目录名必须是类型名: %s" % pack.name)
    for name in REQUIRED_FILES:
        if not (pack / name).is_file():
            errors.append("缺少 %s" % name)
    for name in REQUIRED_DIRS:
        if not (pack / name).is_dir():
            errors.append("缺少目录 %s/" % name)
    meta = _load_yaml(pack / "pack.yaml")
    pack_type = str(meta.get("type") or "").strip()
    if pack_type and pack_type != pack.name:
        errors.append("pack.yaml type=%s 与目录名 %s 不一致" % (pack_type, pack.name))
    if not pack_type:
        errors.append("pack.yaml 缺少 type")
    try:
        version = int(meta.get("standard") or 0)
    except (TypeError, ValueError):
        version = 0
    if version != STANDARD_VERSION:
        errors.append("pack.yaml standard 必须是 %s" % STANDARD_VERSION)
    profile = _load_yaml(pack / "profile.yaml")
    common = profile.get("common") if isinstance(profile.get("common"), dict) else {}
    declared = str(common.get("profile") or profile.get("profile") or "").strip()
    if declared and declared != pack.name:
        errors.append("profile.yaml profile=%s 与目录名 %s 不一致" % (declared, pack.name))
    lanes = _lanes(pack)
    server_dir = pack / "frameworks" / "server"
    if lanes.get("server", True) and not server_dir.is_dir():
        errors.append("缺少 frameworks/server/")
    if lanes.get("client"):
        client_dir = pack / "frameworks" / "client"
        if not client_dir.is_dir():
            errors.append("缺少 frameworks/client/")
    if lanes.get("test"):
        test_dir = pack / "frameworks" / "test"
        if not test_dir.is_dir():
            errors.append("缺少 frameworks/test/")
    return errors


def check_active_pack(workspace: Path | None = None) -> list[str]:
    ws = workspace or workspace_root()
    profile = active_profile(ws)
    if not profile:
        return ["req/xc_spce_info.json 缺少 project_profile"]
    return check_pack(pack_root(profile, ws))


def standard_root() -> Path:
    return skill_root() / "pack-standard"

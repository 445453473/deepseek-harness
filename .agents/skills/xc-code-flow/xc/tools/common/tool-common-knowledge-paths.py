# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-knowledge-paths
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-knowledge-paths
# @owners: tools

"""Resolve knowledge paths for the **active profile** (no hardcoded game name).

Callers should pass ``profile=`` or rely on ``change.yaml`` ``project_profile``.
Frameworks layout may differ per profile — prefer bundle fields when available.
"""
from __future__ import annotations

import re
from pathlib import Path

from bootstrap import resolve_workspace_path, workspace_root,  read_project_profile, repo_root as _repo_root
from profile_yaml import normalize_profile

_CLIENT_DEFAULT_TEMPLATE_ID = "10001"
_TEMPLATE_REF_RE = re.compile(
    r"^\s*<!--\s*@template-ref:\s*([A-Za-z0-9._-]+)\s*-->\s*$"
)


def repo_root(start: Path | None = None) -> Path:
    return _repo_root(start)


def require_profile(profile: str | None = None) -> str:
    p = (profile or read_project_profile() or "").strip()
    if not p:
        raise ValueError(
            "profile required: pass profile=… or set change.yaml project_profile"
        )
    return p


def _load_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        import yaml
    except ImportError:  # pragma: no cover - PyYAML is a project dependency
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return data if isinstance(data, dict) else {}


def _mapping(value) -> dict:
    return value if isinstance(value, dict) else {}


def _change_data(root: Path, change_yaml: Path | None = None) -> tuple[Path, dict]:
    path = change_yaml or (workspace_root() / "xtemp" / "change.yaml")
    return path, _load_yaml(path)


def _change_profile(change_path: Path, change: dict) -> str:
    value = str(change.get("project_profile") or "").strip()
    return value or (read_project_profile(change_path) or "")


def _profile_data(root: Path, profile: str) -> dict:
    if not profile:
        return {}
    return normalize_profile(
        _load_yaml(root / "xc" / "profiles" / profile / "profile.yaml")
    )


def knowledge_root(
    root: Path | None = None,
    change_yaml: Path | None = None,
) -> Path:
    """`change.yaml project_info.knowledge_root_path` → profile.knowledge_root → default."""
    r = root or repo_root()
    change_path, change = _change_data(r, change_yaml)
    raw = str(_mapping(change.get("project_info")).get("knowledge_root_path") or "").strip()
    if not raw:
        profile = _change_profile(change_path, change)
        raw = str(_profile_data(r, profile).get("knowledge_root") or "").strip()
    if not raw:
        spce = _load_yaml(workspace_root() / "doc" / "xc_spce_info.json")
        raw = str(_mapping(spce.get("project_info")).get("knowledge_root_path") or "").strip()
    raw = raw or "xc/knowledge"
    path = Path(raw)
    return path if path.is_absolute() else (r / path)


def client_code_root(
    root: Path | None = None,
    change_yaml: Path | None = None,
) -> Path:
    """`change.yaml project_info.client_code_root` → profile.client_code_root → default."""
    r = root or repo_root()
    change_path, change = _change_data(r, change_yaml)
    raw = str(_mapping(change.get("project_info")).get("client_code_root") or "").strip()
    if not raw:
        profile = _change_profile(change_path, change)
        raw = str(_profile_data(r, profile).get("client_code_root") or "").strip()
    if not raw:
        spce = _load_yaml(workspace_root() / "doc" / "xc_spce_info.json")
        raw = str(_mapping(spce.get("project_info")).get("client_code_root") or "").strip()
    raw = raw or "xcodeDev/game/client"
    path = Path(raw)
    return path if path.is_absolute() else resolve_workspace_path(raw)


def client_kb_root(
    profile: str | None = None,
    root: Path | None = None,
    change_yaml: Path | None = None,
) -> Path:
    """Client KB family root: `<knowledge>/frameworks/client/<profile>`."""
    r = root or repo_root()
    change_path, change = _change_data(r, change_yaml)
    profile_id = (profile or _change_profile(change_path, change)).strip()
    if not profile_id:
        raise ValueError("profile required: pass profile=… or set change.yaml project_profile")
    return knowledge_root(r, change_path) / "frameworks" / "client" / profile_id


def client_template_id(
    profile: str | None = None,
    root: Path | None = None,
    change_yaml: Path | None = None,
) -> str:
    """`change.yaml project_info.baseline_game_id` → legacy `template_id` → frameworks.yaml default → 10001."""
    r = root or repo_root()
    change_path, change = _change_data(r, change_yaml)
    project = _mapping(change.get("project_info"))
    value = str(project.get("baseline_game_id") or project.get("template_id") or "").strip()
    if value:
        return value
    profile_id = (profile or _change_profile(change_path, change)).strip()
    if profile_id:
        frameworks = _load_yaml(client_kb_root(profile_id, r, change_path) / "frameworks.yaml")
        for key in ("default_template_id", "template_id"):
            value = str(frameworks.get(key) or "").strip()
            if value:
                return value
    return _CLIENT_DEFAULT_TEMPLATE_ID


def client_template_dir(
    profile: str | None = None,
    template_id: str | None = None,
    root: Path | None = None,
    change_yaml: Path | None = None,
) -> Path:
    """Client KB template dir: `<knowledge>/frameworks/client/<profile>/<template_id>`."""
    r = root or repo_root()
    change_path = change_yaml or (workspace_root() / "xtemp" / "change.yaml")
    tid = (template_id or client_template_id(profile, r, change_path)).strip()
    return client_kb_root(profile, r, change_path) / tid


def resolve_template_ref(path: Path, kb_root: Path, max_depth: int = 5) -> Path:
    """Follow `<!-- @template-ref: <parent> -->` pointers inside `kb_root`."""
    current = path
    seen: set[Path] = set()
    for _ in range(max_depth):
        if not current.is_file():
            raise FileNotFoundError(str(current))
        if current in seen:
            raise ValueError("template-ref cycle: %s" % current)
        seen.add(current)
        first = ""
        for line in current.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            if line.strip():
                first = line
                break
        match = _TEMPLATE_REF_RE.match(first)
        if not match:
            return current
        parent = match.group(1)
        try:
            rel = current.relative_to(kb_root).parts
        except ValueError as exc:
            raise ValueError("card outside client kb root: %s" % current) from exc
        if len(rel) < 2:
            raise ValueError("template-ref card has no template dir: %s" % current)
        current = kb_root / parent / Path(*rel[1:])
    raise ValueError("template-ref exceeds %d levels: %s" % (max_depth, path))


def client_card_path(
    rel_path: str,
    profile: str | None = None,
    template_id: str | None = None,
    root: Path | None = None,
    change_yaml: Path | None = None,
) -> Path:
    """Resolve a client card path and follow `@template-ref` to real content."""
    r = root or repo_root()
    change_path = change_yaml or (workspace_root() / "xtemp" / "change.yaml")
    card = client_template_dir(profile, template_id, r, change_path) / rel_path
    return resolve_template_ref(card, client_kb_root(profile, r, change_path))


_CLIENT_RESOURCE_KINDS = {"assets", "assets_meta", "fgui"}


def _client_resource_path(client_root: Path, kind: str, template_id: str) -> Path:
    if kind == "assets":
        return client_root / "assets" / template_id
    if kind == "assets_meta":
        return client_root / "assets" / (template_id + ".meta")
    if kind == "fgui":
        return client_root / "fgui_game" / ("fgui_game_" + template_id)
    raise ValueError("unknown client resource kind: %s" % kind)


def _client_resource_exists(path: Path, kind: str) -> bool:
    return path.is_file() if kind == "assets_meta" else path.is_dir()


def client_resource_template_id(
    kind: str,
    template_id: str | None = None,
    root: Path | None = None,
    change_yaml: Path | None = None,
) -> str:
    """Pick `<template_id>` for a client resource; missing resource falls back to 10001."""
    if kind not in _CLIENT_RESOURCE_KINDS:
        raise ValueError("unknown client resource kind: %s" % kind)
    r = root or repo_root()
    change_path = change_yaml or (workspace_root() / "xtemp" / "change.yaml")
    preferred = (template_id or client_template_id(root=r, change_yaml=change_path)).strip()
    client_root = client_code_root(r, change_path)
    for candidate in (preferred, _CLIENT_DEFAULT_TEMPLATE_ID):
        if candidate and _client_resource_exists(
            _client_resource_path(client_root, kind, candidate), kind
        ):
            return candidate
    return _CLIENT_DEFAULT_TEMPLATE_ID


def client_asset_source(
    template_id: str | None = None,
    root: Path | None = None,
    change_yaml: Path | None = None,
) -> dict:
    """Resolve source `assets/<template_id>` + `<template_id>.meta`, each with 10001 fallback."""
    r = root or repo_root()
    change_path = change_yaml or (workspace_root() / "xtemp" / "change.yaml")
    client_root = client_code_root(r, change_path)
    asset_tid = client_resource_template_id("assets", template_id, r, change_path)
    meta_tid = client_resource_template_id("assets_meta", asset_tid, r, change_path)
    return {
        "template_id": asset_tid,
        "dir": _client_resource_path(client_root, "assets", asset_tid),
        "meta_template_id": meta_tid,
        "meta": _client_resource_path(client_root, "assets_meta", meta_tid),
    }


def client_fgui_source(
    template_id: str | None = None,
    root: Path | None = None,
    change_yaml: Path | None = None,
) -> dict:
    """Resolve source `fgui_game_<template_id>` with 10001 fallback."""
    r = root or repo_root()
    change_path = change_yaml or (workspace_root() / "xtemp" / "change.yaml")
    client_root = client_code_root(r, change_path)
    fgui_tid = client_resource_template_id("fgui", template_id, r, change_path)
    return {
        "template_id": fgui_tid,
        "dir": _client_resource_path(client_root, "fgui", fgui_tid),
    }


def client_template_sources(
    root: Path | None = None,
    change_yaml: Path | None = None,
) -> dict:
    """One-stop client template resource resolution for a run."""
    r = root or repo_root()
    change_path = change_yaml or (workspace_root() / "xtemp" / "change.yaml")
    tid = client_template_id(root=r, change_yaml=change_path)
    return {
        "template_id": tid,
        "assets": client_asset_source(tid, r, change_path),
        "fgui": client_fgui_source(tid, r, change_path),
    }


def template_dir(profile: str | None = None, root: Path | None = None) -> Path:
    r = root or repo_root()
    return knowledge_root(r) / "template" / require_profile(profile)


def code_implement_dir(profile: str | None = None, root: Path | None = None) -> Path:
    return template_dir(profile, root) / "code-implement"


_DEFAULT_CI_LANE = "server"  # code-implement 当前仅逻辑侧落地；客户端落地前默认按 server 解析


def _lane_aware(base: Path, lane: str | None, *parts: str) -> Path:
    """先试 `base/<lane>/*parts`，找不到则退回扁平 `base/*parts`（向后兼容未拆 lane 的 profile）。"""
    lane = lane or _DEFAULT_CI_LANE
    laned = base / lane
    for p in parts:
        laned = laned / p
    if laned.is_file():
        return laned
    flat = base
    for p in parts:
        flat = flat / p
    return flat


def domain_cards_map_path(
    profile: str | None = None, root: Path | None = None, lane: str | None = None
) -> Path:
    return _lane_aware(
        code_implement_dir(profile, root) / "pack", lane, "domain_cards_map.yaml"
    )


def id_registry_path(
    profile: str | None = None, root: Path | None = None, lane: str | None = None
) -> Path:
    return _lane_aware(
        code_implement_dir(profile, root) / "series", lane, "id_registry.yaml"
    )


def blood_flow_card_path(
    profile: str | None = None, root: Path | None = None, lane: str | None = None
) -> Path:
    return _lane_aware(
        code_implement_dir(profile, root) / "pack", lane, "tpl-ci-blood-flow-vs-xz.md"
    )


def task_card_template_path(
    profile: str | None = None, root: Path | None = None, lane: str | None = None
) -> Path:
    return _lane_aware(
        code_implement_dir(profile, root) / "templates", lane, "task_card.yaml"
    )


def frameworks_base(profile: str | None = None, root: Path | None = None) -> Path:
    """Best-effort frameworks base; override via bundle domain_pack_dir when possible.

    Convention: frameworks/server/<profile>/base  (e.g. game-mahjong).
    """
    r = root or repo_root()
    p = require_profile(profile)
    return r / "xc/knowledge/frameworks/server" / p / "base"


def domain_cards_dir(profile: str | None = None, root: Path | None = None) -> Path:
    return frameworks_base(profile, root) / "mahs"


# 历史短卡 id → 规范名 fw-mah-*-short（W1）；解析时兼容旧 Task Card / 旧 map
_CARD_ID_ALIASES = {
    "frame-readonly": "fw-mah-frame-readonly-short",
    "frame-readonly-short": "fw-mah-frame-readonly-short",
    "step-no-send": "fw-mah-step-no-send-short",
    "step-no-send-short": "fw-mah-step-no-send-short",
    "naming-layer": "fw-mah-naming-layer-short",
    "naming-layer-short": "fw-mah-naming-layer-short",
    "inherit-priority-short": "fw-mah-inherit-priority-short",
    "architecture-short": "fw-mah-architecture-short",
    "stub-layer-short": "fw-mah-stub-layer-short",
    "proto-short": "fw-mah-proto-short",
    "mid-state-short": "fw-mah-mid-state-short",
    "context-short": "fw-mah-context-short",
    "logic-short": "fw-mah-logic-short",
    "data-config-short": "fw-mah-data-config-short",
    "api-signatures-short": "fw-mah-api-signatures-short",
    "step-types-short": "fw-mah-step-types-short",
    "tile-encode-short": "fw-mah-tile-encode-short",
    "fantype-short": "fw-mah-fantype-short",
    "algorithm-short": "fw-mah-algorithm-short",
    "cmake-short": "fw-mah-cmake-short",
    "common-mistakes-short": "fw-mah-common-mistakes-short",
    "symbol-index-short": "fw-mah-symbol-index-short",
    "full/fantype-full": "fw-mah-fantype-full",
    "fantype-full": "fw-mah-fantype-full",
    "full/algorithm-full": "fw-mah-algorithm-full",
    "algorithm-full": "fw-mah-algorithm-full",
}


def resolve_card_file(
    card_id: str, profile: str | None = None, root: Path | None = None
) -> Path:
    """card_id like 'proto-short' or 'fw-mah-proto-short' → base/mahs file."""
    name = card_id.strip()
    if name.endswith(".md"):
        name = name[: -len(".md")]
    name = _CARD_ID_ALIASES.get(name, name)
    cards = domain_cards_dir(profile, root)
    candidate = cards / f"{name}.md"
    if candidate.exists():
        return candidate
    # 兼容：未写 fw-mah- 前缀
    if not name.startswith("fw-mah-"):
        alt = cards / f"fw-mah-{name}.md"
        if alt.exists():
            return alt
    return candidate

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

from pathlib import Path

from bootstrap import read_project_profile, repo_root as _repo_root, xflow_xc


def repo_root(start: Path | None = None) -> Path:
    return _repo_root(start)


def require_profile(profile: str | None = None) -> str:
    p = (profile or read_project_profile() or "").strip()
    if not p:
        raise ValueError(
            "profile required: pass profile=… or set change.yaml project_profile"
        )
    return p


def template_dir(profile: str | None = None, root: Path | None = None) -> Path:
    return xflow_xc(root) / "knowledge" / "template" / require_profile(profile)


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
    p = require_profile(profile)
    return xflow_xc(root) / "knowledge" / "frameworks" / "server" / p / "base"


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

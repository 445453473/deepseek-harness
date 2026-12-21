# -*- coding: utf-8 -*-
"""Feature rule pack helpers. Business values come from 1-sources/feature-rules/<feature>.yaml."""
from __future__ import annotations

from typing import Any


def source(model: Any, feature: str) -> dict[str, Any]:
    return dict((getattr(model, "feature_rules", {}) or {}).get(feature) or {})


def rules(model: Any, feature: str) -> dict[str, Any]:
    return dict(source(model, feature).get("rules") or {})


def actions(model: Any, feature: str) -> dict[str, dict[str, Any]]:
    return dict(rules(model, feature).get("actions") or {})


def action_label(model: Any, feature: str, key: str) -> str:
    return str((actions(model, feature).get(str(key)) or {}).get("label") or key)


def action_key(model: Any, feature: str, label: str) -> str:
    text = str(label or "").strip()
    for key, meta in actions(model, feature).items():
        if str(meta.get("label") or "") == text:
            return str(key)
    return text


def mode_label(model: Any, feature: str, key: str) -> str:
    return str((rules(model, feature).get("modes") or {}).get(str(key)) or key)






def mode_tokens(model: Any, feature: str) -> dict[str, str]:
    return dict((rules(model, feature).get("case_id") or {}).get("mode_tokens") or {})


def mode_from_case_id(model: Any, feature: str, case_id: str) -> str:
    parts = str(case_id or "").split("-")
    tokens = mode_tokens(model, feature)
    for part in parts:
        if part in tokens:
            return str(tokens[part])
    return ""


def quality(model: Any, feature: str) -> dict[str, Any]:
    return dict(rules(model, feature).get("quality") or {})


def assertion(model: Any, feature: str) -> dict[str, Any]:
    return dict(rules(model, feature).get("assertion") or {})


def filters(model: Any, feature: str) -> dict[str, dict[str, Any]]:
    return {str(x.get("case_id")): dict(x) for x in rules(model, feature).get("filters") or []}


def conflicts(model: Any, feature: str) -> dict[str, dict[str, Any]]:
    return {str(x.get("case_id")): dict(x) for x in rules(model, feature).get("conflicts") or []}


def schema(model: Any, feature: str) -> dict[str, Any]:
    return dict(rules(model, feature).get("schema") or {})


def display_name(model: Any, feature: str) -> str:
    return str(rules(model, feature).get("display_name") or feature)


def exit_action_type(model: Any, feature: str) -> int:
    return int(assertion(model, feature).get("exit_action_type") or 100)

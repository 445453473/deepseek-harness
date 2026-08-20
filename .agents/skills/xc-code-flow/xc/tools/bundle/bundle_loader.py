#!/usr/bin/env python3
"""
Generic bundle loader utilities for management-layer tools.

This module provides category-agnostic helpers for:
- loading bundle.yaml
- normalizing doc entries
- resolving selected items and aliases
- expanding dependencies
- computing phase execution order

Layout-agnostic: callers resolve `bundle_path` (DSH skill `xc/knowledge/...` or
xc-flow `.xflow/xc/knowledge/...`) via `tools/common/bootstrap.py` before calling in.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set

try:
    import yaml
except ImportError:  # pragma: no cover - optional dependency
    yaml = None


def ensure_yaml_available() -> None:
    if yaml is None:
        raise RuntimeError("PyYAML is required to parse bundle.yaml")


def normalize_doc(doc: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(doc)
    normalized.setdefault("selection_aliases", [])
    normalized.setdefault("depends_on", [])
    normalized.setdefault("summary", "")
    normalized.setdefault("execution", {})
    return normalized


def _resolve_template_variants(bundle_dir: Path, doc: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(doc)
    template = normalized.get("template")
    extract_template = normalized.get("extract_template")
    publish_template = normalized.get("publish_template")

    normalized["extract_template"] = extract_template
    normalized["publish_template"] = publish_template
    normalized["template"] = publish_template or extract_template or template
    return normalized


def _resolve_template_path(bundle_dir: Path, template_path: Optional[str]) -> Optional[str]:
    if not template_path:
        return None
    return str((bundle_dir / template_path).as_posix())


def get_doc_template_path(
    bundle: Dict[str, Any],
    doc: Dict[str, Any],
    *,
    purpose: str = "publish",
) -> Optional[str]:
    bundle_dir = Path(bundle["bundle"]).parent
    purpose_key = {
        "extract": "extract_template",
        "publish": "publish_template",
        "default": "template",
    }.get(purpose, purpose)

    template_path = doc.get(purpose_key)
    if template_path is None and purpose_key != "template":
        template_path = doc.get("template")
    return _resolve_template_path(bundle_dir, template_path)


def enrich_selected_docs_with_templates(
    bundle: Dict[str, Any],
    selected_items: Dict[str, Any],
) -> Dict[str, Any]:
    enriched_docs: List[Dict[str, Any]] = []
    bundle_dir = Path(bundle["bundle"]).parent
    for doc in selected_items.get("docs", []):
        enriched_doc = dict(doc)
        enriched_doc["extract_template_path"] = get_doc_template_path(bundle, doc, purpose="extract")
        enriched_doc["publish_template_path"] = get_doc_template_path(bundle, doc, purpose="publish")
        enriched_doc["template_path"] = get_doc_template_path(bundle, doc, purpose="default")
        # 两遍法：第一遍（enumerate）使用的编号清单模板，路径相对 bundle 目录解析
        enriched_doc["enumerate_template_path"] = _resolve_template_path(
            bundle_dir, doc.get("enumerate_template")
        )
        enriched_doc["enumerate_publish_path"] = _resolve_template_path(
            bundle_dir, doc.get("enumerate_publish")
        )
        enriched_docs.append(enriched_doc)

    enriched = dict(selected_items)
    enriched["docs"] = enriched_docs
    return enriched


def load_bundle_file(
    bundle_path: Path,
    *,
    profile: str,
    stage: str,
    main_artifact: str,
    report_artifact: str,
    id_key: str,
) -> Dict[str, Any]:
    ensure_yaml_available()
    data = yaml.safe_load(bundle_path.read_text(encoding="utf-8")) or {}
    bundle_dir = bundle_path.parent
    docs = [_resolve_template_variants(bundle_dir, normalize_doc(doc)) for doc in data.get("docs", [])]
    validation = data.get("validation", {}) or {}

    for doc in docs:
        if id_key not in doc:
            raise KeyError(f"bundle 文档缺少唯一标识字段 {id_key}: {doc}")

    return {
        "version": data.get("version", 1),
        "profile": data.get("profile", profile),
        "stage": data.get("stage", stage),
        "main_artifact": data.get("main_artifact", main_artifact),
        "report_artifact": data.get("report_artifact", report_artifact),
        "default_inputs": data.get("default_inputs", {}) or {},
        "validation": validation,
        "execution_plan": data.get("execution_plan"),
        "docs": docs,
        "templates": [_resolve_template_path(bundle_dir, doc.get("template")) for doc in docs if doc.get("template")],
        "extract_templates": [
            _resolve_template_path(bundle_dir, doc.get("extract_template"))
            for doc in docs
            if doc.get("extract_template")
        ],
        "publish_templates": [
            _resolve_template_path(bundle_dir, doc.get("publish_template"))
            for doc in docs
            if doc.get("publish_template")
        ],
        "checklists": validation.get("checklists", []),
        "rules": validation.get("rules", []),
        "bundle": str(bundle_path.as_posix()),
        "source": "bundle",
    }


def _doc_lookup(bundle: Dict[str, Any], *, id_key: str) -> Dict[str, Dict[str, Any]]:
    return {doc[id_key]: doc for doc in bundle.get("docs", [])}


def _match_doc_id(bundle: Dict[str, Any], raw_value: str, *, id_key: str) -> Optional[str]:
    value = raw_value.strip()
    if not value:
        return None

    for doc in bundle.get("docs", []):
        if doc.get(id_key) == value:
            return value
        if value in doc.get("selection_aliases", []):
            return doc.get(id_key)
    return None


def _expand_dependencies(doc_ids: Iterable[str], lookup: Dict[str, Dict[str, Any]]) -> List[str]:
    resolved: List[str] = []
    visited: Set[str] = set()

    def visit(doc_id: str) -> None:
        if doc_id in visited:
            return
        visited.add(doc_id)
        doc = lookup.get(doc_id)
        if doc is None:
            raise KeyError(f"bundle 中不存在条目: {doc_id}")
        for dep in doc.get("depends_on", []):
            visit(dep)
        resolved.append(doc_id)

    for item in doc_ids:
        visit(item)
    return resolved


def _has_meaningful_content(file_path: str, spec_dir: str = None) -> bool:
    """检查文件是否存在且有实质内容（超过100字符且不全是占位符）"""
    if not os.path.exists(file_path):
        return False
    try:
        content = open(file_path, 'r', encoding='utf-8').read()
        # 有实质内容：超过100字符，且前200字符内没有大量 ?
        if len(content) > 100 and content[:200].count('?') < 5:
            return True
    except Exception:
        pass
    return False


def _resolve_auto_enable(bundle: Dict[str, Any], *, id_key: str, spec_dir: str = None) -> List[str]:
    """
    自动判断文档是否应该启用。

    扫描所有 enabled_by_default: false 的文档：
    - 如果配置了 auto_enable.enabled: true，则检查其 input_files
    - 对于 input_files 中指向 .xflow/xc/xtemp/{module}/spec_* 的文件，检查是否存在且有实质内容
    - 如果有实质内容的 spec 文件存在，自动将其 enabled_by_default 设为 True
    - 返回被自动启用的 doc_id 列表

    spec_dir: .xflow/xc/xtemp/{module} 目录的绝对路径，用于解析 input_files 中的相对路径
    """
    auto_enabled_docs = []

    for doc in bundle.get("docs", []):
        if doc.get("enabled_by_default", False):
            continue  # 已经启用，跳过

        auto_enable = doc.get("auto_enable", {})
        if not auto_enable.get("enabled", False):
            continue

        input_files = doc.get("input_files", [])
        has_meaningful_input = False

        for f in input_files:
            f_str = str(f)
            # 匹配 .xflow/xc/xtemp/{module}/spec_* 路径或直接的 spec_ 前缀文件
            if "spec_" not in f_str and "/spec" not in f_str:
                continue

            # 尝试多种路径解析方式
            possible_paths = [f_str]
            if spec_dir:
                # 相对于 bundle 目录解析
                bundle_dir = os.path.dirname(bundle.get("bundle", ""))
                possible_paths.append(os.path.join(bundle_dir, f_str))
                # 也尝试相对于 spec_dir
                possible_paths.append(os.path.join(spec_dir, os.path.basename(f_str)))

            for path in possible_paths:
                if _has_meaningful_content(path, spec_dir):
                    has_meaningful_input = True
                    break

            if has_meaningful_input:
                break

        if has_meaningful_input:
            doc["enabled_by_default"] = True
            auto_enabled_docs.append(doc.get(id_key))

    return auto_enabled_docs


def _topo_sort_doc_ids(doc_ids: Iterable[str], lookup: Dict[str, Dict[str, Any]]) -> List[str]:
    requested = list(dict.fromkeys(doc_ids))
    requested_set = set(requested)
    ordered_seed = sorted(
        requested,
        key=lambda doc_id: lookup.get(doc_id, {}).get("execution", {}).get("priority", 9999),
    )
    resolved: List[str] = []
    visited: Set[str] = set()
    visiting: Set[str] = set()

    def visit(doc_id: str) -> None:
        if doc_id in visited:
            return
        if doc_id in visiting:
            raise ValueError(f"检测到循环依赖: {doc_id}")
        visiting.add(doc_id)
        doc = lookup.get(doc_id)
        if doc is None:
            raise KeyError(f"bundle 中不存在条目: {doc_id}")
        deps = [dep for dep in doc.get("depends_on", []) if dep in requested_set]
        deps = sorted(
            deps,
            key=lambda dep_id: lookup.get(dep_id, {}).get("execution", {}).get("priority", 9999),
        )
        for dep in deps:
            visit(dep)
        visiting.remove(doc_id)
        visited.add(doc_id)
        resolved.append(doc_id)

    for doc_id in ordered_seed:
        visit(doc_id)
    return resolved


def build_phase_execution_order(
    bundle: Dict[str, Any],
    *,
    id_key: str,
    selected_doc_ids: Optional[Iterable[str]] = None,
) -> List[Dict[str, Any]]:
    selected = set(selected_doc_ids or [doc[id_key] for doc in bundle.get("docs", [])])
    lookup = _doc_lookup(bundle, id_key=id_key)
    execution_plan = bundle.get("execution_plan") or {}
    phases = execution_plan.get("phases", [])

    if phases:
        ordered_phases: List[Dict[str, Any]] = []
        for phase in phases:
            phase_docs = [doc_id for doc_id in phase.get("docs", []) if doc_id in selected]
            if not phase_docs:
                continue
            ordered_docs = _topo_sort_doc_ids(phase_docs, lookup)
            ordered_phases.append(
                {
                    "phase_id": phase.get("phase_id"),
                    "description": phase.get("description", ""),
                    "mode": phase.get("mode", "sequential"),
                    "docs": ordered_docs,
                    # 两遍法元数据：output_kind 区分本 phase 是「只起号」还是「出全文」，
                    # registry 描述编号清单的碎片/合并产物。加载器只透传，语义由业务 Skill 解释。
                    "output_kind": phase.get("output_kind", "full"),
                    "registry": phase.get("registry"),
                }
            )
        return ordered_phases

    remaining = _topo_sort_doc_ids(selected, lookup)
    return [
        {
            "phase_id": "default",
            "description": "Fallback execution order derived from depends_on and execution priority.",
            "mode": "sequential",
            "docs": remaining,
            "output_kind": "full",
            "registry": None,
        }
    ]


def resolve_selected_items(
    bundle: Dict[str, Any],
    *,
    id_key: str,
    selected: Optional[str] = None,
    auto_enable: bool = True,
    spec_dir: Optional[str] = None,
) -> Dict[str, Any]:
    lookup = _doc_lookup(bundle, id_key=id_key)

    # 自动启用逻辑：扫描 input_files，有实质内容时自动启用
    auto_enabled = []
    if auto_enable:
        auto_enabled = _resolve_auto_enable(bundle, id_key=id_key, spec_dir=spec_dir)

    if not selected:
        requested = [doc[id_key] for doc in bundle.get("docs", []) if doc.get("enabled_by_default", False)]
    else:
        requested = []
        invalid = []
        for raw in selected.split(","):
            matched = _match_doc_id(bundle, raw, id_key=id_key)
            if matched is None:
                invalid.append(raw.strip())
            else:
                requested.append(matched)
        if invalid:
            available = [doc[id_key] for doc in bundle.get("docs", [])]
            raise ValueError(f"未命中的条目: {invalid}；可选值: {available}")

    expanded = _expand_dependencies(requested, lookup)
    requested_set = set(requested)
    auto_included = [doc_id for doc_id in expanded if doc_id not in requested_set]

    phase_order = build_phase_execution_order(bundle, id_key=id_key, selected_doc_ids=expanded)
    selected_docs = [lookup[doc_id] for doc_id in expanded]

    return {
        "requested": requested,
        "resolved": expanded,
        "auto_included": auto_included,
        "auto_enabled": auto_enabled,
        "docs": selected_docs,
        "phase_order": phase_order,
    }

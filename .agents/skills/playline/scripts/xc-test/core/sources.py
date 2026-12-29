# -*- coding: utf-8 -*-
"""Source Adapter 调度：跑各 adapter，写 1-sources/* 与 inputs.lock.json。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from adapters import arch as arch_adapter
from adapters import assets as assets_adapter
from adapters import feature_rules as feature_rules_adapter
from adapters import format as format_adapter
from adapters import kb as kb_adapter
from adapters import spec as spec_adapter
from core import artifacts, module as module_adapter, paths, registry
from core.model import SourceModel

PARSER_VERSIONS = {
    "module": module_adapter.__dict__.get("PARSER_VERSION", "1"),
    "format": format_adapter.PARSER_VERSION,
    "spec": spec_adapter.PARSER_VERSION,
    "arch": arch_adapter.PARSER_VERSION,
    "kb": kb_adapter.PARSER_VERSION,
    "feature_rules": feature_rules_adapter.PARSER_VERSION,
    "assets": "1",
}


def load(module: str, *, change: str | None = None, seed: Path | None = None,
         write: bool = True, with_format: bool = True) -> tuple[SourceModel, list[str]]:
    info = module_adapter.build_module_info(module, change)
    _require_arch_for_fan(module, info.features)
    problems: list[str] = []

    spec_doc = spec_adapter.parse(module)
    if spec_doc.get("status") == "error":
        problems.append("spec: %s" % spec_doc.get("reason", "brief 解析失败"))
    requirements, settlement_defs = spec_adapter.to_model(spec_doc)

    arch_doc = arch_adapter.parse(module)
    config_keys, fans, flow, doubling_items = arch_adapter.to_model(arch_doc)

    kb_doc, kb_cases, kb_problems = kb_adapter.parse(
        info.base, info.features, module=module, modes=info.modes, players=info.players,
        fan_names={str(f.name) for f in fans if f.name})
    kb_doc = dict(kb_doc)
    kb_doc["cases"] = [case.__dict__ for case in kb_cases]
    problems.extend(kb_problems)

    feature_rules: dict[str, Any] = {}
    for feature in info.features:
        try:
            feature_rules[feature] = feature_rules_adapter.load(info.base, feature, module)
        except (FileNotFoundError, ValueError) as exc:
            problems.append("feature_rules/%s: %s" % (feature, exc))

    assets_doc = assets_adapter.parse(module, info.target_game, info.players[0])
    if assets_doc.get("status") != "ok":
        problems.append("assets: %s" % assets_doc.get("reason", "game def 缺失"))
    problems.extend("assets: %s" % p for p in assets_adapter.arch_consistency(assets_doc, config_keys))

    format_doc: dict[str, Any] = {"schema_version": format_adapter.SCHEMA, "status": "skipped"}
    if with_format:
        commit = format_adapter.pinned_commit(module)
        format_doc = format_adapter.sync(module, commit=commit, seed=seed, write=write)

    model = SourceModel(
        module=info,
        spec=spec_doc,
        arch=arch_doc,
        kb=kb_doc,
        format=format_doc,
        assets=assets_doc,
        requirements=requirements,
        settlement_defs=settlement_defs,
        config_keys=config_keys,
        fans=fans,
        flow=flow,
        doubling_items=doubling_items,
        kb_cases=kb_cases,
        kb_extends=kb_doc.get("extends"),
        feature_rules=feature_rules,
    )

    if write:
        _write_sources(module, model)
        _write_lock(module, model)
    return model, problems


def _write_sources(module: str, model: SourceModel) -> None:
    out = paths.sources_dir(module)
    artifacts.write_yaml(out / "module.yaml", {
        "schema_version": "xflow-source-module",
        **model.module.as_dict(),
    })
    if model.format.get("status") != "skipped":
        artifacts.write_yaml(out / "format.yaml", model.format)
    artifacts.write_yaml(out / "spec.yaml", model.spec)
    artifacts.write_yaml(out / "arch.yaml", model.arch)
    artifacts.write_yaml(out / "kb.yaml", model.kb)
    artifacts.write_yaml(out / "assets.yaml", model.assets)
    for feature, doc in model.feature_rules.items():
        feature_rules_adapter.write(module, doc)
    from core import kb_catalog
    kb_catalog.write(module)
    from core.pipeline import ladder_list
    artifacts.write_yaml(out / "ladder.yaml", ladder_list.build_ladder())
    artifacts.write_yaml(out / "taxonomy.yaml", ladder_list.taxonomy_doc())


def _input_paths(module: str, model: SourceModel) -> list[Path]:
    files = [
        paths.ROOT / model.module.change_path,
        paths.PROFILES / model.module.profile / "profile.yaml",
    ]
    files.extend(spec_adapter.input_files(module))
    files.extend(arch_adapter.input_files(module, model.module.features))
    files.extend(kb_adapter.input_files(model.module.base, model.module.features, module))
    for feature in model.module.features:
        files.extend(feature_rules_adapter.input_files(model.module.base, feature, model.module.module))
    files.extend(assets_adapter.input_files(model.module.players[0], model.module.target_game))
    files.extend(format_adapter.input_files(module))
    ladder = paths.ladder_common_dir()
    files.extend(p for p in (ladder / n for n in (
        "ladder-list.md", "taxonomy.md", "req-coverage.md",
        "fan-stages.md", "operation-stages.md")) if p.is_file())
    from core import type_plugins

    vocab = paths.KB_ROOT / "_common" / type_plugins.fan_name() / "composition-vocab.md"
    if vocab.is_file():
        files.append(vocab)
    return files


def _write_lock(module: str, model: SourceModel) -> None:
    files = _input_paths(module, model)
    lock = {
        "schema_version": "xflow-inputs-lock",
        "module": module,
        "format_commit": str(model.format.get("commit") or ""),
        "sources": artifacts.hash_map(files, paths.ROOT),
        "parser_versions": PARSER_VERSIONS,
        "generated_at": artifacts.now_iso(),
    }
    artifacts.write_json(paths.inputs_lock_path(module), lock)


def _require_arch_for_fan(module: str, features: list[str]) -> None:
    """已启用插件的 contract 硬依赖（插件钩子 require_arch）：缺失即失败。"""
    for feature in features:
        typ = registry.feature_type().get(feature)
        if typ:
            registry.call_hook(typ, "require_arch", module)


def load_model_from_sources(module: str) -> SourceModel:
    """下游只读 1-sources/*.yaml 重建模型，不重新解析上游。"""
    from core.model import (ConfigKey, DoublingItem, FanDef, FlowDef, KbCase,
                            ModuleInfo, Requirement, SettlementDef)

    out = paths.sources_dir(module)
    required = ["module.yaml", "spec.yaml", "arch.yaml", "kb.yaml", "assets.yaml"]
    missing = [name for name in required if not (out / name).is_file()]
    if missing:
        raise FileNotFoundError("1-sources 产物缺失: %s（请先跑 sources --write）" % missing)
    module_doc = artifacts.read_yaml(out / "module.yaml")
    module_doc.pop("schema_version", None)
    module_doc.pop("parsed_at", None)
    info = ModuleInfo(**module_doc)
    _require_arch_for_fan(module, info.features)
    spec_doc = artifacts.read_yaml(out / "spec.yaml")
    arch_doc = artifacts.read_yaml(out / "arch.yaml")
    for feature in info.features:
        typ = registry.feature_type().get(feature)
        probs = registry.call_hook(typ, "arch_doc_problems", arch_doc, default=[]) if typ else []
        if probs:
            raise module_adapter.InputError("；".join(probs))
    kb_doc = artifacts.read_yaml(out / "kb.yaml")
    requirements = [Requirement(**x) for x in spec_doc.get("requirements") or []]
    fmt_doc = (artifacts.read_yaml(out / "format.yaml")
               if (out / "format.yaml").is_file() else {"status": "absent"})
    assets_doc = artifacts.read_yaml(out / "assets.yaml")
    # 多 feature：只读 canonical feature-rules/<feature>.yaml
    feature_rules: dict[str, Any] = {}
    rules_dir = out / "feature-rules"
    if rules_dir.is_dir():
        for path in sorted(rules_dir.glob("*.yaml")):
            doc = artifacts.read_yaml(path) or {}
            if doc.get("feature"):
                feature_rules[str(doc["feature"])] = doc
    return SourceModel(
        module=info,
        spec=spec_doc,
        arch=arch_doc,
        kb=kb_doc,
        format=fmt_doc,
        assets=assets_doc,
        requirements=requirements,
        settlement_defs=[SettlementDef(**x) for x in spec_doc.get("settlement_defs") or []],
        config_keys=[ConfigKey(**x) for x in arch_doc.get("config_keys") or []],
        fans=[FanDef(**x) for x in arch_doc.get("fans") or []],
        flow=[FlowDef(**x) for x in arch_doc.get("flow") or []],
        doubling_items=[DoublingItem(**x) for x in arch_doc.get("doubling_items") or []],
        kb_cases=[KbCase(**x) for x in kb_doc.get("cases") or []],
        kb_extends=kb_doc.get("extends"),
        feature_rules=feature_rules,
    )


def check_drift(module: str) -> list[str]:
    """--check：源文件 sha256 与 lock 不一致即漂移。"""
    lock_path = paths.inputs_lock_path(module)
    if not lock_path.is_file():
        return ["inputs.lock.json 缺失，请先跑 sources --write"]
    lock = artifacts.read_json(lock_path)
    recorded: dict[str, str] = lock.get("sources") or {}
    drift: list[str] = []
    for rel, digest in recorded.items():
        path = paths.ROOT / rel
        if not path.is_file():
            drift.append("源文件缺失: %s" % rel)
            continue
        actual = "sha256:" + artifacts.sha256_file(path)
        if actual != digest:
            drift.append("源文件漂移: %s" % rel)
    recorded_versions = lock.get("parser_versions") or {}
    if recorded_versions and recorded_versions != PARSER_VERSIONS:
        changed = sorted(k for k in set(recorded_versions) | set(PARSER_VERSIONS)
                         if recorded_versions.get(k) != PARSER_VERSIONS.get(k))
        drift.append("parser 版本漂移: %s（重跑 sources --write）" % ",".join(changed))
    if not drift:
        fmt = lock.get("format_commit") or ""
        fmt_yaml = paths.sources_dir(module) / "format.yaml"
        if fmt and fmt_yaml.is_file():
            doc = artifacts.read_yaml(fmt_yaml) or {}
            if str(doc.get("commit") or "") != fmt:
                drift.append("format commit 漂移: %s != %s" % (doc.get("commit"), fmt))
    return drift

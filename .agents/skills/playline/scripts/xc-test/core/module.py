# -*- coding: utf-8 -*-
"""ModuleAdapter：change.yaml / profile / test-config → ModuleInfo。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from adapters import feature_rules as feature_rules_adapter
from core import artifacts, paths, registry
from core.model import ModuleInfo


class InputError(RuntimeError):
    """输入/配置错误（exit 2）。"""


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return artifacts.read_yaml(path) or {}


def find_change(module: str, explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit)
        if not path.is_absolute():
            path = paths.resolve_data(path)
        if not path.is_file():
            raise InputError("change.yaml 不存在: %s" % path)
        return path
    local = paths.module_dir(module) / "change.yaml"
    if local.is_file():
        return local
    if paths.CHANGE.is_file():
        return paths.CHANGE
    raise InputError("找不到 change.yaml（--change / <module>/change.yaml / run/change.yaml 均缺失）")


def load_change(module: str, explicit: str | None = None) -> tuple[Path, dict[str, Any]]:
    path = find_change(module, explicit)
    doc = _load_yaml(path)
    info = doc.get("game_info") or {}
    game_id = str(info.get("game_id") or "").strip()
    if not game_id:
        raise InputError("change.yaml 缺少 game_info.game_id: %s" % path)
    if game_id != str(module):
        raise InputError("game_info.game_id=%s 与 --module=%s 不一致" % (game_id, module))
    return path, doc


def resolve_base(doc: dict[str, Any], *, module: str | None = None) -> tuple[str, str]:
    """测试 KB 基座唯一来源：change.yaml project_info.baseline_game_id；不接受覆盖或回退。"""
    if module:
        cfg_path = paths.module_test_config(module)
        if cfg_path.is_file() and "base" in (artifacts.read_yaml(cfg_path) or {}):
            raise InputError("test-config.base 已禁用：测试基座只由 change.yaml "
                             "project_info.baseline_game_id 决定（%s）" % cfg_path)
    project = doc.get("project_info") or {}
    baseline = str(project.get("baseline_game_id") or "").strip()
    if baseline:
        return baseline, "baseline_game_id"
    raise InputError("change.yaml 缺少 project_info.baseline_game_id，无法确定测试基座")


def load_profile_name(doc: dict[str, Any]) -> str:
    profile = str(doc.get("project_profile") or "").strip()
    if not profile:
        raise InputError("change.yaml 缺少 project_profile")
    return profile


def load_profile(profile: str) -> dict[str, Any]:
    path = paths.PROFILES / profile / "profile.yaml"
    if not path.is_file():
        raise InputError("profile 不存在: %s" % path)
    return artifacts.read_yaml(path) or {}


def _base_test_config(base: str) -> dict[str, Any]:
    path = paths.base_test_config(base)
    if not path.is_file():
        raise InputError("base_kb_missing: 基座 test-config 缺失 %s" % path)
    return artifacts.read_yaml(path) or {}


def _module_test_config(module: str) -> dict[str, Any]:
    path = paths.module_test_config(module)
    legacy = paths.module_test_config_legacy(module)
    if not path.is_file() and legacy.is_file():
        raise InputError("发现旧落点 %s：请迁到 %s 后再跑" % (legacy, path))
    if not path.is_file():
        raise InputError(
            "module test-config 缺失: %s（模块需在 blueprint/test/test-config.yaml 显式声明 "
            "features/players/cai_shen_modes，不再静默回退基座配置）" % path)
    doc = artifacts.read_yaml(path) or {}
    _validate_test_config(module, doc, path)
    return doc


# 收窄模式轴时必填；不进 ModuleInfo，仅校验用
CAI_SHEN_MODES_NOTE = "cai_shen_modes_note"


def _assert_cai_shen_modes_vs_game_def(module: str, doc: dict[str, Any], path: Path) -> None:
    """对照 game_def 建议模式：不可多报未声明模式；收窄须非空 cai_shen_modes_note。"""
    axis = registry.mode_axis()
    modes = doc.get(axis)
    if not isinstance(modes, list) or not modes:
        return
    suggested, src = _game_def_modes(module)
    if not suggested:
        return
    declared = {str(m) for m in modes}
    suggested_set = {str(m) for m in suggested}
    extra = sorted(declared - suggested_set)
    if extra:
        raise InputError(
            "test-config.%s 含 game_def 未声明模式 %s（建议 %s，来源 %s）；"
            "要测须先改 game_def.capabilities.wildcard.config.modes（%s）"
            % (axis, extra, suggested, src or "game_def", path))
    missing = sorted(suggested_set - declared)
    if not missing:
        return
    note = str(doc.get(CAI_SHEN_MODES_NOTE) or "").strip()
    if not note:
        raise InputError(
            "test-config.%s=%s 相对 game_def 建议 %s 有收窄（缺 %s，来源 %s）；"
            "须写非空 %s（人确认理由），或改回建议全集（%s）"
            % (axis, sorted(declared), suggested, missing, src or "game_def",
               CAI_SHEN_MODES_NOTE, path))


def _validate_test_config(module: str, doc: dict[str, Any], path: Path) -> None:
    """test-config fail-loud：必填项、类型、module 身份与未知键。"""
    if not isinstance(doc, dict) or not doc:
        raise InputError("module test-config 不是对象或为空: %s" % path)
    axis = registry.mode_axis()
    known = {"schema_version", "module", "features", "players", axis, "scope", CAI_SHEN_MODES_NOTE}
    if "modes" in doc:
        raise InputError("test-config.modes 不再支持，请改用 %s（%s）" % (axis, path))
    if "base" in doc:
        raise InputError("test-config.base 已禁用：测试基座只由 change.yaml "
                         "project_info.baseline_game_id 决定（%s）" % path)
    unknown = sorted(str(key) for key in doc if key not in known)
    if unknown:
        print("[warn] test-config 未识别字段（已忽略）: %s" % unknown)
    schema = str(doc.get("schema_version") or "")
    if schema and schema != "xflow-test-module":
        raise InputError("test-config.schema_version 非法: %r" % schema)
    declared = str(doc.get("module") or "")
    if declared and declared != str(module):
        raise InputError("test-config.module=%r 与 --module=%r 不一致" % (declared, module))
    features = doc.get("features")
    if not isinstance(features, dict) or not features:
        raise InputError("test-config.features 必须是非空映射（显式启用 feature）")
    if not any(bool(value) for value in features.values()):
        raise InputError("test-config.features 未启用任何 feature")
    players = doc.get("players")
    if not isinstance(players, list) or not players:
        raise InputError("test-config.players 必须是非空数组")
    if any(not isinstance(value, int) or value <= 0 for value in players):
        raise InputError("test-config.players 必须为正整数: %r" % players)
    modes = doc.get(axis)
    if not isinstance(modes, list) or not modes:
        raise InputError("test-config 必须声明 %s" % axis)
    scope = doc.get("scope")
    if scope is not None:
        if not isinstance(scope, dict):
            raise InputError("test-config.scope 必须是映射: %s" % path)
        declared_keys = registry.test_scope_keys()
        bad = sorted(str(k) for k in scope if k not in declared_keys)
        if bad:
            raise InputError("test-config.scope 未声明的键 %s（插件 feature.yaml test_scope 声明: %s）"
                             % (bad, sorted(declared_keys)))
        for key, value in scope.items():
            if declared_keys[key]["type"] == "list" and not isinstance(value, list):
                raise InputError("test-config.scope.%s 必须是数组: %r" % (key, value))
    _assert_cai_shen_modes_vs_game_def(module, doc, path)


def _mode_rule(rule_packs: dict[str, dict[str, Any]]) -> tuple[str, dict[str, list[str]]]:
    """规则包 `mode_map.<规则键>`：(规则键, 取值 → 模式列表)；多包合并，键取首个。"""
    key, mapping = "", {}
    for pack in rule_packs.values():
        for k, v in (((pack.get("rules") or {}).get("mode_map") or {}).items()):
            key = key or str(k)
            if str(k) == key:
                mapping.update({str(a): [str(m) for m in b or []] for a, b in (v or {}).items()})
    return key, mapping


def _arch_value(module: str, key: str) -> str | None:
    """只读 contract 面板配置键默认值（默认 hld_config.md）；缺失返回 None。"""
    from adapters import arch as arch_adapter
    return arch_adapter.panel_config_default(paths.module_dir(module) / "contract", key)


def _arch_mode_value(module: str, rule_packs: dict[str, dict[str, Any]]) -> str | None:
    return _arch_value(module, _mode_rule(rule_packs)[0])


def _features(base_cfg: dict[str, Any], module_cfg: dict[str, Any]) -> list[str]:
    """features 必须显式声明；合并基座与模块配置后返回启用清单。"""
    if "features" not in base_cfg and "features" not in module_cfg:
        raise InputError("test-config.yaml 必须显式声明 features（禁止按 phase 静默回退）")
    merged: dict[str, bool] = {}
    for scope in (base_cfg.get("features") or {}, module_cfg.get("features") or {}):
        for key, value in scope.items():
            merged[str(key)] = bool(value)
    return [name for name, enabled in merged.items() if enabled]


def _rule_packs(base: str, module: str, features: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for feature in features:
        try:
            out[feature] = feature_rules_adapter.load(base, feature, module)
        except (FileNotFoundError, ValueError):
            continue
    return out


def _players(base_cfg: dict[str, Any], module_cfg: dict[str, Any],
             rule_packs: dict[str, dict[str, Any]] | None = None) -> list[int]:
    raw = module_cfg.get("players") or base_cfg.get("players")
    if not raw:
        raise InputError("test-config 必须声明 players")
    players = [int(x) for x in raw]
    rule_packs = rule_packs or {}
    allowed = []
    for pack in rule_packs.values():
        allowed.extend(((pack.get("rules") or {}).get("constraints") or {}).get("allowed_players") or [])
    if allowed and players not in allowed:
        raise InputError("players 不在规则包允许集合 %s，实际 %s" % (allowed, players))
    return players


def _modes(base_cfg: dict[str, Any], module_cfg: dict[str, Any], mode_value: str | None,
           rule_packs: dict[str, dict[str, Any]] | None = None) -> list[str]:
    # 模式轴字段名取共用插件 feature.yaml `mode_axis`（模块/基座 test-config.yaml）；
    # 1-sources/module.yaml 快照仍落 "modes" 字段（ModuleInfo.modes）。
    axis = registry.mode_axis()
    raw = module_cfg.get(axis) or base_cfg.get(axis)
    if not raw:
        raise InputError("test-config 必须声明 %s" % axis)
    modes = [str(x) for x in raw]
    key, mapping = _mode_rule(rule_packs or {})
    if mode_value is not None and modes:
        if not mapping:
            raise InputError("规则包缺少 mode_map，无法按 contract 配置过滤模式")
        allowed_modes = mapping.get(str(mode_value)) or []
        if not allowed_modes:
            raise InputError("%s 没有规则映射，实际 %r" % (key, mode_value))
        modes = [m for m in modes if m in allowed_modes]
    if not modes:
        raise InputError("modes 过滤后为空（%s=%r），请检查模块 test-config 与 contract 配置" % (key, mode_value))
    return modes


def _game_def_path(module: str) -> Path | None:
    return next(iter(sorted((paths.ASSETS / "games").glob("*/%s.yaml" % module))), None)


def _game_def_modes(module: str, players: int | None = None) -> tuple[list[str], str]:
    """能力 `wildcard.config`（玩法模式键 → 模式值）：contract 默认值对应的模式排首位，其余声明模式随后。"""
    game_def = _game_def_path(module)
    if game_def is None:
        return [], ""
    caps = (artifacts.read_yaml(game_def) or {}).get("capabilities")
    cfg = registry.capability(caps, "wildcard.config") or {}
    key, values = str(cfg.get("key") or ""), cfg.get("modes") or {}
    if not key or not values:
        if str(registry.capability(caps, "wildcard.type") or "none") == "none":
            return ["none"], "capabilities.wildcard.type=none"
        return [], ""
    default = _arch_value(module, key)
    if default is not None:
        default = str(default).strip()
    modes = [str(m) for m, v in values.items() if str(v) == default] + \
            [str(m) for m, v in values.items() if str(v) != default]
    return modes, "capabilities.wildcard.config.%s（默认 %s）" % (key, default if default is not None else "未知")


def draft_test_config(module: str, change_path: str | None = None) -> dict[str, Any]:
    """从 change / game def / hld_config / 基座规则推导 test-config 草稿（不写盘）。

    首个类型插件默认启用，其余由插件钩子 `draft_enabled` 判定；模式轴以 hld_config 规则键 + mode_map 为准。
    """
    path, doc = load_change(module, change_path)
    base, base_source = resolve_base(doc, module=module)
    if not paths.base_dir(base).is_dir():
        raise InputError("base_kb_missing: 基座知识库不存在 %s" % paths.base_dir(base))
    game_def = _game_def_path(module)
    identity = ((artifacts.read_yaml(game_def) or {}).get("identity") or {}) if game_def else {}
    if not identity.get("players"):
        raise InputError("游戏定义缺 identity.players（assets/games/*/%s.yaml）" % module)
    players = int(identity["players"])
    names = list(registry.names())
    packs = _rule_packs(base, module, names[:1])
    rule_key, mapping = _mode_rule(packs)
    mode_value = _arch_value(module, rule_key)
    modes: list[str] = list(mapping.get(str(mode_value)) or []) if mode_value is not None else []
    mode_source = "hld_config.%s" % rule_key if modes else ""
    axis = registry.mode_axis()
    base_cfg = _base_test_config(base)
    base_modes = [str(x) for x in (base_cfg.get(axis) or [])]
    if not modes:
        modes, mode_source = _game_def_modes(module)
    if not modes:
        raise InputError("无法推导 %s：contract hld_config 无模式规则键，"
                         "能力 wildcard.config 无 key/modes；请补游戏定义或手写 test-config" % axis)
    unsupported = [m for m in modes if base_modes and m not in base_modes]
    suggested_modes, suggested_src = _game_def_modes(module)
    if not mode_source and suggested_src:
        mode_source = suggested_src
    features = {names[0]: True}
    for typ in registry.types()[1:]:
        if registry.call_hook(typ, "draft_enabled", module, base, default=False):
            features[registry.plugin(typ)["name"]] = True
    out = {
        "schema_version": "xflow-test-module",
        "module": str(module),
        "features": features,
        "players": [players],
        axis: modes,
        "_meta": {
            "change_path": str(path),
            "base": base,
            "base_source": base_source,
            "mode_rule": {rule_key: mode_value} if rule_key else {},
            "mode_source": mode_source,
            "suggested_modes": suggested_modes or list(modes),
            "base_modes": base_modes,
            "unsupported_by_base": unsupported,
            "note": "草稿：首个类型插件默认启用；其余按插件 draft_enabled 钩子；"
                    "收窄 %s 须写非空 %s" % (axis, CAI_SHEN_MODES_NOTE),
        },
    }
    return out


def init_test_config(module: str, *, change_path: str | None = None,
                     force: bool = False) -> Path:
    """写入 blueprint/test/test-config.yaml；已存在且未 force 则拒绝。"""
    target = paths.module_test_config(module)
    if target.is_file() and not force:
        raise InputError("test-config 已存在: %s（需要覆盖请加 --force）" % target)
    legacy = paths.module_test_config_legacy(module)
    if legacy.is_file() and not force and not target.is_file():
        raise InputError("发现旧落点 %s：请迁到 %s 或 --force 覆盖写入新落点"
                         % (legacy, target))

    draft = draft_test_config(module, change_path)
    draft.pop("_meta", None)
    target.parent.mkdir(parents=True, exist_ok=True)
    artifacts.write_yaml(target, draft)
    _validate_test_config(module, draft, target)
    return target


def build_module_info(module: str, change_path: str | None = None) -> ModuleInfo:
    path, doc = load_change(module, change_path)
    base, base_source = resolve_base(doc, module=module)
    if not paths.base_dir(base).is_dir():
        raise InputError("base_kb_missing: 基座知识库不存在 %s" % paths.base_dir(base))
    profile = load_profile_name(doc)
    load_profile(profile)  # 存在性校验，失败即停

    base_cfg = _base_test_config(base)
    module_cfg = _module_test_config(module)
    features = _features(base_cfg, module_cfg)
    rule_packs = _rule_packs(base, module, features)
    mode_value = _arch_mode_value(module, rule_packs)
    info = ModuleInfo(
        module=str(module),
        target_game=str((doc.get("game_info") or {}).get("play_mode_id") or module),
        base=str(base),
        base_source=base_source,
        players=_players(base_cfg, module_cfg, rule_packs),
        modes=_modes(base_cfg, module_cfg, mode_value, rule_packs),
        features=features,
        change_path=str(path.relative_to(paths.ROOT)) if path.is_relative_to(paths.ROOT) else str(path),
        profile=profile,
        change=doc,
        scope=dict(module_cfg.get("scope") or {}),
    )
    return info

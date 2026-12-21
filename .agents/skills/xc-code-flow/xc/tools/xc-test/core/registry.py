# -*- coding: utf-8 -*-
"""插件注册表：扫描 `features/*/feature.yaml`（整改设计 §2–§3）。

框架层只经本模块认识类型：类型码、显示名、批次 ID、分节、断言档、能力注册全部来自 feature.yaml；
可选钩子 `features/<name>/hooks.py`。`type` 为空的插件（共用插件）只登记能力，不是用例类型。
"""
from __future__ import annotations

import importlib
from functools import lru_cache
from typing import Any

from core import artifacts, paths

FEATURES_DIR = paths.TOOL_ROOT / "features"
CAP_TYPES = {"bool": bool, "int": int, "str": str, "list": list, "map": dict}


class RegistryError(ValueError):
    pass


@lru_cache(maxsize=1)
def _docs() -> tuple[dict[str, Any], ...]:
    out = []
    for path in sorted(FEATURES_DIR.glob("*/feature.yaml")):
        doc = dict(artifacts.read_yaml(path) or {})
        doc.setdefault("name", path.parent.name)
        doc["_dir"] = path.parent.name
        out.append(doc)
    return tuple(out)


def plugins() -> list[dict[str, Any]]:
    """用例类型插件（有 `type`），按 feature.yaml `order` 排序。"""
    rows = [d for d in _docs() if d.get("type")]
    return sorted(rows, key=lambda d: (int(d.get("order") or 0), str(d["type"])))


def types() -> tuple[str, ...]:
    return tuple(str(d["type"]) for d in plugins())


def names() -> tuple[str, ...]:
    return tuple(str(d["name"]) for d in plugins())


def type_feature() -> dict[str, str]:
    return {str(d["type"]): str(d["name"]) for d in plugins()}


def feature_type() -> dict[str, str]:
    return {str(d["name"]): str(d["type"]) for d in plugins()}


def plugin(key: str) -> dict[str, Any]:
    """按类型码或插件名取插件。"""
    for d in plugins():
        if key in (d["type"], d["name"]):
            return d
    raise RegistryError("未注册的插件类型: %s" % key)


def batch_ids() -> dict[str, str]:
    """类型码 → 知识库批次 ID。"""
    return {str(d["type"]): str(d.get("batch_id") or "") for d in plugins() if d.get("batch_id")}


def batch_type(batch_id: str) -> str | None:
    return next((t for t, b in batch_ids().items() if b == batch_id), None)


def hooks(key: str):
    """插件钩子模块 `features/<name>/hooks.py`；无钩子返回 None。"""
    name = str(plugin(key)["_dir"])
    try:
        return importlib.import_module("features.%s.hooks" % name)
    except ModuleNotFoundError as exc:
        if exc.name == "features.%s.hooks" % name:
            return None
        raise


def hook(key: str, name: str):
    mod = hooks(key)
    fn = getattr(mod, name, None) if mod else None
    if fn is None:
        raise RegistryError("插件 %s 未提供钩子 %s" % (key, name))
    return fn


def feature_module(key: str, module: str):
    """插件内模块（如 codec / cardgen）。"""
    return importlib.import_module("features.%s.%s" % (plugin(key)["_dir"], module))


def default_profile(typ: str, dimension: str = "") -> str:
    doc = plugin(typ)
    by_dim = doc.get("dimension_profiles") or {}
    return str(by_dim.get(dimension) or doc.get("default_assertion_profile") or "")


def kb_first(typ: str) -> bool:
    """是否走 KB 优先选卡（同名同功能 exact、否则 new）。默认 True：新类型自动继承。"""
    try:
        doc = plugin(typ)
    except RegistryError:
        return True
    if "kb_first" not in doc:
        return True
    return bool(doc.get("kb_first"))


def new_requires_kb(typ: str) -> bool:
    """new 是否必须先落 KB 卡再入管线（FAN 类语义库存）。默认 False（OP 可自写 scenario）。"""
    try:
        return bool(plugin(typ).get("new_requires_kb"))
    except RegistryError:
        return False


def collect(key: str) -> list[Any]:
    """各类型插件 feature.yaml 同名列表字段合并（按插件顺序去重）。"""
    out: list[Any] = []
    for doc in plugins():
        out.extend(x for x in doc.get(key) or [] if x not in out)
    return out


def call_hook(key: str, name: str, *args, default=None, **kwargs):
    """可选钩子：插件未提供时返回 default。"""
    mod = hooks(key)
    fn = getattr(mod, name, None) if mod else None
    return fn(*args, **kwargs) if fn else default


def all_hooks(name: str) -> list[tuple[str, Any]]:
    """各类型插件提供的同名钩子 [(类型码, fn)]。"""
    out = []
    for typ in types():
        mod = hooks(typ)
        fn = getattr(mod, name, None) if mod else None
        if fn:
            out.append((typ, fn))
    return out


# ── 模式轴（共用插件 feature.yaml `mode_axis` / `modes`） ──────────────────

def _shared(key: str) -> Any:
    for doc in _docs():
        if not doc.get("type") and key in doc:
            return doc[key]
    raise RegistryError("共用插件未声明 %s" % key)


def mode_axis() -> str:
    """test-config 中模式列表字段名。"""
    return str(_shared("mode_axis"))


def modes() -> dict[str, str]:
    """模式 token → data 卡「模式」显示名。"""
    return {str(k): str(v) for k, v in (_shared("modes") or {}).items()}


def mode_config_key(game_def: dict[str, Any] | None) -> str:
    """模式轴对应的创房配置键（共用插件 `mode_config` 指向的能力 `{key, modes}`）；未声明返回空。"""
    try:
        cap = str(_shared("mode_config"))
    except RegistryError:
        return ""
    value = capability((game_def or {}).get("capabilities"), cap) or {}
    return str(value.get("key") or "") if isinstance(value, dict) else ""


def ladder_columns() -> dict[str, str]:
    """阶梯清单附加列：机读键 → 列名（共用插件 `ladder_columns`）。"""
    try:
        return {str(k): str(v) for k, v in (_shared("ladder_columns") or {}).items()}
    except RegistryError:
        return {}


def mode_token(name: str, default: str = "none") -> str:
    return next((k for k, v in modes().items() if v == str(name or "").strip()), default)


# ── 能力注册 ─────────────────────────────────────────────────────────────

@lru_cache(maxsize=1)
def capabilities() -> dict[str, dict[str, Any]]:
    """能力键 → {owner, type, default, required, desc, consumers}；同一键只允许一个注册者。"""
    out: dict[str, dict[str, Any]] = {}
    for doc in _docs():
        for key, spec in (doc.get("capabilities") or {}).items():
            if key in out:
                raise RegistryError("能力 %s 重复注册：%s / %s" % (key, out[key]["owner"], doc["_dir"]))
            spec = dict(spec or {})
            if spec.get("type") not in CAP_TYPES:
                raise RegistryError("能力 %s 类型非法：%s" % (key, spec.get("type")))
            out[str(key)] = {"owner": doc["_dir"], "type": spec["type"],
                             "required": bool(spec.get("required")), "default": spec.get("default"),
                             "desc": str(spec.get("desc") or ""),
                             "consumers": list(spec.get("consumers") or [])}
    return out


@lru_cache(maxsize=1)
def test_scope_keys() -> dict[str, dict[str, Any]]:
    """插件声明的模块测试范围键（test-config `scope`）→ {owner, type, desc}。"""
    out: dict[str, dict[str, Any]] = {}
    for doc in _docs():
        for key, spec in (doc.get("test_scope") or {}).items():
            if key in out:
                raise RegistryError("测试范围键 %s 重复注册：%s / %s" % (key, out[key]["owner"], doc["_dir"]))
            out[str(key)] = {"owner": doc["_dir"], "type": str((spec or {}).get("type") or ""),
                             "desc": str((spec or {}).get("desc") or "")}
    return out


def flatten_capabilities(doc: dict[str, Any] | None) -> dict[str, Any]:
    """游戏定义 `capabilities: {<领域>: {<能力>: 值}}` → {"<领域>.<能力>": 值}。"""
    out: dict[str, Any] = {}
    for domain, body in (doc or {}).items():
        if isinstance(body, dict):
            for name, value in body.items():
                out["%s.%s" % (domain, name)] = value
        else:
            out[str(domain)] = body
    return out


def capability_problems(doc: dict[str, Any] | None) -> list[str]:
    """unknown_capability（无人注册）/ invalid_capability（类型不符）。"""
    reg = capabilities()
    problems: list[str] = []
    for key, value in sorted(flatten_capabilities(doc).items()):
        spec = reg.get(key)
        if spec is None:
            problems.append("unknown_capability: %s" % key)
            continue
        want = CAP_TYPES[spec["type"]]
        ok = isinstance(value, want) and not (want is int and isinstance(value, bool))
        if not ok:
            problems.append("invalid_capability: %s 须为 %s，实际 %r" % (key, spec["type"], value))
    return problems


def capability(doc: dict[str, Any] | None, key: str) -> Any:
    """取能力值：声明值 > 注册缺省；`required` 未声明即报错。"""
    reg = capabilities()
    if key not in reg:
        raise RegistryError("unknown_capability: %s" % key)
    flat = flatten_capabilities(doc)
    if key in flat:
        return flat[key]
    if reg[key]["required"]:
        raise RegistryError("能力 %s 必填（游戏定义 capabilities 未声明）" % key)
    return reg[key]["default"]

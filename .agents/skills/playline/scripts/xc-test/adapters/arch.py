# -*- coding: utf-8 -*-
"""ArchAdapter：contract → ConfigKey / FanDef（插件钩子 parse_arch_entries）/ FlowDef。"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from core import artifacts, markdown, paths, registry
from core.model import ConfigKey, DoublingItem, FanDef, FlowDef

PARSER_VERSION = "4"
SCHEMA = "xflow-source-arch"
# v5 原卡 ID：单/双字母前缀（R-BLOCK-01 / AT-ST-010-008 / K-FAN-01）
V5_CARD_ID = re.compile(r"^[A-Z]{1,2}-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d+$")


def _v5_cards(values: Any) -> list[str]:
    """只保留 v5 原卡 ID；旧 FP/AT/SPEC 编号一律过滤。"""
    return [str(value).strip("` ") for value in values
            if V5_CARD_ID.match(str(value).strip("` "))]


def _rel(path: Path) -> str:
    return str(path.relative_to(paths.ROOT)) if path.is_relative_to(paths.ROOT) else str(path)


def _parse_options(raw_options: Any) -> dict[str, str]:
    options: dict[str, str] = {}
    if isinstance(raw_options, str) and raw_options.strip():
        for part in raw_options.split("/"):
            part = part.strip()
            if not part:
                continue
            if "=" in part and " " not in part.split("=", 1)[0]:
                code, label = part.split("=", 1)
                options[code.strip()] = label.strip()
            elif " " in part:
                code, label = part.split(" ", 1)
                options[code.strip()] = label.strip()
            else:
                options[part] = part
    elif isinstance(raw_options, list):
        for part in raw_options:
            options[str(part)] = str(part)
    return options


def _normalize_scope(raw: str) -> str:
    text = str(raw or "").strip().lower()
    if text in ("engine", "runtime"):
        return "engine"
    return "create_room"


def _parse_config_spec(path: Path) -> list[ConfigKey]:
    """可选：Agent 从 hld_config 生成的结构化覆盖（旧 runtime/config_spec.yaml）。"""
    if not path.is_file():
        return []
    doc = artifacts.read_yaml(path) or {}
    out: list[ConfigKey] = []
    for item in doc.get("items") or []:
        out.append(ConfigKey(
            key=str(item.get("key") or ""),
            name=str(item.get("name") or ""),
            type=str(item.get("type") or ""),
            options=_parse_options(item.get("options")),
            default=str(item.get("default") if item.get("default") is not None else ""),
            # atoms 字段承载原卡 ID；输出模型统一为 source_cards。
            source_cards=_v5_cards(item.get("atoms") or []),
            source=_rel(path),
            scope=_normalize_scope(str(item.get("scope") or "create_room")),
            engine_field=str(item.get("engine_field") or ""),
            parsed=bool(item.get("parsed", True)),
            depends_on=[str(x) for x in (item.get("depends_on") or [])],
            effects=[str(x) for x in (item.get("effects") or [])],
            source_message=str(item.get("source_message") or ""),
            note=str(item.get("note") or ""),
        ))
    return out


def _parse_hld_config(path: Path) -> list[ConfigKey]:
    """默认真源：contract/hld_config.md 字段清单表 → ConfigKey。"""
    if not path.is_file():
        return []
    rows = markdown.first_table(
        artifacts.read_text(path),
        ["JSON 字段名", "默认"],
    )
    if not rows:
        rows = markdown.first_table(artifacts.read_text(path), ["字段名", "默认"])
    out: list[ConfigKey] = []
    source = _rel(path)
    for row in rows:
        key = str(row.get("JSON 字段名") or row.get("字段名") or row.get("key") or "").strip()
        if not key or key == "—":
            continue
        cards_raw = str(row.get("原卡 ID") or row.get("原子项 ID") or "")
        name = str(row.get("key 依据") or row.get("说明") or key).strip()
        out.append(ConfigKey(
            key=key,
            name=name,
            type=str(row.get("类型") or "").strip(),
            options=_parse_options(row.get("合法取值") or row.get("取值") or ""),
            default=str(row.get("默认") if row.get("默认") is not None else "").strip(),
            source_cards=_v5_cards(cards_raw.split(",")),
            source=source,
            scope=_normalize_scope(str(row.get("作用域") or "create_room")),
            engine_field=str(row.get("代码字段") or row.get("engine_field") or "").strip(),
            parsed=True,
            note=str(row.get("说明") or "").strip(),
        ))
    return out


def _overlay_panel_keys(base: list[ConfigKey], overlay: list[ConfigKey]) -> list[ConfigKey]:
    """Agent 结构化覆盖：同 key 以 overlay 为准，其余保留 hld。"""
    by_key = {item.key: item for item in base if item.key}
    for item in overlay:
        if not item.key:
            continue
        by_key[item.key] = item
    # 保序：先 hld，再 overlay 新增
    ordered: list[ConfigKey] = []
    seen: set[str] = set()
    for item in list(base) + list(overlay):
        if not item.key or item.key in seen:
            continue
        ordered.append(by_key[item.key])
        seen.add(item.key)
    return ordered


def panel_config_keys(arch_dir: Path) -> list[ConfigKey]:
    """面板配置键：默认 hld_config.md；可选 config_spec.yaml 作 Agent 结构化覆盖。"""
    hld = _parse_hld_config(arch_dir / "hld_config.md")
    overlay = _parse_config_spec(arch_dir / "runtime" / "config_spec.yaml")
    if hld and overlay:
        return _overlay_panel_keys(hld, overlay)
    return hld or overlay


def panel_config_default(arch_dir: Path, key: str) -> str | None:
    """只读面板配置键默认值；缺失返回 None。"""
    if not key:
        return None
    for item in panel_config_keys(arch_dir):
        if item.key == key:
            return str(item.default) if item.default is not None else ""
    return None


def _parse_config_semantics(path: Path) -> list[ConfigKey]:
    """engine 配置语义（可在 config_spec 之外声明 assets rules 使用的 key）。"""
    if not path.is_file():
        return []
    doc = artifacts.read_yaml(path) or {}
    out: list[ConfigKey] = []
    for key, item in (doc.get("keys") or {}).items():
        item = dict(item or {})
        out.append(ConfigKey(
            key=str(key),
            name=str(item.get("name") or key),
            type=str(item.get("type") or ""),
            default=str(item.get("default") if item.get("default") is not None else ""),
            source=str(path.relative_to(paths.ROOT)) if path.is_relative_to(paths.ROOT) else str(path),
            scope=str(item.get("scope") or "engine"),
            engine_field=str(item.get("engine_field") or ""),
            parsed=bool(item.get("parsed", True)),
            depends_on=[str(x) for x in (item.get("depends_on") or [])],
            effects=[str(x) for x in (item.get("effects") or [])],
            source_message=str(item.get("source_message") or ""),
            note=str(item.get("note") or ""),
        ))
    return out


def _merge_config_keys(spec: list[ConfigKey], semantics: list[ConfigKey]) -> list[ConfigKey]:
    by_key = {item.key: item for item in spec}
    for item in semantics:
        base = by_key.get(item.key)
        if base is None:
            by_key[item.key] = item
            continue
        # 面板已声明时，用语义文件补齐 engine 字段，不覆盖面板名称/默认值
        base.scope = item.scope or base.scope
        base.engine_field = item.engine_field or base.engine_field
        base.parsed = item.parsed
        base.depends_on = item.depends_on or base.depends_on
        base.effects = item.effects or base.effects
        base.source_message = item.source_message or base.source_message
        base.note = item.note or base.note
    return list(by_key.values())


_MULT_RE = re.compile(r"^\s*[×xX*]\s*(\d+)")


def _multiplier_value(raw: str) -> int | None:
    """倍率列首个 ×N 为基础倍数；无法解析返回 None（原文保留在 multiplier）。"""
    m = _MULT_RE.match(str(raw or ""))
    return int(m.group(1)) if m else None


def _parse_doubling_items(path: Path) -> list[DoublingItem]:
    """hld_fan.md §2 非枚举加倍项：名称/落点模块/落点标识/说明，附原卡。"""
    if not path.is_file():
        return []
    text = artifacts.read_text(path)
    out: list[DoublingItem] = []
    for table in markdown.parse_tables(text):
        if not table:
            continue
        headers = set(table[0].keys())
        if not {"名称", "落点模块", "落点标识"} <= headers:
            continue
        for row in table:
            name = str(row.get("名称") or "").strip()
            target = str(row.get("落点标识") or "").strip()
            if not name or not target:
                continue
            cards = _v5_cards(
                str(row.get("原卡 ID") or row.get("原子项 ID") or "").split(","))
            out.append(DoublingItem(
                id=cards[0] if cards else name,
                name=name,
                module=str(row.get("落点模块") or "").strip(),
                target=target,
                note=str(row.get("说明") or "").strip(),
                source_cards=cards,
            ))
    return out


def _row_cards(row: dict[str, str]) -> list[str]:
    return _v5_cards((row.get("原卡 ID") or row.get("原子项 ID") or "").split(","))


def _parse_flow(path: Path) -> list[FlowDef]:
    """步骤链为主；宏定义按 state_key 并入对应步骤，未被步骤引用的宏单独保留。"""
    if not path.is_file():
        return []
    text = artifacts.read_text(path)
    macros: dict[str, dict[str, str]] = {}
    steps: list[dict[str, str]] = []
    for table in markdown.parse_tables(text):
        if not table:
            continue
        headers = set(table[0])
        if {"宏名", "值"} <= headers:
            macros.update({row["宏名"]: row for row in table if row.get("宏名")})
        elif {"序", "Step"} <= headers:
            steps.extend(row for row in table if row.get("Step"))
    out: list[FlowDef] = []
    used: set[str] = set()
    for row in steps:
        key = row.get("state_key", "")
        macro = macros.get(key) or {}
        used.add(key)
        cards = _row_cards(row)
        out.append(FlowDef(
            id="STEP-%s" % row.get("序", ""),
            name=row.get("Step", ""),
            entry=row.get("前一步", ""),
            exit=row.get("后一步", ""),
            source_cards=cards + [c for c in _row_cards(macro) if c not in cards],
            state_key=key,
            state_value=macro.get("值", ""),
            condition=macro.get("开窗条件", ""),
            diff=row.get("复用/差异", "") or macro.get("复用/差异", ""),
        ))
    for key, macro in macros.items():
        if key in used:
            continue
        out.append(FlowDef(
            id=key, name=key, source_cards=_row_cards(macro), state_key=key,
            state_value=macro.get("值", ""), condition=macro.get("开窗条件", ""),
            diff=macro.get("复用/差异", "")))
    return out


def parse(module: str) -> dict[str, Any]:
    arch = paths.module_dir(module) / "contract"
    panel = panel_config_keys(arch)
    semantics = _parse_config_semantics(arch / "runtime" / "config_semantics.yaml")
    config_keys = _merge_config_keys(panel, semantics)
    fans = [f for _, fn in registry.all_hooks("parse_arch_entries") for f in fn(arch) if f.source_cards]
    flow = [f for f in _parse_flow(arch / "hld_flow.md") if f.source_cards]
    doubling_items = _parse_doubling_items(arch / "hld_fan.md")
    return {
        "schema_version": SCHEMA,
        "config_keys": [c.__dict__ for c in config_keys],
        "fans": [f.__dict__ for f in fans],
        "flow": [f.__dict__ for f in flow],
        "doubling_items": [d.__dict__ for d in doubling_items],
    }


def to_model(doc: dict[str, Any]) -> tuple[list[ConfigKey], list[FanDef],
                                           list[FlowDef], list[DoublingItem]]:
    return (
        [ConfigKey(**x) for x in doc.get("config_keys") or []],
        [FanDef(**x) for x in doc.get("fans") or []],
        [FlowDef(**x) for x in doc.get("flow") or []],
        [DoublingItem(**x) for x in doc.get("doubling_items") or []],
    )


def input_files(module: str, features: list[str] | None = None) -> list[Path]:
    arch = paths.module_dir(module) / "contract"
    files = [
        arch / "hld_config.md",
        arch / "hld_fan.md",
        arch / "hld_flow.md",
        arch / "runtime" / "config_spec.yaml",  # 可选：Agent 结构化覆盖
        arch / "runtime" / "config_semantics.yaml",
        arch / "runtime" / "fan_freeze_check.md",
        arch / "runtime" / "rule_matrix.yaml",
    ]
    for feature in features or []:
        typ = registry.feature_type().get(feature)
        files.extend(registry.call_hook(typ, "arch_inputs", arch, default=[]) if typ else [])
    return [f for f in files if f.is_file()]

# -*- coding: utf-8 -*-
"""1-sources 解析后的统一模型。"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Requirement:
    id: str
    stage: str
    name: str
    acceptance: str = ""
    source: str = ""
    stage_name: str = ""
    change_kind: str = ""


@dataclass
class SettlementDef:
    id: str
    stage: str
    name: str
    formula_text: str = ""
    source_text: str = ""       # 原卡全文（供 settlement-normalizer 读取，不只首行公式）
    variables: list[str] = field(default_factory=list)
    config_deps: list[str] = field(default_factory=list)
    source_cards: list[str] = field(default_factory=list)
    normalization: str = "review_required"


@dataclass
class ConfigKey:
    key: str
    name: str = ""
    type: str = ""
    options: dict[str, str] = field(default_factory=dict)
    default: str = ""
    source_cards: list[str] = field(default_factory=list)
    source: str = ""
    # 配置语义（config_semantics.yaml）：engine 开关不在创房面板，但影响动作/结算
    scope: str = "create_room"       # create_room|engine
    engine_field: str = ""
    parsed: bool = True
    depends_on: list[str] = field(default_factory=list)
    effects: list[str] = field(default_factory=list)
    source_message: str = ""
    note: str = ""


@dataclass
class FanDef:
    id: str
    name: str = ""
    enum: str = ""
    multiplier: str = ""
    source_cards: list[str] = field(default_factory=list)
    multiplier_value: int | None = None


@dataclass
class FlowDef:
    id: str
    name: str = ""
    entry: str = ""
    exit: str = ""
    source_cards: list[str] = field(default_factory=list)
    state_key: str = ""
    state_value: str = ""
    condition: str = ""
    diff: str = ""


@dataclass
class DoublingItem:
    """hld_fan.md §2 非枚举加倍项：冻结表之外、结算仍要乘入的项。"""
    id: str
    name: str = ""
    module: str = ""          # 落点模块 ①/②/③
    target: str = ""          # 落点标识：config key / 结算原子项 / 消息名
    note: str = ""
    source_cards: list[str] = field(default_factory=list)


@dataclass
class KbCase:
    case_id: str
    feature: str
    base: str
    mode: str
    op: str
    scene: str = ""
    players: list[int] = field(default_factory=lambda: [4])
    buttons: str = ""
    dimension: str = ""
    point: str = ""
    boundary: str = ""
    source: str = ""
    status: str = ""
    data_path: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ModuleInfo:
    module: str
    target_game: str
    base: str
    base_source: str
    players: list[int]
    modes: list[str]
    features: list[str]
    change_path: str
    profile: str
    change: dict[str, Any] = field(default_factory=dict)
    scope: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SourceModel:
    module: ModuleInfo
    spec: dict[str, Any] = field(default_factory=dict)
    arch: dict[str, Any] = field(default_factory=dict)
    kb: dict[str, Any] = field(default_factory=dict)
    format: dict[str, Any] = field(default_factory=dict)
    assets: dict[str, Any] = field(default_factory=dict)
    requirements: list[Requirement] = field(default_factory=list)
    settlement_defs: list[SettlementDef] = field(default_factory=list)
    config_keys: list[ConfigKey] = field(default_factory=list)
    fans: list[FanDef] = field(default_factory=list)
    flow: list[FlowDef] = field(default_factory=list)
    doubling_items: list[DoublingItem] = field(default_factory=list)
    kb_cases: list[KbCase] = field(default_factory=list)
    kb_extends: str | None = None
    feature_rules: dict[str, Any] = field(default_factory=dict)

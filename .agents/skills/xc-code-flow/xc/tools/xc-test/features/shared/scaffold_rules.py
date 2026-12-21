# -*- coding: utf-8 -*-
"""4-case 脚手架：assets / KB 差异判定（插件层，避免框架层业务字面量）。"""
from __future__ import annotations

import re
from typing import Any

from core import artifacts, paths, type_plugins
from core.pipeline import gates, ids, ladder_ids

_REPLENISH_MARKERS = ("补牌", "补万", "补筒", "补条", "墙尾", "墙头", "流局", "杠后补")
def _op_feat() -> str:
    return type_plugins.op_name()


def _fan_feat() -> str:
    return type_plugins.fan_name()


def _caps(ctx: gates.Ctx) -> dict[str, Any]:
    return ((ctx.assets.get("game_def") or {}).get("capabilities") or {})


def module_deltas(ctx: gates.Ctx) -> list[dict[str, Any]]:
    caps = _caps(ctx)
    out: list[dict[str, Any]] = []
    draw = ((caps.get("kong") or {}).get("draw") or {})
    if str(draw.get("from") or "") == "tail":
        out.append({
            "id": "kong_draw_tail",
            "change": "kong.draw.from=tail（墙尾补张）",
            "basis": "assets capabilities.kong.draw.from=tail",
            "stage_change": "kong.draw.from=tail",
            "affects_op": True,
            "affects_fan_gang": True,
            "module_delta_summary": _REPLENISH_MARKERS,
            "module_delta_id_substrings": ("-GANG-", "GANG-"),
        })
    st = caps.get("self_turn") or {}
    if st.get("cancel") is False:
        out.append({
            "id": "self_turn_no_cancel",
            "change": "self_turn.cancel=false",
            "basis": "assets capabilities.self_turn.cancel=false",
            "stage_change": "self_turn.cancel=false",
            "affects_op": True,
            "affects_fan_gang": True,
            "module_delta_summary": (),
            "module_delta_id_substrings": ("-GANG-", "GANG-", "-FAN-", "FAN-"),
        })
    switches = ((caps.get("action") or {}).get("switches") or {})
    if "chi" in switches:
        key = str(switches["chi"])
        out.append({
            "id": "chi_switch",
            "change": "action.switches.chi=%s" % key,
            "basis": "assets capabilities.action.switches.chi",
            "stage_change": "%s test value on" % key,
            "affects_op": True,
            "affects_fan_gang": False,
            "module_delta_summary": (),
            "module_delta_id_substrings": (),
        })
    wc = caps.get("wildcard") or {}
    if wc.get("type") and str(wc.get("type")) != "none":
        tile = wc.get("tile") or ""
        out.append({
            "id": "wildcard",
            "change": "wildcard %s%s" % (wc.get("type"), ("/%s" % tile) if tile else ""),
            "basis": "assets capabilities.wildcard",
            "stage_change": "wildcard %s%s" % (wc.get("type"), ("/%s" % tile) if tile else ""),
            "affects_op": False,
            "affects_fan_gang": False,
            "module_delta_summary": (),
            "module_delta_id_substrings": (),
        })
    return out


def stage_change_text(ctx: gates.Ctx, sid: str) -> str:
    deltas = module_deltas(ctx)
    if not deltas:
        return "无"
    typ = ids.stage_type(sid)
    bits: list[str] = []
    for d in deltas:
        if typ == ladder_ids.op_type() and (
                ladder_ids.token_in_stage(sid, "GANG")
                or sid in (
                    ladder_ids.by_name(ladder_ids.op_type(), "补牌候选"),
                    ladder_ids.by_name(ladder_ids.op_type(), "余牌"),
                    ladder_ids.by_name(ladder_ids.op_type(), "连杠"),
                )):
            if d.get("affects_op") and d["id"] == "kong_draw_tail":
                bits.append(d["stage_change"])
        if typ == ladder_ids.op_type() and (
                ladder_ids.token_in_stage(sid, "CHI") or sid.endswith("WINDOW")):
            if d["id"] == "chi_switch":
                bits.append(d["stage_change"])
        if typ == ladder_ids.fan_type() and any(
                ladder_ids.token_in_stage(sid, t) for t in ("GANG", "MING", "QIANG", "SHUANG")):
            if d.get("affects_fan_gang") and d["id"] == "kong_draw_tail":
                bits.append(d["stage_change"])
        if typ == ladder_ids.fan_type() and d["id"] == "wildcard":
            st = ctx.stage(sid)
            cid = str(st.get("class_id") or "")
            if cid in ("mode-mark", "qidui-variant") or ladder_ids.token_in_stage(sid, "HUN") or ladder_ids.token_in_stage(sid, "JI"):
                bits.append(d["stage_change"])
    return "；".join(dict.fromkeys(bits)) if bits else "无"


def _fan_card_multi_hu(card: dict[str, Any]) -> bool:
    if str(card.get("feature") or "") != _fan_feat():
        return False
    from features.fan import codec, scripted

    summary = str(card.get("summary") or "")
    labels = set(codec.METHOD_CN.values())
    if len([x for x in labels if x in summary]) >= 2:
        return True
    rel = card.get("kb_path")
    if not rel:
        return False
    path = paths.KB_ROOT / rel
    if not path.is_file():
        return False
    try:
        text = artifacts.read_text(path)
    except OSError:
        return False
    if len(scripted.segment_names(text)) > 1:
        return True
    from core import registry

    field = getattr(registry.hooks(type_plugins.fan_type()), "METHOD_FIELD", None) or "胡法"
    m = re.search(r"\|\s*%s\s*\|\s*([^|]+)\|" % re.escape(str(field)), text)
    return bool(m and ("、" in m.group(1) or "，" in m.group(1)))


def _card_feature(card: dict[str, Any]) -> str:
    feature = str(card.get("feature") or "").strip()
    if feature in (_op_feat(), _fan_feat(), "operation", "fan"):
        return feature
    rel = str(card.get("kb_path") or "")
    if "/operation/" in rel:
        return _op_feat()
    if "/fan/" in rel:
        return _fan_feat()
    return ""


def _card_text(card: dict[str, Any]) -> str:
    rel = str(card.get("kb_path") or "").strip()
    if not rel:
        return ""
    path = paths.KB_ROOT / rel
    if not path.is_file():
        return ""
    try:
        return artifacts.read_text(path)
    except OSError:
        return ""


def _module_rules_notes(card: dict[str, Any], module: str) -> list[str] | None:
    """Module 规则下 draft_module_rules 实际会改动卡的提示；无文件/无模块时返回 None（回落静态标记）。"""
    if not module:
        return None
    feature = _card_feature(card)
    text = _card_text(card)
    if not text or feature not in (_op_feat(), _fan_feat(), "operation", "fan"):
        return None
    from core import registry
    from core.pipeline import data as data_mod
    game = data_mod._module_game(module, feature)
    if game is None:
        return None
    try:
        _, notes = registry.call_hook(feature, "draft_module_rules", text, game, default=(text, []))
    except Exception:  # noqa: BLE001
        return None
    return [str(note) for note in (notes or [])]


def _delta_for_notes(deltas: list[dict[str, Any]], notes: list[str]) -> dict[str, Any] | None:
    for d in deltas:
        if d.get("id") == "self_turn_no_cancel" and any("自己回合" in n for n in notes):
            return d
        if d.get("id") == "kong_draw_tail" and any(
                ("replace" in n or "余牌" in n or "杠后" in n) for n in notes):
            return d
    return None


def module_delta_for_card(card: dict[str, Any], deltas: list[dict[str, Any]], *,
                         module: str = "") -> dict[str, Any] | None:
    """卡片按模块差异是否需要改数据：优先按 module 规则跑 draft_module_rules 实测，无文件时回落静态标记。"""
    if module and str(card.get("base") or "") == module:
        return None
    notes = _module_rules_notes(card, module)
    if notes is not None:
        if not notes:
            return None
        matched = _delta_for_notes(deltas, notes)
        if matched:
            return matched
        return {"id": "module_rules", "change": "；".join(notes), "basis": "module rules"}
    summary = str(card.get("summary") or "")
    cid = str(card.get("case_id") or "")
    for d in deltas:
        marks = d.get("module_delta_summary") or ()
        if marks and any(m in summary for m in marks):
            return d
        for sub in d.get("module_delta_id_substrings") or ():
            if sub and sub in cid:
                return d
    return None


def needs_module_rewrite(card: dict[str, Any], deltas: list[dict[str, Any]], *,
                      module: str = "") -> dict[str, str] | None:
    """父库卡按模块差异须改写时返回差分；本游自有卡跳过（功能不同走派生 new）。"""
    if module and str(card.get("base") or "") == module:
        return None
    if _fan_card_multi_hu(card):
        return {
            "change": "multi-method KB card → single segment script",
            "basis": "KB card has multiple hu segments; script requires single segment",
        }
    d = module_delta_for_card(card, deltas, module=module)
    return {"change": d["change"], "basis": d["basis"]} if d else None


def chi_stage_id() -> str:
    return ladder_ids.by_name(ladder_ids.op_type(), "单吃")


def neg_chi_kb_ref(ctx: gates.Ctx) -> str:
    """吃阶无窗卡（如下家弃牌不可吃）。按用途挑选，不按正负向边界。"""
    for row in ctx.base_cards():
        if str(row.get("feature") or "") != _op_feat():
            continue
        cid = str(row["case_id"])
        if not ladder_ids.token_in_stage(cid, "CHI"):
            continue
        summary = str(row.get("summary") or "")
        if "不可吃" in summary or "无吃" in summary:
            return cid
    return ""
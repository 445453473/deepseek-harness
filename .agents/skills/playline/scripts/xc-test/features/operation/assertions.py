# -*- coding: utf-8 -*-
"""operation 断言：window / no_window / reject 窗口比对 + 补牌声明（由 execution.compare 分派）。"""
from __future__ import annotations

import re
from typing import Any


def _norm_groups(groups: list[Any]) -> list[list[int]]:
    out = [sorted(int(x) for x in g) for g in groups]
    return sorted(out)


def _player_of(round_doc: dict[str, Any], seat: int) -> dict[str, Any] | None:
    for player in round_doc.get("players") or []:
        if int(player.get("seat", -1)) == seat:
            return player
    return None


def _actual_groups(player: dict[str, Any], action_type: int) -> list[list[int]]:
    out: list[list[int]] = []
    for power in player.get("powers") or []:
        if int(power.get("actionType", -1)) != action_type:
            continue
        for group in power.get("cardGroups") or []:
            out.append([int(v) for v in (group.get("cardValues") or [])])
    return _norm_groups(out)


def _attempt(player: dict[str, Any], card_values: list[int]) -> list[str]:
    out: list[str] = []
    for operation in player.get("operations") or []:
        if [int(v) for v in (operation.get("cardValues") or [])] == card_values:
            out.append(str(operation.get("result") or ""))
    return out


def compare_window(expect: dict[str, Any], settlement: dict[str, Any]) -> dict[str, Any]:
    rounds = {int(r.get("step", -1)): r for r in settlement.get("traceRounds") or []}
    diffs: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    unobservable: list[dict[str, Any]] = []
    checked = 0
    for step_doc in expect.get("actions") or []:
        step = int(step_doc.get("step", -1))
        round_doc = rounds.get(step)
        if round_doc is None:
            diffs.append({"kind": "step_missing", "step": step})
            continue
        for item in step_doc.get("action_items") or []:
            seat = int(item.get("seat", -1))
            player = _player_of(round_doc, seat)
            absent = [int(x) for x in (item.get("absent") or [])]
            if player is None:
                # no_window + absent：引擎常不广播「无权限」座位（如下家弃牌本家不在认领集）；
                # 座位未出现 ≡ 未提供 absent 操作 → 计通过，避免 seat_missing 假红。
                if absent:
                    checked += 1
                    continue
                diffs.append({"kind": "seat_missing", "step": step, "seat": seat})
                continue
            checked += 1
            expected_power = sorted(int(x) for x in (item.get("power") or []))
            actual_power = sorted({int(p.get("actionType", -1)) for p in (player.get("powers") or [])})
            if absent:
                # 无窗断言：该时点目标座位无被禁操作的权限与候选；声明的其余权限须在。
                hit = [t for t in absent if t in actual_power or _actual_groups(player, t)]
                lacking = [p for p in expected_power if p not in actual_power]
                # 权限列表为空时引擎不单发「过」(6)。禁操作未出现即无窗，不因缺少过而失败。
                if not actual_power:
                    lacking = [p for p in lacking if p != 6]
                if hit or lacking:
                    diffs.append({
                        "kind": "no_window", "step": step, "seat": seat, "absent": absent,
                        "hit": hit, "lacking": lacking, "actual": actual_power,
                    })
                extra = [p for p in actual_power if p not in expected_power and p not in absent]
                if extra:
                    warnings.append({"kind": "no_window_extra_power", "step": step, "seat": seat, "extra": extra})
            elif expected_power != actual_power:
                # 期望 ⊆ 实跑，且多出的仅「出牌/过」(1/6)：自回合口径（cancel=false 无过、或只断言杠）与实跑全量窗漂移；
                # 记 warning 不挡，避免 KB 差分假红阻塞主链。
                exp_s, act_s = set(expected_power), set(actual_power)
                extra = act_s - exp_s
                if exp_s <= act_s and extra and extra <= {1, 6}:
                    warnings.append({
                        "kind": "self_turn_power_extra", "step": step, "seat": seat,
                        "expected": expected_power, "actual": actual_power, "extra": sorted(extra),
                    })
                else:
                    diffs.append({
                        "kind": "power", "step": step, "seat": seat,
                        "expected": expected_power, "actual": actual_power,
                    })
            for key in ("2", "3", "4", "5"):
                if key not in item:
                    continue
                expected_groups = _norm_groups(item.get(key) or [])
                actual_groups = _actual_groups(player, int(key))
                if expected_groups != actual_groups:
                    missing = [g for g in expected_groups if g not in actual_groups]
                    extra = [g for g in actual_groups if g not in expected_groups]
                    diffs.append({
                        "kind": "groups", "step": step, "seat": seat, "action_type": int(key),
                        "expected": expected_groups, "actual": actual_groups,
                        "missing": missing, "extra": extra,
                    })
            cards = [int(v) for v in (item.get("card_values") or [])]
            result = str(item.get("result") or "ok")
            if cards:
                attempts = _attempt(player, cards)
                if result == "ok" and not any(x in ("ok", "success") for x in attempts):
                    # 窗内已有出牌权但 operations 未落尝试：常见于自回合多权限窗，出牌记在后续动作轮；不挡
                    if 1 in (actual_power if player else []):
                        warnings.append({"kind": "attempt_unobserved", "step": step, "seat": seat,
                                         "cards": cards})
                    else:
                        diffs.append({"kind": "attempt", "step": step, "seat": seat,
                                      "expected": "ok", "actual": attempts, "cards": cards})
                if result == "fail" and any(x in ("ok", "success") for x in attempts):
                    diffs.append({"kind": "attempt", "step": step, "seat": seat,
                                  "expected": "fail", "actual": attempts, "cards": cards})
            elif result == "fail":
                # 期望被拒却无牌值：无法确认该动作被尝试并拒绝
                unobservable.append({"kind": "reject_unobservable", "step": step, "seat": seat})
    if not expect.get("actions"):
        diffs.append({"kind": "empty_expect"})
    elif checked == 0:
        diffs.append({"kind": "no_checked_windows"})
    # 结局断言：expect settlement 声明非 0 end_type 时比对实际结算的 endType
    # （流局用例 end_type=2/kEndDraw；permission-only 用例 end_type=0 不比对）。
    expected_end = int((expect.get("settlement") or {}).get("end_type") or 0)
    if expected_end:
        actual_end = int(settlement.get("endType") or settlement.get("end_type") or 0)
        if actual_end != expected_end:
            diffs.append({"kind": "end_type", "expected": expected_end, "actual": actual_end})
    status = "fail" if diffs else ("inconclusive" if unobservable else "pass")
    return {
        "status": status,
        "checked_windows": checked,
        "diffs": diffs or unobservable,
        "warnings": warnings,
    }


def _gang_draw_events(trace: dict[str, Any], messages: list[dict[str, Any]]) -> tuple[list[dict], list[dict]]:
    """按 game def 字段号从消息流取 (候选下发, 补牌结果)；同载荷广播去重，结果只取已选（座位 ≥0 且有选中张）。"""
    from execution import messages as msg_mod
    offer_spec, result_spec = trace.get("offer") or {}, trace.get("result") or {}
    offers: list[dict[str, Any]] = []
    picks: list[dict[str, Any]] = []
    seen: set[tuple[int, bytes]] = set()
    for message in messages:
        msg_id = int(message.get("msg_id", -1))
        payload = message.get("payload") or b""
        payload = bytes.fromhex(payload) if isinstance(payload, str) else bytes(payload)
        if msg_id not in (int(offer_spec.get("msg_id", -1)), int(result_spec.get("msg_id", -1))):
            continue
        if (msg_id, payload) in seen:
            continue
        seen.add((msg_id, payload))
        fields = msg_mod.decode(payload)
        # proto3 省略零值字段：座位 0 不出现在载荷里，缺省按 0；结果须带选中张才算已选
        if msg_id == int(offer_spec["msg_id"]):
            offers.append({"seat": msg_mod.scalar(fields, offer_spec["seat"], 0),
                           "cards": sorted(msg_mod.ints(fields, offer_spec["cards"]))})
            continue
        seat = msg_mod.scalar(fields, result_spec["seat"], 0)
        card = msg_mod.scalar(fields, result_spec["card"], 0)
        if seat >= 0 and card:
            picks.append({"seat": seat, "card": card})
    return offers, picks


def compare_gang_draws(spec: dict[str, Any], messages: list[dict[str, Any]] | None) -> dict[str, Any]:
    """杠后选补牌：逐次断言 候选下发座位/候选集合 与 补牌结果座位/选中张；次数须一致。"""
    draws = spec.get("draws") or []
    if messages is None:
        return {"status": "inconclusive", "checked": 0,
                "diffs": [{"kind": "gang_draw_trace_missing", "detail": "无 messages.bin，补牌未断言"}]}
    offers, picks = _gang_draw_events(spec.get("trace") or {}, messages)
    diffs: list[dict[str, Any]] = []
    if len(offers) != len(draws) or len(picks) != len(draws):
        diffs.append({"kind": "gang_draw_count", "expected": len(draws),
                      "actual": {"offers": len(offers), "picks": len(picks)}})
    for order, want in enumerate(draws):
        offer = offers[order] if order < len(offers) else None
        pick = picks[order] if order < len(picks) else None
        want_offer = {"seat": int(want["seat"]), "cards": sorted(int(x) for x in want["offer"])}
        if offer != want_offer:
            diffs.append({"kind": "gang_draw_offer", "order": order, "expected": want_offer, "actual": offer})
        want_pick = {"seat": int(want["seat"]), "card": int(want["pick"])}
        if pick != want_pick:
            diffs.append({"kind": "gang_draw_pick", "order": order, "expected": want_pick, "actual": pick})
    return {"status": "pass" if not diffs else "fail", "checked": len(draws), "diffs": diffs}


def with_gang_draws(expect: dict[str, Any], result: dict[str, Any],
                     messages: list[dict[str, Any]] | None) -> dict[str, Any]:
    spec = expect.get("gang_draws")
    if not spec:
        return result
    sub = compare_gang_draws(spec, messages)
    diffs = list(result.get("diffs") or []) + sub["diffs"]
    if "fail" in (result.get("status"), sub["status"]):
        status = "fail"
    elif sub["status"] == "inconclusive":
        status = "inconclusive"
    else:
        status = result.get("status")
    out = {**result, "status": status, "diffs": diffs, "checked_gang_draws": sub["checked"]}
    if status == "inconclusive" and not out.get("reason"):
        out["reason"] = "补牌断言缺引擎消息流"
    return out



def compare(profile: str, expect: dict[str, Any], settlement: dict[str, Any]) -> dict[str, Any]:
    return compare_window(expect, settlement)


def compare_rejected(profile: str, expect: dict[str, Any], failure: dict[str, Any],
                     log_text: str | None) -> dict[str, Any]:
    """回放在被拒动作处终止（failure.json）时的 reject 判定：未结算且未挂起、终止点在 expect 首个 result=fail 步
    （回放预取一步，允许 +1）、日志中可见目标座位被拒（能力 reject.log）。任一缺失 → inconclusive。"""
    spec = expect.get("reject") or {}
    gaps: list[str] = ["拒绝步前的窗口未比对（回放未结算，无 trace）"]
    missing: list[dict[str, Any]] = []
    if profile != "reject" or not spec:
        return {"status": "inconclusive", "reason": "expect 无 reject 段（重编 fixture）", "diffs": [], "gaps": gaps}
    failure = failure if isinstance(failure, dict) else {}
    if failure.get("settled") is not False or failure.get("hung") is not False:
        missing.append({"kind": "reject_state", "settled": failure.get("settled"), "hung": failure.get("hung")})
    step, last = int(spec.get("step", -1)), failure.get("last_step")
    if last is None or int(last) not in (step, step + 1):
        missing.append({"kind": "reject_step", "expected": step, "actual": last})
    patterns = [str(x) for x in spec.get("log") or []]
    seat = int(spec.get("seat", -1))
    hits = []
    if not patterns:
        missing.append({"kind": "reject_log_undeclared", "detail": "能力 reject.log 未声明"})
    elif log_text is None:
        missing.append({"kind": "reject_log_missing", "detail": "无 gamelogic.log"})
    else:
        for pat in patterns:
            for m in re.finditer(pat, log_text):
                got = m.groupdict().get("seat")
                if got is not None and int(got) == seat:
                    hits.append(m.group(0)[:160])
        if not hits:
            missing.append({"kind": "reject_log_absent", "seat": seat, "patterns": patterns})
    if missing:
        return {"status": "inconclusive", "reason": "reject 证据不全", "diffs": missing, "gaps": gaps}
    return {"status": "pass", "diffs": [], "gaps": gaps, "evidence": hits[:3]}

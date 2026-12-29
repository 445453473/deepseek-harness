# -*- coding: utf-8 -*-
"""fan fixture 编码：KB data md（无财基型）→ autogp scenario/expect（设计 §6.3）。

- scenario: full 牌局（不注入 100 退出）；initial_data 墙序经 §5.5 放置守卫；
- expect: {actions: [], settlement: <期望结算 对应胡法行>}，settlement_full 对拍。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from core import markdown
from features.fan import planner, planner_core, settlement as C, wall_align
from features.shared.game_ctx import GameCtx, expand_tiles

METHOD_CN = {"self": "自摸", "discard": "点炮", "rob": "抢杠"}
GANG = planner_core.KONG
METHOD_REV = {"自摸": "self", "点炮": "discard", "抢杠": "rob"}


class EncodeError(RuntimeError):
    pass


@dataclass
class FanCase:
    case_id: str
    fan_name: str
    fan_id: int
    mode: str
    methods: list[str]
    hand_values: list[int] = field(default_factory=list)
    win_value: int = 0
    melds: list[dict] = field(default_factory=list)
    cai_rule: str = "无"
    piao_count: int = 0
    config: dict[str, str] = field(default_factory=dict)
    expected: dict[str, dict] = field(default_factory=dict)
    scene: str = ""
    verify_text: str = ""
    comp_text: str = ""
    conditions: str = ""
    # 展示层明确值（不写「见 data」）
    prereq_config_keys: list[str] = field(default_factory=list)
    condition_values: dict[str, Any] = field(default_factory=dict)
    fan_names: dict[int, str] = field(default_factory=dict)
    rules: dict[str, Any] = field(default_factory=dict)
    base_rules: dict[str, Any] = field(default_factory=dict)
    profile: dict[str, Any] = field(default_factory=dict)
    hand_text: str = ""
    melds_text: str = "无"
    win_text: str = ""
    seats: list[str] = field(default_factory=list)
    joker_name: str = ""
    hand_size: int = 0

    @property
    def slug(self) -> str:
        return "fan_%d" % self.fan_id

    @property
    def hand_case_id(self) -> str:
        return self.case_id

    def plan_seed_id(self) -> str:
        """发牌哈希键。展示用用例 ID 不带基座号，种子仍用 `<base>-<case_id>`，已写入手牌不变。"""
        base = str(getattr(self, "seed_base", "") or "")
        if base and not self.case_id.startswith(base + "-"):
            return "%s-%s" % (base, self.case_id)
        return self.case_id

    def _cond(self) -> dict:
        """番型域条件（KB condition_keys 驱动；piao/gang 由用例属性补充）。"""
        keys = {str(k) for k in (getattr(self, "condition_keys", None) or [])}
        out: dict = {}
        types = [str(m.get("type")) for m in (self.melds or [])]
        if any(t.endswith("gang") for t in types):
            out["gang"] = types
        if int(self.piao_count or 0):
            out["piao"] = int(self.piao_count)
        if self.cai_rule == "无" and "七对" in (self.fan_name or ""):
            out["no_cai"] = True
        for k in ("ten_wind", "single_wait", "tian_hu", "di_hu", "after_kong", "all_honor",
                  "all_triplet", "quad", "setup", "qiao_xiang"):
            if k in keys:
                out[k] = True
        return out

    def _beats(self, method: str, brief: bool = False) -> str:
        """族关键动作链（operation 场景流程口径：具体牌值 + 关键决策，其余按需省略）。"""
        win = self.win_text or "胡张"
        joker = self.joker_name or "财神"
        a, b, c = (self.seats + ["?"] * 3)[:3]
        rest = "/".join(self.seats[1:])
        piao = int(self.piao_count or 0)
        types = [str(m.get("type")) for m in (self.melds or [])]
        cond = self._cond()
        piao_first = str((self.condition_values or {}).get("order") or "") == "piao_first"
        melds_txt = self.melds_text if self.melds_text != "无" else ""
        if method == "discard":
            return "%s 摸打安全牌→打%s；%s 点炮胡" % (a, win, b)
        if method == "rob":
            return "%s 打%s（%s 过胡，%s 碰）→%s 摸%s补杠；%s 抢杠胡" % (c, win, b, a, a, win, b)
        if cond.get("tian_hu"):
            return "%s 起手%d张→自摸%s" % (a, self.hand_size + 1, win)
        if cond.get("di_hu"):
            return "%s 打安全牌→%s 首摸%s自摸" % (a, b, win)
        if cond.get("ten_wind"):
            return "%s 连摸打10张字牌→摸%s自摸" % (a, win)
        if types:
            if all(t == "chi" for t in types) and len(types) == planner.planner_core.MAX_CHI_MELDS:
                return "%s 摸打安全牌→连吃上家%d组（%s）→摸%s单吊胡" % (a, len(types), melds_txt, win)
            if piao and types == ["ming_gang"]:
                return ("%s 摸%s→打%s(飘×%d)→上家打杠牌→%s→补牌摸%s自摸"
                        % (a, joker, joker, piao, melds_txt, win)
                        if piao_first else
                        "%s 摸打安全牌→%s→补牌打%s(飘×%d)→摸%s自摸"
                        % (a, melds_txt, joker, piao, win))
            if piao and types == ["an_gang"]:
                return ("%s 摸%s→打%s(飘×%d)→%s→补牌摸%s自摸" % (a, joker, joker, piao, melds_txt, win)
                        if piao_first else
                        "%s 摸打安全牌→%s→补牌打%s(飘×%d)→摸%s自摸"
                        % (a, melds_txt, joker, piao, win))
            if types == ["ming_gang"]:
                return "%s 摸打安全牌→上家打杠牌→%s→补牌摸%s自摸" % (a, melds_txt, win)
            if types == ["an_gang"]:
                return "%s 起手%s→补牌→摸%s自摸" % (a, melds_txt, win)
            if types[0] == "ming_gang":
                return "%s 摸打安全牌→碰齐补杠牌→%s→连杠补牌→摸%s自摸" % (a, melds_txt, win)
            return "%s %s；连杠补牌→摸%s自摸" % (a, melds_txt, win)
        # 无副露自摸流（带财族/七对/爆头等）：庄家首摸即打起步（摸起手口径）
        lead = ("%s 摸%s→打%s(飘×%d)；" % (a, joker, joker, piao)) if piao else "%s 摸打安全牌；" % a
        return "%s%s 摸打安全牌（无权限窗）；%s 摸%s自摸胡" % (lead, rest, a, win)

    def scene_flow(self, method: str) -> str:
        """紧凑场景流程（operation 语义定义口径）：A 手牌要点 → 关键决策链 → 组成 → 结算。"""
        row = (self.expected or {}).get(method) or {}
        content = str(row.get("content") or "")
        hand = self.hand_text or "—"
        cai = ("（%s）" % self.cai_rule) if self.cai_rule and self.cai_rule != "无" else ""
        beats = self._beats(method)
        comp = ("（组成：%s）" % self.comp_text) if self.comp_text else ""
        flow = "A 手牌：%s%s；%s%s" % (hand, cai, beats, comp)
        if content:
            flow += "；%s" % content
        return flow

    def verify_point(self, method: str) -> str:
        """紧凑验证点（operation 语义定义口径）：【番型验证-番型】决策要点；命中番型；验证目标。"""
        row = (self.expected or {}).get(method) or {}
        vector = row.get("vector") or []
        cond = self._cond()
        goals = []
        if "piao" in cond:
            goals.append("验证飘数与带财结算")
        if "gang" in cond:
            goals.append("验证杠型识别与杠分结算")
        if cond.get("after_kong"):
            goals.append("验证杠后补牌自摸")
        if cond.get("quad"):
            goals.append("验证四张组（豪华）结构")
        if cond.get("no_cai"):
            goals.append("验证无财清一色七对结构" if (self.condition_values or {}).get("same_suit")
                         else "验证无财神七对结构")
        if cond.get("ten_wind"):
            goals.append("验证十风字牌连打胡")
        if cond.get("single_wait"):
            goals.append("验证单吊将胡")
        if cond.get("tian_hu") or cond.get("di_hu"):
            goals.append("验证天地胡限制")
        if not goals:
            goals.append("验证番型判定与结算")
        beats = self._beats(method, brief=True)
        fan_ids = "[%s]" % ",".join(str(x) for x in vector) if vector else "—"
        return "【番型验证-%s】%s；命中番型 %s；%s" % (self.fan_name, beats, fan_ids,
                                                    "；".join(goals))

    def describe_scene(self, method: str, ctx) -> str:
        """A/B/C/D 逐人逐步场景流程（与 operation 同粒度：每个人在胡之前具体做了什么）。

        A=庄0（赢家）、B=闲1、C=闲2、D=闲3。内容 = 配牌（各家手牌/财神/敲响/孤张说明）→
        逐巡摸打与权限决策（吃碰杠/过窗/飘财）→ 胡牌形态与组成 → 结算。
        """
        try:
            self.bind_ctx(ctx)
            out = planner.plan_case(self, method)
        except Exception:  # noqa: BLE001
            return self.scene_flow(method)
        plan = out["plan"]
        name = _tile_namer(ctx)

        def hand_text(cards) -> str:
            return " ".join(name(v) for v in [int(c) for c in cards])

        banker = int(plan.get("banker") or 0)
        seat_letters = {i: "%s(%s%d)" % (label, "庄" if i == banker else "闲", i)
                        for i, label in enumerate(self.seats)}
        cond = ((ctx.rules or {}).get("fan_conditions") or {}).get(self.fan_name) or {}
        cai = plan.get("cai_context") or {}
        joker = int(cai.get("actual_joker") or 0)
        hand = [int(v) for v in (plan.get("target_hand") or [])]
        win = int(self.win_value or 0)

        lines = []
        # 一、配牌（敲响/飘财标签由用例自身属性推导，不依赖设计期 rules 挂载）
        a_tags = []
        if joker:
            a_tags.append("财神%s×%d" % (name(joker), hand.count(joker)) if hand.count(joker) else "财神=%s" % name(joker))
        has_cai = self.cai_rule != "无"
        piao_n = int(self.piao_count or 0)
        if has_cai:
            a_tags.append("敲响报听（手含财神=万能听）")
        if piao_n:
            a_tags.append("飘财×%d" % piao_n)
        if self.melds_text and self.melds_text != "无":
            a_tags.append("副露规划=%s" % self.melds_text)
        lines.append("一、配牌：%s 起手 %d 张 [%s]%s；%s 各 %d 张孤张（数牌间距≥3、"
                     "字牌异值，全程不可能吃碰杠胡）"
                     % (seat_letters[banker], len(hand), hand_text(hand),
                        "（%s）" % "；".join(a_tags) if a_tags else "",
                        "/".join(self.seats[1:]), self.hand_size))
        # 二、逐巡动作
        action_seq = []
        for step in plan.get("actions") or []:
            for it in step.get("action_items") or []:
                typ = int(it.get("action_type") or 0)
                seat = int(it.get("seat") or 0)
                who = seat_letters.get(seat, "座位%d" % seat)
                vals = [int(v) for v in (it.get("card_values") or [])]
                if typ == 1 and vals:
                    value = vals[0]
                    tag = ""
                    if joker and value == joker:
                        tag = "（打出财神=飘财）"
                    elif seat == 0 and has_cai and not any("敲响" in x for x in action_seq):
                        tag = "（敲响报听首出）"
                    elif seat != 0:
                        tag = "（无权限窗，直接打）"
                    action_seq.append("%s 摸%s→打%s%s" % (who, name(value), name(value), tag))
                elif typ == 2 and vals:
                    action_seq.append("%s 吃%s→组成副露（%s）" % (who, name(vals[0]),
                                                              self.melds_text))
                elif typ == 3 and vals:
                    action_seq.append("%s 碰%s→组成刻子并打出安全牌" % (who, name(vals[0])))
                elif typ == GANG and vals:
                    kind = "暗杠" if len(set(vals)) == 1 and len(vals) == planner.planner_core.KONG_SIZE else "杠"
                    action_seq.append("%s %s%s（补牌）" % (who, kind, name(vals[0])))
                elif typ == 5 and vals:
                    if method == "discard":
                        action_seq.append("%s 胡%s（点炮，%s 打出）" % (who, name(vals[0]), self.seats[banker]))
                    elif method == "rob":
                        action_seq.append("%s 抢杠胡%s（%s 补杠）" % (who, name(vals[0]), self.seats[banker]))
                    else:
                        final_hand = hand + ([win] if win else [])
                        action_seq.append("%s 摸%s→自摸胡（胡牌形态 [%s]%s）"
                                          % (who, name(vals[0]), hand_text(final_hand),
                                             "；组成=%s" % self.comp_text if self.comp_text else ""))
                elif typ == 6:
                    action_seq.append("%s 过（权窗应答，放弃该弃牌的胡/碰/吃权）" % who)
                elif typ == 8:
                    action_seq.append("%s 敲响/报听确认" % who)
        lines.append("二、过程：" + "；".join(action_seq))
        # 三、结算
        content = str(((self.expected or {}).get(method) or {}).get("content") or "")
        lines.append("三、结算：命中番型 %s；%s" % (self.fan_name, content or "见期望结算"))
        return "".join(lines)


    def bind_ctx(self, ctx) -> None:
        """牌桌绑定：规则 / 座位标签 / 手牌张数 / 财神展示名 / planner 牌桌（唯一入口）。"""
        self.bind_rules(getattr(ctx, "rules", None))
        self.base_rules = dict(getattr(ctx, "rule", {}) or {})
        self.seed_base = str(getattr(ctx, "game_id", "") or "")
        self.profile = table_profile(ctx)
        self.seats = list(ctx.seats)
        self.hand_size = int(ctx.hand_size)
        self.joker_name = _tile_namer(ctx)(self.profile["cai"])

    def bind_rules(self, rules: dict | None) -> None:
        """从合并规则补齐条件/番型名（生成器与编码共用，KB 为唯一来源）。"""
        rules = rules or {}
        self.rules = dict(rules)
        if not self.condition_values:
            self.condition_values = dict(
                (rules.get("fan_conditions") or {}).get(self.fan_name) or {})
        if not getattr(self, "condition_keys", None):
            self.condition_keys = sorted(self.condition_values)
        if not self.fan_names:
            self.fan_names = dict(rules.get("fan_names") or {})


    def abcd_hands_text(self, method: str, ctx) -> str:
        """各家初始手牌（完整枚举，升序 + ×N，operation 卡同构）。"""
        try:
            self.bind_ctx(ctx)
            out = planner.plan_case(self, method)
        except Exception:  # noqa: BLE001
            return ""
        plan = out["plan"]
        winner = int(plan.get("winner") or 0)
        other = plan.get("other_hands") or {}
        hands: dict[int, list[int]] = {}
        for idx in range(ctx.players):
            if idx == winner:
                hands[idx] = [int(v) for v in plan.get("target_hand") or []]
            else:
                hands[idx] = [int(v) for v in other.get(idx, other.get(str(idx), []))]
        from features.shared import steps as step_fmt
        return step_fmt.format_initial_hands(hands, ctx.catalog, self.seats)

    def action_steps_text(self, method: str, ctx) -> str:
        """Action步骤（operation 同构）：机读头行 + 标准状态行（逐字段换行）。

        - 自回合：`take=X; play=X`（planner 摸打同牌模型）；有杠候选时附 power/gang/choose。
        - 权窗应答：只列有权限（吃/碰/杠/胡）的座位，无权限不写行。
        - 杠执行独立步；杠补牌独立 `take` 步（重扫 self_check，可测杠上杠）。
        - 吃/碰执行带 `play`；自摸胡 `take` + `choose=胡:X`。
        """
        try:
            self.bind_ctx(ctx)
            out = planner.plan_case(self, method)
        except Exception:  # noqa: BLE001
            return ""
        plan = out["plan"]
        from features.shared import steps as step_fmt

        seats = ctx.players
        winner = int(plan.get("winner") or 0)
        other = plan.get("other_hands") or {}
        hands: dict[int, list[int]] = {}
        for idx in range(seats):
            if idx == winner:
                hands[idx] = [int(v) for v in plan.get("target_hand") or []]
            else:
                hands[idx] = [int(v) for v in other.get(idx, other.get(str(idx), []))]
        melds = [dict(m) for m in (self.melds or [])]
        replacements = [int(v) for v in ((plan.get("meld_plan") or {}).get("replacements") or [])]
        joker = int((plan.get("cai_context") or {}).get("actual_joker") or 0)
        meld_tags: dict[int, list[str]] = {i: [] for i in range(seats)}
        pong_values: dict[int, list[int]] = {i: [] for i in range(seats)}

        def letter(seat: int) -> str:
            return self.seats[seat] if 0 <= seat < seats else "?"

        def name(value: int) -> str:
            return step_fmt.tile_name(int(value), ctx.catalog)

        def combo_text(tiles: list[int]) -> str:
            labels_ = [name(v) for v in sorted(tiles)]
            if len(labels_) == 3 and all(len(x) >= 2 for x in labels_) and \
                    len({x[-1] for x in labels_}) == 1:
                return "%s-%s-%s%s" % (labels_[0][:-1], labels_[1][:-1], labels_[2][:-1],
                                       labels_[0][-1])
            return "-".join(labels_)

        def chi_candidates(seat: int, value: int) -> list[list[int]]:
            return step_fmt.chi_candidates(int(value), hands[seat], ctx.catalog)

        def perms_of(seat: int, value: int, discarder: int | None = None) -> tuple[list[str], list[str]]:
            perms: list[str] = []
            chis = ([combo_text(c) for c in chi_candidates(seat, value)]
                    if discarder is None or seat == (discarder + 1) % seats else [])
            if chis:
                perms.append("吃")
            cnt = hands[seat].count(int(value))
            if cnt >= 2:
                perms.append("碰")
            if cnt >= 3:
                perms.append("杠")
            hu = (bool(joker) and joker in hands[seat]) or \
                C.is_winning_hand(list(hands[seat]) + [int(value)])
            if hu:
                perms.append("胡")
            if perms:
                perms.append("过")
            return perms, chis

        def tolerant_remove(seat: int, value: int, count: int) -> None:
            for _ in range(count):
                if int(value) in hands[seat]:
                    hands[seat].remove(int(value))

        def kong_kind(value: int) -> str:
            for m in melds:
                tiles = [int(v) for v in (m.get("tiles") or [])]
                if tiles and tiles[0] == int(value):
                    return str(m.get("type") or "")
            return ""

        def turn_fields(seat: int, drawn: int, self_draw: bool,
                        choose: str = "出牌", force_hu: bool = False) -> tuple[str, list[str]]:
            """打牌前扫描 → 自身检测 + 权限选择字段（power/gang/hu/choose）。

            - 自回合（self_draw=True）：14 张手牌扫描，胡/杠权限必须显式给出选择；
            - 吃/碰执行后打牌（self_draw=False）：13 张手牌扫描，不含胡。
            """
            cand = step_fmt.kong_candidates(hands[seat], pong_values.get(seat) or [], ctx.catalog)
            kong_values = sorted(set(cand["an"]) | set(cand["bu"]))
            hu = bool(force_hu) or (bool(self_draw) and (
                (bool(joker) and joker in hands[seat])
                or C.is_winning_hand(list(hands[seat]))))
            options = step_fmt.self_check_options(hu=hu, kong_values=kong_values,
                                                  catalog=ctx.catalog)
            if not hu and not kong_values:
                return "", options
            parts: list[str] = []
            powers = (["胡"] if hu else []) + ["出牌"] + (["杠"] if kong_values else []) + ["过"]
            parts.append("power=[%s]" % ",".join(powers))
            if kong_values:
                parts.append("gang=[%s]" % ",".join(name(v) for v in kong_values))
            if hu:
                parts.append("hu=[%s]" % name(drawn))
            parts.append("choose=%s" % choose)
            return "; ".join(parts), options

        def self_check_options(seat: int, *, hu: bool = False) -> list[str]:
            cand = step_fmt.kong_candidates(hands[seat], pong_values.get(seat) or [], ctx.catalog)
            values = sorted(set(cand["an"]) | set(cand["bu"]))
            if not hu:
                hu = (bool(joker) and joker in hands[seat]) or \
                    C.is_winning_hand(list(hands[seat]))
            return step_fmt.self_check_options(hu=hu, kong_values=values, catalog=ctx.catalog)

        def claims_of(discarder: int, value: int) -> list[tuple[int, list[str]]]:
            found: list[tuple[int, list[str]]] = []
            for seat in range(seats):
                if seat == discarder:
                    continue
                perms, _ = perms_of(seat, value, discarder)
                ops = [p for p in perms if p in ("吃", "碰", "杠", "胡")]
                if ops:
                    found.append((seat, ops))
            found.sort(key=lambda item: (item[0] - discarder) % seats)
            return found

        def window_header(seat: int, value: int, discarder: int | None = None) -> str:
            perms, chis = perms_of(seat, value, discarder)
            parts = ["power=[%s]" % ",".join(perms)]
            if chis:
                parts.append("chi=[%s]" % ",".join(chis))
            cnt = hands[seat].count(int(value))
            if cnt >= 2:
                parts.append("peng=[%s]" % name(value))
            if cnt >= 3:
                parts.append("gang=[%s]" % name(value))
            if "胡" in perms:
                parts.append("hu=[%s]" % name(value))
            return "; ".join(parts)

        def choose_of(seat: int, scripted: dict[int, tuple[int, list[int]]], value: int) -> str:
            if seat in scripted:
                styp, svals = scripted[seat]
                if styp == 6:
                    return "过"
                if styp == 2 and svals:
                    group = sorted(svals) if int(value) in svals else sorted(list(svals) + [int(value)])
                    return "吃:%s" % combo_text(group)
                if styp == 3 and svals:
                    return "碰:%s" % name(svals[0])
                if styp == GANG and svals:
                    return "杠:%s" % name(svals[0])
                if styp == 5 and svals:
                    return "胡:%s" % name(svals[0])
            return "过"

        def claim_lines(seat: int, value: int) -> list[str]:
            """裁牌后的权窗行（只列有权限座位；脚本动作映射到 choose）。"""
            scripted: dict[int, tuple[int, list[int]]] = {}
            claim_types = (2, 3, 4, 6) if method == "self" else (2, 3, 4, 5, 6)
            probe = idx + 1
            while probe < len(items) and int(items[probe][1].get("action_type") or 0) in claim_types:
                probe_it = items[probe][1]
                probe_seat = int(probe_it.get("seat") or 0)
                # 每个座位只取本权窗的第一次应答；后续杠/碰是该玩家自回合动作
                if probe_seat not in scripted:
                    scripted[probe_seat] = (
                        int(probe_it.get("action_type") or 0),
                        [int(v) for v in (probe_it.get("card_values") or [])])
                probe += 1
            rows: list[str] = []
            claims = claims_of(seat, value)
            if not claims:
                return rows
            for t, _ops in claims:
                rows.append(step_fmt.render_step(
                    step, letter(t),
                    "%s; choose=%s" % (window_header(t, value, seat), choose_of(t, scripted, value)),
                    catalog=ctx.catalog, cards=hands[t], melds=meld_tags[t]))
            return rows

        items = [(int(s.get("step") or 0), it)
                 for s in (plan.get("actions") or [])
                 for it in (s.get("action_items") or [])]

        lines: list[str] = []
        step = 0
        idx = 0
        last_play: int | None = None
        while idx < len(items):
            _, it = items[idx]
            typ = int(it.get("action_type") or 0)
            seat = int(it.get("seat") or 0)
            vals = [int(v) for v in (it.get("card_values") or [])]
            if typ == 1 and vals:
                value = vals[0]
                hands[seat].append(value)
                cards = list(hands[seat])
                extra, check = turn_fields(seat, value, True)
                claims = claims_of(seat, value)
                tolerant_remove(seat, value, 1)
                last_play = value
                header = "take=%s" % name(value)
                if extra:
                    header += "; " + extra
                header += "; play=%s" % name(value)
                step += 1
                lines.append(step_fmt.render_step(
                    step, letter(seat), header,
                    catalog=ctx.catalog, cards=cards, melds=meld_tags[seat],
                    self_check=check,
                    play_check=(value, [(letter(s), ops) for s, ops in claims])))
                if claims:
                    step += 1
                    lines.extend(claim_lines(seat, value))
                idx += 1
                continue
            if typ == 6:
                idx += 1
                continue
            if typ in (2, 3, 4) and vals:
                value = vals[0]
                play_value: int | None = None
                look = idx + 1
                if (look < len(items) and int(items[look][1].get("action_type") or 0) == 1
                        and int(items[look][1].get("seat") or 0) == seat):
                    play_value = int((items[look][1].get("card_values") or [0])[0])
                if typ == 2:
                    discard = last_play
                    group = sorted(vals)
                    if discard is not None and discard not in group:
                        group = sorted(group + [discard])
                    combo = combo_text(group) if group else name(value)
                    for companion in group:
                        if discard is None or companion != discard:
                            tolerant_remove(seat, companion, 1)
                    meld_tags[seat].append(combo)
                    action_text = "action=吃; meld=%s; result=ok" % combo
                elif typ == 3:
                    tolerant_remove(seat, value, 2)
                    pong_values[seat].append(value)
                    tag = "%s×3" % name(value)
                    meld_tags[seat].append(tag)
                    action_text = "action=碰; meld=%s; result=ok" % tag
                else:
                    declared = kong_kind(value) or (
                        "bu_gang" if value in pong_values[seat] else "")
                    kind = {"an_gang": "暗杠", "bu_gang": "补杠",
                            "ming_gang": "明杠"}.get(declared, "杠")
                    if kind == "补杠" and value not in hands[seat]:
                        # 自回合摸第 4 张补杠：先出摸牌行（杠选择），碰牌组改为杠牌组
                        hands[seat].append(value)
                        extra, check = turn_fields(seat, value, True, "杠:%s" % name(value))
                        step += 1
                        lines.append(step_fmt.render_step(
                            step, letter(seat),
                            "take=%s" % name(value) + ("; " + extra if extra else ""),
                            catalog=ctx.catalog, cards=hands[seat], melds=meld_tags[seat],
                            self_check=check))
                        pong_tag = "%s×3" % name(value)
                        if pong_tag in meld_tags[seat]:
                            meld_tags[seat].remove(pong_tag)
                    if kind == "暗杠":
                        tolerant_remove(seat, value, planner.planner_core.KONG_SIZE)
                    elif kind == "补杠":
                        tolerant_remove(seat, value, 1)
                    else:
                        tolerant_remove(seat, value, 3)
                    tag = "%s×4（%s）" % (name(value), kind)
                    meld_tags[seat].append(tag)
                    action_text = "action=杠; kong=%s; meld=%s×4; result=ok" % (kind, name(value))
                step += 1
                if typ == GANG:
                    # 杠执行独立步（不合并弃牌）；随后补牌为独立 take 步
                    lines.append(step_fmt.render_step(
                        step, letter(seat), action_text, catalog=ctx.catalog,
                        cards=hands[seat], melds=meld_tags[seat]))
                    if play_value is None and replacements:
                        replacement = replacements.pop(0)
                        hands[seat].append(replacement)
                        nxt = items[idx + 1][1] if idx + 1 < len(items) else {}
                        ntyp = int(nxt.get("action_type") or 0)
                        nvals = [int(v) for v in (nxt.get("card_values") or [])]
                        choose = ("杠:%s" % name(nvals[0])
                                  if ntyp == GANG and nvals else "出牌")
                        extra, check = turn_fields(seat, replacement, True, choose)
                        header = "take=%s" % name(replacement)
                        if extra:
                            header += "; " + extra
                        step += 1
                        lines.append(step_fmt.render_step(
                            step, letter(seat), header, catalog=ctx.catalog,
                            cards=hands[seat], melds=meld_tags[seat],
                            self_check=check))
                    if play_value is not None:
                        hands[seat].append(play_value)
                        cards = list(hands[seat])
                        extra, check = turn_fields(seat, play_value, True)
                        claims = claims_of(seat, play_value)
                        tolerant_remove(seat, play_value, 1)
                        header = "take=%s" % name(play_value)
                        if extra:
                            header += "; " + extra
                        header += "; play=%s" % name(play_value)
                        step += 1
                        lines.append(step_fmt.render_step(
                            step, letter(seat), header,
                            catalog=ctx.catalog, cards=cards, melds=meld_tags[seat],
                            self_check=check,
                            play_check=(play_value, [(letter(s), ops) for s, ops in claims])))
                        idx += 1
                        if claims:
                            step += 1
                            lines.extend(claim_lines(seat, play_value))
                elif play_value is not None:
                    cards = list(hands[seat])
                    extra, check = turn_fields(seat, play_value, False)
                    claims = claims_of(seat, play_value)
                    tolerant_remove(seat, play_value, 1)
                    header = action_text
                    if extra:
                        header += "; " + extra
                    header += "; play=%s" % name(play_value)
                    lines.append(step_fmt.render_step(
                        step, letter(seat), header,
                        catalog=ctx.catalog, cards=cards, melds=meld_tags[seat],
                        self_check=check,
                        play_check=(play_value, [(letter(s), ops) for s, ops in claims])))
                    idx += 1
                    if claims:
                        step += 1
                        lines.extend(claim_lines(seat, play_value))
                else:
                    lines.append(step_fmt.render_step(
                        step, letter(seat), action_text, catalog=ctx.catalog,
                        cards=hands[seat], melds=meld_tags[seat]))
                idx += 1
                continue
            if typ == 5 and vals:
                value = vals[0]
                if method == "self":
                    hands[seat].append(value)
                    extra, _check = turn_fields(seat, value, True,
                                                "胡:%s" % name(value), force_hu=True)
                    header = "take=%s" % name(value)
                    if extra:
                        header += "; " + extra
                    header += "; result=ok"
                    step += 1
                    lines.append(step_fmt.render_step(
                        step, letter(seat), header,
                        catalog=ctx.catalog, cards=hands[seat], melds=meld_tags[seat]))
                elif method == "rob":
                    step += 1
                    lines.append(step_fmt.render_step(
                        step, letter(seat),
                        "power=[胡,过]; hu=[%s]; choose=胡:%s" % (name(value), name(value)),
                        catalog=ctx.catalog, cards=hands[seat], melds=meld_tags[seat]))
                idx += 1
                continue
            idx += 1
        return "\n".join(lines)

def _tile_namer(ctx):
    from features.shared.game_ctx import tile_namer
    return tile_namer(ctx.catalog)


def enabled_methods(ctx, methods: list[str]) -> list[str]:
    """胡法过滤：游戏能力 `hu.discard=false` 不编点炮段；模块 test-config `scope.hu_methods` 限定测试范围。"""
    allow_discard = bool(ctx.cap("hu.discard"))
    scope = (getattr(ctx, "scope", None) or {}).get("hu_methods")
    return [m for m in methods if (m != "discard" or allow_discard)
            and (scope is None or m in scope)]


def table_profile(ctx) -> dict[str, Any]:
    """GameCtx → planner 牌桌（人数/墙长/手牌/财神牌值/翻牌位/庄家倍率公式）。"""
    mode = str(ctx.wildcard_type)
    cai = ctx.wildcard_tile_value if mode == "fixed" else ctx.substitute_value
    if cai is None:
        raise EncodeError("fan 牌桌缺财神牌（能力 wildcard.tile）")
    return {"tiles": list(ctx.pool), "copies": int(ctx.copies), "joker": ctx.wildcard_tile_value,
            "players": int(ctx.players), "wall": int(ctx.wall_size), "hand": int(ctx.hand_size),
            "cai": int(cai), "mode": mode, "flip_index": int(ctx.wildcard_flip_index),
            "banker_multiplier": ctx.cap("settlement.banker_multiplier")}


def _net_parse(text: str) -> dict[int, int]:
    out: dict[int, int] = {}
    for part in str(text or "").replace(" ", "").split(","):
        if not part or ":" not in part:
            continue
        seat, _, score = part.partition(":")
        out[int(seat)] = int(score)
    return out


def _vector_parse(text: str) -> list[int]:
    body = str(text or "").strip().strip("[]").strip()
    return [int(x) for x in body.replace(" ", "").split(",") if x]


def _points_parse(text: str) -> list[int]:
    body = str(text or "").strip()
    if not body or body == "—":
        return []
    return _vector_parse(body)


def _final_fields(four: str) -> dict[str, str]:
    """`### 终局` 键值行 → {组成,副露,胡张,财神}；缺节或空值跳过。"""
    body = "\n".join(x for x in markdown.sub_section(four, "终局").splitlines() if x.strip())
    out: dict[str, str] = {}
    for ln in body.splitlines():
        m = re.match(r"^(组成|副露|胡张|财神)\s*[:：]\s*(.+)$", ln.strip())
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if val in ("", "无", "—", "-"):
            continue
        out[key] = val
    return out


def _comp_hand_text(comp: str) -> str:
    """组成行 → 暗手展开文本（剥前缀与 `|` 副露侧）。"""
    line = re.sub(r"^(胡牌|出牌即胡)\s*", "", str(comp or "").strip())
    left = re.split(r"[|｜]", line, maxsplit=1)[0]
    return left.replace("+", " ").replace("＋", " ").strip()


def _parse_meld_token(text: str, catalog) -> dict | None:
    body = str(text or "").strip()
    if not body or body == "无":
        return None
    m = re.match(r"^(吃|碰|明杠|直杠|暗杠|补杠)\s*(.+)$", body)
    if not m:
        raise EncodeError("副露格式非法: %s" % body)
    kind, rest = m.group(1), m.group(2).strip()
    from features.shared import steps as step_fmt
    type_map = {"吃": "chi", "碰": "peng", "暗杠": "an_gang", "补杠": "bu_gang",
                **{k: "ming_gang" for k in step_fmt.MING_KONG}}
    if "×" in rest:
        name, _, num = rest.partition("×")
        count = int(re.match(r"(\d+)", num).group(1)) if re.match(r"(\d+)", num) else 4
        value = catalog.value(name.strip())
        tiles = [value] * count
    elif kind == "吃" and re.match(r"^\d+[万条筒]$", rest):
        unit = rest[-1]
        tiles = [catalog.value("%s%s" % (d, unit)) for d in rest[:-1]]
    else:
        tiles = [catalog.value(rest)]
    return {"type": type_map[kind], "tiles": tiles}


def parse_case_data(text: str, catalog, config_defaults: list[dict] | None = None) -> FanCase:
    """`config_defaults` = 规则包 `case_config`（通用配置变更）；卡内 `## 配置变更` 逐项覆盖。"""
    lines = text.splitlines()
    body = "\n".join(lines[1:]) if lines and lines[0].startswith("# ") else text
    meta = markdown.kv_table(markdown.section_text(body, "语义定义"))
    case_id = str(meta.get("用例ID") or "")
    if not case_id:
        raise EncodeError("语义定义缺 用例ID")
    fan_name = str(meta.get("番型名") or "")
    try:
        fan_id = int(meta.get("番型ID") or 0)
    except ValueError:
        raise EncodeError("%s 番型ID 非法: %s" % (case_id, meta.get("番型ID")))

    methods: list[str] = []
    for label in str(meta.get("胡法") or "").replace("、", " ").split():
        key = METHOD_REV.get(label.strip())
        if key and key not in methods:
            methods.append(key)

    config: dict[str, str] = {str(r.get("配置项") or "").strip(): str(r.get("选用值") or "").strip()
                              for r in (config_defaults or []) if str(r.get("配置项") or "").strip()}
    for table in markdown.parse_tables(markdown.section_text(body, "配置变更")):
        for row in table:
            key = str(row.get("配置项") or "").strip()
            if key and key not in ("配置项", "—"):
                config[key] = str(row.get("选用值") or "").strip()

    four = markdown.section_text(body, "4 人") or body
    final = _final_fields(four)
    if not final.get("组成"):
        raise EncodeError("%s 缺 ### 终局 / 组成" % case_id)

    comp_full = final["组成"]
    melds_raw = final.get("副露") or ""
    if not melds_raw and re.search(r"[|｜]", comp_full):
        _left, _, right = re.split(r"([|｜])", comp_full, maxsplit=1)
        melds_raw = right.strip()

    # 出牌即胡：组成是弃牌序列，不是暗手多集合
    if re.match(r"^出牌即胡\b", comp_full.strip()):
        hand_text = ""
        hand_values = []
    else:
        hand_text = _comp_hand_text(comp_full)
        hand_values = expand_tiles(hand_text, catalog)
    melds: list[dict] = []
    melds_text = melds_raw or "无"
    if melds_raw:
        for part in re.split(r"\s*/\s*", melds_raw):
            token = part.strip()
            if not token or token == "无":
                continue
            # 组成右侧裸「面×4 + 面×4」→ 按明杠解析
            if not re.match(r"^(吃|碰|明杠|直杠|暗杠|补杠)\b", token):
                for frag in re.split(r"\s*\+\s*", token):
                    frag = frag.strip()
                    if not frag:
                        continue
                    labeled = frag if re.match(r"^(吃|碰|明杠|直杠|暗杠|补杠)\b", frag) else ("明杠 " + frag)
                    meld = _parse_meld_token(labeled, catalog)
                    if meld:
                        melds.append(meld)
                continue
            meld = _parse_meld_token(token, catalog)
            if meld:
                melds.append(meld)
    win_name = final.get("胡张") or ""
    win_value = catalog.value(win_name) if win_name else 0
    cai_rule = final.get("财神") or "无"
    piao = 0
    m = re.search(r"飘(\d+)", cai_rule)
    if m:
        piao = int(m.group(1))

    expected: dict[str, dict] = {}
    note = str(meta.get("备注") or "")
    default_golden = "pending" if "pending" in note.lower() else "confirmed"
    for table in markdown.parse_tables(markdown.section_text(body, "期望结算")):
        for row in table:
            key = METHOD_REV.get(str(row.get("胡法") or "").strip())
            if not key:
                continue
            from_raw = str(row.get("放铳") or "").strip()
            expected[key] = {
                "winner": int(row.get("赢家") or 0),
                "from": None if from_raw in ("—", "-", "") else int(from_raw),
                "vector": _vector_parse(row.get("番型ID列表")),
                "fan_points": _points_parse(row.get("番型分")),
                "point": int(row.get("point") or 0),
                "net": _net_parse(row.get("逐座位净分")),
                "content": str(row.get("文案") or ""),
                "golden": str(row.get("状态") or default_golden).strip().lower(),
            }

    # face_of / 对拍：组成保留 `|` 副露侧；仅分行副露时拼回
    if melds_raw and not re.search(r"[|｜]", comp_full):
        prefix = ""
        rest = comp_full
        pm = re.match(r"^(胡牌|出牌即胡)\s*", comp_full)
        if pm:
            prefix, rest = pm.group(0), comp_full[pm.end():]
        display_comp = "%s%s | %s" % (prefix, rest.strip(), melds_raw)
    else:
        display_comp = comp_full

    return FanCase(
        case_id=case_id,
        fan_name=fan_name,
        fan_id=fan_id,
        mode=str(meta.get("模式") or ""),
        methods=methods,
        hand_values=hand_values,
        win_value=win_value,
        melds=melds,
        cai_rule=cai_rule,
        piao_count=piao,
        config=config,
        expected=expected,
        scene="",
        verify_text=markdown.section_text(body, "验什么").strip()
        or str(meta.get("验证点") or "").strip(),
        comp_text=display_comp,
        conditions="",
        hand_text=hand_text,
        melds_text=melds_text,
        win_text=win_name,
    )


def _audit_placement(plan: dict, fan_case: FanCase, method: str, ctx: GameCtx) -> None:
    hands = {int(plan["winner"]): list(plan["target_hand"])}
    for seat, cards in (plan.get("other_hands") or {}).items():
        hands[int(seat)] = [int(v) for v in cards]
    if sorted(hands) != list(range(ctx.players)):
        raise EncodeError("%s 座位集合非法" % fan_case.case_id)
    for seat, cards in hands.items():
        if len(cards) != ctx.hand_size:
            raise EncodeError("%s seat %d 初始手牌 %d 张，应为 %d"
                              % (fan_case.case_id, seat, len(cards), ctx.hand_size))
    wall = [int(v) for v in plan["wall"]]
    if len(wall) != ctx.wall_size:
        raise EncodeError("%s 牌墙 %d 张，应为 %d" % (fan_case.case_id, len(wall), ctx.wall_size))
    pool_check = C.check_tile_pool([v for cards in hands.values() for v in cards] + wall,
                                   ctx.pool, ctx.copies)
    if pool_check["unknown"] or pool_check["over"]:
        raise EncodeError("%s 牌池校验失败: %s" % (fan_case.case_id, pool_check))
    if not plan.get("joker_guard"):
        raise EncodeError("%s 缺少 §5.5 财神放置守卫结果" % fan_case.case_id)


def _with_window_passes(actions: list[dict[str, Any]], plan: dict[str, Any],
                        fan_case: FanCase, ctx: GameCtx,
                        method: str = "self") -> list[dict[str, Any]]:
    """在每次弃牌后补权窗应答（CANCEL），覆盖引擎会开、编排未声明的窗口。

    - 常规窗：下家吃 / 任意家碰杠 / 胡（含财神判听）；
    - 飘家族：赢家打出财神（飘）后，引擎对后续每次弃牌都开胡窗（敲响/跟飘）→ 补「过」；
    - 编排下一组若已声明该窗动作（吃/碰/杠/胡），不重复补过。
    """
    from features.shared import steps as step_fmt

    winner = int(plan.get("winner") or 0)
    hands: dict[int, list[int]] = {winner: [int(v) for v in (plan.get("target_hand") or [])]}
    for seat, cards in (plan.get("other_hands") or {}).items():
        hands[int(seat)] = [int(v) for v in (cards or [])]
    joker = int((plan.get("cai_context") or {}).get("actual_joker") or 0)
    players = ctx.players
    kong = planner.planner_core.KONG_SIZE
    pongs: dict[int, set[int]] = {seat: set() for seat in range(players)}
    passed: dict[int, set[int]] = {seat: set() for seat in range(players)}
    piao_played = False
    last_discard: int | None = None

    def remove(seat: int, value: int, count: int) -> None:
        for _ in range(count):
            if int(value) in hands[seat]:
                hands[seat].remove(int(value))

    def window_seats(discarder: int, value: int) -> list[int]:
        """引擎实际会开、编排未声明的窗口（保守口径）。

        - 他家：吃（限下家）/ 碰 / 杠（孤张构造下通常为空）；
        - 赢家：飘后（打出财神）每次弃牌开胡/敲响窗；飘前按财神百搭胡张判断；
          已过（漏胡）的同牌不再开窗。
        """
        found: list[int] = []
        for seat in range(players):
            if seat == discarder:
                continue
            has = False
            if seat != winner:
                if seat == (discarder + 1) % players and \
                        step_fmt.chi_candidates(value, hands[seat], ctx.catalog):
                    has = True
                if hands[seat].count(value) >= 2:
                    has = True
            elif value not in passed[seat]:
                # 飘后引擎对每次弃牌开胡/敲响窗（需应答）；飘前的财神百搭窗由
                # 规划期 safe_pool 排除（等牌集已含财神百搭），不需脚本应答。
                if piao_played:
                    has = True
            if has:
                found.append(seat)
        found.sort(key=lambda seat: (seat - discarder) % players)
        return found

    out: list[dict[str, Any]] = []
    step_no = 0
    for gi, group in enumerate(actions):
        items = [dict(it) for it in (group.get("action_items") or [])]
        out.append({"step": step_no, "action_items": items})
        step_no += 1
        next_items = (actions[gi + 1].get("action_items") or []) if gi + 1 < len(actions) else []
        for item in items:
            typ = int(item.get("action_type") or 0)
            seat = int(item.get("seat") or 0)
            vals = [int(v) for v in (item.get("card_values") or [])]
            if typ == 1 and vals:
                value = vals[0]
                hands[seat].append(value)
                seats = window_seats(seat, value)
                claimed: set[int] = set()
                for nxt in next_items:
                    ntyp = int(nxt.get("action_type") or 0)
                    nseat = int(nxt.get("seat") or 0)
                    nvals = [int(v) for v in (nxt.get("card_values") or [])]
                    if ntyp in (2, 3, 4) and nvals and value in nvals:
                        claimed.add(nseat)      # 吃/碰/杠：弃牌在牌组内
                    elif ntyp == 5 and nvals and nvals[0] == value and method == "discard":
                        claimed.add(nseat)      # 点炮胡：仅点炮方法在弃牌上胡
                cancels = [t for t in seats if t not in claimed]
                remove(seat, value, 1)
                if seat == winner and joker and value == joker:
                    piao_played = True
                last_discard = value
                if cancels:
                    out.append({"step": step_no, "action_items": [
                        {"action_type": 6, "seat": t, "card_values": [], "flag": 0}
                        for t in cancels]})
                    for t in cancels:
                        passed[t].add(value)
                    step_no += 1
            elif typ == 2 and vals:
                need = [v for v in vals if last_discard is None or v != last_discard]
                for value in need:
                    remove(seat, value, 1)
            elif typ == 3 and vals:
                remove(seat, vals[0], 2)
                pongs[seat].add(vals[0])
            elif typ == GANG and vals:
                value = vals[0]
                if len(vals) >= kong:
                    remove(seat, value, kong)
                    pongs[seat].discard(value)
                elif value in pongs[seat]:
                    remove(seat, value, 1)
                    pongs[seat].discard(value)
                else:
                    remove(seat, value, 3)
            last_discard = None if typ != 1 else last_discard
    return out


def encode_case(fan_case: FanCase, method: str, ctx: GameCtx, *, case_id: str,
                desc: str, base: str = "",
                format_sha256: dict[str, str] | None = None,
                assertion_profile: str = "settlement_full",
                scenario_scope: str = "full",
                seed: int | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    if ctx.wildcard_type not in ("fixed", "flip"):
        raise EncodeError("fan 用例需要财神模式（fixed/flip），当前 %s" % ctx.wildcard_type)
    if method not in enabled_methods(ctx, [method]):
        raise EncodeError("%s 胡法 %s 未启用（能力 hu.discard 或模块 scope.hu_methods）" % (fan_case.case_id, method))
    if not fan_case.condition_values:
        fan_case.condition_values = dict(
            ((ctx.rules or {}).get("fan_conditions") or {}).get(fan_case.fan_name) or {})
    if not fan_case.fan_names:
        fan_case.fan_names = dict((ctx.rules or {}).get("fan_names") or {})
    fan_case.bind_ctx(ctx)
    fan_case.seed_base = str(base or ctx.game_id or "")
    substitute = int(fan_case.profile["cai"])
    fan_case.conditions = ("先飘后杠"
                           if str(fan_case.condition_values.get("order") or "") == "piao_first"
                           else "")
    out = planner.plan_case(fan_case, method, seed=seed)
    plan = out["plan"]
    cai_ctx = plan.get("cai_context") or {}
    winner_hand_joker = bool(cai_ctx.get("hand_uses_cai"))
    # 财神守卫按赢家手牌实际持有的财神实体值审计：
    # fixed=财神牌；flip=翻出牌 X，多财飘替身场景手牌持有替身时按替身审计
    # （替身其余散落墙内为普通翻财神口径，历史金标 flip 实证不参与放置审计）
    hand_vals = [int(v) for v in plan["target_hand"]]
    if str(cai_ctx.get("mode") or "fixed") == "flip" and substitute in hand_vals:
        guard_joker = substitute
    else:
        guard_joker = int(cai_ctx.get("actual_joker") or substitute)
    if not wall_align.guard_joker_placement(
            plan, out["fan_hand"], joker=guard_joker,
            winner_hand_joker=winner_hand_joker,
            winner_draw_joker=winner_hand_joker):
        raise EncodeError("%s 财神放置守卫未通过（§5.5）" % fan_case.case_id)
    _audit_placement(plan, fan_case, method, ctx)

    # 番型域条件断言（规则包 config.yaml#fan_conditions）：fixtures 质量从「能编码」升级为
    # 「编码即证明满足番型成立条件」（§2.7 番型域）
    actions = plan["actions"]
    cond = ((ctx.rules or {}).get("fan_conditions") or {}).get(fan_case.fan_name) or {}
    WAIT = 8
    inject_wait = bool(ctx.cap("settlement.qiao_xiang"))
    if cond.get("qiao_xiang") and inject_wait:
        has_wait = any(int(i.get("action_type")) == WAIT
                       or int(i.get("flag") or 0) == 1
                       for a in actions for i in a.get("action_items") or [])
        if not has_wait:
            # 财神弃牌注入 flag=1 触发「跟飘/飘限制」power 窗（fixed/flip 均实证）→ 跳过；
            # 注入只针对赢家的非财神出牌；财神弃牌的敲响由引擎自动登记
            # （play-caishen qiaoxiang wait）。其余 power=4 窗（敲响 offer/跟飘）
            # 为引擎 bot 超时自动应答类（mask=0 实证不可手动应答），数据侧无解。
            piao_tile = int(cai_ctx.get("actual_joker") or substitute)
            play_steps = [a for a in actions
                          if any(int(i.get("action_type")) == 1
                                 and int(i.get("seat") or 0) == int(plan["winner"])
                                 and [int(v) for v in (i.get("card_values") or [])] != [piao_tile]
                                 for i in a.get("action_items") or [])]
            if play_steps:
                # 报听并入赢家首次非财神出牌（kFlagWait=1 直通 MsgPlayC.flag）
                play_steps[0]["action_items"][0]["flag"] = 1
            # 无出牌流（起手暗杠族）：敲响由引擎自动判定，不注入动作
    if "piao" in cond:
        # 飘财实体值按模式取：fixed=财神牌；flip=翻出牌 X（cai_context.actual_joker）
        piao_tile = int(cai_ctx.get("actual_joker") or substitute)
        piao_plays = sum(1 for a in actions for i in a.get("action_items") or []
                         if int(i.get("action_type")) == 1
                         and int(i.get("seat") or 0) == int(plan["winner"])
                         and [int(v) for v in (i.get("card_values") or [])] == [piao_tile])
        if piao_plays != int(cond["piao"]):
            raise EncodeError("%s 飘数不符：条件 %s，编排 %d"
                              % (fan_case.case_id, cond["piao"], piao_plays))
    if "gang" in cond:
        gang_want = str(cond["gang"])
        gang_kinds = {("ming_gang",): "ming_gang", ("an_gang",): "an_gang",
                      ("ming_gang", "bu_gang"): "ming_bu_chain",
                      ("an_gang", "an_gang"): "an_gang_chain"}
        meld_kinds = tuple(str(m.get("type")) for m in (fan_case.melds or []))
        if gang_want.startswith("an_gang_chain") and meld_kinds != ("an_gang",) * len(meld_kinds):
            raise EncodeError("%s 杠要求不符：需连续暗杠，实际 %s" % (fan_case.case_id, meld_kinds))
        if gang_want == "ming_bu_chain" and not (meld_kinds[0] == "ming_gang"
                                                 and all(k == "bu_gang" for k in meld_kinds[1:])):
            raise EncodeError("%s 杠要求不符：需明杠+补杠链，实际 %s" % (fan_case.case_id, meld_kinds))
        if gang_want in ("ming_gang", "an_gang") and meld_kinds != (gang_want,):
            raise EncodeError("%s 杠要求不符：需 %s，实际 %s" % (fan_case.case_id, gang_want, meld_kinds))

    rule = dict(ctx.rule or {})
    for key, chosen in (fan_case.config or {}).items():
        if chosen not in ("", "—"):
            try:
                rule[key] = int(chosen)
            except ValueError:
                raise EncodeError("%s 配置 %s 非法: %s" % (fan_case.case_id, key, chosen))
    # 胡前置 config 类：rule 必须含全部前置键（G-FAN-05 编码期，缺键即错，防「胡不了」）
    prereq_keys = {str(k) for k in (getattr(fan_case, "prereq_config_keys", None) or [])}
    missing = sorted(k for k in prereq_keys if k not in rule)
    if missing:
        raise EncodeError("%s 缺少胡前置配置键（hu-prereq）：%s" % (fan_case.case_id, missing))
    if method == "discard" and prereq_keys:
        # HU-DIANPAO：庄闲相对（庄0→闲1）由编排保证；弃牌非财神；牢数≥3 由 3 牢基线保证
        if fan_case.win_value == int(ctx.wildcard_tile_value or substitute):
            raise EncodeError("%s 违反 HU-DIANPAO：弃牌不能是财神" % fan_case.case_id)

    banker = int(plan["banker"])
    hands = {int(plan["winner"]): list(plan["target_hand"])}
    for seat, cards in (plan.get("other_hands") or {}).items():
        hands[int(seat)] = [int(v) for v in cards]
    players = [
        {"seat": seat, "role": "zhuang" if seat == banker else "xian",
         "numid": seat, "score": 0}
        for seat in range(ctx.players)
    ]
    declarations: list[dict[str, Any]] = []
    joker_meta = int(ctx.wildcard_tile_value or substitute) if ctx.wildcard_type == "fixed" else int(
        (plan.get("cai_context") or {}).get("actual_joker") or 0)
    if ctx.wildcard_type == "flip":
        declarations.append({"kind": ctx.declaration_kind(), "cards": [joker_meta]})
    initial_data: dict[str, Any] = {
        "banker_seat": banker,
        "wall": [int(v) for v in plan["wall"]],
        "player_hands": [{"seat": seat, "cards": hands[seat]} for seat in range(ctx.players)],
        "banker_streak": 0,
        "declarations": declarations,
    }
    initial_data["joker"] = joker_meta

    scenario = {
        "schema_version": "xflow-test-scenario",
        "feature": "fan",
        "scenario_kind": "fan",
        "scenario_scope": scenario_scope,
        "assertion_profile": assertion_profile,
        "id": case_id,
        "desc": desc,
        "label": [
            "variant:%s-%s" % (ctx.game_id, ctx.variant.replace("_", "")),
            "banker:%d" % banker,
            "players:%d" % ctx.players,
            "fan:%d" % fan_case.fan_id,
            "case:%s" % method,
            "dim:%s" % fan_case.fan_name,
        ],
        "players": players,
        "rule": json.dumps(rule, ensure_ascii=False, sort_keys=True),
        "fan_rule": "",
        "initial_data": initial_data,
        "actions": actions,
        "source": {
            "generator": "xc-test",
            "case_id": case_id,
            "base": base,
            "mode": fan_case.mode,
            "format_commit": ctx.format_commit,
            "format_sha256": dict(ctx.format_sha256 or {}),
        },
    }
    expect = {
        "schema_version": "xflow-test-expect",
        "assertion_profile": assertion_profile,
        "actions": [],
        "settlement": out["settlement"],
    }
    if fan_case.fan_id:
        expect["target_fan_ids"] = [int(fan_case.fan_id)]
    return scenario, expect

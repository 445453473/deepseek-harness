# @xc.asset id: gate-g6-fan-weld
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: gate-g6-fan-weld
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""G6 Fan weld：番型单一真相源 / HuTypeEx 禁番名 / 注册闭环 / 组合番路径。

对照 fantype-short、logic-short §1、inherit-priority、common-mistakes。
另检：Logic 须 InitAlgorithm（禁 RegisterAllFans）；路径 B Get* 与 TestFan 同层共置。
轴例外：多响轴下转移类分项须显式分支（`G6_SETTLE_AXIS_NO_BRANCH` / RC-SETTLE-AXIS）。
仅扫描 --touched 及相关兄弟文件（fan_type / init / algorithm / logic / define）。
不修改业务代码；FAIL → rewrite_task。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

# 番语义名（HuTypeEx / kHtEx 不得承载）
FAN_SEMANTIC_TOKEN = re.compile(
    r"(?:BaoTou|CaiPiao|GangShang|KaiHua|LianGang|GangBao|GangPiao|PiaoGang|"
    r"QiKe|ShiFeng|DieCheng|"
    r"爆头|报头|财飘|杠上花|杠开|连杠|杠爆|杠飘|飘杠|七客|十风)",
    re.I,
)
HUTYPE_EX_ENUM = re.compile(r"\benum\s+HuTypeEx\b")
KHTEX = re.compile(r"\bkHtEx\w+\b")
KGFTID = re.compile(r"\bkGftid\w+\b|\bGameBaseFanTypeID\b|\bGameExtraFanTypeID\b")
KFT = re.compile(r"\bkFT\w+\b|\bHzmjFanTypeId\b|\b\w+FanTypeId\b")
KFT_GAME = re.compile(r"\bkFT\w*Game\w*\b|\benum\s+\w*GameFanTypeId\b")
IS_FAN = re.compile(r"\b(?:static\s+)?bool\s+(IsFanType\w+)\s*\(")
ADD_FAN_IS = re.compile(
    r"AddFan\s*\([^;]*?(?:CommonGameFanType|GameFanType)::(IsFanType\w+)",
    re.S,
)
APPEND_GAME = re.compile(r"AppendFanCnt\s*\(\s*(kFT\w*Game\w*)")
COMBO_IS = re.compile(
    r"IsFanType(?:GangBao|GangPiao|PiaoGang|QiKe)\w*"
)
ATOMIC_SKIP = re.compile(
    r"IsFanType(?:GangBao|GangPiao|PiaoGang|QiKe)\w*"
)
# 路径 B：fan_type 映射 vs algorithm 平行表
FAN_GET_COMBO = re.compile(
    r"\bGet(?:GangBao|GangPiao|PiaoGang|QiKe)FanId\b"
)
ALGO_OWN_COMBO_MAPPER = re.compile(
    r"\b(?:static\s+)?(?:int32_t|int)\s+(?:GangBao|GangPiao|PiaoGang|QiKe)FanId\s*\("
)
ALGO_CALLS_FAN_GET = re.compile(
    r"(?:CommonGameFanType|GameFanType)::Get(?:GangBao|GangPiao|PiaoGang|QiKe)FanId"
)
ALGO_HARDCODE_COMBO_KFT = re.compile(
    r"\bkFT\w*(?:GangBao|GangPiao|PiaoGang|QiKe)\d"
)
# Logic 番注册入口
REGISTER_ALL_FANS = re.compile(r"\bRegisterAllFans\s*\(")
INIT_ALGORITHM_CALL = re.compile(r"\bInitAlgorithm\s*\(")
# 弱判定：杠开类只比 gang_level==1
WEAK_GANG_KAI_HEAD = re.compile(
    r"IsFanType(?:GangShangKai|GangHua)\w*\s*\([^)]*\)\s*\{"
)
GANG_LEVEL_ONLY = re.compile(r"gang_level\s*==\s*1")
GANG_BU_OR_STATE = re.compile(
    r"gang_bu|all_states_|kMahState(?:M|C|T)?Kong|kMahStateTake",
    re.I,
)
# IsFanType* 函数头 → 体（探针：胡资格不得进番型谓词）
IS_FAN_TYPE_HEAD = re.compile(
    r"\bbool\s+(?:\w+::)?(IsFanType\w+)\s*\([^)]*\)\s*(?:const\s*)?\{"
)
# 探针命中形（可增补；玩法词仅作形，非一类主语 · HC-G6）
FAN_ELIGIBILITY_IN_ISFAN = re.compile(
    r"\b(?:ding_que_suit|GetDingQueSuit|IsDingQueMah|IsHaveQueSuit|"
    r"IsQueMenValidForHu|IsBrokenSeat|GetHuType)\b|"
    r"缺门合法|定缺花色不出现",
    re.I,
)
# 展示向叠乘旁路形（探针/可增补 · HC-G6：禁绑玩法专名为主语）
# 结构：注释/文档把本应 fan_ids 展示的叠乘写成「不进 fan_ids / 一律进扩展袋 / fan_ids 空」
FAN_DISPLAY_BYPASS = re.compile(
    r"附加叠乘进结算扩展袋|附加叠乘（若有）进结算扩展|"
    r"附加叠乘[^\n]{0,16}而非\s*`?fan_ids`?|"
    r"无枚举[^\n]{0,24}进结算扩展|"
    r"fan_ids\s*空[（(][^\n]{0,40}不进|"
    r"不进\s*`?fan_ids`?[^\n]{0,16}(?:SETTLE|旁路|扩展|附加袋|无枚举)|"
    r"(?:旁路乘|结算旁路)[^\n]{0,40}fan_ids",
    re.I,
)
# 组合番：Init 已登记但 TestFan 跳过合成
COMBO_SKIP_COMMENT = re.compile(r"跳过合成|尚未含组合番|组合番[^\n]{0,20}骨架")
# 互斥表同轨（探针/可增补 · HC-G6：禁绑玩法专名；脚手架路径豁免）
PAIRWISE_FAN_REP = re.compile(
    r"for\s*\([^)]*\b(\w+)\s*=\s*(\w+)\s*\+\s*1\b[^)]*\)[^\n]{0,160}"
    r"AddFanFanRep\s*\(\s*\2\s*,\s*\1\s*\)",
    re.S,
)
ADD_FAN_FAN_REP = re.compile(r"\bAddFanFanRep\s*\(")
CANCON_CALL = re.compile(r"\b(?:CanCon|CanFanFanCon)\s*\(")
COMBO_REG_IN_INIT = re.compile(
    r"\bregister_combo\b|\bGet(?:GangBao|GangPiao|PiaoGang|QiKe)FanId\b|"
    r"\bkFT\w*Game(?:GangBao|GangPiao|PiaoGang|QiKe)\d",
    re.I,
)
# MakeFanFuncParams：扩展 Params cast 失败却 return true（扩展字段永不填）
# 覆盖：if (!hp) / if (hp == nullptr) / if (hp == nullptr || data == nullptr || …)
FAN_PARAMS_CAST_BAIL = re.compile(
    r"dynamic_cast\s*<\s*\w*FanFuncParams\s*\*>\s*\([^)]*\)\s*;"
    r".{0,240}?"
    r"if\s*\([^)]{0,160}?(?:!\w+|(\w+)\s*==\s*nullptr)[^)]{0,160}?\)\s*\{\s*return\s+true\s*;",
    re.S,
)
NEW_FAN_PARAMS = re.compile(r"\bNewFanFuncParams\s*\(")
TEST_FAN_OVERRIDE = re.compile(
    r"\bbool\s+\w+::TestFan\s*\(|\bvirtual\s+bool\s+TestFan\s*\("
)
CALC_FAN_POINT_OVERRIDE = re.compile(
    r"\bvoid\s+\w+::CalcFanPoint\s*\(|\bvirtual\s+void\s+CalcFanPoint\s*\("
)
# Hu 主路径：CountFan 后又 CountFanPoint 盖掉 TestFan/CalcFanPoint 点数
COUNTFAN_THEN_COUNTFANPOINT = re.compile(
    r"\bCountFan\s*\([^;]{0,200}?;.{0,400}?\bCountFanPoint\s*\(",
    re.S,
)
# MakeFanFuncParams 对扩展字段硬赋 0/false +「后续卡」占位
MAKEFAN_HARDZERO = re.compile(
    r"\b(?:hp|h|parms?|params?)->(?:gang_piao_order|ten_wind_count|ten_wind_hu|shi_feng_extra)\s*=\s*"
    r"(?:0|false)\s*;"
    r"[^\n]{0,120}(?:后续|待接入|占位|T0\d|保持默认)",
    re.I,
)
MAKEFAN_HARDZERO_PLAIN = re.compile(
    r"\b(?:hp|h)->(?:gang_piao_order|ten_wind_count)\s*=\s*0\s*;"
    r"|->ten_wind_hu\s*=\s*false\s*;"
)
SET_DUO_XIANG_FALSE = re.compile(r"\bSetDuoXiang\s*\(\s*false\s*\)")
DUO_XIANG_SIGNAL = re.compile(
    r"SetDuoXiang\s*\(\s*false\s*\)|duo_xiang\s*关|一炮单响|轴\s*A[^\n]{0,24}单响",
    re.I,
)


def _brace_body(text: str, open_idx: int) -> str:
    """open_idx 指向 '{';返回匹配到的函数体（不含外层花括号）。"""
    depth = 0
    for i in range(open_idx, len(text)):
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i]
    return ""


def _norm(p: str) -> str:
    n = p.replace("\\", "/").lstrip("\ufeff")
    while n.startswith("./"):
        n = n[2:]
    return n


def _read(fp: Path) -> str:
    if not fp.is_file():
        return ""
    return fp.read_text(encoding="utf-8", errors="replace")


def _touched_list(path: Path) -> List[str]:
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    out: List[str] = []
    for ln in raw.splitlines():
        s = _norm(ln.strip())
        if s and not s.startswith("#"):
            out.append(s)
    return out


def _resolve(repo: Path, rel: str) -> Path:
    fp = Path(rel)
    return fp if fp.is_absolute() else repo / rel


def _siblings(touched: List[str], repo: Path) -> Dict[str, Path]:
    """按系列目录收集 fan_type/init/algorithm/define 候选。"""
    out: Dict[str, Path] = {}
    dirs: Set[Path] = set()
    for rel in touched:
        fp = _resolve(repo, rel)
        if fp.is_file():
            dirs.add(fp.parent)
            # common_game/...
            if fp.parent.name == "common_game" or "common_game" in _norm(rel):
                dirs.add(fp.parent)
            # hmj_server
            if fp.parent.name.endswith("_server"):
                dirs.add(fp.parent)
    for d in dirs:
        for name, key in (
            ("common_game_fan_type.h", "common_fan_h"),
            ("common_game_fan_type.cpp", "common_fan_cpp"),
            ("game_fan_type.h", "game_fan_h"),
            ("common_game_init.cpp", "init_cpp"),
            ("common_game_algorithm.h", "algo_h"),
            ("common_game_algorithm.cpp", "algo_cpp"),
            ("common_game_define.h", "define_h"),
            ("common_game_server_config.cpp", "cfg_cpp"),
            ("common_game_logic.cpp", "logic_cpp"),
            ("game_define.h", "game_define_h"),
        ):
            cand = d / name
            if cand.is_file() and key not in out:
                out[key] = cand
            # also search parent common_game from com_game etc.
            if not cand.is_file() and d.name == "com_game":
                cand2 = d.parent / name
                if cand2.is_file() and key not in out:
                    out[key] = cand2
    # walk up from any touched to find common_game
    for rel in touched:
        parts = Path(_norm(rel)).parts
        if "common_game" in parts:
            idx = parts.index("common_game")
            cg = repo.joinpath(*parts[: idx + 1])
            for name, key in (
                ("common_game_fan_type.h", "common_fan_h"),
                ("common_game_fan_type.cpp", "common_fan_cpp"),
                ("common_game_init.cpp", "init_cpp"),
                ("common_game_algorithm.h", "algo_h"),
                ("common_game_algorithm.cpp", "algo_cpp"),
                ("common_game_define.h", "define_h"),
                ("common_game_server_config.cpp", "cfg_cpp"),
                ("common_game_logic.cpp", "logic_cpp"),
            ):
                cand = cg / name
                if cand.is_file():
                    out[key] = cand
        if any(p.endswith("_server") for p in parts):
            for i, p in enumerate(parts):
                if p.endswith("_server"):
                    gs = repo.joinpath(*parts[: i + 1])
                    cand = gs / "game_fan_type.h"
                    if cand.is_file():
                        out["game_fan_h"] = cand
                    cand_cpp = gs / "game_fan_type.cpp"
                    if cand_cpp.is_file():
                        out["game_fan_cpp"] = cand_cpp
                    break
    return out


def check_define(text: str, rel: str, errs: List[str]) -> None:
    if not text:
        return
    if HUTYPE_EX_ENUM.search(text) or KHTEX.search(text):
        # 整段 enum 或任意 kHtEx + 番语义
        if FAN_SEMANTIC_TOKEN.search(text) or HUTYPE_EX_ENUM.search(text):
            # 若仅有 kHtExCount/Base 且无番名可放过；有 enum HuTypeEx 即拦
            if HUTYPE_EX_ENUM.search(text) or (
                KHTEX.search(text) and FAN_SEMANTIC_TOKEN.search(text)
            ):
                errs.append(
                    "G6_HUTYPE_EX_FAN: %s declares HuTypeEx/kHtEx* for fan "
                    "semantics; use kFT* in *_fan_type.h only (fantype-short)"
                    % rel
                )


def check_fan_header(text: str, rel: str, errs: List[str]) -> None:
    if not text:
        return
    has_gftid = bool(KGFTID.search(text))
    has_kft = bool(re.search(r"\bkFT\w+\b|\bHzmjFanTypeId\b", text))
    if has_gftid and has_kft:
        errs.append(
            "G6_DUAL_FAN_ID: %s has both kGftid*/GameBaseFanTypeID and "
            "kFT*/HzmjFanTypeId; keep a single id_registry segment "
            "(fantype-short §7)" % rel
        )
    # 不再强制「组合番必须进 server」——与 TestFan 同层即可（fantype-short §6）


def check_defaulted_redef(h_text: str, cpp_text: str, h_rel: str, cpp_rel: str, errs: List[str]) -> None:
    """`.h` =default 时 `.cpp` 禁止再写同名空构造/析构。"""
    if not h_text or not cpp_text:
        return
    # ClassName() = default;  / virtual ~ClassName() = default;
    defaulted = re.findall(
        r"(?:virtual\s+)?~?([A-Za-z_]\w*)\s*\(\s*\)\s*=\s*default\s*;",
        h_text,
    )
    for name in defaulted:
        # Foo::Foo() { ... } or Foo::~Foo() { ... }
        pat = re.compile(
            r"\b%s::(?:~)?%s\s*\(\s*\)\s*\{" % (re.escape(name), re.escape(name))
        )
        if pat.search(cpp_text):
            errs.append(
                "G6_DEFAULTED_REDEF: %s has %s()/=default but %s also defines "
                "%s::%s(); keep only one (fantype-short / common-mistakes)"
                % (h_rel, name, cpp_rel, name, name)
            )


def check_init_cfg(text: str, rel: str, errs: List[str]) -> None:
    if not text:
        return
    if KGFTID.search(text) and re.search(
        r"\b(?:AddFan|SetFanMult|GetFanMult|InitDefaultFanMult|InitFanType)\b",
        text,
    ):
        errs.append(
            "G6_LEGACY_GFTID_WIRE: %s wires AddFan/SetFanMult with "
            "kGftid*/GameBaseFanTypeID; use registered kFT* only "
            "(fantype-short §7)" % rel
        )


def check_weld_coverage(
    fan_h: str, init_cpp: str, errs: List[str], *, fan_rel: str, init_rel: str
) -> None:
    if not fan_h or not init_cpp:
        return
    decls = [m.group(1) for m in IS_FAN.finditer(fan_h)]
    added = set(ADD_FAN_IS.findall(init_cpp))
    # also plain AddFan(..., IsFanTypeX, without class prefix
    added |= set(
        re.findall(r"AddFan\s*\([^;]*?\b(IsFanType\w+)\b", init_cpp, re.S)
    )
    missing = []
    for name in decls:
        if ATOMIC_SKIP.search(name):
            continue  # combo path may be TestFan-only if no dual-path
        if name not in added:
            missing.append(name)
    if missing:
        sample = ", ".join(missing[:8])
        more = "" if len(missing) <= 8 else " (+%d)" % (len(missing) - 8)
        errs.append(
            "G6_ISFAN_NOT_REGISTERED: %s declares atomic IsFanType* not in "
            "%s AddFanType: %s%s (fantype-short §8)"
            % (fan_rel, init_rel, sample, more)
        )


def check_dual_combo_path(fan_h: str, algo: str, errs: List[str]) -> None:
    if not fan_h or not algo:
        return
    has_combo_is = bool(COMBO_IS.search(fan_h))
    has_append = bool(APPEND_GAME.search(algo))
    if has_combo_is and has_append:
        errs.append(
            "G6_COMBO_DUAL_PATH: both IsFanTypeGangBao*/GangPiao*/PiaoGang*/QiKe* "
            "and TestFan AppendFanCnt(kFT*Game*) present; pick one path "
            "(fantype-short 禁止组合番双路径)"
        )


def check_dual_combo_mapper(
    fan_h: str, fan_cpp: str, algo_h: str, algo_cpp: str, errs: List[str]
) -> None:
    """路径 B：Get*FanId 在 fan_type 时，algorithm 禁平行 *FanId / 手写 kFT* 组合表。"""
    fan_text = (fan_h or "") + "\n" + (fan_cpp or "")
    algo_text = (algo_h or "") + "\n" + (algo_cpp or "")
    if not FAN_GET_COMBO.search(fan_text):
        return
    if ALGO_OWN_COMBO_MAPPER.search(algo_text):
        errs.append(
            "G6_COMBO_MAPPER_DUAL: *_fan_type has Get*FanId but *_algorithm also "
            "declares GangBao/GangPiao/PiaoGang/QiKeFanId; keep mapper only in "
            "fan_type and call XxxFanType::Get* from TestFan (fantype-short 路径 B)"
        )
        return
    if ALGO_HARDCODE_COMBO_KFT.search(algo_cpp or "") and not ALGO_CALLS_FAN_GET.search(
        algo_cpp or ""
    ):
        errs.append(
            "G6_COMBO_MAPPER_DUAL: *_algorithm hardcodes kFT*GangBao/GangPiao/"
            "PiaoGang/QiKe without calling XxxFanType::Get*FanId "
            "(fantype-short 路径 B)"
        )


def check_orphan_combo_mapper(
    game_fan_h: str,
    game_fan_cpp: str,
    algo_cpp: str,
    errs: List[str],
    *,
    game_rel: str,
    algo_rel: str,
) -> None:
    """server 声明 Get*FanId 但 common TestFan 从不调用 → 分层错误。"""
    game_text = (game_fan_h or "") + "\n" + (game_fan_cpp or "")
    if not FAN_GET_COMBO.search(game_text):
        return
    if ALGO_CALLS_FAN_GET.search(algo_cpp or ""):
        return
    errs.append(
        "G6_ORPHAN_COMBO_MAPPER: %s declares Get*FanId but %s TestFan never "
        "calls GameFanType/CommonGameFanType::Get*FanId; co-locate mapper "
        "with TestFan (usually common_game_fan_type; fantype-short §6)"
        % (game_rel, algo_rel or "algorithm")
    )


def check_logic_init_algorithm(text: str, rel: str, errs: List[str]) -> None:
    """OnGameStart 路径须 InitAlgorithm，禁 RegisterAllFans 代替。"""
    if not text or not re.search(r"logic\.cpp$", rel, re.I):
        return
    if not re.search(r"\bOnGameStart\b", text):
        return
    if REGISTER_ALL_FANS.search(text) and not INIT_ALGORITHM_CALL.search(text):
        errs.append(
            "G6_LOGIC_NO_INIT_ALGORITHM: %s calls RegisterAllFans but not "
            "InitAlgorithm; use GetGameInit().InitAlgorithm(this) "
            "(logic-short §1 / fantype-short §4)" % rel
        )
    elif (
        re.search(r"\bAddFanType\s*\(", text)
        and not INIT_ALGORITHM_CALL.search(text)
        and not REGISTER_ALL_FANS.search(text)
    ):
        # Logic 直接 AddFanType 也算绕开 InitAlgorithm
        errs.append(
            "G6_LOGIC_NO_INIT_ALGORITHM: %s calls AddFanType from Logic; "
            "wrap via InitAlgorithm (Algorithm::Init + AddFanType) "
            "(logic-short §1)" % rel
        )


def check_weak_gang_kai(fan_cpp: str, rel: str, errs: List[str]) -> None:
    """杠开类判定不得只靠 gang_level==1。"""
    if not fan_cpp:
        return
    for m in WEAK_GANG_KAI_HEAD.finditer(fan_cpp):
        # m.end()-1 指向函数体起始 '{'
        body = _brace_body(fan_cpp, m.end() - 1)
        if GANG_LEVEL_ONLY.search(body) and not GANG_BU_OR_STATE.search(body):
            errs.append(
                "G6_WEAK_GANG_KAI: %s IsFanTypeGangShangKai/GangHua only checks "
                "gang_level==1; require after-kong evidence "
                "(gang_bu / all_states_ kong→take; fantype-short §9)"
                % rel
            )
            break


def check_fan_eligibility_in_isfan(fan_cpp: str, rel: str, errs: List[str]) -> None:
    """胡资格（定缺/缺门/已胡/破产等）不得写进 IsFanType* 函数体（RC-FAN-WELD）。"""
    if not fan_cpp:
        return
    seen: Set[str] = set()
    for m in IS_FAN_TYPE_HEAD.finditer(fan_cpp):
        name = m.group(1)
        body = _brace_body(fan_cpp, m.end() - 1)
        hit = FAN_ELIGIBILITY_IN_ISFAN.search(body)
        if not hit:
            continue
        key = "%s:%s" % (rel, name)
        if key in seen:
            continue
        seen.add(key)
        errs.append(
            "G6_FAN_ELIGIBILITY_IN_ISFAN: %s %s body contains hu-eligibility "
            "token %r — move to TestHu/Judge; IsFanType* is structure-only "
            "(fantype-short §9 / RC-FAN-WELD)"
            % (rel, name, hit.group(0))
        )


def check_fan_display_bypass(
    texts: List[tuple[str, str]], errs: List[str]
) -> None:
    """展示向叠乘不得旁路：命中「不进 fan_ids / 一律进扩展袋」旁路形（RC-FAN-WELD）。"""
    blob = "\n".join(t for _, t in texts if t)
    if not blob.strip():
        return
    hit = FAN_DISPLAY_BYPASS.search(blob)
    if not hit:
        return
    rels = ",".join(r for r, t in texts if t) or "fan/settle"
    errs.append(
        "G6_FAN_DISPLAY_BYPASS: %s documents display-mult bypass %r — "
        "client-displayed mult needs IsFanType*+AddFan into TestFan/fan_ids "
        "(fantype-short §9 / RC-FAN-WELD)"
        % (rels, hit.group(0)[:48])
    )


def _is_simple_scaffold(rel: str) -> bool:
    p = _norm(rel).replace("\\", "/")
    return "/game_simple/" in p or p.startswith("game_simple/")


def check_fan_base_mutex_bucket(init_cpp: str, errs: List[str], *, init_rel: str) -> None:
    """InitFanType 禁抄脚手架基础段两两 AddFanFanRep（RC-FAN-WELD）。"""
    if not init_cpp or _is_simple_scaffold(init_rel or ""):
        return
    if PAIRWISE_FAN_REP.search(init_cpp):
        errs.append(
            "G6_FAN_BASE_MUTEX_BUCKET: %s InitFanType pairwise AddFanFanRep(i,j) "
            "over a contiguous fan range — register only declared conflict groups "
            "(fw-mah-fan §2.1 / algorithm-short §8 / RC-FAN-WELD)"
            % (init_rel or "init")
        )


def check_fan_mutex_table_dead(
    algo_cpp: str, init_cpp: str, errs: List[str], *, algo_rel: str
) -> None:
    """Init 填了 AddFanFanRep，但 override TestFan 不调用 CanCon（死表）。"""
    if not algo_cpp or not init_cpp:
        return
    if not ADD_FAN_FAN_REP.search(init_cpp):
        return
    if not TEST_FAN_OVERRIDE.search(algo_cpp):
        return
    if CANCON_CALL.search(algo_cpp):
        return
    errs.append(
        "G6_FAN_MUTEX_TABLE_DEAD: %s overrides TestFan but never calls "
        "CanCon/CanFanFanCon while InitFanType registered AddFanFanRep — "
        "table and TestFan must be the same track "
        "(algorithm-short §8 / RC-FAN-WELD)"
        % (algo_rel or "algorithm")
    )


def check_combo_synthesis_skipped(
    algo_cpp: str, init_cpp: str, errs: List[str], *, algo_rel: str
) -> None:
    """Init 已登记组合档，但 TestFan 跳过合成 / 不调 Get*FanId。"""
    if not algo_cpp:
        return
    if not COMBO_REG_IN_INIT.search(init_cpp or ""):
        return
    if ALGO_CALLS_FAN_GET.search(algo_cpp):
        return
    if COMBO_SKIP_COMMENT.search(algo_cpp) or FAN_GET_COMBO.search(init_cpp or ""):
        errs.append(
            "G6_COMBO_SYNTHESIS_SKIPPED: %s Init registers combo fans but "
            "TestFan skips synthesis / never calls XxxFanType::Get*FanId "
            "(fantype-short 路径 B / algorithm-short)"
            % (algo_rel or "algorithm")
        )


def check_fan_params_cast_bail(
    algo_cpp: str, algo_h: str, errs: List[str], *, algo_rel: str
) -> None:
    """有 NewFanFuncParams 时，MakeFanFuncParams 不得 cast 失败就 return true。"""
    if not algo_cpp:
        return
    if not NEW_FAN_PARAMS.search(algo_h or "") and not NEW_FAN_PARAMS.search(algo_cpp):
        return
    if FAN_PARAMS_CAST_BAIL.search(algo_cpp):
        errs.append(
            "G6_FAN_PARAMS_CAST_BAIL: %s MakeFanFuncParams dynamic_cast fails "
            "then return true — extended fields never fill; Hu path must use "
            "NewFanFuncParams() object (algorithm-short §2–3)"
            % (algo_rel or "algorithm")
        )


def _find_hu_siblings(touched: List[str], repo: Path) -> Dict[str, Path]:
    """定位 common_game_com_hu.{h,cpp} / game_com_hu.*。"""
    out: Dict[str, Path] = {}
    for rel in touched:
        parts = Path(_norm(rel)).parts
        if "common_game" in parts:
            idx = parts.index("common_game")
            cg = repo.joinpath(*parts[: idx + 1])
            for name, key in (
                ("com_game/common_game_com_hu.cpp", "hu_cpp"),
                ("com_game/common_game_com_hu.h", "hu_h"),
            ):
                cand = cg / name
                if cand.is_file():
                    out[key] = cand
        for i, p in enumerate(parts):
            if p.endswith("_server"):
                gs = repo.joinpath(*parts[: i + 1])
                for name, key in (
                    ("com_game/game_com_hu.cpp", "hu_cpp"),
                    ("com_game/game_com_hu.h", "hu_h"),
                ):
                    cand = gs / name
                    if cand.is_file() and key not in out:
                        out[key] = cand
    return out


def _hu_method_bodies(hu_cpp: str, meth: str) -> str:
    bodies: List[str] = []
    for m in re.finditer(
        r"\b\w+::%s\s*\([^)]*\)\s*(?:override\s*)?\{" % meth, hu_cpp or ""
    ):
        bodies.append(_brace_body(hu_cpp or "", m.end() - 1))
    return "\n".join(bodies)


def _has_hu_override(hu_h: str, hu_cpp: str, meth: str) -> bool:
    return bool(
        re.search(rf"\b{meth}\s*\([^;]*\)\s*(?:override)?\s*;", hu_h or "")
        or re.search(rf"\b\w+::{meth}\s*\(", hu_cpp or "")
    )


def check_hu_power_in_checkhu(
    hu_cpp: str, errs: List[str], *, hu_rel: str
) -> None:
    """Judge* 发权不得改调 CheckHu。缺门/资格走 TestHu；CheckHu 是 Execute 落地。"""
    if not hu_cpp:
        return
    for meth in ("JudgeSelf", "JudgeDiscard", "JudgeRobKong"):
        body = _hu_method_bodies(hu_cpp, meth)
        if re.search(r"\bCheckHu\s*\(", body):
            errs.append(
                "G6_HU_POWER_IN_CHECKHU: %s %s calls CheckHu — "
                "power/eligibility (que/already-hu/TestFan/min fan) belongs in "
                "TestHu; CheckHu is Execute落地 (algorithm-short §4 / step-types §3.1)"
                % (hu_rel or "com_hu", meth)
            )


def check_hu_new_fan_params(
    algo_h: str,
    algo_cpp: str,
    hu_cpp: str,
    hu_h: str,
    errs: List[str],
    *,
    algo_rel: str,
    hu_rel: str,
) -> None:
    """系列有 NewFanFuncParams + TestFan/CalcFanPoint 时，发权必须 ② override TestHu 且工厂进 TestHu。

    仅 override CheckHu 不够（会把发权塞进落地钩子）。Judge* 里偶发工厂也不算。
    CheckHu 若也 override，工厂可进 CheckHu 供 Execute 落地，但不能替代 TestHu。
    """
    if not (NEW_FAN_PARAMS.search(algo_h or "") or NEW_FAN_PARAMS.search(algo_cpp or "")):
        return
    if not (
        TEST_FAN_OVERRIDE.search(algo_h or "")
        or TEST_FAN_OVERRIDE.search(algo_cpp or "")
        or CALC_FAN_POINT_OVERRIDE.search(algo_h or "")
        or CALC_FAN_POINT_OVERRIDE.search(algo_cpp or "")
    ):
        return
    if not (hu_cpp or "").strip() and not (hu_h or "").strip():
        return

    testhu_override = _has_hu_override(hu_h, hu_cpp, "TestHu")
    testhu_body = _hu_method_bodies(hu_cpp, "TestHu")
    factory_in_testhu = bool(NEW_FAN_PARAMS.search(testhu_body))

    if testhu_override and factory_in_testhu:
        return

    errs.append(
        "G6_HU_NEW_FAN_PARAMS: %s declares NewFanFuncParams + TestFan/CalcFanPoint "
        "but %s lacks TestHu override that calls NewFanFuncParams — "
        "CheckHu-only / Judge* factory is not enough; 发权 is TestHu "
        "(algorithm-short §4)"
        % (algo_rel or "algorithm", hu_rel or "com_hu")
    )


def check_countfanpoint_overwrite(
    hu_cpp: str, errs: List[str], *, hu_rel: str
) -> None:
    """禁止 CountFan 后用 CountFanPoint 覆盖点（抹掉 CalcFanPoint 动态档/附加倍）。"""
    if not hu_cpp:
        return
    if COUNTFAN_THEN_COUNTFANPOINT.search(hu_cpp):
        errs.append(
            "G6_COUNTFANPOINT_OVERWRITE: %s calls CountFan then CountFanPoint — "
            "use TestFan/CalcFanPoint point (or NewFanFuncParams path); "
            "CountFanPoint cannot express combo dynamic / addon mult "
            "(algorithm-short §4 / fantype-short)"
            % (hu_rel or "com_hu")
        )


def check_makefan_hardzero(
    algo_cpp: str, errs: List[str], *, algo_rel: str
) -> None:
    """MakeFanFuncParams 禁止用「后续卡」把 ten_wind/gang_piao 硬置 0。"""
    if not algo_cpp:
        return
    if MAKEFAN_HARDZERO.search(algo_cpp):
        errs.append(
            "G6_MAKEFAN_HARDZERO: %s MakeFanFuncParams hard-zeros ten_wind/gang_piao "
            "with deferred/placeholder comment — wire from ServerData getters or "
            "explicit deferred on task card (algorithm-short MakeFan)"
            % (algo_rel or "algorithm")
        )
        return
    # 无注释的连续硬置（gang_piao_order=0 且 ten_wind_*=0/false）也拦
    if (
        re.search(r"->gang_piao_order\s*=\s*0\s*;", algo_cpp)
        and re.search(r"->ten_wind_(?:count\s*=\s*0|hu\s*=\s*false)\s*;", algo_cpp)
    ):
        errs.append(
            "G6_MAKEFAN_HARDZERO: %s MakeFanFuncParams assigns gang_piao_order=0 and "
            "ten_wind_* defaults without reading ServerData — wire Play/Kong Data "
            "(algorithm-short MakeFan)"
            % (algo_rel or "algorithm")
        )


def _infer_module_dir(task_card: Path) -> Optional[Path]:
    """从 task-card 向上找含 hld.md / spec_index.md 的模块目录。"""
    cur = task_card.resolve().parent
    for _ in range(10):
        if (cur / "hld.md").is_file() or (cur / "spec_index.md").is_file():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def _authority_xiang_blob(module_dir: Optional[Path]) -> str:
    """spec/hld/M-flow 主口径；不含 M-step 冻结位说明。"""
    if module_dir is None or not module_dir.is_dir():
        return ""
    parts: List[str] = []
    for rel in ("hld.md", "spec_index.md"):
        fp = module_dir / rel
        if fp.is_file():
            parts.append(_read(fp))
    flow = module_dir / "design" / "server" / "M-flow.md"
    if flow.is_file():
        parts.append(_read(flow))
    for fp in sorted(module_dir.glob("spec_*.md")):
        if fp.name == "spec_index.md":
            continue
        parts.append(_read(fp))
    return "\n".join(parts)


def _xiang_mode(blob: str) -> str:
    n_multi = len(re.findall(r"一炮多响", blob or ""))
    n_single = len(re.findall(r"一炮单响", blob or ""))
    if n_multi > n_single:
        return "multi"
    if n_single > n_multi:
        return "single"
    return "unknown"


def check_duo_xiang_weld(
    task_text: str,
    logic_cpp: str,
    cfg_cpp: str,
    errs: List[str],
    *,
    logic_rel: str,
    cfg_rel: str,
    module_dir: Optional[Path] = None,
) -> None:
    """多响：禁 SetDuoXiang(false)。单响：任务信号须落到调用。"""
    code = (logic_cpp or "") + "\n" + (cfg_cpp or "")
    mode = _xiang_mode(_authority_xiang_blob(module_dir))
    if mode == "multi":
        if SET_DUO_XIANG_FALSE.search(code):
            errs.append(
                "G6_DUO_XIANG_FORBIDDEN: spec/hld/M-flow is 一炮多响 but "
                "%s / %s calls SetDuoXiang(false) (axis A freeze is 单响-only; "
                "keep BaseConfig duo_xiang default)"
                % (logic_rel or "logic.cpp", cfg_rel or "server_config.cpp")
            )
        return
    blob = task_text or ""
    if not DUO_XIANG_SIGNAL.search(blob):
        return
    if SET_DUO_XIANG_FALSE.search(code):
        return
    errs.append(
        "G6_DUO_XIANG_MISSING: task/design requires 一炮单响/SetDuoXiang(false) but "
        "%s / %s has no SetDuoXiang(false) (axis A; M-step-action / LoadBoxJsonConfig)"
        % (logic_rel or "logic.cpp", cfg_rel or "server_config.cpp")
    )


def _extract_named_fn(text: str, name: str) -> str:
    m = re.search(r"\b%s\s*\([^)]*\)\s*(?:const\s*)?\{" % re.escape(name), text or "")
    if not m:
        return ""
    return _brace_body(text, m.end() - 1)


# 探针/可增补 · HC-G6：分项落地标识（转移/转付），非玩法专名
SETTLE_AXIS_FN = re.compile(
    r"(?:void|bool|int32_t|int16_t|int)\s+(?:\w+::)?(\w*(?:CallTransfer|HuJiaoZhuanYi)\w*)"
    r"\s*\([^)]*\)\s*(?:const\s*)?\{",
    re.I,
)
SETTLE_AXIS_BRANCH = re.compile(
    r"\bIsDuoXiang\b|\bSetDuoXiang\b|\bDuoXiang\b|多响|"
    r"CountHuSeat|HuSeatCnt|\bhu_seats\b",
    re.I,
)


def check_settle_axis_exception(
    text: str, mode: str, rel: str, errs: List[str]
) -> None:
    """RC-SETTLE-AXIS：多响轴已冻结时，转移类分项禁止无条件执行。"""
    if mode != "multi":
        return
    for m in SETTLE_AXIS_FN.finditer(text or ""):
        name = m.group(1)
        body = _brace_body(text or "", m.end() - 1)
        if not body:
            continue
        stripped = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
        stripped = re.sub(r"//[^\n]*", "", stripped)
        stmts = [ln.strip() for ln in stripped.splitlines() if ln.strip()]
        if not stmts or all(ln.startswith("(void)") for ln in stmts):
            continue
        if SETTLE_AXIS_BRANCH.search(body):
            continue
        errs.append(
            "G6_SETTLE_AXIS_NO_BRANCH: %s %s has settle side-effect but no "
            "duo-xiang/hu-seat branch (RC-SETTLE-AXIS: frozen multi-hu axis "
            "must skip declared-incompatible items)"
            % (rel or "server_data.cpp", name)
        )


def check(
    touched: List[str],
    repo_root: Path,
    *,
    force_siblings: bool = True,
    task_text: str = "",
    module_dir: Optional[Path] = None,
) -> List[str]:
    errs: List[str] = []
    if not touched:
        return []

    # 仅当 touched 命中敏感文件时启用（含 Hu：工厂焊装 / CountFanPoint）
    sensitive = [
        p
        for p in touched
        if re.search(
            r"(fan_type\.(h|cpp)$|common_game_define\.h$|game_define\.h$|"
            r"common_game_init\.cpp$|common_game_algorithm\.(h|cpp)$|"
            r"common_game_server_config\.cpp$|common_game_logic\.cpp$|"
            r"game_logic\.cpp$|"
            r"(?:common_game_)?com_hu\.(h|cpp)$|game_com_hu\.(h|cpp)$|"
            r"(?:common_game_)?com_result\.(h|cpp)$|game_com_result\.(h|cpp)$)",
            p,
            re.I,
        )
    ]
    # 任务卡点名单响时，即使只改 Logic/Config 相关兄弟也要跑 DuoXiang
    if not sensitive and not DUO_XIANG_SIGNAL.search(task_text or ""):
        return []
    if not sensitive and DUO_XIANG_SIGNAL.search(task_text or ""):
        # 仅 DuoXiang 路径：仍收集 siblings
        sensitive = list(touched)

    sib = _siblings(touched, repo_root) if force_siblings else {}

    # define
    for rel in touched:
        if re.search(r"(common_game_define|game_define)\.h$", rel, re.I):
            check_define(_read(_resolve(repo_root, rel)), rel, errs)
    if "define_h" in sib and not any(
        re.search(r"common_game_define\.h$", p, re.I) for p in touched
    ):
        # only if fan/init touched — still check define for HuTypeEx when fan weld
        if any(re.search(r"fan_type|init\.cpp|algorithm", p, re.I) for p in sensitive):
            check_define(
                _read(sib["define_h"]),
                str(sib["define_h"].relative_to(repo_root)).replace("\\", "/"),
                errs,
            )

    # fan headers (touched + sibling common)
    fan_paths: List[tuple[str, str]] = []
    for rel in touched:
        if re.search(r"fan_type\.h$", rel, re.I):
            fan_paths.append((rel, _read(_resolve(repo_root, rel))))
    if "common_fan_h" in sib:
        rel = str(sib["common_fan_h"].relative_to(repo_root)).replace("\\", "/")
        if not any(r == rel for r, _ in fan_paths):
            fan_paths.append((rel, _read(sib["common_fan_h"])))
    for rel, text in fan_paths:
        check_fan_header(text, rel, errs)

    # =default in .h + empty body in .cpp
    if "common_fan_h" in sib and "common_fan_cpp" in sib:
        check_defaulted_redef(
            _read(sib["common_fan_h"]),
            _read(sib["common_fan_cpp"]),
            str(sib["common_fan_h"].relative_to(repo_root)).replace("\\", "/"),
            str(sib["common_fan_cpp"].relative_to(repo_root)).replace("\\", "/"),
            errs,
        )
    if "game_fan_h" in sib and "game_fan_cpp" in sib:
        check_defaulted_redef(
            _read(sib["game_fan_h"]),
            _read(sib["game_fan_cpp"]),
            str(sib["game_fan_h"].relative_to(repo_root)).replace("\\", "/"),
            str(sib["game_fan_cpp"].relative_to(repo_root)).replace("\\", "/"),
            errs,
        )

    # init / config wiring
    for rel in touched:
        if re.search(r"(common_game_init|common_game_server_config)\.cpp$", rel, re.I):
            check_init_cfg(_read(_resolve(repo_root, rel)), rel, errs)
    for key, label in (("init_cpp", None), ("cfg_cpp", None)):
        if key in sib:
            rel = str(sib[key].relative_to(repo_root)).replace("\\", "/")
            if rel not in touched and any(
                re.search(r"fan_type", p, re.I) for p in sensitive
            ):
                check_init_cfg(_read(sib[key]), rel, errs)

    # weld coverage when fan or init touched
    fan_h_text = ""
    fan_rel = ""
    init_text = ""
    init_rel = ""
    if "common_fan_h" in sib:
        fan_rel = str(sib["common_fan_h"].relative_to(repo_root)).replace("\\", "/")
        fan_h_text = _read(sib["common_fan_h"])
    if "init_cpp" in sib:
        init_rel = str(sib["init_cpp"].relative_to(repo_root)).replace("\\", "/")
        init_text = _read(sib["init_cpp"])
    if fan_h_text and init_text:
        check_weld_coverage(
            fan_h_text, init_text, errs, fan_rel=fan_rel, init_rel=init_rel
        )

    # dual combo path / dual mapper / orphan server mapper
    algo_text = _read(sib["algo_cpp"]) if "algo_cpp" in sib else ""
    algo_h_text = _read(sib["algo_h"]) if "algo_h" in sib else ""
    fan_cpp_text = _read(sib["common_fan_cpp"]) if "common_fan_cpp" in sib else ""
    game_fan_h = _read(sib["game_fan_h"]) if "game_fan_h" in sib else ""
    game_fan_cpp = _read(sib["game_fan_cpp"]) if "game_fan_cpp" in sib else ""
    if fan_h_text and algo_text:
        check_dual_combo_path(fan_h_text, algo_text, errs)
    # common 层 Get* 与 algorithm 双份
    if fan_h_text or fan_cpp_text:
        check_dual_combo_mapper(
            fan_h_text, fan_cpp_text, algo_h_text, algo_text, errs
        )
    # server 层 Get* 与 algorithm 双份
    if game_fan_h or game_fan_cpp:
        check_dual_combo_mapper(
            game_fan_h, game_fan_cpp, algo_h_text, algo_text, errs
        )
        algo_rel = (
            str(sib["algo_cpp"].relative_to(repo_root)).replace("\\", "/")
            if "algo_cpp" in sib
            else ""
        )
        game_rel = (
            str(sib["game_fan_h"].relative_to(repo_root)).replace("\\", "/")
            if "game_fan_h" in sib
            else "game_fan_type.h"
        )
        check_orphan_combo_mapper(
            game_fan_h,
            game_fan_cpp,
            algo_text,
            errs,
            game_rel=game_rel,
            algo_rel=algo_rel,
        )

    # Logic InitAlgorithm
    for rel in touched:
        if re.search(r"(common_game_logic|game_logic)\.cpp$", rel, re.I):
            check_logic_init_algorithm(
                _read(_resolve(repo_root, rel)), rel, errs
            )
    if "logic_cpp" in sib:
        logic_rel = str(sib["logic_cpp"].relative_to(repo_root)).replace("\\", "/")
        if not any(
            re.search(r"(common_game_logic|game_logic)\.cpp$", p, re.I)
            for p in touched
        ):
            check_logic_init_algorithm(_read(sib["logic_cpp"]), logic_rel, errs)

    # 判定质量：杠开弱判定 / 胡资格禁进 IsFanType* / 展示向叠乘旁路
    if fan_cpp_text:
        fan_cpp_rel = str(sib["common_fan_cpp"].relative_to(repo_root)).replace(
            "\\", "/"
        )
        check_weak_gang_kai(fan_cpp_text, fan_cpp_rel, errs)
        check_fan_eligibility_in_isfan(fan_cpp_text, fan_cpp_rel, errs)
    if game_fan_cpp:
        game_fan_rel = (
            str(sib["game_fan_cpp"].relative_to(repo_root)).replace("\\", "/")
            if "game_fan_cpp" in sib
            else "game_fan_type.cpp"
        )
        check_fan_eligibility_in_isfan(game_fan_cpp, game_fan_rel, errs)

    # 组合番合成跳过 / Params cast 静默失败
    init_text_full = init_text or (
        _read(sib["init_cpp"]) if "init_cpp" in sib else ""
    )
    algo_rel = (
        str(sib["algo_cpp"].relative_to(repo_root)).replace("\\", "/")
        if "algo_cpp" in sib
        else ""
    )

    # 展示向叠乘旁路形：fan_type / init / result 注释（探针可增补）
    bypass_texts: List[tuple[str, str]] = []
    if fan_h_text:
        bypass_texts.append((fan_rel or "fan_type.h", fan_h_text))
    if fan_cpp_text:
        bypass_texts.append(
            (
                str(sib["common_fan_cpp"].relative_to(repo_root)).replace("\\", "/")
                if "common_fan_cpp" in sib
                else "fan_type.cpp",
                fan_cpp_text,
            )
        )
    if init_text_full:
        bypass_texts.append((init_rel or "init.cpp", init_text_full))
    for rel in touched:
        if re.search(r"(com_result|com_settle|M-settle)\.(cpp|h|md)$", rel, re.I):
            bypass_texts.append((rel, _read(_resolve(repo_root, rel))))
    if "algo_cpp" in sib:
        parts = Path(_norm(str(sib["algo_cpp"].relative_to(repo_root)))).parts
        if "common_game" in parts:
            idx = parts.index("common_game")
            cg = repo_root.joinpath(*parts[: idx + 1])
            for name in (
                "com_game/common_game_com_result.cpp",
                "com_game/common_game_com_result.h",
            ):
                cand = cg / name
                if cand.is_file():
                    bypass_texts.append(
                        (
                            str(cand.relative_to(repo_root)).replace("\\", "/"),
                            _read(cand),
                        )
                    )
    check_fan_display_bypass(bypass_texts, errs)
    if init_text_full:
        check_fan_base_mutex_bucket(init_text_full, errs, init_rel=init_rel or "")
    if algo_text:
        check_fan_mutex_table_dead(
            algo_text, init_text_full, errs, algo_rel=algo_rel
        )
        check_combo_synthesis_skipped(
            algo_text, init_text_full, errs, algo_rel=algo_rel
        )
        check_fan_params_cast_bail(
            algo_text, algo_h_text, errs, algo_rel=algo_rel
        )
        check_makefan_hardzero(algo_text, errs, algo_rel=algo_rel)

    # Hu × Algorithm 工厂焊装 / CountFanPoint 覆盖
    hu_sib = _find_hu_siblings(touched, repo_root)
    hu_cpp_text = _read(hu_sib["hu_cpp"]) if "hu_cpp" in hu_sib else ""
    hu_h_text = _read(hu_sib["hu_h"]) if "hu_h" in hu_sib else ""
    hu_rel = (
        str(hu_sib["hu_cpp"].relative_to(repo_root)).replace("\\", "/")
        if "hu_cpp" in hu_sib
        else ""
    )
    # 也扫 touched 里直接点名的 hu 文件
    for rel in touched:
        if re.search(r"com_hu\.cpp$", rel, re.I) or re.search(
            r"com_game_com_hu\.cpp$", rel, re.I
        ):
            hu_cpp_text = hu_cpp_text or _read(_resolve(repo_root, rel))
            hu_rel = hu_rel or rel
        if re.search(r"com_hu\.h$", rel, re.I) or re.search(
            r"com_game_com_hu\.h$", rel, re.I
        ):
            hu_h_text = hu_h_text or _read(_resolve(repo_root, rel))
    if algo_text or algo_h_text:
        check_hu_new_fan_params(
            algo_h_text,
            algo_text,
            hu_cpp_text,
            hu_h_text,
            errs,
            algo_rel=algo_rel,
            hu_rel=hu_rel,
        )
    if hu_cpp_text:
        check_countfanpoint_overwrite(hu_cpp_text, errs, hu_rel=hu_rel)
        check_hu_power_in_checkhu(hu_cpp_text, errs, hu_rel=hu_rel)

    # DuoXiang：任务卡信号 → Logic/Config 必须 SetDuoXiang(false)
    logic_text = ""
    logic_rel = ""
    cfg_text = ""
    cfg_rel = ""
    if "logic_cpp" in sib:
        logic_rel = str(sib["logic_cpp"].relative_to(repo_root)).replace("\\", "/")
        logic_text = _read(sib["logic_cpp"])
    if "cfg_cpp" in sib:
        cfg_rel = str(sib["cfg_cpp"].relative_to(repo_root)).replace("\\", "/")
        cfg_text = _read(sib["cfg_cpp"])
    for rel in touched:
        if re.search(r"(common_game_logic|game_logic)\.cpp$", rel, re.I):
            logic_text = _read(_resolve(repo_root, rel))
            logic_rel = rel
        if re.search(r"(common_game_server_config|server_config)\.cpp$", rel, re.I):
            cfg_text = _read(_resolve(repo_root, rel))
            cfg_rel = rel
    check_duo_xiang_weld(
        task_text,
        logic_text,
        cfg_text,
        errs,
        logic_rel=logic_rel,
        cfg_rel=cfg_rel,
        module_dir=module_dir,
    )
    xiang_mode = _xiang_mode(_authority_xiang_blob(module_dir))
    for rel in touched:
        if re.search(r"(com_result|server_data)\.(cpp|h)$", rel, re.I):
            check_settle_axis_exception(
                _read(_resolve(repo_root, rel)), xiang_mode, rel, errs
            )
    for rel in touched:
        parts = Path(_norm(rel)).parts
        if "common_game" not in parts:
            continue
        idx = parts.index("common_game")
        cg = repo_root.joinpath(*parts[: idx + 1])
        for name in (
            "common_game_server_data.cpp",
            "com_game/common_game_com_result.cpp",
        ):
            cand = cg / name
            if cand.is_file():
                rrel = str(cand.relative_to(repo_root)).replace("\\", "/")
                check_settle_axis_exception(_read(cand), xiang_mode, rrel, errs)
        break

    # de-dupe
    seen: Set[str] = set()
    uniq: List[str] = []
    for e in errs:
        if e not in seen:
            seen.add(e)
            uniq.append(e)
    return uniq


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="gate-g6-fan-weld")
    p.add_argument("--task-card", required=True)
    p.add_argument("--touched", required=True)
    p.add_argument("--repo-root", default=".")
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)

    task_id = None
    task_text = ""
    tc = Path(args.task_card)
    if tc.is_file():
        task_text = tc.read_text(encoding="utf-8", errors="replace")
        if yaml is not None:
            try:
                data = yaml.safe_load(task_text) or {}
                task = data["tasks"][0] if "tasks" in data else data
                if isinstance(task, dict):
                    task_id = task.get("task_id") or task.get("id")
            except Exception:
                pass

    touched = _touched_list(Path(args.touched))
    repo = Path(args.repo_root)
    module_dir = _infer_module_dir(tc) if tc.is_file() else None
    errors = check(touched, repo, task_text=task_text, module_dir=module_dir)
    result = {
        "gate_id": "G6",
        "status": "FAIL" if errors else "PASS",
        "task_id": task_id,
        "errors": [{"code": "G6", "message": e} for e in errors],
        "next_action": "rewrite_task" if errors else "continue",
    }
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if errors:
        print("FAIL G6:\n- " + "\n- ".join(errors), file=sys.stderr)
        return 2
    print("OK G6")
    return 0


if __name__ == "__main__":
    sys.exit(main())

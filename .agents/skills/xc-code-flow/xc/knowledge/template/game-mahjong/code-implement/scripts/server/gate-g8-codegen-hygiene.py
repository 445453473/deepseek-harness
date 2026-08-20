# @xc.asset id: gate-g8-codegen-hygiene
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: gate-g8-codegen-hygiene
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""G8 codegen hygiene：任意新系列/脚手架生成常见债（系列无关通用规则）。

- InitConfigByGold 必须先调 InitConfigByBox
- AutoProperty / AutoPropertyBySeat 禁裸 `int`（用 int32_t/int16_t…）
- include guard 不得残留「非本路径系列」前缀（路径 game_<A> 却出现 <B>_）
- 空转发 override：.cpp 体内仅 Parent::Method(...)
- LOG-only 转发：Parent::Method + LOGD/LOGI…（无玩法差异）→ 删 override
- 注释损坏：`// ???` / 连续 `???`（UTF-8 丢失占位）→ FAIL
- 座位语境裸 `-1`（应用 INVALID_SEAT）
- 臆造框架宏/API 元数：无参 Get 加实参、`LOGE` 缺 errcode（`G8_FRAME_API_BAD_ARITY`）
- `IGameInterface::GetAlgorithm()` 直调系列方法（`SetBasicFanIds`/`NewFanFuncParams`/`Recommend*`…）（`G8_IFACE_ALGO_SERIES_CALL`）
- 空 stub 头源不同步 / 对 delete·非虚父析构写 override（`G8_HDR_CPP_DECL_MISMATCH`）
- 薄 OnRelink（仅 SendSceneOnRelink*）/ 空 Execute 链 / 注释-only 业务方法体
- 定财神 SendJoker 前未 SetOpen/SetJokers；Relink 有财神却无 MsgJoker
- 操作 Step 硬 JumpToStep(GameState)；平行流局计数；Data 平行财神/流局袋
- InitStep CreateStep 后无 AddNext；进 Action hub 裸 AddNext(action)（须 AddNexts+非空{…}，候选不必含 Play）；开局链缺 Zhuang/Chip(/Joker)；② Step 有 Judge/Execute 差异却焊框架父类（`G8_INITSTEP_ORPHAN_OVERRIDE`）；AddWallAll 双计；can_hu=true
- Start 合并定庄/骰子/发牌/SendJoker（应用独立 Step）；Result::Enter 歧义名
- Context 结算出口空体；业务方法注释-only stub
- 花色 off-by-one：`(mah/MAH_DIVIDED)+1`（`G8_SUIT_OFF_BY_ONE` / RC-TILE-SUIT）
- ③新建 `public Step` 无 `GetStateEnum`/`OnRelink`（`G8_NEW_STEP_NO_*` / RC-STEP-IDENTITY）
- `GetStateName` 写死字面量 / 名表缺 Init 空档（`G8_NEW_STEP_HARDCODE_NAME` / `G8_STEP_EX_NAME_NO_SENTINEL`）
- ③ Relink 委托 TakeFirst/Action 或先拆 Recommend 再发场景（`G8_RELINK_DELEGATE_OTHER` / `G8_RELINK_UNPACK_THEN_SCENE`）
- 局终分项 `AddWinLost` / 先 `SetWinLost` 再加分项（`G8_SETTLE_ITEM_ADDS_WINLOST` / `G8_SETTLE_CAP_THEN_ADD` / RC-SETTLE-ASSEMBLE）
- `AutoPropertyBySeat` 写 `field_.clear(seat)`（`G8_MAP_CLEAR_SEAT` / RC-DATA-RESET-OFFLINE）
- 头文件禁止 `using namespace std;`
- 触及 version/*.cpp 时校验 tool/active_games.json 含该 game_id
- 真实 game_id 落地后，非 simple 的 `*_server/version/` 禁残留脚手架 `10000.cpp`（`G8_PLACEHOLDER_VERSION_10000`）
- com_game/ 文件名禁 `*_step.{h,cpp}`（正例：`(common_game|game)_com_<kind>`；见 step-types-short §1.2）

规则系列无关；不写死玩法专名；示例仅自测。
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

AUTOPROP_BARE_INT = re.compile(
    r"\bAutoProperty(?:BySeat)?\s*\(\s*int\s*,",
    re.I,
)
USING_STD = re.compile(r"^\s*using\s+namespace\s+std\s*;", re.M)
GOLD_FN = re.compile(
    r"void\s+\w+::InitConfigByGold\s*\([^)]*\)\s*\{(.*?)^\}",
    re.S | re.M,
)
IFNDEF = re.compile(r"^\s*#\s*ifndef\s+(\w+)\s*$", re.M)
IFDEF = re.compile(r"^\s*#\s*define\s+(\w+)\s*$", re.M)

# path series token -> allowed guard fragments; others from FOREIGN are banned
SERIES_FROM_PATH = re.compile(r"(?:^|/)game_([a-z0-9]+)/", re.I)
VERSION_CPP = re.compile(r"/version/(\d+)\.cpp$", re.I)
GUARD_PREFIX = re.compile(r"^\s*#\s*(?:ifndef|define)\s+([A-Z][A-Z0-9]*)_", re.M)

# 脚手架常见拷贝源（再与 id_registry 系列名合并）；检测「路径系列 ≠ guard 前缀」
_BUILTIN_SERIES = {
    "yaojimj",
    "xzmj",
    "xlmj",
    "xzsamp",
    "dtgmj",
    "gyzjmj",
    "zynmj",
    "ytmj",
    "simple",
    "scmj",
    "gzmj",
}


def _known_series_tokens(repo: Path) -> Set[str]:
    tokens = set(_BUILTIN_SERIES)
    yp = Path(__file__).resolve().parents[1] / "series" / "id_registry.yaml"
    if yaml is not None and yp.is_file():
        try:
            data = yaml.safe_load(yp.read_text(encoding="utf-8")) or {}
            for section in ("fantype", "proto", "game_ids", "liushui", "gamestate_ex"):
                for k in (data.get(section) or {}):
                    if isinstance(k, str) and k not in ("rules", "note"):
                        tokens.add(k.lower())
        except Exception:
            pass
    for p in repo.glob("**/src/game_*"):
        if p.is_dir() and p.name.startswith("game_"):
            tokens.add(p.name[5:].lower())
    return tokens

# Class::Method(...) { Only Parent::Method(...); }
EMPTY_FWD = re.compile(
    r"(?P<ret>[\w:<>,\s\*&]+?)\s+(?P<cls>\w+)::(?P<meth>~?\w+)\s*\((?P<args>[^)]*)\)\s*"
    r"(?:const\s*)?\{\s*"
    r"(?:(?://[^\n]*\n)|(?:/\*.*?\*/)|\s)*"
    r"(?:return\s+)?"
    r"(?P<parent>\w+)::(?P=meth)\s*\([^;]*\)\s*;\s*"
    r"\}",
    re.S,
)
# Class::Method { ret=Parent::Method(...); LOG*; return ret; }（或无 ret 变量）
# 注意：勿用 ^} 扫跨函数体——同文件 `() {}` 析构会吞掉后续 Init
LOG_ONLY_FWD = re.compile(
    r"(?P<ret>(?:bool|void|int\w*|uint\w*|int16_t|int32_t|int64_t|size_t))\s+"
    r"(?P<cls>\w+)::(?P<meth>\w+)\s*\((?P<args>[^)]*)\)\s*"
    r"(?:const\s*)?\{\s*"
    r"(?:(?://[^\n]*\n)|(?:/\*.*?\*/)|\s)*"
    r"(?:(?:bool|auto|int\w*|uint\w*|size_t)\s+(?P<retv>\w+)\s*=\s*)?"
    r"(?:return\s+)?"
    r"(?P<parent>\w+)::(?P=meth)\s*\([^;]*\)\s*;\s*"
    r"(?P<tail>(?:(?://[^\n]*\n)|(?:/\*.*?\*/)|\s|"
    r"(?:LOG[DIWE]\s*\([\s\S]*?\)\s*;)|"
    r"(?:return\s+\w+\s*;))+)"
    r"\s*\}",
    re.S,
)
LOG_CALL = re.compile(r"\bLOG[DIWE]\s*\(")
# 注释里连续 ??? = UTF-8 中文丢失（game_simple 脚手架常见）
CORRUPT_LINE_COMMENT = re.compile(r"//[^\n]*\?{3,}")
CORRUPT_BLOCK_COMMENT = re.compile(r"/\*[\s\S]*?\?{3,}[\s\S]*?\*/")
# 座位语境裸 -1（排除 SetFanMult 等番倍数语义）
SEAT_MAGIC_NEG1 = re.compile(
    r"(?:"
    r"\b\w*[Ss]eat\w*\s*=\s*-1\b|"
    r"\bGet\w*Seat\s*\([^;)]*\)\s*(?:!=|==)\s*-1\b|"
    r"\bSet\w*Seat\s*\(\s*-1\s*\)"
    r")"
)
# OnRelink 仅调 SendSceneOnRelink*（应直接用父类）
THIN_ON_RELINK = re.compile(
    r"bool\s+(?P<cls>\w+)::OnRelink\s*\(\s*int16_t\s+\w+\s*\)\s*\{\s*"
    r"(?:(?://[^\n]*\n)|(?:/\*.*?\*/)|\s)*"
    r"return\s+GetContext\s*\(\s*\)\s*->\s*SendSceneOnRelink\w*\s*\(\s*\w+\s*\)\s*;\s*"
    r"\}",
    re.S,
)
# Execute 仅 Step::Execute + Parent::Execute（无玩法差异）
EMPTY_EXECUTE_CHAIN = re.compile(
    r"void\s+(?P<cls>\w+)::Execute\s*\(\s*\)\s*\{\s*"
    r"(?:(?://[^\n]*\n)|(?:/\*.*?\*/)|\s)*"
    r"Step::Execute\s*\(\s*\)\s*;\s*"
    r"(?:(?://[^\n]*\n)|(?:/\*.*?\*/)|\s)*"
    r"(?P<parent>\w+)::Execute\s*\(\s*\)\s*;\s*"
    r"(?:(?://[^\n]*\n)|(?:/\*.*?\*/)|\s)*"
    r"\}",
    re.S,
)
# 业务方法体只有注释 / (void)x（禁空实现交差）
EMPTY_STUB_BODY = re.compile(
    r"(?:void|bool|int32_t|int16_t|int)\s+(?P<cls>\w+)::"
    r"(?P<meth>(?:Calc|Collect|Clamp|Accumulate|Do|Check|Send|Select|Write|Add|Build|Fill)\w*)"
    r"\s*\((?P<args>[^)]*)\)\s*(?:const\s*)?\{\s*"
    r"(?:(?://[^\n]*\n)|(?:/\*[^*]*\*+(?:[^/*][^*]*\*+)*/)|(?:\(void\)\s*\w+\s*;)|\s)*"
    r"\}",
    re.S,
)
# Context 结算/扩展出口：仅 LOGD/LOGI 也算空体（虚桥不得 LOG-only 交差）
LOG_ONLY_SEND_STUB = re.compile(
    r"(?:void|bool)\s+(?P<cls>\w+)::"
    r"(?P<meth>SendSettle\w*|Send\w*Ex)\s*\((?P<args>[^)]*)\)\s*\{\s*"
    r"(?:(?://[^\n]*\n)|(?:/\*[^*]*\*+(?:[^/*][^*]*\*+)*/)|(?:\s)|"
    r"(?:LOG[DIWE]\s*\([\s\S]*?\)\s*;))*"
    r"\s*\}",
    re.S,
)
# 薄 RelinkJoker：无 MsgRelink / 无 FillMsg* 袋，仅 SendJoker(+Score)
THIN_RELINK_JOKER = re.compile(
    r"bool\s+(?P<cls>\w+)::SendSceneOnRelinkJoker\s*\(\s*int16_t\s+\w+\s*\)\s*\{"
    r"(?P<body>.*?)^\}",
    re.S | re.M,
)
# Start 定财神：调用 SendJoker 前须写 Open/Jokers
SEND_JOKER_CALL = re.compile(
    r"(?:void|bool)\s+(?P<cls>\w+)::(?P<meth>\w*Joker\w*)\s*\([^)]*\)\s*\{(?P<body>.*?)^\}",
    re.S | re.M,
)
JOKER_DATA_WRITE = re.compile(
    r"\b(?:SetJokers|SetJokersEx|SetOpen|SetOpenType|AddJoker)\s*\(",
    re.I,
)
SEND_JOKER_API = re.compile(r"\bSendJoker\s*\(")

# 操作 Step 内用 GameState 枚举硬跳（拓扑应在 InitStep）
OP_STEP_HARD_JUMP = re.compile(
    r"\bJumpToStep\s*\(\s*(?:static_cast\s*<[^>]*>\s*\(\s*)?"
    r"(?:GameState(?:Ex)?\s*::\s*)?k(?:Game)?State\w+",
    re.I,
)
OP_STEP_CPP = re.compile(
    r"(?:^|/)(?:common_game_|game_)com_"
    r"(?:take|play|chow|pung|kong|action|wait|hu|start)\.cpp$",
    re.I,
)
# 平行流局计数（应用 IsDrawn / CountWalls+DrawnCnt）
PARALLEL_DRAWN_USE = re.compile(
    r"\b(?:Set|Get)(?:LiuJu\w*|RemainTake\w*|CanTakeCnt)\s*\(|"
    r"\b(?:liu_ju_qi|remain_take_cnt|can_take_cnt)\b",
    re.I,
)
# Data 平行袋：替代 BaseData Jokers/Open 或 IsDrawn
PARALLEL_JOKER_PROP = re.compile(
    r"AutoProperty(?:BySeat)?\s*\([^;\n]*\b(?:joker_mah|JokerMah|"
    r"hold_joker_cnt|HoldJokerCnt)\b",
    re.I,
)
PARALLEL_DRAWN_PROP = re.compile(
    r"AutoProperty(?:BySeat)?\s*\([^;\n]*\b(?:liu_ju_\w*|LiuJu\w*|"
    r"remain_take\w*|can_take_cnt)\b",
    re.I,
)
BASEDATA_OK_NOTE = re.compile(r"BaseData\s*不足|父类不足|BaseData\s*无|框架无此", re.I)
# InitStep：CreateStep 后必须 AddNext/AddNexts
CREATE_STEP = re.compile(r"\bCreateStep\s*<")
ADD_NEXT = re.compile(r"\bAddNexts?\s*\(")
INITSTEP_FN = re.compile(r"\b(?:void\s+)?\w*::InitStep\s*\(|\bvoid\s+InitStep\s*\(")
SCAFFOLD_NO_WIRE = re.compile(r"连边[^\n]{0,24}不重连|脚手架已有[^\n]{0,16}不重连")
# Action hub：CreateStep<*Action*> 后禁裸 AddNext(action)（须 AddNexts+非空{…}；候选不必含 Play）
CREATE_ACTION_VAR = re.compile(
    r"(?:auto\s*\*?\s*)?(\w+)\s*=\s*CreateStep\s*<\s*\w*Action\w*\s*>",
    re.I,
)
BARE_ADDNEXT_TO = re.compile(r"->\s*AddNext\s*\(\s*(\w+)\s*\)")
ACTION_VAR_NAME = re.compile(r"^action(?:_step)?$", re.I)
# 组墙：多花色 COUNT 相加进一次 AddWallAll
ADDWALL_SUM = re.compile(
    r"\bAddWallAll\s*\(\s*DEF_\w+_COUNT\s*\+\s*DEF_\w+_COUNT\s*\)"
)
# 自摸/判胡占位
CAN_HU_ALWAYS_TRUE = re.compile(r"\b(?:bool\s+)?can_hu\s*=\s*true\s*;")
# IGameInterface::GetAlgorithm() 返回 Algorithm*；系列面不在基类
IFACE_ALGO_SERIES_CALL = re.compile(
    r"(?:game_interface|GetGameInterface\s*\(\s*\))\s*->\s*"
    r"GetAlgorithm\s*\(\s*\)\s*->\s*"
    r"(SetBasicFanIds|SetAddonFanIds|SortFansByMult|NewFanFuncParams|"
    r"CalcFanPoint|RecommendChangeMahs\w*|RecommendSuit)\b"
)


def _norm(p: str) -> str:
    # 禁 lstrip("./")：会误剥 ".xflow" → "xflow"
    n = p.replace("\\", "/").lstrip("\ufeff")
    while n.startswith("./"):
        n = n[2:]
    return n


def _read(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _resolve(repo: Path, rel: str) -> Path:
    fp = Path(rel)
    return fp if fp.is_absolute() else repo / rel


def _touched_list(path: Path) -> List[str]:
    raw = path.read_text(encoding="utf-8-sig", errors="replace")
    out: List[str] = []
    for ln in raw.splitlines():
        s = _norm(ln.strip().lstrip("\ufeff"))
        if s and not s.startswith("#"):
            out.append(s)
    return out


def check_gold_calls_box(text: str, rel: str, errs: List[str]) -> None:
    for m in GOLD_FN.finditer(text):
        body = m.group(1)
        if "InitConfigByBox" not in body:
            errs.append(
                "G8_GOLD_NO_BOX: %s InitConfigByGold must call InitConfigByBox "
                "then override diffs (data-config-short / common-mistakes)"
                % rel
            )


def check_autoprop_int(text: str, rel: str, errs: List[str]) -> None:
    if AUTOPROP_BARE_INT.search(text):
        errs.append(
            "G8_AUTOPROP_BARE_INT: %s uses AutoProperty(int,…) / "
            "AutoPropertyBySeat(int,…); prefer int32_t/int16_t "
            "(data-config-short)"
            % rel
        )


def check_using_std(text: str, rel: str, errs: List[str]) -> None:
    if rel.endswith(".h") and USING_STD.search(text):
        errs.append(
            "G8_USING_NAMESPACE_STD: %s has `using namespace std;` in header "
            "(forbid; qualify std::)"
            % rel
        )


def check_include_guard(
    text: str, rel: str, errs: List[str], known: Optional[Set[str]] = None
) -> None:
    m = SERIES_FROM_PATH.search(rel)
    if not m:
        return
    series = m.group(1).lower()
    known = known or _BUILTIN_SERIES
    for gm in GUARD_PREFIX.finditer(text):
        foreign = gm.group(1).lower()
        if foreign == series:
            continue
        # 游戏级 guard（如 HMJ_）不在系列名表内 → 放行；仅拦「已知其它系列」前缀
        if foreign not in known:
            continue
        errs.append(
            "G8_FOREIGN_INCLUDE_GUARD: %s guard prefix %s_ is another known "
            "series (path is game_%s); rename to this series/game-local guard"
            % (rel, gm.group(1), series)
        )


def check_corrupt_comments(text: str, rel: str, errs: List[str]) -> None:
    if not (rel.endswith(".cpp") or rel.endswith(".h")):
        return
    if CORRUPT_LINE_COMMENT.search(text) or CORRUPT_BLOCK_COMMENT.search(text):
        errs.append(
            "G8_CORRUPT_COMMENT: %s has comment with '???' placeholders "
            "(UTF-8 Chinese lost; rewrite comments; do not copy game_simple "
            "garbled scaffold; common-mistakes)"
            % rel
        )


def check_seat_magic_neg1(text: str, rel: str, errs: List[str]) -> None:
    if not (rel.endswith(".cpp") or rel.endswith(".h")):
        return
    for m in SEAT_MAGIC_NEG1.finditer(text):
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.start())
        if line_end < 0:
            line_end = len(text)
        line = text[line_start:line_end].strip()
        if line.startswith("//") or line.startswith("/*") or line.startswith("*"):
            continue
        errs.append(
            "G8_SEAT_MAGIC_NEG1: %s uses bare -1 for seat (%s); use "
            "INVALID_SEAT (symbol-index-short / api-signatures-short §6)"
            % (rel, m.group(0)[:60])
        )
        break  # 每文件一条即可


# 同类问题探针（api-signatures-short §6）：臆造框架宏/API 元数。
# 1) 已知无参 AutoProperty Get 被加实参；2) LOGE 必须 (msg, errcode)，禁单参（LOGI/D/W 才是单参）。
ZERO_ARG_GETTER_WITH_ARG = re.compile(
    r"\b(?P<meth>GetPreSeat|GetJustPlaySeat|GetHostChairId)\s*\(\s*[^)\s]"
)
LOGE_CALL = re.compile(r"\bLOGE\s*\(")


def _top_level_comma_count(text: str, open_paren_end: int) -> int:
    """从宏/函数 '(' 之后起，数到匹配 ')' 为止、深度=1 的逗号个数。"""
    i = open_paren_end
    depth = 1
    top_commas = 0
    n = len(text)
    while i < n and depth:
        c = text[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif c == "," and depth == 1:
            top_commas += 1
        elif c == '"':
            i += 1
            while i < n and text[i] != '"':
                if text[i] == "\\":
                    i += 1
                i += 1
        elif c == "'" and i + 2 < n:
            # 简单跳过字符字面量
            pass
        i += 1
    return top_commas


EMPTY_DERIVED_CLASS = re.compile(
    r"\bclass\s+(?P<cls>\w+)\s*:\s*public\s+(?P<base>\w+)\s*\{\s*\}\s*;",
)
OUT_OF_LINE_MEM = re.compile(
    r"\b(?P<cls>\w+)::(?P<mem>~?\w+)\s*\(",
)
OVERRIDE_DTOR = re.compile(
    r"~(?P<cls>\w+)\s*\([^)]*\)\s*override\b",
)
DELETED_DTOR = re.compile(
    r"~(?P<cls>\w+)\s*\([^)]*\)\s*=\s*delete\b",
)


def check_hdr_cpp_decl_mismatch(
    h_text: str, cpp_text: str, rel_h: str, errs: List[str]
) -> None:
    """同类：头源不同步；对 =delete 父析构写 override。"""
    if not (rel_h.endswith(".h") or rel_h.endswith(".hpp")):
        return
    # 空派生 class Foo : public Bar {}; 却在同 stem .cpp 定义 Foo::...
    empty = {m.group("cls"): m.group("base") for m in EMPTY_DERIVED_CLASS.finditer(h_text)}
    if empty and cpp_text:
        for m in OUT_OF_LINE_MEM.finditer(cpp_text):
            cls = m.group("cls")
            if cls in empty:
                mem = m.group("mem")
                errs.append(
                    "G8_HDR_CPP_DECL_MISMATCH: %s is empty stub "
                    "`class %s : public %s {}` but .cpp defines %s::%s — "
                    "declare in .h or delete out-of-line def "
                    "(inherit-priority-short §2 / fantype-short)"
                    % (rel_h, cls, empty[cls], cls, mem)
                )
                return
    # 子类 ~X() override，同文件/同 stem 可见基类 ~Base() = delete
    for m in OVERRIDE_DTOR.finditer(h_text):
        child = m.group("cls")
        bm = re.search(
            r"\bclass\s+%s\s*:\s*public\s+(?P<base>\w+)" % re.escape(child),
            h_text,
        )
        if not bm:
            continue
        base = bm.group("base")
        # 常见纯静态 FanType：父析构 delete
        if base.endswith("FanType") or DELETED_DTOR.search(h_text):
            # 若 include 的 common fan_type 在同批检查时由调用方拼进 combined；
            # 这里对 *FanType 子类写 override dtor 直接拦（父类约定 = delete）
            if base.endswith("FanType"):
                errs.append(
                    "G8_HDR_CPP_DECL_MISMATCH: %s ~%s() override but "
                    "parent %s is static-util (ctor/dtor = delete) — "
                    "use empty stub `class %s : public %s {}` "
                    "(fantype-short / inherit-priority-short §2)"
                    % (rel_h, child, base, child, base)
                )
                return


def check_iface_algo_series_call(text: str, rel: str, errs: List[str]) -> None:
    """IGameInterface::GetAlgorithm() 是 Algorithm*，系列方法须 downcast / DEFINE accessor。"""
    if not (rel.endswith(".cpp") or rel.endswith(".h")):
        return
    for m in IFACE_ALGO_SERIES_CALL.finditer(text):
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.start())
        if line_end < 0:
            line_end = len(text)
        line = text[line_start:line_end].strip()
        if line.startswith("//") or line.startswith("/*") or line.startswith("*"):
            continue
        errs.append(
            "G8_IFACE_ALGO_SERIES_CALL: %s calls GetAlgorithm()->%s — "
            "IGameInterface::GetAlgorithm() returns Algorithm*; "
            "downcast CommonGameAlgorithm* (or use Step DEFINE_*_ACCESSORS) "
            "before SetBasic/Addon/Sort/NewFanFuncParams/CalcFanPoint/Recommend* "
            "(algorithm-short §9)"
            % (rel, m.group(1))
        )
        return


def check_frame_api_bad_arity(text: str, rel: str, errs: List[str]) -> None:
    if not (rel.endswith(".cpp") or rel.endswith(".h")):
        return
    for m in ZERO_ARG_GETTER_WITH_ARG.finditer(text):
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.start())
        if line_end < 0:
            line_end = len(text)
        line = text[line_start:line_end].strip()
        if line.startswith("//") or line.startswith("/*") or line.startswith("*"):
            continue
        errs.append(
            "G8_FRAME_API_BAD_ARITY: %s calls %s(...) with args — "
            "do not invent framework overloads; AutoProperty getters are "
            "0-arg state APIs. Check declared arity "
            "(api-signatures-short §6)"
            % (rel, m.group("meth"))
        )
        return
    for m in LOGE_CALL.finditer(text):
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.start())
        if line_end < 0:
            line_end = len(text)
        line = text[line_start:line_end].strip()
        if line.startswith("//") or line.startswith("/*") or line.startswith("*"):
            continue
        if _top_level_comma_count(text, m.end()) < 1:
            errs.append(
                "G8_FRAME_API_BAD_ARITY: %s LOGE(...) missing errcode — "
                "LOGE(msg, errcode) requires 2 args (LOGI/LOGD/LOGW are "
                "1-arg); do not invent single-arg LOGE "
                "(api-signatures-short §6 / common/Log.h)"
                % rel
            )
            return


def check_empty_forward(text: str, rel: str, errs: List[str]) -> None:
    if not rel.endswith(".cpp"):
        return
    for m in EMPTY_FWD.finditer(text):
        cls, meth, parent = m.group("cls"), m.group("meth"), m.group("parent")
        if parent == cls:
            continue
        errs.append(
            "G8_EMPTY_FORWARD_OVERRIDE: %s %s::%s only forwards to %s::%s; "
            "delete override (common-mistakes / inherit-priority)"
            % (rel, cls, meth, parent, meth)
        )
    # LOG-only 转发（EMPTY_FWD 漏检：夹了 LOGD）
    for m in LOG_ONLY_FWD.finditer(text):
        cls, meth, parent = m.group("cls"), m.group("meth"), m.group("parent")
        if parent == cls:
            continue
        if not LOG_CALL.search(m.group("tail")):
            continue
        if any(
            ("G8_EMPTY_FORWARD_OVERRIDE" in e and ("%s::%s" % (cls, meth)) in e)
            for e in errs
        ):
            continue
        errs.append(
            "G8_LOG_ONLY_FORWARD_OVERRIDE: %s %s::%s only calls %s::%s + LOG*; "
            "delete override (logs ≠ gameplay diff; step-types-short §3)"
            % (rel, cls, meth, parent, meth)
        )
    for m in THIN_ON_RELINK.finditer(text):
        # 阶段专属 Relink（SendSceneOnRelinkDingQue/HuanZhang 等 ③新建扩展阶段身份）由
        # step-types-short §3 强制保留，不是薄 override；仅「同父类 Relink 路径」
        # （TakeFirst/Action/SubHu/PlayEnd）的冗余薄 override 才删（G8_THIN_ON_RELINK）。
        call = m.group(0)
        if any(
            name in call
            for name in (
                "SendSceneOnRelinkTakeFirst",
                "SendSceneOnRelinkAction",
                "SendSceneOnRelinkSubHu",
                "SendSceneOnRelinkPlayEnd",
            )
        ):
            errs.append(
                "G8_THIN_ON_RELINK: %s %s::OnRelink only calls "
                "GetContext()->SendSceneOnRelink*; delete override and use parent "
                "(step-types-short §3)" % (rel, m.group("cls"))
            )
    for m in EMPTY_EXECUTE_CHAIN.finditer(text):
        errs.append(
            "G8_EMPTY_EXECUTE_CHAIN: %s %s::Execute only Step::Execute + "
            "%s::Execute; mark ①无override / delete class file "
            "(step-types-short §3)" % (rel, m.group("cls"), m.group("parent"))
        )
    # 空 stub：Step com_game；Context 的 Send*/Fill* 空体也不放过（禁虚桥空交差）
    nrel = rel.replace("\\", "/")
    scan_stub = (
        "/com_game/" in nrel
        or re.search(r"_com_\w+\.cpp$", nrel, re.I)
        or re.search(r"context\.cpp$", nrel, re.I)
    )
    if scan_stub:
        for m in EMPTY_STUB_BODY.finditer(text):
            meth = m.group("meth")
            if meth == "SendGameConfig":
                continue
            # Context 只严扫 Send*/Fill*；Step 扫 Calc/Check/…
            if re.search(r"context\.cpp$", nrel, re.I) and not re.match(
                r"(?:Send|Fill)", meth
            ):
                continue
            errs.append(
                "G8_EMPTY_STUB_BODY: %s %s::%s body has no statements "
                "(comments-only stub forbidden; implement or =0; "
                "context-short / common-mistakes)"
                % (rel, m.group("cls"), meth)
            )
        if re.search(r"context\.cpp$", nrel, re.I):
            for m in LOG_ONLY_SEND_STUB.finditer(text):
                errs.append(
                    "G8_EMPTY_STUB_BODY: %s %s::%s is LOG-only / no Fill+Send "
                    "(virtual bridge must implement or =0; context-short §7)"
                    % (rel, m.group("cls"), m.group("meth"))
                )


def check_joker_send_order(text: str, rel: str, errs: List[str]) -> None:
    """定财神：SendJoker 前必须写 Open/Jokers（BaseContext::SendJoker 读这些）。"""
    if not rel.endswith(".cpp"):
        return
    if "Joker" not in text and "joker" not in text:
        return
    for m in SEND_JOKER_CALL.finditer(text):
        body = m.group("body")
        if not SEND_JOKER_API.search(body):
            continue
        if JOKER_DATA_WRITE.search(body):
            continue
        # 允许调用 CalcJoker* 且其内写 Data——若同函数无 SetJokers/Open 仍 FAIL
        errs.append(
            "G8_JOKER_SEND_BEFORE_DATA: %s %s::%s calls SendJoker without "
            "SetOpen/SetJokers(/Ex) in the same function; write framework "
            "joker Data first (context-short §7 / BaseContext::SendJoker)"
            % (rel, m.group("cls"), m.group("meth"))
        )


def check_relink_joker_nest(text: str, rel: str, errs: List[str]) -> None:
    """有财神路径时 Relink Action/SubHu 须嵌 MsgJoker（不能只靠中态标量或薄 RelinkJoker）。"""
    if not re.search(r"context\.(cpp|h)$", rel, re.I):
        return
    if not re.search(r"SendSceneOnRelinkAction|FillMsgGameState", text):
        return
    has_joker_path = bool(
        re.search(
            r"joker_mah|JokerMah|GetJokers|SetJokers|GetOpen\s*\(|SetOpen\s*\(",
            text,
        )
    )
    if not has_joker_path:
        return
    # 必须在 Action/SubHu Relink 组包路径出现 MsgJoker 嵌套（文件里另有 RelinkJoker 不够）
    action_ok = bool(
        re.search(
            r"SendSceneOnRelinkAction\s*\([\s\S]{0,2500}?"
            r"(?:MsgJoker|FillMsgJoker|mutable_joker\b)",
            text,
        )
    )
    subhu_ok = bool(
        re.search(
            r"SendSceneOnRelinkSubHu\s*\([\s\S]{0,2500}?"
            r"(?:MsgJoker|FillMsgJoker|mutable_joker\b)",
            text,
        )
    ) or not re.search(r"SendSceneOnRelinkSubHu\s*\(", text)
    if not action_ok or not subhu_ok:
        errs.append(
            "G8_RELINK_NO_MSG_JOKER: %s joker/Open path but Relink Action/SubHu "
            "does not nest MsgJoker/FillMsgJoker/mutable_joker "
            "(joker_mah scalar or thin SendSceneOnRelinkJoker insufficient; "
            "proto-short Relink / context-short §7)" % rel
        )
    for m in THIN_RELINK_JOKER.finditer(text):
        body = m.group("body")
        if re.search(r"MsgRelink|FillMsg\w+|mutable_\w+", body) and re.search(
            r"MsgJoker|FillMsgJoker|mutable_joker", body
        ):
            continue
        if re.search(r"\bSendJoker\s*\(", body) and not re.search(
            r"MsgJoker|FillMsgJoker|mutable_joker", body
        ):
            errs.append(
                "G8_THIN_RELINK_JOKER: %s %s::SendSceneOnRelinkJoker only "
                "SendJoker(+score) without Relink bag / MsgJoker nest — "
                "align with other Relink* or fold into Action Relink "
                "(context-short §7)" % (rel, m.group("cls"))
            )


def check_op_step_migration(text: str, rel: str, errs: List[str]) -> None:
    """操作 Step：禁 GameState 硬跳；禁平行流局计数。"""
    nrel = _norm(rel)
    if not nrel.endswith(".cpp"):
        return
    if OP_STEP_CPP.search(nrel) or (
        "/com_game/" in nrel and re.search(r"com_(?:take|play)\.cpp$", nrel, re.I)
    ):
        for m in OP_STEP_HARD_JUMP.finditer(text):
            # 允许注释纠偏句
            line_start = text.rfind("\n", 0, m.start()) + 1
            line = text[line_start : text.find("\n", m.start())].strip()
            if line.startswith("//") or line.startswith("/*"):
                continue
            errs.append(
                "G8_OP_STEP_HARD_JUMP: %s uses %s; op Steps must "
                "ChangeNextStep/OnEndResult — ring topology belongs to InitStep "
                "(step-types-short §3.2)"
                % (rel, m.group(0)[:60].replace("\n", " "))
            )
        if PARALLEL_DRAWN_USE.search(text):
            errs.append(
                "G8_PARALLEL_DRAWN_COUNTER: %s uses parallel drawn/take counter; "
                "use TakeStep::IsDrawn / CountWalls+GetDrawnCnt "
                "(step-types-short §3.3)" % rel
            )


# 花色 off-by-one：mah/MAH_DIVIDED 已是 1/2/3，禁再 +1（RC-TILE-SUIT）
SUIT_OFF_BY_ONE = re.compile(
    r"(?:MAH_DIVIDED\s*\)\s*\+\s*1|/?\s*MAH_DIVIDED\s*\+\s*1|"
    r"mah\s*/\s*MAH_DIVIDED\s*\)?\s*\+\s*1)",
    re.I,
)


def check_suit_off_by_one(text: str, rel: str, errs: List[str]) -> None:
    """RC-TILE-SUIT / HC-G6：禁 (mah/MAH_DIVIDED)+1 平行换算（不绑玩法字段名）。"""
    if not SUIT_OFF_BY_ONE.search(text):
        return
    errs.append(
        "G8_SUIT_OFF_BY_ONE: %s uses (mah/MAH_DIVIDED)+1; framework suit IDs "
        "already start at 1 (kMSWan..). Compare GetSuit(mah) or "
        "mah/MAH_DIVIDED directly to stored/protocol suit — "
        "RC-TILE-SUIT / tile-encode-short §3 / HC-G6" % rel
    )


# ③新建阶段：public Step（非 PlayStep/HuStep…）须自带 GetStateEnum / OnRelink
BARE_STEP_CLASS = re.compile(
    r"class\s+(\w+)\s*:\s*public\s+Step\b(?!\w)",
)
COM_GAME_HDR = re.compile(r"/com_game/.+\.h$", re.I)


def check_new_step_identity(text: str, rel: str, errs: List[str]) -> None:
    """RC-STEP-IDENTITY：com_game 里 public Step 须声明 GetStateEnum + OnRelink。"""
    if not COM_GAME_HDR.search(_norm(rel)):
        return
    names = BARE_STEP_CLASS.findall(text)
    if not names:
        return
    if not re.search(r"\bGetStateEnum\b", text):
        errs.append(
            "G8_NEW_STEP_NO_STATE: %s class %s : public Step missing GetStateEnum; "
            "add unique GameStateEx in *_define.h and override GetStateEnum/"
            "GetStateName — RC-STEP-IDENTITY / step-types-short §1.3"
            % (rel, ",".join(names[:3]))
        )
    if not re.search(r"\bOnRelink\b", text):
        errs.append(
            "G8_NEW_STEP_NO_RELINK: %s class %s : public Step missing OnRelink; "
            "override OnRelink → Context SendSceneOnRelink* — "
            "RC-STEP-IDENTITY / step-types-short §1.3" % (rel, ",".join(names[:3]))
        )


GET_STATE_NAME_HARDCODE = re.compile(
    r"\bGetStateName\s*\([^)]*\)(?:\s*override)?\s*\{[^}]*?\breturn\s+\"[^\"]+\"\s*;",
    re.S,
)
STEP_EX_NAMES_FIRST = re.compile(
    r"kStepExNameStrings\s*\[\s*\]\s*=\s*\{\s*(\"[^\"]*\")",
    re.S,
)
COM_GAME_SRC = re.compile(r"/com_game/.+\.(h|cpp)$", re.I)


def check_new_step_hardcode_name(text: str, rel: str, errs: List[str]) -> None:
    """RC-STEP-IDENTITY：GetStateName 须走名表，禁 return \"Foo\"。"""
    if not COM_GAME_SRC.search(_norm(rel)):
        return
    if GET_STATE_NAME_HARDCODE.search(text):
        errs.append(
            "G8_NEW_STEP_HARDCODE_NAME: %s GetStateName returns a string literal; "
            "use GetExtendedGameStateString(GetStateEnum()) "
            "(framework states: GetGameStateString) — "
            "RC-STEP-IDENTITY / step-types-short §1.3" % rel
        )


def check_step_ex_name_sentinel(text: str, rel: str, errs: List[str]) -> None:
    """RC-STEP-IDENTITY：kStepExNameStrings[0] 必须是 Init 哨兵空串。"""
    if not re.search(r"define\.h$", rel, re.I):
        return
    m = STEP_EX_NAMES_FIRST.search(text)
    if not m:
        return
    if m.group(1) != '""':
        errs.append(
            "G8_STEP_EX_NAME_NO_SENTINEL: %s kStepExNameStrings[0] is %s; "
            "Init sentinel must be \"\" so [1..] maps Init+1 stages — "
            "RC-STEP-IDENTITY / step-types-short §1.3.1" % (rel, m.group(1))
        )


RELINK_OWN_TAKEFIRST = re.compile(
    r"(take_first|takefirst|banker_take|com_take)(/|\.|_)", re.I
)
RELINK_OWN_ACTION = re.compile(
    r"com_(action|kong|play|pung|chow|wait|hu|discard)", re.I
)
SEND_SCENE_TAKEFIRST = re.compile(r"\bSendSceneOnRelinkTakeFirst\b")
SEND_SCENE_ACTION = re.compile(r"\bSendSceneOnRelinkAction\b")
SEND_RECOMMEND = re.compile(r"\bSend\w*Recommend\b")
SEND_SCENE_ANY = re.compile(r"\bSendSceneOnRelink\w+\b")


def _onrelink_bodies(text: str) -> List[str]:
    bodies: List[str] = []
    for m in re.finditer(r"\bOnRelink\s*\([^)]*\)[^{]*\{", text):
        start = m.end() - 1
        depth = 0
        for i in range(start, len(text)):
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    bodies.append(text[start : i + 1])
                    break
    return bodies


def check_relink_scene_identity(text: str, rel: str, errs: List[str]) -> None:
    """RC-STEP-IDENTITY：③ OnRelink 禁委托他阶段场景 / 禁拆 Recommend 再发 Relink。"""
    if not COM_GAME_SRC.search(_norm(rel)):
        return
    if not rel.lower().endswith(".cpp"):
        return
    for body in _onrelink_bodies(text):
        if SEND_SCENE_TAKEFIRST.search(body) and not RELINK_OWN_TAKEFIRST.search(
            _norm(rel)
        ):
            errs.append(
                "G8_RELINK_DELEGATE_OTHER: %s OnRelink calls "
                "SendSceneOnRelinkTakeFirst; a new-stage Step must use its own "
                "SendSceneOnRelink* (do not reuse TakeFirst) — "
                "RC-STEP-IDENTITY / step-types-short §1.3" % rel
            )
        if SEND_SCENE_ACTION.search(body) and not RELINK_OWN_ACTION.search(_norm(rel)):
            errs.append(
                "G8_RELINK_DELEGATE_OTHER: %s OnRelink calls "
                "SendSceneOnRelinkAction; a new-stage Step must use its own "
                "SendSceneOnRelink* (do not reuse Action) — "
                "RC-STEP-IDENTITY / step-types-short §1.3" % rel
            )
        if SEND_RECOMMEND.search(body) and SEND_SCENE_ANY.search(body):
            errs.append(
                "G8_RELINK_UNPACK_THEN_SCENE: %s OnRelink sends Recommend then "
                "SendSceneOnRelink*; nest the stage bag in one SendScene — "
                "RC-STEP-IDENTITY / mid-state-short" % rel
            )


RESULT_CPP = re.compile(r"com_result\.cpp$", re.I)
CALC_METHOD = re.compile(
    r"\b(?:void|bool|int(?:32|64)_t|int)\s+\w+::(Calc\w+)\s*\([^)]*\)[^{]*\{"
)
RESULT_ENTRY = re.compile(
    r"\b(?:void|bool)\s+\w+::(OnResult|Execute)\s*\([^)]*\)[^{]*\{"
)
ASSEMBLE_CALC = {"CalcWinLost", "CalcFanPoint"}
WRITE_WINLOST = re.compile(r"\b(?:AddWinLost|SetWinLost)\b")


def _brace_body(text: str, open_brace: int) -> str:
    depth = 0
    for i in range(open_brace, len(text)):
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_brace : i + 1]
    return text[open_brace:]


def _flag_cap_then_add(body: str, rel: str, where: str, errs: List[str]) -> None:
    m = re.search(r"\bSetWinLost\b", body)
    if m and re.search(r"\bAddWinLost\b", body[m.end() :]):
        errs.append(
            "G8_SETTLE_CAP_THEN_ADD: %s %s SetWinLost then AddWinLost; "
            "assemble items first, cap the seat total once, then SetWinLost — "
            "RC-SETTLE-ASSEMBLE / fw-mah-settle §4" % (rel, where)
        )


def check_settle_assemble(text: str, rel: str, errs: List[str]) -> None:
    """RC-SETTLE-ASSEMBLE：分项 Calc* 禁写 WinLost；禁先 SetWinLost 再加分项。"""
    if not RESULT_CPP.search(_norm(rel)):
        return
    for m in CALC_METHOD.finditer(text):
        name = m.group(1)
        body = _brace_body(text, m.end() - 1)
        if name not in ASSEMBLE_CALC and WRITE_WINLOST.search(body):
            errs.append(
                "G8_SETTLE_ITEM_ADDS_WINLOST: %s %s writes AddWinLost/SetWinLost; "
                "item Calc* only fills Data; assemble+cap in CalcWinLost — "
                "RC-SETTLE-ASSEMBLE / fw-mah-settle §4" % (rel, name)
            )
        if name == "CalcWinLost":
            _flag_cap_then_add(body, rel, name, errs)
    for m in RESULT_ENTRY.finditer(text):
        body = _brace_body(text, m.end() - 1)
        if re.search(r"\bAddWinLost\b", body):
            errs.append(
                "G8_SETTLE_CAP_THEN_ADD: %s %s calls AddWinLost; "
                "item scores must be assembled before the one-shot cap — "
                "RC-SETTLE-ASSEMBLE / fw-mah-settle §4" % (rel, m.group(1))
            )
        else:
            _flag_cap_then_add(body, rel, m.group(1), errs)


# AutoPropertyBySeat → std::map；clear 无参。结构形：ident_.clear(seat)
MAP_CLEAR_SEAT = re.compile(r"\b\w+_\.clear\s*\(\s*seat\s*\)")


def check_map_clear_seat(text: str, rel: str, errs: List[str]) -> None:
    """RC-DATA-RESET-OFFLINE：禁 map/AutoPropertyBySeat 写 clear(seat)。"""
    if not re.search(r"server_data\.(h|cpp)$", rel, re.I):
        return
    for m in MAP_CLEAR_SEAT.finditer(text):
        errs.append(
            "G8_MAP_CLEAR_SEAT: %s `%s` — AutoPropertyBySeat is std::map; "
            "clear() takes 0 args. ResetOffline must not wipe mid-round rule "
            "state (use BaseData::ResetOffline; ResetRound for round fields) — "
            "RC-DATA-RESET-OFFLINE / data-config-short §2.0b" % (rel, m.group(0))
        )


def check_data_parallel_base(text: str, rel: str, errs: List[str]) -> None:
    """ServerData：禁平行财神标量/流局计数替代 BaseData。"""
    if not re.search(r"server_data\.h$", rel, re.I):
        return
    for m in PARALLEL_JOKER_PROP.finditer(text):
        window = text[max(0, m.start() - 80) : m.end() + 80]
        if BASEDATA_OK_NOTE.search(window):
            continue
        errs.append(
            "G8_DATA_PARALLEL_BASE: %s declares parallel joker field `%s`; "
            "prefer BaseData SetJokers/GetJokers/SetOpen "
            "(data-config-short §2.0)" % (rel, m.group(0)[:48])
        )
    for m in PARALLEL_DRAWN_PROP.finditer(text):
        window = text[max(0, m.start() - 80) : m.end() + 80]
        if BASEDATA_OK_NOTE.search(window):
            continue
        errs.append(
            "G8_DATA_PARALLEL_BASE: %s declares parallel drawn counter `%s`; "
            "prefer IsDrawn/CountWalls+DrawnCnt (data-config-short §2.0 / "
            "step-types-short §3.3)" % (rel, m.group(0)[:48])
        )


def check_initstep_wiring(text: str, rel: str, errs: List[str]) -> None:
    """InitStep：CreateStep 后必须 AddNext/AddNexts；禁「脚手架不重连」交差。"""
    if not re.search(r"(?:game_init|common_game_init)\.cpp$", rel, re.I):
        return
    if not INITSTEP_FN.search(text) and not CREATE_STEP.search(text):
        return
    # 仅当本文件出现 CreateStep（焊装实现）才检连边
    if not CREATE_STEP.search(text):
        return
    if SCAFFOLD_NO_WIRE.search(text) or not ADD_NEXT.search(text):
        errs.append(
            "G8_INITSTEP_NO_ADDNEXT: %s CreateStep without AddNext/AddNexts "
            "(or scaffold '不重连' comment); wire ring per design "
            "(logic-short §3.6b)" % rel
        )


def check_initstep_action_hub(text: str, rel: str, errs: List[str]) -> None:
    """进 Action hub 必须 AddNexts(action, {…}) 非空候选；裸 AddNext(action) → 空转。

    候选集以焊装图为准，闸门不要求必须含 Play（出牌后边常为 next_take/pung/…）。
    """
    if not re.search(r"(?:game_init|common_game_init)\.cpp$", rel, re.I):
        return
    if not CREATE_STEP.search(text):
        return
    action_ids = {m.group(1) for m in CREATE_ACTION_VAR.finditer(text)}
    for m in BARE_ADDNEXT_TO.finditer(text):
        dst = m.group(1)
        if dst in action_ids or ACTION_VAR_NAME.match(dst):
            errs.append(
                "G8_INITSTEP_BARE_ADDNEXT_ACTION: %s bare AddNext(%s); "
                "Action hub needs AddNexts(%s, {/* non-empty per weld graph */}) "
                "(candidates need NOT include play); else DoActionEnd "
                "next_action_step_=0 (logic-short §3.6d)" % (rel, dst, dst)
            )
            break


def check_addwall_double(text: str, rel: str, errs: List[str]) -> None:
    """组墙：禁 AddWallAll(COUNT_A + COUNT_B) 双计。"""
    if not re.search(r"(?:game_init|common_game_init)\.cpp$", rel, re.I):
        return
    if ADDWALL_SUM.search(text):
        errs.append(
            "G8_ADDWALL_DOUBLE_COUNT: %s AddWallAll(DEF_*_COUNT + DEF_*_COUNT); "
            "one suit → one AddWallAll(that COUNT) (logic-short §3.9)" % rel
        )


def check_can_hu_placeholder(text: str, rel: str, errs: List[str]) -> None:
    """Take/Hu：禁 can_hu = true 占位判胡。"""
    nrel = _norm(rel)
    if not (
        OP_STEP_CPP.search(nrel)
        or re.search(r"com_(?:take|hu)\.cpp$", nrel, re.I)
    ):
        return
    if CAN_HU_ALWAYS_TRUE.search(text):
        errs.append(
            "G8_CAN_HU_ALWAYS_TRUE: %s assigns can_hu = true; must call "
            "TestHu / framework hu check (step-types-short / common-mistakes)"
            % rel
        )


# Start 不得吞并 Zhuang/Chip/TakeFirst/Joker（SendJoker 只在翻财神 Step）
START_CPP = re.compile(r"(?:^|/)(?:common_game_|game_)com_start\.cpp$", re.I)
MEGA_START = re.compile(
    r"\b(?:SelectFirstZhuang|SendTakeFirst|SendJoker|CalcJokerByFlip|"
    r"SetChips\s*\(|SetWalls\s*\(|GoPlay\s*\()\b"
)
RESULT_CPP = re.compile(r"(?:^|/)(?:common_game_|game_)com_result\.cpp$", re.I)
RESULT_ENTER = re.compile(r"\bvoid\s+\w+Result\w*::Enter\s*\(\s*\)\s*\{")
HU_CPP = re.compile(r"(?:^|/)(?:common_game_|game_)com_hu\.cpp$", re.I)
TKONG_EARLY_PASS = re.compile(
    r"kMahStateTKong[\s\S]{0,800}?return\s+true\s*;",
    re.S,
)


def check_start_not_mega(text: str, rel: str, errs: List[str]) -> None:
    """Start 只做开局入口差异；定庄/骰子/发牌/财神各自 Step。"""
    if not START_CPP.search(_norm(rel)):
        return
    hits = sorted(set(MEGA_START.findall(text)))
    if hits:
        errs.append(
            "G8_START_MEGA_STEP: %s embeds opening duties %s; split to "
            "ZhuangStep/ChipStep/TakeFirstStep/JokerStep — SendJoker only after "
            "财神揭晓 Step (logic-short §3.10 / step-types-short §1)"
            % (rel, ",".join(hits[:6]))
        )


def check_result_enter_name(text: str, rel: str, errs: List[str]) -> None:
    """Result 禁自造 Enter()（与入桌 Enter 歧义）；用 OnResult / Execute 内私有编排。"""
    if not RESULT_CPP.search(_norm(rel)):
        return
    if RESULT_ENTER.search(text):
        errs.append(
            "G8_RESULT_ENTER_AMBIGUOUS: %s defines Result*::Enter(); rename to "
            "OnResult(end_type) or private settle orchestrator — Enter conflicts "
            "with table Enter/Ready (logic-short / common-mistakes)"
            % rel
        )


def check_hu_tkong_early(text: str, rel: str, errs: List[str]) -> None:
    """抢杠窗口禁在父类 Judge 后直接 return true 跳过拷响等过滤。"""
    if not HU_CPP.search(_norm(rel)):
        return
    if TKONG_EARLY_PASS.search(text):
        errs.append(
            "G8_HU_TKONG_EARLY_PASS: %s TKong path returns true before "
            "youcai/filter rewrite of HuPowerSeats; parent Judge already filled "
            "seats — still apply AllowHuWithYouCaiRule (skip only fangchong); "
            "see step-types / common-mistakes"
            % rel
        )


def check_initstep_opening_chain(text: str, rel: str, errs: List[str]) -> None:
    """玩法 InitStep 须焊装开局链 Start→Zhuang→Chip→(Joker?)→TakeFirst，禁 Start→Play。"""
    if not re.search(r"(?:^|/)game_init\.cpp$", _norm(rel), re.I):
        return
    if not CREATE_STEP.search(text):
        return
    # 仅当焊了 Start 类才检（空模板跳过）
    if not re.search(r"CreateStep\s*<\s*\w*Start\w*\s*>", text):
        return
    has_zhuang = bool(re.search(r"CreateStep\s*<\s*\w*(?:Zhuang|Banker)\w*\s*>", text, re.I))
    has_chip = bool(re.search(r"CreateStep\s*<\s*\w*Chip\w*\s*>", text))
    if not has_zhuang or not has_chip:
        errs.append(
            "G8_INITSTEP_NO_OPENING_CHAIN: %s InitStep CreateStep Start without "
            "Zhuang/Chip (and Joker when is_joker); forbid Start→Play mega; "
            "wire Start→Zhuang→Chip→Joker?→TakeFirst (logic-short §3.10)"
            % rel
        )


CREATE_STEP_TYPE = re.compile(r"CreateStep\s*<\s*([A-Za-z_]\w*)\s*>")
STEP_INHERIT = re.compile(r"class\s+(\w+Step)\s*:\s*public\s+(\w+Step)\b")
STEP_METHOD_HEAD = re.compile(
    r"(?:bool|void|int16_t|int32_t|int)\s+(\w+Step)::(Judge\w*|Execute)\s*\([^)]*\)[^{]*\{"
)
_PARENT_CALL = re.compile(
    r"^(?:return\s+)?[A-Za-z_]\w*::(?:Judge\w*|Execute)\s*\([^;]*\)\s*;$"
)
_VOID_STMT = re.compile(r"^\(void\)[^;]*;$")


def _frame_step_aliases(parent: str) -> Set[str]:
    names = {parent}
    if parent.startswith("T") and len(parent) > 1 and parent[1].isupper():
        names.add(parent[1:])
    else:
        names.add("T" + parent)
    return names


def _strip_code_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def _is_parent_only_step_body(body: str) -> bool:
    inner = body.strip()
    if inner.startswith("{") and inner.endswith("}"):
        inner = inner[1:-1]
    stmts = [ln.strip() for ln in _strip_code_comments(inner).splitlines() if ln.strip()]
    if not stmts:
        return True
    return all(_PARENT_CALL.match(ln) or _VOID_STMT.match(ln) for ln in stmts)


def _has_real_step_override(blob: str, cls: str) -> bool:
    for m in STEP_METHOD_HEAD.finditer(blob):
        if m.group(1) != cls:
            continue
        body = _brace_body(blob, m.end() - 1)
        if body and not _is_parent_only_step_body(body):
            return True
    return False


def check_initstep_orphan_override(
    init_text: str,
    step_texts: Dict[str, str],
    init_rel: str,
    errs: List[str],
) -> None:
    """② Step 已有 Judge/Execute 差异时，InitStep 禁止再 CreateStep 框架父类。"""
    if not init_text:
        return
    welded = set(CREATE_STEP_TYPE.findall(init_text))
    if not welded:
        return
    blob = "\n".join(step_texts.values()) + "\n" + init_text
    seen: Set[str] = set()
    for m in STEP_INHERIT.finditer(blob):
        child, parent = m.group(1), m.group(2)
        if child == parent or child in welded or child in seen:
            continue
        hit = welded & _frame_step_aliases(parent)
        if not hit:
            continue
        if not _has_real_step_override(blob, child):
            continue
        seen.add(child)
        errs.append(
            "G8_INITSTEP_ORPHAN_OVERRIDE: %s CreateStep<%s> while %s "
            "has Judge/Execute differences; weld CreateStep<%s> "
            "(inherit-priority InitStep ② / logic-short §3)"
            % (init_rel, sorted(hit)[0], child, child)
        )


def _series_common_dir(rel: str, repo: Path) -> Optional[Path]:
    fp = _resolve(repo, rel)
    cur = fp.parent if fp.exists() else repo / Path(_norm(rel)).parent
    for _ in range(8):
        if cur.name == "common_game":
            return cur
        if (cur / "common_game").is_dir():
            return cur / "common_game"
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def check_initstep_orphan_from_repo(
    touched: List[str], repo: Path, errs: List[str]
) -> None:
    hits = [
        p
        for p in touched
        if re.search(
            r"(game_init|common_game_init)\.cpp$|com_(?:play|take|kong|wait)",
            p,
            re.I,
        )
    ]
    if not hits:
        return
    roots: Set[Path] = set()
    for rel in hits:
        root = _series_common_dir(rel, repo)
        if root is not None:
            roots.add(root)
    for root in roots:
        inits: List[Path] = []
        cand = root / "common_game_init.cpp"
        if cand.is_file():
            inits.append(cand)
        parent = root.parent
        if parent.is_dir():
            for d in parent.iterdir():
                if d.is_dir() and d.name.endswith("_server"):
                    gi = d / "game_init.cpp"
                    if gi.is_file():
                        inits.append(gi)
        step_texts: Dict[str, str] = {}
        for fp in list(root.glob("*.h")) + list(root.glob("*.cpp")):
            step_texts[_norm(str(fp))] = _read(fp)
        com = root / "com_game"
        if com.is_dir():
            for fp in list(com.glob("*.h")) + list(com.glob("*.cpp")):
                step_texts[_norm(str(fp))] = _read(fp)
        for init_fp in inits:
            try:
                rel = str(init_fp.resolve().relative_to(repo.resolve())).replace(
                    "\\", "/"
                )
            except ValueError:
                rel = _norm(str(init_fp))
            check_initstep_orphan_override(_read(init_fp), step_texts, rel, errs)


def check_active_games(touched: List[str], repo: Path, errs: List[str]) -> None:
    ids: Set[str] = set()
    for rel in touched:
        m = VERSION_CPP.search("/" + _norm(rel))
        if m:
            ids.add(m.group(1))
    if not ids:
        return
    ag = repo / "tool" / "active_games.json"
    if not ag.is_file():
        # try parents (repo may be xc-flow root)
        cand = list(repo.glob("**/tool/active_games.json"))
        ag = cand[0] if cand else ag
    if not ag.is_file():
        errs.append(
            "G8_ACTIVE_GAMES_MISSING: version/*.cpp touched but "
            "tool/active_games.json not found under %s" % repo
        )
        return
    try:
        data = json.loads(ag.read_text(encoding="utf-8"))
    except Exception as e:
        errs.append("G8_ACTIVE_GAMES_BAD_JSON: %s (%s)" % (_norm(str(ag)), e))
        return
    listed = {str(x) for x in (data.get("game_ids") or [])}
    for gid in sorted(ids):
        if gid not in listed:
            errs.append(
                "G8_ACTIVE_GAMES_NO_ID: game_id %s from version/%s.cpp not in "
                "tool/active_games.json (new-series-checklist / cmake-short)"
                % (gid, gid)
            )


def check_placeholder_version_10000(repo: Path, errs: List[str]) -> None:
    """Non-simple *_server/version/ must drop scaffold 10000.cpp after real ids."""
    src = repo / "src"
    if not src.is_dir():
        return
    for vdir in src.glob("game_*/*_server/version"):
        if vdir.parent.name.lower() == "simple_server":
            continue
        cpp = [p.name for p in vdir.glob("*.cpp")]
        others = sorted(n for n in cpp if n != "10000.cpp")
        if "10000.cpp" in cpp and others:
            errs.append(
                "G8_PLACEHOLDER_VERSION_10000: %s keeps scaffold version/10000.cpp "
                "after real game_id files %s — delete 10000.cpp "
                "(cmake-short; simple_server may keep 10000)"
                % (_norm(str(vdir)), others)
            )


# com_game 文件名：禁止 *_step；正例 (common_game|game)_com_<kind>
# 可选遗留白名单：同目录 g8_com_game_filename_allow.txt（每行一个 basename）
COM_GAME_STEP_FILE = re.compile(
    r"/com_game/(?:common_game_|game_).+_step\.(h|cpp)$",
    re.I,
)


def _com_game_filename_allow() -> Set[str]:
    allow: Set[str] = set()
    fp = Path(__file__).resolve().parent / "g8_com_game_filename_allow.txt"
    if not fp.is_file():
        return allow
    for ln in fp.read_text(encoding="utf-8").splitlines():
        s = ln.strip().lower()
        if s and not s.startswith("#"):
            allow.add(s)
    return allow


def check_com_game_filename(rel: str, errs: List[str]) -> None:
    n = _norm(rel)
    if not COM_GAME_STEP_FILE.search(n):
        return
    name = Path(n).name.lower()
    if name in _com_game_filename_allow():
        return
    errs.append(
        "G8_COM_GAME_STEP_FILENAME: %s — use (common_game|game)_com_<kind> "
        "(no _step in filename; step-types-short §1.2)" % n
    )


def check_file(
    path: Path, rel: str, errs: List[str], known: Optional[Set[str]] = None
) -> None:
    check_com_game_filename(rel, errs)
    text = _read(path)
    if not text:
        return
    check_corrupt_comments(text, rel, errs)
    check_seat_magic_neg1(text, rel, errs)
    check_frame_api_bad_arity(text, rel, errs)
    check_iface_algo_series_call(text, rel, errs)
    if rel.endswith(".h"):
        cpp_path = path.with_suffix(".cpp")
        check_hdr_cpp_decl_mismatch(
            text, _read(cpp_path) if cpp_path.is_file() else "", rel, errs
        )
    elif rel.endswith(".cpp"):
        h_path = path.with_suffix(".h")
        if h_path.is_file():
            rel_h = re.sub(r"\.cpp$", ".h", rel, flags=re.I)
            check_hdr_cpp_decl_mismatch(_read(h_path), text, rel_h, errs)
    if re.search(r"server_config\.(h|cpp)$", rel, re.I) or "InitConfigByGold" in text:
        check_gold_calls_box(text, rel, errs)
    if re.search(r"(server_config|server_data)\.h$", rel, re.I):
        check_autoprop_int(text, rel, errs)
    check_using_std(text, rel, errs)
    check_include_guard(text, rel, errs, known=known)
    check_empty_forward(text, rel, errs)
    check_joker_send_order(text, rel, errs)
    check_relink_joker_nest(text, rel, errs)
    check_op_step_migration(text, rel, errs)
    check_data_parallel_base(text, rel, errs)
    check_map_clear_seat(text, rel, errs)
    check_suit_off_by_one(text, rel, errs)
    check_new_step_identity(text, rel, errs)
    check_new_step_hardcode_name(text, rel, errs)
    check_step_ex_name_sentinel(text, rel, errs)
    check_relink_scene_identity(text, rel, errs)
    check_settle_assemble(text, rel, errs)
    check_initstep_wiring(text, rel, errs)
    check_initstep_action_hub(text, rel, errs)
    check_initstep_opening_chain(text, rel, errs)
    check_addwall_double(text, rel, errs)
    check_can_hu_placeholder(text, rel, errs)
    check_start_not_mega(text, rel, errs)
    check_result_enter_name(text, rel, errs)
    check_hu_tkong_early(text, rel, errs)


def check(touched: List[str], repo: Path) -> List[str]:
    errs: List[str] = []
    if not touched:
        return []
    known = _known_series_tokens(repo)
    sensitive = [
        p
        for p in touched
        if re.search(
            r"(server_config|server_data|game_init|common_game_init|game_logic)"
            r"\.(h|cpp)$|/version/\d+\.cpp$",
            p,
            re.I,
        )
        or "/com_game/" in p
        or "common_game_server_" in p
    ]
    # also any game_* header for guard / using
    for rel in touched:
        if not (
            rel in sensitive
            or re.search(r"game_[a-z0-9]+/.+\.(h|cpp)$", rel, re.I)
        ):
            continue
        check_file(_resolve(repo, rel), rel, errs, known=known)
    check_initstep_orphan_from_repo(touched, repo, errs)
    check_active_games(touched, repo, errs)
    check_placeholder_version_10000(repo, errs)
    seen: Set[str] = set()
    uniq: List[str] = []
    for e in errs:
        if e not in seen:
            seen.add(e)
            uniq.append(e)
    return uniq


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="gate-g8-codegen-hygiene")
    p.add_argument("--task-card", required=True)
    p.add_argument("--touched", required=True)
    p.add_argument("--repo-root", default=".")
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)

    task_id = None
    if yaml is not None and Path(args.task_card).is_file():
        try:
            data = yaml.safe_load(Path(args.task_card).read_text(encoding="utf-8")) or {}
            task = data["tasks"][0] if "tasks" in data else data
            task_id = task.get("task_id") or task.get("id")
        except Exception:
            pass

    touched = _touched_list(Path(args.touched))
    repo = Path(args.repo_root)
    errors = check(touched, repo)
    result = {
        "gate_id": "G8",
        "status": "FAIL" if errors else "PASS",
        "task_id": task_id,
        "errors": [{"code": "G8", "message": e} for e in errors],
        "next_action": "rewrite_task" if errors else "continue",
    }
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    for e in errors:
        print("[FAIL] %s" % e, flush=True)
    if errors:
        print("FAIL G8_CODEGEN_HYGIENE (%d)" % len(errors), flush=True)
        return 1
    print("OK G8_CODEGEN_HYGIENE", flush=True)
    return 0


def _self_check() -> None:
    e0: List[str] = []
    check_com_game_filename(
        "game_hzmj/common_game/com_game/common_game_action_step.cpp", e0
    )
    assert any("G8_COM_GAME_STEP_FILENAME" in x for x in e0), e0
    e0b: List[str] = []
    check_com_game_filename(
        "game_hzmj/common_game/com_game/common_game_com_action.cpp", e0b
    )
    assert not e0b, e0b
    e: List[str] = []
    check_gold_calls_box(
        "void C::InitConfigByGold(int16_t p) {\n  Reset();\n}\n", "t.cpp", e
    )
    assert e, "gold check failed"
    e2: List[str] = []
    check_autoprop_int("AutoProperty(int, x, X);\n", "t.h", e2)
    assert e2
    e3: List[str] = []
    check_include_guard(
        "#ifndef YAOJIMJ_GAME_LOGIC_H\n",
        "game_newser/foo_server/game_logic.h",
        e3,
    )
    assert e3
    e4: List[str] = []
    check_empty_forward(
        "void GameInit::InitData(IGameInterface* gi) {\n    CommonGameInit::InitData(gi);\n}\n",
        "game_init.cpp",
        e4,
    )
    assert e4
    e5: List[str] = []
    check_empty_forward(
        "bool CommonGameChowStep::OnRelink(int16_t seat) {\n"
        "    return GetContext()->SendSceneOnRelinkAction(seat);\n}\n",
        "common_game_com_chow.cpp",
        e5,
    )
    assert any("G8_THIN_ON_RELINK" in x for x in e5), e5
    e6: List[str] = []
    check_empty_forward(
        "void CommonGameResultStep::CalcExtraMult() {\n"
        "    // 附加叠乘骨架\n}\n",
        "common_game_com_result.cpp",
        e6,
    )
    assert any("G8_EMPTY_STUB_BODY" in x for x in e6), e6
    e7: List[str] = []
    check_joker_send_order(
        "void CommonGameStartStep::SendJoker() {\n"
        "  data->SetJokerMah(1);\n"
        "  GetContext()->SendJoker();\n}\n",
        "common_game_com_start.cpp",
        e7,
    )
    assert any("G8_JOKER_SEND_BEFORE_DATA" in x for x in e7), e7
    e8: List[str] = []
    check_relink_joker_nest(
        "bool C::SendSceneOnRelinkAction(int16_t s) {\n"
        "  FillMsgGameState(msg.mutable_game_state());\n"
        "  game_state->set_joker_mah(data->GetJokerMah());\n}\n",
        "common_game_context.cpp",
        e8,
    )
    assert any("G8_RELINK_NO_MSG_JOKER" in x for x in e8), e8
    e9: List[str] = []
    check_op_step_migration(
        "void CommonGameSelfTakeStep::GoHuOrPlay(bool can_hu) {\n"
        "  JumpToStep(static_cast<int16_t>(GameState::kGameStateSubHu));\n"
        "  data->SetLiuJuQi(0);\n}\n",
        "common_game/com_game/common_game_com_take.cpp",
        e9,
    )
    assert any("G8_OP_STEP_HARD_JUMP" in x for x in e9), e9
    assert any("G8_PARALLEL_DRAWN_COUNTER" in x for x in e9), e9
    e10: List[str] = []
    check_data_parallel_base(
        "AutoProperty(int32_t, joker_mah, JokerMah);\n"
        "AutoProperty(int32_t, liu_ju_qi, LiuJuQi);\n",
        "common_game_server_data.h",
        e10,
    )
    assert len([x for x in e10 if "G8_DATA_PARALLEL_BASE" in x]) >= 2, e10
    e11: List[str] = []
    check_empty_forward(
        "void CommonGameContext::SendSettleEx(int32_t settle_kind) {\n"
        "  (void)settle_kind;\n  // 实装见 game_context\n}\n",
        "common_game_context.cpp",
        e11,
    )
    assert any("G8_EMPTY_STUB_BODY" in x for x in e11), e11
    e11b: List[str] = []
    check_empty_forward(
        "void CommonGameContext::SendSettleEx(int32_t settle_kind) {\n"
        "  // 默认兜底\n"
        '  LOGD(Algorithm::FormatR(0, "SendSettleEx(kind=%d)", settle_kind));\n'
        "}\n",
        "common_game_context.cpp",
        e11b,
    )
    assert any("G8_EMPTY_STUB_BODY" in x for x in e11b), e11b
    e11c: List[str] = []
    check_relink_joker_nest(
        "bool C::SendSceneOnRelinkAction(int16_t s) {\n"
        "  FillMsgGameState(msg.mutable_game_state());\n"
        "  game_state->set_joker_mah(1);\n}\n"
        "bool C::SendSceneOnRelinkJoker(int16_t s) {\n"
        "  TOpen o; GetSvrData()->GetOpen(o); GetSvrData()->SetOpen(o);\n"
        "  SendJoker(); SendPlayerScore(); return true;\n}\n",
        "common_game_context.cpp",
        e11c,
    )
    assert any("G8_RELINK_NO_MSG_JOKER" in x for x in e11c), e11c
    assert any("G8_THIN_RELINK_JOKER" in x for x in e11c), e11c
    e12: List[str] = []
    check_initstep_wiring(
        "void GameInit::InitStep(IGameInterface* gi, uint16_t m) {\n"
        "  auto* start = CreateStep<CommonGameStartStep>(gi);\n"
        "  // 连边校验（脚手架已有，不重连）\n"
        "  (void)start;\n}\n",
        "hmj_server/game_init.cpp",
        e12,
    )
    assert any("G8_INITSTEP_NO_ADDNEXT" in x for x in e12), e12
    e12b: List[str] = []
    check_initstep_action_hub(
        "void GameInit::InitStep(IGameInterface* gi) {\n"
        "  auto* joker = CreateStep<CommonGameJokerStep>(gi);\n"
        "  auto* action = CreateStep<CommonGameActionStep>(gi);\n"
        "  auto* play = CreateStep<CommonGamePlayStep>(gi);\n"
        "  joker->AddNext(action);\n"
        "}\n",
        "hmj_server/game_init.cpp",
        e12b,
    )
    assert any("G8_INITSTEP_BARE_ADDNEXT_ACTION" in x for x in e12b), e12b
    e12c: List[str] = []
    check_initstep_action_hub(
        "void GameInit::InitStep(IGameInterface* gi) {\n"
        "  auto* play = CreateStep<CommonGamePlayStep>(gi);\n"
        "  auto* action = CreateStep<CommonGameActionStep>(gi);\n"
        "  auto* next_take = CreateStep<NextTakeStep>(gi);\n"
        "  auto* pung = CreateStep<CommonGamePungStep>(gi);\n"
        "  // 出牌后进 Action：候选可不含 Play\n"
        "  play->AddNexts(action, {next_take, pung});\n"
        "}\n",
        "hmj_server/game_init.cpp",
        e12c,
    )
    assert not e12c, e12c
    e13: List[str] = []
    check_addwall_double(
        "for (uint8_t suit : {kMSFeng, kMSJian}) {\n"
        "  svr_data->AddWallAll(DEF_FENG_COUNT + DEF_JIAN_COUNT);\n}\n",
        "common_game_init.cpp",
        e13,
    )
    assert any("G8_ADDWALL_DOUBLE_COUNT" in x for x in e13), e13
    e14: List[str] = []
    check_can_hu_placeholder(
        "bool CommonGameSelfTakeStep::CheckSelfHu() {\n"
        "  bool can_hu = true;\n  return can_hu;\n}\n",
        "common_game/com_game/common_game_com_take.cpp",
        e14,
    )
    assert any("G8_CAN_HU_ALWAYS_TRUE" in x for x in e14), e14
    e15: List[str] = []
    check_empty_forward(
        "bool CommonGameActionStep::Init(std::vector<Step*>& cur_power_steps) {\n"
        "    bool ret = ActionStep::Init(cur_power_steps);\n"
        '    LOGD(Algorithm::FormatR(0, "CommonGameActionStep::Init ret=%d", ret));\n'
        "    return ret;\n"
        "}\n",
        "common_game_com_action.cpp",
        e15,
    )
    assert any("G8_LOG_ONLY_FORWARD_OVERRIDE" in x for x in e15), e15
    e16: List[str] = []
    check_corrupt_comments(
        "bool OnGameStart() {\n"
        "    // ????json??(??/????????Box/Gold\n"
        "    return true;\n"
        "}\n",
        "common_game_logic.cpp",
        e16,
    )
    assert any("G8_CORRUPT_COMMENT" in x for x in e16), e16
    e17: List[str] = []
    check_seat_magic_neg1(
        "bool CommonGameServerData::IsPiaoBlockOther(int16_t seat) const {\n"
        "    return GetPiaoSeat() != -1 && GetPiaoSeat() != seat;\n"
        "}\n",
        "common_game_server_data.cpp",
        e17,
    )
    assert any("G8_SEAT_MAGIC_NEG1" in x for x in e17), e17
    e17b: List[str] = []
    check_frame_api_bad_arity(
        "int16_t xia = GetSvrData()->GetPreSeat(zhuang);\n"
        "int16_t ok = GetSvrData()->GetPreSeat();\n",
        "common_game_com_chow.cpp",
        e17b,
    )
    assert any("G8_FRAME_API_BAD_ARITY" in x for x in e17b), e17b
    e17c: List[str] = []
    check_frame_api_bad_arity(
        "ChangeNextStep(GetSvrData()->GetPreSeat(), GetNextStep());\n",
        "common_game_com_result.cpp",
        e17c,
    )
    assert not e17c, e17c
    e17d: List[str] = []
    check_frame_api_bad_arity(
        'LOGE(Algorithm::FormatR(0, "InitFanType fail"));\n',
        "common_game_init.cpp",
        e17d,
    )
    assert any("G8_FRAME_API_BAD_ARITY" in x and "LOGE" in x for x in e17d), e17d
    e17e: List[str] = []
    check_frame_api_bad_arity(
        'LOGE(Algorithm::FormatR(0, "ok"), 0);\n',
        "common_game_init.cpp",
        e17e,
    )
    assert not e17e, e17e
    e17f: List[str] = []
    check_iface_algo_series_call(
        "game_interface->GetAlgorithm()->SetBasicFanIds({1, 2});\n",
        "common_game_init.cpp",
        e17f,
    )
    assert any("G8_IFACE_ALGO_SERIES_CALL" in x for x in e17f), e17f
    e17g: List[str] = []
    check_iface_algo_series_call(
        "auto* cg_alg = dynamic_cast<CommonGameAlgorithm*>(game_interface->GetAlgorithm());\n"
        "cg_alg->SetBasicFanIds({1, 2});\n"
        "GetAlgorithm()->RecommendSuit(hands);\n",
        "common_game_init.cpp",
        e17g,
    )
    assert not e17g, e17g
    e21: List[str] = []
    check_hdr_cpp_decl_mismatch(
        "class ServerConfig : public CommonGameServerConfig {};\n",
        "ServerConfig::ServerConfig() { Reset(); }\n"
        "void ServerConfig::Reset() { CommonGameServerConfig::Reset(); }\n",
        "hmj_server/server_config.h",
        e21,
    )
    assert any("G8_HDR_CPP_DECL_MISMATCH" in x for x in e21), e21
    e22: List[str] = []
    check_hdr_cpp_decl_mismatch(
        "class GameFanType : public CommonGameFanType {\n"
        "  public:\n    ~GameFanType() override = default;\n};\n",
        "",
        "hmj_server/game_fan_type.h",
        e22,
    )
    assert any("G8_HDR_CPP_DECL_MISMATCH" in x for x in e22), e22
    e23: List[str] = []
    check_hdr_cpp_decl_mismatch(
        "class ServerConfig : public CommonGameServerConfig {};\n",
        "// empty\n",
        "hmj_server/server_config.h",
        e23,
    )
    assert not e23, e23
    e18: List[str] = []
    check_start_not_mega(
        "bool CommonGameStartStep::SendJoker() {\n  GetContext()->SendJoker();\n}\n",
        "common_game/com_game/common_game_com_start.cpp",
        e18,
    )
    assert any("G8_START_MEGA_STEP" in x for x in e18), e18
    e19: List[str] = []
    check_result_enter_name(
        "void CommonGameResultStep::Enter() {\n  DoSettleSub();\n}\n",
        "common_game/com_game/common_game_com_result.cpp",
        e19,
    )
    assert any("G8_RESULT_ENTER_AMBIGUOUS" in x for x in e19), e19
    e20: List[str] = []
    check_initstep_opening_chain(
        "void GameInit::InitStep(IGameInterface* gi) {\n"
        "  auto* start_step = CreateStep<CommonGameStartStep>(gi);\n"
        "  auto* play_step = CreateStep<CommonGamePlayStep>(gi);\n"
        "  start_step->AddNext(play_step);\n"
        "}\n",
        "hmj_server/game_init.cpp",
        e20,
    )
    assert any("G8_INITSTEP_NO_OPENING_CHAIN" in x for x in e20), e20
    e21: List[str] = []
    check_suit_off_by_one(
        "return static_cast<int32_t>(mah / MAH_DIVIDED) + 1 == que_suit;\n",
        "common_game_server_data.cpp",
        e21,
    )
    assert any("G8_SUIT_OFF_BY_ONE" in x for x in e21), e21
    e21b: List[str] = []
    check_suit_off_by_one(
        "return static_cast<int32_t>(mah / MAH_DIVIDED) == que_suit;\n",
        "common_game_server_data.cpp",
        e21b,
    )
    assert not e21b, e21b
    e22: List[str] = []
    check_new_step_identity(
        "class CommonGameDingQueStep : public Step {\n  void Execute() override;\n};\n",
        "common_game/com_game/common_game_com_dingque.h",
        e22,
    )
    assert any("G8_NEW_STEP_NO_STATE" in x for x in e22), e22
    assert any("G8_NEW_STEP_NO_RELINK" in x for x in e22), e22
    e22b: List[str] = []
    check_new_step_identity(
        "class CommonGamePlayStep : public PlayStep {\n};\n",
        "common_game/com_game/common_game_com_play.h",
        e22b,
    )
    assert not e22b, e22b
    e22c: List[str] = []
    check_new_step_hardcode_name(
        "std::string CommonGameDingQueStep::GetStateName() {\n"
        "    return \"DingQue\";\n"
        "}\n",
        "common_game/com_game/common_game_com_ding_que.cpp",
        e22c,
    )
    assert any("G8_NEW_STEP_HARDCODE_NAME" in x for x in e22c), e22c
    e22d: List[str] = []
    check_new_step_hardcode_name(
        "virtual std::string GetStateName() override {\n"
        "    return GetExtendedGameStateString(GetStateEnum());\n"
        "}\n",
        "common_game/com_game/common_game_com_ding_que.h",
        e22d,
    )
    assert not e22d, e22d
    e22e: List[str] = []
    check_step_ex_name_sentinel(
        'static const char* kStepExNameStrings[] = {\n    "换张",\n    "定缺",\n};\n',
        "common_game_define.h",
        e22e,
    )
    assert any("G8_STEP_EX_NAME_NO_SENTINEL" in x for x in e22e), e22e
    e22f: List[str] = []
    check_step_ex_name_sentinel(
        'static const char* kStepExNameStrings[] = {\n    "",\n    "换张",\n    "定缺",\n};\n',
        "common_game_define.h",
        e22f,
    )
    assert not e22f, e22f
    e22g: List[str] = []
    check_relink_scene_identity(
        "bool CommonGameFooStep::OnRelink(int16_t seat) {\n"
        "    return GetContext()->SendSceneOnRelinkTakeFirst(seat);\n"
        "}\n",
        "common_game/com_game/common_game_com_foo.cpp",
        e22g,
    )
    assert any("G8_RELINK_DELEGATE_OTHER" in x for x in e22g), e22g
    e22h: List[str] = []
    check_relink_scene_identity(
        "bool CommonGameTakeFirstStep::OnRelink(int16_t seat) {\n"
        "    return GetContext()->SendSceneOnRelinkTakeFirst(seat);\n"
        "}\n",
        "common_game/com_game/common_game_com_take.cpp",
        e22h,
    )
    assert not e22h, e22h
    e22i: List[str] = []
    check_relink_scene_identity(
        "bool CommonGameChowStep::OnRelink(int16_t seat) {\n"
        "    return GetContext()->SendSceneOnRelinkAction(seat);\n"
        "}\n",
        "common_game/com_game/common_game_com_chow.cpp",
        e22i,
    )
    assert not e22i, e22i
    e22j: List[str] = []
    check_relink_scene_identity(
        "bool CommonGameFooStep::OnRelink(int16_t seat) {\n"
        "    GetContext()->SendFooRecommend(seat, xs, 0);\n"
        "    return GetContext()->SendSceneOnRelinkFoo(seat);\n"
        "}\n",
        "common_game/com_game/common_game_com_foo.cpp",
        e22j,
    )
    assert any("G8_RELINK_UNPACK_THEN_SCENE" in x for x in e22j), e22j
    e22k: List[str] = []
    check_relink_scene_identity(
        "bool CommonGameFooStep::OnRelink(int16_t seat) {\n"
        "    return GetContext()->SendSceneOnRelinkFoo(seat);\n"
        "}\n",
        "common_game/com_game/common_game_com_foo.cpp",
        e22k,
    )
    assert not e22k, e22k
    e23a: List[str] = []
    check_settle_assemble(
        "void FooResult::CalcBar() {\n"
        "    data->AddWinLost(seat, 1);\n"
        "}\n",
        "common_game/com_game/common_game_com_result.cpp",
        e23a,
    )
    assert any("G8_SETTLE_ITEM_ADDS_WINLOST" in x for x in e23a), e23a
    e23b: List[str] = []
    check_settle_assemble(
        "void FooResult::CalcBar() {\n"
        "    data->SetBarScore(seat, 1);\n"
        "}\n"
        "void FooResult::CalcWinLost() {\n"
        "    int32_t t = data->GetBarScore(0);\n"
        "    if (max_mult > 0) t = (std::min)(t, base * max_mult);\n"
        "    data->SetWinLost(0, t);\n"
        "}\n",
        "common_game/com_game/common_game_com_result.cpp",
        e23b,
    )
    assert not e23b, e23b
    e23c: List[str] = []
    check_settle_assemble(
        "void FooResult::CalcWinLost() {\n"
        "    data->SetWinLost(0, 10);\n"
        "    data->AddWinLost(0, 32);\n"
        "}\n",
        "common_game/com_game/common_game_com_result.cpp",
        e23c,
    )
    assert any("G8_SETTLE_CAP_THEN_ADD" in x for x in e23c), e23c
    e23d: List[str] = []
    check_settle_assemble(
        "void FooResult::OnResult() {\n"
        "    CalcWinLost();\n"
        "    data->AddWinLost(0, 1);\n"
        "}\n",
        "common_game/com_game/common_game_com_result.cpp",
        e23d,
    )
    assert any("G8_SETTLE_CAP_THEN_ADD" in x for x in e23d), e23d
    e23e: List[str] = []
    check_settle_assemble(
        "void FooResult::OnResult() {\n"
        "    CalcWinLost();\n"
        "    SendRoundSettle();\n"
        "}\n",
        "common_game/com_game/common_game_com_result.cpp",
        e23e,
    )
    assert not e23e, e23e
    e23f: List[str] = []
    check_settle_assemble(
        "void FooKong::CalcBar() {\n"
        "    data->AddWinLost(seat, 1);\n"
        "}\n",
        "common_game/com_game/common_game_com_kong.cpp",
        e23f,
    )
    assert not e23f, e23f
    e24: List[str] = []
    check_map_clear_seat(
        "void CommonGameServerData::ResetOffline(int16_t seat) {\n"
        "  ding_que_suit_.clear(seat);\n"
        "  hu_seats_.clear(seat);\n"
        "}\n",
        "common_game_server_data.cpp",
        e24,
    )
    assert any("G8_MAP_CLEAR_SEAT" in x for x in e24), e24
    e24b: List[str] = []
    check_map_clear_seat(
        "void CommonGameServerData::ResetOffline(int16_t seat) {\n"
        "  BaseData::ResetOffline(seat);\n"
        "}\n",
        "common_game_server_data.cpp",
        e24b,
    )
    assert not e24b, e24b
    assert _norm(".xflow/foo") == ".xflow/foo"
    print("self-check OK", flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not (
        len(sys.argv) == 2 and sys.argv[1] in ("--self-check", "-t")
    ):
        sys.exit(main())
    _self_check()
    sys.exit(0)

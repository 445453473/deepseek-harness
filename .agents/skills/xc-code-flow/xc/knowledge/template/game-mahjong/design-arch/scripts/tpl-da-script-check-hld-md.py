# -*- coding: utf-8 -*-

# @xc.asset id: tpl-da-script-check-hld-md
# @layer: tpl
# @stage: da
# @profile: game-mahjong
# @purpose: tpl-da-script-check-hld-md
# @owners: template/game-mahjong

"""Lint hld.md freeze tables (game-mahjong design-arch · 七章).

Checks:
  - §4.1 消息冻结表 (XYID / 全限定消息名)（兼容旧 §1.1 文案）
  - §3.1 配置 key 冻结表（兼容旧 §2.1 文案）
  - §5 打牌流程 / mermaid（兼容旧 §3）
  - §2 基础牌张 / §6 番型 / §7 数据源（新七章必有）
  - §4.1 不得冻结平行财神揭晓包（须 MsgJoker）
  - RelinkOn* 存在时 §4.1 须冻结 MsgPlayerMah/MsgOutMah/MsgTurnData
  - §5.3 行牌 mermaid 须含碰/杠/胡/过分支消息
  - §6 禁止 FAN-a~b 区间行；枚举列须填 kFT…=数值；禁「详设分配」
  - 有「待确认/参数化预留」须有 §3.5 未决表；§3.1 兜底须标权威；§6 须 Path A/B + 展示向叠乘→fan_ids
  - §6.1 须钉「叠加=操作/外部；手牌可推断=基础」；§6.3 禁手牌可推断番名（DA_FAN_LAYER_SOURCE）
  - §6 展示向叠乘旁路形（附加叠乘一律进扩展袋 / 多档倍未拆行）→ DA_FAN_DISPLAY_BYPASS
  - §6 kFT…=N 须落本系列 id_registry fantype 段且前缀对齐；common+next 并存时禁整表只占 next → DA_FAN_ID_SEGMENT
  - SPEC 追溯覆盖 spec_index；§3.1↔MsgGameConfig；§5.3 Msg⊆§4.1
  - §1 需求版本不得是「以…为准」空话
  - 非 lml 的冻结消息名须在 module protocol/*.proto 中存在同名 message
  - MsgEndGame=当局结束尾包（HC-A9）；禁标成整场专用；禁挂「中途胡/胡事件」；禁「小局终禁止 EndGame」旧模板
  - §5.3：同局 MsgRoundSettle 须早于 MsgEndGame；禁把定庄/轮庄画成 Result/EndGame 后的下一阶段
  - 手牌依赖消息（MsgHuanZhang*/MsgDingQue*）不得出现在 MsgTakeFirst 之前（§5.3；一类：fw-mah-flow §3）
  - MsgGameConfig 禁止无业务语义裸字段 flag（HC-A7 / fw-mah-config §6）
  - runtime/delta_*.md「不得丢」表：落点章节须含事实词（无表则跳过；禁写死玩法名）
  - proto 含 score_type 的 message：§3.2 须 kSt*/kScoreFlow*=N（≥2）；禁只写「见 *_define.h」→ DA_SCORE_TYPE_ENUM
  - 上述 message 须进 §4.1；若有 mermaid 则图中必须出现 → DA_SCORE_FLOW_SEQ
  - 不得丢事实含 score_type 时落点必须 §3.2（禁 M-*）→ DA_KEEP_LAYER

Usage（一般通过通用 launcher 调用，见 tools/design-arch/tool-da-check-hld-md.py）:
  py -3 .xflow/xc/tools/design-arch/tool-da-check-hld-md.py --module-dir .xflow/xc/xtemp/<module>
  py -3 .xflow/xc/knowledge/template/game-mahjong/design-arch/scripts/tpl-da-script-check-hld-md.py --module-dir …

Exit: 0 ok; 2 missing; 3 violations.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

MSG_FREEZE = re.compile(
    r"消息冻结|协议清单|4\.1\s*协议|1\.1\s*消息|XYID.*全限定|全限定消息名",
    re.I,
)
CFG_FREEZE = re.compile(
    r"配置\s*key\s*冻结|3\.1\s*字段清单|2\.1\s*字段清单|JSON\s*字段名",
    re.I,
)
XYID_ROW = re.compile(r"\|\s*\d{3,5}\s*\|")
FLOW = re.compile(r"打牌完整流程|sequenceDiagram|OnGameStart|MsgPlay", re.I)
MERMAID = re.compile(r"```\s*mermaid", re.I)
SEC_TILES = re.compile(r"基础牌张|2\.1\s*花色|花色定义", re.I)
SEC_FAN = re.compile(r"番型设计|6\.1\s*分层|基础番型", re.I)
SEC_DATA = re.compile(
    r"数据源相关|7\.1\s*服务计算|纯客户端计算",
    re.I,
)
PROTO_BODY = re.compile(
    r"4\.2\.3|游戏专属\s*proto|专属\s*proto[\s\S]{0,200}```\s*protobuf",
    re.I,
)
NO_IMPL = re.compile(
    r"common_game_com_|CreateStep\s*<|IsFanType\w+\s*\(",
    re.I,
)
PARALLEL_JOKER_NAME = re.compile(
    r"\bMsg(?:Fan)?CaiShen\w*\b|"
    r"\bMsg(?:Joker)?Unveil\w*\b|"
    r"\bMsgFanCaiShenResult\b",
    re.I,
)
MSG_JOKER = re.compile(r"\b(?:lml_protocol\.)?MsgJoker\b")
FREEZE_MSG_RE = re.compile(
    r"\|\s*\d{3,5}\s*\|\s*`([a-zA-Z0-9_]+)\.([A-Za-z_][\w]*)`",
)
MESSAGE_DEF_RE = re.compile(r"^\s*message\s+(\w+)\s*\{", re.M)
BAD_GAME_PKG_RE = re.compile(r"\b([a-z]*mahjong)_protocol\b", re.I)
RELINK_NOTE = re.compile(r"Relink.*中态|中态.*Relink|RelinkOn\w+.*扩展", re.I)
CONFIG_RELINK_NOTE = re.compile(
    r"Config.*重连|重连.*Config|Relink.*GameConfig|GameConfig.*Relink",
    re.I,
)
SETTLE_MAIN_NOTE = re.compile(
    r"结算扩展主袋|结算单袋|RoundSettle|SettleEx|HuSettle|结算主袋",
    re.I,
)
LIVE_MID_NOTE = re.compile(
    r"ActionNotify|NotifyInfo|实时中态|①.*中态|中态.*①",
    re.I,
)
# HC-A9：EndGame=当局结束；下列为错误形态
ENDGAME_AS_MATCH_ONLY = re.compile(
    r"MsgEndGame[^\n]{0,100}(?:仅表示|只表示|仅|只用|专用)[^\n]{0,20}(?:大结算|整场)|"
    r"(?:仅|只).{0,6}(?:大结算|整场结束)[^\n]{0,40}MsgEndGame|"
    r"MsgEndGame\s*语义[^\n]{0,40}(?:大结算|整场)",
    re.I,
)
ENDGAME_ON_MID_HU = re.compile(
    r"(?:Note[^\n]{0,100}|alt[^\n]{0,60}|else[^\n]{0,60})"
    r"(?:中途胡|胡事件|第一次胡)[\s\S]{0,220}?MsgEndGame",
    re.I,
)
ENDGAME_FORBIDDEN_AT_ROUND = re.compile(
    r"(?:小局终|当局结束|当局终)[^\n]{0,40}禁止\s*MsgEndGame|"
    r"禁止\s*MsgEndGame[^\n]{0,40}(?:小局|当局)",
    re.I,
)
# Result/EndGame 之后把定庄/轮庄画成独立下一阶段
# 允许「未打满续局再 Start→Zhuang」；拦「RoundSettle/EndGame → Zhuang」直连与 Zhuang/Next
ZHUANG_AFTER_ROUND_END = re.compile(
    r"(?:MsgRoundSettle|MsgEndGame|RoundSettle|当局结算|EndGame\s*\+\s*RoundSettle)"
    r"\s*(?:→|->)\s*(?:Zhuang|轮庄|定庄)\b|"
    r"(?:RoundSettle|EndGame)\s*/\s*(?:Zhuang|轮庄|Next)|"
    r"→\s*Zhuang\s*/\s*Next|"
    r"\|\s*(?:轮庄|定庄)\s*\|\s*Zhuang\s*\|\s*(?:RoundSettle|EndGame)",
    re.I,
)
RELINK_ON_FREEZE = re.compile(r"MsgRelinkOn\w+", re.I)
RELINK_SKELETON = ("MsgPlayerMah", "MsgOutMah", "MsgTurnData")
FAN_RANGE_ROW = re.compile(
    r"\|\s*`?FAN-\d+\s*[~～\-–—]\s*\d+`?\s*\|",
    re.I,
)
FAN_DETAIL_ROW = re.compile(
    r"\|\s*`?(FAN-\d+)`?\s*\|\s*([^|]+)\|",
    re.I,
)
FAN_ENUM_OK = re.compile(
    r"^\s*`?(kFT\w+(?:=\d+)?|—|－|-\s*|N/A)`?\s*$",
    re.I,
)
FAN_ENUM_PLACEHOLDER = re.compile(
    r"详设分配|详细设计分配|待分配|TBD|TODO|待定",
    re.I,
)
FAN_ID_NOTE = re.compile(
    r"(?:本阶段|概要设计|hld).{0,40}(?:分配|冻结).{0,40}(?:数值\s*ID|枚举|号段)|"
    r"(?:数值\s*ID|枚举|号段).{0,40}(?:本阶段|概要设计|hld).{0,20}(?:分配|冻结)|"
    r"详细设计.{0,20}(?:只消费|沿用|不得重分配|禁止重分配)|"
    r"id_registry",
    re.I,
)
VERSION_VAGUE = re.compile(
    r"需求版本[^\n|]{0,40}以\s*\S+\s*为准|"
    r"\|\s*需求版本\s*\|\s*以[^|]+为准",
    re.I,
)
SEQ_PUNG = re.compile(r"MsgPungC", re.I)
SEQ_KONG = re.compile(r"MsgKongC", re.I)
SEQ_HU = re.compile(r"MsgHuC", re.I)
SEQ_CANCEL = re.compile(r"MsgCancel", re.I)
OPEN_ISSUE_MARK = re.compile(
    r"待确认|参数化预留|细则待确认",
    re.I,
)
OPEN_ISSUE_SECTION = re.compile(
    r"#{1,4}\s*3\.5\s*|未决与参数化预留|产品未决|未决清单",
    re.I,
)
OPEN_ISSUE_DOWNSTREAM = re.compile(
    r"可[·・.]?\s*带兜底|否[·・.]?\s*blocked|下游可否进详设",
    re.I,
)
DEFAULT_FALLBACK = re.compile(r"兜底")
DEFAULT_AUTHORITY = re.compile(
    r"产品拍板|创房确认表|工程默认|拍板|金币场固定|好友房",
    re.I,
)
FAN_PATH_NOTE = re.compile(
    r"Path\s*A|IsFanType|AddFan",
    re.I,
)
FAN_PATH_B_NOTE = re.compile(
    r"Path\s*B|TestFan",
    re.I,
)
FAN_IDS_BAG_NOTE = re.compile(
    r"fan_ids|MsgHuEx\.fan_ids",
    re.I,
)
# §6 须声明「展示向→fan_ids / 禁旁路袋」（结构词，非玩法专名）
FAN_DISPLAY_RULE_NOTE = re.compile(
    r"展示向|必须番型化|经\s*`?fan_ids`?\s*展示|客户端.{0,16}fan_ids|"
    r"禁.{0,20}旁路|旁路乘|无客户端番",
    re.I,
)
# §6.1 入桶口径：叠加=操作/外部；手牌可推断→基础（fw-mah-fan §2）
FAN_LAYER_SOURCE_NOTE = re.compile(
    r"(?:操作|流程).{0,40}(?:外部|环境)|"
    r"(?:外部|环境).{0,40}(?:操作|流程)|"
    r"手牌可推断|自身手牌|本座手牌|"
    r"不可仅凭.{0,16}手牌|"
    r"不能仅凭.{0,16}手牌",
    re.I,
)
# §6.1 计分算法：先全选再互斥（禁「基础=互斥取最高」）
FAN_SELECT_ALL_NOTE = re.compile(
    r"先(?:收集|全选|判定).{0,16}(?:全部|所有).{0,12}命中|"
    r"全部命中|"
    r"先全选|"
    r"收集全部命中",
    re.I,
)
FAN_BASE_MUTEX_FALLACY = re.compile(
    r"基础(?:番|番型)?.{0,12}(?:两两)?互斥.{0,12}(?:只留|仅留)\s*1|"
    r"唯一基础\s*[×xX]\s*Π?\s*叠加|"
    r"基础番型互斥取最高|"
    r"基础两两互斥只留\s*1",
    re.I,
)
# §6.3 禁止出现的「手牌（+副露）可推断」番名（探针；非穷尽玩法专表）
FAN_HAND_INFERABLE_NAME = re.compile(
    r"清一色|断幺|夹心五|卡二条|一条龙|门清|"
    r"碰碰胡|平胡|七对|金钩钓|带幺九|将对|龙七对|十八罗汉|"
    r"清碰|清龙|清七对|清幺九|将七对|"
    r"(?<![一-龥])根(?![一-龥A-Za-z0-9])",
)
# 反模式（探针/可增补）：「附加叠乘一律进扩展袋」或「××不进 fan_ids」逃避展示
FAN_DISPLAY_BYPASS_BLOB = re.compile(
    r"附加叠乘进结算扩展袋|附加叠乘（若有）进结算扩展|"
    r"附加叠乘.{0,12}而非\s*`?fan_ids`?|"
    r"不进\s*`?fan_ids`?.{0,24}(?:扩展|附加袋|旁路)|"
    r"(?:扩展袋|附加袋).{0,24}不进\s*`?fan_ids`?",
    re.I,
)
# 明细行：FAN | 枚举 | 名称 | 倍数
FAN_DETAIL_FOUR = re.compile(
    r"\|\s*`?(FAN-\d+)`?\s*\|\s*([^|]*)\|\s*([^|]*)\|\s*([^|]*)\|",
    re.I,
)
# 倍数格：多档并列（×2/×4 或 每…×）— 结构形，非玩法词
FAN_MULTITIER_MULT = re.compile(
    r"×\s*\d+\s*/\s*×?\s*\d+|每[^|]{0,12}×|0\s*[~～\-]\s*\d+\s*[根档级]",
    re.I,
)
FAN_KFT_ASSIGN = re.compile(r"`?(kFT\w+)\s*=\s*(\d+)`?", re.I)
# 探针：明细行数达到该阈值且全落 next、common 为 0 → 整表错段
FAN_COMMON_UNUSED_MIN = 8
FLOW_OPEN_CONST = re.compile(
    r"(?:墩位|翻财神).{0,24}(?:待确认|参数化预留|细则待确认)|"
    r"(?:待确认|参数化预留|细则待确认).{0,24}(?:墩位|翻财神)",
    re.I,
)
SPEC_ID_RE = re.compile(r"\b([A-Z]+)-(\d{3,4})\b")
SPEC_RANGE_RE = re.compile(
    r"\b([A-Z]+)-(\d{3,4})\s*[~～\-–—…]\s*(\d{3,4})\b"
)
SPEC_TRACE_HEAD = re.compile(
    r"#{1,4}\s*附录\s*[·•.\s]*SPEC\s*追溯|#{1,4}\s*1\.2\s*SPEC\s*追溯",
    re.I,
)
HARD_SPEC_PREFIXES = ("CFG", "BASE", "FLOW", "OP", "FAN", "HU", "SETTLE")
CFG_KEY_ROW_RE = re.compile(
    r"\|\s*`([a-z][a-z0-9_]*)`\s*\|",
)
PROTO_FIELD_RE = re.compile(
    r"^\s*(?:optional|required|repeated)?\s*"
    r"(?:bool|int32|int64|uint32|uint64|string|bytes|float|double|"
    r"[A-Za-z_][\w.]*)\s+([a-z][a-z0-9_]*)\s*=\s*\d+",
    re.M,
)
MSG_TOKEN_RE = re.compile(r"\bMsg[A-Za-z][A-Za-z0-9]*\b")
FIXED_CFG_EXEMPT = re.compile(
    r"固定启用|无缺省开关|不进\s*MsgGameConfig|无\s*proto\s*字段",
    re.I,
)
BASELINE_IS_CFG = {
    "is_guo_shou_hu",
    "is_guo_shou_pung",
    "is_2_bei_qi_hu",
    "is_guo_shou_jia_fan_hu",
}
PROTO_BOOL_FIELD_RE = re.compile(
    r"^\s*(?:optional|required|repeated)?\s*bool\s+([a-z][a-z0-9_]*)\s*=\s*\d+",
    re.M,
)
KEEP_TABLE_HEAD = re.compile(r"不得丢")
KEEP_ROW_RE = re.compile(
    r"^\|\s*`?((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d{3})`?\s*\|\s*([^|]+)\|\s*([^|]+)\|",
    re.M,
)
KEEP_TOKEN_SPLIT = re.compile(r"[\s、，,/；;]+")
HLD_HEADING_RE = re.compile(r"^(#{2,4})\s+(\d+(?:\.\d+)*)\b", re.M)


def _section_slice(text: str, start_pat: re.Pattern, end_pats: list[re.Pattern]) -> str:
    m = start_pat.search(text)
    if not m:
        return ""
    start = m.start()
    end = len(text)
    for ep in end_pats:
        nm = ep.search(text, m.end())
        if nm and nm.start() < end:
            end = nm.start()
    return text[start:end]


def _proto_messages(module_dir: Path) -> Set[str]:
    names: Set[str] = set()
    proto_dir = module_dir / "protocol"
    if not proto_dir.is_dir():
        return names
    for fp in proto_dir.glob("*.proto"):
        text = fp.read_text(encoding="utf-8", errors="replace")
        names.update(MESSAGE_DEF_RE.findall(text))
    return names


def _expand_spec_ids(text: str) -> Set[str]:
    """Collect SPEC ids from literals and PREFIX-NNN~MMM ranges."""
    out: Set[str] = set()
    for m in SPEC_RANGE_RE.finditer(text):
        pref, a, b = m.group(1), int(m.group(2)), int(m.group(3))
        if pref not in HARD_SPEC_PREFIXES:
            continue
        lo, hi = (a, b) if a <= b else (b, a)
        # guard absurd ranges
        if hi - lo > 200:
            continue
        width = len(m.group(2))
        for n in range(lo, hi + 1):
            out.add("%s-%s" % (pref, str(n).zfill(width)))
    for m in SPEC_ID_RE.finditer(text):
        pref, num = m.group(1), m.group(2)
        if pref in HARD_SPEC_PREFIXES:
            out.add("%s-%s" % (pref, num))
    return out


def _spec_index_needed(module_dir: Path) -> Set[str]:
    index_path = module_dir / "spec_index.md"
    if not index_path.is_file():
        return set()
    text = index_path.read_text(encoding="utf-8", errors="replace")
    needed: Set[str] = set()
    for m in SPEC_ID_RE.finditer(text):
        pref, num = m.group(1), m.group(2)
        if pref in HARD_SPEC_PREFIXES:
            needed.add("%s-%s" % (pref, num))
    return needed


def _msg_game_config_fields(module_dir: Path) -> Set[str]:
    proto_dir = module_dir / "protocol"
    if not proto_dir.is_dir():
        return set()
    fields: Set[str] = set()
    for fp in proto_dir.glob("*.proto"):
        text = fp.read_text(encoding="utf-8", errors="replace")
        m = re.search(
            r"message\s+MsgGameConfig\s*\{([\s\S]*?)\n\}",
            text,
        )
        if not m:
            continue
        body = m.group(1)
        # trim nested enums/messages roughly: stop at nested message
        body = re.split(r"\n\s*message\s+", body, maxsplit=1)[0]
        fields.update(PROTO_FIELD_RE.findall(body))
    return fields


def _msg_game_config_bool_fields(module_dir: Path) -> Set[str]:
    proto_dir = module_dir / "protocol"
    if not proto_dir.is_dir():
        return set()
    fields: Set[str] = set()
    for fp in proto_dir.glob("*.proto"):
        text = fp.read_text(encoding="utf-8", errors="replace")
        m = re.search(
            r"message\s+MsgGameConfig\s*\{([\s\S]*?)\n\}",
            text,
        )
        if not m:
            continue
        body = re.split(r"\n\s*message\s+", m.group(1), maxsplit=1)[0]
        fields.update(PROTO_BOOL_FIELD_RE.findall(body))
    return fields


def check_cfg_bool_is_prefix(module_dir: Path, label: str) -> List[str]:
    """新 bool 默认不带 is_，除非 fw-mah-config 基线已有该长名。"""
    bad = sorted(
        f
        for f in _msg_game_config_bool_fields(module_dir)
        if f.startswith("is_") and f not in BASELINE_IS_CFG
    )
    if not bad:
        return []
    return [
        "%s: MsgGameConfig new bool(s) use is_ prefix %s — drop is_ "
        "(keep baseline is_guo_shou_* / is_2_bei_qi_hu only; rules 命名规范)"
        % (label, ", ".join(bad[:8]))
    ]


def check_msg_mid_state_alias(module_dir: Path, label: str) -> List[str]:
    """D 类快照袋标准名 MsgGameState，禁止另起 MsgMidState。"""
    msgs = _proto_messages(module_dir)
    if "MsgMidState" not in msgs:
        return []
    return [
        "%s: protocol defines MsgMidState — D-class snapshot must be "
        "MsgGameState (fw-mah-mid-state-short §2)" % label
    ]


def _hld_cfg_keys(sec_cfg: str) -> List[Tuple[str, str]]:
    """Return list of (key, row_text) from §3.1."""
    rows: List[Tuple[str, str]] = []
    for raw in sec_cfg.splitlines():
        s = raw.strip()
        if not s.startswith("|") or re.match(r"^\|\s*-+", s):
            continue
        # 表头（勿用全文搜 JSON：数据行「逻辑读 JSON」会误伤）
        if re.search(r"JSON\s*字段名|字段名\s*\|", s):
            continue
        m = CFG_KEY_ROW_RE.match(s)
        if not m:
            continue
        key = m.group(1)
        if key in ("json", "field", "field_name"):
            continue
        rows.append((key, s))
    return rows

def _freeze_msg_basenames(freeze_blob: str) -> Set[str]:
    names: Set[str] = set()
    for m in FREEZE_MSG_RE.finditer(freeze_blob):
        names.add(m.group(2))
    # also bare `MsgXxx` in freeze table cells
    for m in MSG_TOKEN_RE.finditer(freeze_blob):
        names.add(m.group(0))
    return names


def parse_delta_keep_facts(text: str) -> List[Tuple[str, str, List[str]]]:
    """Parse only the `### 不得丢` table (not 对照表). Rows: SPEC | 落点 | 事实."""
    hm = KEEP_TABLE_HEAD.search(text)
    if not hm:
        return []
    rest = text[hm.start() :]
    nxt = re.search(r"\n##\s+", rest[1:])
    blob = rest if nxt is None else rest[: nxt.start() + 1]
    rows: List[Tuple[str, str, List[str]]] = []
    for m in KEEP_ROW_RE.finditer(blob):
        spec = m.group(1).strip()
        anchor = m.group(2).strip().lstrip("§").strip()
        raw = m.group(3).strip()
        tokens = [t for t in KEEP_TOKEN_SPLIT.split(raw) if t]
        if spec and tokens:
            rows.append((spec, anchor, tokens))
    return rows


def _hld_anchor_blob(text: str, anchor: str) -> str:
    """Slice hld from heading matching `5` / `5.4.3` to the next same-or-higher heading."""
    want = (anchor or "").lstrip("§").strip()
    if not want:
        return text
    found = None
    for m in HLD_HEADING_RE.finditer(text):
        if m.group(2) == want:
            found = m
            break
    if found is None:
        return ""
    level = len(found.group(1))
    end = len(text)
    for m in HLD_HEADING_RE.finditer(text, found.end()):
        if len(m.group(1)) <= level:
            end = m.start()
            break
    return text[found.start() : end]


def _is_design_keep_anchor(anchor: str) -> bool:
    """`M-flow` / `design/server/M-*.md` 由详设闸门验，hld 闸门跳过。"""
    a = (anchor or "").lstrip("§").strip()
    return bool(re.match(r"(?i)M-[\w-]+$", a)) or a.startswith("design/")


WIRE_ENUM_FACTS = frozenset({"score_type"})
PROTO_SCORE_TYPE_FIELD = re.compile(
    r"^\s*(?:optional\s+|repeated\s+)?"
    r"(?:int32|int64|sint32|sint64|uint32|uint64)\s+score_type\s*=",
    re.M,
)
SCORE_TYPE_ASSIGN_RE = re.compile(r"\bk(?:St|ScoreFlow)\w*\s*=\s*\d+")


def _proto_message_bodies(text: str) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for m in MESSAGE_DEF_RE.finditer(text):
        brace = text.find("{", m.end() - 1)
        if brace < 0:
            continue
        depth = 0
        i = brace
        while i < len(text):
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    out.append((m.group(1), text[brace : i + 1]))
                    break
            i += 1
    return out


def parse_proto_score_type_messages(text: str) -> List[str]:
    """message names whose body declares an int `score_type` field."""
    names: List[str] = []
    for name, body in _proto_message_bodies(text):
        if PROTO_SCORE_TYPE_FIELD.search(body):
            names.append(name)
    return names


def _proto_score_type_messages(module_dir: Path) -> List[str]:
    proto_dir = module_dir / "protocol"
    if not proto_dir.is_dir():
        return []
    seen: List[str] = []
    for fp in sorted(proto_dir.glob("*.proto")):
        blob = fp.read_text(encoding="utf-8", errors="replace")
        for name in parse_proto_score_type_messages(blob):
            if name not in seen:
                seen.append(name)
    return seen


def check_keep_wire_enum_layer(
    rows: List[Tuple[str, str, List[str]]],
) -> List[str]:
    """线上 int 枚举（score_type）不得丢落点必须是 hld §3.2，禁止甩给 M-*。"""
    errs: List[str] = []
    for spec, anchor, tokens in rows:
        low = {t.lower() for t in tokens}
        if not (low & WIRE_ENUM_FACTS):
            continue
        a = (anchor or "").lstrip("§").strip()
        if a != "3.2" and not a.startswith("3.2"):
            errs.append(
                "DA_KEEP_LAYER: %s score_type must land §3.2, got %s"
                % (spec, anchor or "?")
            )
    return errs


def check_score_type_enum(
    hld: str, has_proto_field: bool, label: str = "hld.md"
) -> List[str]:
    """proto 有 score_type 则 §3.2 必须写出 kSt*/kScoreFlow*=N（≥2）。"""
    if not has_proto_field:
        return []
    blob = _hld_anchor_blob(hld, "3.2")
    scan = blob if blob else ""
    assigns = SCORE_TYPE_ASSIGN_RE.findall(scan)
    if len(assigns) >= 2:
        return []
    return [
        "%s: DA_SCORE_TYPE_ENUM: proto has score_type but §3.2 missing "
        "kSt*/kScoreFlow* = N (≥2); forbid 见 *_define.h as the only freeze"
        % label
    ]


def check_frozen_score_msgs_in_seq(
    freeze_names: Set[str],
    seq_blob: str,
    score_msgs: List[str],
    label: str,
) -> List[str]:
    """带 score_type 的袋须进 §4.1；有时序图则必须画出（freeze ⊇ 时序）。"""
    if not score_msgs:
        return []
    errs: List[str] = []
    for msg in score_msgs:
        if msg not in freeze_names:
            errs.append(
                "%s: DA_SCORE_FLOW_SEQ: proto message %s has score_type "
                "but §4.1 freeze omits it"
                % (label, msg)
            )
            continue
        if seq_blob and msg not in seq_blob:
            errs.append(
                "%s: DA_SCORE_FLOW_SEQ: §4.1 freezes %s (score_type bag) "
                "but §5.3 mermaid omits it"
                % (label, msg)
            )
    return errs


def check_delta_keep_facts(
    hld: str, rows: List[Tuple[str, str, List[str]]]
) -> List[str]:
    errs: List[str] = check_keep_wire_enum_layer(rows)
    for spec, anchor, tokens in rows:
        if _is_design_keep_anchor(anchor):
            continue
        blob = _hld_anchor_blob(hld, anchor) if anchor else hld
        if not blob:
            errs.append(
                "不得丢 %s: hld missing section §%s" % (spec, anchor or "?")
            )
            continue
        missing = [t for t in tokens if t not in blob]
        if missing:
            errs.append(
                "不得丢 %s §%s missing %s"
                % (spec, anchor or "all", "、".join(missing))
            )
    return errs


def _load_delta_keep_facts(module_dir: Path) -> List[Tuple[str, str, List[str]]]:
    runtime = module_dir / "runtime"
    if not runtime.is_dir():
        return []
    rows: List[Tuple[str, str, List[str]]] = []
    for fp in sorted(runtime.glob("delta_*.md")):
        rows.extend(
            parse_delta_keep_facts(fp.read_text(encoding="utf-8", errors="replace"))
        )
    return rows


def _fan_detail_rows(detail_blob: str) -> Iterable[Tuple[str, str, str, str]]:
    for m in FAN_DETAIL_FOUR.finditer(detail_blob):
        fan_id, enum_cell, name_cell, mult_cell = (
            m.group(1),
            m.group(2).strip(),
            m.group(3).strip(),
            m.group(4).strip(),
        )
        if re.search(r"^枚举$|^名称$", enum_cell) or fan_id.upper() == "FAN-XXX":
            continue
        if re.search(r"^名称$|^倍数$", name_cell):
            continue
        yield fan_id, enum_cell, name_cell, mult_cell


def check_fan_multitier_rows(detail_blob: str, label: str) -> List[str]:
    """多档倍必须拆行；有 kFT 也不过（rules §6 一行一倍率）。"""
    errs: List[str] = []
    for fan_id, _enum, _name, mult_cell in _fan_detail_rows(detail_blob):
        if not FAN_MULTITIER_MULT.search(mult_cell):
            continue
        errs.append(
            "%s: DA_FAN_DISPLAY_BYPASS: %s has multi-tier mult %r; "
            "split one row per multiplier + kFT… "
            "(rules §6 一行一倍率 / RC-FAN-WELD)"
            % (label, fan_id, mult_cell[:32])
        )
    return errs


def _layer_for_id(nid: int, layers: Iterable[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for layer in layers:
        try:
            begin, end = int(layer["begin"]), int(layer["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if begin <= nid <= end:
            return layer
    return None


def _longest_prefix(name: str, layers: Iterable[Dict[str, Any]]) -> str:
    hits = [
        str(layer.get("prefix") or "")
        for layer in layers
        if str(layer.get("prefix") or "")
        and name.lower().startswith(str(layer.get("prefix")).lower())
    ]
    return max(hits, key=len) if hits else ""


def check_fan_id_segments(
    detail_blob: str,
    layers: Iterable[Dict[str, Any]],
    label: str,
) -> List[str]:
    """kFT…=N 须落登记段且前缀对齐；common+next 并存时禁整表只占 next。"""
    layer_list = [dict(x) for x in layers if isinstance(x, dict)]
    if not layer_list:
        return []
    errs: List[str] = []
    n_common = 0
    n_next = 0
    has_common = any(str(x.get("layer") or "").lower() == "common" for x in layer_list)
    has_next = any(str(x.get("layer") or "").lower() == "next" for x in layer_list)
    for fan_id, enum_cell, _name, _mult in _fan_detail_rows(detail_blob):
        m = FAN_KFT_ASSIGN.search(enum_cell)
        if not m:
            continue
        name, nid = m.group(1), int(m.group(2))
        layer = _layer_for_id(nid, layer_list)
        if layer is None:
            errs.append(
                "%s: DA_FAN_ID_SEGMENT: %s %s=%d not in this series "
                "id_registry fantype range (rules §6)"
                % (label, fan_id, name, nid)
            )
            continue
        want = str(layer.get("prefix") or "")
        got = _longest_prefix(name, layer_list)
        if want and got.lower() != want.lower():
            errs.append(
                "%s: DA_FAN_ID_SEGMENT: %s %s=%d prefix %s does not match "
                "layer %s (%s) (rules §6)"
                % (label, fan_id, name, nid, got or name, layer.get("layer"), want)
            )
        layer_name = str(layer.get("layer") or "").lower()
        if layer_name == "common":
            n_common += 1
        elif layer_name == "next":
            n_next += 1
    if (
        has_common
        and has_next
        and n_common == 0
        and n_next >= FAN_COMMON_UNUSED_MIN
    ):
        errs.append(
            "%s: DA_FAN_ID_SEGMENT: %d kFT rows all in next, common unused; "
            "series-shared fans belong in common segment (fantype-short §6 / rules §6)"
            % (label, n_next)
        )
    return errs


def _default_id_registry() -> Path:
    profile = Path(__file__).resolve().parents[2]
    laned = profile / "code-implement" / "series" / "server" / "id_registry.yaml"
    if laned.is_file():
        return laned
    return profile / "code-implement" / "series" / "id_registry.yaml"


def load_fantype_layers(
    series: str, registry_path: Path | None = None
) -> List[Dict[str, Any]]:
    if yaml is None or not series:
        return []
    path = registry_path or _default_id_registry()
    if not path.is_file():
        return []
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return []
    raw = ((data.get("fantype") or {}).get(series.strip().lower())) or []
    out: List[Dict[str, Any]] = []
    if not isinstance(raw, list):
        return []
    for item in raw:
        if not isinstance(item, dict):
            continue
        if item.get("prefix") is None or item.get("begin") is None:
            continue
        out.append(item)
    return out


def infer_series_from_module_dir(module_dir: Path) -> Optional[str]:
    """从 protocol/*_protocol.proto 文件名推断系列短码（无玩法字面）。"""
    proto_dir = module_dir / "protocol"
    if not proto_dir.is_dir():
        return None
    stems = [
        n.name[: -len("_protocol.proto")]
        for n in proto_dir.iterdir()
        if n.name.endswith("_protocol.proto")
    ]
    if not stems:
        return None
    if len(stems) == 1:
        return stems[0].lower()
    stems.sort(key=len)
    return stems[0].lower()


def check_hld(
    text: str,
    label: str,
    module_dir: Path | None = None,
    series: str | None = None,
) -> List[str]:
    errs: List[str] = []
    if not MSG_FREEZE.search(text):
        errs.append("%s: missing §4.1 消息冻结表（协议清单）" % label)
    elif not XYID_ROW.search(text):
        errs.append("%s: 消息冻结表无 XYID 数据行" % label)
    if not CFG_FREEZE.search(text):
        errs.append("%s: missing §3.1 配置 key 冻结表" % label)
    if not FLOW.search(text):
        errs.append("%s: missing §5 打牌流程" % label)
    if not MERMAID.search(text):
        errs.append("%s: missing mermaid in hld" % label)
    if not SEC_TILES.search(text):
        errs.append("%s: missing §2 基础牌张" % label)
    if not SEC_FAN.search(text):
        errs.append("%s: missing §6 番型设计" % label)
    if not SEC_DATA.search(text):
        errs.append("%s: missing §7 数据源相关设计" % label)
    if not PROTO_BODY.search(text) and not re.search(
        r"```\s*protobuf[\s\S]{0,80}package\s+\w+_protocol",
        text,
        re.I,
    ):
        # 专属 proto 正文：有 protobuf 代码块且含 package *_protocol 即过
        if not re.search(r"```\s*protobuf", text, re.I):
            errs.append(
                "%s: missing §4.2.3 游戏专属 proto 正文"
                " (must paste protobuf body)" % label
            )
    if NO_IMPL.search(text) and "CreateStep" in text:
        errs.append(
            "%s: hld looks like server impl (CreateStep/IsFanType); "
            "keep shared contract only" % label
        )

    sec_msg = _section_slice(
        text,
        re.compile(
            r"#{1,4}\s*4\.1|#{1,4}\s*1\.1|消息冻结|协议清单",
            re.I,
        ),
        [
            re.compile(r"#{1,4}\s*4\.2", re.I),
            re.compile(r"#{1,4}\s*1\.2", re.I),
            re.compile(r"#{1,4}\s*[235][\.\s]", re.I),
            re.compile(r"配置\s*key\s*冻结|基础牌张|打牌完整", re.I),
        ],
    )
    scan = sec_msg or text
    pj = PARALLEL_JOKER_NAME.findall(scan)
    if pj:
        errs.append(
            "%s: §4.1 freezes parallel joker msg %s; "
            "use lml_protocol.MsgJoker / MLXY_JOKER only (proto-short §0.1)"
            % (label, ", ".join(sorted(set(pj))))
        )
    if PARALLEL_JOKER_NAME.search(scan) and MSG_JOKER.search(scan):
        errs.append(
            "%s: §4.1 lists both MsgJoker and FanCaiShen/Unveil parallel; "
            "drop the parallel row" % label
        )

    for m in BAD_GAME_PKG_RE.finditer(text):
        stem = m.group(1).lower()
        if len(stem) > 6:
            errs.append(
                "%s: uses long package/stem %s_protocol; "
                "prefer short game under series (std/base/≤4-letter)"
                % (label, stem)
            )
            break

    # Relink/Config/结算落痕：全文匹配（可写在 §4 或 §5.4）
    if FREEZE_MSG_RE.search(scan):
        non_lml = [
            fm.group(2)
            for fm in FREEZE_MSG_RE.finditer(scan)
            if not fm.group(1).startswith("lml_")
        ]
        if any(
            re.search(r"RelinkOnAction|GameState|game_state", n, re.I) for n in non_lml
        ) or RELINK_NOTE.search(text):
            if not RELINK_NOTE.search(text):
                errs.append(
                    "%s: missing note that Relink carries mid-state "
                    "(§4/§5.4; proto-short 重连行牌中态)" % label
                )
        if any(re.search(r"GameConfig", n, re.I) for n in non_lml):
            if not CONFIG_RELINK_NOTE.search(text):
                errs.append(
                    "%s: missing note that Relink restores GameConfig "
                    "(§4/§5.4; proto-short 创房/规则快照)" % label
                )
        if any(re.search(r"Settle", n, re.I) for n in non_lml):
            if not SETTLE_MAIN_NOTE.search(text):
                errs.append(
                    "%s: missing note naming single settle-extension bag "
                    "(§4/§5.4; proto-short 结算单袋多模块)" % label
                )
        if any(re.search(r"Notify|Float|Tan|GenZhuang", n, re.I) for n in non_lml):
            if not LIVE_MID_NOTE.search(text):
                errs.append(
                    "%s: mid-state live path should prefer ① "
                    "ActionNotify/NotifyInfo (proto-short 行牌中态); "
                    "note it in §4/§5.4 or drop parallel ③ Notify" % label
                )

    if module_dir is not None:
        proto_msgs = _proto_messages(module_dir)
        if proto_msgs:
            for fm in FREEZE_MSG_RE.finditer(scan):
                pkg, msg = fm.group(1), fm.group(2)
                if pkg.startswith("lml_"):
                    continue
                if msg not in proto_msgs:
                    errs.append(
                        "%s: §4.1 freezes %s.%s but no message %s in "
                        "protocol/*.proto (names must match exactly)"
                        % (label, pkg, msg, msg)
                    )

    # §5 打牌流程（勿把 #{1,4}\s*3 放在 | 左侧，会先命中 §3 配置章）
    sec_flow = _section_slice(
        text,
        re.compile(r"打牌完整流程|#{1,4}\s*5[\.\s]", re.I),
        [
            re.compile(r"#{1,4}\s*6[\.\s]", re.I),
            re.compile(r"番型设计", re.I),
        ],
    )
    if not sec_flow:
        # 兼容旧四章 hld：流程在 §3
        sec_flow = _section_slice(
            text,
            re.compile(r"#{1,4}\s*3[\.\s].{0,20}打牌|#{1,4}\s*3\.2", re.I),
            [re.compile(r"#{1,4}\s*4[\.\s]", re.I)],
        ) or text
    mermaid_blocks = re.findall(r"```\s*mermaid\s*([\s\S]*?)```", sec_flow, re.I)
    seq_blob = "\n".join(mermaid_blocks) if mermaid_blocks else sec_flow
    flow_scan = sec_flow + "\n" + seq_blob
    if ENDGAME_AS_MATCH_ONLY.search(flow_scan):
        errs.append(
            "%s: MsgEndGame labeled as 大结算/整场-only — must mean "
            "当局（牌局）结束 (HC-A9 / fw-mah-flow §4)" % label
        )
    if ENDGAME_ON_MID_HU.search(seq_blob):
        errs.append(
            "%s: §5 sequence puts MsgEndGame under 中途胡/胡事件 — "
            "hu event uses MsgHuEx; EndGame only when CheckIsEndGame "
            "(HC-A9 / fw-mah-flow §4)" % label
        )
    if ENDGAME_FORBIDDEN_AT_ROUND.search(flow_scan):
        errs.append(
            "%s: forbids MsgEndGame at 小局/当局结束 — outdated; "
            "MsgEndGame IS round end (HC-A9)" % label
        )
    # Result 内序：MsgRoundSettle 须早于 MsgEndGame（同局均出现时）
    rs_m = re.search(r"MsgRoundSettle\b", seq_blob)
    eg_m = re.search(r"MsgEndGame\b", seq_blob)
    if rs_m and eg_m and eg_m.start() < rs_m.start():
        errs.append(
            "%s: §5 sequence has MsgEndGame before MsgRoundSettle — "
            "Result order is settle bag then EndGame tail (HC-A9 / fw-mah-flow §4.1)"
            % label
        )
    if ZHUANG_AFTER_ROUND_END.search(flow_scan):
        errs.append(
            "%s: §5 puts Zhuang/轮庄 after RoundSettle/EndGame as next stage — "
            "ZhuangStep belongs to opening chain; next_zhuang applies next round "
            "(HC-A9 / fw-mah-logic-short §6c)" % label
        )

    # 手牌依赖阶段序：MsgHuanZhang* / MsgDingQue* 不得早于 MsgTakeFirst（探针 · HC-A6）
    if mermaid_blocks:
        tf = re.search(r"MsgTakeFirst\b", seq_blob)
        hand_dep = list(
            re.finditer(r"Msg(?:HuanZhang|DingQue)(?:Power|C|End)?\b", seq_blob)
        )
        if tf and hand_dep:
            first_dep = min(m.start() for m in hand_dep)
            if first_dep < tf.start():
                errs.append(
                    "%s: §5.3 places MsgHuanZhang*/MsgDingQue* before "
                    "MsgTakeFirst — hand-dependent stages must follow "
                    "hand deal (HC-A6 / fw-mah-flow §3)" % label
                )
        # 总览链文字：禁止「HuanZhang → TakeFirst」类逆序
        if re.search(
            r"(?:HuanZhang|DingQue)\s*→\s*TakeFirst|"
            r"换张\s*→\s*发牌|"
            r"定缺\s*→\s*发牌",
            sec_flow,
        ):
            errs.append(
                "%s: §5 overview/migration implies hand-dependent stage "
                "before TakeFirst (HC-A6 / fw-mah-flow §3)" % label
            )

    # Relink 骨架必须进 §4.1 冻结表（有 RelinkOn* 时）
    if RELINK_ON_FREEZE.search(scan):
        missing_sk = [n for n in RELINK_SKELETON if n not in scan]
        if missing_sk:
            errs.append(
                "%s: §4.1 freezes RelinkOn* but missing skeleton rows %s "
                "(MsgPlayerMah/MsgOutMah/MsgTurnData; rules §4)"
                % (label, ",".join(missing_sk))
            )

    # §5.3 行牌分支：碰/杠/胡/过
    if mermaid_blocks:
        miss_seq = []
        if not SEQ_PUNG.search(seq_blob):
            miss_seq.append("MsgPungC")
        if not SEQ_KONG.search(seq_blob):
            miss_seq.append("MsgKongC")
        if not SEQ_HU.search(seq_blob):
            miss_seq.append("MsgHuC")
        if not SEQ_CANCEL.search(seq_blob):
            miss_seq.append("MsgCancel")
        if miss_seq:
            errs.append(
                "%s: §5.3 mermaid missing action branches %s "
                "(need alt 碰/杠/胡/过; rules §5)"
                % (label, ",".join(miss_seq))
            )

    # §6：禁止区间行；枚举列须本阶段分配 kFT…=数值（附加项可 —）
    sec_fan = _section_slice(
        text,
        re.compile(r"#{1,4}\s*6[\.\s]|番型设计", re.I),
        [
            re.compile(r"#{1,4}\s*7[\.\s]", re.I),
            re.compile(r"数据源相关", re.I),
        ],
    ) or ""
    fan_blob = sec_fan or text
    if FAN_RANGE_ROW.search(fan_blob):
        errs.append(
            "%s: §6 uses FAN-a~b range rows; expand to one FAN-xxx per "
            "multiplier fan (rules §6)" % label
        )
    if SEC_FAN.search(text) and not FAN_ID_NOTE.search(fan_blob):
        errs.append(
            "%s: §6 must note FAN-xxx=需求编号 and *_fan_type.h enum/IDs "
            "allocated+frozen in design-arch (id_registry; detail consumes only) "
            "(rules §6)" % label
        )
    # 只扫 §6.2/§6.3 明细表（跳过 §6.1 元规则叙述里偶发的 FAN-xxx）
    sec_fan_detail = ""
    for sub in (
        _section_slice(
            fan_blob,
            re.compile(r"#{1,4}\s*6\.2|基础番型明细", re.I),
            [
                re.compile(r"#{1,4}\s*6\.3", re.I),
                re.compile(r"叠加番型明细", re.I),
            ],
        ),
        _section_slice(
            fan_blob,
            re.compile(r"#{1,4}\s*6\.3|叠加番型明细", re.I),
            [
                re.compile(r"#{1,4}\s*6\.4", re.I),
                re.compile(r"互斥\s*/\s*叠加", re.I),
            ],
        ),
    ):
        if sub:
            sec_fan_detail += "\n" + sub
    detail_blob = sec_fan_detail or fan_blob
    bad_enum: List[str] = []
    ok_kft = 0
    for m in FAN_DETAIL_ROW.finditer(detail_blob):
        fan_id, enum_cell = m.group(1), m.group(2).strip()
        # 跳过表头
        if re.search(r"^枚举$", enum_cell) or fan_id.upper() == "FAN-XXX":
            continue
        if FAN_ENUM_PLACEHOLDER.search(enum_cell):
            bad_enum.append("%s=%s" % (fan_id, enum_cell[:24]))
            continue
        if not FAN_ENUM_OK.match(enum_cell):
            bad_enum.append("%s=%s" % (fan_id, enum_cell[:24]))
            continue
        if re.search(r"kFT\w+", enum_cell, re.I):
            ok_kft += 1
    if bad_enum:
        errs.append(
            "%s: §6.2/§6.3 enum column invalid/placeholder for %s; "
            "need `kFT…=NNNN` or `—` (rules §6)"
            % (label, ", ".join(bad_enum[:8]))
        )
    elif SEC_FAN.search(text) and ok_kft == 0 and FAN_DETAIL_ROW.search(detail_blob):
        errs.append(
            "%s: §6.2/§6.3 has FAN rows but no kFT… enum allocated "
            "(rules §6; assign in design-arch)" % label
        )

    # §6 注册语义：Path A/B + 展示向叠乘→fan_ids（RC-FAN-WELD）
    if SEC_FAN.search(text):
        if not (FAN_PATH_NOTE.search(fan_blob) and FAN_PATH_B_NOTE.search(fan_blob)):
            errs.append(
                "%s: §6 must note Path A (AddFan/IsFanType*) and Path B "
                "(TestFan compose) (rules §6 注册语义)" % label
            )
        if not (
            FAN_IDS_BAG_NOTE.search(fan_blob) and FAN_DISPLAY_RULE_NOTE.search(fan_blob)
        ):
            errs.append(
                "%s: §6 must note MsgHuEx.fan_ids + 展示向叠乘必须番型化 "
                "(forbid bypass bag for client-displayed mult; rules §6 / RC-FAN-WELD)"
                % label
            )
        if not FAN_LAYER_SOURCE_NOTE.search(fan_blob):
            errs.append(
                "%s: DA_FAN_LAYER_SOURCE: §6.1 must state 叠加入桶=操作/流程或外部环境、"
                "手牌可推断→基础番 (fw-mah-fan §2 / rules §6); "
                "do not use 「能否相乘」as stack bucket criterion" % label
            )
        if not FAN_SELECT_ALL_NOTE.search(fan_blob):
            errs.append(
                "%s: DA_FAN_SELECT_ALL: §6.1 must state 先收集全部命中番再按互斥表裁剪 "
                "(fw-mah-fan §2.1 / rules §6); not 「基础桶默认只留一个」" % label
            )
        if FAN_BASE_MUTEX_FALLACY.search(fan_blob):
            errs.append(
                "%s: DA_FAN_BASE_MUTEX_FALLACY: §6 still says 基础两两互斥只留1个 / "
                "唯一基础×Π叠加 — replace with 先全选再互斥 "
                "(fw-mah-fan §2.1 / rules §6)" % label
            )
        # §6.3 明细：手牌可推断番名不得进叠加表
        sec_stack_only = _section_slice(
            fan_blob,
            re.compile(r"#{1,4}\s*6\.3|叠加番型明细", re.I),
            [
                re.compile(r"#{1,4}\s*6\.4", re.I),
                re.compile(r"互斥\s*/\s*叠加", re.I),
            ],
        ) or ""
        bad_stack_hand: List[str] = []
        for m in FAN_DETAIL_FOUR.finditer(sec_stack_only):
            fan_id, enum_cell, name_cell, _mult = (
                m.group(1),
                m.group(2).strip(),
                m.group(3).strip(),
                m.group(4).strip(),
            )
            if re.search(r"^枚举$|^名称$", enum_cell) or fan_id.upper() == "FAN-XXX":
                continue
            if re.search(r"^名称$", name_cell):
                continue
            hit = FAN_HAND_INFERABLE_NAME.search(name_cell)
            if hit:
                bad_stack_hand.append("%s(%s)" % (fan_id, hit.group(0)))
        if bad_stack_hand:
            errs.append(
                "%s: DA_FAN_LAYER_SOURCE: §6.3 stacking table has hand-inferable "
                "fan(s) %s — move to §6.2 基础; §6.3 only 操作/外部 "
                "(fw-mah-fan §2 / rules §6)"
                % (label, ", ".join(bad_stack_hand[:10]))
            )
        if FAN_DISPLAY_BYPASS_BLOB.search(fan_blob):
            errs.append(
                "%s: DA_FAN_DISPLAY_BYPASS: §6 routes client-display mult to "
                "extra bag / empty fan_ids — display mult needs kFT rows in "
                "fan_ids (fantype-short §9 / RC-FAN-WELD / rules §6)"
                % label
            )
        # 明细行：倍数格多档并列 → FAIL（有 kFT 也红；一行一倍率）
        errs.extend(check_fan_multitier_rows(detail_blob, label))
        series_key = (series or "").strip().lower()
        if not series_key and module_dir is not None:
            series_key = infer_series_from_module_dir(module_dir) or ""
        layers = load_fantype_layers(series_key) if series_key else []
        if layers:
            errs.extend(check_fan_id_segments(detail_blob, layers, label))

    # §3.1 兜底须带权威出处（同行或相邻说明）
    sec_cfg = _section_slice(
        text,
        re.compile(r"#{1,4}\s*3\.1|配置\s*key\s*冻结|字段清单", re.I),
        [
            re.compile(r"#{1,4}\s*3\.2", re.I),
            re.compile(r"取值宏|配置约束", re.I),
        ],
    ) or ""
    fallback_rows = 0
    orphan_fallback = 0
    for raw in (sec_cfg or text).splitlines():
        if "兜底" not in raw or not raw.strip().startswith("|"):
            continue
        if re.match(r"^\|\s*-+", raw.strip()):
            continue
        fallback_rows += 1
        if not DEFAULT_AUTHORITY.search(raw):
            orphan_fallback += 1
    if orphan_fallback > 0:
        errs.append(
            "%s: §3.1 has %d 「兜底」row(s) without authority "
            "(产品拍板/创房确认表/工程默认/金币场固定…) (rules §3)"
            % (label, orphan_fallback)
        )

    # 待确认/参数化预留 → 必须有未决表
    open_sec = _section_slice(
        text,
        OPEN_ISSUE_SECTION,
        [
            re.compile(r"#{1,4}\s*4[\.\s]", re.I),
            re.compile(r"协议设计", re.I),
        ],
    )
    # 统计未决标记时排除未决表自身，避免循环计数
    body_wo_open = text
    if open_sec:
        body_wo_open = text.replace(open_sec, "\n", 1)
    open_hits = OPEN_ISSUE_MARK.findall(body_wo_open)
    if open_hits:
        if not OPEN_ISSUE_SECTION.search(text):
            errs.append(
                "%s: has 待确认/参数化预留 (%d) but missing "
                "`### 3.5 未决与参数化预留` section (rules §3)"
                % (label, len(open_hits))
            )
        else:
            open_blob = open_sec or ""
            if not OPEN_ISSUE_DOWNSTREAM.search(open_blob):
                errs.append(
                    "%s: §3.5 未决表 missing 下游可否进详设 "
                    "(可·带兜底 / 否·blocked) (rules §3)" % label
                )
            # 未决表数据行数应覆盖标记（至少不少于标记去重粗量）
            open_rows = 0
            for raw in open_blob.splitlines():
                s = raw.strip()
                if not s.startswith("|") or re.match(r"^\|\s*-+", s):
                    continue
                if re.search(r"出现位置|下游可否|临时口径|^\|\s*项\s*\|", s):
                    continue
                open_rows += 1
            if open_rows < min(3, len(open_hits)):
                errs.append(
                    "%s: §3.5 未决表 too thin (%d rows) for %d open-issue "
                    "marks; list each pending item (rules §3)"
                    % (label, open_rows, len(open_hits))
                )
        # §5 墩位/翻财神待确认：未决表须点名或正文已钉
        if FLOW_OPEN_CONST.search(body_wo_open):
            if not open_sec or not re.search(
                r"墩位|翻财神", open_sec, re.I
            ):
                errs.append(
                    "%s: §5 has 墩位/翻财神 待确认 but §3.5 未决表 "
                    "does not list them (rules §5 可算常数)" % label
                )

    # §1 需求版本禁止空话
    if VERSION_VAGUE.search(text):
        errs.append(
            "%s: §1 需求版本 is vague (以…为准); write concrete string "
            "e.g. v1.0 or spec_index@checked (rules §1)" % label
        )

    # —— 下一档：SPEC 追溯 + 契约存在性 ——
    if module_dir is not None:
        needed = _spec_index_needed(module_dir)
        if needed:
            if not SPEC_TRACE_HEAD.search(text):
                errs.append(
                    "%s: missing `## 附录 · SPEC 追溯` "
                    "(cover spec_index hard prefixes; rules 附录)" % label
                )
            covered = _expand_spec_ids(text)
            missing = sorted(needed - covered)
            if missing:
                # group sample by prefix
                sample = ", ".join(missing[:10])
                errs.append(
                    "%s: SPEC 追溯 incomplete — %d/%d missing "
                    "(e.g. %s); expand ranges in 附录 (rules 附录)"
                    % (label, len(missing), len(needed), sample)
                )

        # §3.1 key ↔ MsgGameConfig fields
        proto_fields = _msg_game_config_fields(module_dir)
        errs.extend(check_cfg_bool_is_prefix(module_dir, label))
        errs.extend(check_msg_mid_state_alias(module_dir, label))
        if proto_fields and sec_cfg:
            # HC-A7：禁无业务语义的裸 flag / reserved 占位
            dead = sorted(
                f
                for f in proto_fields
                if f in ("flag", "reserved", "reserve", "reserved_flag")
            )
            if dead:
                errs.append(
                    "%s: MsgGameConfig has dead placeholder field(s) %s — "
                    "forbid bare flag/reserved; use named business keys "
                    "(HC-A7 / fw-mah-config §6)"
                    % (label, ", ".join(dead))
                )
            key_rows = _hld_cfg_keys(sec_cfg)
            hld_keys = {k for k, _ in key_rows}
            # proto → hld
            miss_in_hld = sorted(proto_fields - hld_keys)
            if miss_in_hld:
                errs.append(
                    "%s: MsgGameConfig fields missing in §3.1: %s "
                    "(rules 契约存在性)"
                    % (label, ", ".join(miss_in_hld[:8]))
                )
            # hld → proto（固定启用可豁免）
            orphan = []
            for k, row in key_rows:
                if k in proto_fields:
                    continue
                if FIXED_CFG_EXEMPT.search(row):
                    continue
                orphan.append(k)
            if orphan:
                errs.append(
                    "%s: §3.1 keys not in MsgGameConfig (and not "
                    "固定启用豁免): %s (rules 契约存在性)"
                    % (label, ", ".join(orphan[:8]))
                )

        # §5.3 mermaid Msg* ⊆ §4.1 freeze basenames
        freeze_names = _freeze_msg_basenames(scan)
        if mermaid_blocks and freeze_names:
            seq_msgs = set(MSG_TOKEN_RE.findall(seq_blob))
            # ignore generic tokens not protocol messages if any
            unknown = sorted(
                m
                for m in seq_msgs
                if m not in freeze_names
                and not m.endswith("Diagram")
            )
            if unknown:
                errs.append(
                    "%s: §5.3 mermaid uses Msg not in §4.1 freeze: %s "
                    "(rules 契约存在性)"
                    % (label, ", ".join(unknown[:8]))
                )

        score_msgs = _proto_score_type_messages(module_dir)
        errs.extend(check_score_type_enum(text, bool(score_msgs), label))
        errs.extend(
            check_frozen_score_msgs_in_seq(
                freeze_names,
                seq_blob if mermaid_blocks else "",
                score_msgs,
                label,
            )
        )

        keep_rows = _load_delta_keep_facts(module_dir)
        if keep_rows:
            for e in check_delta_keep_facts(text, keep_rows):
                errs.append("%s: %s" % (label, e))

    return errs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--file", default="hld.md")
    ap.add_argument("--series", default=None, help="系列短码；缺省从 protocol/*_protocol.proto 推断")
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir)
    path = module_dir / args.file
    if not path.is_file():
        print("[ERR] missing: %s" % path.as_posix(), flush=True)
        return 2

    errs = check_hld(
        path.read_text(encoding="utf-8", errors="replace"),
        path.name,
        module_dir=module_dir,
        series=args.series,
    )
    if errs:
        for e in errs:
            print("[FAIL] %s" % e, flush=True)
        print("[FAIL] %d violation(s)" % len(errs), flush=True)
        return 3
    print("[OK] hld freeze gates passed: %s" % path.as_posix(), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

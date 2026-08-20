# @xc.asset id: tpl-dd-script-check-design-md
# @layer: tpl
# @stage: dd
# @profile: game-mahjong
# @purpose: tpl-dd-script-check-design-md
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""Lint design_server.md / design_client.md (game-mahjong design-detail).

Also lints design/server/M-*.md structure & quality (rules §15b):
  - ## 0/1/2 literal titles; ban legacy ## 模块范围 / ## FN 列表 tops
  - ①/no-FN module line budget; HuChoose/settle single-narration
  - fan enums align with hld §6; pseudocode helpers must be declared
  - ②/③ FN 编号实现步骤须 ≥5 行（提纲/三行步骤 FAIL）
  - 进 Action 禁 `AddNext(src, action)` 两参裸边；M-flow 类名须与 M-step-* 一致
  - runtime/delta_*.md「不得丢」落点为 M-* / design/ 时验对应详设文件（§ 章节仍由 check-hld 验）
  - RC-FN-STEP-MATCH：单动作 Judge FN 类名须在 M-flow Step 全表且策略②/③；
    禁止把 JudgePung/JudgeKong/JudgeChow 等挂在 ActionStep/CommonGameActionStep 上
  - RC-STEP-TABLE-ROW：SPEC 提到碰/杠/吃时，Step 全表须有对应行（禁整表漏行）
  - 轴 A：L0 纠偏不得把单响写成与 M-flow/spec 多响相反的玩法默认
  - 首款 Data/Config FN 类名须 CommonGame*；Config JSON key ⊆ hld §3.1 / MsgGameConfig
  - L0 模块表只索引波次已宣告且已落盘的 M-*；禁止合成 HuStep::Judge；IsFanType* FN 封顶

Usage:
  py -3 .xflow/xc/tools/design-detail/tool-dd-check-design-md.py --module-dir … --lane server|client|both

Exit: 0 ok; 2 missing file; 3 violations.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path
from typing import List, Optional, Set, Tuple


def _find_common(start: Path) -> Path:
    for p in [start, *start.parents]:
        for cand in (
            p / ".xflow" / "xc" / "tools" / "common",
            p / "tools" / "common",
        ):
            if (cand / "lane_lib.py").is_file():
                return cand
    raise FileNotFoundError("tools/common not found from %s" % start)


_COMMON = _find_common(Path(__file__).resolve())
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

from lane_lib import expand_lanes, norm_lane  # noqa: E402

RING_PARTS = {
    "Take": re.compile(r"\bTake\b|摸牌|TakeFirst|NextTake|SelfTake|com_take", re.I),
    "Play": re.compile(r"\bPlay\b|出牌|打牌|PlayStep|com_play", re.I),
    "Wait": re.compile(r"\bWait\b|听牌|WaitStep|com_wait", re.I),
    "Hu": re.compile(r"\bHu\b|胡牌|HuStep|com_hu", re.I),
    "Result": re.compile(r"\bResult\b|结算|ResultStep|com_result", re.I),
}

# 清单落 L1（design/server/**）；闸门扫 L0+L1 语料，不要求写进 design_server.md
SERVER_INVENTORIES = {
    "Step全表": re.compile(r"Step\s*全表|StepKey", re.I),
    "焊装图": re.compile(r"InitStep\s*焊装|DelAllStep|CreateStep", re.I),
    "主流程": re.compile(r"对局主流程|OnGameStart", re.I),
    "Config全表": re.compile(
        r"Config\s*配置项全表|ServerConfig\s*配置|配置项全表|配置项声明",
        re.I,
    ),
    "Data全表": re.compile(
        r"ServerData\s*字段|Data\s*字段全表|字段声明.*模块", re.I
    ),
    "Algorithm清单": re.compile(
        r"Algorithm\s*API|Algorithm\s*增量|MakeFanFuncParams", re.I
    ),
    "番型清单": re.compile(r"番型增量|IsFanType", re.I),
    "Context清单": re.compile(
        r"Context\s*API|SendSceneOnRelink|FillMsg", re.I
    ),
    "Logic差异": re.compile(
        r"Logic\s*/\s*Init\s*差异|LoadBoxJsonConfig|差异点清单|OnGameStart",
        re.I,
    ),
    "define清单": re.compile(
        r"define\s*/\s*枚举|枚举增量|game_define|fan_type\.h", re.I
    ),
}

CLIENT_INVENTORIES = {
    "界面落点": re.compile(r"界面\s*/\s*模块|模块落点增量", re.I),
    "协议对接": re.compile(r"协议对接|Msg\s*/\s*XYID", re.I),
    "本地状态": re.compile(r"本地状态|Model\s*增量", re.I),
    "配置UI": re.compile(r"创房\s*/\s*配置\s*UI|配置\s*UI\s*增量", re.I),
    "交互流程": re.compile(r"交互主流程|sequenceDiagram", re.I),
}

STRATEGY_MARK = re.compile(
    r"策略|①\s*复用|②|③\s*新建|①复用|③新建",
    re.I,
)
SOURCE_MARK = re.compile(
    r"来源|父类已有|框架已有|系列新增|玩法新增|契约已有|项目已有|新增",
    re.I,
)
MERMAID = re.compile(r"```\s*mermaid", re.I)
CREATE_STEP_RE = re.compile(r"CreateStep\s*<\s*([A-Za-z_]\w*)\s*>")
STEP_CLASS_RE = re.compile(r"\b((?:CommonGame)?[A-Za-z]\w*Step)\b")
# 中途胡事件分支挂 EndGame（未终局）→ FAIL；当局结束挂 EndGame 合法（HC-A9）
ENDGAME_ON_MID_HU = re.compile(
    r"(?:中途胡|胡事件|仅胡)[\s\S]{0,220}?MsgEndGame",
    re.I,
)
# 仍把 EndGame 标成「整场/大结算专用」→ FAIL（与 hld 闸门一致；design 语料同样扫）
HLD_ENDGAME_AS_MATCH_ONLY = re.compile(
    r"MsgEndGame[^\n]{0,100}(?:仅表示|只表示|仅|只用|专用)[^\n]{0,20}(?:大结算|整场)|"
    r"(?:仅|只).{0,6}(?:大结算|整场结束)[^\n]{0,40}MsgEndGame|"
    r"MsgEndGame\s*语义[^\n]{0,40}(?:大结算|整场)",
    re.I,
)
# 旧模板：小局/当局结束禁止发 MsgEndGame（HC-A9 已废止）
ENDGAME_FORBIDDEN_AT_ROUND = re.compile(
    r"(?:小局终|当局结束|当局终|小局结束)[^\n]{0,48}(?:禁止|不发|勿发)\s*`?MsgEndGame|"
    r"(?:禁止|不发|勿发)\s*`?MsgEndGame`?[^\n]{0,48}(?:小局|当局)|"
    r"小局终（禁止\s*MsgEndGame）",
    re.I,
)
# 川麻开局链：焊装/摘要把换张插在发牌前（Chip→HuanZhang→TakeFirst）
HUANZHANG_BEFORE_TAKEFIRST = re.compile(
    r"Chip\s*(?:→|->)\s*HuanZhang\s*(?:→|->)\s*TakeFirst|"
    r"Chip\s*-->\s*HuanZhang|"
    r"CreateStep\s*<\s*ChipStep\s*>[^\n]{0,80}AddNext\s*\(\s*HuanZhang\s*\)|"
    r"CreateStep\s*<\s*CommonGameHuanZhangStep\s*>[^\n]{0,80}AddNext\s*\(\s*TakeFirst\s*\)",
    re.I,
)
# 血战轴 B：hld 写续打时，详设禁写成「胡后即终局 / 任一已胡→Result」且①无override
XUEZHAN_CONTINUE_IN_HLD = re.compile(
    r"(?:血战|xzmj|xuezhan)[^\n]{0,80}(?:未终局续打|续打)|"
    r"(?:未终局续打|他人续摸打)[^\n]{0,40}(?:血战|CheckIsEndGame)|"
    r"CheckIsEndGame[^\n]{0,80}(?:已胡\s*N\s*-?\s*1|未胡不足)",
    re.I,
)
XUEZHAN_INSTANT_END_IN_DESIGN = re.compile(
    r"(?:血战|xzmj)[^\n]{0,60}胡后即终局|"
    r"胡后即终局[^\n]{0,40}(?:血战|①无override)|"
    r"(?:血战|轴\s*B)[^\n]{0,80}任一已胡\s*→\s*Result|"
    r"框架默认\s*`?CheckIsEndGame`?[^\n]{0,40}即血战所需",
    re.I,
)
# 仅认「明确回 3 / blocked」；裸「契约冲突」表头易误豁免（如「已对齐…MsgEndGame 仅大结算」）
BLOCKED_ENDGAME = re.compile(
    r"MsgEndGame[^\n]{0,160}?(?:回\s*3-design-arch|blocked\s*回\s*3)|"
    r"(?:回\s*3-design-arch)[^\n]{0,160}?MsgEndGame|"
    r"\|\s*[^\n]{0,60}MsgEndGame[^\n]{0,100}\|\s*[^\n]{0,40}(?:blocked|回\s*3)|"
    r"\|\s*[^\n]{0,40}(?:blocked|回\s*3)[^\n]{0,100}MsgEndGame",
    re.I,
)
# 旧反例：玩法独有 proto（hmj_protocol）却把 Settle 绑到 CommonGameContext。
# 系列袋（hzmj_protocol / common_game/protocol）默认落 CommonGameContext —— 合法，不拦。
SETTLE_PLAY_PROTO_ON_COMMON = re.compile(
    r"(?:hmj_protocol|玩法(?:专属|独有)\s*proto)[\s\S]{0,120}?SendSettleEx[\s\S]{0,80}?CommonGameContext|"
    r"SendSettleEx[\s\S]{0,80}?CommonGameContext[\s\S]{0,80}?(?:hmj_protocol|玩法(?:专属|独有)\s*proto)|"
    r"common_game_context[\s\S]{0,80}?hmj_protocol[\s\S]{0,40}?Settle|"
    r"hmj_protocol[\s\S]{0,80}?common_game_context[\s\S]{0,40}?Settle",
    re.I,
)
HOOK_OR_RING = re.compile(r"真环件|钩子\s*/\s*非环|钩子/非环|非环钩子", re.I)
SPECIAL_STEP = re.compile(
    r"\b(?:Piao|Tan|GenZhuang|ShiFeng|ShouZhuang|CaiShen)\b|"
    r"CommonGame(?:Piao|Tan|GenZhuang|ShiFeng|ShouZhuang|CaiShen)Step",
    re.I,
)
SETTLE_BRIDGE = re.compile(
    r"虚(?:函数|方法)|virtual\s+SendSettle|协变|GetContext\(\)\s*[-–>]?\s*GameContext|"
    r"CommonGameContext[\s\S]{0,80}?SendSettleEx|"
    r"SendSettleEx[\s\S]{0,80}?(?:override|覆写|虚)|"
    r"调用桥|玩法袋.*桥|桥.*SettleEx",
    re.I,
)
# 须显式焊装说明或三次 CreateStep；勿用「明/暗/加杠…CreateStep」宽匹配（表行易误报）
KONG_THREE_WIRING = re.compile(
    r"一壳三型|三型同文件分别|三型同文件挂接|分别\s*CreateStep|工厂挂三型|"
    r"CreateStep\s*[×xX*＊]?\s*3|CreateStep[^。\n]{0,24}三次|三次[^。\n]{0,24}CreateStep|"
    r"CreateStep\s*<\s*(?:CommonGame)?MKong\w*\s*>[\s\S]{0,800}?"
    r"CreateStep\s*<\s*(?:CommonGame)?CKong\w*\s*>[\s\S]{0,800}?"
    r"CreateStep\s*<\s*(?:CommonGame)?TKong\w*\s*>",
    re.I,
)
HUCHOOSE_NEED = re.compile(
    r"一炮多响|一炮单响|放铳[^\n]{0,24}逆时针|"
    r"逆时针[^\n]{0,24}(?:优先|放铳|响应)|duo_xiang|HuChoose|"
    r"胡后即终局|胡后可续打|血战|血流|一人胡即终局",
    re.I,
)
# 胡后路由环必须焊上（通则 §13 写死；废止「并入无独立环 / 不允许多次胡就不焊」逃逸）
HUCHOOSE_CREATE = re.compile(
    r"CreateStep\s*<\s*\w*HuChoose\w*\s*>",
    re.I,
)
HUCHOOSE_DENY_WELD = re.compile(
    r"不\s*CreateStep[^\n]{0,60}HuChoose|"
    r"不挂\s*(?:任何\s*)?(?:\w*HuChoose\w*|HuChooseStep)|"
    r"无独立\s*(?:玩法\s*)?HuChoose\s*环|"
    r"并入\s*Hu\s*/\s*Action[^\n]{0,24}无独立环|"
    r"无独立环[^\n]{0,40}(?:不\s*CreateStep|不挂\s*HuChoose)|"
    r"(?:不需要|不须|不必|无需|不用)\s*(?:焊\s*)?HuChoose|"
    r"(?:可以|可)\s*省略\s*(?:焊装\s*)?HuChoose|"
    r"不允许多次胡[^\n]{0,20}就不\s*(?:焊|要|挂)\s*HuChoose",
    re.I,
)
XIAN_XIAN_BAN = re.compile(
    r"闲家间(?:禁|不可)放铳|闲闲(?:禁|不可)放铳|闲家之间[^\n]{0,12}不可放铳",
    re.I,
)
XIAN_XIAN_EXAMPLE = re.compile(
    r"数值例[\s\S]{0,400}?闲\s*[A-Za-z0-9]?[^\n]{0,40}放铳[^\n]{0,40}闲|"
    r"闲\s*[A-Za-z]\s*放铳给?\s*闲\s*[A-Za-z]|"
    r"闲家\s*[A-Za-z]?\s*放铳[^\n]{0,20}闲家",
    re.I,
)
GENZHUANG_PACKED = re.compile(
    r"gen_zhuang_state[^\n]{0,80}(?:含|兼).{0,12}(?:首张|目标牌)|"
    r"跟庄状态[^\n]{0,80}含[^\n]{0,20}(?:首张|目标牌)",
    re.I,
)
GENZHUANG_SPLIT = re.compile(
    r"gen_zhuang_target|GenZhuangTarget|跟庄目标",
    re.I,
)
# Action 自造孤儿 API / 误分层（step-types-short §3.1 · rules §12）
ACTION_INVENTED_API = re.compile(
    r"\b(?:FilterCombos|CollectActions|BuildPower|DispatchActions|OnNoResponse)\b"
)
ACTION_QUE_YI_SE_FILTER = re.compile(
    r"(?:Action|GetPowerAndCombs|组合级?过滤|FilterCombos)[^\n]{0,96}"
    r"(?:缺一色|去万|剔万|IsWan|GetSuitCount|保险层)|"
    r"(?:缺一色|去万|剔万|保险层)[^\n]{0,96}"
    r"(?:Action|组合级?过滤|FilterCombos|GetPowerAndCombs)",
    re.I,
)
ACTION_SINGLE_PERM_IN_ACTION = re.compile(
    r"(?:Action|FilterCombos|组合级?过滤|GetPowerAndCombs)[^\n]{0,96}"
    r"(?:只碰不吃|字牌不可吃|定缺禁碰|定缺不可碰|有缺不能碰|定缺禁杠|"
    r"定缺不可杠|有缺不能杠|飘停碰|守庄碰)|"
    r"(?:只碰不吃|字牌不可吃|定缺禁碰|定缺不可碰|有缺不能碰|定缺禁杠|"
    r"定缺不可杠|有缺不能杠|飘停碰|守庄碰)[^\n]{0,96}"
    r"(?:Action|FilterCombos|组合级?过滤|GetPowerAndCombs)",
    re.I,
)
# SPEC→Judge（RC-POWER-LAYER · 探针/可增补 · HC-G6）：
# 触发=SPEC 已声明「态/花色→碰杠吃」限制；下列中文为命中形，非一类主语；无 SPEC 不脑补
SPEC_SEAT_STATE_ACTION_LIMIT = re.compile(
    r"(?:定缺|缺门|有缺|飘停|守庄|报听|停碰|停杠|定缺花色)[^\n|]{0,48}"
    r"(?:不能|不可|禁止|禁|不得)[^\n|]{0,28}(?:碰|杠|吃)|"
    r"(?:不能|不可|禁止|禁|不得)[^\n|]{0,28}(?:碰|杠|吃)[^\n|]{0,48}"
    r"(?:定缺|缺门|有缺|定缺花色|飘停|守庄)|"
    r"(?:碰|杠|吃)[^\n|]{0,36}(?:定缺花色|定缺门)",
    re.I,
)
# SPEC 命中片段里抽取的约束词（覆盖检查用「同词肯定出现」，避免「无守庄」假阳性）
SPEC_LIMIT_TOKENS = (
    "定缺花色",
    "定缺",
    "缺门",
    "有缺",
    "飘停",
    "守庄",
    "报听",
    "停碰",
    "停杠",
)
CHOW_DISABLED_OK = re.compile(
    r"①\s*禁用|禁吃|不\s*`?CreateStep|不提供吃|不挂\s*Chow",
    re.I,
)
# 禁令复述豁免：含单字「禁」（禁写/禁自造/禁操作…）及完整「禁止」
ACTION_LAYER_OK = re.compile(
    r"禁止?|勿|不得|不要|禁\s*发明|禁写|禁自造|禁操作|禁\s*裸|纠偏|"
    r"应在\s*Judge|InitSuits",
    re.I,
)
# 操作 Step 硬跳 GameState / 平行流局计数（step-types-short §3.2–3.3）
OP_STEP_HARD_JUMP_DESIGN = re.compile(
    r"JumpToStep\s*[（(]?[^)\n]{0,40}GameState|"
    r"操作\s*Step[^。\n]{0,40}JumpToStep|"
    r"Take[^。\n]{0,40}JumpToStep[^。\n]{0,20}(?:Result|SubHu|Hu)",
    re.I,
)
# 进 Action hub 裸 AddNext(action)（logic-short §3.6d）— 设计焊装图亦禁
# 含两参 `AddNext(src, action)`（阶段迁移误写成直线边，进 hub 无候选）
BARE_ADDNEXT_ACTION_DESIGN = re.compile(
    r"->\s*AddNext\s*\(\s*action(?:_step)?\s*\)|"
    r"\bAddNext\s*\(\s*action(?:_step)?\s*\)\s*;|"
    r"\bAddNext\s*\(\s*[^,\n)]+\s*,\s*action(?:_step)?\s*\)|"
    r"(?:Joker|joker|ZhuangSelf|zhuang_self)\w*\s*->\s*AddNext\s*\(\s*action",
    re.I,
)
BARE_ADDNEXT_ACTION_OK = re.compile(
    r"禁止?|勿|不得|不要|禁\s*裸|须\s*AddNexts|应\s*AddNexts|AddNexts\s*\(\s*action",
    re.I,
)
PARALLEL_DRAWN_DESIGN = re.compile(
    r"(?:剩余可摸|liu_ju_qi|LiuJuQi|可摸牌数)[^\n]{0,40}(?:--|自减|减一|流局)|"
    r"流局[^\n]{0,40}(?:剩余可摸|liu_ju|计数器)",
    re.I,
)
PARALLEL_DRAWN_OK = re.compile(
    r"禁止?|勿|不要|IsDrawn|CountWalls|DrawnCnt|父类",
    re.I,
)

# §6 框架基类硬映射 / 路径（step-types-short）
CHI_BAD_BASE = re.compile(
    r"\|\s*Chi\s*\|\s*[^|\n]*\|\s*`?ActionStep`?",
    re.I,
)
CHOW_BAD_BASE = re.compile(
    r"\|\s*Chow\s*\|\s*[^|\n]*\|\s*`?ActionStep`?",
    re.I,
)
# HuChoose 行第三列（框架基类）写成 HuStep 而非 HuChooseStep
HUCHOOSE_BAD_BASE = re.compile(
    r"\|\s*HuChoose\s*\|\s*[^|\n]*\|\s*`HuStep`\s*\|",
    re.I,
)
PATH_BAD_STEPS_DIR = re.compile(
    r"common_game[/\\]steps?(?:[/\\]|\s|\||$)",
    re.I,
)
# C 类规则态与 SendGameState 跨类混用（通则 §13 钩子发包口径；非玩法专名）
# 命中：同行/邻近把「停吃停碰·禁吃碰·权限裁剪」与 SendGameState 绑在一起
C_CLASS_WITH_GAMESTATE = re.compile(
    r"(?:停吃停碰|禁吃碰|权限裁剪)[^；;\n]{0,80}SendGameState|"
    r"SendGameState[^；;\n]{0,80}(?:停吃停碰|禁吃碰|权限裁剪)",
    re.I,
)
# 番型 ID 误落 define.h（应对齐 fantype-short → *_fan_type.h）
FAN_ID_IN_DEFINE = re.compile(
    r"(?:FanTypeId|k\w*Fan\w*|番型\s*ID|fan_id\s*枚举)[^\n|]{0,80}"
    r"(?:common_game_define\.h|game_define\.h)|"
    r"(?:common_game_define\.h|game_define\.h)[^\n|]{0,80}"
    r"(?:FanTypeId|k\w*Fan\w*|番型\s*ID|fan[_ ]?id\s*枚举)",
    re.I,
)
FAN_ID_IN_FAN_TYPE = re.compile(
    r"(?:common_game_fan_type\.h|game_fan_type\.h)",
    re.I,
)
# HuTypeEx 承载番语义（fantype-short / inherit-priority）
HUTYPE_EX_FAN_SEMANTIC = re.compile(
    r"(?:HuTypeEx|kHtEx\w*).{0,120}"
    r"(?:爆头|报头|财飘|杠上花|杠开|连杠|杠爆|杠飘|飘杠|七客|十风|"
    r"BaoTou|CaiPiao|GangShang|LianGang|GangBao|GangPiao|PiaoGang|QiKe|ShiFeng)|"
    r"(?:爆头|报头|财飘|杠爆|杠飘|飘杠|七客).{0,80}(?:HuTypeEx|kHtEx|define\.h)",
    re.I | re.S,
)
# 双段 fan_id（旁路 kGftid + 登记段 kFT）
DUAL_FAN_ID_TRACK = re.compile(
    r"(?:GameBaseFanTypeID|kGftid\w*).{0,200}(?:HzmjFanTypeId|kFT\w*|登记段)|"
    r"(?:HzmjFanTypeId|kFT\w*|登记段).{0,200}(?:GameBaseFanTypeID|kGftid\w*)",
    re.I | re.S,
)
# Data 表须有功能模块分块（data-config-short §2.1）
DATA_MODULE_COL = re.compile(
    r"模块块|功能模块|按模块|data-config-short\s*§?\s*2\.1",
    re.I,
)
# 豁免：明示禁止混用，或同句明确只有 D 类字段在 SendGameState
C_CLASS_GAMESTATE_OK = re.compile(
    r"(?:禁止|勿|不要).{0,32}(?:SendGameState|把\s*C\s*类|C\s*类.{0,12}GameState)|"
    r"SendGameState.{0,48}(?:仅|只).{0,24}(?:D\s*类|UI\s*进度)",
    re.I,
)
def _section_slice(text: str, start_pat: re.Pattern, end_pats: List[re.Pattern]) -> str:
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


# Step 全表 / InitStep 焊装：必须标题含「Step 全表」，禁止裸 ## 6 抢匹配
# （L0「## 6. ①父类覆盖…」曾把 Context/Config 表吞进 §6）
# 容忍编号前缀（「### 1.2 Step 全表」「## 6. Step 全表」「### Step 全表」皆可）——
# 之前仅认「6[.空格]+任意内容+Step全表」或裸「Step全表」，实测多份 M-flow.md
# 用「### 1.2 Step 全表」编号小节名，命不中导致 §6/§7 相关闸门整批静默跳过。
_STEP_TABLE_START_RE = re.compile(
    r"#{1,4}\s*(?:\d+(?:\.\d+)*[\.\s]+)?Step\s*全表",
    re.I,
)
_STEP_WELD_START_RE = re.compile(
    r"#{1,4}\s*(?:\d+(?:\.\d+)*[\.\s]+)?InitStep|#{1,4}\s*7[\.\s]|InitStep\s*焊装",
    re.I,
)
_STEP_WELD_END_RE = [
    re.compile(r"#{1,4}\s*8[\.\s]", re.I),
    re.compile(r"#{1,4}\s*2[\.\s]\s*函数蓝图", re.I),
    re.compile(r"#{1,4}\s*3[\.\s]\s*禁令", re.I),
]


def _read_m_flow(module_dir: Optional[Path]) -> str:
    if module_dir is None:
        return ""
    path = module_dir / "design" / "server" / "M-flow.md"
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _slice_step_table_and_weld(src: str) -> Tuple[str, str]:
    """Return (sec6 Step 全表, sec7 InitStep 焊装) from one md source."""
    if not src:
        return "", ""
    sec6 = _section_slice(
        src,
        _STEP_TABLE_START_RE,
        [
            re.compile(r"#{1,4}\s*7[\.\s]", re.I),
            re.compile(r"InitStep\s*焊装", re.I),
        ],
    )
    sec7 = _section_slice(src, _STEP_WELD_START_RE, _STEP_WELD_END_RE)
    return sec6, sec7


def _check_inventories(text: str, label: str, inv: dict) -> List[str]:
    errs: List[str] = []
    for name, pat in inv.items():
        if not pat.search(text):
            errs.append("%s: missing inventory [%s]" % (label, name))
    if not STRATEGY_MARK.search(text):
        errs.append("%s: missing ①②③/策略 markers" % label)
    if not SOURCE_MARK.search(text):
        errs.append("%s: missing 来源/已有/新增 markers" % label)
    if not MERMAID.search(text):
        errs.append("%s: missing mermaid" % label)
    return errs


def _parse_step_class_names(sec6: str) -> Set[str]:
    """Collect §6「类名」column values (Step suffix types)."""
    names: Set[str] = set()
    for raw in sec6.splitlines():
        line = raw.strip()
        if not line.startswith("|") or re.match(r"^\|\s*-+", line):
            continue
        if re.search(r"StepKey|场景|框架基类", line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4:
            continue
        # publish: StepKey|场景|框架基类|类名|...
        class_cell = cells[3]
        # skip if 类名 cell looks like a path
        if "/" in class_cell and "Step" not in class_cell:
            continue
        for tok in STEP_CLASS_RE.findall(class_cell):
            names.add(tok)
    return names


KEEP_TABLE_HEAD = re.compile(r"不得丢")
KEEP_ROW_RE = re.compile(
    r"^\|\s*`?((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d{3})`?\s*\|\s*([^|]+)\|\s*([^|]+)\|",
    re.M,
)
KEEP_TOKEN_SPLIT = re.compile(r"[\s、，,/；;]+")


def _parse_delta_keep_facts(text: str) -> List[Tuple[str, str, List[str]]]:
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


def _is_design_keep_anchor(anchor: str) -> bool:
    a = (anchor or "").lstrip("§").strip()
    return bool(re.match(r"(?i)M-[\w-]+$", a)) or a.startswith("design/")


def _load_delta_keep_facts(module_dir: Path) -> List[Tuple[str, str, List[str]]]:
    runtime = module_dir / "runtime"
    if not runtime.is_dir():
        return []
    rows: List[Tuple[str, str, List[str]]] = []
    for fp in sorted(runtime.glob("delta_*.md")):
        rows.extend(
            _parse_delta_keep_facts(fp.read_text(encoding="utf-8", errors="replace"))
        )
    return rows


def _design_keep_blob(module_dir: Path, anchor: str) -> str:
    a = (anchor or "").lstrip("§").strip()
    if a.startswith("design/"):
        path = module_dir / a
    else:
        path = module_dir / "design" / "server" / ("%s.md" % a)
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _check_delta_keep_facts_design(module_dir: Path, label: str) -> List[str]:
    """delta「不得丢」落点为 M-* / design/… 时，验对应详设文件含事实词。"""
    errs: List[str] = []
    for spec, anchor, tokens in _load_delta_keep_facts(module_dir):
        if not _is_design_keep_anchor(anchor):
            continue
        blob = _design_keep_blob(module_dir, anchor)
        if not blob:
            errs.append(
                "%s: 不得丢 %s: missing design file for %s"
                % (label, spec, anchor)
            )
            continue
        missing = [t for t in tokens if t not in blob]
        if missing:
            errs.append(
                "%s: 不得丢 %s %s missing %s"
                % (label, spec, anchor, "、".join(missing))
            )
    return errs


def _parse_step_key_classes(md_text: str) -> dict:
    """StepKey → 类名（首个 *Step token）。不建类 / 空类名跳过。"""
    out: dict = {}
    for raw in md_text.splitlines():
        line = raw.strip()
        if not line.startswith("|") or re.match(r"^\|\s*-+", line):
            continue
        if re.search(r"StepKey|场景|框架基类", line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4:
            continue
        key = re.sub(r"`", "", cells[0]).strip()
        class_cell = cells[3]
        if re.search(r"不建类|不\s*CreateStep", class_cell):
            continue
        toks = STEP_CLASS_RE.findall(class_cell)
        if key and toks:
            out[key] = toks[0]
    return out


def _check_step_class_across_modules(module_dir: Path, label: str) -> List[str]:
    """M-flow Step 全表类名须与各 M-step-* 同类名逐字一致（禁零件文件单独①→②）。"""
    flow = _read_m_flow(module_dir)
    if not flow:
        return []
    flow_map = _parse_step_key_classes(flow)
    if not flow_map:
        return []
    srv = module_dir / "design" / "server"
    if not srv.is_dir():
        return []
    errs: List[str] = []
    for path in sorted(srv.glob("M-step-*.md")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for key, cls in _parse_step_key_classes(text).items():
            flow_cls = flow_map.get(key)
            if not flow_cls or flow_cls == cls:
                continue
            errs.append(
                "%s: Step %s class %s in %s != M-flow %s "
                "(M-flow is W0-only; re-run W0 or keep ① — do not authorize ①→② only in the part file)"
                % (label, key, cls, path.name, flow_cls)
            )
    return errs


def _msg_order(blob: str, a: str, b: str) -> Optional[int]:
    """Return -1 if a before b, 1 if b before a, None if either missing."""
    ia = re.search(r"\b%s\b" % re.escape(a), blob, re.I)
    ib = re.search(r"\b%s\b" % re.escape(b), blob, re.I)
    if not ia or not ib:
        return None
    return -1 if ia.start() < ib.start() else 1


def _check_create_step_vs_class(
    text: str, label: str, module_dir: Optional[Path] = None
) -> List[str]:
    errs: List[str] = []
    # Prefer M-flow.md so L0「## 6.…」/其它模块 ## 6 不会污染 §6/§7
    flow = _read_m_flow(module_dir)
    sec6_full, sec7 = _slice_step_table_and_weld(flow)
    if not sec6_full or not sec7:
        sec6_full, sec7 = _slice_step_table_and_weld(text)
    if not sec6_full or not sec7:
        return errs
    classes = _parse_step_class_names(sec6_full)
    if not classes:
        return errs
    creates = CREATE_STEP_RE.findall(sec7)
    if not creates:
        return errs
    bad: List[str] = []
    for t in creates:
        if t in classes:
            continue
        # §6 wrote CommonGameXxx while §7 welds parent XxxStep
        common_alts = [c for c in classes if c.endswith(t) and c != t]
        if common_alts or any(
            c.startswith("CommonGame") and t.replace("Step", "") in c for c in classes
        ):
            bad.append("%s(§6 has %s)" % (t, ",".join(sorted(classes)[:8])))
        elif not t.startswith("CommonGame") and any(
            c == "CommonGame" + t or c.startswith("CommonGame") and t in c
            for c in classes
        ):
            bad.append(t)
        else:
            # strict: any CreateStep not in 类名 column
            bad.append(t)
    # Dedup while preserving signal for Kong-style mismatch
    uniq = sorted(set(bad))
    if uniq:
        errs.append(
            "%s: §7 CreateStep types not in §6 类名 column: %s "
            "(rules §13: T must match 类名 verbatim)"
            % (label, ", ".join(uniq[:12]))
        )
    return errs


def _check_flow_consistency(text: str, label: str, hld_text: str) -> List[str]:
    errs: List[str] = []
    mermaids = re.findall(r"```\s*mermaid\s*([\s\S]*?)```", text, re.I)
    state_blob = "\n".join(m for m in mermaids if "stateDiagram" in m)
    seq_blob = "\n".join(m for m in mermaids if "sequenceDiagram" in m)
    if not seq_blob:
        seq_blob = "\n".join(mermaids)

    # 状态机 CaiShen→TakeFirst vs 时序 TakeFirst→Joker
    if state_blob and seq_blob:
        # state: edge CaiShen --> TakeFirst implies CaiShen before TakeFirst
        state_cs_before_tf = bool(
            re.search(
                r"CaiShen\s*-->\s*TakeFirst|财神[^\n]{0,20}-->\s*TakeFirst",
                state_blob,
                re.I,
            )
        )
        seq_order = _msg_order(seq_blob, "MsgTakeFirst", "MsgJoker")
        if state_cs_before_tf and seq_order == -1:
            # sequence: TakeFirst before Joker (= 发牌后揭晓) conflicts with
            # state machine CaiShen before TakeFirst
            errs.append(
                "%s: §5.2 state has CaiShen->TakeFirst but §5.3 sequence "
                "is MsgTakeFirst->MsgJoker (rules: flow fidelity); align "
                "all three with hld §5.3 / JokerStep" % label
            )

    # MsgEndGame：当局结束合法；中途胡事件挂 EndGame 或标成整场专用 → FAIL（HC-A9）
    if ENDGAME_ON_MID_HU.search(seq_blob or text) and not BLOCKED_ENDGAME.search(text):
        errs.append(
            "%s: sequence puts MsgEndGame under 中途胡/胡事件 — "
            "hu event uses MsgHuEx; EndGame only when CheckIsEndGame "
            "(HC-A9; or blocked back to hld)" % label
        )
    if bool(hld_text) and HLD_ENDGAME_AS_MATCH_ONLY.search(hld_text):
        if not BLOCKED_ENDGAME.search(text):
            errs.append(
                "%s: upstream hld still labels MsgEndGame as 大结算/整场-only "
                "— block back to 3-design-arch (HC-A9)" % label
            )
    def _corr_ok(m: re.Match) -> bool:
        """禁令/纠偏复述豁免（禁止写旧模板…）。"""
        window = text[max(0, m.start() - 96) : m.end() + 64]
        return bool(
            re.search(
                r"禁止写|禁写成|旧模板|废止|不得照抄|outdated",
                window,
                re.I,
            )
        )

    # 详设语料自身仍写「仅大结算 / 小局禁 EndGame」→ FAIL（不得只查 hld）
    if not BLOCKED_ENDGAME.search(text):
        for m in HLD_ENDGAME_AS_MATCH_ONLY.finditer(text):
            if _corr_ok(m):
                continue
            errs.append(
                "%s: design labels MsgEndGame as 大结算/整场-only — "
                "must mean 当局尾包 after MsgRoundSettle (HC-A9; rules §契约消费)"
                % label
            )
            break
        for m in ENDGAME_FORBIDDEN_AT_ROUND.finditer(text):
            if _corr_ok(m):
                continue
            errs.append(
                "%s: forbids MsgEndGame at 小局/当局结束 — outdated; "
                "MsgEndGame IS round-end tail after settle (HC-A9)" % label
            )
            break

    # 开局链：hld 写发牌后换张时，详设禁 Chip→HuanZhang→TakeFirst
    if hld_text and re.search(
        r"TakeFirst\s*(?:→|->)\s*\[?HuanZhang|发牌后[^\n]{0,20}换张|"
        r"换张[^\n]{0,40}发牌后",
        hld_text,
        re.I,
    ):
        for m in HUANZHANG_BEFORE_TAKEFIRST.finditer(text):
            if _corr_ok(m) or re.search(
                r"禁止?|勿|不得|不要",
                text[max(0, m.start() - 80) : m.end() + 40],
            ):
                continue
            errs.append(
                "%s: HuanZhang welded before TakeFirst "
                "(Chip→HuanZhang→TakeFirst); hld requires "
                "TakeFirst→HuanZhang→DingQue (flow fidelity / §5)" % label
            )
            break

    # 血战轴 B：hld 写续打时，详设禁「胡后即终局 + ①无override」
    if hld_text and XUEZHAN_CONTINUE_IN_HLD.search(hld_text):
        for m in XUEZHAN_INSTANT_END_IN_DESIGN.finditer(text):
            if _corr_ok(m) or re.search(
                r"禁止?|勿|不得|不要|区别于|非\s*杭|不是\s*杭",
                text[max(0, m.start() - 80) : m.end() + 48],
            ):
                continue
            errs.append(
                "%s: design treats 血战 as 胡后即终局/①无override while hld "
                "requires 未终局续打 + CheckIsEndGame (N-1 or wall empty) "
                "(rules §13 轴B; override HuChoose when needed)" % label
            )
            break

    return errs


def _check_layering_and_specials(text: str, label: str) -> List[str]:
    errs: List[str] = []
    # 系列 MsgSettleEx @ common_game/protocol → CommonGameContext 默认实装：合法。
    # 仅当仍把「玩法独有 hmj_protocol Settle」绑到 common 时失败。
    if SETTLE_PLAY_PROTO_ON_COMMON.search(text):
        if not re.search(
            r"SettleEx[\s\S]{0,80}?(?:系列(?:公共|增量)|common_game/protocol|hzmj_protocol)|"
            r"(?:系列(?:公共|增量)|common_game/protocol|hzmj_protocol)[\s\S]{0,80}?SettleEx",
            text,
            re.I,
        ):
            errs.append(
                "%s: play-only proto (hmj_protocol) Settle bound to "
                "CommonGameContext — either move MsgSettle* to "
                "common_game/protocol + CommonGameContext default, or keep "
                "play proto and implement on GameContext "
                "(rules §15 proto-layer; fw-mah-context-short §7)" % label
            )
    if SPECIAL_STEP.search(text) and not HOOK_OR_RING.search(text):
        errs.append(
            "%s: special Steps (Piao/Tan/GenZhuang/…) present but missing "
            "真环件 or 钩子/非环 marker (rules §13)" % label
        )
    return errs


def _check_impl_risks(text: str, label: str) -> List[str]:
    """Catch regenerated-design gaps: settle bridge / kong / HuChoose / examples / data."""
    errs: List[str] = []

    # common Result + Settle 仅写在 GameContext、未写 common 默认实装 → 分层错
    # （允许：CommonGameContext 默认 + GameContext ② override）
    has_common_result = bool(
        re.search(r"CommonGameResultStep", text)
    )
    settle_on_game_ctx = bool(
        re.search(
            r"SendSettleEx[\s\S]{0,120}?GameContext|"
            r"GameContext[\s\S]{0,120}?SendSettleEx|"
            r"hmj_server[^\n]{0,80}?SendSettleEx|"
            r"SendSettleEx[^\n]{0,80}?hmj_server",
            text,
            re.I,
        )
    )
    settle_common_default = bool(
        re.search(
            r"CommonGameContext[\s\S]{0,100}?SendSettleEx|"
            r"SendSettleEx[\s\S]{0,100}?CommonGameContext|"
            r"(?:默认|实装)[^\n]{0,40}CommonGameContext[^\n]{0,40}SendSettle|"
            r"SendSettleEx[^\n]{0,40}(?:默认|Fill\+Send)",
            text,
            re.I,
        )
    )
    if (
        has_common_result
        and settle_on_game_ctx
        and not settle_common_default
        and not SETTLE_BRIDGE.search(text)
    ):
        errs.append(
            "%s: CommonGameResultStep + SendSettleEx only on GameContext — "
            "series MsgSettle* default Fill+Send belongs on CommonGameContext "
            "(virtual); GameContext may override for play delta "
            "(rules §15 proto-layer; fw-mah-context-short §7)" % label
        )

    # Kong: framework three types but single CreateStep without wiring note
    has_three_base = bool(
        re.search(r"MKongStep", text)
        and re.search(r"CKongStep", text)
        and re.search(r"TKongStep", text)
    )
    kong_creates = [
        t
        for t in CREATE_STEP_RE.findall(text)
        if re.search(r"Kong", t, re.I)
    ]
    if has_three_base and kong_creates:
        multi = len(set(kong_creates)) >= 3 or len(kong_creates) >= 3
        if not multi and not KONG_THREE_WIRING.search(text):
            errs.append(
                "%s: Kong uses framework MKong/CKong/TKong but only one "
                "CreateStep<*Kong*> without 一壳三型 wiring note "
                "(rules §13 杠三型焊装)" % label
            )

    # HuChoose：必须 CreateStep；禁止「无独立环/不挂」逃逸（通则 §13 写死）
    if HUCHOOSE_NEED.search(text):
        if not HUCHOOSE_CREATE.search(text):
            errs.append(
                "%s: needs HuChoose post-hu router but missing "
                "CreateStep<*HuChoose*> (rules §13 HuChoose 写死表; "
                "escape '并入无独立环/不允许多次胡就不焊' is banned)" % label
            )
        for m in HUCHOOSE_DENY_WELD.finditer(text):
            window = text[max(0, m.start() - 48) : m.end() + 48]
            # 纠偏句「禁止写无独立环」不算逃逸
            if re.search(
                r"禁止|废止|禁\s*逃|不得|勿|不要|禁写|不表示|并非|不是|"
                r"仍须|必须|必焊|纠偏|正交|旁证",
                window,
            ):
                continue
            errs.append(
                "%s: HuChoose weld denied ('无独立环/不CreateStep/不焊') "
                "while HuChoose is required; must CreateStep<HuChooseStep> "
                "①无override for 胡后即终局 (rules §13 HuChoose 轴B)" % label
            )
            break

    # 数值例 vs 闲家间禁放铳
    if XIAN_XIAN_BAN.search(text) and XIAN_XIAN_EXAMPLE.search(text):
        errs.append(
            "%s: settle numerical example has 闲->闲 fangchong while "
            "Hu rules ban 闲家间放铳 (rules §15 数值例合法性)" % label
        )

    # 跟庄复合 int
    if GENZHUANG_PACKED.search(text) and not GENZHUANG_SPLIT.search(text):
        errs.append(
            "%s: gen_zhuang state packs target tile into one int; "
            "split GenZhuangTarget vs state (rules §15 Data)" % label
        )

    # 有系列 NewFanFuncParams 时：发权须 ② TestHu+工厂；禁 TestHu ①交差
    if re.search(r"\bNewFanFuncParams\b", text):
        testhu_bare_one = re.search(
            r"TestHu[^\n]{0,80}①委托|"
            r"TestHu[^\n]{0,48}沿用框架\s*①|"
            r"TestHu[^\n]{0,24}保持\s*①|"
            r"①委托父类[^\n]{0,48}TestHu",
            text,
        )
        testhu_weld = re.search(
            r"TestHu[^\n]{0,100}NewFanFuncParams|"
            r"NewFanFuncParams[^\n]{0,100}TestHu|"
            r"(?:②|override)[^\n]{0,40}TestHu|"
            r"TestHu[^\n]{0,60}(?:②|override)",
            text,
            re.I,
        )
        if testhu_bare_one and not testhu_weld:
            errs.append(
                "%s: declares NewFanFuncParams but Hu says TestHu ①委托 "
                "without factory weld — 发权 must ② override TestHu + "
                "NewFanFuncParams (CheckHu is Execute落地, not 发权); "
                "(rules §13 Hu×Algorithm; algorithm-short §4)" % label
            )

    # 缺门/发权资质挂 CheckHu，或 Judge* 改调 CheckHu
    que_in_checkhu = re.search(
        r"CheckHu[^\n]{0,140}(?:缺门|发权|胡权限统一|统一判定)|"
        r"(?:缺门|发权|胡权限统一判定)[^\n]{0,140}CheckHu|"
        r"Judge(?:Self|Discard|RobKong)[^\n]{0,80}CheckHu",
        text,
        re.I,
    )
    if que_in_checkhu:
        errs.append(
            "%s: 缺门/发权/胡权限挂 CheckHu — 发权须 ② TestHu "
            "(Judge* 委托 TestHu)；CheckHu 只做 Execute 落地 "
            "(rules §13 Hu×Algorithm; step-types-short §3.1)" % label
        )

    # 一炮单响散文必须落到 SetDuoXiang(false) API（供 task/Logic 验收）
    if re.search(r"一炮单响|duo_xiang\s*关|轴\s*A[^\n]{0,32}单响", text, re.I):
        if not re.search(r"SetDuoXiang\s*\(\s*false\s*\)", text):
            errs.append(
                "%s: axis-A 一炮单响 / duo_xiang 关 mentioned but missing "
                "SetDuoXiang(false) API freeze (Logic LoadBoxJsonConfig / "
                "Config Reset; rules §13 轴A)" % label
            )

    # 系列 proto 袋却把 Send/Fill 实装写成仅 GameContext（应跟 proto 层 · 全量）
    series_msg = re.search(
        r"(?:common_game/protocol|系列(?:公共)?(?:增量)?)[^\n]{0,100}"
        r"Msg(?:SettleEx|GameConfig|GameState|RelinkOn\w+)|"
        r"Msg(?:SettleEx|GameConfig|GameState|RelinkOn\w+)[^\n]{0,100}"
        r"(?:common_game/protocol|系列(?:公共)?)",
        text,
        re.I,
    )
    wrong_game_only = re.search(
        r"(?:SendSettleEx|FillMsgSettleEx|SendGameConfig|FillMsgGameConfig|"
        r"SendGameState|FillMsgGameState|SendSceneOnRelink\w+|MsgSettleEx|"
        r"MsgGameConfig|MsgGameState)[^\n]{0,100}"
        r"(?:实装|收敛)[^\n]{0,48}(?:GameContext|hmj_server|(?<!common_game/)\w*_server)|"
        r"(?:FillMsgSettleEx|SendSettleEx)[^\n]{0,40}`GameContext`|"
        r"SendSettleEx[^\n]{0,40}③(?:虚桥|声明)[^\n]{0,80}②(?:override|实装)[^\n]{0,40}GameContext",
        text,
        re.I,
    )
    common_ok = re.search(
        r"CommonGameContext::(?:Send|FillMsg)|"
        r"(?:SendSettleEx|FillMsgSettleEx|SendGameConfig|SendGameState)"
        r"[^\n]{0,40}CommonGameContext|"
        r"实装[^\n]{0,24}CommonGameContext|"
        r"跟\s*proto\s*层|proto\s*层[^\n]{0,40}CommonGameContext",
        text,
        re.I,
    )
    if series_msg and wrong_game_only and not common_ok:
        errs.append(
            "%s: series Msg* (Config/State/Settle/Relink) but Send/Fill "
            "implemented only on GameContext — place Fill+Send on "
            "CommonGameContext when message lives in common_game/protocol "
            "(rules §15 proto-layer; fw-mah-context-short §7)" % label
        )

    # Chi/Chow 框架基类误填 ActionStep
    if CHI_BAD_BASE.search(text) or CHOW_BAD_BASE.search(text):
        errs.append(
            "%s: Chi/Chow framework base is ActionStep; must be ChowStep "
            "(com_chow.h; rules §13 / step-types-short)" % label
        )

    # HuChoose 框架基类误填 HuStep
    if HUCHOOSE_BAD_BASE.search(text):
        errs.append(
            "%s: HuChoose framework base is HuStep; must be HuChooseStep "
            "(com_hu_choose.h; rules §13 / step-types-short)" % label
        )

    # 自造 steps/ 目录（豁免「禁止/勿/禁写」纠偏句；禁词常在路径后）
    for m in PATH_BAD_STEPS_DIR.finditer(text):
        window = text[max(0, m.start() - 120) : m.end() + 80]
        if re.search(
            r"禁止?|勿|不得|禁\s*自造|不要|禁写|禁\s*建|不存在|无此目录|"
            r"平行目录|对照|纠偏",
            window,
        ):
            continue
        errs.append(
            "%s: Step path uses common_game/steps/; must be "
            "common_game/com_game/ (scaffold + step-types-short §4)" % label
        )
        break

    # C 类（停吃停碰/权限裁剪）误绑 SendGameState
    if C_CLASS_WITH_GAMESTATE.search(text) and not C_CLASS_GAMESTATE_OK.search(text):
        errs.append(
            "%s: C-class rule state mixed with SendGameState; "
            "use MsgPower (+Notify); snapshot bag only for D-class "
            "(mid-state-short / rules §13)" % label
        )

    # 番型 ID 落点误写 define.h（豁免「禁止/禁写/纠偏」句）
    for m in FAN_ID_IN_DEFINE.finditer(text):
        window = text[max(0, m.start() - 80) : m.end() + 48]
        if re.search(r"禁止?|勿|不得|纠偏|废止|不要|禁\s*进|禁写|不写", window):
            continue
        if re.search(r"fan_type\.h", window, re.I):
            continue
        errs.append(
            "%s: fan-type ID row points to *_define.h; "
            "use *_fan_type.h (fantype-short / rules §10)" % label
        )
        break

    # HuTypeEx 承载番语义（按命中窗口豁免禁令复述）
    for m in HUTYPE_EX_FAN_SEMANTIC.finditer(text):
        window = text[max(0, m.start() - 120) : m.end() + 80]
        if re.search(
            r"禁止?|勿|删除|收窄|纠偏|废止|不要|禁写",
            window,
            re.I,
        ):
            continue
        errs.append(
            "%s: HuTypeEx/kHtEx* used for fan semantics "
            "(爆头/财飘/杠爆…); use fan_id in *_fan_type.h only "
            "(fantype-short / rules §10)" % label
        )
        break

    # 双段 fan_id
    for m in DUAL_FAN_ID_TRACK.finditer(text):
        window = text[max(0, m.start() - 120) : m.end() + 80]
        if re.search(
            r"禁止?|勿|废止|删除|统一|纠偏",
            window,
            re.I,
        ):
            continue
        errs.append(
            "%s: dual fan_id tracks (kGftid*/GameBaseFanTypeID + "
            "kFT*/登记段); keep a single id_registry segment "
            "(fantype-short §7 / rules §10)" % label
        )
        break

    # Data 全表缺模块块
    if re.search(r"ServerData\s*字段|Data\s*字段全表", text, re.I):
        if not DATA_MODULE_COL.search(text):
            errs.append(
                "%s: ServerData field table missing 模块块 / "
                "功能模块 ordering note (data-config-short §2.1 / rules §11)"
                % label
            )

    # Action 自造孤儿 API（框架无钩子 → 写码成死方法）
    # 窗口加长：禁令句常列 FilterCombos/…/OnNoResponse，末项距「禁止」>64
    for m in ACTION_INVENTED_API.finditer(text):
        window = text[max(0, m.start() - 160) : m.end() + 80]
        if ACTION_LAYER_OK.search(window):
            continue
        errs.append(
            "%s: Action invents %s (not an ActionStep virtual); "
            "use GetPowerAndCombs / DealTimeOutAction / DoActionEnd "
            "(step-types-short §3.1 / rules §12)" % (label, m.group(0))
        )
        break

    # 缺一色误挂 Action「过滤/保险层」
    for m in ACTION_QUE_YI_SE_FILTER.finditer(text):
        window = text[max(0, m.start() - 120) : m.end() + 80]
        if ACTION_LAYER_OK.search(window):
            continue
        errs.append(
            "%s: missing-suit (缺一色) filter placed on Action; "
            "belongs to InitSuits wall only (step-types-short §3.1 / rules §12)"
            % label
        )
        break

    # 单动作权限误挂 Action 组合过滤
    for m in ACTION_SINGLE_PERM_IN_ACTION.finditer(text):
        window = text[max(0, m.start() - 120) : m.end() + 80]
        if ACTION_LAYER_OK.search(window) or re.search(
            r"ChowStep::Judge|Judge\s*FN|→\s*Chow", window, re.I
        ):
            continue
        errs.append(
            "%s: single-action rule on Action filter; "
            "put in corresponding *Step::Judge FN "
            "(step-types-short §3.1 / RC-POWER-LAYER / rules §12)" % label
        )
        break

    # 操作 Step 硬跳 GameState（拓扑应在 InitStep）
    for m in OP_STEP_HARD_JUMP_DESIGN.finditer(text):
        window = text[max(0, m.start() - 120) : m.end() + 80]
        if PARALLEL_DRAWN_OK.search(window) or ACTION_LAYER_OK.search(window):
            continue
        errs.append(
            "%s: op-Step FN uses JumpToStep(GameState); use "
            "ChangeNextStep/OnEndResult — ring in InitStep "
            "(step-types-short §3.2 / rules §12)" % label
        )
        break

    # 进 Action hub 裸 AddNext(action)（无行牌候选 → 开局后卡住）
    for m in BARE_ADDNEXT_ACTION_DESIGN.finditer(text):
        window = text[max(0, m.start() - 120) : m.end() + 96]
        if BARE_ADDNEXT_ACTION_OK.search(window):
            continue
        errs.append(
            "%s: bare AddNext(action) into Action hub; use "
            "AddNexts(action, {/* non-empty per weld graph */}) "
            "(candidates need NOT include play; logic-short §3.6d / "
            "G8_INITSTEP_BARE_ADDNEXT_ACTION)" % label
        )
        break

    # 平行「剩余可摸」流局
    for m in PARALLEL_DRAWN_DESIGN.finditer(text):
        window = text[max(0, m.start() - 48) : m.end() + 48]
        if PARALLEL_DRAWN_OK.search(window):
            continue
        errs.append(
            "%s: drawn via parallel remain-take counter; use IsDrawn / "
            "CountWalls+DrawnCnt (step-types-short §3.3 / rules §12)" % label
        )
        break

    # FillMsgSettleEx 误挂 Result Step（通则 §15）
    if RESULT_FILL_MISATTR.search(text):
        errs.append(
            "%s: FillMsgSettleEx attributed to *ResultStep; "
            "must land on GameContext (Result only CalcWinLost + "
            "SendSettleEx bridge; rules §15)" % label
        )

    return errs


RESULT_FILL_MISATTR = re.compile(
    r"\|\s*Result\s*\|[^\n]{0,400}FillMsgSettleEx|"
    r"(?:CommonGame)?ResultStep\s*::\s*FillMsgSettleEx",
    re.I,
)

MAX_MULT_FAKE_HLD = re.compile(
    r"hld\s*§\s*3\.1[^\n`]{0,40}`?max_mult`?|"
    r"`max_mult`[^\n]{0,40}hld\s*§\s*3\.1|"
    r"MsgGameConfig[^\n]{0,40}max_mult|"
    r"max_mult[^\n]{0,40}MsgGameConfig",
    re.I,
)
MAX_MULT_CLAMP_PLAY = re.compile(
    r"max_mult\s*>\s*0\s*&&|"
    r"point\s*>\s*max_mult|"
    r"point\s*=\s*max_mult|"
    r"SetMaxMult\s*\(",
    re.I,
)
MAX_MULT_DENY_CTX = re.compile(
    r"禁止|勿|不得|不启用|不\s*clamp|无封顶|不截断|禁令|废止|勿写|"
    r"无\s*`?max_mult|不含\s*`?max_mult|冻结表无|未冻结|不作为|伪引",
    re.I,
)


def _freeze_has_max_mult(hld_text: str, module_dir: Optional[Path]) -> bool:
    """True if hld §3.1 / MsgGameConfig / protocol freeze includes max_mult."""
    if hld_text and re.search(
        r"(?:配置\s*key\s*冻结|JSON\s*字段名|MsgGameConfig)[\s\S]{0,4000}?\bmax_mult\b",
        hld_text,
        re.I,
    ):
        return True
    if hld_text and re.search(
        r"\|\s*`?max_mult`?\s*\||^\s*-\s*`?max_mult`?\b",
        hld_text,
        re.I | re.M,
    ):
        return True
    if module_dir is None:
        return False
    proto_dir = module_dir / "protocol"
    if not proto_dir.is_dir():
        return False
    for p in proto_dir.glob("*.proto"):
        try:
            t = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if re.search(r"\bmax_mult\b", t):
            return True
    return False


def _check_max_mult_vs_freeze(
    corpus: str, label: str, hld_text: str, module_dir: Optional[Path]
) -> List[str]:
    """Ban inventing max_mult clamp when freeze table has no key (rules §15)."""
    errs: List[str] = []
    if _freeze_has_max_mult(hld_text, module_dir):
        return errs
    if MAX_MULT_FAKE_HLD.search(corpus):
        # allow 纠偏/禁止句
        for m in MAX_MULT_FAKE_HLD.finditer(corpus):
            window = corpus[max(0, m.start() - 48) : m.end() + 48]
            if MAX_MULT_DENY_CTX.search(window):
                continue
            errs.append(
                "%s: cites hld/MsgGameConfig max_mult but freeze has no "
                "max_mult key; write 无封顶/不 clamp (rules §15)" % label
            )
            break
    for m in MAX_MULT_CLAMP_PLAY.finditer(corpus):
        window = corpus[max(0, m.start() - 64) : m.end() + 64]
        if MAX_MULT_DENY_CTX.search(window):
            continue
        # signature-only mention in API table is ok if no clamp arrow nearby
        if re.search(r"签名意图|typedef|原型|参数列表", window) and not re.search(
            r"→|截断|封顶|clamp", window, re.I
        ):
            continue
        errs.append(
            "%s: play-path max_mult clamp/SetMaxMult while freeze has no "
            "max_mult; drop clamp (rules §15)" % label
        )
        break
    return errs


_L0_JIUPIAN_START = re.compile(r"#{1,4}\s*4[\.\s].*纠偏", re.I)
_L0_JIUPIAN_END = [
    re.compile(r"#{1,4}\s*5[\.\s]", re.I),
    re.compile(r"#{1,4}\s*附录", re.I),
]
_AXIS_A_HYGIENE_OK = re.compile(
    r"冻结位|仅当.{0,16}单响|基线.{0,12}多响|禁止.{0,24}默认|多响基线不调",
    re.I,
)
_PLAY_SERVER_FN_CLASS = re.compile(
    r"FN-data-config-\d+[\s\S]{0,220}`(?!CommonGame)([A-Z][A-Za-z0-9]*Server(?:Data|Config|Logic))::",
    re.I,
)
_CFG_KEY_ROW = re.compile(r"^\|\s*`([a-z][a-z0-9_]*)`\s*\|", re.M)
_CFG_TICK = re.compile(r"`([a-z][a-z0-9_]*)`")
_CFG_KEY_SKIP = {
    "json",
    "field",
    "field_name",
    "bool",
    "true",
    "false",
    "int32",
    "uint32",
    "int64",
    "string",
    "bytes",
    "float",
    "double",
    "type",
    "seat",
    "int",
}
_CFG_PROTO_EXEMPT = re.compile(
    r"固定启用|无缺省开关|不进\s*MsgGameConfig|无\s*proto\s*字段",
    re.I,
)
_PROTO_FIELD_RE = re.compile(
    r"^\s*(?:optional|required|repeated)?\s*"
    r"(?:bool|int32|int64|uint32|uint64|string|bytes|float|double|"
    r"[A-Za-z_][\w.]*)\s+([a-z][a-z0-9_]*)\s*=\s*\d+",
    re.M,
)
L0_M_FILE_RE = re.compile(r"`(design/server/M-[A-Za-z0-9_-]+\.md)`")
HU_SYNTH_JUDGE_FN_RE = re.compile(
    r"^#{2,4}\s*FN-\S+\s+`(?:CommonGame)?HuStep::Judge`",
    re.M,
)
ISFANTYPE_FN_HEADING_RE = re.compile(
    r"^#{2,4}\s*FN-\S+\s+`IsFanType",
    re.M,
)
ISFANTYPE_FN_MAX = 12
ONE_HU_AUTHORITY_RE = re.compile(r"一人一胡|至多胡一次|胡后退出摸打")
MULTI_HU_CONFLICT_RE = re.compile(r"可多次胡|多次胡牌")
_SECOND_GAME_OK = re.compile(r"第二款|玩法独有", re.I)


def _read_utf8(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _check_axis_a_l0_vs_flow(module_dir: Path, label: str) -> List[str]:
    """L0 纠偏不得把单响写成玩法默认，若 M-flow/spec 主路径仍是多响。"""
    l0 = _read_utf8(module_dir / "design_server.md")
    flow = _read_utf8(module_dir / "design" / "server" / "M-flow.md")
    spec = _load_spec_corpus(module_dir) if (module_dir / "spec_index.md").is_file() else ""
    if not l0 or not flow:
        return []
    jiupian = _section_slice(l0, _L0_JIUPIAN_START, _L0_JIUPIAN_END)
    if not jiupian or "一炮单响" not in jiupian:
        return []
    multi = ("一炮多响" in flow) or ("一炮多响" in spec)
    if not multi:
        return []
    if _AXIS_A_HYGIENE_OK.search(jiupian):
        return []
    return [
        "%s: L0 §4 纠偏 treats 一炮单响 as play default while M-flow/spec "
        "enable 一炮多响 — axis A follows spec/hld; SetDuoXiang(false) is "
        "a freeze slot only when play is 单响 (rules §13 轴A)" % label
    ]


def _xiang_mode(blob: str) -> str:
    n_multi = len(re.findall(r"一炮多响", blob or ""))
    n_single = len(re.findall(r"一炮单响", blob or ""))
    if n_multi > n_single:
        return "multi"
    if n_single > n_multi:
        return "single"
    return "unknown"


def _check_code_tree_duo_xiang(module_dir: Path, label: str) -> List[str]:
    """多响玩法：code_tree 不得把 SetDuoXiang(false) 写成 Logic 交付（冻结说明除外）。"""
    tree = _read_utf8(module_dir / "design" / "server" / "code_tree.md")
    if not tree:
        return []
    spec = _load_spec_corpus(module_dir) if any(module_dir.glob("spec_*.md")) else ""
    hld = _read_utf8(module_dir / "hld.md")
    flow = _read_utf8(module_dir / "design" / "server" / "M-flow.md")
    if _xiang_mode("\n".join((spec, hld, flow))) != "multi":
        return []
    if not re.search(r"SetDuoXiang\s*\(\s*false\s*\)", tree):
        return []
    if re.search(
        r"(不调用|禁止调用|仅当.{0,16}单响).{0,80}SetDuoXiang\s*\(\s*false\s*\)|"
        r"SetDuoXiang\s*\(\s*false\s*\)[^\n]{0,80}(不调用|禁止调用|仅当.{0,16}单响)",
        tree,
    ):
        return []
    return [
        "%s: code_tree lists SetDuoXiang(false) as Logic deliverable while "
        "spec/hld/M-flow is 一炮多响 — freeze slot only; do not write 轴 A 单响 "
        "(rules §13 轴A)" % label
    ]


def _check_first_game_common_class(module_dir: Path, label: str) -> List[str]:
    """首款 Data/Config/Logic ③ 禁止玩法名前缀 *Server* 类。"""
    cfg = _read_utf8(module_dir / "design" / "server" / "M-data-config.md")
    l0 = _read_utf8(module_dir / "design_server.md")
    if not cfg:
        return []
    if _SECOND_GAME_OK.search(cfg) or _SECOND_GAME_OK.search(l0):
        return []
    hits = []
    for m in _PLAY_SERVER_FN_CLASS.finditer(cfg):
        window = cfg[max(0, m.start() - 80) : m.end() + 80]
        if re.search(r"①|无override|空 stub|空派生", window):
            continue
        hits.append(m.group(1))
    if not hits:
        return []
    return [
        "%s: first-game Data/Config FN uses play-prefixed class %s — "
        "③ belongs on CommonGame*; <game>_server stays ① stub "
        "(rules §9)" % (label, ", ".join(sorted(set(hits))[:4]))
    ]


def _hld_section_31_keys(hld_text: str) -> Set[str]:
    sec = _section_slice(
        hld_text,
        re.compile(r"#{1,4}\s*3\.1|配置\s*key\s*冻结|字段清单", re.I),
        [
            re.compile(r"#{1,4}\s*3\.2", re.I),
            re.compile(r"#{1,4}\s*4[\.\s]", re.I),
        ],
    )
    if not sec:
        return set()
    return set(_CFG_KEY_ROW.findall(sec))


def _json_keys_from_row(line: str) -> List[str]:
    out: List[str] = []
    for k in _CFG_TICK.findall(line):
        if k.endswith("_") or k in _CFG_KEY_SKIP:
            continue
        out.append(k)
    return out


def _row_json_key(line: str) -> Optional[str]:
    m = re.match(r"^\|\s*`([a-z][a-z0-9_]*)`\s*\|", line)
    if m:
        return m.group(1)
    keys = _json_keys_from_row(line)
    return keys[0] if keys else None


def _iter_md_table_data_rows(sec: str):
    for line in sec.splitlines():
        s = line.strip()
        if not s.startswith("|") or re.match(r"^\|\s*-+", s):
            continue
        if re.search(r"JSON\s*字段名|JSON key|字段名\s*\|", s, re.I):
            continue
        yield s


def _msg_game_config_fields_dd(module_dir: Path) -> Set[str]:
    proto_dir = module_dir / "protocol"
    if not proto_dir.is_dir():
        return set()
    fields: Set[str] = set()
    for fp in proto_dir.glob("*.proto"):
        text = _read_utf8(fp)
        m = re.search(r"message\s+MsgGameConfig\s*\{([\s\S]*?)\n\}", text)
        if not m:
            continue
        body = re.split(r"\n\s*message\s+", m.group(1), maxsplit=1)[0]
        fields.update(_PROTO_FIELD_RE.findall(body))
    return fields


def _proto_blob(module_dir: Path) -> str:
    proto_dir = module_dir / "protocol"
    if not proto_dir.is_dir():
        return ""
    parts: List[str] = []
    for fp in sorted(proto_dir.glob("*.proto")):
        parts.append(_read_utf8(fp))
    return "\n".join(parts)


def _planned_l1_relpaths() -> Set[str]:
    path = (
        Path(__file__).resolve().parent
        / "server"
        / "tpl-dd-script-plan-parallel-waves.py"
    )
    spec = importlib.util.spec_from_file_location("_dd_waves_plan", path)
    if spec is None or spec.loader is None:
        return set()
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return set(mod.planned_design_relpaths())


def _check_config_keys_match_hld(
    module_dir: Path, hld_text: str, label: str
) -> List[str]:
    """M-data-config Config 表 JSON key 必须 ⊆ hld §3.1，且进协议的 key ⊆ MsgGameConfig。"""
    cfg = _read_utf8(module_dir / "design" / "server" / "M-data-config.md")
    if not cfg:
        return []
    cfg_sec = _section_slice(
        cfg,
        re.compile(
            r"Config\s*(?:配置项|字段)?全表|1\.2\s*Config",
            re.I,
        ),
        [
            re.compile(r"JSON\s*消费|Data\s*字段|##\s*2\.", re.I),
            re.compile(r"#{1,3}\s*2[\.\s]", re.I),
        ],
    ) or cfg
    design_rows: List[Tuple[str, str]] = []
    for row in _iter_md_table_data_rows(cfg_sec):
        key = _row_json_key(row)
        if key:
            design_rows.append((key, row))
    design_keys = {k for k, _ in design_rows}
    errs: List[str] = []
    hld_keys = _hld_section_31_keys(hld_text) if hld_text else set()
    if hld_keys:
        extra = sorted(design_keys - hld_keys)
        if extra:
            errs.append(
                "%s: M-data-config Config keys not in hld §3.1: %s — copy freeze "
                "keys verbatim, do not invent aliases (rules §15 Config)"
                % (label, ", ".join(extra[:8]))
            )
    proto_fields = _msg_game_config_fields_dd(module_dir)
    if proto_fields:
        orphan = []
        for k, row in design_rows:
            if k in proto_fields:
                continue
            if _CFG_PROTO_EXEMPT.search(row):
                continue
            orphan.append(k)
        if orphan:
            errs.append(
                "%s: M-data-config JSON keys not in MsgGameConfig: %s — "
                "JSON key must match proto field names (not short aliases); "
                "fixed-enable rows may omit proto (rules §15 Config)"
                % (label, ", ".join(sorted(set(orphan))[:8]))
            )
    return errs


def _check_l0_planned_files(module_dir: Path, label: str) -> List[str]:
    """L0 模块表不得索引波次未宣告或尚未落盘的 M-*.md。"""
    l0 = _read_utf8(module_dir / "design_server.md")
    if not l0:
        return []
    planned = _planned_l1_relpaths()
    if not planned:
        return []
    errs: List[str] = []
    cited = sorted(set(L0_M_FILE_RE.findall(l0)))
    for rel in cited:
        if rel not in planned:
            errs.append(
                "%s: L0 indexes unplanned module %s — only wave-declared "
                "M-* files; 换张/定缺 FN belong in M-flow "
                "(rules §15b L0 模块表)" % (label, rel)
            )
            continue
        if not (module_dir / rel).is_file():
            errs.append(
                "%s: L0 indexes %s but file is missing — do not cite "
                "undeclared/unwritten modules (rules §15b L0 模块表)"
                % (label, rel)
            )
    return errs


def _check_one_hu_vs_multi(module_dir: Path, label: str) -> List[str]:
    """spec/hld 一人一胡时，Data 用途禁止写成可多次胡。对照表里的「血流」不豁免。"""
    spec = _load_spec_corpus(module_dir) if any(module_dir.glob("spec_*.md")) else ""
    hld = _read_utf8(module_dir / "hld.md")
    flow = _read_utf8(module_dir / "design" / "server" / "M-flow.md")
    cfg = _read_utf8(module_dir / "design" / "server" / "M-data-config.md")
    authority = "\n".join((spec, hld, flow))
    if not ONE_HU_AUTHORITY_RE.search(authority):
        return []
    if not MULTI_HU_CONFLICT_RE.search(cfg):
        return []
    return [
        "%s: M-data-config says 可多次胡 while spec/hld/M-flow is 一人一胡 — "
        "already_hu_ marks at most one hu per seat; 对照表「血流」does not "
        "change this play (rules §15 Data)" % label
    ]


def _check_hu_synth_judge(module_dir: Path, label: str) -> List[str]:
    """禁止合成 HuStep::Judge FN；须 JudgeSelf/JudgeDiscard/JudgeRobKong 或 TestHu/CheckHu。"""
    hu = _read_utf8(module_dir / "design" / "server" / "M-step-fw-mah-hu.md")
    if not hu:
        hu = _read_utf8(module_dir / "design" / "server" / "M-step-hu.md")
    if not hu:
        return []
    if not HU_SYNTH_JUDGE_FN_RE.search(hu):
        return []
    return [
        "%s: M-step-hu opens synthetic HuStep::Judge FN — split "
        "JudgeSelf/JudgeDiscard/JudgeRobKong or keep TestHu/CheckHu "
        "(rules §13 Hu 发权)" % label
    ]


def _check_isfan_fn_cap(module_dir: Path, label: str) -> List[str]:
    """同构 IsFanType* 须合并；禁止一潘一条长 FN。"""
    fan = _read_utf8(module_dir / "design" / "server" / "M-fantype.md")
    if not fan:
        return []
    n = len(ISFANTYPE_FN_HEADING_RE.findall(fan))
    if n <= ISFANTYPE_FN_MAX:
        return []
    return [
        "%s: M-fantype has %d IsFanType* FN headings (max %d) — merge "
        "isomorphic predicates into one FN + 差异列 (rules §15b 同构合并)"
        % (label, n, ISFANTYPE_FN_MAX)
    ]


def _check_fill_matches_game_state(
    module_dir: Path, corpus: str, label: str
) -> List[str]:
    """有 MsgGameState 时禁止自造 FillMsgMidState。"""
    blob = _proto_blob(module_dir)
    if not blob:
        return []
    has_gs = bool(re.search(r"message\s+MsgGameState\b", blob))
    if not has_gs:
        return []
    if not re.search(r"FillMsgMidState|SendMidState\b|MsgMidState", corpus):
        return []
    return [
        "%s: design uses MidState Fill/Send while protocol has MsgGameState — "
        "use FillMsgGameState / MsgGameState (rules §15 Context)" % label
    ]


def _check_settle_named_parts(module_dir: Path, label: str) -> List[str]:
    """spec_settle 点名的退税/查花猪/查大叫须在 M-settle 具名，不能只埋 CalcWinLost。"""
    spec_s = _read_utf8(module_dir / "spec_settle.md")
    settle = _read_utf8(module_dir / "design" / "server" / "M-settle.md")
    result = _read_utf8(module_dir / "design" / "server" / "M-step-result.md")
    if not spec_s or not settle:
        return []
    body = settle + "\n" + result
    needed = []
    for tok in ("退税", "查花猪", "查大叫", "呼叫转移"):
        if tok in spec_s and tok not in body:
            needed.append(tok)
    if not needed:
        return []
    return [
        "%s: spec_settle names %s but M-settle/M-step-result never mention them "
        "— name the terms in the formula (may stay inside CalcWinLost; "
        "rules §15 结算)" % (label, "、".join(needed))
    ]


def _check_blocked_inherit(
    server_text: str, label: str, module_dir: Optional[Path]
) -> List[str]:
    """L0 §5 must inherit product 待确认 from spec_check when present."""
    errs: List[str] = []
    if module_dir is None:
        return errs
    report_path = module_dir / "spec_check_report.md"
    if not report_path.is_file():
        return errs
    try:
        report = report_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return errs
    if not re.search(r"待确认|待答复", report):
        return errs
    # L0 blocked slice
    blocked = _section_slice(
        server_text,
        re.compile(r"#{1,4}\s*5[\.\s].*blocked|风险与\s*blocked", re.I),
        [re.compile(r"#{1,4}\s*(?:附录|6[\.\s]|附录)", re.I)],
    ) or server_text
    if not re.search(
        r"待确认|参数化|产品确认|墩数|档位",
        blocked,
        re.I,
    ):
        errs.append(
            "%s: L0 §5 blocked missing inherit of spec_check "
            "待确认/待答复 (rules §15b blocked 继承)" % label
        )
    return errs


def _load_spec_corpus(module_dir: Path) -> str:
    """Concat spec_*.md for SPEC→design coverage probes (not inventing rules)."""
    parts: List[str] = []
    for path in sorted(module_dir.glob("spec_*.md")):
        try:
            parts.append(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
    return "\n".join(parts)


def _actions_needed_from_spec_hit(fragment: str) -> Set[str]:
    needed: Set[str] = set()
    if "碰" in fragment:
        needed.add("pung")
    if "杠" in fragment:
        needed.add("kong")
    if "吃" in fragment:
        needed.add("chow")
    return needed


def _tokens_from_spec_hit(fragment: str) -> Set[str]:
    found: Set[str] = set()
    for tok in SPEC_LIMIT_TOKENS:
        if tok in fragment:
            found.add(tok)
    return found


def _token_affirmed_in_design(text: str, token: str) -> bool:
    """True if token appears as positive constraint, not only in 无/非… negation."""
    start = 0
    while True:
        idx = text.find(token, start)
        if idx < 0:
            return False
        window = text[max(0, idx - 10) : idx + len(token) + 10]
        if not re.search(r"无|非|不存在|无此|勿脑补|禁止脑补", window):
            return True
        start = idx + len(token)


def _read_step_module(module_dir: Path, *names: str) -> str:
    server = module_dir / "design" / "server"
    chunks: List[str] = []
    for name in names:
        path = server / name
        if path.is_file():
            try:
                chunks.append(path.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
    return "\n".join(chunks)


def _step_covers_spec_action_limit(
    step_text: str, action: str, tokens: Set[str]
) -> bool:
    """SPEC 已声明的碰/杠限制须落 ②/③ Judge FN；① 行内联 Judge 不算覆盖。"""
    if not step_text.strip():
        return False
    if action == "chow" and CHOW_DISABLED_OK.search(step_text):
        return True
    if not _step_has_two_or_three_judge(step_text):
        return False
    if not tokens:
        return False
    return any(_token_affirmed_in_design(step_text, t) for t in tokens)


# RC-TILE-SUIT / HC-G6：结构触发——mah↔suit 比较须钉编码；禁肯定式 +1== / 0 基叙事
SUIT_PLUS_ONE_BAD_RE = re.compile(
    r"(?:MAH_DIVIDED\s*\)?\s*\+\s*1\s*==|/\s*MAH_DIVIDED\s*\+\s*1\s*==|"
    r"0\s*基\s*花色|0\s*=\s*万\s*/\s*1\s*=\s*条)",
    re.I,
)
# 派生/表行：牌面花色与存储 suit 比较（不绑具体玩法 API 名）
SUIT_COMPARE_STRUCT_RE = re.compile(
    r"(?:派生查询[^\n]{0,160}(?:花色|Suit|_suit)|"
    r"(?:mah\s*花色|GetSuit|mah\s*/\s*MAH_DIVIDED)[^\n]{0,48}==[^\n]{0,48}"
    r"(?:suit|_suit|花色)|"
    r"Is\w*Mah\s*\([^)]*(?:mah|suit))",
    re.I,
)
SUIT_ENCODE_OK_RE = re.compile(r"GetSuit|MAH_DIVIDED", re.I)


# ③新建阶段：详设出现 StepBase / 框架基类=Step 时须钉 GameStateEx/GetStateEnum/OnRelink
NEW_STEP_BASE_HINT = re.compile(
    r"StepBase|\|\s*`?Step`?\s*\|\s*`?(?:CommonGame|Game)\w+Step`?"
    r"|\|\s*Step\s*\|\s*③",
    re.I,
)
NEW_STEP_IDENTITY_HINT = re.compile(
    r"GetStateEnum|GameStateEx|OnRelink|SendSceneOnRelink",
    re.I,
)


def _check_new_step_identity_design(
    label: str, module_dir: Optional[Path]
) -> List[str]:
    """RC-STEP-IDENTITY：③/StepBase 阶段须在详设钉 state 枚举与 Relink。"""
    errs: List[str] = []
    if module_dir is None:
        return errs
    flow = module_dir / "design" / "server" / "M-flow.md"
    if not flow.is_file():
        return errs
    try:
        text = flow.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return errs
    if not NEW_STEP_BASE_HINT.search(text):
        return errs
    # 全 L1 语料可含 define/context 钉法
    corpus = text
    for name in ("M-context.md", "M-data-config.md"):
        fp = module_dir / "design" / "server" / name
        if fp.is_file():
            try:
                corpus += "\n" + fp.read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass
    missing = []
    if not re.search(r"GameStateEx", corpus, re.I):
        missing.append("GameStateEx")
    if not re.search(r"GetStateEnum", corpus, re.I):
        missing.append("GetStateEnum")
    if not re.search(r"OnRelink|SendSceneOnRelink", corpus, re.I):
        missing.append("OnRelink/SendSceneOnRelink")
    if missing:
        errs.append(
            "%s: M-flow has ③/StepBase new stage(s) but design lacks %s "
            "(RC-STEP-IDENTITY / step-types-short §1.3 / HC-G6)"
            % (label, ",".join(missing))
        )
    return errs


def _check_tile_suit_encode(label: str, module_dir: Optional[Path]) -> List[str]:
    """RC-TILE-SUIT：mah↔suit 比较须钉编码；禁平行 +1（HC-G6：不绑玩法 API）。"""
    errs: List[str] = []
    if module_dir is None:
        return errs
    design_dir = module_dir / "design" / "server"
    if not design_dir.is_dir():
        return errs
    blobs: List[tuple] = []
    for name in ("M-data-config.md", "M-settle.md", "M-algorithm.md"):
        fp = design_dir / name
        if not fp.is_file():
            continue
        try:
            blobs.append((name, fp.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            continue
    for name, text in blobs:
        if SUIT_PLUS_ONE_BAD_RE.search(text):
            errs.append(
                "%s: %s documents 0-based suit or (MAH_DIVIDED)+1== "
                "(RC-TILE-SUIT / HC-G6; pin GetSuit or mah/MAH_DIVIDED == suit)"
                % (label, name)
            )
    data_text = next((t for n, t in blobs if n == "M-data-config.md"), "")
    if data_text and SUIT_COMPARE_STRUCT_RE.search(data_text):
        if not SUIT_ENCODE_OK_RE.search(data_text):
            errs.append(
                "%s: M-data-config has mah↔suit compare / suit derived query "
                "but does not pin GetSuit or mah/MAH_DIVIDED "
                "(RC-TILE-SUIT / tpl-dd-rule-01 §11 / HC-G6)" % label
            )
    return errs


def _check_spec_action_limit_to_judge(
    label: str, module_dir: Optional[Path]
) -> List[str]:
    """RC-POWER-LAYER：SPEC 声明态/定缺→碰杠吃时，详设须落对应 Judge；无 SPEC 不拦。"""
    errs: List[str] = []
    if module_dir is None:
        return errs
    spec = _load_spec_corpus(module_dir)
    if not spec.strip():
        return errs
    needed: Set[str] = set()
    tokens_by_action: dict = {"pung": set(), "kong": set(), "chow": set()}
    for m in SPEC_SEAT_STATE_ACTION_LIMIT.finditer(spec):
        frag = m.group(0)
        acts = _actions_needed_from_spec_hit(frag)
        toks = _tokens_from_spec_hit(frag)
        needed |= acts
        for a in acts:
            tokens_by_action[a] |= toks
    if not needed:
        return errs

    checks = {
        "pung": ("碰", ("M-step-pung.md", "M-step-fw-mah-pung.md")),
        "kong": ("杠", ("M-step-kong.md", "M-step-fw-mah-kong.md")),
        "chow": ("吃", ("M-step-chow.md", "M-step-fw-mah-chow.md")),
    }
    for key in sorted(needed):
        cn, files = checks[key]
        step_text = _read_step_module(module_dir, *files)
        if _step_covers_spec_action_limit(
            step_text, key, tokens_by_action.get(key, set())
        ):
            continue
        errs.append(
            "%s: SPEC declares %s action limit (定缺/态/花色…), but "
            "%s design lacks ②/③ Judge FN for that limit "
            "(RC-POWER-LAYER / step-types-short §3.1 SPEC→Judge; "
            "① inline Judge 不算覆盖; do not substitute with Play/Hu only)"
            % (label, cn, "/".join(files))
        )
    return errs


# RC-FN-STEP-MATCH（新增 · HC 2026-08-18）：FN 标题类名/方法 vs M-flow Step 全表 ①②③
# 根因：DeepSeek 环境曾把定缺禁碰/禁杠 Judge 写进 ActionStep（单动作 Judge 挂错钩子），
# 而 M-flow Step 全表本身标该杠三型①不可override、且漏了 Pung 行——两处闸门都没拦住。
FN_TITLE_CLASS_METHOD_RE = re.compile(
    r"^#{2,4}\s*FN-[A-Za-z0-9_-]+\s+`([A-Za-z_]\w*)::([A-Za-z_]\w*)`",
    re.M,
)
# 行牌枢纽类本身（不是某个具体动作的 Step 类）：ActionStep / CommonGameActionStep / CommonActionStep 等
ACTION_HUB_CLASS_RE = re.compile(r"^(?:Common(?:Game)?)?ActionStep$", re.I)
# 泛化匹配所有 Judge* 权限判定方法（Judge / JudgePung / JudgeKong / JudgeSelf…）
JUDGE_METHOD_RE = re.compile(r"^Judge\w*$")
# 方法名形如 JudgePung / JudgeKong / JudgeMKong / JudgeChow / JudgeChi……单动作权限判定
JUDGE_METHOD_ACTION_WORD_RE = re.compile(
    r"^Judge(Pung|Kong|MKong|CKong|TKong|Chow|Chi)$"
)


def _parse_step_class_policy(sec6: str) -> dict:
    """§6 Step 全表：类名 → 策略（'one' 纯①复用 / 'two_three' 有②/③行）。"""
    policy: dict = {}
    for raw in sec6.splitlines():
        line = raw.strip()
        if not line.startswith("|") or re.match(r"^\|\s*-+", line):
            continue
        if re.search(r"StepKey|场景|框架基类", line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4:
            continue
        class_cell = cells[3]
        toks = STEP_CLASS_RE.findall(class_cell)
        if not toks:
            continue
        is_two_three = bool(re.search(r"[②③]", line))
        for t in toks:
            if is_two_three:
                policy[t] = "two_three"
            elif t not in policy:
                policy[t] = "one"
    return policy


def _check_fn_class_vs_step_table(
    module_dir: Optional[Path], corpus: str, label: str
) -> List[str]:
    """RC-FN-STEP-MATCH：单动作 Judge FN 必须开在该动作自己的 *Step 类上，

    且不得给 M-flow 标①（纯框架复用）的类开 Judge override。禁止把
    JudgePung/JudgeKong/JudgeChow 等塞进 ActionStep/CommonGameActionStep
    （框架引擎调用的是各动作自己 Step 类的 Judge()，挂在 Action 上不会被调用）。
    """
    errs: List[str] = []
    flow = _read_m_flow(module_dir) if module_dir is not None else ""
    sec6, _ = _slice_step_table_and_weld(flow)
    policy = _parse_step_class_policy(sec6) if sec6 else {}
    for m in FN_TITLE_CLASS_METHOD_RE.finditer(corpus):
        cls, method = m.group(1), m.group(2)
        if not JUDGE_METHOD_RE.match(method):
            continue
        am = JUDGE_METHOD_ACTION_WORD_RE.match(method)
        if am and ACTION_HUB_CLASS_RE.match(cls):
            errs.append(
                "%s: FN `%s::%s` 把单动作 Judge 挂在行牌枢纽类上 — "
                "定缺/态限制须落对应动作自己的 *Step::Judge（%s→对应 Pung/M·C·TKong/Chow "
                "Step），ActionStep 的 Judge 不在框架引擎调用链上，写码后规则不会生效 "
                "(RC-FN-STEP-MATCH / step-types-short §3.1 / rules §12)"
                % (label, cls, method, am.group(1))
            )
            continue
        if not policy:
            continue
        pol = policy.get(cls)
        if pol == "one":
            errs.append(
                "%s: FN `%s::%s` 给 M-flow Step 全表标①（纯框架复用、不可 override）的类"
                "开 Judge FN — 与该行策略矛盾：要么把 Step 全表该行改②/③，要么删掉本 FN "
                "改①无override (RC-FN-STEP-MATCH / rules §13 Step 全表策略一致)"
                % (label, cls, method)
            )
    return errs


# RC-STEP-TABLE-ROW（新增 · HC 2026-08-18）：SPEC 声明碰/杠/吃动作时，
# M-flow Step 全表必须有对应行（DeepSeek 曾整表漏掉 Pung 行，闸门未拦）。
ACTION_SPEC_HINT = {
    "pung": re.compile(r"碰(?:牌|权|操作)?|MsgPung", re.I),
    "kong": re.compile(r"杠(?:牌|权|操作)?|MsgKong", re.I),
    "chow": re.compile(r"吃(?:牌|权|操作)?|\bMsgChi\b|MsgChow", re.I),
}
ACTION_STEP_TABLE_HINT = {
    "pung": re.compile(r"Pung", re.I),
    "kong": re.compile(r"Kong", re.I),
    "chow": re.compile(r"Chow|\bChi\b", re.I),
}
ACTION_CN_NAME = {"pung": "碰", "kong": "杠", "chow": "吃"}
CHOW_DISABLED_SPEC_OK = re.compile(
    r"不(?:允许|支持)吃|禁吃|无吃(?:操作|牌)?|不吃牌|不能吃牌", re.I
)


def _step_table_signal_tokens(sec6: str) -> str:
    """只取 StepKey / 框架基类 / 类名三列拼词，避免命中 is_guo_shou_pung 等

    配置字段名/散文里的偶然子串（子串匹配不区分大小写，字段名极易假阳性）。
    """
    tokens: List[str] = []
    for raw in sec6.splitlines():
        line = raw.strip()
        if not line.startswith("|") or re.match(r"^\|\s*-+", line):
            continue
        if re.search(r"StepKey|场景|框架基类", line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells:
            continue
        tokens.append(re.sub(r"`", "", cells[0]))
        for idx in (2, 3):
            if len(cells) > idx:
                tokens.append(re.sub(r"`", "", cells[idx]))
    return " ".join(tokens)


def _check_step_table_action_rows(
    module_dir: Optional[Path], label: str
) -> List[str]:
    """SPEC 提到碰/杠/吃动作时，M-flow Step 全表须有对应 StepKey/类名行。"""
    errs: List[str] = []
    if module_dir is None:
        return errs
    spec = _load_spec_corpus(module_dir)
    if not spec.strip():
        return errs
    flow = _read_m_flow(module_dir)
    if not flow:
        return errs
    sec6, _ = _slice_step_table_and_weld(flow)
    if not sec6:
        return errs
    signal = _step_table_signal_tokens(sec6)
    for action, hint in ACTION_SPEC_HINT.items():
        if not hint.search(spec):
            continue
        if action == "chow" and CHOW_DISABLED_SPEC_OK.search(spec):
            continue
        if ACTION_STEP_TABLE_HINT[action].search(signal):
            continue
        errs.append(
            "%s: spec 提到「%s」动作，但 M-flow Step 全表找不到对应行"
            "（StepKey/类名含 %s）；补齐该行再写 FN "
            "(RC-STEP-TABLE-ROW / rules §13 环件必齐)"
            % (label, ACTION_CN_NAME[action], action)
        )
    return errs


FN_HEADING_RE = re.compile(
    r"^#{2,4}\s*(FN-[A-Za-z0-9_-]+)\b",
    re.M,
)
FN_ANCHOR_RE = re.compile(r"\bFN-[A-Za-z0-9_-]+\b")
# FN 块策略列：只许 ②/③（通则 §15b —— ① 禁止独立 FN 蓝图）
FN_STRATEGY_ROW_RE = re.compile(
    r"\|\s*策略\s*\|\s*([^|\n]+)\|",
    re.I,
)
FN_STRATEGY_ONE_ONLY_RE = re.compile(
    r"①\s*(?:复用|父类|验证)|①复用验证点|复用验证点",
    re.I,
)
# 勿用裸 override/新建：①策略文案常写「不 override」会误伤
FN_STRATEGY_TWO_THREE_RE = re.compile(r"[②③]")


def _step_has_two_or_three_judge(step_text: str) -> bool:
    """True iff a FN block both names Judge and is ②/③ (not ① inline)."""
    chunks = re.split(r"(?=^#{2,4}\s*FN-)", step_text, flags=re.M)
    for chunk in chunks:
        if not FN_HEADING_RE.search(chunk):
            continue
        if not re.search(r"\bJudge\b", chunk, re.I):
            continue
        sm = FN_STRATEGY_ROW_RE.search(chunk)
        strategy = sm.group(1) if sm else ""
        if FN_STRATEGY_ONE_ONLY_RE.search(strategy):
            continue
        if FN_STRATEGY_TWO_THREE_RE.search(strategy):
            return True
        head = "\n".join(chunk.splitlines()[:12])
        if re.search(r"[②③]", head) and not re.search(r"①无override", head):
            return True
    return False


# 完整写码 FN 号（排除正文里「FN-0204」类缩写交叉引用）
FULL_FN_ID_RE = re.compile(r"\bFN-[A-Za-z][\w-]*-\d+\b")
# 清单表策略格为①（非整行散文里出现①）
ONE_STRATEGY_CELL_RE = re.compile(r"\|\s*①(?:\s*复用[^|]*)?\s*\|")
PARENT_COVER_RE = re.compile(
    r"①\s*父类覆盖\s*[:：]\s*((?:[A-Z]+-\d+\s*[,，、\s]*)+)",
    re.I,
)
SPEC_ID_RE = re.compile(r"\b([A-Z]+)-(\d+)\b")
HARD_SPEC_PREFIXES = ("HU", "SETTLE", "FAN", "OP", "CFG")
L1_SECTION_RE = re.compile(
    r"模块函数蓝图|#{1,4}\s*15[\.\s].*模块|design/server/",
    re.I,
)


def _load_design_l1_corpus(module_dir: Path, server_text: str) -> str:
    """design_server.md + design/server/**/*.md for FN / SPEC scans."""
    parts = [server_text]
    server_dir = module_dir / "design" / "server"
    if server_dir.is_dir():
        for p in sorted(server_dir.rglob("*.md")):
            try:
                parts.append(p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
    return "\n\n".join(parts)


def _check_design_dirs(module_dir: Path, label: str) -> List[str]:
    errs: List[str] = []
    server_dir = module_dir / "design" / "server"
    client_readme = module_dir / "design" / "client" / "README.md"
    if not server_dir.is_dir():
        errs.append(
            "%s: missing design/server/ (rules §15b); run "
            "ensure_design_dirs.py --module-dir …" % label
        )
    else:
        if not (server_dir / "README.md").is_file():
            errs.append("%s: missing design/server/README.md" % label)
        if not (server_dir / "code_tree.md").is_file():
            errs.append(
                "%s: missing design/server/code_tree.md "
                "(expected code_root file tree)" % label
            )
        # at least one module md besides README/code_tree
        mods = [
            p
            for p in server_dir.glob("M-*.md")
            if p.is_file()
        ]
        if not mods:
            errs.append(
                "%s: design/server/ has no M-*.md module files "
                "(write L1 FN blueprints)" % label
            )
    if not client_readme.is_file():
        errs.append(
            "%s: missing design/client/README.md (client reserved placeholder)"
            % label
        )
    return errs


# 人机同文：每个 M-*.md 必须有稳定标题 ## 0. 人读摘要（通则 §15b）
HUMAN_SUMMARY_HEAD_RE = re.compile(
    r"^#{1,3}\s*0\s*[\.．、]?\s*人读摘要\b",
    re.M,
)
HUMAN_SUMMARY_MAX_LINES = 18  # 模板写≤15；闸门略宽避免误伤空行/引用
SECTION1_LIST_RE = re.compile(
    r"^#{1,3}\s*1\s*[\.．、]\s*清单\b",
    re.M,
)
SECTION2_FN_RE = re.compile(
    r"^#{1,3}\s*2\s*[\.．、]\s*函数蓝图\b",
    re.M,
)
# 旧标题顶替（禁止）
LEGACY_TOP_HEAD_RE = re.compile(
    r"^#{1,2}\s*(?:模块范围|FN\s*列表|FN\s*清单|函数清单)\s*$",
    re.M,
)
AXIS_ESSAY_HEAD_RE = re.compile(
    r"^#{1,3}\s*轴说明\b|"
    r"对照[：:]\s*川麻|对照川麻",
    re.M,
)
REUSE_MODULE_MAX_LINES = 60
FAN_ENUM_ASSIGN_RE = re.compile(r"`?(kFT\w+)\s*=\s*(\d+)`?")
FAN_PLACEHOLDER_RE = re.compile(r"详设分配|详细设计分配|待分配", re.I)
# 伪代码里常见悬空助手（须同文件已出现定义/声明）
PSEUDO_HELPER_CALL_RE = re.compile(
    r"\b((?:Get|Pick|Calc|Make|As)[A-Za-z0-9]+|[A-Za-z][A-Za-z0-9]*Of)\s*\("
)
PSEUDO_HELPER_BUILTIN = {
    "max",
    "min",
    "if",
    "for",
    "while",
    "return",
    "push",
    "clear",
    "continue",
    "static_cast",
    "sizeof",
    "assert",
    "printf",
    "memcpy",
    "memset",
}


def _human_summary_body(text: str) -> Optional[str]:
    m = HUMAN_SUMMARY_HEAD_RE.search(text)
    if not m:
        return None
    rest = text[m.end() :]
    # stop at next ## / ### numbered section or ## 1. / ## 2.
    stop = re.search(r"^#{1,3}\s+(?!0\b)", rest, re.M)
    return rest[: stop.start()] if stop else rest


def _check_human_summary(module_dir: Path, label: str) -> List[str]:
    """Each M-*.md must open with a short human summary section."""
    errs: List[str] = []
    server_dir = module_dir / "design" / "server"
    if not server_dir.is_dir():
        return errs
    for path in sorted(server_dir.glob("M-*.md")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = path.as_posix()
        body = _human_summary_body(text)
        if body is None:
            errs.append(
                "%s: %s missing `## 0. 人读摘要` "
                "(rules §15b 人机同文; see publish/server/tpl-dd-pub-server-module.md)"
                % (label, path.name)
            )
            continue
        # non-empty content lines (ignore blanks and pure quotes)
        content_lines = [
            ln
            for ln in body.splitlines()
            if ln.strip() and not re.match(r"^>\s*$", ln.strip())
        ]
        if len(content_lines) < 2:
            errs.append(
                "%s: %s `## 0. 人读摘要` too thin "
                "(need 职责 + 相对框架差异; rules §15b)" % (label, path.name)
            )
        if len(content_lines) > HUMAN_SUMMARY_MAX_LINES:
            errs.append(
                "%s: %s `## 0. 人读摘要` too long (%d lines > %d); "
                "keep story short, put FN in §2 (rules §15b)"
                % (label, path.name, len(content_lines), HUMAN_SUMMARY_MAX_LINES)
            )
        if FN_HEADING_RE.search(body) or re.search(
            r"\*\*实现步骤\*\*", body
        ):
            errs.append(
                "%s: %s `## 0. 人读摘要` must not contain FN blueprint / "
                "实现步骤 (rules §15b)" % (label, path.name)
            )
        if not re.search(r"职责|一句话|本模块", body):
            errs.append(
                "%s: %s `## 0. 人读摘要` missing 职责/一句话 "
                "(rules §15b)" % (label, path.name)
            )
        if not re.search(
            r"差异|①|②|③|无\s*override|全复用|相对框架|增量",
            body,
        ):
            errs.append(
                "%s: %s `## 0. 人读摘要` missing 相对框架差异 "
                "(rules §15b)" % (label, path.name)
            )
        if len(errs) > 40:
            break
    return errs


def _check_module_structure(module_dir: Path, label: str) -> List[str]:
    """Require ## 1. 清单 / ## 2. 函数蓝图 literal titles (rules §15b)."""
    errs: List[str] = []
    server_dir = module_dir / "design" / "server"
    if not server_dir.is_dir():
        return errs
    for path in sorted(server_dir.glob("M-*.md")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        name = path.name
        if not SECTION1_LIST_RE.search(text):
            errs.append(
                "%s: %s missing `## 1. 清单` "
                "(literal title required; rules §15b 标题字面)" % (label, name)
            )
        has_fn = bool(FN_HEADING_RE.search(text))
        if has_fn and not SECTION2_FN_RE.search(text):
            errs.append(
                "%s: %s has ### FN-* but missing `## 2. 函数蓝图` "
                "(rules §15b 标题字面)" % (label, name)
            )
        # 顶层用旧标题顶替 §1/§2
        for m in LEGACY_TOP_HEAD_RE.finditer(text):
            # 允许 ### 子节；只拦 ## 级
            line_start = text.rfind("\n", 0, m.start()) + 1
            line = text[line_start : m.end()]
            if re.match(r"^##\s+", line) and not re.match(r"^###\s+", line):
                errs.append(
                    "%s: %s uses legacy top heading `%s`; "
                    "use `## 1. 清单` / `## 2. 函数蓝图` "
                    "(rules §15b 标题字面)"
                    % (label, name, m.group(0).strip())
                )
                break
        if len(errs) > 48:
            break
    return errs


def _check_reuse_module_budget(module_dir: Path, label: str) -> List[str]:
    """①-only modules must stay short; no 川麻/轴说明 essays."""
    errs: List[str] = []
    server_dir = module_dir / "design" / "server"
    if not server_dir.is_dir():
        return errs
    for path in sorted(server_dir.glob("M-*.md")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if FN_HEADING_RE.search(text):
            continue
        # 无 FN：视为①全复用或纯索引
        lines = len(text.splitlines())
        if lines > REUSE_MODULE_MAX_LINES:
            errs.append(
                "%s: %s is ①/no-FN but %d lines > %d; "
                "keep weld pointer only (rules §15b ①模块预算)"
                % (label, path.name, lines, REUSE_MODULE_MAX_LINES)
            )
        # 轴说明长文：仅允许 M-step-hu-choose 短提；过厚仍上面行数拦
        if AXIS_ESSAY_HEAD_RE.search(text) and path.name != "M-step-hu-choose.md":
            errs.append(
                "%s: %s has 轴说明/对照川麻 essay; "
                "keep only in M-step-hu-choose (+ M-flow pointer) "
                "(rules §15b 单一叙述点)" % (label, path.name)
            )
        if len(errs) > 24:
            break
    return errs


def _check_single_narration(module_dir: Path, label: str) -> List[str]:
    """HuChoose axis / settle formula must not be re-taught everywhere."""
    errs: List[str] = []
    server_dir = module_dir / "design" / "server"
    if not server_dir.is_dir():
        return errs
    settle_formula_hosts: List[str] = []
    huchoose_essay_hosts: List[str] = []
    formula_re = re.compile(
        r"最终得分\s*=\s*底分|单方收付\s*=\s*底分\s*×",
        re.I,
    )
    huchoose_essay_re = re.compile(
        r"轴\s*A[\s\S]{0,80}?轴\s*B|轴\s*B[\s\S]{0,80}?轴\s*A",
        re.I,
    )
    for path in sorted(server_dir.glob("M-*.md")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        name = path.name
        if formula_re.search(text) and name not in (
            "M-settle.md",
            "M-flow.md",  # 允许一行指针级；下面用长度再收
        ):
            settle_formula_hosts.append(name)
        elif formula_re.search(text) and name == "M-flow.md":
            # M-flow 允许短指针；整段公式（>2 处「底分×」）算复述
            if len(re.findall(r"底分\s*[×xX*]", text)) >= 3:
                settle_formula_hosts.append(name)
        if huchoose_essay_re.search(text) and name not in (
            "M-step-hu-choose.md",
            "M-flow.md",
        ):
            # 需要一定篇幅才算「长文复述」
            if len(re.findall(r"轴\s*[AB]|HuChoose", text, re.I)) >= 6:
                huchoose_essay_hosts.append(name)
    if settle_formula_hosts:
        errs.append(
            "%s: settle formula retaught in %s; keep in M-settle only "
            "(pointer elsewhere; rules §15b 单一叙述点)"
            % (label, ", ".join(settle_formula_hosts[:6]))
        )
    if huchoose_essay_hosts:
        errs.append(
            "%s: HuChoose 轴 A/B essay in %s; keep in M-step-hu-choose "
            "(+ M-flow weld line; rules §15b 单一叙述点)"
            % (label, ", ".join(huchoose_essay_hosts[:6]))
        )
    return errs


def _parse_fan_enum_map(text: str) -> dict:
    out = {}
    for m in FAN_ENUM_ASSIGN_RE.finditer(text):
        out[m.group(1)] = m.group(2)
    return out


# TestFan 互斥范围：禁止把结构组/FAN-037 整表当「只留最高」一组（fw-mah-fan §2.1）
FAN_STRUCT_WHOLE_TABLE_RE = re.compile(
    r"(?:kStructuralFanPriority|结构组取高|IsStructuralFan).{0,160}"
    r"(?:留最高|只留最高|其余裁剪|命中集只留|整表只留)|"
    r"(?:留最高|只留最高|其余裁剪).{0,80}"
    r"(?:kStructuralFanPriority|结构组)|"
    r"(?:FAN-037|结构组).{0,48}(?:21\s*项|整表).{0,48}(?:取高|留最高|只留)",
    re.I | re.S,
)
FAN_MUTEX_SCOPED_OK_RE = re.compile(
    r"仅(?:对)?(?:互斥表)?声明的冲突组|"
    r"非全表(?:只留|互斥)|"
    r"未在互斥表声明.{0,24}(?:不裁|相容|相乘)",
    re.I,
)


def _check_fan_mutex_scope(module_dir: Path, label: str) -> List[str]:
    """M-algorithm TestFan 不得把结构组/FAN-037 整表当单一互斥组。"""
    path = module_dir / "design" / "server" / "M-algorithm.md"
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    if not FAN_STRUCT_WHOLE_TABLE_RE.search(text):
        return []
    if FAN_MUTEX_SCOPED_OK_RE.search(text):
        return []
    return [
        "%s: M-algorithm.md TestFan treats structural/FAN-037 table as "
        "one mutex-keep-highest group; mutex applies only to declared "
        "conflict groups (fw-mah-fan §2.1 / rules §10 Algorithm)" % label
    ]


def _check_fan_ids_from_hld(
    module_dir: Path, hld_text: str, label: str
) -> List[str]:
    """M-fantype kFT…=N must match hld §6 freeze (rules §15b)."""
    errs: List[str] = []
    fantype = module_dir / "design" / "server" / "M-fantype.md"
    if not fantype.is_file():
        return errs
    try:
        ft_text = fantype.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return errs
    for m in FAN_PLACEHOLDER_RE.finditer(ft_text):
        window = ft_text[max(0, m.start() - 80) : m.end() + 48]
        if re.search(r"禁止?|勿|不得|不要|纠偏|废止", window):
            continue
        errs.append(
            "%s: M-fantype.md still has 详设分配 placeholder; "
            "consume hld §6 enums (rules §15b 番型枚举)" % label
        )
        break
    hld_map = _parse_fan_enum_map(hld_text or "")
    ft_map = _parse_fan_enum_map(ft_text)
    if not ft_map:
        return errs
    if not hld_map:
        errs.append(
            "%s: M-fantype assigns kFT…=N but hld §6 has no frozen enums; "
            "re-run 3-design-arch or fill hld §6 (rules §15b 番型枚举)" % label
        )
        return errs
    mismatch = []
    for name, num in sorted(ft_map.items()):
        if name in hld_map and hld_map[name] != num:
            mismatch.append("%s hld=%s fantype=%s" % (name, hld_map[name], num))
    # fantype 多出来、hld 没有的也报（重分配嫌疑）
    extra = [n for n in ft_map if n not in hld_map]
    if mismatch:
        errs.append(
            "%s: fan enum mismatch vs hld §6: %s "
            "(rules §15b 番型枚举)" % (label, "; ".join(mismatch[:6]))
        )
    if len(extra) > 3:
        errs.append(
            "%s: M-fantype has %d kFT… not in hld §6 (e.g. %s); "
            "freeze in hld first (rules §15b 番型枚举)"
            % (label, len(extra), ", ".join(extra[:6]))
        )
    return errs


def _helper_defined(name: str, text: str) -> bool:
    """True if helper is declared/defined in same file (not merely called)."""
    esc = re.escape(name)
    pats = [
        r"(?:内部辅助|助手)[\s\S]{0,500}\b%s\b" % esc,
        r"^\s*[-*]\s*`?%s`?\s*[：:(]" % esc,
        r"`%s\s*\([^`]*\)`" % esc,
        r"###\s*FN-[^\n]*%s" % esc,
        # C++-ish decl only（避免命中伪代码调用参数列表）
        r"\b(?:bool|int(?:32_t|64_t)?|void|static|inline|auto|constexpr)"
        r"[^\n]{0,80}\b%s\s*\(" % esc,
        r"::%s\s*\(" % esc,
        r"^\s*%s\s*[：:]\s*" % esc,  # 行首 JokerLevelOf: …
    ]
    for p in pats:
        if re.search(p, text, re.M):
            return True
    if re.search(r"\b(?:CommonGame|Game)\w+::%s\b" % esc, text):
        return True
    return False


def _check_pseudo_helpers_defined(module_dir: Path, label: str) -> List[str]:
    """Flag undefined XxxOf/Pick*/Get* helpers in algorithm/fantype pseudo."""
    errs: List[str] = []
    server_dir = module_dir / "design" / "server"
    for name in ("M-algorithm.md", "M-fantype.md"):
        path = server_dir / name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        regions = re.findall(r"```[\s\S]*?```", text)
        regions.append(
            "\n".join(
                ln
                for ln in text.splitlines()
                if re.search(r"^\s*\d+\.|TestFan|实现步骤|Phase\s*\d", ln)
            )
        )
        blob = "\n".join(regions)
        dangling = []
        for h in sorted(set(PSEUDO_HELPER_CALL_RE.findall(blob))):
            if h in PSEUDO_HELPER_BUILTIN:
                continue
            # 只拦「易发明」助手：*Of / Pick*（Get*/Make*/Calc* 多属框架/同模块 API，不在此硬拦）
            if not (h.endswith("Of") or h.startswith("Pick")):
                continue
            if _helper_defined(h, text):
                continue
            dangling.append(h)
        if dangling:
            errs.append(
                "%s: %s pseudocode uses undefined helper(s) %s; "
                "declare in same file 内部辅助/FN (rules §15b 伪代码可执行)"
                % (label, name, ", ".join(dangling[:8]))
            )
    return errs


# 契约/框架 API 存在性：FN 标题里的禁用别名（api-signatures-short）
BANNED_FN_METHODS = {
    "OnEnd": "End",
    "OnActionEnd": "DoActionEnd",
    "BroadcastMessage": "GetContext()->Send*",
    "RegisterAllFans": "InitAlgorithm / AddFanType",
    "OnTimeout": "DealTimeOutAction",
    "FilterCombos": "GetPowerAndCombs / Judge",
    "CollectActions": "GetPowerAndCombs",
    "BuildPower": "MakePower / GetPowerAndCombs",
}
FN_METHOD_TITLE_RE = re.compile(
    r"^#{2,4}\s*FN-[A-Za-z0-9_-]+\s+`(?:[A-Za-z_]\w*::)?([A-Za-z_]\w*)`",
    re.M,
)


def _check_fn_api_aliases(corpus: str, label: str) -> List[str]:
    """Reject known-wrong framework API names in FN titles."""
    errs: List[str] = []
    for m in FN_METHOD_TITLE_RE.finditer(corpus):
        method = m.group(1)
        if method in BANNED_FN_METHODS:
            errs.append(
                "%s: FN uses banned API alias %s — use %s "
                "(api-signatures-short / rules 契约存在性)"
                % (label, method, BANNED_FN_METHODS[method])
            )
            if len(errs) > 12:
                break
    return errs


def _check_fn_no_strategy_one(corpus: str, label: str) -> List[str]:
    """① reuse must not become ### FN-* blueprints (rules §15b)."""
    errs: List[str] = []
    chunks = re.split(r"(?=^#{2,4}\s*FN-[A-Za-z0-9_-]+\b)", corpus, flags=re.M)
    for chunk in chunks:
        hm = FN_HEADING_RE.search(chunk)
        if not hm:
            continue
        fn_id = hm.group(1)
        head = chunk[:500]
        sm = FN_STRATEGY_ROW_RE.search(chunk)
        strategy = (sm.group(1) if sm else "").strip()
        one_only = bool(
            strategy
            and FN_STRATEGY_ONE_ONLY_RE.search(strategy)
            and not FN_STRATEGY_TWO_THREE_RE.search(strategy)
        )
        verify_point = bool(
            re.search(r"①\s*复用验证点|复用验证点", head)
            or re.search(r"实现步骤[（(]\s*①", chunk[:800])
        )
        if one_only or (verify_point and not FN_STRATEGY_TWO_THREE_RE.search(strategy)):
            errs.append(
                "%s: %s is ①-only / 复用验证点 FN; drop the FN block, "
                "use ①无override + ①父类覆盖 (rules §15b)" % (label, fn_id)
            )
            if len(errs) > 12:
                break
    return errs


def _check_inventory_one_no_fn(corpus: str, label: str) -> List[str]:
    """清单策略格为①时禁止挂完整 FN-module-nn（rules §15b）。"""
    errs: List[str] = []
    for raw in corpus.splitlines():
        line = raw.strip()
        if not line.startswith("|") or re.match(r"^\|\s*-+", line):
            continue
        if re.search(r"StepKey|场景|框架基类|FN ID|符号", line):
            continue
        if not ONE_STRATEGY_CELL_RE.search(line):
            continue
        if FN_STRATEGY_TWO_THREE_RE.search(line):
            continue
        if re.search(r"①\s*无\s*override|①无override", line):
            continue
        m = FULL_FN_ID_RE.search(line)
        if m:
            errs.append(
                "%s: inventory ① row must not carry FN id %s "
                "(use ①无override / ①父类覆盖; rules §15b): %s"
                % (label, m.group(0), line[:80])
            )
            if len(errs) > 12:
                break
    return errs


FN_STEP_MIN = 5
NUMBERED_STEP_RE = re.compile(r"^\s*\d+\.\s+\S", re.M)


def _check_fn_step_depth(corpus: str, label: str) -> List[str]:
    """②/③ FN must have ≥5 numbered implementation steps (rules §15b)."""
    errs: List[str] = []
    chunks = re.split(r"(?=^#{2,4}\s*FN-[A-Za-z0-9_-]+\b)", corpus, flags=re.M)
    for chunk in chunks:
        hm = FN_HEADING_RE.search(chunk)
        if not hm:
            continue
        fn_id = hm.group(1)
        sm = FN_STRATEGY_ROW_RE.search(chunk)
        strategy = (sm.group(1) if sm else "").strip()
        one_only = bool(
            strategy
            and FN_STRATEGY_ONE_ONLY_RE.search(strategy)
            and not FN_STRATEGY_TWO_THREE_RE.search(strategy)
        )
        if one_only:
            continue
        if re.search(r"实现步骤[（(]\s*①", chunk[:800]):
            continue
        body_m = re.search(r"\*\*实现步骤\*\*|实现步骤\s*[:：]", chunk)
        body = chunk[body_m.end() :] if body_m else chunk
        n = len(NUMBERED_STEP_RE.findall(body))
        if n < FN_STEP_MIN:
            errs.append(
                "%s: %s has %d numbered implementation steps; "
                "②/③ FN need 5–15 (rules §15b)"
                % (label, fn_id, n)
            )
            if len(errs) > 20:
                break
    return errs


def _check_fn_blueprint(
    module_dir: Path, server_text: str, label: str
) -> List[str]:
    errs: List[str] = []
    if not L1_SECTION_RE.search(server_text):
        errs.append(
            "%s: missing §15 模块函数蓝图 index / design/server/ link "
            "(rules §15b)" % label
        )
    corpus = _load_design_l1_corpus(module_dir, server_text)
    fn_ids = set(FN_HEADING_RE.findall(corpus))
    if len(fn_ids) < 1:
        errs.append(
            "%s: no ### FN-* headings under design_server.md or "
            "design/server/*.md (rules §15b)" % label
        )
    errs.extend(_check_fn_no_strategy_one(corpus, label))
    errs.extend(_check_fn_api_aliases(corpus, label))
    errs.extend(_check_inventory_one_no_fn(corpus, label))
    errs.extend(_check_fn_step_depth(corpus, label))

    # Step 全表（优先 M-flow.md）②/③ 行须带 FN 锚点
    flow = _read_m_flow(module_dir)
    sec6, _sec7 = _slice_step_table_and_weld(flow)
    if not sec6:
        sec6, _sec7 = _slice_step_table_and_weld(corpus)
    if sec6 and fn_ids:
        for raw in sec6.splitlines():
            line = raw.strip()
            if not line.startswith("|") or re.match(r"^\|\s*-+", line):
                continue
            if re.search(r"StepKey|场景|框架基类", line):
                continue
            if not re.search(r"[②③]|override|新建", line):
                continue
            if re.search(r"①\s*无\s*override|①无override|CreateStep<\s*父", line):
                continue
            if not FN_ANCHOR_RE.search(line) and "design/server" not in line:
                cells = [c.strip() for c in line.strip("|").split("|")]
                if len(cells) >= 5:
                    errs.append(
                        "%s: Step 全表 ②/③ row missing FN锚点: %s"
                        % (label, line[:80])
                    )
                    if len(errs) > 12:
                        break

    # SPEC coverage (hard prefixes) — warn-level as FAIL for gap list
    index_path = module_dir / "spec_index.md"
    if index_path.is_file() and fn_ids:
        index_text = index_path.read_text(encoding="utf-8", errors="replace")
        needed: Set[str] = set()
        for m in SPEC_ID_RE.finditer(index_text):
            pref, num = m.group(1), m.group(2)
            if pref in HARD_SPEC_PREFIXES:
                needed.add("%s-%s" % (pref, num))
        covered: Set[str] = set()
        for m in SPEC_ID_RE.finditer(corpus):
            pref, num = m.group(1), m.group(2)
            if pref in HARD_SPEC_PREFIXES:
                covered.add("%s-%s" % (pref, num))
        for m in PARENT_COVER_RE.finditer(corpus):
            for sm in SPEC_ID_RE.finditer(m.group(1)):
                covered.add("%s-%s" % (sm.group(1), sm.group(2)))
        missing = sorted(needed - covered)
        # Soft threshold: only fail if many gaps (pilot modules may be partial)
        # Require: if any FN exists, at least cover HU+SETTLE when those exist in index
        critical = [x for x in missing if x.startswith(("HU-", "SETTLE-"))]
        if len(critical) > 0 and len(fn_ids) >= 3:
            # allow partial pilot: fail only when design claims §15 index but
            # critical uncovered ratio high
            hu_settle_needed = [x for x in needed if x.startswith(("HU-", "SETTLE-"))]
            if hu_settle_needed:
                ratio = len(critical) / max(1, len(hu_settle_needed))
                if ratio > 0.5:
                    sample = ", ".join(critical[:8])
                    errs.append(
                        "%s: >50%% HU/SETTLE specs not linked to FN or "
                        "①父类覆盖 (e.g. %s); see rules §15b" % (label, sample)
                    )
    return errs


# L0 禁止写成 task 排期 / 禁止把 FN 正文堆进 design_server.md
# 不含裸「写码排期」：L0 边界句「写码排期：留给 5-task」属合法指针
SCHEDULE_LEAK_RE = re.compile(
    r"任务阶段顺序|"
    r"\bP0-[a-g]\b|"
    r"阶段\s*0[：:].{0,24}确认.{0,12}design-arch|"
    r"^\s*depends:\s*T\d{3}\b|"
    r"^\s*-\s*\[[ xX]\]\s*T\d{3}\s+P[01]\b",
    re.I | re.M,
)
SCHEDULE_BOUNDARY_OK = re.compile(
    r"留给\s*`?5-task|task_server\.md|禁止.{0,12}(?:写码排期|写码先后|P0-)",
    re.I,
)
# 厚 L0 特征：整份 Step/Config 全表仍写在 design_server.md
L0_FAT_INVENTORY_RE = re.compile(
    r"#{1,4}\s*6[\.\s].*Step\s*全表|#{1,4}\s*11\.2\s*ServerConfig|"
    r"#{1,4}\s*2\.2\s*消息增量清单",
    re.I,
)
L0_MAX_LINES = 180
L0_MAX_TABLE_ROWS = 80


def _count_table_rows(text: str) -> int:
    n = 0
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        if re.match(r"^\|\s*-+", s):
            continue
        n += 1
    return n


def _check_l0_index(text: str, label: str) -> List[str]:
    """design_server.md must stay a thin module index (rules §15b)."""
    errs: List[str] = []
    for m in SCHEDULE_LEAK_RE.finditer(text):
        window = text[max(0, m.start() - 48) : m.end() + 64]
        if SCHEDULE_BOUNDARY_OK.search(window):
            continue
        errs.append(
            "%s: L0 looks like task schedule (hit %r); "
            "scheduling belongs in 5-task task_server.md (rules §15b)"
            % (label, m.group(0))
        )
        break
    fn_in_l0 = FN_HEADING_RE.findall(text)
    if len(fn_in_l0) >= 3:
        errs.append(
            "%s: design_server.md contains %d ### FN-* bodies; "
            "move to design/server/M-*.md (L0 = index only; rules §15b)"
            % (label, len(fn_in_l0))
        )
    if not L1_SECTION_RE.search(text):
        errs.append(
            "%s: missing module index / design/server/ link (rules §15b)" % label
        )
    if not re.search(
        r"消息冻结|配置\s*key\s*冻结|§\s*4\.1|§\s*3\.1|l0_from_hld",
        text,
        re.I,
    ):
        errs.append(
            "%s: L0 index must cite hld §4.1/§3.1 or l0_from_hld "
            "(rules 契约消费)" % label
        )
    lines = len(text.splitlines())
    rows = _count_table_rows(text)
    if L0_FAT_INVENTORY_RE.search(text) or lines > L0_MAX_LINES or rows > L0_MAX_TABLE_ROWS:
        errs.append(
            "%s: L0 too fat (lines=%d table_rows=%d); keep design_server.md "
            "as module index only — put Step/Config/flow inventories in "
            "design/server/M-*.md (rules §15b; limits lines≤%d rows≤%d)"
            % (label, lines, rows, L0_MAX_LINES, L0_MAX_TABLE_ROWS)
        )
    return errs


def check_server(
    text: str, label: str, hld_text: str = "", module_dir: Optional[Path] = None
) -> List[str]:
    # 清单/环件/mermaid/风险：扫 L0+L1 语料（清单真源在 design/server）
    corpus = (
        _load_design_l1_corpus(module_dir, text) if module_dir is not None else text
    )
    errs = _check_inventories(corpus, label, SERVER_INVENTORIES)
    miss = [k for k, pat in RING_PARTS.items() if not pat.search(corpus)]
    if miss:
        errs.append("%s: Step ring miss %s" % (label, ",".join(miss)))
    if hld_text and not re.search(
        r"消息冻结|4\.1\s*协议|1\.1\s*消息|协议清单|全限定消息名",
        hld_text,
    ):
        errs.append(
            "hld.md: missing §4.1 消息冻结表; re-run 3-design-arch"
        )
    if hld_text and not re.search(r"配置\s*key\s*冻结|JSON\s*字段名", hld_text):
        errs.append(
            "hld.md: missing §3.1 配置冻结表; re-run 3-design-arch"
        )
    errs.extend(_check_create_step_vs_class(corpus, label, module_dir))
    errs.extend(_check_flow_consistency(corpus, label, hld_text))
    errs.extend(_check_layering_and_specials(corpus, label))
    errs.extend(_check_impl_risks(corpus, label))
    errs.extend(_check_max_mult_vs_freeze(corpus, label, hld_text, module_dir))
    errs.extend(_check_blocked_inherit(text, label, module_dir))
    errs.extend(_check_l0_index(text, label))
    if module_dir is not None:
        errs.extend(_check_design_dirs(module_dir, label))
        errs.extend(_check_human_summary(module_dir, label))
        errs.extend(_check_module_structure(module_dir, label))
        errs.extend(_check_reuse_module_budget(module_dir, label))
        errs.extend(_check_single_narration(module_dir, label))
        errs.extend(_check_fan_ids_from_hld(module_dir, hld_text, label))
        errs.extend(_check_fan_mutex_scope(module_dir, label))
        errs.extend(_check_pseudo_helpers_defined(module_dir, label))
        errs.extend(_check_fn_blueprint(module_dir, text, label))
        errs.extend(_check_spec_action_limit_to_judge(label, module_dir))
        errs.extend(_check_tile_suit_encode(label, module_dir))
        errs.extend(_check_new_step_identity_design(label, module_dir))
        errs.extend(_check_step_class_across_modules(module_dir, label))
        errs.extend(_check_delta_keep_facts_design(module_dir, label))
        errs.extend(_check_fn_class_vs_step_table(module_dir, corpus, label))
        errs.extend(_check_step_table_action_rows(module_dir, label))
        errs.extend(_check_axis_a_l0_vs_flow(module_dir, label))
        errs.extend(_check_code_tree_duo_xiang(module_dir, label))
        errs.extend(_check_first_game_common_class(module_dir, label))
        errs.extend(_check_config_keys_match_hld(module_dir, hld_text, label))
        errs.extend(_check_l0_planned_files(module_dir, label))
        errs.extend(_check_one_hu_vs_multi(module_dir, label))
        errs.extend(_check_hu_synth_judge(module_dir, label))
        errs.extend(_check_isfan_fn_cap(module_dir, label))
        errs.extend(_check_fill_matches_game_state(module_dir, corpus, label))
        errs.extend(_check_settle_named_parts(module_dir, label))
    return errs


def check_client(text: str, label: str) -> List[str]:
    return _check_inventories(text, label, CLIENT_INVENTORIES)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument(
        "--lane",
        default="server",
        help="server|client|both (default server; aliases: 逻辑=server)",
    )
    ap.add_argument(
        "--file",
        default="",
        help="optional single file override (relative to module-dir)",
    )
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir)
    if not module_dir.is_dir():
        print("[ERR] module-dir not found: %s" % module_dir, flush=True)
        return 2

    try:
        lane = norm_lane(args.lane)
    except ValueError as e:
        print("[ERR] %s" % e, flush=True)
        return 1

    targets: List[Tuple[str, Path, str]] = []
    if args.file:
        p = module_dir / args.file
        kind = "server" if "server" in args.file else "client"
        targets.append((kind, p, args.file))
    else:
        for ln in expand_lanes(lane):
            name = "design_server.md" if ln == "server" else "design_client.md"
            targets.append((ln, module_dir / name, name))

    hld_path = module_dir / "hld.md"
    hld_text = (
        hld_path.read_text(encoding="utf-8", errors="replace")
        if hld_path.is_file()
        else ""
    )

    # Windows GBK 控制台避免 ✅ 等字符炸 print
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(errors="replace")  # type: ignore[attr-defined]
            sys.stderr.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass

    errs: List[str] = []
    for kind, path, label in targets:
        if not path.is_file():
            print("[ERR] missing: %s" % path.as_posix(), flush=True)
            return 2
        text = path.read_text(encoding="utf-8", errors="replace")
        if kind == "server":
            errs.extend(check_server(text, label, hld_text, module_dir))
        else:
            errs.extend(check_client(text, label))

    def _safe_print(msg: str) -> None:
        try:
            print(msg, flush=True)
        except UnicodeEncodeError:
            enc = getattr(sys.stdout, "encoding", None) or "utf-8"
            sys.stdout.buffer.write(
                (msg + "\n").encode(enc, errors="replace")
            )
            sys.stdout.flush()

    if errs:
        for e in errs:
            _safe_print("[FAIL] %s" % e)
        _safe_print("[FAIL] %d violation(s)" % len(errs))
        return 3
    _safe_print(
        "[OK] design gates passed lane=%s files=%s"
        % (lane, ",".join(t[2] for t in targets))
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

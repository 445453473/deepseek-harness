# @xc.asset id: tpl-tk-script-check-task-md
# @layer: tpl
# @stage: tk
# @profile: game-mahjong
# @purpose: tpl-tk-script-check-task-md
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""Lint task.md against weak-model fine-split / token budget rules.

Usage:
  py -3 check_task_md.py --module-dir .xflow/xc/xtemp/<module>
  py -3 check_task_md.py --module-dir ... --lane server
  py -3 check_task_md.py --module-dir ... --strong-model
  py -3 check_task_md.py --module-dir ... --require-delivery

Requires Python 3.8+.
Exit: 0 ok; 2 missing file; 3 violations.

Task ID forms: T001 / T012a (one letter suffix). See task_id_lib.py.

Server extra gates (rules/01 §4 / §5 / §5.3 / §5.4 / §5.5 / §0.1b / §0.1c; rules/02 §1–§2.3):
InitStep weld union + Chi + specialty Steps (incl. HuanZhang/DingQue),
first-game InitStep single locus, welded ③ Execute not P1,
TestFan mutex scoped to declared conflict groups,
fan/CFG + OP/HU/SETTLE/BASE/FLOW「覆盖:」
vs spec_index, Wait/Context SPEC domain, override「仅差异」; scaffold path hardmap;
new-series CMakeLists wiring; Step 契约 depends→Context; 弱模型密集域须有足够 P1;
同 path .cpp 增量卡预算（fan_type 豁免）；design L1 FN 全量须被任务引用；
设计锚点符号须进完成标准；Send/Fill/Calc/Execute 不得只挂契约（Send/Fill 须 P0）；
§3.2 ③ 枚举须进 define 卡；W2 不得删 shard Msg/Send/Set/k* 凑 180；
Data 派生查询进契约；焊装 CreateStep 类名对齐 M-flow。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set

# tools/common on path (profile script → repo tools)
# scripts→task→game-mahjong→template→knowledge→xc→.xflow→repo
_REPO = Path(__file__).resolve().parents[7]
_COMMON = _REPO / ".xflow" / "xc" / "tools" / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

from task_id_lib import (
    LOOKS_LIKE_TASK_RE,
    TASK_LINE_RE,
    base_tid,
    norm_tid,
    split_depends,
)

FIELD_RE = re.compile(
    r"^\s*(depends|完成标准|覆盖|约束|切面|设计锚点)\s*[:：]\s*(.+?)\s*$"
)
DESIGN_ANCHOR_RE = re.compile(r"\bFN-[A-Za-z0-9_-]+\b")
FN_HEADING_RE = re.compile(r"^#{2,4}\s*(FN-[A-Za-z0-9_-]+)\b", re.M)
# ### FN-xxx `Class::Method` 或 ### FN-xxx Class::Method
FN_HEADING_METHOD_RE = re.compile(
    r"^#{2,4}\s*(FN-[A-Za-z0-9_-]+)\s*[`]?([A-Za-z_][\w:]*)[`']?",
    re.M,
)
CREATE_STEP_CLASS_RE = re.compile(r"CreateStep\s*<\s*(\w+)\s*>")
DATA_DERIVED_LINE_RE = re.compile(r"派生查询")
DATA_METHOD_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)\s*\(")
NEED_ANCHOR_RE = re.compile(
    r"com_hu|com_result|com_action|fan_type|server_data|server_config|"
    r"game_context|CheckHu|CalcWinLost|LoadBoxJson",
    re.I,
)
ANCHOR_EXEMPT_RE = re.compile(
    r"id_registry|\.proto\b|CMakeLists|stub|空派生|焊装|CreateStep|冒烟",
    re.I,
)
# 弱模型：密集域存在时 P1 下限 = max(3, dense//8)
P1_DENSE_MIN_CARDS = 6
P1_DENSE_FLOOR = 3
P1_DENSE_DIVISOR = 8
# FAN-003~029 与 FAN-003~FAN-056 两种范围省略都拦
RANGE_OMIT_RE = re.compile(
    r"[A-Za-z]+-?\d+\s*~\s*\d+|"
    r"[A-Za-z]+-\d+\s*~\s*[A-Za-z]+-\d+"
)
SPEC_ID_RE = re.compile(r"\b(?:SPEC-)?([A-Z]+)-(\d+)\b")
DENSE_RE = re.compile(
    r"(com_hu|com_result|fan_type|com_action|CheckHu|CalcWinLost|GetPowerAndCombs|"
    r"HuStep|ResultStep|番型|胡牌|结算|opMask|game_context|SendScene|FillMsg)",
    re.I,
)
FAT_PHRASE_RE = re.compile(
    r"(54\s*番型|全部判定|所有判定|InitDefaultRegistry|LoadFanList|"
    r"ResolveHighestFans|FanEntry\s*注册表|静态\s*map.*番|"
    r"手写\s*Get/?Set|成对\s*Get/?Set|裸\s*private.*成员|"
    r"仅运行时上下文容器|牌墙引用.*骰子缓存|不含状态机判定)",
    re.I,
)
# Config 把 fanList/54 行当番真相源（应 SetFanMult + FanType/焊装）
CONFIG_FAN_TRUTH_RE = re.compile(
    r"fanList[^\n]{0,48}(?:54\s*行|加载)|"
    r"(?:加载|读取)\s*54\s*行|"
    r"HangzhouMahjongFan[^\n]{0,24}加载|"
    r"Config[^\n]{0,40}(?:54\s*番|fanList[^\n]{0,20}真相)",
    re.I,
)
CONFIG_FAN_TRUTH_OK_RE = re.compile(r"禁止|勿|不要|非真相源|禁.*fanList.*真相", re.I)
# Config 禁止把父层已有字段写成 AutoProperty 交付（见 data-config-short §3）
CONFIG_PARENT_FIELD_PARALLEL_RE = re.compile(
    r"AutoProperty\s*\([^)\n]*\b(?:player_count|base_score|max_mult|suit_count|"
    r"zhuang_type|first_count|is_joker|bot_enable|tax|self_take_mult_type)\b|"
    r"(?:声明|AutoProperty)[^\n]{0,48}\b(?:player_count|base_score|max_mult|suit_count)\b|"
    r"\b(?:player_count|base_score|max_mult|suit_count)\b[^\n]{0,24}AutoProperty|"
    r"(?:InitConfigByGold|金币场)[^\n]{0,100}(?:SetPlayerCount|playerCount\s*=\s*\d+)|"
    r"Config[^\n]{0,40}(?:再声明|平行).{0,20}(?:player_count|base_score)",
    re.I,
)
CONFIG_PARENT_FIELD_OK_RE = re.compile(
    r"(?:禁止|勿|不要).{0,24}(?:再声明|平行|AutoProperty).{0,24}"
    r"(?:player_count|base_score|max_mult|suit_count)|"
    r"(?:player_count|人数).{0,24}(?:走|用|落点)\s*BaseData|"
    r"(?:base_score|底分).{0,24}(?:走|用)\s*BaseConfig|"
    r"父类已有.{0,16}不(?:再)?声明|"
    r"不(?:再)?声明.{0,24}(?:player_count|base_score)",
    re.I,
)
# Config 禁止把创房 JSON 解析写进 InitConfigByBox（应 Logic LoadBoxJsonConfig）
CONFIG_JSON_IN_INIT_RE = re.compile(
    r"InitConfigByBox\s*\([^)\n]*(?:Json|json|nlohmann)|"
    r"InitConfigByBox[^\n]{0,80}(?:从\s*JSON|读(?:取)?\s*JSON|解析\s*JSON|"
    r"config\.contains|SafeGetJson|Json::Value)|"
    r"(?:ServerConfig|Config)[^\n]{0,40}InitConfigByBox[^\n]{0,60}"
    r"(?:contains|SafeGetJson|创房\s*JSON)|"
    r"InitConfigByBox[^\n]{0,40}覆盖参数默认值|"
    r"CFG-\d+[^\n]{0,40}InitConfigByBox[^\n]{0,40}JSON|"
    r"InitConfigByBox[^\n]{0,60}CFG-001",
    re.I,
)
CONFIG_JSON_IN_INIT_OK_RE = re.compile(
    r"(?:禁止|勿|不要).{0,32}(?:InitConfigByBox.{0,24}JSON|JSON.{0,24}InitConfigByBox|"
    r"Config.{0,16}解析|带\s*JSON\s*入参)|"
    r"只设默认|无\s*JSON\s*入参|"
    r"LoadBoxJsonConfig|LoadGoldJsonConfig|"
    r"JSON.{0,24}(?:走|在)\s*Logic",
    re.I,
)
CONTEXT_PATH_RE = re.compile(r"context\.(h|cpp)`|common_game_context|game_context", re.I)
CONTEXT_OK_RE = re.compile(
    r"SendSceneOnRelink|SendNotify|SendDeal|FillMsg|GetSvrData|协议出口|pb\.h",
    re.I,
)
# Forbid task text that lures weak models to read live gzmj sources
GZMJ_PATH_LURE_RE = re.compile(
    r"对照\s*game_gzmj|对齐\s*gzmj|game_gzmj/[^\s`]+|src/game_gzmj/",
    re.I,
)
GZMJ_LURE_OK_RE = re.compile(
    r"禁止|勿|不要|oracle|抽检|非必读|不为.*必读|禁.*对照",
    re.I,
)
# Parallel full-stack protocol (anti parent-first incremental / empty import lml)
# Only real .proto authoring cards (not .pb.h verify)
PROTO_PATH_RE = re.compile(r"`[^`]*\.proto`|\.proto\b", re.I)
PROTO_REUSE_RE = re.compile(
    r"lml_protocol\.\*|复用\s*lml|lml_protocol\.\w+|框架增量|增量\s*XYID|"
    r"父类优先|①\s*lml|lml→|series→|符合\s*proto-short|"
    r"CombInfo|MsgStartGame|MsgPlayerMah|MsgJoker|WinLost|MsgHuItem|MLXY_",
    re.I,
)
# 任务完成标准禁止把「平行能力袋」写成交付目标（能力表见 proto-short §0.1）
PROTO_CAPABILITY_PARALLEL_RE = re.compile(
    r"MsgCaiShenUnveil\w*|CaiShenUnveilNotify|"
    r"自建\s*财神\s*(揭晓|通知|包)|玩法\s*财神\s*揭晓\s*Msg|"
    r"message\s+ScoreItem|自建\s*ScoreItem|平行\s*ScoreItem|"
    r"ScoreItem\s*\{?\s*seat|"
    r"用\s*FanItem\s*替代|FanItem\s*替代\s*(MsgHu|HuEx)|"
    r"自建\s*FanItem\s*袋",
    re.I,
)
PROTO_CAPABILITY_OK_RE = re.compile(
    r"禁止|勿|不要|改用|复用\s*MsgJoker|复用\s*WinLost|符合\s*proto-short|"
    r"MsgJoker|MLXY_JOKER|WinLost|MsgHuItem|MsgHuEx",
    re.I,
)
PROTO_PARALLEL_RE = re.compile(
    r"平行全家桶|空\s*import|语义袋|"
    r"HzmjSeatInfo|HzmjMeldInfo|HzmjOpInfo|"
    r"1001\s*[~\-–—]\s*1009|1001~1009|1001-1009|"
    r"自建\s*(Enter|Ready|Start|Deal|Op|Notify|Hu|Settle)|"
    r"玩法\s*XYID\s*段\s*1001|"
    r"9\s*cmd\s*message|"
    r"按需\s*import\s*框架",
    re.I,
)
# 验收里若出现「禁止/纠偏/父类优先」等否定词，不把禁令原文当平行协议阳性
PROTO_PARALLEL_OK_RE = re.compile(
    r"纠偏|禁止平行|禁平行|禁自建|父类优先|禁业务\s*enum|禁.*进\s*\.?proto",
    re.I,
)
# 完成标准/主行若把 1001-1009 写成交付目标 → 一律失败（约束写「纠偏」不能豁免）
PROTO_STD_PARALLEL_ID_RE = re.compile(
    r"1001\s*[~\-–—]\s*1009|"
    r"kId\s*1001|"
    r"玩法增量[^\n]{0,40}1001|"
    r"增量\s*(?:Msg\+)?MSGID[^\n]{0,40}1001",
    re.I,
)
# 作者态在 design-arch：T001/T002 须同步/确认，禁止「从零落地/编写」
# 注意：勿用裸 `protocol/`（路径里到处都有）
PROTO_SYNC_OK_RE = re.compile(
    r"同步\s*/?\s*确认|同步自|确认\s*design-arch|design-arch|"
    r"validate_proto|sync_proto_to_code_root|"
    r"xtemp/\S+/protocol/|与\s*design-arch|已落盘|拷贝自\s*design-arch|"
    r"禁止从零编写|禁从零",
    re.I,
)
PROTO_FROM_SCRATCH_RE = re.compile(
    r"从零\s*(编写|生成|落地|自建)|自行\s*编写\s*\.?proto|"
    r"新建\s*完整\s*(系列|玩法)?\s*协议|"
    r"本阶段\s*(编写|落地)\s*\.?proto|"
    r"落地系列公共协议|落地玩法专属协议",
    re.I,
)
# Start/Op 焊装或 Logic 验收禁「按 proto 1003 路由」平行 cmd
PARALLEL_CMD_ROUTE_RE = re.compile(
    r"按\s*proto\s*100[1-9]|"
    r"proto\s*100[1-9]\s*路由|"
    r"HandleStart[^\n]{0,48}100[1-9]|"
    r"HandleOp[^\n]{0,48}100[1-9]|"
    r"HandleMessage[^\n]{0,48}100[1-9]",
    re.I,
)
PARALLEL_CMD_ROUTE_OK_RE = re.compile(r"禁止|勿|不要|禁路由|纠偏", re.I)
START_OP_WELD_RE = re.compile(r"焊装\s*Start|Start/Op|HandleStart|HandleOp\s*闭环", re.I)
# 仅对局 Logic 零件/实现卡（焊装/冒烟挂 game_logic 路径时豁免完整边界句式）
LOGIC_PATH_RE = re.compile(r"common_game_logic\.(h|cpp)", re.I)
LOGIC_GOAL_RE = re.compile(
    r"落地\s*(Common)?GameLogic|CommonGameLogic|HandleMessage|OnGameStart|"
    r"GameLogic\s*路由|HandleEnter|HandleReady",
    re.I,
)
LOGIC_EXEMPT_RE = re.compile(r"焊装|冒烟|核对|联调|stub\s+Game", re.I)
LOGIC_BAD_RE = re.compile(
    r"HzmjCmdId|kRequestId\w*Enter|kRequestId\w*Ready|"
    r"路由\s*1001|HandleMessage.*1001\s*~\s*1009|"
    r"Enter/Ready|进房.*准备.*Logic|"
    r"logic\.h.*CmdId|内嵌\s*CmdId",
    re.I,
)
LOGIC_OK_RE = re.compile(
    r"OnGameStart|开始游戏|lml.*XYID|XYID\s*段|转\s*Context|"
    r"无内嵌\s*CmdId|禁(止)?内嵌\s*CmdId|不(属于|进)\s*Logic",
    re.I,
)
DEFINE_CMD_IN_LOGIC_RE = re.compile(
    r"common_game_logic\.h.*(?:CmdId|kRequestId)|"
    r"(?:CmdId|kRequestId).*(?:放|写|嵌).*logic\.h",
    re.I,
)
# Document-level gates (rules/01 §4 / §5 / §5.1)
STUB_KIND_PATTERNS = {
    "Algorithm": re.compile(r"stub\s+GameAlgorithm|GameAlgorithm\s*:.*CommonGameAlgorithm", re.I),
    "Context": re.compile(r"stub\s+GameContext|GameContext\s*:.*CommonGameContext", re.I),
    "Init": re.compile(r"stub\s+GameInit|GameInit\s*:.*CommonGameInit", re.I),
    "FanType": re.compile(r"stub\s+GameFanType|GameFanType\s*:.*CommonGameFanType", re.I),
    "ServerData": re.compile(
        r"stub\s+(Game)?ServerData|ServerData\s*:.*CommonGameServerData", re.I
    ),
    "ServerConfig": re.compile(
        r"stub\s+(Game)?ServerConfig|ServerConfig\s*:.*CommonGameServerConfig", re.I
    ),
}
BARE_NINE_CMD_RE = re.compile(r"(?<![+\w])9\s*cmd(?![+\w])|九\s*cmd|9\s*条\s*cmd", re.I)
LML_INC_OK_RE = re.compile(r"lml|增量\s*XYID|框架增量", re.I)
# 完整环校验：仅「完整图 / SetFirst·SetResult / 行牌环」焊装卡；CreateStep 挂接分卡不强制全环
INITSTEP_WELD_RE = re.compile(
    r"焊装\s*InitStep\s*完整|InitStep\s*完整\s*Step|完整\s*Step\s*图|"
    r"焊装\s*InitStep.*SetFirst|焊装\s*InitStep.*行牌环",
    re.I,
)
# depends 预算：所有 InitStep 焊装卡（含 CreateStep 挂接）
INITSTEP_ANY_WELD_RE = re.compile(r"焊装\s*InitStep|InitStep\s*焊装", re.I)
FAN_WELD_RE = re.compile(r"焊装.*番|番型注册|AddFanType", re.I)
SMOKE_RE = re.compile(r"冒烟|smoke", re.I)
# 工程内建已接 CMake 的系列；其它 game_* 视为新建系列，须有 CMake 卡
BUILTIN_CMAKE_SERIES = frozenset({"simple", "scmj", "gzmj"})
SERIES_IN_PATH_RE = re.compile(r"(?:^|/)game_([a-z0-9]+)/", re.I)
CMAKE_CARD_RE = re.compile(
    r"CMakeLists\.txt|cmake-short|REGISTERED_GAMES|add_game_targets|"
    r"CMake\s*接入|工程接入|cmake\s*工程",
    re.I,
)
CMAKE_THREE_RE = re.compile(
    r"(?:扫描|白名单|系列目录).{0,40}(?:common_game|源码收集)|"
    r"(?:common_game|源码收集).{0,40}(?:add_game_targets|注册|目标)|"
    r"add_game_targets|REGISTERED_GAMES|server_debug",
    re.I,
)
DATA_H_RE = re.compile(r"common_game_server_data\.h", re.I)
DATA_CPP_RE = re.compile(r"common_game_server_data\.cpp", re.I)
CFG_H_RE = re.compile(r"common_game_server_config\.h", re.I)
CFG_CPP_RE = re.compile(r"common_game_server_config\.cpp", re.I)
BACKTICK_PATH_RE = re.compile(r"`([^`]+)`")
# 脚手架路径硬映射（rules/01 §4 · step-types-short）：反模式写死，与 design-detail 闸门对齐
LOGIC_INIT_IN_COM_GAME_RE = re.compile(
    r"common_game[/\\]com_game[/\\]common_game_(?:logic|init)\.",
    re.I,
)
PATH_BAD_STEPS_DIR_RE = re.compile(
    r"common_game[/\\]steps?(?:[/\\]|\s|`|\||$)",
    re.I,
)
STUB_BAD_GAME_SERVER_DATA_RE = re.compile(
    r"(?:_server/|<game>_server/)game_server_data\.(?:h|cpp)",
    re.I,
)
STUB_BAD_GAME_SERVER_CONFIG_RE = re.compile(
    r"(?:_server/|<game>_server/)game_server_config\.(?:h|cpp)",
    re.I,
)
# Chi/Chow 误填框架基类 ActionStep；禁填句式豁免
CHI_BAD_ACTIONSTEP_RE = re.compile(
    r"(?:Chow|Chi)(?:Step)?[^\n`]{0,60}(?:基类|继承|framework)[^\n`]{0,40}`?ActionStep`?|"
    r"基类\s*`?ActionStep`?[^\n`]{0,40}(?:Chow|Chi)|"
    r"CommonGameChowStep[^\n`]{0,48}`?ActionStep`?",
    re.I,
)
CHI_BAD_ACTIONSTEP_OK_RE = re.compile(
    r"(?:禁止|勿|不要|禁填|非).{0,16}`?ActionStep`?|"
    r"`?ActionStep`?.{0,24}(?:禁止|勿|不管|多路)",
    re.I,
)
# HuChoose 误填框架基类 HuStep（应为 HuChooseStep）
HUCHOOSE_BAD_HUSTEP_RE = re.compile(
    r"HuChoose(?:Step)?[^\n`]{0,60}(?:基类|继承|framework)[^\n`]{0,40}`?HuStep`?(?!Choose)|"
    r"基类\s*`?HuStep`?[^\n`]{0,40}HuChoose|"
    r"CommonGameHuChooseStep[^\n`]{0,48}(?<!HuChoose)`?HuStep`?(?!Choose)",
    re.I,
)
HUCHOOSE_BAD_HUSTEP_OK_RE = re.compile(
    r"(?:禁止|勿|不要|禁填|非).{0,16}`?HuStep`?|"
    r"`?HuStep`?.{0,24}(?:禁止|勿|只管胡)",
    re.I,
)
PATH_HARDMAP_OK_RE = re.compile(
    r"(?:禁止|勿|不要|禁自造).{0,32}"
    r"(?:com_game/common_game_(?:logic|init)|common_game/steps?|"
    r"game_server_data|game_server_config)",
    re.I,
)
# Action 权限分层（rules/01 §4.1 · step-types-short §3.1）
ACTION_CARD_RE = re.compile(
    r"com_action|ActionStep|GetPowerAndCombs|Action\s*权限|行动权限",
    re.I,
)
ACTION_INVENTED_API_RE = re.compile(
    r"\b(?:FilterCombos|CollectActions|BuildPower|DispatchActions|OnNoResponse)\b"
)
ACTION_QUE_YI_SE_ACCEPT_RE = re.compile(
    r"缺一色去万|缺一色[^\n]{0,40}(?:剔|过滤)|"
    r"(?:剔|过滤)[^\n]{0,40}万[^\n]{0,20}组合|"
    r"保险层[^\n]{0,24}缺一色|缺一色[^\n]{0,24}保险层",
    re.I,
)
ACTION_SINGLE_PERM_ACCEPT_RE = re.compile(
    r"(?:只碰不吃|字牌不可吃)",
    re.I,
)
ACTION_LAYER_OK_RE = re.compile(
    r"禁止|勿|不要|纠偏|应在\s*Judge|ChowStep::Judge|InitSuits",
    re.I,
)
# 实现卡禁止「空实现可编译」交差业务 SPEC
EMPTY_IMPL_ACCEPT_RE = re.compile(r"空实现可编译|空实现\s*可\s*编|骨架空实现", re.I)
BUSINESS_COV_RE = re.compile(
    r"\b(?:HU|SETTLE|FAN|OP|FLOW|CFG|BASE)-\d+\b",
    re.I,
)
IMPL_GOAL_RE = re.compile(r"实现|落地|主路径|Calc|CheckHu|SendJoker|Clamp|ExtraMult", re.I)
INITSTEP_RING_KEYS = ("Action", "Take", "Play", "Wait", "Hu", "Result")
# CreateStep / SetFirst 等任意 InitStep 焊装都参与「环并集」校验（不只「完整环」卡）
INITSTEP_RING_WELD_RE = re.compile(
    r"焊装\s*InitStep|InitStep\s*焊装|CreateStep\s*挂接|"
    r"SetFirst\s*\+?\s*SetResult|SetFirstStep|行牌环|完整\s*Step",
    re.I,
)
CHI_PATH_RE = re.compile(r"com_chi|ChiStep|BoxChi", re.I)
COMMON_CHI_PATH_RE = re.compile(r"common_game_com_chi", re.I)
SERVER_CHI_PATH_RE = re.compile(
    r"(?:_server/|hangzhoumj_server/|<game>_server/)com_game/game_com_chi",
    re.I,
)
SERVER_STEP_OVERRIDE_RE = re.compile(
    r"(?:_server/|hangzhoumj_server/|<game>_server/)com_game/game_com_"
    r"(?:action|take|play|pung|kong|hu|wait|result|chi)\.(h|cpp)",
    re.I,
)
CHI_COMMON_OK_RE = re.compile(
    r"Chi\s*无差异|吃\s*无差异|Chi.*common\s*Box|common\s*Chi|无玩法\s*Chi\s*覆写",
    re.I,
)
OVERRIDE_DIFF_OK_RE = re.compile(r"仅覆写差异|仅差异|禁复制\s*common|勿复制\s*common", re.I)
WAIT_PATH_RE = re.compile(r"com_wait|WaitStep", re.I)
WAIT_BAD_SPEC_RE = re.compile(r"\b(?:OP-034|OP-035|HU-007|HU-008|SETTLE-015|SETTLE-016)\b")
CONTEXT_IMPL_PATH_RE = re.compile(
    r"common_game_context\.cpp|(?:_server/)?game_context\.cpp", re.I
)
CONTEXT_BAD_FLOW_RE = re.compile(r"\bFLOW-02[1-6]\b")
FAN_META_IDS = frozenset({"FAN-001", "FAN-002"})
STATS_TOTAL_RE = re.compile(
    r"(?:合计|总计|任务总数|共)\s*[:：|]?\s*\*?\*?(\d+)", re.I
)
STATS_TABLE_SUM_RE = re.compile(
    r"\|\s*P[012]\s*\|\s*(\d+)\s*\|", re.I
)
FAN_IMPL_RE = re.compile(r"IsFanType|番判定|落地.*[Ff]an", re.I)
COMMON_FAN_PATH_RE = re.compile(r"common_game_fan_type", re.I)
SERVER_FAN_PATH_RE = re.compile(
    r"(?:_server/|/)?game_fan_type\.(h|cpp)|hangzhoumj_server.*fan_type|"
    r"<game>_server.*fan_type",
    re.I,
)
STUB_GOAL_RE = re.compile(r"\bstub\b|空派生", re.I)
SPEC_TOKEN_RE = re.compile(r"\b((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d+)\b")
_SET_DUO_FALSE = re.compile(r"SetDuoXiang\s*\(\s*false\s*\)")
_DUO_POS_CMD = re.compile(
    r"SetDuoXiang\s*\(\s*false\s*\)[^\n]{0,48}落本卡|"
    r"(须含|必须(?:调用)?|落本卡)[^\n]{0,48}SetDuoXiang\s*\(\s*false\s*\)"
)
_DUO_NEG_CMD = re.compile(
    r"(不调用|禁止调用|仅当.{0,16}单响才).{0,48}SetDuoXiang\s*\(\s*false\s*\)|"
    r"SetDuoXiang\s*\(\s*false\s*\)[^\n]{0,80}(不调用|禁止调用|仅当.{0,16}单响)"
)
_CFG_KEY_ROW = re.compile(r"^\|\s*`([a-z][a-z0-9_]*)`\s*\|")
_CFG_TICK = re.compile(r"`([a-z][a-z0-9_]*)`")
_JSON_EXEMPT = re.compile(
    r"固定启用|无缺省开关|不进\s*(?:MsgGameConfig|JSON)|无\s*proto\s*字段|常量不进|不消费",
    re.I,
)
_HLD_31_START = re.compile(r"#{1,4}\s*3\.1|配置\s*key\s*冻结|字段清单", re.I)
_HLD_31_END = re.compile(r"#{1,4}\s*(?:3\.2|4[\.\s])", re.I)
PRI_LINE_RE = re.compile(r"^P([012])\b")
STEP_COM_GAME_H_RE = re.compile(
    r"(?:^|/)com_game/[^`\s]+\.h$",
    re.I,
)
CONTEXT_DEP_TARGET_RE = re.compile(
    r"common_game_context\.(h|cpp)|CommonGameContext|"
    r"Context\s*(?:签名|契约|协议出口|发包)",
    re.I,
)
# 同 path .cpp：弱模型建议 ≤6，硬上限 8；fan_type 分组卡可更高
SAME_PATH_CPP_HARD = 8
SAME_PATH_FAN_HARD = 24
FAN_TYPE_CPP_RE = re.compile(r"fan_type\.cpp$", re.I)


def _split_acceptance(text: str) -> List[str]:
    parts = re.split(r"[；;。]", text or "")
    return [p.strip() for p in parts if p.strip()]


def parse_blocks(text: str) -> tuple:
    """Return (items, structural_errors)."""
    items: List[Dict[str, str]] = []
    struct_errs: List[str] = []
    cur: Optional[Dict[str, str]] = None

    def flush() -> None:
        nonlocal cur
        if cur:
            items.append(cur)
            cur = None

    for lineno, line in enumerate(text.splitlines(), 1):
        m = TASK_LINE_RE.match(line)
        if m:
            flush()
            cur = {
                "id": norm_tid(m.group("id")),
                "goal": m.group("goal").strip(),
                "完成标准": "",
                "覆盖": "",
                "depends": "",
            }
            continue
        if LOOKS_LIKE_TASK_RE.match(line) and not m:
            struct_errs.append(
                "L%d: unparseable task line (ID must be Tnnn / Tnnna, one letter): %s"
                % (lineno, line.strip()[:120])
            )
            continue
        if cur is None:
            continue
        fm = FIELD_RE.match(line)
        if fm:
            cur[fm.group(1)] = fm.group(2).strip()
    flush()
    return items, struct_errs


def check_structure(items: List[Dict[str, str]]) -> List[str]:
    errs: List[str] = []
    seen: Dict[str, int] = {}
    for it in items:
        tid = it["id"]
        seen[tid] = seen.get(tid, 0) + 1
    for tid, n in sorted(seen.items()):
        if n > 1:
            errs.append("%s: duplicate task id (%d times)" % (tid, n))

    known = set(seen.keys())
    for it in items:
        tid = it["id"]
        for dep in split_depends(it.get("depends") or ""):
            base = base_tid(dep)
            if not base:
                continue
            # allow @tag only on legal base
            if base not in known:
                errs.append(
                    "%s: depends on missing id `%s` (base `%s`)"
                    % (tid, dep, base)
                )
    return errs


def _module_has_fn_l1(module_dir: Path) -> bool:
    server = module_dir / "design" / "server"
    if not server.is_dir():
        return False
    for p in server.glob("M-*.md"):
        try:
            if re.search(r"^#{2,4}\s*FN-", p.read_text(encoding="utf-8", errors="replace"), re.M):
                return True
        except OSError:
            continue
    return False


def check_design_anchors(items: List[Dict[str, str]], module_dir: Path) -> List[str]:
    """方案 A：业务卡须带设计锚点（仅当模块已有 L1 FN 时强制）。"""
    if not _module_has_fn_l1(module_dir):
        return []
    errs: List[str] = []
    for it in items:
        blob = "%s\n%s\n%s" % (
            it.get("goal") or "",
            it.get("完成标准") or "",
            it.get("设计锚点") or "",
        )
        if ANCHOR_EXEMPT_RE.search(blob):
            continue
        if not NEED_ANCHOR_RE.search(blob):
            continue
        if not DESIGN_ANCHOR_RE.search(it.get("设计锚点") or ""):
            errs.append(
                "%s: missing 设计锚点: FN-… (rules §0.1b; design/server L1 present)"
                % it["id"]
            )
    return errs


def _collect_design_fns(module_dir: Path) -> Set[str]:
    """收集 design/server/M-*.md 标题中的 FN-*。"""
    server = module_dir / "design" / "server"
    out: Set[str] = set()
    if not server.is_dir():
        return out
    for p in server.glob("M-*.md"):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        out.update(FN_HEADING_RE.findall(text))
    return out


def _collect_task_fns(items: List[Dict[str, str]]) -> Set[str]:
    """任务卡引用的 FN（设计锚点 / 完成标准 / goal）。"""
    used: Set[str] = set()
    for it in items:
        for key in ("设计锚点", "完成标准", "goal"):
            used.update(DESIGN_ANCHOR_RE.findall(it.get(key) or ""))
    return used


def check_fn_coverage(items: List[Dict[str, str]], module_dir: Path) -> List[str]:
    """L1 存在时：design 每个 FN 须被至少一张任务卡引用（rules §0.1b）。"""
    if not _module_has_fn_l1(module_dir):
        return []
    design = _collect_design_fns(module_dir)
    if not design:
        return []
    used = _collect_task_fns(items)
    missing = sorted(design - used)
    if not missing:
        return []
    sample = ", ".join(missing[:12])
    more = "" if len(missing) <= 12 else " …(+%d)" % (len(missing) - 12)
    return [
        "DOC: design FN not referenced in task 设计锚点/完成标准/goal: %s%s "
        "(%d/%d missing; hang on existing cards or split; rules/01 §0.1b)"
        % (sample, more, len(missing), len(design))
    ]


def _collect_fn_method_tails(module_dir: Path) -> Dict[str, str]:
    """FN-id → 方法短名（`Class::Judge` → Judge）。"""
    server = module_dir / "design" / "server"
    out: Dict[str, str] = {}
    if not server.is_dir():
        return out
    for p in server.glob("M-*.md"):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in FN_HEADING_METHOD_RE.finditer(text):
            fn_id, sym = m.group(1), m.group(2)
            if not fn_id.startswith("FN-"):
                continue
            if "::" in sym:
                out[fn_id] = sym.rsplit("::", 1)[-1]
            elif sym.startswith("FN-"):
                continue
            else:
                out.setdefault(fn_id, sym)
    return out


# 锚点进验收：Step 动作 + 须有实现卡的出口/计算符号
_FN_ACCEPT_CRITICAL = frozenset(
    {"Judge", "Execute", "TestHu", "CheckHu", "CheckIsEndGame", "DealTimeOutAction"}
)
_FN_IMPL_PREFIX_RE = re.compile(r"^(Send|Fill|Calc|Execute)")
_FN_SIG_ONLY_RE = re.compile(r"仅签名|只声明|声明\s+\w|空壳可编译")
_FN_REVIEW_ONLY_RE = re.compile(r"核对|边界核对|择消息")
_SHARD_TOKEN_RE = re.compile(
    r"`([^`]+)`|(?:Msg|Send|FillMsg|Set)[A-Z][A-Za-z0-9]{2,}|k[A-Z][A-Za-z0-9]{3,}"
)
_SHARD_TOKEN_SKIP = frozenset(
    {
        "SendMsg",
        "SendMsgAll",
        "GetSvrData",
        "GetSvrCfg",
        "SendXxx",
        "FillMsgXxx",
        "SetXxx",
    }
)
_ENUM_SECTION_RE = re.compile(
    r"^#{2,4}\s+.*(?:§\s*3\.2|3\.2).*枚举[\s\S]*?(?=^#{2,4}\s|\Z)",
    re.M,
)
_ENUM_NEW_ROW_RE = re.compile(
    r"^\|\s*`?([A-Z][A-Za-z0-9]+)`?\s*\|(?:[^|\n]*\|){2,}[^|\n]*③",
    re.M,
)


def check_fn_anchor_acceptance(
    items: List[Dict[str, str]], module_dir: Path
) -> List[str]:
    """设计锚点含 Judge/Execute 等关键 FN 时，符号须进完成标准/goal（禁只写约束）。"""
    if not _module_has_fn_l1(module_dir):
        return []
    methods = _collect_fn_method_tails(module_dir)
    if not methods:
        return []
    errs: List[str] = []
    for it in items:
        anchors = DESIGN_ANCHOR_RE.findall(it.get("设计锚点") or "")
        if not anchors:
            continue
        body = "%s\n%s" % (it.get("goal") or "", it.get("完成标准") or "")
        for fn in anchors:
            short = methods.get(fn)
            if not short or short not in _FN_ACCEPT_CRITICAL:
                continue
            if fn in body or short in body:
                continue
            errs.append(
                "%s: 设计锚点 %s (%s) missing from 完成标准/goal "
                "(constraint-only does not count; rules/01 §0.1b)"
                % (it["id"], fn, short)
            )
    return errs


def _fn_impl_cards(
    items: List[Dict[str, str]], fn: str, short: str
) -> List[Dict[str, str]]:
    """引用该 FN 且完成标准/goal 点名符号、非仅签名的 .cpp 卡。"""
    out: List[Dict[str, str]] = []
    for it in items:
        anchors = DESIGN_ANCHOR_RE.findall(it.get("设计锚点") or "")
        body = "%s\n%s" % (it.get("goal") or "", it.get("完成标准") or "")
        if fn not in anchors and fn not in body:
            continue
        path = _primary_path(it)
        if not path.endswith(".cpp"):
            continue
        if short not in body and fn not in (it.get("完成标准") or ""):
            continue
        if _FN_SIG_ONLY_RE.search(it.get("完成标准") or "") and short not in (
            it.get("完成标准") or ""
        ):
            continue
        out.append(it)
    return out


def check_fn_impl_not_contract_only(
    items: List[Dict[str, str]], module_dir: Path
) -> List[str]:
    """Send/Fill/Calc/Execute 不得只挂 .h 契约或 P1 核对卡（rules/01 §0.1b）。"""
    if not _module_has_fn_l1(module_dir):
        return []
    methods = _collect_fn_method_tails(module_dir)
    if not methods:
        return []
    cited: Set[str] = set()
    for it in items:
        cited.update(DESIGN_ANCHOR_RE.findall(it.get("设计锚点") or ""))
        cited.update(DESIGN_ANCHOR_RE.findall(it.get("完成标准") or ""))
        cited.update(DESIGN_ANCHOR_RE.findall(it.get("goal") or ""))
    errs: List[str] = []
    for fn, short in sorted(methods.items()):
        if fn not in cited:
            continue
        if not _FN_IMPL_PREFIX_RE.match(short):
            continue
        impl = _fn_impl_cards(items, fn, short)
        if not impl:
            errs.append(
                "DOC: %s (%s) has no .cpp 完成标准 naming the symbol "
                "(contract-only / 仅签名 does not count; split an impl card; "
                "rules/01 §0.1b)" % (fn, short)
            )
            continue
        if short.startswith("Send") or short.startswith("Fill"):
            p0 = [it for it in impl if _task_priority(it) == "0"]
            if p0:
                continue
            review_only = all(
                _FN_REVIEW_ONLY_RE.search(
                    "%s\n%s" % (it.get("goal") or "", it.get("完成标准") or "")
                )
                for it in impl
            )
            if review_only or not p0:
                errs.append(
                    "DOC: %s (%s) impl card must be P0 Send/Fill "
                    "(P1 核对/边界不算出口实装; rules/01 §0.1b / 01d §3)"
                    % (fn, short)
                )
    return errs


def collect_data_config_new_enums(text: str) -> Set[str]:
    """M-data-config §3.2 表中策略含 ③ 的枚举名（含非创房项）。"""
    names: Set[str] = set()
    for sec in _ENUM_SECTION_RE.findall(text or ""):
        for m in _ENUM_NEW_ROW_RE.finditer(sec):
            names.add(m.group(1))
    if names:
        return names
    # 无 § 标题时：整篇带 ③ 的枚举表行
    for m in _ENUM_NEW_ROW_RE.finditer(text or ""):
        names.add(m.group(1))
    return names


def check_define_enums_in_task(
    items: List[Dict[str, str]], module_dir: Path
) -> List[str]:
    """§3.2 ③ 枚举须出现在某张 define/任务完成标准或约束。"""
    data_md = module_dir / "design" / "server" / "M-data-config.md"
    if not data_md.is_file():
        return []
    try:
        text = data_md.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    names = collect_data_config_new_enums(text)
    if not names:
        return []
    hay = "\n".join(
        "%s\n%s\n%s"
        % (it.get("goal") or "", it.get("完成标准") or "", it.get("约束") or "")
        for it in items
    )
    missing = [n for n in sorted(names) if n not in hay]
    if not missing:
        return []
    return [
        "DOC: M-data-config §3.2 ③ enum missing from task 完成标准/约束: %s "
        "(include non-config enums; split define card if >180; rules/01 §0.1b)"
        % ", ".join(missing[:8])
    ]


def _shard_tokens(text: str) -> Set[str]:
    out: Set[str] = set()
    for m in _SHARD_TOKEN_RE.finditer(text or ""):
        tok = m.group(1) or m.group(0)
        tok = tok.strip("`")
        if "." in tok:
            tok = tok.split(".", 1)[0]
        if tok in _SHARD_TOKEN_SKIP or len(tok) < 6:
            continue
        if tok.startswith("k") and tok[1:2].isupper():
            out.add(tok)
        elif re.match(r"^(?:Msg|Send|FillMsg|Set)[A-Z]", tok):
            out.add(tok)
        elif re.match(r"^[A-Z][A-Za-z0-9]{5,}$", tok):
            out.add(tok)
    return out


def check_shard_acceptance_tokens(
    items: List[Dict[str, str]], module_dir: Path
) -> List[str]:
    """W2 合并后不得丢掉 shard 完成标准里的 Msg/Send/枚举标识（应拆卡而非删字段）。"""
    shard_dir = module_dir / "runtime" / "tasks" / "server" / "shards"
    if not shard_dir.is_dir():
        return []
    shard_items: List[Dict[str, str]] = []
    for p in sorted(shard_dir.glob("*.md")):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        parsed, _ = parse_blocks(text)
        shard_items.extend(parsed)
    if not shard_items:
        return []
    by_path: Dict[str, str] = {}
    for it in items:
        path = _primary_path(it)
        blob = "%s\n%s\n%s" % (
            it.get("goal") or "",
            it.get("完成标准") or "",
            it.get("约束") or "",
        )
        if path:
            by_path[path] = by_path.get(path, "") + "\n" + blob
        by_path[it["id"]] = by_path.get(it["id"], "") + "\n" + blob
    errs: List[str] = []
    for sit in shard_items:
        tokens = _shard_tokens(
            "%s\n%s" % (sit.get("goal") or "", sit.get("完成标准") or "")
        )
        if not tokens:
            continue
        path = _primary_path(sit)
        hay = (by_path.get(sit["id"], "") + "\n" + by_path.get(path, "")).strip()
        missing = [t for t in sorted(tokens) if t not in hay]
        if missing:
            errs.append(
                "DOC: W2 dropped shard tokens %s from %s (same path or split "
                "sibling must keep Msg/Send/Set/k*; do not delete fields to "
                "pass 180; rules/02 §1 / 01b W2)"
                % (", ".join(missing[:6]), sit["id"])
            )
    return errs


SUIT_PLUS_ONE_TASK_RE = re.compile(
    r"(?:MAH_DIVIDED\s*\)?\s*\+\s*1\s*==|/\s*MAH_DIVIDED\s*\+\s*1\s*==|"
    r"0\s*基\s*花色)",
    re.I,
)
SUIT_ENCODE_TASK_OK_RE = re.compile(r"GetSuit|MAH_DIVIDED", re.I)
# Data 实现卡上「牌面花色 == suit 存储」类验收（HC-G6：不绑具体 IsXxx 名）
SUIT_COMPARE_ACC_RE = re.compile(
    r"(?:mah\s*/\s*MAH_DIVIDED|GetSuit|花色)\s*==|"
    r"Is\w*Mah\b.{0,40}(?:花色|suit|MAH_DIVIDED|GetSuit)|"
    r"(?:花色|suit).{0,24}(?:==|等于)",
    re.I | re.S,
)


def check_new_step_identity_acceptance(
    items: List[Dict[str, str]],
) -> List[str]:
    """RC-STEP-IDENTITY：public Step / StepBase 新建卡须验收 state+Relink。"""
    errs: List[str] = []
    for it in items:
        blob = "%s\n%s\n%s" % (
            it.get("goal") or "",
            it.get("完成标准") or "",
            it.get("约束") or "",
        )
        # 结构触发：明示 public Step / StepBase / ③新建阶段（不绑玩法名）
        if not re.search(
            r"public\s+Step\b|StepBase|框架基类\s*[:=]\s*Step\b|③\s*新建.*Step",
            blob,
            re.I,
        ):
            continue
        # 覆盖型继承 PlayStep/HuStep 等不拦
        if re.search(
            r"public\s+\w+Step\b|继承\s+\w+Step|override\s+\w+Step",
            blob,
            re.I,
        ) and not re.search(r"public\s+Step\b|StepBase", blob, re.I):
            continue
        need = []
        if not re.search(r"GameStateEx|GetStateEnum", blob, re.I):
            need.append("GameStateEx/GetStateEnum")
        if not re.search(r"OnRelink|SendSceneOnRelink", blob, re.I):
            need.append("OnRelink")
        if need:
            errs.append(
                "%s: ③/public Step card missing %s in 完成标准/goal/约束 "
                "(RC-STEP-IDENTITY / rules/01 §0.1b / step-types §1.3)"
                % (it["id"], ",".join(need))
            )
    return errs


def check_tile_suit_encode_acceptance(
    items: List[Dict[str, str]],
) -> List[str]:
    """RC-TILE-SUIT：server_data.cpp 上 mah↔suit 比较验收须钉编码（HC-G6）。"""
    errs: List[str] = []
    for it in items:
        goal = it.get("goal") or ""
        if not re.search(r"server_data\.cpp", goal, re.I):
            continue
        acc = it.get("完成标准") or ""
        blob = "%s\n%s\n%s" % (goal, acc, it.get("约束") or "")
        if not SUIT_COMPARE_ACC_RE.search(blob):
            continue
        if SUIT_PLUS_ONE_TASK_RE.search(blob):
            errs.append(
                "%s: mah↔suit acceptance uses (MAH_DIVIDED)+1== / 0-based suit "
                "(RC-TILE-SUIT / HC-G6 / rules/01 §0.1b; pin GetSuit or "
                "mah/MAH_DIVIDED == <suit field>)" % it["id"]
            )
            continue
        if not SUIT_ENCODE_TASK_OK_RE.search(acc + "\n" + goal):
            errs.append(
                "%s: mah↔suit Data implement card must pin GetSuit or "
                "mah/MAH_DIVIDED == <suit field> in 完成标准/goal "
                "(RC-TILE-SUIT / HC-G6 / rules/01 §0.1b)" % it["id"]
            )
    return errs


def check_data_derived_queries(
    items: List[Dict[str, str]], module_dir: Path
) -> List[str]:
    """M-data-config 派生查询方法须出现在 ServerData 契约卡。"""
    data_md = module_dir / "design" / "server" / "M-data-config.md"
    if not data_md.is_file():
        return []
    try:
        text = data_md.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    names: Set[str] = set()
    for line in text.splitlines():
        if not DATA_DERIVED_LINE_RE.search(line):
            continue
        # 派生查询多为 Is/Can/Has/Check*；排除公式里出现的 GetSuit 等框架 API（HC-G6）
        for m in DATA_METHOD_RE.findall(line):
            if re.match(r"^(?:Is|Can|Has|Check)", m):
                names.add(m)
    if not names:
        return []
    hay_parts: List[str] = []
    for it in items:
        goal = it.get("goal") or ""
        if not re.search(r"server_data\.h|ServerData\b", goal, re.I):
            continue
        hay_parts.append(
            "%s\n%s\n%s"
            % (goal, it.get("完成标准") or "", it.get("约束") or "")
        )
    hay = "\n".join(hay_parts)
    if not hay.strip():
        return [
            "DOC: design has Data derived queries %s but no ServerData "
            "contract card (rules/01 §0.1b)" % ", ".join(sorted(names)[:8])
        ]
    missing = [n for n in sorted(names) if n not in hay]
    if not missing:
        return []
    return [
        "DOC: Data derived query missing from ServerData contract card: %s "
        "(rules/01 §0.1b)" % ", ".join(missing)
    ]


def check_weld_createstep_classes(
    items: List[Dict[str, str]], module_dir: Path
) -> List[str]:
    """M-flow CreateStep<CommonGame*/Game*> 须出现在焊装卡完成标准。"""
    flow = module_dir / "design" / "server" / "M-flow.md"
    if not flow.is_file():
        return []
    try:
        flow_text = flow.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    needed = {
        c
        for c in CREATE_STEP_CLASS_RE.findall(flow_text)
        if c.startswith("CommonGame") or c.startswith("Game")
    }
    if not needed:
        return []
    weld_parts: List[str] = []
    for it in items:
        blob = "%s\n%s\n%s" % (
            it.get("goal") or "",
            it.get("完成标准") or "",
            it.get("约束") or "",
        )
        if not re.search(r"焊装|CreateStep|InitStep", blob, re.I):
            continue
        weld_parts.append(blob)
    hay = "\n".join(weld_parts)
    if not hay.strip():
        return []
    missing = [c for c in sorted(needed) if c not in hay]
    if not missing:
        return []
    sample = ", ".join(missing[:10])
    more = "" if len(missing) <= 10 else " …(+%d)" % (len(missing) - 10)
    return [
        "DOC: weld cards missing CreateStep class from M-flow: %s%s "
        "(pin concrete class, not StepKey only; rules/01 §0.1b)"
        % (sample, more)
    ]


def _is_proto_task(it: Dict[str, str]) -> bool:
    goal = it.get("goal") or ""
    std = it.get("完成标准") or ""
    return bool(PROTO_PATH_RE.search(goal) or PROTO_PATH_RE.search(std))


def check_proto_incremental(it: Dict[str, str]) -> List[str]:
    """Enforce lml incremental proto acceptance (rules/01 §2.0)."""
    if not _is_proto_task(it):
        return []
    errs: List[str] = []
    tid = it["id"]
    goal = it.get("goal") or ""
    std = it.get("完成标准") or ""
    constraint = it.get("约束") or ""
    blob = "%s\n%s\n%s" % (goal, std, constraint)
    std_goal = "%s\n%s" % (goal, std)

    if not PROTO_REUSE_RE.search(blob):
        errs.append(
            "%s: proto task must require reuse lml_protocol.* / parent-first incremental "
            "(see task/rules/01 §2.0); forbid empty import"
            % tid
        )
    # 完成标准把 1001-1009 / kId 1001 当交付目标：约束写「纠偏」也不能放过
    if PROTO_STD_PARALLEL_ID_RE.search(std_goal):
        errs.append(
            "%s: proto 完成标准 must not target parallel ids 1001-1009/kId1001; "
            "write 仅 series 没有的增量 XYID（登记段）+ 骨架 MLXY_* (rules/01 §2.0)"
            % tid
        )
    elif PROTO_PARALLEL_RE.search(blob) and not PROTO_PARALLEL_OK_RE.search(blob):
        errs.append(
            "%s: proto task describes parallel full-stack protocol; "
            "rewrite acceptance to parent-first lml→series→play (proto-short)"
            % tid
        )
    # 能力平行袋（财神揭晓/ScoreItem/FanItem 替代 HuEx）——蒸馏在 proto-short，任务勿写死玩法金句
    if PROTO_CAPABILITY_PARALLEL_RE.search(std_goal) and not PROTO_CAPABILITY_OK_RE.search(
        std_goal
    ):
        errs.append(
            "%s: proto 完成标准 forbids parallel capability bags "
            "(MsgCaiShenUnveil/ScoreItem/FanItem-as-HuEx); "
            "write 符合 proto-short (capability map: MsgJoker/WinLost/MsgHuItem)"
            % tid
        )
    # 作者态在 design-arch：禁止任务卡要求从零编写/落地 proto
    if PROTO_FROM_SCRATCH_RE.search(std_goal) and not PROTO_SYNC_OK_RE.search(blob):
        errs.append(
            "%s: proto authoring belongs to design-arch; "
            "rewrite T000–T002 to 同步/确认 design-arch protocol/*.proto "
            "(forbid 从零落地/编写)"
            % tid
        )
    elif _is_proto_task(it) and not PROTO_SYNC_OK_RE.search(blob):
        # 真实 .proto 卡须明示同步/确认（verify .pb.h 等无 path 时可能误伤——仅 goal/std 含 .proto）
        if re.search(r"_protocol\.proto|protocol/\S+\.proto", std_goal, re.I):
            errs.append(
                "%s: proto task must say 同步/确认 design-arch protocol/ "
                "(authoring is not in task/implement)"
                % tid
            )
    return errs


def check_parallel_cmd_route(it: Dict[str, str]) -> List[str]:
    """Start/Op 焊装、Logic 禁按平行 proto 100x 路由。"""
    goal = it.get("goal") or ""
    std = it.get("完成标准") or ""
    constraint = it.get("约束") or ""
    blob = "%s\n%s" % (goal, std)
    if not (
        START_OP_WELD_RE.search(blob)
        or _is_logic_task(it)
        or re.search(r"HandleStart|HandleOp", blob)
    ):
        return []
    full = "%s\n%s" % (blob, constraint)
    if not PARALLEL_CMD_ROUTE_RE.search(blob):
        return []
    if PARALLEL_CMD_ROUTE_OK_RE.search(full) and not PARALLEL_CMD_ROUTE_RE.search(std):
        return []
    # 完成标准里出现「按 proto 1003」一律失败
    if PARALLEL_CMD_ROUTE_RE.search(std) or PARALLEL_CMD_ROUTE_RE.search(goal):
        return [
            "%s: forbid routing by parallel proto 100x; "
            "write HandleStart/Op via lml + incremental XYID (rules/01 §2/§4.1)"
            % it["id"]
        ]
    return []


def check_config_fan_truth(it: Dict[str, str]) -> List[str]:
    """Config 卡禁止 fanList/54 行当番 ID 真相源。"""
    path = _primary_path(it)
    goal = it.get("goal") or ""
    if "config" not in (path + goal).lower():
        return []
    blob = "%s\n%s\n%s" % (goal, it.get("完成标准") or "", it.get("约束") or "")
    if not CONFIG_FAN_TRUTH_RE.search(blob):
        return []
    if CONFIG_FAN_TRUTH_OK_RE.search(blob):
        return []
    return [
        "%s: Config must not load fanList/54 rows as fan-id truth; "
        "use SetFanMult/GetFanMult + FanType/AddFan weld (rules/01 §5.2)"
        % it["id"]
    ]


def check_config_parent_fields(it: Dict[str, str]) -> List[str]:
    """Config 卡禁止把 BaseConfig/BaseData 已有字段写成 AutoProperty 交付目标。"""
    path = _primary_path(it)
    goal = it.get("goal") or ""
    if "config" not in (path + goal).lower():
        return []
    blob = "%s\n%s\n%s" % (goal, it.get("完成标准") or "", it.get("约束") or "")
    if not CONFIG_PARENT_FIELD_PARALLEL_RE.search(blob):
        return []
    if CONFIG_PARENT_FIELD_OK_RE.search(blob):
        return []
    return [
        "%s: Config must not redeclare parent fields "
        "(player_count→BaseData; base_score/max_mult/suit_count…→BaseConfig); "
        "write 符合 data-config-short (rules/01 §5.2)"
        % it["id"]
    ]


def check_config_json_in_init(it: Dict[str, str]) -> List[str]:
    """Config 卡禁止把创房 JSON 解析写进 InitConfigByBox。"""
    path = _primary_path(it)
    goal = it.get("goal") or ""
    if "config" not in (path + goal).lower():
        return []
    # Logic 卡上的 LoadBox 描述不算
    if re.search(r"logic\.(h|cpp)", path + goal, re.I) and "config" not in path.lower():
        return []
    blob = "%s\n%s\n%s" % (goal, it.get("完成标准") or "", it.get("约束") or "")
    if not CONFIG_JSON_IN_INIT_RE.search(blob):
        return []
    if CONFIG_JSON_IN_INIT_OK_RE.search(blob):
        return []
    return [
        "%s: Config InitConfigByBox must only set defaults (no JSON arg/parse); "
        "put LoadBoxJsonConfig/LoadGoldJsonConfig on Logic (rules/01 §4.1/§5.2)"
        % it["id"]
    ]


def _is_logic_task(it: Dict[str, str]) -> bool:
    goal = it.get("goal") or ""
    std = it.get("完成标准") or ""
    blob = "%s\n%s" % (goal, std)
    if LOGIC_EXEMPT_RE.search(goal):
        return False
    if LOGIC_PATH_RE.search(blob):
        return True
    # 玩法 game_logic 路由卡（非 stub/焊装）
    if re.search(r"game_logic\.(h|cpp)", blob, re.I) and LOGIC_GOAL_RE.search(goal):
        return True
    return bool(LOGIC_GOAL_RE.search(goal) and re.search(r"logic", blob, re.I))


def check_context_outlet(it: Dict[str, str]) -> List[str]:
    """Context 任务验收必须是协议出口，禁止缓存袋措辞。"""
    goal = it.get("goal") or ""
    std = it.get("完成标准") or ""
    constraint = it.get("约束") or ""
    blob = "%s\n%s\n%s" % (goal, std, constraint)
    if not CONTEXT_PATH_RE.search(blob):
        return []
    if re.search(r"stub\s+GameContext|空派生", goal, re.I):
        return []
    errs: List[str] = []
    tid = it["id"]
    if not CONTEXT_OK_RE.search(blob):
        errs.append(
            "%s: Context task must require protocol outlet "
            "(GetSvrData/Send*/Fill*/Relink/pb.h); not cache bag"
            % tid
        )
    return errs


def check_logic_boundary(it: Dict[str, str]) -> List[str]:
    """Enforce Logic-from-OnGameStart + no CmdId in logic.h (rules/01 §4.1)."""
    if not _is_logic_task(it):
        return []
    errs: List[str] = []
    tid = it["id"]
    goal = it.get("goal") or ""
    std = it.get("完成标准") or ""
    constraint = it.get("约束") or ""
    blob = "%s\n%s\n%s" % (goal, std, constraint)

    if LOGIC_BAD_RE.search(blob) and not re.search(r"纠偏|禁止|不属于\s*Logic|禁", blob):
        errs.append(
            "%s: Logic task must not own Enter/Ready/CmdId-in-logic.h; "
            "start from OnGameStart; XYID in .proto (rules/01 §4.1)"
            % tid
        )
    if not LOGIC_OK_RE.search(blob):
        errs.append(
            "%s: Logic task acceptance must mention OnGameStart / XYID-segment→Context "
            "/ no CmdId in logic.h (rules/01 §4.1)"
            % tid
        )
    if DEFINE_CMD_IN_LOGIC_RE.search(blob) and not re.search(r"禁止|勿|不要", blob):
        errs.append(
            "%s: forbid placing CmdId/kRequestId table in logic.h; use define.h / .proto"
            % tid
        )
    return errs


def check_action_power_layer(it: Dict[str, str]) -> List[str]:
    """Action 卡不得验收自造 API / 缺一色过滤 / 单动作权限（rules/01 §4.1）。"""
    goal = it.get("goal") or ""
    std = it.get("完成标准") or ""
    constraint = it.get("约束") or ""
    cov = it.get("覆盖") or ""
    blob = "%s\n%s\n%s\n%s" % (goal, std, constraint, cov)
    if not ACTION_CARD_RE.search(blob) and not ACTION_INVENTED_API_RE.search(blob):
        return []
    errs: List[str] = []
    tid = it["id"]

    for m in ACTION_INVENTED_API_RE.finditer(blob):
        window = blob[max(0, m.start() - 48) : m.end() + 48]
        if ACTION_LAYER_OK_RE.search(window):
            continue
        errs.append(
            "%s: Action acceptance invents %s; use GetPowerAndCombs / "
            "DealTimeOutAction / DoActionEnd (rules/01 §4.1 / step-types-short §3.1)"
            % (tid, m.group(0))
        )
        break

    if ACTION_QUE_YI_SE_ACCEPT_RE.search(blob) and not ACTION_LAYER_OK_RE.search(blob):
        errs.append(
            "%s: Action acceptance has 缺一色 filter; missing-suit belongs to "
            "InitSuits only (rules/01 §4.1)" % tid
        )

    # 单动作限制出现在 Action 卡验收，且未指向 Judge
    if ACTION_SINGLE_PERM_ACCEPT_RE.search(std) and ACTION_CARD_RE.search(blob):
        if not re.search(r"Judge|ChowStep", std + constraint, re.I):
            if not ACTION_LAYER_OK_RE.search(std + constraint):
                errs.append(
                    "%s: Action acceptance owns 只碰不吃/字牌不可吃; "
                    "put in ChowStep::Judge card (rules/01 §4.1)" % tid
                )
    return errs


def check_item(it: Dict[str, str], *, strong_model: bool) -> List[str]:
    errs: List[str] = []
    tid = it["id"]
    goal = it.get("goal") or ""
    std = it.get("完成标准") or ""
    cov = it.get("覆盖") or ""
    constraint = it.get("约束") or ""
    # 约束里常写「禁止 InitDefaultRegistry / 手写 GetSet」——不参与胖卡关键词扫描
    blob = "%s\n%s\n%s" % (goal, std, cov)
    full = "%s\n%s\n%s" % (blob, constraint, it.get("depends") or "")

    # 禁止验收诱读 game_gzmj 源码（应写符合 xxx-short）
    if GZMJ_PATH_LURE_RE.search(full) and not GZMJ_LURE_OK_RE.search(full):
        errs.append(
            "%s: forbid '对照 game_gzmj/…' as acceptance; "
            "write 符合 proto-short/context-short/… (gzmj is oracle only)"
            % tid
        )

    for m in RANGE_OMIT_RE.finditer(blob):
        errs.append(
            "%s: forbid range omit `%s` (expand <=5 ids and split cards)"
            % (tid, m.group(0))
        )

    ac = _split_acceptance(std)
    if len(ac) > 5:
        errs.append("%s: acceptance items %d >5, split card" % (tid, len(ac)))
    if len(std) > 180:
        errs.append(
            "%s: acceptance length %d >180 chars, split card "
            "(do not delete Msg/Send/enum fields to squeeze; rules/02 §1)"
            % (tid, len(std))
        )

    ids = SPEC_ID_RE.findall(cov)
    if len(ids) > 5:
        errs.append("%s: coverage ids %d >5, split card" % (tid, len(ids)))

    if not strong_model:
        if re.search(r"\.h\s*\+\s*\.cpp|\.h\+\.cpp", blob, re.I):
            errs.append("%s: weak-model forbids .h+.cpp same card" % tid)
        # 主行多个反引号同时含 .h 与 .cpp（常见漏网）
        paths = BACKTICK_PATH_RE.findall(goal)
        has_h = any(p.replace("\\", "/").endswith((".h", ".hpp")) for p in paths)
        has_cpp = any(
            p.replace("\\", "/").endswith((".cpp", ".cc", ".cxx")) for p in paths
        )
        if has_h and has_cpp:
            errs.append(
                "%s: weak-model forbids .h and .cpp paths in same goal "
                "(split contract .h / impl .cpp)" % tid
            )

    if FAT_PHRASE_RE.search(blob) and "stub" not in goal.lower():
        errs.append("%s: fat-card phrase (54 fans / all checks / h+cpp)" % tid)

    if DENSE_RE.search(blob) and len(ac) >= 4 and len(std) > 120:
        errs.append(
            "%s: dense-domain acceptance too fat; split contract->main->branch->pack"
            % tid
        )

    # 联调/收尾禁裸「9 cmd」（须写 lml + 增量）
    if BARE_NINE_CMD_RE.search(full) and not LML_INC_OK_RE.search(full):
        if not re.search(r"禁止|勿|不要|禁裸", full):
            errs.append(
                "%s: forbid bare '9 cmd'; write 'lml + incremental XYID' "
                "(rules/01 §5)"
                % tid
            )

    errs.extend(check_proto_incremental(it))
    errs.extend(check_parallel_cmd_route(it))
    errs.extend(check_config_fan_truth(it))
    errs.extend(check_config_parent_fields(it))
    errs.extend(check_config_json_in_init(it))
    errs.extend(check_logic_boundary(it))
    errs.extend(check_action_power_layer(it))
    errs.extend(check_empty_impl_acceptance(it))
    errs.extend(check_context_outlet(it))
    errs.extend(check_spec_domain_match(it))
    errs.extend(check_server_override_diff_only(it))
    return errs


def check_empty_impl_acceptance(it: Dict[str, str]) -> List[str]:
    """实现卡/带业务覆盖的卡不得验收「空实现可编译」（rules/01 §4.1）。"""
    std = it.get("完成标准") or ""
    cov = it.get("覆盖") or ""
    goal = it.get("goal") or ""
    if not EMPTY_IMPL_ACCEPT_RE.search(std):
        return []
    if BUSINESS_COV_RE.search(cov) or IMPL_GOAL_RE.search(goal) or IMPL_GOAL_RE.search(std):
        if re.search(r"禁止|勿|不要|仅签名|契约", std):
            return []
        return [
            "%s: acceptance allows 空实现可编译 on impl/business card; "
            "contract cards: 仅签名；impl cards must require real logic "
            "(rules/01 §4.1)" % it["id"]
        ]
    return []


def check_spec_domain_match(it: Dict[str, str]) -> List[str]:
    """零件卡「覆盖」不得跨域乱挂（rules/01 §5.3）。"""
    path = _primary_path(it)
    goal = it.get("goal") or ""
    cov = it.get("覆盖") or ""
    if not cov.strip():
        return []
    blob_path = "%s\n%s" % (path, goal)
    errs: List[str] = []
    tid = it["id"]
    if WAIT_PATH_RE.search(blob_path) and WAIT_BAD_SPEC_RE.search(cov):
        errs.append(
            "%s: WaitStep/com_wait must not cover 放铳/结算 SPEC "
            "(OP-034/035/HU-007/008/SETTLE-015/016); use BASE-028/听牌相关 "
            "(rules/01 §5.3)"
            % tid
        )
    if CONTEXT_IMPL_PATH_RE.search(blob_path) and CONTEXT_BAD_FLOW_RE.search(cov):
        errs.append(
            "%s: Context Send/Relink must not cover FLOW-021~026 "
            "(流局/小结算/轮庄/大结算节点); leave to Result/Logic "
            "(rules/01 §5.3)"
            % tid
        )
    return errs


def check_server_override_diff_only(it: Dict[str, str]) -> List[str]:
    """玩法 Step 覆写卡必须约束「仅覆写差异」。"""
    path = _primary_path(it)
    goal = it.get("goal") or ""
    if not SERVER_STEP_OVERRIDE_RE.search(path) and not SERVER_STEP_OVERRIDE_RE.search(
        goal
    ):
        return []
    if path.endswith(".h") or goal.rstrip().endswith(".h`"):
        return []  # 契约卡不强制
    if STUB_GOAL_RE.search(goal):
        return []
    blob = "%s\n%s\n%s" % (
        goal,
        it.get("完成标准") or "",
        it.get("约束") or "",
    )
    if OVERRIDE_DIFF_OK_RE.search(blob):
        return []
    return [
        "%s: server Step override must say 仅覆写差异 / 禁复制 common "
        "(rules/01 §4; avoid dual-impl)"
        % it["id"]
    ]


def _task_blob(it: Dict[str, str]) -> str:
    return "%s\n%s\n%s\n%s\n%s" % (
        it.get("goal") or "",
        it.get("完成标准") or "",
        it.get("约束") or "",
        it.get("覆盖") or "",
        it.get("depends") or "",
    )


def check_required_stubs(items: List[Dict[str, str]]) -> List[str]:
    """首款六类 stub 必出（rules/01 §4）。"""
    found = {k: False for k in STUB_KIND_PATTERNS}
    for it in items:
        blob = _task_blob(it)
        goal = it.get("goal") or ""
        if not STUB_GOAL_RE.search(goal) and "空派生" not in (it.get("完成标准") or ""):
            # still allow matching via class Xxx : public Common…
            pass
        for kind, pat in STUB_KIND_PATTERNS.items():
            if pat.search(blob) or pat.search(goal):
                found[kind] = True
    missing = [k for k, ok in found.items() if not ok]
    if not missing:
        return []
    return [
        "DOC: missing required server stub card(s): %s "
        "(need Algorithm/Context/Init/FanType/ServerData/ServerConfig; rules/01 §4)"
        % ", ".join(missing)
    ]


def check_fan_layering(items: List[Dict[str, str]]) -> List[str]:
    """首款 IsFanType* 应在 common；server 不应堆实装卡；fan_id 禁落 define.h。"""
    common_n = 0
    server_n = 0
    fan_id_in_define = False
    hutype_ex_fan = False
    dual_fan_track = False
    for it in items:
        blob = _task_blob(it)
        goal = it.get("goal") or ""
        if STUB_GOAL_RE.search(goal):
            continue
        if re.search(
            r"(?:FanTypeId|k\w*Fan\w*|番型\s*ID|fan_id\s*枚举).{0,60}"
            r"(?:common_game_define\.h|game_define\.h)|"
            r"(?:common_game_define\.h|game_define\.h).{0,60}"
            r"(?:FanTypeId|番型\s*ID|fan_id)",
            blob,
            re.I | re.S,
        ):
            fan_id_in_define = True
        # 完成标准要求落地 HuTypeEx 番名
        if re.search(
            r"(?:落地|声明|新增|实现).{0,40}(?:HuTypeEx|kHtEx\w*)|"
            r"(?:HuTypeEx|kHtEx\w*).{0,40}(?:爆头|财飘|杠爆|杠飘|七客|BaoTou|CaiPiao)",
            blob,
            re.I | re.S,
        ) and not re.search(
            r"(?:禁止|勿|删除|收窄|纠偏).{0,24}(?:HuTypeEx|kHtEx)", blob, re.I
        ):
            hutype_ex_fan = True
        # 同时验收旁路段与登记段
        if re.search(r"kGftid\w*|GameBaseFanTypeID", blob, re.I) and re.search(
            r"kFT\w+|HzmjFanTypeId|登记段", blob, re.I
        ):
            if not re.search(
                r"(?:禁止|废止|删除|统一|纠偏).{0,32}(?:kGftid|GameBaseFanTypeID|双段)",
                blob,
                re.I,
            ):
                dual_fan_track = True
        if not FAN_IMPL_RE.search(blob):
            continue
        if COMMON_FAN_PATH_RE.search(blob):
            common_n += 1
        elif SERVER_FAN_PATH_RE.search(blob):
            server_n += 1
    errs: List[str] = []
    if fan_id_in_define:
        errs.append(
            "DOC: fan-type ID enum tasked under *_define.h; "
            "must be common_game_fan_type.h / game_fan_type.h (fantype-short)"
        )
    if hutype_ex_fan:
        errs.append(
            "DOC: task requires HuTypeEx/kHtEx* for fan semantics; "
            "use kFT* + IsFanType* only (fantype-short / rules/01 §5.1)"
        )
    if dual_fan_track:
        errs.append(
            "DOC: task accepts both kGftid*/GameBaseFanTypeID and kFT* tracks; "
            "keep a single id_registry segment (fantype-short §7)"
        )
    if server_n >= 3 and common_n <= 2:
        errs.append(
            "DOC: first-game fan checks skewed to server (%d cards) vs common (%d); "
            "put IsFanType* in common_game_fan_type + GameFanType stub (rules/01 §5.1)"
            % (server_n, common_n)
        )
    elif server_n >= 5 and server_n > common_n:
        errs.append(
            "DOC: too many server fan impl cards (%d) vs common (%d); "
            "correct to common判定库 + server stub (rules/01 §5.1)"
            % (server_n, common_n)
        )
    return errs


def _expand_weld_haystack(
    weld_items: List[Dict[str, str]], by_id: Dict[str, Dict[str, str]]
) -> str:
    parts: List[str] = []
    for it in weld_items:
        dep_text = it.get("depends") or ""
        parts.extend([dep_text, it.get("goal") or "", it.get("完成标准") or ""])
        for dep in split_depends(dep_text):
            base = base_tid(dep)
            if base and base in by_id:
                parts.append(by_id[base].get("goal") or "")
                parts.append(by_id[base].get("完成标准") or "")
                parts.append(_primary_path(by_id[base]))
    return "\n".join(parts)


def check_initstep_ring(items: List[Dict[str, str]]) -> List[str]:
    """全部 InitStep 焊装卡 depends **并集**须覆盖行牌环；有吃则含 Chi。"""
    by_id = {it["id"]: it for it in items}
    weld_items = []
    for it in items:
        blob = "%s\n%s" % (it.get("goal") or "", it.get("完成标准") or "")
        if INITSTEP_RING_WELD_RE.search(blob) or INITSTEP_WELD_RE.search(blob):
            weld_items.append(it)
    if not weld_items:
        return []

    hay = _expand_weld_haystack(weld_items, by_id)
    errs: List[str] = []
    missing = []
    aliases = {
        "Action": r"Action|出牌|opMask|权限|com_action",
        "Take": r"Take|摸牌|TakeFirst|com_take",
        "Play": r"Play|打牌|出牌Step|com_play",
        "Wait": r"Wait|听牌|com_wait",
        "Hu": r"\bHu\b|胡牌|HuStep|com_hu",
        "Result": r"Result|结算|ResultStep|com_result",
    }
    for key in INITSTEP_RING_KEYS:
        if not re.search(aliases[key], hay, re.I):
            missing.append(key)
    if missing:
        errs.append(
            "DOC: InitStep weld depends (union of %s) miss ring parts %s "
            "(need Action/Take/Play/Wait/Hu/Result; rules/01 §5)"
            % (",".join(it["id"] for it in weld_items), ",".join(missing))
        )

    # 清单出现 Chi 零件 ⇒ 焊装并集必须挂到 Chi 零件（禁用「胡>碰/杠>吃」等文案冒充）
    has_chi_part = any(
        CHI_PATH_RE.search(_primary_path(it))
        or CHI_PATH_RE.search(it.get("goal") or "")
        for it in items
    )
    weld_has_chi_part = bool(
        re.search(
            r"com_chi|ChiStep|BoxChi|game_com_chi|common_game_com_chi",
            hay,
            re.I,
        )
    )
    if has_chi_part and not weld_has_chi_part:
        errs.append(
            "DOC: ChiStep/com_chi tasks exist but InitStep weld depends "
            "miss Chi card (need depend com_chi/ChiStep path; rules/01 §5)"
        )

    errs.extend(check_specialty_step_weld(items, weld_items, hay))
    return errs


# 特色 Step：清单有零件卡 ⇒ InitStep 焊装 depends 并集必须挂上（与 Chi 同级）
SPECIALTY_WELD_PARTS = (
    (
        "CaiShen",
        re.compile(r"com_caishen|CaiShenStep|BoxCaiShen|game_com_caishen", re.I),
        re.compile(r"CaiShen|财神Step|com_caishen|定财神", re.I),
    ),
    (
        "Piao",
        re.compile(r"com_piao|PiaoStep|BoxPiao|game_com_piao", re.I),
        re.compile(r"\bPiao\b|飘Step|com_piao|财飘", re.I),
    ),
    (
        "Tan",
        re.compile(r"com_tan|TanStep|BoxTan|game_com_tan", re.I),
        re.compile(r"\bTanStep\b|摊Step|com_tan|game_com_tan|BoxTan", re.I),
    ),
    (
        "GenZhuang",
        re.compile(r"com_genzhuang|GenZhuangStep|BoxGenZhuang|game_com_genzhuang", re.I),
        re.compile(r"GenZhuang|跟庄|com_genzhuang", re.I),
    ),
    (
        "MixCard",
        re.compile(r"com_mix_card|MixCardStep|BoxMixCard|game_com_mix", re.I),
        re.compile(r"MixCard|洗牌|com_mix_card", re.I),
    ),
    (
        "HuanZhang",
        re.compile(r"com_huan_zhang|HuanZhangStep|game_com_huan", re.I),
        re.compile(r"HuanZhangStep|换张Step|com_huan_zhang", re.I),
    ),
    (
        "DingQue",
        re.compile(r"com_ding_que|DingQueStep|game_com_ding_que", re.I),
        re.compile(r"DingQueStep|定缺Step|com_ding_que", re.I),
    ),
)


def check_specialty_step_weld(
    items: List[Dict[str, str]],
    weld_items: List[Dict[str, str]],
    hay: str,
) -> List[str]:
    """特色 Step 零件存在或焊装完成标准声称挂接时，depends 并集必须含对应卡。

    `hay` 保留给环件检查；本函数只用焊装卡 **depends 展开**（不含焊装卡自身
    完成标准），避免「完成标准写了 CreateStep<Xxx> 却不 depends 零件卡」漏网。
    """
    by_id = {it["id"]: it for it in items}
    hay_deps = _expand_weld_depends_only(weld_items, by_id)
    errs: List[str] = []
    weld_std = "\n".join(
        (it.get("完成标准") or "") + "\n" + (it.get("goal") or "") for it in weld_items
    )
    for name, part_re, claim_re in SPECIALTY_WELD_PARTS:
        part_ids = []
        for it in items:
            blob = "%s\n%s" % (_primary_path(it), it.get("goal") or "")
            if part_re.search(blob):
                part_ids.append(it["id"])
        claimed = bool(claim_re.search(weld_std))
        if not part_ids and not claimed:
            continue
        if not part_re.search(hay_deps):
            hint = ",".join(part_ids[:6]) if part_ids else "（完成标准已声称但无零件卡）"
            errs.append(
                "DOC: InitStep weld depends miss %s Step card(s) %s; "
                "split weld cards if depends>10 (rules/01 §5 specialty)"
                % (name, hint)
            )
    return errs


def _expand_weld_depends_only(
    weld_items: List[Dict[str, str]], by_id: Dict[str, Dict[str, str]]
) -> str:
    """Only depends text + depended cards (not weld card goal/acceptance)."""
    parts: List[str] = []
    for it in weld_items:
        dep_text = it.get("depends") or ""
        parts.append(dep_text)
        for dep in split_depends(dep_text):
            base = base_tid(dep)
            if base and base in by_id:
                parts.append(by_id[base].get("goal") or "")
                parts.append(by_id[base].get("完成标准") or "")
                parts.append(_primary_path(by_id[base]))
    return "\n".join(parts)


COMMON_INIT_CPP_RE = re.compile(r"common_game_init\.cpp", re.I)
PLAY_INIT_CPP_RE = re.compile(r"_server/game_init\.cpp", re.I)
INIT_WELD_ACTION_RE = re.compile(
    r"CreateStep|AddFanType|焊装\s*InitStep|InitStep\s*焊装|SetFirstStep|SetResultStep",
    re.I,
)
INIT_WELD_STUB_RE = re.compile(
    r"转父类|调父类|空派生|\bstub\b|不重复\s*CreateStep|"
    r"禁止再(?:焊|CreateStep|AddFanType)|"
    r"CommonGameInit::(?:InitStep|AddFanType|InitAlgorithm)",
    re.I,
)
FAN_STRUCT_WHOLE_TABLE_RE = re.compile(
    r"(?:kStructuralFanPriority|结构组取高|IsStructuralFan).{0,160}"
    r"(?:留最高|只留最高|其余裁剪|命中集只留|整表只留)|"
    r"(?:留最高|只留最高|其余裁剪).{0,80}"
    r"(?:kStructuralFanPriority|结构组)|"
    r"Phase\s*1\.5.{0,80}(?:结构(?:组)?取高|kStructuralFanPriority)",
    re.I | re.S,
)
FAN_MUTEX_SCOPED_OK_RE = re.compile(
    r"仅(?:对)?(?:互斥表)?声明的冲突组|"
    r"非全表(?:只留|互斥)|"
    r"未在互斥表声明.{0,24}(?:不裁|相容|相乘)",
    re.I,
)


def _is_real_init_weld(it: Dict[str, str]) -> bool:
    blob = "%s\n%s\n%s" % (
        it.get("goal") or "",
        it.get("完成标准") or "",
        it.get("约束") or "",
    )
    if STUB_GOAL_RE.search(it.get("goal") or ""):
        return False
    if INIT_WELD_STUB_RE.search(blob):
        return False
    return bool(INIT_WELD_ACTION_RE.search(blob))


def check_initstep_single_locus(items: List[Dict[str, str]]) -> List[str]:
    """首款 InitStep/AddFanType 只焊一处：common 已焊则玩法 game_init 须 ① stub。"""
    common_ids: List[str] = []
    play_ids: List[str] = []
    for it in items:
        if not _is_real_init_weld(it):
            continue
        path = _primary_path(it)
        if COMMON_INIT_CPP_RE.search(path):
            common_ids.append(it["id"])
        elif PLAY_INIT_CPP_RE.search(path):
            play_ids.append(it["id"])
    if common_ids and play_ids:
        return [
            "DOC: InitStep/AddFanType welded on both common_game_init.cpp (%s) "
            "and <game>_server/game_init.cpp (%s); first-game weld only on "
            "common, play GameInit must ① stub/转父类 (rules/01 §4 / §5)"
            % (",".join(common_ids[:6]), ",".join(play_ids[:6]))
        ]
    return []


def check_fan_mutex_scope(items: List[Dict[str, str]]) -> List[str]:
    """TestFan 卡禁止把结构组/FAN-037 整表写成互斥只留最高。"""
    errs: List[str] = []
    for it in items:
        blob = "%s\n%s\n%s" % (
            it.get("goal") or "",
            it.get("完成标准") or "",
            it.get("约束") or "",
        )
        if not re.search(r"TestFan", blob, re.I):
            continue
        if not FAN_STRUCT_WHOLE_TABLE_RE.search(blob):
            continue
        if FAN_MUTEX_SCOPED_OK_RE.search(blob):
            continue
        errs.append(
            "%s: TestFan acceptance treats structural/FAN-037 table as "
            "one mutex-keep-highest group; mutex applies only to declared "
            "conflict groups (fw-mah-fan §2.1 / rules/01 §5.1b)"
            % it["id"]
        )
    return errs


def check_welded_new_step_execute_p0(items: List[Dict[str, str]]) -> List[str]:
    """③新建阶段 Execute 实现卡若已被 InitStep CreateStep 挂上，禁止标 P1。

    「③新建 / public Step」常只写在同号契约卡（T038），实现卡（T038a）要合并看。
    """
    weld_parts: List[str] = []
    for it in items:
        blob = "%s\n%s\n%s" % (
            it.get("goal") or "",
            it.get("完成标准") or "",
            it.get("约束") or "",
        )
        if INITSTEP_ANY_WELD_RE.search(blob) or CREATE_STEP_CLASS_RE.search(blob):
            weld_parts.append(blob)
    hay = "\n".join(weld_parts)
    classes = CREATE_STEP_CLASS_RE.findall(hay)
    if not classes:
        return []
    tokens: List[tuple] = []
    for cls in classes:
        core = re.sub(r"^(CommonGame|Game|Box)", "", cls)
        core = re.sub(r"Step$", "", core)
        if not core:
            continue
        snake = re.sub(r"([a-z])([A-Z])", r"\1_\2", core).lower()
        tokens.append((cls, core, snake))
    errs: List[str] = []
    for it in items:
        if _task_priority(it) != "1":
            continue
        path = _primary_path(it)
        if not re.search(r"\.cpp$", path, re.I):
            continue
        blob = "%s\n%s" % (it.get("goal") or "", it.get("完成标准") or "")
        if not re.search(r"\bExecute\b", blob):
            continue
        related = blob
        stem_m = re.match(r"^([A-Z]+\d+)[a-z]$", it["id"])
        stem = stem_m.group(1) if stem_m else ""
        for other in items:
            if other["id"] == it["id"]:
                continue
            if other["id"] == stem or (
                stem and other["id"].startswith(stem)
            ):
                related += "\n%s\n%s" % (
                    other.get("goal") or "",
                    other.get("完成标准") or "",
                )
        if not re.search(r"public\s+Step|③\s*新建", related, re.I):
            continue
        path_l = path.lower().replace("-", "_")
        hit = None
        for cls, core, snake in tokens:
            if snake and re.search(
                r"(?:^|[_/])%s(?:[._]|$)" % re.escape(snake), path_l
            ):
                hit = cls
                break
            if core and re.search(re.escape(core), blob + "\n" + path, re.I):
                hit = cls
                break
        if hit:
            errs.append(
                "%s: ③ new-stage Execute impl is CreateStep-welded (%s) but "
                "marked P1; must be P0 opening-chain main path "
                "(rules/02 §1.1 / rules/01 §5)"
                % (it["id"], hit)
            )
    return errs


def check_chi_server_override(items: List[Dict[str, str]]) -> List[str]:
    """有 common Chi + 多个 server Step 覆写时，须出 server Chi 覆写（或明示无差异）。"""
    has_common_chi = False
    has_server_chi = False
    server_override_n = 0
    weld_allows_common = False
    for it in items:
        path = _primary_path(it)
        goal = it.get("goal") or ""
        blob = _task_blob(it)
        if COMMON_CHI_PATH_RE.search(path) or COMMON_CHI_PATH_RE.search(goal):
            has_common_chi = True
        if SERVER_CHI_PATH_RE.search(path) or SERVER_CHI_PATH_RE.search(goal):
            has_server_chi = True
        if SERVER_STEP_OVERRIDE_RE.search(path) or SERVER_STEP_OVERRIDE_RE.search(goal):
            if "chi" not in path.lower() and "chi" not in goal.lower():
                server_override_n += 1
        if INITSTEP_ANY_WELD_RE.search(goal) and CHI_COMMON_OK_RE.search(blob):
            weld_allows_common = True
    if not has_common_chi or has_server_chi or weld_allows_common:
        return []
    if server_override_n < 4:
        return []
    return [
        "DOC: common Chi + server Step overrides exist, but missing "
        "server game_com_chi.h/.cpp override cards "
        "(or mark weld 约束「Chi无差异用common」; rules/01 §5)"
    ]


def check_chi_inherit_common(items: List[Dict[str, str]]) -> List[str]:
    """server Chi 契约须继承 CommonGame*Chi，禁止裸 public Step。"""
    errs: List[str] = []
    for it in items:
        path = _primary_path(it)
        goal = it.get("goal") or ""
        if not (
            SERVER_CHI_PATH_RE.search(path) or SERVER_CHI_PATH_RE.search(goal)
        ):
            continue
        if not (path.endswith(".h") or re.search(r"契约|声明", goal)):
            continue
        blob = "%s\n%s" % (goal, it.get("完成标准") or "")
        bare_step = re.search(
            r":\s*public\s+Step\b|继承\s+Step\s*基类|继承\s*Step(?!\w)",
            blob,
        )
        common_chi = re.search(
            r"CommonGame\w*Chi|common_game_com_chi|CommonGameComChi",
            blob,
            re.I,
        )
        if bare_step and not common_chi:
            errs.append(
                "%s: server Chi must inherit CommonGame*ChiStep "
                "(not bare public Step; rules/01 §0/§5)"
                % it["id"]
            )
    return errs


def _load_spec_ids(module_dir: Path, prefix: str) -> List[str]:
    idx = module_dir / "spec_index.md"
    if not idx.is_file():
        return []
    text = idx.read_text(encoding="utf-8")
    found = sorted(
        set(re.findall(r"`(%s-\d+)`" % re.escape(prefix), text)),
        key=lambda s: int(s.split("-")[1]),
    )
    return found


def check_fan_spec_coverage(
    items: List[Dict[str, str]], module_dir: Path
) -> List[str]:
    """spec_index 中 FAN-*（除分类 FAN-001/002）须被 fan_type 覆盖卡挂上。"""
    required = [s for s in _load_spec_ids(module_dir, "FAN") if s not in FAN_META_IDS]
    if not required:
        return []
    covered = set()
    for it in items:
        path = _primary_path(it)
        goal = it.get("goal") or ""
        if not (
            COMMON_FAN_PATH_RE.search(path)
            or COMMON_FAN_PATH_RE.search(goal)
            or (
                FAN_IMPL_RE.search(goal)
                and "fan_type" in (path + goal).lower()
            )
        ):
            continue
        covered.update(SPEC_TOKEN_RE.findall(it.get("覆盖") or ""))
    missing = [s for s in required if s not in covered]
    if not missing:
        return []
    sample = ",".join(missing[:12])
    more = "" if len(missing) <= 12 else ",…(+%d)" % (len(missing) - 12)
    return [
        "DOC: fan_type IsFanType cards miss %d FAN ids from spec_index: %s%s "
        "(split groups ≤5/card; rules/01 §5.1)"
        % (len(missing), sample, more)
    ]


def check_cfg_coverage_gap(
    items: List[Dict[str, str]], module_dir: Path
) -> List[str]:
    """Config 覆盖若跨号，中间存在于 spec_index 的 CFG 不得跳号漏挂。"""
    index_cfgs = set(_load_spec_ids(module_dir, "CFG"))
    if not index_cfgs:
        return []
    covered = set()
    for it in items:
        path = _primary_path(it)
        goal = it.get("goal") or ""
        if "config" not in (path + goal).lower():
            continue
        covered.update(SPEC_TOKEN_RE.findall(it.get("覆盖") or ""))
    covered_cfg = sorted(
        (s for s in covered if s.startswith("CFG-") and s in index_cfgs),
        key=lambda s: int(s.split("-")[1]),
    )
    if len(covered_cfg) < 2:
        return []
    nums = [int(s.split("-")[1]) for s in covered_cfg]
    lo, hi = min(nums), max(nums)
    holes = []
    for n in range(lo, hi + 1):
        sid = "CFG-%03d" % n
        if sid in index_cfgs and sid not in covered:
            holes.append(sid)
    if not holes:
        return []
    return [
        "DOC: Config coverage skips CFG in spec_index between %s..%s: %s "
        "(rules/01 §5.2)"
        % (covered_cfg[0], covered_cfg[-1], ",".join(holes[:8]))
    ]


# Logic 边界外：按 spec_index「实现功能」语义豁免，禁止写死 FLOW-001~003。
SPEC_ROW_RE = re.compile(
    r"^\|\s*`((?:CFG|BASE|FLOW|OP|FAN|HU|SETTLE)-\d+)`\s*\|\s*([^|\n]+)\|",
    re.M,
)
LOGIC_OUT_FLOW_RE = re.compile(r"入座|码牌|准备开始")
# 必须出现在某张卡「覆盖:」字段（FAN/CFG 另有专用闸门）
SPEC_TAG_REQUIRED_PREFIXES = ("BASE", "FLOW", "OP", "HU", "SETTLE")


def logic_out_flow_ids(index_text: str) -> Set[str]:
    """FLOW 实现功能含入座/码牌/准备开始 → 可不进 Logic 任务「覆盖:」。"""
    out: Set[str] = set()
    for m in SPEC_ROW_RE.finditer(index_text or ""):
        sid, func = m.group(1), m.group(2)
        if sid.startswith("FLOW-") and LOGIC_OUT_FLOW_RE.search(func):
            out.add(sid)
    return out


def _collect_coverage_field_ids(items: List[Dict[str, str]]) -> set:
    """只统计任务卡「覆盖:」字段，不含完成标准正文里的顺带提及。"""
    covered = set()
    for it in items:
        covered.update(SPEC_TOKEN_RE.findall(it.get("覆盖") or ""))
    return covered


def check_spec_coverage_tags(
    items: List[Dict[str, str]], module_dir: Path
) -> List[str]:
    """spec_index 中可落地 SPEC 必须挂到某卡「覆盖:」（追溯标签，非另拆任务）。

    - OP / HU / SETTLE / BASE / FLOW：默认必挂
    - Logic 边界外（实现功能含入座/码牌/准备开始）可豁免；定庄等不得因死号豁免
    - FAN / CFG：仍由 check_fan_spec_coverage / check_cfg_coverage_gap 专闸
    见 rules/01 §5.4。
    """
    idx = module_dir / "spec_index.md"
    if not idx.is_file():
        return []
    exempt = logic_out_flow_ids(idx.read_text(encoding="utf-8"))
    covered = _collect_coverage_field_ids(items)
    missing_by_prefix = {}
    for prefix in SPEC_TAG_REQUIRED_PREFIXES:
        required = [
            s
            for s in _load_spec_ids(module_dir, prefix)
            if s not in exempt
        ]
        miss = [s for s in required if s not in covered]
        if miss:
            missing_by_prefix[prefix] = miss
    if not missing_by_prefix:
        return []
    parts = []
    total = 0
    for prefix, miss in missing_by_prefix.items():
        total += len(miss)
        sample = ",".join(miss[:8])
        more = "" if len(miss) <= 8 else ",…(+%d)" % (len(miss) - 8)
        parts.append("%s×%d(%s%s)" % (prefix, len(miss), sample, more))
    return [
        "DOC: spec「覆盖:」tags miss %d ids from spec_index: %s "
        "(tag onto existing cards; ≤5/card; Logic-out 入座/码牌/准备开始 exempt; "
        "rules/01 §5.4 — 未挂覆盖≠未做任务，但交付必须挂号)"
        % (total, "; ".join(parts))
    ]


def check_stats_total(text: str, n_items: int) -> List[str]:
    """统计合计须等于可解析任务行数。"""
    if n_items <= 0:
        return []
    # Prefer explicit 合计 row
    totals = [int(m.group(1)) for m in STATS_TOTAL_RE.finditer(text)]
    if totals:
        # use last 合计-like number in doc (usually stats section)
        claimed = totals[-1]
        if claimed != n_items:
            return [
                "DOC: stats total %d != parsed task rows %d (rules/01 checklist)"
                % (claimed, n_items)
            ]
        return []
    # Fallback: sum P0+P1+P2 table cells if present
    cells = [int(m.group(1)) for m in STATS_TABLE_SUM_RE.finditer(text)]
    if len(cells) >= 1:
        claimed = sum(cells)
        if claimed != n_items and claimed > 0:
            return [
                "DOC: stats P0+P1+P2 sum %d != parsed task rows %d"
                % (claimed, n_items)
            ]
    return []


CROSS_LANE_DEP_RE = re.compile(r"@\s*(server|client)\b", re.I)
OTHER_LANE = {"server": "client", "client": "server"}


def check_no_cross_lane_depends(items: List[Dict[str, str]], lane: str) -> List[str]:
    """单端清单禁止 depends 带另一端 @tag。"""
    if lane not in ("server", "client"):
        return []
    forbid = OTHER_LANE[lane]
    errs: List[str] = []
    for it in items:
        deps = it.get("depends") or ""
        for m in CROSS_LANE_DEP_RE.finditer(deps):
            if m.group(1).lower() == forbid:
                errs.append(
                    "%s: lane=%s forbids depends `@%s` (use integration.md I*)"
                    % (it["id"], lane, forbid)
                )
    return errs


# 非 gzmj 系列禁止把番 ID 写成「1001+」套用
FAN_ID_GZMJ_DEFAULT_RE = re.compile(
    r"系列段\s*(约\s*)?1001\+|番\s*ID[^\n]{0,48}1001\+|fan[_\s-]?id[^\n]{0,48}1001\+",
    re.I,
)
NON_GZMJ_PATH_RE = re.compile(r"game_(?!gzmj)[a-z0-9]+/", re.I)
PATH_IN_GOAL_RE = re.compile(r"`([^`]+)`")


def _primary_path(it: Dict[str, str]) -> str:
    goal = it.get("goal") or ""
    m = PATH_IN_GOAL_RE.search(goal)
    return (m.group(1).replace("\\", "/") if m else "").strip()


def check_fan_id_series(items: List[Dict[str, str]]) -> List[str]:
    """非 gzmj 路径禁止验收写死「系列段 1001+」；须用本系列 id_registry 段。"""
    errs: List[str] = []
    for it in items:
        blob = "%s\n%s\n%s" % (
            it.get("goal") or "",
            it.get("完成标准") or "",
            it.get("约束") or "",
        )
        path = _primary_path(it)
        if not NON_GZMJ_PATH_RE.search(path) and not NON_GZMJ_PATH_RE.search(blob):
            continue
        if FAN_ID_GZMJ_DEFAULT_RE.search(blob):
            errs.append(
                "%s: non-gzmj path must not use fan-id wording「系列段 1001+」; "
                "use THIS series' fantype range from id_registry.yaml via "
                "ensure_id_registry (rules/01 §5.1)"
                % it["id"]
            )
    return errs


def _task_priority(it: Dict[str, str]) -> Optional[str]:
    m = PRI_LINE_RE.match((it.get("goal") or "").strip())
    return m.group(1) if m else None


def _is_context_dep_target(it: Dict[str, str]) -> bool:
    """Step 契约应依赖到的 Context 卡（common Context，不含 server stub）。"""
    goal = it.get("goal") or ""
    if STUB_GOAL_RE.search(goal):
        return False
    path = _primary_path(it)
    blob = "%s\n%s" % (path, goal)
    return bool(CONTEXT_DEP_TARGET_RE.search(blob))


def _depends_reaches(
    items: List[Dict[str, str]],
    start_id: str,
    predicate,
    *,
    max_nodes: int = 64,
) -> bool:
    by_id = {it["id"]: it for it in items}
    seen: Set[str] = set()
    stack = [start_id]
    while stack and len(seen) < max_nodes:
        tid = stack.pop()
        if tid in seen:
            continue
        seen.add(tid)
        it = by_id.get(tid)
        if not it:
            continue
        if tid != start_id and predicate(it):
            return True
        for d in split_depends(it.get("depends") or ""):
            b = base_tid(d)
            if b and b not in seen:
                stack.append(b)
    return False


def check_step_context_depends(items: List[Dict[str, str]]) -> List[str]:
    """Step 契约（com_game/*.h）须 depends 可达 Context（rules/01 §0.1c）。"""
    errs: List[str] = []
    context_ids = [it["id"] for it in items if _is_context_dep_target(it)]
    if not context_ids:
        # 无 Context 卡时由其它闸门拦；此处不重复
        return errs
    for it in items:
        path = _primary_path(it)
        if not path or not STEP_COM_GAME_H_RE.search(path.replace("\\", "/")):
            continue
        goal = it.get("goal") or ""
        if STUB_GOAL_RE.search(goal):
            continue
        tid = it["id"]
        deps = (it.get("depends") or "").strip()
        if not deps:
            errs.append(
                "%s: Step contract `%s` has empty depends; must depend Context "
                "(%s) (rules/01 §0.1c / rules/02 §2.3)"
                % (tid, path, ",".join(context_ids[:4]))
            )
            continue
        if not _depends_reaches(items, tid, _is_context_dep_target):
            errs.append(
                "%s: Step contract `%s` depends must reach Context card "
                "(%s) (rules/01 §0.1c)"
                % (tid, path, ",".join(context_ids[:4]))
            )
    return errs


def check_p1_presence(items: List[Dict[str, str]], *, strong_model: bool) -> List[str]:
    """弱模型：规则密集域存在时 P1 须达下限（rules/02 §1.1）。"""
    if strong_model:
        return []
    dense_n = 0
    p1_n = 0
    for it in items:
        goal = it.get("goal") or ""
        if _task_priority(it) == "1":
            p1_n += 1
        blob = "%s\n%s" % (goal, _task_blob(it))
        if DENSE_RE.search(blob):
            dense_n += 1
    if dense_n < P1_DENSE_MIN_CARDS:
        return []
    need = max(P1_DENSE_FLOOR, dense_n // P1_DENSE_DIVISOR)
    if p1_n < need:
        return [
            "DOC: weak-model: %d dense-domain cards but only %d P1 (need >=%d); "
            "mark branch/edge (牢庄/承包/跟庄/禁手/组包边角等) as P1 "
            "(rules/02 §1.1)" % (dense_n, p1_n, need)
        ]
    return []


def check_same_path_card_budget(items: List[Dict[str, str]], *, strong_model: bool) -> List[str]:
    """同 path .cpp 卡过多 → 弱模型波次爆炸（rules/02 §1）。fan_type 分组豁免抬高。"""
    if strong_model:
        return []
    by_path: Dict[str, List[str]] = {}
    for it in items:
        path = _primary_path(it)
        if not path.endswith(".cpp"):
            continue
        by_path.setdefault(path.replace("\\", "/"), []).append(it["id"])
    errs: List[str] = []
    for path, ids in sorted(by_path.items()):
        n = len(ids)
        hard = SAME_PATH_FAN_HARD if FAN_TYPE_CPP_RE.search(path) else SAME_PATH_CPP_HARD
        if n > hard:
            errs.append(
                "DOC: same-path `%s` has %d cards (>%d); merge by domain-group "
                "(LoadBox/特色钩子)，勿逐 key 一卡 (rules/02 §1); cards=%s"
                % (path, n, hard, ",".join(ids[:8]))
            )
    return errs


def check_same_file_depends_chain(items: List[Dict[str, str]]) -> List[str]:
    """同 path 多张实现卡：后卡须依赖同 path 前卡或共享 .h 契约卡。"""
    by_path: Dict[str, List[Dict[str, str]]] = {}
    for it in items:
        path = _primary_path(it)
        if not path or path.endswith((".yaml", ".md", ".proto")):
            # proto 可多卡但通常分文件；yaml 跳过
            if not path.endswith(".proto"):
                continue
        if path.endswith(".h"):
            continue  # 契约卡本身不强制链
        by_path.setdefault(path, []).append(it)

    id_set = {it["id"] for it in items}
    errs: List[str] = []
    for path, group in by_path.items():
        if len(group) < 2:
            continue
        # .h 契约：同目录同 stem
        stem_h = ""
        if path.endswith(".cpp"):
            stem_h = path[:-4] + ".h"
        for i, it in enumerate(group):
            if i == 0:
                continue
            prev_ids = {g["id"] for g in group[:i]}
            deps = set(base_tid(d) for d in split_depends(it.get("depends") or ""))
            deps.discard("")
            ok = bool(deps & prev_ids)
            if not ok and stem_h:
                # 允许只依赖同 stem 的 .h 契约卡
                for other in items:
                    if _primary_path(other) == stem_h and other["id"] in deps:
                        ok = True
                        break
            if not ok:
                errs.append(
                    "%s: same-file `%s` must depend on prior card on this path "
                    "(%s) or its .h contract (rules/02 §2.0)"
                    % (it["id"], path, ",".join(sorted(prev_ids)[:6]))
                )
    return errs


def check_weld_deps_budget(items: List[Dict[str, str]]) -> List[str]:
    """焊装 depends 预算：InitStep 任意焊装 ≤10；番注册 ≤6。"""
    errs: List[str] = []
    for it in items:
        goal = it.get("goal") or ""
        std = it.get("完成标准") or ""
        blob = "%s\n%s" % (goal, std)
        deps = [base_tid(d) for d in split_depends(it.get("depends") or "")]
        deps = [d for d in deps if d]
        tid = it["id"]
        if INITSTEP_ANY_WELD_RE.search(blob) and len(deps) > 10:
            errs.append(
                "%s: InitStep weld has %d direct depends (>10); "
                "split CreateStep挂接 / SetFirst+Result (rules/02 §2.2)"
                % (tid, len(deps))
            )
        if FAN_WELD_RE.search(blob) and len(deps) > 6:
            errs.append(
                "%s: fan-register weld has %d direct depends (>6); "
                "depend weld+fan contract (e.g. T110b+T034) not every IsFanType card"
                % (tid, len(deps))
            )
    return errs


def check_smoke_card(items: List[Dict[str, str]]) -> List[str]:
    """冒烟卡须具体源码路径 + depends。"""
    errs: List[str] = []
    for it in items:
        goal = it.get("goal") or ""
        if not SMOKE_RE.search(goal):
            continue
        tid = it["id"]
        paths = [p.replace("\\", "/").rstrip("/") for p in BACKTICK_PATH_RE.findall(goal)]
        if not paths:
            errs.append("%s: smoke card must backtick a concrete source file" % tid)
        else:
            for p in paths:
                if not re.search(r"\.(h|hpp|cpp|cc|cxx)$", p, re.I):
                    errs.append(
                        "%s: smoke path `%s` must be a file (.cpp/.h), not a directory"
                        % (tid, p)
                    )
        if not (it.get("depends") or "").strip():
            errs.append(
                "%s: smoke must depend on logic/weld cards (e.g. T076+T112)" % tid
            )
    return errs


def check_cmake_wiring(items: List[Dict[str, str]]) -> List[str]:
    """新建系列须有 CMakeLists 接入卡（rules/01 §5.5 / cmake-short）。"""
    series: Set[str] = set()
    for it in items:
        blob = "%s\n%s" % (it.get("goal") or "", _task_blob(it))
        for m in SERIES_IN_PATH_RE.finditer(blob.replace("\\", "/")):
            series.add(m.group(1).lower())
    need = sorted(s for s in series if s not in BUILTIN_CMAKE_SERIES)
    if not need:
        return []

    cmake_items: List[Dict[str, str]] = []
    for it in items:
        blob = "%s\n%s" % (it.get("goal") or "", _task_blob(it))
        if CMAKE_CARD_RE.search(blob):
            cmake_items.append(it)

    errs: List[str] = []
    if not cmake_items:
        errs.append(
            "DOC: new series (%s) missing CMake wiring card with path "
            "`CMakeLists.txt` (scan + common_game collect + add_game_targets; "
            "cmake-short / rules/01 §5.5)" % ", ".join(need)
        )
        return errs

    for it in cmake_items:
        tid = it["id"]
        goal = it.get("goal") or ""
        std = it.get("完成标准") or ""
        if "CMakeLists.txt" not in goal and "CMakeLists.txt" not in std:
            errs.append(
                "%s: CMake card must backtick `CMakeLists.txt` as primary path "
                "(rules/01 §5.5)" % tid
            )
        blob = goal + "\n" + std + "\n" + (it.get("约束") or "")
        hits = 0
        if re.search(r"扫描|白名单|系列目录|game_<\s*series\s*>|game_[a-z0-9]+", blob, re.I):
            hits += 1
        if re.search(r"common_game|源码收集|源收集", blob, re.I):
            hits += 1
        if re.search(r"add_game_targets|REGISTERED_GAMES|server_debug|注册.*目标", blob, re.I):
            hits += 1
        if hits < 2 and not CMAKE_THREE_RE.search(blob):
            errs.append(
                "%s: CMake acceptance must cover ≥2 of "
                "{series scan, common_game collect, add_game_targets} "
                "(cmake-short)" % tid
            )
    return errs


def check_scaffold_path_hardmap(items: List[Dict[str, str]]) -> List[str]:
    """脚手架路径/框架基类硬映射（rules/01 §4 · step-types-short）。

    与 design-detail 闸门同口径的高发反模式：Logic/Init 误进 com_game/、
    自造 steps/、stub 误名 game_server_*、Chi→ActionStep、HuChoose→HuStep。
    """
    errs: List[str] = []
    for it in items:
        tid = it["id"]
        path = _primary_path(it)
        blob = "%s\n%s\n%s" % (path, it.get("goal") or "", _task_blob(it))
        if PATH_HARDMAP_OK_RE.search(blob):
            # 约束句明示禁止某反模式时，不因禁句本身误杀
            pass

        if LOGIC_INIT_IN_COM_GAME_RE.search(blob) and not PATH_HARDMAP_OK_RE.search(
            blob
        ):
            errs.append(
                "%s: Logic/Init path under common_game/com_game/; must be "
                "common_game/common_game_logic|init.* (Step only under com_game/; "
                "rules/01 §4 / step-types-short)" % tid
            )
        if PATH_BAD_STEPS_DIR_RE.search(blob) and not re.search(
            r"(?:禁止|勿|不要|禁自造).{0,24}common_game[/\\]steps?", blob, re.I
        ):
            errs.append(
                "%s: Step path uses common_game/steps/; must be "
                "common_game/com_game/ (scaffold; rules/01 §4)" % tid
            )
        if STUB_BAD_GAME_SERVER_DATA_RE.search(blob) and not re.search(
            r"(?:禁止|勿|不要).{0,24}game_server_data", blob, re.I
        ):
            errs.append(
                "%s: stub Data path game_server_data.*; scaffold name is "
                "server_data.* (rules/01 §4 stub 表)" % tid
            )
        if STUB_BAD_GAME_SERVER_CONFIG_RE.search(blob) and not re.search(
            r"(?:禁止|勿|不要).{0,24}game_server_config", blob, re.I
        ):
            errs.append(
                "%s: stub Config path game_server_config.*; scaffold name is "
                "server_config.* (rules/01 §4 stub 表)" % tid
            )
        if CHI_BAD_ACTIONSTEP_RE.search(blob) and not CHI_BAD_ACTIONSTEP_OK_RE.search(
            blob
        ):
            errs.append(
                "%s: Chi/Chow framework base is ActionStep; must be ChowStep "
                "(com_chow.h; rules/01 §4 / step-types-short)" % tid
            )
        if HUCHOOSE_BAD_HUSTEP_RE.search(blob) and not HUCHOOSE_BAD_HUSTEP_OK_RE.search(
            blob
        ):
            errs.append(
                "%s: HuChoose framework base is HuStep; must be HuChooseStep "
                "(com_hu_choose.h; rules/01 §4 / step-types-short)" % tid
            )
    return errs


def check_data_config_cpp_pair(items: List[Dict[str, str]]) -> List[str]:
    """common Data/Config 有 .h 契约则必须有 .cpp 实现卡。"""
    blob_all = "\n".join(_task_blob(it) for it in items)
    errs: List[str] = []
    if DATA_H_RE.search(blob_all) and not DATA_CPP_RE.search(blob_all):
        errs.append(
            "DOC: have common_game_server_data.h but missing .cpp impl card "
            "(Reset/ResetRound; rules/02 §2.3)"
        )
    if CFG_H_RE.search(blob_all) and not CFG_CPP_RE.search(blob_all):
        errs.append(
            "DOC: have common_game_server_config.h but missing .cpp impl card "
            "(InitConfigByBox/ByGold; rules/02 §2.3)"
        )
    return errs


def check_delivery_artifacts(module_dir: Path, lane: str) -> List[str]:
    """5-task 收尾：索引壳 + lane_status（--require-delivery）。"""
    errs: List[str] = []
    if lane not in ("server", "client", "both"):
        return errs
    concretes = ["server", "client"] if lane == "both" else [lane]
    index = module_dir / "task.md"
    # 有分端清单时必须有索引壳
    has_lane_file = any(
        (module_dir / ("task_%s.md" % c)).is_file() for c in concretes
    )
    if has_lane_file and not index.is_file():
        errs.append(
            "DOC: missing task.md index shell; run mark_lane_status.py --write-index"
        )
    status_path = module_dir / "runtime" / "lane_status.yaml"
    if has_lane_file:
        if not status_path.is_file():
            errs.append("DOC: missing runtime/lane_status.yaml")
        else:
            try:
                import yaml  # local

                data = yaml.safe_load(status_path.read_text(encoding="utf-8")) or {}
            except Exception:
                data = {}
            lanes = data.get("lanes") if isinstance(data.get("lanes"), dict) else data
            for c in concretes:
                if (module_dir / ("task_%s.md" % c)).is_file():
                    st = (lanes or {}).get(c)
                    if st != "tasked":
                        hint = (
                            " (5-task 禁止 completed，必须 tasked --write-index)"
                            if st in ("completed", "complete", "done")
                            else ""
                        )
                        errs.append(
                            "DOC: lane_status.lanes.%s should be tasked (got %r)%s; "
                            "run mark_lane_status.py --lane %s --status tasked --write-index"
                            % (c, st, hint, c)
                        )
    return errs


def _lint_one_file(
    task_md: Path,
    *,
    lane: str,
    strong_model: bool,
    module_dir: Optional[Path] = None,
) -> List[str]:
    text = task_md.read_text(encoding="utf-8")
    items, struct_errs = parse_blocks(text)
    all_errs: List[str] = list(struct_errs)
    label = "%s[%s]" % (task_md.name, lane)
    mod = module_dir or task_md.parent

    # Compat index shell has no task lines — skip quietly
    if not items and not struct_errs:
        if "索引" in text or "兼容壳" in text:
            return []
        all_errs.append("%s: no task lines" % label)
        return all_errs

    all_errs.extend(check_structure(items))
    for it in items:
        all_errs.extend(check_item(it, strong_model=strong_model))
    all_errs.extend(check_no_cross_lane_depends(items, lane))
    all_errs.extend(check_stats_total(text, len(items)))

    # Mahjong server-only gates
    if lane == "server":
        all_errs.extend(check_required_stubs(items))
        all_errs.extend(check_fan_layering(items))
        all_errs.extend(check_initstep_ring(items))
        all_errs.extend(check_initstep_single_locus(items))
        all_errs.extend(check_fan_mutex_scope(items))
        all_errs.extend(check_welded_new_step_execute_p0(items))
        all_errs.extend(check_chi_server_override(items))
        all_errs.extend(check_chi_inherit_common(items))
        all_errs.extend(check_fan_spec_coverage(items, mod))
        all_errs.extend(check_cfg_coverage_gap(items, mod))
        all_errs.extend(check_spec_coverage_tags(items, mod))
        all_errs.extend(check_fan_id_series(items))
        all_errs.extend(check_same_file_depends_chain(items))
        all_errs.extend(check_step_context_depends(items))
        all_errs.extend(check_p1_presence(items, strong_model=strong_model))
        all_errs.extend(check_same_path_card_budget(items, strong_model=strong_model))
        all_errs.extend(check_weld_deps_budget(items))
        all_errs.extend(check_smoke_card(items))
        all_errs.extend(check_cmake_wiring(items))
        all_errs.extend(check_data_config_cpp_pair(items))
        all_errs.extend(check_scaffold_path_hardmap(items))
        all_errs.extend(check_design_anchors(items, mod))
        all_errs.extend(check_fn_coverage(items, mod))
        all_errs.extend(check_fn_anchor_acceptance(items, mod))
        all_errs.extend(check_fn_impl_not_contract_only(items, mod))
        all_errs.extend(check_define_enums_in_task(items, mod))
        all_errs.extend(check_shard_acceptance_tokens(items, mod))
        all_errs.extend(check_data_derived_queries(items, mod))
        all_errs.extend(check_tile_suit_encode_acceptance(items))
        all_errs.extend(check_new_step_identity_acceptance(items))
        all_errs.extend(check_weld_createstep_classes(items, mod))
        all_errs.extend(check_duo_xiang_hu_weld_from_design(items, mod, text))
        all_errs.extend(check_loadbox_hld_json_keys(items, mod))

    return ["%s: %s" % (label, e) if not e.startswith(label) else e for e in all_errs]


def _read_utf8(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _xiang_authority(module_dir: Path) -> str:
    parts: List[str] = []
    for rel in ("hld.md", "spec_index.md"):
        parts.append(_read_utf8(module_dir / rel))
    parts.append(_read_utf8(module_dir / "design" / "server" / "M-flow.md"))
    for path in sorted(module_dir.glob("spec_*.md")):
        if path.name == "spec_index.md":
            continue
        parts.append(_read_utf8(path))
    return "\n".join(parts)


def _xiang_mode(blob: str) -> str:
    n_multi = len(re.findall(r"一炮多响", blob or ""))
    n_single = len(re.findall(r"一炮单响", blob or ""))
    if n_multi > n_single:
        return "multi"
    if n_single > n_multi:
        return "single"
    return "unknown"


def check_duo_xiang_hu_weld_from_design(
    items: List[Dict[str, str]], module_dir: Path, task_text: str
) -> List[str]:
    """design 要求一炮单响 / NewFanFuncParams 时，task 必须有对应完成标准字面。

    主路径为一炮多响时：禁止完成标准把 SetDuoXiang(false) 写成落本卡/必须调用；
    也不再因 M-* 冻结位字面强制任务卡抄该调用。
    """
    errs: List[str] = []
    design_dir = module_dir / "design" / "server"
    if not design_dir.is_dir():
        return errs
    design_blob = ""
    for path in sorted(design_dir.glob("M-*.md")):
        try:
            design_blob += path.read_text(encoding="utf-8", errors="replace") + "\n"
        except OSError:
            continue
    ds = module_dir / "design_server.md"
    if ds.is_file():
        try:
            design_blob += ds.read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass

    task_blob = task_text or ""
    for it in items:
        task_blob += "\n" + (it.get("完成标准") or "") + "\n" + (it.get("goal") or "")

    mode = _xiang_mode(_xiang_authority(module_dir))
    if mode == "multi":
        for it in items:
            std = "%s\n%s" % (it.get("完成标准") or "", it.get("goal") or "")
            if (
                _SET_DUO_FALSE.search(std)
                and _DUO_POS_CMD.search(std)
                and not _DUO_NEG_CMD.search(std)
            ):
                errs.append(
                    "play is 一炮多响 (spec/hld/M-flow); task must not require "
                    "SetDuoXiang(false) as default (rules/01d 一炮单响; freeze "
                    "notes may say 不调用/仅当单响才)"
                )
                break
    elif re.search(
        r"一炮单响|duo_xiang\s*关|SetDuoXiang\s*\(\s*false\s*\)", design_blob, re.I
    ):
        if not re.search(r"SetDuoXiang\s*\(\s*false\s*\)", task_blob):
            errs.append(
                "design requires 一炮单响/SetDuoXiang(false) but task_server has no "
                "acceptance literal SetDuoXiang(false) on Logic/Config card "
                "(rules/01 §4.1 一炮单响)"
            )

    if re.search(r"\bNewFanFuncParams\b", design_blob):
        hu_cards = [
            it
            for it in items
            if re.search(r"com_hu|HuStep|step-hu|/hu\b", "%s %s %s" % (
                it.get("path") or "",
                it.get("goal") or "",
                it.get("id") or "",
            ), re.I)
        ]
        if hu_cards:
            hu_std = "\n".join(it.get("完成标准") or "" for it in hu_cards)
            if re.search(r"TestHu[^\n]{0,40}①|沿用框架\s*①[^\n]{0,40}TestHu", hu_std):
                if not re.search(r"NewFanFuncParams|override\s+TestHu|②.*TestHu", hu_std, re.I):
                    errs.append(
                        "Hu task keeps TestHu ① while design has NewFanFuncParams; "
                        "acceptance must require ② TestHu + NewFanFuncParams "
                        "(CheckHu is Execute落地; rules/01 §4.1 Hu×扩展 Params)"
                    )
            elif not re.search(r"NewFanFuncParams|TestHu", hu_std, re.I):
                # 仅 Judge*/CheckHu 卡：若存在实现卡且无任何工厂/TestHu 字面，提示焊装缺口
                impl = [
                    it
                    for it in hu_cards
                    if re.search(r"实现|Judge|TestHu|CheckHu", "%s %s" % (it.get("goal") or "", it.get("完成标准") or ""), re.I)
                ]
                if impl and not re.search(r"NewFanFuncParams", task_blob):
                    errs.append(
                        "design has NewFanFuncParams but no Hu/Logic task acceptance "
                        "mentions NewFanFuncParams weld (rules/01 §4.1 Hu×扩展 Params)"
                    )
                elif impl and not re.search(r"TestHu", hu_std, re.I):
                    errs.append(
                        "design has NewFanFuncParams but Hu acceptance has no TestHu "
                        "(发权 hook; CheckHu-only is not enough; rules/01 §4.1 Hu×扩展 Params)"
                    )

    if re.search(r"DealTimeOutAction|超时\s*=\s*过|响应窗口超时", task_blob):
        action_std = "\n".join(
            (it.get("完成标准") or "")
            for it in items
            if re.search(r"action|Action|DealTimeOut", "%s %s" % (it.get("path") or "", it.get("goal") or ""), re.I)
        )
        if action_std and re.search(r"DealTimeOutAction|超时", action_std):
            if not re.search(r"MsgCancel|代打|MsgPlayC", action_std):
                errs.append(
                    "Action DealTimeOut/超时 acceptance missing MsgCancel or 代打/MsgPlayC "
                    "(rules/01 §4.1 超时=过; forbid bare return true)"
                )

    return errs


def _hld_31_section(hld_text: str) -> str:
    m = _HLD_31_START.search(hld_text or "")
    if not m:
        return ""
    rest = hld_text[m.start() :]
    em = _HLD_31_END.search(rest, 8)
    return rest[: em.start()] if em else rest


def check_loadbox_hld_json_keys(
    items: List[Dict[str, str]], module_dir: Path
) -> List[str]:
    """LoadBoxJsonConfig 卡覆盖并集须含 hld §3.1 全部 JSON key。无冻结表或无 LoadBox 卡则跳过。"""
    hld_path = module_dir / "hld.md"
    if not hld_path.is_file():
        return []
    hld = _read_utf8(hld_path)
    sec = _hld_31_section(hld)
    if not sec:
        return []
    required: List[str] = []
    cfg_map: Dict[str, str] = {}
    for line in sec.splitlines():
        km = _CFG_KEY_ROW.match(line.strip())
        if not km:
            continue
        if _JSON_EXEMPT.search(line):
            continue
        key = km.group(1)
        required.append(key)
        for cid in SPEC_TOKEN_RE.findall(line):
            if cid.startswith("CFG-"):
                cfg_map[cid] = key
    if not required:
        return []
    loadbox = []
    for it in items:
        blob = "%s %s %s" % (
            it.get("完成标准") or "",
            it.get("goal") or "",
            it.get("path") or "",
        )
        if "LoadBoxJsonConfig" in blob or "LoadGoldJsonConfig" in blob:
            loadbox.append(it)
    if not loadbox:
        return []
    covered: Set[str] = set()
    for it in loadbox:
        std = "%s\n%s" % (it.get("完成标准") or "", it.get("goal") or "")
        cov = it.get("覆盖") or ""
        covered.update(_CFG_TICK.findall(std))
        for k in required:
            if re.search(r"\b%s\b" % re.escape(k), std):
                covered.add(k)
        for cid in SPEC_TOKEN_RE.findall(cov + " " + std):
            if cid in cfg_map:
                covered.add(cfg_map[cid])
    missing = [k for k in required if k not in covered]
    if not missing:
        return []
    return [
        "DOC: LoadBoxJsonConfig task coverage misses hld §3.1 JSON keys: %s "
        "(union of 完成标准 keys + 覆盖 CFG; ban 等 internally dropping keys; "
        "rules/01d 创房 JSON)" % ",".join(missing[:12])
    ]


def main(argv: Optional[List[str]] = None) -> int:
    if sys.version_info < (3, 8):
        print("[ERR] need Python >=3.8 (got %s)" % sys.version.split()[0], flush=True)
        return 1

    from lane_lib import expand_lanes, norm_lane, resolve_task_file

    p = argparse.ArgumentParser(
        description="Lint task_server.md / task_client.md / legacy task.md"
    )
    p.add_argument("--module-dir", required=True)
    p.add_argument(
        "--lane",
        default="both",
        help="server|client|both (default both; legacy: only task.md => server)",
    )
    p.add_argument(
        "--task-file",
        default=None,
        help="explicit task md path (overrides --lane file resolution)",
    )
    p.add_argument(
        "--strong-model",
        action="store_true",
        help="allow .h+.cpp same card (range omit and SPEC<=5 still enforced)",
    )
    p.add_argument(
        "--require-delivery",
        action="store_true",
        help="also require task.md index + lane_status=tasked (5-task 收尾闸门)",
    )
    args = p.parse_args(argv)

    module_dir = Path(args.module_dir)
    try:
        lane = norm_lane(args.lane)
    except ValueError as e:
        print("[ERR] %s" % e, flush=True)
        return 1

    files: List[tuple] = []  # (path, concrete_lane)
    if args.task_file:
        tf = Path(args.task_file)
        if not tf.is_file():
            print("[ERR] missing %s" % tf, flush=True)
            return 2
        concrete = "client" if "client" in tf.name.lower() else "server"
        if lane in ("server", "client"):
            concrete = lane
        files.append((tf, concrete))
    else:
        want = expand_lanes(lane)
        if not want:
            print("[ERR] lane=%s has no task list to lint (use server|client|both)" % lane, flush=True)
            return 1
        for ln in want:
            path = resolve_task_file(module_dir, ln)
            if path.is_file():
                files.append((path, ln))
            else:
                print("[ERR] missing task file for lane=%s (%s)" % (ln, path), flush=True)
                return 2

    if not files:
        print("[ERR] no task files to check", flush=True)
        return 2

    all_errs: List[str] = []
    total_tasks = 0
    for path, concrete in files:
        text = path.read_text(encoding="utf-8")
        items, _ = parse_blocks(text)
        total_tasks += len(items)
        all_errs.extend(
            _lint_one_file(
                path,
                lane=concrete,
                strong_model=args.strong_model,
                module_dir=module_dir,
            )
        )

    if args.require_delivery:
        all_errs.extend(check_delivery_artifacts(module_dir, lane))

    if all_errs:
        print("[ERR] check_task_md: %d issue(s)" % len(all_errs), flush=True)
        for e in all_errs:
            print("  - %s" % e, flush=True)
        print(
            "see game-mahjong/task/rules/tpl-tk-rule-02-weak-model-split.md",
            flush=True,
        )
        return 3

    print(
        "OK check_task_md: lane=%s file(s)=%d task(s)=%d pass"
        % (lane, len(files), total_tasks),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

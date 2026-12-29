# -*- coding: utf-8 -*-
"""类型、ID 正则、枚举。"""
from __future__ import annotations

import re
from typing import Any

from core import registry

TYPES = {str(d["type"]): str(d.get("display") or d["type"]) for d in registry.plugins() if d.get("type")}
TYPE_FROM_CN = {v: k for k, v in TYPES.items()}
TYPE_FEATURE = registry.type_feature()
FEATURE_TYPE = {v: k for k, v in TYPE_FEATURE.items()}

# NEG 只解析存量 CASE_ID；新阶梯与新用例禁止再写 NEG
DIMENSIONS = ("POS", "NEG", "BND", "MULTI", "WIN", "FLOW")
NEW_DIMENSIONS = ("POS", "BND", "MULTI", "WIN", "FLOW")
KB_MATCH = ("exact", "new")
CONCRETE = ("有", "无")
REQ_STATUS = ("in", "waived", "unstaged")
SOURCES = {"基座": "base", "复用": "reuse", "派生": "derived"}
KB_SOURCES = ("base", "reuse")
CASE_STATUS = ("in", "excluded")
BATCH_IDS = registry.batch_ids()
_TYPES_ALT = "|".join(map(re.escape, TYPES))
BATCH_RE = re.compile(r"^(?:%s)$" % "|".join(map(re.escape, BATCH_IDS.values())))
# 兼容旧调用：经典操作编号 *-NNN
KB_ID_RE = re.compile(r"^[A-Z0-9]+(?:-[A-Z0-9]+)*-\d{3}$")
# 分类型标准（与 _common/*/rules/config.yaml case_id.pattern 对齐）
OP_KB_ID_RE = re.compile(
    r"^[A-Z]{2}-(?:"
    r"(?:GANG-LIAN|CHI|PENG|GANG|HU|DRAW|TING)-\d{3}"
    r"|OP-[A-Z0-9]+(?:-[A-Z0-9]+)*"
    r")$"
)
FAN_KB_ID_RE = re.compile(
    r"^[A-Z]{2}-FAN-[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*(?:-(?:SELF|DISCARD|ROB))?(?:-\d{2})?$"
)
ADAPT_SUFFIX_RE = re.compile(r"^(.+)-M(\d{2})$")


def kb_id_problem(kb_id: str, typ: str = "") -> str:
    """知识库编号是否符合类型标准。空串=合法。"""
    kid = str(kb_id or "").strip()
    if not kid:
        return "缺 kb_id"
    if ADAPT_SUFFIX_RE.match(kid):
        return "kb_id 须为知识库编号（不带 -M 后缀）: %s" % kid
    raw = str(typ or "").strip()
    code = str(TYPE_FROM_CN.get(raw, FEATURE_TYPE.get(raw, raw)) or raw)
    if code == "FAN" or raw in ("fan", "番型"):
        if FAN_KB_ID_RE.match(kid):
            return ""
        return "番型 kb_id 须为 {MODE}-FAN-{语义键}[-(SELF|DISCARD|ROB)][-nn]: %s" % kid
    if code == "OP" or raw in ("operation", "操作"):
        if OP_KB_ID_RE.match(kid):
            return ""
        return ("操作 kb_id 须为 {MODE}-{CHI|PENG|GANG|…}-{nnn} "
                "或本游语义 {MODE}-OP-{SEMANTIC}: %s" % kid)
    if FAN_KB_ID_RE.match(kid) or OP_KB_ID_RE.match(kid) or KB_ID_RE.match(kid):
        return ""
    return "kb_id 非法: %s" % kid
UNSTAGED = "待挂阶"
UPSTREAM_FAN_PREFIX = "hld_fan#"
ASSERTION_PROFILES = ("window", "no_window", "reject", "settlement_full", "settlement_reach")
WINDOW, NO_WINDOW, REJECT, SETTLEMENT_FULL, SETTLEMENT_REACH = ASSERTION_PROFILES
WINDOW_PROFILES = (WINDOW, NO_WINDOW, REJECT)
SETTLEMENT_PROFILES = (SETTLEMENT_FULL, SETTLEMENT_REACH)
COMMON_STATUS = ("in", "waived")
EXEC_STATUS = ("not_run", "passed", "failed", "blocked")
DESIGN_STATES = ("todo", "specified")
GATES = ("req_ready", "case_ready", "plan_ready", "spec_ready")
VERIFY_GATES = ("data_ready", "fixture_ready")

_SEG = r"[A-Z0-9]+(?:-[A-Z0-9]+)*"
STAGE_RE = re.compile(r"^(%s)-([A-Z]{2})-(%s)$" % (_TYPES_ALT, _SEG))
REQ_RE = re.compile(r"^REQ-((?:%s)-[A-Z]{2}-%s)-(\d{2})$" % (_TYPES_ALT, _SEG))
REQ_KEY_RE = re.compile(r"^REQ-(%s)-([A-Z0-9]{3,}(?:-[A-Z0-9]+)*)-(\d{2})$" % _TYPES_ALT)
CASE_RE = re.compile(r"^((?:%s)-[A-Z]{2}-%s)-(%s)-(\d{2})$" % (_TYPES_ALT, _SEG, "|".join(DIMENSIONS)))
COMMON_RE = re.compile(r"^(CFG|SET|HUP)-[A-Za-z0-9_]+(?:-[A-Za-z0-9_]+)*$")
FORBIDDEN_LEAF_RE = re.compile(r"^(?:%s)-[A-Z]{2}-\d{2}$" % _TYPES_ALT)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def stage_type(stage_id: str) -> str:
    if is_batch(stage_id):
        return registry.batch_type(str(stage_id)) or ""
    m = STAGE_RE.match(str(stage_id or ""))
    return m.group(1) if m else ""


def is_batch(stage_id: str) -> bool:
    return BATCH_RE.match(str(stage_id or "")) is not None


# 机读词 → 人读表上的说法。表里两种写法都能读回来。
DIM_LABEL = {
    "POS": "正向", "NEG": "负向", "BND": "边界",
    "MULTI": "多候选", "WIN": "同窗", "FLOW": "流程",
}


CASE_STATUS_LABEL = {"in": "纳入", "excluded": "排除"}
REQ_STATUS_LABEL = {"in": "纳入", "waived": "不做", "unstaged": "待挂阶"}
DESIGN_LABEL = {"specified": "已定规格", "todo": "待写", "waived": "不做", "deferred": "暂不排"}
EXEC_LABEL = {
    "passed": "已通过", "failed": "未通过", "blocked": "阻断", "not_run": "未跑",
    "waived": "不做", "deferred": "暂不排",
}
GATE_VALUE_LABEL = {"pass": "通过", "fail": "未通过", "pending": "未开始", "waived": "不做"}
RESULT_LABEL = {"pass": "通过", "fail": "未通过", "blocked": "阻断", "not_run": "未跑"}
GATE_LABEL = {
    "req_ready": "需求", "case_ready": "用例", "plan_ready": "计划", "spec_ready": "规格",
    "data_ready": "数据", "fixture_ready": "回放包",
}
CLASS_LABEL = {
    "kb": "知识库", "main-chain": "主链",
    "qing-yise": "清一色", "qidui-variant": "七对变体", "special-hu": "特殊胡",
    "gang-chain": "杠链", "stack-bonus": "叠加加番", "mode-mark": "局规标记",
    "fulu-manzhang": "副露满张", "boundary-yupai": "余牌边界", "boundary-guo-hu": "过胡边界",
    "boundary-lou-jin": "漏禁边界",
}
KB_MATCH_LABEL = {"exact": "原样沿用", "new": "本游戏新写"}
COVERAGE_LABEL = {"基座": "基座", "复用": "复用", "派生": "派生", "—": "—", "-": "—"}
PROFILE_LABEL = {
    "window": "有权限窗", "no_window": "无权限窗", "reject": "应被拒绝",
    "settlement_full": "结算整局", "settlement_reach": "结算只认是否成牌",
}
PROVENANCE_LABEL = {"agent_provisional": "待人工确认"}
MAP_STATUS_LABEL = {"active": "已挂上"}


def kb_match_label(token: str) -> str:
    return KB_MATCH_LABEL.get(str(token or ""), str(token or ""))


def kb_match_token(shown: str) -> str:
    shown = str(shown or "").strip()
    rev = {v: k for k, v in KB_MATCH_LABEL.items()}
    return rev.get(shown, shown)


def family_labels() -> dict[str, str]:
    """家族ID → 中文名（词表「家族」列）。"""
    try:
        from core import fan_composition
        return {f["id"]: (f.get("name") or f["id"]) for f in fan_composition.vocab().families}
    except Exception:  # noqa: BLE001
        return {}


def family_label(token: str) -> str:
    text = str(token or "").strip()
    if text in ("", "—", "-"):
        return "—"
    labels = family_labels()
    if text in labels:
        return labels[text]
    rev = {v: k for k, v in labels.items()}
    if text in rev:
        return text
    return text


def family_token(shown: str) -> str:
    text = str(shown or "").strip()
    if text in ("", "—", "-"):
        return ""
    labels = family_labels()
    if text in labels:
        return text
    rev = {v: k for k, v in labels.items()}
    return rev.get(text, text)


def type_token(shown: str) -> str:
    """类型列读回机读码：中文显示名 / 类型码 / feature 名均可。"""
    text = str(shown or "").strip()
    if not text:
        return ""
    if text in TYPES:
        return text
    if text in TYPE_FROM_CN:
        return TYPE_FROM_CN[text]
    if text in FEATURE_TYPE:
        return FEATURE_TYPE[text]
    return text


def type_label(token: str) -> str:
    """机读类型码 → 中文显示名；未知则原样。"""
    tok = type_token(token)
    return TYPES.get(tok, str(token or "")) or str(token or "")


def human_token(shown: str, labels: dict[str, str]) -> str:
    """人读说法读回机读词；已经是机读词则原样返回。"""
    shown = str(shown or "").strip()
    rev = {v: k for k, v in labels.items()}
    return rev.get(shown, shown)


def dim_token(shown: str) -> str:
    """人读维度 → 机读。人读「负向」读回 POS；显式 NEG 仍保留（存量表/CASE_ID）。"""
    text = str(shown or "").strip()
    if text == "负向":
        return "POS"
    if text in DIMENSIONS:
        return text
    return human_token(text, DIM_LABEL)


def show(token: Any, labels: dict[str, str]) -> str:
    """机读词写成表上的说法；空值写成 —。"""
    text = str(token or "").strip()
    if text in ("", "—", "-"):
        return "—"
    return labels.get(text, text)


def label_dim_suffix(name: str) -> str:
    """用例名称末尾的维度码换成表上的说法。"""
    text = str(name or "").strip()
    for token, label in DIM_LABEL.items():
        suffix = "-" + token
        if text.endswith(suffix):
            return text[: -len(suffix)] + "-" + label
    return text


def display_case_name(name: str) -> str:
    """人读用例名：去掉前导编号，维度码换成中文。"""
    text = str(name or "").strip()
    if not text or text in ("—", "-"):
        return "—"
    parts = text.split()
    if len(parts) >= 2 and CJK_RE.search(parts[-1]) and not CJK_RE.search(parts[0]):
        text = " ".join(parts[1:])
    text = label_dim_suffix(text)
    return text or "—"


def kb_case_id_problem(case_id: str, kb_ref: str, match: str) -> str:
    """知识库来源用例ID：原样沿用 = 知识库ID。禁止 adapt/-Mnn。"""
    cid, ref = str(case_id or ""), str(kb_ref or "")
    match = kb_match_token(match)
    if not ref or "+" in ref:
        return "知识库来源用例须单卡引用（多卡交集归派生）"
    if ADAPT_SUFFIX_RE.match(cid):
        return "禁止 adapt/-Mnn 用例ID（只认 exact|new）: %s" % cid
    if match == "exact":
        return "" if cid == ref else "原样沿用时，用例ID 须等于知识库ID %s" % ref
    if match == "new":
        return "知识库来源（基座/复用）不得标 new（功能不同进派生）"
    return "知识库来源用例的知识库匹配只能是：原样沿用"


def stage_suite(stage_id: str) -> str:
    m = STAGE_RE.match(str(stage_id or ""))
    return m.group(2) if m else ""


def stage_id_problem(stage_id: str) -> str:
    sid = str(stage_id or "")
    if not sid:
        return "阶段ID 为空"
    if CJK_RE.search(sid):
        return "阶段ID 含中文: %s" % sid
    if FORBIDDEN_LEAF_RE.match(sid):
        return "禁止数字叶阶段: %s" % sid
    if not STAGE_RE.match(sid):
        return "阶段ID 不合规: %s" % sid
    return ""


def parse_case_id(case_id: str) -> tuple[str, str, str] | None:
    """(stage_id, dimension, nn)；不合规返回 None。"""
    m = CASE_RE.match(str(case_id or ""))
    return (m.group(1), m.group(2), m.group(3)) if m else None


def parse_req_id(req_id: str) -> tuple[str, str] | None:
    m = REQ_RE.match(str(req_id or ""))
    return (m.group(1), m.group(2)) if m else None


def parse_req_key(req_id: str) -> tuple[str, str, str] | None:
    """键形 REQ_ID `REQ-{类型}-{键}-{nn}` → (类型, 键, nn)；键首段 ≥3 字符，与阶段形不混。"""
    m = REQ_KEY_RE.match(str(req_id or ""))
    return (m.group(1), m.group(2), m.group(3)) if m else None


def cites(source: str, upstream_id: str) -> bool:
    """来源单元格是否整词引用上游ID。"""
    return re.search(r"(?<![A-Za-z0-9_#-])%s(?![A-Za-z0-9_-])" % re.escape(upstream_id), str(source or "")) is not None


def split_ids(cell: str) -> list[str]:
    """表格多值单元格：`、` / `,` / `，` / `；` 分隔；`—` 为空。"""
    text = str(cell or "").replace("⚠", "")
    out: list[str] = []
    for part in re.split(r"[、,，；;]", text):
        part = part.strip()
        if part and part not in ("—", "-", "无"):
            out.append(part)
    return out


def is_empty(cell: str) -> bool:
    return str(cell or "").strip() in ("", "—", "-")

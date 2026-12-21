#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-dd-check-blueprint
# @layer: tool
# @stage: 3-design
# @profile: -
# @purpose: 详设交卷闸门：格子 + Rec 出口/推荐袋 + Init 自建阶段占行 / 政策句 + spec 表编号差集；过不了不进写码
# @owners: 6-design-detail-check-skill

"""详设交卷闸门：按 type 写出缺口，过不了不进写码。

--owned-ids 只写环上 step_roster（要写哪些文件）。编号不预分配。
--register 按已落盘 dd_* §1 登记 owned_ids_<type>，并刷新 step_strategy。
--file 先登记本篇，再验本篇格子；差集不进 REDISPATCH，不出 NEED_CLAIM。
整包先登记再验：格子 + 遗漏/抢号/超范围对账。遗漏不进 REDISPATCH。
整包未点名且 stamp 未覆盖时 NEED_CLAIM=1，由第五步收口一次。
编号只认本轮 spec 表扫到的字面，禁止在脚本写死词头或业务词。同号同入口只比正文里的调用符号。

用法：

  py -3 tool-dd-check-blueprint.py --module-dir xtemp/<module>
  py -3 tool-dd-check-blueprint.py --module-dir xtemp/<module> --file dd_step_hu.md
  py -3 tool-dd-check-blueprint.py --module-dir xtemp/<module> --owned-ids
  py -3 tool-dd-check-blueprint.py --module-dir xtemp/<module> --register [--type play]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

_COMMON = next(
    (p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
     if (p / "xc" / "tools" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import resolve_skill_yaml, step_forms, step_identity  # noqa: E402
from coverage_base import is_client as coverage_is_client, is_server as coverage_is_server  # noqa: E402
from server import fan_ident  # noqa: E402
import requirement_cards as cards  # noqa: E402

from dd_step_entries import (
    H2_RE, TABLE_ROW_RE, SEP_RE, STEP_RE, IDENT_RE, SPEC_ID_RE, SKIP_SYMBOLS,
    _SLOT_SKIP_TITLES, _CALL_RE, _HOST_GET, WELD_VERBS, _CITE_LINE_RE,
    _READ_CITE_RE, _GETSET_IDENT_RE,
    _DISPATCH_STEPKEY, split_h2, parse_table, extract_idents, split_slot_names,
    _line_is_cite_or_getset, step_key_from_text, slot_bodies, _numbered_items,
    _item_is_cite, _item_calls, step_id_entries, step_entry_miss_ids,
    _listing_accessors,
)


SLOT_RE = re.compile(r"(?m)^###\s+`([^`]+)`")
FORBIDDEN = (
    ("见 spec", re.compile(r"见\s*spec")),
    ("细则不展开", re.compile(r"细则不展开")),
    ("依赖编号不展开", re.compile(r"依赖\s*`?[A-Z][A-Z0-9]*-\*?`?\s*不展开")),
    ("依赖编号不展开", re.compile(r"依赖\s*`[A-Z][A-Z0-9]*-[^`]+`\s*不展开")),
    ("残留 publish 填写说明", re.compile(r"填写说明")),
    ("blocked 占位", re.compile(r"\bblocked\b")),
    ("指代式表述", re.compile(r"同上|同前|见上文|见上(?!家)|并入上组|并入\s*\$?\d+")),
    ("细则不写", re.compile(r"细则不写")),
)
STEP_PUSH_AWAY = (
    ("归结算侧", re.compile(r"归结算侧")),
    ("划界 dd_settle", re.compile(r"划界\s*`?dd_settle`?")),
    ("按需求写分支", re.compile(r"按需求写分支")),
)
# 只拦独立占位 `{GetXxx}` / `GetXxx(`；「读 GetXxx」模板词不拦
_PLACEHOLDER_RE = re.compile(
    r"Recommend[.…⋯.]{1,3}|\{(?:Get|Set|Is)Xxx\}|\b(?:Get|Set|Is)Xxx\s*\("
)
_MSG_NAME_RE = re.compile(r"\bMsg[A-Za-z0-9_]+\b")
_HEADER_MARKERS = {"编号", "JSON key", "字段", "StepKey"}
# 禁令原文「禁止同上 / 禁止见 spec」不当缺口；格子里的指代仍拦
_BAN_TOKEN = r"(?:同上|同前|见上文|见上(?!家)|并入上组|见\s*spec|细则不展开|细则不写)"
_BAN_CITE_RE = re.compile(
    r"禁止\s*[「『\"]?" + _BAN_TOKEN + r"(?:\s*/\s*" + _BAN_TOKEN + r")*[」』\"]?"
)
DATA_SKIP = {"AutoProperty", "AutoPropertyBySeat"}
DATA_TYPES = {
    "uint8_t",
    "uint16_t",
    "uint32_t",
    "int8_t",
    "int16_t",
    "int32_t",
    "int",
    "bool",
}
MACRO_NAME_RE = re.compile(r"AutoProperty(?:BySeat)?\s*\(\s*\w+\s*,\s*\w+\s*,\s*(\w+)\s*\)")
METHOD_NAME_RE = re.compile(r"^(Make|Test|Recommend|New|Calc|Get|Set|Is|Check|Send|Fill|Add|Create)")
# init 清单表「派生依据」列：复用 / 调整都可以点名 `XxxStep::Method`；对账单不把登记号当硬要求
BASIS_COL = "派生依据"
# 默认 ① 的框架步：无需求号不当 ② 要格子（误标调整仍按复用验依据）
_FRAMEWORK_JU_STEPS = frozenset(
    {
        "StartStep",
        "ZhuangStep",
        "ChipStep",
        "TakeFirstStep",
        "ZhuangSelfTakeStep",
    }
)
REQ_ID_RE = SPEC_ID_RE
PARENT_SYMBOL_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*::[A-Za-z_][A-Za-z0-9_]*")
# init 焊装动词无区分度，一行里只要出现具名类就按具名类对格子
SKILL_BY_KIND = {
    "define": "1-design-detail-data-skill",
    "data": "1-design-detail-data-skill",
    "config": "1-design-detail-data-skill",
    "context": "2-design-detail-core-skill",
    "algorithm": "2-design-detail-core-skill",
    "fantype": "2-design-detail-core-skill",
    "init": "4-design-detail-logic-skill",
    "logic": "4-design-detail-logic-skill",
    "step": "3-design-detail-step-skill",
}
HINT_BY_KIND = {
    "fantype": "标题写冻结表完整枚举名或对应 IsFanType 谓词；正文写证据、真假、互斥。InitFanType / AddFan 不进本 type。",
    "data": "字段留在表里；§2 标题与字段列同字（`GetXxx` 或写口 `Add*`/`Set*`/`Del*`）。禁止另开读口标题去对写口字段。",
    "config": "表里 JSON key / SetXxx / 缺省 / 档位含义写齐；§2 有蓝图则写 `### `{符号}``。",
    "define": "§2 写「无」。枚举名一行一个。",
        "step": "每个调整 / 新增一组 `### `{符号}`` + 编号步骤。标题必须和符号列逐字相同，禁止 `CommonGame*` 当 ###；禁止 CreateStep/AddNext。",
    "algorithm": "每个调整 / 新增一组 `### `{符号}``：进哪个钩子、读哪（写函数名）、怎么判、失败怎么退、下一步调谁。",
    "context": "每个调整 / 新增 `Send*` / `Fill*` / Relink 一组 `### `{符号}``。",
    "init": "焊装表一行一组格子。该行有具名类（`CommonGameXxx` / `XxxStep`）时，标题必须带上具名类（如 `### `CreateStep / CommonGameNextTake``），禁止把多个具名类的格子合并成一个 `### `CreateStep``；整行只有焊装动词才用动词当标题。",
    "logic": "`GetStateName` / `HandleMessage` / Load 各一组 `### `{符号}``。",
}
# 本轮表里扫到的字面；词头不写死
# 以下只用于读取历史详设格式；新交付使用原卡 ID。
FP_ID_RE = re.compile(r"\bFP-(?:ST-\d{3}-\d{3}|[A-Z]+-[A-Z0-9]+)\b")
# 需求账本阶段卡片为逐原子项 bullet，非表
_AT_HEAD_RE = re.compile(r"^##\s+`?(AT-ST-\d{3}-\d{3})`?\s*(.*)$")
_AT_FP_RE = re.compile(r"\*\*功能点\s*ID\*\*[：:]\s*`?([^`\s]+)")
_AT_DUTY_RE = re.compile(r"\*\*端侧职责\*\*[：:]\s*(.*)")
_AT_LOCATE_RE = re.compile(r"\*\*来源定位\*\*[：:]\s*(.*)")
_EMPTY_SERVER_DUTY = frozenset(
    {"", "—", "-", "–", "无", "不涉及", "无服务端", "不负责", "仅客户端", "客户端"}
)
_SKIP_SPEC = {"spec_index.md", "spec_source.md", "spec_check_report.md"}
_SUMMARY_KEYS = ("配置项", "番型", "结算项", "操作", "类型", "节点", "一句话", "功能点")
_COND_KEYS = ("成立条件", "触发条件", "计算/处理规则", "流转条件", "需求")
COVER_REASON = "有服务端职责的编号，全部 dd_* §1/§2 未点名"
COVER_HINT = (
    "未点名不进 REDISPATCH。禁止按差集派 type 主写、禁止另开格、禁止按词头拆进各篇。"
    "整包收口一次。stamp 未覆盖才 NEED_CLAIM。"
    "空职责与 `UI-` 客户端号不进。未点名不是行为还缺。"
)
CLAIM_SKIP_FILES = frozenset({"dd_init.md", "dd_logic.md", "dd_define.md"})
CLAIM_STAMP_NAME = "id_claim_once.done"
CLAIM_LEDGER_NAME = "claim_once.md"
CLAIM_FILE_CAP = 24
CLAIM_PREFIX_KEEP = frozenset({"HU", "OP", "FAN", "CFG", "SETTLE", "FLOW"})
CLAIM_DROP_RE = re.compile(
    r"点击|上滑|提牌|单击|滑动选择|自己视角|他人视角|码牌|堆放"
)
CLAIM_STOP = frozenset(
    "玩家 时候 之后 以及 或者 可以 进行 统一 提及 判定 阶段 房间 一个 所有 时 后 的 与 和 或 及 等 为 对 在 把 被 从 到".split()
)
CLAIM_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9]{1,}|[\u4e00-\u9fff]{2,}")
_SERVER_DUTY_KEYS = ("服务端职责", "服务端承接")
_CLIENT_PREFIXES = frozenset({"UI"})
SCOPE_REASON = "自造编号，不在本局 spec 表"
SCOPE_HINT = "编号必须来自 yaml 准读的 spec 表，禁止自造。本闸不管认领。"
DEFINE_DUP_REASON = "§1 同一编号重复行"


def _h2_kind(title: str) -> str | None:
    title = title.strip()
    if title.startswith("1.") or title.startswith("1 "):
        return "list"
    if title.startswith("2.") or title.startswith("2 "):
        return "blueprint"
    if title.startswith("3.") or title.startswith("3 "):
        return "forbid"
    return None


def _strip_ban_citations(line: str) -> str:
    """去掉「禁止同上」这类禁令原文，再拿去匹配禁止句。"""
    return _BAN_CITE_RE.sub("", line)


def _is_table_header_line(line: str) -> bool:
    stripped = line.strip()
    if not TABLE_ROW_RE.match(stripped) or SEP_RE.match(stripped):
        return False
    cells = {cell.strip().strip("`") for cell in stripped.strip("|").split("|")}
    return bool(cells & _HEADER_MARKERS)


def _scannable_lines(text: str) -> list[tuple[int, str]]:
    """禁止句只扫 §1 / §2，不扫 §3 禁令。"""
    current: str | None = None
    out: list[tuple[int, str]] = []
    for i, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            current = _h2_kind(line[3:])
            continue
        if current in {"list", "blueprint"}:
            out.append((i, line))
    return out






def listing_row_ids(listing: str) -> list[str]:
    ids: list[str] = []
    for row in parse_table(listing):
        rid = _spec_row_id(row)
        if rid:
            ids.append(rid)
    return ids


def listing_cell_ids(listing: str) -> list[str]:
    ids: list[str] = []
    for row in parse_table(listing):
        raw = row.get("原子项 ID", "") or row.get("编号", "") or row.get("需求编号", "")
        for rid in SPEC_ID_RE.findall(raw):
            if rid not in ids:
                ids.append(rid)
    return ids


def file_id_roles(path: Path) -> dict[str, str]:
    """登记用角色：§2 展开号 = 主写；Init / Logic 点号一律引用。"""
    if _empty(path):
        return {}
    kind = file_meta(path)[0]
    text = path.read_text(encoding="utf-8", errors="replace")
    parts = split_h2(text)
    listing = parts.get("list", "")
    seen = set(listing_cell_ids(listing))
    seen.update(SPEC_ID_RE.findall(parts.get("blueprint", "")))
    if kind in {"init", "logic"}:
        return {rid: "引用" for rid in seen}
    primary = set(expanded_ids_in_file(text))
    return {rid: ("主写" if rid in primary else "引用") for rid in seen}


def server_duty_empty(text: str) -> bool:
    compact = re.sub(r"[\s`。；;]", "", text or "")
    if compact in _EMPTY_SERVER_DUTY:
        return True
    return compact.startswith("服务端不参与")


def _row_has_server_duty_col(row: dict[str, str]) -> bool:
    return any(key in row for key in _SERVER_DUTY_KEYS)


def _row_server_duty(row: dict[str, str]) -> str:
    for key in _SERVER_DUTY_KEYS:
        if key in row:
            return _cell_text(row.get(key) or "")
    return ""


def spec_item_is_client(item: dict[str, str]) -> bool:
    """客户端号不参与服务端 unrouted；优先显式 duty，旧产物回退 prefix。"""
    duty = item.get("duty") or ""
    if duty:
        return coverage_is_client(item)
    return (item.get("prefix") or "") in _CLIENT_PREFIXES


def spec_item_is_server(item: dict[str, str]) -> bool:
    """只过滤服务：有 FP 或原子行职责列，且服务端职责非空。`UI-` 不进。职责写「服务端不参与」开头的纯客户端表现不进。"""
    if server_duty_empty(item.get("server_duty") or "") and str(item.get("server_duty") or "").strip().startswith("服务端不参与"):
        return False
    duty = item.get("duty") or ""
    if duty:
        return coverage_is_server(item)
    if spec_item_is_client(item):
        return False
    if not item.get("fp_id") and not item.get("duty_from_row"):
        return False
    return not server_duty_empty(item.get("server_duty") or "")


def parse_owned_id_list(text: str) -> list[str]:
    ids: list[str] = []
    for line in text.splitlines():
        if not line.lstrip().startswith("-"):
            continue
        match = SPEC_ID_RE.search(line)
        if match and match.group(0) not in ids:
            ids.append(match.group(0))
    return ids




def slot_is_procedure(body: str) -> bool:
    numbered = [ln for ln in body.splitlines() if re.match(r"^\d+\.\s+\S", ln.strip())]
    if not numbered:
        return False
    for ln in numbered:
        if _line_is_cite_or_getset(ln):
            continue
        return True
    return False


def expanded_ids_in_file(text: str) -> set[str]:
    """只收 §2 编号步骤格子里的号。§1 挂靠字面不算「写了步骤」。"""
    blueprint = split_h2(text).get("blueprint", "")
    found: set[str] = set()
    for name, body in slot_bodies(blueprint).items():
        if not slot_is_procedure(body):
            continue
        found.update(SPEC_ID_RE.findall(name))
        found.update(SPEC_ID_RE.findall(body))
    return found


def write_utf8_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


_CREATE_STEP_RE = re.compile(r"CreateStep\s*<\s*([A-Za-z_][A-Za-z0-9_]*)\s*>")
_DATA_POINT_RE = re.compile(r"dd_data|落\s*Data|写\s*Data|见\s*Data")
_SET_IDENT_RE = re.compile(r"\bSet[A-Z][A-Za-z0-9]+\b")


def _fan_prefixes() -> tuple[str, ...]:
    return fan_ident.prefixes()


def _heading_fan_re() -> re.Pattern:
    return fan_ident.heading_regex()


def _fan_stem(ident: str) -> str:
    return fan_ident.fan_stem(ident)


def hld_proto_rec_stages(proto_text: str) -> list[str]:
    stages: list[str] = []
    for row in parse_table(proto_text or ""):
        msg = " ".join(
            str(row.get(key) or "")
            for key in ("全限定消息名", "消息名", "XYID")
        )
        if not _REC_RE.search(msg) and "Rec" not in msg:
            continue
        stage = (row.get("主流程阶段") or "").strip().strip("`")
        if stage and stage not in SKIP_SYMBOLS and stage not in stages:
            stages.append(stage)
    return stages
















def entry_named_gaps(
    server_dir: Path, module_dir: Path | None = None
) -> list[dict[str, object]]:
    """编号步骤必须点名入口。点不出的报缺口，禁止静默跳过。"""
    allowed = None
    if module_dir is not None:
        allowed = {
            item["id"]
            for item in collect_spec_items(resolve_spec_dir(Path(module_dir)))
        }
    skip = _listing_accessors(server_dir)
    gaps: list[dict[str, object]] = []
    for path in sorted(Path(server_dir).glob("dd_step_*.md")):
        if _is_step_alias_output(path.name) or _empty(path):
            continue
        blob = path.read_text(encoding="utf-8", errors="replace")
        miss = step_entry_miss_ids(blob, file_meta(path)[1], allowed, skip)
        if not miss:
            continue
        gaps.append(
            _file_gap(
                path,
                "§2 编号步骤没点名入口",
                miss,
                "本类入口写 `Method()`，指别类写 `OtherStep::Method()`，都要带括号。"
                "本篇没缺口就把该条改成只 Get 并点名邻篇。",
            )
        )
    return gaps


def _emit_entry_gaps(
    rid: str,
    entry: str,
    files: list[str],
) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for name in files:
        kind, typ, skill = file_meta(Path(name))
        out.append(
            {
                "file": name,
                "kind": kind,
                "type": typ,
                "skill": skill,
                "reason": "同一编号、同一入口在多篇 step 的 §2 都写了步骤",
                "symbols": [rid],
                "hint": "同一调用符号只留一篇步骤。禁止按词头清号。",
                "lines": ["entry=%s" % entry],
                "redisp": True,
            }
        )
    return out




def duplicate_step_gaps(server_dir: Path, module_dir: Path | None = None) -> list[dict[str, object]]:
    allowed = None
    if module_dir is not None:
        allowed = {
            item["id"]
            for item in collect_spec_items(resolve_spec_dir(Path(module_dir)))
        }
    skip = _listing_accessors(server_dir)
    by_id: dict[str, dict[str, set[str]]] = {}
    for path in sorted(Path(server_dir).glob("dd_step_*.md")):
        if _is_step_alias_output(path.name) or _empty(path):
            continue
        typ = file_meta(path)[1]
        blob = path.read_text(encoding="utf-8", errors="replace")
        for rid, found in step_id_entries(blob, typ, allowed, skip).items():
            by_id.setdefault(rid, {})[path.name] = found
    gaps: list[dict[str, object]] = []
    seen: set[tuple[str, str, str]] = set()
    for rid, per_file in sorted(by_id.items()):
        entry_files: dict[str, list[str]] = {}
        for name, found in per_file.items():
            for entry in found:
                entry_files.setdefault(entry, []).append(name)
        for entry, files in sorted(entry_files.items()):
            uniq = sorted(set(files))
            if len(uniq) < 2:
                continue
            for gap in _emit_entry_gaps(rid, entry, uniq):
                key = (str(gap["file"]), rid, entry)
                if key in seen:
                    continue
                seen.add(key)
                gaps.append(gap)
    return gaps


_JSON_KEY_RE =_JSON_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_SETTER_RE = re.compile(r"Set([A-Z][A-Za-z0-9]*)")


def _setter_implied_json_key(setxxx: str) -> str:
    match = _SETTER_RE.search(setxxx)
    if not match:
        return ""
    return re.sub(r"(?<!^)([A-Z])", r"_\1", match.group(1)).lower()


def _switch_contract(meaning: str) -> bool:
    return "开" in meaning and "关" in meaning


def _bool_like_setter(setxxx: str) -> bool:
    name = setxxx.strip().strip("`")
    return name.startswith("SetIs") or "Enable" in name or name.endswith("Flag")


def _same_name_parent_consumed(row: dict[str, str], token: str, implied: str) -> bool:
    strategy = row.get("策略", "")
    landing = row.get("落点", "")
    setxxx = row.get("SetXxx", "")
    if "BaseData" in setxxx:
        return False
    if not (("复用" in strategy) and ("①" in landing) and implied and token == implied):
        return False
    if _switch_contract(row.get("档位含义", "")) and not _bool_like_setter(setxxx):
        return False
    return True


def frozen_written_json_keys(config_text: str) -> list[str]:
    sections = split_h2(config_text)
    rows = parse_table(sections.get("list", ""))
    out: list[str] = []
    for row in rows:
        raw = row.get("JSON key", "").strip()
        if not raw or "不另开" in raw:
            continue
        token = raw.split()[0].strip("`")
        if not _JSON_KEY_RE.match(token):
            continue
        implied = _setter_implied_json_key(row.get("SetXxx", ""))
        if _same_name_parent_consumed(row, token, implied):
            continue
        out.append(token)
    return list(dict.fromkeys(out))


def load_slot_text(logic_text: str) -> str:
    blueprint = split_h2(logic_text).get("blueprint", "")
    parts: list[str] = []
    for name, body in slot_bodies(blueprint).items():
        if "LoadBox" in name or "LoadGold" in name:
            parts.append(body)
    return "\n".join(parts)


def _key_has_contains(slot_text: str, key: str) -> bool:
    pattern = re.compile(r'contains\s*\(\s*["\']' + re.escape(key) + r'["\']\s*\)')
    return bool(pattern.search(slot_text))


_CONTAINS_PLACEHOLDER_RE = re.compile(r'contains\s*\(\s*["\']<[^"\']+>["\']\s*\)')
_SETXXX_TOKEN_RE = re.compile(r"\bSetXxx\b")


def _kgftid_star_re() -> re.Pattern:
    return fan_ident.star_regex()


def _kgftid_ident_re() -> re.Pattern:
    return fan_ident.ident_regex(right=r"[A-Z][A-Za-z0-9]+")


def loadbox_placeholder_gaps(server_dir: Path) -> list[dict[str, object]]:
    logic_path = Path(server_dir) / "dd_logic.md"
    if _empty(logic_path):
        return []
    slot_text = load_slot_text(logic_path.read_text(encoding="utf-8", errors="replace"))
    hits: list[str] = []
    if _CONTAINS_PLACEHOLDER_RE.search(slot_text):
        hits.append('contains("<key>")')
    if _kgftid_star_re().search(slot_text):
        hits.append("番型 ident 占位")
    if _SETXXX_TOKEN_RE.search(slot_text):
        hits.append("SetXxx")
    if not hits:
        return []
    kind, typ, skill = file_meta(logic_path)
    return [
        {
            "file": logic_path.name,
            "kind": kind,
            "type": typ,
            "skill": skill,
            "reason": "LoadBox / LoadGold 格子出现 contains(\"<key>\") / SetXxx / 番型 ident 占位",
            "symbols": hits,
            "hint": "每个已冻 key 写 contains(\"该key\") 和真实 setter / ident。",
            "lines": hits,
            "redisp": True,
        }
    ]


def loadbox_key_gaps(server_dir: Path) -> list[dict[str, object]]:
    config_path = Path(server_dir) / "dd_config.md"
    logic_path = Path(server_dir) / "dd_logic.md"
    if _empty(config_path) or _empty(logic_path):
        return []
    keys = frozen_written_json_keys(config_path.read_text(encoding="utf-8", errors="replace"))
    slot_text = load_slot_text(logic_path.read_text(encoding="utf-8", errors="replace"))
    missing = [key for key in keys if not _key_has_contains(slot_text, key)]
    if not missing:
        return []
    kind, typ, skill = file_meta(logic_path)
    return [
        {
            "file": logic_path.name,
            "kind": kind,
            "type": typ,
            "skill": skill,
            "reason": "LoadBox / LoadGold 格子未对已写完整 JSON key 写出 contains",
            "symbols": missing,
            "hint": "在 LoadBox / LoadGold 格子对每个已冻 key 写出 contains。",
            "lines": missing,
            "redisp": True,
        }
    ]


_LOGIC_WELD_RE = re.compile(r"\b(?:CreateStep|AddNexts?|InitSuits|AddFanType)\b")
_REC_RE = re.compile(r"\bMsg[A-Za-z0-9]+Rec\b")
_RECOMMEND_STAR_RE = re.compile(r"Recommend\*")
_INITFANTYPE_HEAD_RE = re.compile(r"(?m)^###\s+.*\bInitFanType\b")


def logic_weld_gaps(server_dir: Path) -> list[dict[str, object]]:
    path = Path(server_dir) / "dd_logic.md"
    if _empty(path):
        return []
    blueprint = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("blueprint", "")
    hits: list[str] = []
    for _name, body in slot_bodies(blueprint).items():
        for line in body.splitlines():
            if "禁止" in line:
                continue
            hits.extend(_LOGIC_WELD_RE.findall(line))
    if not hits:
        return []
    kind, typ, skill = file_meta(path)
    uniq = list(dict.fromkeys(hits))
    return [
        {
            "file": path.name,
            "kind": kind,
            "type": typ,
            "skill": skill,
            "reason": "Logic §2 格子写了 CreateStep / AddNext / InitSuits / AddFanType",
            "symbols": uniq,
            "hint": "焊环只在 Init；Logic 只调 Init 入口。",
            "lines": uniq,
            "redisp": True,
        }
    ]


def _section12(text: str) -> str:
    parts = split_h2(text)
    return "\n".join(filter(None, (parts.get("list"), parts.get("blueprint"))))


def ident_star_gaps(server_dir: Path) -> list[dict[str, object]]:
    gaps: list[dict[str, object]] = []
    for name in ("dd_config.md", "dd_context.md", "dd_init.md", "dd_algorithm.md", "dd_fantype.md"):
        path = Path(server_dir) / name
        if _empty(path):
            continue
        blob = _section12(path.read_text(encoding="utf-8", errors="replace"))
        hits: list[str] = []
        for line in blob.splitlines():
            if "禁止" in line:
                continue
            if fan_ident.star_use_regex().search(line):
                hits.append("番型 ident 占位")
                break
        if not hits:
            continue
        kind, typ, skill = file_meta(path)
        gaps.append(
            {
                "file": path.name,
                "kind": kind,
                "type": typ,
                "skill": skill,
                "reason": "清单或 §2 留下番型 ident 占位",
                "symbols": hits,
                "hint": "写成冻结表完整枚举名。",
                "lines": hits,
                "redisp": True,
            }
        )
    return gaps


def algorithm_heading_gaps(server_dir: Path) -> list[dict[str, object]]:
    path = Path(server_dir) / "dd_algorithm.md"
    if _empty(path):
        return []
    blueprint = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("blueprint", "")
    hits: list[str] = []
    if _RECOMMEND_STAR_RE.search(blueprint):
        hits.append("Recommend*")
    if _INITFANTYPE_HEAD_RE.search(blueprint):
        hits.append("InitFanType")
    if not hits:
        return []
    kind, typ, skill = file_meta(path)
    return [
        {
            "file": path.name,
            "kind": kind,
            "type": typ,
            "skill": skill,
            "reason": "Algorithm §2 标题留下 Recommend* 或 InitFanType",
            "symbols": hits,
            "hint": "Recommend 写完整函数名；InitFanType 只留 Init。",
            "lines": hits,
            "redisp": True,
        }
    ]


def load_hld_proto(module_dir: Path | None) -> str:
    if module_dir is None:
        return ""
    path = Path(module_dir) / "2-arch" / "hld_proto.md"
    if path.is_file():
        return path.read_text(encoding="utf-8", errors="replace")
    return ""


def load_hld_flow(module_dir: Path | None) -> str:
    if module_dir is None:
        return ""
    path = Path(module_dir) / "2-arch" / "hld_flow.md"
    if path.is_file():
        return path.read_text(encoding="utf-8", errors="replace")
    return ""


_EX_STATE_RE = re.compile(r"\bkGameExState([A-Z][A-Za-z0-9]*)\b")


def required_self_stepkeys(module_dir: Path | None) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for stem in _EX_STATE_RE.findall(load_hld_flow(module_dir)):
        key = stem + "Step"
        if key not in seen:
            seen.add(key)
            found.append(key)
    return found


def hld_flow_chain_stepkeys(module_dir: Path | None) -> list[str]:
    """焊环步骤链「Step」列 → StepKey。吃 / 听只认链上有没有，不认默认图。"""
    found: list[str] = []
    seen: set[str] = set()
    for row in parse_table(load_hld_flow(module_dir)):
        raw = (row.get("Step") or "").strip().strip("`")
        if not raw:
            continue
        token = raw.split()[0]
        key = token if token.endswith("Step") else _DISPATCH_STEPKEY.get(token.lower().replace("_", ""))
        if key and key not in seen:
            seen.add(key)
            found.append(key)
    return found


def required_conditional_stepkeys(module_dir: Path | None) -> list[str]:
    """步骤链点名的条件挂。"""
    want = {"WaitStep", "ChowStep", "HuChooseStep"}
    return [key for key in hld_flow_chain_stepkeys(module_dir) if key in want]


def init_stage_row_gaps(
    server_dir: Path,
    module_dir: Path | None,
) -> list[dict[str, object]]:
    required = required_self_stepkeys(module_dir)
    if not required:
        return []
    path = Path(server_dir) / "dd_init.md"
    if _empty(path):
        return []
    listing = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("list", "")
    by_key: dict[str, dict[str, str]] = {}
    for row in parse_table(listing):
        key = (row.get("StepKey") or "").strip().strip("`")
        if key:
            by_key[key] = row
    missing = [key for key in required if key not in by_key]
    reused = [
        key
        for key in required
        if key in by_key and not is_adj(by_key[key].get("策略") or "")
    ]
    gaps: list[dict[str, object]] = []
    if missing:
        gaps.append(
            _file_gap(
                path,
                "焊装清单漏了自建阶段 StepKey，Step 不会派",
                missing,
                "hld_flow 的 kGameExStateXxx 必须占 XxxStep 一行，策略调整或新增。",
            )
        )
    if reused:
        gaps.append(
            _file_gap(
                path,
                "自建阶段标了复用，Step 不会派",
                reused,
                "无框架 *Step 的自建阶段必须 调整/新增，禁止 ①。",
            )
        )
    return gaps


def _init_listing_by_stepkey(path: Path) -> dict[str, dict[str, str]]:
    listing = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("list", "")
    by_key: dict[str, dict[str, str]] = {}
    for row in parse_table(listing):
        key = (row.get("StepKey") or "").strip().strip("`")
        if key:
            by_key[key] = row
    return by_key


def init_roster_row_gaps(
    server_dir: Path,
    module_dir: Path | None,
) -> list[dict[str, object]]:
    """环上 roster 每一行都要占 dd_init 清单（含 ①），否则该步不会 CreateStep。"""
    path = Path(server_dir) / "dd_init.md"
    if _empty(path):
        return []
    by_key = _init_listing_by_stepkey(path)
    roster = step_roster_keys(
        Path(module_dir) if module_dir is not None else resolve_module_dir(Path(server_dir))
    )
    missing: list[str] = []
    for key in roster.values():
        if key not in by_key and key not in missing:
            missing.append(key)
    if not missing:
        return []
    return [
        _file_gap(
            path,
            "环上 roster 的 Step 没占清单行，不会 CreateStep",
            missing,
            "roster 每只都要占行并 CreateStep；无缺口就标复用 ①。",
        )
    ]


def init_huchoose_continue_gaps(server_dir: Path) -> list[dict[str, object]]:
    return []


def init_huchoose_hub_gaps(server_dir: Path) -> list[dict[str, object]]:
    return []


def init_strategy_copy_gaps(server_dir: Path) -> list[dict[str, object]]:
    path = Path(server_dir) / "dd_init.md"
    if _empty(path):
        return []
    by_key = _init_listing_by_stepkey(path)
    created = set(
        _CREATE_STEP_RE.findall(path.read_text(encoding="utf-8", errors="replace"))
    )
    hits: list[str] = []
    blank_basis: list[tuple[str, str]] = []
    for row in iter_strategy_rows(Path(server_dir)):
        key = row["stepkey"]
        if row["策略"] == "未产出":
            continue
        want_basis = (row.get("派生依据") or "").strip()
        if is_adj(row["策略"]) and want_basis in SKIP_SYMBOLS:
            blank_basis.append((str(row.get("type") or ""), key))
        init_row = by_key.get(key)
        if init_row is None:
            continue
        if (init_row.get("策略") or "").strip() != row["策略"]:
            hits.append("%s 策略" % key)
        if _layer_mark(init_row.get("落点") or "") != _layer_mark(row["层"]):
            hits.append("%s 落点" % key)
        want_cls = (row.get("类") or "").strip()
        if want_cls and want_cls not in SKIP_SYMBOLS:
            have_cls = (
                (init_row.get("玩法类") or "").strip().strip("`")
                if "③" in (row.get("层") or "")
                else (init_row.get("系列类") or "").strip().strip("`")
            )
            if have_cls != want_cls:
                hits.append("%s 焊装类" % key)
            if row["策略"] == "调整" and want_cls not in created:
                hits.append("CreateStep<%s>" % want_cls)
    gaps: list[dict[str, object]] = []
    if hits:
        gaps.append(
            _file_gap(
                path,
                "Init 清单没照抄焊层对账单",
                hits,
                "策略 / 落点 / 焊装类 / CreateStep<T> 照抄 step_strategy 字面。"
                "派生依据由 Init 自证，禁止用对账单钩子反锁 Init。",
            )
        )
    for typ, key in blank_basis:
        gaps.append(
            _file_gap(
                Path(server_dir) / ("dd_step_%s.md" % typ),
                "调整行对账单派生依据算不出符号",
                [key],
                "对账单调整行写本行 `XxxStep::Method` 或自建阶段宏；禁止用登记簿号顶。",
            )
        )
    return gaps


def hld_weld_marks(module_dir: Path | None) -> dict[str, str]:
    """焊环表 Step → 复用/调整/新增。"""
    marks: dict[str, str] = {}
    if module_dir is None:
        return marks
    for row in parse_table(load_hld_flow(module_dir)):
        raw = (row.get("Step") or "").strip().strip("`")
        mark = (row.get("复用/差异") or "").strip().strip("`")
        token = raw.split()[0] if raw else ""
        if token and mark in {"复用", "调整", "新增"}:
            marks[_step_identity(token)] = mark
    return marks


def _strategy_token(cell: str) -> str:
    text = (cell or "").strip().strip("`")
    return text if text in {"复用", "调整", "新增"} else ""


def step_hld_strategy_gaps(path: Path, module_dir: Path | None) -> list[dict[str, object]]:
    """焊环标调整或新增时，详设策略必须是同一个词。焊环标复用时，允许升成调整或新增。禁止复用/调整这种并写。"""
    if module_dir is None or not path.name.startswith("dd_step_"):
        return []
    expected = hld_weld_marks(module_dir).get(_step_identity(path.stem[len("dd_step_"):]))
    if expected not in {"复用", "调整", "新增"}:
        return []
    listing = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("list", "")
    allowed = {"复用", "调整"} if expected == "复用" else {expected}
    bad = [
        (row.get("策略") or "").strip()
        for row in parse_table(listing)
        if _strategy_token(row.get("策略") or "") not in allowed
    ]
    if not bad:
        return []
    return [_file_gap(
        path,
        "策略不是单一的复用、调整或新增",
        bad,
        "策略格只填复用、调整、新增之一。焊环标调整或新增时必须相同。焊环标复用而父类没有本玩法要求的行为时，本篇写调整，不改概要，禁止写成新增或复用/调整。",
    )]


def owned_blank_listing_gaps(path: Path) -> list[dict[str, object]]:
    if not path.name.startswith("dd_step_"):
        return []
    listing = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("list", "")
    blanks = [
        (row.get("系列类") or row.get("玩法类") or "调整行")
        for row in parse_table(listing)
        if is_adj(row.get("策略") or "") and not _spec_row_id(row)
    ]
    if not blanks:
        return []
    return [
        _file_gap(
            path,
            "调整行编号列不能只填 —",
            blanks[:8],
            "调整行必须写本步原子项 ID，禁止只填 —。",
        )
    ]


def data_settle_item_gaps(
    server_dir: Path,
    module_dir: Path | None,
) -> list[dict[str, object]]:
    """只比本轮 spec 字面：AddSettleItem 行上的编号必须在本轮表里。结构/词头不判。"""
    if module_dir is None:
        return []
    allowed = {
        item["id"]
        for item in collect_spec_items(resolve_spec_dir(Path(module_dir)))
    }
    if not allowed:
        return []
    extra: list[str] = []
    data_path = Path(server_dir) / "dd_data.md"
    if not _empty(data_path):
        listing = split_h2(data_path.read_text(encoding="utf-8", errors="replace")).get("list") or ""
        for row in parse_table(listing):
            if "AddSettleItem" not in (row.get("字段") or ""):
                continue
            extra.extend(
                rid
                for rid in SPEC_ID_RE.findall(row.get("编号") or "")
                if rid not in allowed
            )
    if not extra:
        return []
    return [
        _file_gap(
            data_path,
            "AddSettleItem 编号不在本轮 spec 表",
            list(dict.fromkeys(extra)),
            "编号必须来自本轮 spec 表字面，禁止自造。",
        )
    ]


# kHuanDirNone / kKongTakeDirOrder → 词根 HuanDir / KongTakeDir，符号列还要有类型名
_K_DIR_VAL_RE = re.compile(r"\bk([A-Z][A-Za-z0-9]*Dir)[A-Z][A-Za-z0-9]*\b")


def _define_symbol_idents(server_dir: Path) -> set[str]:
    path = Path(server_dir) / "dd_define.md"
    if _empty(path):
        return set()
    listing = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("list") or ""
    out: set[str] = set()
    for row in parse_table(listing):
        out.update(IDENT_RE.findall(row.get("符号") or ""))
    return out


_QUALIFIED_ENUM_RE = re.compile(r"\b([A-Za-z_]\w*)::(k[A-Za-z0-9_]+)\b")
_DEFINE_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _hld_copy_ident_ok(ident: str, tokens: set[str], types: set[str]) -> bool:
    """枚举名必须抄概要；概要不写的运行时结构体名允许另占。"""
    if ident in tokens or ident in types or ident.startswith("k"):
        return True
    return not ident.endswith("Type")


def define_hld_copy_gaps(server_dir: Path, module_dir: Path | None) -> list[dict[str, object]]:
    """dd_define 符号列只能抄 hld_define 已冻完整名。"""
    if module_dir is None:
        return []
    hld_path = Path(module_dir) / "2-arch" / "hld_define.md"
    define_path = Path(server_dir) / "dd_define.md"
    if not hld_path.is_file() or _empty(define_path):
        return []
    hld_text = hld_path.read_text(encoding="utf-8", errors="replace").replace("`", "")
    tokens = set(_DEFINE_IDENT_RE.findall(hld_text))
    qualified = {"%s::%s" % pair for pair in _QUALIFIED_ENUM_RE.findall(hld_text)}
    members = {pair.split("::", 1)[1] for pair in qualified} | {tok for tok in tokens if tok.startswith("k")}
    types = {pair.split("::", 1)[0] for pair in qualified}
    listing = split_h2(define_path.read_text(encoding="utf-8", errors="replace")).get("list") or ""
    extra: list[str] = []
    for row in parse_table(listing):
        cell = (row.get("符号") or "").replace("`", "")
        for typ, member in _QUALIFIED_ENUM_RE.findall(cell):
            name = "%s::%s" % (typ, member)
            if name in qualified:
                continue
            if name not in extra:
                extra.append(name)
        for member in re.findall(r"\bk[A-Z][A-Za-z0-9]*\b", cell):
            if member not in members and member not in extra:
                extra.append(member)
        for ident in _DEFINE_IDENT_RE.findall(cell):
            if _hld_copy_ident_ok(ident, tokens, types):
                continue
            if ident not in extra:
                extra.append(ident)
    if not extra:
        return []
    return [
        _file_gap(
            define_path,
            "dd_define 符号不是 hld_define 冻结名的子集",
            extra,
            "枚举完整名逐字抄 hld_define；概要不写的运行时结构体可以另占。",
        )
    ]


def define_dir_enum_type_gaps(server_dir: Path) -> list[dict[str, object]]:
    """符号列有 k*Dir* 值时，必须同时写出方向枚举类型名。"""
    define_path = Path(server_dir) / "dd_define.md"
    if _empty(define_path):
        return []
    listing = split_h2(define_path.read_text(encoding="utf-8", errors="replace")).get("list") or ""
    define_syms = _define_symbol_idents(server_dir)
    stems: list[str] = []
    for row in parse_table(listing):
        for stem in _K_DIR_VAL_RE.findall(row.get("符号") or ""):
            if stem not in stems:
                stems.append(stem)
    missing = [
        stem
        for stem in stems
        if stem not in define_syms and (stem + "Type") not in define_syms
    ]
    if not missing:
        return []
    return [
        _file_gap(
            define_path,
            "方向枚举只列 k 值，符号列没有类型名",
            missing,
            "符号列写出方向枚举类型名，与 Data 袋类型同一字。",
        )
    ]


def _file_gap(
    path: Path,
    reason: str,
    symbols: list[str],
    hint: str,
    lines: list[str] | None = None,
) -> dict[str, object]:
    kind, typ, skill = file_meta(path)
    return {
        "file": path.name,
        "kind": kind,
        "type": typ,
        "skill": skill,
        "reason": reason,
        "symbols": symbols,
        "hint": hint,
        "lines": list(lines) if lines is not None else list(symbols),
        "redisp": True,
    }


def data_has_get_slots(data_text: str) -> bool:
    blueprint = split_h2(data_text).get("blueprint", "")
    if blueprint_is_none(blueprint):
        return False
    return any(name.startswith("Get") for name in slot_bodies(blueprint))


def rec_msg_stems(proto: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for msg in dict.fromkeys(_REC_RE.findall(proto)):
        stem = msg
        if stem.startswith("Msg"):
            stem = stem[3:]
        if stem.endswith("Rec"):
            stem = stem[:-3]
        if stem:
            out.append((msg, stem))
    return out


def data_has_rec_get(data_text: str, stem: str) -> bool:
    listing = split_h2(data_text).get("list", "")
    blueprint = split_h2(data_text).get("blueprint", "")
    blob = "%s\n%s" % (listing, blueprint)
    return bool(re.search(r"\b(?:Get|Set)%sRec\b" % re.escape(stem), blob))


def data_rec_bag_gaps(
    server_dir: Path,
    proto_text: str = "",
    module_dir: Path | None = None,
) -> list[dict[str, object]]:
    proto = proto_text or load_hld_proto(Path(module_dir) if module_dir is not None else None)
    recs = rec_msg_stems(proto)
    if not recs:
        return []
    path = Path(server_dir) / "dd_data.md"
    if _empty(path):
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    missing = [msg for msg, stem in recs if not data_has_rec_get(text, stem)]
    if not missing:
        return []
    return [
        _file_gap(
            path,
            "概要协议表有 Rec 时 Data 没有对应 GetXxxRec",
            missing,
            "Rec / C / S 各占 GetXxxRec / GetXxxCommit / GetXxxResult，禁止用提交袋顶推荐袋。",
        )
    ]


def context_rec_send_gaps(
    server_dir: Path,
    proto_text: str = "",
    module_dir: Path | None = None,
) -> list[dict[str, object]]:
    proto = proto_text or load_hld_proto(Path(module_dir) if module_dir is not None else None)
    recs = rec_msg_stems(proto)
    if not recs:
        return []
    path = Path(server_dir) / "dd_context.md"
    if _empty(path):
        return []
    blob = path.read_text(encoding="utf-8", errors="replace")
    missing = [
        msg
        for msg, stem in recs
        if not re.search(r"\bSend%sRec\b" % re.escape(stem), blob)
    ]
    if not missing:
        return []
    return [
        _file_gap(
            path,
            "概要协议表有 Rec 时 Context 没有 Send*Rec",
            missing,
            "已冻 Msg*Rec 必须各占 Send*Rec，禁止只写 Send*S。",
        )
    ]


def step_rec_skip_gaps(
    server_dir: Path,
    proto_text: str = "",
    module_dir: Path | None = None,
) -> list[dict[str, object]]:
    return []


def init_fanrep_policy_gaps(server_dir: Path) -> list[dict[str, object]]:
    return []


def step_body_weld_gaps(server_dir: Path) -> list[dict[str, object]]:
    root = Path(server_dir)
    if not root.is_dir():
        return []
    gaps: list[dict[str, object]] = []
    for path in sorted(root.glob("dd_step_*.md")):
        if _is_step_alias_output(path.name) or _empty(path):
            continue
        blueprint = split_h2(path.read_text(encoding="utf-8", errors="replace")).get(
            "blueprint", ""
        )
        hits: list[str] = []
        if re.search(r"\bCreateStep\s*<", blueprint):
            hits.append("CreateStep")
        if re.search(r"->AddNexts?\s*\(", blueprint):
            hits.append("AddNext")
        if not hits:
            continue
        gaps.append(
            _file_gap(
                path,
                "step §2 写了焊环动词，焊环只写 dd_init",
                hits,
                "CreateStep / AddNext 只留 Init；本步格子只写钩子。",
            )
        )
    return gaps


def _this_run_step_hooks(server_dir: Path) -> set[str]:
    names: set[str] = set()
    root = Path(server_dir)
    if not root.is_dir():
        return names
    for path in root.glob("dd_step_*.md"):
        if _is_step_alias_output(path.name) or _empty(path):
            continue
        blueprint = split_h2(path.read_text(encoding="utf-8", errors="replace")).get(
            "blueprint", ""
        )
        for title in slot_bodies(blueprint):
            if title in _SLOT_SKIP_TITLES:
                continue
            short = title.split("::")[-1].split("/")[-1].strip()
            if short.endswith("Step"):
                continue
            if re.match(r"^[A-Z][A-Za-z0-9]*$", short):
                names.add(short)
    return names


def init_step_hook_gaps(server_dir: Path) -> list[dict[str, object]]:
    hooks = _this_run_step_hooks(server_dir)
    if not hooks:
        return []
    path = Path(server_dir) / "dd_init.md"
    if _empty(path):
        return []
    blueprint = split_h2(path.read_text(encoding="utf-8", errors="replace")).get(
        "blueprint", ""
    )
    skip = {
        "CommonGameInit",
        "InitStep",
        "InitSuits",
        "InitFanType",
        "AddFanType",
        "InitAlgorithm",
    } | _SLOT_SKIP_TITLES
    hook_re = re.compile(
        r"\b(?:%s)\b" % "|".join(re.escape(name) for name in sorted(hooks, key=len, reverse=True))
    )
    hits: list[str] = []
    for name, body in slot_bodies(blueprint).items():
        if name in skip or any(verb in name for verb in WELD_VERBS):
            continue
        scanned = "\n".join(
            line for line in body.splitlines() if "禁止" not in line
        )
        if hook_re.search(scanned):
            hits.append(name)
    if not hits:
        return []
    return [
        _file_gap(
            path,
            "Init 非焊装格子写了本轮 Step 钩子",
            hits,
            "Init §2 只写 CreateStep 与入口差异；行牌钩子归本轮对应 Step 的 ### 格。",
        )
    ]


def load_hld_config_keys(module_dir: Path | None) -> list[str]:
    if module_dir is None:
        return []
    path = Path(module_dir) / "2-arch" / "hld_config.md"
    if not path.is_file():
        return []
    keys: list[str] = []
    for row in parse_table(path.read_text(encoding="utf-8", errors="replace")):
        for col in ("JSON 字段名", "JSON key", "JSON 字段"):
            raw = (row.get(col) or "").strip().strip("`")
            if _JSON_KEY_RE.match(raw) and raw not in keys:
                keys.append(raw)
    return keys


def json_key_to_get(key: str) -> str:
    return "Get" + "".join(part[:1].upper() + part[1:] for part in key.split("_") if part)


def fantype_json_key_read_gaps(
    server_dir: Path,
    module_dir: Path | None = None,
) -> list[dict[str, object]]:
    keys = load_hld_config_keys(module_dir)
    if not keys:
        return []
    path = Path(server_dir) / "dd_fantype.md"
    if _empty(path):
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    sections = split_h2(text)
    listing = sections.get("list", "")
    blueprint = sections.get("blueprint", "")
    blob = listing + "\n" + blueprint
    slots = slot_bodies(blueprint)
    symbols: list[str] = []
    lines: list[str] = []
    for key in keys:
        needle = "`%s`" % key
        if needle not in blob:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if needle in line:
                ev = "L%d: %s" % (i, line.strip())
                if ev not in lines:
                    lines.append(ev)
        slot_hits = [name for name, body in slots.items() if needle in body]
        for name in slot_hits:
            if name not in symbols:
                symbols.append(name)
        if slot_hits:
            continue
        for row in parse_table(listing):
            row_blob = " ".join(str(val or "") for val in row.values())
            if needle not in row_blob:
                continue
            for ident in extract_idents(row.get("符号") or ""):
                if ident not in symbols:
                    symbols.append(ident)
    if not lines:
        return []
    return [
        _file_gap(
            path,
            "谓词格子写了创房 JSON key 字面，删掉改读 params 已填字段",
            symbols,
            "禁止写 JSON key；开关由 MakeFanFuncParams 填基类字段。禁止补 GetXxx 交差。",
            lines=lines,
        )
    ]


def skip_without_suit_count_gaps(server_dir: Path) -> list[dict[str, object]]:
    return []


def neighbor_data_bag_gaps(server_dir: Path) -> list[dict[str, object]]:
    data_path = Path(server_dir) / "dd_data.md"
    if _empty(data_path):
        return []
    if data_has_get_slots(data_path.read_text(encoding="utf-8", errors="replace")):
        return []
    hits: list[str] = []
    root = Path(server_dir)
    if not root.is_dir():
        return []
    for path in sorted(root.glob("dd_*.md")):
        if path.name == "dd_data.md":
            continue
        blob = _section12(path.read_text(encoding="utf-8", errors="replace"))
        if _DATA_POINT_RE.search(blob):
            hits.append(path.name)
    if not hits:
        return []
    return [
        _file_gap(
            data_path,
            "邻篇写了落 Data / 袋，本篇 §2 没有 Get 格",
            hits,
            "邻篇点名的过程值先在 Data §2 占 GetXxx，禁止口头袋名。",
        )
    ]


def fantype_merged_heading_gaps(server_dir: Path) -> list[dict[str, object]]:
    path = Path(server_dir) / "dd_fantype.md"
    if _empty(path):
        return []
    blueprint = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("blueprint", "")
    merged: list[str] = []
    for part in re.split(r"(?m)^###\s+", blueprint)[1:]:
        title = part.split("\n", 1)[0]
        stems: list[str] = []
        for ident in _heading_fan_re().findall(title):
            if ident.startswith("IsFanType"):
                stem = ident[len("IsFanType") :]
            else:
                stem = _fan_stem(ident)
            if stem and stem not in stems:
                stems.append(stem)
        if len(stems) >= 2:
            merged.append(" / ".join("IsFanType%s" % stem for stem in stems))
    if not merged:
        return []
    return [
        _file_gap(
            path,
            "一个 ### 标题并进多只冻结番",
            merged,
            "每只冻结番一组 ###，禁止并标题。",
        )
    ]


def init_createstep_class_gaps(server_dir: Path) -> list[dict[str, object]]:
    path = Path(server_dir) / "dd_init.md"
    if _empty(path):
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    listing = split_h2(text).get("list", "")
    created = _CREATE_STEP_RE.findall(text)
    hits: list[str] = []
    for row in parse_table(listing):
        if not is_adj(row.get("策略") or ""):
            continue
        series = (row.get("系列类") or "").strip().strip("`")
        stepkey = (row.get("StepKey") or "").strip().strip("`")
        if not series or series in SKIP_SYMBOLS:
            continue
        if series in created:
            continue
        if stepkey in created and stepkey != series:
            hits.append("CreateStep<%s> 应为 <%s>" % (stepkey, series))
    if not hits:
        return []
    return [
        _file_gap(
            path,
            "CreateStep 跳层，不是该行系列类",
            hits,
            "调整 / 新增行 CreateStep<T> 的 T 必须等于清单系列类。",
        )
    ]


def step_new_series_play_layer_gaps(server_dir: Path) -> list[dict[str, object]]:
    root = Path(server_dir)
    if not root.is_dir():
        return []
    gaps: list[dict[str, object]] = []
    for path in sorted(root.glob("dd_step_*.md")):
        if _is_step_alias_output(path.name) or _empty(path):
            continue
        listing = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("list", "")
        hits: list[str] = []
        for row in parse_table(listing):
            if "新增" not in (row.get("策略") or ""):
                continue
            if not layer_is_play(row.get("落点") or ""):
                continue
            series = (row.get("系列类") or "").strip().strip("`")
            play = (row.get("玩法类") or "").strip().strip("`")
            if not series.startswith("CommonGame"):
                continue
            if play not in SKIP_SYMBOLS and play not in {"", "—", "-", "无"}:
                continue
            hits.append((row.get("符号") or row.get("StepKey") or series).strip("`"))
        if hits:
            gaps.append(
                _file_gap(
                    path,
                    "新增独立步落点写成玩法，系列类却是 CommonGame*、玩法类空",
                    hits,
                    "首款新建进系列，落点 ②；玩法类「—」时禁止标 ③。",
                )
            )
    return gaps


def _contains_span(slot_text: str, key: str) -> str:
    pattern = re.compile(r'contains\s*\(\s*["\']' + re.escape(key) + r'["\']\s*\)')
    matched = pattern.search(slot_text)
    if not matched:
        return ""
    rest = slot_text[matched.end() :]
    nxt = re.search(r'contains\s*\(\s*["\']', rest)
    end = matched.end() + nxt.start() if nxt else len(slot_text)
    return slot_text[matched.start() : end]


def _config_key_idents(setxxx: str) -> list[str]:
    fans = _kgftid_ident_re().findall(setxxx)
    if fans:
        return ["SetFanMult"] + list(dict.fromkeys(fans))
    setters = [name for name in _SET_IDENT_RE.findall(setxxx) if name != "SetFanMult"]
    return list(dict.fromkeys(setters))


def loadbox_ident_gaps(server_dir: Path) -> list[dict[str, object]]:
    config_path = Path(server_dir) / "dd_config.md"
    logic_path = Path(server_dir) / "dd_logic.md"
    if _empty(config_path) or _empty(logic_path):
        return []
    config_text = config_path.read_text(encoding="utf-8", errors="replace")
    keys = set(frozen_written_json_keys(config_text))
    slot_text = load_slot_text(logic_path.read_text(encoding="utf-8", errors="replace"))
    missing: list[str] = []
    for row in parse_table(split_h2(config_text).get("list", "")):
        raw = (row.get("JSON key") or "").strip()
        if not raw or "不另开" in raw:
            continue
        token = raw.split()[0].strip("`")
        if token not in keys:
            continue
        need = _config_key_idents(row.get("SetXxx") or "")
        if not need:
            continue
        span = _contains_span(slot_text, token)
        absent = [ident for ident in need if ident not in span]
        if absent:
            missing.append("%s 缺 %s" % (token, " / ".join(absent)))
    if not missing:
        return []
    return [
        _file_gap(
            logic_path,
            "LoadBox contains 段缺 config 同格 SetXxx / 番型 ident",
            missing,
            "同一 key 的 contains 段必须带齐 config SetXxx 列里的 setter / 枚举。",
        )
    ]


def config_fan_decl_gaps(server_dir: Path, module_dir: Path | None) -> list[dict[str, object]]:
    """每个冻结番都必须在 dd_config 的番倍表出现（不限调用语法）。"""
    path = Path(server_dir) / "dd_config.md"
    if _empty(path):
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    missing = [ident for ident in frozen_fan_idents(load_hld_fan(module_dir)) if ident not in text]
    if not missing:
        return []
    return [
        _file_gap(
            path,
            "冻结番在 dd_config 没有倍率声明",
            missing,
            "每个冻结番在 dd_config 的番倍表里出现 SetFanMult(完整枚举名, 倍率)。",
        )
    ]


def _h3_sections(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    heads = list(re.finditer(r"^###\s+(.+)$", text, re.MULTILINE))
    for idx, m in enumerate(heads):
        end = heads[idx + 1].start() if idx + 1 < len(heads) else len(text)
        out.append((m.group(1).strip(), text[m.end() : end]))
    return out


def recommend_purity_gaps(server_dir: Path) -> list[dict[str, object]]:
    path = Path(server_dir) / "dd_algorithm.md"
    if _empty(path):
        return []
    blueprint = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("blueprint", "")
    bad: list[str] = []
    for head, body in _h3_sections(blueprint):
        if "Recommend" not in head:
            continue
        for line in body.splitlines():
            if any(word in line for word in ("禁止", "不得", "不读", "不写", "禁读", "调用方", "交给")):
                continue
            for ident in re.findall(r"\b(?:Set|Get)[A-Z]\w*", line):
                token = "%s 用到 %s" % (head, ident)
                if token not in bad:
                    bad.append(token)
    if not bad:
        return []
    return [
        _file_gap(
            path,
            "Recommend 只产推荐，不得写 Data / 读 Data、Config",
            bad,
            "推荐值用返回值或出参交给 Step；Step 再 SetXxxRec 并 Send*Rec。",
        )
    ]


def _balanced_args(text: str, start: int) -> str:
    depth = 0
    for i in range(start, len(text)):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i]
    return ""


def _split_top_args(args: str) -> list[str]:
    out: list[str] = []
    depth = 0
    cur: list[str] = []
    for ch in args:
        if ch in "(<[":
            depth += 1
        elif ch in ")>]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if cur:
        out.append("".join(cur))
    return [x.strip() for x in out if x.strip()]


def _declared_names(body: str) -> set[str]:
    declared: set[str] = set()
    sig = re.search(r"SendSceneOnRelink\w*\s*\(([^)]*)\)", body)
    if sig:
        for part in _split_top_args(sig.group(1)):
            words = re.findall(r"[A-Za-z_]\w*", part)
            if words:
                declared.add(words[-1])
    for m in re.finditer(
        r"(?:TMahs|TCombs|std::vector<[^>\n]+>|const\s+[A-Za-z_]\w*\s*&|"
        r"int16_t|int32_t|int64_t|uint16_t|uint32_t|bool|auto)\s+([A-Za-z_]\w*)\s*[;={]",
        body,
    ):
        declared.add(m.group(1))
    return declared


def relink_arg_gaps(server_dir: Path) -> list[dict[str, object]]:
    path = Path(server_dir) / "dd_context.md"
    if _empty(path):
        return []
    sections = split_h2(path.read_text(encoding="utf-8", errors="replace"))
    blueprint = sections.get("blueprint", "") or sections.get("list", "")
    missing: list[str] = []
    for head, body in _h3_sections(blueprint):
        if "SendSceneOnRelink" not in head:
            continue
        declared = _declared_names(body)
        for call in re.finditer(r"FillMsg\w*\s*\(", body):
            args = _balanced_args(body, call.end() - 1)
            for arg in _split_top_args(args):
                token = arg.strip().lstrip("&*").strip()
                if not re.fullmatch(r"[a-z_]\w*", token):
                    continue
                if token in declared or token in {"msg", "seat", "this"}:
                    continue
                if token.startswith(("k", "MV_", "INVALID")):
                    continue
                label = "%s 缺 %s" % (head, token)
                if label not in missing:
                    missing.append(label)
    if not missing:
        return []
    return [
        _file_gap(
            path,
            "Relink 组包实参没有来源（未在形参 / 局部变量声明）",
            missing,
            "组包实参只来自形参、已立项 Data 口或本篇显式局部量；候选重算写明由调用方传入。",
        )
    ]


def _hld_config_key_set(module_dir: Path | None) -> set[str]:
    if module_dir is None:
        return set()
    path = Path(module_dir) / "2-arch" / "hld_config.md"
    if not path.is_file():
        return set()
    keys: set[str] = set()
    for row in parse_table(path.read_text(encoding="utf-8", errors="replace")):
        if _cell_text(row.get("处置") or "") == "排除":
            continue
        cell = _cell_text(row.get("JSON 字段名") or "")
        if re.fullmatch(r"[a-z][a-z0-9_]*", cell):
            keys.add(cell)
    return keys


def config_key_roster_gaps(server_dir: Path, module_dir: Path | None) -> list[dict[str, object]]:
    """dd_config 的 JSON key 必须都在 hld_config 冻结名单里。"""
    roster = _hld_config_key_set(module_dir)
    path = Path(server_dir) / "dd_config.md"
    if not roster or _empty(path):
        return []
    listing = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("list", "")
    extra: list[str] = []
    for row in parse_table(listing):
        raw = _cell_text(row.get("JSON key") or "")
        token = raw.split()[0] if raw else ""
        if not re.fullmatch(r"[a-z][a-z0-9_]*", token):
            continue
        if token not in roster and token not in extra:
            extra.append(token)
    if not extra:
        return []
    return [
        _file_gap(
            path,
            "dd_config 用了 hld_config 未冻结的 JSON key",
            extra,
            "删掉自造 key，或回 2-arch 冻进配置表与配置袋。",
        )
    ]


def logic_step_owner_gaps(server_dir: Path, module_dir: Path | None) -> list[dict[str, object]]:
    """hld_flow 已挂到 Step 链的编号，不得在 dd_logic 再写编号步骤。"""
    if module_dir is None:
        return []
    flow = Path(module_dir) / "2-arch" / "hld_flow.md"
    logic = Path(server_dir) / "dd_logic.md"
    if not flow.is_file() or _empty(logic):
        return []
    step_atoms: set[str] = set()
    for row in parse_table(flow.read_text(encoding="utf-8", errors="replace")):
        step = (row.get("Step") or "").strip().strip("`")
        if not step or step in ("—", "-"):
            continue
        step_atoms.update(SPEC_ID_RE.findall(_cell_text(row.get("原子项 ID") or "")))
    if not step_atoms:
        return []
    listing = split_h2(logic.read_text(encoding="utf-8", errors="replace")).get("list", "")
    bad: list[str] = []
    for row in parse_table(listing):
        if not is_adj(row.get("策略", "")):
            continue
        if "OnGameStart" not in (row.get("符号") or ""):
            continue
        for rid in SPEC_ID_RE.findall(_cell_text(row.get("原子项 ID") or "")):
            if rid in step_atoms and rid not in bad:
                bad.append(rid)
    if not bad:
        return []
    return [
        _file_gap(
            logic,
            "焊环已归 Step 的编号又在 dd_logic 写步骤",
            bad,
            "轮庄 / 阶段动作归对应 Step；Logic 只留整场出口与 JSON 消费。",
        )
    ]


def load_hld_fan(module_dir: Path | None) -> str:
    if module_dir is None:
        return ""
    path = Path(module_dir) / "2-arch" / "hld_fan.md"
    if path.is_file():
        return path.read_text(encoding="utf-8", errors="replace")
    return ""


def frozen_fan_idents(hld_fan_text: str) -> list[str]:
    body = (hld_fan_text or "").split("## 2.", 1)[0]
    idents: list[str] = []
    for row in parse_table(body):
        cell = _cell_text(row.get("枚举字段") or "")
        for ident in _kgftid_ident_re().findall(cell):
            if ident not in idents:
                idents.append(ident)
    return idents


def parse_frozen_fan_rows(hld_fan_text: str) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    seen: set[str] = set()
    for row in parse_table(hld_fan_text or ""):
        name = _cell_text(row.get("番型名称") or row.get("番型") or row.get("名称") or "")
        if not name or name in seen:
            continue
        seen.add(name)
        ids = list(dict.fromkeys(SPEC_ID_RE.findall(_cell_text(row.get("编号") or ""))))
        rows.append({"name": name, "ids": ids})
    return rows


def fan_ident_cover_gaps(server_dir: Path, module_dir: Path | None) -> list[dict[str, object]]:
    idents = frozen_fan_idents(load_hld_fan(module_dir))
    if not idents:
        return []
    gaps: list[dict[str, object]] = []
    init_path = Path(server_dir) / "dd_init.md"
    fantype_path = Path(server_dir) / "dd_fantype.md"
    if not _empty(init_path):
        blob = _section12(init_path.read_text(encoding="utf-8", errors="replace"))
        missing = [ident for ident in idents if ident not in blob]
        if missing:
            kind, typ, skill = file_meta(init_path)
            gaps.append(
                {
                    "file": init_path.name,
                    "kind": kind,
                    "type": typ,
                    "skill": skill,
                    "reason": "冻结番 ident 未在 Init 挂番出现",
                    "symbols": missing,
                    "hint": "Init 对每个冻结枚举写 AddFanType(完整枚举名)。",
                    "lines": missing,
                    "redisp": True,
                }
            )
    if not _empty(fantype_path):
        blob = _section12(fantype_path.read_text(encoding="utf-8", errors="replace"))
        missing = [
            ident
            for ident in idents
            if not any(alias in blob for alias in fantype_aliases(ident))
        ]
        if missing:
            kind, typ, skill = file_meta(fantype_path)
            gaps.append(
                {
                    "file": fantype_path.name,
                    "kind": kind,
                    "type": typ,
                    "skill": skill,
                    "reason": "冻结番 ident 未在 FanType 枚举列或谓词标题出现",
                    "symbols": missing,
                    "hint": "Fantype 每行写完整枚举或对应 IsFanType 谓词。",
                    "lines": missing,
                    "redisp": True,
                }
            )
    return gaps


def parse_relink_rows(listing: str) -> list[dict[str, str]]:
    """dd_context 专有：`### Relink` 子表表头是「编号|一句话|符号|XYID」，没有「策略」列，
    is_adj() 永远拿不到该列，这些新增出口就会被 adj_rows 完全漏检。
    这里单独把子表摘出来，按行取「符号」列强制校验（Relink 条目业务上全部是③新增）。"""
    marker = re.search(r"(?m)^###\s+Relink\s*$", listing)
    if not marker:
        return []
    return parse_table(listing[marker.end():])


def is_adj(strategy: str) -> bool:
    return any(token in strategy for token in ("调整", "新增", "②", "③"))


def _stepkey_cell(row: dict[str, str]) -> str:
    return (row.get("StepKey") or "").strip().strip("`")


def init_row_needs_slot(row: dict[str, str]) -> bool:
    if not is_adj(row.get("策略", "")):
        return False
    # ① 不写蓝图：落点已是框架层，即使策略误标调整也不要 ###
    if "①" in (row.get("落点") or ""):
        return False
    key = _stepkey_cell(row)
    if key in _FRAMEWORK_JU_STEPS and not REQ_ID_RE.search(row.get(BASIS_COL) or ""):
        return False
    return True


def action_is_new(strategy: str) -> bool:
    if "新增" in strategy:
        return True
    if "调整" in strategy or "复用" in strategy:
        return False
    return "③" in strategy


def layer_is_play(cell: str) -> bool:
    return "③" in cell or "玩法" in cell


def layer_is_series(cell: str) -> bool:
    return "②" in cell or "系列" in cell




def blueprint_is_none(text: str) -> bool:
    body = re.sub(r"(?m)^#{2,3}.*$", "", text)
    body = re.sub(r"Load JSON.*|禁止.*|（.*）", "", body)
    compact = "".join(body.split())
    return compact in {"", "无"}


def file_meta(path: Path) -> tuple[str, str, str]:
    name = path.name
    if name.startswith("dd_step_") and name.endswith(".md"):
        step = name[len("dd_step_") : -3]
        return "step", step, SKILL_BY_KIND["step"]
    kind = name[3:-3] if name.startswith("dd_") and name.endswith(".md") else name
    return kind, kind, SKILL_BY_KIND.get(kind, "")


# 写口自己就是格子名：`AddSettleItem` 的格子是 `### AddSettleItem`，
# 不能拼成 `GetAddSettleItem` 这种仓库里不存在的名字（读口另由 §2 的 GetSettle* 管）。
DATA_WRITE_PREFIX_RE = re.compile(r"^(?:Add|Set|Del|Reset|Create)[A-Z]")
DATA_ADD_DEL_RE = re.compile(r"^(?:Add|Del|Reset|Create)[A-Z]")
_DATA_CFG_BLOCK_RE = re.compile(r"创房|配置")
_JSON_KEY_SET_RE = re.compile(r"\b[a-z][a-z0-9_]+\s*(?:→|->)\s*Set[A-Z]")
_SNAKE_JSON_RE = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
DATA_CFG_SWITCH_REASON = "§1 创房/配置块或 JSON key→SetXxx 不立项，删行"


def to_getter(field: str) -> str:
    name = field.strip("`")
    if name.startswith("Get"):
        return name
    return "Get" + "".join(part[:1].upper() + part[1:] for part in name.split("_") if part)


def to_setter(getter: str) -> str:
    if getter.startswith("Get"):
        return "Set" + getter[3:]
    if getter.startswith("Is"):
        return "Set" + getter[2:]
    return ""


def play_layer_getters(data_listing: str) -> list[str]:
    """dd_data §1 落点含「玩法」的字段 → GetXxx。"""
    found: list[str] = []
    for row in parse_table(data_listing):
        if not layer_is_play(row.get("落点") or ""):
            continue
        getter = data_query_name(row.get("字段") or "")
        if getter and getter not in found:
            found.append(getter)
    return found


def step_is_series_only(listing: str) -> bool:
    rows = [row for row in parse_table(listing) if is_adj(row.get("策略", ""))]
    if not rows:
        return False
    has_series = any(layer_is_series(row.get("落点") or "") for row in rows)
    play_class = {
        (row.get("玩法类") or "").strip().strip("`")
        for row in rows
    }
    play_class -= SKIP_SYMBOLS
    play_class -= {"", "—", "-", "无"}
    return has_series and not play_class


def series_calls_play_layer(listing: str, blueprint: str, play_getters: list[str]) -> list[str]:
    if not play_getters or not step_is_series_only(listing):
        return []
    body = listing + "\n" + blueprint
    hits: list[str] = []
    for getter in play_getters:
        names = [getter]
        setter = to_setter(getter)
        if setter:
            names.append(setter)
        for name in names:
            if re.search(r"\b%s\b" % re.escape(name), body) and name not in hits:
                hits.append(name)
    return hits


def data_row_is_config_switch(row: dict[str, str]) -> bool:
    if _DATA_CFG_BLOCK_RE.search(row.get("块", "") or ""):
        return True
    return bool(_JSON_KEY_SET_RE.search(row.get("字段", "") or ""))


def data_config_switch_label(row: dict[str, str]) -> str:
    field = row.get("字段", "") or ""
    cleaned = re.sub(r"（[^）]*）|\([^)]*\)", " ", field)
    snakes = _SNAKE_JSON_RE.findall(cleaned)
    if snakes:
        return snakes[0]
    idents = extract_idents(field)
    if idents:
        return idents[0]
    return (row.get("编号", "") or "").strip() or "?"


def data_config_switch_hits(rows: list[dict[str, str]]) -> list[str]:
    found: list[str] = []
    for row in rows:
        if not data_row_is_config_switch(row):
            continue
        label = data_config_switch_label(row)
        if label and label not in found:
            found.append(label)
    return found


def data_query_name(field_cell: str) -> str | None:
    idents = extract_idents(field_cell)
    for ident in idents:
        if DATA_ADD_DEL_RE.match(ident):
            return ident
    for ident in idents:
        if ident.startswith("Get") and ident not in DATA_SKIP:
            return ident
    matched = MACRO_NAME_RE.search(field_cell)
    if matched:
        return to_getter(matched.group(1))
    useful = [
        ident
        for ident in idents
        if ident not in DATA_SKIP and ident not in DATA_TYPES
    ]
    if not useful:
        return None
    if DATA_WRITE_PREFIX_RE.match(useful[0]):
        return useful[0]
    return to_getter(useful[0])






def context_send_channel_gaps(slots: dict[str, str]) -> list[str]:
    hits: list[str] = []
    for ident, body in slots.items():
        if not ident.startswith("Send"):
            continue
        if ident.startswith("SendSceneOnRelink"):
            continue
        for line in body.splitlines():
            if "禁止" in line:
                continue
            stripped = re.sub(r"SendSceneOnRelink\w*", "", line)
            if "SendScene" in stripped:
                hits.append(ident)
                break
    return hits


def row_need(kind: str, idents: list[str]) -> list[str]:
    if kind == "algorithm":
        methods = [ident for ident in idents if METHOD_NAME_RE.match(ident)]
        if methods:
            return methods
    return idents


def row_ok(idents: list[str], slots: dict[str, str]) -> bool:
    return any(ident in slots and STEP_RE.search(slots[ident]) for ident in idents)


def fantype_aliases(ident: str) -> list[str]:
    names = [ident]
    if any(str(ident).startswith(prefix) for prefix in _fan_prefixes()):
        names.append("IsFanType" + _fan_stem(ident))
    elif ident.startswith("IsFanType") and ident != "IsFanType":
        stem = ident[len("IsFanType") :]
        names.extend(prefix + stem for prefix in _fan_prefixes())
    return names


def adj_symbols(rows: list[dict[str, str]]) -> list[str]:
    key = "符号" if any("符号" in row for row in rows) else (
        "StepKey" if any("StepKey" in row for row in rows) else (
            "字段" if any("字段" in row for row in rows) else ""
        )
    )
    if not key:
        return []
    found: list[str] = []
    for row in rows:
        if not is_adj(row.get("策略", "")):
            continue
        idents = extract_idents(row.get(key, ""))
        label = " / ".join(idents) if idents else row.get(key, "").strip()
        if label and label not in found and label not in SKIP_SYMBOLS:
            found.append(label)
    return found


_EX_STATE_BASIS_RE = re.compile(r"kGameExState[A-Z][A-Za-z0-9]*")


def init_basis_gaps(
    rows: list[dict[str, str]],
    self_keys: set[str] | None = None,
) -> list[tuple[str, list[str]]]:
    """init 清单表逐行自证：复用 / 调整都要点名本行方法或自建阶段宏。"""
    self_keys = self_keys or set()
    list_rows = [row for row in rows if "StepKey" in row]
    if not list_rows:
        return []
    if BASIS_COL not in list_rows[0]:
        return [("§1 清单表缺「%s」列：复用行要点名父类哪个方法已满足，调整 / 新增行写本行方法或自建阶段宏" % BASIS_COL, [])]
    blank: list[str] = []
    weak_reuse: list[str] = []
    weak_adj: list[str] = []
    for row in list_rows:
        stepkey = _stepkey_cell(row)
        if stepkey in SKIP_SYMBOLS:
            continue
        label = stepkey or row.get("编号", "").strip() or "?"
        basis = row.get(BASIS_COL, "").strip()
        if basis.strip("`") in SKIP_SYMBOLS or basis in SKIP_SYMBOLS:
            blank.append(label)
        elif is_adj(row.get("策略", "")):
            # 对账单宏按本行 StepKey 认 kGameExStateXxx，不要求 hld 切段命中、不要求去反引号
            stage_macro = "kGameExState" + _self_stage_stem(stepkey)
            if stage_macro and stage_macro in basis.replace("`", ""):
                continue
            if stepkey in self_keys and _EX_STATE_BASIS_RE.search(basis):
                continue
            if PARENT_SYMBOL_RE.search(basis) or REQ_ID_RE.search(basis):
                continue
            weak_adj.append(label)
        elif not PARENT_SYMBOL_RE.search(basis):
            weak_reuse.append(label)
    out: list[tuple[str, list[str]]] = []
    if blank:
        out.append(("§1「%s」列空着，禁止不写理由就定策略" % BASIS_COL, blank))
    if weak_reuse:
        out.append(
            (
                "复用行「%s」没点名父类方法（写成 `XxxStep::Method`）；写不出父类哪儿已满足就不是复用" % BASIS_COL,
                weak_reuse,
            )
        )
    if weak_adj:
        out.append(
            (
                "调整 / 新增行「%s」没点名本行方法或自建阶段宏" % BASIS_COL,
                weak_adj,
            )
        )
    return out


def check_file(path: Path, proto_text: str = "") -> list[dict[str, object]]:
    text = path.read_text(encoding="utf-8")
    kind, dispatch, skill = file_meta(path)
    sections = split_h2(text)
    listing = sections.get("list", "")
    blueprint = sections.get("blueprint", "")
    rows = parse_table(listing)
    relink_rows = parse_relink_rows(listing) if kind == "context" else []
    if kind == "init":
        adj_rows = [row for row in rows if init_row_needs_slot(row)]
    else:
        adj_rows = [row for row in rows if is_adj(row.get("策略", ""))]
    symbols = adj_symbols(rows)
    hint = HINT_BY_KIND.get(kind, "每个调整 / 新增符号一组编号步骤。")
    gaps: list[dict[str, object]] = []

    def add(reason: str, extra_symbols: list[str] | None = None, lines: list[str] | None = None) -> None:
        gaps.append(
            {
                "file": path.name,
                "kind": kind,
                "type": dispatch,
                "skill": skill,
                "reason": reason,
                "symbols": extra_symbols if extra_symbols is not None else symbols,
                "hint": hint,
                "lines": lines or [],
            }
        )

    for i, line in _scannable_lines(text):
        if _is_table_header_line(line):
            continue
        scanned = _strip_ban_citations(line)
        for label, pattern in FORBIDDEN:
            if pattern.search(scanned):
                add("L%d 出现禁止句「%s」" % (i, label), [], ["L%d: %s" % (i, line.strip())])
        if kind == "step":
            for label, pattern in STEP_PUSH_AWAY:
                if pattern.search(scanned):
                    add("L%d 出现禁止句「%s」" % (i, label), [], ["L%d: %s" % (i, line.strip())])
        if _PLACEHOLDER_RE.search(scanned):
            add("L%d 出现占位函数名" % i, [], ["L%d: %s" % (i, line.strip())])
    if kind == "context" and proto_text:
        used = set(_MSG_NAME_RE.findall(listing + blueprint))
        known = set(_MSG_NAME_RE.findall(proto_text))
        missing = [name for name in sorted(used) if name not in known]
        if missing:
            add("Relink/袋消息名在本轮概要协议表搜不到", missing)

    if kind == "define":
        seen: set[str] = set()
        dups: list[str] = []
        for rid in listing_row_ids(listing):
            if rid in seen:
                if rid not in dups:
                    dups.append(rid)
            else:
                seen.add(rid)
        if dups:
            add(DEFINE_DUP_REASON, dups)
        return gaps

    if kind == "config":
        bad: list[str] = []
        for row in adj_rows:
            num = row.get("编号", "").strip() or "?"
            missing_cols: list[str] = []
            if not row.get("JSON key", "").strip():
                missing_cols.append("JSON key")
            if not row.get("SetXxx", "").strip():
                missing_cols.append("SetXxx")
            if "缺省" in row and not row.get("缺省", "").strip():
                missing_cols.append("缺省")
            if "档位含义" in row and not row.get("档位含义", "").strip():
                missing_cols.append("档位含义")
            if missing_cols:
                bad.append("%s 缺 %s" % (num, " / ".join(missing_cols)))
        if bad:
            add("§1 表未自洽：" + "；".join(bad), [item.split()[0] for item in bad])
        return gaps

    if kind == "init":
        self_keys = set(required_self_stepkeys(resolve_module_dir(path.parent)))
        for reason, labels in init_basis_gaps(rows, self_keys):
            add(reason, labels)

    if kind == "data":
        cfg_hits = data_config_switch_hits(rows)
        if cfg_hits:
            add(DATA_CFG_SWITCH_REASON, cfg_hits)

    if kind == "step":
        expected_key = step_roster_keys(resolve_module_dir(path.parent)).get(dispatch)
        wrong_keys = step_listing_mismatches(rows, expected_key)
        if wrong_keys:
            add("§1 符号列与本条 StepKey 不一致", wrong_keys)
        for column in ("系列类", "玩法类"):
            candidates = {(row.get(column) or "").strip().strip("`") for row in rows}
            candidates -= SKIP_SYMBOLS | {"", expected_key or ""}
            if len(candidates) > 1:
                add("§1 同一 Step 存在多个%s候选，须明确归属" % column, sorted(candidates))
        blank_y: list[str] = []
        bad_y: list[str] = []
        real_y = False
        for row in rows:
            if "差量 Y" not in row:
                continue
            rid = _spec_row_id(row) or "?"
            y = row.get("差量 Y", "").strip()
            if not y:
                blank_y.append(rid)
                continue
            if "删" in row.get("策略", "") and y not in {"—", "-"}:
                bad_y.append(rid)
            elif y not in {"—", "-", "无 Y", "无Y"}:
                real_y = True
        if blank_y:
            add("§1「差量 Y」列留空（须填 Y / 无 Y / —）：" + "；".join(blank_y), blank_y)
        if bad_y:
            add("§1 策略「删」但「差量 Y」不是 `—`：" + "；".join(bad_y), bad_y)
        if real_y and "###" not in blueprint:
            add("§1 写了差量 Y，但 §2 蓝图无 `###` 格子写出", [])

    if not adj_rows and not relink_rows:
        return gaps

    slots = slot_bodies(blueprint)


    if kind == "context" and relink_rows:
        relink_missing: list[str] = []
        relink_empty: list[str] = []
        for row in relink_rows:
            idents = extract_idents(row.get("符号", ""))
            if not idents:
                continue
            if row_ok(idents, slots):
                continue
            if any(ident in slots for ident in idents):
                relink_empty.append(" / ".join(idents))
            else:
                relink_missing.append(" / ".join(idents))
        if relink_missing:
            add(
                "Relink 子表这些符号还没有 `### `{符号}`` 格子",
                list(dict.fromkeys(relink_missing)),
            )
        if relink_empty:
            add(
                "Relink 子表有格子但格子里没有编号步骤",
                list(dict.fromkeys(relink_empty)),
            )

    if not adj_rows:
        return gaps

    if kind == "data":
        data_adj = [row for row in adj_rows if not data_row_is_config_switch(row)]
        if not data_adj:
            return gaps
        pairs: list[str] = []
        missing: list[str] = []
        for row in data_adj:
            field_cell = row.get("字段", "")
            getter = data_query_name(field_cell)
            if not getter:
                continue
            pairs.append("字段 → 查询 `%s`" % getter)
            if getter not in slots or not STEP_RE.search(slots[getter]):
                missing.append("字段 → 查询 `%s`" % getter)
        if missing or blueprint_is_none(blueprint):
            add("§2 要把字段写成具名查询格子", missing or pairs)
        return gaps

    if kind == "step":
        weld_hits: list[str] = []
        for row in adj_rows:
            for ident in extract_idents(row.get("符号", "") or row.get("StepKey", "")):
                if ident in WELD_VERBS and ident not in weld_hits:
                    weld_hits.append(ident)
        for name in slots:
            if name in WELD_VERBS and name not in weld_hits:
                weld_hits.append(name)
        if weld_hits:
            add("step 符号/`###` 标题出现焊装动词，焊环只写 dd_init", weld_hits)

    symbol_key = "符号" if any("符号" in row for row in rows) else "StepKey"
    missing: list[str] = []
    empty_slot: list[str] = []
    for row in adj_rows:
        idents = extract_idents(row.get(symbol_key, ""))
        if kind == "init":
            named = [ident for ident in idents if ident not in WELD_VERBS]
            if named:
                idents = named
        elif kind == "step":
            idents = [ident for ident in idents if ident not in WELD_VERBS]
        idents = row_need(kind, idents)
        if kind == "fantype":
            expanded: list[str] = []
            for ident in idents:
                for alias in fantype_aliases(ident):
                    if alias not in expanded:
                        expanded.append(alias)
            idents = expanded
        if not idents:
            continue
        if row_ok(idents, slots):
            continue
        if any(ident in slots for ident in idents):
            empty_slot.append(" / ".join(idents))
            continue
        missing.append(" / ".join(idents))
    if missing:
        add("这些调整 / 新增还没有 `### `{符号}`` 格子", list(dict.fromkeys(missing)))
    if empty_slot:
        add("有格子但格子里没有编号步骤", list(dict.fromkeys(empty_slot)))
    if not missing and not empty_slot and (blueprint_is_none(blueprint) or not slots):
        add("§2 还没有 `### `{符号}`` 格子", symbols)
    if kind == "step":
        data_path = path.parent / "dd_data.md"
        if data_path.is_file() and data_path.stat().st_size > 0:
            data_listing = split_h2(data_path.read_text(encoding="utf-8")).get("list", "")
            play_gets = play_layer_getters(data_listing)
            layer_hits = series_calls_play_layer(listing, blueprint, play_gets)
            if layer_hits:
                add(
                    "系列 Step 调了 Data 落点=玩法 的口；只进玩法 Step / 玩法 Data，系列删调用或把字段改落到系列",
                    layer_hits,
                )
    return gaps


def blocking_gaps(gaps: list[dict[str, object]]) -> list[dict[str, object]]:
    """可补跑的缺口。unrouted / redisp=False 只记账，不挡交卷。"""
    return [gap for gap in gaps if gap.get("redisp", True)]


def _merge_gap_symbols(gaps: list[dict[str, object]]) -> list[dict[str, object]]:
    """同一 file + reason 合成一条，避免同 reason 各占一个条目拖进 REDISPATCH。"""
    merged: list[dict[str, object]] = []
    index: dict[tuple[str, str, str], dict[str, object]] = {}
    for gap in gaps:
        key = (str(gap.get("file") or ""), str(gap.get("reason") or ""), str(gap.get("type") or ""))
        prev = index.get(key)
        if prev is None:
            item = dict(gap)
            item["symbols"] = [str(s) for s in (gap.get("symbols") or []) if s]
            item["lines"] = list(gap.get("lines") or [])
            index[key] = item
            merged.append(item)
            continue
        for symbol in gap.get("symbols") or []:
            text = str(symbol)
            if text and text not in prev["symbols"]:
                prev["symbols"].append(text)
        for ev in gap.get("lines") or []:
            if ev not in prev["lines"]:
                prev["lines"].append(ev)
        if gap.get("redisp", True):
            prev["redisp"] = True
    return merged


def render_report(gaps: list[dict[str, object]]) -> str:
    lines = ["# 详设交卷缺口", ""]
    if not gaps:
        lines.append("无")
        return "\n".join(lines) + "\n"
    grouped: dict[str, list[dict[str, object]]] = {}
    for gap in _merge_gap_symbols(gaps):
        grouped.setdefault(str(gap["type"]), []).append(gap)
    redisp = []
    for dtype, items in grouped.items():
        skill = str(items[0]["skill"])
        blocking = any(item.get("redisp", True) for item in items)
        if blocking:
            redisp.append("%s:%s" % (skill, dtype))
        lines.append("## %s" % dtype)
        lines.append("- file: `%s`" % items[0]["file"])
        lines.append("- skill: `%s`" % skill)
        lines.append("- type: `%s`" % dtype)
        if not blocking:
            lines.append("- 记账：不进 REDISPATCH")
        for gap in items:
            lines.append("- 缺：%s" % gap["reason"])
            symbols = [str(s) for s in gap["symbols"] if s]
            if symbols:
                lines.append("- %s：" % ("须补符号" if blocking else "未点名编号"))
                for symbol in symbols:
                    lines.append("  - `%s`" % symbol)
            for ev in gap["lines"]:
                lines.append("- 原文：%s" % ev)
        lines.append("")
    lines.append("REDISPATCH: " + ",".join(redisp))
    return "\n".join(lines) + "\n"


_SKILL_YAML = (
    ("1-design-detail-data-skill", "references/yaml/data.yaml"),
    ("2-design-detail-core-skill", "references/yaml/core.yaml"),
    ("3-design-detail-step-skill", "references/yaml/step.yaml"),
    ("4-design-detail-logic-skill", "references/yaml/logic.yaml"),
)
# 环上必挂的框架 Step：fact-steps 阶段序 + how-step-pick 场景表。属框架事实，不随玩法变。
# roster 决定「谁必须被检查」，不决定「谁必须重写」；①/② 由 step 详设比父类后自己写。
_FRAMEWORK_STEP_ROSTER = (
    "StartStep",
    "ZhuangStep",
    "ChipStep",
    "TakeFirstStep",
    "ZhuangSelfTakeStep",
    "NextTakeStep",
    "SelfTakeStep",
    "PlayStep",
    "ActionStep",
    "PungStep",
    "MKongStep",
    "CKongStep",
    "TKongStep",
    "HuStep",
    "HuChooseStep",
    "ResultStep",
)
# 与 3-design-detail-step-skill 选模块同口径：input 相同不另开专条
_STEP_YAML_ALIAS = {
    "mkong": "kong",
    "ckong": "kong",
    "tkong": "kong",
    "nexttake": "take",
    "selftake": "take",
    "zhuangselftake": "take",
}
_STEP_ALIAS_MODULES = frozenset(_STEP_YAML_ALIAS.values())


def _server_skills_dir() -> Path:
    # scripts/ → 6-design-detail-check-skill → server/
    return Path(__file__).resolve().parent.parent.parent


def _is_step_alias_output(name: str) -> bool:
    if not (name.startswith("dd_step_") and name.endswith(".md")):
        return False
    return name[len("dd_step_") : -3] in _STEP_ALIAS_MODULES


def _parse_yaml_outputs(text: str) -> list[tuple[str, str]]:
    current = ""
    out: list[tuple[str, str]] = []
    for line in text.splitlines():
        typed = re.match(r"^  - type:\s*(\S+)\s*$", line)
        if typed:
            current = typed.group(1).strip().strip('"').strip("'")
            continue
        produced = re.match(r"^    output:\s*(\S+)\s*$", line)
        if produced and current:
            out.append((current, produced.group(1).strip()))
    return out


def stepkey_to_type(key: str) -> str:
    key = key.strip().strip("`")
    return key[: -len("Step")].lower() if key.endswith("Step") else key.lower()


def resolve_module_dir(server_dir: Path) -> Path:
    cur = Path(server_dir)
    for _ in range(4):
        cur = cur.parent
        if (cur / "1-spec").is_dir() or (cur / "2-arch").is_dir():
            return cur
    return Path(server_dir).parent.parent


def _framework_steps_from_yaml() -> dict[str, str]:
    """家族 step.yaml 可选 framework_steps（type → StepKey）；缺省回退通用名单。"""
    try:
        root = _server_skills_dir()
        path = resolve_skill_yaml(root / "3-design-detail-step-skill", "step.yaml")
    except Exception:  # noqa: BLE001
        return {}
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}
    raw = data.get("framework_steps") or {}
    if not isinstance(raw, dict):
        return {}
    return {str(k): str(v) for k, v in raw.items() if k and v}


def _unit_yaml(module_dir: Path | None = None) -> dict:
    try:
        root = _server_skills_dir()
        path = resolve_skill_yaml(root / "0-design-detail-unit-skill", "unit.yaml")
    except Exception:  # noqa: BLE001
        return {}
    if not path.is_file():
        return {}
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}
    if module_dir is not None:
        ov = Path(module_dir) / "3-design" / "runtime" / "unit_overrides.yaml"
        if ov.is_file():
            try:
                data = yaml.safe_load(ov.read_text(encoding="utf-8")) or {}
            except Exception:  # noqa: BLE001
                data = {}
            for key in ("default_units", "step_waivers"):
                merged = dict(cfg.get(key) or {})
                merged.update(data.get(key) or {})
                if merged:
                    cfg[key] = merged
    return cfg


def hld_flow_step_tokens(module_dir: Path | None) -> list[str]:
    """hld_flow 焊环表的 Step 列 token（按出现顺序，去重）。"""
    if module_dir is None:
        return []
    module_dir = Path(module_dir)
    arch = module_dir if module_dir.name == "2-arch" else module_dir / "2-arch"
    path = arch / "hld_flow.md"
    if not path.is_file():
        return []
    out: list[str] = []
    header: list[str] | None = None
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        s = line.strip()
        if not s.startswith("|"):
            if header is not None and out:
                break
            continue
        cells = [c.strip().strip("`") for c in s.strip("|").split("|")]
        if "Step" in cells and ("前一步" in cells or "后一步" in cells):
            header = cells
            continue
        if header is None:
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        idx = header.index("Step")
        if len(cells) <= idx:
            continue
        token = re.sub(r"\{.*\}", "", cells[idx]).split()
        if token and token[0] not in out:
            out.append(token[0])
    return out


def _unit_token_keys(mapping: dict) -> set[str]:
    """unit.yaml 的 key（UNIT-S-MIXCARD / mixcard / mix_card）统一成 token 形态。"""
    out: set[str] = set()
    for raw in (mapping or {}).keys():
        token = str(raw).split("-")[-1].lower().replace("_", "")
        out.add(token)
    return out


def roster_stage_coverage(module_dir: Path | None) -> list[tuple[str, str, str]]:
    """hld 每个阶段的覆盖方式：framework / waiver / default / derived（用于透明化，不静默）。"""
    cfg = _unit_yaml(module_dir)
    waivers = cfg.get("step_waivers") or {}
    defaults = cfg.get("default_units") or {}
    default_keys = _unit_token_keys(defaults)
    cond_keys = {stepkey_to_type(k) for k in required_conditional_stepkeys(module_dir)}
    type_keys = _framework_steps_from_yaml()
    out: list[tuple[str, str, str]] = []
    for token in hld_flow_step_tokens(module_dir):
        key = token.lower().replace("_", "")
        if _waived_step(token, waivers):
            item = _waiver_item(token, waivers)
            owner = item.get("owner") if isinstance(item, dict) else ""
            out.append((token, "waiver", str(owner or "")))
        elif key in type_keys:
            out.append((token, "framework", type_keys[key]))
        elif key in default_keys:
            out.append((token, "default", "unit.yaml default_units（框架默认能力）"))
        elif key in cond_keys:
            out.append((token, "conditional", "按条件开窗阶段常驻 roster"))
        else:
            out.append((token, "derived", "按 hld 阶段派生，需要 dd_step_%s.md" % key))
    return out


def _step_identity(name: str) -> str:
    return step_identity(name)


def _named_step_key(token: str, names: dict[str, str]) -> str:
    """framework_steps / 分派表只提供 StepKey。对不上才按 token 派生。"""
    forms = step_forms(token)
    for typ, key in names.items():
        if step_forms(typ) & forms or step_forms(key) & forms:
            return key
    dispatched = _DISPATCH_STEPKEY.get(step_identity(token)) or _DISPATCH_STEPKEY.get(token.lower())
    if dispatched:
        return dispatched
    return "".join(part[:1].upper() + part[1:] for part in re.split(r"[_\-\s]+", token) if part) + "Step"


def step_roster_keys(module_dir: Path | None) -> dict[str, str]:
    """环上名单只收本局焊环点名的步骤，外加流程宏里的自建阶段。

    framework_steps 只提供 StepKey，不是派发清单。焊环没写的框架步骤不进名单。
    返回 type → StepKey。不看 dd_init 策略。
    """
    keys: dict[str, str] = {}
    names = _framework_steps_from_yaml()
    if not names:
        names = {stepkey_to_type(key): key for key in _FRAMEWORK_STEP_ROSTER}
    for key in required_self_stepkeys(module_dir):
        typ = stepkey_to_type(key)
        if typ:
            keys.setdefault(typ, key)
    cfg = _unit_yaml(module_dir)
    waivers = cfg.get("step_waivers") or {}
    defaults = cfg.get("default_units") or {}
    default_keys = _unit_token_keys(defaults)
    for key in required_conditional_stepkeys(module_dir):
        typ = stepkey_to_type(key)
        if typ and key not in keys.values() and not _waived_step(typ, waivers):
            keys.setdefault(typ, key)
    for token in hld_flow_step_tokens(module_dir):
        typ = token.lower().replace("_", "")
        if not typ or token in waivers or typ in waivers or typ in default_keys:
            continue
        step_key = _named_step_key(token, names)
        canon = stepkey_to_type(step_key)
        if canon in keys or typ in keys:
            continue
        keys[canon] = step_key
    return {typ: key for typ, key in keys.items() if not _waived_step(typ, waivers)}


def _waiver_item(name: str, waivers: dict) -> dict:
    forms = step_forms(name)
    for raw, item in waivers.items():
        if step_forms(str(raw)) & forms:
            return item if isinstance(item, dict) else {}
    return {}


def _waived_step(name: str, waivers: dict) -> bool:
    forms = step_forms(name)
    return any(step_forms(str(raw)) & forms for raw in waivers)


def step_roster_types(module_dir: Path | None) -> list[str]:
    return list(step_roster_keys(module_dir))


def expected_dd_files(server_dir: Path | None = None) -> list[tuple[str, str, str]]:
    """data/core/logic 认 yaml output；step 认环上 roster，不认 dd_init 策略、不认 yaml 别名。"""
    root = _server_skills_dir()
    found: list[tuple[str, str, str]] = []
    seen: set[str] = set()

    def add(name: str, skill: str) -> None:
        if "<" in name or name in seen:
            return
        seen.add(name)
        kind, dispatch, mapped = file_meta(Path(name))
        found.append((name, dispatch, mapped or skill))

    for skill, rel in _SKILL_YAML:
        if skill == "3-design-detail-step-skill":
            continue
        path = resolve_skill_yaml(root / skill, Path(rel).name)
        if not path.is_file():
            continue
        for typ, output in _parse_yaml_outputs(path.read_text(encoding="utf-8")):
            if "<" in typ:
                continue
            add(output.replace("<type>", typ), skill)
    if server_dir is not None:
        for typ in step_roster_types(resolve_module_dir(Path(server_dir))):
            add("dd_step_%s.md" % typ, "3-design-detail-step-skill")
    return found


def missing_file_gap(path: Path) -> dict[str, object]:
    kind, dispatch, skill = file_meta(path)
    return {
        "file": path.name,
        "kind": kind,
        "type": dispatch,
        "skill": skill or SKILL_BY_KIND.get(kind, ""),
        "reason": "缺文件或空文件",
        "symbols": [],
        "hint": HINT_BY_KIND.get(kind, "按 publish 整份 Write。"),
        "lines": [],
    }


def _empty(path: Path) -> bool:
    return (not path.is_file()) or path.stat().st_size == 0


def resolve_spec_dir(module_dir: Path) -> Path:
    for name in ("1-spec", "1-spec-clarify"):
        path = Path(module_dir) / name
        if path.is_dir():
            return path
    return Path(module_dir) / "1-spec"


def _skip_spec_name(name: str) -> bool:
    if name in _SKIP_SPEC:
        return True
    return "extract" in name or "check_report" in name


def _spec_row_id(row: dict[str, str]) -> str | None:
    raw = row.get("原子项 ID", "") or row.get("编号", "") or row.get("需求编号", "")
    match = SPEC_ID_RE.search(raw)
    return match.group(0) if match else None


def _cell_text(value: str) -> str:
    return (value or "").strip().strip("`")


def _clip(text: str, limit: int = 80) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1] + "…"


def _spec_title(row: dict[str, str]) -> str:
    for key in _SUMMARY_KEYS:
        value = _cell_text(row.get(key) or "")
        if value:
            return value
    return ""


def _spec_summary(row: dict[str, str]) -> str:
    name = _spec_title(row)
    cond = ""
    for key in _COND_KEYS:
        value = _cell_text(row.get(key) or "")
        if value:
            cond = _clip(value)
            break
    return " | ".join(part for part in (name, cond) if part)


def collect_fp_duties(spec_dir: Path) -> dict[str, dict[str, str]]:
    """功能点表：FP-id → 服务端职责 / 客户端职责。"""
    out: dict[str, dict[str, str]] = {}
    if not spec_dir.is_dir():
        return out
    for path in sorted(spec_dir.glob("spec_*.md")):
        if _skip_spec_name(path.name):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for row in parse_table(text):
            if "服务端职责" not in row:
                continue
            match = FP_ID_RE.search(_cell_text(row.get("功能点 ID") or ""))
            if not match:
                continue
            out[match.group(0)] = {
                "name": _cell_text(row.get("功能点") or ""),
                "server": _cell_text(row.get("服务端职责") or ""),
                "client": _cell_text(row.get("客户端职责") or ""),
                "file": path.name,
            }
    return out


def _split_server_duty(duty_line: str) -> str:
    """从「端侧职责」行（服务端：…；客户端：…；协作边界：…）取服务端段。"""
    s = (duty_line or "").strip()
    head = re.split(
        r"客户端[（(]?[^：:]*[）)]?[：:]|协作边界[（(]?[^：:]*[）)]?[：:]",
        s,
        maxsplit=1,
    )[0]
    head = re.sub(r"^\s*服务端[（(]?[^：:]*[）)]?[：:]\s*", "", head)
    return head.strip().rstrip("；; ").strip()


def _bullet_spec_items(path: Path) -> list[dict[str, str]]:
    """新 spec 模块规格：逐 `## `AT-ST-...`` 原子项 bullet（非表）。"""
    out: list[dict[str, str]] = []
    text = path.read_text(encoding="utf-8", errors="replace")
    cur: dict[str, str] | None = None
    for line in text.splitlines():
        head = _AT_HEAD_RE.match(line)
        if head:
            if cur is not None:
                out.append(cur)
            cur = {
                "id": head.group(1),
                "prefix": "AT",
                "file": path.name,
                "summary": head.group(2).strip(),
                "title": head.group(2).strip(),
                "cond": "",
                "quote": "",
                "locate": "",
                "fp_id": "",
                "duty_from_row": "",
                "server_duty": "",
            }
            continue
        if cur is None:
            continue
        fp = _AT_FP_RE.search(line)
        if fp:
            cur["fp_id"] = fp.group(1)
        loc = _AT_LOCATE_RE.search(line)
        if loc:
            cur["locate"] = loc.group(1).strip()
        duty = _AT_DUTY_RE.search(line)
        if duty:
            cur["duty_from_row"] = "1"
            cur["server_duty"] = _split_server_duty(duty.group(1))
    if cur is not None:
        out.append(cur)
    return out


def collect_spec_items(spec_dir: Path) -> list[dict[str, str]]:
    manifest = spec_dir / "source_manifest.json"
    if manifest.is_file():
        return [{"id": card["id"], "prefix": card["id"].split("-", 1)[0],
                 "file": card["path"], "summary": card["title"], "title": card["title"],
                 "cond": "", "quote": "", "locate": f"{card['path']}:{card['line']}",
                 "fp_id": "", "duty_from_row": "1",
                 "server_duty": card["analysis_fields"].get("服务端职责", ""),
                 "duty": card["analysis_fields"].get("职责域", "").strip()}
                for doc in cards.read_delivery(spec_dir) for card in doc["cards"]]
    items_json = spec_dir / "runtime" / "spec_items.json"
    if items_json.is_file():
        data = json.loads(items_json.read_text(encoding="utf-8"))
        return data.get("items", []) or []
    items: dict[str, dict[str, str]] = {}
    if not spec_dir.is_dir():
        return []
    duties = collect_fp_duties(spec_dir)
    for path in sorted(spec_dir.glob("spec_*.md")):
        if _skip_spec_name(path.name):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for row in parse_table(text):
            rid = _spec_row_id(row)
            if not rid:
                continue
            prefix = rid.split("-", 1)[0]
            summary = _spec_summary(row)
            cond = ""
            for key in _COND_KEYS:
                value = _cell_text(row.get(key) or "")
                if value:
                    cond = value
                    break
            fp_match = FP_ID_RE.search(_cell_text(row.get("功能点 ID") or ""))
            fp_id = fp_match.group(0) if fp_match else ""
            duty_from_row = _row_has_server_duty_col(row)
            if duty_from_row:
                server_duty = _row_server_duty(row)
            else:
                server_duty = (duties.get(fp_id) or {}).get("server") or ""
            prev = items.get(rid)
            if prev is None or (summary and not prev.get("summary")):
                items[rid] = {
                    "id": rid,
                    "prefix": prefix,
                    "file": path.name,
                    "summary": summary,
                    "title": _spec_title(row),
                    "cond": cond,
                    "quote": _cell_text(row.get("原文摘录") or ""),
                    "locate": _cell_text(row.get("来源定位") or ""),
                    "fp_id": fp_id,
                    "duty_from_row": "1" if duty_from_row else "",
                    "server_duty": server_duty,
                }
        for item in _bullet_spec_items(path):
            items.setdefault(item["id"], item)
    return list(items.values())


def collect_dd_ids(server_dir: Path) -> set[str]:
    """§1 + §2 任意字面算覆盖；§3 禁令不算。"""
    found: set[str] = set()
    if not server_dir.is_dir():
        return found
    for path in server_dir.glob("dd_*.md"):
        if _is_step_alias_output(path.name):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        parts = split_h2(text)
        found.update(SPEC_ID_RE.findall(parts.get("list", "")))
        found.update(SPEC_ID_RE.findall(parts.get("blueprint", "")))
    return found


def serverless_claim_gaps(
    path: Path, module_dir: Path | None
) -> list[dict[str, object]]:
    """服务端职责为空（原子行「服务端承接」优先，缺列才看 FP）时禁止主写。"""
    if module_dir is None:
        return []
    items = {
        item["id"]: item
        for item in collect_spec_items(resolve_spec_dir(Path(module_dir)))
    }
    hits = [
        rid
        for rid, role in file_id_roles(path).items()
        if role == "主写"
        and items.get(rid)
        and (items[rid].get("fp_id") or items[rid].get("duty_from_row"))
        and server_duty_empty(items[rid].get("server_duty") or "")
    ]
    if not hits:
        return []
    return [
        _file_gap(
            path,
            "服务端职责为空（原子行「服务端承接」优先，缺列才看 FP）时禁止主写",
            sorted(hits),
            "原子表补「服务端承接」后号级立刻生效；该列为空则不算遗漏、主写报错。缺列才回退 FP 服务端职责。",
        )
    ]


def scope_gaps(path: Path, module_dir: Path | None) -> list[dict[str, object]]:
    if module_dir is None:
        return []
    items = collect_spec_items(resolve_spec_dir(Path(module_dir)))
    if not items:
        return []
    allowed = {item["id"] for item in items}
    allowed.update(item["fp_id"] for item in items if item.get("fp_id"))
    parts = split_h2(path.read_text(encoding="utf-8", errors="replace"))
    have = set(SPEC_ID_RE.findall(parts.get("list", "")))
    have.update(SPEC_ID_RE.findall(parts.get("blueprint", "")))
    extra = [rid for rid in sorted(have) if rid not in allowed]
    if not extra:
        return []
    return [_file_gap(path, SCOPE_REASON, extra, SCOPE_HINT)]


def render_owned(typ: str, items: list[dict[str, str]]) -> str:
    lines = ["# 已登记编号 %s" % typ, ""]
    if not items:
        lines.append("无")
        lines.append("")
        return "\n".join(lines)
    for item in items:
        role = item.get("role") or ""
        summary = item.get("summary") or ""
        tail = " ".join(part for part in (role, summary) if part)
        lines.append("- `%s` %s" % (item["id"], tail) if tail else "- `%s`" % item["id"])
    lines.append("")
    return "\n".join(lines)


def render_step_roster(roster: dict[str, str], coverage: list[tuple[str, str, str]] | None = None) -> str:
    lines = [
        "# 环上 Step 名单",
        "",
        "> 上表每只都要出 `dd_step_<type>.md`；比过父类没缺口就一行 复用 ①，禁止不出文件。",
        "> 覆盖表为 waiver 的阶段已承接，不进上表，禁止补写对应 `dd_step_<type>.md`。",
        "",
        "| type | StepKey | output |",
        "| --- | --- | --- |",
    ]
    for typ, key in roster.items():
        lines.append("| %s | `%s` | dd_step_%s.md |" % (typ, key, typ))
    lines.append("")
    if coverage:
        lines += ["## hld 阶段覆盖", "", "| 阶段 | 方式 | 承接 |", "| --- | --- | --- |"]
        for token, how, note in coverage:
            lines.append("| %s | %s | %s |" % (token, how, note or "—"))
        lines.append("")
    return "\n".join(lines)


def _pick_layer_class(rows: list[dict[str, str]], column: str, stepkey: str) -> str:
    """只接受唯一具名类；出现多个候选时不替设计选择。"""
    tally: dict[str, int] = {}
    for row in rows:
        name = (row.get(column) or "").strip().strip("`")
        if not name or name in SKIP_SYMBOLS or name == stepkey:
            continue
        tally[name] = tally.get(name, 0) + 1
    if not tally:
        return ""
    return next(iter(tally)) if len(tally) == 1 else ""


def step_listing_mismatches(rows: list[dict[str, str]], stepkey: str | None) -> list[str]:
    """只对已有符号列与名册字面做比对，不推导步骤归属。"""
    if not stepkey:
        return []
    mismatches: list[str] = []
    for row in rows:
        symbol = (row.get("符号") or "").strip().strip("`").strip()
        if symbol and symbol not in SKIP_SYMBOLS and symbol != stepkey and symbol not in mismatches:
            mismatches.append(symbol)
    return mismatches


def step_layer_class_gaps(server_dir: Path) -> list[dict[str, object]]:
    """系列类 / 玩法类列填框架 StepKey = 没写出该层类名，Init 会照抄成跳层焊装。"""
    root = Path(server_dir)
    if not root.is_dir():
        return []
    gaps: list[dict[str, object]] = []
    roster = step_roster_keys(resolve_module_dir(root))
    for path in sorted(root.glob("dd_step_*.md")):
        if _is_step_alias_output(path.name) or _empty(path):
            continue
        typ = file_meta(path)[1]
        key = roster.get(typ) or _DISPATCH_STEPKEY.get(typ)
        if not key:
            continue
        listing = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("list", "")
        hit = [
            column
            for column in ("系列类", "玩法类")
            for row in parse_table(listing)
            if (row.get(column) or "").strip().strip("`") == key
        ]
        if hit:
            gaps.append(
                _file_gap(
                    path,
                    "系列类 / 玩法类列填了框架类，等于没写该层类名",
                    sorted(set(hit)),
                    "框架类只在符号列；该层类名按 how-step-pick 命名规则写，本步不派生就填 `—`。",
                )
            )
    return gaps


def _self_stage_stem(stepkey: str) -> str:
    return stepkey[: -len("Step")] if stepkey.endswith("Step") else stepkey


def _self_stage_series_class(stepkey: str) -> str:
    return "CommonGame" + _self_stage_stem(stepkey)


def _self_stage_basis(stepkey: str) -> str:
    return "`kGameExState%s`" % _self_stage_stem(stepkey)


def step_weld_layers(server_dir: Path, roster: dict[str, str]) -> list[dict[str, str]]:
    """读各 dd_step §1 清单，算出 dd_init 每行该焊哪一层。"""
    self_keys = set(required_self_stepkeys(resolve_module_dir(Path(server_dir))))
    out: list[dict[str, str]] = []
    for typ, key in roster.items():
        path = Path(server_dir) / ("dd_step_%s.md" % typ)
        row = {"type": typ, "stepkey": key, "策略": "未产出", "层": "—", "类": "—"}
        if not _empty(path):
            listing = split_h2(path.read_text(encoding="utf-8", errors="replace")).get(
                "list", ""
            )
            rows = parse_table(listing)
            if step_listing_mismatches(rows, key):
                out.append(row)
                continue
            adj = [r for r in rows if is_adj(r.get("策略") or "")]
            series = _pick_layer_class(rows, "系列类", key)
            play = _pick_layer_class(rows, "玩法类", key)
            if not rows:
                row["策略"] = "未产出"
            elif not adj and key in self_keys:
                row.update(
                    {
                        "策略": "调整",
                        "层": "② 系列",
                        "类": series or _self_stage_series_class(key),
                    }
                )
            elif not adj:
                mark = _layer_mark((next((r.get("落点") for r in rows if "复用" in (r.get("策略") or "")), "") or ""))
                if mark == "②":
                    row.update({"策略": "复用", "层": "② 系列", "类": series or key})
                elif mark == "③":
                    row.update({"策略": "复用", "层": "③ 玩法", "类": play or series or key})
                else:
                    row.update({"策略": "复用", "层": "① 框架", "类": key})
            elif play:
                row.update({"策略": "调整", "层": "③ 玩法", "类": play})
            elif series:
                row.update({"策略": "调整", "层": "② 系列", "类": series})
            else:
                row.update({"策略": "调整", "层": "缺类名", "类": "—"})
            selected = next((r for r in adj if any((r.get(k) or "").strip().strip("`") == row["类"] for k in ("玩法类", "系列类"))), {})
            row["target_h"] = (selected.get("target_h") or "—").strip().strip("`")
            row["target_cpp"] = (selected.get("target_cpp") or "—").strip().strip("`")
        out.append(row)
    return out


def step_reuse_basis(stepkey: str) -> str:
    if stepkey == "HuChooseStep":
        return "`HuChooseStep::CheckIsEndGame`"
    return "`%s::Execute`" % stepkey


_OVERLAY_HOOK_RE = re.compile(
    r"(?m)^\d+\.\s+(?:`[A-Za-z_][A-Za-z0-9_]*::)?`?([A-Z][A-Za-z0-9]*)\s*\("
)
_OVERLAY_HOOK_SKIP = frozenset(WELD_VERBS) | {
    "Init",
    "GetStateEnum",
    "GetStateName",
    "SetName",
    "Execute",
    "Ctor",
}


def step_overlay_hooks(server_dir: Path, typ: str) -> list[str]:
    """§2 编号步骤开头的 overlay 钩子，不收登记号、不收焊装动词。"""
    path = Path(server_dir) / ("dd_step_%s.md" % typ)
    if _empty(path):
        return []
    blueprint = split_h2(path.read_text(encoding="utf-8", errors="replace")).get(
        "blueprint", ""
    )
    found: list[str] = []
    for match in _OVERLAY_HOOK_RE.finditer(blueprint):
        name = match.group(1)
        if name in _OVERLAY_HOOK_SKIP or name in found:
            continue
        found.append(name)
    return found


def step_adj_basis(
    stepkey: str,
    self_keys: set[str] | None = None,
    server_dir: Path | None = None,
    typ: str | None = None,
) -> str:
    """调整行：自建阶段宏，否则 §2 真改的钩子；都没有才回退 Execute。禁止灌登记号。"""
    if self_keys and stepkey in self_keys:
        return _self_stage_basis(stepkey)
    if server_dir is not None and typ:
        hooks = step_overlay_hooks(Path(server_dir), typ)
        if hooks:
            return " / ".join("`%s::%s`" % (stepkey, name) for name in hooks)
    return step_reuse_basis(stepkey)


def _layer_mark(text: str) -> str:
    matched = re.search(r"[①②③]", text or "")
    return matched.group(0) if matched else ""


def load_owned_by_type(server_dir: Path) -> dict[str, list[dict[str, str]]]:
    runtime = Path(server_dir).parent / "runtime"
    owned: dict[str, list[dict[str, str]]] = {}
    if not runtime.is_dir():
        return owned
    for path in runtime.glob("owned_ids_*.md"):
        typ = path.stem[len("owned_ids_") :]
        if typ == "unrouted":
            continue
        owned[typ] = [
            {"id": rid}
            for rid in parse_owned_id_list(path.read_text(encoding="utf-8", errors="replace"))
        ]
    return owned


def iter_strategy_rows(
    server_dir: Path,
    owned_by_type: dict[str, list[dict[str, str]]] | None = None,
) -> list[dict[str, str]]:
    server_dir = Path(server_dir)
    module_dir = resolve_module_dir(server_dir)
    roster = step_roster_keys(module_dir)
    self_keys = set(required_self_stepkeys(module_dir))
    del owned_by_type
    out: list[dict[str, str]] = []
    for row in step_weld_layers(server_dir, roster):
        if row["策略"] == "未产出":
            basis = "—"
        elif row["策略"] == "复用":
            basis = step_reuse_basis(row["stepkey"])
        else:
            basis = step_adj_basis(
                row["stepkey"], self_keys, server_dir, row.get("type")
            )
        item = dict(row)
        item["派生依据"] = basis
        out.append(item)
    return out


def render_step_strategy(
    layers: list[dict[str, str]],
    owned_by_type: dict[str, list[dict[str, str]]] | None = None,
    server_dir: Path | None = None,
) -> str:
    if server_dir is not None:
        rows = iter_strategy_rows(Path(server_dir), owned_by_type)
    else:
        rows = []
        for row in layers:
            item = dict(row)
            item["派生依据"] = (
                "—"
                if row["策略"] == "未产出"
                else step_reuse_basis(row["stepkey"])
                if row["策略"] == "复用"
                else step_adj_basis(
                    row["stepkey"], typ=row.get("type")
                )
            )
            rows.append(item)
    lines = [
        "# Step 焊层对账单",
        "",
        "> dd_step 先写、dd_init 后焊。本表「焊装类」就是 dd_init 该行 `CreateStep<>` 的类，",
        "> 策略 / 落点 / 焊装类照抄进 Init 清单；派生依据是本篇 §2 overlay 钩子或自建阶段宏，",
        "> 禁止灌登记簿号。未产出 = 该 Step 详设还没落盘，禁止先焊。",
        "",
        "| StepKey | 策略 | 落点 | 焊装类 | 派生依据 | target_h | target_cpp |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append(
            "| `%s` | %s | %s | `%s` | %s | %s | %s |"
            % (row["stepkey"], row["策略"], row["层"], row["类"], row["派生依据"], row.get("target_h", "—"), row.get("target_cpp", "—"))
        )
    lines.append("")
    return "\n".join(lines)


def emit_owned_ids(module_dir: Path, only_type: str | None = None) -> list[Path]:
    """只写环上名单。编号登记走 register_owned_ids。"""
    del only_type
    module_dir = Path(module_dir)
    server_dir = resolve_server_dir(module_dir)
    runtime = server_dir.parent / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    path = runtime / "step_roster.md"
    write_utf8_lf(path, render_step_roster(step_roster_keys(module_dir), roster_stage_coverage(module_dir)))
    return [path]


def _iter_written_dd(server_dir: Path) -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    if not Path(server_dir).is_dir():
        return out
    for path in sorted(Path(server_dir).glob("dd_*.md")):
        if _is_step_alias_output(path.name) or _empty(path):
            continue
        out.append((path, file_meta(path)[1]))
    return out


def doc_symbols(text: str) -> list[str]:
    """dd 篇里的“定义位”符号：只收 `### `X`` 定义格，调用/引用不入索引（避免把调用当声明）。"""
    return sorted(set(re.findall(r"(?m)^###\s+`([A-Za-z_]\w*::[A-Za-z_]\w*)`", text)))


def write_symbol_index(runtime: Path, typ: str, path: Path, text: str) -> Path:
    import hashlib

    out_dir = runtime / "symbol_index"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / ("%s.yaml" % typ)
    payload = {
        "version": 1,
        "type": typ,
        "file": path.name,
        "hash": hashlib.sha1(text.encode("utf-8")).hexdigest(),
        "symbols": doc_symbols(text),
    }
    write_utf8_lf(out, yaml.safe_dump(payload, allow_unicode=True, sort_keys=False))
    return out


def register_owned_ids(module_dir: Path, only_type: str | None = None) -> list[Path]:
    """按已落盘 dd_* §1 写登记簿，并刷新 unrouted / step_strategy。"""
    module_dir = Path(module_dir)
    server_dir = resolve_server_dir(module_dir)
    runtime = server_dir.parent / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    spec_items = collect_spec_items(resolve_spec_dir(module_dir))
    by_id = {item["id"]: item for item in spec_items}
    owned_by_type = load_owned_by_type(server_dir)
    written: list[Path] = []
    index_types: set[str] = set()
    for path, typ in _iter_written_dd(server_dir):
        if only_type and typ != only_type:
            continue
        roles = file_id_roles(path)
        items = [
            {
                "id": rid,
                "role": role,
                "summary": (by_id.get(rid) or {}).get("summary") or "",
            }
            for rid, role in roles.items()
        ]
        owned_by_type[typ] = items
        out = runtime / ("owned_ids_%s.md" % typ)
        write_utf8_lf(out, render_owned(typ, items))
        written.append(out)
        write_symbol_index(runtime, typ, path, path.read_text(encoding="utf-8", errors="replace"))
        index_types.add(typ)
    idx_dir = runtime / "symbol_index"
    if idx_dir.is_dir():
        for stale in idx_dir.glob("*.yaml"):
            if stale.stem not in index_types:
                stale.unlink()
    present = collect_dd_ids(server_dir)
    leftover = [
        item
        for item in spec_items
        if spec_item_is_server(item) and item["id"] not in present
    ]
    unrouted = runtime / "owned_ids_unrouted.md"
    write_utf8_lf(unrouted, render_owned("unrouted", leftover))
    written.append(unrouted)
    roster = step_roster_keys(module_dir)
    strategy = runtime / "step_strategy.md"
    write_utf8_lf(
        strategy,
        render_step_strategy(
            step_weld_layers(server_dir, roster), owned_by_type, server_dir
        ),
    )
    written.append(strategy)
    return written


def coverage_gaps(module_dir: Path, server_dir: Path) -> list[dict[str, object]]:
    items = collect_spec_items(resolve_spec_dir(module_dir))
    if not items:
        return []
    present = collect_dd_ids(server_dir)
    no_code = _no_code_atoms(Path(module_dir))
    leftover = [
        item
        for item in items
        if spec_item_is_server(item) and item["id"] not in present
        and item["id"] not in no_code
    ]
    if not leftover:
        return []
    symbols = [item["id"] for item in leftover]
    lines = [
        item["id"]
        if not item.get("summary")
        else "%s %s" % (item["id"], item.get("summary") or "")
        for item in leftover
    ]
    return [
        {
            "file": "owned_ids_unrouted.md",
            "kind": "define",
            "type": "unrouted",
            "skill": SKILL_BY_KIND["step"],
            "reason": COVER_REASON,
            "symbols": symbols,
            "hint": COVER_HINT,
            "lines": lines,
            "redisp": False,
        }
    ]


def claim_stamp_path(server_dir: Path, stem: str | None = None) -> Path:
    if stem:
        return Path(server_dir) / ("id_claim_once_%s.done" % stem)
    return Path(server_dir) / CLAIM_STAMP_NAME


def parse_claim_stamp(text: str) -> set[str]:
    ids: set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("leftover:"):
            line = line.split(":", 1)[1]
        ids.update(SPEC_ID_RE.findall(line))
    return ids


def render_claim_stamp(leftover_ids: list[str]) -> str:
    return "leftover: %s\n" % " ".join(leftover_ids)


def stamp_covers_leftover(stamp_path: Path, leftover_ids: list[str]) -> bool:
    """当前未点名都在上次 stamp 集合里 → 这批发过一次，禁止再派。"""
    if not leftover_ids:
        return True
    if not stamp_path.is_file():
        return False
    tried = parse_claim_stamp(stamp_path.read_text(encoding="utf-8", errors="replace"))
    if not tried:
        return True
    return set(leftover_ids) <= tried


def _claim_item_text(item: dict[str, str]) -> str:
    return " ".join(
        item.get(key) or ""
        for key in ("summary", "title", "cond", "quote", "server_duty")
    )


def _claim_tokens(text: str) -> set[str]:
    tokens: set[str] = set()
    for match in CLAIM_TOKEN_RE.finditer(text or ""):
        token = match.group(0)
        if token in CLAIM_STOP:
            continue
        tokens.add(token)
        if re.fullmatch(r"[\u4e00-\u9fff]{3,}", token):
            for i in range(len(token) - 1):
                gram = token[i : i + 2]
                if gram not in CLAIM_STOP:
                    tokens.add(gram)
    return tokens


def filter_claim_leftover(
    leftover: list[dict[str, str]],
    slots: list[dict[str, str]],
    spec_by_id: dict[str, dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    """--file 只留和本篇已有格相关的未点名。禁止按词头把整包塞进本篇。"""
    if not leftover or not slots:
        return []
    spec_by_id = spec_by_id or {}
    prefixes: set[str] = set()
    slot_tokens: set[str] = set()
    for slot in slots:
        slot_tokens |= _claim_tokens(
            " ".join((slot.get("ids") or "", slot.get("summary") or "", slot.get("symbol") or ""))
        )
        for rid in SPEC_ID_RE.findall(slot.get("ids") or ""):
            prefixes.add(rid.split("-", 1)[0])
            slot_tokens |= _claim_tokens(_claim_item_text(spec_by_id.get(rid) or {}))
    scored: list[tuple[int, dict[str, str]]] = []
    for item in leftover:
        text = _claim_item_text(item)
        if CLAIM_DROP_RE.search(text):
            continue
        prefix = item.get("prefix") or item["id"].split("-", 1)[0]
        score = 0
        if prefix in prefixes and prefix in CLAIM_PREFIX_KEEP:
            score += 4
        score += len(_claim_tokens(text) & slot_tokens)
        if score <= 0:
            continue
        scored.append((score, item))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    return [item for _, item in scored[:CLAIM_FILE_CAP]]


def collect_claim_slots(
    server_dir: Path, only_name: str | None = None
) -> list[dict[str, str]]:
    """调整 / 新增已有格。Init / Logic / define / 复用行不进。only_name 只收这一份。"""
    slots: list[dict[str, str]] = []
    if not Path(server_dir).is_dir():
        return slots
    for path in sorted(Path(server_dir).glob("dd_*.md")):
        if only_name and path.name != only_name:
            continue
        if _is_step_alias_output(path.name) or path.name in CLAIM_SKIP_FILES:
            continue
        listing = split_h2(path.read_text(encoding="utf-8", errors="replace")).get("list", "")
        for row in parse_table(listing):
            ids = list(dict.fromkeys(SPEC_ID_RE.findall(row.get("原子项 ID") or row.get("编号") or row.get("需求编号") or "")))
            if not ids:
                continue
            strategy = _cell_text(row.get("策略") or "")
            if strategy.startswith("复用"):
                continue
            slots.append(
                {
                    "file": path.name,
                    "ids": " ".join("`%s`" % rid for rid in ids),
                    "summary": _cell_text(
                        row.get("一句话") or row.get("JSON key") or row.get("字段") or ""
                    ),
                    "symbol": _cell_text(
                        row.get("符号")
                        or row.get("SetXxx")
                        or row.get("字段")
                        or ""
                    ),
                    "strategy": strategy,
                }
            )
    return slots


def render_claim_once(leftover: list[dict[str, str]], slots: list[dict[str, str]]) -> str:
    lines = [
        "# 整包收口一次",
        "",
        "不是 REDISPATCH。禁止派 type 主写。禁止另开 `###` / 新清单行 / 新文件 / 改策略。",
        "只改「已有格」表里的文件。看句子：本篇这个入口用到 → 该格编号列必须出现该号，同一格已有 §2 编号步骤也要点名该号（写码只认步骤）。",
        "本账未点名是整包差集，禁止再读整份 spec。",
        "行中即时分只并进当时入账口；局终分项只并进已有 `CheckXxx`；创房开关只并进 Config 已有 `SetXxx`。Data 只并进袋 / 字段。",
        "同一号只进一篇。禁止进 `dd_init.md` / `dd_logic.md` / `dd_define.md`。禁止只改编号列不改该格步骤交差。",
        "",
        "## 已有格（只能往这些格加号）",
        "",
        "| 文件 | 已有编号 | 一句话 | 符号 | 策略 |",
        "| --- | --- | --- | --- | --- |",
    ]
    if slots:
        for slot in slots:
            lines.append(
                "| `%s` | %s | %s | %s | %s |"
                % (
                    slot.get("file") or "",
                    slot.get("ids") or "",
                    slot.get("summary") or "",
                    slot.get("symbol") or "",
                    slot.get("strategy") or "",
                )
            )
    else:
        lines.append("| — | — | 没有可并进的格 | — | — |")
    lines.extend(["", "## 未点名", ""])
    if leftover:
        for item in leftover:
            rid = item.get("id") or ""
            summary = item.get("summary") or ""
            lines.append("- `%s` %s" % (rid, summary) if summary else "- `%s`" % rid)
    else:
        lines.append("无")
    lines.append("")
    return "\n".join(lines)


def _no_code_atoms(module_dir: Path) -> set[str]:
    path = module_dir / "3-design" / "runtime" / "bindings.yaml"
    if not path.is_file():
        return set()
    atoms = (yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}).get("atoms") or {}
    return {str(a) for a, r in atoms.items() if (r or {}).get("no_code")}


def unrouted_leftover_items(module_dir: Path, server_dir: Path) -> list[dict[str, str]]:
    items = collect_spec_items(resolve_spec_dir(module_dir))
    if not items:
        return []
    present = collect_dd_ids(server_dir)
    no_code = _no_code_atoms(Path(module_dir))
    return [
        item
        for item in items
        if spec_item_is_server(item) and item["id"] not in present
        and item["id"] not in no_code
    ]


def emit_claim_once(
    module_dir: Path,
    server_dir: Path,
    gaps: list[dict[str, object]],
    only_file: Path | None,
) -> None:
    """未点名不再出账。不写 claim_once.md，不打印 NEED_CLAIM。"""
    del module_dir, server_dir, gaps, only_file


CONTRACT_TARGETS = {
    "config.key_subset": ("dd_config.md", "config", "1-design-detail-data-skill"),
    "config.bag": ("dd_config.md", "config", "1-design-detail-data-skill"),
    "fan.coverage": ("dd_config.md", "config", "1-design-detail-data-skill"),
    "determinism.dup_key": ("dd_config.md", "config", "1-design-detail-data-skill"),
    "enum.binding": ("dd_config.md", "config", "1-design-detail-data-skill"),
    "enum.define_binding": ("dd_define.md", "define", "1-design-detail-data-skill"),
    "owner.unique": ("dd_logic.md", "logic", "4-design-detail-logic-skill"),
    "loadbox.setter": ("dd_logic.md", "logic", "4-design-detail-logic-skill"),
    "loadbox.placeholder": ("dd_logic.md", "logic", "4-design-detail-logic-skill"),
    "loadbox.key_coverage": ("dd_logic.md", "logic", "4-design-detail-logic-skill"),
    "logic.weld": ("dd_logic.md", "logic", "4-design-detail-logic-skill"),
    "algorithm.heading": ("dd_algorithm.md", "algorithm", "2-design-detail-core-skill"),
    "data.rec_bag": ("dd_data.md", "data", "1-design-detail-data-skill"),
    "data.neighbor_point": ("dd_data.md", "data", "1-design-detail-data-skill"),
    "define.dir_enum_type": ("dd_define.md", "define", "1-design-detail-data-skill"),
    "define.hld_copy": ("dd_define.md", "define", "1-design-detail-data-skill"),
    "init.strategy_copy": ("dd_init.md", "init", "4-design-detail-logic-skill"),
    "init.roster_coverage": ("dd_init.md", "init", "4-design-detail-logic-skill"),
    "init.stage_row": ("dd_init.md", "init", "4-design-detail-logic-skill"),
    "init.stage_reuse": ("dd_init.md", "init", "4-design-detail-logic-skill"),
    "init.createstep_class": ("dd_init.md", "init", "4-design-detail-logic-skill"),
    "init.step_hook": ("dd_init.md", "init", "4-design-detail-logic-skill"),
    "context.rec_send": ("dd_context.md", "context", "2-design-detail-core-skill"),
    "context.send_channel": ("dd_context.md", "context", "2-design-detail-core-skill"),
    "algorithm.recommend_coverage": ("dd_algorithm.md", "algorithm", "2-design-detail-core-skill"),
    "fantype.config_key_read": ("dd_fantype.md", "fantype", "2-design-detail-core-skill"),
    "fantype.merged_heading": ("dd_fantype.md", "fantype", "2-design-detail-core-skill"),
    "fan.init_coverage": ("dd_init.md", "init", "4-design-detail-logic-skill"),
    "fan.fantype_coverage": ("dd_fantype.md", "fantype", "2-design-detail-core-skill"),
    "recommend.purity": ("dd_algorithm.md", "algorithm", "2-design-detail-core-skill"),
    "relink.args": ("dd_context.md", "context", "2-design-detail-core-skill"),
    "determinism.drift": ("dd_config.md", "config", "1-design-detail-data-skill"),
}


def contract_gaps(
    server_dir: Path,
    module_dir: Path | None,
    only_file: Path | str | None = None,
) -> list[dict[str, object]]:
    """跑通用契约 IR 校验，把发现映射成本阶段缺口。"""
    module = Path(module_dir) if module_dir is not None else resolve_module_dir(Path(server_dir))
    if module is None:
        return []
    module = module.resolve()
    script = Path(__file__).with_name("tool-dd-check-contracts.py")
    if not script.is_file():
        return []
    fd, name = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    out = Path(name)
    try:
        cmd = [sys.executable, str(script), "--module-dir", str(module), "--json", str(out)]
        snapshot = module / "3-design" / "runtime" / "contract_snapshot.json"
        if snapshot.is_file():
            cmd.extend(["--compare", str(snapshot)])
        subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        data = json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    finally:
        out.unlink(missing_ok=True)
    target = Path(only_file).name if only_file else None
    gaps: list[dict[str, object]] = []
    for item in data.get("findings") or []:
        code = str(item.get("code") or "")
        if code in (
            "signature.recommend",
            "ident.star",
            "step.weld",
            "step.layer_class",
            "step.play_layer",
            "step.entry_named",
            "step.duplicate_entry",
            "init.strategy_basis",
        ):
            name = str(item.get("file") or "")
            typ = ""
            skill = ""
        else:
            name, typ, skill = CONTRACT_TARGETS.get(code, ("", "", ""))
        if not name or (target and name != target):
            continue
        path = Path(server_dir) / name
        kind, real_type, real_skill = file_meta(path)
        gaps.append(
            {
                "file": name,
                "kind": kind,
                "type": typ or real_type,
                "skill": skill or real_skill,
                "reason": "契约: %s" % str(item.get("message") or code),
                "symbols": list(item.get("sample") or []),
                "hint": "按契约修改本格：名册/归属/取值必须与上游一致。",
                "lines": list(item.get("sample") or []),
                "redisp": True,
            }
        )
    return gaps


def collect_gaps(
    server_dir: Path,
    only_file: Path | str | None = None,
    module_dir: Path | None = None,
) -> list[dict[str, object]]:
    server_dir = Path(server_dir)
    proto_text = load_hld_proto(Path(module_dir) if module_dir is not None else None)
    if only_file:
        path = Path(only_file)
        if not path.is_absolute():
            path = server_dir / path.name
        if _empty(path):
            return [missing_file_gap(path)]
        gaps = check_file(path, proto_text=proto_text)
        if path.name == "dd_data.md":
            gaps.extend(
                [g for g in data_settle_item_gaps(server_dir, module_dir) if g.get("file") == path.name]
            )
        if path.name == "dd_define.md":
            gaps.extend(
                [g for g in data_settle_item_gaps(server_dir, module_dir) if g.get("file") == path.name]
            )
            gaps.extend(define_dir_enum_type_gaps(server_dir))
            gaps.extend(define_hld_copy_gaps(server_dir, module_dir))
        if path.name == "dd_config.md":
            gaps.extend(config_key_roster_gaps(server_dir, module_dir))


        if path.name == "dd_algorithm.md":
            gaps.extend(
                [g for g in skip_without_suit_count_gaps(server_dir) if g.get("file") == path.name]
            )
        if path.name == "dd_init.md":
            gaps.extend(init_fanrep_policy_gaps(server_dir))
            gaps.extend(init_huchoose_continue_gaps(server_dir))
            gaps.extend(init_huchoose_hub_gaps(server_dir))
        if path.name.startswith("dd_step_"):
            gaps.extend(step_hld_strategy_gaps(path, module_dir))
            gaps.extend(
                [g for g in step_rec_skip_gaps(server_dir, proto_text, module_dir) if g.get("file") == path.name]
            )
            gaps.extend(
                [g for g in skip_without_suit_count_gaps(server_dir) if g.get("file") == path.name]
            )
        gaps.extend(scope_gaps(path, module_dir))
        gaps.extend(serverless_claim_gaps(path, module_dir))
        gaps.extend(owned_blank_listing_gaps(path))
        gaps.extend(contract_gaps(server_dir, module_dir, only_file=path))
        return gaps

    gaps: list[dict[str, object]] = []
    seen: set[str] = set()
    for name, _dispatch, _skill in expected_dd_files(server_dir):
        path = server_dir / name
        seen.add(name)
        if _empty(path):
            gaps.append(missing_file_gap(path))
        else:
            gaps.extend(check_file(path, proto_text=proto_text))
    if server_dir.is_dir():
        for path in sorted(server_dir.glob("dd_*.md")):
            if path.name in seen or _is_step_alias_output(path.name):
                continue
            if _empty(path):
                gaps.append(missing_file_gap(path))
            else:
                gaps.extend(check_file(path, proto_text=proto_text))
    if module_dir is not None:
        gaps.extend(coverage_gaps(Path(module_dir), server_dir))
        if server_dir.is_dir():
            for path in sorted(server_dir.glob("dd_*.md")):
                if _is_step_alias_output(path.name) or _empty(path):
                    continue
                gaps.extend(scope_gaps(path, module_dir))
                gaps.extend(serverless_claim_gaps(path, module_dir))

    gaps.extend(step_rec_skip_gaps(server_dir, proto_text=proto_text, module_dir=module_dir))
    gaps.extend(init_fanrep_policy_gaps(server_dir))
    gaps.extend(skip_without_suit_count_gaps(server_dir))
    gaps.extend(init_huchoose_continue_gaps(server_dir))
    gaps.extend(init_huchoose_hub_gaps(server_dir))
    gaps.extend(data_settle_item_gaps(server_dir, module_dir))
    gaps.extend(define_dir_enum_type_gaps(server_dir))
    gaps.extend(define_hld_copy_gaps(server_dir, module_dir))
    gaps.extend(config_key_roster_gaps(server_dir, module_dir))
    if server_dir.is_dir():
        for path in sorted(server_dir.glob("dd_step_*.md")):
            if _is_step_alias_output(path.name) or _empty(path):
                continue
            gaps.extend(owned_blank_listing_gaps(path))
    gaps.extend(contract_gaps(server_dir, module_dir))
    return gaps


def resolve_server_dir(module_dir: Path) -> Path:
    for rel in (
        ("3-design", "server"),
        ("3-design", "3-design", "server"),
        ("3-design-detail", "server"),
        ("4-design-detail", "server"),
    ):
        path = module_dir.joinpath(*rel)
        if path.is_dir():
            return path
    return module_dir / "3-design" / "server"


def configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def default_report_path(server_dir: Path, only_file: Path | None) -> Path:
    runtime = server_dir.parent / "runtime"
    if only_file is None:
        return runtime / "blueprint_gaps.md"
    return runtime / ("blueprint_gaps_%s.md" % only_file.stem)


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(prog="tool-dd-check-blueprint")
    parser.add_argument("--module-dir", required=True, help="通常 xtemp/<module>")
    parser.add_argument("--file", dest="only_file", default="", help="只验这一份格子 + 本篇登记 + 下游合同，不扫全库 spec 差集")
    parser.add_argument("--owned-ids", action="store_true", help="只写 runtime/step_roster.md")
    parser.add_argument("--register", action="store_true", help="按已落盘 dd_* §1 写登记簿")
    parser.add_argument("--type", dest="owned_type", default="", help="--register 只登记这一 type")
    parser.add_argument(
        "--report",
        default="",
        help="缺口报告路径；整包默认 runtime/blueprint_gaps.md；--file 默认 runtime/blueprint_gaps_<stem>.md",
    )
    args = parser.parse_args()
    module_dir = Path(args.module_dir)
    server_dir = resolve_server_dir(module_dir)
    if args.owned_ids:
        paths = emit_owned_ids(module_dir, args.owned_type or None)
        print("OK roster files=%d" % len(paths))
        if not args.register:
            return 0
    if args.register:
        paths = register_owned_ids(module_dir, args.owned_type or None)
        print("OK register files=%d" % len(paths))
        if not args.only_file:
            return 0
    only = Path(args.only_file) if args.only_file else None
    if only is None and not server_dir.is_dir():
        print("ERROR: missing blueprint dir %s" % server_dir.as_posix(), file=sys.stderr)
        return 2
    if only is not None:
        if not only.is_absolute():
            only = server_dir / only.name
        register_owned_ids(module_dir, file_meta(only)[1])
    else:
        register_owned_ids(module_dir)
    gaps = collect_gaps(server_dir, only_file=only, module_dir=module_dir)
    report = render_report(gaps)
    report_path = Path(args.report) if args.report else default_report_path(server_dir, only)
    if not report_path.is_absolute():
        report_path = Path.cwd() / report_path
    report_path.parent.mkdir(parents=True, exist_ok=True)
    write_utf8_lf(report_path, report)
    loc = report_path.as_posix()
    failed = bool(blocking_gaps(gaps))
    if only is not None:
        print("FILE_RESULT type=%s exit=%d" % (file_meta(only)[1], 1 if failed else 0))
    if failed:
        print("READ report=%s" % loc)
        print("ERROR: blueprint gaps report=%s" % loc, file=sys.stderr)
        return 1
    emit_claim_once(module_dir, server_dir, gaps, only)
    n_files = 1 if only is not None else len(list(server_dir.glob("dd_*.md")))
    print("OK blueprint=%s files=%d report=%s" % (server_dir.as_posix(), n_files, loc))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except fan_ident.FanIdentConfigError as exc:
        print("FAIL 番型 ident 家族配置：%s" % exc)
        raise SystemExit(1)

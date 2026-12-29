# -*- coding: utf-8 -*-

# @xc.asset id: client-stage-lib
# @layer: tool
# @stage: dd
# @profile: -
# @purpose: blueprint 客户端 stage 需求层解析/校验公共库
# @owners: tools

"""blueprint 客户端 stage 需求层公共库。

stage 文件路径：blueprint/client/stages/spec_stage_ST-*.md
每个 stage 文件按 brief 的 FP/AT 结构组织，每个原子：
  1. 原子需求（变更 + 触发条件/客户端交互/限制禁止/异常重连/职责域/验收）
  2. 实现方式（客户端职责 / 相关链路 / 本次改动 / 本地落点）
  3. 断言与依赖（有改动原子：合并策略 / 监听事件 / blocked_by / 依赖符号 + 断言表）
  4. 链路（步骤 / 触发消息 / 分类 / 类方法 / 行为 / 归属）
  5. 机器契约（脚本生成，可选手写）
模块过滤产物：blueprint/runtime/stages/by_module/<module>.md/.json + interaction-requirements.md + .filter-done
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import client_scope_lib as L
import requirement_cards as RC

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

MODULES = ("define", "game-data", "protocol", "ui", "cmd", "interaction", "none")
# 客户端 0-stage 只写这两个职责域的原子；server 原子不进正文。
DESIGN_DUTIES = ("client", "both")
ACTIONS = ("no-change", "edit", "create", "regenerate", "delete", "none")
STATES = ("absent", "baseline", "extension", "conflict")
CHANGES = ("add", "modify", "delete", "no-change-baseline", "no-change-extension", "override-baseline")

CHANGE_ACTIONS = {
    "add": {"create", "edit", "regenerate"},
    "modify": {"edit"},
    "delete": {"delete"},
    "no-change-baseline": {"no-change"},
    "no-change-extension": {"no-change"},
    "override-baseline": {"edit"},
}

MODULE_DOCS = {
    "define": "M-client-define.md",
    "game-data": "M-client-game-data.md",
    "protocol": "M-client-protocol.md",
    "cmd": "M-client-cmd.md",
    "interaction": "M-client-interaction.md",
}

CLIENT_DOCS = (
    ("client-define", "M-client-define.md"),
    ("client-game-data", "M-client-game-data.md"),
    ("client-protocol", "M-client-protocol.md"),
    ("client-cmd", "M-client-cmd.md"),
    ("client-interaction", "M-client-interaction.md"),
)

_CARD_ID = L.CARD_ID
_RE_CARD_FULL = re.compile(rf"^{_CARD_ID}$")
_RE_STAGE_ID = re.compile(r"阶段\s*ID\s*[：:]\s*`?(ST-\d+)`?")
_RE_FP_HEAD = re.compile(r"^###\s+`?(FP-ST-\d+-\d+)`?\s*(.*)$")
_RE_AT_HEAD = re.compile(rf"^####\s+`?({_CARD_ID})`?\s*(.*)$")
_RE_SECTION = re.compile(r"^#####\s+([1-5])\.\s*(.*)$")
_RE_ATOM = re.compile(_CARD_ID)
_RE_FP = re.compile(r"FP-ST-\d+-\d+")
_RE_SEPARATOR = re.compile(r"^\|[\s\-:|]+\|$")


def stage_dir(mod: Path) -> Path:
    return mod / "blueprint/client/stages"


def runtime_dir(mod: Path) -> Path:
    return mod / "blueprint/runtime"


def stage_done_path(mod: Path) -> Path:
    return runtime_dir(mod) / "stages/.stage-done"


def _tables(body: list[str]) -> list[list[list[str]]]:
    blocks: list[list[str]] = []
    cur: list[str] = []
    for line in body:
        if line.strip().startswith("|"):
            cur.append(line)
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    out: list[list[list[str]]] = []
    for block in blocks:
        rows = L.table_rows(block)
        if rows:
            out.append(rows)
    return out


def _first_table(body: list[str], required: Iterable[str]) -> tuple[list[str], list[list[str]]]:
    required = tuple(required)
    for rows in _tables(body):
        header = rows[0]
        if all(name in header for name in required):
            return header, rows[1:]
    return [], []


def _section_body(lines: list[str], start: int, level: int) -> list[str]:
    body: list[str] = []
    for line in lines[start + 1:]:
        lv = L.heading_level(line)
        if lv and lv <= level:
            break
        body.append(line)
    return body


def _row_dict(header: list[str], cells: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for i, name in enumerate(header):
        out[name] = cells[i].strip() if i < len(cells) else ""
    return out


def _clean(value: str) -> str:
    return (value or "").replace("`", "").strip()


def source_line_maps(mod: Path) -> dict[str, dict[str, int]]:
    """扫描 brief stages，返回 atom/fp -> 起始行号（1-based）。"""
    atoms: dict[str, int] = {}
    fps: dict[str, int] = {}
    for path in sorted((mod / "brief/stages").glob("*.md")):
        for i, line in enumerate(L.read_lines(path), start=1):
            m = _RE_AT_HEAD.match(line)
            if m:
                atoms.setdefault(m.group(1), i)
                continue
            m = _RE_FP_HEAD.match(line)
            if m:
                fps.setdefault(m.group(1), i)
    return {"atoms": atoms, "fps": fps}


def _index_from_cards(mod: Path) -> dict:
    """按 brief 原卡标题建索引。编号原样保留，不读 feature_index / spec_items。"""
    root = mod / "brief/stages"
    if not root.is_dir():
        return {"module": mod.name, "stages": []}
    card_head = re.compile(rf"^####\s+`?({_CARD_ID})`?(?:\s+(.*?))?\s*$")
    stage_head = re.compile(r"^#\s+(ST-\d+)\s*(.*?)\s*$")
    duty_line = re.compile(r"^-\s+\*\*职责域\*\*[：:]\s*(\S+)")
    by_stage: dict[str, dict] = {}
    for path in sorted(root.glob("*.md")):
        stage_id = ""
        stage_name = ""
        named = re.fullmatch(r"spec_stage_(ST-\d+)", path.stem)
        if named:
            stage_id = named.group(1)
        current = None
        for line in L.read_lines(path):
            stripped = line.strip()
            sm = stage_head.match(stripped)
            if sm and L.heading_level(line) == 1:
                if current is not None:
                    L._close_card(current)
                stage_id = sm.group(1)
                stage_name = sm.group(2).strip()
                current = None
                continue
            cm = card_head.match(stripped)
            if cm:
                if current is not None:
                    L._close_card(current)
                if not stage_id:
                    current = None
                    continue
                stage = by_stage.setdefault(stage_id, {
                    "stage_id": stage_id, "name": stage_name, "features": [], "atoms": [],
                    "source_name": path.name,
                })
                if stage_name and not stage["name"]:
                    stage["name"] = stage_name
                current = {
                    "id": cm.group(1), "feature_id": "",
                    "name": (cm.group(2) or "").strip(),
                    "duty": "", "client_duty": "", "server_duty": "",
                }
                stage["atoms"].append(current)
                continue
            if current is None:
                continue
            if stripped.startswith("#"):
                L._close_card(current)
                current = None
                continue
            dm = duty_line.match(stripped)
            if dm and not current["duty"]:
                current["duty"] = dm.group(1).strip()
                continue
            side = L._RE_SIDE_DUTY.match(stripped)
            if side:
                key = "client_duty" if side.group(1) == "客户端职责" else "server_duty"
                if not current.get(key):
                    current[key] = side.group(2).strip()
        if current is not None:
            L._close_card(current)
    return {"module": mod.name, "stages": list(by_stage.values())}


def build_stage_index(mod: Path) -> dict:
    """按原卡生成阶段索引。"""
    data = _index_from_cards(mod)
    items = {}
    lines = source_line_maps(mod)
    stages: list[dict] = []
    for stage in data.get("stages") or []:
        stage_id = str(stage.get("stage_id") or "").strip()
        if not stage_id:
            continue
        name = str(stage.get("name") or "").strip()
        source_name = str(stage.get("source_name") or ("spec_stage_%s.md" % stage_id))
        src_path = mod / "brief/stages" / source_name
        features: list[dict] = []
        atoms_out: list[dict] = []
        for feature in stage.get("features") or []:
            fp_id = str(feature.get("id") or "")
            features.append({
                "id": fp_id,
                "name": str(feature.get("name") or ""),
                "line": lines["fps"].get(fp_id, 0),
                "atoms": [],
                "atom_count": 0,
                "design_atom_count": 0,
                "server_atom_count": 0,
            })
        feature_by_id = {f["id"]: f for f in features}
        for atom in stage.get("atoms") or []:
            atom_id = str(atom.get("id") or "")
            if not atom_id:
                continue
            item = items.get(atom_id) or {}
            fp_id = str(atom.get("feature_id") or item.get("fp_id") or "")
            duty = str(item.get("duty") or atom.get("duty") or "")
            client_duty = str(item.get("client_duty") or atom.get("client_duty") or "")
            # 客户端 0-stage 的设计范围只有 client/both；server 原子不进正文。
            # 职责域缺失且两侧职责也读不出来时保持空，不记成服务端。
            in_design = duty in DESIGN_DUTIES
            atom_out = {
                "id": atom_id,
                "name": str(atom.get("name") or item.get("title") or ""),
                "fp": fp_id,
                "duty": duty,
                "design": in_design,
                "client_duty": client_duty,
                "summary": str(item.get("summary") or ""),
                "cond": str(item.get("cond") or ""),
                "source_line": lines["atoms"].get(atom_id, 0),
            }
            atoms_out.append(atom_out)
            if fp_id in feature_by_id:
                feature_by_id[fp_id]["atoms"].append(atom_out["id"])
                feature_by_id[fp_id]["atom_count"] += 1
                if in_design:
                    feature_by_id[fp_id]["design_atom_count"] += 1
                elif duty == "server":
                    feature_by_id[fp_id]["server_atom_count"] += 1
        design_atoms = [a for a in atoms_out if a["design"]]
        stages.append({
            "id": stage_id,
            "name": name,
            "source_file": "brief/stages/" + source_name,
            "source_exists": src_path.is_file(),
            "output_file": "blueprint/client/stages/spec_stage_%s.md" % stage_id,
            "fp_count": len(features),
            "atom_count": len(atoms_out),
            "client_atom_count": len(design_atoms),
            "design_atom_count": len(design_atoms),
            "server_atom_count": sum(1 for a in atoms_out if a.get("duty") == "server"),
            "features": features,
            "atoms": atoms_out,
        })
    return {
        "version": 1,
        "module": mod.name,
        "source": {
            "cards": "brief/stages/*.md",
        },
        "stages": stages,
    }


_RE_ATOM_REQ = re.compile(rf"^###\s+`?({_CARD_ID})`?\s*(.*)$")


def _section(lines: list[str], keyword: str) -> list[str]:
    for i, line in enumerate(lines):
        if L.heading_level(line) == 2 and keyword in line:
            return _section_body(lines, i, 2)
    return []


_RE_FLOW_HEAD = re.compile(r"^###\s+流程\s*(\d+)?\s*[：:]\s*(.*)$")
_RE_NEW_FLOW = re.compile(r"^###\s+新增流程\s*(?:[：:]\s*(.*))?$")
_RE_ATOMS_LINE = re.compile(r"^对应原子[：:]\s*(.*)$")
_RE_CHANGE_LINE = re.compile(r"^变更[：:]\s*(.*)$")
_RE_CN_ASSIGN = re.compile(
    r"(?:gameData|xsFlow|xsConfig)\.[A-Za-z0-9_]+\s*=|(?:KW_|C_)[A-Za-z0-9_.]+\s*=")


def _atom_list(value: str) -> set[str]:
    return {x.strip() for x in re.split(r"[、,，]", value)
            if _RE_CARD_FULL.match(x.strip())}


def _parse_flow_blocks(lines: list[str]) -> list[dict]:
    flows: list[dict] = []
    cur: dict | None = None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        m = _RE_FLOW_HEAD.match(line)
        if m or _RE_NEW_FLOW.match(line):
            if m:
                name = m.group(2).strip()
                desc = ""
                if " — " in name:
                    name, desc = name.split(" — ", 1)
                    name, desc = name.strip(), desc.strip()
                cur = {"index": int(m.group(1) or len(flows) + 1), "name": name,
                       "desc": desc, "chinese": "", "program": "", "atoms": set(),
                       "diff": "", "changes": [], "unchanged": False}
            else:
                rest = (m.group(1) or "").strip()
                name, desc = rest, ""
                if " — " in rest:
                    name, desc = rest.split(" — ", 1)
                    name, desc = name.strip(), desc.strip()
                cur = {"index": len(flows) + 1, "name": name or "新增流程", "desc": desc,
                       "chinese": "", "program": "", "atoms": set(),
                       "diff": "", "how": "", "changes": [], "unchanged": False}
            flows.append(cur)
            continue
        if cur is None:
            continue
        if line.startswith("中文流程"):
            cur["chinese"] = line.split("：", 1)[1].strip() if "：" in line else ""
        elif line.startswith("程序调用"):
            cur["program"] = line.split("：", 1)[1].strip() if "：" in line else ""
        elif line == "不变":
            cur["unchanged"] = True
        elif line.startswith("差异"):
            cur["diff"] = line.split("：", 1)[1].strip() if "：" in line else ""
        elif line.startswith("怎么做"):
            cur["how"] = line.split("：", 1)[1].strip() if "：" in line else ""
        elif line.startswith("对应原子"):
            m2 = _RE_ATOMS_LINE.match(line)
            if m2:
                cur["atoms"] |= _atom_list(m2.group(1))
        elif line.startswith("变更"):
            m2 = _RE_CHANGE_LINE.match(line)
            if m2:
                current = None
                for item in re.split(r"[；;]", m2.group(1)):
                    item = item.strip()
                    if not item:
                        continue
                    if "->" in item:
                        left, right = item.split("->", 1)
                        current = {"module": left.strip(),
                                   "target": right.strip(" ；;，,"), "marker": ""}
                        cur["changes"].append(current)
                    elif current is not None:
                        marker = next((mk for mk in ("沿用", "新增步骤", "修改步骤", "删除步骤", "缺口")
                                       if mk in item), "")
                        if marker:
                            current["marker"] = marker
                        else:
                            current["target"] = (current["target"] + "；" + item).strip("；")
    return flows


_RE_TABLE_ROW = re.compile(r"^\|(.+)\|\s*$")
_ATOM_TABLE_FIELDS = ("触发条件", "客户端交互", "限制禁止", "异常重连", "职责域", "验收", "变更")
# 表现卡追加进「客户端交互」的原槽。映射已在 0-stage 规则写明，这里只转写。
_DISPLAY_SLOTS = {"V": ("位置", "文案格式"), "A": ("位置", "画面"), "I": ("控件",)}
_TRIGGER_SLOTS = {
    "V": ("出现条件",),
    "A": ("起播",),
    "I": ("触发",),
    "T": ("起点",),
    "R": ("触发",),
    "P": ("入账时点",),
}
_TRIGGER_FALLBACK = ("触发", "起点", "出现条件", "起播", "入账时点")
_FORBID_SLOTS = ("否则", "不出现", "禁止", "不计入")
# 验收格优先用这些原槽的正文；结果、结束改为追加，避免有验收时被丢掉。
_ACCEPT_SLOTS = ("验收", "文案格式", "画面", "反馈文案")
# 已定映射：非空则追加到对应格，槽名作前缀，不替换已有句子。
_TRIGGER_EXTRA = ("条件",)
_INTERACTION_EXTRA = (
    "允许", "同次其余操作", "反馈文案", "步骤", "中断", "保持到",
    "例子", "顺序", "播完进入", "展示用哪一份数",
)
_RECOVER_EXTRA = ("清除", "重置", "小局开始")
_ACCEPT_EXTRA = (
    "结果", "结束",
    "键", "写入", "生效", "初值", "加一", "读取",
    "取档键", "表", "表里没有的档", "多档同时",
    "输入", "公式", "分配顺序", "一笔怎么分", "余额用尽",
)
# 这些原槽的正文必须出现在原子需求六格里。位置、文案格式另查「客户端交互」。
_REQUIREMENT_BODY_SLOTS = _TRIGGER_EXTRA + _INTERACTION_EXTRA + _FORBID_SLOTS + _RECOVER_EXTRA + _ACCEPT_EXTRA + ("画面", "控件")
_CHAIN_ATTRS = ("新增", "基座")
_MERGE_MODES = ("stacked-listen", "rename", "merge-body", "overload-extend", "add-new", "replace-declared")
_ASSERTION_TYPES = (
    "symbol_exists", "member_exists", "field_write", "event_dispatch", "event_listen",
    "cmd_register", "call_edge", "token_contains", "not_contains", "value_equals",
    "preserve_baseline", "preserve_guard",
)
_ASSERTION_TABLE_HEAD = ("断言 ID", "步骤", "类型", "目标", "期望", "验证方式", "证据")
_SERVER_RESULT_MARKERS = (
    "无独立客户端交互", "只按服务端结果展示", "不采集", "不上送",
    "不本地判定", "不本地计算", "只按服务端结果渲染",
)
_STATE_NAME_RE = re.compile(r"(?i)(triggered|settled|ended|wait|pending|finished)$")


_CODE_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*|\d+")
_TOKEN_ASSERTION_KINDS = (
    "token_contains", "contains_all", "body_contains", "not_contains",
    "preserve_baseline", "preserve_guard",
)
_PROSE_VALUE_RE = re.compile(r"方法体|派发|写入|组装|绑定|调 |并")


def _is_code_token(value: str) -> bool:
    """标识符或整数。中文句子、空格、`fans[].name` 这类路径都不是。"""
    text = str(value or "").strip().strip("`")
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        text = text[1:-1].strip()
    if not text or re.search(r"[\u4e00-\u9fff\s]", text):
        return False
    return bool(re.fullmatch(_CODE_TOKEN_RE, text))


def _is_value_literal(value: str) -> bool:
    """value_equals 允许短字面量（含中文文案），拒绝行为句。"""
    text = str(value or "").strip().strip("`")
    if not text or len(text) > 40 or _PROSE_VALUE_RE.search(text):
        return False
    if re.search(r"\s", text):
        return False
    return True


def _assertion_payload(assertion: dict) -> tuple | None:
    """同一目标上可重复检测的结构化载荷。纯存在性断言不参与。"""
    kind = str(assertion.get("kind") or "")
    if kind in ("symbol_exists", "member_exists"):
        return None
    target = str(assertion.get("target") or "").strip()
    events = tuple(str(x).strip() for x in (assertion.get("events") or []) if str(x).strip())
    tokens = tuple(str(x).strip() for x in (assertion.get("tokens") or []) if str(x).strip())
    parts = (
        str(assertion.get("callee") or "").strip(),
        events,
        str(assertion.get("field") or "").strip(),
        str(assertion.get("source") or "").strip(),
        str(assertion.get("cmd") or "").strip(),
        "" if assertion.get("value") is None else str(assertion.get("value")).strip(),
        tokens,
    )
    if not any(parts):
        return None
    return (target, kind, parts)


def _clean_assertion_value(value: str) -> str:
    return str(value or "").replace("`", "").strip()


def _split_assertion_list(value: str) -> list[str]:
    text = _clean_assertion_value(value)
    if not text or text in ("无", "—", "-", "无。"):
        return []
    out = []
    for item in re.split(r"[、,，/；;]", text):
        item = _clean_assertion_value(item)
        if item and item not in ("无", "—", "-"):
            out.append(item)
    return out


def _parse_assertion_section(lines: list[str]) -> dict:
    """解析 #### 断言与依赖：合并策略/监听事件/blocked_by/依赖符号 + 断言表。"""
    out = {
        "merge_mode": "",
        "events": [],
        "blocked_by": [],
        "depends_on": [],
        "code_assertions": [],
    }
    table_lines: list[str] = []
    for raw in lines:
        line = raw.strip()
        m = re.match(r"^-\s*(合并策略|监听事件|blocked_by|依赖符号)\s*[：:]\s*(.*)$", line, re.I)
        if m:
            key = m.group(1)
            value = _clean_assertion_value(m.group(2))
            if key == "合并策略":
                out["merge_mode"] = "" if value in ("无", "—", "-") else value
            elif key == "监听事件":
                out["events"] = _split_assertion_list(value)
            elif key.lower() == "blocked_by":
                out["blocked_by"] = _split_assertion_list(value)
            else:
                out["depends_on"] = _split_assertion_list(value)
            continue
        if line.startswith("|"):
            table_lines.append(line)
    header_seen = False
    for line in table_lines:
        cells = _table_cells(line)
        if not cells:
            continue
        if not header_seen:
            if _clean_assertion_value(cells[0]) in ("断言ID", "断言 ID"):
                header_seen = True
            continue
        if cells[0].startswith("---") or _clean_assertion_value(cells[0]) in ("-", "—"):
            continue
        if len(cells) < 7:
            continue
        out["code_assertions"].append({
            "id": _clean_assertion_value(cells[0]),
            "step": _clean_assertion_value(cells[1]),
            "kind": _clean_assertion_value(cells[2]),
            "target": _clean_assertion_value(cells[3]),
            "expect": _clean_assertion_value(cells[4]),
            "verify": _clean_assertion_value(cells[5]),
            "evidence": _clean_assertion_value(cells[6]),
        })
    return out


def _first_yaml_block(lines: list[str]) -> dict:
    """取 #### 机器契约 下第一个 yaml fenced block。"""
    in_block = False
    buf: list[str] = []
    for raw in lines:
        text = raw.strip()
        if text.startswith("```"):
            if not in_block:
                lang = text[3:].strip().lower()
                if lang in ("yaml", "yml", ""):
                    in_block = True
                    buf = []
                continue
            if in_block:
                if yaml is None:
                    return {}
                try:
                    data = yaml.safe_load("\n".join(buf))
                except Exception:
                    return {}
                return data if isinstance(data, dict) else {}
        elif in_block:
            buf.append(raw)
    return {}


def _contract_target(value: Any) -> dict:
    if isinstance(value, dict):
        return {
            "file": str(value.get("file") or "").strip(),
            "symbol": str(value.get("symbol") or "").strip(),
        }
    refs = L.parse_target_refs(str(value or ""))
    if not refs:
        return {"file": "", "symbol": ""}
    first = refs[0]
    return {
        "file": str(first.get("file_raw") or "").strip(),
        "symbol": str(first.get("symbol") or "").strip(),
    }


def _parse_contract_block(lines: list[str]) -> dict:
    """解析机器契约块。

    结构：
      contract_version: 1
      steps:
        - step: 3
          category: interaction
          target: {file: ..., symbol: ...}
          action: edit
          change: override-baseline
          current_state: baseline
          owner: shared
          guard: ...
          merge_mode: stacked-listen
          events: [...]
          field_writes: [...]
          dependencies: [...]
          blocked_by: [...]
          how: ...
          assertions: [...]
    """
    data = _first_yaml_block(lines)
    if not data:
        return {}
    raw_steps = data.get("steps")
    if not isinstance(raw_steps, list):
        return {"error": "steps_not_list", "contract_version": data.get("contract_version")}
    steps: list[dict] = []
    assertions: list[dict] = []
    for idx, raw in enumerate(raw_steps, 1):
        if not isinstance(raw, dict):
            continue
        step = {
            "step": str(raw.get("step") or idx),
            "category": str(raw.get("category") or "").strip(),
            "target": _contract_target(raw.get("target")),
            "action": str(raw.get("action") or "").strip(),
            "change": str(raw.get("change") or "").strip(),
            "current_state": str(raw.get("current_state") or "").strip(),
            "owner": str(raw.get("owner") or "").strip(),
            "guard": str(raw.get("guard") or "").strip(),
            "merge_mode": str(raw.get("merge_mode") or "").strip(),
            "events": [str(x) for x in (raw.get("events") or []) if str(x).strip()],
            "field_writes": [x for x in (raw.get("field_writes") or []) if isinstance(x, dict)],
            "dependencies": [str(x) for x in (raw.get("dependencies") or []) if str(x).strip()],
            "blocked_by": [str(x) for x in (raw.get("blocked_by") or []) if str(x).strip()],
            "how": str(raw.get("how") or raw.get("behavior") or "").strip(),
            "assertions": [],
        }
        for item in raw.get("assertions") or []:
            if not isinstance(item, dict):
                continue
            assertion = dict(item)
            assertion.setdefault("step", step["step"])
            step["assertions"].append(assertion)
            assertions.append(assertion)
        steps.append(step)
    return {
        "contract_version": int(data.get("contract_version") or 1),
        "source_sha256": str(data.get("source_sha256") or ""),
        "steps": steps,
        "assertions": assertions,
    }


def _assertion_gaps(path_name: str, atom_id: str, atom: dict) -> list[dict]:
    """旧版断言表校验（断言版本 1）。"""
    gaps: list[dict] = []
    merge_mode = (atom.get("merge_mode") or "").strip()
    events = atom.get("events") or []
    if merge_mode and merge_mode not in _MERGE_MODES:
        gaps.append(_gap("stage_merge_mode_invalid",
                         "%s %s 合并策略=%s" % (path_name, atom_id, merge_mode)))
    if merge_mode == "stacked-listen":
        if len(events) < 2:
            gaps.append(_gap("stage_merge_events_missing",
                             "%s %s stacked-listen 至少需要 2 个事件" % (path_name, atom_id)))
        if len(set(events)) != len(events):
            gaps.append(_gap("stage_merge_events_duplicate",
                             "%s %s stacked-listen 事件重复" % (path_name, atom_id)))
    if merge_mode == "rename" and not events:
        gaps.append(_gap("stage_merge_events_missing",
                         "%s %s rename 缺监听事件" % (path_name, atom_id)))
    for item in atom.get("blocked_by") or []:
        if item and item != "contract" and not _RE_CARD_FULL.match(item):
            gaps.append(_gap("stage_blocked_by_invalid",
                             "%s %s blocked_by=%s" % (path_name, atom_id, item)))
    return gaps


def _assertion_gaps_v2(path_name: str, atom_id: str, atom: dict) -> list[dict]:
    """客户端不再校验断言表或契约里的 assertions。"""
    return []


def duplicate_assertion_gaps(rows: list[tuple[str, str, dict]]) -> list[dict]:
    """同一目标、同一类型、同一结构化载荷只许出现一次。"""
    seen: dict[tuple, str] = {}
    gaps: list[dict] = []
    for path_name, atom_id, assertion in rows:
        sig = _assertion_payload(assertion)
        if not sig:
            continue
        aid = str(assertion.get("id") or "")
        prev = seen.get(sig)
        if prev:
            gaps.append(_gap(
                "stage_assertion_duplicate",
                "%s %s %s 与 %s 重复检查 %s %s" % (path_name, atom_id, aid, prev, sig[1], sig[0])))
            continue
        seen[sig] = "%s %s" % (path_name, aid)
    return gaps


def _stage_assertion_version(lines: list[str]) -> int:
    for line in lines:
        m = re.search(r"断言版本\s*[：:]\s*(\d+)", line)
        if m:
            return int(m.group(1))
    return 0


def _table_cells(line: str):
    m = _RE_TABLE_ROW.match(line.strip())
    if not m:
        return None
    return [c.strip() for c in m.group(1).split("|")]


def _atom_subsections(body: str) -> dict:
    out: dict[str, list[str]] = {}
    cur = ""
    buf: list[str] = []
    for line in body.splitlines():
        m = re.match(r"^####\s+(.+)$", line.strip())
        if m:
            if cur:
                out[cur] = buf
            cur = m.group(1).strip()
            buf = []
        elif cur:
            buf.append(line)
    if cur:
        out[cur] = buf
    return out


def _parse_atom_stage(lines: list[str], use_contract: bool = True) -> tuple[dict, list[str]]:
    """解析原子型 stage：原子需求表 / 实现方式 / 链路表。"""
    atoms: dict[str, dict] = {}
    order: list[str] = []
    text = "\n".join(lines)
    for block in re.split(r"^###\s+", text, flags=re.M)[1:]:
        head, _, body = block.partition("\n")
        m = re.match(rf"`({_CARD_ID})`\s*(.*)$", head.strip())
        if not m:
            continue
        atom_id, title = m.group(1), m.group(2).strip()
        change_flag = ""
        fm = re.search(r"〔(无改动|有改动：\d+)〕\s*$", title)
        if fm:
            change_flag = fm.group(1)
            title = title[:fm.start()].strip()
        sub = _atom_subsections(body)
        fields: dict[str, str] = {}
        for line in sub.get("原子需求") or []:
            cells = _table_cells(line)
            if not cells or len(cells) < 2:
                continue
            if cells[0] in ("字段", "---", "-") or cells[0].startswith("-"):
                continue
            fields[cells[0]] = cells[1]
        how: list[str] = []
        for line in sub.get("实现方式") or []:
            text_line = line.strip()
            if text_line.startswith("-"):
                text_line = text_line[1:].strip()
            if text_line:
                how.append(text_line)
        chain: list[dict] = []
        for line in sub.get("链路") or []:
            cells = _table_cells(line)
            if not cells or len(cells) < 5:
                continue
            if cells[0] in ("步骤", "---", "-") or cells[0].startswith("-"):
                continue
            if len(cells) >= 6:
                modules, program, behavior, attr = cells[2], cells[3], cells[4], cells[5]
            else:
                modules, program, behavior, attr = "", cells[2], cells[3], cells[4]
            chain.append({"step": cells[0], "trigger": cells[1],
                          "program": program, "behavior": behavior,
                          "modules": modules, "attr": attr})
        requirement = " ".join("%s：%s" % (k, v) for k, v in fields.items())
        assertions = _parse_assertion_section(sub.get("断言与依赖") or [])
        contract = _parse_contract_block(sub.get("机器契约") or []) if use_contract else {}
        contract_steps = contract.get("steps") or []
        contract_assertions = contract.get("assertions") or []
        contract_events: list[str] = []
        contract_depends: list[str] = []
        contract_blocked: list[str] = []
        contract_merge = ""
        for step in contract_steps:
            for event in step.get("events") or []:
                if event not in contract_events:
                    contract_events.append(event)
            for dep in step.get("dependencies") or []:
                if dep not in contract_depends:
                    contract_depends.append(dep)
            for dep in step.get("blocked_by") or []:
                if dep not in contract_blocked:
                    contract_blocked.append(dep)
            if step.get("merge_mode") and not contract_merge:
                contract_merge = step.get("merge_mode") or ""
        atoms[atom_id] = {
            "id": atom_id, "title": title, "requirement": requirement,
            "fields": fields, "how": how, "chain": chain,
            "change_flag": change_flag,
            "base_flow": [], "delta_flow": [],
            "merge_mode": contract_merge or assertions["merge_mode"],
            "events": contract_events or assertions["events"],
            "blocked_by": contract_blocked or assertions["blocked_by"],
            "depends_on": contract_depends or assertions["depends_on"],
            "code_assertions": contract_assertions or assertions["code_assertions"],
            # 人工在 `#### 断言与依赖` 表里写的原始断言；contract 生成必须读它，
            # 否则第二次 --write 会把已结构化字段（tokens/events）降级掉。
            "table_assertions": assertions["code_assertions"],
            "contract_version": contract.get("contract_version") or 0,
            "contract_source_sha256": contract.get("source_sha256") or "",
            "contract_steps": contract_steps,
            "contract_error": contract.get("error") or "",
        }
        order.append(atom_id)
    return atoms, order


def _segment_module(seg: str) -> str:
    """按类/方法路径判断单个链路段所属模块：ui 仅 FGUI 资源，客户端代码归 interaction。"""
    p = (seg or "").lower().strip()
    if not p or p.startswith("无（"):
        return "none"
    if ".xml" in p or "fgui" in p or "ui://" in p:
        return "ui"
    if "cmd." in p or p.endswith("cmd") or ".dealdata" in p or "gamecmd/" in p:
        return "cmd"
    if "gamedata" in p or "/data/" in p:
        return "game-data"
    if "define" in p or "/config/" in p:
        return "define"
    if "protocol" in p or ".proto" in p or "xyid" in p:
        return "protocol"
    if any(t in p for t in ("view", "comp", "panel", "handcards", "controller", "playercard", "item")):
        return "interaction"
    if any(t in p for t in (".on", "onbtn", "playmah", "send", "apply", "clear",
                            "set", "show", "hide", "update", "refresh", "reset", "recover")):
        return "interaction"
    return "none"


def _contract_marker(step: dict) -> str:
    change = str(step.get("change") or "")
    action = str(step.get("action") or "")
    if change == "add" or action == "create":
        return "新增步骤"
    if change in ("modify", "override-baseline") or action == "edit":
        return "修改步骤"
    if change == "delete" or action == "delete":
        return "删除步骤"
    if change in ("no-change-baseline", "no-change-extension") or action == "no-change":
        return "沿用"
    return "缺口"


def _contract_flow(atom_id: str, atom: dict, step: dict, idx: int) -> dict:
    target = step.get("target") or {}
    file = str(target.get("file") or "").strip()
    symbol = str(target.get("symbol") or "").strip()
    display = ("%s#%s" % (file, symbol)) if file and symbol else symbol
    category = str(step.get("category") or "").strip()
    modules = [m.strip() for m in re.split(r"[、,，/]", category) if m.strip()]
    if not modules:
        modules = [_segment_module(symbol)]
    marker = _contract_marker(step)
    changes = [{
        "module": module,
        "target": display,
        "target_ref": {"file": file, "symbol": symbol},
        "marker": marker,
    } for module in modules]
    how = str(step.get("how") or "").strip()
    return {
        "index": idx,
        "name": str(step.get("step") or "") or atom.get("title") or "",
        "desc": "",
        "chinese": how,
        "program": display,
        "atoms": {atom_id},
        "diff": how,
        "how": how,
        "changes": changes,
        "unchanged": marker == "沿用",
        "merge_mode": str(step.get("merge_mode") or ""),
        "events": list(step.get("events") or []),
        "blocked_by": list(step.get("blocked_by") or atom.get("blocked_by") or []),
        "depends_on": list(step.get("dependencies") or atom.get("depends_on") or []),
        "code_assertion_ids": [],
        "field_writes": list(step.get("field_writes") or []),
    }


def _synthesize_flows(atoms: dict) -> tuple[list[dict], list[dict]]:
    """把原子链路还原成 base_flow / delta_flow，兼容原有 change-set 构建。

    有机器契约的原子：base_flow 仍来自人读链路，delta_flow 只来自 contract steps。
    没有机器契约的原子：沿用旧的六列表解析。
    """
    base_flow: list[dict] = []
    delta_flow: list[dict] = []
    idx = 0
    for atom_id, atom in atoms.items():
        listener_targets = {
            a.get("target") for a in (atom.get("code_assertions") or [])
            if a.get("kind") == "event_listen"
            and a.get("target")
        }
        contract_steps = atom.get("contract_steps") or []
        for row in atom.get("chain") or []:
            idx += 1
            program = row.get("program") or ""
            is_listener = any(
                program == target or program.startswith(target + "->") or target in program
                for target in listener_targets
            )
            flow = {
                "index": idx, "name": row.get("trigger") or "", "desc": "",
                "chinese": row.get("behavior") or "", "program": program,
                "atoms": {atom_id}, "diff": "", "how": "",
                "changes": [], "unchanged": False,
                "merge_mode": (atom.get("merge_mode") or "") if is_listener else "",
                "events": list(atom.get("events") or []) if is_listener else [],
                "blocked_by": list(atom.get("blocked_by") or []),
                "depends_on": list(atom.get("depends_on") or []),
                "code_assertion_ids": [],
            }
            atom["base_flow"].append(flow)
            base_flow.append(flow)
            if contract_steps:
                continue
            if row.get("attr") != "新增":
                continue
            delta = dict(flow)
            delta["diff"] = row.get("behavior") or ""
            delta["how"] = row.get("behavior") or ""
            delta["changes"] = []
            marker = "新增步骤" if ("xml" in (row.get("program") or "").lower()
                                    or "fgui" in (row.get("program") or "").lower()
                                    or "新增" in (row.get("behavior") or "")) else "修改步骤"
            row_mods = {m.strip() for m in re.split(r"[、,，/]", row.get("modules") or "") if m.strip()}
            segs = [s.strip() for s in re.split(r"\s*->\s*", row.get("program") or "")
                    if s.strip() and not s.strip().startswith("无（")]
            for seg in segs:
                seg_mod = _segment_module(seg)
                if seg_mod in row_mods:
                    mods = {seg_mod}
                elif row_mods:
                    mods = row_mods if seg_mod == "none" else {seg_mod}
                else:
                    mods = {seg_mod} if seg_mod != "none" else {"none"}
                for mod in mods:
                    delta["changes"].append({"module": mod, "target": seg, "marker": marker})
            if delta["changes"]:
                delta_flow.append(delta)
                atom["delta_flow"].append(delta)
        if contract_steps:
            for step in contract_steps:
                idx += 1
                delta = _contract_flow(atom_id, atom, step, idx)
                if delta.get("unchanged") or not delta.get("changes"):
                    continue
                delta_flow.append(delta)
                atom["delta_flow"].append(delta)
    return base_flow, delta_flow


def atom_design_hash(path: Path, atom_id: str) -> str:
    """原子设计内容（标题/需求/实现/断言/链路，排除机器契约）的稳定哈希。"""
    text = L.read_text(path)
    m = re.search(r"(?ms)^###\s+`?%s`?.*?(?=^###\s|^##\s|\Z)" % re.escape(atom_id), text)
    if not m:
        return ""
    block = m.group(0)
    block = re.sub(r"(?ms)^#### 机器契约\s*\n.*?(?=^#### |\Z)", "", block)
    block = block.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip() + "\n"
    return hashlib.sha256(block.encode("utf-8")).hexdigest()


def parse_stage_file(path: Path, use_contract: bool = True) -> dict:
    """解析 stage 文件：兼容旧三段式与原子型；use_contract=False 时忽略机器契约。"""
    lines = L.read_lines(path)
    stage_id = ""
    title = ""
    for line in lines:
        if not title and line.startswith("# "):
            title = line[2:].strip()
        m = _RE_STAGE_ID.search(line)
        if m:
            stage_id = m.group(1)
            break
    if not stage_id:
        m = re.search(r"(ST-\d+)", path.stem)
        stage_id = m.group(1) if m else ""

    if any(line.strip() == "#### 原子需求" for line in lines):
        atoms, _order = _parse_atom_stage(lines, use_contract)
        base_flow, delta_flow = _synthesize_flows(atoms)
        header_changed: set[str] = set()
        for line in lines:
            text = line.strip()
            if text.startswith("> 有改动原子："):
                header_changed = set(re.findall(rf"`({_CARD_ID})`", text))
                break
            if re.match(r"^> 本阶段 \d+ 个原子均无改动。$", text) or text == "> 本阶段无原子项。":
                header_changed = set()
                break
        return {
            "stage_id": stage_id,
            "title": title,
            "coverage": [],
            "atoms": atoms,
            "base_flow": base_flow,
            "delta_flow": delta_flow,
            "format": "atom",
            "header_changed": header_changed,
            "assertion_version": _stage_assertion_version(lines),
        }

    req_body = _section(lines, "原子需求")
    atoms: dict[str, dict] = {}
    current = ""
    body: list[str] = []

    def flush() -> None:
        nonlocal current, body
        if current:
            req_lines = [x.strip().lstrip("-").strip() for x in body if x.strip()]
            atoms[current]["requirement"] = " ".join(req_lines)
        current = ""
        body = []

    for line in req_body:
        m = _RE_ATOM_REQ.match(line)
        if m:
            flush()
            current = m.group(1)
            atoms[current] = {"id": current, "title": m.group(2).strip(),
                              "requirement": "", "base_flow": [], "delta_flow": []}
            continue
        if current:
            if L.heading_level(line) and L.heading_level(line) <= 3:
                flush()
            else:
                body.append(line)
    flush()

    base_flow = _parse_flow_blocks(_section(lines, "基座流程"))
    delta_flow = _parse_flow_blocks(_section(lines, "需求流程"))
    for atom_id, atom in atoms.items():
        atom["base_flow"] = [flow for flow in base_flow if atom_id in flow["atoms"]]
        atom["delta_flow"] = [flow for flow in delta_flow if atom_id in flow["atoms"]]
    return {
        "stage_id": stage_id,
        "title": title,
        "coverage": [],
        "atoms": atoms,
        "base_flow": base_flow,
        "delta_flow": delta_flow,
        "format": "flow",
        "assertion_version": _stage_assertion_version(lines),
    }


def _gap(kind: str, detail: str) -> dict:
    return {"kind": kind, "detail": detail}


def _real_changes(flow: dict) -> list[dict]:
    return [c for c in (flow.get("changes") or [])
            if c.get("marker") in ("新增步骤", "修改步骤", "删除步骤", "缺口")]


def changed_atoms(mod: Path) -> set[str]:
    """从 stage 需求流程中提取有新增/修改/删除步骤的原子标签。"""
    out: set[str] = set()
    for path in sorted(stage_dir(mod).glob("spec_stage_*.md")):
        parsed = parse_stage_file(path)
        for flow in parsed.get("delta_flow") or []:
            if flow.get("unchanged"):
                continue
            if _real_changes(flow):
                out.update(flow.get("atoms") or set())
    return out


STAGE_MODULES = ("define", "game-data", "protocol", "ui", "cmd", "interaction")
FILTER_DIR_NAME = "stages/by_module"


def filter_dir(mod: Path) -> Path:
    return runtime_dir(mod) / FILTER_DIR_NAME


def _now() -> str:
    from datetime import datetime
    return datetime.now().isoformat(timespec="seconds")


def _filter_cell(value: Any) -> str:
    text = str(value or "").replace("|", "／").replace("\n", " ").strip()
    return text or "—"


def _row_modules(row: dict) -> set[str]:
    return {m.strip() for m in re.split(r"[、,，/]", row.get("modules") or "") if m.strip()}


def _stage_meta(mod: Path) -> tuple[dict, dict]:
    index = build_stage_index(mod)
    stages = {s["id"]: s for s in index.get("stages") or []}
    atoms = {a["id"]: a for s in index.get("stages") or [] for a in s.get("atoms") or []}
    return stages, atoms


def filter_stage_view(mod: Path, module: str) -> dict:
    """单模块过滤视图：只含有改动原子 + 归属=新增 + 分类含本模块的链路行。"""
    if module not in STAGE_MODULES:
        raise ValueError("unknown module: %s" % module)
    stages_meta, atoms_meta = _stage_meta(mod)
    out_stages: list[dict] = []
    total_atoms = 0
    total_rows = 0
    for path in sorted(stage_dir(mod).glob("spec_stage_*.md")):
        parsed = parse_stage_file(path)
        sid = parsed.get("stage_id") or path.stem
        stage_name = ((stages_meta.get(sid) or {}).get("name")
                      or parsed.get("title") or sid)
        atoms_out: list[dict] = []
        if parsed.get("format") == "atom":
            for atom_id, atom in (parsed.get("atoms") or {}).items():
                if not (atom.get("change_flag") or "").startswith("有改动"):
                    continue
                rows = []
                for row in atom.get("chain") or []:
                    if row.get("attr") != "新增":
                        continue
                    if module not in _row_modules(row):
                        continue
                    rows.append({
                        "step": str(row.get("step") or ""),
                        "trigger": row.get("trigger") or "",
                        "category": row.get("modules") or "",
                        "program": row.get("program") or "",
                        "behavior": row.get("behavior") or "",
                        "attr": row.get("attr") or "",
                    })
                if not rows:
                    continue
                meta = atoms_meta.get(atom_id) or {}
                atoms_out.append({
                    "atom": atom_id,
                    "title": atom.get("title") or "",
                    "fp": meta.get("fp") or "",
                    "change_flag": atom.get("change_flag") or "",
                    "requirement": dict(atom.get("fields") or {}),
                    "how": list(atom.get("how") or []),
                    "merge_mode": atom.get("merge_mode") or "",
                    "events": list(atom.get("events") or []),
                    "blocked_by": list(atom.get("blocked_by") or []),
                    "depends_on": list(atom.get("depends_on") or []),
                    "code_assertions": list(atom.get("code_assertions") or []),
                    "rows": rows,
                })
                total_atoms += 1
                total_rows += len(rows)
        else:
            by_atom: dict[str, list] = {}
            for flow in parsed.get("delta_flow") or []:
                if flow.get("unchanged"):
                    continue
                if not any(c.get("module") == module for c in _real_changes(flow)):
                    continue
                for atom_id in flow.get("atoms") or set():
                    by_atom.setdefault(atom_id, []).append(flow)
            for atom_id, flows in by_atom.items():
                rows = []
                for flow in flows:
                    if not any(c.get("module") == module for c in _real_changes(flow)):
                        continue
                    rows.append({
                        "step": str(flow.get("index") or ""),
                        "trigger": flow.get("name") or "",
                        "category": module,
                        "program": flow.get("program") or "",
                        "behavior": flow.get("how") or flow.get("chinese") or "",
                        "attr": "新增",
                    })
                if not rows:
                    continue
                meta = atoms_meta.get(atom_id) or {}
                atoms_out.append({
                    "atom": atom_id,
                    "title": meta.get("name") or "",
                    "fp": meta.get("fp") or "",
                    "change_flag": "有改动：%d" % len(rows),
                    "requirement": {"需求": ((parsed.get("atoms", {}).get(atom_id) or {}).get("requirement") or "")},
                    "how": [rows[0]["behavior"]] if rows else [],
                    "merge_mode": (flows[0].get("merge_mode") if flows else "") or "",
                    "events": list((flows[0].get("events") if flows else []) or []),
                    "blocked_by": list((flows[0].get("blocked_by") if flows else []) or []),
                    "depends_on": list((flows[0].get("depends_on") if flows else []) or []),
                    "code_assertions": [],
                    "rows": rows,
                })
                total_atoms += 1
                total_rows += len(rows)
        if atoms_out:
            out_stages.append({"stage": sid, "stage_name": stage_name, "atoms": atoms_out})
    return {
        "version": 1,
        "module_dir": mod.name,
        "target_module": module,
        "stage_input_hash": _output_hash(mod),
        "generated_at": _now(),
        "counts": {"stages": len(out_stages), "atoms": total_atoms, "rows": total_rows},
        "stages": out_stages,
    }


def _render_filter_md(data: dict) -> str:
    lines = ["# %s 模块 stage 过滤产物" % data["target_module"], "",
             "> 输入 stage 哈希：`%s`" % data["stage_input_hash"],
             "> 有改动原子：%d ｜ 链路行：%d ｜ 生成时间：%s"
             % (data["counts"]["atoms"], data["counts"]["rows"], data["generated_at"]), ""]
    if not data.get("stages"):
        lines += ["> 本次无新增内容。", ""]
        return "\n".join(lines)
    for stage in data["stages"]:
        lines += ["## %s %s" % (stage["stage"], stage["stage_name"]), ""]
        for atom in stage["atoms"]:
            lines += ["### `%s` %s〔%s〕" % (atom["atom"], atom["title"], atom["change_flag"]), "",
                      "#### 原子需求", "", "| 字段 | 内容 |", "| --- | --- |"]
            requirement = atom.get("requirement") or {}
            for key in ("变更", "触发条件", "客户端交互", "限制禁止", "异常重连", "职责域", "验收"):
                if key in requirement:
                    lines.append("| %s | %s |" % (key, _filter_cell(requirement[key])))
            lines += ["", "#### 实现方式", ""]
            for bullet in atom.get("how") or []:
                lines.append("- %s" % bullet)
            lines += ["", "#### 断言与依赖", ""]
            lines.append("- 合并策略：%s" % (atom.get("merge_mode") or "无"))
            lines.append("- 监听事件：%s" % ("、".join(atom.get("events") or []) or "无"))
            lines.append("- blocked_by：%s" % ("、".join(atom.get("blocked_by") or []) or "无"))
            lines.append("- 依赖符号：%s" % ("、".join(atom.get("depends_on") or []) or "无"))
            assertions = atom.get("code_assertions") or []
            if assertions:
                lines += ["", "| 断言 ID | 步骤 | 类型 | 目标 | 期望 | 验证方式 | 证据 |",
                          "| --- | --- | --- | --- | --- | --- | --- |"]
                for assertion in assertions:
                    lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                        _filter_cell(assertion.get("id")), _filter_cell(assertion.get("step")),
                        _filter_cell(assertion.get("kind")), _filter_cell(assertion.get("target")),
                        _filter_cell(assertion.get("expect")), _filter_cell(assertion.get("verify")),
                        _filter_cell(assertion.get("evidence"))))
            lines += ["", "#### 本模块链路", "",
                      "| 步骤 | 触发/消息 | 分类 | 类/方法 | 行为 | 归属（新增/基座） |",
                      "| --- | --- | --- | --- | --- | --- |"]
            for row in atom.get("rows") or []:
                lines.append("| %s | %s | %s | %s | %s | %s |" % (
                    _filter_cell(row.get("step")), _filter_cell(row.get("trigger")),
                    _filter_cell(row.get("category")), _filter_cell(row.get("program")),
                    _filter_cell(row.get("behavior")), _filter_cell(row.get("attr"))))
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_module_filter(mod: Path, module: str) -> tuple[Path, Path, dict]:
    data = filter_stage_view(mod, module)
    out_dir = filter_dir(mod)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / ("%s.json" % module)
    md_path = out_dir / ("%s.md" % module)
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8", newline="\n")
    md_path.write_text(_render_filter_md(data), encoding="utf-8", newline="\n")
    return json_path, md_path, data


def write_all_module_filters(mod: Path) -> dict:
    stage_hash = _output_hash(mod)
    payload = {
        "version": 1,
        "module_dir": mod.name,
        "stage_input_hash": stage_hash,
        "generated_at": _now(),
        "modules": {},
    }
    for module in STAGE_MODULES:
        json_path, md_path, data = write_module_filter(mod, module)
        payload["modules"][module] = {
            "json": str(json_path.relative_to(mod)),
            "md": str(md_path.relative_to(mod)),
            "json_hash": _file_hash(json_path),
            "md_hash": _file_hash(md_path),
            "counts": data["counts"],
        }
    req_path = filter_dir(mod) / "interaction-requirements.md"
    req_path.write_text(render_interaction_requirements(mod), encoding="utf-8", newline="\n")
    payload["requirements"] = {
        "md": str(req_path.relative_to(mod)),
        "md_hash": _file_hash(req_path),
    }
    path = filter_dir(mod) / ".filter-done"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")
    return payload


def verify_module_filters(mod: Path, module: Optional[str] = None) -> tuple[bool, str]:
    stage_hash = _output_hash(mod)
    if module:
        if module not in STAGE_MODULES:
            return False, "unknown module %s" % module
        json_path = filter_dir(mod) / ("%s.json" % module)
        md_path = filter_dir(mod) / ("%s.md" % module)
        if not json_path.is_file() or not md_path.is_file():
            return False, "缺 %s 的过滤产物" % module
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return False, "无法解析 %s: %s" % (json_path, exc)
        if str(data.get("stage_input_hash") or "") != stage_hash:
            return False, "%s 过滤产物与当前 stage 不一致" % module
        return True, "OK"
    path = filter_dir(mod) / ".filter-done"
    if not path.is_file():
        return False, "缺 %s" % path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return False, "无法解析 %s: %s" % (path, exc)
    if str(data.get("stage_input_hash") or "") != stage_hash:
        return False, ".filter-done 与当前 stage 不一致"
    for module_name in STAGE_MODULES:
        item = (data.get("modules") or {}).get(module_name) or {}
        json_path = mod / str(item.get("json") or "")
        md_path = mod / str(item.get("md") or "")
        if not json_path.is_file() or not md_path.is_file():
            return False, "缺 %s 的过滤产物" % module_name
        if str(item.get("json_hash") or "") != _file_hash(json_path):
            return False, "%s.json 已变更" % module_name
        if str(item.get("md_hash") or "") != _file_hash(md_path):
            return False, "%s.md 已变更" % module_name
    req = data.get("requirements") or {}
    req_path = mod / str(req.get("md") or "")
    if not req_path.is_file():
        return False, "缺 interaction-requirements"
    if str(req.get("md_hash") or "") != _file_hash(req_path):
        return False, "interaction-requirements.md 已变更"
    return True, "OK"


def _cell_text(value: str) -> str:
    """压成表格单行。竖线换成全角，避免拆列。"""
    text = re.sub(r"\s+", " ", value or "").strip()
    return text.replace("|", "／")


def _first_slot(fields: dict, names: tuple) -> str:
    for name in names:
        value = str((fields or {}).get(name) or "").strip()
        if value:
            return value
    return ""


def _card_kind(atom_id: str) -> str:
    return str(atom_id or "").split("-", 1)[0]


def load_spec_cards(mod: Path) -> dict:
    """brief 原卡。键是原卡 ID。"""
    root = mod / "brief/stages"
    if not root.is_dir():
        return {}
    cards: dict = {}
    for path in sorted(root.glob("*.md")):
        text = path.read_text(encoding="utf-8-sig")
        doc = RC.parse_document(text, path.name)
        for card in doc.get("cards") or []:
            cards[card["id"]] = card
    return cards


def _append_labeled(original: dict, slots: tuple, parts: list[str]) -> None:
    """非空原槽以「槽名：正文」追加。正文已经整段在格里时不重复。"""
    for slot in slots:
        value = str(original.get(slot) or "").strip()
        if not value:
            continue
        cell = _cell_text(value)
        labeled = "%s：%s" % (slot, cell)
        if cell in parts or labeled in parts:
            continue
        parts.append(labeled)


def requirement_fields_from_card(card: dict) -> dict:
    """按已定映射把原卡槽转成原子需求六格。空槽不输出，调用方不覆盖原格。"""
    original = card.get("original_fields") or {}
    analysis = card.get("analysis_fields") or {}
    kind = _card_kind(card.get("id") or "")
    out: dict[str, str] = {}
    trigger_names = _TRIGGER_SLOTS.get(kind, _TRIGGER_FALLBACK)
    trigger = _first_slot(original, trigger_names) or _first_slot(original, _TRIGGER_FALLBACK)
    trigger_parts: list[str] = []
    if trigger:
        trigger_parts.append(_cell_text(trigger))
    _append_labeled(original, _TRIGGER_EXTRA, trigger_parts)
    if trigger_parts:
        out["触发条件"] = " ".join(trigger_parts)
    parts: list[str] = []
    client_duty = str(analysis.get("客户端职责") or "").strip()
    if client_duty:
        parts.append(_cell_text(client_duty))
    for slot in _DISPLAY_SLOTS.get(kind, ()):
        value = str(original.get(slot) or "").strip()
        if value:
            parts.append("%s：%s" % (slot, _cell_text(value)))
    _append_labeled(original, _INTERACTION_EXTRA, parts)
    if parts:
        out["客户端交互"] = " ".join(parts)
    forbid: list[str] = []
    _append_labeled(original, _FORBID_SLOTS, forbid)
    if forbid:
        out["限制禁止"] = " ".join(forbid)
    recover_parts: list[str] = []
    recover = str(analysis.get("状态与恢复") or "").strip()
    if recover:
        recover_parts.append(_cell_text(recover))
    _append_labeled(original, _RECOVER_EXTRA, recover_parts)
    if recover_parts:
        out["异常重连"] = " ".join(recover_parts)
    duty = str(analysis.get("职责域") or "").split()
    if duty and duty[0] in DESIGN_DUTIES:
        out["职责域"] = duty[0]
    accept_parts: list[str] = []
    accept = _first_slot(original, _ACCEPT_SLOTS)
    if accept:
        accept_parts.append(_cell_text(accept))
    _append_labeled(original, _ACCEPT_EXTRA, accept_parts)
    if accept_parts:
        out["验收"] = " ".join(accept_parts)
    return out


def _chain_has_module(chain: list, module: str) -> bool:
    for row in chain or []:
        mods = {m.strip() for m in re.split(r"[、,，/]", row.get("modules") or "") if m.strip()}
        if module in mods:
            return True
    return False


_LANDING_SYMBOL = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*)\b")


def _landing_symbols(how: list) -> list[str]:
    """本地落点里的 Class.method。无落点时为空。"""
    for line in how or []:
        text = str(line)
        if "本地落点" not in text:
            continue
        body = text.split("：", 1)[-1] if "：" in text else text.split(":", 1)[-1]
        return _LANDING_SYMBOL.findall(body)
    return []


def _new_chain_symbols(chain: list) -> set[str]:
    found: set[str] = set()
    for row in chain or []:
        if row.get("attr") != "新增":
            continue
        program = str(row.get("program") or "").replace("`", "")
        found.update(_LANDING_SYMBOL.findall(program))
    return found


def how_landing_gaps(path_name: str, atom_id: str, atom: dict) -> list[dict]:
    """本地落点里的符号必须有一行归属=新增。基座行不算。"""
    gaps: list[dict] = []
    have = _new_chain_symbols(atom.get("chain") or [])
    for symbol in _landing_symbols(atom.get("how") or []):
        if symbol not in have:
            gaps.append(_gap(
                "stage_how_landing_missing",
                "%s %s 本地落点 %s 没有归属=新增的链路" % (path_name, atom_id, symbol)))
    return gaps


def display_copy_gaps(path_name: str, atom_id: str, atom: dict, card: dict) -> list[dict]:
    """表现原文必须留在「客户端交互」；追加原槽必须留在六格里。"""
    if not card:
        return []
    original = card.get("original_fields") or {}
    fields = atom.get("fields") or {}
    gaps: list[dict] = []
    interaction = _cell_text(fields.get("客户端交互") or "")
    for slot in ("位置", "文案格式"):
        raw = str(original.get(slot) or "").strip()
        if raw and _cell_text(raw) not in interaction:
            gaps.append(_gap(
                "stage_requirement_slot_missing",
                "%s %s 客户端交互缺少原卡「%s」" % (path_name, atom_id, slot)))
    blob = _cell_text(" ".join(
        str(fields.get(name) or "")
        for name in ("触发条件", "客户端交互", "限制禁止", "异常重连", "职责域", "验收")))
    for slot in _REQUIREMENT_BODY_SLOTS:
        raw = str(original.get(slot) or "").strip()
        if raw and _cell_text(raw) not in blob:
            gaps.append(_gap(
                "stage_requirement_slot_missing",
                "%s %s 原子需求缺少原卡「%s」" % (path_name, atom_id, slot)))
    copy = str(original.get("文案格式") or "").strip()
    changed = str(atom.get("change_flag") or "").startswith("有改动")
    if copy and changed and not _chain_has_module(atom.get("chain") or [], "interaction"):
        gaps.append(_gap(
            "stage_display_interaction_missing",
            "%s %s 文案格式非空且有改动，链路缺 interaction" % (path_name, atom_id)))
    return gaps


def new_card_placeholder_gaps(path_name: str, atom_id: str, atom: dict, card: dict) -> list[dict]:
    """原卡差异=新增且基座=无时，禁止用纯服务端占位标成无改动。"""
    if not card:
        return []
    original = card.get("original_fields") or {}
    if str(original.get("差异") or "").strip() != "新增":
        return []
    if str(original.get("基座") or "").strip() != "无":
        return []
    new_rows = [row for row in (atom.get("chain") or []) if row.get("attr") == "新增"]
    if new_rows:
        return []
    return [_gap(
        "stage_new_card_placeholder",
        "%s %s 原卡差异为新增、基座为无，但没有归属=新增的链路" % (path_name, atom_id))]


_COPY_SLOT_SPLIT = re.compile(r"(位置|文案格式|控件|画面)：")
_RE_STEP_HEAD = re.compile(r"(?m)^(\d+)\.\s+")
_RE_SOURCE_ID = re.compile(r"(?m)^[ \t]*-[ \t]*原文id[：:]\s*(.*)$")


def _labeled_slots(text: str, splitter: re.Pattern) -> list[tuple[str, str]]:
    parts = splitter.split(text or "")
    out: list[tuple[str, str]] = []
    index = 1
    while index + 1 < len(parts):
        name, value = parts[index], _cell_text(parts[index + 1])
        if value:
            out.append((name, value))
        index += 2
    return out


def _copy_slots(interaction: str) -> list[tuple[str, str]]:
    return _labeled_slots(interaction, _COPY_SLOT_SPLIT)


def _interaction_cards(text: str) -> list[dict]:
    """每张步骤卡的标题、关联原子、各步原文id。"""
    cards: list[dict] = []
    for chunk in re.split(r"(?m)^###\s+", text or "")[1:]:
        title, _, body = chunk.partition("\n")
        head = re.split(r"(?m)^1\.\s+", body, maxsplit=1)[0]
        steps: list[dict] = []
        for piece in re.split(r"(?m)(?=^\d+\.\s+)", body):
            matched = _RE_STEP_HEAD.match(piece)
            if not matched:
                continue
            source = _RE_SOURCE_ID.search(piece)
            steps.append({
                "n": matched.group(1),
                "ids": re.findall(_CARD_ID, source.group(1)) if source else [],
            })
        cards.append({
            "title": title.strip(),
            "atoms": re.findall(r"`(" + _CARD_ID + r")`", head),
            "steps": steps,
        })
    return cards


def interaction_copy_gaps(mod: Path, doc_path: Path) -> list[dict]:
    """带位置/文案/控件/画面的原子要有步骤写原文id。不检查条件、动作正文。"""
    if not doc_path.is_file():
        return []
    cards = _interaction_cards(doc_path.read_text(encoding="utf-8", errors="replace"))
    gaps: list[dict] = []
    cited: set[str] = set()
    linked: set[str] = set()
    for card in cards:
        on_card = set(card["atoms"])
        linked.update(on_card)
        for step in card["steps"]:
            if not step["ids"]:
                gaps.append(_gap(
                    "interaction_source_id_missing",
                    "%s 步骤 S%s 没有原文id" % (card["title"], step["n"])))
                continue
            for atom_id in step["ids"]:
                if atom_id not in on_card:
                    gaps.append(_gap(
                        "interaction_source_id_missing",
                        "%s 步骤 S%s 原文id %s 不在关联原子项" % (card["title"], step["n"], atom_id)))
                else:
                    cited.add(atom_id)
    stage_root = stage_dir(mod)
    if not stage_root.is_dir():
        return gaps
    for path in sorted(stage_root.glob("spec_stage_*.md")):
        parsed = parse_stage_file(path)
        if parsed.get("format") != "atom":
            continue
        for atom_id, atom in (parsed.get("atoms") or {}).items():
            fields = atom.get("fields") or {}
            slots = _copy_slots(_cell_text(fields.get("客户端交互") or ""))
            if not slots or atom_id in cited:
                continue
            names = "、".join(name for name, _ in slots)
            if atom_id not in linked:
                gaps.append(_gap(
                    "interaction_card_missing",
                    "%s %s 客户端交互含%s，交互详设没有对应步骤卡"
                    % (path.name, atom_id, names)))
            else:
                gaps.append(_gap(
                    "interaction_source_id_missing",
                    "%s %s 没有步骤写原文id" % (path.name, atom_id)))
    return gaps


_STEP_KEYS = ("原文id", "类型", "条件", "动作", "赋值", "事件 → 监听", "控件", "参数", "分支", "不满足")
_RE_STEP_KEY = re.compile(r"^[ \t]*-[ \t]*([^：:\n]+)[：:]\s*(.*)$")
_RE_LISTEN_BIND = re.compile(
    r"`([^`]+)`\s*→\s*`([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)`")
_RE_CALL = re.compile(r"调用\s*`?([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)`?")
_RE_SUIT_SORT = re.compile(r"花色|万/条/筒|万、条、筒|万条筒")
_RE_JOKER_SORT = re.compile(r"癞子张数")
_RE_ROW_COUNT = re.compile(r"每行(?:最多)?\s*(\d+|[一二三四五六七八九十]+)")
_RE_OPEN_PANEL = re.compile(r"打开[^。；;\n不]{0,16}(?:面板|界面)")
_RE_LISTEN_WHEN = re.compile(r"发牌后|发牌完成|收到|下发|广播|翻出")
_RE_LISTEN_SKIP = re.compile(r"点击|点选|点【|开局|重置|重连|空白")
_RE_AFTER_DEAL = re.compile(r"发牌后|发牌完成")
_CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
# 短名对应该事件的 Cmd 所解析的消息词。来源 fw-step-event.md 的派发方。
_FRAME_EVENT_TOKENS = {
    "Joker": ("Joker",),
    "WallMah": ("WallMah", "Wall"),
    "TakeFirst": ("TakeFirst",),
    "TakeMah": ("TakeMah", "Take"),
    "Power": ("Power",),
    "PlayMah": ("PlayMah", "Play"),
    "ComboMah": ("Chow", "Pung", "Kong", "Combo"),
    "HuMah": ("Hu",),
    "Drawn": ("Drawn",),
    "OutMah": ("OutMah", "Out"),
    "PlayerMah": ("PlayerMah",),
    "ThrowChip": ("ThrowChip", "Chip"),
    "WaitInfo": ("Wait",),
    "JustOut": ("JustOut", "Turn"),
    "TingState": ("Ting",),
    "JuData": ("JuData", "Ju"),
}
_LIFECYCLE_EVENTS = {
    "ResetUI", "RelinkEnd", "RelinkStart", "FupanRecover",
    "StartGame", "EndWait", "EndGame", "PlayerUpdata",
}


def _camel_parts(name: str) -> set[str]:
    return {part.lower() for part in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name or "") if part}


def _msg_stems(text: str) -> list[str]:
    stems = []
    for name in re.findall(r"Msg([A-Za-z][A-Za-z0-9_]*)", text or ""):
        stems.append(re.sub(r"(Rec|Notify|S|C)$", "", name))
    return stems


def _row_count(text: str) -> Optional[int]:
    matched = _RE_ROW_COUNT.search(text or "")
    if not matched:
        return None
    raw = matched.group(1)
    if raw.isdigit():
        return int(raw)
    return _CN_NUM.get(raw)


def _parse_interaction_steps(text: str) -> list[dict]:
    """每张步骤卡的步骤字段。分支的子 bullet 算在分支里。"""
    cards: list[dict] = []
    for chunk in re.split(r"(?m)^###\s+", text or "")[1:]:
        title, _, body = chunk.partition("\n")
        steps: list[dict] = []
        for piece in re.split(r"(?m)(?=^\d+\.\s+)", body):
            if not _RE_STEP_HEAD.match(piece):
                continue
            fields = {key: "" for key in _STEP_KEYS}
            current = ""
            buf: list[str] = []

            def flush() -> None:
                if current:
                    fields[current] = "\n".join(buf).strip()

            for line in piece.splitlines():
                matched = _RE_STEP_KEY.match(line)
                key = matched.group(1).strip() if matched else ""
                indent = len(line) - len(line.lstrip(" "))
                if key in _STEP_KEYS and indent <= 3:
                    flush()
                    current = key
                    buf = [matched.group(2)]
                    continue
                if current:
                    buf.append(line)
            flush()
            listen = _RE_LISTEN_BIND.search(fields["事件 → 监听"])
            steps.append({
                "n": _RE_STEP_HEAD.match(piece).group(1),
                "ids": re.findall(_CARD_ID, fields["原文id"]),
                "kind": fields["类型"] or "显示",
                "cond": fields["条件"],
                "action": fields["动作"],
                "assign": fields["赋值"],
                "listen_event": listen.group(1) if listen else "",
                "listen_class": listen.group(2) if listen else "",
                "listen_method": listen.group(3) if listen else "",
                "param": fields["参数"],
                "branch": fields["分支"],
            })
        cards.append({"title": title.strip(), "steps": steps})
    return cards


def interaction_flow_gaps(doc_path: Path) -> list[dict]:
    """同一原文的排布冲突、打开面板未写出调用、解除步复用显示方法、监听挂错消息。"""
    if not doc_path.is_file():
        return []
    cards = _parse_interaction_steps(doc_path.read_text(encoding="utf-8", errors="replace"))
    gaps: list[dict] = []
    by_atom: dict[str, list[tuple[str, dict]]] = {}
    for card in cards:
        show_methods = {
            "%s.%s" % (step["listen_class"], step["listen_method"])
            for step in card["steps"]
            if step["kind"] == "显示" and step["listen_method"]
        }
        for step in card["steps"]:
            label = "%s S%s" % (card["title"], step["n"])
            for atom_id in step["ids"]:
                by_atom.setdefault(atom_id, []).append((label, step))
            if step["kind"] == "解除" and step["listen_method"]:
                method = "%s.%s" % (step["listen_class"], step["listen_method"])
                if method in show_methods:
                    gaps.append(_gap(
                        "interaction_dismiss_uses_show",
                        "%s 解除步与显示步共用 %s" % (label, method)))
            for clause in re.split(r"[；;\n]", step["branch"]):
                if "不能打开" in clause or "不打开" in clause or "禁止" in clause:
                    continue
                if not _RE_OPEN_PANEL.search(clause):
                    continue
                calls = _RE_CALL.findall(step["assign"])
                if calls and step["listen_class"] and all(cls == step["listen_class"] for cls, _ in calls):
                    gaps.append(_gap(
                        "interaction_open_call_missing",
                        "%s 分支要打开面板，赋值只调用了 %s" % (label, step["listen_class"])))
                    break
            gaps.extend(_listen_message_gaps(label, step))
    for atom_id, items in by_atom.items():
        suit = [label for label, step in items if _RE_SUIT_SORT.search(step["action"] + step["assign"])]
        joker = [label for label, step in items if _RE_JOKER_SORT.search(step["action"] + step["assign"])]
        if suit and joker and set(suit) != set(joker):
            gaps.append(_gap(
                "interaction_layout_conflict",
                "%s 排序不一致：%s 按花色，%s 按癞子张数" % (atom_id, suit[0], joker[0])))
        counts: dict[int, str] = {}
        for label, step in items:
            count = _row_count(step["action"] + step["assign"])
            if count is None or count in counts:
                continue
            counts[count] = label
        if len(counts) > 1:
            shown = "、".join("%s=%d" % (label, count) for count, label in sorted(counts.items()))
            gaps.append(_gap(
                "interaction_layout_conflict",
                "%s 每行个数不一致：%s" % (atom_id, shown)))
    return gaps


def _listen_message_gaps(label: str, step: dict) -> list[dict]:
    event = step["listen_event"]
    if not event or event == "本端" or event in _LIFECYCLE_EVENTS:
        return []
    if _RE_LISTEN_SKIP.search(step["cond"]):
        return []
    stems = _msg_stems(step["param"])
    # Joker 只在发牌前派发，不能当作发牌后步骤或其后续步骤的监听。
    if event == "Joker" and stems and not any("joker" in _camel_parts(stem) for stem in stems):
        if not re.search(r"发牌前|财神", step["cond"]):
            return [_gap(
                "interaction_listen_message_mismatch",
                "%s 监听 Joker，参数却是 %s" % (label, "、".join(stems)))]
    if not _RE_LISTEN_WHEN.search(step["cond"]):
        return []
    tokens = _FRAME_EVENT_TOKENS.get(event)
    if not tokens or not stems:
        return []
    token_parts = {part.lower() for token in tokens for part in _camel_parts(token)}
    for stem in stems:
        if _camel_parts(stem) & token_parts:
            return []
    return [_gap(
        "interaction_listen_message_mismatch",
        "%s 条件是收到消息，监听 %s 不是解析 %s 的事件" % (label, event, "、".join(stems)))]


def stage_listen_timing_gaps(path_name: str, atom_id: str, atom: dict) -> list[dict]:
    """发牌后的原子不能把监听写成发牌前的 Joker，也不要据此生成 event_listen。"""
    trigger = _cell_text((atom.get("fields") or {}).get("触发条件") or "")
    if not _RE_AFTER_DEAL.search(trigger):
        return []
    texts = [str(item) for item in (atom.get("events") or [])]
    for row in atom.get("chain") or []:
        texts.append(str(row.get("trigger") or ""))
    if not any(re.search(r"(^|[._])Joker$", text) for text in texts):
        return []
    return [_gap(
        "stage_listen_timing",
        "%s %s 触发在发牌后，监听却是 Joker" % (path_name, atom_id))]


def render_interaction_requirements(mod: Path) -> str:
    """交互步骤来源：客户端交互，以及触发条件、限制禁止、验收。"""
    blocks: list[str] = []
    root = stage_dir(mod)
    kept = ("触发条件", "客户端交互", "限制禁止", "验收")
    if root.is_dir():
        for path in sorted(root.glob("spec_stage_*.md")):
            parsed = parse_stage_file(path)
            if parsed.get("format") != "atom":
                continue
            for atom_id, atom in (parsed.get("atoms") or {}).items():
                fields = atom.get("fields") or {}
                rows = ["%s：%s" % (name, _cell_text(fields.get(name) or ""))
                        for name in kept if _cell_text(fields.get(name) or "")]
                if not rows:
                    continue
                title = str(atom.get("title") or "").strip()
                flag = str(atom.get("change_flag") or "").strip() or "无改动"
                blocks.append("### `%s` %s〔%s〕\n\n%s" % (atom_id, title, flag, "\n\n".join(rows)))
    lines = [
        "# 客户端交互全文（步骤来源）",
        "",
        "> 全部 client/both 原子的触发条件、客户端交互、限制禁止、验收。",
        "> 步骤按「客户端交互」拆。原句照录改为原文id。条件、动作、已拆开的分支照旧。",
        "> 顺序、类方法看 `interaction.md` 的新增行。",
        "> 原子：%d" % len(blocks),
        "",
    ]
    if not blocks:
        lines.append("> 本次无客户端交互全文。")
        lines.append("")
    else:
        lines.append("\n\n".join(blocks))
        lines.append("")
    return "\n".join(lines) + "\n"


def show_spec_card(mod: Path, atom_id: str) -> str:
    """从 brief/stages 裁出一张原卡，不含下一张。"""
    root = mod / "brief/stages"
    if not root.is_dir():
        return ""
    for path in sorted(root.glob("*.md")):
        lines = path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
        start = None
        for index, line in enumerate(lines):
            match = _RE_AT_HEAD.match(line.strip())
            if not match:
                continue
            if start is not None:
                return "".join(lines[start:index]).strip() + "\n"
            if match.group(1) == atom_id:
                start = index
        if start is not None:
            return "".join(lines[start:]).strip() + "\n"
    return ""


def show_atom(mod: Path, atom_id: str) -> str:
    pattern = re.compile(r"^###\s+`" + re.escape(atom_id) + r"`.*$", re.M)
    for path in sorted(stage_dir(mod).glob("spec_stage_*.md")):
        text = path.read_text(encoding="utf-8")
        match = pattern.search(text)
        if not match:
            continue
        rest = text[match.end():]
        next_atom = re.search(r"^###\s+", rest, re.M)
        next_fp = re.search(r"^##\s+", rest, re.M)
        end = len(text)
        if next_atom:
            end = min(end, match.end() + next_atom.start())
        if next_fp:
            end = min(end, match.end() + next_fp.start())
        return text[match.start():end].strip() + "\n"
    return ""


def _chinese_gaps(path: Path, flow: dict) -> list[dict]:
    gaps = []
    label = "流程 %s %s" % (flow.get("index"), flow.get("name"))
    chinese = flow.get("chinese") or ""
    if _RE_CN_ASSIGN.search(chinese):
        gaps.append(_gap("stage_chinese_code_assignment",
                         "%s %s 中文流程含数据/控件赋值，改成业务动作" % (path.name, label)))
    if "…" in chinese:
        gaps.append(_gap("stage_chinese_code_assignment",
                         "%s %s 中文流程含省略号" % (path.name, label)))
    return gaps


def _program_gaps(path: Path, flow: dict) -> list[dict]:
    gaps = []
    label = "流程 %s %s" % (flow.get("index"), flow.get("name"))
    program = (flow.get("program") or "").strip()
    if not program:
        return gaps
    seen = set()
    for seg in re.split(r"\s*->\s*", program):
        seg = seg.strip()
        if not seg:
            gaps.append(_gap("stage_program_invalid", "%s %s 程序调用链有空段" % (path.name, label)))
        elif not seg.startswith("无（") and "." not in seg:
            gaps.append(_gap("stage_program_invalid",
                             "%s %s 程序调用不是函数链：%s" % (path.name, label, seg)))
        elif seg in seen:
            gaps.append(_gap("stage_program_duplicate",
                             "%s %s 程序调用链重复：%s" % (path.name, label, seg)))
        seen.add(seg)
    return gaps


def _current_symbol_index(mod: Path) -> dict:
    """当前客户端代码的顶层符号索引：文件名 stem 与真实导出符号。

    只用于识别 `类/方法` 首段把文件名当类名的写法（如
    `HangzhouMahjongGameDefine.HangzhouMahjongGameEvent`）。
    """
    ident = L.identity(mod)
    root = Path(ident.get("client_code_root") or "")
    if not root.is_absolute():
        root = Path(ident.get("client_code_root") or root)
    prefix = str(ident.get("client_bundle") or ("assets/%s" % ident.get("client_res_id")))
    out = {"file_stems": set(), "top_symbols": set()}
    for rel in L.worktree_list_ts(root, prefix, excludes=("node_modules", "library", "temp")):
        path = root / rel
        out["file_stems"].add(Path(rel).stem)
        try:
            parsed = L.parse_ts(L.read_text(path), rel)
        except Exception:
            continue
        for section in ("classes", "enums", "interfaces", "consts", "functions"):
            out["top_symbols"].update((parsed.get(section) or {}).keys())
    return out


_PLACEHOLDER_SYMBOL = re.compile(r"(?<![A-Za-z0-9])Xxx[A-Z]")


def _placeholder_symbol_gaps(path: Path, atom_id: str, text: str, ident: dict) -> list[dict]:
    """模板前缀和基线入口文件不能进本包链路。解析不到就写缺口，不能留给后面的模块另起一套名字。"""
    raw = text or ""
    gaps: list[dict] = []
    if _PLACEHOLDER_SYMBOL.search(raw):
        gaps.append(_gap(
            "stage_placeholder_symbol",
            "%s 出现模板名 Xxx*；本局 play_key=%s，类名用该前缀或 code_orientation 里已有的符号"
            % (path.name, str(ident.get("play_key") or "未配置"))))
    baseline = str(ident.get("baseline_game_id") or "")
    res = str(ident.get("client_res_id") or "")
    needle = "Game%s.ts" % baseline if baseline else ""
    if needle and res and baseline != res and needle in raw:
        gaps.append(_gap(
            "stage_placeholder_symbol",
            "%s %s 把基线入口 %s 写进了 assets/%s" % (path.name, atom_id, needle, res)))
    return gaps


def _program_symbol_gaps(path: Path, atom_id: str, program: str, symbols: dict) -> list[dict]:
    """链路 `类/方法` 首段必须是真实导出符号；禁止用文件名 stem 冒充类名。

    枚举成员写 `Enum.Member`，顶层常量写 `ConstName`，类成员写 `ClassName.member`。
    """
    gaps: list[dict] = []
    text = (program or "").strip()
    if not text or text.startswith("无（"):
        return gaps
    stems = symbols.get("file_stems") or set()
    tops = symbols.get("top_symbols") or set()
    for seg in re.split(r"\s*->\s*", text):
        seg = seg.strip().strip("`").strip()
        if not seg or "." not in seg:
            continue
        first = seg.split(".", 1)[0].strip().strip("`").strip()
        if not first or first not in stems or first in tops:
            continue
        real = [name for name in tops if name in seg]
        hint = ("；可改为 `%s`" % "`、`".join("`%s`" % name for name in real)) if real else ""
        gaps.append(_gap(
            "stage_program_file_stem_as_class",
            "%s %s 的 `类/方法` 首段 `%s` 是文件名不是导出类/枚举/常量%s；"
            "枚举成员写 `Enum.Member`，顶层常量写 `ConstName`" % (path.name, atom_id, first, hint)))
    return gaps


def _cross_fp_symbol_gaps(path: Path, parsed: dict, stage_atoms: dict[str, dict]) -> list[dict]:
    """跨 FP 片段一致性：同一符号被多个 FP 新增时，非空合并策略必须一致。

    多个 FP 各自补充同一方法的行为（都未声明 merge_mode）是允许的，land-source 会按
    symbol_plans.how_union 合并；真正的冲突是不同片段声明了互斥的合并策略。
    """
    usage: dict[str, list[dict]] = {}
    for atom_id, atom in (parsed.get("atoms") or {}).items():
        meta = stage_atoms.get(atom_id) or {}
        fp_id = str(meta.get("fp") or "")
        mode = str(atom.get("merge_mode") or "").strip()
        for row in atom.get("chain") or []:
            if row.get("attr") != "新增":
                continue
            program = str(row.get("program") or "").strip()
            if not program or program.startswith("无（"):
                continue
            usage.setdefault(program, []).append({
                "atom": atom_id, "fp": fp_id,
                "behavior": str(row.get("behavior") or "").strip(),
                "mode": mode,
            })
    gaps: list[dict] = []
    for program, rows in usage.items():
        fps = {r["fp"] for r in rows if r["fp"]}
        modes = {r["mode"] for r in rows if r["mode"]}
        if len(fps) < 2 or len(modes) < 2:
            continue
        gaps.append(_gap(
            "stage_cross_fp_symbol_conflict",
            "%s %s 在 %d 个 FP 新增且声明了不同合并策略（%s）；"
            "需统一 merge_mode 或拆分为不同目标符号"
            % (path.name, program, len(fps),
               "、".join("%s=%s" % (r["atom"], r["mode"] or "无") for r in rows))))
    return gaps


def unmerged_fragments(mod: Path) -> list[dict]:
    """返回“片段比最终 stage 新”的 stage：必须先 merge-fragments 再 accept。"""
    out: list[dict] = []
    for stage in build_stage_index(mod).get("stages") or []:
        sid = str(stage.get("id") or "")
        frag_dir = runtime_dir(mod) / "stages" / sid
        if not frag_dir.is_dir():
            continue
        frags = [p for p in frag_dir.glob("*.md")
                 if not p.name.endswith(".spec.md") and p.name != "_probe.md"]
        if not frags:
            continue
        out_path = mod / str(stage.get("output_file") or "")
        if not out_path.is_file():
            out.append({"stage": sid, "files": [str(p) for p in frags]})
            continue
        newest = max(p.stat().st_mtime for p in frags)
        if newest > out_path.stat().st_mtime:
            out.append({"stage": sid, "files": [str(p) for p in frags]})
    return out


def _server_result_atom(meta: dict, atom: dict) -> bool:
    duty = str(meta.get("duty") or "").strip()
    if duty == "server":
        return True
    if duty != "both":
        return False
    text = " ".join([
        str((atom.get("fields") or {}).get("客户端交互") or ""),
        " ".join(str(x) for x in (atom.get("how") or [])),
    ])
    return any(marker in text for marker in _SERVER_RESULT_MARKERS)


def _server_result_gaps(path_name: str, atom_id: str, meta: dict, atom: dict) -> list[dict]:
    """阻断服务端结果型需求在客户端镜像状态/等待/占位。"""
    gaps: list[dict] = []
    contract_steps = atom.get("contract_steps") or []
    blocked = bool(atom.get("blocked_by"))
    state_categories = ("game-data", "protocol", "cmd")

    if _server_result_atom(meta, atom):
        for row in atom.get("chain") or []:
            if str(row.get("attr") or "") != "新增":
                continue
            cats = {x.strip() for x in str(row.get("modules") or "").split("/") if x.strip()}
            if cats & set(state_categories):
                gaps.append(_gap(
                    "stage_server_result_client_state",
                    "%s %s 服务端结果型原子新增客户端状态链路：%s"
                    % (path_name, atom_id, "、".join(sorted(cats & set(state_categories))))))
                break
        for step in contract_steps:
            cats = {x.strip() for x in str(step.get("category") or "").split("/") if x.strip()}
            if str(step.get("action") or "") in ("create", "edit") and cats & set(state_categories):
                gaps.append(_gap(
                    "stage_server_result_client_state",
                    "%s %s 契约新增客户端状态：%s" % (path_name, atom_id, step.get("target") or "")))
                break

    for step in contract_steps:
        target = step.get("target") or {}
        symbol = str(target.get("symbol") or "")
        name = symbol.rsplit(".", 1)[-1]
        cats = {x.strip() for x in str(step.get("category") or "").split("/") if x.strip()}
        fws = step.get("field_writes") or []
        source = ""
        if fws and isinstance(fws[0], dict):
            source = str(fws[0].get("source") or "")
        name_state = bool(name and _STATE_NAME_RE.search(name))
        speculative = bool(
            name_state and str(step.get("action") or "") in ("create", "edit")
        ) or bool(
            blocked
            and "game-data" in cats
            and source in ("", "false", "true", "0")
            and str(step.get("action") or "") in ("create", "edit")
            and str(step.get("current_state") or "") == "absent"
        )
        if speculative:
            gaps.append(_gap(
                "stage_speculative_client_state",
                "%s %s 新增疑似服务端状态镜像/占位：%s" % (path_name, atom_id, symbol or step.get("category"))))

    if blocked:
        for step in contract_steps:
            cats = {x.strip() for x in str(step.get("category") or "").split("/") if x.strip()}
            if str(step.get("action") or "") in ("create", "edit") and \
                    str(step.get("current_state") or "") in ("", "absent") and \
                    cats & {"game-data", "protocol", "cmd", "interaction"}:
                gaps.append(_gap(
                    "stage_blocked_client_code",
                    "%s %s blocked 原子仍有可写契约：%s" % (path_name, atom_id, step.get("target") or "")))
                break
    return gaps


def check_stages(mod: Path) -> tuple[list[dict], dict]:
    """校验阶段级流程链 stage 文件与 brief 索引闭合。

    只校验客户端设计范围内的原子（职责域 client/both）：
    - 每个 client/both 原子必须在对应 stage 出现且只出现一次；
    - 职责域 server 的原子不得写入 stage 正文（只在文件头统计排除数）。
    `blocked_by` 引用与依赖环仍按 brief 全量原子校验。
    """
    expected = build_stage_index(mod)
    spec_cards = load_spec_cards(mod)
    gaps: list[dict] = []
    stats = {"stages": 0, "atoms": 0, "client_atoms": 0, "server_atoms_excluded": 0,
             "delta_steps": 0, "delta_flows": 0, "how_flows": 0}
    out_dir = stage_dir(mod)
    symbols = _current_symbol_index(mod)
    ident = L.identity(mod)
    expected_atoms: set[str] = set()
    all_expected_atoms: set[str] = set()
    seen_atoms: dict[str, str] = {}
    blocked_refs: dict[str, set[str]] = {}
    for stage in expected["stages"]:
        sid = stage["id"]
        path = out_dir / Path(stage["output_file"]).name
        stats["stages"] += 1
        spec_atoms = {a["id"]: a for a in stage["atoms"]}
        design_atoms = {aid: a for aid, a in spec_atoms.items() if a.get("design")}
        server_atoms = set(spec_atoms) - set(design_atoms)
        expected_atoms.update(design_atoms)
        all_expected_atoms.update(spec_atoms)
        stats["server_atoms_excluded"] += len(server_atoms)
        if not path.is_file():
            gaps.append(_gap("stage_file_missing", "%s 缺 %s" % (sid, path)))
            continue
        parsed = parse_stage_file(path)
        gaps.extend(_placeholder_symbol_gaps(
            path, sid, path.read_text(encoding="utf-8-sig", errors="replace"), ident))
        if parsed["stage_id"] and parsed["stage_id"] != sid:
            gaps.append(_gap("stage_id_mismatch", "%s 文件内阶段 ID=%s" % (path.name, parsed["stage_id"])))
        file_atoms = set(parsed["atoms"])
        for atom in sorted(file_atoms):
            if atom in seen_atoms and seen_atoms[atom] != path.name:
                gaps.append(_gap("stage_atom_duplicate", "%s 同时出现在 %s 和 %s" % (atom, seen_atoms[atom], path.name)))
            seen_atoms[atom] = path.name
        for atom in sorted(set(design_atoms) - file_atoms):
            gaps.append(_gap("stage_atom_missing", "%s 缺客户端设计原子 %s" % (path.name, atom)))
        for atom in sorted(file_atoms - set(spec_atoms)):
            gaps.append(_gap("stage_atom_unknown", "%s 多出原子需求 %s" % (path.name, atom)))
        # server 原子不属于客户端设计正文；只统计排除数，写进来即阻断。
        if parsed.get("format") == "atom":
            for atom in sorted(file_atoms & server_atoms):
                gaps.append(_gap("stage_atom_server_forbidden",
                                 "%s %s 职责域=server，不应写入客户端 stage（只写 client/both）"
                                 % (path.name, atom)))
        if not design_atoms and not parsed["atoms"]:
            continue
        stats["atoms"] += len(design_atoms)
        if parsed.get("format") == "atom":
            stage_new = 0
            stage_new_atoms: set[str] = set()
            stage_how = 0
            for atom_id, meta in design_atoms.items():
                atom = parsed["atoms"].get(atom_id)
                if not atom:
                    continue
                if parsed.get("assertion_version", 0) >= 1:
                    if atom.get("contract_version", 0) >= 2 or atom.get("contract_steps"):
                        gaps.extend(_assertion_gaps_v2(path.name, atom_id, atom))
                    else:
                        gaps.extend(_assertion_gaps(path.name, atom_id, atom))
                    for ref in atom.get("blocked_by") or []:
                        if ref and ref != "contract":
                            blocked_refs.setdefault(atom_id, set()).add(ref)
                if meta.get("duty") in ("client", "both"):
                    stats["client_atoms"] += 1
                fields = atom.get("fields") or {}
                for name in _ATOM_TABLE_FIELDS:
                    if not fields.get(name):
                        gaps.append(_gap("stage_atom_field_missing",
                                         "%s %s 缺 %s" % (path.name, atom_id, name)))
                card = spec_cards.get(atom_id) or {}
                gaps.extend(display_copy_gaps(path.name, atom_id, atom, card))
                gaps.extend(how_landing_gaps(path.name, atom_id, atom))
                gaps.extend(new_card_placeholder_gaps(path.name, atom_id, atom, card))
                gaps.extend(stage_listen_timing_gaps(path.name, atom_id, atom))
                new_count = sum(1 for row in (atom.get("chain") or [])
                                if row.get("attr") == "新增")
                gaps.extend(_server_result_gaps(path.name, atom_id, meta, atom))
                if atom.get("contract_error"):
                    gaps.append(_gap("stage_contract_invalid",
                                     "%s %s 机器契约错误：%s" % (path.name, atom_id, atom.get("contract_error"))))
                if parsed.get("assertion_version", 0) >= 2:
                    contract_steps = atom.get("contract_steps") or []
                    stored_sha = str(atom.get("contract_source_sha256") or "")
                    if stored_sha:
                        current_sha = atom_design_hash(path, atom_id)
                        if current_sha and stored_sha != current_sha:
                            gaps.append(_gap("stage_contract_stale",
                                             "%s %s 机器契约来源已变化，先重跑 contract-migrate"
                                             % (path.name, atom_id)))
                    if new_count and not contract_steps:
                        gaps.append(_gap("stage_contract_missing",
                                         "%s %s 断言版本=2 但有改动原子缺机器契约" % (path.name, atom_id)))
                    elif contract_steps and len(contract_steps) != new_count:
                        gaps.append(_gap("stage_contract_step_mismatch",
                                         "%s %s 机器契约 %d 步，链路新增 %d 行"
                                         % (path.name, atom_id, len(contract_steps), new_count)))
                    chain_programs = " ".join(str(r.get("program") or "") for r in (atom.get("chain") or []))
                    for step in contract_steps:
                        target = step.get("target") or {}
                        symbol = str(target.get("symbol") or "")
                        category = str(step.get("category") or "")
                        target_file = str(target.get("file") or "")
                        if not symbol and category not in ("ui", "none") and not target_file.endswith(".xml"):
                            gaps.append(_gap("stage_contract_target_missing",
                                             "%s %s 机器契约步骤缺 target.symbol" % (path.name, atom_id)))
                        elif symbol and chain_programs and symbol not in chain_programs:
                            gaps.append(_gap("stage_contract_target_not_in_chain",
                                             "%s %s 契约目标 %s 未出现在链路表" % (path.name, atom_id, symbol)))
                        if step.get("action") and step.get("action") not in ACTIONS:
                            gaps.append(_gap("stage_contract_action_invalid",
                                             "%s %s action=%s" % (path.name, atom_id, step.get("action"))))
                        if step.get("change") and step.get("change") not in CHANGES:
                            gaps.append(_gap("stage_contract_change_invalid",
                                             "%s %s change=%s" % (path.name, atom_id, step.get("change"))))
                        if step.get("current_state") and step.get("current_state") not in STATES:
                            gaps.append(_gap("stage_contract_state_invalid",
                                             "%s %s current_state=%s" % (path.name, atom_id, step.get("current_state"))))
                        if step.get("owner") and not L.owner_ok(step.get("owner"), L.identity(mod)):
                            gaps.append(_gap("stage_contract_owner_invalid",
                                             "%s %s owner=%s" % (path.name, atom_id, step.get("owner"))))
                        if step.get("merge_mode") and step.get("merge_mode") not in _MERGE_MODES:
                            gaps.append(_gap("stage_contract_merge_mode_invalid",
                                             "%s %s merge_mode=%s" % (path.name, atom_id, step.get("merge_mode"))))
                        if step.get("merge_mode") == "stacked-listen" and len(set(step.get("events") or [])) < 2:
                            gaps.append(_gap("stage_contract_stacked_events",
                                             "%s %s stacked-listen 需要至少 2 个不重复事件" % (path.name, atom_id)))
                flag = (atom.get("change_flag") or "").strip()
                change_field = (fields.get("变更") or "").strip()
                if not flag:
                    gaps.append(_gap("stage_atom_change_flag_missing",
                                     "%s %s 标题缺〔无改动〕/〔有改动：N〕" % (path.name, atom_id)))
                elif flag == "无改动" and new_count:
                    gaps.append(_gap("stage_atom_change_flag_mismatch",
                                     "%s %s 标无改动但链路有 %d 条新增" % (path.name, atom_id, new_count)))
                elif flag.startswith("有改动"):
                    mnum = re.search(r"：(\d+)", flag)
                    want = int(mnum.group(1)) if mnum else -1
                    if want == 0:
                        gaps.append(_gap("stage_atom_change_flag_mismatch",
                                         "%s %s 标 有改动：0，应为无改动" % (path.name, atom_id)))
                    elif want != new_count:
                        gaps.append(_gap("stage_atom_change_flag_mismatch",
                                         "%s %s 标 %s 但链路有 %d 条新增"
                                         % (path.name, atom_id, flag, new_count)))
                if new_count == 0 and not change_field.startswith("无"):
                    gaps.append(_gap("stage_atom_change_field_mismatch",
                                     "%s %s 变更行应为无" % (path.name, atom_id)))
                if new_count > 0 and not change_field.startswith("有"):
                    gaps.append(_gap("stage_atom_change_field_mismatch",
                                     "%s %s 变更行应为有" % (path.name, atom_id)))
                if not atom.get("how"):
                    gaps.append(_gap("stage_atom_how_missing",
                                     "%s %s 缺实现方式" % (path.name, atom_id)))
                else:
                    stage_how += 1
                    how_text = " ".join(atom.get("how") or [])
                    for label in ("客户端职责", "相关链路", "本次改动", "本地落点"):
                        if label not in how_text:
                            gaps.append(_gap("stage_atom_how_bullet_missing",
                                             "%s %s 实现方式缺 %s" % (path.name, atom_id, label)))
                chain = atom.get("chain") or []
                if not chain:
                    gaps.append(_gap("stage_atom_chain_missing",
                                     "%s %s 缺链路" % (path.name, atom_id)))
                seen_rows: set[tuple[str, str]] = set()
                for row in chain:
                    stats["chain_rows"] = stats.get("chain_rows", 0) + 1
                    attr = row.get("attr") or ""
                    if attr not in _CHAIN_ATTRS:
                        gaps.append(_gap("stage_chain_attr_invalid",
                                         "%s %s 归属=%s" % (path.name, atom_id, attr)))
                    modules = (row.get("modules") or "").strip()
                    if not modules:
                        gaps.append(_gap("stage_chain_modules_missing",
                                         "%s %s 链路缺分类" % (path.name, atom_id)))
                    else:
                        for mod_name in re.split(r"[、,，/]", modules):
                            mod_name = mod_name.strip()
                            if mod_name and mod_name not in MODULES:
                                gaps.append(_gap("stage_chain_module_unknown",
                                                 "%s %s 分类=%s" % (path.name, atom_id, mod_name)))
                    if attr == "新增":
                        stage_new += 1
                        stage_new_atoms.add(atom_id)
                    program = (row.get("program") or "").strip()
                    bare = program.strip("`").strip()
                    top = symbols.get("top_symbols") or set()
                    if not program or (not program.startswith("无（") and "." not in program
                                       and bare not in top):
                        gaps.append(_gap("stage_chain_program_invalid",
                                         "%s %s 链路不是函数：%s" % (path.name, atom_id, program)))
                    gaps.extend(_program_symbol_gaps(path, atom_id, program, symbols))
                    behavior = (row.get("behavior") or "").strip()
                    if not behavior:
                        gaps.append(_gap("stage_chain_behavior_missing",
                                         "%s %s 链路缺行为" % (path.name, atom_id)))
                    if not (row.get("trigger") or "").strip():
                        gaps.append(_gap("stage_chain_trigger_missing",
                                         "%s %s 链路缺触发/消息" % (path.name, atom_id)))
                    if re.search(r"TBD|\?\?\?|待补充|待确认", behavior):
                        gaps.append(_gap("stage_placeholder",
                                         "%s %s 含 TBD/待确认" % (path.name, atom_id)))
                    row_mods = {m.strip() for m in re.split(r"[、,，/]", modules) if m.strip()}
                    if row_mods and program and not program.startswith("无（"):
                        for seg in re.split(r"\s*->\s*", program):
                            seg = seg.strip()
                            if not seg:
                                continue
                            seg_mod = _segment_module(seg)
                            if seg_mod != "none" and seg_mod not in row_mods:
                                gaps.append(_gap(
                                    "stage_chain_category_mismatch",
                                    "%s %s 分类=%s 未覆盖 %s（%s）"
                                    % (path.name, atom_id, modules, seg_mod, seg)))
                    row_key = (program, behavior)
                    if row_key in seen_rows:
                        gaps.append(_gap("stage_chain_duplicate",
                                         "%s %s 链路重复：%s" % (path.name, atom_id, program)))
                    seen_rows.add(row_key)
            actual_changed = {a for a, meta in parsed["atoms"].items()
                              if (meta.get("change_flag") or "").startswith("有改动")}
            if "header_changed" in parsed and parsed["header_changed"] != actual_changed:
                gaps.append(_gap("stage_header_changed_mismatch",
                                 "%s 头部有改动原子与原子标题不一致" % path.name))
            stats["delta_steps"] += stage_new
            stats["new_rows"] = stats.get("new_rows", 0) + stage_new
            stats["delta_flows"] += len(stage_new_atoms)
            stats["how_flows"] += stage_how
            gaps.extend(_cross_fp_symbol_gaps(path, parsed, design_atoms))
            continue
        if not parsed.get("base_flow"):
            gaps.append(_gap("stage_base_flow_missing", "%s 没有基座流程" % path.name))
        if not parsed.get("delta_flow"):
            gaps.append(_gap("stage_delta_flow_missing", "%s 没有需求流程" % path.name))
        flow_atoms: set[str] = set()
        for atom_id, meta in design_atoms.items():
            atom = parsed["atoms"].get(atom_id)
            if not atom:
                continue
            if meta.get("duty") in ("client", "both"):
                stats["client_atoms"] += 1
            if not atom.get("requirement"):
                gaps.append(_gap("stage_requirement_empty", "%s %s 缺原子需求说明" % (path.name, atom_id)))
        for flow in parsed.get("base_flow") or []:
            label = "流程 %s %s" % (flow.get("index"), flow.get("name"))
            flow_atoms |= set(flow.get("atoms") or set())
            if not flow.get("chinese"):
                gaps.append(_gap("stage_base_flow_chinese_missing", "%s %s 缺中文流程" % (path.name, label)))
            if not flow.get("program"):
                gaps.append(_gap("stage_base_flow_program_missing", "%s %s 缺程序调用链" % (path.name, label)))
            gaps.extend(_program_gaps(path, flow))
            gaps.extend(_chinese_gaps(path, flow))
            if not flow.get("atoms") and "纯服务端" not in (flow.get("chinese", "") + flow.get("desc", "")):
                gaps.append(_gap("stage_step_atom_missing", "%s %s 没有对应原子" % (path.name, label)))
            for atom in sorted(flow.get("atoms") or set()):
                if atom not in design_atoms:
                    gaps.append(_gap("stage_step_atom_unknown", "%s %s 原子 %s 不在本阶段" % (path.name, label, atom)))
        for flow in parsed.get("delta_flow") or []:
            label = "流程 %s %s" % (flow.get("index"), flow.get("name"))
            flow_atoms |= set(flow.get("atoms") or set())
            for atom in sorted(flow.get("atoms") or set()):
                if atom not in design_atoms:
                    gaps.append(_gap("stage_step_atom_unknown", "%s %s 原子 %s 不在本阶段" % (path.name, label, atom)))
            if flow.get("unchanged"):
                if _real_changes(flow):
                    gaps.append(_gap("stage_unchanged_flow_has_change", "%s %s 标为不变却含变更" % (path.name, label)))
                continue
            changes = _real_changes(flow)
            if not changes:
                gaps.append(_gap("stage_delta_flow_change_missing", "%s %s 未标不变且没有变更行" % (path.name, label)))
            if not flow.get("diff"):
                gaps.append(_gap("stage_delta_flow_diff_missing", "%s %s 缺差异说明" % (path.name, label)))
            if not flow.get("how"):
                gaps.append(_gap("stage_delta_flow_how_missing", "%s %s 缺怎么做" % (path.name, label)))
            if not flow.get("atoms"):
                gaps.append(_gap("stage_delta_flow_atom_missing", "%s %s 没有对应原子" % (path.name, label)))
            if not flow.get("chinese"):
                gaps.append(_gap("stage_delta_flow_chinese_missing", "%s %s 缺中文流程" % (path.name, label)))
            if not flow.get("program"):
                gaps.append(_gap("stage_delta_flow_program_missing", "%s %s 缺程序调用链" % (path.name, label)))
            gaps.extend(_program_gaps(path, flow))
            gaps.extend(_chinese_gaps(path, flow))
            for change in changes:
                if change.get("module") not in MODULES:
                    gaps.append(_gap("stage_change_module_unknown",
                                     "%s %s 模块 %s 不在 %s" % (path.name, label, change.get("module"), "/".join(MODULES))))
                if not change.get("target"):
                    gaps.append(_gap("stage_change_target_missing", "%s %s 变更缺目标代码" % (path.name, label)))
            stats["delta_flows"] += 1
            stats["delta_steps"] += len(changes)
            if flow.get("how"):
                stats["how_flows"] += 1
        for atom_id, meta in design_atoms.items():
            if atom_id not in flow_atoms:
                gaps.append(_gap("stage_atom_uncovered", "%s %s 客户端原子未出现在任何流程" % (path.name, atom_id)))
        blob = "\n".join([a.get("requirement", "") for a in parsed["atoms"].values()] +
                         [x.get("chinese", "") + x.get("program", "") + x.get("diff", "") + x.get("how", "")
                          for x in (parsed.get("base_flow") or [])] +
                         [x.get("chinese", "") + x.get("program", "") + x.get("diff", "") + x.get("how", "")
                          for x in (parsed.get("delta_flow") or [])])
        if re.search(r"TBD|\?\?\?|待补充|待确认", blob):
            gaps.append(_gap("stage_placeholder", "%s 含 TBD/待确认" % path.name))
    for atom in sorted(expected_atoms - set(seen_atoms)):
        gaps.append(_gap("stage_atom_missing", "%s 未出现在任何 stage 文件" % atom))
    for atom_id, refs in sorted(blocked_refs.items()):
        for ref in sorted(refs):
            if ref not in all_expected_atoms:
                gaps.append(_gap("stage_blocked_by_unknown",
                                 "%s blocked_by 指向不存在的原子 %s" % (atom_id, ref)))
    # 依赖环检测（只检查原子间引用；contract 为外部阻塞，不参与）
    visiting: set[str] = set()
    visited: set[str] = set()

    def _visit(atom_id: str, chain: list[str]) -> None:
        if atom_id in visited:
            return
        if atom_id in visiting:
            gaps.append(_gap("stage_blocked_by_cycle",
                             "依赖环：%s" % " -> ".join(chain + [atom_id])))
            return
        visiting.add(atom_id)
        for ref in sorted(blocked_refs.get(atom_id, set())):
            if ref in all_expected_atoms:
                _visit(ref, chain + [atom_id])
        visiting.discard(atom_id)
        visited.add(atom_id)

    for atom_id in sorted(blocked_refs):
        _visit(atom_id, [])
    gaps.extend(new_view_init_gaps(mod))
    return gaps, stats


def parse_module_doc(path: Path) -> dict:
    """解析模块文档 §0 覆盖索引 / §0.1 变更索引 / 业务表 ID。"""
    lines = L.read_lines(path)
    coverage: list[dict] = []
    changes: list[dict] = []
    ids: set[str] = set()
    for i, line in enumerate(lines):
        if L.heading_level(line) != 2:
            continue
        if "需求覆盖索引" in line:
            body = _section_body(lines, i, 2)
            header, rows = _first_table(body, ("阶段", "功能点", "原子", "模块行 ID"))
            if not header:
                header, rows = _first_table(body, ("阶段", "功能点", "原子", "模块行ID"))
            for cells in rows:
                row = _row_dict(header, cells)
                coverage.append({
                    "stage": _clean(row.get("阶段", "")),
                    "fp": _clean(row.get("功能点", "")),
                    "atom": _clean(row.get("原子", "")),
                    "row_id": _clean(row.get("模块行 ID", "") or row.get("模块行ID", "")),
                })
        elif "变更索引" in line:
            body = _section_body(lines, i, 2)
            header, rows = _first_table(body, ("行 ID", "归属键", "代码动作", "当前状态", "变更类型", "目标代码", "证据"))
            for cells in rows:
                row = _row_dict(header, cells)
                changes.append({
                    "row_id": _clean(row.get("行 ID", "")),
                    "owner": _clean(row.get("归属键", "")),
                    "base": _clean(row.get("基座落点", "")),
                    "new": _clean(row.get("新玩法落点", "")),
                    "guard": _clean(row.get("守卫", "")),
                    "action": _clean(row.get("代码动作", "")),
                    "current_state": _clean(row.get("当前状态", "")),
                    "change": _clean(row.get("变更类型", "")),
                    "target": _clean(row.get("目标代码", "")),
                    "evidence": _clean(row.get("证据", "")),
                })
    # 业务表 ID：只认表头中恰好有 ID 列的表
    for i, line in enumerate(lines):
        if L.heading_level(line) == 0:
            continue
        # 逐段收集表格；用下一标题作为边界
        body: list[str] = []
        level = L.heading_level(line)
        if level:
            body = _section_body(lines, i, level)
        for rows in _tables(body):
            header = rows[0]
            if "ID" not in header:
                continue
            idx = header.index("ID")
            for cells in rows[1:]:
                if idx < len(cells):
                    rid = _clean(cells[idx])
                    if rid:
                        ids.add(rid)
    return {"coverage": coverage, "changes": changes, "ids": ids}


def _doc_path(client_dir: Path, module: str) -> Path:
    return client_dir / MODULE_DOCS[module]


def check_modules(mod: Path, module: Optional[str] = None) -> tuple[list[dict], dict]:
    """模块文档只做存在性/无变更检查；覆盖由 stage 变更集保证。"""
    client_dir = mod / "blueprint/client"
    gaps: list[dict] = []
    stats = {"modules": 0, "coverage": 0, "changes": 0, "atoms": 0,
             "changed_atoms": len(changed_atoms(mod))}
    targets = list(MODULE_DOCS) if module in (None, "", "all") else [module]
    for m in targets:
        if m not in MODULE_DOCS:
            gaps.append(_gap("module_doc_missing", "%s 没有模块文档" % m))
            continue
        path = _doc_path(client_dir, m)
        if not path.is_file():
            gaps.append(_gap("module_doc_missing", "%s 缺 %s" % (m, path)))
            continue
        if not L.read_text(path).strip():
            gaps.append(_gap("module_doc_empty", "%s 为空" % path))
            continue
        stats["modules"] += 1
        if m == "interaction":
            gaps.extend(interaction_copy_gaps(mod, path))
            gaps.extend(interaction_flow_gaps(path))
    return gaps, stats


def _target_symbol(target: str) -> str:
    text = (target or "").replace("`", "").strip()
    if not text or text in ("—", "-", "－"):
        return ""
    parts = text.split("#")
    return parts[-1].strip() if len(parts) >= 2 else text


def _target_file_exists(target_file: str, file_map: dict, client_root: Path | None = None) -> bool:
    target = str(target_file or "").replace("\\", "/").strip()
    if not target:
        return False
    known = {str(path).replace("\\", "/") for path in (file_map or {}).values() if path}
    if target in known:
        return True
    return bool(client_root) and (Path(client_root) / target).is_file()


def derive_symbol_action(symbol: str, base_symbols: dict, file_map: dict,
                         marker: str = "", target_file: str = "",
                         client_root: Path | None = None) -> tuple[str, str, str]:
    """按基线判定 create/edit/delete。新增还是修改不由 stage 正文决定。

    create 只用于目标文件还不存在。已有文件上新增顶层符号仍是 edit。
    """
    in_base = _symbol_in_base(base_symbols, symbol)
    container = symbol.split(".", 1)[0] if "." in symbol else ""
    container_in_base = bool(container and base_symbols.get(container))
    container_exists = bool(container and (container_in_base or file_map.get(container)))
    file_exists = _target_file_exists(target_file, file_map, client_root)
    if marker == "删除步骤":
        return "delete", "delete", "baseline" if in_base else "extension"
    if (not container and in_base) or container_exists or in_base or file_exists:
        current = "baseline" if (in_base or container_in_base) else "extension"
        change = "override-baseline" if current == "baseline" else "modify"
        return "edit", change, current
    return "create", "add", "absent"


def _symbol_in_base(base_symbols: dict, symbol: str) -> bool:
    """符号是否属于基座：带容器的方法名必须同属一个容器类，裸方法名同名不算基座。"""
    if not symbol:
        return False
    if base_symbols.get(symbol):
        return True
    if "." not in symbol:
        return False
    container = symbol.split(".", 1)[0]
    hits = base_symbols.get(symbol.split(".")[-1])
    if isinstance(hits, dict):
        hits = [hits]
    return any(isinstance(hit, dict) and str(hit.get("class") or "") == container
               for hit in (hits or []))


def _stage_of(atom: str, index: dict | None = None) -> str:
    for stage in (index or {}).get("stages") or []:
        if any(a.get("id") == atom for a in stage.get("atoms") or []):
            return str(stage.get("id") or "")
    return ""


def _shared_changes(mod: Path, ident: dict, base_symbols: dict) -> list[dict]:
    """从模块文档业务表中读取带「变更说明 + 目标代码」的共享变更行。"""
    out = []
    for doc, filename in CLIENT_DOCS:
        path = mod / "blueprint/client" / filename
        if not path.is_file():
            continue
        for rows in _tables(L.read_lines(path)):
            if not rows:
                continue
            header = rows[0]
            if not all(c in header for c in ("ID", "变更说明", "目标代码")):
                continue
            idx = {name: header.index(name) for name in ("ID", "变更说明", "目标代码")}
            how_idx = header.index("怎么做") if "怎么做" in header else None
            for cells in rows[1:]:
                rid = cells[idx["ID"]].strip().strip("`") if idx["ID"] < len(cells) else ""
                note = cells[idx["变更说明"]].strip() if idx["变更说明"] < len(cells) else ""
                target = cells[idx["目标代码"]].strip().strip("`") if idx["目标代码"] < len(cells) else ""
                how = cells[how_idx].strip() if how_idx is not None and how_idx < len(cells) else ""
                if not rid or not note or not target:
                    continue
                symbol = _target_symbol(target)
                marker = "删除步骤" if "删除" in note else "新增步骤"
                target_ref = _target_ref_from_text(target, ident)
                root = Path(ident.get("client_code_root") or "")
                if root and not root.is_absolute():
                    root = Path.cwd() / root
                action, change, current = derive_symbol_action(
                    symbol, base_symbols, _class_file_map(mod, ident), marker,
                    str(target_ref.get("file") or ""), root if root else None)
                if current == "baseline":
                    owner = "基座+新玩法(%s/%s+%s/%s)" % (
                        ident.get("play_key"), ident.get("client_res_id"),
                        ident.get("game_key"), ident.get("game_id"))
                else:
                    owner = "新玩法(%s/%s)" % (ident.get("game_key"), ident.get("game_id"))
                out.append({
                    "doc": doc,
                    "section": "共享变更",
                    "stage": "",
                    "fp": "",
                    "atom": "",
                    "shared": True,
                    "gap": False,
                    "row": "shared:%s:%s" % (filename, rid),
                    "owner": owner,
                    "base": target if current == "baseline" else "",
                    "new": target if current != "baseline" else "",
                    "action": action,
                    "current_state": current,
                    "change": change,
                    "target": target,
                    "target_ref": target_ref,
                    "how": how,
                    "how_union": [how] if how else [],
                    "field_writes": [],
                    "evidence": "module:%s:%s" % (filename, rid),
                    "guard": "GameID === %s" % ident.get("game_id"),
                    "change_id": _change_id(doc, "shared:%s" % rid, target, "", change),
                })
    return out


def _convention_file(class_name: str, ident: dict) -> str:
    """View / Cmd 没有路径时，用本模块已经在用的目录。"""
    bundle = str(ident.get("client_res_id") or "").strip()
    if not bundle or not class_name:
        return ""
    if class_name.endswith("View"):
        return "assets/%s/script/layer/%s.ts" % (bundle, class_name)
    if class_name.endswith("Cmd"):
        return "assets/%s/script/protocol/gameCmd/%s.ts" % (bundle, class_name)
    return ""


def _change_symbol(change: dict) -> str:
    ref = change.get("target_ref") if isinstance(change.get("target_ref"), dict) else {}
    symbol = str((ref or {}).get("symbol") or "").strip().strip("`")
    if symbol:
        return symbol
    text = str(change.get("target") or "").replace("`", "").strip()
    if "#" in text:
        return text.split("#")[-1].strip()
    if "." in text and not text.endswith(".ts"):
        return text
    return ""


def _change_file(change: dict) -> str:
    ref = change.get("target_ref") if isinstance(change.get("target_ref"), dict) else {}
    return str((ref or {}).get("file") or "").replace("\\", "/").strip()


def _known_files(ident: dict, baseline: dict, file_map: dict) -> set:
    known = {str(path).replace("\\", "/") for path in (file_map or {}).values() if path}
    files = (baseline or {}).get("files") or {}
    if isinstance(files, dict):
        known.update(str(path).replace("\\", "/") for path in files)
    elif isinstance(files, list):
        known.update(str(path).replace("\\", "/") for path in files)
    root = Path(ident.get("client_code_root") or "")
    if root and not root.is_absolute():
        root = Path.cwd() / root
    return known, root


def _file_exists(file: str, known: set, root: Path) -> bool:
    file = str(file or "").replace("\\", "/")
    if not file:
        return False
    if file in known:
        return True
    return bool(root) and (root / file).is_file()


def _scaffold_rename(mod: Path) -> dict:
    change = L.read_yaml(L.change_path(mod))
    profile = str(change.get("project_profile") or "").strip()
    if not profile or not re.fullmatch(r"[A-Za-z0-9_-]+", profile):
        return {}
    try:
        from profile_yaml import resolve_skill_yaml

        path = resolve_skill_yaml(
            L.repo_root() / "skills/freeze-contract/freeze-contract-scaffold-skill",
            "scaffold.yaml",
        )
    except Exception:
        return {}
    data = L.read_yaml(path)
    return ((data.get("scaffold") or {}).get("rename") or {})


def _protocol_replacements(mod: Path, ident: dict) -> list[tuple[str, str]]:
    """脚手架模板协议名 → 本玩法协议名。只在两边名字不同时替换。"""
    rename = _scaffold_rename(mod)
    pairs = (
        ("series_proto", str(ident.get("logic_series") or "").strip()),
        ("game_proto", str(ident.get("logic_game") or "").strip()),
    )
    out = []
    for key, name in pairs:
        old = str(rename.get(key) or "").strip()
        if old and name and old != "%s_protocol" % name:
            out.append((old, "%s_protocol" % name))
    return out


def _rewrite_protocol_path(text: str, old_file: str, new_file: str) -> str:
    raw = str(text or "").replace("\\", "/")
    if raw == old_file:
        return new_file
    prefix = old_file + "#"
    if raw.startswith(prefix):
        return new_file + raw[len(old_file):]
    return str(text or "")


def _retarget_scaffold_protocols(mod: Path, ident: dict, changes: list) -> None:
    """变更集落笔时把模板协议改挂到系列/玩法协议，并记下模板删除。

    不编译 ts。文件当时还不存在，后面的对齐会把这些行保持为 create。
    """
    bundle = str(ident.get("client_bundle") or "").strip().strip("/")
    if not bundle:
        res = str(ident.get("client_res_id") or "").strip()
        bundle = "assets/%s" % res if res else ""
    if not bundle:
        return
    for old_stem, new_stem in _protocol_replacements(mod, ident):
        old_file = "%s/script/protocol/%s.ts" % (bundle, old_stem)
        new_file = "%s/script/protocol/%s.ts" % (bundle, new_stem)
        sample = None
        for change in changes:
            ref = change.get("target_ref") if isinstance(change.get("target_ref"), dict) else {}
            file = str(ref.get("file") or "").replace("\\", "/")
            target = str(change.get("target") or "").replace("\\", "/")
            if file != old_file and not target.startswith(old_file + "#") and target != old_file:
                continue
            if change.get("action") in ("delete", "no-change", "none"):
                continue
            sample = change
            symbol = str(ref.get("symbol") or "")
            if not symbol and "#" in target:
                symbol = target.split("#")[-1]
            change["target"] = "%s#%s" % (new_file, symbol) if symbol else new_file
            change["target_ref"] = {"file": new_file, "symbol": symbol}
            for key in ("base", "new"):
                if change.get(key):
                    change[key] = _rewrite_protocol_path(str(change.get(key)), old_file, new_file)
        if sample is None:
            continue
        if any(_change_file(c) == old_file and c.get("action") == "delete" for c in changes):
            continue
        changes.append({
            "doc": "client-protocol",
            "section": "scaffold rename",
            "stage": sample.get("stage") or "",
            "fp": sample.get("fp") or "",
            "atom": sample.get("atom") or "",
            "shared": False,
            "gap": False,
            "row": "scaffold:%s" % old_stem,
            "owner": sample.get("owner") or "",
            "base": old_file,
            "new": "",
            "action": "delete",
            "current_state": "baseline",
            "change": "delete",
            "target": old_file,
            "target_ref": {"file": old_file, "symbol": ""},
            "how": "脚手架用 %s 替换该模板，协议步编译新文件后删除" % new_stem,
            "how_union": ["脚手架用 %s 替换该模板，协议步编译新文件后删除" % new_stem],
            "field_writes": [],
            "evidence": "scaffold-rename",
            "guard": "",
            "code_assertion_ids": [],
            "depends_on": [],
            "blocked_by": [],
            "merge_mode": "",
            "events": [],
            "status": "active",
            "change_id": _change_id("client-protocol", "scaffold", old_file, "delete", "delete"),
        })


def _align_change_files(changes: list, ident: dict, baseline: dict, file_map: dict) -> None:
    """同一类共用一个路径。文件不存在是 create，文件已在则新符号是 edit。"""
    known, root = _known_files(ident, baseline, file_map)
    grouped: dict[str, dict] = {}
    for change in changes:
        symbol = _change_symbol(change)
        class_name = symbol.split(".", 1)[0] if symbol else ""
        if not class_name:
            continue
        bucket = grouped.setdefault(class_name, {"file": "", "rows": []})
        file = _change_file(change)
        if file and not bucket["file"]:
            bucket["file"] = file
        bucket["rows"].append((change, symbol))
    for class_name, bucket in grouped.items():
        file = bucket["file"] or _convention_file(class_name, ident)
        if not file:
            continue
        exists = _file_exists(file, known, root)
        for change, symbol in bucket["rows"]:
            if change.get("gap") or change.get("action") in ("delete", "no-change", "none"):
                continue
            change["target"] = "%s#%s" % (file, symbol)
            change["target_ref"] = {"file": file, "symbol": symbol}
            if exists and change.get("action") == "create":
                change["action"] = "edit"
                if change.get("current_state") == "absent":
                    change["current_state"] = "extension"
            elif not exists and change.get("action") in ("edit", "create"):
                change["action"] = "create"
                change["change"] = "add"
                change["current_state"] = "absent"
            if change.get("current_state") == "baseline":
                change["base"] = change["target"]
                change["new"] = ""
            else:
                change["base"] = ""
                change["new"] = change["target"]


def new_view_init_gaps(mod: Path) -> list[dict]:
    """基线和资源目录都没有的 View，链路里要有 Class.initUI。"""
    ident = L.identity(mod)
    baseline = L.read_json(runtime_dir(mod) / "client_baseline_index.json")
    symbols = baseline.get("symbols") or {}
    file_map = _class_file_map(mod, ident)
    seen: dict[str, bool] = {}
    for path in sorted(stage_dir(mod).glob("spec_stage_*.md")):
        parsed = parse_stage_file(path)
        for atom in (parsed.get("atoms") or {}).values():
            for row in atom.get("chain") or []:
                if row.get("attr") != "新增":
                    continue
                program = str(row.get("program") or "").strip().strip("`")
                if "." not in program or program.startswith("无"):
                    continue
                class_name, method = program.split(".", 1)
                class_name = class_name.strip()
                if not class_name.endswith("View"):
                    continue
                seen.setdefault(class_name, False)
                if method.strip() == "initUI":
                    seen[class_name] = True
    gaps = []
    for name in sorted(seen):
        if seen[name] or name in symbols or name in file_map:
            continue
        gaps.append(_gap("stage_new_view_init_missing",
                         "%s 是新界面，链路没有 %s.initUI" % (name, name)))
    return gaps


def _class_file_map(mod: Path, ident: dict) -> dict:
    root = Path(ident.get("client_code_root") or "")
    if not root.is_absolute():
        root = Path.cwd() / root
    bundle = str(ident.get("client_res_id") or "")
    base = root / "assets" / bundle
    out: dict[str, str] = {}
    if base.is_dir():
        for path in base.rglob("*.ts"):
            try:
                rel = path.relative_to(root).as_posix()
            except ValueError:
                continue
            out.setdefault(path.stem, rel)
            try:
                parsed = L.parse_ts(L.read_text(path), path.name)
            except Exception:
                continue
            for section in ("classes", "enums", "interfaces", "consts", "functions"):
                for name in (parsed.get(section) or {}):
                    out.setdefault(name, rel)
    return out


def _resolve_change_target(target: str, base_symbols: dict, file_map: dict, ident: dict) -> str:
    text = (target or "").replace("`", "").strip()
    if not text or text.startswith("无（") or ".ts" in text:
        return text
    class_name = text.split(".")[0].strip()
    file = file_map.get(class_name, "")
    if not file:
        # 只按完整符号或类名回退；不再用无类前缀的成员名兜底，否则新类里的
        # 通用成员名（xyid / initUI / dealData）会被解析到基座模板文件。
        info = base_symbols.get(text) or base_symbols.get(class_name)
        if isinstance(info, list) and info:
            file = str(info[0].get("file") or "")
        elif isinstance(info, dict):
            file = str(info.get("file") or "")
    if not file:
        file = _convention_file(class_name, ident)
    file = str(file).replace("\\", "/")
    match = re.match(r"assets/([^/]+)/(.+)$", file)
    if not match:
        return text
    bundle = str(ident.get("client_res_id") or match.group(1))
    return "assets/%s#%s#%s" % (bundle, match.group(2), text)


def _normalize_target_file(file: str, ident: dict) -> str:
    text = str(file or "").replace("\\", "/").strip()
    if "#" in text:
        left, right = text.split("#", 1)
        text = left.rstrip("/") + "/" + right.lstrip("/")
    bundle = str(ident.get("client_bundle") or "").rstrip("/")
    if text.startswith("script/") or text.startswith("base_mahjong/"):
        text = bundle + "/" + text
    return text


def _target_ref_from_text(target: str, ident: dict) -> dict:
    refs = L.parse_target_refs(target)
    if not refs:
        return {"file": "", "symbol": ""}
    first = refs[0]
    return {
        "file": _normalize_target_file(str(first.get("file_raw") or ""), ident),
        "symbol": str(first.get("symbol") or "").strip(),
    }


def _change_id(doc: str, atom: str, target: str, marker: str, change: str) -> str:
    raw = "|".join((doc, atom, target, marker, change))
    return "chg-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def build_changes_from_stages(mod: Path, use_contract: bool = True) -> tuple[list[dict], list[dict]]:
    """从 stage 需求流程的「变更」行生成 change set；use_contract=False 时从链路重算。"""
    ident = L.identity(mod)
    index = build_stage_index(mod)
    meta = {a["id"]: a for s in index["stages"] for a in s["atoms"]}
    baseline = L.read_json(runtime_dir(mod) / "client_baseline_index.json")
    base_symbols = baseline.get("symbols") or {}
    file_map = _class_file_map(mod, ident)
    rows: dict[tuple, dict] = {}
    gaps: list[dict] = []
    for path in sorted(stage_dir(mod).glob("spec_stage_*.md")):
        parsed = parse_stage_file(path, use_contract=use_contract)
        for flow in parsed.get("delta_flow") or []:
            if flow.get("unchanged"):
                continue
            changes = _real_changes(flow)
            if not changes:
                continue
            for change in changes:
                module = change.get("module", "")
                raw_target = change.get("target", "")
                target_ref = change.get("target_ref") if isinstance(change.get("target_ref"), dict) else {}
                if target_ref.get("file") and target_ref.get("symbol"):
                    target = str(raw_target or ("%s#%s" % (target_ref["file"], target_ref["symbol"])))
                else:
                    target = _resolve_change_target(raw_target, base_symbols, file_map, ident)
                    target_ref = _target_ref_from_text(target, ident)
                target_ref = {
                    "file": _normalize_target_file(str(target_ref.get("file") or ""), ident),
                    "symbol": str(target_ref.get("symbol") or "").strip(),
                }
                marker = change.get("marker", "")
                if module not in MODULES or marker == "沿用":
                    continue
                symbol = _target_symbol(target)
                if marker in ("新增步骤", "修改步骤", "删除步骤"):
                    root = Path(ident.get("client_code_root") or "")
                    if root and not root.is_absolute():
                        root = Path.cwd() / root
                    action, change_kind, current = derive_symbol_action(
                        symbol, base_symbols, file_map, marker,
                        str(target_ref.get("file") or ""), root if root else None)
                else:
                    action = "none"
                    current = "absent"
                    change_kind = "no-change-extension"
                if current == "baseline":
                    owner = "基座+新玩法(%s/%s+%s/%s)" % (
                        ident.get("play_key"), ident.get("client_res_id"),
                        ident.get("game_key"), ident.get("game_id"))
                else:
                    owner = "新玩法(%s/%s)" % (ident.get("game_key"), ident.get("game_id"))
                for atom_id in sorted(flow.get("atoms") or set()):
                    am = meta.get(atom_id) or {}
                    doc = "client-" + module
                    blocked_by = list(flow.get("blocked_by") or [])
                    status = "active"
                    if blocked_by and ("contract" in blocked_by or not target):
                        status = "blocked"
                    elif blocked_by or marker == "缺口":
                        status = "partial"
                    how_text = flow.get("how", "")
                    row = {
                        "doc": doc,
                        "section": "stage 需求流程",
                        "stage": _stage_of(atom_id, index),
                        "fp": am.get("fp", ""),
                        "atom": atom_id,
                        "shared": False,
                        "gap": marker == "缺口",
                        "row": "stage:%s:f%s:%s" % (atom_id, flow.get("index"), module),
                        "owner": owner,
                        "base": target if current == "baseline" else "",
                        "new": target if current != "baseline" else "",
                        "action": action,
                        "current_state": current,
                        "change": change_kind,
                        "target": target,
                        "target_ref": target_ref,
                        "how": how_text,
                        "how_union": [how_text] if how_text else [],
                        "field_writes": list(flow.get("field_writes") or []),
                        "evidence": "stage:%s:f%s:%s" % (atom_id, flow.get("index"), module),
                        "guard": ("GameID === %s" % ident.get("game_id")) if current == "baseline" else "",
                        "code_assertion_ids": list(flow.get("code_assertion_ids") or []),
                        "depends_on": list(flow.get("depends_on") or []),
                        "blocked_by": blocked_by,
                        "merge_mode": flow.get("merge_mode") or "",
                        "events": list(flow.get("events") or []),
                        "status": status,
                    }
                    row["change_id"] = _change_id(doc, atom_id, target, marker, change_kind)
                    key = (doc, atom_id, target, marker)
                    prev = rows.get(key)
                    if not prev:
                        rows[key] = row
                        continue
                    # 同一 (doc, atom, target, marker) 多行：how 与依赖取并集，禁止后写覆盖。
                    hows = list(prev.get("how_union") or [])
                    if how_text and how_text not in hows:
                        hows.append(how_text)
                    prev["how_union"] = hows
                    prev["how"] = "\n".join(hows)
                    for field in ("code_assertion_ids", "depends_on", "blocked_by", "events"):
                        merged = list(prev.get(field) or [])
                        for item in row.get(field) or []:
                            if item not in merged:
                                merged.append(item)
                        prev[field] = merged
                    if prev.get("status") != "blocked" and status == "blocked":
                        prev["status"] = "blocked"
                    elif prev.get("status") == "active" and status == "partial":
                        prev["status"] = "partial"
    for row in _shared_changes(mod, ident, base_symbols):
        key = (row["doc"], row["atom"], row["target"], row["row"])
        rows.setdefault(key, row)
    changes = list(rows.values())
    _retarget_scaffold_protocols(mod, ident, changes)
    _align_change_files(changes, ident, baseline, file_map)
    for c in changes:
        if not c["target"] and not c["gap"]:
            gaps.append(_gap("change_target_missing", "%s %s 缺目标代码" % (c["doc"], c["row"])))
        ref = c.get("target_ref") if isinstance(c.get("target_ref"), dict) else {}
        if (c.get("target") and not c.get("gap") and c.get("action") in ("edit", "create")
                and not str(ref.get("file") or "")):
            gaps.append(_gap("change_target_missing", "%s %s 缺目标文件" % (c["doc"], c["row"])))
        if c["change"] in {"add", "modify", "delete", "override-baseline"} and not c["target"]:
            gaps.append(_gap("change_target_missing", "%s %s 缺目标代码" % (c["doc"], c["row"])))
        expected = CHANGE_ACTIONS.get(c["change"])
        if expected and c["action"] not in expected:
            gaps.append(_gap("change_action_mismatch",
                             "%s %s 应对应 %s，实际 %s"
                             % (c["row"], c["change"], "/".join(sorted(expected)), c["action"])))
    actions_by_target: dict[tuple[str, str], set[str]] = {}
    for c in changes:
        if c.get("action") in (None, "", "none", "no-change"):
            continue
        ref = c.get("target_ref") if isinstance(c.get("target_ref"), dict) else {}
        key = (str(ref.get("file") or ""), str(ref.get("symbol") or c.get("target") or ""))
        if not key[1]:
            continue
        actions_by_target.setdefault(key, set()).add(str(c.get("action") or ""))
    for (file, symbol), actions in sorted(actions_by_target.items()):
        if len(actions) > 1:
            gaps.append(_gap("symbol_action_conflict",
                             "%s#%s 动作冲突：%s" % (file, symbol, " vs ".join(sorted(actions)))))
    covered = {c["atom"] for c in changes}
    for atom in sorted(changed_atoms(mod)):
        if atom not in covered:
            gaps.append(_gap("change_atom_missing", "%s 有新增/修改/删除步骤但未生成 change 行" % atom))
    return changes, gaps


def collect_code_assertions(mod: Path) -> list[dict]:
    """收集 stage 断言，附 atom/stage/fp，供 change set v3 与断言检查器使用。"""
    index = build_stage_index(mod)
    meta = {a["id"]: a for s in index["stages"] for a in s["atoms"]}
    out: list[dict] = []
    for path in sorted(stage_dir(mod).glob("spec_stage_*.md")):
        parsed = parse_stage_file(path)
        for atom_id, atom in (parsed.get("atoms") or {}).items():
            am = meta.get(atom_id) or {}
            for assertion in atom.get("code_assertions") or []:
                row = dict(assertion)
                row["atom"] = atom_id
                row["stage"] = _stage_of(atom_id, index)
                row["fp"] = am.get("fp", "")
                row["stage_source"] = path.name
                out.append(row)
    return out


def _file_hash_hex(path: Path) -> str:
    if not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _max_contract_version(mod: Path) -> int:
    value = 0
    for path in sorted(stage_dir(mod).glob("spec_stage_*.md")):
        parsed = parse_stage_file(path)
        for atom in (parsed.get("atoms") or {}).values():
            try:
                value = max(value, int(atom.get("contract_version") or 0))
            except (TypeError, ValueError):
                continue
    return value


def write_change_set(mod: Path) -> tuple[dict, list[dict]]:
    changes, gaps = build_changes_from_stages(mod)
    # 整个符号都 blocked 时，change set 也归一为 no-change，避免 plan 与 change_set 动作冲突。
    groups: dict[tuple[str, str], list[dict]] = {}
    for c in changes:
        ref = c.get("target_ref") if isinstance(c.get("target_ref"), dict) else {}
        key = (str(ref.get("file") or ""), str(ref.get("symbol") or c.get("target") or ""))
        groups.setdefault(key, []).append(c)
    for rows in groups.values():
        if not rows or not all(str(r.get("status") or "") == "blocked" for r in rows):
            continue
        for row in rows:
            row["action"] = "no-change"
            row["change"] = ("no-change-baseline" if str(row.get("current_state") or "") == "baseline"
                             else "no-change-extension")
            row["new"] = ""
    summary: dict[str, int] = {}
    for c in changes:
        key = c["change"] or "unknown"
        summary[key] = summary.get(key, 0) + 1
    status_counts: dict[str, int] = {}
    for c in changes:
        key = c.get("status") or "active"
        status_counts[key] = status_counts.get(key, 0) + 1
    assertions = collect_code_assertions(mod)
    ident = L.identity(mod)
    data = {
        "version": 4,
        "module": mod.name,
        "client_res_id": ident.get("client_res_id") or "",
        "generated_at": _now(),
        "generated_by": "tool-client-stage",
        "source": {
            "spec_stage_sha256": _stage_hash(mod).split(":", 1)[-1],
            "design_stage_sha256": _output_hash(mod).split(":", 1)[-1],
            "baseline_index_sha256": _file_hash_hex(runtime_dir(mod) / "client_baseline_index.json"),
            "stage_contract_version": _max_contract_version(mod),
        },
        "changes": changes,
        "code_assertions": assertions,
        "summary": summary,
        "counts": {
            "changes": len(changes),
            "assertions": len(assertions),
            "status": status_counts,
        },
    }
    path = runtime_dir(mod) / "client_change_set.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    if yaml is not None:
        path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=140),
                        encoding="utf-8", newline="\n")
    else:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")
    return data, gaps


def _stage_hash(mod: Path) -> str:
    h = hashlib.sha256()
    for path in sorted((mod / "brief/stages").glob("spec_stage_*.md")):
        h.update(path.name.encode("utf-8"))
        h.update(path.read_bytes())
    return "sha256:" + h.hexdigest()


def _output_hash(mod: Path) -> str:
    h = hashlib.sha256()
    for path in sorted(stage_dir(mod).glob("spec_stage_*.md")):
        h.update(path.name.encode("utf-8"))
        h.update(path.read_bytes())
    return "sha256:" + h.hexdigest()


def _file_hash(path: Path) -> str:
    if not path.is_file():
        return ""
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


# 收口在 accept 之后才写 phase，这一行不参与盖章。
_PHASE_LINE_RE = re.compile(r"(?m)^\s*phase\s*:\s*.+$")


def _change_hash(mod: Path) -> str:
    path = L.change_path(mod)
    if not path.is_file():
        return ""
    text = path.read_text(encoding="utf-8")
    text = _PHASE_LINE_RE.sub("", text, count=1)
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def accept_stage(mod: Path) -> dict:
    data = {
        "version": 2,
        "module": mod.name,
        "stage_hash": _stage_hash(mod),
        "output_hash": _output_hash(mod),
        "change_hash": _change_hash(mod),
        # 知识库按需维护，不得反向使设计阶段失效：字段保留为空，只为兼容旧读取方。
        "manifest_hash": "",
    }
    path = stage_done_path(mod)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")
    return data


def verify_stage_done(mod: Path) -> tuple[bool, str]:
    path = stage_done_path(mod)
    if not path.is_file():
        return False, "缺 %s" % path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return False, "无法解析 %s" % path
    checks = {
        "stage_hash": _stage_hash(mod),
        "output_hash": _output_hash(mod),
        "change_hash": _change_hash(mod),
    }
    # manifest_hash 不再参与判定：知识库已退出流程，按需生成/更新不能把 0-stage 判过期。
    # 旧 .stage-done 里的非空值是历史遗留，直接忽略，不要求重新 accept。
    for key, current in checks.items():
        if str(data.get(key) or "") != current:
            return False, "%s 与当前输入不一致" % key
    return True, "OK"

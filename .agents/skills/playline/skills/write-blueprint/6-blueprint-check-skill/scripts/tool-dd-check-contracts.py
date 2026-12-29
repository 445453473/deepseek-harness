#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-dd-check-contracts
# @layer: tool
# @stage: blueprint
# @profile: -
# @purpose: 通用契约 IR 校验：从已落盘名册/表格建 IR，跑少量游戏无关不变量
# @owners: sdd/blueprint/server
"""通用契约 IR 校验（原型）。

从 contract 名册与 blueprint 产物解析出实体/关系，只跑游戏无关的不变量：
引⽤存在、取值⼀致、归属唯⼀、覆盖完整、确定性。

用法:
  py -3 tool-dd-check-contracts.py --module-dir run/<module>
      [--schema <yaml>] [--json <path>] [--strict]

--schema 可覆盖默认列名映射；换模板只改 schema，不改本脚本。
示例：references/contracts/design_contract_schema.example.yaml
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

_COMMON = next((p / "scripts" / "common" for p in Path(__file__).resolve().parents
                if (p / "scripts" / "common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
import requirement_cards as cards  # noqa: E402
from bootstrap import resolve_workspace_path  # noqa: E402
from server import hld_proto_contract  # noqa: E402
from server import hld_config_contract  # noqa: E402
from server import fan_ident  # noqa: E402
SPEC_ID_RE = cards.REFERENCE
KMEMBER_RE = re.compile(r"\bk[A-Z][A-Za-z0-9]*\b")


def is_fan_ident(name: str) -> bool:
    return fan_ident.is_fan_ident(name)


def fan_stem(ident: str) -> str:
    return fan_ident.fan_stem(ident)
KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")

# IR schema 版本：字段增删时 +1，快照据此跳过「schema 升级」造成的假漂移。
SCHEMA_VERSION = 8

# 默认 schema：角色 -> 可能出现的列名。换模板只改这里或外部 --schema。
DEFAULT_SCHEMA = {
    "hld_config": {
        "table": "contract/hld_config.md",
        "key": ["JSON 字段名", "JSON key", "json_key", "配置 key", "key"],
    },
    "hld_flow": {
        "table": "contract/hld_flow.md",
        "atom": ["原子项 ID", "原子项ID", "编号"],
        "step": ["Step", "StepKey", "步骤"],
    },
    "hld_fan": {
        "table": "contract/hld_fan.md",
        "ident": ["枚举字段", "枚举", "ident"],
        "name": ["番型名称", "番名", "名称"],
    },
    "dd_config": {
        "table": "blueprint/server/dd_config.md",
        "key": ["JSON key", "json_key", "配置 key", "key"],
        "setter": ["SetXxx", "setter"],
        "default": ["缺省", "默认", "default"],
        "options": ["档位含义", "合法取值", "options", "档位"],
        "atom": ["原子项 ID", "原子项ID", "编号"],
        "strategy": ["策略"],
        "landing": ["落点"],
        "symbol": ["符号"],
    },
    "dd_logic": {
        "table": "blueprint/server/dd_logic.md",
        "atom": ["原子项 ID", "原子项ID", "编号"],
        "symbol": ["符号", "symbol"],
        "strategy": ["策略"],
    },
    "dd_init": {
        "table": "blueprint/server/dd_init.md",
        "stepkey": ["StepKey"],
        "strategy": ["策略"],
        "landing": ["落点"],
        "series": ["系列类"],
        "play": ["玩法类"],
    },
    "dd_define": {
        "table": "blueprint/server/dd_define.md",
        "symbol": ["符号", "symbol"],
    },
    "dd_data": {
        "table": "blueprint/server/dd_data.md",
        "field": ["字段", "field"],
    },
}


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    return here.parents[4]


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def load_schema(path: str | None) -> dict:
    if not path:
        return DEFAULT_SCHEMA
    if yaml is None:
        raise SystemExit("[ERR] 需要 PyYAML 才能读 --schema")
    raw = yaml.safe_load(read_text(Path(path))) or {}
    merged = {k: dict(v) for k, v in DEFAULT_SCHEMA.items()}
    for name, spec in (raw.get("tables") or {}).items():
        merged.setdefault(name, {}).update(spec or {})
    return merged


SEP_RE = re.compile(r"^\s*\|?[\s:\-|]+\|?\s*$")
ROW_RE = re.compile(r"^\s*\|.*\|\s*$")


def split_tables(text: str) -> list[list[dict[str, str]]]:
    """返回文件里的全部 markdown 表（每张表是行字典列表）。"""
    tables: list[list[dict[str, str]]] = []
    header: list[str] | None = None
    rows: list[dict[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not ROW_RE.match(line):
            if header and rows:
                tables.append(rows)
            header, rows = None, []
            continue
        if SEP_RE.match(line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if header is None:
            header = cells
            continue
        if len(cells) < len(header):
            cells.extend([""] * (len(header) - len(cells)))
        rows.append({header[i]: cells[i] for i in range(len(header))})
    if header and rows:
        tables.append(rows)
    return tables


def cell(row: dict[str, str], col: str | None) -> str:
    return (row.get(col) or "").strip().strip("`") if col else ""


def pick(rows: list[dict[str, str]], names: list[str]) -> str | None:
    if not rows:
        return None
    headers = list(rows[0].keys())
    for want in names:
        for head in headers:
            if head.strip().strip("`") == want:
                return head
    return None


def table_rows(module: Path, schema: dict, name: str) -> list[dict[str, str]]:
    spec = schema.get(name) or {}
    rel = spec.get("table")
    if not rel:
        return []
    path = module / rel
    if not path.is_file():
        return []
    rows: list[dict[str, str]] = []
    for table in split_tables(read_text(path)):
        if table and pick(
            table,
            ["原子项 ID", "JSON key", "JSON 字段名", "枚举字段", "Step", "StepKey", "符号", "字段"],
        ):
            rows.extend(table)
    return rows


def parse_config_spec(module: Path) -> list[dict]:
    path = module / "contract" / "hld_config.md"
    if not path.is_file():
        return []
    text = read_text(path)
    try:
        parsed = hld_config_contract.parse(text)
    except (OSError, ValueError):
        parsed = None
    if parsed is not None:
        return [{"key": str(it.get("key") or ""),
                 "type": str(it.get("type") or ""),
                 "scope": str(it.get("scope") or ""),
                 "key_source": str(it.get("key_source") or "")}
                for it in (parsed.get("items") or []) if str(it.get("key") or "")]
    for header, rows in hld_proto_contract.tables(text):
        if {"JSON 字段名", "类型"}.issubset(header):
            out = []
            for row in rows:
                if str(row.get("处置") or "").strip().strip("`") == "排除":
                    continue
                key = row["JSON 字段名"].strip().strip("`")
                if key in {"", "—", "-"}:
                    continue
                out.append({"key": key, "type": row["类型"].strip().strip("`"),
                            "scope": row.get("作用域", ""),
                            "key_source": row.get("key 来源", "").strip().strip("`")})
            return out
    return []


def parse_hld_config_messages(module: Path) -> list[str]:
    """读取协议概要中已冻结的配置袋名称。"""
    path = module / "contract" / "hld_proto.md"
    if not path.is_file():
        return []
    data = hld_proto_contract.parse(path.read_text(encoding="utf-8-sig"))
    return [name for name in data["messages"] if name.endswith("Config")]


def parse_proto_fields(module: Path) -> dict[str, set[str]]:
    path = module / "contract" / "hld_proto.md"
    if not path.is_file():
        return {}
    parsed = hld_proto_contract.parse(read_text(path))
    return {name: set(row.get("fields") or []) for name, row in parsed["messages"].items()}


ENUM_DECL_RE = re.compile(
    r"(?:enum\s+([A-Za-z_]\w*)|([A-Za-z_]\w*Type))\s*[：:]\s*"
)
ENUM_MEMBER_RE = re.compile(r"(k[A-Za-z0-9_]+)(?:\s*=\s*(\d+))?")
QUALIFIED_ENUM_RE = re.compile(r"\b([A-Za-z_]\w*)::(k[A-Za-z0-9_]+)\b")
IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _hld_copy_ident_ok(ident: str, tokens: set[str], types: set[str]) -> bool:
    """枚举名必须抄概要；概要不写的运行时结构体名允许另占。"""
    if ident in tokens or ident in types or ident.startswith("k"):
        return True
    return not ident.endswith("Type")


def parse_hld_define_freeze(module: Path) -> dict[str, object]:
    path = module / "contract" / "hld_define.md"
    if not path.is_file():
        return {"present": False, "tokens": [], "qualified": [], "members": [], "types": []}
    text = read_text(path)
    tokens = set(IDENT_RE.findall(text.replace("`", "")))
    qualified = sorted({"%s::%s" % pair for pair in QUALIFIED_ENUM_RE.findall(text.replace("`", ""))})
    members = sorted({pair.split("::", 1)[1] for pair in qualified} | {
        tok for tok in tokens if tok.startswith("k")
    })
    types = sorted({pair.split("::", 1)[0] for pair in qualified})
    return {
        "present": True,
        "tokens": sorted(tokens),
        "qualified": qualified,
        "members": members,
        "types": types,
    }


def define_hld_copy_gaps(ir: dict) -> list[str]:
    freeze = ir.get("hld_define") or {}
    if not freeze.get("present"):
        return []
    members = set(freeze.get("members") or [])
    types = set(freeze.get("types") or [])
    tokens = set(freeze.get("tokens") or [])
    qualified = set(freeze.get("qualified") or [])
    define_text = (ir.get("dd_texts12") or {}).get("dd_define.md", "")
    extra: list[str] = []
    for typ, member in QUALIFIED_ENUM_RE.findall(define_text.replace("`", "")):
        name = "%s::%s" % (typ, member)
        if name in qualified:
            continue
        if name not in extra:
            extra.append(name)
    for member in KMEMBER_RE.findall(define_text):
        if member not in members and member not in extra:
            extra.append(member)
    for row_syms in ir.get("define_syms") or []:
        if _hld_copy_ident_ok(row_syms, tokens, types):
            continue
        if row_syms not in extra:
            extra.append(row_syms)
    return extra


def parse_enums(module: Path, schema: dict) -> dict[str, dict[str, int]]:
    """dd_define 的枚举成员：枚举名 -> {kMember: value}。

    认 ``enum 名字：``，也认以 Type 结尾的旧写法。同一枚举分多行写时合并，不让后一行盖掉前一行。
    """
    rows = table_rows(module, schema, "dd_define")
    out: dict[str, dict[str, int]] = {}
    for row in rows:
        text = " ".join(cell(row, c) for c in row.keys()).replace("`", "")
        decls = list(ENUM_DECL_RE.finditer(text))
        for idx, decl in enumerate(decls):
            enum_name = decl.group(1) or decl.group(2)
            end = decls[idx + 1].start() if idx + 1 < len(decls) else len(text)
            body = text[decl.end() : end]
            members: dict[str, int] = {}
            nxt = 0
            for mm in ENUM_MEMBER_RE.finditer(body):
                name = mm.group(1)
                if mm.group(2) is not None:
                    nxt = int(mm.group(2))
                members[name] = nxt
                nxt += 1
            if members:
                out.setdefault(enum_name, {}).update(members)
    return out


def input_hashes(module: Path) -> dict[str, str]:
    rels = [
        "contract/hld_config.md",
        "contract/hld_proto.md",
        "contract/hld_flow.md",
        "contract/hld_fan.md",
        "blueprint/server/dd_define.md",
        "blueprint/server/dd_config.md",
        "blueprint/server/dd_logic.md",
        "blueprint/server/dd_init.md",
        "blueprint/server/dd_fantype.md",
        "blueprint/server/dd_algorithm.md",
        "blueprint/server/dd_context.md",
    ]
    out: dict[str, str] = {}
    for rel in rels:
        path = module / rel
        if path.is_file():
            out[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def normalize_ir(value):
    """把 IR 变成可比较的确定性结构：集合排序，去掉绝对路径与输入哈希。"""
    if isinstance(value, dict):
        return {
            k: normalize_ir(v)
            for k, v in sorted(value.items())
            if k not in ("root", "inputs")
        }
    if isinstance(value, (set, tuple)):
        return sorted(normalize_ir(v) for v in value)
    if isinstance(value, list):
        return [normalize_ir(v) for v in value]
    return value


def ir_hash(ir: dict) -> str:
    blob = json.dumps(normalize_ir(ir), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def build_ir(module: Path, schema: dict) -> dict:
    hld_rows = table_rows(module, schema, "hld_config")
    hld_key_col = pick(hld_rows, schema["hld_config"]["key"])
    hld_act_col = pick(hld_rows, ["处置"])
    parsed_keys = {str(it.get("key") or "") for it in parse_config_spec(module) if it.get("key")}
    hld_keys = parsed_keys or {
        cell(r, hld_key_col)
        for r in hld_rows
        if KEY_RE.match(cell(r, hld_key_col))
        and cell(r, hld_act_col) != "排除"
    }

    flow_rows = table_rows(module, schema, "hld_flow")
    flow_atom_col = pick(flow_rows, schema["hld_flow"]["atom"])
    flow_step_col = pick(flow_rows, schema["hld_flow"]["step"])
    step_atoms: dict[str, str] = {}
    for r in flow_rows:
        step = cell(r, flow_step_col)
        if not step or step in ("—", "-"):
            continue
        for rid in SPEC_ID_RE.findall(cell(r, flow_atom_col)):
            step_atoms[rid] = step

    fan_rows = table_rows(module, schema, "hld_fan")
    fan_col = pick(fan_rows, schema["hld_fan"]["ident"])
    fan_idents = {
        cell(r, fan_col)
        for r in fan_rows
        if fan_ident.ident_regex(right=r"[A-Z][A-Za-z0-9]*").fullmatch(cell(r, fan_col))
    }

    cfg_rows = table_rows(module, schema, "dd_config")
    key_col = pick(cfg_rows, schema["dd_config"]["key"])
    set_col = pick(cfg_rows, schema["dd_config"]["setter"])
    def_col = pick(cfg_rows, schema["dd_config"]["default"])
    opt_col = pick(cfg_rows, schema["dd_config"]["options"])
    atom_col = pick(cfg_rows, schema["dd_config"]["atom"])
    strat_col = pick(cfg_rows, schema["dd_config"].get("strategy") or [])
    land_col = pick(cfg_rows, schema["dd_config"].get("landing") or [])
    cfg = []
    for r in cfg_rows:
        key = cell(r, key_col)
        if not KEY_RE.match(key):
            continue
        cfg.append(
            {
                "key": key,
                "setter": cell(r, set_col),
                "default": cell(r, def_col),
                "options": cell(r, opt_col),
                "strategy": cell(r, strat_col),
                "landing": cell(r, land_col),
                "atoms": SPEC_ID_RE.findall(cell(r, atom_col)),
                "raw": " | ".join(cell(r, c) for c in r.keys()),
            }
        )

    logic_rows = table_rows(module, schema, "dd_logic")
    l_atom_col = pick(logic_rows, schema["dd_logic"]["atom"])
    l_sym_col = pick(logic_rows, schema["dd_logic"]["symbol"])
    l_str_col = pick(logic_rows, schema["dd_logic"]["strategy"])
    logic = [
        {
            "atoms": SPEC_ID_RE.findall(cell(r, l_atom_col)),
            "symbol": cell(r, l_sym_col),
            "strategy": cell(r, l_str_col),
        }
        for r in logic_rows
    ]

    server = module / "blueprint" / "server"
    logic_text = read_text(server / "dd_logic.md") if (server / "dd_logic.md").is_file() else ""
    init_text = read_text(server / "dd_init.md") if (server / "dd_init.md").is_file() else ""
    fantype_text = read_text(server / "dd_fantype.md") if (server / "dd_fantype.md").is_file() else ""
    loadbox_body = "\n".join(b for h, b in h3_sections(logic_text) if "LoadBox" in h)
    logic_bp = (
        logic_text.split("## 2.", 1)[1].split("## 3.", 1)[0]
        if "## 2." in logic_text
        else logic_text
    )
    texts12 = {
        name: sections12(read_text(server / name))
        for name in IDENT_STAR_FILES
        if (server / name).is_file()
    }
    init_rows = table_rows(module, schema, "dd_init")
    i_key_col = pick(init_rows, schema["dd_init"]["stepkey"])
    i_strat_col = pick(init_rows, schema["dd_init"]["strategy"])
    i_land_col = pick(init_rows, schema["dd_init"]["landing"])
    i_series_col = pick(init_rows, schema["dd_init"]["series"])
    i_play_col = pick(init_rows, schema["dd_init"]["play"])
    init_by_key = {}
    for row in init_rows:
        key = cell(row, i_key_col).strip("`")
        if key:
            init_by_key[key] = {
                "strategy": cell(row, i_strat_col),
                "landing": cell(row, i_land_col),
                "series": cell(row, i_series_col),
                "play": cell(row, i_play_col),
            }
    init_created = set(re.findall(r"CreateStep\s*<\s*([A-Za-z_]\w*)\s*>", init_text))
    strategy_path = module / "blueprint" / "runtime" / "step_strategy.md"
    strategy_by_key: dict[str, dict] = {}
    if strategy_path.is_file():
        for table in split_tables(read_text(strategy_path)):
            key_col = pick(table, ["StepKey"])
            if not key_col:
                continue
            for row in table:
                key = cell(row, key_col).strip("`")
                if key:
                    strategy_by_key[key] = {
                        "strategy": cell(row, pick(table, ["策略"])),
                        "landing": cell(row, pick(table, ["落点"])),
                        "class": cell(row, pick(table, ["焊装类"])),
                        "basis": cell(row, pick(table, ["派生依据"])),
                    }

    step_texts: dict[str, str] = {}
    step_listings: dict[str, list[dict[str, str]]] = {}
    for path in sorted(server.glob("dd_step_*.md")):
        stem = path.stem[len("dd_step_") :]
        if stem in STEP_ALIAS_TYPES:
            continue
        raw = read_text(path)
        step_texts[path.name] = (
            raw.split("## 2.", 1)[1].split("## 3.", 1)[0] if "## 2." in raw else raw
        )
        rows: list[dict[str, str]] = []
        for table in split_tables(raw):
            if pick(table, ["StepKey", "原子项 ID"]):
                rows.extend(table)
        step_listings[path.name] = rows
    define_rows = table_rows(module, schema, "dd_define")
    define_syms: set[str] = set()
    for row in define_rows:
        define_syms.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", cell(row, pick(define_rows, schema["dd_define"]["symbol"]))))
    data_rows = table_rows(module, schema, "dd_data")
    data_field_col = pick(data_rows, schema["dd_data"]["field"])
    data_fields = {
        ident
        for row in data_rows
        for ident in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", cell(row, data_field_col))
    }
    data_text = read_text(server / "dd_data.md") if (server / "dd_data.md").is_file() else ""
    data_bp = data_text.split("## 2.", 1)[1] if "## 2." in data_text else data_text
    dd_texts12 = {
        p.name: sections12(read_text(p)) for p in sorted(server.glob("dd_*.md")) if p.is_file()
    }
    flow_path = module / "contract" / "hld_flow.md"
    step_titles: list[str] = []
    for text in step_texts.values():
        step_titles.extend(title for title, _body in h3_sections(text))
    init_bp = init_text.split("## 2.", 1)[1] if "## 2." in init_text else init_text
    init_slots = dict(h3_sections(init_bp))
    flow_text = read_text(flow_path) if flow_path.is_file() else ""
    self_stepkeys = list(
        dict.fromkeys("%sStep" % stem for stem in re.findall(r"kGameExState([A-Z]\w*)", flow_text))
    )

    return {
        "module": module.name,
        "root": str(module),
        "hld_keys": hld_keys,
        "step_atoms": step_atoms,
        "fan_idents": fan_idents,
        "config": cfg,
        "logic": logic,
        "config_spec": parse_config_spec(module),
        "config_messages": parse_hld_config_messages(module),
        "proto": parse_proto_fields(module),
        "enums": parse_enums(module, schema),
        "dd_config_text": read_text(server / "dd_config.md") if (server / "dd_config.md").is_file() else "",
        "loadbox_spans": loadbox_spans(logic_text),
        "loadbox_body": loadbox_body,
        "logic_bp": logic_bp,
        "texts12": texts12,
        "step_texts": step_texts,
        "step_listings": step_listings,
        "define_syms": sorted(define_syms),
        "hld_define": parse_hld_define_freeze(module),
        "data_fields": sorted(data_fields),
        "data_bp": data_bp,
        "dd_texts12": dd_texts12,
        "self_stepkeys": self_stepkeys,
        "step_titles": step_titles,
        "init_slots": init_slots,
        "init_by_key": init_by_key,
        "init_created": sorted(init_created),
        "strategy_by_key": strategy_by_key,
        "context_text": read_text(server / "dd_context.md")
        if (server / "dd_context.md").is_file()
        else "",
        "dd_data_text": read_text(server / "dd_data.md") if (server / "dd_data.md").is_file() else "",
        "init12": sections12(init_text),
        "fantype12": sections12(fantype_text),
        "init_present": (server / "dd_init.md").is_file(),
        "fantype_present": (server / "dd_fantype.md").is_file(),
        "inputs": input_hashes(module),
    }


SET_RE = re.compile(r"\bSet[A-Z]\w*")
WELD_RE = re.compile(r"\b(?:CreateStep|AddNexts?|InitSuits|AddFanType)\b")


CONTAINS_PLACEHOLDER_RE = re.compile(r'contains\s*\(\s*["\']<[^"\']+>["\']\s*\)')
IDENT_STAR_FILES = (
    "dd_config.md",
    "dd_context.md",
    "dd_init.md",
    "dd_algorithm.md",
    "dd_fantype.md",
)
SKIP_SYMBOLS = {"", "—", "-", "–", "无", "blocked", "{待定}", "{待补}", "{查询函数名}"}
SLOT_SKIP_TITLES = {"调整", "新增", "复用", "①", "②", "③", "—", "-"}
WELD_VERBS = {"DelAllStep", "SetFirstStep", "CreateStep", "AddNext", "AddNexts", "SetNexts", "SetResultStep"}
STEP_ALIAS_TYPES = {
    "mkong",
    "ckong",
    "tkong",
    "nexttake",
    "selftake",
    "zhuangselftake",
}


def sections12(text: str) -> str:
    return text.split("## 3.", 1)[0] if "## 3." in text else text


def loadbox_spans(text: str) -> dict[str, str]:
    body = "\n".join(b for h, b in h3_sections(text) if "LoadBoxJsonConfig" in h)
    if not body:
        return {}
    hits = list(re.finditer(r'contains\s*\(\s*"([a-z0-9_]+)"\s*\)', body))
    out: dict[str, str] = {}
    for idx, m in enumerate(hits):
        end = hits[idx + 1].start() if idx + 1 < len(hits) else len(body)
        out[m.group(1)] = body[m.end() : end]
    return out


def is_adj(strategy: str) -> bool:
    return "新增" in strategy or "调整" in strategy


def h3_sections(text: str) -> list[tuple[str, str]]:
    heads = list(re.finditer(r"^###\s+(.+)$", text, re.MULTILINE))
    out: list[tuple[str, str]] = []
    for idx, m in enumerate(heads):
        end = len(text)
        if idx + 1 < len(heads):
            end = heads[idx + 1].start()
        h2 = re.search(r"^##\s+", text[m.end() :], re.MULTILINE)
        if h2:
            end = min(end, m.end() + h2.start())
        out.append((m.group(1).strip(), text[m.end() : end]))
    return out


def balanced_args(text: str, start: int) -> str:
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


def split_top_args(args: str) -> list[str]:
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


def declared_names(body: str, heading: str) -> set[str]:
    declared: set[str] = set()
    sig = re.search(r"(?:SendSceneOnRelink|Recommend)\w*\s*\(([^)]*)\)", heading + "\n" + body)
    if sig:
        for part in split_top_args(sig.group(1)):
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


def implied_json_key(setter: str) -> str:
    m = re.search(r"Set([A-Z][A-Za-z0-9]*)", setter or "")
    if not m:
        return ""
    return re.sub(r"(?<!^)([A-Z])", r"_\1", m.group(1)).lower()


def same_name_parent_consumed(row: dict) -> bool:
    setter = row.get("setter") or ""
    if "BaseData" in setter:
        return False
    implied = implied_json_key(setter)
    if not ("复用" in (row.get("strategy") or "") and "①" in (row.get("landing") or "")):
        return False
    if not implied or row.get("key") != implied:
        return False
    opts = row.get("options") or ""
    bool_like = setter.strip().strip("`").startswith("SetIs") or "Enable" in setter or setter.strip().endswith("Flag")
    if "关" in opts and "开" in opts and not bool_like:
        return False
    return True


try:
    from dd_step_entries import listing_accessors, step_entry_miss_ids, step_id_entries
except ImportError:  # pragma: no cover
    listing_accessors = None
    step_entry_miss_ids = None
    step_id_entries = None


NUM_MEMBER_RE = re.compile(
    r"(?<![\w])(\d+)\s*=\s*(?:(?!\bk[A-Z])[^\d|]{0,24}?)?\(?\s*(k[A-Z][A-Za-z0-9]*)"
)
MEMBER_NUM_RE = re.compile(
    r"\b(k[A-Z][A-Za-z0-9]*)\s*(?:=\s*(\d+)|[（(]\s*(\d+))"
)
BARE_GEAR_RE = re.compile(r"(?<![\w])(\d+)\s*=")


def gear_bindings(text: str) -> tuple[dict[str, int], list[int], list[str]]:
    """从一行里抽出成员和档位的一一对应。

    认 ``0=kMember``、``0=说明(kMember)``、``kMember=0``、``kMember（0``.
    同一成员写成两个档位时记入冲突。没有成员的 ``数字=`` 记入裸档。
    """
    pairs: dict[str, int] = {}
    conflicts: list[str] = []
    covered: list[tuple[int, int]] = []

    def add(member: str, value: int, span: tuple[int, int]) -> None:
        if is_fan_ident(member):
            return
        covered.append(span)
        prev = pairs.get(member)
        if prev is None:
            pairs[member] = value
            return
        if prev != value and member not in conflicts:
            conflicts.append(member)

    for match in NUM_MEMBER_RE.finditer(text):
        add(match.group(2), int(match.group(1)), match.span())
    for match in MEMBER_NUM_RE.finditer(text):
        add(match.group(1), int(match.group(2) or match.group(3)), match.span())
    bare: list[int] = []
    seen: set[int] = set()
    for match in BARE_GEAR_RE.finditer(text):
        if any(start <= match.start() < end for start, end in covered):
            continue
        value = int(match.group(1))
        if value in seen:
            continue
        seen.add(value)
        bare.append(value)
    bound = set(pairs.values())
    bare = [value for value in bare if value not in bound]
    return pairs, bare, conflicts


def enum_binding_gaps(ir: dict) -> tuple[list[str], list[str]]:
    """配置 enum 的每个档位必须等于所点枚举里该 kMember 的值。

    没点名 kMember、或同一成员写了两个档位，归 dd_config。
    点名的枚举没写入 dd_define，或成员值对不上，归 dd_define。
    只查这一行点名的枚举；同名枚举即使数字相同也不互相充数。
    """
    config_bad: list[str] = []
    define_bad: list[str] = []
    enums: dict[str, dict[str, int]] = ir["enums"]
    spec_by_key = {str(it.get("key") or ""): it for it in ir["config_spec"]}
    for row in ir["config"]:
        spec = spec_by_key.get(row["key"]) or {}
        if str(spec.get("type") or "") != "enum":
            continue
        if str(spec.get("key_source") or "") in ("code", "fixed"):
            continue
        pairs, bare, conflicts = gear_bindings(row["raw"])
        if conflicts:
            config_bad.append("%s: 成员 %s 在本行对应了多个档位" % (row["key"], conflicts))
        if bare:
            config_bad.append("%s: 有数字档但未点名 kMember %s" % (row["key"], bare))
        if not pairs:
            continue
        mentioned = list(dict.fromkeys(re.findall(r"\benum\s+([A-Za-z_]\w*)", row["raw"])))
        if mentioned:
            targets = {name: enums[name] for name in mentioned if name in enums}
            if not targets:
                define_bad.append("%s: 枚举 %s 未写入 dd_define" % (row["key"], "/".join(mentioned)))
                continue
        else:
            targets = {}
        bits: list[str] = []
        for member, value in pairs.items():
            owners = [name for name, table in targets.items() if member in table] if targets else [
                name for name, table in enums.items() if member in table
            ]
            if not owners:
                bits.append("%s=%s 未写入 dd_define" % (member, value))
                continue
            if len(owners) > 1:
                bits.append("%s 同时出现在 %s" % (member, "/".join(owners)))
                continue
            actual = (targets or enums)[owners[0]][member]
            if actual != value:
                bits.append("%s 在 %s 中是 %s，本行写成 %s" % (member, owners[0], actual, value))
        if bits:
            define_bad.append("%s: %s" % (row["key"], "；".join(bits)))
    return config_bad, define_bad


def check(ir: dict) -> list[dict]:
    findings: list[dict] = []

    def addcode(code: str, message: str, sample: list[str], file: str) -> None:
        findings.append(
            {
                "code": code,
                "message": message,
                "sample": sample[:20],
                "count": len(sample),
                "file": file,
            }
        )

    dd_keys = [c["key"] for c in ir["config"]]
    extra = sorted(set(dd_keys) - ir["hld_keys"])
    if extra:
        addcode("config.key_subset", "dd_config 用了 hld_config 未冻结的 key", extra, "dd_config.md")

    missing_fans = sorted(i for i in ir["fan_idents"] if i not in ir["dd_config_text"])
    if missing_fans:
        addcode("fan.coverage", "冻结番在 dd_config 没有倍率声明", missing_fans, "dd_config.md")

    both_keys = {
        str(it.get("key") or "")
        for it in ir["config_spec"]
        if str(it.get("scope") or "both") == "both" and str(it.get("key") or "")
    }
    # 汇总概要冻结的配置袋，覆盖系列袋与玩法层扩展袋。
    bag_names = list(ir.get("config_messages") or [])
    bag: set[str] = set()
    for name in bag_names:
        bag |= ir["proto"].get(name) or set()
    if not bag:
        # 尚无概要配置袋时保留现有 proto 字段检查。
        for _name, _fields in (ir.get("proto") or {}).items():
            if str(_name).endswith("Config"):
                bag |= set(_fields or [])
    missing_bag = sorted(both_keys - bag)
    if bag and missing_bag:
        addcode("config.bag", "scope=both 的 key 不在本局配置袋", missing_bag, "dd_config.md")

    owned: list[str] = []
    for row in ir["logic"]:
        if not is_adj(row["strategy"]) or "OnGameStart" not in row["symbol"]:
            continue
        for rid in row["atoms"]:
            if rid in ir["step_atoms"] and rid not in owned:
                owned.append(rid)
    if owned:
        addcode("owner.unique", "焊环已归 Step 的编号又在 dd_logic 写步骤", owned, "dd_logic.md")

    dup = sorted({k for k in dd_keys if dd_keys.count(k) > 1})
    if dup:
        addcode("determinism.dup_key", "dd_config 同一 JSON key 重复", dup, "dd_config.md")

    enum_bad, enum_define_bad = enum_binding_gaps(ir)
    if enum_bad:
        addcode("enum.binding", "配置档位未绑定枚举成员值", enum_bad, "dd_config.md")
    if enum_define_bad:
        addcode("enum.define_binding", "配置档位在 dd_define 没有对应枚举成员值", enum_define_bad, "dd_define.md")

    span_bad: list[str] = []
    for row in ir["config"]:
        span = ir["loadbox_spans"].get(row["key"])
        if span is None:
            continue
        fans = fan_ident.ident_regex(right=r"[A-Z][A-Za-z0-9]*").findall(row["setter"])
        need = ["SetFanMult"] + fans if fans else [
            name for name in SET_RE.findall(row["setter"]) if name != "SetFanMult"
        ]
        missing = [name for name in need if name not in span]
        if missing:
            span_bad.append("%s 缺 %s" % (row["key"], " / ".join(missing)))
    if span_bad:
        addcode("loadbox.setter", "LoadBox contains 段缺配置同格 setter", span_bad, "dd_logic.md")

    uncovered: list[str] = []
    for row in ir["config"]:
        if "不另开 key" in row["raw"]:
            continue
        if same_name_parent_consumed(row):
            continue
        if row["key"] not in ir["loadbox_spans"]:
            uncovered.append(row["key"])
    if uncovered:
        addcode("loadbox.key_coverage", "dd_config key 没有在 LoadBox 写 contains", uncovered, "dd_logic.md")

    placeholders: list[str] = []
    if CONTAINS_PLACEHOLDER_RE.search(ir["loadbox_body"]):
        placeholders.append('contains("<key>")')
    if fan_ident.star_regex().search(ir["loadbox_body"]):
        placeholders.append("番型 ident 占位")
    if re.search(r"\bSetXxx\b", ir["loadbox_body"]):
        placeholders.append("SetXxx")
    if placeholders:
        addcode("loadbox.placeholder", "LoadBox 段有占位", placeholders, "dd_logic.md")

    weld: list[str] = []
    for line in ir["logic_bp"].splitlines():
        if "禁止" in line:
            continue
        weld.extend(WELD_RE.findall(line))
    if weld:
        addcode("logic.weld", "Logic §2 写了焊环调用", list(dict.fromkeys(weld)), "dd_logic.md")

    star_use = fan_ident.star_use_regex()
    for name, text in ir["texts12"].items():
        for line in text.splitlines():
            if "禁止" in line:
                continue
            if star_use.search(line):
                addcode("ident.star", "清单/蓝图出现番型 ident 占位", ["番型 ident 占位"], name)
                break

    for name, text in ir["step_texts"].items():
        hits: list[str] = []
        if re.search(r"\bCreateStep\s*<", text):
            hits.append("CreateStep")
        if re.search(r"->AddNexts?\s*\(", text):
            hits.append("AddNext")
        if hits:
            addcode("step.weld", "step §2 写了焊环调用（应只在 Init）", hits, name)

    rec_msgs: list[tuple[str, str]] = []
    for msg in ir["proto"]:
        if msg.startswith("Msg") and msg.endswith("Rec"):
            stem = msg[3:-3]
            if stem:
                rec_msgs.append((msg, stem))
    missing_rec = [
        stem
        for _msg, stem in rec_msgs
        if not re.search(r"\b(?:Get|Set)%sRec\b" % re.escape(stem), ir["dd_data_text"])
    ]
    if missing_rec:
        addcode("data.rec_bag", "协议 Rec 在 Data 没有对应 GetXxxRec", missing_rec, "dd_data.md")

    missing_send = [
        msg
        for msg, stem in rec_msgs
        if not re.search(r"\bSend%sRec\b" % re.escape(stem), ir["context_text"])
    ]
    if missing_send:
        addcode("context.rec_send", "协议 Rec 在 Context 没有 SendXxxRec", missing_send, "dd_context.md")

    missing_roster = [key for key in ir["strategy_by_key"] if key not in ir["init_by_key"]]
    if missing_roster:
        addcode("init.roster_coverage", "roster 的 Step 没有占 Init 清单行", missing_roster, "dd_init.md")

    missing_stage = [key for key in ir["self_stepkeys"] if key not in ir["init_by_key"]]
    if missing_stage:
        addcode("init.stage_row", "自建阶段 StepKey 未占 Init 清单行", missing_stage, "dd_init.md")
    reused_stage = [
        key
        for key in ir["self_stepkeys"]
        if key in ir["init_by_key"] and not is_adj(ir["init_by_key"][key].get("strategy") or "")
    ]
    if reused_stage:
        addcode("init.stage_reuse", "自建阶段被标复用，Step 不能复用", reused_stage, "dd_init.md")

    created = set(ir["init_created"])
    class_bad: list[str] = []
    for key, row in ir["init_by_key"].items():
        if not is_adj(row.get("strategy") or ""):
            continue
        series = (row.get("series") or "").strip()
        if not series or series in SKIP_SYMBOLS:
            continue
        if series in created:
            continue
        if key in created and key != series:
            class_bad.append("CreateStep<%s> 应为 <%s>" % (key, series))
    if class_bad:
        addcode("init.createstep_class", "CreateStep 建错类（应为系列类）", class_bad, "dd_init.md")

    hooks: set[str] = set()
    for title in ir["step_titles"]:
        short = title.split("::")[-1].split("/")[-1].strip()
        if short in SLOT_SKIP_TITLES or short.endswith("Step"):
            continue
        if re.match(r"^[A-Z][A-Za-z0-9]*$", short):
            hooks.add(short)
    if hooks:
        skip = {
            "CommonGameInit",
            "InitStep",
            "InitSuits",
            "InitFanType",
            "AddFanType",
            "InitAlgorithm",
        } | SLOT_SKIP_TITLES
        hook_hits: list[str] = []
        for name, body in ir["init_slots"].items():
            if name in skip or any(verb in name for verb in WELD_VERBS):
                continue
            scanned = "\n".join(line for line in body.splitlines() if "禁止" not in line)
            if any(re.search(r"\b%s\b" % re.escape(hook), scanned) for hook in hooks):
                hook_hits.append(name)
        if hook_hits:
            addcode("init.step_hook", "Init 非焊装段写了本步钩子", hook_hits, "dd_init.md")

    define_syms = set(ir["define_syms"])
    define_text = ir["dd_texts12"].get("dd_define.md", "")
    copy_extra = define_hld_copy_gaps(ir)
    if copy_extra:
        addcode("define.hld_copy", "dd_define 符号不是 hld_define 冻结名的子集", copy_extra, "dd_define.md")

    dir_stems = re.findall(r"\bk([A-Z]\w*Dir)[A-Z]\w*", define_text)
    dir_missing = [s for s in dict.fromkeys(dir_stems) if s not in define_syms and (s + "Type") not in define_syms]
    if dir_missing:
        addcode("define.dir_enum_type", "方向枚举只有 k 值没有类型名", dir_missing, "dd_define.md")

    data_has_get = any(h.strip().strip("`").startswith("Get") for h, _ in h3_sections(ir["data_bp"]))
    if not data_has_get:
        point_hits = [
            name
            for name, text in ir["dd_texts12"].items()
            if name != "dd_data.md" and re.search(r"dd_data|写\s*Data|读\s*Data|入\s*Data", text)
        ]
        if point_hits:
            addcode("data.neighbor_point", "邻篇写了 Data 但 Data 篇没有 Get 格", point_hits, "dd_data.md")

    ft_text = ir["texts12"].get("dd_fantype.md", "")
    if ft_text:
        key_hits = [key for key in ir["hld_keys"] if "`%s`" % key in ft_text]
        if key_hits:
            addcode("fantype.config_key_read", "FanType 段读了创房配置 key", key_hits, "dd_fantype.md")
        ft_bp = ft_text.split("## 2.", 1)[1] if "## 2." in ft_text else ""
        merged: list[str] = []
        for title, _body in h3_sections(ft_bp):
            stems: list[str] = []
            fan_alt = fan_ident.alternation()
            for ident in re.findall(r"\b(?:IsFanType|(?:%s))[A-Z]\w*" % fan_alt, title):
                stem = ident[len("IsFanType") :] if ident.startswith("IsFanType") else fan_stem(ident)
                if stem and stem not in stems:
                    stems.append(stem)
            if len(stems) >= 2:
                merged.append(" / ".join("IsFanType" + stem for stem in stems))
        if merged:
            addcode("fantype.merged_heading", "一个 ### 标题并了多只番", merged, "dd_fantype.md")

    def layer_mark(text: str) -> str:
        matched = re.search(r"[①②③]", text or "")
        return matched.group(0) if matched else ""

    copy_hits: list[str] = []
    basis_hits: list[tuple[str, str]] = []
    for key, srow in ir["strategy_by_key"].items():
        if srow.get("strategy") == "未产出":
            continue
        irow = ir["init_by_key"].get(key)
        if irow is None:
            continue
        if irow.get("strategy") != srow.get("strategy"):
            copy_hits.append("%s 策略" % key)
        if layer_mark(irow.get("landing")) != layer_mark(srow.get("landing")):
            copy_hits.append("%s 落点" % key)
        want_cls = (srow.get("class") or "").strip()
        if want_cls and want_cls not in SKIP_SYMBOLS:
            have_cls = (irow.get("play") if "玩法" in (srow.get("landing") or "") else irow.get("series")) or ""
            if have_cls.strip().strip("`") != want_cls:
                copy_hits.append("%s 焊装类" % key)
            if srow.get("strategy") == "新增" and want_cls not in ir["init_created"]:
                copy_hits.append("CreateStep<%s>" % want_cls)
        if is_adj(srow.get("strategy") or "") and (srow.get("basis") or "") in SKIP_SYMBOLS:
            typ = key[:-4].lower() if key.endswith("Step") else key.lower()
            basis_hits.append((typ, key))
    if copy_hits:
        addcode("init.strategy_copy", "Init 清单没有照抄 step_strategy", copy_hits, "dd_init.md")
    root_dir = Path(ir.get("root") or ".")
    server_dir = root_dir / "blueprint" / "server"
    if listing_accessors is not None and step_entry_miss_ids is not None:
        try:
            skip = listing_accessors(server_dir)
            by_id: dict[str, dict[str, set[str]]] = {}
            for path in sorted(server_dir.glob("dd_step_*.md")):
                stem = path.stem[len("dd_step_") :]
                if stem in STEP_ALIAS_TYPES:
                    continue
                text = read_text(path)
                miss = step_entry_miss_ids(text, stem, None, skip)
                if miss:
                    addcode("step.entry_named", "step 编号没有点名入口", miss, path.name)
                for rid, found in step_id_entries(text, stem, None, skip).items():
                    by_id.setdefault(rid, {})[path.name] = found
            for rid, per_file in sorted(by_id.items()):
                entry_files: dict[str, list[str]] = {}
                for name, found in per_file.items():
                    for entry in found:
                        entry_files.setdefault(entry, []).append(name)
                for entry, files in sorted(entry_files.items()):
                    uniq = sorted(set(files))
                    if len(uniq) < 2:
                        continue
                    for name in uniq:
                        addcode(
                            "step.duplicate_entry",
                            "同号同入口在多个 step 重复",
                            ["%s@%s" % (rid, entry)],
                            name,
                        )
        except (OSError, ValueError, AttributeError):
            pass

    for typ, key in basis_hits:
        addcode(
            "init.strategy_basis",
            "step 派生依据为空",
            [key],
            "dd_step_%s.md" % typ,
        )

    key_by_type = {
        (key[:-4].lower() if key.endswith("Step") else key.lower()): key
        for key in ir["strategy_by_key"]
    }
    for name, rows in ir["step_listings"].items():
        stem = name[len("dd_step_") : -3]
        stepkey = key_by_type.get(stem)
        layer_bad: list[str] = []
        play_bad: list[str] = []
        for row in rows:
            series = (row.get("系列类") or "").strip().strip("`")
            play = (row.get("玩法类") or "").strip().strip("`")
            if stepkey and stepkey in (series, play):
                layer_bad.append(stepkey)
            if "新增" in (row.get("策略") or "") and (
                "玩法" in (row.get("落点") or "") or "③" in (row.get("落点") or "")
            ):
                if series.startswith("CommonGame") and play not in SKIP_SYMBOLS:
                    play_bad.append((row.get("符号") or row.get("StepKey") or series).strip("`"))
        if layer_bad:
            addcode("step.layer_class", "系列/玩法类写了框架类（没写该类）", layer_bad, name)
        if play_bad:
            addcode("step.play_layer", "玩法层新增却保留 CommonGame 系列类", play_bad, name)

    if ir.get("init_present"):
        init_bad = [ident for ident in ir["fan_idents"] if ident not in ir["init12"]]
        if init_bad:
            addcode("fan.init_coverage", "冻结番未在 Init 挂番出现", init_bad, "dd_init.md")

    if ir.get("fantype_present"):
        ft_bad: list[str] = []
        for ident in ir["fan_idents"]:
            alias = "IsFanType" + fan_stem(ident)
            if ident not in ir["fantype12"] and alias not in ir["fantype12"]:
                ft_bad.append(ident)
        if ft_bad:
            addcode("fan.fantype_coverage", "冻结番未在 FanType 出现", ft_bad, "dd_fantype.md")

    root = Path(ir.get("root") or ".")
    server = root / "blueprint" / "server"
    algo = server / "dd_algorithm.md"
    algo_text = read_text(algo) if algo.is_file() else ""
    algo_bp = algo_text.split("## 2.", 1)[1] if "## 2." in algo_text else algo_text

    heading_hits: list[str] = []
    if re.search(r"Recommend\*", algo_bp):
        heading_hits.append("Recommend*")
    if re.search(r"(?m)^###\s+.*\bInitFanType\b", algo_bp):
        heading_hits.append("InitFanType")
    if heading_hits:
        addcode("algorithm.heading", "Algorithm §2 出现 Recommend* 或 InitFanType", heading_hits, "dd_algorithm.md")

    rec_headings = " ".join(title for title, _body in h3_sections(algo_bp))
    called_recommend: set[str] = set()
    for text in ir["step_texts"].values():
        for line in text.splitlines():
            if "禁止" not in line:
                called_recommend.update(re.findall(r"GetAlgorithm\(\)\s*->\s*(Recommend\w+)\s*\(", line))
    missing_rec_head = sorted(name for name in called_recommend if not re.search(r"\b%s\b" % re.escape(name), rec_headings))
    if missing_rec_head:
        addcode(
            "algorithm.recommend_coverage",
            "Step 已调用的 Recommend 未在 Algorithm §2 声明",
            missing_rec_head,
            "dd_algorithm.md",
        )

    purity: list[str] = []
    declared_rec: dict[str, int] = {}
    for head, body in h3_sections(algo_bp):
        if "Recommend" not in head:
            continue
        sig = re.search(r"(Recommend\w+)\s*\(([^)]*)\)", head + "\n" + body)
        if sig:
            declared_rec[sig.group(1)] = len(split_top_args(sig.group(2)))
        for line in body.splitlines():
            for ident in re.findall(r"\b(?:Set|Get)[A-Z]\w*", line):
                purity.append("%s: %s" % (head, ident))
    if purity:
        addcode("recommend.purity", "Recommend 段出现外部访问器", purity, "dd_algorithm.md")

    ctx = server / "dd_context.md"
    if ctx.is_file():
        ctx_text = read_text(ctx)
        ctx_bp = ctx_text.split("## 2.", 1)[1] if "## 2." in ctx_text else ctx_text
        relink_bad: list[str] = []
        for head, body in h3_sections(ctx_bp):
            if "SendSceneOnRelink" not in head:
                continue
            declared = declared_names(body, head)
            for call in re.finditer(r"FillMsg\w*\s*\(", body):
                args = balanced_args(body, call.end() - 1)
                for arg in split_top_args(args):
                    token = arg.strip().lstrip("&*").strip()
                    if not re.fullmatch(r"[a-z_]\w*", token):
                        continue
                    if token in declared or token in {"msg", "seat", "this"}:
                        continue
                    if token.startswith(("k", "MV_", "INVALID")):
                        continue
                    relink_bad.append("%s: %s" % (head, token))
        if relink_bad:
            addcode("relink.args", "Relink 组包实参没有来源", relink_bad, "dd_context.md")

        send_bad: list[str] = []
        for head, body in h3_sections(ctx_bp):
            name = head.strip().strip("`")
            if not name.startswith("Send") or name.startswith("SendSceneOnRelink"):
                continue
            for line in body.splitlines():
                if "禁止" in line:
                    continue
                if "SendScene" in re.sub(r"SendSceneOnRelink\w*", "", line):
                    send_bad.append(head)
                    break
        if send_bad:
            addcode("context.send_channel", "业务 Send* 走了 SendScene", send_bad, "dd_context.md")

    by_file: dict[str, list[str]] = {}
    if declared_rec:
        for step in sorted(server.glob("dd_step_*.md")):
            text = read_text(step)
            for m in re.finditer(r"GetAlgorithm\(\)\s*->\s*(Recommend\w+)\s*\(", text):
                name = m.group(1)
                if name not in declared_rec:
                    continue
                args = balanced_args(text, m.end() - 1)
                got = len(split_top_args(args))
                if got != declared_rec[name]:
                    by_file.setdefault(step.name, []).append(
                        "%s 实参 %d，声明 %d" % (name, got, declared_rec[name])
                    )
    for name, items in sorted(by_file.items()):
        addcode("signature.recommend", "Recommend 调用与声明参数个数不一致", items, name)

    return findings


def render(ir: dict, findings: list[dict]) -> str:
    lines = [
        "# 契约校验（%s）" % ir["module"],
        "",
        "IR 哈希：`%s`" % ir_hash(ir),
        "",
        "结果：%s" % ("通过" if not findings else "失败"),
        "",
        "| 不变量 | 数量 |",
        "| --- | --- |",
    ]
    for f in findings:
        lines.append("| %s | %d |" % (f["code"], f["count"]))
    lines.extend(["", "## 明细", ""])
    if not findings:
        lines.append("- 无")
    for f in findings:
        lines.append("- `%s` %s（%d）" % (f["code"], f["message"], f["count"]))
        for item in f["sample"]:
            lines.append("  - %s" % item)
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--schema", default=None)
    parser.add_argument("--json", default=None)
    parser.add_argument("--snapshot", default=None, help="写确定性快照（输入哈希 + IR 哈希）")
    parser.add_argument("--compare", default=None, help="与快照比较；输入未变而 IR 变 = 不确定")
    args = parser.parse_args()

    module = Path(args.module_dir)
    if not module.is_absolute():
        module = resolve_workspace_path(str(module)).resolve()
    if module.name == "server":
        module = module.parent.parent
    schema = load_schema(args.schema)
    ir = build_ir(module, schema)
    findings = check(ir)
    digest = ir_hash(ir)

    def snapshot_path(raw: str) -> Path:
        path = Path(raw)
        return path if path.is_absolute() else module / path

    def write_snapshot(path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "version": 1,
                    "schema_version": SCHEMA_VERSION,
                    "inputs": ir["inputs"],
                    "ir_hash": digest,
                    "ir": normalize_ir(ir),
                },
                ensure_ascii=False,
                sort_keys=True,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
            newline="\n",
        )

    drift = False
    if args.compare:
        cpath = snapshot_path(args.compare)
        if cpath.is_file():
            try:
                old = json.loads(cpath.read_text(encoding="utf-8")) or {}
            except ValueError:
                old = {}
            same_inputs = (old.get("inputs") or {}) == ir["inputs"] and old.get(
                "schema_version"
            ) == SCHEMA_VERSION
            if same_inputs and old.get("ir_hash") and old.get("ir_hash") != digest:
                drift = True
                findings.append(
                    {
                        "code": "determinism.drift",
                        "message": "输入未变但 IR 变化（生成不确定）",
                        "sample": ["%s -> %s" % (old.get("ir_hash"), digest)],
                        "count": 1,
                        "file": "<package>",
                    }
                )
        if not drift:
            write_snapshot(cpath)

    if args.snapshot:
        write_snapshot(snapshot_path(args.snapshot))

    text = render(ir, findings)
    out = module / "blueprint" / "runtime" / "contract_report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    if args.json:
        Path(args.json).write_text(
            json.dumps({"module": ir["module"], "findings": findings}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    print(("OK" if not findings else "FAIL") + " contracts=%d report=%s" % (len(findings), out))
    for f in findings:
        print("- %s: %d" % (f["code"], f["count"]))
    return 0 if not findings else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except fan_ident.FanIdentConfigError as exc:
        print("FAIL 番型 ident 家族配置：%s" % exc)
        raise SystemExit(1)

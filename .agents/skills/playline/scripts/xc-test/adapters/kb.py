# -*- coding: utf-8 -*-
"""KbAdapter：基座知识库 → KbCase / test-config / extends 链。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from adapters import feature_rules as feature_rules_adapter
from core import artifacts, markdown, paths, registry
from core.model import KbCase

PARSER_VERSION = "4"
SCHEMA = "xflow-source-kb"
FEATURES = ("config", "settlement", "requirement")  # 另加类型插件名（registry.names()）

COL_ID = ("用例ID", "case_id", "用例 ID")
COL_MODE = ("模式", "mode")
COL_SCENE = ("场景流程", "场景", "scene")
COL_PLAYERS = ("支持人数", "players")
COL_POINT = ("验证点",)
COL_BOUNDARY = ("边界",)
COL_SOURCE = ("来源行", "来源")
COL_STATUS = ("状态", "status")
BOUNDARY_CN = {
    "正向": "positive", "负向": "negative", "边界": "boundary",
    "多候选": "multi", "多个": "multi",
}
STATUS_CN = {"已覆盖": "covered", "阻塞": "blocked", "豁免": "waived", "无需": "not_required"}


def _pick(row: dict[str, str], names: tuple[str, ...]) -> str:
    for name in names:
        if name in row:
            return str(row.get(name) or "").strip()
    return ""


def _players(raw: str) -> list[int]:
    text = str(raw or "").replace(" ", "")
    if not text:
        return [4]
    if text in ("4", "4p", "4人"):
        return [4]
    if "2" in text and "3" in text and "4" in text:
        return [4, 3, 2]
    out: list[int] = []
    for token in text.replace("/", ",").replace("、", ",").split(","):
        token = token.strip().rstrip("p人")
        if token.isdigit():
            out.append(int(token))
    return out or [4]


def mode_from_case_id(case_id: str, mapping: dict[str, str] | None = None) -> str:
    parts = str(case_id).split("-")
    mapping = mapping or {}
    for part in parts:
        if part in mapping:
            return mapping[part]
    return ""


def load_test_config(base: str) -> dict[str, Any]:
    path = paths.base_test_config(base)
    if not path.is_file():
        return {}
    return artifacts.read_yaml(path) or {}


def resolve_chain(base: str) -> list[str]:
    """返回 [父, ..., 子]；环或过深即失败。"""
    chain: list[str] = []
    current: str | None = str(base)
    seen: set[str] = set()
    while current:
        if current in seen:
            raise ValueError("KB extends 成环: %s" % current)
        seen.add(current)
        cfg = load_test_config(current)
        chain.append(current)
        parent = cfg.get("extends")
        current = str(parent) if parent not in (None, "", "null") else None
        if len(chain) > 8:
            raise ValueError("KB extends 过深: %s" % base)
    return list(reversed(chain))


def split_name_function(dimension: str) -> tuple[str, str]:
    """名 = 用例维度冒号前；功能项 = 冒号后。全角、半角冒号都认。没有功能项则功能为空。"""
    dim = (dimension or "").strip()
    for sep in ("：", ":"):
        if sep in dim:
            name, fn = dim.split(sep, 1)
            return (name.strip() or "—", fn.strip())
    return (dim or "—", "")


def card_name_function(text: str) -> tuple[str, str]:
    """名和功能项。用例维度带功能项时用它；否则用番型名 + 验什么首行。功能项为空则不过滤。"""
    raw = str(text or "")
    use = ""
    for ln in raw.splitlines():
        if not ln.startswith("| 用例维度 |"):
            continue
        parts = [p.strip() for p in ln.strip().strip("|").split("|")]
        use = parts[1] if len(parts) > 1 else ""
        break
    if not use and "\n" not in raw:
        use = raw.strip()
    name, fn = split_name_function(use)
    if fn:
        return name, fn
    if "\n" not in raw:
        return name, ""
    sem = markdown.kv_table(markdown.section_text(raw, "语义定义"))
    fan = str(sem.get("番型名") or "").strip()
    verify = markdown.section_text(raw, "验什么").strip()
    rule = next((ln.strip() for ln in verify.splitlines() if ln.strip()), "")
    if fan and rule:
        return fan, rule
    return name, ""


def same_name_and_function(left: str, right: str) -> bool:
    """同名且同功能才算同一张。只同名、功能项不同不算。"""
    a = str(left or "").strip()
    b = str(right or "").strip()
    if not a or not b or a in ("—", "-") or b in ("—", "-"):
        return False
    return split_name_function(a) == split_name_function(b)


def _card_fields(data_path: Path) -> dict[str, str]:
    """卡内登记/内容字段：`语义定义` + `4 人` 用例维度。过滤认名和功能项，不认验什么首行。"""
    if not data_path.is_file():
        return {}
    text = artifacts.read_text(data_path)
    out = dict(markdown.kv_table(markdown.section_text(text, "语义定义")))
    dimension = markdown.kv_table(markdown.section_text(text, "4 人")).get("用例维度")
    if dimension:
        out["用例维度"] = dimension
    verify = markdown.section_text(text, "验什么").strip()
    if verify:
        # 验证点只留给 mode_variant 比较。identical 认名和功能项，不认这一行。
        out["验证点"] = verify.splitlines()[0].strip()
        out.setdefault("场景流程", "")
    return out


def _parse_index(base: str, feature: str, rule_doc: dict[str, Any] | None = None) -> tuple[list[KbCase], list[str]]:
    index_path = paths.base_dir(base) / feature / "index.md"
    problems: list[str] = []
    rules = (rule_doc or {}).get("rules") or {}
    action_map = {str(v.get("label") or k): k for k, v in (rules.get("actions") or {}).items()}
    mode_map = {str(v): k for k, v in (rules.get("modes") or {}).items()}
    case_mode_map = (rules.get("case_id") or {}).get("mode_tokens") or {}
    if not index_path.is_file():
        return [], ["%s/%s: index.md 缺失" % (base, feature)]
    text = artifacts.read_text(index_path)
    tables = markdown.parse_tables(text)
    rows: list[dict[str, str]] = []
    for table in tables:
        if table and any(_pick(r, COL_ID) for r in table):
            rows = table
            break
    columns = list((rules.get("schema") or {}).get("index_columns") or [])
    if columns and rows and list(rows[0]) != columns:
        problems.append("%s/%s: index.md 列须为 %s，实际 %s"
                        % (base, feature, " | ".join(columns), " | ".join(rows[0])))
    cases: list[KbCase] = []
    for row in rows:
        case_id = _pick(row, COL_ID)
        if not case_id or case_id == "—":
            continue
        mode = mode_map.get(_pick(row, COL_MODE), _pick(row, COL_MODE)) or mode_from_case_id(case_id, case_mode_map)
        data_rel = "%s/data/%s.md" % (feature, case_id)
        data_path = paths.base_dir(base) / data_rel
        card = _card_fields(data_path)
        for col, value in row.items():
            if col in card and card[col] != value:
                problems.append("%s: index.%s=%s ≠ data %s" % (case_id, col, value, card[col]))
        # point 来自卡 ## 验什么；不再从语义表拼场景流程
        if "验证点" in card:
            row = {**row, "验证点": card["验证点"]}
        cases.append(KbCase(
            case_id=case_id,
            feature=feature,
            base=str(base),
            mode=mode,
            op=action_map.get(_pick(row, ("动作", "action")), _pick(row, ("动作", "action"))),
            scene=card.get("场景流程") or _pick(row, COL_SCENE),
            players=_players(_pick(row, COL_PLAYERS)),
            buttons=_pick(row, ("按钮权限",)),
            dimension=_pick(row, ("用例维度",)) or card.get("用例维度") or "",
            point=card.get("验证点") or _pick(row, COL_POINT),
            boundary=BOUNDARY_CN.get(_pick(row, COL_BOUNDARY), _pick(row, COL_BOUNDARY)),
            source=_pick(row, COL_SOURCE) or "kb-baseline",
            status=STATUS_CN.get(_pick(row, COL_STATUS), _pick(row, COL_STATUS)) or ("covered" if data_path.is_file() else "blocked"),
            data_path=data_rel if data_path.is_file() else "",
            extra={k: v for k, v in row.items()},
        ))
        if not data_path.is_file():
            problems.append("%s: data 缺失 %s" % (case_id, data_rel))
    if not cases:
        from core import baseline_kb

        base_id = baseline_kb.game_id()
        if base_id and str(base) != base_id:
            return cases, problems
        problems.append("%s/%s: 无用例" % (base, feature))
    return cases, problems


def other_bases(base: str) -> list[str]:
    """跨基座候选池：除本基座 extends 链外、带 test-config 的游戏基座。"""
    own = set(resolve_chain(base))
    if not paths.KB_ROOT.is_dir():
        return []
    return [p.name for p in sorted(paths.KB_ROOT.iterdir())
            if p.is_dir() and not p.name.startswith("_") and p.name not in own
            and (p / "test-config.yaml").is_file()]


def mismatch(case: KbCase, *, modes: list[str] | None, players: list[int] | None,
             fan_names: set[str] | None) -> str:
    """机械匹配：模式 / 人数 / 插件钩子 `kb_mismatch`（如名称须在 contract 表）。返回不匹配原因，匹配返回空串。"""
    if modes and case.mode and case.mode not in modes:
        return "模式 %s 不在模块模式 %s" % (case.mode, modes)
    if players and not set(case.players) & set(players):
        return "人数 %s 与模块 %s 无交集" % (case.players, players)
    typ = registry.feature_type().get(case.feature)
    return registry.call_hook(typ, "kb_mismatch", case, fan_names, default="") if typ else ""


def _candidate_fields(case: KbCase) -> dict[str, Any]:
    typ = registry.feature_type().get(case.feature)
    return registry.call_hook(typ, "kb_candidate_fields", case, default={}) if typ else {}


def _feature_rules(base: str, feature: str) -> dict[str, Any] | None:
    try:
        return feature_rules_adapter.load(base, feature)
    except (FileNotFoundError, ValueError):
        return None


def parse(base: str, features: list[str], *, module: str | None = None,
          modes: list[str] | None = None, players: list[int] | None = None,
          fan_names: set[str] | None = None) -> tuple[dict[str, Any], list[KbCase], list[str]]:
    """只收与模块事实匹配的用例：本基座链匹配即入集；其他基座匹配只进候选（复用由 base-cases.md 来源列表达）。"""
    chain = resolve_chain(base)
    problems: list[str] = []
    merged: dict[str, KbCase] = {}
    feature_state: dict[str, Any] = {}
    excluded: list[dict[str, str]] = []
    candidates: list[dict[str, Any]] = []

    def _check(case: KbCase) -> str:
        return mismatch(case, modes=modes, players=players, fan_names=fan_names)

    for feature in features:
        if feature not in FEATURES + registry.names():
            problems.append("未知 feature: %s" % feature)
            continue
        rule_doc = _feature_rules(chain[-1], feature)
        own: list[str] = []
        chain_issues: list[str] = []
        for base_id in chain:
            if not (paths.base_dir(base_id) / feature / "index.md").is_file():
                continue
            cases, issues = _parse_index(base_id, feature, rule_doc)
            chain_issues.extend(issues)
            for case in cases:
                reason = _check(case)
                if reason:
                    excluded.append({"base": base_id, "case_id": case.case_id,
                                     "feature": feature, "reason": reason})
                    continue
                merged[case.case_id] = case
                own.append(case.case_id)
        if own:
            chain_set = set(chain)
            chain_issues = [p for p in chain_issues
                            if not (p.endswith(": 无用例") and p.split("/", 1)[0] in chain_set)]
        problems.extend(chain_issues)
        for other in other_bases(base):
            if not (paths.base_dir(other) / feature / "index.md").is_file():
                continue
            cases, _issues = _parse_index(other, feature, _feature_rules(other, feature))
            for case in cases:
                if _check(case):
                    continue
                candidates.append({"base": other, "case_id": case.case_id, "feature": feature,
                                   "mode": case.mode, "dimension": case.dimension,
                                   **_candidate_fields(case), "status": "candidate"})
        index_rel = "%s/index.md" % feature
        feature_state[feature] = {
            "index": index_rel if (paths.base_dir(chain[-1]) / index_rel).is_file() else None,
            "cases": own,
        }
    test_config = load_test_config(chain[-1])
    doc = {
        "schema_version": SCHEMA,
        "base": str(chain[-1]),
        "extends": chain[-2] if len(chain) > 1 else None,
        "extends_chain": list(chain),
        "test_config": test_config,
        "match": {"modes": list(modes or []), "players": list(players or []),
                  "fan_names": sorted(fan_names) if fan_names is not None else None},
        "features": feature_state,
        "candidates": candidates,
        "excluded": excluded,
    }
    return doc, list(merged.values()), problems


def input_files(base: str, features: list[str], module: str | None = None) -> list[Path]:
    files: list[Path] = []
    for base_id in resolve_chain(base) + other_bases(base):
        files.append(paths.base_test_config(base_id))
        for feature in features:
            feature_dir = paths.base_dir(base_id) / feature
            index = feature_dir / "index.md"
            if index.is_file():
                files.append(index)
            data_dir = feature_dir / "data"
            if data_dir.is_dir():
                files.extend(sorted(data_dir.glob("*.md")))
    return [f for f in files if f.is_file()]

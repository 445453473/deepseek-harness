#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""客户端断言检查器。

读取 blueprint/runtime/client_assertions.yaml，用 TypeScript AST facts 检查
符号/事件/赋值/注册/调用/字段写入；v1 字符串断言保留兼容。

用法：
  py -3 tool-client-assertion-check.py --module-dir run/<module> --gate
退出码：0 无阻断；1 有阻断；2 工具错误。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO_ROOT / "scripts/client"))
import client_scope_lib as L  # noqa: E402
import client_code_model as M  # noqa: E402

def _sha256(path: Path) -> str:
    if not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stage_hash(mod: Path) -> str:
    h = hashlib.sha256()
    for path in sorted((mod / "blueprint/client/stages").glob("spec_stage_*.md")):
        h.update(path.name.encode("utf-8"))
        h.update(path.read_bytes())
    return h.hexdigest()


_CODE_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*|\d+")


def _is_code_token(value: str) -> bool:
    text = str(value or "").strip().strip("`")
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        text = text[1:-1].strip()
    if not text or re.search(r"[\u4e00-\u9fff\s]", text):
        return False
    return bool(re.fullmatch(_CODE_TOKEN_RE, text))


def _split(value) -> list[str]:
    if isinstance(value, list):
        raw = value
    else:
        raw = re.split(r"[、,，/；;]", str(value or ""))
    out = []
    for item in raw:
        text = str(item).replace("`", "").strip()
        if text and text not in ("无", "—", "-"):
            out.append(text)
    return out


def _client_root(mod: Path) -> Path:
    root = Path(L.identity(mod)["client_code_root"])
    return root if root.is_absolute() else Path(L.identity(mod)["client_code_root"])


def _strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return text


def _method_body(text: str, method: dict) -> str:
    start = int(method.get("body_start") or 0)
    end = int(method.get("body_end") or 0)
    if start and end and end > start:
        return text[start:end]
    return ""


def _method_facts(facts: dict, file: str, target: str) -> list[dict]:
    cls, _, member = target.partition(".")
    if not member:
        return []
    info = (M.file_facts(facts, file).get("classes") or {}).get(cls) or {}
    return [m for m in (info.get("methods") or []) if m.get("name") == member]


def _resolve_target(facts: dict, file: str, target: str) -> tuple[bool, list[dict]]:
    res = M.resolve_symbol(facts, target, file)
    return res.get("status") == "known", res.get("occurrences") or []


def _field_write_ok(facts: dict, file: str, target: str, item: dict, body: str) -> tuple[bool, str]:
    field = str(item.get("field") or item.get("target_field") or "").strip()
    source = str(item.get("source") or "").strip()
    transform = str(item.get("transform") or "").strip()
    if not _is_code_token(field) or not _is_code_token(source):
        return False, "unstructured"
    candidates = []
    for a in M.assignments(facts, file, container=target):
        lhs = str(a.get("lhs") or "")
        if M.field_matches(lhs, field):
            candidates.append(a)
    if not candidates:
        return False, "assignment-missing"
    if transform == "object":
        for a in candidates:
            rhs = str(a.get("rhs") or "")
            if not source or source in rhs or source in (a.get("rhs_sources") or []):
                return True, "object-subfield"
        return not source, "object-no-source"
    for a in candidates:
        if a.get("op") not in ("=", "mutation"):
            continue
        rhs = str(a.get("rhs") or "")
        if source and source not in rhs and source not in (a.get("rhs_sources") or []):
            continue
        if transform and a.get("transform") != transform:
            continue
        return True, "assignment"
    return False, "assignment-mismatch"


def _event_ok(facts: dict, file: str, target: str, item: dict, occurrences: list[dict]) -> tuple[bool, str]:
    raw_events = item.get("events")
    if not isinstance(raw_events, list):
        return False, "unstructured"
    expected = [str(event).strip() for event in raw_events if str(event).strip()]
    if not expected or any(not _is_code_token(event) for event in expected):
        return False, "unstructured"
    mode = str(item.get("mode") or "")
    actual: list[str] = []
    for occ in occurrences:
        actual.extend(occ.get("events") or [])
    missing = [e for e in expected if e not in actual]
    if missing:
        return False, "missing=" + "、".join(missing)
    if mode == "stacked":
        # 一个实现承载全部事件；同一事件不重复。
        for occ in occurrences:
            if not occ.get("is_overload") and set(expected).issubset(set(occ.get("events") or [])):
                if len(occurrences) == 1:
                    return True, "stacked"
        return False, "stacked-not-single"
    return True, "events"


def _legacy_target(parsed: dict, target: str) -> tuple[bool, str, list[str]]:
    if "." not in target:
        exists = target in (parsed.get("functions") or {}) or target in (parsed.get("consts") or {}) or target in (parsed.get("enums") or {})
        return exists, "", []
    cls, member = target.split(".", 1)
    info = (parsed.get("classes") or {}).get(cls) or {}
    for method in info.get("method_defs") or []:
        if method.get("name") == member:
            return True, method.get("body") or "", list(method.get("events") or [])
    if member in ((parsed.get("consts") or {}).get(cls) or {}).get("members", []):
        return True, "", []
    if member in ((parsed.get("enums") or {}).get(cls) or {}).get("members", []):
        return True, "", []
    return False, "", []


def _legacy_check(kind: str, target: str, item: dict, text: str, parsed: dict) -> tuple[bool, str]:
    exists, body, events = _legacy_target(parsed, target)
    if kind in ("symbol_exists", "member_exists"):
        return exists, "exists" if exists else "target_missing"
    if not exists:
        return False, "target_missing"
    if not body:
        body = text
    tokens = _split(item.get("expect") or "")
    if kind == "event_listen":
        missing = [x for x in tokens if x not in events]
        return not missing, "missing=" + "、".join(missing) if missing else "events"
    if kind in ("token_contains", "contains_all", "preserve_baseline", "preserve_guard"):
        missing = [x for x in tokens if x not in body]
        return not missing, "missing=" + "、".join(missing) if missing else "tokens-ok"
    if kind == "not_contains":
        hits = [x for x in tokens if x in body]
        return not hits, "hit=" + "、".join(hits) if hits else "absent"
    if kind == "field_write":
        for token in tokens:
            if "<-" in token:
                left, right = [x.strip() for x in token.split("<-", 1)]
                if left not in body or right not in body:
                    return False, "field-token-missing"
        return True, "checked"
    if kind == "event_dispatch":
        missing = [x for x in tokens if x not in text]
        return not missing, "missing=" + "、".join(missing) if missing else "dispatched"
    if kind == "cmd_register":
        regs = {r.get("cmd") for r in parsed.get("cmd_registrations") or []}
        missing = [x for x in tokens if x not in regs]
        return not missing, "missing=" + "、".join(missing) if missing else "registered"
    missing = [x for x in tokens if x not in body]
    return not missing, "missing=" + "、".join(missing) if missing else "tokens-ok"


def _check_item(facts: dict, file: str, item: dict, text: str, occurrences: list[dict],
                methods: list[dict]) -> tuple[bool, str, str]:
    kind = str(item.get("kind") or "")
    body = _strip_comments("\n".join(_method_body(text, m) for m in methods)) if methods else ""
    raw_tokens = item.get("tokens") if isinstance(item.get("tokens"), list) else []
    tokens = [str(token).strip() for token in raw_tokens if str(token).strip()]
    if kind in ("symbol_exists", "member_exists"):
        return True, "exists", "exists"
    if kind == "event_listen":
        ok, detail = _event_ok(facts, file, item.get("target") or "", item, occurrences)
        return ok, detail, detail
    if kind in ("field_write", "assignment"):
        ok, detail = _field_write_ok(facts, file, item.get("target") or "", item, body)
        return ok, detail, detail
    if kind == "cmd_register":
        cmd = str(item.get("cmd") or "").strip()
        if not _is_code_token(cmd):
            return False, "unstructured", ""
        regs = {str(r.get("cmd") or "") for r in (M.file_facts(facts, file).get("registrations") or [])}
        missing = [cmd] if cmd not in regs else []
        return not missing, "missing=" + "、".join(missing) if missing else "registered", ",".join(sorted(regs))
    if kind == "call_edge":
        callee = str(item.get("callee") or "").strip()
        if not _is_code_token(callee):
            return False, "unstructured", ""
        calls = M.calls(facts, file, caller=item.get("target") or "")
        missing = [callee] if not any(callee in str(c.get("callee") or "") for c in calls) else []
        return not missing, "missing=" + "、".join(missing) if missing else "called", "calls=%d" % len(calls)
    if kind == "event_dispatch":
        raw_events = item.get("events")
        if not isinstance(raw_events, list):
            return False, "unstructured", ""
        expected = [str(event).strip() for event in raw_events if str(event).strip()]
        if not expected or any(not _is_code_token(event) for event in expected):
            return False, "unstructured", ""
        dispatches = (M.file_facts(facts, file).get("dispatches") or [])
        missing = [x for x in expected if not any(x in " ".join(str(a) for a in (d.get("args") or [])) for d in dispatches)]
        return not missing, "missing=" + "、".join(missing) if missing else "dispatched", "dispatches=%d" % len(dispatches)
    if kind == "value_equals":
        target = str(item.get("target") or "")
        if item.get("value") is None or not str(item.get("value")).strip():
            return False, "unstructured", ""
        expected = str(item.get("value")).strip().strip("`")
        if re.search(r"方法体|派发|写入|组装|绑定", expected) or re.search(r"\s", expected):
            return False, "unstructured", ""
        cls, _, member = target.partition(".")
        fa = M.file_facts(facts, file)
        for kind_name in ("enums", "consts"):
            info = (fa.get(kind_name) or {}).get(cls) or {}
            for idx, m in enumerate(info.get("members") or []):
                if isinstance(m, dict) and m.get("name") == member:
                    actual = str(m.get("value") if m.get("value") is not None else "")
                    return actual == expected, "actual=%s" % actual, actual
                if not isinstance(m, dict) and str(m) == member:
                    values = info.get("values") or []
                    actual = str(values[idx]) if idx < len(values) else ""
                    return actual == expected, "actual=%s" % actual, actual
        return False, "value-target-missing", ""
    if kind in ("token_contains", "contains_all", "body_contains", "preserve_baseline", "preserve_guard"):
        if not tokens and _is_code_token(str(item.get("guard") or "")):
            tokens = [str(item.get("guard")).strip()]
        if not tokens or any(not _is_code_token(token) for token in tokens):
            return False, "unstructured", "unstructured"
        missing = [t for t in tokens if t not in body]
        forbid = _split(item.get("forbid_tokens") or "")
        hits = [t for t in forbid if t in body]
        ok = not missing and not hits
        detail = "missing=" + "、".join(missing) if missing else ("forbidden=" + "、".join(hits) if hits else "tokens-ok")
        return ok, detail, detail
    if kind == "not_contains":
        if not tokens or any(not _is_code_token(token) for token in tokens):
            return False, "unstructured", "unstructured"
        hits = [t for t in tokens if t in body]
        return not hits, "hit=" + "、".join(hits) if hits else "absent", "hit=%d" % len(hits)
    return False, "assertion_kind_unknown:%s" % kind, ""


REQUIRED_CHANGES = ("add", "modify", "delete", "override-baseline")
# 方法体子串和存在性查找只报告。value_equals / call_edge / event_* / field_write / cmd_register 仍阻断。
_REPORT_ONLY_KINDS = (
    "token_contains", "contains_all", "body_contains", "not_contains",
    "preserve_baseline", "preserve_guard", "symbol_exists", "member_exists",
)


def _blocks(kind: str, detail: str) -> bool:
    if str(detail).startswith("unstructured"):
        return False
    if kind in _REPORT_ONLY_KINDS:
        return False
    return True


def _coverage_findings(by_target: dict, plan_symbols: dict, contract_version: int,
                       strict_coverage: bool = False,
                       field_symbols: set[str] | None = None) -> tuple[list[dict], dict]:
    """覆盖类规则 + 强度画像（纯函数：只吃 assertions 索引与 plan）。

    存在性断言只报告。`strict_coverage=True` 才把 add/delete 的弱断言与无断言符号当阻断。
    modify/override 的纯存在性断言不阻断。
    """
    required_targets = [t for t, sp in plan_symbols.items() if sp.get("change") in REQUIRED_CHANGES]
    no_assertion = [t for t in required_targets if t not in by_target]
    findings: list[dict] = []
    for target in no_assertion:
        findings.append({"id": "none:%s" % target, "kind": "assertion_missing_for_symbol",
                         "target": target, "blocking": bool(strict_coverage),
                         "detail": "%s 是 %s，但没有任何断言"
                                   % (target, plan_symbols[target].get("change"))})
    existence_only = []
    for target, kinds in by_target.items():
        sp = plan_symbols.get(target) or {}
        if sp.get("change") not in REQUIRED_CHANGES:
            continue
        if not kinds or not all(k in ("symbol_exists", "member_exists") for k in kinds):
            continue
        # 类字段没有方法体，member_exists 已是可用的最强断言；字段写入由写入方方法断言覆盖。
        if target in (field_symbols or set()):
            continue
        existence_only.append(target)
        blocking = False if sp.get("change") in ("modify", "override-baseline") else bool(strict_coverage)
        findings.append({"id": "weak:%s" % target, "kind": "assertion_too_weak", "target": target,
                         "blocking": blocking,
                         "detail": "%s 是 %s，但断言只有 symbol_exists/member_exists"
                                   % (target, sp.get("change"))})
    return findings, _strength(by_target, plan_symbols, required_targets,
                               no_assertion, existence_only)


def check(mod: Path, assertions_path: Path, plan_path: Path,
          strict_coverage: bool = False) -> tuple[list[dict], dict]:
    data = L.read_yaml(assertions_path)
    assertions = data.get("assertions") or []
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.is_file() else {}
    symbol_files: dict[str, str] = {}
    plan_symbols: dict[str, dict] = {}
    for entry in plan.get("entries") or []:
        for symbol, sp in (entry.get("symbol_plans") or {}).items():
            symbol_files[symbol] = entry.get("file") or ""
            plan_symbols[symbol] = sp
    files = sorted({f for f in symbol_files.values() if f})
    facts = {}
    facts_error = ""
    if files:
        try:
            facts = M.extract_facts(_client_root(mod), files,
                                    out_path=mod / "land-source/runtime/client_ts_facts.json")
        except Exception as exc:  # noqa: BLE001
            facts_error = str(exc)

    # preserve_baseline 这类断言可以指向未进入 action plan 的基线符号；按 facts 反查文件。
    for file, fa in (facts.get("files") or {}).items():
        for cls, info in (fa.get("classes") or {}).items():
            for method in info.get("methods") or []:
                name = str(method.get("name") or "")
                if name:
                    symbol_files.setdefault("%s.%s" % (cls, name), file)
            for field in info.get("fields") or []:
                name = str(field.get("name") or "")
                if name:
                    symbol_files.setdefault("%s.%s" % (cls, name), file)

    findings: list[dict] = []
    stale: list[str] = []
    contract_version = 0
    if assertions:
        change_path = mod / "blueprint/runtime/client_change_set.yaml"
        change_set = L.read_yaml(change_path)
        contract_version = int((change_set.get("source") or {}).get("stage_contract_version") or 0)
        source = data.get("source") or {}
        if source:
            if source.get("change_set_sha256") and source["change_set_sha256"] != _sha256(change_path):
                stale.append("source.change_set_sha256")
            if source.get("stage_contract_sha256") and source["stage_contract_sha256"] != _stage_hash(mod):
                stale.append("source.stage_contract_sha256")
        else:
            if data.get("change_set_sha256") and data.get("change_set_sha256") != _sha256(change_path):
                stale.append("change_set_sha256")
            if data.get("stage_sha256") and data.get("stage_sha256") != _stage_hash(mod):
                stale.append("stage_sha256")

    legacy = bool(facts_error and int(data.get("version") or 1) < 2)
    if facts_error and not legacy:
        findings.append({"id": "facts", "kind": "facts_unavailable", "target": "",
                         "blocking": True, "detail": facts_error})

    for item in assertions:
        aid = str(item.get("id") or "")
        kind = str(item.get("kind") or "")
        target = str(item.get("target") or "").replace("`", "").strip()
        # FGUI 资产断言由 4-fgui/XML 清单核对，代码阶段没有可解析的 TS 目标。
        if target.startswith(("fgui.", "ui.")):
            continue
        file = symbol_files.get(target) or ""
        if not file:
            findings.append({"id": aid, "kind": kind, "target": target,
                             "blocking": _blocks(kind, "target 不在 action plan 中"),
                             "detail": "target 不在 action plan 中"})
            continue
        text = L.read_text(_client_root(mod) / file)
        if legacy:
            parsed = L.parse_ts(text, file)
            ok, detail = _legacy_check(kind, target, item, text, parsed)
            if not ok:
                findings.append({"id": aid, "kind": kind, "target": target,
                                 "actual": detail, "blocking": _blocks(kind, detail), "detail": detail})
            continue
        occurrences = M.symbol_occurrences(facts, target, file) if facts else []
        methods = _method_facts(facts, file, target) if facts else []
        exists = bool(occurrences)
        if kind not in ("not_contains", "token_contains", "contains_all", "body_contains") and not exists:
            findings.append({"id": aid, "kind": kind, "target": target,
                             "blocking": _blocks(kind, "target_missing"), "detail": "target_missing"})
            continue
        try:
            ok, detail, actual = _check_item(facts, file, item, text, occurrences, methods)
        except Exception as exc:  # noqa: BLE001
            ok, detail, actual = False, "checker_error:%s" % exc, ""
        if not ok:
            unstructured = str(detail).startswith("unstructured")
            findings.append({"id": aid,
                             "kind": "assertion_unstructured" if unstructured else kind,
                             "target": target,
                             "expect": item.get("callee") or item.get("events") or item.get("tokens") or item.get("value") or "",
                             "actual": actual, "blocking": _blocks(kind, detail), "detail": detail})

    by_target: dict[str, list[str]] = {}
    for item in assertions:
        target = str(item.get("target") or "").replace("`", "").strip()
        by_target.setdefault(target, []).append(str(item.get("kind") or ""))
    field_symbols: set[str] = set()
    for symbol in plan_symbols:
        cls, _, member = symbol.partition(".")
        if not member:
            continue
        info = (M.file_facts(facts, symbol_files.get(symbol) or "").get("classes") or {}).get(cls) or {}
        if any(str(f.get("name") or "") == member for f in info.get("fields") or []):
            field_symbols.add(symbol)
    coverage, strength = _coverage_findings(by_target, plan_symbols, contract_version,
                                            strict_coverage, field_symbols)
    findings.extend(coverage)

    for key in stale:
        findings.append({"id": "stale", "kind": "assertion_stale", "target": "",
                         "blocking": True, "detail": "%s 与当前产物不一致" % key})
    return findings, {"assertions": len(assertions), "stale": stale,
                      "facts_error": bool(facts_error), "strength": strength}


def _strength(by_target: dict, plan_symbols: dict, required_targets: list,
              no_assertion: list, existence_only: list) -> dict:
    """断言强度画像：只做度量，不影响阻断。"""
    by_kind: dict[str, int] = {}
    by_stage: dict[str, dict] = {}
    for target, kinds in by_target.items():
        for kind in kinds:
            by_kind[kind] = by_kind.get(kind, 0) + 1
        stages = [str(s) for s in ((plan_symbols.get(target) or {}).get("stages") or [])]
        for stage in stages or ["unknown"]:
            row = by_stage.setdefault(stage, {"targets": 0, "assertions": 0, "existence_only": 0})
            row["targets"] += 1
            row["assertions"] += len(kinds)
            if target in existence_only:
                row["existence_only"] += 1
    covered = [t for t in required_targets if t in by_target]
    total_assertions = sum(len(v) for v in by_target.values())
    existence = sum(1 for kinds in by_target.values() for k in kinds
                    if k in ("symbol_exists", "member_exists"))
    return {
        "required_targets": len(required_targets),
        "covered_targets": len(covered),
        "no_assertion": sorted(no_assertion),
        "existence_only": sorted(existence_only),
        "coverage_ratio": (round(len(covered) / len(required_targets), 3)
                           if required_targets else 1.0),
        "strict_ratio": (round((len(covered) - len(existence_only)) / len(required_targets), 3)
                         if required_targets else 1.0),
        # 整表里纯存在性断言占比：比 strict_ratio 更能反映"设计写得多实"
        "existence_ratio": (round(existence / total_assertions, 3)
                            if total_assertions else 0.0),
        "by_kind": dict(sorted(by_kind.items())),
        "by_stage": dict(sorted(by_stage.items())),
    }


def _write_strength(path: Path, strength: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 1, **strength}, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    lines = [
        "# 断言强度报告（只度量，不阻断）",
        "",
        "- 需要断言的符号：%d" % strength["required_targets"],
        "- 有断言的符号：%d（覆盖率 %.1f%%）" % (strength["covered_targets"],
                                               100 * strength["coverage_ratio"]),
        "- 强断言覆盖率（去掉纯存在性）：%.1f%%" % (100 * strength["strict_ratio"]),
        "- 纯存在性断言占比：%.1f%%" % (100 * strength["existence_ratio"]),
        "",
        "## 按 kind",
        "",
        "| kind | 条数 |",
        "| --- | --- |",
    ]
    for kind, count in strength["by_kind"].items():
        lines.append("| `%s` | %d |" % (kind, count))
    lines += ["", "## 按 stage", "", "| stage | 符号 | 断言 | 纯存在性 |", "| --- | --- | --- | --- |"]
    for stage, row in strength["by_stage"].items():
        lines.append("| %s | %d | %d | %d |"
                     % (stage, row["targets"], row["assertions"], row["existence_only"]))
    if strength["existence_only"]:
        lines += ["", "## 纯存在性断言（建议补 value_equals / field_write / event_listen）", ""]
        lines += ["- `%s`" % t for t in strength["existence_only"]]
    if strength["no_assertion"]:
        lines += ["", "## 完全没有断言的符号", ""]
        lines += ["- `%s`" % t for t in strength["no_assertion"]]
    path.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="客户端断言检查")
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--assertions", default="")
    parser.add_argument("--plan", default="")
    parser.add_argument("--out", default="")
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--require", action="store_true", help="无断言时失败")
    parser.add_argument("--strict-assertion-coverage", action="store_true",
                        help="把「符号无断言 / 只有存在性断言(add/delete)」当阻断；默认只报告")
    parser.add_argument("--strength-out", default="",
                        help="断言强度报告路径（缺省与 --out 同目录的 client_assertion_strength.json）")
    args = parser.parse_args(argv)
    try:
        mod = L.module_dir(args.module_dir)
        assertions_path = Path(args.assertions) if args.assertions else mod / "blueprint/runtime/client_assertions.yaml"
        plan_path = Path(args.plan) if args.plan else mod / "land-source/runtime/client_action_plan.json"
        findings, summary = check(mod, assertions_path, plan_path,
                                  strict_coverage=args.strict_assertion_coverage)
        # --gate 一律要求至少一条断言：空断言集等于没有语义校验，不能算通过。
        if (args.require or args.gate) and not summary["assertions"]:
            findings.append({"id": "none", "kind": "assertion_missing", "blocking": True,
                             "detail": "client_assertions.yaml 没有断言"})
    except Exception as exc:
        print("TOOL_ERROR: %s" % exc)
        return 2
    blocking = [f for f in findings if f.get("blocking")]
    out = Path(args.out) if args.out else mod / "land-source/runtime/client_assertion_check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"version": 2, "summary": summary, "findings": findings},
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    strength_path = (Path(args.strength_out) if args.strength_out
                     else out.with_name("client_assertion_strength.json"))
    _write_strength(strength_path, summary["strength"])
    print("断言检查: %s（断言 %d，阻断 %d）" % (out, summary["assertions"], len(blocking)))
    print("断言强度: %s（%d/%d 符号有断言，强断言 %.1f%%）"
          % (strength_path, summary["strength"]["covered_targets"],
             summary["strength"]["required_targets"], 100 * summary["strength"]["strict_ratio"]))
    for item in findings:
        print("  %s %s %s" % (item.get("id"), item.get("detail"), "BLOCK" if item.get("blocking") else "WARN"))
    if args.gate and blocking:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

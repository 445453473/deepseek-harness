#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-verify-atom-runtime-audit
# @layer: tool
# @stage: 6-test-verify
# @profile: -
# @purpose: 按场景卡把 AT 原子需求对到本轮运行证据，输出 passed/failed/not_covered/not_observable
# @owners: tools/test-verify

"""原子需求运行时审计（只读）。

  spec_items.json + bindings.yaml + atom_runtime_cards.yaml
        |
        v
  validate_cards()      AT 存在 / owner_unit 匹配 / repair_targets 在允许根内
        v
  EvidenceBundle        本轮 docker / browserlogs / selftest / result json
        v
  evaluate_card()       prerequisites -> expected/negative -> status
        v
  atom-runtime-result.json + atom-evidence.jsonl + scenario-coverage.json + 报告

只做确定性判定，不猜语义、不改业务代码。场景卡缺失时整轮 skip。
状态：passed / failed / not_covered / not_observable / not_applicable / inconclusive / blocked

用法：
  py -3 xc/tools/test-verify/tool-verify-atom-runtime-audit.py \
    --module-dir xtemp/<module> [--since <ISO8601>] [--gate] [--json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

COMMON = Path(__file__).resolve().parents[2] / "common"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

STAGE = "atom-runtime"
OUT_REL = Path("runtime") / "gates" / STAGE
CARDS_REL = Path("3-design") / "runtime" / "atom_runtime_cards.yaml"
SPEC_ITEMS_REL = Path("1-spec") / "runtime" / "spec_items.json"
BINDINGS_REL = Path("3-design") / "runtime" / "bindings.yaml"
PLAN_REL = Path("6-test-verify") / "runtime" / "verify_plan.json"
REPORT_NAME = "atom-runtime-repair-report.md"
HTML_REPORT_NAME = "atom-runtime-repair-report.html"
SUGGESTIONS_NAME = "repair-suggestions.json"

PASSED = "passed"
FAILED = "failed"
NOT_COVERED = "not_covered"
NOT_OBSERVABLE = "not_observable"
NOT_APPLICABLE = "not_applicable"
INCONCLUSIVE = "inconclusive"
BLOCKED = "blocked"

STATUSES = (PASSED, FAILED, NOT_COVERED, NOT_OBSERVABLE, NOT_APPLICABLE, INCONCLUSIVE, BLOCKED)
EVIDENCE_KINDS = ("docker_regex", "browser_regex", "selftest_phase", "result_step", "json_field", "ui_probe")
# ui_probe selector 前缀：ever:xxx 取"本轮是否曾经为真"（瞬时动画/飘分），采集端已剥离前缀写入
EVER_PREFIX = "ever:"

_BJT = timezone(timedelta(hours=8))


def now_bjt():
    """北京时间（UTC+8）字符串，用于报告生成时间。"""
    return datetime.now(tz=_BJT).strftime("%Y-%m-%d %H:%M:%S CST")


STATUS_ZH = {
    PASSED: "已验证",
    FAILED: "失败",
    NOT_COVERED: "未覆盖",
    NOT_OBSERVABLE: "不可观测",
    NOT_APPLICABLE: "不适用",
    INCONCLUSIVE: "证据冲突",
    BLOCKED: "阻断",
}

# 各状态的修复优先级；failed 最高，not_applicable 不给意见
STATUS_PRIORITY = {
    FAILED: "P0",
    INCONCLUSIVE: "P1",
    BLOCKED: "P1",
    NOT_COVERED: "P2",
    NOT_OBSERVABLE: "P2",
}
RESULT_FILES = {
    "server-compile": Path("runtime") / "gates" / "server" / "verify" / "server-compile-result.json",
    "server-runtime": Path("runtime") / "gates" / "server" / "verify" / "server-runtime-result.json",
    "server-selftest": Path("runtime") / "gates" / "server" / "verify" / "server-selftest-result.json",
    "client": Path("runtime") / "gates" / "client" / "verify" / "client-result.json",
    "client-runtime": Path("runtime") / "gates" / "client" / "verify" / "client-runtime-result.json",
}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def read_json(path: Path) -> dict:
    text = _read_text(path)
    if not text.strip():
        return {}
    try:
        return json.loads(text)
    except ValueError:
        return {}


def read_yaml(path: Path) -> dict:
    text = _read_text(path)
    if not text.strip():
        return {}
    try:
        return yaml.safe_load(text) or {}
    except yaml.YAMLError:
        return {}


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def parse_ts(raw) -> float:
    """ISO8601 或 epoch -> epoch 秒；无法解析返回 0。"""
    text = str(raw or "").strip()
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _norm_rel(path: Path, base: Path) -> str:
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _newer_than(path: Path, since: float) -> bool:
    if not since:
        return True
    try:
        return path.stat().st_mtime >= since
    except OSError:
        return False


class EvidenceBundle:
    """本轮运行证据；只读，带来源与 hash，供结果追溯。"""

    def __init__(self, module_dir: Path, plan: dict, since: float):
        self.module_dir = module_dir
        self.plan = plan
        self.since = since
        self.entries: list[dict] = []
        self.docker_text = ""
        self.browser_text = ""
        self.analysis: list[dict] = []
        self.selftest: dict = {}
        self.results: dict[str, dict] = {}
        self.ui_probe: dict = {}
        self._hit_cache: dict[tuple[str, str, str], tuple[bool, str]] = {}
        self._load()

    def regex_hit(self, kind: str, spec: dict) -> tuple[bool, str]:
        """正则判定；同 pattern+flags 只扫一次全文（结果缓存）。

        ponytail: 仍是 O(去重 pattern 数 × 全文字节)，日志到百 MB 且 pattern 上千
        时如仍有感，再改单遍逐行多 pattern 扫描。
        """
        pattern = str(spec.get("pattern") or "")
        flags = str(spec.get("flags") or "")
        key = (kind, pattern, flags)
        if key not in self._hit_cache:
            text = self.docker_text if kind == "docker_regex" else self.browser_text
            self._hit_cache[key] = _regex_hit(pattern, text, flags)
        return self._hit_cache[key]

    def _add(self, kind: str, path: Path, detail: str = "") -> None:
        text = _read_text(path)
        self.entries.append({
            "id": "E-%04d" % (len(self.entries) + 1),
            "kind": kind,
            "path": _norm_rel(path, self.module_dir),
            "sha256": sha256(text) if text else "",
            "bytes": len(text.encode("utf-8", "replace")),
            "detail": detail,
        })

    def _load(self) -> None:
        verify_dir = self.module_dir / "runtime" / "gates" / "server" / "verify"
        docker_chunks: list[str] = []
        for path in sorted(verify_dir.glob("docker-logs-*.log")):
            if not _newer_than(path, self.since):
                continue
            docker_chunks.append(_read_text(path))
            self._add("docker_logs", path)
        self.docker_text = "\n".join(docker_chunks)

        for path in sorted(verify_dir.glob("docker-analysis-*.json")):
            if not _newer_than(path, self.since):
                continue
            data = read_json(path)
            self._add("docker_analysis", path)
            for item in data.get("errors") or data.get("items") or []:
                if isinstance(item, dict):
                    self.analysis.append(dict(item, _source=path.name))

        for key, rel in RESULT_FILES.items():
            path = self.module_dir / rel
            if not path.is_file() or not _newer_than(path, self.since):
                continue
            data = read_json(path)
            self.results[key] = data
            self._add("result", path, key)
        self.selftest = self.results.get("server-selftest") or {}

        client_root = str((self.plan.get("paths") or {}).get("client_project_root") or "")
        if client_root:
            log_dir = Path(client_root) / ".cocoscli" / "logs" / "browserlogs"
            chunks: list[str] = []
            for path in sorted(log_dir.glob("browserlogs-*.json")) if log_dir.is_dir() else []:
                if not _newer_than(path, self.since):
                    continue
                chunks.append(_read_text(path))
                self._add("browserlogs", path)
            self.browser_text = "\n".join(chunks)

        probe = self.module_dir / OUT_REL / "ui-probe.json"
        if probe.is_file() and _newer_than(probe, self.since):
            self.ui_probe = read_json(probe)
            self._add("ui_probe", probe)

    def has_any(self) -> bool:
        return bool(self.entries)


def _regex_hit(pattern: str, text: str, flags: str = "") -> tuple[bool, str]:
    if not pattern:
        return False, ""
    re_flags = re.IGNORECASE if "i" in str(flags).lower() else 0
    try:
        match = re.search(pattern, text, re_flags)
    except re.error as exc:
        raise ValueError("正则非法: %s (%s)" % (pattern, exc))
    if not match:
        return False, ""
    line_start = text.rfind("\n", 0, match.start()) + 1
    line_end = text.find("\n", match.end())
    line = text[line_start: line_end if line_end >= 0 else len(text)]
    return True, line.strip()[:400]


def _json_path(data, dotted: str):
    cur = data
    for part in str(dotted or "").split("."):
        if not part:
            continue
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


def _refs_for_spec(bundle: EvidenceBundle, spec: dict) -> list[str]:
    """一条证据规格对应的原始证据文件 id（供结果追溯与分类 Agent 引用）。"""
    kind = str(spec.get("kind") or "")
    if kind in ("docker_regex", "browser_regex", "ui_probe"):
        want = {"docker_regex": "docker_logs", "browser_regex": "browserlogs", "ui_probe": "ui_probe"}[kind]
        return [e["id"] for e in bundle.entries if e["kind"] == want]
    if kind in ("result_step", "json_field", "selftest_phase"):
        key = "server-selftest" if kind == "selftest_phase" else str(spec.get("file") or "")
        return [e["id"] for e in bundle.entries if e["kind"] == "result" and e.get("detail") == key]
    return []


def _selftest_phase_hits(selftest: dict, phase: str) -> list[dict]:
    rows = []
    for item in selftest.get("phases") or []:
        if isinstance(item, dict) and str(item.get("phase") or "") == str(phase):
            rows.append(item)
    return rows


def check_evidence(spec: dict, bundle: EvidenceBundle) -> dict:
    """单条证据检查；返回 {ok, detail, evidence_refs_hint}。"""
    kind = str(spec.get("kind") or "").strip()
    if kind not in EVIDENCE_KINDS:
        return {"ok": False, "detail": "未知证据类型: %s" % (kind or "<empty>"), "unavailable": True}

    if kind == "docker_regex":
        hit, line = bundle.regex_hit("docker_regex", spec)
        return {"ok": hit, "detail": ("命中: " + line) if hit else "docker 日志未匹配 %s" % spec.get("pattern")}
    if kind == "browser_regex":
        hit, line = bundle.regex_hit("browser_regex", spec)
        return {"ok": hit, "detail": ("命中: " + line) if hit else "browser 日志未匹配 %s" % spec.get("pattern")}
    if kind == "selftest_phase":
        rows = _selftest_phase_hits(bundle.selftest, str(spec.get("phase") or ""))
        want = bool(spec.get("hit", True))
        ok = any(bool(r.get("hit")) == want for r in rows)
        return {"ok": ok, "detail": "selftest 阶段 %s hit=%s -> %s" % (
            spec.get("phase"), [r.get("hit") for r in rows] or "缺阶段", ok)}
    if kind == "result_step":
        data = bundle.results.get(str(spec.get("file") or "")) or {}
        if not data:
            return {"ok": False, "detail": "缺结果文件: %s" % spec.get("file"), "unavailable": True}
        step = str(spec.get("step") or "")
        status = str(spec.get("status") or "pass")
        rows = [s for s in (data.get("steps") or []) if isinstance(s, dict) and str(s.get("name")) == step]
        ok = any(str(r.get("status")) == status for r in rows)
        return {"ok": ok, "detail": "%s.steps[%s] 期望 %s -> %s" % (
            spec.get("file"), step, status, [r.get("status") for r in rows] or "缺步骤")}
    if kind == "json_field":
        if str(spec.get("file") or "") not in RESULT_FILES:
            return {"ok": False, "detail": "json_field 未知 file: %s" % spec.get("file"), "unavailable": True}
        data = bundle.results.get(str(spec.get("file") or "")) or {}
        if not data:
            return {"ok": False, "detail": "缺结果文件: %s" % spec.get("file"), "unavailable": True}
        value = _json_path(data, str(spec.get("path") or ""))
        want = spec.get("equals", True)
        ok = value == want
        return {"ok": ok, "detail": "%s:%s = %r (期望 %r)" % (spec.get("file"), spec.get("path"), value, want)}
    if kind == "ui_probe":
        if not bundle.ui_probe:
            return {"ok": False, "detail": "缺 ui-probe.json（本轮未做 UI 探针）", "unavailable": True}
        selector = str(spec.get("selector") or "")
        # ever: 前缀 = 历史查询，采集端写入 probes 时已去除前缀，审计查相同路径
        lookup = selector[len(EVER_PREFIX):] if selector.startswith(EVER_PREFIX) else selector
        probes = bundle.ui_probe.get("probes") or {}
        value = _json_path(probes, lookup) if isinstance(probes, dict) else None
        if value is None:
            # 采集工具明确记录未采集到（入口缺失/执行失败）→ 证据不可得，不是行为失败
            missed = {str(m.get("selector") or "") for m in (bundle.ui_probe.get("missing") or [])}
            if bundle.ui_probe.get("probe_fn_missing") or selector in missed or lookup in missed:
                return {"ok": False,
                        "detail": "ui_probe %s 未采集到（见 ui-probe.json missing）" % selector,
                        "unavailable": True}
        ok = value is not None and value is not False
        # 可选精确/集合断言：用于"播了哪个番型"这类值型探针
        if "equals" in spec:
            ok = value == spec.get("equals")
        elif "in" in spec:
            allowed = spec.get("in") or []
            ok = isinstance(allowed, list) and value in allowed
        hist = "（历史：本轮是否曾经为真）" if selector.startswith(EVER_PREFIX) else ""
        return {"ok": ok, "detail": "ui_probe %s = %r%s" % (selector, value, hist)}
    return {"ok": False, "detail": "未实现的证据类型", "unavailable": True}


def _eval_group(items, bundle: EvidenceBundle, *, mode: str) -> dict:
    """mode=all：全部命中；mode=any：任一命中。返回 {ok, rows, unavailable}。"""
    rows = []
    for spec in items or []:
        if not isinstance(spec, dict):
            rows.append({"spec": spec, "ok": False, "detail": "证据项不是对象", "unavailable": True})
            continue
        try:
            result = check_evidence(spec, bundle)
        except ValueError as exc:
            result = {"ok": False, "detail": str(exc), "unavailable": True}
        rows.append(dict(result, spec=spec))
    if not rows:
        return {"ok": mode == "all", "rows": [], "unavailable": False}
    if mode == "all":
        return {"ok": all(r["ok"] for r in rows), "rows": rows,
                "unavailable": all(r.get("unavailable") for r in rows)}
    return {"ok": any(r["ok"] for r in rows), "rows": rows,
            "unavailable": all(r.get("unavailable") for r in rows)}


def module_dir_from_plan(plan: dict) -> Path:
    raw = str(plan.get("module_dir") or "").strip()
    return Path(raw).resolve() if raw else Path.cwd()


def validate_cards(cards: dict, spec_index: dict, bindings: dict, plan: dict) -> tuple[list[dict], list[str]]:
    """返回 (有效卡片, 配置错误列表)。配置错误即整轮失败，不猜。"""
    errors: list[str] = []
    valid: list[dict] = []
    atoms = cards.get("atoms") or {}
    if not isinstance(atoms, dict):
        return [], ["atom_runtime_cards.yaml 的 atoms 必须是映射"]

    allowed_roots = [str((plan.get("paths") or {}).get(k) or "")
                     for k in ("server_code_root", "client_project_root")]
    allowed_roots = [r for r in allowed_roots if r]
    lanes = set(plan.get("effective_lanes") or [])

    for atom_id, card in atoms.items():
        atom_id = str(atom_id).strip()
        if not isinstance(card, dict):
            errors.append("%s: 卡片不是对象" % atom_id)
            continue
        if atom_id not in spec_index:
            errors.append("%s: 不在 1-spec/runtime/spec_items.json" % atom_id)
            continue
        mode = str(card.get("mode") or "").strip()
        if mode not in ("runtime", "ui", "config", "manual", "no_code"):
            errors.append("%s: mode 非法或缺失（%s）" % (atom_id, mode or "<empty>"))
            continue
        lane = str(card.get("lane") or "").strip()
        if lane not in ("server", "client"):
            errors.append("%s: lane 必须是 server|client" % atom_id)
            continue
        if lane not in lanes:
            continue
        binding = bindings.get(atom_id) or {}
        owner = str(card.get("owner_unit") or "").strip()
        bound_units = [str(u) for u in (binding.get("units") or [])]
        if owner and bound_units and owner not in bound_units:
            errors.append("%s: owner_unit=%s 不在 bindings.units=%s" % (atom_id, owner, bound_units))
            continue
        if mode in ("runtime", "ui"):
            if not str(card.get("scenario") or "").strip():
                errors.append("%s: mode=%s 必须声明 scenario" % (atom_id, mode))
                continue
            expected = (card.get("expected") or {}).get("all") or []
            if not expected:
                errors.append("%s: mode=%s 必须声明 expected.all" % (atom_id, mode))
                continue
        for raw in card.get("repair_targets") or []:
            target = str(raw or "").strip()
            if not target:
                continue
            target_path = Path(target).expanduser()
            if not target_path.is_absolute():
                target_path = (module_dir_from_plan(plan) / target_path).resolve()
            else:
                target_path = target_path.resolve()
            inside = False
            for root in allowed_roots:
                try:
                    target_path.relative_to(Path(root).resolve())
                    inside = True
                    break
                except ValueError:
                    continue
            if not inside:
                errors.append("%s: repair_targets 越界: %s（允许根：%s）" % (atom_id, target, allowed_roots))
        valid.append(dict(card, atom_id=atom_id, mode=mode, lane=lane, owner_unit=owner))
    return valid, errors


def evaluate_card(card: dict, spec_item: dict, binding: dict, bundle: EvidenceBundle) -> dict:
    atom_id = card["atom_id"]
    base = {
        "atom_id": atom_id,
        "title": str((spec_item or {}).get("title") or ""),
        "mode": card["mode"],
        "lane": card["lane"],
        "scenario_id": str(card.get("scenario") or ""),
        "owner_unit": card.get("owner_unit") or "",
        "status": INCONCLUSIVE,
        "evidence_refs": [],  # 按 AT 实际评定的证据归集，见 _refs_for_spec
        "reason": "",
        "expected": {"status": "skip", "missing": []},
        "negative": {"status": "skip", "hits": []},
        "prerequisites": {"status": "skip", "missing": []},
    }

    refs: list[str] = []

    def take(group: dict) -> None:
        for r in group.get("rows") or []:
            spec = r.get("spec")
            if isinstance(spec, dict):
                refs.extend(_refs_for_spec(bundle, spec))

    def seal() -> dict:
        base["evidence_refs"] = list(dict.fromkeys(refs))
        return base

    if card["mode"] == "no_code" or binding.get("no_code"):
        base["status"] = NOT_APPLICABLE
        base["reason"] = "no_code: %s" % (binding.get("no_code") or card.get("note") or "无代码落点")
        return seal()
    if card["mode"] in ("manual", "config"):
        base["status"] = NOT_OBSERVABLE
        base["reason"] = "mode=%s 不在本轮运行审计范围" % card["mode"]
        return seal()

    pre = _eval_group((card.get("prerequisites") or {}).get("all"), bundle, mode="all")
    take(pre)
    if not pre["ok"]:
        if pre.get("unavailable"):
            base["status"] = INCONCLUSIVE
            base["reason"] = "前置证据不可得"
        else:
            base["status"] = NOT_COVERED
            base["reason"] = "本轮未满足场景前置"
        base["prerequisites"] = {"status": "fail", "missing": [r["detail"] for r in pre["rows"] if not r["ok"]]}
        return seal()
    base["prerequisites"] = {"status": "pass", "missing": []}

    neg = _eval_group((card.get("negative") or {}).get("any"), bundle, mode="any")
    take(neg)
    if neg["ok"]:
        base["status"] = FAILED
        base["negative"] = {"status": "fail", "hits": [r["detail"] for r in neg["rows"] if r["ok"]]}
        base["reason"] = "反向证据命中"
        return seal()
    base["negative"] = {"status": "pass", "hits": []}

    exp = _eval_group((card.get("expected") or {}).get("all"), bundle, mode="all")
    take(exp)
    # 未命中证据项的 kind 集合，供修复意见按证据类型给动作
    miss_kinds = [str((r.get("spec") or {}).get("kind") or "") for r in exp["rows"]
                  if not r["ok"] and isinstance(r.get("spec"), dict)]
    miss_kinds = list(dict.fromkeys(k for k in miss_kinds if k))
    if exp["ok"]:
        base["status"] = PASSED
        base["expected"] = {"status": "pass", "missing": [], "kinds": []}
        base["reason"] = "场景已覆盖且正向证据完整"
        return seal()
    if exp.get("unavailable"):
        base["status"] = INCONCLUSIVE
        base["reason"] = "正向证据不可得（缺日志/探针）"
        base["expected"] = {"status": "unavailable",
                            "missing": [r["detail"] for r in exp["rows"] if not r["ok"]],
                            "kinds": miss_kinds}
        return seal()
    base["status"] = FAILED
    base["expected"] = {"status": "fail",
                        "missing": [r["detail"] for r in exp["rows"] if not r["ok"]],
                        "kinds": miss_kinds}
    base["reason"] = "场景已覆盖但正向证据缺失"
    return seal()


def summarize(rows: list[dict]) -> dict:
    stats = {status: 0 for status in STATUSES}
    for row in rows:
        stats[row["status"]] = stats.get(row["status"], 0) + 1
    return stats


def _html_esc(text) -> str:
    """HTML 转义（用于独立 html 报告）。"""
    from html import escape
    return escape(str(text or ""))


def suggest_for(row: dict, card: dict) -> list[dict]:
    """按状态 + 证据缺口推导确定性修复意见（不做根因猜测；根因定位看分类 Agent）。"""
    status = row["status"]
    if status in (PASSED, NOT_APPLICABLE):
        return []
    pri = STATUS_PRIORITY.get(status, "P2")
    owner = str(row.get("owner_unit") or "")
    targets = [str(t) for t in (card.get("repair_targets") or [])]
    out: list[dict] = []

    if status == FAILED:
        neg_hits = (row.get("negative") or {}).get("hits") or []
        if neg_hits:
            out.append({"priority": pri, "action":
                        "出现禁止行为（%s）：定位 %s 对应实现消除该行为，重跑场景并重新取证"
                        % ("; ".join(str(x) for x in neg_hits)[:120], owner or "对应 owner_unit")})
        kinds = (row.get("expected") or {}).get("kinds") or []
        missing = (row.get("expected") or {}).get("missing") or []
        kind_action = {
            "docker_regex": "服务端正向证据缺失：确认行为已实现且在本场景触发；"
                            "核对场景卡 docker pattern 与当轮 logic-host 日志关键词（以当轮代码为准）",
            "browser_regex": "客户端正向证据缺失：确认客户端行为与日志埋点；核对 browser pattern",
            "selftest_phase": "自测阶段断言未命中：确认阶段关键词推导覆盖该阶段，或补自测场景",
            "result_step": "结果 JSON 缺指定步骤/状态：确认对应 verify 节点已执行并产出 result",
            "json_field": "结果 JSON 字段取值不符：核对该字段口径与产出节点",
            "ui_probe": "缺 UI 探针证据：补 ui-probe.json 探针产出后重跑",
        }
        if kinds:
            for kind in kinds:
                out.append({"priority": pri, "action": kind_action.get(
                    kind, "正向证据缺失（%s）：核对行为实现与证据可得性" % kind)})
        elif missing:
            out.append({"priority": pri, "action":
                        "正向证据缺失（%s）：核对行为实现与证据可得性"
                        % "; ".join(str(x) for x in missing)[:120]})
    elif status == NOT_COVERED:
        out.append({"priority": pri, "action":
                    "场景前置未发生：确认 prerequisites 是否本轮可达；"
                    "补可控触发路径（场景回放或对局）后重判，禁止当作失败"})
    elif status == INCONCLUSIVE:
        out.append({"priority": pri, "action":
                    "证据不可得：按缺口补产物（日志/探针/结果文件）或补场景卡与埋点后重跑；"
                    "证据补齐前不得算通过"})
    elif status == NOT_OBSERVABLE:
        out.append({"priority": pri, "action":
                    "mode 不在运行审计范围：安排人工验收，或改造为 runtime/ui 模式的可自动判定场景卡"})
    elif status == BLOCKED:
        out.append({"priority": pri, "action":
                    "上游节点阻断：先解除依赖节点失败，再重跑审计"})

    if targets:
        out.append({"priority": "P3", "action":
                    "修复落点（repair_targets）：%s" % ", ".join(targets)})
    else:
        out.append({"priority": "P3", "action":
                    "场景卡未配置 repair_targets：如需自动修复，先在卡片登记允许修改的文件（位于 server/client 根内）"})
    if owner:
        out.append({"priority": "P3", "action":
                    "归属单元：%s（可在 dd 与 bindings 中定位实现与协议）" % owner})
    return out


def build_suggestion_items(rows: list[dict], card_by_id: dict) -> list[dict]:
    """为非 passed 的 AT 组装修复意见条目（保序）。"""
    items = []
    for row in rows:
        if row["status"] in (PASSED, NOT_APPLICABLE):
            continue
        card = card_by_id.get(row["atom_id"]) or {}
        gaps = list((row.get("expected") or {}).get("missing") or [])
        gaps += list((row.get("negative") or {}).get("hits") or [])
        gaps += list((row.get("prerequisites") or {}).get("missing") or [])
        items.append({
            "atom_id": row["atom_id"],
            "scenario_id": row.get("scenario_id") or "",
            "status": row["status"],
            "status_zh": STATUS_ZH.get(row["status"], row["status"]),
            "owner_unit": row.get("owner_unit") or "",
            "evidence_refs": row.get("evidence_refs") or [],
            "gaps": gaps,
            "suggestions": suggest_for(row, card),
        })
    return items


def pass_rate(stats: dict) -> dict:
    """通过率：分母 = 可判定原子（排除 not_applicable 不适用）。"""
    passed = stats.get(PASSED, 0)
    not_applicable = stats.get(NOT_APPLICABLE, 0)
    total = sum(stats.values())
    decided = total - not_applicable
    rate = (passed * 100.0 / decided) if decided else 0.0
    return {"passed": passed, "decided": decided, "total": total, "rate": rate,
            "not_applicable": not_applicable}


# 卡片展示顺序：未通过的在前（fail 最高优先），passed 归入独立分块
STATUS_ORDER = (FAILED, INCONCLUSIVE, BLOCKED, NOT_COVERED, NOT_OBSERVABLE, PASSED, NOT_APPLICABLE)


def render_repair_html(module, lane, stats, rows, items, errors, has_evidence, since_text):
    """独立的原子校对 HTML 报告：全部 AT（含 passed）+ 通过率 + 修复意见。"""
    badge = {
        PASSED: ("b-pass", "已验证"), FAILED: ("b-fail", "失败"),
        NOT_COVERED: ("b-gray", "未覆盖"), NOT_OBSERVABLE: ("b-gray", "不可观测"),
        NOT_APPLICABLE: ("b-gray", "不适用"), INCONCLUSIVE: ("b-warn", "证据冲突"),
        BLOCKED: ("b-warn", "阻断"),
    }
    pri_cls = {"P0": "p-p0", "P1": "p-p1", "P2": "p-p2", "P3": "p-p3"}
    item_by_atom = {it["atom_id"]: it for it in items}

    def card_of(row: dict) -> str:
        atom_id = row["atom_id"]
        status = row["status"]
        cls, zh = badge.get(status, ("b-gray", status))
        item = item_by_atom.get(atom_id) or {}
        ev = ", ".join(row.get("evidence_refs") or []) or "-"
        if status == PASSED:
            # 已通过：展示证据命中的观测结果，而不是缺口
            pr = row.get("prerequisites") or {}
            neg = row.get("negative") or {}
            ok_html = (
                "<ul>"
                "<li>正向证据：全部命中（expected.all pass）</li>"
                + ("<li>前置条件：%s</li>" % ("全部满足" if pr.get("status") == "pass" else "无前置要求"))
                + ("<li>反向证据：未命中（negative.any clean）</li>" if neg.get("status") == "pass" else "")
                + "</ul>"
            )
            return (
                '<div class="card card-pass">'
                '<div class="card-head"><span class="badge %s">%s</span>'
                '<span class="atom">%s</span><span class="scen">%s</span></div>'
                '<div class="meta">owner_unit: %s | 证据: %s</div>'
                '<div class="col"><h4>验证结论</h4>%s</div>'
                '</div>' % (
                    cls, zh, _html_esc(atom_id), _html_esc(row.get("scenario_id") or "-"),
                    _html_esc(row.get("owner_unit") or "-"), _html_esc(ev), ok_html))
        gaps = item.get("gaps") or []
        sug = item.get("suggestions") or []
        gaps_html = "".join("<li>%s</li>" % _html_esc(str(g)) for g in gaps) or "<li>无明确缺口</li>"
        sug_html = "".join(
            '<li><span class="pri %s">%s</span> %s</li>' % (
                pri_cls.get(s["priority"], "p-p3"), _html_esc(s["priority"]), _html_esc(s["action"]))
            for s in sug) or "<li>无</li>"
        return (
            '<div class="card">'
            '<div class="card-head"><span class="badge %s">%s</span>'
            '<span class="atom">%s</span><span class="scen">%s</span></div>'
            '<div class="meta">owner_unit: %s | 证据: %s | 原因: %s</div>'
            '<div class="col"><h4>缺口明细</h4><ul>%s</ul></div>'
            '<div class="col"><h4>修复意见</h4><ul>%s</ul></div>'
            '</div>' % (
                cls, zh, _html_esc(atom_id), _html_esc(row.get("scenario_id") or "-"),
                _html_esc(row.get("owner_unit") or "-"), _html_esc(ev),
                _html_esc(row.get("reason") or "-"), gaps_html, sug_html))

    ordered = sorted(rows, key=lambda r: STATUS_ORDER.index(r["status"])
                     if r["status"] in STATUS_ORDER else 99)
    failed_rows = [r for r in ordered if r["status"] != PASSED]
    passed_rows = [r for r in ordered if r["status"] == PASSED]
    pr = pass_rate(stats)

    rate_cls = "r-pass" if pr["rate"] >= 100 else ("r-mid" if pr["rate"] >= 60 else "r-fail")
    rate_html = (
        '<div class="rate-box">'
        '<div class="rate-num %s">%.1f%%</div>'
        '<div class="rate-detail">通过率（已验证 %d / 可判定 %d；不适用 %d；总卡片 %d）</div>'
        '</div>' % (rate_cls, pr["rate"], pr["passed"], pr["decided"],
                    pr["not_applicable"], pr["total"]))

    summary_rows = "".join(
        "<tr><td>%s</td><td>%d</td></tr>" % (_html_esc(STATUS_ZH[k]), stats.get(k, 0))
        for k in (PASSED, FAILED, NOT_COVERED, NOT_OBSERVABLE, INCONCLUSIVE, NOT_APPLICABLE, BLOCKED))
    err_html = ""
    if errors:
        err_html = "<h3>场景卡配置错误（整轮无效）</h3><ul>%s</ul>" % "".join(
            "<li>%s</li>" % _html_esc(e) for e in errors)

    if not rows:
        body = '<p class="empty">本轮无可审计原子（无场景卡或卡片全部不适用于当前 lane）。</p>'
    else:
        parts = []
        if not has_evidence:
            parts.append('<p class="empty">本轮没有可读的运行证据（尚未打牌或日志未落地），'
                         '以下结论基于卡片与缺口推导。</p>')
        parts.append("<h2>未通过 / 待补证据（%d）</h2>" % len(failed_rows))
        parts.append("".join(card_of(r) for r in failed_rows)
                     or '<p class="empty">无 — 全部原子已通过验证。</p>')
        parts.append("<h2>已通过验证（%d）</h2>" % len(passed_rows))
        parts.append("".join(card_of(r) for r in passed_rows)
                     or '<p class="empty">无通过的原子。</p>')
        body = "".join(parts)

    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>原子需求校对报告 | %s | 通过率 %.1f%%</title>
<style>
body { font-family: "Segoe UI", "Microsoft YaHei", sans-serif; margin: 0; background: #f5f6f8; color: #222; }
.wrap { max-width: 1080px; margin: 0 auto; padding: 24px 16px 48px; }
h1 { font-size: 1.4rem; } .meta-line { color: #666; font-size: 0.85rem; }
.verdict { margin: 12px 0; padding: 10px 14px; border-radius: 6px; font-weight: 600; }
.v-fail { background: #fdecea; color: #b3261e; } .v-pass { background: #e6f4ea; color: #137333; }
.v-mid { background: #fff7e0; color: #8a6d00; }
table { border-collapse: collapse; background: #fff; width: 100%%; margin: 12px 0; }
th, td { border: 1px solid #e3e5e8; padding: 6px 12px; font-size: 0.85rem; text-align: left; }
th { background: #eef0f3; }
.card { background: #fff; border: 1px solid #e3e5e8; border-radius: 8px; padding: 14px 16px; margin: 12px 0; }
.card-head { display: flex; align-items: center; gap: 10px; }
.badge { font-size: 0.75rem; padding: 2px 10px; border-radius: 10px; color: #fff; }
.b-pass { background: #137333; } .b-fail { background: #b3261e; } .b-warn { background: #b26a00; } .b-gray { background: #6b7280; }
.atom { font-family: Consolas, monospace; font-weight: 700; } .scen { color: #555; font-size: 0.9rem; }
.meta { color: #777; font-size: 0.8rem; margin: 6px 0 10px; }
.col h4 { margin: 8px 0 4px; font-size: 0.85rem; color: #444; }
.col ul { margin: 0; padding-left: 18px; font-size: 0.85rem; }
.col li { margin: 4px 0; }
.pri { display: inline-block; min-width: 30px; text-align: center; border-radius: 4px; color: #fff; font-size: 0.72rem; padding: 1px 6px; margin-right: 6px; }
.p-p0 { background: #b3261e; } .p-p1 { background: #b26a00; } .p-p2 { background: #455a64; } .p-p3 { background: #90a4ae; }
.empty { color: #666; }
/* 通过率卡片 */
.rate-box { background: #fff; border: 1px solid #e3e5e8; border-radius: 8px; padding: 18px 20px; margin: 14px 0; text-align: center; }
.rate-num { font-size: 2.4rem; font-weight: 700; line-height: 1.2; }
.r-pass { color: #137333; } .r-mid { color: #b26a00; } .r-fail { color: #b3261e; }
.rate-detail { color: #666; font-size: 0.85rem; margin-top: 6px; }
.card-pass { border-left: 4px solid #137333; }
</style>
</head>
<body><div class="wrap">
<h1>原子需求运行时校对报告</h1>
<p class="meta-line">module: %s | lanes: %s | 生成时间: %s | 证据时间窗: %s</p>
%s
%s
<h2>校对汇总</h2>
<table><thead><tr><th>状态</th><th>数量</th></tr></thead><tbody>%s</tbody></table>
%s
%s
<p class="meta-line">口径：failed=场景已覆盖但证据缺失或反向命中；not_covered 不计失败；not_observable 与 inconclusive 不计通过；通过率分母排除不适用项；本报告不参与 full gate。</p>
</div></body></html>
""" % (
        _html_esc(str(module)), pr["rate"],
        _html_esc(str(module)), _html_esc(str(lane)), now_bjt(),
        _html_esc(str(since_text or "未限制")),
        verdict_html(stats, pr), rate_html, summary_rows, err_html, body)


def verdict_html(stats, pr=None):
    """校对结论横幅：带通过率。"""
    failed = stats.get(FAILED, 0)
    inconclusive = stats.get(INCONCLUSIVE, 0)
    rate_txt = ("通过率 %.1f%%（%d/%d）" % (pr["rate"], pr["passed"], pr["decided"])) if pr else ""
    if failed:
        cls, text = "v-fail", "校对未通过：failed=%d，需按修复意见处理后重跑%s" % (
            failed, ("；" + rate_txt) if rate_txt else "")
    elif stats.get(PASSED, 0) and not inconclusive and not stats.get(NOT_COVERED, 0):
        cls, text = "v-pass", "校对通过：已验证原子均被运行证据支撑%s" % (
            ("；" + rate_txt) if rate_txt else "")
    else:
        cls, text = "v-mid", "校对部分确认：存在证据冲突或未覆盖项，补证据后重跑%s" % (
            ("；" + rate_txt) if rate_txt else "")
    return '<div class="verdict %s">%s</div>' % (cls, _html_esc(text))


def render_report(module: str, lane: str, stats: dict, rows: list[dict], bundle: EvidenceBundle,
                  errors: list[str], since_text: str, suggestion_items=None) -> str:
    def table(title: str, items: list[dict], cols: list[str], fmt) -> list[str]:
        out = ["## " + title, ""]
        if not items:
            out += ["无", ""]
            return out
        out.append("| " + " | ".join(cols) + " |")
        out.append("|" + "|".join([" --- "] * len(cols)) + "|")
        for item in items:
            out.append("| " + " | ".join(fmt(item)) + " |")
        out.append("")
        return out

    def verdict_text(st: dict) -> str:
        if st.get(FAILED, 0):
            return "校对未通过：failed=%d，需按修复意见处理后重跑" % st.get(FAILED, 0)
        if st.get(PASSED, 0) and not st.get(INCONCLUSIVE, 0) and not st.get(NOT_COVERED, 0):
            return "校对通过：本轮可确认已验证原子均被运行证据支撑"
        return "校对部分确认：存在证据冲突或未覆盖项，补证据后重跑"

    _pr = pass_rate(stats)

    lines = [
        "# 原子需求运行时校对与修复报告",
        "",
        "> **校对结论：%s**" % verdict_text(stats),
        "",
        "| 通过率 | 已验证 | 可判定 | 不适用 | 总卡片 |",
        "| --- | --- | --- | --- | --- |",
        "| **%.1f%%** | %d | %d | %d | %d |" % (
            _pr["rate"], _pr["passed"], _pr["decided"], _pr["not_applicable"], _pr["total"]),
        "",
        "## 本轮范围",
        "- module：%s" % module,
        "- lanes：%s" % lane,
        "- 证据时间窗起点：%s" % (since_text or "未限制（使用本轮产物目录）"),
        "- 证据文件：%d 份" % len(bundle.entries),
        "",
        "## 汇总",
        "",
        "| passed | failed | not covered | not observable | inconclusive | not applicable | blocked |",
        "| --- | --- | --- | --- | --- | --- | --- |",
        "| %d | %d | %d | %d | %d | %d | %d |" % (
            stats.get(PASSED, 0), stats.get(FAILED, 0), stats.get(NOT_COVERED, 0),
            stats.get(NOT_OBSERVABLE, 0), stats.get(INCONCLUSIVE, 0),
            stats.get(NOT_APPLICABLE, 0), stats.get(BLOCKED, 0)),
        "",
    ]
    if errors:
        lines += ["## 场景卡配置错误", ""]
        lines += ["- " + e for e in errors]
        lines.append("")
    if not bundle.has_any():
        lines += ["## 证据", "", "本轮没有可读的运行证据（尚未打牌或日志未落地），所有结论无效。", ""]

    lines += table("已验证原子", [r for r in rows if r["status"] == PASSED],
                   ["AT", "场景", "结论"], lambda r: [r["atom_id"], r["scenario_id"], r["reason"]])
    lines += table("失败原子（待分类）", [r for r in rows if r["status"] == FAILED],
                   ["AT", "场景", "缺失/命中", "owner unit"],
                   lambda r: [r["atom_id"], r["scenario_id"],
                              "; ".join((r["expected"].get("missing") or []) + (r["negative"].get("hits") or []))[:200],
                              r["owner_unit"] or "-"])
    lines += table("未覆盖（不计失败）", [r for r in rows if r["status"] == NOT_COVERED],
                   ["AT", "场景", "未满足前置"],
                   lambda r: [r["atom_id"], r["scenario_id"],
                              "; ".join(r["prerequisites"].get("missing") or [])[:200]])
    lines += table("不可观测（需补埋点或场景卡）", [r for r in rows if r["status"] == NOT_OBSERVABLE],
                   ["AT", "原因"], lambda r: [r["atom_id"], r["reason"]])
    lines += table("证据冲突（需人工确认）", [r for r in rows if r["status"] == INCONCLUSIVE],
                   ["AT", "原因"], lambda r: [r["atom_id"], r["reason"]])
    lines += table("不适用", [r for r in rows if r["status"] == NOT_APPLICABLE],
                   ["AT", "原因"], lambda r: [r["atom_id"], r["reason"]])

    lines += ["## 证据清单", ""]
    if bundle.entries:
        lines += ["| id | 类型 | 路径 | sha256 |", "| --- | --- | --- | --- |"]
        for entry in bundle.entries:
            lines.append("| %s | %s | %s | %s |" % (
                entry["id"], entry["kind"], entry["path"], (entry["sha256"] or "")[:16]))
    else:
        lines.append("无")
    lines += [
        "",
        "## 判定口径",
        "- `not_covered` 表示本轮没有满足场景前置，不能据此判断需求缺失。",
        "- `failed` 表示场景前置已满足，但正向证据缺失或反向证据命中。",
        "- `not_observable` / `inconclusive` 需补场景卡或埋点，禁止当作通过。",
    ]

    lines += ["", "## 修复意见（按缺口与证据类型确定性推导；根因定位见分类报告）", ""]
    if suggestion_items:
        for item in suggestion_items:
            pri = STATUS_PRIORITY.get(item["status"], "P2")
            lines.append("### %s（%s %s）" % (item["atom_id"], STATUS_ZH.get(item["status"], item["status"]), pri))
            head = ["- 场景：%s" % (item["scenario_id"] or "-")]
            if item["owner_unit"]:
                head.append("- 归属单元：%s" % item["owner_unit"])
            if item["gaps"]:
                head.append("- 缺口：%s" % "; ".join(str(g) for g in item["gaps"])[:200])
            if item["evidence_refs"]:
                head.append("- 证据引用：%s" % ", ".join(item["evidence_refs"]))
            lines += head
            for s in item["suggestions"]:
                lines.append("  - [%s] %s" % (s["priority"], s["action"]))
            lines.append("")
    else:
        lines += ["无（全部通过或本轮无卡片）。", ""]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--cards", default="")
    ap.add_argument("--spec-items", default="")
    ap.add_argument("--bindings", default="")
    ap.add_argument("--plan", default="")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--since", default="", help="ISO8601 或 epoch；只读该时刻之后的证据")
    ap.add_argument("--gate", action="store_true", help="有 failed 时 exit 1（默认只报告）")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir).resolve()
    out_dir = Path(args.out_dir).resolve() if args.out_dir else module_dir / OUT_REL
    out_dir.mkdir(parents=True, exist_ok=True)
    cards_path = Path(args.cards).resolve() if args.cards else module_dir / CARDS_REL
    plan = read_json(Path(args.plan) if args.plan else module_dir / PLAN_REL)
    spec_doc = read_json(Path(args.spec_items) if args.spec_items else module_dir / SPEC_ITEMS_REL)
    binding_doc = read_yaml(Path(args.bindings) if args.bindings else module_dir / BINDINGS_REL)
    cards = read_yaml(cards_path)

    spec_index = {str(item.get("id")): item for item in (spec_doc.get("items") or [])
                  if isinstance(item, dict) and item.get("id")}
    bindings = binding_doc.get("atoms") or {}
    if not isinstance(bindings, dict):
        bindings = {}

    since = parse_ts(args.since)
    lane = str(plan.get("lane") or "auto")
    bundle = EvidenceBundle(module_dir, plan, since)

    result = {
        "version": 1,
        "stage": STAGE,
        "module": str(plan.get("module") or module_dir.name),
        "lane": lane,
        "effective_lanes": plan.get("effective_lanes") or [],
        "since": args.since,
        "cards_path": _norm_rel(cards_path, module_dir),
        "cards_present": cards_path.is_file(),
        "evidence_count": len(bundle.entries),
        "status": "skip",
        "stats": summarize([]),
        "atoms": [],
        "config_errors": [],
    }

    suggestion_items: list = []
    if not cards_path.is_file():
        result["status"] = "skip"
        result["reason"] = "缺场景卡 %s，本轮不做原子校对" % _norm_rel(cards_path, module_dir)
    else:
        valid_cards, errors = validate_cards(cards, spec_index, bindings, plan)
        result["config_errors"] = errors
        rows = []
        for card in valid_cards:
            row = evaluate_card(card, spec_index.get(card["atom_id"]), bindings.get(card["atom_id"]) or {}, bundle)
            rows.append(row)
        result["atoms"] = rows
        result["stats"] = summarize(rows)
        card_by_id = {c["atom_id"]: c for c in valid_cards}
        suggestion_items = build_suggestion_items(rows, card_by_id)
        if errors:
            result["status"] = "error"
        elif not rows:
            result["status"] = "skip"
            result["reason"] = "场景卡在当前 lane 下没有可审计条目"
        else:
            result["status"] = "pass" if result["stats"].get(FAILED, 0) == 0 else "fail"
        coverage = {
            "version": 1,
            "scenarios": [
                {"scenario_id": r["scenario_id"], "atom_id": r["atom_id"],
                 "covered": r["prerequisites"]["status"] == "pass",
                 "missing_prerequisites": r["prerequisites"].get("missing") or []}
                for r in rows
            ],
        }
        (out_dir / "scenario-coverage.json").write_text(
            json.dumps(coverage, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (out_dir / "atom-evidence.jsonl").write_text(
            "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in bundle.entries), encoding="utf-8")

    # skip 分支（缺场景卡 / 无适用条目）也要出报告，不能只在 else 里渲染
    report = render_report(result["module"], lane, result["stats"], result["atoms"], bundle,
                           result["config_errors"], args.since, suggestion_items=suggestion_items)
    (module_dir / REPORT_NAME).write_text(report, encoding="utf-8")
    suggestions_doc = {
        "version": 1,
        "stage": STAGE,
        "module": result["module"],
        "lane": lane,
        "generated_at": now_bjt(),
        "stats": result["stats"],
        "config_errors": result["config_errors"],
        "items": suggestion_items,
    }
    (out_dir / SUGGESTIONS_NAME).write_text(
        json.dumps(suggestions_doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    html = render_repair_html(result["module"], lane, result["stats"], result["atoms"],
                              suggestion_items, result["config_errors"], bundle.has_any(), args.since)
    (module_dir / HTML_REPORT_NAME).write_text(html, encoding="utf-8")
    (out_dir / "atom-runtime-result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print("[%s] atom-runtime module=%s lane=%s cards=%s evidence=%d" % (
            result["status"].upper(), result["module"], lane,
            result["cards_present"], len(bundle.entries)))
        print("  报告: %s" % (module_dir / REPORT_NAME))
        print("  报告: %s" % (module_dir / HTML_REPORT_NAME))
        print("  意见: %s" % (out_dir / SUGGESTIONS_NAME))
        if result.get("reason"):
            print("  reason: %s" % result["reason"])
        for err in result["config_errors"]:
            print("  [config] %s" % err)
        for row in result["atoms"]:
            print("  %-16s %-14s %s" % (row["atom_id"], row["status"], row["reason"]))

    if result["status"] == "error":
        return 2
    if args.gate and result["stats"].get(FAILED, 0):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

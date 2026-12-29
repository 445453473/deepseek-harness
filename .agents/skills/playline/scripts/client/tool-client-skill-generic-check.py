#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-client-skill-generic-check
# @layer: tool
# @stage: dd,code
# @profile: -
# @purpose: 防止游戏定制写回 sdd client skill；动态区分游戏 / profile / 示例
# @owners: tools

"""sdd client skill 反定制检查 v2。

三层规则：
  1. hard deny：当前 game 的 ID/名称/业务符号/号段/中文词（来自 change.yaml、xc_spce_info.json、
     capability.yaml、client-delta.md）；示例区也不豁免。
  2. profile allow：contract 声明的框架符号、10001 标准枚举/号段、框架路径、占位符。
  3. example：显式 `generic-example` 或隐式“示例/例如/格式”区；只放过占位符/合成名，
     hard deny 仍然生效。

用法：
  py -3 scripts/client/tool-client-skill-generic-check.py \
    --module-dir run/42332 --fail-on P0 \
    --out .../skill_generic_check.md --json-out .../skill_generic_check.json

退出码：
  0 通过；1 达到 --fail-on；2 配置/identity 错误；3 覆盖不完整（--strict-coverage）。
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

REPO = Path(__file__).resolve().parents[2]
_COMMON = REPO / "scripts" / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

DEFAULT_ROOTS = [
    "skills/write-blueprint",
    "skills/land-source",
]
DEFAULT_EXTS = [".md", ".py", ".yaml", ".yml", ".json"]
DEFAULT_EXCLUDES = ["**/__pycache__/**", "**/test_*.py", "**/*_Example.py"]
BUILTIN_ALLOW_IDS = {"10001"}
BUILTIN_GAME_NAME = re.compile(r"杭州|萧山|Xiaoshan|Hangzhou|XueZhan|Scmj|Xzmj|scmj|xzmj|hzmj", re.I)
BUILTIN_GAME_SYMBOL = re.compile(
    r"\bMsgXs\w*|\bxs[A-Z]\w*|\bXsRelinkOn\w*|\bonBase?JuData\b|\bBankerMarkPage\b|"
    r"\bLaoShuMarkText\b|\b_pickFanSkin\b|\b_playFanWord\b|\bonBankerLevelUp\w*\b|"
    r"\bonXsScoreNotify\b|\bGenZhuang\b|\bJiaZhuang\b|\bfollow_banker_count\b"
)
ALLOW_TERMS = {
    "麻将", "番型", "定缺", "换张", "花色", "牌值", "庄标", "庄家", "座位",
    "结算", "胡牌", "出牌", "摸牌", "碰", "杠", "听牌", "手牌", "牌局",
    "麻将牌", "牌面", "牌型", "玩家", "服务端", "客户端",
}
IDENT_RE = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z_][A-Za-z0-9_]*)(?![A-Za-z0-9_])")
NUMBER_RE = re.compile(r"(?<!\d)(\d{3,5})(?!\d)")
RANGE_RE = re.compile(r"(?<!\d)(\d{3,5})\s*[-–~]\s*(\d{3,5})(?!\d)")
CJK_RE = re.compile(r"[\u4e00-\u9fff]{2,}")


@dataclass(frozen=True)
class Rule:
    rule_id: str
    layer: str
    severity: str
    kind: str
    value: Any
    source: str
    note: str = ""


@dataclass
class Finding:
    rule: str
    layer: str
    severity: str
    file: str
    line: int
    column: int
    token: str
    context: str
    source: str
    suggestion: str
    fingerprint: str
    waived: bool = False
    waiver_reason: str = ""


@dataclass
class Rules:
    hard_deny: list[Rule] = field(default_factory=list)
    soft_deny: list[Rule] = field(default_factory=list)
    allow: list[Rule] = field(default_factory=list)
    allow_ranges: list[tuple[int, int]] = field(default_factory=list)
    allow_tokens: set[str] = field(default_factory=set)
    allow_terms: set[str] = field(default_factory=set)
    deny_terms: set[str] = field(default_factory=set)
    placeholders: list[re.Pattern] = field(default_factory=list)
    synthetic: list[re.Pattern] = field(default_factory=list)
    example_markers: dict[str, Any] = field(default_factory=dict)
    example_fence: str = "generic-example"


def _load_yaml(path: Path) -> dict:
    if yaml is None or not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig", errors="replace"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def repo_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    return REPO


def _profile(root: Path, explicit: str = "") -> str:
    if explicit:
        return explicit
    try:
        sys.path.insert(0, str(root / "scripts/common"))
        import profile_yaml
        return profile_yaml.project_profile(root)
    except Exception:  # noqa: BLE001
        return ""


def _identity(root: Path, module_dir: Path | None) -> dict:
    if module_dir:
        try:
            import client_scope_lib as L
            return L.identity(module_dir)
        except Exception:  # noqa: BLE001
            pass
    from bootstrap import workspace_root
    change = _load_yaml(workspace_root() / "run/change.yaml")
    gi = change.get("game_info") or {}
    pi = change.get("project_info") or {}
    return {
        "game_id": str(gi.get("game_id") or ""),
        "client_res_id": str(gi.get("client_res_id") or gi.get("game_id") or ""),
        "game_name": str(gi.get("game_name") or ""),
        "game_key": str(gi.get("game_key") or ""),
        "play_key": str(gi.get("play_key") or ""),
        "play_mode_id": str(gi.get("play_mode_id") or ""),
        "logic_series": str(gi.get("logic_series") or ""),
        "logic_game": str(gi.get("logic_game") or ""),
        "baseline_game_id": str(pi.get("baseline_game_id") or ""),
        "baseline_label": str(pi.get("baseline_label") or ""),
    }


def _config(root: Path, profile: str, explicit: str = "") -> tuple[dict, Path | None]:
    if explicit:
        path = Path(explicit)
        return _load_yaml(path), path
    from pack import knowledge_root

    path = knowledge_root(profile) / "generic_check.yaml"
    return _load_yaml(path), path if path.is_file() else None


def _contract(root: Path, profile: str) -> dict:
    try:
        sys.path.insert(0, str(root / "scripts/common"))
        import profile_yaml
        return profile_yaml.expand_contract(root, profile)
    except Exception:  # noqa: BLE001
        return {}


def _flatten_strings(value: Any) -> list[str]:
    out: list[str] = []
    if isinstance(value, str):
        out.append(value)
    elif isinstance(value, list):
        for item in value:
            out.extend(_flatten_strings(item))
    elif isinstance(value, dict):
        for item in value.values():
            out.extend(_flatten_strings(item))
    return out


def _base_rules(config: dict, contract: dict) -> Rules:
    rules = Rules()
    allow = config.get("allow") or {}
    examples = config.get("examples") or {}
    rules.allow_tokens = set(str(x) for x in (allow.get("tokens") or []))
    rules.allow_terms = set(str(x) for x in (allow.get("terms") or []))
    rules.allow_terms |= ALLOW_TERMS
    for item in allow.get("ranges") or []:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            try:
                rules.allow_ranges.append((int(item[0]), int(item[1])))
            except (TypeError, ValueError):
                pass
    for value in _flatten_strings(contract):
        for token in IDENT_RE.findall(value):
            if len(token) >= 3:
                rules.allow_tokens.add(token)
    rules.placeholders = [re.compile(p) for p in (examples.get("placeholders") or [
        r"\{[^{}\n]{1,80}\}", r"<[^<>\n]{1,60}>",
    ])]
    rules.synthetic = [re.compile(p) for p in (examples.get("synthetic") or [
        r"^Xxx", r"^Foo", r"^Demo", r"^xxx$", r"^99999$",
    ])]
    rules.example_markers = examples
    rules.example_fence = str(examples.get("fence_tag") or "generic-example")
    return rules


def _add_exact(rules: Rules, token: str, rule_id: str, layer: str, source: str,
               severity: str = "P0") -> None:
    token = str(token or "").strip()
    if len(token) < 2:
        return
    if token in rules.allow_tokens or token in rules.allow_terms:
        return
    rules.hard_deny.append(Rule(rule_id, layer, severity, "exact", token, source))


def _add_ranges(rules: Rules, text: str, rule_id: str, source: str) -> None:
    for m in RANGE_RE.finditer(str(text or "")):
        try:
            lo, hi = int(m.group(1)), int(m.group(2))
        except ValueError:
            continue
        rules.hard_deny.append(Rule(rule_id, "hard_deny", "P0", "range", (lo, hi), source))


def _add_identifiers(rules: Rules, text: str, rule_id: str, source: str) -> None:
    for token in IDENT_RE.findall(str(text or "")):
        if token in ("true", "false", "null", "undefined", "const", "let", "var",
                     "function", "return", "class", "new", "this", "import", "from"):
            continue
        if token.startswith("Msg") or token.endswith(("Cmd", "View", "Comp", "GameData", "Controller")):
            _add_exact(rules, token, rule_id, "hard_deny", source)
        elif token.startswith("_") and len(token) >= 6:
            _add_exact(rules, token, rule_id, "hard_deny", source)


def _add_terms(rules: Rules, text: str, source: str) -> None:
    for m in CJK_RE.finditer(str(text or "")):
        term = m.group(0)
        if term in rules.allow_terms:
            continue
        if len(term) < 2 or len(term) > 10:
            continue
        if term not in rules.deny_terms:
            rules.deny_terms.add(term)
            rules.hard_deny.append(Rule("GEN_GAME_TERM", "hard_deny", "P0", "exact", term, source))


def _dynamic_rules(root: Path, profile: str, ident: dict, config: dict,
                   contract: dict) -> Rules:
    rules = _base_rules(config, contract)
    deny_cfg = config.get("deny") or {}
    for term in deny_cfg.get("extra_terms") or []:
        term = str(term).strip()
        if term:
            rules.hard_deny.append(Rule("GEN_GAME_TERM", "hard_deny", "P0", "exact", term,
                                        "generic_check.yaml#deny.extra_terms"))
    sources = set(str(x) for x in (deny_cfg.get("from_sources") or []))
    game_id = str(ident.get("game_id") or "")
    client_res_id = str(ident.get("client_res_id") or "")
    baseline_id = str(ident.get("baseline_game_id") or "")
    for key in ("game_id", "client_res_id", "game_name", "game_key", "play_key",
                "play_mode_id", "logic_series", "logic_game"):
        value = str(ident.get(key) or "")
        if value:
            _add_exact(rules, value, "GEN_GAME_ID", "hard_deny", "change.yaml#%s" % key)
    if "games_yaml" in sources or "spce_info" in sources:
        from bootstrap import workspace_root
        spce_path = workspace_root() / "req" / "xc_spce_info.json"
        if spce_path.is_file():
            try:
                spce = json.loads(spce_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                spce = {}
            for value in _flatten_strings(spce if isinstance(spce, dict) else {}):
                if len(value) >= 3 and not value.startswith(("http", "assets/", "src/", "req/", "packs/", "xcodeDev/", "xc/")):
                    _add_exact(rules, value, "GEN_GAME_ID", "hard_deny", str(spce_path))
    from pack import knowledge_root

    family = knowledge_root(profile) / "frameworks" / "client"
    cap_paths = [p for p in (family / baseline_id / "capability.yaml",
                             family / game_id / "capability.yaml") if p.is_file()]
    if "capability_yaml" in sources:
        for cap_path in cap_paths:
            data = _load_yaml(cap_path)
            for cap in data.get("capabilities") or []:
                if not isinstance(cap, dict):
                    continue
                for key in ("delta_code", "delta_members", "baseline_code"):
                    value = cap.get(key)
                    if isinstance(value, str):
                        _add_identifiers(rules, value, "GEN_BASELINE_SYMBOL", str(cap_path))
                    elif isinstance(value, list):
                        for item in value:
                            _add_identifiers(rules, str(item), "GEN_BASELINE_SYMBOL", str(cap_path))
                for key in ("baseline_range", "delta_range"):
                    _add_ranges(rules, str(cap.get(key) or ""), "GEN_ID_RANGE", str(cap_path))
                if deny_cfg.get("cjk_from_delta", True):
                    _add_terms(rules, str(cap.get("name") or "") + " " + str(cap.get("description") or ""),
                               str(cap_path))
    if "client_delta" in sources:
        for delta in (family / baseline_id / "client-delta.md",):
            if not delta.is_file():
                continue
            text = delta.read_text(encoding="utf-8", errors="replace")
            _add_identifiers(rules, text, "GEN_BASELINE_SYMBOL", str(delta))
            _add_ranges(rules, text, "GEN_ID_RANGE", str(delta))
            if deny_cfg.get("cjk_from_delta", True):
                _add_terms(rules, text, str(delta))
    if "baseline_index" in sources:
        from bootstrap import workspace_root
        data_root = workspace_root()
        for idx in (data_root / "run" / game_id / "blueprint/runtime/client_baseline_index.json",
                    data_root / "run" / game_id / "land-source/runtime/client_baseline_index.json"):
            if not idx.is_file():
                continue
            data = _load_json(idx)
            prefix = "assets/%s/script/" % client_res_id
            allow_prefix = "assets/%s/base_mahjong/" % client_res_id
            for name, entries in (data.get("symbols") or {}).items():
                if not isinstance(entries, list):
                    continue
                for entry in entries:
                    file = str((entry or {}).get("file") or "")
                    kind = str((entry or {}).get("kind") or "")
                    if not file.startswith(prefix) or file.startswith(allow_prefix):
                        continue
                    if kind not in ("class", "enum", "interface", "const", "function", "method"):
                        continue
                    if len(name) >= 6 and not name.startswith(("on", "Hangzhou", "BaseMah")):
                        # 只把“像玩法扩展”的符号作为 soft deny，避免 seat/score 这类字段噪音。
                        if any(x in name for x in ("Mah", "Game", "Result", "Banker", "Piao",
                                                   "Fan", "Xs", "Zhuang", "Settle", "Score")):
                            rules.soft_deny.append(
                                Rule("GEN_BASELINE_SYMBOL", "soft_deny", "P0", "exact", name, str(idx)))
            break
    return rules


def _allow_from_10001(root: Path, profile: str, rules: Rules) -> None:
    from pack import knowledge_root

    family = knowledge_root(profile) / "frameworks" / "client" / "10001"
    if not family.is_dir():
        return
    for path in family.rglob("*.md"):
        text = path.read_text(encoding="utf-8", errors="replace")
        for token in IDENT_RE.findall(text):
            if len(token) >= 2:
                rules.allow_tokens.add(token)
        for m in RANGE_RE.finditer(text):
            try:
                rules.allow_ranges.append((int(m.group(1)), int(m.group(2))))
            except ValueError:
                pass
    rules.allow_tokens.add("10001")


def _matches(rule: Rule, token: str) -> bool:
    if rule.kind == "exact":
        return token == str(rule.value)
    if rule.kind == "prefix":
        return token.startswith(str(rule.value))
    if rule.kind == "regex":
        return bool(re.search(str(rule.value), token))
    if rule.kind == "range":
        try:
            n = int(token)
        except ValueError:
            return False
        lo, hi = rule.value
        return lo <= n <= hi
    return False


def _is_allow(rules: Rules, token: str) -> bool:
    if token in rules.allow_tokens or token in rules.allow_terms:
        return True
    for rule in rules.allow:
        if _matches(rule, token):
            return True
    try:
        n = int(token)
        for lo, hi in rules.allow_ranges:
            if lo <= n <= hi:
                return True
    except ValueError:
        pass
    return False


def _synthetic(rules: Rules, token: str) -> bool:
    return any(p.search(token) for p in rules.synthetic)


def _strip_placeholders(rules: Rules, line: str) -> str:
    text = line
    for pattern in rules.placeholders:
        text = pattern.sub(" ", text)
    return text


def _scope_roots(root: Path, config: dict, explicit: list[str]) -> tuple[list[Path], list[str]]:
    if explicit:
        raw = explicit
    else:
        raw = ((config.get("scope") or {}).get("roots") or DEFAULT_ROOTS)
    roots = []
    missing = []
    for item in raw:
        path = Path(item) if Path(item).is_absolute() else root / item
        if path.is_dir():
            roots.append(path)
        else:
            missing.append(str(path))
    return roots, missing


def _include_ext(config: dict) -> set[str]:
    return set(str(x) for x in ((config.get("scope") or {}).get("include_ext") or DEFAULT_EXTS))


def _excludes(config: dict) -> list[str]:
    return [str(x) for x in ((config.get("scope") or {}).get("exclude_globs") or DEFAULT_EXCLUDES)]


def _excluded(path: Path, patterns: list[str]) -> bool:
    rel = path.as_posix()
    return any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(path.name, p) for p in patterns)


def _fingerprint(file: str, line: int, token: str, rule: str) -> str:
    return hashlib.sha1(("%s:%d:%s:%s" % (file, line, token, rule)).encode("utf-8")).hexdigest()


def scan_file(path: Path, rules: Rules, ext_set: set[str], config: dict,
              findings: list[Finding], waivers: list[dict], max_per_file: int) -> int:
    if path.suffix not in ext_set:
        return 0
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return 0
    examples = rules.example_markers or {}
    start_markers = [str(x) for x in (examples.get("block_start") or ["generic-example:start"])]
    end_markers = [str(x) for x in (examples.get("block_end") or ["generic-example:end"])]
    implicit_heads = [str(x) for x in (examples.get("implicit_heads") or ["示例", "例如", "格式", "模板"])]
    in_explicit = False
    heading = ""
    heading_level = 0
    example_heading_level = 0
    fence_tag = False
    count = 0
    for no, raw in enumerate(lines, 1):
        line = raw.strip()
        if any(m in line for m in start_markers):
            in_explicit = True
            continue
        if any(m in line for m in end_markers):
            in_explicit = False
            continue
        if line.startswith("```"):
            tag = line[3:].strip()
            if tag == rules.example_fence:
                fence_tag = not fence_tag
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            heading = line.lstrip("#").strip()
            heading_level = level
            if any(m in heading for m in implicit_heads):
                example_heading_level = level
            elif example_heading_level and level <= example_heading_level:
                example_heading_level = 0
        in_example = in_explicit or fence_tag or (example_heading_level and heading_level > example_heading_level)
        line_waiver = ""
        if "generic-ok" in line:
            m = re.search(r"generic-ok\s*[：:=-]\s*(.+)$", line)
            line_waiver = (m.group(1).strip() if m else "")
            if not line_waiver:
                findings.append(Finding("GEN_BARE_WAIVER", "example", "P1", str(path), no, 1,
                                        "generic-ok", line[:200], "generic-ok",
                                        "补充 generic-ok: <reason>", _fingerprint(str(path), no, "generic-ok", "GEN_BARE_WAIVER")))
            waivers.append({"file": str(path), "line": no, "reason": line_waiver, "kind": "generic-ok"})
        forced: list[str] = []
        mdeny = re.search(r"generic-deny\s*[：:]\s*(.+)$", line)
        if mdeny:
            forced = [x.strip("` ") for x in re.split(r"[、,，;；\s]+", mdeny.group(1)) if x.strip()]
        text = _strip_placeholders(rules, line)
        tokens: list[tuple[str, int]] = []
        for m in IDENT_RE.finditer(text):
            tokens.append((m.group(1), m.start(1) + 1))
        for m in NUMBER_RE.finditer(text):
            tokens.append((m.group(1), m.start(1) + 1))
        for m in CJK_RE.finditer(text):
            tokens.append((m.group(0), m.start(0) + 1))
        seen: set[tuple[str, str]] = set()
        for token, col in tokens:
            if not token or _synthetic(rules, token):
                continue
            if any(token == x or token in x for x in forced):
                findings.append(Finding("GEN_FORCED_DENY", "hard_deny", "P0", str(path), no, col,
                                        token, line[:200], "generic-deny", "删除该游戏 token",
                                        _fingerprint(str(path), no, token, "GEN_FORCED_DENY")))
                count += 1
                continue
            if _is_allow(rules, token):
                continue
            for rule in rules.hard_deny:
                if _matches(rule, token):
                    key = (rule.rule_id, token)
                    if key in seen:
                        continue
                    seen.add(key)
                    findings.append(Finding(rule.rule_id, rule.layer, rule.severity, str(path),
                                            no, col, token, line[:200], rule.source,
                                            "改为占位符或移入游戏知识库",
                                            _fingerprint(str(path), no, token, rule.rule_id),
                                            bool(line_waiver), line_waiver))
                    count += 1
                    break
            if in_example:
                continue
            for rule in rules.soft_deny:
                if _matches(rule, token):
                    key = (rule.rule_id, token)
                    if key in seen:
                        continue
                    seen.add(key)
                    findings.append(Finding(rule.rule_id, rule.layer, rule.severity, str(path),
                                            no, col, token, line[:200], rule.source,
                                            "改为占位符或移入游戏知识库",
                                            _fingerprint(str(path), no, token, rule.rule_id),
                                            bool(line_waiver), line_waiver))
                    count += 1
                    break
        if count >= max_per_file:
            break
    return count


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="sdd client skill 反定制检查 v2")
    p.add_argument("--module-dir", default="")
    p.add_argument("--profile", default="")
    p.add_argument("--game-id", default="")
    p.add_argument("--config", default="")
    p.add_argument("--root", action="append", default=None)
    p.add_argument("--include-ext", default="")
    p.add_argument("--exclude", action="append", default=None)
    p.add_argument("--out", default="")
    p.add_argument("--json-out", default="")
    p.add_argument("--fail-on", default="P0", choices=("none", "P0", "P1", "P0,P1"))
    p.add_argument("--strict-coverage", action="store_true")
    p.add_argument("--no-dynamic", action="store_true")
    p.add_argument("--baseline", default="")
    p.add_argument("--max-per-file", type=int, default=20)
    args = p.parse_args(argv)

    root = repo_root()
    module_dir = Path(args.module_dir) if args.module_dir else None
    if module_dir and not module_dir.is_absolute():
        from bootstrap import resolve_workspace_path
        module_dir = resolve_workspace_path(str(module_dir))
    ident = _identity(root, module_dir)
    if args.game_id:
        ident["game_id"] = args.game_id
    profile = _profile(root, args.profile)
    if not profile:
        print("TOOL_ERROR 无法确定 project_profile", file=sys.stderr)
        return 2
    config, config_path = _config(root, profile, args.config)
    contract = _contract(root, profile)
    rules = _dynamic_rules(root, profile, ident, config, contract) if not args.no_dynamic \
        else _base_rules(config, contract)
    _allow_from_10001(root, profile, rules)
    if args.include_ext:
        ext_set = set(x if x.startswith(".") else "." + x for x in args.include_ext.split(","))
    else:
        ext_set = _include_ext(config)
    excludes = args.exclude or _excludes(config)
    roots, missing_roots = _scope_roots(root, config, args.root or [])
    files: list[Path] = []
    skipped: dict[str, int] = {}
    for scope in roots:
        for path in sorted(scope.rglob("*")):
            if not path.is_file() or path.suffix not in ext_set:
                continue
            if _excluded(path, excludes):
                skipped["excluded"] = skipped.get("excluded", 0) + 1
                continue
            files.append(path)
    findings: list[Finding] = []
    waivers: list[dict] = []
    for path in files:
        scan_file(path, rules, ext_set, config, findings, waivers, args.max_per_file)

    baseline_keys = set()
    if args.baseline:
        old = _load_json(Path(args.baseline))
        baseline_keys = {f.get("fingerprint") for f in (old.get("findings") or []) if f.get("fingerprint")}
    for f in findings:
        if f.fingerprint in baseline_keys and not f.waived:
            f.waived = True
            f.waiver_reason = "baseline"
    blocking = [
        f for f in findings
        if not f.waived and (
            f.severity == "P0" and "P0" in args.fail_on
            or f.severity == "P1" and "P1" in args.fail_on
        )
    ]
    coverage = {
        "ok": not missing_roots and bool(files),
        "missing_roots": missing_roots,
        "files": len(files),
        "skipped": skipped,
    }
    if args.strict_coverage and not coverage["ok"]:
        rc = 3
    elif blocking:
        rc = 1
    else:
        rc = 0
    payload = {
        "version": 2,
        "tool": "tool-client-skill-generic-check",
        "profile": profile,
        "game_id": ident.get("game_id") or "",
        "client_res_id": ident.get("client_res_id") or "",
        "baseline_game_id": ident.get("baseline_game_id") or "",
        "config": {
            "path": str(config_path) if config_path else "",
            "sha256": hashlib.sha256(config_path.read_bytes()).hexdigest() if config_path else "",
        },
        "rule_sources": {
            "hard_deny": len(rules.hard_deny),
            "soft_deny": len(rules.soft_deny),
            "allow_tokens": len(rules.allow_tokens),
            "allow_terms": len(rules.allow_terms),
            "deny_terms": len(rules.deny_terms),
        },
        "scope": {"roots": [str(x) for x in roots], "include_ext": sorted(ext_set),
                  "excludes": excludes},
        "stats": {
            "findings": len(findings),
            "blocking": len(blocking),
            "waived": sum(1 for f in findings if f.waived),
            "by_severity": {s: sum(1 for f in findings if f.severity == s) for s in ("P0", "P1")},
        },
        "findings": [f.__dict__ for f in findings],
        "waivers": waivers,
        "coverage": coverage,
        "conclusion": "pass" if rc == 0 else ("incomplete" if rc == 3 else "fail"),
    }
    md = [
        "# sdd client skill 反定制检查 v2",
        "",
        "- profile: `%s`" % profile,
        "- game_id: `%s`" % payload["game_id"],
        "- baseline_game_id: `%s`" % payload["baseline_game_id"],
        "- 规则: hard_deny=%d soft_deny=%d allow_tokens=%d deny_terms=%d"
        % (len(rules.hard_deny), len(rules.soft_deny), len(rules.allow_tokens), len(rules.deny_terms)),
        "- 扫描: roots=%d files=%d skipped=%s" % (len(roots), len(files), skipped),
        "- 结论: %s（findings=%d blocking=%d waived=%d）"
        % (payload["conclusion"], len(findings), len(blocking), payload["stats"]["waived"]),
        "",
        "## 命中",
        "",
    ]
    if findings:
        for f in findings:
            md.append("- [%s][%s] `%s` %s:%d  %s" % (
                f.severity, f.rule, f.token, f.file, f.line, f.context[:160]))
    else:
        md.append("无")
    md += ["", "## 覆盖", ""]
    md.append("- missing_roots: %s" % (missing_roots or "无"))
    md.append("- files: %d" % len(files))
    text = "\n".join(md) + "\n"
    if args.out:
        out = Path(args.out)
        if not out.is_absolute():
            from bootstrap import resolve_workspace_path
            out = resolve_workspace_path(str(out))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
    if args.json_out:
        jout = Path(args.json_out)
        if not jout.is_absolute():
            from bootstrap import resolve_workspace_path
            jout = resolve_workspace_path(str(jout))
        jout.parent.mkdir(parents=True, exist_ok=True)
        jout.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for f in blocking:
        print("  [%s][%s] %s:%d `%s`" % (f.severity, f.rule, f.file, f.line, f.token))
    print("结论：%s（findings=%d, blocking=%d, files=%d）"
          % (payload["conclusion"], len(findings), len(blocking), len(files)))
    return rc


if __name__ == "__main__":
    sys.exit(main())

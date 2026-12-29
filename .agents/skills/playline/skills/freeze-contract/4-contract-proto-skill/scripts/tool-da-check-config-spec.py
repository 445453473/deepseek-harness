#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""创房配置闸门：key 唯一、enum 有取值集合、默认值不得占位。只校验，不改产物。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

_COMMON = next(
    (p / "scripts" / "common" for p in Path(__file__).resolve().parents
     if (p / "scripts" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import layout_path  # noqa: E402

_DA_COMMON_DIR = next((p / "scripts" / "common" for p in Path(__file__).resolve().parents if (p / "scripts" / "common").is_dir()), None)
if _DA_COMMON_DIR and str(_DA_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_DA_COMMON_DIR))
from tool_da_common import read_text, write_report  # noqa: E402
from bootstrap import resolve_workspace_path, skill_root, workspace_root  # noqa: E402
import requirement_cards as cards  # noqa: E402
from server import hld_config_contract  # noqa: E402

PLACEHOLDER = re.compile(r"按需求表|需求明文|待定|TBD|—|^-$")
KEY = re.compile(r"^[a-z][a-z0-9_]*$")


def options_text(value) -> str:
    """options 只做格式归一：列表也接受，统一成 ` / ` 分隔串；不改取值内容。"""
    if isinstance(value, (list, tuple)):
        return " / ".join(str(x).strip() for x in value if str(x).strip())
    return str(value or "").strip()


def repo_root() -> Path:
    """技能包根：知识库与 profile 都在这里。"""
    return skill_root()


def _spce(repo: Path) -> dict:
    import json

    try:
        data = json.loads(read_text(workspace_root() / "req/xc_spce_info.json")) or {}
    except (OSError, ValueError):
        return {}
    from game_identity import apply_game_config
    return apply_game_config(data, repo)


def _logic_series(repo: Path) -> str:
    data = _spce(repo)
    sv = data.get("server") or {}
    gi = data.get("game_info") or {}
    return str(sv.get("logic_series") or gi.get("logic_series") or "").strip()


def _code_root(repo: Path):
    raw = str((_spce(repo).get("project_info") or {}).get("server_code_root") or "").strip()
    if not raw:
        change = workspace_root() / "run/change.yaml"
        if change.is_file():
            try:
                raw = str(((yaml.safe_load(read_text(change)) or {}).get("project_info") or {}).get("server_code_root") or "").strip()
            except (OSError, ValueError):
                raw = ""
    if not raw:
        return None
    p = Path(raw)
    return p if p.is_absolute() else (workspace_root() / p)


def _frame_dir(code_root: Path) -> Path:
    return layout_path(code_root, "frame_dir") or (code_root / "src")


def _series_dir(code_root: Path, series: str) -> Path:
    return layout_path(code_root, "series_dir", series=series) or (code_root / "src")


def _search_dirs(repo: Path) -> list[Path]:
    root = _code_root(repo)
    if root is None:
        return []
    dirs = [_frame_dir(root)]
    series = _logic_series(repo)
    if series:
        dirs.append(_series_dir(root, series))
    return [d for d in dirs if d.is_dir()]


def _code_headers(repo: Path):
    for d in _search_dirs(repo):
        for p in d.rglob("*.h"):
            if ".pb." in p.name or "protocol" in p.parts:
                continue
            yield p


def field_in_code(repo: Path, field: str) -> bool:
    """config_field 必须真出现在框架或本系列代码里；找不到 = 不能标 code/fixed。"""
    if not field:
        return False
    pat = re.compile(r"\b%s\b" % re.escape(field))
    for p in _code_headers(repo):
        try:
            if pat.search(read_text(p)):
                return True
        except OSError:
            continue
    return False


def accessor_in_code(repo: Path, ref: str) -> bool:
    """key_ref 必须点到真实访问器或 AutoProperty 声明（代码已有 setter 才允许标 code）。"""
    ref = (ref or "").strip()
    if not ref:
        return False
    names = set(re.findall(r"\b(?:Set|Get|Is)[A-Z]\w*", ref))
    tail = ref.split("::")[-1].strip()
    if re.fullmatch(r"[A-Za-z_]\w*", tail):
        names.add(tail)
    names |= {n[3:] for n in list(names) if len(n) > 3 and n[:3] in ("Set", "Get")}
    if not names:
        return False
    texts = []
    for p in _code_headers(repo):
        try:
            texts.append(read_text(p))
        except OSError:
            continue
    blob = "\n".join(texts)
    auto = set()
    for m in re.finditer(r"AutoProperty(?:BySeat)?\s*\([^;]*,\s*(\w+)\s*\)", blob):
        auto.add(m.group(1))
    return any(n in auto or re.search(r"\b%s\b" % re.escape(n), blob) for n in names)


def kb_ref_exists(repo: Path, ref: str, key: str = "") -> bool:
    """key_source=kb：卡必须存在，且卡里真的点名该 key（不允许“文件存在”就冒领）。"""
    names = re.findall(r"(?:fact|how|ref)-[A-Za-z0-9_.-]+", ref or "")
    if not names:
        return False
    profile = str(_spce(repo).get("project_profile") or "").strip()
    from pack import knowledge_root

    base = knowledge_root(profile) / "frameworks" / "server" / "base"
    if not base.is_dir():
        return False
    for n in names:
        stem = n[:-3] if n.endswith(".md") else n
        for p in base.rglob(stem + ".md"):
            if key and re.search(r"\b%s\b" % re.escape(key), read_text(p)):
                return True
    return False


def hld_config_keys(arch: Path):
    """hld_config 的 JSON 字段名列；文件不在 / 没表头返回 None。"""
    path = arch / "hld_config.md"
    if not path.is_file():
        return None
    keys: set[str] = set()
    header = None
    for line in read_text(path).splitlines():
        s = line.strip()
        if not s.startswith("|"):
            header = None
            continue
        cells = [c.strip().strip("`") for c in s.strip("|").split("|")]
        if header is None:
            if "JSON 字段名" in cells:
                header = cells
            continue
        if cells and all(ch in "-: " for ch in cells[0]):
            continue
        idx = header.index("JSON 字段名")
        if idx < len(cells):
            key = cells[idx].strip()
            if key and key not in ("—", "-", "不另开 key"):
                keys.add(key)
    return keys


def proto_field_exists(arch: Path, ref: str, key: str) -> bool:
    """key_source=proto：key_ref 必须是 <Message>.<field>，且协议中该字段名为 key。"""
    msg, _, field = (ref or "").partition(".")
    if not msg or not field:
        return False
    field = field.strip()
    for p in sorted((arch / "protocol").glob("*.proto")):
        text = read_text(p)
        for m in re.finditer(r"message\s+%s\s*\{" % re.escape(msg), text):
            depth, i = 0, text.find("{", m.start())
            j = i
            while j < len(text):
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            body = text[i + 1:j]
            if re.search(r"\b%s\s*=\s*\d+\s*;" % re.escape(field), body):
                return field == key
    return False


def _external_key_file(repo: Path, path_part: str) -> Path | None:
    """external key 文件：绝对路径优先，否则依次试 repo、工作区、技能包。"""
    path = Path(path_part)
    if path.is_absolute():
        return path if path.is_file() else None
    candidates = [repo / path]
    try:
        candidates.append(resolve_workspace_path(path_part))
    except FileNotFoundError:
        pass
    candidates.append(skill_root() / path)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def external_key_exists(repo: Path, ref: str, key: str) -> bool:
    """key_source=external：ref 为 <仓库相对路径>#<JSON key>，且 key 必须存在于该文件。"""
    raw = (ref or "").strip()
    if not raw:
        return False
    path_part, _, _ = raw.partition("#")
    path = _external_key_file(repo, path_part)
    if path is None:
        return False
    text = read_text(path)
    try:
        data = json.loads(text)
    except ValueError:
        try:
            data = yaml.safe_load(text)
        except Exception:  # noqa: BLE001
            return False
    found: set[str] = set()
    stack = [data]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            found.update(str(k) for k in cur.keys())
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return key in found


def config_bag_fields(arch: Path, repo: Path):
    """配置袋已冻结字段名；series 或玩法层 Msg*Config 任一存在即可（how-proto §5.6）。"""
    series = _logic_series(repo)
    if not series:
        return None
    fields: set[str] = set()
    found = False
    for proto in sorted((arch / "protocol").glob("*_protocol.proto")):
        for m in re.finditer(r"message\s+Msg\w*Config\s*\{(.*?)\n\}", read_text(proto), re.S):
            found = True
            fields |= set(
                re.findall(
                    r"\b(?:int32|int64|uint32|uint64|sint32|sint64|bool|string|float|double)\s+([a-z_][a-z0-9_]*)\s*=\s*\d+",
                    m.group(1),
                )
            )
    return fields if found else None


def excluded_scope_issues(text: str) -> list[str]:
    """处置=排除 的行不得再标成服务端要解析的 both/server。"""
    issues: list[str] = []
    header: list[str] | None = None
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            header = None
            continue
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if header is None:
            header = cells
            continue
        if all(re.fullmatch(r":?-{3,}:?", c.replace(" ", "")) for c in cells):
            continue
        idx_act = next((i for i, h in enumerate(header) if "处置" in h), -1)
        idx_scope = next((i for i, h in enumerate(header) if "作用域" in h), -1)
        idx_key = next((i for i, h in enumerate(header) if "JSON" in h and "字段" in h), -1)
        if idx_act < 0 or idx_act >= len(cells) or "排除" not in cells[idx_act]:
            continue
        scope = cells[idx_scope] if 0 <= idx_scope < len(cells) else ""
        if scope in {"both", "server"}:
            key = cells[idx_key] if 0 <= idx_key < len(cells) else cells[0]
            issues.append("%s: 处置=排除，作用域不得为 %s" % (key or "排除行", scope))
    return issues


def config_source_issues(data: dict, documents: list[dict]) -> list[str]:
    card_ids = {card["id"] for doc in documents for card in doc.get("cards", [])}
    issues = []
    for kind in ("items", "excluded"):
        for row in data.get(kind) or []:
            if not isinstance(row, dict):
                issues.append(f"{kind}: 配置项必须是对象")
                continue
            refs = row.get("atoms", [])
            if not isinstance(refs, list):
                issues.append(f"{kind}: 原卡引用必须是列表")
                continue
            sources = row.get("source_rows", [])
            if not isinstance(sources, list) or any(not isinstance(source, dict) for source in sources):
                issues.append(f"{kind}: 配置来源必须是对象列表")
                sources = []
            for source in sources:
                issues.append(f"{kind}: 未知配置来源 {source}；仅支持已交付编号卡或基线")
            if not refs and not str(row.get("baseline_evidence") or "").strip():
                issues.append(f"{kind}: 缺原卡引用或基线依据")
            for ref in refs:
                if not isinstance(ref, str) or ref not in card_ids:
                    issues.append(f"{kind}: 未知原卡引用 {ref}")
            if kind == "excluded" and not str(row.get("reason") or "").strip():
                issues.append("excluded: 缺排除原因")
    return issues


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", default=None)
    args = parser.parse_args()
    data_root = workspace_root()
    repo = repo_root()
    arch = Path(args.module_dir) if args.module_dir else data_root / "run"
    arch = arch if arch.name == "contract" else arch / "contract"
    if not arch.is_absolute():
        arch = (data_root / arch).resolve()
    runtime = arch / "runtime"
    spec = arch / "hld_config.md"
    errors: list[str] = []
    if not spec.is_file():
        errors.append("缺文件：%s" % spec)
        return report(runtime, errors, {})

    spec_text = read_text(spec)
    try:
        data = hld_config_contract.parse(spec_text)
    except (OSError, ValueError) as exc:
        errors.append("配置概要不可读取：%s" % exc)
        return report(runtime, errors, {})
    errors.extend(excluded_scope_issues(spec_text))
    items = data.get("items") or []
    if not isinstance(items, list):
        errors.append("hld_config.md 无配置项")
        return report(runtime, errors, {})

    if any(not isinstance(it, dict) for it in items):
        errors.append("配置项必须是对象")
        return report(runtime, errors, {})

    try:
        errors.extend(config_source_issues(data, cards.read_delivery(arch.parent / "brief")))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        errors.append(f"需求交付不可读取：{exc}")

    allowed = {"baseline_evidence", "name", "type", "options", "default", "category", "atoms", "source_rows", "key", "key_source", "key_ref", "config_field", "scope"}
    seen = set()
    for it in items:
        extra = sorted(set(it.keys()) - allowed)
        if extra:
            errors.append("%s(%s): 多余字段 %s（一维一 key：拆成独立 item，禁止塞 secondary_keys）"
                          % (it.get("name"), it.get("key"), ",".join(extra)))
        name = str(it.get("name") or "").strip()
        key = str(it.get("key") or "").strip()
        default_value = it.get("default")
        default = "" if default_value is None else str(default_value).strip()
        options = options_text(it.get("options"))
        kind = str(it.get("type") or "").strip()
        label = "%s(%s)" % (name, key)
        if not key:
            errors.append("%s: 缺配置 key" % label)
        elif not KEY.match(key):
            errors.append("%s: key 必须 lower_snake_case" % label)
        elif len(key) > 24:
            errors.append("%s: key 超 24 字符（知识卡：去数字、取前 4 音节、冲突加序号）" % label)
        elif key in seen:
            errors.append("%s: key 重复" % label)
        seen.add(key)
        opts = [x.strip() for x in options_text(it.get("options")).split("/") if x.strip()]
        opts_have_num = any(re.search(r"\d", o) for o in opts)
        default_has_num = bool(re.search(r"\d", default))
        if kind == "enum" and default_has_num and not opts_have_num:
            errors.append("%s: 默认值含 options 里没有的数字（隐藏的第二维），请拆两个 item" % label)
        src = str(it.get("key_source") or "").strip()
        if src not in ("code", "fixed", "kb", "pinyin", "external"):
            errors.append("%s: key_source 非法 %s（只允许 code/fixed/kb/pinyin/external）" % (label, src))
        scope = str(it.get("scope") or "both").strip()
        if scope not in ("panel", "both", "server"):
            errors.append("%s: scope 只能是 panel/both/server" % label)
        cf = str(it.get("config_field") or "").strip()
        if cf and not KEY.match(cf):
            errors.append("%s: config_field 必须 lower_snake_case" % label)
        if scope in ("both", "server") and not cf and src in ("code", "fixed"):
            errors.append("%s: 服务端配置项需写 config_field（代码字段名）" % label)
        if src in ("code", "fixed") and cf and not field_in_code(repo, cf):
            errors.append("%s: config_field `%s` 在框架/本系列代码中未找到，不能标 code/fixed" % (label, cf))
        if src in ("code", "fixed") and not accessor_in_code(repo, str(it.get("key_ref") or "")):
            errors.append("%s: key_ref 必须点到真实存在的 Set/Get/Is 访问器（%s）" % (label, it.get("key_ref")))
        if src == "kb" and not kb_ref_exists(repo, str(it.get("key_ref") or ""), key):
            errors.append("%s: key_source=kb 的 key_ref 未在知识库命中，或未命中 `%s`" % (label, key))
        if src == "external" and not external_key_exists(repo, str(it.get("key_ref") or ""), key):
            errors.append("%s: key_source=external 的 key_ref 未在外部 JSON key 清单命中" % label)
        if src in ("code", "kb", "fixed", "external"):
            if not str(it.get("key_ref") or "").strip():
                errors.append("%s: key_source=%s 必须写 key_ref（字段/知识卡条目），否则按拼音" % (label, src))
        elif src == "pinyin":
            try:
                from pypinyin import lazy_pinyin
                raw = str(it.get("key_ref") or it.get("name") or "").strip()
                if " - " in raw:
                    raw = raw.split(" - ")[-1]
                raw = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]+", "", raw)
                syl = [s for s in lazy_pinyin(raw) if s.isalpha()]
                want = ("_".join(syl[:4]))[:24]
                if key != want:
                    errors.append("%s: pinyin key 必须是 %s（由中文名确定性推导，禁止人工取舍）" % (label, want))
            except ImportError:
                pass
        if not default:
            errors.append("%s: 缺默认值" % label)
        elif PLACEHOLDER.search(default):
            errors.append("%s: 默认值含占位「%s」" % (label, default))
        if kind == "enum" and not options:
            errors.append("%s: enum 缺合法取值集合" % label)
        if options and PLACEHOLDER.search(options):
            errors.append("%s: 合法取值含占位「%s」" % (label, options))

    bag = config_bag_fields(arch, repo)
    if bag is not None:
        for it in items:
            key = str(it.get("key") or "").strip()
            if not key or str(it.get("scope") or "both").strip() != "both":
                continue
            if key not in bag:
                errors.append("%s: scope=both，但 MsgGameConfig 没有同名字段（配置袋漏 key）" % key)

    return report(runtime, errors, {"items": len(items)})


def report(runtime: Path, errors: list[str], stats: dict) -> int:
    path = write_report(runtime / "config_spec_check.md", "创房配置校验", errors, stats)
    if errors:
        print("FAIL %d issue(s)" % len(errors))
        for e in errors:
            print("- %s" % e)
        print("report=%s" % path)
        return 1
    print("OK items=%s" % stats.get("items"))
    print("report=%s" % path)
    return 0



if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print("FAIL %s" % exc)
        sys.exit(1)

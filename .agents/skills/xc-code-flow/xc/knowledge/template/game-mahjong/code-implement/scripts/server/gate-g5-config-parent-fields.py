# @xc.asset id: gate-g5-config-parent-fields
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: gate-g5-config-parent-fields
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""G5 Config 形态：父类字段不重声明 + InitConfigByBox 不解析创房 JSON。

对照 data-config-short §3 / logic-short §1：
- player_count → BaseData::PlayerCount（Logic SetPlayerCount）
- base_score / max_mult / suit_count / … → BaseConfig 继承字段
- InitConfigByBox(int16_t) 只设默认；JSON → Logic LoadBoxJsonConfig
- LoadBoxJsonConfig 函数体若已存在：hld §3.1 每个 JSON key 须 contains/SafeGetJson
  （G5_JSON_KEY_MISSING；只扫 touched 的 *logic.cpp，不 twin Config 卡）
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

# 与 BaseConfig AutoProperty / BaseData::player_count 对齐的常见平行袋
PARENT_FIELD_RE = re.compile(
    r"AutoProperty\s*\(\s*[^,\)]+\s*,\s*"
    r"(player_count|base_score|max_mult|suit_count|zhuang_type|"
    r"first_count|is_joker|bot_enable|tax|self_take_mult_type|"
    r"start_wait_time|take_first_time|power_time|drawn_cnt|"
    r"take_count|kong_take_count)\s*,",
    re.I,
)
# InitConfigByBox 带 JSON 入参
INIT_JSON_SIG_RE = re.compile(
    r"InitConfigByBox\s*\([^;{)]*(?:Json::Value|nlohmann::json|const\s+json\s*&)",
    re.I,
)
# Config .cpp 内解析创房 JSON（应在 Logic LoadBoxJsonConfig）
CONFIG_JSON_PARSE_RE = re.compile(
    r"config\.contains\s*\(|SafeGetJson\w*\s*\(|"
    r"InitConfigByBox[\s\S]{0,200}config\.contains",
    re.I,
)
_CFG_KEY_ROW = re.compile(r"^\|\s*`([a-z][a-z0-9_]*)`\s*\|")
_JSON_EXEMPT = re.compile(
    r"固定启用|无缺省开关|不进\s*(?:MsgGameConfig|JSON)|无\s*proto\s*字段|常量不进|不消费",
    re.I,
)
_HLD_31_START = re.compile(r"#{1,4}\s*3\.1|配置\s*key\s*冻结|字段清单", re.I)
_HLD_31_END = re.compile(r"#{1,4}\s*(?:3\.2|4[\.\s])", re.I)


def _norm(p: str) -> str:
    # 禁 lstrip("./")：会误剥 ".xflow" → "xflow"
    n = p.replace("\\", "/").lstrip("\ufeff")
    while n.startswith("./"):
        n = n[2:]
    return n


def is_config_header(path: str) -> bool:
    n = _norm(path).lower()
    return n.endswith("server_config.h") or (
        n.endswith("_config.h") and "server" in n
    )


def is_config_source(path: str) -> bool:
    n = _norm(path).lower()
    return n.endswith("server_config.cpp") or (
        n.endswith("_config.cpp") and "server" in n
    )


def is_logic_source(path: str) -> bool:
    n = _norm(path).lower()
    return n.endswith("game_logic.cpp")


def _infer_module_dir(task_card: Path) -> Path | None:
    cur = task_card.resolve().parent
    for _ in range(10):
        if (cur / "hld.md").is_file() or (cur / "spec_index.md").is_file():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


def _brace_body(text: str, open_idx: int) -> str:
    depth = 0
    for i in range(open_idx, len(text)):
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i]
    return ""


def _extract_fn_body(text: str, name: str) -> str:
    m = re.search(r"\b%s\s*\([^)]*\)\s*(?:const\s*)?\{" % re.escape(name), text)
    if not m:
        return ""
    return _brace_body(text, m.end() - 1)


def hld_section_31_json_keys(hld_text: str) -> list[str]:
    if not hld_text:
        return []
    m = _HLD_31_START.search(hld_text)
    if not m:
        return []
    rest = hld_text[m.start() :]
    em = _HLD_31_END.search(rest, 8)
    sec = rest[: em.start()] if em else rest
    keys: list[str] = []
    for line in sec.splitlines():
        km = _CFG_KEY_ROW.match(line.strip())
        if not km:
            continue
        if _JSON_EXEMPT.search(line):
            continue
        keys.append(km.group(1))
    return keys


def _key_consumed(body: str, key: str) -> bool:
    pat = re.compile(
        r"""(?:contains|SafeGetJson\w*)\s*\(\s*(?:[A-Za-z_]\w*\s*,\s*)?["']%s["']"""
        % re.escape(key)
    )
    return bool(pat.search(body))


def check_logic_loadbox_json(text: str, hld_keys: list[str], rel: str) -> list[str]:
    """仅当 LoadBoxJsonConfig 函数体已存在时，要求 hld §3.1 每个 JSON key 被消费。"""
    if not hld_keys:
        return []
    body = _extract_fn_body(text or "", "LoadBoxJsonConfig")
    if not body:
        return []
    missing = [k for k in hld_keys if not _key_consumed(body, k)]
    if not missing:
        return []
    return [
        "G5_JSON_KEY_MISSING: %s LoadBoxJsonConfig misses hld §3.1 JSON keys: %s "
        "(data-config-short §3 / logic-short §1; InitConfigByBox defaults ≠ JSON consume)"
        % (rel, ", ".join(missing[:12]))
    ]


def check_config_header(path: Path) -> list[str]:
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    errs: list[str] = []
    hits = sorted({m.group(1) for m in PARENT_FIELD_RE.finditer(text)})
    if hits:
        errs.append(
            "CONFIG_PARENT_FIELD: %s redeclares parent field(s) via AutoProperty: %s "
            "(player_count→BaseData; others→BaseConfig; see data-config-short §3)"
            % (_norm(str(path)), ", ".join(hits))
        )
    if INIT_JSON_SIG_RE.search(text):
        errs.append(
            "CONFIG_INIT_JSON_SIG: %s InitConfigByBox takes JSON arg; "
            "use InitConfigByBox(int16_t) defaults only + Logic LoadBoxJsonConfig "
            "(data-config-short §3.4 / logic-short §1)" % _norm(str(path))
        )
    return errs


def check_config_source(path: Path) -> list[str]:
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    errs: list[str] = []
    if INIT_JSON_SIG_RE.search(text):
        errs.append(
            "CONFIG_INIT_JSON_SIG: %s InitConfigByBox takes JSON arg; "
            "use InitConfigByBox(int16_t) + Logic LoadBoxJsonConfig "
            "(data-config-short §3.4)" % _norm(str(path))
        )
    if CONFIG_JSON_PARSE_RE.search(text):
        errs.append(
            "CONFIG_JSON_PARSE: %s parses room JSON inside Config "
            "(config.contains/SafeGetJson); move to Logic LoadBoxJsonConfig "
            "(logic-short §1)" % _norm(str(path))
        )
    return errs


def check_task(
    task: dict, touched: list[str], repo_root: Path, module_dir: Path | None = None
) -> list[str]:
    errors: list[str] = []
    paths = list(touched or [])
    for p in task.get("may_edit") or []:
        if p not in paths:
            paths.append(p)
    hld_keys: list[str] = []
    if module_dir is not None:
        hld = Path(module_dir) / "hld.md"
        if hld.is_file():
            hld_keys = hld_section_31_json_keys(
                hld.read_text(encoding="utf-8", errors="replace")
            )
    for rel in paths:
        fp = Path(rel)
        if not fp.is_absolute():
            fp = repo_root / rel
        if is_config_header(rel):
            errors.extend(check_config_header(fp))
        elif is_config_source(rel):
            errors.extend(check_config_source(fp))
        elif is_logic_source(rel):
            text = ""
            if fp.is_file():
                text = fp.read_text(encoding="utf-8", errors="replace")
            errors.extend(check_logic_loadbox_json(text, hld_keys, _norm(rel)))
    return errors


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--task-card", required=True)
    p.add_argument("--touched", required=True)
    p.add_argument("--repo-root", default=".")
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)
    if yaml is None:
        print("ERROR: PyYAML required", file=sys.stderr)
        return 1
    data = yaml.safe_load(Path(args.task_card).read_text(encoding="utf-8")) or {}
    task = data["tasks"][0] if "tasks" in data else data
    touched = [
        ln.strip()
        for ln in Path(args.touched).read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    repo = Path(args.repo_root)
    module_dir = _infer_module_dir(Path(args.task_card))
    errors = check_task(task, touched, repo, module_dir=module_dir)
    result = {
        "gate_id": "G5",
        "status": "FAIL" if errors else "PASS",
        "task_id": task.get("task_id"),
        "errors": [{"code": "G5", "message": e} for e in errors],
        "next_action": "rewrite_task" if errors else "continue",
    }
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    if errors:
        print("FAIL G5:\n- " + "\n- ".join(errors), file=sys.stderr)
        return 2
    print("OK G5")
    return 0


if __name__ == "__main__":
    sys.exit(main())

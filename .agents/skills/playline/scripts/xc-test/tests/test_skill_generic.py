# -*- coding: utf-8 -*-
"""SKILL 去业务化门禁。

两棵测试 skill 树（blueprint/test、replay-table）全部 .md/.yaml/.yml/.tmpl，无豁免。
禁词每次运行动态生成（游戏 / 基座 ID、番型 ID / 名、阶段 / 套 / 卡 ID、配置键、牌面、能力键、
上游锚点、插件 `skill_lint` 通用业务词）；白名单只来自插件 `display` / `batch_id` 与管线产物文件名 / ID 前缀。
ASCII 词按标识符边界匹配，中文词子串匹配（仅单字牌名只查孤立出现）。
"""
from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import json
import re
from pathlib import Path

from core import artifacts
from core.pipeline import ladder_list

ROOT = Path(__file__).resolve().parents[4]
TOOL = ROOT / "scripts" / "xc-test"
KB = ROOT / "kb" / "frameworks" / "test" / "game-mahjong"
XTEMP = ROOT / "run"
SKILL_DIRS = [
    ROOT / ".dsh" / "skills" / "sdd" / "blueprint" / "test",
    ROOT / ".dsh" / "skills" / "sdd" / "replay-table",
]
GAME_RESOURCE_KEYS = {"schema_version", "identity", "format", "tiles", "deal", "rule", "source", "capabilities"}
_CJK = "\u4e00-\u9fff"
_ASCII = re.compile(r"^[\x21-\x7e]+$")
STAGE_SHAPE = re.compile(r"(?<![A-Za-z0-9_])[A-Z]+-[A-Z]{2}-[A-Z0-9]+(?:-[A-Z0-9]+)*(?![A-Za-z0-9_])")
TILE_SHAPE = re.compile(r"(?<![\d.])[1-9][万条筒]")


def _yaml(path: Path) -> dict:
    return artifacts.read_yaml(path) or {} if path.is_file() else {}


def _walk(node, key: str):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key and not isinstance(v, (dict, list)):
                yield v
            yield from _walk(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v, key)


def _features() -> list[dict]:
    return [_yaml(p) for p in sorted((TOOL / "features").glob("*/feature.yaml"))]


def _games() -> list[dict]:
    return [_yaml(p) for p in sorted((TOOL / "assets" / "games").rglob("*.yaml"))]


def _modules() -> list[Path]:
    return sorted(p for p in XTEMP.iterdir() if p.is_dir() and (p / "blueprint").is_dir()) if XTEMP.is_dir() else []


def _cards() -> list[Path]:
    return sorted(KB.glob("*/*/data/*.md"))


def _card_field(text: str, name: str) -> list[str]:
    return [m.strip() for m in re.findall(r"^\| %s \| ([^|]+)\|" % re.escape(name), text, re.M)]


def wordlists() -> dict[str, set[str]]:
    games, features = _games(), _features()
    out: dict[str, set[str]] = {k: set() for k in (
        "游戏/基座ID", "番型ID/名", "阶段/套/卡ID", "配置键", "牌面", "能力键", "上游锚点", "通用业务词")}

    ids = out["游戏/基座ID"]
    ids |= {str(v) for g in games for v in _walk(g.get("identity") or {}, "game_id")}
    ids |= {p.name for p in KB.iterdir() if p.is_dir() and not p.name.startswith("_")}
    ids |= {p.name for p in _modules()}

    fans = out["番型ID/名"]
    for card in _cards():
        text = card.read_text(encoding="utf-8")
        fans |= {x for v in _card_field(text, "番型ID") for x in re.findall(r"\d{3,}", v)}
        fans |= {v for v in _card_field(text, "番型名") if v and v != "—"}
    for mod in _modules():
        for fan in _yaml(mod / "blueprint" / "runtime" / "test" / "1-sources" / "arch.yaml").get("fans") or []:
            fans |= {str(fan.get("id") or ""), str(fan.get("name") or "")}

    stages = out["阶段/套/卡ID"]
    for s in ladder_list.build_ladder()["stages"]:
        stages |= {str(s.get("id") or ""), str(s.get("suite") or "")}
    stages |= {p.stem for p in _cards()}

    keys = out["配置键"]
    for g in games:
        keys |= {str(v) for v in _walk(g, "key")}
        caps = g.get("capabilities") or {}
        for sw in (g.get("action_switches"), (caps.get("action") or {}).get("switches")):
            keys |= {str(v) for v in (sw or {}).values()}
    for rule in sorted((TOOL / "assets" / "rules").rglob("*.json")):
        keys |= set(json.loads(rule.read_text(encoding="utf-8")))
    for mod in _modules():
        arch = _yaml(mod / "blueprint" / "runtime" / "test" / "1-sources" / "arch.yaml")
        keys |= {str(k.get("key") or "") for k in arch.get("config_keys") or []}

    tiles_doc = _yaml(TOOL / "vendor" / "game_format" / "mahjong" / "tiles.yaml")
    out["牌面"] |= {str(t.get(k)) for t in tiles_doc.get("tiles") or [] for k in ("id", "cn") if t.get(k)}
    out["牌面"] |= {str(t.get("cn")) for t in tiles_doc.get("back_tiles") or [] if t.get("cn")}

    caps = out["能力键"]
    domains: set[str] = set()
    for f in features:
        for key in f.get("capabilities") or {}:
            caps.add(str(key))
            domains.add(str(key).split(".")[0])
    caps |= {d for d in domains if "_" in d}
    for g in games:
        for top, val in g.items():
            if top in GAME_RESOURCE_KEYS:
                continue
            if top not in domains or "_" in top:
                caps.add(str(top))
            if isinstance(val, dict):
                caps |= {"%s.%s" % (top, k) for k in val}
        for dom, val in (g.get("capabilities") or {}).items():
            if isinstance(val, dict):
                caps |= {"%s.%s" % (dom, k) for k in val}

    up = out["上游锚点"]
    for f in features:
        for row in f.get("upstream") or []:
            if row.get("anchor"):
                up.add(str(row["anchor"]))
            doc = str(row.get("doc") or "")
            if doc.endswith(".md"):
                up.add(Path(doc).stem)

    out["通用业务词"] |= {str(w) for f in features for w in f.get("skill_lint") or []}
    return {k: {t for t in v if t and t != "None"} for k, v in out.items()}


def whitelist(forbidden: set[str]) -> set[str]:
    """forbidden：白名单条目不得包含的词（上游锚点、游戏 / 基座 ID），防止产物文件名把业务词放行。"""
    from core.pipeline import ids

    allow = {str(f.get(k)) for f in _features() for k in ("display", "batch_id") if f.get(k)}
    sources = [
        (TOOL / "core" / "paths.py").read_text(encoding="utf-8"),
        (ROOT / ".dsh" / "skills" / "sdd" / "blueprint" / "test"
         / "test-design-skill" / "references" / "yaml" / "design.yaml").read_text(encoding="utf-8"),
    ]
    for base in SKILL_DIRS:
        for path in base.rglob("*"):
            if path.suffix in {".md", ".yaml", ".yml"}:
                sources.append(path.read_text(encoding="utf-8"))
    text = "\n".join(sources)
    allow |= set(re.findall(r"[A-Za-z0-9_-]+\.(?:md|json|yaml)", text))
    allow |= {"%s-" % t for t in ids.TYPES}
    allow |= {"REQ-", "KB-", "CFG-", "SET-", "HUP-", "BD-"}
    ascii_forbidden = [t for t in forbidden if _ASCII.match(t) and len(t) >= 3]
    return {a for a in allow if not any(t in a for t in ascii_forbidden)}


def _guard(lists: dict[str, set[str]]) -> set[str]:
    return lists["上游锚点"] | lists["游戏/基座ID"]


def _pattern(term: str, cat: str) -> re.Pattern:
    if _ASCII.match(term):
        return re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(term))
    if len(term) == 1 and cat == "牌面":
        return re.compile(r"(?<![%s])%s(?![%s])" % (_CJK, re.escape(term), _CJK))
    return re.compile(re.escape(term))


def _skill_files() -> list[Path]:
    files: list[Path] = []
    for base in SKILL_DIRS:
        assert base.is_dir(), "skill 树缺失: %s" % base
        for suffix in ("*.md", "*.yaml", "*.yml", "*.tmpl"):
            files += sorted(base.rglob(suffix))
    return files


def test_wordlists_every_source_nonempty():
    lists = wordlists()
    empty = [k for k, v in lists.items() if not v]
    assert not empty, "禁词来源为空（词源路径变化？）: %s" % empty
    allow = whitelist(_guard(lists))
    assert {"操作", "番型", "hu-prereq.md"} <= allow, "白名单须含插件显示名与管线产物名"


def _scan(lines: list[str]) -> list[str]:
    lists = wordlists()
    allow = sorted(whitelist(_guard(lists)), key=len, reverse=True)
    pats = [(cat, term, _pattern(term, cat)) for cat, terms in lists.items() for term in sorted(terms)]
    hits: list[str] = []
    for no, line in enumerate(lines, 1):
        for a in allow:
            line = line.replace(a, " " * len(a))
        hits += ["%d %s %s" % (no, cat, term) for cat, term, pat in pats if pat.search(line)]
        hits += ["%d 阶段形ID %s" % (no, m) for m in STAGE_SHAPE.findall(line)]
        hits += ["%d 牌面 %s" % (no, m) for m in TILE_SHAPE.findall(line)]
    return hits


def test_detector_catches_known_literals():
    bad = ["读 `hld_fan.md` §1", "模块 42355", "禁止 `OP-NJ-02`", "`cai_shen_modes` 取 `cai_shen_type`",
           "白板 固定", "只写自摸段", "点炮", "`hu.forms`", "非预期胡窗", "3条", "南"]
    hits = _scan(bad)
    assert {int(h.split()[0]) for h in hits} == set(range(1, len(bad) + 1)), hits
    assert not _scan(["读 `_common/hu-prereq.md`", "操作 / 番型同表", "批次 `KB-OP`", "条件、中文 ID、其中"])


def test_skills_contain_no_business_literals():
    hits: list[str] = []
    files = _skill_files()
    assert len(files) >= 15, "扫描范围异常：仅命中 %d 个文件" % len(files)
    for path in files:
        rel = path.relative_to(ROOT)
        hits += ["%s:%s" % (rel, h) for h in _scan(path.read_text(encoding="utf-8").splitlines())]
    assert not hits, "SKILL 中仍有业务字面量:\n" + "\n".join(hits[:40])

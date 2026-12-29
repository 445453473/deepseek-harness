# -*- coding: utf-8 -*-
"""字面量 lint：框架 / 插件代码不得含游戏差异字面量。

扫描 core/、cli.py、execution/、adapters/、features/ 下 *.py 与 feature.yaml（含注释、docstring）。
词源每次运行动态生成：游戏定义、规则 json、知识库卡与阶梯清单、tiles.yaml、插件 feature.yaml。
白名单只有 assets/、vendor/、local/、tests/；不设行内豁免。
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

import ast
import io
import json
import re
import tokenize
from functools import lru_cache
from pathlib import Path

import yaml

TOOL = Path(__file__).resolve().parents[1]
REPO = TOOL.parents[2]
KB = REPO / "kb" / "frameworks" / "test" / "game-mahjong"
XTEMP = REPO / "run"
L1 = ("core", "cli.py", "execution", "adapters")
L2 = ("features",)
ID_RE = re.compile(r"\b[A-Z]+-[A-Z]{2}-[A-Z0-9-]+\b")
CJK = "\u4e00-\u9fff"


def _yaml(path: Path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return {}


def _walk(obj, key: str):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from _walk(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v, key)


def _md_cells(path: Path, header: str) -> set[str]:
    out: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*%s\s*\|\s*([^|]+?)\s*\|" % re.escape(header), line)
        if m and m.group(1) not in ("—", "-", ""):
            out.add(m.group(1))
    return out


def _game_defs() -> list[dict]:
    return [_yaml(p) for p in sorted((TOOL / "assets" / "games").rglob("*.yaml"))]


@lru_cache(maxsize=1)
def vocab() -> dict[str, set[str]]:
    games = _game_defs()
    ids = {str((g.get("identity") or {}).get("game_id") or "") for g in games}
    ids |= {p.name for p in KB.iterdir() if p.is_dir() and p.name.isdigit()}
    ids |= {p.name for p in XTEMP.iterdir() if p.is_dir() and p.name.isdigit()} if XTEMP.is_dir() else set()
    ids.discard("")

    fans: set[str] = set()
    cards: set[str] = set()
    for card in KB.glob("*/*/data/*.md"):
        cards.add(card.stem)
        # 一体卡遗留：番型ID 曾在 data；拆分后只在 settlement
        fans |= {x for x in _md_cells(card, "番型ID") if x.isdigit()}
    for settle in KB.glob("*/*/settlement/*.md"):
        fans |= {x for x in _md_cells(settle, "番型ID") if x.isdigit()}
    for arch in XTEMP.glob("*/blueprint/runtime/test/1-sources/arch.yaml"):
        fans |= {str(f.get("id")) for f in _yaml(arch).get("fans") or [] if str(f.get("id") or "").isdigit()}

    stages: set[str] = set()
    suites: set[str] = set()
    ladder = KB / "_common" / "ladder" / "ladder-list.md"
    if ladder.is_file():
        text = ladder.read_text(encoding="utf-8")
        stages |= set(ID_RE.findall(text))
        in_suite = False
        for line in text.splitlines():
            if line.startswith("## "):
                in_suite = line.strip().endswith("套")
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if in_suite and len(cells) > 2 and re.fullmatch(r"[A-Z]{2}", cells[1]):
                suites.add(cells[1])

    keys: set[str] = set()
    for g in games:
        keys |= {str((v or {}).get("key")) for v in _walk(g, "config") if isinstance(v, dict) and v.get("key")}
        for sw in _walk(g, "switches"):
            keys |= {str(v) for v in (sw or {}).values()} if isinstance(sw, dict) else set()
        for sw in _walk(g, "action_switches"):
            keys |= {str(v) for v in (sw or {}).values()} if isinstance(sw, dict) else set()
    for rule in (TOOL / "assets" / "rules").rglob("*.json"):
        keys |= set(json.loads(rule.read_text(encoding="utf-8")))

    tiles_doc = _yaml(TOOL / "vendor" / "game_format" / "mahjong" / "tiles.yaml")
    tile_names: set[str] = set()
    by_name: dict[str, int] = {}
    for t in tiles_doc.get("tiles") or []:
        for name in (str(t.get("id")), str(t.get("cn"))):
            by_name[name] = int(t["value"])
            if len(name) >= 2:
                tile_names.add(name)
    for t in tiles_doc.get("back_tiles") or []:
        tile_names.add(str(t.get("cn")))

    jokers: set[str] = set()
    for g in games:
        caps = g.get("capabilities") or {}
        wild = caps.get("wildcard") or g.get("wildcard") or {}
        for name in (wild.get("tile"), wild.get("substitute")):
            if name and str(name) in by_name:
                jokers.add(str(by_name[str(name)]))
    for cfg in KB.glob("*/test-config.yaml"):
        for v in _walk(_yaml(cfg), "tile"):
            if str(v) in by_name:
                jokers.add(str(by_name[str(v)]))

    types: set[str] = set()
    words: set[str] = set()
    for fy in (TOOL / "features").glob("*/feature.yaml"):
        doc = _yaml(fy)
        if doc.get("type"):
            types |= {str(doc["type"]), str(doc.get("name") or fy.parent.name)}
        words |= {str(w) for w in doc.get("skill_lint") or []}
    return {"ids": ids, "fans": fans, "cards": cards, "stages": stages, "suites": suites,
            "keys": keys, "tiles": tile_names, "jokers": jokers, "types": types, "words": words}


def _files() -> list[Path]:
    out: list[Path] = []
    for top in L1 + L2:
        p = TOOL / top
        if p.is_file():
            out.append(p)
            continue
        out.extend(sorted(p.rglob("*.py")))
        out.extend(sorted(p.rglob("feature.yaml")))
    return [f for f in out if "__pycache__" not in f.parts]


def _layer(path: Path) -> str:
    return "L1" if path.relative_to(TOOL).parts[0] in L1 else "L2"


def _texts(path: Path) -> list[tuple[int, str]]:
    """可检文本：py 取注释 + 字符串字面量（含 docstring）；yaml 取全文。"""
    src = path.read_text(encoding="utf-8")
    if path.suffix != ".py":
        return list(enumerate(src.splitlines(), 1))
    out = []
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type in (tokenize.COMMENT, tokenize.STRING) or tok.type == getattr(tokenize, "FSTRING_MIDDLE", -1):
            out.append((tok.start[0], tok.string))
    return out


def _word(term: str) -> re.Pattern:
    return re.compile(r"(?<![\w-])%s(?![\w-])" % re.escape(term))


def _text_hits(path: Path) -> list[str]:
    v = vocab()
    layer = _layer(path)
    groups = [("游戏/基座ID", v["ids"]), ("番型ID", v["fans"]), ("阶段/套ID", v["stages"]),
              ("用例ID", v["cards"]), ("配置键", v["keys"])]
    if layer == "L1":
        groups.append(("类型名", v["types"]))
    pats = [(label, term, _word(term)) for label, terms in groups for term in sorted(terms)]
    suite_pats = [(s, re.compile(r"(?<![\w-])%s(?![\w-])" % s)) for s in sorted(v["suites"])]
    hits: list[str] = []
    for line, text in _texts(path):
        for label, term, pat in pats:
            if pat.search(text):
                hits.append("%s:%d %s %s" % (path.relative_to(TOOL), line, label, term))
        for s, pat in suite_pats:
            if pat.search(text):
                hits.append("%s:%d 套 %s" % (path.relative_to(TOOL), line, s))
        for name in sorted(v["tiles"]):
            if name in text:
                hits.append("%s:%d 牌名 %s" % (path.relative_to(TOOL), line, name))
        if re.search(r"(?<![\d.])[1-9][万条筒]", text):
            hits.append("%s:%d 牌名 <数字+花色>" % (path.relative_to(TOOL), line))
        if layer == "L1":
            for w in sorted(v["words"]):
                if w in text:
                    hits.append("%s:%d 业务词 %s" % (path.relative_to(TOOL), line, w))
    return hits


SEAT_STRINGS = re.compile(r"^(?:ABCD|ABC|ABCDE)$")


def _ast_hits(path: Path) -> list[str]:
    if path.suffix != ".py":
        return []
    v = vocab()
    tree = ast.parse(path.read_text(encoding="utf-8"))
    rel = path.relative_to(TOOL)
    jokers = {int(x) for x in v["jokers"]}
    fans = {int(x) for x in v["fans"]}
    ids = {int(x) for x in v["ids"]}
    hits: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range":
            if any(isinstance(a, ast.Constant) and a.value == 4 for a in node.args):
                hits.append("%s:%d 座位假设 range(4)" % (rel, node.lineno))
        elif isinstance(node, ast.Compare):
            for c in [node.left, *node.comparators]:
                if isinstance(c, ast.Constant) and c.value == 4 and type(c.value) is int:
                    hits.append("%s:%d 座位假设 ==4" % (rel, node.lineno))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if SEAT_STRINGS.match(node.value):
                hits.append("%s:%d 座位假设 %r" % (rel, node.lineno, node.value))
            if _layer(path) == "L1" and node.value in v["types"]:
                hits.append("%s:%d 类型名 %r" % (rel, node.lineno, node.value))
            if node.value in v["suites"]:
                hits.append("%s:%d 套 %r" % (rel, node.lineno, node.value))
        elif isinstance(node, ast.Constant) and type(node.value) is int:
            if node.value in jokers:
                hits.append("%s:%d 财神牌值 %d" % (rel, node.lineno, node.value))
            if node.value in fans or node.value in ids:
                hits.append("%s:%d ID 数值 %d" % (rel, node.lineno, node.value))
        elif isinstance(node, (ast.Import, ast.ImportFrom)) and _layer(path) == "L1":
            mod = getattr(node, "module", None) or ""
            names = [mod] + [a.name for a in node.names]
            if any(re.match(r"features\.(?!shared)", n) or n in v["types"] and mod == "features" for n in names):
                hits.append("%s:%d L1 直接导入插件 %s" % (rel, node.lineno, mod or names))
    return hits


def all_hits() -> list[str]:
    out: list[str] = []
    for f in _files():
        out.extend(_text_hits(f))
        out.extend(_ast_hits(f))
    return out


def test_vocab_sources_not_empty():
    v = vocab()
    for key in ("ids", "fans", "stages", "suites", "keys", "tiles", "jokers", "types", "words", "cards"):
        assert v[key], "词源为空：%s（检查词源路径）" % key


def test_scan_scope_not_empty():
    files = _files()
    assert len(files) >= 30, files
    assert any(f.name == "feature.yaml" for f in files)


def test_no_game_literals():
    hits = all_hits()
    assert not hits, "代码含游戏差异字面量（%d 处）:\n%s" % (len(hits), "\n".join(hits[:80]))


if __name__ == "__main__":
    import collections
    hits = all_hits()
    print(len(hits))
    for k, n in collections.Counter(h.split(":")[0] for h in hits).most_common():
        print(n, k)

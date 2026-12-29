#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# @xc.asset id: tool-common-code-ownership
# @layer: tool
# @stage: contract
# @profile: -
# @purpose: 概要设计开始生成动态代码归属（可写/只读）与阶段修复上限；供 land-source 编译分类使用
# @owners: template
"""生成 code_ownership.yaml（唯一来源：profile.layout + change.yaml）。

判定在概要第一步、脚手架拷贝之前写定，不看 proto 里有没有 message：
- 系列目录里没有别的 *_server 玩法（或显式 series_state=new）→ 系列首个玩法，系列公共层可写；
- 已有别的玩法目录 → 子游戏，系列公共层只读，仅本玩法目录可写；
- 脚手架模板协议不算已有系列。框架目录永远只读。
- blueprint / land-source 沿用 contract 这份，不再按拷贝后的文件重判。

用法：
    py -3 tool-common-code-ownership.py --module-dir run/<module> --stage contract|blueprint|land-source
    py -3 tool-common-code-ownership.py --module-dir ... --owner-of <file>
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
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402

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

DEFAULT_LIMITS = {
    "recheck_rounds": 5,
    "compile_rounds": 20,
    "verify_compile_rounds": 20,
    "upstream_blocked_rounds": 0,
}
PROTO_MSG = re.compile(r"(?m)^\s*message\s+\w+\s*\{")


def _read_text(path: Path) -> str:
    data = Path(path).read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _repo_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    raise SystemExit("FAIL 找不到技能包根（xc/）")


def _change(repo: Path) -> dict:
    path = workspace_root() / "run" / "change.yaml"
    if not path.is_file():
        raise SystemExit("FAIL 缺 change.yaml：%s" % path)
    return yaml.safe_load(_read_text(path)) or {}


def _rel(path: Path | None, base: Path) -> str:
    if path is None:
        return ""
    try:
        return str(Path(path).resolve().relative_to(base.resolve())).replace("\\", "/")
    except ValueError:
        return ""


def _has_messages(common: Path | None) -> bool:
    if common is None or not Path(common).is_dir():
        return False
    for proto in Path(common).rglob("*.proto"):
        if PROTO_MSG.search(_read_text(proto)):
            return True
    return False


def _other_plays(series_dir: Path | None, game: str) -> list[str]:
    """系列目录里除本玩法以外的 *_server。common_game 与模板 proto 不算玩法。"""
    if series_dir is None or not Path(series_dir).is_dir():
        return []
    me = "%s_server" % game
    others = []
    for child in sorted(Path(series_dir).iterdir()):
        if not child.is_dir():
            continue
        name = child.name
        if name in ("common_game", "protocol") or name == me:
            continue
        if name.endswith("_server"):
            others.append(name)
    return others


def build(repo: Path, module_dir: Path) -> dict:
    cfg = _change(repo)
    gi = cfg.get("game_info") or {}
    series = str(gi.get("logic_series") or "").strip()
    game = str(gi.get("logic_game") or "").strip()
    if not series or not game:
        raise SystemExit("FAIL change.yaml 缺 logic_series / logic_game")
    code_root = Path(str((cfg.get("project_info") or {}).get("server_code_root") or ""))
    if not code_root.is_absolute():
        code_root = resolve_workspace_path(str(code_root))
    src = code_root / "src"
    game_dir = layout_path(code_root, "game_dir", series=series, game=game)
    common_dir = layout_path(code_root, "common_dir", series=series)
    series_dir = layout_path(code_root, "series_dir", series=series)
    frame_dir = layout_path(code_root, "frame_dir")

    declared = str(cfg.get("series_state") or gi.get("series_state") or "").strip()
    others = _other_plays(series_dir, game)
    if declared in ("new", "existing"):
        state, basis = declared, "change.yaml.series_state"
    elif others:
        state, basis = "existing", "系列下已有其他玩法: " + ",".join(others)
    else:
        state, basis = "new", "系列首个玩法（脚手架模板协议不算已有）"

    writable = [_rel(game_dir, src)] if game_dir else []
    if state == "new" and common_dir:
        writable.append(_rel(common_dir, src))
    readonly = [_rel(frame_dir, src)] if frame_dir else []
    if state == "existing" and series_dir:
        readonly.append(_rel(series_dir, src))

    limits = dict(DEFAULT_LIMITS)
    override = cfg.get("limits") or {}
    if isinstance(override, dict):
        limits.update({k: int(override[k]) for k in limits if str(override.get(k, "")).strip().isdigit()})

    return {
        "version": 1,
        "module": module_dir.name,
        "series": series,
        "game": game,
        "series_state": state,
        "basis": basis,
        "code_root": str(code_root).replace("\\", "/"),
        "src_dir": str(src).replace("\\", "/"),
        "writable": [p for p in writable if p],
        "readonly": [p for p in readonly if p],
        "limits": limits,
    }


def _match(rel: str, prefixes: list[str]) -> bool:
    rel = rel.replace("\\", "/")
    return any(rel == p or rel.startswith(p.rstrip("/") + "/") for p in prefixes if p)


def owner_of(rel: str, doc: dict) -> str:
    if _match(rel, doc.get("writable") or []):
        return "writable"
    if _match(rel, doc.get("readonly") or []):
        return "readonly"
    return "unknown"


def load_frozen(module_dir: Path) -> dict | None:
    """blueprint / land-source 沿用概要第一步写定的归属，不按脚手架拷贝后的文件重判。"""
    prior = module_dir / "contract" / "runtime" / "code_ownership.yaml"
    if not prior.is_file():
        return None
    doc = yaml.safe_load(_read_text(prior)) or {}
    if doc.get("series_state") not in ("new", "existing"):
        return None
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--stage", choices=("contract", "blueprint", "land-source"), default="contract")
    ap.add_argument("--owner-of", default="")
    a = ap.parse_args()
    repo = _repo_root()
    module_dir = Path(a.module_dir)
    if not module_dir.is_absolute():
        module_dir = resolve_workspace_path(str(module_dir))
    if a.stage == "contract" or a.owner_of:
        doc = build(repo, module_dir)
    else:
        doc = load_frozen(module_dir) or build(repo, module_dir)
    if a.owner_of:
        rel = a.owner_of
        src = Path(doc["src_dir"])
        try:
            rel = str(Path(rel).resolve().relative_to(src)).replace("\\", "/")
        except ValueError:
            pass
        print(owner_of(rel, doc))
        return 0
    out = module_dir / a.stage / "runtime" / "code_ownership.yaml"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8", newline="\n")
    print("OK ownership series_state=%s writable=%d readonly=%d -> %s"
          % (doc["series_state"], len(doc["writable"]), len(doc["readonly"]), out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# -*- coding: utf-8 -*-
"""AssetAdapter：game def / rules / SO 溯源。"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from core import artifacts, paths, registry

SCHEMA = "xflow-source-assets"
# 逻辑验证回放以 SDD / local-dev 产出的 debug Logic 为准；默认不自动选用 release。
SO_DEBUG_RE = re.compile(r"debug-Logic", re.IGNORECASE)
# 缺 debug 时提示既有编译入口（compile_game.py 固定编 *_debug_Logic，禁止为验证去编 release）。
SO_DEBUG_COMPILE_HINT = (
    "python3 xcodeDev/game/local-dev/scripts/compile_game.py <game_id>"
)


class AssetError(RuntimeError):
    pass


def debug_compile_hint(game_id: str) -> str:
    """缺 debug SO 时的既有编译命令（通用，不写死某个游戏）。"""
    return SO_DEBUG_COMPILE_HINT.replace("<game_id>", str(game_id))


def game_def_path(players: int, game_id: str) -> Path:
    return paths.ASSETS / "games" / ("%dp" % players) / ("%s.yaml" % game_id)


def load_game_def(players: int, game_id: str) -> dict[str, Any]:
    path = game_def_path(players, game_id)
    if not path.is_file():
        raise AssetError("game def 缺失: %s" % path)
    doc = artifacts.read_yaml(path) or {}
    if not doc.get("identity"):
        raise AssetError("game def 缺少 identity: %s" % path)
    return doc


def load_rules(doc: dict[str, Any], game_path: Path) -> dict[str, Any]:
    rule = doc.get("rule") or {}
    rel = rule.get("file")
    if rel:
        path = (game_path.parent / str(rel)).resolve()
        if not path.is_file():
            raise AssetError("rule 文件缺失: %s" % path)
        return artifacts.read_json(path)
    return dict(rule.get("inline") or {})


def _is_debug_so(path: Path) -> bool:
    return bool(SO_DEBUG_RE.search(path.name))


def _rel(path: Path) -> str:
    return str(path.relative_to(paths.ROOT)) if path.is_relative_to(paths.ROOT) else str(path)


def _missing(game_id: str, reason: str = "") -> dict[str, Any]:
    return {
        "status": "missing",
        "source": "",
        "path": "",
        "sha256": "",
        "built_from": "",
        "gate_eligible": False,
        "candidates": [],
        "compile_hint": debug_compile_hint(game_id),
        "reason": reason or "缺 2-so debug SO，先跑 env → 2-test-so-prep",
    }


def resolve_so(
    module: str,
    game_id: str,
    explicit: str | None = None,
    allow_temp: bool = False,
    require_debug: bool = True,
) -> dict[str, Any]:
    """只认 `5-test-rule/2-so/` 下的 debug Logic `.so`（读兼容旧 1-so；或 `--so` 显式文件）。

    不扫其它目录。local-dev/so/compiled 不是权威源。
    """
    _ = allow_temp
    if explicit:
        path = Path(explicit)
        if not path.is_absolute():
            candidate = paths.ROOT / path
            if not candidate.exists():
                text = path.as_posix()
                if text.startswith("xtemp/"):
                    alt = paths.ROOT / "xc" / text
                    if alt.exists():
                        candidate = alt
            path = candidate
        if path.is_dir():
            raise AssetError("--so 须为文件（不再支持目录内挑 SO）: %s" % path)
        if not path.is_file():
            raise AssetError("--so 指定的文件不存在: %s" % path)
        if require_debug and not _is_debug_so(path):
            raise AssetError("--so 须为 debug Logic: %s；请编 debug：%s"
                            % (path, debug_compile_hint(game_id)))
        return _so_record(path, "explicit")

    path = paths.authority_debug_so(module, game_id)
    if path is None or not path.is_file():
        return _missing(game_id, "缺 2-so debug SO: %s；先跑 env → 2-test-so-prep" % paths.so_dir(module))
    if require_debug and not _is_debug_so(path):
        return _missing(game_id, "2-so 非 debug；请编 debug：%s" % debug_compile_hint(game_id))
    source = "2-so" if "2-so" in path.as_posix() else "1-so"
    return _so_record(path, source, debug=True)


def _so_record(path: Path, source: str, debug: bool | None = None,
               built_at: str = "") -> dict[str, Any]:
    is_debug = _is_debug_so(path) if debug is None else bool(debug)
    return {
        "status": "ok",
        "source": source,
        "path": _rel(path),
        "sha256": artifacts.sha256_file(path),
        "built_from": str(path.parent),
        "built_at": built_at,
        "gate_eligible": True,
        "temp": False,
        "debug": is_debug,
        "candidates": [_rel(path)],
    }


def parse(module: str, game_id: str, players: int) -> dict[str, Any]:
    path = game_def_path(players, game_id)
    if not path.is_file():
        return {"schema_version": SCHEMA, "status": "absent", "reason": "game def missing: %s" % path}
    doc = load_game_def(players, game_id)
    rules = load_rules(doc, path)
    return {
        "schema_version": SCHEMA,
        "status": "ok",
        "game_def": doc,
        "game_def_path": str(path.relative_to(paths.ROOT)) if path.is_relative_to(paths.ROOT) else str(path),
        "rules": rules,
        "players": players,
        "game_id": game_id,
    }


def _scalar(raw: Any) -> Any:
    text = str(raw).strip().lower()
    if text in ("true", "false"):
        return 1 if text == "true" else 0
    try:
        return int(text)
    except ValueError:
        return str(raw).strip()


def arch_consistency(assets_doc: dict[str, Any], config_keys: list[Any]) -> list[str]:
    """game def 与 2-arch 创房配置一致性：rule 默认值、模式绑定、动作开关、续行口径（能力键见插件注册表）。"""
    if assets_doc.get("status") != "ok":
        return []
    game_def = assets_doc.get("game_def") or {}
    caps = game_def.get("capabilities")
    rules = assets_doc.get("rules") or {}
    room = {str(k.key): _scalar(k.default) for k in config_keys
            if str(getattr(k, "scope", "create_room")) == "create_room" and str(k.default) != ""}
    problems: list[str] = list(registry.capability_problems(caps))
    if problems:
        return problems
    for key, default in sorted(room.items()):
        if key not in rules:
            problems.append("rule 缺 2-arch 创房键 %s（默认 %s）" % (key, default))
        elif _scalar(rules[key]) != default:
            problems.append("rule.%s=%s 与 2-arch 默认 %s 不一致" % (key, rules[key], default))
    binding = registry.capability(caps, "wildcard.config") or {}
    if binding:
        key = str(binding.get("key") or "")
        if key not in room:
            problems.append("wildcard.config.key=%s 不在 2-arch 创房配置" % key)
        else:
            mode = next((m for m, v in (binding.get("modes") or {}).items()
                         if _scalar(v) == room[key]), None)
            wtype = str(registry.capability(caps, "wildcard.type") or "none")
            if mode is None:
                problems.append("wildcard.config.modes 未覆盖 2-arch 默认 %s=%s" % (key, room[key]))
            elif (mode == "none") != (wtype == "none"):
                problems.append("wildcard.type=%s 与 2-arch 默认 %s=%s（%s）不一致"
                                % (wtype, key, room[key], mode))
    for action, key in (registry.capability(caps, "action.switches") or {}).items():
        if str(key) not in room:
            problems.append("action.switches.%s=%s 不在 2-arch 创房配置" % (action, key))
    cont_key = str(registry.capability(caps, "hu.continuation_config") or "")
    if cont_key and cont_key in room:
        expect = "multi_winner" if room[cont_key] else "single_winner"
        actual = str(registry.capability(caps, "hu.continuation") or "")
        if actual != expect:
            problems.append("hu.continuation=%s 与 2-arch %s=%s 不一致（应为 %s）"
                            % (actual, cont_key, room[cont_key], expect))
    return problems


def input_files(players: int, game_id: str) -> list[Path]:
    path = game_def_path(players, game_id)
    files = [path]
    if path.is_file():
        try:
            doc = artifacts.read_yaml(path) or {}
            rule = doc.get("rule") or {}
            if rule.get("file"):
                files.append((path.parent / str(rule["file"])).resolve())
        except Exception:
            pass
    return [f for f in files if f.is_file()]

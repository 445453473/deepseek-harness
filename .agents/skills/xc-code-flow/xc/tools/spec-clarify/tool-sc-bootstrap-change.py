#!/usr/bin/env python3
"""Create the spec-clarify change baseline from the fixed spec configuration."""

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
from bootstrap import workspace_root  # noqa: E402

import argparse
import json
import sys
from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = REPO_ROOT / workspace_root() / "doc" / "xc_spce_info.json"
CHANGE_YAML = REPO_ROOT / workspace_root() / "xtemp" / "change.yaml"
CLIENT_FRAMEWORKS = REPO_ROOT / "xc" / "knowledge" / "frameworks" / "client"
DEFAULT_TEMPLATE_ID = "10001"

_COMMON = REPO_ROOT / "xc" / "tools" / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

from game_identity import apply_game_config  # noqa: E402
from profile_yaml import normalize_profile  # noqa: E402


def repo_relative(path: Path) -> str:
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def resolve_repo_path(raw: str) -> Path:
    path = Path(raw.strip())
    if not path.is_absolute():
        path = REPO_ROOT / path
    return path


def overlay_fields(config: dict) -> dict:
    project = config.get("project_info") or {}
    game = config.get("game_info") or {}
    return {
        "baseline_game_id": str(project.get("baseline_game_id") or "").strip(),
        "baseline_label": str(project.get("baseline_label") or "").strip(),
        "game_label": str(
            game.get("game_label") or config.get("game_name") or game.get("game_name") or ""
        ).strip(),
        "play_mode_id": str(game.get("play_mode_id") or "").strip(),
        "template_client_code": str(project.get("template_client_code") or "").strip(),
        "template_server_code": str(project.get("template_server_code") or "").strip(),
    }


def is_overlay(game_id: str, fields: dict) -> bool:
    mode = str(fields.get("play_mode_id") or "").strip()
    return bool(mode and mode != game_id)


def optional_round_fields(config: dict) -> dict:
    """Read optional incremental / mode fields from config, project_info, or game_info."""
    def pick(key: str) -> str:
        for src in (config, config.get("project_info") or {}, config.get("game_info") or {}):
            value = str((src or {}).get(key) or "").strip()
            if value:
                return value
        return ""
    return {key: pick(key) for key in ("variant", "base_module", "base_baseline", "game_mode", "delta_of")}


def validate_template_paths(game_id: str, fields: dict, defer_missing: bool = False) -> str:
    overlay = is_overlay(game_id, fields)
    client = fields["template_client_code"]
    server = fields["template_server_code"]
    if overlay and (not client or not server):
        return "overlay requires project_info.template_client_code and template_server_code"
    for name in ("template_client_code", "template_server_code"):
        raw = fields[name]
        if not raw:
            continue
        path = resolve_repo_path(raw)
        if not path.exists() and not defer_missing:
            return "%s not found: %s" % (name, raw)
    return ""


def quote_yaml(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def resolve_template_id(cli_value: str, config: dict, profile: str, profile_cfg: dict) -> str:
    """Resolve client KB template_id: CLI > template_id > baseline_game_id > profile > frameworks.yaml > 10001."""
    project = config.get("project_info") or {}
    candidates = [
        cli_value,
        str(project.get("template_id") or ""),
        str(project.get("baseline_game_id") or ""),
        str(((profile_cfg.get("client_knowledge") or {}).get("default_template_id")) or ""),
    ]
    for candidate in candidates:
        value = candidate.strip()
        if value:
            return value
    frameworks_path = CLIENT_FRAMEWORKS / profile / "frameworks.yaml"
    try:
        frameworks = yaml.safe_load(frameworks_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        frameworks = {}
    if not isinstance(frameworks, dict):
        frameworks = {}
    for key in ("default_template_id", "template_id"):
        value = str(frameworks.get(key) or "").strip()
        if value:
            return value
    return DEFAULT_TEMPLATE_ID


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read xc_spce_info.json and write the spec-clarify change baseline"
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--change", type=Path, default=CHANGE_YAML)
    parser.add_argument("--defer-template-paths", action="store_true",
                        help="先生成基线，环境初始化后重新检查模板路径")
    parser.add_argument(
        "--template-id",
        default="",
        help="client KB directory check only; not written. "
        "default: CLI > project_info.template_id > project_info.baseline_game_id "
        "> profile.client_knowledge.default_template_id > frameworks.yaml > 10001. "
        "change.yaml stores baseline_game_id, not template_id",
    )
    args = parser.parse_args()

    config_path = args.config.resolve()
    try:
        config = apply_game_config(json.loads(config_path.read_text(encoding="utf-8")), REPO_ROOT)
        game = config.get("game_info") or {}
        server = config.get("server") or {}
        spec = config.get("spec_info") or {}
        game_id = str(config.get("game_id") or game.get("game_id") or "").strip()
        game_name = str(config.get("game_name") or game.get("game_name") or "").strip()
        logic_series = str(server.get("logic_series") or game.get("logic_series") or "").strip()
        logic_game = str(server.get("logic_game") or game.get("logic_game") or "").strip()
        game_key = logic_game or str(game.get("game_key") or "").strip()
        profile = str(config.get("project_profile") or "").strip()
        spec_path = str(spec.get("spec_path") or "").strip()
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        print(f"ERROR: invalid spec configuration {config_path}: {exc}", file=sys.stderr)
        return 2

    if not game_id or not profile or not spec_path:
        print("ERROR: game_id, project_profile, and spec_path must be non-empty", file=sys.stderr)
        return 2

    source = (REPO_ROOT / ".xflow" / spec_path).resolve()
    if not source.is_dir():
        print(f"ERROR: spec_path is not a directory: {source}", file=sys.stderr)
        return 2

    profile_path = REPO_ROOT / "xc" / "profiles" / profile / "profile.yaml"
    try:
        profile_cfg = normalize_profile(
            yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}
        )
    except (OSError, yaml.YAMLError) as exc:
        print(f"ERROR: invalid profile config {profile_path}: {exc}", file=sys.stderr)
        return 2
    server_cfg = profile_cfg.get("server") or {}
    common_cfg = profile_cfg.get("common") or {}
    client_cfg = profile_cfg.get("client") or {}
    code_root = str(server_cfg.get("code_root") or profile_cfg.get("code_root") or "").strip()
    if not code_root:
        print(f"ERROR: profile {profile} has no code_root: {profile_path}", file=sys.stderr)
        return 2
    client_code_root = str(client_cfg.get("code_root") or profile_cfg.get("client_code_root") or "").strip()
    knowledge_root = str(
        common_cfg.get("knowledge_root") or profile_cfg.get("knowledge_root")
        or (config.get("project_info") or {}).get("knowledge_root_path")
        or "xc/knowledge"
    ).strip()
    template_id = resolve_template_id(args.template_id, config, profile, profile_cfg)
    overlay = overlay_fields(config)
    round_fields = optional_round_fields(config)
    err = validate_template_paths(game_id, overlay, args.defer_template_paths)
    if err:
        print("ERROR: %s" % err, file=sys.stderr)
        return 2
    template_dir = CLIENT_FRAMEWORKS / profile / template_id
    if (CLIENT_FRAMEWORKS / profile).is_dir() and not template_dir.is_dir():
        print(
            f"WARN: client knowledge template dir missing: {repo_relative(template_dir)}",
            file=sys.stderr,
        )

    change_path = args.change.resolve()
    phase = ""
    if change_path.is_file():
        import re as _re
        _m = _re.search(
            r"(?m)^phase:\s*['\"]?([A-Za-z0-9_]+)",
            change_path.read_text(encoding="utf-8", errors="replace"),
        )
        if _m:
            phase = _m.group(1)
    change_path.parent.mkdir(parents=True, exist_ok=True)
    change_path.write_text(
        "# Generated from doc/xc_spce_info.json. Do not edit manually.\n"
        "# project_info 的路径镜像自 profile.yaml（profile 为唯一权威），此处只读不手改。\n"
        f"project_profile: {quote_yaml(profile)}\n"
        "game_info:\n"
        f"  game_id: {quote_yaml(game_id)}\n"
        f"  client_res_id: {quote_yaml(str(game.get('client_res_id', '')).strip())}\n"
        f"  game_name: {quote_yaml(game_name)}\n"
        f"  game_key: {quote_yaml(game_key)}\n"
        f"  play_key: {quote_yaml(str(game.get('play_key', '')).strip())}\n"
        f"  play_mode_id: {quote_yaml(overlay['play_mode_id'])}\n"
        f"  logic_series: {quote_yaml(logic_series)}\n"
        f"  logic_game: {quote_yaml(logic_game)}\n"
        "project_info:\n"
        f"  client_code_root: {quote_yaml(client_code_root)}\n"
        f"  server_code_root: {quote_yaml(code_root)}\n"
        f"  knowledge_root_path: {quote_yaml(knowledge_root)}\n"
        f"  baseline_game_id: {quote_yaml(overlay['baseline_game_id'] or template_id)}\n"
        f"  baseline_label: {quote_yaml(overlay['baseline_label'])}\n"
        f"  template_client_code: {quote_yaml(overlay['template_client_code'])}\n"
        f"  template_server_code: {quote_yaml(overlay['template_server_code'])}\n"
        "spec_info:\n"
        f"  spec_id: {quote_yaml(str(spec.get('spec_id', '')).strip())}\n"
        f"  spec_version: {quote_yaml(str(spec.get('spec_version', '')).strip())}\n"
        f"  spec_path: {quote_yaml(repo_relative(source))}\n"
        f"variant: {quote_yaml(round_fields['variant'])}\n"
        f"base_module: {quote_yaml(round_fields['base_module'])}\n"
        f"base_baseline: {quote_yaml(round_fields['base_baseline'])}\n"
        f"game_mode: {quote_yaml(round_fields['game_mode'])}\n"
        f"delta_of: {quote_yaml(round_fields['delta_of'])}\n"
        + (f"phase: {quote_yaml(phase)}\n" if phase else ""),
        encoding="utf-8",
    )
    print(f"generated: {repo_relative(change_path)}")
    print(f"game_id: {game_id}")
    print(f"baseline_game_id: {overlay['baseline_game_id'] or template_id}")
    print(f"spec_path: {repo_relative(source)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# -*- coding: utf-8 -*-
"""按 project_profile 解析家族 skill yaml。

嵌套 profile 引用展开（供 blueprint / land-source / accept-build 共用）：

  raw_profile_data()        读原始嵌套 dict，不做扁平化
        |
        v
  expand_doc(doc, variables) 反复把 {server.code_root} / {series} 等替换成实值
        |
        v
  verify_context()          取出 verify 分组 -> 绝对路径 + capabilities
        |
        v
  build_verify_plan.py      写 accept-build/runtime/verify_plan.json

扁平化 normalize_profile() / profile_data() 保持原行为，老调用方不受影响。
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

import json
import re
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

def repo_root(start: Path | None = None) -> Path:
    here = (start or Path(__file__)).resolve()
    for parent in [here, *here.parents]:
        if (parent / "SKILL.md").is_file() and (parent / "scripts").is_dir():
            return parent
    return Path.cwd()


def project_profile(root: Path | None = None) -> str:
    candidates = []
    if root:
        candidates.append(Path(root) / "req" / "xc_spce_info.json")
    try:
        candidates.append(workspace_root() / "req" / "xc_spce_info.json")
    except FileNotFoundError:
        pass
    for path in candidates:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        profile = str(data.get("project_profile") or "").strip()
        if profile or path.is_file():
            return profile
    return ""


def family_from_profile(profile: str) -> str:
    profile = str(profile or "").strip()
    return profile[5:] if re.fullmatch(r"game-[A-Za-z0-9_]+", profile) else ""


def yaml_family(root: Path | None = None) -> str:
    return family_from_profile(project_profile(root))


def resolve_skill_yaml(skill_dir: Path, name: str, root: Path | None = None) -> Path:
    r = root or repo_root()
    base = skill_dir / "references" / "yaml"
    profile = project_profile(r)
    if profile and re.fullmatch(r"[A-Za-z0-9_-]+", profile):
        from pack import stage_yaml_path

        packed = stage_yaml_path(skill_dir, name, profile)
        if packed.is_file():
            return packed
        raise FileNotFoundError(
            "内容包缺少阶段配置: packs/%s/stage-yaml/%s/%s" % (profile, skill_dir.name, name)
        )
    return base / name


def load_yaml(path: Path) -> Any:
    if yaml is None:
        raise RuntimeError("PyYAML is required")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def normalize_profile(data: dict) -> dict:
    """把 common / server / client 分组展开成历史扁平键，兼容既有调用方。"""
    if not isinstance(data, dict):
        return {}
    out = dict(data)
    common = out.get("common") or {}
    for key, value in common.items():
        out.setdefault(key, value)
    server = out.get("server") or {}
    for key, value in server.items():
        out.setdefault(key, value)
    client = out.get("client") or {}
    if client.get("code_root") and not out.get("client_code_root"):
        out["client_code_root"] = client["code_root"]
    return out


def _change_path_override(r: Path) -> dict:
    """读 run/change.yaml 的 project_info 路径覆盖；缺失或空值回落 profile。"""
    path = workspace_root() / "run" / "change.yaml"
    if yaml is None or not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8", errors="replace")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    info = data.get("project_info") or {}
    out = {}
    server = str(info.get("server_code_root") or "").strip()
    client = str(info.get("client_code_root") or "").strip()
    if server:
        out["code_root"] = server
    if client:
        out["client_code_root"] = client
    return out


def profile_data(root: Path | None = None, profile: str = "") -> dict:
    r = root or repo_root()
    profile = profile or project_profile(r)
    if not profile:
        return {}
    from pack import profile_yaml_path

    path = profile_yaml_path(profile)
    if not path.is_file():
        return {}
    data = normalize_profile(load_yaml(path))
    data.update(_change_path_override(r))
    return data


def layout(root: Path | None = None) -> dict:
    return profile_data(root).get("layout") or {}


def layout_path(code_root: Path, key: str, *, series: str = "", game: str = "") -> Path | None:
    root = repo_root()
    raw = str(layout(root).get(key) or "").strip()
    if not raw:
        return None
    raw = raw.format(series=series, game=game)
    path = Path(raw)
    return path if path.is_absolute() else (code_root / path)


def reference_root(code_root: Path | None = None) -> tuple[Path | None, bool]:
    """配置唯一入口：profile.reference_root。返回 (目录, 是否声明)。"""
    data = profile_data()
    raw = str(data.get("reference_root") or "").strip()
    if not raw:
        return None, False
    if code_root is None:
        raw_code = str(data.get("code_root") or "").strip()
        if raw_code:
            code_root = Path(raw_code)
            if not code_root.is_absolute():
                code_root = resolve_workspace_path(raw_code)
    if "{code_root}" in raw:
        if code_root is None:
            return None, True
        raw = raw.replace("{code_root}", str(code_root))
    path = Path(raw)
    if not path.is_absolute():
        path = resolve_workspace_path(raw)
    return (path if path.is_dir() else None), True


def file_path(code_root: Path, key: str, *, series: str = "", game: str = "") -> Path | None:
    root = repo_root()
    data = profile_data(root)
    files = data.get("files") or {}
    raw = str(files.get(key) or "").strip()
    if not raw:
        return None
    lay = data.get("layout") or {}
    fmt = {k: str(v).format(series=series, game=game) for k, v in lay.items()}
    fmt.update({"series": series, "game": game})
    try:
        raw = raw.format(**fmt)
    except KeyError:
        return None
    path = Path(raw)
    return path if path.is_absolute() else (code_root / path)


def load_unit_config(module_dir, skill_dir, root=None) -> dict:
    """家族 unit.yaml + 模块 unit_overrides.yaml 合并；玩法差异不写进家族 yaml。"""
    from pathlib import Path

    cfg = load_yaml(resolve_skill_yaml(Path(skill_dir), "unit.yaml", root)) or {}
    ov = Path(module_dir) / "blueprint" / "runtime" / "unit_overrides.yaml"
    if ov.is_file():
        data = load_yaml(ov) or {}
        additional = data.get("additional_units") or {}
        if not isinstance(additional, dict):
            raise ValueError("additional_units 必须为附依据的映射")
        units = list(cfg.get("units") or [])
        for unit, evidence in additional.items():
            if not isinstance(unit, str) or not re.fullmatch(r"UNIT-S-[A-Z0-9_]+", unit) or not isinstance(evidence, dict) or not str(evidence.get("reason") or "").strip() or not str(evidence.get("evidence") or "").strip() or not str(evidence.get("step") or "").strip():
                raise ValueError("additional_units 缺有效单元、焊环步骤或依据：%s" % unit)
            if unit not in units:
                units.append(unit)
        cfg["units"] = units
        cfg["additional_units"] = additional
        for key in ("default_units", "step_waivers"):
            merged = dict(cfg.get(key) or {})
            merged.update(data.get(key) or {})
            if merged:
                cfg[key] = merged
    return cfg


def step_identity(name: str) -> str:
    """步骤 token 与 dd_step 文件名收成同一身份：只去前后缀和下划线，不列步骤名。"""
    raw = str(name).strip().strip("`").lower()
    if raw.startswith("dd_step_"):
        raw = raw[len("dd_step_"):]
        if raw.endswith(".md"):
            raw = raw[:-3]
    return raw.replace("_", "")


def _camel_words(stepkey: str) -> list[str]:
    stem = stepkey[:-4] if stepkey.endswith("Step") else stepkey
    return [word.lower() for word in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", stem) if word]


_FRAMEWORK_GROUPS: dict[str, list[set[str]]] = {}


def framework_step_groups(root: Path | None = None) -> list[set[str]]:
    """当前家族 framework_steps 的同一只步骤。阶段名、文件名和 StepKey 归到一组。"""
    r = root or repo_root()
    profile = project_profile(r)
    cached = _FRAMEWORK_GROUPS.get(profile)
    if cached is not None:
        return cached
    groups: list[set[str]] = []
    skill = r / "skills/write-blueprint/write-blueprint-step-skill"
    path = resolve_skill_yaml(skill, "step.yaml", r)
    steps = {}
    if path.is_file():
        try:
            steps = (load_yaml(path) or {}).get("framework_steps") or {}
        except (OSError, ValueError, AttributeError):
            steps = {}
    if isinstance(steps, dict):
        for key, stepkey in steps.items():
            ids = {step_identity(key)}
            if isinstance(stepkey, str) and stepkey.strip():
                ids.add(step_identity(stepkey[:-4] if stepkey.endswith("Step") else stepkey))
                words = _camel_words(stepkey if stepkey.endswith("Step") else stepkey + "Step")
                if len(words) >= 3 and words[-1] == "take":
                    ids.add("".join(words[:-1]))
            ids.discard("")
            if ids:
                groups.append(ids)
    _FRAMEWORK_GROUPS[profile] = groups
    return groups


def step_forms(name: str, root: Path | None = None) -> set[str]:
    """这个名字在当前家族里对应的全部身份。没有家族表时只保留去下划线后的名字。"""
    ident = step_identity(name)
    if not ident:
        return set()
    forms = {ident}
    for group in framework_step_groups(root):
        if ident in group:
            forms |= group
    return forms


def module_step_waivers(module_dir) -> dict:
    """本局 unit_overrides.yaml 的 step_waivers。没有文件就是没有豁免。"""
    ov = Path(module_dir) / "blueprint" / "runtime" / "unit_overrides.yaml"
    if not ov.is_file():
        return {}
    data = load_yaml(ov) or {}
    waivers = data.get("step_waivers") or {}
    return waivers if isinstance(waivers, dict) else {}


def step_waived(name: str, module_dir) -> bool:
    """该步骤已在本局豁免。豁免后不要求再写 dd_step，也不再拿它做分析分片。"""
    forms = step_forms(name)
    if not forms:
        return False
    return any(step_forms(raw) & forms for raw in module_step_waivers(module_dir))


# --------------------------------------------------------------------------
# 嵌套 profile 解析（verify / 跨端路径共用）
# --------------------------------------------------------------------------

_REF = re.compile(r"\{([A-Za-z0-9_.]+)\}")
_VERIFY_PATH_KEYS = (
    "server_code_root",
    "server_series_root",
    "server_frame_root",
    "local_dev_root",
    "client_project_root",
    "client_script_root",
    "delivery_config",
)
_VERIFY_CAPABILITIES = ("localdev", "server_selftest", "cocos_preview")


def raw_profile_data(root: Path | None = None, profile: str = "") -> dict:
    """原始嵌套 profile（不展开 common/server/client）。"""
    r = root or repo_root()
    profile = profile or project_profile(r)
    if not profile:
        return {}
    from pack import profile_yaml_path

    path = profile_yaml_path(profile)
    if not path.is_file():
        return {}
    return load_yaml(path) or {}


# ---------------------------------------------------------------- contract

def contract_path(root: Path | None = None, profile: str = "") -> Path:
    r = root or repo_root()
    profile = profile or project_profile(r)
    from pack import profile_dir

    return profile_dir(profile) / "contract.yaml"


def raw_contract_data(root: Path | None = None, profile: str = "") -> dict:
    """原始 contract（未展开 {PlayKey}/{client_res_id}）。"""
    path = contract_path(root, profile)
    if not path.is_file():
        return {}
    data = load_yaml(path)
    return data if isinstance(data, dict) else {}


def contract_variables(
    root: Path | None = None,
    profile: str = "",
    *,
    series: str = "",
    game: str = "",
    client_res_id: str = "",
    play_key: str = "",
    game_key: str = "",
) -> dict:
    """contract 展开变量：profile + 当前 game identity。"""
    r = root or repo_root()
    profile = profile or project_profile(r)
    change = {}
    try:
        change = load_yaml(workspace_root() / "run" / "change.yaml") or {}
    except Exception:  # noqa: BLE001
        change = {}
    gi = change.get("game_info") or {}
    pi = change.get("project_info") or {}
    game_id = str(gi.get("game_id") or "")
    client_res_id = client_res_id or str(gi.get("client_res_id") or "")
    baseline_game_id = str(pi.get("baseline_game_id") or "")
    play_key = play_key or str(gi.get("play_key") or "")
    game_key = game_key or str(gi.get("game_key") or "")
    series = series or str(gi.get("logic_series") or "")
    game = game or str(gi.get("logic_game") or game_id)
    if play_key and play_key[0].islower():
        play_key = play_key[0].upper() + play_key[1:]
    return {
        "repo": str(r),
        "profile": profile,
        "series": series,
        "game": game,
        "game_id": game_id,
        "client_res_id": client_res_id or baseline_game_id or game_id,
        "baseline_game_id": baseline_game_id,
        "play_key": play_key,
        "game_key": game_key,
        "PlayKey": play_key,
        "SERIES": series.upper(),
        "GAME": game.upper(),
    }


def expand_contract(
    root: Path | None = None,
    profile: str = "",
    variables: dict | None = None,
) -> dict:
    """展开 contract；缺失返回 {}，不改变现有流程。"""
    raw = raw_contract_data(root, profile)
    if not raw:
        return {}
    merged = contract_variables(root, profile)
    merged.update({k: str(v) for k, v in (variables or {}).items()})
    return expand_doc(raw, merged)


def contract_section(section: str, root: Path | None = None, profile: str = "",
                     variables: dict | None = None) -> dict:
    doc = expand_contract(root, profile, variables)
    value = doc.get(section)
    return value if isinstance(value, dict) else {}


def _lookup(doc: dict, dotted: str) -> str:
    cur: Any = doc
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return ""
        cur = cur[part]
    return cur if isinstance(cur, str) else ""


def expand_doc(doc: Any, variables: dict | None = None, max_passes: int = 8) -> Any:
    """反复展开 {a.b} 与 {series} 等占位符；无法解析的保持原样（由调用方判定是否需要）。"""
    variables = {k: str(v) for k, v in (variables or {}).items()}

    def sub(text: str) -> str:
        def repl(match: re.Match) -> str:
            key = match.group(1)
            if key in variables:
                return variables[key]
            value = _lookup(doc, key)
            return value if value else match.group(0)

        return _REF.sub(repl, text)

    out = doc
    for _ in range(max_passes):
        before = json.dumps(out, ensure_ascii=False, sort_keys=True, default=str)

        def walk(node: Any) -> Any:
            if isinstance(node, dict):
                return {k: walk(v) for k, v in node.items()}
            if isinstance(node, list):
                return [walk(v) for v in node]
            if isinstance(node, str):
                cur = node
                for _ in range(max_passes):
                    nxt = sub(cur)
                    if nxt == cur:
                        break
                    cur = nxt
                return cur
            return node

        out = walk(out)
        after = json.dumps(out, ensure_ascii=False, sort_keys=True, default=str)
        if after == before:
            break
    return out


def verify_context(
    root: Path | None = None,
    *,
    profile: str = "",
    series: str = "",
    game: str = "",
    client_res_id: str = "",
) -> dict:
    """把 profile.verify 展开成绝对路径 + capabilities。

    返回 {"ok": bool, "error": str, "paths": {...}, "capabilities": {...}, "missing": [...]}。
    未声明 verify 分组直接报错，禁止回退到任何硬编码目录。
    """
    r = root or repo_root()
    profile = profile or project_profile(r)
    raw = raw_profile_data(r, profile)
    if not raw:
        return {"ok": False, "error": "缺 profile: %s" % (profile or "<empty>"), "paths": {}, "capabilities": {}, "missing": []}
    variables = {
        "repo": str(r),
        "profile": profile,
        "series": series,
        "game": game,
        "client_res_id": client_res_id or "",
    }
    doc = expand_doc(raw, variables)
    verify = doc.get("verify")
    if not isinstance(verify, dict) or not verify:
        return {
            "ok": False,
            "error": "profile %s 未声明 verify 分组（local_dev_root / client_project_root / capabilities 等）" % profile,
            "paths": {},
            "capabilities": {},
            "missing": [],
        }

    paths: dict[str, str] = {}
    missing: list[str] = []
    for key in _VERIFY_PATH_KEYS:
        value = str(verify.get(key) or "").strip()
        if not value:
            continue
        if "{" in value:
            missing.append("%s=%s" % (key, value))
            continue
        path = Path(value)
        if path.is_absolute():
            paths[key] = str(path.resolve())
        elif value.replace("\\", "/").startswith(("xc/", "skills/", "commands/")):
            paths[key] = str((r / path).resolve())
        else:
            paths[key] = str(resolve_workspace_path(value))

    # change.yaml.project_info 的单模块路径覆盖：同步替换 server/client 侧派生路径前缀
    override = _change_path_override(r)
    for key, new_value, root_keys in (
        ("server_code_root", override.get("code_root"),
         ("server_code_root", "server_series_root", "server_frame_root")),
        ("client_project_root", override.get("client_code_root"),
         ("client_project_root", "client_script_root")),
    ):
        old = paths.get(key)
        new = str((Path(new_value) if Path(new_value).is_absolute() else resolve_workspace_path(new_value)).resolve()) \
            if new_value else ""
        if old and new:
            for sub in root_keys:
                if sub in paths and paths[sub].startswith(old):
                    paths[sub] = new + paths[sub][len(old):]

    raw_caps = verify.get("capabilities") or {}
    capabilities = {key: bool(raw_caps.get(key, False)) for key in _VERIFY_CAPABILITIES}
    return {"ok": not missing, "error": "", "paths": paths, "capabilities": capabilities, "missing": missing}

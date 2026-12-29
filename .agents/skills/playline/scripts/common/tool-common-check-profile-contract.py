# -*- coding: utf-8 -*-
"""Preflight contract for a gameplay profile (profile + knowledge + family yaml)."""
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
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("[ERR] need PyYAML", file=sys.stderr)
    raise SystemExit(2)

from profile_yaml import (
    contract_path,
    expand_contract,
    normalize_profile,
    raw_contract_data,
    repo_root,
)

ALLOWED_TOP_KEYS = {"common", "server", "client", "verify"}


def expand(raw: str, code_root: Path, series: str, game: str, layout: dict) -> Path:
    values = {k: str(v).format(series=series, game=game) for k, v in layout.items()}
    values.update({"series": series, "game": game, "code_root": str(code_root)})
    text = raw.format(**values)
    path = Path(text)
    if path.is_absolute():
        return path
    if raw.startswith("{code_root}"):
        return path
    return code_root / path


def reference_root_errors(data: dict, code_root: Path, series: str, game: str) -> list[str]:
    raw = str(data.get("reference_root") or "").strip()
    if not raw:
        return []
    ref = expand(raw, code_root, series, game, data.get("layout") or {})
    return [] if ref.is_dir() else ["reference_root 不存在：%s" % ref]


def _dotted(doc: dict, path: str):
    cur = doc
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def contract_errors(root: Path, profile: str, raw_profile: dict) -> tuple[list[str], list[str]]:
    """符号契约校验：存在性、lane、source、占位符、符号漂移、bundle 引用。"""
    errors: list[str] = []
    warns: list[str] = []
    path = contract_path(root, profile)
    if not path.is_file():
        return ["缺 contract：%s" % path], warns
    raw = raw_contract_data(root, profile)
    if not isinstance(raw, dict) or not raw:
        return ["contract 解析失败：%s" % path], warns
    if int(raw.get("version") or 0) != 1:
        errors.append("contract.version 必须为 1：%s" % raw.get("version"))
    if str(raw.get("profile") or "") != profile:
        errors.append("contract.profile=%s 与当前 profile=%s 不一致"
                      % (raw.get("profile"), profile))
    lanes = raw.get("lanes") or {}
    profile_lanes = ((raw_profile.get("common") or {}).get("lanes") or {})
    for lane in ("server", "client"):
        if bool(lanes.get(lane, False)) != bool(profile_lanes.get(lane, False)):
            errors.append("contract.lanes.%s 与 profile.common.lanes.%s 不一致" % (lane, lane))
    if not lanes.get("client", False) and raw.get("client"):
        errors.append("client lane=false，但 contract 出现 client 段")

    sources = raw.get("sources") or {}
    source_text: dict[str, str] = {}
    from pack import knowledge_root as pack_knowledge_root

    pack = pack_knowledge_root(profile)
    for name, rel in sources.items():
        rel_text = str(rel).replace("\\", "/").lstrip("./")
        if rel_text.startswith("kb/"):
            rel_text = rel_text[3:]
        sp = Path(rel_text)
        if not sp.is_absolute():
            if rel_text.startswith("packs/"):
                sp = workspace_root() / rel_text
            else:
                sp = pack / rel_text
        if not sp.is_file():
            errors.append("contract.sources.%s 不存在：%s" % (name, sp))
        else:
            source_text[name] = _read(sp)

    doc = expand_contract(root, profile)
    checks = raw.get("checks") or {}
    for dotted in checks.get("require_strings") or []:
        value = _dotted(doc, str(dotted))
        if not isinstance(value, str) or not value.strip():
            errors.append("contract 必填字段为空：%s" % dotted)
        elif "{" in value or "}" in value:
            errors.append("contract 字段仍有未展开占位符：%s=%s" % (dotted, value))
    for dotted in checks.get("require_nonempty_lists") or []:
        value = _dotted(doc, str(dotted))
        if not isinstance(value, list) or not value:
            errors.append("contract 必填列表为空：%s" % dotted)

    # 关键符号与事实源交叉校验：找不到只 warn，避免知识卡文案差异阻断。
    client = doc.get("client") or {}
    framework = client.get("framework") or {}
    key_values = []
    for group in ("classes", "methods", "events"):
        for key, value in (framework.get(group) or {}).items():
            if isinstance(value, str):
                key_values.append(("client.framework.%s.%s" % (group, key), value))
    protocol = framework.get("protocol") or {}
    for key in ("file", "enum", "first", "last"):
        if isinstance(protocol.get(key), str):
            key_values.append(("client.framework.protocol.%s" % key, protocol[key]))
    for value in (framework.get("symbols") or {}).get("game_required") or []:
        key_values.append(("client.framework.symbols.game_required", str(value)))
    joined = "\n".join(source_text.values())
    for label, value in key_values:
        if value and value not in joined:
            warns.append("contract %s=%s 未在 sources 卡中找到" % (label, value))

    # bundle 可选引用校验。
    skills = root / "skills"
    if skills.is_dir():
        for bundle in sorted(skills.rglob("references/yaml/bundle.yaml")):
            try:
                data = yaml.safe_load(bundle.read_text(encoding="utf-8")) or {}
            except Exception as exc:  # noqa: BLE001
                warns.append("bundle 解析失败：%s: %s" % (bundle, exc))
                continue
            ref = (data.get("profile_contract") or {}) if isinstance(data, dict) else {}
            if not ref:
                continue
            section = str(ref.get("section") or "client")
            # 本 profile 未启用的 lane 不校验该 lane 的 bundle（如 zipai 仅服务端）
            if section in ("server", "client") and not profile_lanes.get(section, False):
                continue
            if section not in doc:
                errors.append("bundle.profile_contract.section=%s 不存在：%s" % (section, bundle))
            if str(ref.get("ref") or "") not in ("profile", "contract", ""):
                errors.append("bundle.profile_contract.ref 只支持 profile/contract：%s" % bundle)
    return errors, warns


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="")
    ap.add_argument("--series", default="")
    ap.add_argument("--game", default="")
    ap.add_argument("--out", default="run/governance/profile_contract_check.md")
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args(argv)

    root = repo_root()
    from pack import packs_root

    prof_dir = packs_root()
    profile = args.profile
    if not profile:
        try:
            info = yaml.safe_load((workspace_root() / "req" / "xc_spce_info.json").read_text(encoding="utf-8")) or {}
            profile = str(info.get("project_profile") or "")
        except Exception:  # noqa: BLE001
            profile = ""
    series = args.series
    game = args.game
    try:
        change = yaml.safe_load((workspace_root() / "run" / "change.yaml").read_text(encoding="utf-8")) or {}
        gi = change.get("game_info") or {}
        series = series or str(gi.get("logic_series") or "")
        game = game or str(gi.get("logic_game") or "")
    except Exception:  # noqa: BLE001
        pass
    errors: list[str] = []
    warns: list[str] = []
    raw: dict = {}
    if not profile:
        errors.append("无法确定 project_profile")
        data = {}
    else:
        path = prof_dir / profile / "profile.yaml"
        if not path.is_file():
            errors.append("缺 profile：%s" % path)
            data = {}
        else:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            if not isinstance(raw, dict):
                raw = {}
            data = normalize_profile(raw)
            for key in sorted(set(raw) - ALLOWED_TOP_KEYS):
                errors.append(
                    "profile 顶层只允许 common / server / client，禁止 %s" % key
                )
            c_errs, c_warns = contract_errors(root, profile, raw)
            errors.extend(c_errs)
            warns.extend(c_warns)

    code_root_raw = str(data.get("code_root") or "")
    code_root = Path(code_root_raw)
    if code_root_raw and not code_root.is_absolute():
        code_root = resolve_workspace_path(code_root_raw)
    if not code_root_raw:
        errors.append("profile 缺 code_root")
    elif not code_root.is_dir():
        errors.append("code_root 不存在：%s" % code_root)

    errors.extend(reference_root_errors(data, code_root, series, game))

    layout = data.get("layout") or {}
    for key in ("frame_dir", "series_dir", "common_dir"):
        raw = str(layout.get(key) or "")
        if not raw:
            errors.append("layout 缺 %s" % key)
            continue
        p = expand(raw, code_root, series, game, layout)
        if not p.is_dir():
            if key == "frame_dir":
                errors.append("layout.%s 不存在：%s" % (key, p))
            else:
                warns.append("layout.%s 尚未生成：%s" % (key, p))

    files = data.get("files") or {}
    for key in ("frame_define", "common_define", "common_config", "common_data",
                "common_context", "common_algorithm", "frame_proto", "common_proto"):
        raw = str(files.get(key) or "")
        if not raw:
            errors.append("files 缺 %s" % key)
            continue
        p = expand(raw, code_root, series, game, layout)
        if not p.is_file():
            if key in ("frame_define", "frame_proto"):
                errors.append("files.%s 不存在：%s" % (key, p))
            else:
                warns.append("files.%s 尚未生成：%s" % (key, p))

    ai = data.get("ai") or {}
    for key in ("model_dir", "common_ai_dir", "game_ai_dir"):
        raw = str(ai.get(key) or "")
        if not raw:
            warns.append("ai 缺 %s（若本玩法不用 AI 可忽略）" % key)
            continue
        p = expand(raw, code_root, series, game, layout)
        if not p.is_dir():
            warns.append("ai.%s 尚未生成：%s" % (key, p))

    from pack import knowledge_root as pack_knowledge_root

    kb = pack_knowledge_root(profile) / "frameworks" / "server"
    if not kb.is_dir():
        errors.append("知识库目录不存在：%s" % kb)
    else:
        for name in ("spec-format.md", "spec-index.md"):
            if not (kb / name).is_file():
                warns.append("知识库缺 %s（新玩法需补）" % name)

    client_kb = pack_knowledge_root(profile) / "frameworks" / "client"
    if client_kb.is_dir():
        contract_doc = expand_contract(root, profile)
        contract_tid = str(
            ((contract_doc.get("client") or {}).get("knowledge") or {}).get("default_template_id")
            or ""
        ).strip()
        template_id = ""
        try:
            change_data = yaml.safe_load(
                (workspace_root() / "run" / "change.yaml").read_text(encoding="utf-8")
            ) or {}
            if not isinstance(change_data, dict):
                change_data = {}
            project = change_data.get("project_info") or {}
            template_id = str(project.get("baseline_game_id") or project.get("template_id") or "").strip()
        except Exception:  # noqa: BLE001
            pass
        if not template_id:
            try:
                frameworks = yaml.safe_load(
                    (client_kb / "frameworks.yaml").read_text(encoding="utf-8")
                ) or {}
                if not isinstance(frameworks, dict):
                    frameworks = {}
                template_id = str(frameworks.get("default_template_id") or "").strip()
            except Exception:  # noqa: BLE001
                template_id = ""
        template_id = template_id or contract_tid or "10001"
        template_dir = client_kb / template_id
        if not template_dir.is_dir():
            errors.append("客户端知识库模板目录不存在：%s" % template_dir)
        elif not (template_dir / "kb.yaml").is_file():
            errors.append("客户端知识库模板缺 kb.yaml：%s" % template_dir)
        else:
            try:
                kb_cfg = yaml.safe_load(
                    (template_dir / "kb.yaml").read_text(encoding="utf-8")
                ) or {}
            except (OSError, yaml.YAMLError) as exc:
                errors.append("kb.yaml 解析失败：%s: %s" % (template_dir / "kb.yaml", exc))
            else:
                if str(kb_cfg.get("template_id") or "").strip() != template_id:
                    errors.append("kb.yaml.template_id 与目录名不一致：%s" % template_dir)

    skills = root / "skills"
    family = profile if profile and Path(profile).name == profile else ""
    if not family:
        errors.append("project_profile 不能解析家族目录：%s" % profile)
    else:
        stage_root = workspace_root() / "packs" / family / "stage-yaml"
        if not stage_root.is_dir():
            errors.append("内容包缺少阶段配置: packs/%s/stage-yaml/" % family)

    for item in ((data.get("plugins") or {}).get("checks") or []):
        if not isinstance(item, dict):
            errors.append("plugins.checks 项必须是对象")
            continue
        for key in ("id", "stage", "hook", "entry"):
            if not item.get(key):
                errors.append("plugins.checks 项缺 %s" % key)
        entry = Path(str(item.get("entry") or ""))
        if item.get("entry") and not (entry if entry.is_absolute() else root / entry).is_file():
            errors.append("plugins.checks 插件不存在：%s" % item.get("entry"))

    out = Path(args.out)
    report = out if out.is_absolute() else workspace_root() / out
    report.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Profile 契约预检", "", "| 指标 | 数量 |", "| --- | --- |",
             "| profile | %s |" % (profile or "(none)"),
             "| errors | %d |" % len(errors), "| warnings | %d |" % len(warns), ""]
    lines.extend("- ERR " + e for e in errors)
    lines.extend("- WARN " + w for w in warns)
    if not errors and not warns:
        lines.append("通过")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(("FAIL" if errors else "OK") + " errors=%d warnings=%d report=%s" % (len(errors), len(warns), report))
    return 1 if (errors and args.gate) else 0


if __name__ == "__main__":
    raise SystemExit(main())

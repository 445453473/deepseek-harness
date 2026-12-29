#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-client-skill-config
# @layer: tool
# @stage: dd,code
# @profile: -
# @purpose: 客户端 skill 配置（bundle.yaml）的唯一解析入口：resolve / check / list-skills
# @owners: tools

"""客户端 skill 配置解析与一致性校验。

SKILL.md 只写「做什么」，输入/产物/模板/知识范围全部以 `references/yaml/bundle.yaml` 为准，
由本工具解析后交给 agent。这样 YAML 才是唯一机器可读源，而不是和正文各写一遍。

用法：
  py -3 tool-client-skill-config.py resolve --skill <skill_dir> --module-dir <module> [--json]
  py -3 tool-client-skill-config.py check [--all] [--strict]
  py -3 tool-client-skill-config.py list-skills --stage design|code [--json]

退出码：0 通过；1 有问题；2 配置/参数错误。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts/client"))
sys.path.insert(0, str(REPO_ROOT / "scripts/common"))
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402

SKILL_TREES = (
    REPO_ROOT / "skills/write-blueprint",
    REPO_ROOT / "skills/land-source",
)
FLOWS = {
    "design": REPO_ROOT / "skills/write-blueprint/blueprint-skill/references/yaml/flow-client.yaml",
    "code": REPO_ROOT / "skills/land-source/code-skill/references/yaml/flow-client.yaml",
}
# 目前仍以数组/字典硬编码 skill 顺序的两处；由 check 负责对齐
PARITY_FILES = {
    "runner": REPO_ROOT / "scripts/client/tool-dd-run-client-skill.py",
}
BUNDLE_REL = Path("references/yaml/bundle.yaml")
_OWN_BUNDLE_MARKERS = (
    "references/yaml/bundle.yaml",
    "以 `bundle.yaml` 为准",
    "以 bundle.yaml 为准",
    "Read bundle.yaml",
    "读取 `bundle.yaml`",
    "读 `bundle.yaml`",
    "读 bundle.yaml",
)


def claims_own_bundle(text: str) -> bool:
    """正文要求本 skill 自己有 bundle 时才算引用。编排卡提到各子 skill 的 bundle 不算。"""
    return any(marker in text for marker in _OWN_BUNDLE_MARKERS)


def read_yaml(path: Path) -> dict:
    if yaml is None or not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig", errors="replace"))
    except Exception:  # noqa: BLE001
        return {}
    return data if isinstance(data, dict) else {}


def env_tokens(module_dir: Path | None = None) -> dict[str, str]:
    """模块级 change.yaml 优先（回放/归档模块），否则用全局工作区。"""
    candidates = []
    if module_dir is not None:
        candidates.append(module_dir / "change.yaml")
    common = REPO_ROOT / "scripts/common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import workspace_root
    candidates.append(workspace_root() / "run/change.yaml")
    change = {}
    for path in candidates:
        data = read_yaml(path)
        if data:
            change = data
            break
    gi = change.get("game_info") or {}
    pi = change.get("project_info") or {}
    return {
        "{PlayKey}": str(gi.get("play_key") or ""),
        "<client_res_id>": str(gi.get("client_res_id") or gi.get("game_id") or ""),
        "<client_code_root>": str(pi.get("client_code_root") or ""),
        "{knowledge_root_path}": str(pi.get("knowledge_root_path") or ""),
        "{project_profile}": str(change.get("project_profile") or ""),
        "{baseline_game_id}": str(pi.get("baseline_game_id") or ""),
    }


def knowledge_family(tokens: dict[str, str]) -> Path:
    raw = str(tokens.get("{knowledge_root_path}") or "").strip()
    profile = str(tokens.get("{project_profile}") or "").strip()
    if not raw or not profile:
        from pack import active_profile, knowledge_root

        profile = profile or active_profile()
        if not profile:
            raise FileNotFoundError("缺少 project_profile")
        raw = raw or str(knowledge_root(profile))
    root = Path(raw)
    if not root.is_absolute():
        from bootstrap import resolve_workspace_path
        root = resolve_workspace_path(raw)
    del profile
    return root / "frameworks" / "client"


def _kb_chain(family: Path, baseline: str) -> list[Path]:
    """按 kb.yaml 的 extends 回溯，返回 root-first 的层目录。"""
    chain: list[Path] = []
    seen: set[str] = set()
    current = baseline
    while current and current not in seen:
        seen.add(current)
        layer = family / current
        kb = read_yaml(layer / "kb.yaml")
        if not kb:
            break
        chain.append(layer)
        current = str(kb.get("extends") or "").strip()
    return list(reversed(chain))


def resolve_knowledge_refs(refs, tokens: dict[str, str]) -> tuple[list[dict], list[str], list[str]]:
    """逻辑卡路径 → 实际生效卡（子层 override 优先）。

    返回 (files, problems, warnings)。family 不存在时只告警：
    该 profile 没有知识库时，skill 仍应能跑。
    """
    files: list[dict] = []
    problems: list[str] = []
    warnings: list[str] = []
    values = [str(r).strip() for r in (refs or []) if str(r).strip()]
    if not values:
        return files, problems, warnings
    family = knowledge_family(tokens)
    chain = _kb_chain(family, tokens.get("{baseline_game_id}") or "")
    if not chain:
        warnings.append("知识库层链不可用（%s），知识卡跳过" % family)
        return files, problems, warnings
    for ref in values:
        ref = ref.lstrip("./")
        hit = next((layer / ref for layer in reversed(chain) if (layer / ref).is_file()), None)
        if hit is None:
            problems.append("知识卡不存在：%s（family=%s）" % (ref, family))
            files.append({"ref": ref, "path": "", "exists": False, "bytes": 0, "layer": ""})
            continue
        try:
            path = hit.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            path = str(hit)
        files.append({"ref": ref, "path": path, "exists": True,
                      "bytes": _path_bytes(hit), "layer": hit.relative_to(family).parts[0]})
    return files, problems, warnings


_WORKSPACE_PREFIXES = ("run", "req", "packs", "xcodeDev", "logs")


def _is_knowledge_card(pattern: str) -> bool:
    """不以 . 开头、不含占位和通配的相对路径，按知识库层链解析。

    工作区数据路径（run/req/packs/xcodeDev/logs）不是知识卡。
    """
    text = pattern.strip().replace("\\", "/")
    if not text or "<" in text or any(ch in text for ch in "*?["):
        return False
    if text.startswith(".") or text.startswith("/") or (len(text) > 2 and text[1] == ":"):
        return False
    first = text.split("/", 1)[0]
    if first in _WORKSPACE_PREFIXES:
        return False
    return True


def _data_root(pattern: str) -> Path:
    """工作区产物相对会话工作区；技能包内路径仍相对技能包。"""
    text = str(pattern or "").strip().replace("\\", "/").lstrip("./")
    first = text.split("/", 1)[0] if text else ""
    if first in _WORKSPACE_PREFIXES:
        try:
            return workspace_root()
        except FileNotFoundError:
            return REPO_ROOT
    return REPO_ROOT


def expand(text: str, module: str, tokens: dict[str, str]) -> str:
    out = str(text).replace("<module>", module)
    for key, value in tokens.items():
        if value:
            out = out.replace(key, value)
    return out


def module_outputs(module_entry: dict) -> list[str]:
    raw = module_entry.get("outputs")
    if raw is None:
        raw = module_entry.get("output")
    if not raw:
        return []
    values = raw if isinstance(raw, list) else [raw]
    return [str(v) for v in values if str(v).strip() and str(v).strip() != "dynamic"]


def module_dynamic(module_entry: dict) -> bool:
    """`output: dynamic` = 落点按设计动态决定，没有固定产物文件（不算缺声明）。"""
    raw = module_entry.get("output")
    return isinstance(raw, str) and raw.strip() == "dynamic"


def _path_bytes(path: Path) -> int:
    try:
        if path.is_file():
            return path.stat().st_size
        if path.is_dir():
            return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    except OSError:
        pass
    return 0


def _human(size: int) -> str:
    if size >= 1048576:
        return "%.1fMB" % (size / 1048576)
    if size >= 1024:
        return "%.1fKB" % (size / 1024)
    return "%dB" % size


def _rel(path: Path) -> str:
    """工作区内或技能包内给相对路径；其余给绝对路径。"""
    try:
        return str(path.relative_to(workspace_root()))
    except (ValueError, FileNotFoundError):
        pass
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def glob_match(pattern: str, base: Path) -> list[Path]:
    if not any(ch in pattern for ch in "*?["):
        return []
    return sorted(p for p in base.glob(pattern) if p.is_file())


def skill_dirs() -> list[Path]:
    rows: list[Path] = []
    for tree in SKILL_TREES:
        if not tree.is_dir():
            continue
        for skill_md in sorted(tree.rglob("SKILL.md")):
            rows.append(skill_md.parent)
    return rows


def skill_name(skill_dir: Path) -> str:
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    m = re.search(r"(?m)^name:\s*(\S+)", text)
    return m.group(1) if m else skill_dir.name


def resolve_skill(skill_dir: Path, module_dir: Path, check_inputs: bool = True) -> dict:
    bundle_path = skill_dir / BUNDLE_REL
    module = module_dir.name
    tokens = env_tokens(module_dir)
    problems: list[str] = []
    warnings: list[str] = []

    if not bundle_path.is_file():
        return {"skill": skill_name(skill_dir), "bundle": str(bundle_path),
                "problems": ["缺 %s" % BUNDLE_REL.as_posix()], "warnings": []}

    data = read_yaml(bundle_path)
    if not data:
        return {"skill": skill_name(skill_dir), "bundle": str(bundle_path),
                "problems": ["bundle.yaml 无法解析"], "warnings": []}

    modules = [m for m in (data.get("modules") or []) if isinstance(m, dict)]
    if not modules:
        problems.append("bundle.yaml 缺 modules[]")

    for banned in ("knowledge_refs", "knowledge_mode", "knowledge_files"):
        if banned in data or any(isinstance(m, dict) and banned in m for m in modules):
            problems.append("禁止 %s，必读写入 input_files，检索写入 lookup_paths" % banned)

    def take_paths(raws, label: str) -> list[dict]:
        rows = []
        for raw in raws or []:
            pattern = expand(str(raw), module, tokens)
            if _is_knowledge_card(pattern):
                found, kproblems, kwarnings = resolve_knowledge_refs([pattern], tokens)
                problems.extend(kproblems)
                warnings.extend(kwarnings)
                if found and found[0].get("path"):
                    hit = found[0]
                    rows.append({"path": hit["path"], "glob": False, "exists": True,
                                 "bytes": hit.get("bytes") or 0, "ref": hit.get("ref") or pattern,
                                 "layer": hit.get("layer") or ""})
                continue
            root = _data_root(pattern)
            hits = glob_match(pattern, root)
            if hits:
                rows.extend({"path": _rel(p), "glob": True,
                             "pattern": pattern, "bytes": _path_bytes(p)} for p in hits)
                continue
            path = root / pattern
            rows.append({"path": pattern, "glob": False, "exists": path.exists(),
                         "bytes": _path_bytes(path)})
            if (check_inputs and label == "input_files" and not path.exists()
                    and not any(ch in pattern for ch in "*?[")):
                warnings.append("input 不存在（可能本模块不涉及）：%s" % pattern)
        return rows

    resolved_modules = []
    for module_entry in modules:
        inputs = take_paths(module_entry.get("input_files"), "input_files")
        lookups = take_paths(module_entry.get("lookup_paths"), "lookup_paths")
        resolved_modules.append({
            "type": module_entry.get("type"),
            "input_bytes": sum(int(i.get("bytes") or 0) for i in inputs),
            "stage_module": module_entry.get("stage_module"),
            "outputs": [expand(o, module, tokens) for o in module_outputs(module_entry)],
            "depends_on": module_entry.get("depends_on") or [],
            "input_files": inputs,
            "lookup_paths": lookups,
        })

    templates: dict[str, list[str]] = {}
    for name in ("publish", "publish_msg", "rules", "agent"):
        value = data.get(name)
        if value is None:
            value = next((m.get(name) for m in modules if m.get(name)), None)
        if not value:
            continue
        raw_values = value if isinstance(value, list) else [value]
        paths = []
        for raw in raw_values:
            path = skill_dir / str(raw)
            paths.append(_rel(path))
            if not path.is_file():
                problems.append("%s 指向的文件不存在：%s" % (name, paths[-1]))
        templates[name] = paths

    agent_text = ""
    for path in templates.get("agent") or []:
        agent_text += (REPO_ROOT / path).read_text(encoding="utf-8", errors="replace")
    agent_label = ", ".join(templates.get("agent") or []) or "未声明 agent:"
    for item in resolved_modules:
        if any(i.get("ref") for i in item.get("input_files") or []) and "{input_files}" not in agent_text:
            problems.append("input_files 含知识卡，但 agent 模板缺 {input_files} 占位：%s" % agent_label)
        if item.get("lookup_paths") and "{lookup_paths}" not in agent_text:
            problems.append("lookup_paths 已声明，但 agent 模板缺 {lookup_paths} 占位：%s" % agent_label)

    input_bytes = sum(int(m.get("input_bytes") or 0) for m in resolved_modules)
    return {
        "skill": skill_name(skill_dir),
        "input_bytes": input_bytes,
        "bundle": _rel(bundle_path),
        "module": module,
        "tokens": tokens,
        "modules": resolved_modules,
        "templates": templates,
        "problems": problems,
        "warnings": warnings,
    }


def flow_skills(flow_path: Path) -> list[dict]:
    data = read_yaml(flow_path)
    rows = []
    for phase in data.get("phases") or []:
        if not isinstance(phase, dict):
            continue
        if phase.get("skill"):
            rows.append({
                "skill": str(phase["skill"]),
                "runner": str(phase.get("runner") or "main"),
                "mode": str(phase.get("mode") or "sequential"),
                "outputs": [str(x) for x in (phase.get("outputs") or [])],
            })
        for skill in phase.get("skills") or []:
            rows.append({"skill": str(skill), "runner": str(phase.get("runner") or "main"),
                         "mode": str(phase.get("mode") or "sequential"), "outputs": []})
    return rows


def list_skills(stage: str) -> dict:
    flow_path = FLOWS[stage]
    if not flow_path.is_file():
        return {"flow": str(flow_path), "skills": [], "problems": ["缺 flow yaml"]}
    rows = flow_skills(flow_path)
    # flow 里的 skill 名带序号（= 目录名）；frontmatter 的 name 不一定带序号，两种都收
    by_name: dict[str, Path] = {}
    for skill_dir in skill_dirs():
        by_name[skill_dir.name] = skill_dir
        by_name.setdefault(skill_name(skill_dir), skill_dir)
    problems, skills = [], []
    for row in rows:
        name = row["skill"]
        skill_dir = by_name.get(name)
        entry = {"skill": name, "runner": row["runner"], "mode": row["mode"]}
        if skill_dir is None:
            entry["bundle"] = ""
            entry["outputs"] = row["outputs"]
            entry["warning"] = "找不到 skill 目录（不影响顺序，但无法从 bundle 推导产物）"
        else:
            entry["path"] = str(skill_dir.relative_to(REPO_ROOT))
            bundle = skill_dir / BUNDLE_REL
            derived: list[str] = []
            if bundle.is_file():
                entry["bundle"] = str(bundle.relative_to(REPO_ROOT))
                for m in read_yaml(bundle).get("modules") or []:
                    if isinstance(m, dict):
                        derived.extend(module_outputs(m))
            else:
                entry["bundle"] = ""
            entry["outputs"] = row["outputs"] or derived
            if not entry["outputs"] and not (bundle.is_file() and any(
                    module_dynamic(m) for m in read_yaml(bundle).get("modules") or []
                    if isinstance(m, dict))):
                problems.append("%s 没有声明 outputs，也无法从 bundle 推导" % name)
        skills.append(entry)
    return {"flow": str(flow_path.relative_to(REPO_ROOT)), "skills": skills, "problems": problems}


def check_all() -> tuple[list[str], list[str]]:
    problems: list[str] = []
    warnings: list[str] = []

    bundles: set[Path] = set()
    for skill_dir in skill_dirs():
        bundle = skill_dir / BUNDLE_REL
        skill_md = skill_dir / "SKILL.md"
        text = skill_md.read_text(encoding="utf-8", errors="replace")
        if not bundle.is_file():
            continue
        bundles.add(bundle)
        if "bundle.yaml" not in text:
            problems.append("%s 有 bundle.yaml，但 SKILL.md 没引用它（孤儿配置）"
                            % skill_dir.relative_to(REPO_ROOT))
        result = resolve_skill(skill_dir, workspace_root() / "run" / "<module>",
                               check_inputs=False)
        problems.extend("%s: %s" % (skill_name(skill_dir), p) for p in result["problems"])
        warnings.extend("%s: %s" % (skill_name(skill_dir), w) for w in result["warnings"])

    # 反向：SKILL.md 引用 bundle 但文件不存在
    for skill_dir in skill_dirs():
        text = (skill_dir / "SKILL.md").read_text(encoding="utf-8", errors="replace")
        if claims_own_bundle(text) and not (skill_dir / BUNDLE_REL).is_file():
            problems.append("%s 引用了不存在的 bundle.yaml" % skill_dir.relative_to(REPO_ROOT))

    # flow 顺序 vs 硬编码数组
    for stage in ("design", "code"):
        listed = [s["skill"] for s in list_skills(stage).get("skills") or []]
        if not listed:
            continue
        if stage == "design":
            js = PARITY_FILES["workflow"]
            if js.is_file():
                m = re.search(r"const clientSkills\s*=\s*\[(.*?)\]", js.read_text(encoding="utf-8"), re.S)
                if m:
                    hard = re.findall(r"['\"]([^'\"]+)['\"]", m.group(1))
                    if hard != listed:
                        problems.append("02-blueprint-parallel-lanes.js clientSkills 与 flow-client.yaml 不一致："
                                        "%s vs %s" % (hard, listed))
            py = PARITY_FILES["runner"]
            if py.is_file():
                hard = re.findall(r'"name":\s*"([^"]+)"', py.read_text(encoding="utf-8"))
                if hard and hard != listed[:-1]:
                    problems.append("tool-dd-run-client-skill.py 的 skill 清单与 flow-client.yaml 不一致："
                                    "%s vs %s" % (hard, listed))
    return problems, warnings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="客户端 skill 配置解析/校验")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("resolve")
    p.add_argument("--skill", required=True, help="skill 目录")
    p.add_argument("--module-dir", required=True)
    p.add_argument("--json", action="store_true")
    p.add_argument("--max-bytes", type=int, default=300 * 1024,
                   help="input_files 体积告警阈值（默认 300KB）")
    p.add_argument("--max-knowledge-bytes", type=int, default=64 * 1024,
                   help="input_files 里知识卡体积告警阈值（默认 64KB）")

    p = sub.add_parser("check")
    p.add_argument("--all", action="store_true")
    p.add_argument("--strict", action="store_true")
    p.add_argument("--out", default="", help="JSON 报告路径（供 phase gate 记录）")

    p = sub.add_parser("list-skills")
    p.add_argument("--stage", choices=("design", "code"), default="design")
    p.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    if args.cmd == "resolve":
        skill_dir = Path(args.skill)
        if not skill_dir.is_absolute():
            skill_dir = REPO_ROOT / skill_dir
        module_dir = Path(args.module_dir)
        if not module_dir.is_absolute():
            module_dir = resolve_workspace_path(str(module_dir))
        result = resolve_skill(skill_dir, module_dir)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print("skill: %s" % result.get("skill"))
            print("bundle: %s" % result.get("bundle"))
            for m in result.get("modules") or []:
                print("  [%s] stage_module=%s outputs=%s"
                      % (m.get("type"), m.get("stage_module"), ", ".join(m.get("outputs") or []) or "-"))
                inputs = m.get("input_files") or []
                globbed = [i for i in inputs if i.get("glob")]
                plain = [i for i in inputs if not i.get("glob")]
                # 每个 glob 一行给条数，避免把 16 份 stage 全列出来诱导全量读
                groups: dict[str, int] = {}
                for item in globbed:
                    groups[item.get("pattern") or item.get("path")] = groups.get(
                        item.get("pattern") or item.get("path"), 0) + 1
                for pattern, count in groups.items():
                    size = sum(int(i.get("bytes") or 0) for i in inputs
                               if (i.get("pattern") or i.get("path")) == pattern)
                    print("    - %s（%d 个，共 %s，按需 Read）" % (pattern, count, _human(size)))
                for item in plain:
                    mark = "" if item.get("exists") else "  (缺失)"
                    print("    - %s（%s）%s" % (item.get("path"), _human(int(item.get("bytes") or 0)), mark))
                print("    输入合计 %s" % _human(int(m.get("input_bytes") or 0)))
                lookups = m.get("lookup_paths") or []
                if lookups:
                    print("    检索（禁止整份读）：")
                    for item in lookups:
                        mark = "" if item.get("exists", True) else "  (缺失)"
                        print("    - %s（%s）%s" % (item.get("path"), _human(int(item.get("bytes") or 0)), mark))
            for name, path in (result.get("templates") or {}).items():
                print("  %s: %s" % (name, path))
            input_bytes = int(result.get("input_bytes") or 0)
            if input_bytes > int(args.max_bytes):
                print("  WARN 输入合计 %s 超过阈值 %s：确认没把全量语料当输入"
                      % (_human(input_bytes), _human(int(args.max_bytes))))
            required_knowledge = sum(
                int(item.get("bytes") or 0)
                for m in (result.get("modules") or [])
                for item in (m.get("input_files") or [])
                if item.get("ref"))
            if required_knowledge > int(args.max_knowledge_bytes):
                print("  WARN 必读规则卡合计 %s 超过阈值 %s：只保留本步必需的卡"
                      % (_human(required_knowledge), _human(int(args.max_knowledge_bytes))))
            for problem in result.get("problems") or []:
                print("  PROBLEM %s" % problem)
            for warning in result.get("warnings") or []:
                print("  WARN %s" % warning)
        return 0 if not result.get("problems") else 1

    if args.cmd == "list-skills":
        result = list_skills(args.stage)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print("flow: %s" % result["flow"])
            for row in result["skills"]:
                print("  %-44s runner=%-6s outputs=%s"
                      % (row["skill"], row["runner"], ", ".join(row["outputs"]) or "-"))
            for problem in result["problems"]:
                print("  PROBLEM %s" % problem)
        return 0 if not result["problems"] else 1

    problems, warnings = check_all()
    if args.out:
        out = Path(args.out)
        if not out.is_absolute():
            out = resolve_workspace_path(str(out))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({
            "version": 1,
            "ok": not problems,
            "problems": problems,
            "warnings": warnings,
            "bundles": [str(p.relative_to(REPO_ROOT)) for p in
                        sorted(skill_dir / BUNDLE_REL for skill_dir in skill_dirs()
                               if (skill_dir / BUNDLE_REL).is_file())],
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("bundle 校验：%d 个问题，%d 条提示" % (len(problems), len(warnings)))
    for problem in problems:
        print("  PROBLEM %s" % problem)
    for warning in warnings:
        print("  WARN %s" % warning)
    return 1 if problems or (args.strict and warnings) else 0


if __name__ == "__main__":
    raise SystemExit(main())

# -*- coding: utf-8 -*-
"""Check that mahjong/zipai skill yaml are complete independent forks."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

FAMILIES = {"game-mahjong": "game-mahjong", "game-zipai": "game-zipai"}


def input_path_issues(data: dict) -> list[str]:
    """识别 YAML 缩进错误造成的多条路径合并，不判断业务归属。"""
    issues = []
    groups = [("input_files", data.get("input_files")), ("lookup_paths", data.get("lookup_paths"))]
    groups.extend((str(m.get("type") or "?") + ":" + key, m.get(key))
                  for m in data.get("modules") or [] if isinstance(m, dict)
                  for key in ("input_files", "lookup_paths"))
    for owner, paths in groups:
        if paths is None:
            continue
        if not isinstance(paths, list):
            issues.append("%s 的输入不是列表" % owner)
            continue
        for raw in paths:
            if not isinstance(raw, str) or not raw.strip() or " - " in raw or "\n" in raw:
                issues.append("%s 的输入路径无效或合并：%r" % (owner, raw))
    return issues


def knowledge_path_issues(root: Path, data: dict, family: str) -> list[str]:
    groups = [data.get(key) for key in ("input_files", "knowledge_files", "route_input_files", "lookup_paths")]
    groups.extend(m.get(key) for m in data.get("modules") or [] if isinstance(m, dict)
                  for key in ("input_files", "knowledge_files", "lookup_paths"))
    issues = []
    for paths in groups:
        if not isinstance(paths, list):
            continue
        for raw in paths:
            if not isinstance(raw, str) or not raw.startswith("knowledge/"):
                continue
            expanded = raw.replace("<profile>", family)
            if "<" in expanded or any(ch in expanded for ch in "*?["):
                continue
            target = root / expanded
            try:
                common = Path(__file__).resolve()
                for parent in common.parents:
                    boot = parent / "scripts" / "common"
                    if boot.is_dir():
                        if str(boot) not in sys.path:
                            sys.path.insert(0, str(boot))
                        break
                from pack import flatten_pack_rel, knowledge_root

                target = knowledge_root(family) / flatten_pack_rel(expanded, family)
            except Exception:
                target = root / expanded
            if not target.is_file():
                issues.append("引用不存在：%s" % expanded)
    return issues


def required_upstream_issues(data: dict, outputs: set[str]) -> list[str]:
    """校验配置显式声明的上游输入及其产物名，不推断业务依赖。"""
    issues = []
    shared = data.get("required_upstream", [])
    if not isinstance(shared, list):
        return ["required_upstream 不是列表"]
    for module in data.get("modules") or []:
        if not isinstance(module, dict):
            continue
        name = str(module.get("type") or "?")
        local = module.get("required_upstream", [])
        if not isinstance(local, list):
            issues.append("%s 的 required_upstream 不是列表" % name)
            continue
        inputs = module.get("input_files") or []
        for raw in shared + local:
            if not isinstance(raw, str) or not raw.startswith("run/<module>/contract/"):
                issues.append("%s 的上游路径无效：%s" % (name, raw))
            elif raw not in inputs:
                issues.append("%s 缺必需上游输入：%s" % (name, raw))
            elif raw.split("/contract/", 1)[1] not in outputs:
                issues.append("%s 上游产物未声明：%s" % (name, raw))
    return issues


def arch_outputs(skills: Path, family: str) -> set[str]:
    del skills
    outputs = set()
    common = Path(__file__).resolve()
    for parent in common.parents:
        boot = parent / "scripts" / "common"
        if boot.is_dir():
            if str(boot) not in sys.path:
                sys.path.insert(0, str(boot))
            break
    from bootstrap import workspace_root

    stage_root = workspace_root() / "packs" / family / "stage-yaml"
    if not stage_root.is_dir():
        return outputs
    for path in stage_root.rglob("*.yaml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
        for row in data.get("modules") or []:
            if isinstance(row, dict):
                raw = row.get("output")
                if isinstance(raw, str):
                    outputs.add(raw)
    return outputs


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "SKILL.md").is_file() and (parent / "scripts").is_dir() and (parent / "skills").is_dir():
            return parent
    return Path.cwd()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="")
    ap.add_argument("--out", default="run/governance/family_yaml_check.md")
    args = ap.parse_args()
    root = Path(args.root).resolve() if args.root else repo_root()
    skills = root / "skills"
    issues: list[str] = []
    checked = 0
    common = Path(__file__).resolve()
    for parent in common.parents:
        boot = parent / "scripts" / "common"
        if boot.is_dir():
            if str(boot) not in sys.path:
                sys.path.insert(0, str(boot))
            break
    from bootstrap import workspace_root
    from pack import discover_types

    families = discover_types() or list(FAMILIES)
    outputs_by_family = {family: arch_outputs(skills, family) for family in families}

    for family in families:
        stage_root = workspace_root() / "packs" / family / "stage-yaml"
        if not stage_root.is_dir():
            issues.append("缺内容包阶段配置: packs/%s/stage-yaml/" % family)
            continue
        for skill_dir in sorted(p for p in stage_root.iterdir() if p.is_dir()):
            for path in sorted(skill_dir.glob("*.yaml")):
                rel = path.as_posix()
                checked += 1
                try:
                    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                except Exception as exc:  # noqa: BLE001
                    issues.append(f"YAML 解析失败：{rel}: {exc}")
                    continue
                if not isinstance(data, dict):
                    issues.append(f"顶层不是 mapping：{rel}")
                    continue
                issues.extend("%s：%s" % (rel, problem) for problem in input_path_issues(data))
                issues.extend("%s：%s" % (rel, problem) for problem in knowledge_path_issues(root, data, family))
                issues.extend("%s：%s" % (rel, problem) for problem in required_upstream_issues(data, outputs_by_family[family]))
                modules = data.get("modules")
                if modules is not None:
                    if not isinstance(modules, list) or not modules:
                        issues.append(f"modules 为空：{rel}")
                        continue
                    seen = set()
                    default_publish = data.get("publish")
                    default_rules = data.get("rules")
                    for idx, m in enumerate(modules, 1):
                        if not isinstance(m, dict):
                            issues.append(f"module #{idx} 不是 mapping：{rel}")
                            continue
                        typ = str(m.get("type") or "").strip()
                        if not typ:
                            issues.append(f"module #{idx} 缺 type：{rel}")
                        elif typ in seen:
                            issues.append(f"module type 重复：{typ} @ {rel}")
                        seen.add(typ)
                        for key in ("input_files",):
                            if key not in m:
                                issues.append(f"{typ} 缺 {key}：{rel}")
                        if typ != "include-com":
                            if not (m.get("publish") or default_publish) or not (m.get("rules") or default_rules):
                                issues.append(f"{typ} publish/rules 为空：{rel}")

    common = Path(__file__).resolve()
    for parent in common.parents:
        boot = parent / "scripts" / "common"
        if boot.is_dir():
            import sys
            if str(boot) not in sys.path:
                sys.path.insert(0, str(boot))
            break
    from bootstrap import workspace_root
    out = Path(args.out)
    report = out if out.is_absolute() else workspace_root() / out
    report.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# 家族 yaml 完整性校验", "", "| 指标 | 数量 |", "| --- | --- |", f"| 校验文件 | {checked} |", f"| 问题 | {len(issues)} |", ""]
    lines.extend("- " + x for x in issues) if issues else lines.append("通过")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{'FAIL' if issues else 'OK'} files={checked} issues={len(issues)} report={report}")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())

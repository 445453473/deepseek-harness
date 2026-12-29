#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""焊环步骤链闸门：只做结构事实校验（前后步引用存在、步骤唯一、家族声明的 hub/tail/入口/衔接）。

家族语义直接读知识库 `base/protocol/ref-protocol-render.yaml` 的 `step_chain` / `flow_required_steps`
（按 project_profile 解析，与 tool-da-validate-proto-artifacts._lint_policy_file 同口径），不依赖运行时
slot_vocab；缺 profile / 缺文件 / 缺 step_chain 均 fail-closed，禁止回退任何默认。只校验，不改产物。"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_DA_COMMON_DIR = next((p / "scripts" / "common" for p in Path(__file__).resolve().parents if (p / "scripts" / "common").is_dir()), None)
if _DA_COMMON_DIR and str(_DA_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_DA_COMMON_DIR))
from tool_da_common import read_text, cells, write_report  # noqa: E402
from bootstrap import workspace_root  # noqa: E402
from profile_yaml import repo_root as _py_repo_root, project_profile as _py_project_profile  # noqa: E402


def resolve_repo(repo_override: str) -> Path:
    """仓库根：--repo-root 优先；否则同 validate 用脚本所在仓库根。"""
    return Path(repo_override).resolve() if repo_override else _py_repo_root()


def resolve_profile(repo: Path, profile_override: str) -> str:
    """家族 profile：--profile 优先；否则读该仓库 xc_spce_info.json 的 project_profile（复用 profile_yaml）。"""
    return profile_override.strip() or (_py_project_profile(repo) or "").strip()


def policy_path(repo: Path, profile: str) -> Path:
    """家族焊环口径文件位置（与 tool-da-validate-proto-artifacts._lint_policy_file 同口径）。"""
    from pack import knowledge_root

    return knowledge_root(profile) / "frameworks" / "server" / "base/protocol/ref-protocol-render.yaml"


def load_policy(repo: Path, profile: str) -> tuple[dict, list[str]]:
    import yaml
    if not profile:
        return {}, ["缺 project_profile（xc_spce_info.json 或 --profile），无法定位家族 ref-protocol-render.yaml（fail-closed）"]
    path = policy_path(repo, profile)
    if not path.is_file():
        return {}, ["缺家族知识库文件：%s（fail-closed）" % path]
    try:
        data = yaml.safe_load(read_text(path)) or {}
    except (OSError, yaml.YAMLError, UnicodeError) as exc:
        return {}, ["家族知识库解析失败：%s（%s，fail-closed）" % (path, exc)]
    if not isinstance(data, dict):
        return {}, ["家族知识库格式非法（应为映射）：%s" % path]
    return data, []


def norm(value) -> str:
    return "" if value is None else str(value).strip().strip("`").strip()


def steps_of(text: str) -> list[dict]:
    lines = text.splitlines()
    idx = None
    for i, line in enumerate(lines):
        if line.strip().startswith("|") and "Step" in line and "前一步" in line:
            idx = i
            break
    if idx is None:
        return []
    header = cells(lines[idx])
    col = {name: header.index(name) for name in ("序", "Step", "前一步", "后一步") if name in header}
    if len(col) < 4:
        return []
    out = []
    i = idx + 2
    while i < len(lines) and lines[i].strip().startswith("|"):
        row = cells(lines[i])
        i += 1
        if len(row) <= max(col.values()):
            continue
        out.append({
            "序": norm(row[col["序"]]),
            "step": norm(row[col["Step"]]),
            "prev": norm(row[col["前一步"]]),
            "next": norm(row[col["后一步"]]),
        })
    return out


def next_steps(value: str) -> list[str]:
    body = value
    m = re.search(r"\{(.*)\}", value)
    if m:
        body = m.group(1)
    return [x.strip().strip("`") for x in body.split(",") if x.strip().strip("`")]


def str_list(value) -> list[str]:
    if isinstance(value, str):
        value = [value]
    return [str(x).strip() for x in (value or []) if str(x).strip()]


def required_steps(policy: dict) -> list:
    return list(policy.get("flow_required_steps") or [])


def step_chain_config(policy: dict) -> tuple[dict | None, list[str]]:
    """读取家族焊环口径。缺 step_chain 键/值为空即 fail-closed；显式 enabled: false 表示该族声明无此约束。"""
    cfg = policy.get("step_chain")
    if "step_chain" not in policy or cfg is None:
        return None, ["缺家族焊环配置 step_chain；禁止回退麻将默认，"
                      "请在家族 ref-protocol-render.yaml 声明 step_chain 后再跑"]
    if not isinstance(cfg, dict):
        return None, ["家族焊环配置 step_chain 必须是映射（hubs/tail/entries/successors）"]
    if cfg.get("enabled") is False:
        return {"__disabled__": True}, []
    return cfg, []


def check_family(by_step: dict, cfg: dict, errors: list[str]) -> None:
    """按家族配置核对结构事实；只对链上实际出现的步骤生效。"""
    hubs = set(str_list(cfg.get("hubs")))
    tail = set(str_list(cfg.get("tail")))
    entries = set(str_list(cfg.get("entries")))

    for step in sorted(hubs | tail):
        row = by_step.get(step)
        if not row:
            continue
        if row["prev"] != "—" or row["next"] != "—":
            errors.append("%s: hub/终点（家族 step_chain）前一步/后一步必须填 —" % step)

    for step in sorted(entries):
        row = by_step.get(step)
        if not row:
            continue
        if row["prev"] not in ("—", "-"):
            errors.append("%s: 入口步（家族 step_chain）前一步必须填 —" % step)
        if row["next"] in ("—", "-", ""):
            errors.append("%s: 入口步（家族 step_chain）后一步必须写出边" % step)

    successors = cfg.get("successors") or {}
    if not isinstance(successors, dict):
        errors.append("step_chain.successors 必须是映射（步名 -> {unique|contains}）")
        successors = {}
    for src, rule in successors.items():
        row = by_step.get(str(src))
        if not row:
            continue
        if not isinstance(rule, dict):
            errors.append("step_chain.successors.%s 必须是映射（unique/contains）" % src)
            continue
        if "unique" in rule and rule.get("unique") is not None:
            want = str(rule.get("unique")).strip()
            if row["next"] != want:
                errors.append("%s: 后一步唯一后继必须是 %s（家族 step_chain，当前 %s）"
                              % (src, want, row["next"]))
        for target in str_list(rule.get("contains")):
            if target not in set(next_steps(row["next"])):
                errors.append("%s: 后一步必须含 %s（家族 step_chain，当前 %s）"
                              % (src, target, row["next"]))


def evaluate(flow_text: str, policy: dict) -> tuple[list[str], int]:
    """纯结构校验：flow 文本 + 家族口径 -> 错误列表与步数。"""
    errors: list[str] = []
    rows = steps_of(flow_text)
    if not rows:
        return ["hld_flow 缺焊环步骤链（表头含 Step / 前一步 / 后一步）"], 0

    by_step = {}
    for row in rows:
        step = row["step"]
        if step in by_step:
            errors.append("步骤重复：%s" % step)
        by_step[step] = row

    for row in rows:
        step, prev, nxt = row["step"], row["prev"], row["next"]
        for target in next_steps(nxt):
            if target and target not in ("—", "-") and target not in by_step:
                errors.append("%s: 后一步 %s 不在步骤链" % (step, target))
        if prev and prev != "—":
            for target in next_steps(prev):
                if target not in ("—", "-") and target not in by_step:
                    errors.append("%s: 前一步 %s 不在步骤链" % (step, target))

    cfg, cfg_errors = step_chain_config(policy)
    if cfg_errors:
        errors.extend(cfg_errors)
    elif cfg is not None and not cfg.get("__disabled__"):
        check_family(by_step, cfg, errors)

    for group in required_steps(policy):
        names = group if isinstance(group, list) else [group]
        if not any(n in by_step for n in names):
            errors.append("主环缺步骤 %s（家族 flow_required_steps 要求）" % "/".join(names))

    return errors, len(rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", default=None)
    parser.add_argument("--repo-root", default="", help="仓库根覆盖（排障/契约测试）；默认取脚本所在仓库")
    parser.add_argument("--profile", default="", help="家族 profile 覆盖（排障/契约测试）；默认读 xc_spce_info.json")
    args = parser.parse_args()
    repo = resolve_repo(args.repo_root)
    data_root = Path(args.repo_root).resolve() if args.repo_root else workspace_root()
    arch = Path(args.module_dir) if args.module_dir else data_root / "run"
    arch = arch if arch.name == "contract" else arch / "contract"
    if not arch.is_absolute():
        arch = (data_root / arch).resolve()
    runtime = arch / "runtime"

    policy, policy_errors = load_policy(repo, resolve_profile(repo, args.profile))
    if policy_errors:
        return report(runtime, policy_errors, {})

    flow = arch / "hld_flow.md"
    if not flow.is_file():
        return report(runtime, ["缺文件：%s" % flow], {})

    errors, steps = evaluate(read_text(flow), policy)
    return report(runtime, errors, {"steps": steps})


def report(runtime: Path, errors: list[str], stats: dict) -> int:
    path = write_report(runtime / "step_chain_check.md", "焊环步骤链校验", errors, stats)
    if errors:
        print("FAIL %d issue(s)" % len(errors))
        for e in errors:
            print("- %s" % e)
        print("report=%s" % path)
        return 1
    print("OK steps=%s" % stats.get("steps"))
    print("report=%s" % path)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print("FAIL %s" % exc)
        sys.exit(1)

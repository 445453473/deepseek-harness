# -*- coding: utf-8 -*-

# @xc.asset id: tool-tk-mark-phase
# @layer: tool
# @stage: tk
# @profile: -
# @purpose: tool-tk-mark-phase
# @owners: tools

"""
已退出正式链。现行阶段没有 5-task，也不再写 phase=tasked。

写盘前默认跑交付闸门：由 profile 的 `task/bundle.yaml.validation.tools`
（`when: before_mark_tasked`）经 tools/common/tool-common-bundle-gate-runner.py 统一执行
（须已有 task.md + lane_status=tasked）——本文件不再硬编码 `tool-tk-check-task-md.py` 路径
（治理约束见 AGENTS.md §3.8）。可用 --skip-delivery-check 跳过（不推荐）。

用法:
  py -3 mark_phase.py --path xtemp/change.yaml --module hangzhouMahjong
  py -3 mark_phase.py --path xtemp/change.yaml --module-dir xtemp/hangzhouMahjong
  py -3 mark_phase.py xtemp/<module>   # 旧调用：module 目录兼作 --module-dir
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
# task/ -> tools/ -> xc/ -> skill package
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
_COMMON = Path(HERE).resolve().parent / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import workspace_root,  read_project_profile  # noqa: E402
CHANGE_PHASE = os.path.join(REPO_ROOT, "xc", "tools", "change_phase.py")
CHANGE_YAML = os.path.join(str(workspace_root() / "xtemp"), "change.yaml")
from bundle_gate_runner import run_bundle_gates  # noqa: E402


def resolve_change_yaml(arg: str):
    abs_arg = os.path.abspath(arg)
    norm = abs_arg.replace("\\", "/")
    new_norm = CHANGE_YAML.replace("\\", "/")
    if norm == new_norm:
        return CHANGE_YAML, False
    if "/xtemp/change.yaml" not in norm and "/.xflow/" not in norm:
        print(
            f"⚠️  旧入参已弃用:{arg} — 自 0-init-env 起 change.yaml 主落点是 "
            f"{CHANGE_YAML}(committed)。",
            file=sys.stderr,
        )
        return CHANGE_YAML, True
    return CHANGE_YAML, False


def _module_from_change_yaml(change_yaml: str) -> str | None:
    try:
        text = open(change_yaml, encoding="utf-8").read()
    except OSError:
        return None
    # game_info.game_id is the single module directory identifier.
    m = re.search(r"(?m)^\s*game_id:\s*(\S+)", text)
    if m:
        return m.group(1).strip().strip("'\"")
    return None


def _run_delivery_check(module_dir: str, module_name: str, lane: str) -> int:
    profile = read_project_profile()
    if not profile:
        print("⛔ mark_phase: 无法解析 project_profile，无法定位交付闸门 bundle.yaml", file=sys.stderr)
        return 2
    return run_bundle_gates(
        profile,
        "task",
        when={"before_mark_tasked"},
        variables={"module": module_name, "module-dir": module_dir, "lane": lane},
        root=Path(REPO_ROOT),
    )


def main() -> int:
    print(
        "⛔ 5-task 已退出正式链，不再写 phase=tasked。"
        "3-design 之后跑 4-code，由 phase-gate 写 implemented；规则测试走 5-test-rule。",
        file=sys.stderr,
    )
    return 2
    if len(sys.argv) < 2:
        print(
            "用法: py -3 mark_phase.py --path xtemp/change.yaml "
            "--module <module> [--lane server]",
            file=sys.stderr,
        )
        return 2

    explicit_path = None
    module = None
    module_dir = None
    lane = "server"
    skip_delivery = False
    positional = None
    i = 1
    while i < len(sys.argv):
        a = sys.argv[i]
        if a == "--path" and i + 1 < len(sys.argv):
            explicit_path = sys.argv[i + 1]
            i += 2
            continue
        if a == "--module" and i + 1 < len(sys.argv):
            module = sys.argv[i + 1]
            i += 2
            continue
        if a == "--module-dir" and i + 1 < len(sys.argv):
            module_dir = sys.argv[i + 1]
            i += 2
            continue
        if a == "--lane" and i + 1 < len(sys.argv):
            lane = sys.argv[i + 1]
            i += 2
            continue
        if a == "--skip-delivery-check":
            skip_delivery = True
            i += 1
            continue
        positional = a
        i += 1

    if explicit_path:
        change_yaml = os.path.abspath(explicit_path)
    elif positional and (
        positional.endswith("change.yaml")
        or positional.replace("\\", "/").endswith("/xtemp")
    ):
        change_yaml, _ = resolve_change_yaml(positional)
    elif positional and os.path.isdir(positional):
        # 旧：positional = module dir
        module_dir = os.path.abspath(positional)
        change_yaml = CHANGE_YAML
    else:
        change_yaml = CHANGE_YAML

    if module_dir is None:
        if module is None:
            module = _module_from_change_yaml(change_yaml)
        if module:
            module_dir = os.path.join(str(workspace_root() / "xtemp"), module)

    if not skip_delivery:
        if not module_dir or not os.path.isdir(module_dir):
            print(
                "⛔ mark_phase 须先通过交付闸门：请传 --module <name> 或 --module-dir … "
                "(或 --skip-delivery-check)",
                file=sys.stderr,
            )
            return 2
        module_name = module or os.path.basename(module_dir.rstrip("/\\"))
        rc = _run_delivery_check(module_dir, module_name, lane)
        if rc != 0:
            print(
                "⛔ delivery check failed；先跑 mark_lane_status --status tasked --write-index，"
                "再 check_task_md --require-delivery，最后 mark_phase",
                file=sys.stderr,
            )
            return rc
    else:
        print("[WARN] --skip-delivery-check：跳过 task.md / lane_status 校验", flush=True)

    if not os.path.exists(CHANGE_PHASE):
        print(f"⛔ 找不到 helper：{CHANGE_PHASE}", file=sys.stderr)
        return 1

    rc = subprocess.call(
        ["py", "-3", CHANGE_PHASE, "--set", "tasked", "--path", change_yaml]
    )
    if rc == 0:
        print(f"   阶段 5-task 已完成，phase=tasked 写入 {change_yaml}")
    return rc


if __name__ == "__main__":
    sys.exit(main())

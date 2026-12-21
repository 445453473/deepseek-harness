# -*- coding: utf-8 -*-

# @xc.asset id: tool-dd-mark-phase
# @layer: tool
# @stage: dd
# @profile: -
# @purpose: tool-dd-mark-phase
# @owners: tools

"""
3-design-detail 阶段收尾：phase=detailed → xtemp/change.yaml

委托 xc/tools/common/tool-common-change-phase.py。

写盘前**兜底二次校验**（防止跳过 command.md 里显式的 `check_design_md` 步骤直接调
mark_phase）：由 profile 的 `design-detail/bundle.yaml.validation.tools`
（`when: after_lane_docs`）经 tools/common/tool-common-bundle-gate-runner.py 驱动；
module/lane 能自动解析时才跑（解析不出时降级为跳过 + 警告，不阻断旧式极简调用）。
可用 `--skip-gates` 显式跳过（不推荐）。

用法:
  py -3 xc/tools/design-detail/tool-dd-mark-phase.py --path xtemp/change.yaml
  py -3 xc/tools/design-detail/tool-dd-mark-phase.py --module-dir xtemp/<module> --lane server
  py -3 xc/tools/design-detail/tool-dd-mark-phase.py xtemp/<module>  # 兼容旧调用
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
# design-detail/ → tools/ → xc/ → skill package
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
            "⚠️  旧入参已弃用:%s — 主落点是 %s" % (arg, CHANGE_YAML),
            file=sys.stderr,
        )
        return CHANGE_YAML, True
    return CHANGE_YAML, False


def _module_from_change_yaml(change_yaml: str):
    try:
        text = open(change_yaml, encoding="utf-8").read()
    except OSError:
        return None
    m = re.search(r"(?m)^\s*game_id:\s*(\S+)", text)
    if m:
        return m.group(1).strip().strip("'\"")
    return None


def _usage() -> None:
    print(
        "用法: py -3 mark_phase.py [--path xtemp/change.yaml] "
        "[--module-dir … --lane server]\n"
        "  或: py -3 mark_phase.py xtemp/<module>",
        file=sys.stderr,
    )


def main() -> int:
    if len(sys.argv) < 2:
        _usage()
        return 2
    if sys.argv[1] in ("-h", "--help"):
        _usage()
        return 0

    explicit_path = None
    module = None
    module_dir = None
    lane = "server"
    skip_gates = False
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
        if a == "--skip-gates":
            skip_gates = True
            i += 1
            continue
        positional = a
        i += 1

    if explicit_path:
        change_yaml = os.path.abspath(explicit_path)
        if "/xtemp/change.yaml" not in change_yaml.replace("\\", "/") and "/.xflow/" not in change_yaml.replace("\\", "/"):
            print(
                "⚠️  --path 旧路径已弃用:%s — 推荐用 %s"
                % (change_yaml, CHANGE_YAML),
                file=sys.stderr,
            )
            change_yaml = CHANGE_YAML
    elif positional and os.path.isdir(positional):
        module_dir = os.path.abspath(positional)
        change_yaml = CHANGE_YAML
    elif positional:
        change_yaml, _ = resolve_change_yaml(positional)
    else:
        change_yaml = CHANGE_YAML

    if module_dir is None:
        if module is None:
            module = _module_from_change_yaml(change_yaml)
        if module:
            module_dir = os.path.join(str(workspace_root() / "xtemp"), module)

    if not skip_gates:
        if module_dir and os.path.isdir(module_dir):
            profile = read_project_profile(Path(change_yaml))
            if not profile:
                print(
                    "⚠️  mark_phase: 无法解析 project_profile，跳过兜底二次校验",
                    file=sys.stderr,
                )
            else:
                module_name = module or os.path.basename(module_dir.rstrip("/\\"))
                rc = run_bundle_gates(
                    profile,
                    "design-detail",
                    when={"after_lane_docs"},
                    variables={"module": module_name, "module-dir": module_dir, "lane": lane},
                    root=Path(REPO_ROOT),
                )
                if rc != 0:
                    print(
                        "⛔ 兜底闸门未通过，拒绝写入 phase=detailed；先跑 "
                        "tool-dd-check-design-md.py 补齐 (可用 --skip-gates 跳过，不推荐)",
                        file=sys.stderr,
                    )
                    return rc
        else:
            print(
                "⚠️  mark_phase: 无法解析 module-dir（--module-dir 或 change.yaml.game_info.game_id），"
                "跳过兜底二次校验；建议显式传 --module-dir",
                file=sys.stderr,
            )

    if not os.path.exists(CHANGE_PHASE):
        print("⛔ 找不到 helper：%s" % CHANGE_PHASE, file=sys.stderr)
        return 1

    rc = subprocess.call(
        ["py", "-3", CHANGE_PHASE, "--set", "detailed", "--path", change_yaml]
    )
    if rc == 0:
        print("   阶段 3-design-detail 已完成，phase=detailed 写入 %s" % change_yaml)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

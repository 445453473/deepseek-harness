# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-mark-phase
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: tool-ci-mark-phase
# @owners: tools

"""
已退出正式收口。land-source 写 phase=source_landed 只走 tool-common-phase-gate.py --stage land-source --set-phase。

写盘前默认跑 `bundle.yaml.validation.tools`（`when: before_mark_source_landed`）：
G9 终检（spec_index ↔ 代码功能点覆盖）+ gen_proto（`{code_root}/tool/gen_proto.bat`，
找不到或失败硬拦）+ 收尾编译（lane 级一次，命令来自
`bundle.<lane>.yaml compile_cmd`；空则降级放行）。经
`tools/common/tool-common-bundle-gate-runner.py` 统一执行——本文件不再硬编码具体
检查脚本路径（治理约束见 AGENTS.md §3.8）。可用 --skip-final-coverage 跳过（不推荐；
仅用于分批/部分 range 的中间态，全量收尾前必须补跑）。

用法:
  py -3 mark_phase.py --path run/change.yaml --module hangzhouMahjong
  py -3 mark_phase.py --path run/change.yaml --module hangzhouMahjong \\
      --lane server --code-root <server_code_root>
  py -3 mark_phase.py run/<module>   # 旧调用：module 目录兼作 --module-dir
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
# code-implement/ -> tools/ -> xc/ -> skill package
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
_COMMON = Path(HERE).resolve().parent / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import workspace_root,  read_project_profile, template_dir  # noqa: E402
CHANGE_PHASE = os.path.join(REPO_ROOT, "scripts", "change_phase.py")
CHANGE_YAML = os.path.join(str(workspace_root() / "run"), "change.yaml")
from bundle_gate_runner import run_bundle_gates  # noqa: E402

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


def resolve_change_yaml(arg: str):
    abs_arg = os.path.abspath(arg)
    norm = abs_arg.replace("\\", "/")
    new_norm = CHANGE_YAML.replace("\\", "/")
    if norm == new_norm:
        return CHANGE_YAML, False
    if "/run/change.yaml" not in norm and "/.xflow/" not in norm:
        print(
            f"⚠️  旧入参已弃用:{arg} — 自 ready-host 起 change.yaml 主落点是 "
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
    m = re.search(r"(?m)^\s*game_id:\s*(\S+)", text)
    if m:
        return m.group(1).strip().strip("'\"")
    return None


def _default_code_root(profile: str, lane: str) -> str | None:
    """从 code-implement/bundle.yaml 读 lanes.<lane>.code_root（缺省 top-level code_root）。"""
    if yaml is None:
        return None
    bundle_path = template_dir(profile, "code-implement", Path(REPO_ROOT)) / "bundle.yaml"
    if not bundle_path.is_file():
        return None
    try:
        data = yaml.safe_load(bundle_path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return None
    lanes = data.get("lanes") or {}
    lane_cfg = lanes.get(lane) or {}
    return lane_cfg.get("code_root") or data.get("code_root")


def _lane_bundle_value(profile: str, lane: str, key: str) -> str | None:
    """读 `bundle.<lane>.yaml` 的标量字段（如 compile_cmd）；空/缺省返回 None。"""
    if yaml is None:
        return None
    top = template_dir(profile, "code-implement", Path(REPO_ROOT)) / "bundle.yaml"
    if not top.is_file():
        return None
    try:
        data = yaml.safe_load(top.read_text(encoding="utf-8")) or {}
        rel = (data.get("lane_bundles") or {}).get(lane)
        if not rel:
            return None
        lane_path = top.parent / rel
        if not lane_path.is_file():
            return None
        lane_data = yaml.safe_load(lane_path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return None
    val = lane_data.get(key) if isinstance(lane_data, dict) else None
    if val is None:
        return None
    text = str(val).strip()
    return text or None


def _run_final_coverage_check(module_dir: str, module_name: str, lane: str, code_root: str | None) -> int:
    profile = read_project_profile()
    if not profile:
        print("⛔ mark_phase: 无法解析 project_profile，无法定位终检 bundle.yaml", file=sys.stderr)
        return 2
    code_root = code_root or _default_code_root(profile, lane)
    return run_bundle_gates(
        profile,
        "code-implement",
        when={"before_mark_source_landed"},
        variables={
            "module": module_name,
            "module-dir": module_dir,
            "lane": lane,
            "code-root": code_root,
            "compile-cmd": _lane_bundle_value(profile, lane, "compile_cmd"),
        },
        root=Path(REPO_ROOT),
    )


def main() -> int:
    print(
        "⛔ mark_phase 已退出正式链：land-source 收口请跑 "
        "py -3 scripts/common/tool-common-phase-gate.py --stage land-source --set-phase",
        file=sys.stderr,
    )
    return 2
    if len(sys.argv) < 2:
        print(
            "用法: py -3 mark_phase.py --path run/change.yaml "
            "--module <module> [--lane server] [--code-root <path>]",
            file=sys.stderr,
        )
        return 2

    explicit_path = None
    module = None
    module_dir = None
    lane = "server"
    code_root = None
    skip_final_coverage = False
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
        if a == "--code-root" and i + 1 < len(sys.argv):
            code_root = sys.argv[i + 1]
            i += 2
            continue
        if a == "--skip-final-coverage":
            skip_final_coverage = True
            i += 1
            continue
        positional = a
        i += 1

    if explicit_path:
        change_yaml = os.path.abspath(explicit_path)
    elif positional and (
        positional.endswith("change.yaml")
        or positional.replace("\\", "/").endswith("/run")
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
            module_dir = os.path.join(str(workspace_root() / "run"), module)

    if not skip_final_coverage:
        if not module_dir or not os.path.isdir(module_dir):
            print(
                "⛔ mark_phase 须先通过 before_mark_source_landed 闸门：请传 --module <name> "
                "或 --module-dir … (或 --skip-final-coverage)",
                file=sys.stderr,
            )
            return 2
        module_name = module or os.path.basename(module_dir.rstrip("/\\"))
        rc = _run_final_coverage_check(module_dir, module_name, lane, code_root)
        if rc != 0:
            print(
                "⛔ before_mark_source_landed 闸门未通过（G9 终检 / gen_proto / 收尾编译）；"
                "补齐覆盖、确认 {code_root}/tool/gen_proto.bat 可运行或修编译后重试，"
                "或分批中间态用 --skip-final-coverage（全量收尾前必须补跑）",
                file=sys.stderr,
            )
            return rc
    else:
        print("[WARN] --skip-final-coverage：跳过 G9 终检、gen_proto 与收尾编译", flush=True)

    if not os.path.exists(CHANGE_PHASE):
        print(f"⛔ 找不到 helper：{CHANGE_PHASE}", file=sys.stderr)
        return 1

    rc = subprocess.call(
        ["py", "-3", CHANGE_PHASE, "--set", "source_landed", "--path", change_yaml]
    )
    if rc == 0:
        print(f"   阶段 land-source 已完成，phase=source_landed 写入 {change_yaml}")
    return rc


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-mark-phase
# @layer: tool
# @stage: da
# @profile: -
# @purpose: tool-da-mark-phase
# @owners: tools

"""
3-design-arch 收尾：phase=architected。

写盘前默认跑闸门：由 profile 的 `design-arch/bundle.yaml.validation.tools`
（`when: after_proto` / `after_hld`）驱动，经 tools/common/tool-common-bundle-gate-runner.py
统一执行——本文件不再硬编码具体检查脚本路径或默认 code_root（治理约束见 AGENTS.md §3.8）。
`code_root` 缺省值改为从 `bundle.yaml.scaffold.code_root` 读取。

用法:
  py -3 mark_phase.py --path .xflow/xc/xtemp/change.yaml --module hangzhouMahjong
  py -3 mark_phase.py --module-dir .xflow/xc/xtemp/hangzhouMahjong
  py -3 mark_phase.py --module hangzhouMahjong --series hzmj --game hangzhoumj \\
       --code-root .xflow/xc/xcodeDev/game-mahjong/server/Logic/mahjong_server
  py -3 mark_phase.py --path … --module … --skip-gates   # 不推荐
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

HERE = os.path.dirname(os.path.abspath(__file__))
_COMMON = Path(HERE).resolve().parent / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import read_project_profile, repo_root as _repo_root, template_dir, workspace_dir, xflow_xc  # noqa: E402

REPO_ROOT = str(_repo_root())
CHANGE_PHASE = str(xflow_xc() / "tools" / "change_phase.py")
CHANGE_YAML = str(workspace_dir("xtemp") / "change.yaml")
from bundle_gate_runner import run_bundle_gates  # noqa: E402


def resolve_change_yaml(arg: str):
    abs_arg = os.path.abspath(arg)
    norm = abs_arg.replace("\\", "/")
    new_norm = CHANGE_YAML.replace("\\", "/")
    if norm == new_norm:
        return CHANGE_YAML, False
    if "/.xflow/" not in norm:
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
    m = re.search(r"(?m)^id:\s*(\S+)", text)
    if m:
        return m.group(1).strip().strip("'\"")
    m = re.search(r"(?m)^\s*-\s*name:\s*(\S+)", text)
    if m:
        return m.group(1).strip().strip("'\"")
    return None


def _infer_series_game(module_dir: str):
    """From protocol/*_protocol.proto package names (naming convention only, no series literal)."""
    proto_dir = os.path.join(module_dir, "protocol")
    if not os.path.isdir(proto_dir):
        return None, None
    series = None
    game = None
    for name in os.listdir(proto_dir):
        if not name.endswith("_protocol.proto"):
            continue
        stem = name[: -len("_protocol.proto")]
        path = os.path.join(proto_dir, name)
        try:
            text = open(path, encoding="utf-8").read()
        except OSError:
            continue
        # stub play: only FIRST/LAST → game; series has more messages
        has_payload = bool(
            re.search(r"^\s*(repeated\s+)?[\w.]+\s+\w+\s*=\s*\d+\s*;", text, re.M)
        )
        if has_payload and series is None:
            series = stem
        elif not has_payload and game is None:
            game = stem
        elif series is None:
            series = stem
    stems = [
        n[: -len("_protocol.proto")]
        for n in os.listdir(proto_dir)
        if n.endswith("_protocol.proto")
    ]
    if len(stems) == 2:
        a, b = stems[0], stems[1]
        series = a if len(a) < len(b) else b
        game = b if series == a else a
    return series, game


def _default_code_root(profile: str | None, root: Path) -> str | None:
    """从 bundle.yaml.scaffold.code_root 读缺省 code_root（不再是 tools/ 里的字面量）。"""
    if not profile or yaml is None:
        return None
    bundle_path = template_dir(profile, "design-arch", root) / "bundle.yaml"
    if not bundle_path.is_file():
        return None
    try:
        data = yaml.safe_load(bundle_path.read_text(encoding="utf-8")) or {}
    except Exception:
        return None
    cr = (data.get("scaffold") or {}).get("code_root")
    if not cr:
        return None
    p = Path(cr)
    p = p if p.is_absolute() else (root / p)
    return str(p) if p.is_dir() else None


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(
            "用法: py -3 mark_phase.py --path .xflow/xc/xtemp/change.yaml "
            "--module <module> [--series … --game … --code-root …]\n"
            "  或: py -3 mark_phase.py --module-dir .xflow/xc/xtemp/<module>",
            file=sys.stderr,
        )
        return 0 if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help") else 2

    explicit_path = None
    module = None
    module_dir = None
    series = None
    game = None
    code_root = None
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
        if a == "--series" and i + 1 < len(sys.argv):
            series = sys.argv[i + 1]
            i += 2
            continue
        if a == "--game" and i + 1 < len(sys.argv):
            game = sys.argv[i + 1]
            i += 2
            continue
        if a == "--code-root" and i + 1 < len(sys.argv):
            code_root = sys.argv[i + 1]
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
            module_dir = str(workspace_dir("xtemp") / module)

    if not skip_gates:
        if not module_dir or not os.path.isdir(module_dir):
            print(
                "⛔ mark_phase: 需要 --module / --module-dir 以跑 hld+proto 闸门",
                file=sys.stderr,
            )
            return 2
        profile = read_project_profile(Path(change_yaml))
        if not profile:
            print(
                "⛔ mark_phase: 无法解析 project_profile（%s），无法定位闸门 bundle.yaml"
                % change_yaml,
                file=sys.stderr,
            )
            return 2
        if series is None or game is None:
            s2, g2 = _infer_series_game(module_dir)
            series = series or s2
            game = game or g2
        if code_root is None:
            code_root = _default_code_root(profile, Path(REPO_ROOT))

        module_name = module or os.path.basename(module_dir.rstrip("/\\"))
        rc = run_bundle_gates(
            profile,
            "design-arch",
            when={"after_proto", "after_hld"},
            variables={
                "module": module_name,
                "module-dir": module_dir,
                "code-root": code_root,
                "series": series,
                "game": game,
            },
            root=Path(REPO_ROOT),
        )
        if rc != 0:
            print(
                "⛔ 闸门未通过，拒绝写入 phase=architected "
                "(可用 --skip-gates 跳过，不推荐)",
                file=sys.stderr,
            )
            return rc

    if not os.path.exists(CHANGE_PHASE):
        print("⛔ 找不到 helper：%s" % CHANGE_PHASE, file=sys.stderr)
        return 1

    _py2 = "py" if shutil.which("py") else "python3"
    _args2 = [_py2, "-3", CHANGE_PHASE, "--set", "architected", "--path", change_yaml] if _py2 == "py" else [_py2, CHANGE_PHASE, "--set", "architected", "--path", change_yaml]
    rc = subprocess.call(_args2)
    if rc == 0:
        print("   阶段 3-design-arch 已完成，phase=architected 写入 %s" % change_yaml)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())

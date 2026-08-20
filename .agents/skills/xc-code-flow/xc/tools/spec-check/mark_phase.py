# -*- coding: utf-8 -*-
"""
2-spec-check 阶段收尾写盘：把 phase 字段写为 checked 到工作区 xtemp/change.yaml。

入参向旧调用兼容（`.xflow/xc/xtemp/<module>` / `xtemp/change.yaml` / 绝对路径均可）:
  - .xflow/xc/xtemp/<module> / xtemp/change.yaml → 警告旧路径,改写新路径
  - 也支持 --path <change.yaml> 覆盖

逻辑全部委托 xc/tools/tool-common-change-phase.py（共担）；本脚本仅做转调。

用法:
  py -3 mark_phase.py --path xc/xtemp/change.yaml
  # 等价于: py -3 xc/tools/tool-common-change-phase.py --set checked
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_COMMON = os.path.abspath(os.path.join(HERE, "..", "common"))
if _COMMON not in sys.path:
    sys.path.insert(0, _COMMON)
from bootstrap import repo_root as _repo_root, workspace_dir, xflow_xc  # noqa: E402

REPO_ROOT = str(_repo_root())
CHANGE_PHASE = str(xflow_xc() / "tools" / "change_phase.py")
CHANGE_YAML = str(workspace_dir("xtemp") / "change.yaml")


def resolve_change_yaml(arg):
    """兼容旧入参;统一改写到工作区 xtemp/change.yaml。"""
    abs_arg = os.path.abspath(arg)
    norm = abs_arg.replace("\\", "/")
    new_norm = CHANGE_YAML.replace("\\", "/")
    if norm == new_norm:
        return CHANGE_YAML, False
    if "/.xflow/" not in norm:
        print(
            f"⚠️  旧入参已弃用:{arg} — 自 0-init-env 起 change.yaml 主落点是 "
            f"{CHANGE_YAML}(本地,gitignore)。",
            file=sys.stderr,
        )
        return CHANGE_YAML, True
    return CHANGE_YAML, False


def main():
    if len(sys.argv) < 2:
        print("用法: py -3 mark_phase.py [<module 目录>|--path <change.yaml>]", file=sys.stderr)
        sys.exit(2)

    explicit_path = None
    positional = None
    i = 1
    while i < len(sys.argv):
        a = sys.argv[i]
        if a == "--path" and i + 1 < len(sys.argv):
            explicit_path = sys.argv[i + 1]
            i += 2
            continue
        positional = a
        i += 1

    if explicit_path:
        change_yaml = os.path.abspath(explicit_path)
        deprecation = "/.xflow/" not in change_yaml.replace("\\", "/")
        if deprecation:
            print(
                f"⚠️  --path 旧路径已弃用:{change_yaml} — 推荐用 {CHANGE_YAML}",
                file=sys.stderr,
            )
    elif positional:
        change_yaml, deprecation = resolve_change_yaml(positional)
    else:
        change_yaml = CHANGE_YAML
        deprecation = False

    if not os.path.exists(CHANGE_PHASE):
        print(f"⛔ 找不到 helper：{CHANGE_PHASE}", file=sys.stderr)
        sys.exit(1)

    rc = subprocess.call(
        ["py", "-3", CHANGE_PHASE, "--set", "checked", "--path", change_yaml]
    )
    if rc == 0:
        print(f"   阶段 2-spec-check 已完成，phase=checked 写入 {change_yaml}")
    return rc


if __name__ == "__main__":
    sys.exit(main())

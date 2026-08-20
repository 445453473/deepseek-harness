# -*- coding: utf-8 -*-
"""
1-spec-clarify 阶段收尾写盘：把 phase 字段写为 clarified 到工作区 xtemp/change.yaml。

变更：自 0-init-env 把 change.yaml 主落点迁到 <repo_root>/.xflow/xc/xtemp/
（本地持久化,gitignore）,本脚本不再写入仓库根 xtemp/change.yaml(gitignored)。

入参向旧调用兼容（`.xflow/xc/xtemp/<module>` / `xtemp/change.yaml` / 绝对路径均可）:
  - .xflow/xc/xtemp/<module> / xtemp/change.yaml → 警告旧路径,改写新路径
  - .xflow/xc/xtemp/change.yaml → 直接用
  - 其他绝对/相对路径 → 等价于 .xflow/xc/xtemp/change.yaml
  - 也支持 --path <change.yaml> 覆盖

逻辑全部委托 .xflow/xc/tools/tool-common-change-phase.py（共担）；本脚本仅做转调 + 文档化的入口。
不在脚本内重复实现 phase 读改，避免两份维护。

用法:
  py -3 mark_phase.py .xflow/xc/xtemp/<module>                          # 旧调用(向下兼容)
  py -3 mark_phase.py --path .xflow/xc/xtemp/change.yaml      # 推荐调用
  # 等价于: py -3 xc/tools/tool-common-change-phase.py --set clarified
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
    """兼容旧入参;统一改写到新落点 .xflow/xc/xtemp/change.yaml。"""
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
        print("用法: py -3 mark_phase.py [.xflow/xc/xtemp/<module>|--path <change.yaml>]", file=sys.stderr)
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
        ["py", "-3", CHANGE_PHASE, "--set", "clarified", "--path", change_yaml]
    )
    if rc == 0:
        print(f"   阶段 1-spec-clarify 已完成，phase=clarified 写入 {change_yaml}")
    return rc


if __name__ == "__main__":
    sys.exit(main())

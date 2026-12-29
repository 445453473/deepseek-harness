# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-check-phase-impl
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-check-phase-impl
# @owners: tools/common

"""
phase 阻塞 precheck 实现（Python 3）。入口见 check_phase.py（可在误用 python2 时转调）。

退出码:
  0 - 通过；phase 字段等于预期（或命中 --check-any / 逗号列表）
  1 - 参数错误
  2 - 阻断；phase 缺失或与预期不符

用法（推荐）:
  py -3 scripts/common/tool-common-check-phase.py blueprint_ready
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# 直接加载实现，避免再进 change_phase.py 启动器造成递归
CHANGE_PHASE = os.path.join(HERE, "tool-common-change-phase-impl.py")


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")  # type: ignore[attr-only]
        except (AttributeError, ValueError):
            pass


def main(argv=None):
    _reconfigure_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 1:
        print(
            "用法: py -3 scripts/common/tool-common-check-phase.py "
            "{clarified|brief_locked|contract_frozen|blueprint_ready|tasked|source_landed}"
            " | a,b,c",
            file=sys.stderr,
        )
        return 1

    expected = args[0]
    extra = args[1:]

    if not os.path.exists(CHANGE_PHASE):
        print(f"⛔ 找不到 helper：{CHANGE_PHASE}", file=sys.stderr)
        return 1

    from importlib.util import spec_from_file_location, module_from_spec

    spec = spec_from_file_location("change_phase_impl", CHANGE_PHASE)
    if spec is None or spec.loader is None:
        import subprocess

        if "," in expected:
            rc = subprocess.call(
                ["py", "-3", CHANGE_PHASE, "--check-any", expected, *extra]
            )
        else:
            rc = subprocess.call(
                ["py", "-3", CHANGE_PHASE, "--check", expected, *extra]
            )
        return rc
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    if "," in expected:
        return mod.main(["--check-any", expected, *extra])
    return mod.main(["--check", expected, *extra])


if __name__ == "__main__":
    sys.exit(main())

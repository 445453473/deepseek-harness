
import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402
# -*- coding: utf-8 -*-
"""
cocoscli 就绪检查脚本（accept-build client lane 前置）。

幂等：cocoscli 已 link 则跳过；未 link 则自动 npm link。

副本位置：xcodeDev/game/client/cocos_tools/cocoscli
（随 client 工程入库，由 sync_to_cocos_tools.py 从源仓库镜像同步）

用法:
  py -3 scripts/test-verify/install_cocoscli.py            # 幂等检查 + link
  py -3 scripts/test-verify/install_cocoscli.py --force    # 强制重新 npm link
  py -3 scripts/test-verify/install_cocoscli.py --check    # 只检测不 link

退出码:
  0  - 已就绪或 link 成功
  1  - 副本不完整 / link 失败
  2  - 参数错误
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
COCOSCLI_DIR = os.path.join(
    str(workspace_root()), "xcodeDev", "game", "client", "cocos_tools", "cocoscli"
)

# 副本就绪必检产物（任一缺失 → 阻断，提示跑 sync_to_cocos_tools.py）
REQUIRED_ARTIFACTS = [
    "dist/index.js",                  # cocoscli 主包
    "deps/cdp-cli/build/index.js",    # cdp-cli 产物
    "deps/CocosMCP/dist",             # CocosMCP 扩展产物（目录）
    "node_modules",                   # 依赖目录
]


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _run(cmd, cwd=None):
    """执行命令；shell=True 让 Windows 上的 npm.cmd 可被找到。"""
    label = f"{cmd}" + (f"  (cwd={cwd})" if cwd else "")
    print(f"[run] {label}", flush=True)
    rc = subprocess.call(cmd, cwd=cwd, shell=True)
    if rc != 0:
        print(f"[失败] 命令退出码 {rc}: {cmd}", file=sys.stderr)
        sys.exit(1)


def _check_artifacts():
    """检测 cocoscli 副本产物是否齐全；缺失则返回缺失项列表。"""
    missing = []
    for rel in REQUIRED_ARTIFACTS:
        full = os.path.join(COCOSCLI_DIR, rel)
        if not os.path.exists(full):
            missing.append(rel)
    return missing


def _is_cocoscli_linked():
    """检测 cocoscli 是否已全局 link：cocoscli --version 可调。"""
    try:
        rc = subprocess.call(
            "cocoscli --version",
            shell=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return rc == 0
    except OSError:
        return False


def _doctor():
    """跑 cocoscli doctor 做最终依赖验证。"""
    print("[run] cocoscli doctor", flush=True)
    rc = subprocess.call("cocoscli doctor", shell=True)
    if rc != 0:
        print(f"[失败] cocoscli doctor 退出码 {rc}", file=sys.stderr)
        sys.exit(1)


def install(force=False):
    # Step 1: 副本产物完整性检查
    missing = _check_artifacts()
    if missing:
        print(f"[阻断] cocoscli 副本缺失产物: {', '.join(missing)}", file=sys.stderr)
        print(
            f"[阻断] 副本路径: {COCOSCLI_DIR}\n"
            "  accept-build 不负责 cocoscli 副本的初始化。\n"
            "  请先确认副本已正确放置到上述路径且产物完整，再重试。",
            file=sys.stderr,
        )
        return 1

    # Step 2: 幂等 link 检查
    if not force and _is_cocoscli_linked():
        print("[跳过] cocoscli 已 link（全局命令可用）")
        return 0

    # Step 3: npm link（cocoscli 与 cdp-cli 全局可用）
    if force and _is_cocoscli_linked():
        print("[提示] --force 重新 npm link", flush=True)
    _run("npm link", cwd=COCOSCLI_DIR)

    # 最终验证
    _doctor()
    print(f"[完成] cocoscli 就绪（副本: {COCOSCLI_DIR}）")
    return 0


def check():
    missing = _check_artifacts()
    if missing:
        print(f"[未就绪] cocoscli 副本缺失产物: {', '.join(missing)}", file=sys.stderr)
        print(
            f"[未就绪] 副本路径: {COCOSCLI_DIR}\n"
            "  请先确认副本已正确放置且产物完整。",
            file=sys.stderr,
        )
        return 1
    if _is_cocoscli_linked():
        print(f"[就绪] cocoscli 已 link（副本: {COCOSCLI_DIR}）")
        return 0
    print(
        f"[未就绪] cocoscli 副本完整但未 link；跑 py -3 {__file__} 让全局命令可用",
        file=sys.stderr,
    )
    return 1


def main(argv=None):
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(
        description="cocoscli 就绪检查（accept-build client lane 前置，幂等）"
    )
    parser.add_argument("--force", action="store_true", help="强制重新 npm link")
    parser.add_argument("--check", action="store_true", help="只检测不 link")
    args = parser.parse_args(argv)

    if args.check:
        return check()
    return install(force=args.force)


if __name__ == "__main__":
    sys.exit(main())

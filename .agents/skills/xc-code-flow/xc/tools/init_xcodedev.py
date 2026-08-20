# -*- coding: utf-8 -*-
"""
xcodedev 环境初始化/更新工具。

在 .xflow/xc/xcodeDev/<profile>/{client,server,local-dev} 下创建并管理多个 git 仓库,
子模块按 .gitmodules 锁定 commit 递归拉取(--init --recursive)。

profile 划分(与 .xflow/xc/knowledge/template/ 同名):
  1 → game-mahjong  玄武麻将游戏
  2 → activity-go   玄武活动

client    URL:  https://git.bianfeng.com/GameAbcTea_mobile/ai_code/ai_xuanwu_client.git
server    URL:  https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamemahjongserver.git
                (活动临时复用,后续替换)
local-dev URL:  https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamelocaldocker_mahjong.git
                (游戏 / 活动均挂同一份本地 docker 仓库,后续替换)

用法:
  # 交互式(从 stdin 读选择)
  py -3 .xflow/xc/tools/init_xcodedev.py

  # clone(profile 必须,目录不存在时执行)
  py -3 .xflow/xc/tools/init_xcodedev.py --profile game-mahjong
  py -3 .xflow/xc/tools/init_xcodedev.py --profile activity-go

  # 已存在目录 → 拒绝(防误覆盖);报错退出码 4
  py -3 .xflow/xc/tools/init_xcodedev.py --profile game-mahjong

  # 已有仓库 → pull + 子模块递归更新(--init --recursive)
  py -3 .xflow/xc/tools/init_xcodedev.py --profile game-mahjong --update

  # 已存在目录强制 wipe 重 clone
  py -3 .xflow/xc/tools/init_xcodedev.py --profile game-mahjong --force

退出码:
  0  - 成功
  1  - 参数错误
  2  - git 命令失败(clone/pull/submodule)
  3  - 用户取消
  4  - 目录冲突(已存在且非 git 仓库,或已有仓库未带 --update/--force)
"""
import argparse
import os
import shutil
import subprocess
import sys

_TOOLS = os.path.dirname(os.path.abspath(__file__))
_COMMON = os.path.join(_TOOLS, "common")
if _COMMON not in sys.path:
    sys.path.insert(0, _COMMON)
from bootstrap import repo_root as _skill_root, workspace_dir  # noqa: E402

ROOT = str(_skill_root())
XCODEDEV = str(workspace_dir("xcodeDev"))

PROFILES = {
    "game-mahjong": {
        "label": "玄武麻将游戏",
        "client": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/ai_xuanwu_client.git",
        "server": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamemahjongserver.git",
        "local-dev": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamelocaldocker_mahjong.git",
    },
    "activity-go": {
        "label": "玄武活动",
        "client": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/ai_xuanwu_client.git",
        "server": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamemahjongserver.git",
        "local-dev": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamelocaldocker_mahjong.git",
    },
}


def run(cmd, cwd=None):
    """Run a subprocess, stream output, abort on failure."""
    proc = subprocess.run(
        cmd,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if proc.returncode != 0:
        print(f"  ⛔ 命令失败 (exit {proc.returncode}): {' '.join(cmd)}")
        if proc.stdout:
            print(proc.stdout)
        sys.exit(2)
    return proc


def prompt_choice() -> str:
    """Pick profile; Enter = default (game-mahjong)."""
    print("选择 profile(当前仅支持 game-mahjong / activity-go):")
    print("  1. 玄武麻将游戏 (game-mahjong)  ← 默认")
    print("  2. 玄武活动      (activity-go)")
    while True:
        try:
            choice = input("请选择 [1/2,默认 1]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n已取消")
            sys.exit(3)
        if choice in ("", "1"):
            return "game-mahjong"
        if choice == "2":
            return "activity-go"
        print(f"  ⚠️  无效输入 '{choice}',请重输")


def is_git_repo(path: str) -> bool:
    return os.path.isdir(os.path.join(path, ".git"))


def ensure_clone_dest(dest: str, force: bool) -> None:
    """Prepare dest for a fresh clone: error or wipe based on flags."""
    if is_git_repo(dest):
        return
    if os.path.isdir(dest):
        entries = os.listdir(dest)
        if entries:
            if not force:
                print(f"  ⛔ 目录已存在且非 git 仓库: {dest}")
                print(f"     用 --force 清空重 clone,或 --update (如已是 git 仓库)")
                sys.exit(4)
            print(f"  ↻  清空: {dest}")
            shutil.rmtree(dest)
    os.makedirs(dest, exist_ok=True)


def git_clone(url: str, dest: str) -> None:
    print(f"  ↓ git clone --recurse-submodules {url}")
    run(["git", "clone", "--recurse-submodules", url, dest])


def git_pull(repo: str) -> None:
    print(f"  ↓ git pull --rebase --autostash")
    run(["git", "pull", "--rebase", "--autostash"], cwd=repo)


def git_submodule_update(repo: str) -> None:
    """Init + recursive download per .gitmodules (pinned commits; no --remote)."""
    print(f"  ↓ git submodule update --init --recursive")
    run(
        ["git", "submodule", "update", "--init", "--recursive"],
        cwd=repo,
    )


def fetch_role(role: str, url: str, dest: str, force: bool, update: bool) -> None:
    """clone or pull+update a single repo role (client/server/local-dev)."""
    print(f"\n[{role}]")
    if is_git_repo(dest):
        if not update:
            print(f"  ⛔ 已是 git 仓库: {dest}")
            print(f"     加 --update 拉取 + 子模块更新")
            sys.exit(4)
        git_pull(dest)
        git_submodule_update(dest)
        print(f"  ✓ {dest}")
        return

    ensure_clone_dest(dest, force)
    git_clone(url, dest)
    git_submodule_update(dest)
    print(f"  ✓ {dest}")


ROLES = ("client", "server", "local-dev")


def init_profile(profile_key: str, force: bool, update: bool) -> None:
    if profile_key not in PROFILES:
        print(f"⛔ 未知 profile: {profile_key} (可选: {', '.join(PROFILES)})")
        sys.exit(1)
    cfg = PROFILES[profile_key]
    base = os.path.join(XCODEDEV, profile_key)
    verb = "更新" if update else "初始化"
    print(f"\n=== {verb} {cfg['label']} ({profile_key}) ===")
    print(f"   根目录: {base}")

    for role in ROLES:
        url = cfg.get(role)
        if not url:
            continue
        fetch_role(role, url, os.path.join(base, role), force, update)

    print(f"\n✅ {cfg['label']} 完成: {base}")


def main():
    ap = argparse.ArgumentParser(description="xcodedev 环境初始化/更新")
    ap.add_argument("--profile", choices=list(PROFILES), help="profile 名(非交互时必填)")
    ap.add_argument(
        "--force",
        action="store_true",
        help="已有目录强制清空重 clone(目录非 git 仓库时生效)",
    )
    ap.add_argument(
        "--update",
        action="store_true",
        help="目录已是 git 仓库时,执行 git pull + 递归子模块更新(否则报错)",
    )
    args = ap.parse_args()

    if not os.path.isdir(XCODEDEV):
        os.makedirs(XCODEDEV)
        print(f"创建 {XCODEDEV}")

    if args.profile:
        init_profile(args.profile, args.force, args.update)
    else:
        try:
            choice = prompt_choice()
            init_profile(choice, args.force, args.update)
        except SystemExit:
            raise


if __name__ == "__main__":
    main()

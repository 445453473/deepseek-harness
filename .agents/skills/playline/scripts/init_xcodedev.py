# -*- coding: utf-8 -*-
"""
xcodedev 环境初始化/更新工具。

在 xcodeDev/game/{client,server,local-dev} 下创建并管理多个 git 仓库,
非活动类 profile 统一落到 game 目录（PROFILES 的 dir）。
子模块按 .gitmodules 锁定 commit 递归拉取(--init --recursive)。

profile 划分:
  1 → game-mahjong  玄武麻将游戏
  2 → activity-go   玄武活动

client    URL:  https://git.bianfeng.com/GameAbcTea_mobile/ai_code/ai_xuanwu_client.git
server    URL:  https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamemahjongserver.git
                (活动临时复用,后续替换)
local-dev URL:  https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamelocaldocker_mahjong.git
                (游戏 / 活动均挂同一份本地 docker 仓库,后续替换)

用法:
  # 交互式(从 stdin 读选择)
  py -3 scripts/init_xcodedev.py

  # clone(profile 必须,目录不存在时执行)
  py -3 scripts/init_xcodedev.py --profile game-mahjong
  py -3 scripts/init_xcodedev.py --profile activity-go

  # 已存在目录 → 拒绝(防误覆盖);报错退出码 4
  py -3 scripts/init_xcodedev.py --profile game-mahjong

  # 已有仓库 → pull + 子模块递归更新(--init --recursive)
  py -3 scripts/init_xcodedev.py --profile game-mahjong --update

  # 已存在目录强制 wipe 重 clone
  py -3 scripts/init_xcodedev.py --profile game-mahjong --force

退出码:
  0  - 成功
  1  - 参数错误
  2  - git 命令失败(clone/pull/submodule)
  3  - 用户取消
  4  - 目录冲突(已存在且非 git 仓库,或已有仓库未带 --update/--force)
"""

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
import argparse
import os
import shutil
import stat
import subprocess
import sys


def scrub_git_config_env() -> None:
    """Drop a broken GIT_CONFIG_* override before any git command.

    A count without the matching key makes git exit immediately with
    ``missing config key GIT_CONFIG_KEY_*``. This only edits the current
    process environment. It does not read or write git config files.
    """
    try:
        count = int(os.environ.get("GIT_CONFIG_COUNT", "0") or "0")
    except ValueError:
        count = 0
    broken = "GIT_CONFIG_COUNT" in os.environ and any(
        not os.environ.get("GIT_CONFIG_KEY_%d" % index) for index in range(count)
    )
    if not broken:
        return
    removed = []
    for key in list(os.environ):
        if key == "GIT_CONFIG_COUNT" or key.startswith("GIT_CONFIG_KEY_") or key.startswith("GIT_CONFIG_VALUE_"):
            os.environ.pop(key, None)
            removed.append(key)
    print("[git] 已忽略损坏的环境变量: %s" % ", ".join(removed))


scrub_git_config_env()

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
XCODEDEV = str(workspace_root() / "xcodeDev")

PROFILES = {
    "game-mahjong": {
        "label": "玄武麻将游戏",
        "dir": "game",
        "client": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/ai_xuanwu_client.git",
        "server": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamemahjongserver.git",
        "local-dev": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamelocaldocker_mahjong.git",
    },
    "activity-go": {
        "label": "玄武活动",
        "dir": "game",
        "client": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/ai_xuanwu_client.git",
        "server": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamemahjongserver.git",
        "local-dev": "https://git.bianfeng.com/GameAbcTea_mobile/ai_code/gamelocaldocker_mahjong.git",
    },
    "game-zipai": {
        "label": "字牌（外部 code_root，不 clone）",
        "external": True,
        "client": None,
        "server": None,
        "local-dev": None,
    },
}


def run(cmd, cwd=None):
    """Run a subprocess, stream output, abort on failure."""
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    lines = []
    for line in proc.stdout:
        lines.append(line)
        print(line, end="", flush=True)
    returncode = proc.wait()
    if returncode != 0:
        print(f"  ⛔ 命令失败 (exit {returncode}): {' '.join(cmd)}")
        sys.exit(2)
    return subprocess.CompletedProcess(cmd, returncode, "".join(lines))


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
    marker = os.path.join(path, ".git")
    if not os.path.exists(marker):
        return False
    result = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0 or os.path.normcase(os.path.realpath(result.stdout.strip())) != os.path.normcase(os.path.realpath(path)):
        return False
    head = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=path,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return head.returncode == 0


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
            def remove_readonly(func, path, exc):
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
                func(path)
            shutil.rmtree(dest, onerror=remove_readonly)
    os.makedirs(dest, exist_ok=True)


def current_branch(repo: str) -> str:
    return run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo).stdout.strip()


def remote_head_branch(repo: str) -> str:
    """远端默认分支只读 origin/HEAD，不在 profile 里写死分支名。"""
    proc = subprocess.run(
        ["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"],
        cwd=repo,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if proc.returncode != 0:
        run(["git", "fetch", "origin"], cwd=repo)
        run(["git", "remote", "set-head", "origin", "--auto"], cwd=repo)
        proc = run(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], cwd=repo)
    name = proc.stdout.strip()
    if name.startswith("origin/"):
        name = name[len("origin/"):]
    if not name:
        print(f"  ⛔ 读不到远端默认分支: {repo}")
        sys.exit(2)
    return name


def worktree_dirty(repo: str, allowed_repositories=()) -> bool:
    proc = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all", "-z"],
        cwd=repo,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if proc.returncode:
        print(f"  ⛔ 无法检查工作区: {repo}\n{proc.stdout}")
        sys.exit(2)
    allowed = {str(p).replace("\\", "/").strip("/") for p in allowed_repositories}
    entries = (proc.stdout or "").split("\0")
    for entry in entries:
        if not entry:
            continue
        status, path = entry[:2], entry[3:].replace("\\", "/").rstrip("/")
        if status == "??" and any(path == p or path.startswith(p + "/") for p in allowed):
            continue
        if status == " M" and path in allowed:
            continue
        return True
    return False


def check_worktrees(repo: str, config: dict) -> None:
    pins = config.get("submodules") or {}
    nested = config.get("repositories") or {}
    allowed = set(pins) | set(nested)
    if worktree_dirty(repo, allowed):
        print(f"  ⛔ 工作区有未提交改动，不切换、不拉取: {repo}")
        sys.exit(2)
    for path in allowed:
        dest = os.path.join(repo, str(path).replace("/", os.sep))
        if is_git_repo(dest):
            child = nested.get(path) or {}
            child_pins = {str(p)[len(str(path)) + 1:]: ref for p, ref in pins.items()
                          if str(p).startswith(str(path) + "/")}
            child_config = {"submodules": child_pins, **child}
            check_worktrees(dest, child_config)


def checkout_ref(repo: str, ref: str, allowed_repositories=()) -> None:
    """把仓库切到指定分支、标签或提交。有未提交改动则停。"""
    ref = (ref or "").strip()
    if not ref:
        print(f"  ⛔ 版本号为空: {repo}")
        sys.exit(2)
    if worktree_dirty(repo, allowed_repositories):
        print(f"  ⛔ 工作区有未提交改动，不切换、不拉取: {repo}")
        sys.exit(2)
    run(["git", "fetch", "origin", "--tags"], cwd=repo)
    if _ref_kind(repo, ref) == "branch":
        if current_branch(repo) != ref:
            run(["git", "checkout", "-B", ref, "origin/" + ref], cwd=repo)
        git_pull(repo, ref)
        print(f"  ✓ 分支 {ref}")
        return
    want = run(["git", "rev-parse", ref + "^{commit}"], cwd=repo).stdout.strip()
    have = run(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()
    if have != want:
        run(["git", "checkout", "--detach", want], cwd=repo)
    print(f"  ✓ 提交 {want[:12]}")


def _ref_kind(repo: str, ref: str) -> str:
    branch = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", "refs/remotes/origin/" + ref],
        cwd=repo,
    )
    if branch.returncode == 0:
        return "branch"
    pinned = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", ref + "^{commit}"],
        cwd=repo,
    )
    if pinned.returncode == 0:
        return "commit"
    print(f"  ⛔ 远端没有这个版本: {ref}")
    sys.exit(2)


def align_branch(repo: str) -> None:
    """未指定版本时，对齐该仓库 origin/HEAD。不在 profile 里写死分支名。"""
    current = current_branch(repo)
    target = remote_head_branch(repo)
    if current == target:
        print(f"  ✓ 分支 {current}")
        return
    print(f"  ⚠️ 当前分支 {current}，远端默认分支 {target}")
    checkout_ref(repo, target)


def versions_file() -> str:
    return os.path.join(ROOT, "profiles", "xcode_versions.yaml")


def load_versions() -> dict:
    path = versions_file()
    if not os.path.isfile(path):
        print(f"  ⛔ 版本清单不存在: {path}")
        sys.exit(1)
    import yaml
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        print(f"  ⛔ 版本清单不是对象: {path}")
        sys.exit(1)
    return data


def apply_submodule_versions(repo: str, pins) -> None:
    if not isinstance(pins, dict) or not pins:
        return
    git_submodule_update(repo)
    for path, ref in pins.items():
        dest = os.path.join(repo, str(path).replace("/", os.sep))
        print(f"  子模块 {path}")
        if not is_git_repo(dest):
            print(f"  ⛔ 子模块不存在: {dest}")
            sys.exit(2)
        children = [str(p)[len(str(path)) + 1:] for p in pins if str(p).startswith(str(path) + "/")]
        checkout_ref(dest, str(ref), children)


def apply_repositories(repo: str, repositories, force: bool, update: bool) -> None:
    if not isinstance(repositories, dict):
        return
    for path, config in repositories.items():
        if not isinstance(config, dict) or not config.get("url") or not config.get("ref"):
            print(f"  ⛔ 仓库配置缺少 url 或 ref: {path}")
            sys.exit(1)
        dest = os.path.realpath(os.path.join(repo, str(path)))
        if os.path.commonpath([os.path.realpath(repo), dest]) != os.path.realpath(repo) or dest == os.path.realpath(repo):
            print(f"  ⛔ 仓库路径超出父目录: {path}")
            sys.exit(1)
        print(f"  仓库 {path}")
        if not is_git_repo(dest):
            ensure_clone_dest(dest, force)
            git_clone(str(config["url"]), dest)
        checkout_ref(dest, str(config["ref"]), (config.get("submodules") or {}).keys())
        git_submodule_update(dest)
        apply_submodule_versions(dest, config.get("submodules") or {})


def git_clone(url: str, dest: str) -> None:
    print(f"  ↓ git clone --recurse-submodules {url}")
    run(["git", "clone", "--progress", "--recurse-submodules", url, dest])


def git_pull(repo: str, branch: str = "") -> None:
    cmd = ["git", "pull", "--rebase"]
    if branch:
        cmd.extend(["origin", branch])
    print(f"  ↓ {' '.join(cmd)}")
    run(cmd, cwd=repo)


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
    role_pin = load_versions().get(role) or {}
    if isinstance(role_pin, dict):
        url = str(role_pin.get("url") or url)
    if is_git_repo(dest):
        ref = str(role_pin.get("ref") or "").strip() if isinstance(role_pin, dict) else ""
        if ref:
            checkout_ref(dest, ref, set(role_pin.get("submodules") or {}) | set(role_pin.get("repositories") or {}))
        else:
            align_branch(dest)
        if update or (isinstance(role_pin, dict) and role_pin.get("submodules")):
            git_submodule_update(dest)
            if isinstance(role_pin, dict):
                apply_submodule_versions(dest, role_pin.get("submodules") or {})
        if not update:
            apply_repositories(dest, role_pin.get("repositories") or {}, force, update)
            print(f"  ✓ 分支已对齐: {dest}")
            return
        if not ref:
            git_pull(dest)
        apply_repositories(dest, role_pin.get("repositories") or {}, force, update)
        print(f"  ✓ {dest}")
        return

    ensure_clone_dest(dest, force)
    git_clone(url, dest)
    role_pin = load_versions().get(role) or {}
    ref = str(role_pin.get("ref") or "").strip() if isinstance(role_pin, dict) else ""
    if ref:
        checkout_ref(dest, ref)
    git_submodule_update(dest)
    if isinstance(role_pin, dict):
        apply_submodule_versions(dest, role_pin.get("submodules") or {})
        apply_repositories(dest, role_pin.get("repositories") or {}, force, update)
    print(f"  ✓ {dest}")


ROLES = ("client", "server", "local-dev")


def init_profile(profile_key: str, force: bool, update: bool) -> None:
    if profile_key not in PROFILES:
        print(f"⛔ 未知 profile: {profile_key} (可选: {', '.join(PROFILES)})")
        sys.exit(1)
    cfg = PROFILES[profile_key]
    base = os.path.join(XCODEDEV, cfg.get("dir") or profile_key)
    if cfg.get("external"):
        print(f"\n=== {cfg['label']} ({profile_key}) ===")
        print("   外部 code_root 已存在，跳过 clone/更新")
        return
    verb = "更新" if update else "初始化"
    print(f"\n=== {verb} {cfg['label']} ({profile_key}) ===")
    print(f"   根目录: {base}")

    # 修改任何仓库之前先检查所有已有工作区，避免更新到一半才发现本地改动。
    for role in ROLES:
        dest = os.path.join(base, role)
        if is_git_repo(dest):
            check_worktrees(dest, load_versions().get(role) or {})

    for role in ROLES:
        url = cfg.get(role)
        if not url:
            continue
        fetch_role(role, url, os.path.join(base, role), force, update)

    print(f"\n✅ {cfg['label']} 完成: {base}")


def require_config_confirmation() -> None:
    """ready-host must ask the user before this clone runs."""
    import hashlib
    from pathlib import Path

    workspace = workspace_root()
    config = workspace / "req" / "xc_spce_info.json"
    marker = workspace / "run" / ".xc-init-config-confirmed"
    if not config.is_file() or not marker.is_file():
        print("⛔ 当前配置尚未确认。先运行 tool-common-seed-workspace.py，询问用户配置是否已修改，确认后再加 --config-confirmed。")
        sys.exit(3)
    digest = hashlib.sha256(config.read_bytes()).hexdigest()
    if marker.read_text(encoding="utf-8").strip() != digest:
        print("⛔ req/xc_spce_info.json 在确认后又有改动。重新询问用户，确认后再继续。")
        sys.exit(3)
    del Path


def main():
    require_config_confirmation()
    ap = argparse.ArgumentParser(description="xcodedev 环境初始化/更新")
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

    versions = load_versions()
    for role in ROLES:
        config = versions.get(role)
        if not isinstance(config, dict) or not str(config.get("url") or "").strip():
            print(f"  ⛔ 版本清单缺少仓库地址: {role}")
            sys.exit(1)
    base = os.path.join(XCODEDEV, "game")
    for role in ROLES:
        dest = os.path.join(base, role)
        if is_git_repo(dest):
            check_worktrees(dest, versions[role])
    for role in ROLES:
        fetch_role(role, versions[role]["url"], os.path.join(base, role), args.force, args.update)
    print(f"\n✅ 本地环境已就绪: {base}")


if __name__ == "__main__":
    main()

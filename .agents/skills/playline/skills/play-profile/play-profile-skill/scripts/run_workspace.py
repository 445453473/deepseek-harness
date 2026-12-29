# -*- coding: utf-8 -*-
"""为一轮流程准备独立目录：playline worktree，以及其下的 xcodeDev worktree。

子模块（如 client/assets/node_modules）随对应仓库再开 worktree。
cocoscli 的 node_modules / cdp-cli build / CocosMCP dist 不入库：主检出已有则链接，没有则在运行目录安装并构建。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

NESTED = (
    "xcodeDev/game/server",
    "xcodeDev/game/client",
    "xcodeDev/game/local-dev",
    "xcodeDev/activity-go/server",
    "xcodeDev/activity-go/client",
)

# git 不跟踪。install_cocoscli.py 靠这些判断副本是否就绪。
COCOSCLI_ARTIFACTS = (
    "node_modules",
    "deps/cdp-cli/node_modules",
    "deps/cdp-cli/build",
    "deps/CocosMCP/node_modules",
    "deps/CocosMCP/dist",
)


class WorkspaceError(Exception):
    pass


def allocate_ports(used_bases) -> tuple[int, int]:
    used = {int(item) for item in used_bases}
    base = 5100
    while base in used:
        base += 10
    return base, 10800 + (base - 5100)


def retarget_stacks(stacks: dict, token: str, mock_base: int, logic_base: int) -> dict:
    out = {}
    for index, (name, cfg) in enumerate(stacks.items()):
        if not isinstance(cfg, dict):
            continue
        item = dict(cfg)
        project = str(item.get("project") or name)
        item["project"] = "%s-%s" % (project, token)
        item["mock_port"] = mock_base + index
        item["logic_port"] = logic_base + index
        out[name] = item
    return out


def create_run_workspace(source: Path, dest: Path, branch: str) -> tuple[list[tuple[Path, Path]], list[str]]:
    """返回 (已建 worktree, 嵌套相对路径)。失败时收回已建的 worktree。"""
    source = Path(source)
    dest = Path(dest)
    if not (source / ".git").exists():
        raise WorkspaceError("源目录不是 git 仓库：%s" % source)
    if dest.exists():
        raise WorkspaceError("运行目录已存在：%s" % dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    created: list[tuple[Path, Path]] = []
    try:
        _git(source, "worktree", "add", "-b", branch, str(dest), "HEAD")
        created.append((source, dest))
        linked = []
        for rel in NESTED:
            nested = source / rel
            if not (nested / ".git").exists():
                continue
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            _git(nested, "worktree", "add", "-b", branch, str(target), "HEAD")
            created.append((nested, target))
            linked.append(rel)
            for sub in _attach_submodules(nested, target, branch, created):
                linked.append("%s/%s" % (rel, sub))
            if rel == "xcodeDev/game/client":
                materialize_cocoscli(nested, target)
        return created, linked
    except Exception:
        remove_run_workspace(created)
        raise


def _attach_submodules(source: Path, dest: Path, branch: str, created: list[tuple[Path, Path]]) -> list[str]:
    """把 dest 里已登记、且 source 已初始化的子模块检出到源子模块当前 HEAD。"""
    linked = []
    for rel in _gitlinks(dest):
        sub_src = source / rel
        if not (sub_src / ".git").exists():
            continue
        sub_dst = dest / rel
        _clear_placeholder(sub_dst)
        _git(sub_src, "worktree", "add", "-b", branch, str(sub_dst), "HEAD")
        created.append((sub_src, sub_dst))
        linked.append(rel)
        for child in _attach_submodules(sub_src, sub_dst, branch, created):
            linked.append("%s/%s" % (rel, child))
    return linked


def materialize_cocoscli(source_client: Path, dest_client: Path, npm=None) -> list[str]:
    """运行目录里的 cocoscli 副本补上 git 忽略的产物。返回本次补上的相对路径。"""
    src = source_client / "cocos_tools" / "cocoscli"
    dst = dest_client / "cocos_tools" / "cocoscli"
    if not (dst / "package.json").is_file():
        return []
    missing = [rel for rel in COCOSCLI_ARTIFACTS if not _present(dst / rel)]
    if not missing:
        return []
    if all(_present(src / rel) for rel in missing):
        for rel in missing:
            _link_tree(src / rel, dst / rel)
            print("[workspace] 链接 cocoscli 产物 %s" % rel, flush=True)
        return missing
    run = npm or _run_npm
    if not _present(dst / "node_modules"):
        run(dst, ["install"])
    if not _present(dst / "dist" / "index.js"):
        run(dst, ["run", "build"])
    if not _present(dst / "deps" / "cdp-cli" / "build" / "index.js") or not _present(dst / "deps" / "CocosMCP" / "dist"):
        run(dst, ["run", "build:deps"])
    still = [rel for rel in COCOSCLI_ARTIFACTS if not _present(dst / rel)]
    if still or not (dst / "dist" / "index.js").is_file():
        raise WorkspaceError("cocoscli 副本产物仍缺失：%s" % ", ".join(still or ["dist/index.js"]))
    print("[workspace] 已在运行目录安装并构建 cocoscli 产物", flush=True)
    return missing


def _gitlinks(repo: Path) -> list[str]:
    completed = _git(repo, "ls-files", "-s")
    found = []
    for line in completed.stdout.splitlines():
        if "\t" not in line:
            continue
        meta, rel = line.split("\t", 1)
        bits = meta.split()
        if len(bits) >= 3 and bits[0] == "160000" and rel.strip():
            found.append(rel.strip())
    return found


def _clear_placeholder(path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    if path.is_symlink() or (path / ".git").exists():
        raise WorkspaceError("子模块目标已存在：%s" % path)
    shutil.rmtree(path)


def _present(path: Path) -> bool:
    if path.is_symlink():
        return path.exists()
    if not path.exists():
        return False
    if path.is_dir():
        return any(path.iterdir())
    return True


def _link_tree(src: Path, dst: Path) -> None:
    if dst.is_symlink() or dst.exists():
        if dst.is_dir() and not dst.is_symlink():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        dst.symlink_to(src.resolve(), target_is_directory=src.is_dir())
    except OSError:
        if src.is_dir():
            shutil.copytree(src, dst, symlinks=True)
        else:
            shutil.copy2(src, dst)


def _run_npm(cwd: Path, args: list[str]) -> None:
    npm = shutil.which("npm")
    if not npm:
        raise WorkspaceError("找不到 npm，无法补齐 cocoscli 产物")
    print("[workspace] cocoscli npm %s" % " ".join(args), flush=True)
    completed = subprocess.run([npm, *args], cwd=str(cwd), check=False)
    if completed.returncode != 0:
        raise WorkspaceError("cocoscli npm %s 失败，退出码 %s" % (" ".join(args), completed.returncode))


def remove_run_workspace(created: list[tuple[Path, Path]]) -> None:
    for repo, path in reversed(created):
        if path.exists() or (repo / ".git").exists():
            _git(repo, "worktree", "remove", "--force", str(path), check=False)
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)


def pin_identity(source: Path, dest: Path, module: str) -> None:
    spec_rel = Path("req/xc_spce_info.json")
    spec = dest / spec_rel
    if not spec.is_file():
        origin = source / spec_rel
        if not origin.is_file():
            raise WorkspaceError("缺少身份文件：%s" % origin)
        spec.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origin, spec)
    data = json.loads(spec.read_text(encoding="utf-8"))
    data["game_id"] = module
    spec.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def isolate_local_dev(dest: Path, token: str, mock_base: int, logic_base: int) -> None:
    local_dev = dest / "xcodeDev/game/local-dev"
    scripts = local_dev / "scripts"
    if not (scripts / "_common.py").is_file():
        return
    stacks = _load_stacks(scripts)
    stacks = retarget_stacks(stacks, token, mock_base, logic_base)
    (local_dev / "stacks.json").write_text(
        json.dumps(stacks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    for cfg in stacks.values():
        env_file = local_dev / str(cfg.get("env_file") or "")
        if env_file.is_file():
            _rewrite_env_ports(env_file, cfg)


def _load_stacks(scripts: Path) -> dict:
    probe = (
        "import json,_common; print(json.dumps(_common.STACKS))"
    )
    completed = subprocess.run(
        [sys.executable, "-c", probe],
        cwd=str(scripts),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode != 0:
        raise WorkspaceError((completed.stderr or "读 local-dev stack 失败").strip())
    data = json.loads(completed.stdout)
    if not isinstance(data, dict):
        raise WorkspaceError("local-dev stack 不是对象")
    return data


def _rewrite_env_ports(path: Path, cfg: dict) -> None:
    wanted = {
        "MOCK_PUBLISH_PORT": str(cfg["mock_port"]),
        "LOGIC_HOST_PUBLISH_PORT": str(cfg["logic_port"]),
        "COMPOSE_PROJECT_NAME": str(cfg["project"]),
    }
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    seen = set()
    out = []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line and not line.strip().startswith("#") else ""
        if key in wanted:
            out.append("%s=%s" % (key, wanted[key]))
            seen.add(key)
        else:
            out.append(line)
    for key, value in wanted.items():
        if key not in seen:
            out.append("%s=%s" % (key, value))
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def _git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if check and completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "git 失败").strip()
        raise WorkspaceError(detail)
    return completed

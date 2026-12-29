# -*- coding: utf-8 -*-
"""FormatAdapter：game_format 仓库拉取、缓存、锁与凭据。"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from core import artifacts, paths

SCHEMA = "xflow-source-format"
PARSER_VERSION = "1"
DEFAULT_URL = "https://git.bianfeng.com/x-lab/x-one/tf-replay/game_format.git"
DEFAULT_REF = "main"
VENDORED_COMMIT = "961a240b1acfb46d8234888a7268e4bba2717238"
REQUIRED_FILES = {
    "proto": "mahjong/scenario.proto",
    "enums": "mahjong/scenario_enums.proto",
    "tiles": "mahjong/tiles.yaml",
}


class FormatError(RuntimeError):
    pass


class FormatAuthMissing(FormatError):
    pass


def _config_paths() -> list[Path]:
    return [paths.local_format_config(), paths.GLOBAL_FORMAT_CONFIG]


def load_credentials() -> dict[str, str] | None:
    """env → 仓库本地 → 用户级；只返回存在的第一份。"""
    env_user = os.environ.get("GAME_FORMAT_GIT_USER", "").strip()
    env_token = os.environ.get("GAME_FORMAT_GIT_TOKEN", "").strip()
    if env_user and env_token:
        return {"url": DEFAULT_URL, "username": env_user, "token": env_token, "origin": "env"}
    for path in _config_paths():
        if not path.is_file():
            continue
        doc = artifacts.read_yaml(path) or {}
        user = str(doc.get("username") or "").strip()
        token = str(doc.get("token") or "").strip()
        if user and token:
            return {
                "url": str(doc.get("url") or DEFAULT_URL),
                "username": user,
                "token": token,
                "origin": str(path.relative_to(paths.ROOT)) if path.is_relative_to(paths.ROOT) else str(path),
            }
    return None


def _redact(text: str, token: str | None) -> str:
    if token:
        return str(text).replace(token, "***")
    return str(text)


def _write_askpass(directory: Path) -> Path:
    script = directory / "askpass.sh"
    script.write_text(
        "#!/bin/sh\n"
        'case "$1" in\n'
        '  *Username*) echo "$GIT_AUTH_USER" ;;\n'
        '  *) echo "$GIT_AUTH_TOKEN" ;;\n'
        "esac\n",
        encoding="utf-8",
    )
    script.chmod(0o700)
    return script


def _git(args: list[str], *, cwd: Path | None = None, creds: dict[str, str] | None = None,
         timeout: int = 120) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    tmpdir: tempfile.TemporaryDirectory | None = None
    if creds:
        tmpdir = tempfile.TemporaryDirectory(prefix="xc-test-git-")
        askpass = _write_askpass(Path(tmpdir.name))
        env.update({
            "GIT_ASKPASS": str(askpass),
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_AUTH_USER": creds["username"],
            "GIT_AUTH_TOKEN": creds["token"],
        })
    env.setdefault("GIT_SSH_COMMAND", os.environ.get("GIT_SSH_COMMAND", "ssh -o BatchMode=yes"))
    try:
        return subprocess.run(args, cwd=str(cwd) if cwd else None, env=env,
                              capture_output=True, text=True, timeout=timeout)
    finally:
        if tmpdir is not None:
            tmpdir.cleanup()


def _run_git(args: list[str], *, cwd: Path | None = None, creds: dict[str, str] | None = None,
             timeout: int = 120) -> str:
    proc = _git(args, cwd=cwd, creds=creds, timeout=timeout)
    if proc.returncode != 0:
        token = creds["token"] if creds else None
        raise FormatError("git %s 失败: %s" % (args[0], _redact((proc.stderr or proc.stdout).strip()[-800:], token)))
    return (proc.stdout or "").strip()


def _cache_complete(directory: Path) -> bool:
    return all((directory / rel).is_file() for rel in REQUIRED_FILES.values())


def _cache_files(directory: Path) -> dict[str, Any]:
    files = {}
    for key, rel in REQUIRED_FILES.items():
        files[key] = rel
    extra = sorted(directory.glob("mahjong/scenario_*_enums.proto"))
    return {"files": files, "extra_enums": [str(p.relative_to(directory)) for p in extra]}


def _copy_tree(src: Path, dst: Path) -> None:
    for rel in REQUIRED_FILES.values():
        source = src / rel
        if not source.is_file():
            raise FormatError("format 源缺少文件: %s" % source)
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    for source in src.glob("mahjong/scenario_*_enums.proto"):
        target = dst / source.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def _seed_from_local(seed: Path, commit: str) -> Path:
    dst = paths.format_cache_dir(commit)
    dst.mkdir(parents=True, exist_ok=True)
    _copy_tree(seed, dst)
    return dst


def _clone_commit(url: str, ref: str, commit: str | None, creds: dict[str, str]) -> tuple[str, Path]:
    paths.FORMAT_CACHE.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="game_format_", dir=str(paths.FORMAT_CACHE)))
    repo = tmp / "repo"
    try:
        clone_args = ["git", "clone", "--filter=blob:none", "--no-checkout", url, str(repo)]
        proc = _git(clone_args, creds=creds)
        if proc.returncode != 0:
            # 服务端不支持 filter 时退回 --depth 1
            shutil.rmtree(repo, ignore_errors=True)
            proc = _git(["git", "clone", "--depth", "1", "--branch", ref, url, str(repo)], creds=creds)
            if proc.returncode != 0:
                token = creds["token"]
                raise FormatError("format 拉取失败: %s" % _redact((proc.stderr or "").strip()[-800:], token))
        target_commit = commit or _run_git(["git", "rev-parse", "HEAD"], cwd=repo, creds=creds)
        _run_git(["git", "fetch", "--depth", "1", "origin", target_commit], cwd=repo, creds=creds)
        _run_git(["git", "checkout", "--detach", target_commit], cwd=repo, creds=creds)
        cached = paths.format_cache_dir(target_commit)
        cached.mkdir(parents=True, exist_ok=True)
        _copy_tree(repo, cached)
        return target_commit, cached
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def ensure_commit(commit: str | None = None, *, seed: Path | None = None,
                  url: str = DEFAULT_URL, ref: str = DEFAULT_REF) -> tuple[str, Path]:
    """返回 (commit, cache_dir)；缓存命中不做任何网络访问。"""
    seed = seed or paths.env_format_seed()
    if not seed and (commit is None or commit == VENDORED_COMMIT):
        vendored = paths.VENDORED_FORMAT
        if _cache_complete(vendored):
            return VENDORED_COMMIT, vendored
    if commit:
        cached = paths.format_cache_dir(commit)
        if _cache_complete(cached):
            return commit, cached
    if seed:
        if not seed.is_dir():
            raise FormatError("format seed 目录不存在: %s" % seed)
        proc = _git(["git", "rev-parse", "HEAD"], cwd=seed)
        resolved = proc.stdout.strip() if proc.returncode == 0 else (commit or "seed")
        if commit and resolved != "seed" and commit != resolved:
            raise FormatError("format seed HEAD=%s 与 pinned commit=%s 不一致" % (resolved, commit))
        return resolved, _seed_from_local(seed, resolved)
    creds = load_credentials()
    if creds is None:
        raise FormatAuthMissing(
            "format_auth_missing: 未找到 game_format 凭据（env GAME_FORMAT_GIT_USER/TOKEN、"
            "本地 %s 或 ~/.config/playline/game_format.yaml）" % paths.local_format_config()
        )
    resolved, cached = _clone_commit(creds["url"], ref, commit, creds)
    return resolved, cached


def cache_manifest(directory: Path) -> dict[str, Any]:
    files = {}
    sha = {}
    for key, rel in REQUIRED_FILES.items():
        path = directory / rel
        files[key] = rel
        sha[key] = artifacts.sha256_file(path)
    extra = sorted(directory.glob("mahjong/scenario_*_enums.proto"))
    return {
        "files": files,
        "extra_enums": [str(p.relative_to(directory)) for p in extra],
        "sha256": sha,
    }


def sync(module: str, *, commit: str | None = None, seed: Path | None = None,
         write: bool = True) -> dict[str, Any]:
    resolved, cached = ensure_commit(commit, seed=seed)
    manifest = cache_manifest(cached)
    dest = paths.sources_dir(module) / "format"
    if write:
        dest.mkdir(parents=True, exist_ok=True)
        for rel in list(manifest["files"].values()) + manifest["extra_enums"]:
            target = dest / Path(rel).name
            shutil.copyfile(cached / rel, target)
    doc = {
        "schema_version": SCHEMA,
        "status": "ok",
        "repo": DEFAULT_URL,
        "ref": DEFAULT_REF,
        "commit": resolved,
        "files": manifest["files"],
        "extra_enums": manifest["extra_enums"],
        "sha256": manifest["sha256"],
        "cached_at": str(cached.relative_to(paths.ROOT)) if cached.is_relative_to(paths.ROOT) else str(cached),
    }
    if write:
        artifacts.write_yaml(paths.sources_dir(module) / "format.yaml", doc)
    return doc


def tiles_path(module: str) -> Path:
    return paths.sources_dir(module) / "format" / Path(REQUIRED_FILES["tiles"]).name


def proto_path(module: str) -> Path:
    return paths.sources_dir(module) / "format" / Path(REQUIRED_FILES["proto"]).name


def init_config(user: str, token: str, *, url: str = DEFAULT_URL, global_scope: bool = False) -> Path:
    if not user or not token:
        raise FormatError("format init 需要 --user 与 --token")
    path = paths.GLOBAL_FORMAT_CONFIG if global_scope else paths.local_format_config()
    artifacts.write_yaml(path, {"url": url, "username": user, "token": token})
    path.chmod(0o600)
    return path


def status() -> dict[str, Any]:
    creds = load_credentials()
    cached = sorted([p.name for p in paths.FORMAT_CACHE.iterdir() if p.is_dir()]) if paths.FORMAT_CACHE.is_dir() else []
    out: dict[str, Any] = {
        "schema_version": "xflow-format-status",
        "auth": bool(creds),
        "auth_origin": creds["origin"] if creds else "",
        "url": creds["url"] if creds else DEFAULT_URL,
        "ref": DEFAULT_REF,
        "cache_commits": cached[-5:],
        "cache_count": len(cached),
        "seed": str(paths.env_format_seed()) if paths.env_format_seed() else "",
        "reachable": None,
    }
    if creds:
        proc = _git(["git", "ls-remote", "--heads", creds["url"], DEFAULT_REF], creds=creds, timeout=20)
        out["reachable"] = proc.returncode == 0
        if proc.returncode != 0:
            out["error"] = _redact((proc.stderr or "").strip()[-400:], creds["token"])
    elif paths.env_format_seed():
        out["reachable"] = paths.env_format_seed().is_dir() if paths.env_format_seed() else False
    return out


def prune(keep: int = 3) -> list[str]:
    if not paths.FORMAT_CACHE.is_dir():
        return []
    dirs = sorted([p for p in paths.FORMAT_CACHE.iterdir() if p.is_dir()],
                  key=lambda p: p.stat().st_mtime, reverse=True)
    removed = []
    for path in dirs[keep:]:
        shutil.rmtree(path, ignore_errors=True)
        removed.append(path.name)
    return removed


def pinned_commit(module: str) -> str | None:
    cfg_path = paths.module_test_config(module)
    if cfg_path.is_file():
        cfg = artifacts.read_yaml(cfg_path) or {}
        value = str(cfg.get("format", {}).get("commit") or "").strip() if isinstance(cfg.get("format"), dict) else ""
        if value:
            return value
    return None


def input_files(module: str) -> list[Path]:
    """lock 只登记 format 源（cached_at 下的文件），不登记 1-sources/format 副本。"""
    doc_path = paths.sources_dir(module) / "format.yaml"
    doc = artifacts.read_yaml(doc_path) if doc_path.is_file() else {}
    cached = str((doc or {}).get("cached_at") or "")
    if not cached:
        return []
    root = Path(cached) if Path(cached).is_absolute() else paths.resolve_data(cached)
    rels = list(((doc or {}).get("files") or {}).values()) + list((doc or {}).get("extra_enums") or [])
    return [root / rel for rel in rels if (root / rel).is_file()]

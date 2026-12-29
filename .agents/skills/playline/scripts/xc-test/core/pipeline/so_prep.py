# -*- coding: utf-8 -*-
"""2-test-so-prep：按 1-env 的 so_action 调度，复用/编译 SO → replay-table/2-so/。

权威跑测产物只在 `replay-table/2-so/`（读兼容旧 1-so）。
SO 来源唯一：`<module>/land-source/runtime/build_context/`（优先
`server/Logic/<logic>/out/so/lib{game_id}-debug-Logic*.so`，其次同目录
`so-export.json`）。默认尊重 env.status.so_action：skip / copy / compile。
``rebuild=True`` 时强制再编并覆盖 2-so（fixcode 改完 Logic 后用）。
禁止另开 replay-table 编译上下文；回放通道验收归 1-env。
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from core import artifacts, paths


CONTEXT_STAGE = "land-source"
DOCKER_BUILD = (
    paths.ROOT
    / "skills"
    / "land-source"
    / "6-code-analyze-compile-skill"
    / "scripts"
    / "tool-ci-run-docker-build.py"
)


class SoPrepError(RuntimeError):
    pass


def _rel(path: Path) -> str:
    return str(path.relative_to(paths.ROOT)) if path.is_relative_to(paths.ROOT) else str(path)


def series_dirname(series: str) -> str:
    s = str(series or "").strip()
    if not s:
        raise SoPrepError("logic_series 为空")
    return s if s.startswith("game_") else ("game_%s" % s)


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = artifacts.read_yaml(path)
    return data if isinstance(data, dict) else {}


def resolve_identity(module: str, game_id: str | None = None) -> dict[str, str]:
    """从 change.yaml / xc_spce_info.json 解析 game_id、series、profile、code_root。"""
    explicit = str(game_id).strip() if game_id else ""
    change = _load_yaml(paths.CHANGE)
    change_source = "run/change.yaml"
    if not change:
        change = _load_yaml(paths.module_dir(module) / "change.yaml")
        change_source = "run/%s/change.yaml" % module
    gi = change.get("game_info") or {}
    pi = change.get("project_info") or {}
    profile = str(change.get("project_profile") or "").strip()
    if not profile:
        raise SoPrepError("%s 缺少 project_profile" % change_source)
    declared = str(gi.get("game_id") or "").strip()
    gid = explicit or declared or str(module).strip()
    if str(module).strip() != gid:
        raise SoPrepError(
            "%s game_id=%s 与 --module=%s 不一致；请切换 run/change.yaml 或改 --module"
            % (change_source, gid, module))
    series = str(gi.get("logic_series") or "").strip()
    game = str(gi.get("logic_game") or "").strip()
    code_root = str(pi.get("server_code_root") or "").strip()

    if not series or not game:
        try:
            common = Path(__file__).resolve().parents[3] / "common"
            if str(common) not in sys.path:
                sys.path.insert(0, str(common))
            from game_identity import load_spce
            spce = load_spce()
        except Exception:  # noqa: BLE001
            spce = {}
        server = (spce.get("server") or {}) if isinstance(spce, dict) else {}
        info = (spce.get("game_info") or {}) if isinstance(spce, dict) else {}
        if not series:
            series = str(server.get("logic_series") or info.get("logic_series") or "").strip()
        if not game:
            game = str(server.get("logic_game") or info.get("logic_game") or "").strip()
    if not code_root:
        raw = _load_yaml(paths.PROFILES / profile / "profile.yaml")
        code_root = str(((raw.get("server") or {}).get("code_root")) or "").strip()
    if not code_root:
        raise SoPrepError(
            "无法解析服务端代码根（查 %s 的 project_info.server_code_root，或 profiles/%s/profile.yaml 的 server.code_root）"
            % (change_source, profile)
        )
    if not series:
        raise SoPrepError(
            "无法解析 logic_series（查 %s 或 req/xc_spce_info.json）"
            % change_source
        )
    cr = Path(code_root)
    if not cr.is_absolute():
        cr = paths.resolve_data(cr)
    return {
        "game_id": gid,
        "module": str(module),
        "series": series,
        "game": game,
        "profile": profile,
        "code_root": str(cr.resolve()),
        "series_dir": series_dirname(series),
        "logic_dir": Path(cr).name,
    }


def code_root_series(code_root: Path | str, series_dir: str) -> Path:
    return Path(code_root) / "src" / series_dir


def code_root_ai_model(code_root: Path | str) -> Path:
    return Path(code_root) / "src" / "ai_model"


def ensure_ai_model(code_root: Path | str) -> Path:
    """框架 ai_model 必须已在 code_root；缺失则硬失败。"""
    ai = code_root_ai_model(code_root)
    if not ai.is_dir():
        raise SoPrepError("code_root 缺框架 ai_model（回放宿主）：%s" % ai)
    if not (ai / "scenario").is_dir():
        raise SoPrepError("code_root ai_model 缺 scenario/：%s" % (ai / "scenario"))
    return ai


def ensure_series_in_code_root(
    *,
    code_root: Path | str,
    series_dir: str,
) -> dict[str, Any]:
    """系列树必须已在 code_root/src/game_<series>。缺失则失败。"""
    dest = code_root_series(code_root, series_dir)
    if dest.is_dir():
        return {
            "action": "present",
            "series_path": _rel(dest),
        }
    raise SoPrepError(
        "code_root 缺系列目录 %s：%s\n"
        "服务端源码须已在 code_root/src/%s（如 game_ynmjong）"
        % (series_dir, dest, series_dir)
    )


def ensure_cmake_series(code_root: Path | str, series_dir: str) -> dict[str, Any]:
    """若 CMakeLists.txt 未登记本系列，按既有系列模式补接线（idempotent）。"""
    cmake = Path(code_root) / "CMakeLists.txt"
    if not cmake.is_file():
        raise SoPrepError("缺 CMakeLists.txt: %s" % cmake)
    text = cmake.read_text(encoding="utf-8")
    if series_dir in text:
        return {"action": "present", "cmake": _rel(cmake), "patched": False}

    token = series_dir[len("game_") :].upper() if series_dir.startswith("game_") else series_dir.upper()
    var_dir = "UNIFIED_%s_DIR" % token
    var_common = "UNIFIED_%s_COMMON_GAME_DIR" % token
    var_sources = "UNIFIED_%s_COMMON_GAME_SOURCES" % token

    dir_block = (
        "set(%s ${UNIFIED_SHARED_SRC_DIR}/%s)\n"
        "set(%s ${%s}/common_game)\n"
        % (var_dir, series_dir, var_common, var_dir)
    )
    dir_anchors = list(re.finditer(
        r"^set\(UNIFIED_[A-Z0-9]+_COMMON_GAME_DIR \$\{UNIFIED_[A-Z0-9]+_DIR\}/common_game\)$",
        text,
        re.M,
    ))
    if not dir_anchors:
        raise SoPrepError(
            "CMakeLists.txt 没有已有系列的 COMMON_GAME_DIR 行，无法插入 %s；请用 land-source how-cmake 手工接线"
            % series_dir
        )
    last_dir = dir_anchors[-1]
    text = text[: last_dir.end()] + "\n" + dir_block.rstrip("\n") + text[last_dir.end() :]

    glob_block = (
        "\n# %s/common_game\n"
        "file(GLOB_RECURSE %s\n"
        "    \"${%s}/*.cpp\"\n"
        "    \"${%s}/*.cc\"\n"
        ")\n"
        % (series_dir, var_sources, var_common, var_common)
    )
    ai_glob_marker = "# AI 模型核心（系列无关）"
    if ai_glob_marker not in text:
        raise SoPrepError("CMakeLists.txt 缺 AI 模型 GLOB 锚点，无法插入 %s common 源收集" % series_dir)
    text = text.replace(ai_glob_marker, glob_block + ai_glob_marker, 1)

    branch = (
        "    elseif(series_name STREQUAL \"%s\")\n"
        "        set(series_common_sources   ${%s})\n"
        "        set(series_common_game_dir  \"${%s}\")\n"
        "        set(series_root_dir         \"${%s}\")\n"
        "        set(series_gan_yu_dir       \"\")\n"
        % (series_dir, var_sources, var_common, var_dir)
    )
    else_marker = 'set(series_gan_yu_dir       "")\n    else()'
    else_at = text.rfind(else_marker)
    if else_at < 0:
        raise SoPrepError(
            "CMakeLists.txt 缺系列 elseif 后的 else()，无法插入 %s；请用 land-source how-cmake 手工接线"
            % series_dir
        )
    text = text[:else_at] + 'set(series_gan_yu_dir       "")\n' + branch + "    else()" + text[else_at + len(else_marker) :]

    items = re.search(r"^foreach\(series_candidate IN ITEMS\b.*?\)\s*$", text, re.M | re.S)
    if items is None:
        raise SoPrepError("CMakeLists.txt 缺 ALL_SERIES_DIRS foreach，无法登记 %s" % series_dir)
    items_line = items.group(0)
    quoted = '"${%s}"' % var_dir
    if quoted not in items_line:
        if not items_line.rstrip().endswith(")"):
            raise SoPrepError("CMakeLists.txt 的 foreach 行无法追加 %s" % series_dir)
        stripped = items_line.rstrip()
        text = text.replace(items_line, stripped[:-1].rstrip() + " " + quoted + ")" + items_line[len(stripped):], 1)

    text = text.replace(
        "# 注册存在的系列目录（game_simple / game_scmj / game_gzmj / game_hzmj / game_whmj）",
        "# 注册存在的系列目录（game_simple / game_scmj / game_gzmj / game_hzmj / game_whmj / %s）"
        % series_dir,
        1,
    )

    cmake.write_text(text, encoding="utf-8")
    return {"action": "patched", "cmake": _rel(cmake), "patched": True}


def _sha256_file(path: Path) -> str:
    import hashlib
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_context_root(module: str) -> Path:
    return paths.module_dir(module) / CONTEXT_STAGE / "runtime" / "build_context"


def out_so_dir(module: str, logic_dir: str) -> Path:
    """land-source 构建上下文内 SO 目录。"""
    return (
        build_context_root(module)
        / "server"
        / "Logic"
        / str(logic_dir)
        / "out"
        / "so"
    )


def so_export_stamp(module: str) -> Path:
    return build_context_root(module) / "so-export.json"


def _match_game_debug_so(directory: Path, game_id: str) -> Path | None:
    if not directory.is_dir():
        return None
    prefix = "lib%s-debug-Logic" % game_id
    cands = [
        p for p in directory.iterdir()
        if p.is_file()
        and p.suffix == ".so"
        and (p.name == prefix + ".so" or p.name.startswith(prefix + "."))
    ]
    if not cands:
        return None
    cands.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return cands[0]


def ignored_so_files(module: str, game_id: str, *, logic_dir: str) -> list[str]:
    """out/so 下非本 game_id 的 .so（仅记录告警，不选用）。"""
    directory = out_so_dir(module, logic_dir)
    if not directory.is_dir():
        return []
    prefix = "lib%s-debug-Logic" % game_id
    return sorted(
        _rel(p) for p in directory.iterdir()
        if p.is_file() and p.suffix == ".so"
        and p.name != prefix + ".so" and not p.name.startswith(prefix + ".")
    )


def find_4code_debug_so(module: str, game_id: str, *, logic_dir: str) -> Path | None:
    """只认 land-source/runtime/build_context 下本 game_id 的 debug Logic SO。"""
    found = _match_game_debug_so(out_so_dir(module, logic_dir), game_id)
    if found is not None:
        return found
    stamp = so_export_stamp(module)
    if not stamp.is_file():
        return None
    doc = artifacts.read_json(stamp) or {}
    if str(doc.get("game_id") or "") != str(game_id):
        return None
    raw = str(doc.get("path") or "").strip()
    src = Path(raw) if raw else Path()
    if not src.is_file():
        return None
    expect = str(doc.get("sha256") or "").strip()
    if expect:
        # 并发写缓存时短暂不一致：短重试，避免误判缺 SO
        import time
        ok = False
        for _ in range(5):
            if _sha256_file(src) == expect:
                ok = True
                break
            time.sleep(0.2)
        if not ok:
            return None
    return src


def ensure_out_so_copy(module: str, game_id: str, *, logic_dir: str, src: Path) -> Path:
    """保证匹配 game_id 的 SO 也在 out/so（编译导出常落 local-dev）。"""
    dest_dir = out_so_dir(module, logic_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if dest.resolve() != src.resolve():
        shutil.copy2(src, dest)
    return dest


def compile_via_4code(module: str, game_id: str, *, up: bool = False, round: int = 1) -> None:
    """调 land-source docker 编译；上下文与产物落 land-source/runtime/build_context。"""
    if not DOCKER_BUILD.is_file():
        raise SoPrepError("缺 land-source docker 编译入口: %s" % DOCKER_BUILD)
    module_dir = paths.module_dir(module)
    module_dir.mkdir(parents=True, exist_ok=True)
    (module_dir / CONTEXT_STAGE / "runtime").mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        str(DOCKER_BUILD),
        "--module-dir",
        str(module_dir),
        "--round",
        str(int(round)),
        "--game-id",
        str(game_id),
        "--context-stage",
        CONTEXT_STAGE,
        "--reason",
        "so-prep",
    ]
    if up:
        cmd.append("--up")
    proc = subprocess.run(cmd, cwd=str(paths.ROOT), check=False)
    if proc.returncode != 0:
        raise SoPrepError(
            "land-source docker 编译失败 exit=%s（tool-ci-run-docker-build → compile_server）；"
            "查 %s/%s/runtime/build_rounds/"
            % (proc.returncode, module, CONTEXT_STAGE)
        )


# 兼容旧名
compile_debug_so = compile_via_4code


def _drop_stale_so_manifest(directory: Path) -> None:
    stale = directory / "so-manifest.json"
    if stale.is_file():
        stale.unlink()


def _copy_so(src: Path, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if dest.resolve() != src.resolve():
        shutil.copy2(src, dest)
    _drop_stale_so_manifest(dest_dir)
    return dest


def _clear_game_debug_so(directory: Path, game_id: str, *, keep: Path | None = None) -> list[str]:
    """删掉目录里本 game_id 的旧 debug Logic .so（rebuild 覆盖前清残留）。"""
    if not directory.is_dir():
        return []
    prefix = "lib%s-debug-Logic" % game_id
    keep_res = keep.resolve() if keep is not None else None
    removed: list[str] = []
    for path in list(directory.iterdir()):
        if not path.is_file() or path.suffix != ".so":
            continue
        if path.name != prefix + ".so" and not path.name.startswith(prefix + "."):
            continue
        if keep_res is not None and path.resolve() == keep_res:
            continue
        path.unlink()
        removed.append(_rel(path))
    return removed


def publish_xspec(game_id: str, so_path: Path) -> Path:
    """镜像 debug Logic SO 到 OUTPUT_ROOT 持久目录。"""
    out = paths.so_publish_dir(game_id)
    out.mkdir(parents=True, exist_ok=True)
    _copy_so(so_path, out)
    return out


def prepare_code_root(module: str, game_id: str | None = None) -> dict[str, Any]:
    """解析身份 → 校验 ai_model → 校验系列已在 code_root → 补 CMake 接线。"""
    ident = resolve_identity(module, game_id)
    code_root = Path(ident["code_root"])
    ai = ensure_ai_model(code_root)
    series_info = ensure_series_in_code_root(
        code_root=code_root,
        series_dir=ident["series_dir"],
    )
    cmake_info = ensure_cmake_series(code_root, ident["series_dir"])
    return {
        **ident,
        "ai_model": _rel(ai),
        "series_ensure": series_info,
        "cmake_ensure": cmake_info,
    }


def _env_so_action(module: str) -> str | None:
    doc = artifacts.read_json_or(paths.env_status(module), {}) or {}
    if doc.get("status") != "pass":
        return None
    action = str(doc.get("so_action") or "").strip()
    return action or None


def prepare(
    module: str,
    game_id: str | None = None,
    *,
    compile: bool = True,
    reuse_cache: bool = False,
    rebuild: bool = False,
    publish: bool = False,
    up: bool = False,
    respect_env: bool = True,
) -> dict[str, Any]:
    """按 so_action 调度：skip / copy / compile；默认尊重 1-env。

    ``rebuild=True``：无论是否已有 SO，都强制再编一次并覆盖 2-so
    （fixcode 改完 Logic 后的复验入口）。不可与 ``reuse_cache`` 同开。
    """
    if rebuild and (reuse_cache or not compile):
        raise SoPrepError("--rebuild 不能与 --reuse-cache / --no-compile 同用")
    action = None
    if respect_env and not rebuild:
        action = _env_so_action(module)
        if action == "skip":
            paths.migrate_legacy_so(module)
            prep = prepare_code_root(module, game_id)
            gid = prep["game_id"]
            dest = paths.authority_debug_so(module, gid)
            if dest is None or not dest.is_file():
                raise SoPrepError(
                    "env.so_action=skip 但缺权威 SO：%s；重跑 env 或 so-prep --rebuild"
                    % paths.so_dir(module)
                )
            return {
                "game_id": gid,
                "module": module,
                "code_root": prep["code_root"],
                "series_dir": prep["series_dir"],
                "logic_dir": prep["logic_dir"],
                "series_ensure": prep["series_ensure"],
                "cmake_ensure": prep["cmake_ensure"],
                "ai_model": prep["ai_model"],
                "compile_via": "skip-env-fingerprint",
                "context_stage": CONTEXT_STAGE,
                "compiled": False,
                "rebuild": False,
                "so_action": "skip",
                "cleared_so": [],
                "ignored_so": [],
                "cache_source": _rel(dest),
                "so_path": _rel(dest),
                "publish_dir": "",
                "debug": True,
            }
    prep = prepare_code_root(module, game_id)
    gid = prep["game_id"]
    logic_dir = prep["logic_dir"]
    force_compile = rebuild or action == "compile" or (action is None and compile and not reuse_cache)
    src = None if (rebuild or (action == "compile" and not reuse_cache)) else find_4code_debug_so(
        module, gid, logic_dir=logic_dir
    )
    did_compile = False
    if src is None:
        if reuse_cache or not compile:
            raise SoPrepError(
                "land-source 无本 game_id debug SO：%s 或 %s"
                % (out_so_dir(module, logic_dir), so_export_stamp(module))
            )
        if not force_compile and action == "copy":
            raise SoPrepError(
                "env.so_action=copy 但 land-source 无 SO：%s；改用 so-prep --rebuild"
                % out_so_dir(module, logic_dir)
            )
        compile_via_4code(module, gid, up=up)
        did_compile = True
        src = find_4code_debug_so(module, gid, logic_dir=logic_dir)
        if src is None:
            raise SoPrepError(
                "land-source 编译后仍无 debug SO：查 %s 与 %s"
                % (out_so_dir(module, logic_dir), so_export_stamp(module))
            )
    out_so = ensure_out_so_copy(module, gid, logic_dir=logic_dir, src=src)
    so_authority = paths.so_dir(module)
    cleared: list[str] = []
    if rebuild:
        cleared = _clear_game_debug_so(so_authority, gid)
    dest = _copy_so(out_so, so_authority)
    if rebuild:
        cleared.extend(_clear_game_debug_so(so_authority, gid, keep=dest))
    _drop_stale_so_manifest(paths.module_dir(module) / CONTEXT_STAGE / "runtime")
    ignored = ignored_so_files(module, gid, logic_dir=logic_dir)
    pub = ""
    if publish:
        pub = _rel(publish_xspec(gid, dest))
    resolved_action = "compile" if did_compile else (action or "copy")
    return {
        "game_id": gid,
        "module": module,
        "code_root": prep["code_root"],
        "series_dir": prep["series_dir"],
        "logic_dir": logic_dir,
        "series_ensure": prep["series_ensure"],
        "cmake_ensure": prep["cmake_ensure"],
        "ai_model": prep["ai_model"],
        "compile_via": "land-source/tool-ci-run-docker-build" if did_compile else "reuse-4code-so",
        "context_stage": CONTEXT_STAGE,
        "compiled": did_compile,
        "rebuild": bool(rebuild),
        "so_action": resolved_action,
        "cleared_so": cleared,
        "ignored_so": ignored,
        "cache_source": _rel(out_so),
        "so_path": _rel(dest),
        "publish_dir": pub,
        "debug": True,
    }

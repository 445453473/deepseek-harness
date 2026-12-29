# -*- coding: utf-8 -*-
"""为 gen 侧服务端源码准备模块隔离的 Docker 构建上下文并编译。

- 唯一源码根：--server-code-root（默认取 profile 覆盖后的 code_root）
- 上下文：<module>/<stage>/runtime/build_context/
    land-source 编译与 so-prep 复用均落 land-source/runtime/build_context；
    accept-build 双端验证仍落 accept-build/runtime/build_context。
    server/Logic/<code_root 目录名>  ← 本轮源码
    server/include, server/lib   ← 基线依赖
    local-dev/logic-host         ← Dockerfile 与宿主
- 产物：manifest.json（source_root/source_hash）、build.log、result.json
- --export-so：Logic 编过之后，把镜像内 debug SO 抽到 local-dev/so/compiled/<game_id>/，并写 so-export.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

_BJT = timezone(timedelta(hours=8))

SKIP_DIRS = {".git", "build", "x64", "__pycache__", "node_modules", ".vs"}
# 预装 Logic 编译依赖；业务 Dockerfile 不再 apt-get（见 docker/Dockerfile.gamelogic-ubuntu-base）
DEFAULT_BASE_IMAGE = "harbor.xkdevops.net/library/xcflow/gamelogic-ubuntu-base:22.04"
CONTEXT_STAGES = ("land-source", "replay-table", "accept-build")


def logic_dir_name(server_code_root: Path) -> str:
    name = Path(server_code_root).name.strip()
    if not name or name in {".", ".."}:
        raise SystemExit("[ERR] 无法从源码根解析 Logic 目录名: %s" % server_code_root)
    return name


def logic_so_dir(server_code_root: Path) -> str:
    return "/build/server/Logic/%s/build/bin/Debug" % logic_dir_name(server_code_root)


def context_dir(module_dir: Path, stage: str) -> Path:
    if stage not in CONTEXT_STAGES:
        raise SystemExit("[ERR] 不支持的构建上下文阶段: %s" % stage)
    return Path(module_dir) / stage / "runtime" / "build_context"


def _now() -> str:
    return datetime.now(tz=_BJT).strftime("%Y-%m-%d %H:%M:%S")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def source_hash(root: Path) -> tuple[str, int]:
    """对源码树内 .h/.cpp/.proto/.cc 做内容哈希（按相对路径排序）。"""
    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if Path(name).suffix not in (".h", ".hpp", ".cpp", ".cc", ".proto", ".c"):
                continue
            files.append(Path(dirpath) / name)
    h = hashlib.sha256()
    for path in sorted(files, key=lambda p: str(p).lower()):
        h.update(str(path.relative_to(root)).replace("\\", "/").encode("utf-8"))
        h.update(b"\0")
        h.update(_sha256_file(path).encode("ascii"))
        h.update(b"\n")
    return h.hexdigest(), len(files)


def copytree(src: Path, dst: Path) -> None:
    """建上下文树：优先硬链接（同卷零拷贝），跨卷或失败回退复制。

    staging 只用于构建，不写回；硬链接避免每次复制数百兆依赖。
    """
    src = Path(src)
    dst = Path(dst)
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = Path(root).relative_to(src)
        target = dst / rel
        target.mkdir(parents=True, exist_ok=True)
        for name in files:
            s = Path(root) / name
            t = target / name
            if t.exists():
                continue
            try:
                os.link(s, t)
            except OSError:
                shutil.copy2(s, t)


def build_context(module_dir: Path, server_code_root: Path, local_dev_root: Path,
                  stage: str = "accept-build") -> dict:
    ctx = context_dir(module_dir, stage)
    if ctx.exists():
        shutil.rmtree(ctx)
    server_root = ctx / "server" / "Logic" / logic_dir_name(server_code_root)
    copytree(server_code_root, server_root)

    baseline_server = local_dev_root.parent / "server"
    for name in ("include", "lib"):
        src = baseline_server / name
        if not src.is_dir():
            raise SystemExit("[ERR] 缺基线依赖目录: %s" % src)
        copytree(src, ctx / "server" / name)

    host_src = local_dev_root / "logic-host"
    if not host_src.is_dir():
        raise SystemExit("[ERR] 缺 logic-host: %s" % host_src)
    copytree(host_src, ctx / "local-dev" / "logic-host")

    digest, count = source_hash(server_code_root)
    manifest = {
        "version": 1,
        "created_at": _now(),
        "source_root": str(server_code_root),
        "source_hash": "sha256:" + digest,
        "source_files": count,
        "context_root": str(ctx),
        "local_dev_root": str(local_dev_root),
    }
    (ctx / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


LOGIC_ONLY_DOCKERFILE = """ARG BASE_IMAGE={base_image}
FROM --platform=linux/amd64 ${{BASE_IMAGE}}
ENV DEBIAN_FRONTEND=noninteractive
# 工具链已在 base 镜像；此处只做快速自检，禁止再 apt-get
RUN command -v g++ && command -v cmake && command -v protoc \\
    && test -f /usr/include/openssl/ssl.h \\
    && test -f /usr/include/uuid/uuid.h
WORKDIR /build
COPY server/Logic/{logic_name} /build/server/Logic/{logic_name}
COPY server/include /build/server/include
COPY server/lib /build/server/lib
RUN rm -rf /build/server/include/tools3rd/google \\
    && rm -f /build/server/lib/tools3rd/libprotobuf.so*
RUN cd /build/server/Logic/{logic_name}/src \\
    && find . -name "*.proto" | while read f; do protoc -I. --cpp_out=. "$f"; done
WORKDIR /build/server/Logic/{logic_name}
RUN sed -i "/\\*pout = '\\\\\\\\0';/d" src/mah_frame/base/common_utils.cpp
ARG GAME_ID=10000
ARG GAME_TARGET=simple_server_10000_debug_Logic
RUN mkdir -p build && cd build \\
    && cmake -DBUILD_MODE=Debug -DCMAKE_BUILD_TYPE=Debug \\
         -DCMAKE_CXX_FLAGS="-fpermissive" .. \\
    && cmake --build . --target ${{GAME_TARGET}} -j$(nproc) \\
    && ls -la bin/Debug/
"""


def run_build(ctx: Path, game_id: str, series: str, game: str, out_dir: Path,
              base_image: str, no_cache: bool = False, logic_only: bool = True,
              logic_name: str = "") -> dict:
    tag = "xc-gen-%s-%s:%s" % (game_id, series, _time_key())
    target = "%s_server_%s_debug_Logic" % (game, game_id)
    if logic_only:
        dockerfile = ctx / "Dockerfile.logic"
        if not logic_name:
            raise SystemExit("[ERR] logic-only 构建缺 Logic 目录名")
        dockerfile.write_text(
            LOGIC_ONLY_DOCKERFILE.format(base_image=base_image, logic_name=logic_name),
            encoding="utf-8")
    else:
        dockerfile = ctx / "local-dev" / "logic-host" / "Dockerfile"
    cmd = [
        "docker", "build", "--platform", "linux/amd64",
        "-f", str(dockerfile),
        "-t", tag,
        "--build-arg", "GAME_ID=%s" % game_id,
        "--build-arg", "GAME_TARGET=%s" % target,
        "--build-arg", "GAME_SERIES=game_%s" % series,
        "--build-arg", "BASE_IMAGE=%s" % base_image,
    ]
    if no_cache:
        cmd.append("--no-cache")
    cmd.append(str(ctx))

    start = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    log = (proc.stdout or "") + "\n" + (proc.stderr or "")
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = _time_key()
    (out_dir / ("build-%s.log" % stamp)).write_text(log, encoding="utf-8")
    errors = [ln.strip() for ln in log.splitlines() if "error:" in ln.lower()][:20]
    result = {
        "gate_id": "PREPARE_BUILD_CONTEXT",
        "status": "PASS" if proc.returncode == 0 else "FAIL",
        "exit": proc.returncode,
        "duration_s": round(time.time() - start, 1),
        "image": tag,
        "target": target,
        "context_root": str(ctx),
        "source_root": os.environ.get("XC_SOURCE_ROOT", ""),
        "source_hash": os.environ.get("XC_SOURCE_HASH", ""),
        "errors": errors,
        "log": str(out_dir / ("build-%s.log" % stamp)),
    }
    return result


def _time_key() -> str:
    return datetime.now(tz=_BJT).strftime("%Y%m%d%H%M%S")


def export_logic_so(image: str, game_id: str, local_dev: Path, stamp: Path,
                    source_dir: str) -> Path:
    """从 Logic 镜像抽出 debug SO，写入编译缓存，并留下本轮导出记录。"""
    inspect = subprocess.run(
        ["docker", "image", "inspect", image], capture_output=True, text=True)
    if inspect.returncode != 0:
        raise SystemExit("[ERR] 找不到镜像 %s，无法导出 SO" % image)

    created = subprocess.run(
        ["docker", "create", image], capture_output=True, text=True)
    if created.returncode != 0:
        raise SystemExit("[ERR] 无法从镜像创建临时容器: %s" % (
            (created.stderr or created.stdout).strip()))
    cid = (created.stdout or "").strip()
    tmp = Path(tempfile.mkdtemp(prefix="logic-so-"))
    try:
        copied = subprocess.run(
            ["docker", "cp", "%s:%s/." % (cid, source_dir), str(tmp)],
            capture_output=True, text=True)
        if copied.returncode != 0:
            raise SystemExit("[ERR] 从镜像拷贝 %s 失败: %s" % (
                source_dir, (copied.stderr or copied.stdout).strip()))
        prefix = "lib%s-debug-Logic" % game_id
        matches = [
            path for path in tmp.iterdir()
            if path.is_file() and path.suffix == ".so"
            and (path.name == prefix + ".so" or path.name.startswith(prefix + "."))
        ]
        if not matches:
            raise SystemExit("[ERR] 镜像 %s 里没有 %s*.so" % (source_dir, prefix))
        matches.sort(key=lambda path: (path.stat().st_mtime, len(path.name)), reverse=True)
        src = matches[0]
        dest_dir = local_dev / "so" / "compiled" / str(game_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        # 拷贝 + 哈希 + stamp 同一把锁，避免与 so-prep / 并发编译撕坏缓存
        lock_path = dest_dir / ".so-export.lock"
        lock_fh = open(lock_path, "a+", encoding="utf-8")
        try:
            if sys.platform != "win32":
                import fcntl
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
            shutil.copy2(src, dest)
            digest = _sha256_file(dest)
            stamp.parent.mkdir(parents=True, exist_ok=True)
            stamp.write_text(json.dumps({
                "game_id": str(game_id),
                "image": image,
                "source": source_dir,
                "path": str(dest),
                "sha256": digest,
                "exported_at": _now(),
            }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            _update_so_yaml(local_dev, game_id, dest)
        finally:
            if sys.platform != "win32":
                import fcntl
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
            lock_fh.close()
        print("[export] so -> %s" % dest)
        print("[export] stamp %s" % stamp)
        return dest
    finally:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True)
        shutil.rmtree(tmp, ignore_errors=True)


def _update_so_yaml(local_dev: Path, game_id: str, so_path: Path) -> None:
    scripts = local_dev / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    try:
        import _common as C  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        print("[warn] 无法导入 local-dev _common，跳过 so.yaml: %s" % exc)
        return
    C.update_so_yaml(game_id, str(so_path))


def _publish_runtime(result: dict, args, local_dev: Path) -> None:
    """把完整镜像接到 local-dev 运行时：写 stack 配置、打 tag、导出 .so、更新 so.yaml。"""
    scripts = local_dev / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    try:
        import _common as C  # noqa: PLC0415
    except Exception as exc:  # noqa: BLE001
        print("[warn] 无法导入 local-dev _common，跳过运行时发布: %s" % exc)
        return
    game_name = "%s_server" % args.game
    try:
        stack = C.resolve_stack(None, game_name)
    except SystemExit:
        print("[warn] 未知 stack（game=%s），跳过运行时发布" % game_name)
        return
    target = "%s_%s_debug_Logic" % (game_name, args.game_id)
    C.save_state({"game_id": args.game_id, "game_name": game_name,
                  "series": args.series, "target": target}, stack)
    compose_image = C.logic_host_image(stack)
    subprocess.run(["docker", "tag", result["image"], compose_image], check=False)
    print("[runtime] image %s -> %s" % (result["image"], compose_image))
    so_path, err = C.export_built_logic_so(args.game_id, stack)
    if err:
        print("[warn] 导出 .so 失败: %s" % err)
        return
    C.update_so_yaml(args.game_id, so_path)
    print("[runtime] so -> %s (so.yaml 已更新)" % so_path)


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="准备 gen 服务端 Docker 构建上下文并编译")
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--server-code-root", required=True)
    ap.add_argument("--local-dev-root", required=True)
    ap.add_argument("--game-id", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--base-image", default=DEFAULT_BASE_IMAGE)
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--skip-build", action="store_true", help="只准备上下文，不编译")
    ap.add_argument("--full-image", action="store_true",
                    help="构建完整 logic-host 镜像（默认只编 Logic .so）")
    ap.add_argument("--context-stage", choices=CONTEXT_STAGES, default="accept-build",
                    help="构建上下文落点阶段；so-prep / land-source 编译用 land-source")
    ap.add_argument("--export-so", action="store_true",
                    help="编译成功后把 debug Logic SO 导出到 local-dev/so/compiled/<game_id>/")
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir).resolve()
    server_root = Path(args.server_code_root).resolve()
    local_dev = Path(args.local_dev_root).resolve()
    if not server_root.is_dir():
        print("[ERR] 源码根不存在: %s" % server_root, file=sys.stderr)
        return 2

    out_dir = context_dir(module_dir, args.context_stage)
    print("[ctx] 准备构建上下文（source=%s stage=%s）" % (server_root, args.context_stage))
    manifest = build_context(module_dir, server_root, local_dev, args.context_stage)
    print("[ctx] source_hash=%s files=%d" % (manifest["source_hash"], manifest["source_files"]))
    print("[ctx] context=%s" % manifest["context_root"])

    if args.skip_build:
        print("[ctx] skip-build，仅生成上下文")
        return 0

    os.environ["XC_SOURCE_ROOT"] = manifest["source_root"]
    os.environ["XC_SOURCE_HASH"] = manifest["source_hash"]
    print("[build] docker build 开始（首次较慢）...")
    result = run_build(Path(manifest["context_root"]), args.game_id, args.series,
                       args.game, out_dir, args.base_image, args.no_cache,
                       logic_only=not args.full_image,
                       logic_name=logic_dir_name(server_root))
    if result["status"] == "PASS" and args.full_image:
        _publish_runtime(result, args, local_dev)
    if result["status"] == "PASS" and args.export_so:
        source_dir = "/app/so" if args.full_image else logic_so_dir(server_root)
        export_logic_so(result["image"], args.game_id, local_dev,
                        out_dir / "so-export.json", source_dir)
    (out_dir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    for err in result["errors"]:
        print("  ERROR %s" % err[:240])
    print("[build] status=%s exit=%s image=%s" % (
        result["status"], result["exit"], result["image"]))
    print("READ %s" % (out_dir / "result.json"))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())

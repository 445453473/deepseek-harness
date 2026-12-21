# -*- coding: utf-8 -*-

# @xc.asset id: tool-cc-gen-proto
# @layer: tool
# @stage: code
# @profile: -
# @purpose: 按系统发 pb：Win=protoc.exe；Linux=仓库 ELF；macOS=PATH/brew；不调 bat
# @owners: tools
# @xc.role: generic-engine

"""发布 .pb.h / .pb.cc。用法：

  py -3 tool-cc-gen-proto.py --code-root <code_root>

Windows → lib/tools3rd/protoc.exe（PE）
Linux   → lib/tools3rd/protoc（ELF）；缺则 PATH 中的 protoc
macOS   → 不用仓库 ELF；PATH 中的 protoc（如 Homebrew 安装）
逻辑对齐 tool/gen_proto.bat，不改、不调用该 bat。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def _ensure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if reconf is None:
            continue
        try:
            reconf(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass

GATE_ID = "CC_GEN_PROTO"
PROTOC_REL = Path("lib") / "tools3rd"
_MZ = b"MZ"
_ELF = b"\x7fELF"
_MACHO = (
    b"\xcf\xfa\xed\xfe",
    b"\xce\xfa\xed\xfe",
    b"\xfe\xed\xfa\xcf",
    b"\xfe\xed\xfa\xce",
    b"\xca\xfe\xba\xbe",
)


def _plat(platform: str | None = None) -> str:
    return platform if platform is not None else sys.platform


def is_linux(platform: str | None = None) -> bool:
    return _plat(platform).startswith("linux")


def protoc_name(platform: str | None = None) -> str:
    return "protoc.exe" if _plat(platform) == "win32" else "protoc"


def file_magic(path: Path) -> bytes:
    try:
        return path.read_bytes()[:4]
    except OSError:
        return b""


def is_native_protoc(path: Path, platform: str | None = None) -> bool:
    if not path.is_file():
        return False
    plat = _plat(platform)
    magic = file_magic(path)
    if plat == "win32":
        return magic.startswith(_MZ)
    if plat == "darwin":
        return magic in _MACHO
    if is_linux(plat):
        return magic.startswith(_ELF)
    return False


def bundled_protoc(code_root: Path, platform: str | None = None) -> Path:
    project_root = code_root.resolve().parent.parent
    return project_root / PROTOC_REL / protoc_name(platform)


def path_protoc() -> Path | None:
    found = shutil.which("protoc")
    return Path(found) if found else None


def env_protoc(platform: str | None = None) -> Path | None:
    raw = os.environ.get("PROTOC", "").strip()
    if not raw:
        return None
    candidate = Path(raw)
    return candidate if is_native_protoc(candidate, platform) else None


def resolve_protoc(code_root: Path, platform: str | None = None) -> Path:
    plat = _plat(platform)
    bundled = bundled_protoc(code_root, plat)
    if is_native_protoc(bundled, plat):
        return bundled
    if plat != "win32":
        env = env_protoc(plat)
        if env is not None:
            return env
        which = path_protoc()
        if which is not None and is_native_protoc(which, plat):
            return which
    return bundled


def list_protos(src: Path) -> list[Path]:
    return sorted(p for p in src.rglob("*.proto") if p.is_file())


def filter_protos(protos: list[Path], src: Path, series: str, game: str) -> list[Path]:
    """只保留目标系列/玩法的 proto；frame/ai_model 等公共目录保留。"""
    if not series and not game:
        return protos
    out = []
    for p in protos:
        rel = p.relative_to(src).as_posix()
        parts = rel.split("/")
        # 其他系列整段跳过
        if parts[0].startswith("game_") and series and parts[0] != "game_%s" % series:
            continue
        # 同系列下其他玩法跳过
        if series and len(parts) > 1 and parts[1].endswith("_server") and game:
            want = game if game.endswith("_server") else game + "_server"
            if parts[1] != want and not parts[1].endswith("_" + want):
                continue
        out.append(p)
    return out


def build_cmd(protoc: Path, rel_unix: str) -> list[str]:
    return [
        str(protoc),
        "--proto_path=.",
        "--proto_path=games",
        "--cpp_out=.",
        rel_unix,
    ]


def _run_protoc(cmd: list[str], src: Path, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        cwd=str(src),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8()
    p = argparse.ArgumentParser(description="Compile protobuf via protoc (win/mac/linux)")
    p.add_argument("--code-root", required=True)
    p.add_argument("--timeout", type=int, default=180)
    p.add_argument("--out", default=None)
    p.add_argument("--series", default="")
    p.add_argument("--game", default="")
    args = p.parse_args(argv)

    code_root = Path(args.code_root).resolve()
    src = code_root / "src"
    protoc = resolve_protoc(code_root)
    errors: list[str] = []
    extra_chunks: list[str] = []
    success = 0
    failed = 0

    print("[gen-proto] platform=%s" % sys.platform, flush=True)
    print("[gen-proto] code_root=%s" % code_root, flush=True)
    print("[gen-proto] protoc=%s" % protoc, flush=True)

    if not is_native_protoc(protoc):
        errors.append(
            "⛔ 找不到本机可执行的 protoc: %s\n"
            "   Windows：lib/tools3rd/protoc.exe\n"
            "   Linux：lib/tools3rd/protoc（ELF），或 PATH 中的 protoc\n"
            "   macOS：brew install protobuf（仓库 tools3rd/protoc 是 Linux ELF，不能用）\n"
            "   也可用 PROTOC 环境变量指定可执行文件路径"
            % protoc
        )
        print(errors[-1], flush=True)
    elif not src.is_dir():
        errors.append("⛔ 找不到 src 目录: %s" % src)
        print(errors[-1], flush=True)
    else:
        protos = filter_protos(list_protos(src), src, args.series.strip(), args.game.strip())
        if not protos:
            errors.append("⛔ src 下没有 .proto: %s" % src)
            print(errors[-1], flush=True)
        for proto in protos:
            rel_unix = proto.relative_to(src).as_posix()
            cmd = build_cmd(protoc, rel_unix)
            print("Processing: %s" % proto, flush=True)
            print("CMD: %s" % " ".join(cmd), flush=True)
            try:
                proc = _run_protoc(cmd, src, args.timeout)
            except subprocess.TimeoutExpired:
                failed += 1
                errors.append("⛔ gen_proto 执行超时 (%ss): %s" % (args.timeout, proto))
                print(errors[-1], flush=True)
                continue
            except OSError as exc:
                failed += 1
                errors.append("⛔ gen_proto 无法执行: %s (%s)" % (protoc, exc))
                print(errors[-1], flush=True)
                continue
            extra = ((proc.stdout or "") + (proc.stderr or "")).strip()
            if extra:
                extra_chunks.append(extra)
                print(extra, flush=True)
            if proc.returncode != 0:
                failed += 1
                snippet = extra[-800:] if extra else "(无输出)"
                errors.append(
                    "⛔ gen_proto 执行失败 (rc=%s): %s\n%s"
                    % (proc.returncode, proto, snippet)
                )
                print(errors[-1], flush=True)
            else:
                success += 1
                print("  OK: %s.pb.h / .pb.cc" % proto.with_suffix(""), flush=True)

        print(
            "Done! Total: %d  Success: %d  Failed: %d" % (len(protos), success, failed),
            flush=True,
        )

    result = {
        "gate_id": GATE_ID,
        "status": "FAIL" if errors else "PASS",
        "errors": errors,
        "protoc": str(protoc),
        "code_root": str(code_root),
        "platform": sys.platform,
        "next_action": "fix_task" if errors else "continue",
    }
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 2 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())

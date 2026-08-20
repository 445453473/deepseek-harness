# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-gen-proto
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: tool-ci-gen-proto
# @owners: tools
# @xc.role: generic-engine

"""Run the game workspace's `tool/gen_proto.bat` after logic generation.

Path is dynamic: `{code_root}/tool/gen_proto.bat` (override with `--script`).
Missing script or non-zero exit → hard fail (do not silently skip).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

DEFAULT_REL = Path("tool") / "gen_proto.bat"
GATE_ID = "CI_GEN_PROTO"


def resolve_script(code_root: Path, script: str | None) -> Path:
    if script:
        p = Path(script)
        return p if p.is_absolute() else (code_root / p)
    return code_root / DEFAULT_REL


def _run_script(script: Path, code_root: Path, timeout: int) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["GEN_PROTO_NOPAUSE"] = "1"
    if script.suffix.lower() == ".bat":
        cmd = ["cmd", "/c", "call", str(script)]
    else:
        cmd = [str(script)]
    return subprocess.run(
        cmd,
        cwd=str(code_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        input="\n",
        env=env,
        timeout=timeout,
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Compile protobuf via {code_root}/tool/gen_proto.bat"
    )
    p.add_argument("--code-root", required=True, help="game workspace root (dynamic)")
    p.add_argument(
        "--script",
        default=None,
        help="override script path; default {code_root}/tool/gen_proto.bat",
    )
    p.add_argument("--timeout", type=int, default=180)
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)

    code_root = Path(args.code_root).resolve()
    script = resolve_script(code_root, args.script)
    errors: list[str] = []
    extra_out = ""

    print("[gen-proto] code_root=%s" % code_root, flush=True)
    print("[gen-proto] script=%s" % script, flush=True)

    if not script.is_file():
        errors.append(
            "⛔ 找不到 protobuf 生成脚本: %s\n"
            "   期望路径：{code_root}/tool/gen_proto.bat\n"
            "   请确认该游戏 code_root 是否正确，或在对应目录补上 gen_proto.bat"
            % script
        )
        print(errors[-1], flush=True)
    else:
        try:
            proc = _run_script(script, code_root, args.timeout)
        except subprocess.TimeoutExpired:
            errors.append(
                "⛔ gen_proto 执行超时 (%ss): %s" % (args.timeout, script)
            )
            print(errors[-1], flush=True)
        except OSError as exc:
            errors.append("⛔ gen_proto 无法执行: %s (%s)" % (script, exc))
            print(errors[-1], flush=True)
        else:
            extra_out = ((proc.stdout or "") + (proc.stderr or "")).strip()
            if extra_out:
                print(extra_out, flush=True)
            if proc.returncode != 0:
                snippet = extra_out[-800:] if extra_out else "(无输出)"
                errors.append(
                    "⛔ gen_proto 执行失败 (rc=%s): %s\n%s"
                    % (proc.returncode, script, snippet)
                )
                print(errors[-1], flush=True)

    result = {
        "gate_id": GATE_ID,
        "status": "FAIL" if errors else "PASS",
        "errors": errors,
        "script": str(script),
        "code_root": str(code_root),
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

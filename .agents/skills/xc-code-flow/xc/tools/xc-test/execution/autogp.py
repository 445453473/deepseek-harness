# -*- coding: utf-8 -*-
"""AutogpBackend：Docker + logic SO + scenario.proto 回放。"""
from __future__ import annotations

import json
import os
import platform as py_platform
import shutil
import subprocess
from pathlib import Path
from typing import Any

from core import artifacts
from execution import messages
from execution.backend import EncodedInput, ExecutionBackend, ExecutionResult

DEFAULT_IMAGE = "harbor.xkdevops.net/library/xcflow/autogp:latest"
DEFAULT_TIMEOUT = 60
DEFAULT_AMD64_PLATFORM = "linux/amd64"


class BackendError(RuntimeError):
    pass


def _default_platform(explicit: str | None = None) -> str:
    """未设置时：arm64 主机默认 linux/amd64（镜像/SO 常见架构）；默认即预期口径，只在 XC_TEST_VERBOSE 时提示。"""
    if explicit:
        return explicit
    env = os.environ.get("XC_TEST_AUTOGP_PLATFORM") or ""
    if env:
        return env
    machine = (py_platform.machine() or "").lower()
    if machine in ("arm64", "aarch64"):
        if os.environ.get("XC_TEST_VERBOSE"):
            print("[info] 未设置 XC_TEST_AUTOGP_PLATFORM；主机=%s，默认 %s"
                  % (machine, DEFAULT_AMD64_PLATFORM))
        return DEFAULT_AMD64_PLATFORM
    return ""


class AutogpBackend(ExecutionBackend):
    name = "autogp"

    def __init__(self, image: str | None = None, platform: str | None = None,
                 timeout: int = DEFAULT_TIMEOUT):
        self.image = image or os.environ.get("XC_TEST_AUTOGP_IMAGE") or DEFAULT_IMAGE
        self.platform = _default_platform(platform)
        self.timeout = int(timeout)

    def encode(self, fixtures: list[dict[str, Any]], ctx: dict[str, Any]) -> EncodedInput:
        if not ctx.get("players"):
            raise ValueError("autogp encode 缺 players（不设缺省，须由调用方按模块人数传入）")
        return EncodedInput(
            feature=str(ctx.get("feature") or ""),
            players=int(ctx["players"]),
            fixtures=list(fixtures),
        )

    def docker_available(self) -> bool:
        if shutil.which("docker") is None:
            return False
        proc = subprocess.run(["docker", "info"], capture_output=True, text=True, timeout=30)
        return proc.returncode == 0

    def _argv(self, input_dir: Path, raw_dir: Path, so: Path, proto: Path) -> list[str]:
        argv = ["docker", "run", "--rm"]
        if self.platform:
            argv += ["--platform", self.platform]
        argv += [
            "-v", "%s:/work/input:ro" % input_dir,
            "-v", "%s:/work/output" % raw_dir,
            "-v", "%s:/work/logic_input:ro" % so.parent,
            "-v", "%s:/work/proto/scenario.proto:ro" % proto,
            "-e", "INPUT_ROOT=/work/input",
            "-e", "OUT=/work/output",
            "-e", "LOGIC_INPUT=/work/logic_input",
            "-e", "GP_LOGIC_SO=/work/logic_input/%s" % so.name,
            "-e", "LD_LIBRARY_PATH=/work/bin/gl-deps:/work/bin",
            "-e", "LD_PRELOAD=/work/bin/gl-deps/libprotobuf.so.12",
            "-e", "TIMEOUT=%ss" % self.timeout,
            "-e", "SCENARIO_PROTO=/work/proto/scenario.proto",
            self.image,
        ]
        return argv

    def run(self, encoded: EncodedInput, ctx: dict[str, Any]) -> list[ExecutionResult]:
        run_dir: Path = Path(ctx["run_dir"])
        so = Path(ctx["so_path"])
        proto = Path(ctx["proto_path"])
        input_dir = run_dir / "input"
        raw_dir = run_dir / "raw"
        # 同一 run_dir 复跑：清掉上次的输入与本批 case 的原始产物，免得旧 settlement.json 盖过本次 failure.json
        if input_dir.is_dir():
            shutil.rmtree(input_dir)
        for fixture in encoded.fixtures:
            stale = raw_dir / str(fixture.get("id"))
            if stale.is_dir():
                shutil.rmtree(stale)
        for d in (input_dir, raw_dir):
            d.mkdir(parents=True, exist_ok=True)
        for fixture in encoded.fixtures:
            artifacts.write_json(input_dir / ("%s.json" % fixture["id"]), fixture)
        if not self.docker_available():
            raise BackendError("docker 不可用，无法执行 autogp 回放")
        argv = self._argv(input_dir, raw_dir, so, proto)
        try:
            proc = subprocess.run(argv, capture_output=True, text=True,
                                  timeout=self.timeout * max(len(encoded.fixtures), 1) + 180)
        except subprocess.TimeoutExpired as exc:
            raise BackendError("autogp 超时: %s" % exc)
        engine = {
            "argv": argv,
            "exit_code": proc.returncode,
            "stdout_tail": (proc.stdout or "")[-3000:],
            "stderr_tail": (proc.stderr or "")[-3000:],
            "image": self.image,
        }
        artifacts.write_json(run_dir / "engine.json", {
            "schema_version": "xflow-test-run-engine",
            "feature": encoded.feature,
            "players": encoded.players,
            "engine": engine,
            "so": {"path": str(so), "sha256": artifacts.sha256_file(so) if so.is_file() else ""},
            "proto": {"path": str(proto), "sha256": artifacts.sha256_file(proto) if proto.is_file() else ""},
        })
        results = self._collect(encoded, raw_dir)
        for r in results:
            r.exit_code = proc.returncode
        if proc.returncode != 0:
            print("[backend][problem] autogp 退出码 %s：%s" % (proc.returncode, "、".join(
                "%s=%s" % (r.case_id, r.status) for r in results)))
        return results

    def _collect(self, encoded: EncodedInput, raw_dir: Path) -> list[ExecutionResult]:
        out: list[ExecutionResult] = []
        for fixture in encoded.fixtures:
            case_id = str(fixture.get("id"))
            case_raw = raw_dir / case_id
            settlement = case_raw / "settlement.json"
            failure = case_raw / "failure.json"
            if not settlement.is_file():
                if failure.is_file():
                    try:
                        raw = artifacts.read_json(failure)
                    except Exception:
                        raw = {"error": "failure.json 无法解析"}
                    out.append(ExecutionResult(
                        case_id=case_id,
                        status="rejected",
                        reason="回放流程未完成（failure.json）",
                        raw=raw,
                        evidence={"failure": str(failure), "raw_dir": str(case_raw)},
                    ))
                else:
                    out.append(ExecutionResult(
                        case_id=case_id,
                        status="error",
                        reason="回放结果缺失（settlement.json / failure.json 均不存在）",
                        evidence={"raw_dir": str(case_raw)},
                    ))
                continue
            data = artifacts.read_json(settlement)
            stream = case_raw / "messages.bin"
            out.append(ExecutionResult(
                case_id=case_id,
                status="executed",
                raw=data,
                evidence={
                    "settlement": str(settlement),
                    "gamelogic_log": str(case_raw / "gamelogic.log") if (case_raw / "gamelogic.log").is_file() else "",
                    "messages": str(stream) if stream.is_file() else "",
                },
                messages=self._messages(stream),
            ))
        return out

    @staticmethod
    def _messages(stream: Path) -> list[dict[str, Any]] | None:
        if not stream.is_file():
            return None
        try:
            return messages.read_stream(stream)
        except messages.MessageError as exc:
            print("[backend][warn] messages.bin 无法解析: %s" % exc)
            return None

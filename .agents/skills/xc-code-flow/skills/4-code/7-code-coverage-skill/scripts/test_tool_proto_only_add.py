#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""proto-only-add 契约：只增不削；waiver 按 message/field id 逐项匹配。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-proto-only-add.py")

BASE = "message MsgA {\n  int32 a = 1;\n}\n\nmessage MsgB {\n  int32 b = 1;\n}\n"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def run(tmp: Path, waiver: str = "") -> subprocess.CompletedProcess:
    base = tmp / "base.proto"
    cur = tmp / "cur.proto"
    write(base, BASE)
    write(cur, "message MsgA {\n  int32 a = 1;\n}\n")
    cmd = [sys.executable, str(SCRIPT), "--baseline", str(base), "--current", str(cur),
           "--out", str(tmp / "diff.md"), "--gate"]
    if waiver:
        path = tmp / "waivers.yaml"
        write(path, waiver)
        cmd += ["--waiver", str(path)]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_removed_message_fails(tmp_path: Path) -> None:
    proc = run(tmp_path)
    assert proc.returncode == 1
    assert "MsgB" in (tmp_path / "diff.md").read_text(encoding="utf-8")


def test_partial_waiver_still_fails(tmp_path: Path) -> None:
    waiver = (
        "version: 1\nwaivers:\n"
        "  - id: message:MsgA\n"
        "    reason: 该消息按需求删除\n"
        "    scope: proto\n"
    )
    proc = run(tmp_path, waiver)
    assert proc.returncode == 1
    assert "WAIVER PARTIAL" in (tmp_path / "diff.md").read_text(encoding="utf-8")


def test_auto_resolve_reference_and_current(tmp_path: Path) -> None:
    ref = tmp_path / "ref"
    code = tmp_path / "code"
    write(ref / "src" / "game_test" / "common_game" / "protocol" / "test_protocol.proto", BASE)
    write(code / "src" / "game_test" / "common_game" / "protocol" / "test_protocol.proto",
          "message MsgA {\n  int32 a = 1;\n}\n")
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--reference-root", str(ref), "--code-root", str(code),
         "--series", "test", "--out", str(tmp_path / "diff.md"), "--gate"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert proc.returncode == 1
    assert "MsgB" in (tmp_path / "diff.md").read_text(encoding="utf-8")


def test_other_series_proto_is_not_baseline(tmp_path: Path) -> None:
    ref = tmp_path / "src" / "game_simple"
    code = tmp_path / "code"
    write(ref / "common_game" / "protocol" / "common_protocol.proto", BASE)
    write(code / "src" / "game_test" / "common_game" / "protocol" / "test_protocol.proto",
          "message MsgA {\n  int32 a = 1;\n}\n")
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--reference-root", str(ref), "--code-root", str(code),
         "--series", "test", "--out", str(tmp_path / "diff.md"), "--gate"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert proc.returncode == 0
    assert "对账标准只认本系列" in proc.stdout
    assert "MsgB" not in proc.stdout


def test_missing_reference_proto_skips(tmp_path: Path) -> None:
    ref = tmp_path / "ref"
    code = tmp_path / "code"
    (ref / "common_game" / "protocol").mkdir(parents=True)
    write(code / "src" / "game_test" / "common_game" / "protocol" / "test_protocol.proto",
          "message MsgA {\n  int32 a = 1;\n}\n")
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--reference-root", str(ref), "--code-root", str(code),
         "--series", "test", "--out", str(tmp_path / "diff.md"), "--gate"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert proc.returncode == 0
    assert "SKIP" in proc.stdout


def test_full_waiver_passes(tmp_path: Path) -> None:
    waiver = (
        "version: 1\nwaivers:\n"
        "  - id: message:MsgA\n    reason: 该消息按需求删除\n    scope: proto\n"
        "  - id: message:MsgB\n    reason: 该消息按需求删除\n    scope: proto\n"
    )
    proc = run(tmp_path, waiver)
    assert proc.returncode == 0, proc.stdout + proc.stderr

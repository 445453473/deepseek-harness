#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""step-chain 契约：按 project_profile 直接读知识库 ref-protocol-render.yaml 的 step_chain；
不依赖运行时 slot_vocab（已退役）。覆盖两族通过、缺配置 fail-closed、错误链被拦、enabled:false 跳过。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-da-check-step-chain.py")

MAHJONG_FLOW = """# flow

| 序 | Step | 前一步 | 后一步 |
| --- | --- | --- | --- |
| 1 | start | — | zhuang |
| 2 | zhuang | start | chip |
| 3 | chip | zhuang | mix_card |
| 4 | mix_card | chip | take_first |
| 5 | take_first | mix_card | zhuang_self |
| 6 | zhuang_self | take_first | next_take |
| 7 | next_take | zhuang_self | action {play, t_kong, hu, wait} |
| 8 | play | next_take | action {hu, next_take} |
| 9 | t_kong | play | tkong_tally |
| 10 | tkong_tally | t_kong | self_take |
| 11 | self_take | tkong_tally | action {play} |
| 12 | wait | — | action {play} |
| 13 | action | — | — |
| 14 | hu_choose | — | — |
| 15 | hu | hu_choose | result |
| 16 | result | — | — |
"""

ZIPAI_FLOW = """# flow

| 序 | Step | 前一步 | 后一步 |
| --- | --- | --- | --- |
| 1 | start | — | zhuang |
| 2 | zhuang | start | mix_card |
| 3 | mix_card | zhuang | take_first |
| 4 | take_first | mix_card | liang |
| 5 | liang | take_first | action {discard, hu, hu_choose} |
| 6 | discard | liang | action {play} |
| 7 | play | discard | action {next_take} |
| 8 | next_take | play | action {discard, hu} |
| 9 | action | — | — |
| 10 | hu_choose | action | result |
| 11 | hu | hu_choose | result |
| 12 | result | — | — |
"""

MAHJONG_REQUIRED = """flow_required_steps:
  - [start]
  - [take, next_take, self_take]
  - [play]
  - [wait]
  - [action]
  - [hu]
  - [result]
"""


def _module(root: Path, flow: str) -> Path:
    module = root / "42324"
    arch = module / "2-arch"
    (arch / "runtime").mkdir(parents=True)
    (arch / "hld_flow.md").write_text(flow, encoding="utf-8")
    return module


def _temp_repo(root: Path, profile: str, policy_yaml: str, write_policy: bool = True) -> None:
    (root / "doc").mkdir(parents=True)
    (root / "doc/xc_spce_info.json").write_text(
        json.dumps({"project_profile": profile}), encoding="utf-8")
    if write_policy:
        kb = root / "xc/knowledge/frameworks/server" / profile / "base/protocol"
        kb.mkdir(parents=True)
        (kb / "ref-protocol-render.yaml").write_text(policy_yaml, encoding="utf-8")


def _run(module: Path, *, repo_root: Path | None = None, profile: str = "") -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPT), "--module-dir", str(module)]
    if repo_root is not None:
        cmd += ["--repo-root", str(repo_root)]
    if profile:
        cmd += ["--profile", profile]
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def test_mahjong_original_chain_passes_real_yaml() -> None:
    # 真实仓库按 profile 读 game-mahjong 的 ref-protocol-render.yaml
    with tempfile.TemporaryDirectory() as d:
        r = _run(_module(Path(d), MAHJONG_FLOW), profile="game-mahjong")
        assert r.returncode == 0, r.stdout + r.stderr


def test_zipai_chain_passes_real_yaml_not_forced_to_mahjong() -> None:
    # 字牌 take_first 后继是 liang，不是 zhuang_self；不得被麻将特有衔接规则误杀
    with tempfile.TemporaryDirectory() as d:
        r = _run(_module(Path(d), ZIPAI_FLOW), profile="game-zipai")
        assert r.returncode == 0, r.stdout + r.stderr


def test_runs_without_slot_vocab() -> None:
    # 真实调用不依赖运行时 slot_vocab：模块里根本不放 slot_vocab.yaml
    with tempfile.TemporaryDirectory() as d:
        module = _module(Path(d), MAHJONG_FLOW)
        assert not (module / "2-arch" / "runtime" / "slot_vocab.yaml").exists()
        r = _run(module, profile="game-mahjong")
        assert r.returncode == 0, r.stdout + r.stderr


def test_missing_step_chain_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "repo"
        _temp_repo(root, "game-mahjong", MAHJONG_REQUIRED)  # 有 flow_required，但无 step_chain
        r = _run(_module(root, MAHJONG_FLOW), repo_root=root)
        assert r.returncode == 1
        assert "step_chain" in r.stdout + r.stderr


def test_missing_profile_yaml_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as d:
        r = _run(_module(Path(d), MAHJONG_FLOW), profile="game-does-not-exist")
        assert r.returncode == 1
        assert "ref-protocol-render" in r.stdout + r.stderr


def test_explicit_disabled_skips_family_rules() -> None:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "repo"
        _temp_repo(root, "game-mahjong", MAHJONG_REQUIRED + "step_chain:\n  enabled: false\n")
        bad = MAHJONG_FLOW.replace("| 5 | take_first | mix_card | zhuang_self |",
                                   "| 5 | take_first | mix_card | next_take |")
        r = _run(_module(root, bad), repo_root=root)
        assert r.returncode == 0, r.stdout + r.stderr


def test_bad_chain_is_blocked() -> None:
    with tempfile.TemporaryDirectory() as d:
        bad = MAHJONG_FLOW.replace("| 5 | take_first | mix_card | zhuang_self |",
                                   "| 5 | take_first | mix_card | self_take |")
        r = _run(_module(Path(d), bad), profile="game-mahjong")
        assert r.returncode == 1
        assert "take_first" in r.stdout + r.stderr


def main() -> int:
    test_mahjong_original_chain_passes_real_yaml()
    test_zipai_chain_passes_real_yaml_not_forced_to_mahjong()
    test_runs_without_slot_vocab()
    test_missing_step_chain_fails_closed()
    test_missing_profile_yaml_fails_closed()
    test_explicit_disabled_skips_family_rules()
    test_bad_chain_is_blocked()
    print("PASS step chain")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

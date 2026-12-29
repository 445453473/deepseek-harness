# -*- coding: utf-8 -*-
"""1-test-env：回放通道 + host + so_action；失败也写报告，不用 bootstrap 占位。"""
from __future__ import annotations

from pathlib import Path

from core import artifacts, paths
from core.pipeline import env


def _stub_replay_pass(monkeypatch):
    monkeypatch.setattr(
        env.replay_ready,
        "resolve_scan_roots",
        lambda module: {
            "code_root": Path("/tmp"),
            "series_root": Path("/tmp"),
            "framework_roots": [],
        },
    )
    monkeypatch.setattr(
        env.replay_ready,
        "scan_replay_ready",
        lambda *a, **k: {
            "status": "pass",
            "items": [{"id": "L2", "status": "pass", "note": "ok"}],
            "defects": [],
        },
    )
    monkeypatch.setattr(env, "source_fingerprint", lambda *_a, **_k: {
        "algo": "sha256-paths", "digest": "abc", "files": [],
    })
    monkeypatch.setattr(
        env.so_prep,
        "resolve_identity",
        lambda module, game_id=None: {"game_id": module, "logic_dir": "mahjong_server"},
    )
    monkeypatch.setattr(env.so_prep, "find_4code_debug_so", lambda *a, **k: None)


def test_env_writes_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    _stub_replay_pass(monkeypatch)
    monkeypatch.setattr(env, "_logic_host_item", lambda: {
        "id": "logic-host", "status": "pass", "note": "实检",
    })
    out = env.check("99001")
    assert out["status"] == "pass"
    assert out["replay_ready"] == "pass"
    assert out["so_action"] == "compile"
    assert (paths.env_dir("99001") / "report.md").is_file()
    assert paths.env_dir("99001").name == "1-env"
    doc = artifacts.read_json(paths.env_status("99001"))
    assert "bootstrap" not in [item["id"] for item in doc["items"]]
    assert any(str(item["id"]).startswith("replay-") for item in doc["items"])
    assert paths.env_replay_defects("99001").is_file()
    assert paths.env_fingerprint("99001").is_file()


def test_env_writes_fail_when_docker_down(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    _stub_replay_pass(monkeypatch)
    monkeypatch.setattr(env, "_logic_host_item", lambda: {
        "id": "logic-host", "status": "fail", "note": "docker 不可用",
    })
    out = env.check("99001")
    assert out["status"] == "fail"
    assert out["replay_ready"] == "pass"
    assert (paths.env_dir("99001") / "report.md").is_file()
    doc = artifacts.read_json(paths.env_status("99001"))
    assert doc["status"] == "fail"


def test_env_fails_when_replay_ready_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    monkeypatch.setattr(
        env.replay_ready,
        "resolve_scan_roots",
        lambda module: {
            "code_root": Path("/tmp"),
            "series_root": Path("/tmp"),
            "framework_roots": [],
        },
    )
    monkeypatch.setattr(
        env.replay_ready,
        "scan_replay_ready",
        lambda *a, **k: {
            "status": "fail",
            "items": [{"id": "L2", "status": "fail", "note": "InitStep 未使用 GetIsAIModel"}],
            "defects": [{"id": "L2", "note": "InitStep 未使用 GetIsAIModel"}],
        },
    )
    monkeypatch.setattr(env, "source_fingerprint", lambda *_a, **_k: {
        "algo": "sha256-paths", "digest": "", "files": [],
    })
    monkeypatch.setattr(
        env.so_prep,
        "resolve_identity",
        lambda module, game_id=None: {"game_id": module, "logic_dir": "mahjong_server"},
    )
    monkeypatch.setattr(env, "_logic_host_item", lambda: {
        "id": "logic-host", "status": "pass", "note": "ok",
    })
    out = env.check("99001")
    assert out["status"] == "fail"
    assert out["replay_ready"] == "fail"
    assert out["so_action"] == "blocked"
    doc = artifacts.read_json(paths.env_status("99001"))
    assert any(item["id"] == "replay-L2" and item["status"] == "fail" for item in doc["items"])
    defects = artifacts.read_json(paths.env_replay_defects("99001"))
    assert defects["status"] == "fail"
    assert defects["defects"][0]["id"] == "L2"


def test_so_action_skip_when_fingerprint_matches(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "XTEMP", tmp_path)
    so = paths.so_dir("99001") / "lib99001-debug-Logic.1.0.0.so"
    so.parent.mkdir(parents=True)
    so.write_bytes(b"\x7fELF" + b"x" * 2048)
    artifacts.write_json(paths.env_fingerprint("99001"), {
        "algo": "sha256-paths", "digest": "same", "files": [],
    })
    out = env.decide_so_action(
        "99001",
        game_id="99001",
        fingerprint={"digest": "same", "files": []},
    )
    assert out["action"] == "skip"

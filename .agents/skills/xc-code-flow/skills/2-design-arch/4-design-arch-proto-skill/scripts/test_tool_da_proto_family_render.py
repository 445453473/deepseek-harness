#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""去麻将写死契约：settle/swap/joker/relink 口径按家族 ref-protocol-render.yaml。

覆盖两族（game-mahjong / game-zipai）：
- 麻将原结构通过（值搬进 yaml，行为不变）；
- 字牌按其 yaml 不被误杀、不静默跳过（enabled:false 显式声明）；
- 缺家族配置 fail-closed（不回退麻将）；
- 错误结构反例被拦（settle 对向座标量 / swap 只写换入 / 有财神信号不嵌 MsgJoker）。
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SETTLE = HERE / "tool-da-check-settle-shape.py"
VALIDATE = HERE / "tool-da-validate-proto-artifacts.py"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def _validate_module():
    return _load(VALIDATE, "vproto_family")


SETTLE_PROTO = (
    'syntax = "proto3";\npackage x_protocol;\n'
    "message MsgSettle {\n"
    "  repeated SettleItem items = 1;\n  int32 end_type = 2;\n"
    "  repeated MsgHuItem hu_items = 3;\n}\n"
    "message SettleItem {\n  int32 type = 1;\n  int32 seat = 2;\n"
    "  repeated int32 from_seats = 3;\n  int64 score = 4;\n}\n"
)
SETTLE_BAD = SETTLE_PROTO.replace(
    "  repeated int32 from_seats = 3;",
    "  int32 from_seat = 3;",
).replace("  int32 seat = 2;\n", "")
SETTLE_OVERLAP = (
    'syntax = "proto3";\npackage x_protocol;\n'
    "message MsgSettle {\n  repeated SettleItem items = 1;\n  int32 end_type = 2;\n"
    "  int32 hu_mah = 3;\n  int32 hu_type = 4;\n  repeated MsgHuItem hu_items = 5;\n}\n"
    "message SettleItem {\n  int32 type = 1;\n  int32 seat = 2;\n"
    "  repeated int32 from_seats = 3;\n}\n"
)
SWAP_BAD = "message MsgSwapItem { int32 from_seat = 1; repeated int32 mah = 2; }\n"
JOKER_BAD = "message MsgRelinkScene { RelinkSceneBase base = 1; int32 joker_mah = 2; }\n"


def _module(root: Path, proto: str, name: str = "x_protocol.proto") -> Path:
    arch = root / "2-arch"
    (arch / "protocol").mkdir(parents=True, exist_ok=True)
    (arch / "runtime").mkdir(parents=True, exist_ok=True)
    (arch / "protocol" / name).write_text(proto, encoding="utf-8")
    return arch


def _temp_repo(root: Path, profile: str, policy: dict) -> Path:
    (root / "doc").mkdir(parents=True, exist_ok=True)
    (root / "doc/xc_spce_info.json").write_text(
        json.dumps({"project_profile": profile}), encoding="utf-8")
    kb = root / "xc/knowledge/frameworks/server" / profile / "base/protocol"
    kb.mkdir(parents=True, exist_ok=True)
    (kb / "ref-protocol-render.yaml").write_text(
        yaml.safe_dump(policy, allow_unicode=True), encoding="utf-8")
    return root


def _run_settle(module: Path, *, repo_root: Path | None = None, profile: str = "") -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SETTLE), "--module-dir", str(module), "--gate"]
    if repo_root is not None:
        cmd += ["--repo-root", str(repo_root)]
    if profile:
        cmd += ["--profile", profile]
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def _settle_report(module: Path) -> str:
    return (module / "runtime" / "settle_shape_check.md").read_text(encoding="utf-8")


# ---------- settle-shape ----------

def test_settle_shape_mahjong_original_passes() -> None:
    with tempfile.TemporaryDirectory() as d:
        arch = _module(Path(d), SETTLE_PROTO)
        (arch / "runtime/settle_shape.yaml").write_text("settle_shape: nested\nallow_flat: []\n", encoding="utf-8")
        r = _run_settle(arch, profile="game-mahjong")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "rows=0" in r.stdout


def test_settle_shape_bad_structure_blocked() -> None:
    with tempfile.TemporaryDirectory() as d:
        arch = _module(Path(d), SETTLE_OVERLAP)
        (arch / "runtime/settle_shape.yaml").write_text("settle_shape: nested\nallow_flat: []\n", encoding="utf-8")
        r = _run_settle(arch, profile="game-mahjong")
        assert r.returncode == 1, r.stdout + r.stderr
        assert "errors=1" in r.stdout


def test_settle_shape_zipai_explicitly_skipped() -> None:
    with tempfile.TemporaryDirectory() as d:
        arch = _module(Path(d), SETTLE_OVERLAP)
        (arch / "runtime/settle_shape.yaml").write_text("settle_shape: nested\nallow_flat: []\n", encoding="utf-8")
        r = _run_settle(arch, profile="game-zipai")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "skipped" in r.stdout
        assert "enabled: false" in _settle_report(arch)


def test_settle_shape_missing_config_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "repo"
        _temp_repo(root, "game-mahjong", {"relink": {"msg_prefix": "MsgRelinkOn", "idle_message": "MsgRelinkOnGameIdle"}})
        arch = _module(Path(d) / "mod", SETTLE_PROTO)
        (arch / "runtime/settle_shape.yaml").write_text("settle_shape: nested\nallow_flat: []\n", encoding="utf-8")
        r = _run_settle(arch, repo_root=root)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "settle_shape" in r.stdout


def test_settle_shape_missing_profile_fails_closed() -> None:
    with tempfile.TemporaryDirectory() as d:
        arch = _module(Path(d), SETTLE_PROTO)
        (arch / "runtime/settle_shape.yaml").write_text("settle_shape: nested\nallow_flat: []\n", encoding="utf-8")
        r = _run_settle(arch, profile="game-does-not-exist")
        assert r.returncode == 1, r.stdout + r.stderr
        assert "ref-protocol-render" in r.stdout


# ---------- validate-proto-artifacts ----------

def _cfg(mod, profile: str, repo: str = ""):
    mod._PROFILE_OVERRIDE = profile
    mod._REPO_OVERRIDE = repo
    mod.load_render()


def test_validate_mahjong_render_complete() -> None:
    mod = _validate_module()
    _cfg(mod, "game-mahjong")
    assert mod._render_config_errors() == []
    assert mod._relink_scene_message() == "MsgRelinkScene"
    assert mod._relink_scene_embeds() == "RelinkSceneBase"
    assert mod._relink_state_field() == "state"
    assert mod._relink_idle() == "MsgRelinkOnGameIdle"


def test_validate_zipai_render_complete() -> None:
    mod = _validate_module()
    _cfg(mod, "game-zipai")
    assert mod._render_config_errors() == []
    assert mod._relink_idle() == "MsgRelinkOnIdle"
    assert mod._block("settle_shape").get("__disabled__") is True


def test_validate_mahjong_catches_bad_structures() -> None:
    mod = _validate_module()
    _cfg(mod, "game-mahjong")
    assert any(e.startswith("SETTLE_ITEM_SCALAR_SEATS") for e in mod._check_settle_bag_shape(SETTLE_BAD, "x"))
    assert any(e.startswith("SWAP_ROW_NO_OUT_MAH") for e in mod._check_swap_row_out_mah(SWAP_BAD, "x"))
    assert any(e.startswith("RELINK_MISSING_MSG_JOKER") for e in mod._check_relink_msg_joker(JOKER_BAD, "x"))


def test_validate_zipai_not_misfired() -> None:
    mod = _validate_module()
    _cfg(mod, "game-zipai")
    assert mod._check_settle_bag_shape(SETTLE_BAD, "x") == []
    assert mod._check_swap_row_out_mah(SWAP_BAD, "x") == []
    assert mod._check_relink_msg_joker(JOKER_BAD, "x") == []


def test_validate_missing_key_fails_closed() -> None:
    mod = _validate_module()
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        _temp_repo(root, "game-mahjong", {
            "relink": {"msg_prefix": "MsgRelinkOn", "idle_message": "MsgRelinkOnGameIdle"},
            "swap_row": {"enabled": False},
            "joker": {"enabled": False},
        })
        _cfg(mod, "", str(root))
        errs = mod._render_config_errors()
        assert any("RENDER_SETTLE_SHAPE_MISSING" in e for e in errs), errs


def main() -> int:
    test_settle_shape_mahjong_original_passes()
    test_settle_shape_bad_structure_blocked()
    test_settle_shape_zipai_explicitly_skipped()
    test_settle_shape_missing_config_fails_closed()
    test_settle_shape_missing_profile_fails_closed()
    test_validate_mahjong_render_complete()
    test_validate_zipai_render_complete()
    test_validate_mahjong_catches_bad_structures()
    test_validate_zipai_not_misfired()
    test_validate_missing_key_fails_closed()
    print("PASS proto family render")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

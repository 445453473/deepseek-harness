#!/usr/bin/env python3
import importlib.util
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-sc-bootstrap-change.py")


def _load():
    spec = importlib.util.spec_from_file_location("bootstrap_change", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_overlay_fields_copy():
    mod = _load()
    fields = mod.overlay_fields({
        "project_info": {
            "baseline_game_id": "100",
            "baseline_label": "基线",
            "template_client_code": "c",
            "template_server_code": "s",
        },
        "game_info": {"game_label": "目标", "play_mode_id": "200"},
    })
    assert fields["baseline_game_id"] == "100"
    assert fields["baseline_label"] == "基线"
    assert fields["game_label"] == "目标"
    assert fields["play_mode_id"] == "200"
    assert fields["template_client_code"] == "c"
    assert fields["template_server_code"] == "s"


def test_is_overlay_uses_play_mode():
    mod = _load()
    assert mod.is_overlay("100", {"play_mode_id": "200"}) is True
    assert mod.is_overlay("100", {"play_mode_id": "100"}) is False
    assert mod.is_overlay("100", {"play_mode_id": ""}) is False


def test_validate_template_paths_overlay_missing():
    mod = _load()
    err = mod.validate_template_paths("100", {
        "play_mode_id": "200",
        "template_client_code": "",
        "template_server_code": "",
    })
    assert "overlay requires" in err


def test_validate_template_paths_exist():
    mod = _load()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        client = root / "client"
        server = root / "server"
        client.mkdir()
        server.mkdir()
        orig = mod.REPO_ROOT
        mod.REPO_ROOT = root
        try:
            err = mod.validate_template_paths("100", {
                "play_mode_id": "200",
                "template_client_code": "client",
                "template_server_code": "server",
            })
            assert err == ""
            err = mod.validate_template_paths("100", {
                "play_mode_id": "200",
                "template_client_code": "missing",
                "template_server_code": "server",
            })
            assert "template_client_code not found" in err
            assert mod.validate_template_paths("100", {
                "play_mode_id": "200", "template_client_code": "missing",
                "template_server_code": "server",
            }, defer_missing=True) == ""
        finally:
            mod.REPO_ROOT = orig

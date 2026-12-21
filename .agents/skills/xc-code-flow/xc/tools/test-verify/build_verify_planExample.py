#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_verify_plan.py 自检：拓扑分层、端裁剪、能力缺失、profile 路径契约。

运行：py -3 xc/tools/test-verify/build_verify_planExample.py
"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("build_verify_plan", HERE / "build_verify_plan.py")
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)

COMMON = HERE.parent / "common"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))
import profile_yaml  # noqa: E402


def test_layer_order_parallel_compile() -> None:
    nodes = [
        {"id": "sync", "depends_on": []},
        {"id": "srv-compile", "depends_on": ["sync"]},
        {"id": "cli-compile", "depends_on": ["sync"]},
        {"id": "srv-start", "depends_on": ["srv-compile"]},
        {"id": "cli-preview", "depends_on": ["cli-compile", "srv-start"]},
        {"id": "report", "depends_on": ["all-executed"]},
        {"id": "render", "depends_on": ["report"]},
    ]
    got = {n["id"]: n["layer"] for n in MOD.layer_nodes(nodes)}
    assert got["srv-compile"] == got["cli-compile"] == 1, got
    assert got["srv-start"] == 2, got
    assert got["cli-preview"] == 3, got
    assert got["report"] > got["cli-preview"], got
    assert got["render"] > got["report"], got


def test_terminal_ignores_its_own_downstream() -> None:
    """all-executed 不能把依赖它的节点算进"已执行"，否则成环。"""
    nodes = [
        {"id": "a", "depends_on": []},
        {"id": "collect", "depends_on": ["all-executed"]},
        {"id": "archive", "depends_on": ["collect"]},
    ]
    got = {n["id"]: n["layer"] for n in MOD.layer_nodes(nodes)}
    assert got["collect"] > got["a"], got
    assert got["archive"] > got["collect"], got


def test_cycle_detected() -> None:
    nodes = [
        {"id": "a", "depends_on": ["b"]},
        {"id": "b", "depends_on": ["a"]},
    ]
    try:
        MOD.layer_nodes(nodes)
    except SystemExit as exc:
        assert "成环" in str(exc), exc
    else:
        raise AssertionError("循环依赖未被发现")


def test_unknown_dependency_rejected() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "verify.yaml"
        path.write_text(
            yaml.safe_dump({"nodes": [{"id": "a", "depends_on": ["nope"]}]}, allow_unicode=True),
            encoding="utf-8",
        )
        try:
            MOD.load_nodes(path)
        except SystemExit as exc:
            assert "未知节点" in str(exc), exc
        else:
            raise AssertionError("未知依赖未被拒绝")


def test_duplicate_id_rejected() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "verify.yaml"
        path.write_text(
            yaml.safe_dump({"nodes": [{"id": "a"}, {"id": "a"}]}, allow_unicode=True),
            encoding="utf-8",
        )
        try:
            MOD.load_nodes(path)
        except SystemExit as exc:
            assert "重复" in str(exc), exc
        else:
            raise AssertionError("重复 id 未被拒绝")


def test_lane_narrowing() -> None:
    lanes = {"server": True, "client": False}
    assert MOD.resolve_lane("auto", lanes) == "server"
    assert MOD.resolve_lane("server", lanes) == "server"
    try:
        MOD.resolve_lane("client", lanes)
    except SystemExit as exc:
        assert "关闭" in str(exc), exc
    else:
        raise AssertionError("profile 关闭的 lane 未被拒绝")
    assert MOD.resolve_lane("auto", {"server": False, "client": True}) == "client"
    assert MOD.resolve_lane("auto", {"server": True, "client": True}) == "both"
    try:
        MOD.resolve_lane("auto", {"server": False, "client": False})
    except SystemExit:
        pass
    else:
        raise AssertionError("全部关闭时未被拒绝")


def test_verify_context_requires_section() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        profile_dir = root / "xc" / "profiles" / "p1"
        profile_dir.mkdir(parents=True)
        (profile_dir / "profile.yaml").write_text(
            yaml.safe_dump({"server": {"code_root": "srv"}, "client": {"code_root": "cli"}}),
            encoding="utf-8",
        )
        ctx = profile_yaml.verify_context(root, profile="p1", series="s", game="g", client_res_id="1")
        assert not ctx["ok"] and "verify" in ctx["error"], ctx


def test_verify_context_expands_nested_refs() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        profile_dir = root / "xc" / "profiles" / "p1"
        profile_dir.mkdir(parents=True)
        (profile_dir / "profile.yaml").write_text(
            yaml.safe_dump({
                "server": {"code_root": "srv", "layout": {"series_dir": "src/game_{series}"}},
                "client": {"code_root": "cli"},
                "verify": {
                    "server_code_root": "{server.code_root}",
                    "server_series_root": "{server.code_root}/{server.layout.series_dir}",
                    "client_project_root": "{client.code_root}",
                    "client_script_root": "{client.code_root}/assets/{client_res_id}/script",
                    "capabilities": {"localdev": True, "cocos_preview": False},
                },
            }, allow_unicode=True),
            encoding="utf-8",
        )
        ctx = profile_yaml.verify_context(root, profile="p1", series="scmj", game="xzmj", client_res_id="42")
        assert ctx["ok"], ctx
        norm = lambda p: p.replace("\\", "/")
        assert norm(ctx["paths"]["server_series_root"]).endswith("srv/src/game_scmj"), ctx
        assert norm(ctx["paths"]["client_script_root"]).endswith("cli/assets/42/script"), ctx
        assert ctx["capabilities"]["localdev"] is True
        assert ctx["capabilities"]["cocos_preview"] is False


def test_verify_context_flags_unresolved_placeholder() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        profile_dir = root / "xc" / "profiles" / "p1"
        profile_dir.mkdir(parents=True)
        (profile_dir / "profile.yaml").write_text(
            yaml.safe_dump({
                "verify": {"server_code_root": "{missing.key}", "capabilities": {}},
            }, allow_unicode=True),
            encoding="utf-8",
        )
        ctx = profile_yaml.verify_context(root, profile="p1")
        assert not ctx["ok"] and ctx["missing"], ctx


def test_optional_node_missing_result_is_warning() -> None:
    """optional 节点配置能被 plan 识别；真实 check_plan 由集成 gate 调用。"""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        nodes = [
            {"id": "a", "depends_on": [], "result": "a.json"},
            {"id": "opt", "depends_on": ["a"], "result": "opt.json", "optional": True},
        ]
        yaml_path = root / "verify.yaml"
        yaml_path.write_text(yaml.safe_dump({"nodes": nodes}, allow_unicode=True), encoding="utf-8")
        loaded = MOD.load_nodes(yaml_path)
        assert loaded[1].get("optional") is True, loaded
        assert MOD.layer_nodes(loaded)[1].get("optional") is True


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in tests:
        fn()
        print("OK %s" % fn.__name__)
    print("全部通过：%d 项" % len(tests))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

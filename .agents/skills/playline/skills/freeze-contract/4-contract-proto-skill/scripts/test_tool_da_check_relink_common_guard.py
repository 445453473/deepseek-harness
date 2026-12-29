# -*- coding: utf-8 -*-
"""契约测试：共享协议归属闸门 fail-closed 行为。"""
from __future__ import annotations

import importlib.util
import os
import json
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-da-check-relink-common-guard.py")


def load_mod(tmp_path: Path):
    spec = importlib.util.spec_from_file_location("relink_guard", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    mod.REPO = tmp_path
    return mod


def build(tmp_path: Path, proto: str, game_proto: str = "", baseline: dict | None = None):
    module_dir = tmp_path / "42332" / "contract"
    runtime = module_dir / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    (tmp_path / "change.yaml").write_text("game_info:\n  logic_series: hzmj\n", encoding="utf-8")
    code = tmp_path / "code"
    series_proto = code / "src" / "game_hzmj" / "common_game" / "protocol" / "hzmj_protocol.proto"
    series_proto.parent.mkdir(parents=True, exist_ok=True)
    series_proto.write_text(proto, encoding="utf-8")
    if game_proto:
        game_path = code / "src" / "game_hzmj" / "xiaoshanmj_server" / "protocol" / "xiaoshanmj_protocol.proto"
        game_path.parent.mkdir(parents=True, exist_ok=True)
        game_path.write_text(game_proto, encoding="utf-8")
    if baseline is not None:
        bdir = tmp_path / "stable" / "hzmj" / "42332"
        bdir.mkdir(parents=True, exist_ok=True)
        (bdir / "proto_baseline.json").write_text(json.dumps(baseline), encoding="utf-8")
    return module_dir, code, runtime


def write_registry(runtime: Path, rows: list[tuple[str, int, str]]):
    body = ["version: 1", "protocol:"]
    for name, xyid, role in rows:
        body += ["  - name: %s" % name, "    xyid: %d" % xyid, "    role: %s" % role]
    (runtime / "registry.yaml").write_text("\n".join(body) + "\n", encoding="utf-8")


def write_roster(runtime: Path, rows: list[tuple[str, int]]):
    lines = ["| 层 | 消息名 | XYID | 段 | 枚举项 | 方向 | 原子项 ID | 协议处置 | 期望回包 | 关键字段 |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, xyid in rows:
        lines.append("| ② | %s | %d | ordinary | HZMJ_X | S→C | AT-ST-001-001 | 要提交 | — | a |" % (name, xyid))
    (runtime / "proto_roster.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


PROTO = """syntax = "proto3";
package hzmj_protocol;
enum HZMJ_XYID {
    HZMJ_NONE = 0;
    HZMJ_FOO = 1400;
}
message MsgFoo {
    enum MSGID {
        NONE = 0;
        ID = 1400;
    }
    int32 a = 1;
}
"""


def test_clean_passes(tmp_path):
    mod = load_mod(tmp_path)
    game = PROTO.replace("MsgFoo", "MsgRelinkOnFoo")
    module_dir, code, runtime = build(
        tmp_path, PROTO, game_proto=game, baseline={"messages": {"MsgFoo": ["a"]}}
    )
    write_registry(runtime, [("MsgFoo", 1400, "state")])
    write_roster(runtime, [("MsgFoo", 1400)])
    rc = mod.main(["--module-dir", str(module_dir), "--code-root", str(code),
                   "--series", "hzmj", "--game", "xiaoshanmj", "--gate"])
    assert rc == 0


def test_roster_mismatch_fails(tmp_path):
    mod = load_mod(tmp_path)
    module_dir, code, runtime = build(tmp_path, PROTO, baseline={"messages": {"MsgFoo": ["a"]}})
    write_registry(runtime, [("MsgFoo", 1400, "state")])
    write_roster(runtime, [("MsgFoo", 1401)])
    rc = mod.main(["--module-dir", str(module_dir), "--code-root", str(code),
                   "--series", "hzmj", "--game", "xiaoshanmj", "--gate"])
    assert rc == 1
    assert "roster" in (runtime / "relink_common_guard.md").read_text(encoding="utf-8")


def test_missing_enum_item_fails(tmp_path):
    mod = load_mod(tmp_path)
    proto = PROTO.replace("HZMJ_FOO = 1400;", "HZMJ_FOO = 1400;").replace(
        "ID = 1400;", "ID = 1487;"
    )
    module_dir, code, runtime = build(tmp_path, proto, baseline={"messages": {"MsgFoo": ["a"]}})
    write_registry(runtime, [("MsgFoo", 1487, "state")])
    rc = mod.main(["--module-dir", str(module_dir), "--code-root", str(code),
                   "--series", "hzmj", "--game", "xiaoshanmj", "--gate"])
    assert rc == 1
    assert "枚举缺项" in (runtime / "relink_common_guard.md").read_text(encoding="utf-8")


def test_missing_baseline_fails_in_gate(tmp_path):
    mod = load_mod(tmp_path)
    module_dir, code, runtime = build(tmp_path, PROTO, baseline=None)
    rc = mod.main(["--module-dir", str(module_dir), "--code-root", str(code),
                   "--series", "hzmj", "--game", "xiaoshanmj", "--gate"])
    assert rc == 1
    assert "存量系列 proto 存在但无基线" in (runtime / "relink_common_guard.md").read_text(encoding="utf-8")


def test_new_series_relink_fails(tmp_path):
    mod = load_mod(tmp_path)
    proto = PROTO + "\nmessage MsgRelinkOnNew {\n    enum MSGID { NONE = 0; ID = 1481; }\n    int32 a = 1;\n}\n"
    module_dir, code, runtime = build(tmp_path, proto, baseline={"messages": {"MsgFoo": ["a"]}})
    write_registry(runtime, [("MsgFoo", 1400, "state")])
    rc = mod.main(["--module-dir", str(module_dir), "--code-root", str(code),
                   "--series", "hzmj", "--game", "xiaoshanmj", "--gate"])
    assert rc == 1
    assert "新增 Relink" in (runtime / "relink_common_guard.md").read_text(encoding="utf-8")


def test_stale_pb_fails(tmp_path):
    mod = load_mod(tmp_path)
    proto = PROTO.replace("    int32 a = 1;", "    int32 a = 1;\n    int32 b = 2;")
    module_dir, code, runtime = build(tmp_path, proto, baseline={"messages": {"MsgFoo": ["a"]}})
    write_registry(runtime, [("MsgFoo", 1400, "state")])
    (runtime / "access_audit.jsonl").write_text("hzmj_protocol.proto\n", encoding="utf-8")
    proto_path = code / "src" / "game_hzmj" / "common_game" / "protocol" / "hzmj_protocol.proto"
    pb = proto_path.with_suffix(".pb.cc")
    pb.write_text("// old\n", encoding="utf-8")
    old = proto_path.stat().st_mtime - 3600
    os.utime(pb, (old, old))
    rc = mod.main(["--module-dir", str(module_dir), "--code-root", str(code),
                   "--series", "hzmj", "--game", "xiaoshanmj", "--gate"])
    assert rc == 1
    assert "编译产物滞后" in (runtime / "relink_common_guard.md").read_text(encoding="utf-8")


def test_same_stage_differences_are_advisory(tmp_path):
    mod = load_mod(tmp_path)
    series = "message MsgRelinkOnPlay {\n int32 keep = 1;\n int32 extra = 2;\n}\n"
    game = "message MsgDemoRelinkOnPlay {\n int32 keep = 1;\n}\nmessage MsgDemoRelinkOnOther {\n int32 value = 1;\n}\n"
    rows = mod.relink_baseline_differences(series, game)
    assert len(rows) == 1
    assert "extra" in rows[0] and "待判断适用性" in rows[0]

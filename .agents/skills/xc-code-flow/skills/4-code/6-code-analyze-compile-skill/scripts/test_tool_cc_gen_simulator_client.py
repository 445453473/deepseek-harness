#!/usr/bin/env python3
"""tool-cc-gen-simulator-client 的最小契约测试：repeated 标量必须走 copy_repeated。"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-cc-gen-simulator-client.py")

PROTO = """
syntax = "proto3";
package demo_protocol;

message DemoItem {
    int32 combo_id = 1;
    repeated uint32 mahs = 2;
}

message MsgDemoRec {
    int32 askid = 1;
    repeated int32 options = 2;
    repeated uint32 mahs = 3;
    repeated DemoItem combos = 4;
}

message MsgDemoC {
    int32 askid = 1;
    int32 option_value = 2;
    repeated uint32 mahs = 3;
    repeated int32 combos = 4;
}
"""


def _load():
    spec = importlib.util.spec_from_file_location("gen_client", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_repeated_flags(tmp_path: Path) -> None:
    mod = _load()
    proto = tmp_path / "demo_protocol.proto"
    proto.write_text(PROTO, encoding="utf-8")
    messages = mod.parse(proto)
    entries = mod.build(messages)
    assert len(entries) == 1, entries
    fields = {f["name"]: f for f in entries[0]["int_fields"]}
    assert "mahs" not in fields
    assert "combos" not in fields
    assert fields["option_value"].get("from_first") == "options"
    copied = {f["name"]: f for f in entries[0].get("copy_repeated", [])}
    assert copied["mahs"]["from"] == "mahs"
    assert "combos" not in copied


def test_keeps_existing_messages(tmp_path: Path) -> None:
    mod = _load()
    module = tmp_path / "mod"
    (module / "protocol").mkdir(parents=True)
    (module / "protocol" / "demo_protocol.proto").write_text(PROTO, encoding="utf-8")
    dest = (tmp_path / "code" / "proj_win32" / "simulator" / "config" / "demo"
            / "demo_server" / "simulator_client.json")
    dest.parent.mkdir(parents=True)
    dest.write_text(json.dumps({
        "messages": {"MsgReplS": {"reply": "kept"}},
        "auto_reply": [],
    }, ensure_ascii=False), encoding="utf-8")
    rc = mod.main(["--module-dir", str(module), "--code-root", str(tmp_path / "code"),
                   "--series", "demo", "--game", "demo"])
    assert rc == 0, rc
    data = json.loads(dest.read_text(encoding="utf-8"))
    assert data["messages"]["MsgReplS"]["reply"] == "kept"
    assert data["auto_reply"]


def test_json_roundtrip_carries_repeated(tmp_path: Path) -> None:
    mod = _load()
    proto = tmp_path / "demo_protocol.proto"
    proto.write_text(PROTO, encoding="utf-8")
    payload = mod.build(mod.parse(proto))
    blob = json.dumps(payload)
    assert '"copy_repeated"' in blob
    assert '"name": "mahs"' in blob
    assert '"repeated": true' not in blob


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as d:
        test_repeated_flags(Path(d))
        test_json_roundtrip_carries_repeated(Path(d))
        test_keeps_existing_messages(Path(d))
        print("PASS repeated flags")

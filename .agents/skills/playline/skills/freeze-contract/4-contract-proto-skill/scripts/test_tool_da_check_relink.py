#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""relink(--ir-only) 契约：Relink 只数与必带字段必须与阶段表一致。"""

from __future__ import annotations

import os
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

SCRIPT = Path(__file__).with_name("tool-da-check-relink.py")

FLOW = """# flow

| 序 | 阶段 | 说明 | Step |
| --- | --- | --- | --- |
| 1 | 1 | 开局 | start |
"""

VOCAB = {
    "version": 1,
    "relink_order": ["GameIdle", "Start"],
    "render": {
        "relink": {
            "idle": "GameIdle",
            "step_stem": {"start": "Start"},
            "action_steps": [],
            "required_all": ["MsgPlayerScore"],
            "required_by_stem": {"Start": ["MsgStartGame"]},
            "forbidden_by_stem": {},
        }
    },
}

WINDOW = """| 项 | 值 |
| --- | --- |
| relink_begin | 1480 |
| series_last | 1536 |
"""


def _run(module: Path, extra: list[str] | None = None) -> tuple[int, str]:
    cmd = [sys.executable, str(SCRIPT), "--module-dir", str(module), "--ir-only"]
    if extra:
        cmd.extend(extra)
    r = subprocess.run(
        cmd,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    rep = module / "contract" / "runtime" / "relink_check.md"
    return r.returncode, r.stdout + r.stderr + (rep.read_text(encoding="utf-8") if rep.is_file() else "")


def _run_proto(module: Path, extra: list[str] | None = None) -> tuple[int, str]:
    cmd = [sys.executable, str(SCRIPT), "--module-dir", str(module)]
    if extra:
        cmd.extend(extra)
    r = subprocess.run(
        cmd,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    rep = module / "contract" / "runtime" / "relink_check.md"
    return r.returncode, r.stdout + r.stderr + (rep.read_text(encoding="utf-8") if rep.is_file() else "")


def _single_relink_module(root: Path, fields: str) -> Path:
    module = root / "42324"
    arch = module / "contract"
    runtime = arch / "runtime"
    runtime.mkdir(parents=True)
    (arch / "hld_flow.md").write_text(FLOW, encoding="utf-8")
    (runtime / "xyid_window.md").write_text(WINDOW + "| play_relink_begin | 2080 |\n| play_last | 2136 |\n", encoding="utf-8")
    (runtime / "relink_fields.yaml").write_text(
        yaml.safe_dump({"version": 1, "base": [], "state_stage": {"player_score": "Start"},
                        "one_off": {}, "parent_covers": [{"stage": "Start",
                        "message": "MsgRelinkOnStart", "field": "start_relink",
                        "fields": ["end_wait", "start_game"]}]},
                       allow_unicode=True), encoding="utf-8")
    (root / "parent_start.proto").write_text(
        "message MsgRelinkOnGameIdle {\n enum MSGID { ID = 1399; }\n int32 flag = 1;\n}\n"
        "message MsgRelinkOnStart {\n enum MSGID { ID = 1400; }\n"
        " int32 end_wait = 1;\n int32 start_game = 2;\n}\n",
        encoding="utf-8")
    (arch / "hld_proto.md").write_text(
        "## 协议冻结\n"
        "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| MsgRelinkOnStart | 1400 | S→C | ② | state | end_wait, start_game |\n"
        "| MsgRelinkScene | 2080 | S→C | ③ | state | %s |\n" % fields,
        encoding="utf-8")
    return module


PARENT_TWO = """
message MsgRelinkOnGameIdle {
  enum MSGID { ID = 1479; }
  int32 flag = 1;
}
message MsgRelinkOnStart {
  enum MSGID { ID = 1480; }
  int32 end_wait = 1;
  int32 start_game = 2;
}
message MsgRelinkOnTake {
  enum MSGID { ID = 1481; }
  int32 wall_mah = 1;
  int32 take = 2;
}
"""

FLOW_TWO = FLOW + "| 2 | 2 | 摸 | take |\n"


def _covers(flat: bool) -> list[dict]:
    start = {"stage": "Start", "message": "MsgRelinkOnStart", "fields": ["end_wait", "start_game"]}
    take = {"stage": "Take", "message": "MsgRelinkOnTake", "fields": ["wall_mah", "take"]}
    if not flat:
        start["field"] = "start_relink"
        take["field"] = "take_relink"
    return [start, take]


def _play_module(root: Path, *, fields: str, covers: list[dict], extra_rows: str = "",
                 play_proto: str = "") -> Path:
    module = root / "42324"
    arch = module / "contract"
    runtime = arch / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    (arch / "hld_flow.md").write_text(FLOW_TWO, encoding="utf-8")
    (runtime / "xyid_window.md").write_text(
        WINDOW + "| play_relink_begin | 2080 |\n| play_last | 2136 |\n", encoding="utf-8")
    (runtime / "relink_fields.yaml").write_text(
        yaml.safe_dump({"version": 1, "base": [], "state_stage": {"player_score": "Start"},
                        "one_off": {}, "scalar_fields": {"Take": []}, "parent_covers": covers},
                       allow_unicode=True),
        encoding="utf-8")
    (arch / "hld_proto.md").write_text(
        "## 协议冻结\n"
        "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| MsgRelinkOnStart | 1480 | S→C | ② | state | end_wait, start_game |\n"
        "| MsgRelinkOnTake | 1481 | S→C | ② | state | wall_mah, take |\n"
        "| MsgFooS | 1301 | S→C | ② | state | foo |\n"
        "| MsgBarRec | 1302 | S→C | ② | state | bar |\n"
        "| MsgSeriesRelink | 1482 | S→C | ② | state | bag |\n"
        "| MsgRelinkScene | 2080 | S→C | ③ | state | %s |\n%s" % (fields, extra_rows),
        encoding="utf-8")
    if play_proto:
        proto = arch / "protocol"
        proto.mkdir(exist_ok=True)
        (proto / "play.proto").write_text(play_proto, encoding="utf-8")
    return module


def _series_proto(root: Path, series: str, text: str) -> Path:
    code = root / "code"
    dest = code / "src" / ("game_%s" % series) / "common_game" / "protocol" / ("%s_protocol.proto" % series)
    dest.parent.mkdir(parents=True)
    dest.write_text(text, encoding="utf-8")
    return code


def test_parent_selection_preserves_frozen_series_state(tmp_path):
    spec = importlib.util.spec_from_file_location("relink_parent_state", SCRIPT)
    checker = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(checker)
    code = _series_proto(tmp_path, "demo", "message MsgSeriesRelink { int32 state = 1; }")
    parent = code / "src/mah_frame/protocol/lml_protocol.proto"
    parent.parent.mkdir(parents=True)
    parent.write_text("message MsgBaseRelink { int32 state = 1; }", encoding="utf-8")
    series = code / "src/game_demo/common_game/protocol/demo_protocol.proto"
    assert checker.resolve_parent_proto_paths([], str(code), "demo", "new") == [parent]
    assert checker.resolve_parent_proto_paths([], str(code), "demo", "existing") == [series]
    assert checker.resolve_parent_proto_paths([str(parent)], str(code), "demo", "existing") == [parent]
    parent.unlink()
    assert checker.resolve_parent_proto_paths([], str(code), "demo", "new") == []


def test_new_series_uses_base_after_series_proto_sync(tmp_path):
    code = _series_proto(tmp_path, "demo", "message MsgCurrentRelink { int32 state = 1; }")
    parent = code / "src/mah_frame/protocol/lml_protocol.proto"
    parent.parent.mkdir(parents=True)
    parent.write_text(PARENT_TWO, encoding="utf-8")
    module = _play_module(tmp_path, fields="state, player_score, start_relink, take_relink, foo_s, bar_rec",
                          covers=_covers(False))
    ownership = module / "contract/runtime/code_ownership.yaml"
    ownership.write_text("series_state: new\n", encoding="utf-8")
    rc, out = _run(module, ["--code-root", str(code), "--series", "demo"])
    assert rc == 0, out
    ownership.write_text("series_state: existing\n", encoding="utf-8")
    rc, out = _run(module, ["--code-root", str(code), "--series", "demo"])
    assert rc != 0 and "父协议无此 Relink" in out, out


def _single_parent_cases() -> None:
    fields = "state, player_score, start_relink, take_relink, foo_s, bar_rec"
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        parent = root / "parent.proto"
        parent.write_text(PARENT_TWO, encoding="utf-8")
        module = _play_module(root, fields=fields, covers=_covers(False))
        rc, out = _run(module, ["--parent-proto", str(parent)])
        assert rc == 0, out
        covers = _covers(False)
        covers[0]["fields"] = ["end_wait"]
        module = _play_module(root, fields=fields, covers=covers)
        rc, out = _run(module, ["--parent-proto", str(parent)])
        assert rc != 0 and "缺字段" in out, out

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        parent = root / "parent.proto"
        parent.write_text(PARENT_TWO, encoding="utf-8")
        module = _play_module(root, fields=fields, covers=_covers(False)[:1])
        rc, out = _run(module, ["--parent-proto", str(parent)])
        assert rc != 0 and "漏父消息" in out and "MsgRelinkOnTake" in out, out

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        parent = root / "parent.proto"
        parent.write_text(PARENT_TWO, encoding="utf-8")
        flat_fields = "state, player_score, end_wait, start_game, wall_mah, take, foo_s, bar_rec"
        module = _play_module(root, fields=flat_fields, covers=_covers(True))
        rc, out = _run(module, ["--parent-proto", str(parent)])
        assert rc == 0, out

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        parent = root / "parent.proto"
        parent.write_text(PARENT_TWO, encoding="utf-8")
        extra = "| MsgRelinkExtra | 2081 | S→C | ③ | state | state |\n"
        module = _play_module(root, fields=fields, covers=_covers(False), extra_rows=extra)
        rc, out = _run(module, ["--parent-proto", str(parent)])
        assert rc != 0 and "恰好一条" in out, out

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        parent = root / "parent.proto"
        parent.write_text(PARENT_TWO, encoding="utf-8")
        module = _play_module(root, fields="state, player_score, start_relink, take_relink, foo_s",
                              covers=_covers(False))
        rc, out = _run(module, ["--parent-proto", str(parent)])
        assert rc != 0 and "未进任何 Relink" in out, out

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        parent = root / "parent.proto"
        parent.write_text(PARENT_TWO, encoding="utf-8")
        body = (
            "message MsgRelinkScene {\n enum MSGID { ID = 2080; }\n"
            " int32 state = 1;\n int32 start_relink = 2;\n"
            " MsgRelinkOnTake take_relink = 3;\n int32 player_score = 4;\n"
            " int32 foo_s = 5;\n MsgBarRec bar_rec = 6;\n}\n"
        )
        module = _play_module(root, fields=fields, covers=_covers(False), play_proto=body)
        rc, out = _run_proto(module, ["--parent-proto", str(parent)])
        assert rc != 0 and "不是父消息" in out, out
        good = body.replace("int32 start_relink = 2;", "MsgRelinkOnStart start_relink = 2;")
        module = _play_module(root, fields=fields, covers=_covers(False), play_proto=good)
        rc, out = _run_proto(module, ["--parent-proto", str(parent)])
        assert rc == 0, out

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        code = _series_proto(root, "hzmj", PARENT_TWO)
        module = _play_module(root, fields=fields, covers=_covers(False))
        rc, out = _run(module, ["--code-root", str(code), "--series", "hzmj"])
        assert rc == 0, out
        module = _play_module(root, fields=fields, covers=_covers(False)[:1])
        rc, out = _run(module, ["--code-root", str(code), "--series", "hzmj"])
        assert rc != 0 and "漏父消息" in out, out

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        code = _series_proto(root, "hzmj", "message MsgRelinkOnGameIdle {\n int32 flag = 1;\n}\n")
        frame = code / "src" / "mah_frame" / "protocol" / "lml_protocol.proto"
        frame.parent.mkdir(parents=True)
        frame.write_text(
            "message RelinkSceneBase {\n int32 end_wait = 1;\n int32 start_game = 2;\n}\n",
            encoding="utf-8")
        covers = [{"stage": "Start", "message": "RelinkSceneBase", "field": "base_relink",
                   "fields": ["end_wait", "start_game"]}]
        module = root / "42324"
        arch = module / "contract"
        runtime = arch / "runtime"
        runtime.mkdir(parents=True)
        (arch / "hld_flow.md").write_text(FLOW, encoding="utf-8")
        (runtime / "xyid_window.md").write_text(
            WINDOW + "| play_relink_begin | 2080 |\n| play_last | 2136 |\n", encoding="utf-8")
        (runtime / "relink_fields.yaml").write_text(
            yaml.safe_dump({"version": 1, "base": [], "state_stage": {"player_score": "Start"},
                            "one_off": {}, "parent_covers": covers}, allow_unicode=True),
            encoding="utf-8")
        (arch / "hld_proto.md").write_text(
            "## 协议冻结\n"
            "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| MsgRelinkScene | 2080 | S→C | ③ | state | state, player_score, base_relink |\n",
            encoding="utf-8")
        rc, out = _run(module, ["--code-root", str(code), "--series", "hzmj"])
        assert rc == 0, out

    repo = next(p for p in SCRIPT.resolve().parents if ((p / "SKILL.md").is_file() and (p / "scripts").is_dir()))
    gate_yaml = repo / "skills/freeze-contract/4-contract-proto-skill/references/yaml/gate.yaml"
    stage = repo / "scripts/common/tool-common-stage-gate.py"
    doc = yaml.safe_load(gate_yaml.read_text(encoding="utf-8"))
    relink = next(row for row in doc["groups"]["proto"] if row["name"] == "relink")
    assert relink["requires"] == ["module_dir", "code_root", "series"], relink
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        code = _series_proto(root, "hzmj", PARENT_TWO)
        body = (
            "message MsgRelinkScene {\n enum MSGID { ID = 2080; }\n"
            " int32 state = 1;\n int32 player_score = 2;\n"
            " MsgRelinkOnStart start_relink = 3;\n MsgRelinkOnTake take_relink = 4;\n"
            " int32 foo_s = 5;\n MsgBarRec bar_rec = 6;\n}\n"
        )
        module = _play_module(root, fields=fields, covers=_covers(False), play_proto=body)
        miss = subprocess.run(
            [sys.executable, str(stage), "--manifest", str(gate_yaml), "--check", "relink",
             "--module-dir", str(module)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        assert miss.returncode != 0 and "MISS" in (miss.stdout + miss.stderr), miss.stdout + miss.stderr
        ok = subprocess.run(
            [sys.executable, str(stage), "--manifest", str(gate_yaml), "--check", "relink",
             "--module-dir", str(module), "--code-root", str(code), "--series", "hzmj"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        assert ok.returncode == 0, ok.stdout + ok.stderr
        both_stages = [
            {"stage": "Start", "message": "MsgRelinkOnStart", "field": "start_relink",
             "fields": ["end_wait", "start_game"]},
            {"stage": "Take", "message": "MsgRelinkOnStart", "field": "start_relink",
             "fields": ["end_wait", "start_game"]},
        ]
        module = _play_module(root, fields=fields, covers=both_stages, play_proto=body)
        bad = subprocess.run(
            [sys.executable, str(stage), "--manifest", str(gate_yaml), "--check", "relink",
             "--module-dir", str(module), "--code-root", str(code), "--series", "hzmj"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        report = (module / "contract" / "runtime" / "relink_check.md").read_text(encoding="utf-8")
        assert bad.returncode != 0 and "漏父消息" in report and "MsgRelinkOnTake" in report, report


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        module = _single_relink_module(root, "state, start_relink, player_score")
        parent = ["--parent-proto", str(root / "parent_start.proto")]
        rc, out = _run(module, parent)
        assert rc == 0, out
        rc, out = _run(module)
        assert rc != 0 and "缺父协议" in out, out

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        module = _single_relink_module(root, "state, start_relink")
        rc, out = _run(module, ["--parent-proto", str(root / "parent_start.proto")])
        assert rc != 0 and "单条 Relink 缺字段" in out, out

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        module = _single_relink_module(root, "state, start_relink, player_score")
        (module / "contract" / "runtime" / "relink_fields.yaml").unlink()
        rc, out = _run(module, ["--parent-proto", str(root / "parent_start.proto")])
        assert rc != 0 and "relink_fields" in out, out

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        module = _single_relink_module(root, "state, start_relink, player_score")
        (module / "contract" / "runtime" / "relink_fields.yaml").write_text("one_off: [\n", encoding="utf-8")
        rc, out = _run(module, ["--parent-proto", str(root / "parent_start.proto")])
        assert rc != 0 and "无法解析" in out, out

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        module = _single_relink_module(root, "state, start_relink, player_score")
        (module / "contract" / "runtime" / "relink_fields.yaml").write_text(
            yaml.safe_dump({"version": 1, "base": "", "state_stage": {}, "one_off": {}}),
            encoding="utf-8")
        rc, out = _run(module, ["--parent-proto", str(root / "parent_start.proto")])
        assert rc != 0 and "base" in out, out

    _single_parent_cases()

    test_embedded_parent_state_replaces_sibling_state()
    print("PASS relink")
    return 0


def test_embedded_parent_state_replaces_sibling_state():
    import importlib.util
    spec = importlib.util.spec_from_file_location("relink_check", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.embedded_parent_carries_state([
        {"stage": "Start", "message": "RelinkSceneBase", "field": "base",
         "fields": ["state", "end_wait"]}
    ])
    assert not mod.embedded_parent_carries_state([
        {"stage": "Start", "message": "MsgRelinkOnStart", "fields": ["state", "end_wait"]}
    ])


def test_relink_contract():
    assert main() == 0


if __name__ == "__main__":
    raise SystemExit(main())

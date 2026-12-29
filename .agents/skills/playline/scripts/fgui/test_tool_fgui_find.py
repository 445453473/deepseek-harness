#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fgui-find 回归：按控件名返回文件；缺 assets 目录报错。"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("tool_fgui_find", HERE / "tool-fgui-find.py")
FGUI = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(FGUI)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def fixture(tmp_path: Path) -> Path:
    client = tmp_path / "client"
    assets = client / "fgui_game/fgui_game_42320/assets"
    _write(assets / "pkg_player/package.xml", """<?xml version="1.0"?>
<packageDescription id="p1">
  <resources>
    <component id="c1" name="PlayerView.xml" path="/" exported="true"/>
    <component id="c2" name="HandCards.xml" path="/component/" exported="true"/>
  </resources>
</packageDescription>
""")
    _write(assets / "pkg_player/PlayerView.xml", """<?xml version="1.0"?>
<component size="800,600">
  <controller name="C_Bank"/>
  <text id="t1" name="KW_Text_LaoShu" text="x1"/>
  <component id="c9" name="C_IsBank"/>
</component>
""")
    mod = tmp_path / "42332"
    _write(mod / "change.yaml",
           "game_info:\n  game_id: '42332'\n  client_res_id: '42320'\n"
           "project_info:\n  client_code_root: '%s'\n" % client)
    return mod


def test_find_component_and_node(tmp_path):
    mod = fixture(tmp_path)
    out = tmp_path / "out.json"
    rc = FGUI.main(["--module-dir", str(mod), "--pattern", "KW_Text_LaoShu",
                    "--pattern", "HandCards", "--out", str(out)])
    assert rc == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    names = {(m["kind"], m["name"]) for m in data["matches"]}
    assert ("node", "KW_Text_LaoShu") in names
    assert ("component", "HandCards.xml") in names
    assert data["scanned_xml"] == 2


def test_find_missing_assets(tmp_path):
    mod = fixture(tmp_path)
    (mod / "change.yaml").write_text(
        "game_info:\n  game_id: '42332'\n  client_res_id: '99999'\n"
        "project_info:\n  client_code_root: '%s'\n" % (tmp_path / "client"), encoding="utf-8")
    assert FGUI.main(["--module-dir", str(mod), "--pattern", "X"]) == 2


def test_find_zero_hits_is_ok(tmp_path):
    mod = fixture(tmp_path)
    out = tmp_path / "o.json"
    assert FGUI.main(["--module-dir", str(mod), "--pattern", "NoSuchThing",
                      "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["count"] == 0

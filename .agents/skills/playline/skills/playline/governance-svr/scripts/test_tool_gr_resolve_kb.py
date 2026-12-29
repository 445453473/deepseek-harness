# -*- coding: utf-8 -*-

# @xc.asset id: test_tool-gr-resolve-kb
# @purpose: Unit tests for card kind infer and profile prefix

from __future__ import annotations

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_MOD_PATH = _HERE / "tool-gr-resolve-kb.py"


def _load():
    spec = importlib.util.spec_from_file_location("tool_gr_resolve_kb", _MOD_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load resolve")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


_MOD = _load()


class ResolveTests(unittest.TestCase):
    def test_infer(self) -> None:
        self.assertEqual(_MOD.infer_card("base/steps/how-hu.md"), "how")
        self.assertEqual(_MOD.infer_card("base/steps/fact-steps.md"), "fact")
        self.assertEqual(_MOD.infer_card("base/protocol/ref-error-code.md"), "ref")
        self.assertEqual(_MOD.infer_card("some-skill/SKILL.md"), "skill")
        self.assertEqual(_MOD.infer_card("some-skill/scripts/tool-example.py"), "script")

    def test_prefix_uses_project_profile(self) -> None:
        self.assertEqual(_MOD.kb_prefix(), "knowledge/frameworks/server")

    def test_other_profile_not_hand_passed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            info = root / "req" / "xc_spce_info.json"
            info.parent.mkdir(parents=True)
            info.write_text(
                json.dumps(
                    {
                        "project_profile": "game-cards",
                        "project_info": {"knowledge_root_path": "kb"},
                    }
                ),
                encoding="utf-8",
            )
            kb = root / "packs" / "game-cards" / "frameworks" / "server"
            kb.mkdir(parents=True)
            prefix = _MOD.kb_prefix(root)
            self.assertEqual(prefix, "knowledge/frameworks/server")
            self.assertNotIn("game-mahjong", prefix)

    def test_missing_profile_stops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                _MOD.kb_prefix(Path(tmp))

    def test_expand_placeholder_and_literal(self) -> None:
        raw = "knowledge/frameworks/server/base/steps/how-hu.md"
        self.assertEqual(
            _MOD.expand_kb_path(raw),
            "knowledge/frameworks/server/base/steps/how-hu.md",
        )
        leftover = "knowledge/frameworks/server/base/steps/how-hu.md"
        self.assertEqual(
            _MOD.expand_kb_path(leftover),
            "knowledge/frameworks/server/base/steps/how-hu.md",
        )

    def test_expand_other_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            info = root / "req" / "xc_spce_info.json"
            info.parent.mkdir(parents=True)
            info.write_text(
                json.dumps(
                    {
                        "project_profile": "game-cards",
                        "project_info": {"knowledge_root_path": "kb"},
                    }
                ),
                encoding="utf-8",
            )
            kb = root / "packs" / "game-cards" / "frameworks" / "server"
            kb.mkdir(parents=True)
            raw = "knowledge/frameworks/server/base/steps/how-hu.md"
            out = _MOD.expand_kb_path(raw, root)
            self.assertEqual(out, "knowledge/frameworks/server/base/steps/how-hu.md")
            leftover = "knowledge/frameworks/server/base/steps/how-hu.md"
            self.assertEqual(_MOD.expand_kb_path(leftover, root), out)


if __name__ == "__main__":
    raise SystemExit(unittest.main())

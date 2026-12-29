# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from pack import check_pack, knowledge_root, pack_root  # noqa: E402


def _write_pack(root: Path, pack_type: str, client: bool = False) -> Path:
    pack = root / "packs" / pack_type
    (pack / "frameworks" / "server").mkdir(parents=True)
    (pack / "specs").mkdir()
    (pack / "template").mkdir()
    (pack / "stage-yaml").mkdir()
    if client:
        (pack / "frameworks" / "client").mkdir(parents=True)
        (pack / "frameworks" / "test").mkdir(parents=True)
    (pack / "pack.yaml").write_text(
        "type: %s\nstandard: 1\ntitle: demo\n" % pack_type, encoding="utf-8"
    )
    (pack / "README.md").write_text("demo\n", encoding="utf-8")
    lanes = "    server: true\n    client: %s\n    test: %s\n" % (
        "true" if client else "false",
        "true" if client else "false",
    )
    (pack / "profile.yaml").write_text(
        "common:\n  profile: %s\n  lanes:\n%s" % (pack_type, lanes),
        encoding="utf-8",
    )
    return pack


class PackTests(unittest.TestCase):
    def test_fixed_path_and_type_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            _write_pack(ws, "game-demo")
            (ws / "req").mkdir()
            (ws / "req" / "xc_spce_info.json").write_text(
                '{"project_profile":"game-demo"}', encoding="utf-8"
            )
            old = os.environ.get("PLAYLINE_WORKSPACE")
            os.environ["PLAYLINE_WORKSPACE"] = str(ws)
            try:
                self.assertEqual(pack_root("game-demo"), ws / "packs" / "game-demo")
                self.assertEqual(knowledge_root(), ws / "packs" / "game-demo")
                self.assertEqual(check_pack(ws / "packs" / "game-demo"), [])
            finally:
                if old is None:
                    os.environ.pop("PLAYLINE_WORKSPACE", None)
                else:
                    os.environ["PLAYLINE_WORKSPACE"] = old

    def test_missing_client_lane_dir_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pack = _write_pack(Path(tmp), "game-demo", client=True)
            (pack / "frameworks" / "client").rmdir()
            errors = check_pack(pack)
            self.assertTrue(any("frameworks/client" in item for item in errors))


if __name__ == "__main__":
    unittest.main()

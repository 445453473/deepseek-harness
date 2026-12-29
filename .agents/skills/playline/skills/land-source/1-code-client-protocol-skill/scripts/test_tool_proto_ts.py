# -*- coding: utf-8 -*-
import importlib.util
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-proto-ts.py")
SPEC = importlib.util.spec_from_file_location("tool_proto_ts", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class ProtocolWriteDecisionTest(unittest.TestCase):
    def test_declared_create_overwrites(self):
        self.assertEqual(MODULE.protocol_write_decision("create", True), "write")
        self.assertEqual(MODULE.protocol_write_decision("regenerate", False), "write")

    def test_declared_edit_does_not_overwrite(self):
        self.assertEqual(MODULE.protocol_write_decision("edit", True), "skip")
        self.assertEqual(MODULE.protocol_write_decision("no-change", False), "skip")

    def test_undeclared_missing_file_is_compiled(self):
        self.assertEqual(MODULE.protocol_write_decision(None, False), "write")

    def test_undeclared_existing_file_is_kept(self):
        self.assertEqual(MODULE.protocol_write_decision(None, True), "skip")


_MAHJONG_RENAME = {
    "series_proto": "common_protocol",
    "game_proto": "simple_protocol",
    "text": [
        ["SIMPLE_XYID", "{GAME}_XYID"],
        ["COMMON_XYID", "{SERIES}_XYID"],
        ["COMMON_RELINK", "{SERIES}_RELINK"],
        ["COMMON_FIRST", "{SERIES}_FIRST"],
        ["simple 玩法", "{game} 玩法"],
    ],
}


class BaselineProtocolRetireTest(unittest.TestCase):
    def test_plan_maps_template_names(self):
        plans = MODULE.baseline_protocol_retires(_MAHJONG_RENAME, "ynmjong", "feixiaoji")
        by_old = {item["old"]: item for item in plans}
        self.assertEqual(by_old["common_protocol"]["new"], "ynmjong_protocol")
        self.assertIn(("COMMON_XYID", "YNMJONG_XYID"), by_old["common_protocol"]["pairs"])
        self.assertIn(("COMMON_RELINK", "YNMJONG_RELINK"), by_old["common_protocol"]["pairs"])
        self.assertEqual(by_old["simple_protocol"]["new"], "feixiaoji_protocol")
        self.assertIn(("SIMPLE_XYID", "FEIXIAOJI_XYID"), by_old["simple_protocol"]["pairs"])
        self.assertTrue(all("玩法" not in pair[0] for pair in by_old["common_protocol"]["pairs"]))

    def test_zipai_without_series_proto_keeps_common(self):
        plans = MODULE.baseline_protocol_retires({"game_proto": "simple_protocol"}, "zipai", "paohuzi")
        self.assertEqual([item["old"] for item in plans], ["simple_protocol"])

    def _tree(self) -> Path:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        protocol = root / "assets" / "42355" / "script" / "protocol"
        protocol.mkdir(parents=True)
        (protocol / "ynmjong_protocol.ts").write_text("export enum YNMJONG_XYID {}\n", encoding="utf-8")
        (protocol / "feixiaoji_protocol.ts").write_text("export enum FEIXIAOJI_XYID {}\n", encoding="utf-8")
        (protocol / "common_protocol.ts").write_text("export enum COMMON_XYID {}\n", encoding="utf-8")
        (protocol / "common_protocol.ts.meta").write_text("{}\n", encoding="utf-8")
        (protocol / "simple_protocol.ts.meta").write_text("{}\n", encoding="utf-8")
        cmd = protocol / "gameCmd" / "YunNanSettleCmd.ts"
        cmd.parent.mkdir()
        cmd.write_text(
            'import { COMMON_XYID, MsgSettle } from "../common_protocol";\n'
            "xyid = COMMON_XYID.COMMON_SETTLE;\n",
            encoding="utf-8",
        )
        relink = protocol / "recoverCmd" / "YunNanRelinkCmdBase.ts"
        relink.parent.mkdir()
        relink.write_text(
            'import { COMMON_XYID as C } from "../common_protocol";\n'
            "xyid = C.COMMON_RELINK_SCENE;\n",
            encoding="utf-8",
        )
        return root

    def test_deletes_template_and_retargets_imports(self):
        root = self._tree()
        protocol = root / "assets" / "42355" / "script" / "protocol"
        notes = MODULE.apply_baseline_protocol_retire(
            protocol,
            root / "assets" / "42355",
            MODULE.baseline_protocol_retires(_MAHJONG_RENAME, "ynmjong", "feixiaoji"),
            {"ynmjong_protocol", "feixiaoji_protocol"},
        )
        self.assertFalse((protocol / "common_protocol.ts").exists())
        self.assertFalse((protocol / "common_protocol.ts.meta").exists())
        self.assertFalse((protocol / "simple_protocol.ts.meta").exists())
        settle = (protocol / "gameCmd" / "YunNanSettleCmd.ts").read_text(encoding="utf-8")
        self.assertIn('from "../ynmjong_protocol"', settle)
        self.assertIn("YNMJONG_XYID.COMMON_SETTLE", settle)
        relink = (protocol / "recoverCmd" / "YunNanRelinkCmdBase.ts").read_text(encoding="utf-8")
        self.assertIn("YNMJONG_XYID as C", relink)
        self.assertIn("C.YNMJONG_RELINK_SCENE", relink)
        self.assertTrue(any(note.startswith("delete ") for note in notes))

    def test_refuses_scan_root_that_contains_template(self):
        root = self._tree()
        protocol = root / "assets" / "42355" / "script" / "protocol"
        template = root / "assets" / "10001" / "script" / "control" / "XxxController.ts"
        template.parent.mkdir(parents=True)
        original = (
            'import { COMMON_XYID } from "../protocol/common_protocol";\n'
            "xyid = COMMON_XYID.COMMON_SETTLE;\n"
        )
        template.write_text(original, encoding="utf-8")
        play_cmd = (protocol / "gameCmd" / "YunNanSettleCmd.ts").read_text(encoding="utf-8")
        with self.assertRaises(MODULE.TemplateWriteForbidden):
            MODULE.apply_baseline_protocol_retire(
                protocol,
                root / "assets",
                MODULE.baseline_protocol_retires(_MAHJONG_RENAME, "ynmjong", "feixiaoji"),
                {"ynmjong_protocol", "feixiaoji_protocol"},
                [root / "assets" / "10001"],
            )
        self.assertEqual(template.read_text(encoding="utf-8"), original)
        self.assertEqual((protocol / "gameCmd" / "YunNanSettleCmd.ts").read_text(encoding="utf-8"), play_cmd)
        self.assertTrue((protocol / "common_protocol.ts").is_file())

    def test_refuses_when_play_bundle_is_the_template(self):
        root = self._tree()
        protocol = root / "assets" / "10001" / "script" / "protocol"
        protocol.mkdir(parents=True)
        template = root / "assets" / "10001" / "script" / "control" / "XxxController.ts"
        template.parent.mkdir(parents=True)
        original = 'import { COMMON_XYID } from "../protocol/common_protocol";\n'
        template.write_text(original, encoding="utf-8")
        with self.assertRaises(MODULE.TemplateWriteForbidden):
            MODULE.apply_baseline_protocol_retire(
                protocol,
                root / "assets" / "10001",
                MODULE.baseline_protocol_retires(_MAHJONG_RENAME, "ynmjong", "feixiaoji"),
                {"ynmjong_protocol"},
                [root / "assets" / "10001"],
            )
        self.assertEqual(template.read_text(encoding="utf-8"), original)

    def test_keeps_template_until_replacement_exists(self):
        root = self._tree()
        protocol = root / "assets" / "42355" / "script" / "protocol"
        (protocol / "ynmjong_protocol.ts").unlink()
        MODULE.apply_baseline_protocol_retire(
            protocol,
            root / "assets" / "42355",
            MODULE.baseline_protocol_retires(_MAHJONG_RENAME, "ynmjong", "feixiaoji"),
            {"feixiaoji_protocol"},
        )
        self.assertTrue((protocol / "common_protocol.ts").is_file())
        self.assertFalse((protocol / "simple_protocol.ts.meta").exists())
        settle = (protocol / "gameCmd" / "YunNanSettleCmd.ts").read_text(encoding="utf-8")
        self.assertIn("common_protocol", settle)

    def test_rewrite_stays_inside_current_bundle(self):
        root = self._tree()
        protocol = root / "assets" / "42355" / "script" / "protocol"
        baseline = root / "assets" / "10001" / "script" / "control" / "XxxController.ts"
        baseline.parent.mkdir(parents=True)
        baseline.write_text(
            'import { COMMON_XYID } from "../../protocol/common_protocol";\n'
            "xyid = COMMON_XYID.COMMON_SETTLE;\n",
            encoding="utf-8",
        )
        baseline_proto = root / "assets" / "10001" / "script" / "protocol" / "common_protocol.ts"
        baseline_proto.parent.mkdir(parents=True)
        baseline_proto.write_text("export enum COMMON_XYID {}\n", encoding="utf-8")
        bundle = MODULE.client_bundle_root(protocol)
        self.assertEqual(bundle, root / "assets" / "42355")
        MODULE.apply_baseline_protocol_retire(
            protocol,
            bundle,
            MODULE.baseline_protocol_retires(_MAHJONG_RENAME, "ynmjong", "feixiaoji"),
            {"ynmjong_protocol", "feixiaoji_protocol"},
        )
        kept = baseline.read_text(encoding="utf-8")
        self.assertIn("common_protocol", kept)
        self.assertIn("COMMON_XYID", kept)
        self.assertTrue(baseline_proto.is_file())
        settle = (protocol / "gameCmd" / "YunNanSettleCmd.ts").read_text(encoding="utf-8")
        self.assertIn("ynmjong_protocol", settle)

    def test_keeps_template_when_it_is_still_compiled(self):
        root = self._tree()
        protocol = root / "assets" / "42355" / "script" / "protocol"
        MODULE.apply_baseline_protocol_retire(
            protocol,
            root / "assets" / "42355",
            MODULE.baseline_protocol_retires(_MAHJONG_RENAME, "ynmjong", "feixiaoji"),
            {"common_protocol", "ynmjong_protocol", "feixiaoji_protocol"},
        )
        self.assertTrue((protocol / "common_protocol.ts").is_file())


if __name__ == "__main__":
    unittest.main()

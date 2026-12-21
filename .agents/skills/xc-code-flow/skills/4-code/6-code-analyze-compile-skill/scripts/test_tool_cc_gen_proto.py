# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


def _load():
    path = Path(__file__).resolve().parent / "tool-cc-gen-proto.py"
    spec = importlib.util.spec_from_file_location("tool_cc_gen_proto", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


class GenProtoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.impl = _load()

    def test_protoc_name_windows(self) -> None:
        self.assertEqual(self.impl.protoc_name("win32"), "protoc.exe")

    def test_protoc_name_mac(self) -> None:
        self.assertEqual(self.impl.protoc_name("darwin"), "protoc")

    def test_protoc_name_linux(self) -> None:
        self.assertEqual(self.impl.protoc_name("linux"), "protoc")
        self.assertTrue(self.impl.is_linux("linux"))
        self.assertTrue(self.impl.is_linux("linux2"))
        self.assertFalse(self.impl.is_linux("darwin"))

    def test_resolve_protoc_two_levels_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code_root = Path(tmp) / "Logic" / "mahjong_server"
            code_root.mkdir(parents=True)
            win = self.impl.bundled_protoc(code_root, "win32")
            mac = self.impl.bundled_protoc(code_root, "darwin")
            self.assertEqual(win.name, "protoc.exe")
            self.assertEqual(mac.name, "protoc")
            expect = (Path(tmp) / "lib" / "tools3rd").resolve()
            self.assertEqual(win.parent, expect)
            self.assertEqual(mac.parent, expect)

    def test_mac_skips_linux_elf_uses_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code_root = root / "Logic" / "mahjong_server"
            code_root.mkdir(parents=True)
            bundled = root / "lib" / "tools3rd" / "protoc"
            bundled.parent.mkdir(parents=True)
            bundled.write_bytes(b"\x7fELF" + b"\x00" * 8)
            host = root / "brew" / "protoc"
            host.parent.mkdir(parents=True)
            host.write_bytes(b"\xcf\xfa\xed\xfe" + b"\x00" * 8)
            with mock.patch.object(self.impl, "path_protoc", return_value=host):
                got = self.impl.resolve_protoc(code_root, "darwin")
            self.assertEqual(got, host)

    def test_linux_uses_bundled_elf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code_root = root / "Logic" / "mahjong_server"
            code_root.mkdir(parents=True)
            bundled = root / "lib" / "tools3rd" / "protoc"
            bundled.parent.mkdir(parents=True)
            bundled.write_bytes(b"\x7fELF" + b"\x00" * 8)
            with mock.patch.object(self.impl, "path_protoc", return_value=None):
                got = self.impl.resolve_protoc(code_root, "linux")
            self.assertEqual(got.resolve(), bundled.resolve())

    def test_linux_falls_back_to_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code_root = root / "Logic" / "mahjong_server"
            code_root.mkdir(parents=True)
            (root / "lib" / "tools3rd").mkdir(parents=True)
            host = root / "usr" / "bin" / "protoc"
            host.parent.mkdir(parents=True)
            host.write_bytes(b"\x7fELF" + b"\x00" * 8)
            with mock.patch.object(self.impl, "path_protoc", return_value=host):
                got = self.impl.resolve_protoc(code_root, "linux")
            self.assertEqual(got, host)

    def test_is_native_magic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pe = Path(tmp) / "protoc.exe"
            elf = Path(tmp) / "protoc"
            macho = Path(tmp) / "protoc-mac"
            pe.write_bytes(b"MZ" + b"\x00" * 8)
            elf.write_bytes(b"\x7fELF" + b"\x00" * 8)
            macho.write_bytes(b"\xcf\xfa\xed\xfe" + b"\x00" * 8)
            self.assertTrue(self.impl.is_native_protoc(pe, "win32"))
            self.assertFalse(self.impl.is_native_protoc(elf, "darwin"))
            self.assertTrue(self.impl.is_native_protoc(macho, "darwin"))
            self.assertFalse(self.impl.is_native_protoc(pe, "darwin"))
            self.assertTrue(self.impl.is_native_protoc(elf, "linux"))
            self.assertFalse(self.impl.is_native_protoc(pe, "linux"))
            self.assertFalse(self.impl.is_native_protoc(macho, "linux"))

    def test_build_cmd_matches_bat(self) -> None:
        cmd = self.impl.build_cmd(Path("/lib/tools3rd/protoc"), "game_hzmj/a.proto")
        self.assertEqual(
            cmd,
            [
                str(Path("/lib/tools3rd/protoc")),
                "--proto_path=.",
                "--proto_path=games",
                "--cpp_out=.",
                "game_hzmj/a.proto",
            ],
        )

    def test_missing_protoc_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            code_root = Path(tmp) / "Logic" / "mahjong_server"
            (code_root / "src").mkdir(parents=True)
            rc = self.impl.main(["--code-root", str(code_root)])
            self.assertEqual(rc, 2)

    def test_missing_proto_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code_root = root / "Logic" / "mahjong_server"
            (code_root / "src").mkdir(parents=True)
            protoc = root / "lib" / "tools3rd" / "protoc.exe"
            protoc.parent.mkdir(parents=True)
            protoc.write_bytes(b"MZ" + b"\x00" * 8)
            with mock.patch.object(self.impl, "resolve_protoc", return_value=protoc):
                rc = self.impl.main(["--code-root", str(code_root)])
            self.assertEqual(rc, 2)

    def test_protoc_ok_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code_root = root / "Logic" / "mahjong_server"
            proto = code_root / "src" / "game_hzmj" / "a.proto"
            proto.parent.mkdir(parents=True)
            proto.write_text('syntax = "proto3";\n', encoding="utf-8")
            protoc = root / "lib" / "tools3rd" / "protoc.exe"
            protoc.parent.mkdir(parents=True)
            protoc.write_bytes(b"MZ" + b"\x00" * 8)
            fake = SimpleNamespace(returncode=0, stdout="ok\n", stderr="")
            with mock.patch.object(self.impl, "resolve_protoc", return_value=protoc):
                with mock.patch.object(self.impl, "_run_protoc", return_value=fake) as run:
                    rc = self.impl.main(["--code-root", str(code_root)])
            self.assertEqual(rc, 0)
            run.assert_called_once()
            cmd = run.call_args[0][0]
            self.assertEqual(cmd[-1], "game_hzmj/a.proto")
            self.assertIn("--cpp_out=.", cmd)

    def test_protoc_fail_stops(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code_root = root / "Logic" / "mahjong_server"
            proto = code_root / "src" / "a.proto"
            proto.parent.mkdir(parents=True)
            proto.write_text('syntax = "proto3";\n', encoding="utf-8")
            protoc = root / "lib" / "tools3rd" / "protoc"
            protoc.parent.mkdir(parents=True)
            protoc.write_bytes(b"MZ" + b"\x00" * 8)
            fake = SimpleNamespace(returncode=1, stdout="", stderr="boom")
            out = root / "out.json"
            with mock.patch.object(self.impl, "resolve_protoc", return_value=protoc):
                with mock.patch.object(self.impl, "_run_protoc", return_value=fake):
                    rc = self.impl.main(
                        ["--code-root", str(code_root), "--out", str(out)]
                    )
            self.assertEqual(rc, 2)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "FAIL")
            self.assertTrue(any("⛔" in e for e in data["errors"]))


if __name__ == "__main__":
    unittest.main()

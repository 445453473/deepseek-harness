# -*- coding: utf-8 -*-
"""运行目录要带上子模块工作区和 cocoscli 忽略产物。"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_workspace import WorkspaceError, _attach_submodules, materialize_cocoscli, pin_identity, remove_run_workspace


def _git(repo, *args):
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "protocol.file.allow=always", *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _init(path: Path) -> None:
    path.mkdir(parents=True)
    _git(path, "init")
    _git(path, "commit", "--allow-empty", "-m", "init")


class IdentityPinTests(unittest.TestCase):
    def test_game_id_is_pinned_without_copying_xtemp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        source = root / "source"
        dest = root / "dest"
        spec = Path("doc/xc_spce_info.json")
        change = Path("xtemp/change.yaml")
        (source / spec).parent.mkdir(parents=True)
        (source / spec).write_text(
            json.dumps({"game_id": "10001", "project_profile": "game-mahjong"}) + "\n",
            encoding="utf-8",
        )
        (source / change).parent.mkdir(parents=True)
        (source / change).write_text("game_info:\n  game_id: '10001'\n", encoding="utf-8")
        pin_identity(source, dest, "42355")
        written = json.loads((dest / spec).read_text(encoding="utf-8"))
        self.assertEqual(written["game_id"], "42355")
        self.assertFalse((dest / change).exists())


class WorkspaceMaterialTests(unittest.TestCase):
    def test_initialized_submodule_is_checked_out(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        origin = root / "origin"
        _init(origin)
        (origin / "pkg").mkdir()
        (origin / "pkg" / "a.txt").write_text("node", encoding="utf-8")
        _git(origin, "add", "pkg")
        _git(origin, "commit", "-m", "pkg")
        main = root / "main"
        _init(main)
        _git(main, "submodule", "add", str(origin), "assets/node_modules")
        _git(main, "commit", "-m", "add submodule")
        nested = root / "nested-origin"
        _init(nested)
        (nested / "inner.txt").write_text("frame", encoding="utf-8")
        _git(nested, "add", "inner.txt")
        _git(nested, "commit", "-m", "inner")
        _git(main / "assets/node_modules", "submodule", "add", str(nested), "frame")
        _git(main / "assets/node_modules", "commit", "-m", "nest")
        _git(main, "add", "assets/node_modules")
        _git(main, "commit", "-m", "bump")
        dest = root / "dest"
        created = []
        self.addCleanup(lambda: remove_run_workspace(created))
        _git(main, "worktree", "add", "-b", "run/t", str(dest), "HEAD")
        created.append((main, dest))
        linked = _attach_submodules(main, dest, "run/t", created)
        self.assertEqual((dest / "assets/node_modules" / "pkg" / "a.txt").read_text(encoding="utf-8"), "node")
        self.assertEqual((dest / "assets/node_modules" / "frame" / "inner.txt").read_text(encoding="utf-8"), "frame")
        self.assertEqual(linked, ["assets/node_modules", "assets/node_modules/frame"])

    def test_missing_submodule_checkout_is_skipped(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        main = root / "main"
        _init(main)
        (main / "assets").mkdir()
        _git(main, "update-index", "--add", "--cacheinfo", "160000,aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa,assets/node_modules")
        _git(main, "commit", "-m", "link only")
        dest = root / "dest"
        created = []
        self.addCleanup(lambda: remove_run_workspace(created))
        _git(main, "worktree", "add", "-b", "run/t", str(dest), "HEAD")
        created.append((main, dest))
        self.assertEqual(_attach_submodules(main, dest, "run/t", created), [])

    def test_cocoscli_artifacts_link_from_source(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        src, dst = self._clients(root)
        for rel in ("node_modules/chalk", "deps/cdp-cli/node_modules/ws", "deps/cdp-cli/build", "deps/CocosMCP/node_modules/vue", "deps/CocosMCP/dist"):
            folder = src / "cocos_tools" / "cocoscli" / rel
            folder.mkdir(parents=True)
            (folder / "marker.txt").write_text(rel, encoding="utf-8")
        calls = []
        linked = materialize_cocoscli(src, dst, npm=lambda cwd, args: calls.append(args))
        self.assertFalse(calls)
        self.assertEqual(len(linked), 5)
        build = dst / "cocos_tools" / "cocoscli" / "deps" / "cdp-cli" / "build"
        self.assertTrue(build.is_symlink())
        self.assertEqual((build / "marker.txt").read_text(encoding="utf-8"), "deps/cdp-cli/build")

    def test_cocoscli_artifacts_are_built_when_source_lacks_them(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        src, dst = self._clients(Path(tmp.name))
        calls = []

        def fake(cwd, args):
            calls.append(args)
            base = cwd
            if args == ["install"]:
                folder = base / "node_modules" / "chalk"
                folder.mkdir(parents=True)
                (folder / "index.js").write_text("ok", encoding="utf-8")
            if args == ["run", "build:deps"]:
                for rel in ("deps/cdp-cli/node_modules", "deps/cdp-cli/build", "deps/CocosMCP/node_modules", "deps/CocosMCP/dist"):
                    folder = base / rel
                    folder.mkdir(parents=True)
                    (folder / "index.js").write_text("ok", encoding="utf-8")

        linked = materialize_cocoscli(src, dst, npm=fake)
        self.assertEqual(calls, [["install"], ["run", "build:deps"]])
        self.assertIn("node_modules", linked)
        self.assertTrue((dst / "cocos_tools" / "cocoscli" / "deps" / "CocosMCP" / "dist").is_dir())

    def test_incomplete_build_is_rejected(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        src, dst = self._clients(Path(tmp.name))
        with self.assertRaises(WorkspaceError):
            materialize_cocoscli(src, dst, npm=lambda cwd, args: None)

    def _clients(self, root: Path):
        src = root / "src"
        dst = root / "dst"
        for client in (src, dst):
            cocos = client / "cocos_tools" / "cocoscli"
            (cocos / "deps" / "cdp-cli").mkdir(parents=True)
            (cocos / "deps" / "CocosMCP").mkdir(parents=True)
            (cocos / "dist").mkdir()
            (cocos / "package.json").write_text("{}", encoding="utf-8")
            (cocos / "dist" / "index.js").write_text("bin", encoding="utf-8")
        return src, dst


if __name__ == "__main__":
    unittest.main()

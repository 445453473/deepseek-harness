#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""compile_server.evaluate_reuse 自检：镜像 / so / 源码 的新鲜度判定。

运行：py -3 xc/tools/test-verify/compile_serverExample.py
不依赖 docker、不读写真实工程目录。
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SPEC = importlib.util.spec_from_file_location("compile_server", HERE / "compile_server.py")
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)

GAME_ID = "42272"
T0 = 1_700_000_000.0  # 基准时间戳（秒）


def _write(path: Path, text: str = "x", mtime: float = T0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


def _fixture(root: Path, *, game_id_in_env: str = GAME_ID) -> dict:
    local_dev = root / "local-dev"
    code_root = root / "srv"
    module = root / "module"

    _write(local_dev / ".env",
           "GAME_ID=%s\nCOMPOSE_PROJECT_NAME=xzmj\n" % game_id_in_env)
    _write(local_dev / "logic-host" / "CMakeLists.txt", mtime=T0 - 500)
    _write(code_root / "src" / "game_scmj" / "common_game" / "a.cpp", mtime=T0 - 400)
    _write(code_root / "src" / "game_scmj" / "common_game" / "protocol" / "x.proto",
           mtime=T0 - 400)
    _write(local_dev / "so" / "compiled" / GAME_ID / "lib.so", mtime=T0 - 100)
    _write(local_dev / "so.yaml",
           "%s: /opt/prebuilt-so/compiled/%s/lib.so\n" % (GAME_ID, GAME_ID))
    # 协议适配结果（默认无改动）
    _write(module / "runtime" / "gates" / "localdev" / "sync" / "sync-result.json",
           json.dumps({"changed_files": []}), mtime=T0)
    return {"local_dev": local_dev, "code_root": code_root, "module": module}


def _evaluate(fx: dict, image_created: float):
    return MOD.evaluate_reuse(
        GAME_ID,
        str(fx["code_root"]),
        str(fx["local_dev"]),
        str(fx["module"]),
        image_lookup=lambda _image: (image_created, ""),
    )


def test_all_fresh_uses_reuse() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture(Path(tmp))
        got = _evaluate(fx, T0)
        assert got["used"], got
        assert got["so_path"].endswith("lib.so"), got
        assert got["reasons"] == [], got


def test_missing_env_blocks() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture(Path(tmp))
        (fx["local_dev"] / ".env").unlink()
        got = _evaluate(fx, T0)
        assert not got["used"] and any(".env" in r for r in got["reasons"]), got


def test_game_id_mismatch_blocks() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture(Path(tmp), game_id_in_env="99999")
        got = _evaluate(fx, T0)
        assert not got["used"] and any("不一致" in r for r in got["reasons"]), got


def test_missing_image_blocks() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture(Path(tmp))
        got = MOD.evaluate_reuse(
            GAME_ID, str(fx["code_root"]), str(fx["local_dev"]), str(fx["module"]),
            image_lookup=lambda _image: (0.0, "镜像不存在: x-logic-host"),
        )
        assert not got["used"] and any("镜像" in r for r in got["reasons"]), got


def test_proto_newer_than_image_forces_rebuild() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture(Path(tmp))
        later = T0 + 100
        _write(fx["code_root"] / "src" / "game_scmj" / "common_game" / "protocol" / "x.proto",
               mtime=later)
        _write(fx["local_dev"] / "so" / "compiled" / GAME_ID / "lib.so", mtime=later)
        got = _evaluate(fx, T0)
        assert not got["used"], got
        assert any("proto" in r or "logic-host" in r for r in got["reasons"]), got


def test_logic_source_newer_but_fresh_so_still_reuses() -> None:
    """只改玩法逻辑并提供新鲜 .so 时，不重建镜像（容器优先加载 so.yaml 的 so）。"""
    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture(Path(tmp))
        later = T0 + 100
        _write(fx["code_root"] / "src" / "game_scmj" / "xzmj_server" / "logic.cpp", mtime=later)
        _write(fx["local_dev"] / "so" / "compiled" / GAME_ID / "lib.so", mtime=later + 10)
        got = _evaluate(fx, T0)
        assert got["used"], got


def test_logic_source_newer_with_stale_so_blocks() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture(Path(tmp))
        _write(fx["code_root"] / "src" / "game_scmj" / "xzmj_server" / "logic.cpp",
               mtime=T0 + 100)
        got = _evaluate(fx, T0)
        assert not got["used"] and any(".so" in r for r in got["reasons"]), got


def test_sync_changed_files_blocks() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture(Path(tmp))
        _write(fx["module"] / "runtime" / "gates" / "localdev" / "sync" / "sync-result.json",
               json.dumps({"changed_files": ["local-dev/mock-server/x.ts"]}))
        got = _evaluate(fx, T0)
        assert not got["used"] and any("协议适配" in r for r in got["reasons"]), got


def test_so_yaml_points_to_missing_file_blocks() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture(Path(tmp))
        (fx["local_dev"] / "so" / "compiled" / GAME_ID / "lib.so").unlink()
        got = _evaluate(fx, T0)
        assert not got["used"] and any("不存在" in r for r in got["reasons"]), got


def test_no_so_yaml_entry_falls_back_to_image() -> None:
    """so.yaml 未配置该 gameid 时用镜像内 so，镜像够新即可复用。"""
    with tempfile.TemporaryDirectory() as tmp:
        fx = _fixture(Path(tmp))
        (fx["local_dev"] / "so.yaml").write_text("# empty\n", encoding="utf-8")
        got = _evaluate(fx, T0)
        assert got["used"], got
        assert got["so_path"] == "", got


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in tests:
        fn()
        print("OK %s" % fn.__name__)
    print("全部通过：%d 项" % len(tests))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

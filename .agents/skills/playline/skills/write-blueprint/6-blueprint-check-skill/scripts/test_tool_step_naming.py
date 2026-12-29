#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""step-naming 契约：覆盖类去 Step、玩法类禁 CommonGame 前缀。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("tool-step-naming.py")

HEAD = """# Init

## 1. 清单

| StepKey | 策略 | 落点 | 系列类 | 玩法类 |
| --- | --- | --- | --- | --- |
| {key} | 调整 | {landing} | {series} | {play} |
"""


def _setup(root: Path, key: str, landing: str, series: str, play: str) -> Path:
    module = root / "42324"
    (module / "blueprint" / "server").mkdir(parents=True)
    (module / "blueprint" / "server" / "dd_init.md").write_text(
        HEAD.format(key=key, landing=landing, series=series, play=play), encoding="utf-8"
    )
    return module


def _run(module: Path, code_root: Path | None = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPT), "--module-dir", str(module), "--stage", "design"]
    if code_root is not None:
        cmd += ["--code-root", str(code_root)]
    return subprocess.run(
        cmd,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def _plan(module: Path, rows: dict) -> None:
    import yaml
    (module / "blueprint" / "server" / "units.yaml").write_text(
        yaml.safe_dump({"step_landings": rows}, allow_unicode=True), encoding="utf-8"
    )


def _claim(module: Path, file: str, cls: str, h: str, cpp: str) -> None:
    (module / "blueprint" / "server" / file).write_text(
        "| 策略 | 落点 | 玩法类 | target_h | target_cpp |\n"
        "| --- | --- | --- | --- | --- |\n"
        "| 调整 | ③ | %s | %s | %s |\n" % (cls, h, cpp), encoding="utf-8"
    )


def _row(h: str, cpp: str) -> dict:
    return {"target_h": h, "target_cpp": cpp, "evidence": "基线或命名规范"}


def test_module_and_module_dir_equivalent(tmp_path, monkeypatch, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location("step_naming_equivalence", SCRIPT)
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    module = tmp_path / "run/test"
    server = module / "blueprint/server"
    server.mkdir(parents=True)
    init = server / "dd_init.md"
    monkeypatch.setattr(checker, "find_root", lambda: tmp_path)
    monkeypatch.setattr(checker, "read_series", lambda _: "")
    monkeypatch.setattr(checker, "find_code_root", lambda *_: tmp_path / "code")
    monkeypatch.setattr(checker, "framework_steps", lambda _: {"StartStep"})
    monkeypatch.setattr(checker, "existing_classes", lambda _: set())
    for name, expected in (("CommonGameStart", 0), ("CommonGameStartStep", 1)):
        init.write_text(HEAD.format(key="StartStep", landing="②", series=name, play="-"), encoding="utf-8")
        code_a = checker.main(["--module", "test", "--stage", "design", "--json"])
        output_a = capsys.readouterr().out
        code_b = checker.main(["--module-dir", str(module), "--stage", "design", "--json"])
        output_b = capsys.readouterr().out
        assert code_a == code_b == expected
        assert output_a == output_b


def test_phase_gate_uses_single_structure_naming_check():
    import yaml
    root = next(p for p in SCRIPT.parents if ((p / "SKILL.md").is_file() and (p / "scripts").is_dir()) and (p / "scripts").is_dir())
    phase = yaml.safe_load((root / "scripts/common/phase_gates/blueprint.yaml").read_text(encoding="utf-8-sig"))
    gate = yaml.safe_load((SCRIPT.parent.parent / "references/yaml/gate.yaml").read_text(encoding="utf-8-sig"))
    checks = [row for row in gate["groups"]["design_structure"] if row["name"] == "step-naming"]
    assert len(checks) == 1
    assert checks[0]["args"] == ["--stage", "design"]
    assert not any(row.get("id") == "step-naming" for row in phase["checks"])
    assert any(row.get("id") == "structure" and "design_structure" in row["cmd"] for row in phase["checks"])


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), "StartStep", "②", "CommonGameStart", "-")
        r = _run(module)
        assert r.returncode == 0, r.stdout + r.stderr

    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), "StartStep", "②", "CommonGameStartStep", "-")
        r = _run(module)
        assert r.returncode == 1
        assert "series class" in r.stdout + r.stderr

    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), "FooBarStep", "②", "CommonGameFooBar", "-")
        r = _run(module)
        assert r.returncode == 0, r.stdout + r.stderr

    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), "FooBarStep", "②", "CommonGameFooBarStep", "-")
        r = _run(module)
        assert r.returncode == 1
        assert "series class" in r.stdout + r.stderr

    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), "CKongStep", "③", "-", "GameCKong")
        r = _run(module)
        assert r.returncode == 0, r.stdout + r.stderr

    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), "CKongStep", "③", "-", "GameCKongStep")
        r = _run(module)
        assert r.returncode == 1
        assert "GameCKong" in r.stdout + r.stderr

    with tempfile.TemporaryDirectory() as d:
        module = _setup(Path(d), "PlayStep", "③", "-", "CommonGamePlay")
        r = _run(module)
        assert r.returncode == 1
        out = r.stdout + r.stderr
        assert "must not start CommonGame" in out

    # 存量类：code_root 已存在同名类 → 只复用，不按新增类命名校验
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        code = root / "code"
        (code / "src" / "game_x" / "common_game").mkdir(parents=True)
        (code / "src" / "game_x" / "common_game" / "common_game_com_mix_card.h").write_text(
            "class BoxMixCardStep : public MixCardStep {};\n", encoding="utf-8"
        )
        module = _setup(root, "MixCardStep", "② 系列", "BoxMixCardStep", "-")
        r = _run(module, code)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "存量" in (r.stdout + r.stderr)

    # 非存量且与期望不符 → 仍报错
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        code = root / "code"
        (code / "src").mkdir(parents=True)
        module = _setup(root, "MixCardStep", "② 系列", "BoxMixCardStep", "-")
        r = _run(module, code)
        assert r.returncode == 1
        assert "series class" in (r.stdout + r.stderr)

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        module = _setup(root, "StartStep", "②", "CommonGameStart", "-")
        h = "src/game_x/x_server/com_game/game_com_action.h"
        cpp = h[:-2] + ".cpp"
        bad = h.replace("game_com_action", "xsmj_com_action")
        _plan(module, {"XStep": _row(h, cpp), "OtherStep": _row(h, cpp)})
        r = subprocess.run([sys.executable, str(SCRIPT), "--module-dir", str(module), "--stage", "unit"], capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        assert r.returncode == 0, r.stdout + r.stderr
        _claim(module, "dd_step_action.md", "XStep", bad, bad[:-2] + ".cpp")
        r = _run(module)
        assert r.returncode == 1 and "统一落点不一致" in r.stdout, r.stdout
        _claim(module, "dd_step_action.md", "XStep", h, cpp)
        _claim(module, "dd_step_other.md", "OtherStep", h, cpp)
        assert _run(module).returncode == 0
        _claim(module, "dd_step_other.md", "XStep", h.replace("action", "play"), cpp.replace("action", "play"))
        r = _run(module)
        assert r.returncode == 1 and "目标文件与" in r.stdout, r.stdout
        _plan(module, {"XStep": _row(bad, bad[:-2] + ".cpp")})
        r = _run(module)
        assert r.returncode == 1 and "玩法 Step 文件" in r.stdout, r.stdout
        r = subprocess.run([sys.executable, str(SCRIPT), "--module-dir", str(module), "--stage", "unit"], capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        assert r.returncode == 1 and "玩法 Step 文件" in r.stdout, r.stdout
        code = root / "code"
        for target in (bad, bad[:-2] + ".cpp"):
            f = code / target
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("class XStep : public BaseStep {};\n" if target.endswith(".h") else "", encoding="utf-8")
        _claim(module, "dd_step_action.md", "XStep", bad, bad[:-2] + ".cpp")
        (module / "blueprint" / "server" / "dd_step_other.md").unlink()
        assert _run(module, code).returncode == 0
        (code / bad).write_text("class DifferentStep {};\n", encoding="utf-8")
        r = _run(module, code)
        assert r.returncode == 1 and "玩法 Step 文件" in r.stdout, r.stdout

        _plan(module, {})
        _claim(module, "dd_step_action.md", "XStep", h, cpp)
        assert _run(module).returncode == 0

    print("PASS step naming")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

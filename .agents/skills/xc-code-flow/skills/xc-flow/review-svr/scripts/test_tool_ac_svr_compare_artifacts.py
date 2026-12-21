# -*- coding: utf-8 -*-
"""Failing-first tests for artifact-compare probe."""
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
from bootstrap import workspace_root  # noqa: E402

import importlib.util
import tempfile
import unittest
from pathlib import Path


def _load():
    path = Path(__file__).with_name("tool-ac-svr-compare-artifacts.py")
    spec = importlib.util.spec_from_file_location("compare_artifacts", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _minimal(repo: Path, *, with_dd: bool = True, with_code: bool = True) -> None:
    module = repo / workspace_root() / "xtemp" / "mod"
    _write(
        repo / workspace_root() / "xtemp" / "change.yaml",
        'project_info:\n'
        '  server_code_root: "xcodeDev/game/server/Logic/mahjong_server"\n',
    )
    spec = module / "1-spec"
    arch = module / "2-arch"
    dd = module / "3-design" / "server"
    _write(
        spec / "spec_config.md",
        "| 编号 | 配置项 |\n| --- | --- |\n| `CFG-003` | 局数 |\n",
    )
    _write(
        spec / "spec_hu.md",
        "| 编号 | 类型 |\n| --- | --- |\n| `HU-014` | 缺一门才能胡 |\n",
    )
    _write(
        spec / "spec_fan.md",
        "| 编号 | 番型 |\n| --- | --- |\n| `FAN-012` | 将金钩钓 |\n",
    )
    _write(
        spec / "spec_flow.md",
        "| 编号 | 节点 |\n| --- | --- |\n| `FLOW-001` | 开局准备 |\n",
    )
    _write(
        arch / "hld_config.md",
        "| JSON 字段名 | 说明 |\n| --- | --- |\n| `round_count` | 局数 |\n",
    )
    _write(
        arch / "hld_fan.md",
        "| 番型名称 | 枚举字段 | 枚举值 | 倍数 |\n| --- | --- | --- | --- |\n| 将金钩钓 | `kFTJiangJinGouDiao` | 12 | 8 |\n",
    )
    _write(
        arch / "hld_flow.md",
        "| 宏名 | 值 |\n| --- | --- |\n| `kGameExStateReady` | 1 |\n\nFLOW-001 开局准备\n",
    )
    _write(
        arch / "hld_proto.md",
        "| XYID | 全限定消息名 |\n| --- | --- |\n| 1281 | `scmj_protocol.MsgScmjConfig` |\n",
    )
    _write(
        arch / "protocol" / "scmj_protocol.proto",
        "enum SCMJ_XYID {\n    SCMJ_NONE = 0;\n    SCMJ_GAME_CONFIG = 1281;\n}\n",
    )
    if with_dd:
        _write(
            dd / "dd_config.md",
            "## 1. 清单\n\n"
            "| 编号 | 一句话 | JSON key | 策略 | 落点 | SetXxx | 缺省 | 档位含义 |\n"
            "| --- | --- | --- | --- | --- | --- | --- | --- |\n"
            "| CFG-003 | 局数 | round_count | ③ | 系列 | SetRoundCount | 8 | 4/8/16 |\n\n"
            "## 2. 函数蓝图\n\n无\n",
        )
        _write(
            dd / "dd_fantype.md",
            "## 1. 清单\n\n"
            "| 编号 | 一句话 | 符号 | 枚举值 | 策略 | 落点 | 判定口径 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| FAN-012 | 将金钩钓 | `IsFanTypeJiangJinGouDiao` | 12 | ③ | 系列 | 证据 |\n\n"
            "## 2. 函数蓝图\n\n"
            "### `IsFanTypeJiangJinGouDiao`（③ · 系列）\n"
            "1. 读 `GetXxx(seat)`\n"
            "2. 判\n"
            "3. 退\n"
            "4. 互斥\n"
            "5. 下一跳\n",
        )
        _write(
            dd / "dd_step_hu.md",
            "## 1. 清单\n\n"
            "| 编号 | 一句话 | 符号 | 策略 | 落点 | 系列类 | 玩法类 |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| HU-014 | 缺一门 | `TestHu` | ③ | 系列 | `HuStep` | — |\n\n"
            "## 2. 函数蓝图\n\n"
            "### `TestHu`（③ · 系列）\n"
            "1. 读 `GetDingQue(seat)`\n"
            "2. 判缺门\n"
            "3. 失败退\n"
            "4. 下一跳\n",
        )
        _write(
            dd / "dd_init.md",
            "## 1. 清单\n\n"
            "| 编号 | 一句话 | StepKey | 策略 | 落点 |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| FLOW-001 | 焊环 | `CreateStep` | ③ | 系列 |\n\n"
            "## 2. 函数蓝图\n\n"
            "### `CreateStep`（③ · 系列）\n"
            "1. `CreateStep`\n"
            "2. `AddNext`\n",
        )
    if with_code:
        src = (
            repo
            / ".xflow"
            / "xc"
            / "xcodeDev"
            / "game"
            / "server"
            / "Logic"
            / "mahjong_server"
            / "src"
            / "game_scmj"
        )
        _write(src / "common_game" / "common_game_fan_type.cpp", "bool IsFanTypeJiangJinGouDiao() { return true; }\n")
        _write(src / "common_game" / "hu_step.cpp", "bool TestHu() { return GetDingQue(); }\n")
        _write(src / "common_game" / "common_game_data.cpp", "void SetRoundCount(int n) {}\n")
        _write(src / "xzmj_server" / "game_init.cpp", "void GameInit() {}\n")


class ArchTests(unittest.TestCase):
    def test_cfg_name_missing_in_hld_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            _write(
                repo / workspace_root() / "xtemp" / "mod" / "2-arch" / "hld_config.md",
                "| JSON 字段名 | 说明 |\n| --- | --- |\n| `foo` | unrelated |\n",
            )
            errs, _ = mod.check(repo, "mod", "arch")
            self.assertTrue(any("ID_MISSING_HLD" in e and "CFG-003" in e for e in errs))

    def test_hld_fan_file_missing_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            (
                repo / workspace_root() / "xtemp" / "mod" / "2-arch" / "hld_fan.md"
            ).unlink()
            errs, _ = mod.check(repo, "mod", "arch")
            self.assertTrue(any(e.startswith("P0 HLD_FILE_MISSING") and "hld_fan.md" in e for e in errs))

    def test_testhu_heading_in_hld_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            path = repo / workspace_root() / "xtemp" / "mod" / "2-arch" / "hld_config.md"
            _write(path, _read_plus(path, "\n## TestHu 五步\n"))
            errs, _ = mod.check(repo, "mod", "arch")
            self.assertTrue(any("LAYER_HLD" in e for e in errs))

    def test_xyid_missing_proto_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            _write(
                repo / workspace_root() / "xtemp" / "mod" / "2-arch" / "protocol" / "scmj_protocol.proto",
                "enum SCMJ_XYID { SCMJ_NONE = 0; }\n",
            )
            errs, _ = mod.check(repo, "mod", "arch")
            self.assertTrue(any("XYID_MISSING_PROTO" in e for e in errs))

    def test_arch_ok(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            errs, sample = mod.check(repo, "mod", "arch")
            self.assertFalse(any(e.startswith("P0 ") for e in errs), errs)
            self.assertEqual(sample, ["CFG-003", "HU-014", "FAN-012"])

    def test_flow_reuse_not_required_in_hld(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            _write(
                repo / workspace_root() / "xtemp" / "mod" / "2-arch" / "hld_flow.md",
                "| 宏名 | 值 |\n| --- | --- |\n| `kGameExStateHuanZhang` | 26 |\n",
            )
            errs, _ = mod.check(repo, "mod", "arch")
            self.assertFalse(any("FLOW-001" in e and "ID_MISSING_HLD" in e for e in errs), errs)

class DesignTests(unittest.TestCase):
    def test_id_missing_dd_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            (
                repo / workspace_root() / "xtemp" / "mod" / "3-design" / "server" / "dd_step_hu.md"
            ).unlink()
            errs, _ = mod.check(repo, "mod", "design")
            self.assertTrue(any("ID_MISSING_DD" in e and "HU-014" in e for e in errs))

    def test_see_spec_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            path = (
                repo / workspace_root() / "xtemp" / "mod" / "3-design" / "server" / "dd_fantype.md"
            )
            _write(path, _read_plus(path, "\n见 spec HU-014\n"))
            errs, _ = mod.check(repo, "mod", "design")
            self.assertTrue(any("SEE_SPEC" in e for e in errs))

    def test_isfan_in_algorithm_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            _write(
                repo / workspace_root() / "xtemp" / "mod" / "3-design" / "server" / "dd_algorithm.md",
                "## 1. 清单\n\n| 编号 | 符号 | 策略 |\n| --- | --- | --- |\n| FAN-012 | `IsFanTypeJiangJinGouDiao` | ③ |\n",
            )
            errs, _ = mod.check(repo, "mod", "design")
            self.assertTrue(any("NAIL_LAYER" in e for e in errs))

    def test_adj_without_slot_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            _write(
                repo / workspace_root() / "xtemp" / "mod" / "3-design" / "server" / "dd_fantype.md",
                "## 1. 清单\n\n"
                "| 编号 | 符号 | 策略 | 落点 |\n| --- | --- | --- | --- |\n"
                "| FAN-012 | `IsFanTypeJiangJinGouDiao` | ③ | 系列 |\n\n"
                "## 2. 函数蓝图\n\n无\n",
            )
            errs, _ = mod.check(repo, "mod", "design")
            self.assertTrue(any("SLOT_MISSING" in e for e in errs))

    def test_design_absent_is_p1_on_all(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo, with_dd=False)
            errs, _ = mod.check(repo, "mod", "all")
            self.assertTrue(any(e.startswith("P1 STAGE_ABSENT") for e in errs))
            self.assertFalse(any(e.startswith("P0 STAGE_MISSING") and "dd_" in e for e in errs))

    def test_context_series_data_play_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            dd = repo / workspace_root() / "xtemp" / "mod" / "3-design" / "server"
            _write(
                dd / "dd_context.md",
                "## 1. 清单\n\n"
                "| 编号 | 一句话 | 符号 | 策略 | 落点 |\n| --- | --- | --- | --- | --- |\n"
                "| HU-014 | 组袋 | `SendScene` | ① | 系列 |\n",
            )
            _write(
                dd / "dd_data.md",
                "## 1. 清单\n\n"
                "| 编号 | 一句话 | 字段 | 块 | 策略 | 落点 |\n| --- | --- | --- | --- | --- |\n"
                "| HU-014 | 缺门 | `ding_que_` | 手牌 | ① | 玩法 |\n",
            )
            errs, _ = mod.check(repo, "mod", "design")
            self.assertTrue(any("LANDING_DOWNWARD" in e and "context" in e and "data" in e for e in errs), errs)

    def test_context_series_data_series_ok(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            dd = repo / workspace_root() / "xtemp" / "mod" / "3-design" / "server"
            _write(
                dd / "dd_context.md",
                "## 1. 清单\n\n"
                "| 编号 | 一句话 | 符号 | 策略 | 落点 |\n| --- | --- | --- | --- | --- |\n"
                "| HU-014 | 组袋 | `SendScene` | ① | 系列 |\n",
            )
            _write(
                dd / "dd_data.md",
                "## 1. 清单\n\n"
                "| 编号 | 一句话 | 字段 | 块 | 策略 | 落点 |\n| --- | --- | --- | --- | --- |\n"
                "| HU-014 | 缺门 | `ding_que_` | 手牌 | ① | 系列 |\n",
            )
            errs, _ = mod.check(repo, "mod", "design")
            self.assertFalse(any("LANDING_DOWNWARD" in e for e in errs), errs)

    def test_context_play_data_series_ok(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            dd = repo / workspace_root() / "xtemp" / "mod" / "3-design" / "server"
            _write(
                dd / "dd_context.md",
                "## 1. 清单\n\n"
                "| 编号 | 一句话 | 符号 | 策略 | 落点 |\n| --- | --- | --- | --- | --- |\n"
                "| HU-014 | 组袋 | `SendScene` | ① | 玩法 |\n"
                "| HU-014 | 组袋 | `FillBase` | ① | 系列 |\n",
            )
            _write(
                dd / "dd_data.md",
                "## 1. 清单\n\n"
                "| 编号 | 一句话 | 字段 | 块 | 策略 | 落点 |\n| --- | --- | --- | --- | --- |\n"
                "| HU-014 | 缺门 | `ding_que_` | 手牌 | ① | 系列 |\n",
            )
            errs, _ = mod.check(repo, "mod", "design")
            self.assertFalse(any("LANDING_DOWNWARD" in e for e in errs), errs)


class CodeTests(unittest.TestCase):
    def test_symbol_missing_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            (
                repo
                / ".xflow"
                / "xc"
                / "xcodeDev"
                / "game"
                / "server"
                / "Logic"
                / "mahjong_server"
                / "src"
                / "game_scmj"
                / "common_game"
                / "hu_step.cpp"
            ).unlink()
            errs, _ = mod.check(repo, "mod", "code", series="scmj", game="xzmj")
            self.assertTrue(any("SYMBOL_MISSING_CODE" in e and "TestHu" in e for e in errs))

    def test_landing_wrong_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            _minimal(repo)
            common = (
                repo
                / ".xflow"
                / "xc"
                / "xcodeDev"
                / "game"
                / "server"
                / "Logic"
                / "mahjong_server"
                / "src"
                / "game_scmj"
                / "common_game"
                / "hu_step.cpp"
            )
            common.unlink()
            _write(
                repo
                / ".xflow"
                / "xc"
                / "xcodeDev"
                / "game"
                / "server"
                / "Logic"
                / "mahjong_server"
                / "src"
                / "game_scmj"
                / "xzmj_server"
                / "hu_step.cpp",
                "bool TestHu() { return false; }\n",
            )
            errs, _ = mod.check(repo, "mod", "code", series="scmj", game="xzmj")
            self.assertTrue(any("LANDING_WRONG" in e for e in errs))

    def test_spec_missing_is_p0(self):
        mod = _load()
        with tempfile.TemporaryDirectory() as raw:
            repo = Path(raw)
            errs, _ = mod.check(repo, "mod", "all")
            self.assertTrue(any(e.startswith("P0 SPEC_MISSING") for e in errs))


def _read_plus(path: Path, extra: str) -> str:
    return path.read_text(encoding="utf-8") + extra


if __name__ == "__main__":
    unittest.main()

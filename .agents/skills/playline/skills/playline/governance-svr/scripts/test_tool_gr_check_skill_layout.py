# -*- coding: utf-8 -*-

# @xc.asset id: test_tool-gr-check-skill-layout
# @purpose: Unit tests for knowledge card format probes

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
_MOD_PATH = _HERE / "tool-gr-check-skill-layout.py"


def _load():
    spec = importlib.util.spec_from_file_location("tool_gr_check_skill_layout", _MOD_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load probe")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


_MOD = _load()


def _write_profile(root: Path, profile: str = "game-mahjong") -> None:
    info = root / "req" / "xc_spce_info.json"
    info.parent.mkdir(parents=True, exist_ok=True)
    info.write_text(
        json.dumps(
            {
                "project_profile": profile,
                "project_info": {"knowledge_root_path": "kb"},
            }
        ),
        encoding="utf-8",
    )


def _kb_base(root: Path, profile: str = "game-mahjong") -> Path:
    _write_profile(root, profile)
    base = (
        root
        / "kb"
        / "frameworks"
        / "server"
        / profile
        / "base"
        / "frame"
    )
    base.mkdir(parents=True, exist_ok=True)
    return base


class CardFormatTests(unittest.TestCase):
    def test_family_yaml_template_references_are_checked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / "skill"
            yaml_path = skill / "references/yaml/game-demo/example.yaml"
            yaml_path.parent.mkdir(parents=True)
            yaml_path.write_text("modules:\n  - publish: references/publish/missing.md\n", encoding="utf-8")
            errs: list[str] = []
            _MOD._check_yaml_templates(root, skill, errs)
            self.assertTrue(any("YAML_TPL_MISSING" in e for e in errs))

    def test_flow_skill_list_allows_following_yaml_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            flow = root / "flow.yaml"
            flow.write_text("phases:\n- skill: first-skill\n  mode: sequential\n- skill: second-skill\n  runner: main\n", encoding="utf-8")
            self.assertEqual(_MOD._flow_names(flow), {"first-skill", "second-skill"})

    def test_opening_hardcard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "how-demo.md"
            path.write_text(
                "# 演示\n\n**硬卡**：禁止开篇硬卡。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n1. 做。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertTrue(any("KB_OPEN_HARD" in e for e in errs))

    def test_section_six(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "fact-demo.md"
            path.write_text(
                "# 演示（fact-demo）\n\n见对照。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n1. 有。\n\n## 6. 附录\n\n多一节。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertTrue(any("KB_SEC_ORDER" in e for e in errs))

    def test_anti_cap_exempt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            items = "\n".join("%d. 错 %d。" % (i, i) for i in range(1, 12))
            path = _kb_base(root) / "how-readonly.md"
            path.write_text(
                "# 演示\n\n见对照。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n1. 做。\n\n## 4. 反例\n\n%s\n"
                % items,
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertFalse(any("KB_ANTI_CAP" in e for e in errs))

    def test_anti_cap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            items = "\n".join("%d. 错 %d。" % (i, i) for i in range(1, 10))
            path = _kb_base(root) / "how-demo.md"
            path.write_text(
                "# 演示\n\n见对照。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n1. 做。\n\n## 4. 反例\n\n%s\n"
                % items,
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertTrue(any("KB_ANTI_CAP" in e for e in errs))

    def test_rc_dup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = _kb_base(root)
            (base / "how-a.md").write_text(
                "# A\n\n见对照。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n1. 做。\n\n## 5. RC-*\n\n一类：`RC-FOO`。\n",
                encoding="utf-8",
            )
            (base / "how-b.md").write_text(
                "# B\n\n见对照。\n\n## 1. 对照\n\n- 对照：B。\n- 不对照：C。\n\n## 2. 做法\n\n1. 做。\n\n## 5. RC-*\n\n一类：`RC-FOO`。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertTrue(any("KB_RC_DUP" in e and "RC-FOO" in e for e in errs))

    def test_rc_bare(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "how-demo.md"
            path.write_text(
                "# 演示\n\n见对照。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n1. 能不能胡认 `RC-HU-TESTCHECK`。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertTrue(any("KB_RC_BARE" in e for e in errs))

    def test_inject_kind_arch_write_how_ok(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _kb_base(root)
            yaml_dir = (
                root
                / ".dsh"
                / "skills"
                / "sdd"
                / "contract"
                / "x-skill"
                / "references"
                / "yaml"
            )
            yaml_dir.mkdir(parents=True)
            (yaml_dir / "proto.yaml").write_text(
                "input_files:\n  - knowledge/frameworks/server/base/protocol/how-proto.md\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_inject_kind(root, yaml_dir.parents[3], errs)
            self.assertFalse(any("KB_INJECT_KIND" in e for e in errs))

    def _arch_how_errs(self, card: str) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _kb_base(root)
            yaml_dir = (
                root
                / ".dsh"
                / "skills"
                / "sdd"
                / "contract"
                / "x-skill"
                / "references"
                / "yaml"
            )
            yaml_dir.mkdir(parents=True)
            (yaml_dir / "delta.yaml").write_text(
                "input_files:\n  - knowledge/frameworks/server/base/steps/%s.md\n" % card,
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_inject_kind(root, yaml_dir.parents[3], errs)
            return errs

    def test_inject_kind_arch_how(self) -> None:
        errs = self._arch_how_errs("how-guoshou")
        self.assertTrue(any("KB_INJECT_KIND" in e and e.startswith("P0 ") for e in errs))

    def test_inject_kind_arch_write_how_allowed(self) -> None:
        for card in ("how-step-hook", "how-action", "how-hu", "how-play-affix"):
            errs = self._arch_how_errs(card)
            self.assertFalse(
                any("KB_INJECT_KIND" in e for e in errs), (card, errs)
            )

    def test_profile_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _kb_base(root, "game-cards")
            yaml_dir = (
                root
                / ".dsh"
                / "skills"
                / "sdd"
                / "blueprint"
                / "x-skill"
                / "references"
                / "yaml"
            )
            yaml_dir.mkdir(parents=True)
            (yaml_dir / "play.yaml").write_text(
                "input_files:\n  - knowledge/frameworks/server/base/steps/how-hu.md\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_inject_kind(root, yaml_dir.parents[3], errs)
            self.assertTrue(any("KB_PROFILE" in e and e.startswith("P0 ") for e in errs))

    def test_skill_hardcodes_card(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(
                "# x\n\n注入 how-demo.md 再派。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_slot_skill(root, skill_dir, errs)
            self.assertTrue(any("SK_SLOT_SKILL" in e and "how-demo.md" in e for e in errs))

    def test_skill_ban_line_ok(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = root / "skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(
                "# x\n\n禁止写死 `how-demo.md` 路径。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_slot_skill(root, skill_dir, errs)
            self.assertFalse(any("how-demo.md" in e for e in errs))

    def test_ok_card(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "how-demo.md"
            path.write_text(
                "# 演示\n\n见对照。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n1. **硬卡**：出牌限制替代不了碰杠操作权（`RC-POWER-LAYER`）。\n展开。\n\n## 5. RC-*\n\n一类：`RC-OK`。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertEqual(errs, [])

    def test_missing_scope_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "how-demo.md"
            path.write_text(
                "# 演示\n\n见对照。\n\n## 2. 做法\n\n1. 做。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertTrue(any("KB_NO_SCOPE" in e for e in errs))

    def test_opening_not_see_scope(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "how-demo.md"
            path.write_text(
                "# 演示\n\n对照 A。不对照 B。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n1. 做。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertTrue(any("KB_OPEN_SCOPE" in e for e in errs))

    def test_spec_prefix_hu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "how-demo.md"
            path.write_text(
                "# 演示\n\n见对照。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n1. 编号是 `HU-` 也不写。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertTrue(any("KB_SPEC_PREFIX" in e and e.startswith("P0 ") for e in errs))

    def test_spec_prefix_rc_ok(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "how-demo.md"
            path.write_text(
                "# 演示\n\n见对照。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n1. 资格走 `TestHu`（`RC-HU-TESTCHECK`）。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertFalse(any("KB_SPEC_PREFIX" in e for e in errs))

    def test_scope_fmt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "how-demo.md"
            path.write_text(
                "# 演示\n\n见对照。\n\n## 1. 对照\n\n这张卡讲 A。不讲 B。\n\n## 2. 做法\n\n1. 做。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_card_format(root, errs)
            self.assertTrue(any("KB_SCOPE_FMT" in e for e in errs))

    def test_inject_kind_arch_how_init_ok(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _kb_base(root)
            yaml_dir = (
                root
                / ".dsh"
                / "skills"
                / "sdd"
                / "contract"
                / "x-skill"
                / "references"
                / "yaml"
            )
            yaml_dir.mkdir(parents=True)
            (yaml_dir / "flow.yaml").write_text(
                "input_files:\n  - knowledge/frameworks/server/base/arch/how-init.md\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_kb_inject_kind(root, yaml_dir.parents[3], errs)
            self.assertFalse(any("KB_INJECT_KIND" in e for e in errs))

    def test_hard_metrics_skip_fence_and_eof(self) -> None:
        text = (
            "# A\n\n见对照。\n\n## 2. 做法\n\n"
            "1. 做。\n   **硬卡**：a（`RC-FOO`）。\n"
            "```\n1. 代码编号\n```\n"
            "2. 再做。\n   **硬卡**：b（`RC-FOO`）。\n   **硬卡**：c（`RC-FOO`）。\n"
        )
        m = _MOD._hard_metrics(text)
        self.assertEqual(m["steps"], 2)
        self.assertEqual(m["hard"], 3)
        self.assertEqual(m["max_step"], 2)
        self.assertEqual(m["rc_max"], 3)

    def test_filter_family_code(self) -> None:
        errs = [
            "P0 KB_RC_DUP a/how-a.md: RC-FOO also in b/how-b.md",
            "P0 KB_OPEN_HARD a/how-a.md: opening",
        ]
        got = _MOD._filter_errs(errs, {"how-b.md", "how-b"})
        self.assertEqual(len(got), 1)
        self.assertTrue("KB_RC_DUP" in got[0])

    def test_density_baseline_worse_below_two(self) -> None:
        old = {"dens": 1.4783, "max_step": 8, "rc_max": 2, "hard": 34}
        cur = {"dens": 1.52, "max_step": 8, "rc_max": 2, "hard": 35}
        flags = _MOD._density_flags(cur, old)
        self.assertTrue(any(code == "KB_HARD_DENSITY" for code, _ in flags), flags)
        self.assertFalse(any(code == "KB_HARD_BUCKET" for code, _ in flags), flags)

    def test_density_baseline_same_ok(self) -> None:
        old = {"dens": 1.4783, "max_step": 8, "rc_max": 2, "hard": 34}
        self.assertEqual(_MOD._density_flags(dict(old), old), [])

    def test_bucket_frozen_eight_ok(self) -> None:
        old = {"dens": 1.4783, "max_step": 8, "rc_max": 2, "hard": 34}
        cur = {"dens": 1.4783, "max_step": 8, "rc_max": 2, "hard": 34}
        flags = _MOD._density_flags(cur, old)
        self.assertFalse(any(code == "KB_HARD_BUCKET" for code, _ in flags), flags)

    def test_bucket_worse_than_frozen(self) -> None:
        old = {"dens": 1.0, "max_step": 8, "rc_max": 2, "hard": 10}
        cur = {"dens": 1.0, "max_step": 9, "rc_max": 2, "hard": 10}
        flags = _MOD._density_flags(cur, old)
        self.assertTrue(any(code == "KB_HARD_BUCKET" for code, _ in flags), flags)

    def test_summary_target_not_scope_all(self) -> None:
        line = _MOD._summary_line(0, 0, 2, "all", 3)
        self.assertIn("target=3", line)
        self.assertNotIn("scope=all", line)

    def test_summary_no_target_keeps_scope(self) -> None:
        line = _MOD._summary_line(0, 0, 0, "knowledge", None)
        self.assertIn("scope=knowledge", line)
        self.assertNotIn("target=", line)

    def test_hld_contract_missing_needle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "how-config.md"
            path.write_text(
                "# 演示\n\n见对照。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n1. 做。\n11. a\n12. b\n13. c\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_hld_contract(root, errs)
            self.assertTrue(any("KB_HLD_CONTRACT" in e and e.startswith("P0 ") for e in errs), errs)

    def test_hld_contract_ok(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "how-config.md"
            path.write_text(
                "# 演示\n\n见对照。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n"
                "1. 创房清单只认 Config 符号名（JSON key / `SetXxx`）。\n"
                "   **硬卡**：禁止把 Data 口形参写进创房清单类型列。\n"
                "写 Config 字段前先扫 BaseConfig。\n"
                "`LoadBox` / `LoadGold` 做 contains。\n"
                "清单**落点列** ① 框架。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_hld_contract(root, errs)
            self.assertFalse(any("KB_HLD_CONTRACT" in e for e in errs), errs)

    def test_hld_contract_missing_chuangfang(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = _kb_base(root) / "how-config.md"
            path.write_text(
                "# 演示\n\n见对照。\n\n## 1. 对照\n\n- 对照：A。\n- 不对照：B。\n\n## 2. 做法\n\n"
                "1. 创房清单只认 Config 符号名（JSON key / `SetXxx`）。\n"
                "   **硬卡**：禁止把 Data 口形参写进创房清单类型列。\n"
                "写 Config 字段前先扫 BaseConfig。\n"
                "`LoadBox` / `LoadGold` 做 contains。\n",
                encoding="utf-8",
            )
            errs: list[str] = []
            _MOD._check_hld_contract(root, errs)
            self.assertTrue(any("missing 清单**落点列**" in e for e in errs), errs)

    def test_step_run_group_not_from_1(self) -> None:
        text = (
            "# A\n\n见对照。\n\n## 2. 做法\n\n"
            "### 收行\n4. a\n5. b\n"
            "### 谓词\n6. c\n7. d\n8. e\n9. f\n10. g\n11. h\n12. i\n13. j\n"
        )
        flags = _MOD._step_run_flags("how-demo", text)
        self.assertTrue(any("group not from 1" in m for m in flags), flags)

    def test_step_run_ungrouped_watch(self) -> None:
        text = "# A\n\n见对照。\n\n## 2. 做法\n\n" + "\n".join(
            "%d. 做。" % i for i in range(1, 11)
        )
        flags = _MOD._step_run_flags("how-demo", text)
        self.assertTrue(any("no ###" in m for m in flags), flags)
        self.assertTrue(any("max_run=" in m for m in flags), flags)

    def test_step_run_exempt(self) -> None:
        text = "# A\n\n见对照。\n\n## 2. 做法\n\n" + "\n".join(
            "%d. 做。" % i for i in range(1, 12)
        )
        self.assertEqual(_MOD._step_run_flags("how-result", text), [])

    def test_step_run_one_step_group(self) -> None:
        text = (
            "# A\n\n见对照。\n\n## 2. 做法\n\n"
            "### 收行\n1. a\n2. b\n"
            "### 番号\n3. c\n"
            "### 谓词\n4. d\n5. e\n6. f\n7. g\n8. h\n9. i\n10. j\n11. k\n"
        )
        flags = _MOD._step_run_flags("how-demo", text)
        self.assertTrue(any("1-step group" in m for m in flags), flags)

    def test_step_run_bad_title(self) -> None:
        text = (
            "# A\n\n见对照。\n\n## 2. 做法\n\n"
            "### 清单只认名，禁止抄形参\n"
            + "\n".join("%d. 做。" % i for i in range(1, 11))
        )
        flags = _MOD._step_run_flags("how-demo", text)
        self.assertTrue(any("bad title" in m for m in flags), flags)

    def test_step_run_small_card_ok(self) -> None:
        text = "# A\n\n见对照。\n\n## 2. 做法\n\n1. 做。\n2. 再做。\n"
        self.assertEqual(_MOD._step_run_flags("how-demo", text), [])


class SlotRulesBizTests(unittest.TestCase):
    def _scan(self, body: str) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "demo-skill"
            rules = skill / "references" / "rules"
            rules.mkdir(parents=True)
            (rules / "tpl-dd-rule-demo.md").write_text(body, encoding="utf-8")
            errs: list[str] = []
            _MOD._check_slot_rules_agent(Path(tmp), skill, errs)
            return errs

    def test_flags_biz_in_rules(self) -> None:
        errs = self._scan("- 禁止写发权步骤。\n")
        joined = "\n".join(errs)
        self.assertTrue("SK_SLOT_RULES" in joined, errs)
        self.assertTrue("发权" in joined, errs)

    def test_keeps_form_only_rules(self) -> None:
        errs = self._scan("- 新行必须有需求编号。本 type 编号前缀：`CFG-*`。\n")
        joined = "\n".join(errs)
        self.assertFalse("SK_SLOT_RULES" in joined, errs)


if __name__ == "__main__":
    raise SystemExit(unittest.main())

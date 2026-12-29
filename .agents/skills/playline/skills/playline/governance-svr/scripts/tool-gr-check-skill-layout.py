# -*- coding: utf-8 -*-

# @xc.asset id: tool-gr-check-skill-layout
# @layer: skill
# @stage: -
# @profile: -
# @purpose: Check sdd skill catalog, orchestration, script ownership, frameworks refs
# @owners: governance-svr

"""开发期自检：sdd 目录 / 编排 / 脚本所有权 / knowledge/frameworks 引用。

规则：同 skill `references/rules.md`
用法：

  py -3 skills/playline/governance-svr/scripts/tool-gr-check-skill-layout.py
  py -3 skills/playline/governance-svr/scripts/tool-gr-check-skill-layout.py --scope all
"""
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

import argparse
import re
import sys
import json
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))
from _kb_profile import load_profile  # noqa: E402

# scripts/ → skill → review → skills → .dsh → repo
REPO_ROOT = Path(__file__).resolve().parents[4]

_NO_SCRIPTS_RE = re.compile(
    r"本\s*skill[^\n]{0,24}无[^\n]{0,8}scripts/?",
    re.I,
)
_PY_CMD_RE = re.compile(
    r"(?:py\s+-3|python3)\s+((?:skills|commands|scripts)[^\s`\\]+?\.py)",
    re.I,
)
_YAML_TPL_RE = re.compile(
    r"^[ \t]*(?:-[ \t]+)?(?:publish|rules|extract):[ \t]+(\S+)",
    re.M,
)
_FLOW_SKILL_RE = re.compile(r"^[ \t]*-?[ \t]*skill:[ \t]+([^\s#]+)[ \t]*(?:\#.*)?$", re.M)
_BARE_ARCHITECT_RE = re.compile(r"(?<![\w-])architect\.md")
_OWNED_SCRIPT_RE = re.compile(r"^(tool-.+|tpl-[a-z]+-script-.+)\.py$")
_KNOWLEDGE_FW_RE = re.compile(r"knowledge/frameworks/[^\s'\"#]+")
_KB_ID_RE = re.compile(r"(?<![A-Za-z0-9_])(?:how|fact|ref)-[a-z0-9-]+")
_KB_DD_RE = re.compile(r"(?<![A-Za-z0-9_])dd_[a-z][a-z0-9_]*")
_BAD_EXPAND_RE = re.compile(
    r"knowledge/`?\s*→\s*`?\.xflow/xc/(?!knowledge/)",
)
_YAML_SKIP = {"null", "~", "none", "-", "true", "false"}
_RULE_TPL_RE = re.compile(r"^tpl-.+-rule-.+\.md$")
_SK_CLONE_RATIO = 0.85
_SK_CLONE_MIN_SAME = 15
_ITEM_RE = re.compile(r"^\s*\d+\.\s")
_HEAD_RE = re.compile(r"^#{1,6}\s")
_SYMBOL_HEAD_RE = re.compile(r"^#{1,6}\s+(?:\d+\.\s*)?符号")
_SK_SLOT_FILE_RE = re.compile(r"(?<![A-Za-z0-9_])(?:how|fact|ref)-[a-z0-9-]+\.md")
_SK_SLOT_DD_SEC_RE = re.compile(r"(?<![A-Za-z0-9_])dd_[a-z][a-z0-9_]*(?:\s*§|\s*第)")
# rules 复述知识库业务口径（资格谁 overlay / 公式谁算 / 续局在哪），不是产物形态
_RULE_BIZ_RE = re.compile(r"发权|整表抄|续局|轮庄|整场号|乘倍|赔付|流局序")
_SUBAGENT_ASSIGN_RE = re.compile(r"subagent_type\s*=")
_PROXY_WRITE_RE = re.compile(r"主\s*Agent\s*代写")
_DESC_KEY_RE = re.compile(r"^description:\s*(.*)$")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_SK_PLAIN_MAX = 200
_H2_NAMED_RE = re.compile(r"^##\s+(?:(\d+)\.\s*)?(.+?)\s*$")
_YILEI_RE = re.compile(r"一类：\s*`?(RC-[A-Z0-9-]+)`?")
_RC_BARE_RE = re.compile(r"(?:认|见|详见|怎么写见)\s*`?RC-[A-Z0-9-]+")
_RC_TOKEN_RE = re.compile(r"RC-[A-Z0-9-]+")
_SPEC_PREFIX_RE = re.compile(
    r"(?:HU|OP|FLOW|FAN|BASE|SETTLE|CFG)-"
    r"|（(?:HU|OP|FLOW|FAN)）"
)
_ANTI_ITEM_RE = re.compile(r"^\d+\.\s")
_ANTI_MAX = 8
_SEC_ROLE = {
    "对照": 1,
    "做法": 2,
    "符号": 3,
    "反例": 4,
}
_PRODUCT_WHITELIST = {"xyid_window.md"}
_ORCH = {
    "brief-skill",
    "contract-skill",
    "blueprint-skill",
    "code-skill",
    "test-rule-skill",
    "test-gamelogic-rule-skill",
    "test-design-skill",  # 规则 home / 说明卡；叶子由 flow-test.yaml 串联，本卡不进 flow
    "test-verify-skill",
    "mahjong-local-dev-stack-skill",
    "fan-regen-skill",  # 按需工具，不进 replay-table flow
    # replay-table 1→7 由编排卡自循环派，不进 flow-gamelogic.yaml
    "1-test-so-prep-skill",
    "2-test-env-skill",
    "3-test-data-skill",
    "4-test-fixture-skill",
    "5-test-run-skill",
    "6-test-fixed-skill",
    "7-test-kb-evolve-skill",
}
_DEPRECATED_DD = {
    "1-blueprint-module-skill",
    "1-blueprint-define-config-skill",
}
_SCOPES = (
    "all",
    "brief",
    "contract",
    "blueprint",
    "land-source",
    "replay-table",
    "accept-build",
    "knowledge",
)
_REQUIRED_1_SPEC = (
    "brief-skill/SKILL.md",
    "brief-skill/references/yaml/flow.yaml",
    "brief-source-skill/SKILL.md",
    "brief-source-skill/references/yaml/source.yaml",
    "2-spec-duty-skill/SKILL.md",
    "2-spec-duty-skill/agents/duty-completer.md",
    "2-spec-duty-skill/references/yaml/duty.yaml",
    "3-spec-check-skill/SKILL.md",
    "4-spec-resolve-skill/SKILL.md",
)
_REQUIRED_3_ARCH = (
    "contract-skill/SKILL.md",
    "contract-skill/references/yaml/flow.yaml",
    "freeze-contract-scaffold-skill/SKILL.md",
    "freeze-contract-scaffold-skill/references/yaml/scaffold.yaml",
    "3-contract-other-module-skill/SKILL.md",
    "3-contract-other-module-skill/references/yaml/other.yaml",
    "3-contract-other-module-skill/references/agents/module-architect.md",
    "4-contract-proto-skill/SKILL.md",
    "4-contract-proto-skill/agents/proto-architect.md",
    "4-contract-proto-skill/references/yaml/proto.yaml",
)
_REQUIRED_4_DESIGN = (
    "blueprint-skill/SKILL.md",
    "blueprint-skill/references/yaml/flow.yaml",
    "blueprint-skill/references/yaml/flow-server.yaml",
    "blueprint-skill/references/yaml/flow-client.yaml",
    "blueprint-skill/references/yaml/flow-test.yaml",
    "test/1-test-source-skill/SKILL.md",
    "test/7-test-check-skill/SKILL.md",
    "test/test-design-skill/SKILL.md",
    "test/test-design-skill/references/rules.md",
    "server/1-blueprint-data-skill/SKILL.md",
    "server/1-blueprint-data-skill/agents/data-designer.md",
    "server/1-blueprint-data-skill/references/yaml/data.yaml",
    "server/2-blueprint-core-skill/SKILL.md",
    "server/2-blueprint-core-skill/agents/core-designer.md",
    "server/2-blueprint-core-skill/references/yaml/core.yaml",
    "server/write-blueprint-step-skill/SKILL.md",
    "server/write-blueprint-step-skill/agents/step-designer.md",
    "server/write-blueprint-step-skill/references/yaml/step.yaml",
    "server/4-blueprint-logic-skill/SKILL.md",
    "server/4-blueprint-logic-skill/agents/logic-designer.md",
    "server/4-blueprint-logic-skill/references/yaml/logic.yaml",
    "server/6-blueprint-check-skill/SKILL.md",
    "client/0-blueprint-client-stage-skill/SKILL.md",
    "client/0-blueprint-client-stage-skill/references/yaml/bundle.yaml",
    "client/0-blueprint-client-stage-skill/references/agents/stage-designer.md",
    "client/0-blueprint-client-stage-skill/references/publish/blueprint-pub-client-stage.md",
    "client/1-blueprint-client-define-skill/SKILL.md",
    "client/1-blueprint-client-define-skill/references/yaml/bundle.yaml",
    "client/2-blueprint-client-game-data-skill/SKILL.md",
    "client/2-blueprint-client-game-data-skill/references/yaml/bundle.yaml",
    "client/write-blueprint-client-protocol-skill/SKILL.md",
    "client/write-blueprint-client-protocol-skill/references/yaml/bundle.yaml",
    "client/5-blueprint-client-cmd-skill/SKILL.md",
    "client/5-blueprint-client-cmd-skill/references/yaml/bundle.yaml",
    "client/6-blueprint-client-interaction-skill/SKILL.md",
    "client/6-blueprint-client-interaction-skill/references/yaml/bundle.yaml",
    "client/6-blueprint-client-interaction-skill/references/agents/interaction-designer.md",
    "client/7-blueprint-client-check-skill/SKILL.md",
)
_REQUIRED_5_CODE = (
    "code-skill/SKILL.md",
    "code-skill/references/yaml/flow-server.yaml",
    "code-skill/references/yaml/flow-client.yaml",
    "server/1-code-data-skill/SKILL.md",
    "server/1-code-data-skill/agents/data-implementer.md",
    "server/1-code-data-skill/references/yaml/data.yaml",
    "server/2-code-core-skill/SKILL.md",
    "server/2-code-core-skill/agents/core-implementer.md",
    "server/2-code-core-skill/references/yaml/core.yaml",
    "server/3-code-step-skill/SKILL.md",
    "server/3-code-step-skill/agents/step-implementer.md",
    "server/3-code-step-skill/references/yaml/step.yaml",
    "server/land-source-logic-skill/SKILL.md",
    "server/land-source-logic-skill/agents/logic-implementer.md",
    "server/land-source-logic-skill/references/yaml/logic.yaml",
    "server/6-code-analyze-compile-skill/SKILL.md",
    "server/6-code-analyze-compile-skill/references/yaml/compile.yaml",
    "client/1-code-client-protocol-skill/SKILL.md",
    "client/1-code-client-protocol-skill/references/yaml/bundle.yaml",
    "client/2-code-client-define-skill/SKILL.md",
    "client/2-code-client-define-skill/references/yaml/bundle.yaml",
    "client/3-code-client-game-data-skill/SKILL.md",
    "client/3-code-client-game-data-skill/references/yaml/bundle.yaml",
    "client/land-source-client-cmd-skill/SKILL.md",
    "client/land-source-client-cmd-skill/references/yaml/bundle.yaml",
)
_REQUIRED_5_TEST = (
    "test-rule-skill/SKILL.md",
    "test-rule-skill/references/yaml/flow.yaml",
    "test-rule-skill/references/yaml/flow-gamelogic.yaml",
    "test-rule-skill/references/agents/lane-orchestrator.md",
    "gamelogic/test-gamelogic-rule-skill/SKILL.md",
    "gamelogic/test-gamelogic-rule-skill/references/rules.md",
    "gamelogic/test-gamelogic-rule-skill/references/yaml/advance.yaml",
    "gamelogic/1-test-so-prep-skill/SKILL.md",
    "gamelogic/2-test-env-skill/SKILL.md",
    "gamelogic/3-test-data-skill/SKILL.md",
    "gamelogic/4-test-fixture-skill/SKILL.md",
    "gamelogic/5-test-run-skill/SKILL.md",
    "gamelogic/6-test-fixed-skill/SKILL.md",
    "gamelogic/7-test-kb-evolve-skill/SKILL.md",
)
_REQUIRED_6_TEST = (
    "test-verify-skill/SKILL.md",
    "mahjong-local-dev-stack-skill/SKILL.md",
)


def _rel(repo: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _add(errs: list[str], severity: str, code: str, rel: str, msg: str) -> None:
    errs.append("%s %s %s: %s" % (severity, code, rel, msg))


def _baseline_path(repo: Path) -> Path:
    return Path(__file__).resolve().parent / _BASELINE_NAME


def _load_baseline(repo: Path) -> dict:
    path = _baseline_path(repo)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    files = data.get("files") if isinstance(data, dict) else None
    return files if isinstance(files, dict) else {}


def _dump_baseline(repo: Path, files: dict) -> None:
    path = _baseline_path(repo)
    payload = {"files": dict(sorted(files.items()))}
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _practice_body(lines: list[str]) -> list[str]:
    start = None
    for idx, raw in enumerate(lines):
        if raw.startswith("## 2.") or raw.startswith("## 2 "):
            start = idx
            break
    if start is None:
        return []
    end = len(lines)
    for idx in range(start + 1, len(lines)):
        if lines[idx].startswith("## "):
            end = idx
            break
    return lines[start + 1 : end]


def _without_fences(body: list[str]) -> list[str]:
    out: list[str] = []
    in_fence = False
    for raw in body:
        if raw.startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append(raw)
    return out


def _hard_metrics(text: str) -> dict:
    body = _without_fences(_practice_body(text.splitlines()))
    steps = 0
    hard = 0
    cur = 0
    max_step = 0
    rc_on: dict[str, int] = {}
    for raw in body:
        if _STEP_RE.match(raw):
            if steps:
                max_step = max(max_step, cur)
            steps += 1
            cur = 0
        n = raw.count("**硬卡**")
        if n:
            hard += n
            cur += n
            for rc_id in _RC_TOKEN_IN_LINE.findall(raw):
                rc_on[rc_id] = rc_on.get(rc_id, 0) + 1
    if steps:
        max_step = max(max_step, cur)
    dens = (hard / steps) if steps else 0.0
    return {
        "steps": steps,
        "hard": hard,
        "dens": round(dens, 4),
        "max_step": max_step,
        "rc_max": max(rc_on.values()) if rc_on else 0,
    }


def _worse(cur: dict, old: dict) -> bool:
    return (
        cur["dens"] > old.get("dens", 0)
        or cur["max_step"] > old.get("max_step", 0)
        or cur["rc_max"] > old.get("rc_max", 0)
        or cur["hard"] > old.get("hard", 0)
    )


def _density_flags(cur: dict, old: dict | None) -> list[tuple[str, str]]:
    flags: list[tuple[str, str]] = []
    if old is None:
        if cur["dens"] > 1.5:
            flags.append(("KB_HARD_DENSITY", "new dens=%.2f >1.5" % cur["dens"]))
        if cur["max_step"] > 3:
            flags.append(("KB_HARD_BUCKET", "new max_step=%d >3" % cur["max_step"]))
        if cur["rc_max"] > 2:
            flags.append(("KB_HARD_RC", "new rc_max=%d >2" % cur["rc_max"]))
        return flags
    if cur["max_step"] > 3 and cur["max_step"] > old.get("max_step", 0):
        flags.append(
            (
                "KB_HARD_BUCKET",
                "max_step %d > baseline %d" % (cur["max_step"], old.get("max_step", 0)),
            )
        )
    if cur["dens"] > old.get("dens", 0):
        flags.append(
            (
                "KB_HARD_DENSITY",
                "dens %.2f > baseline %.2f" % (cur["dens"], old.get("dens", 0)),
            )
        )
    if cur["rc_max"] > 2 and cur["rc_max"] > old.get("rc_max", 0):
        flags.append(
            (
                "KB_HARD_RC",
                "rc_max %d > baseline %d" % (cur["rc_max"], old.get("rc_max", 0)),
            )
        )
    return flags


def _check_kb_hard_density(repo: Path, errs: list[str]) -> None:
    base = _kb_base_dir(repo)
    if base is None:
        return
    ledger = _load_baseline(repo)
    if not ledger:
        return
    for path in sorted(base.rglob("*.md")):
        stem = path.stem
        if not (stem.startswith("how-") or stem.startswith("fact-")):
            continue
        rel = _rel(repo, path)
        cur = _hard_metrics(_read(path))
        for code, msg in _density_flags(cur, ledger.get(rel)):
            _add(errs, "P1", code, rel, msg)


def _practice_step_ids(text: str) -> set[int]:
    found: set[int] = set()
    for raw in _without_fences(_practice_body(text.splitlines())):
        match = _STEP_RE.match(raw)
        if match:
            found.add(int(raw.split(".", 1)[0]))
    return found


def _check_hld_contract(repo: Path, errs: list[str]) -> None:
    base = _kb_base_dir(repo)
    if base is None:
        return
    by_name = {path.name: path for path in base.rglob("*.md")}
    for name, spec in _HLD_CONTRACT.items():
        path = by_name.get(name)
        if path is None:
            continue
        text = _read(path)
        rel = _rel(repo, path)
        for needle in spec["needles"]:
            if needle not in text:
                _add(errs, "P0", "KB_HLD_CONTRACT", rel, "missing %s" % needle)
        have = _practice_step_ids(text)
        for num in spec.get("steps") or ():
            if num not in have:
                _add(errs, "P0", "KB_HLD_CONTRACT", rel, "missing step %d" % num)


def _title_len(title: str) -> int:
    return len(_TITLE_ATOM_RE.findall(title))


def _practice_groups(text: str) -> tuple[int, int, list[str], list[int]]:
    body = _without_fences(_practice_body(text.splitlines()))
    titles: list[str] = []
    group_sizes: list[int] = []
    steps = 0
    cur = 0
    in_group = False
    max_run = 0

    def _close() -> None:
        nonlocal max_run, cur
        if cur:
            max_run = max(max_run, cur)
            if in_group:
                group_sizes.append(cur)
        cur = 0

    for raw in body:
        if raw.startswith("### "):
            _close()
            in_group = True
            titles.append(raw[4:].strip())
            continue
        if _STEP_RE.match(raw):
            steps += 1
            cur += 1
    _close()
    return steps, max_run, titles, group_sizes


def _step_run_flags(stem: str, text: str) -> list[str]:
    if stem in _STEP_GROUP_EXEMPT:
        return []
    steps, max_run, titles, group_sizes = _practice_groups(text)
    flags: list[str] = []
    if steps >= 10:
        if not titles:
            flags.append("steps=%d no ###" % steps)
        if max_run > 5:
            flags.append("max_run=%d >5" % max_run)
    if steps <= 7 and titles:
        flags.append("steps=%d has ###" % steps)
    if any(size == 1 for size in group_sizes):
        flags.append("1-step group")
    for title in titles:
        if _TITLE_BAN_RE.search(title) or _title_len(title) > 12:
            flags.append("bad title %s" % title)
    expect_one = False
    for raw in _without_fences(_practice_body(text.splitlines())):
        if raw.startswith("### "):
            expect_one = True
            continue
        if _STEP_RE.match(raw):
            num = int(raw.split(".", 1)[0])
            if expect_one and num != 1:
                flags.append("group not from 1")
            expect_one = False
    return flags


def _check_kb_step_run(repo: Path, errs: list[str]) -> None:
    base = _kb_base_dir(repo)
    if base is None:
        return
    for path in sorted(base.rglob("how-*.md")):
        for msg in _step_run_flags(path.stem, _read(path)):
            _add(errs, "WATCH", "KB_STEP_RUN", _rel(repo, path), msg)


def _collect_seed_metrics(repo: Path) -> dict:
    base = _kb_base_dir(repo)
    out: dict = {}
    if base is None:
        return out
    for path in sorted(base.rglob("*.md")):
        stem = path.stem
        if not (stem.startswith("how-") or stem.startswith("fact-")):
            continue
        out[_rel(repo, path)] = _hard_metrics(_read(path))
    return out


def _resolve_targets(repo: Path, raw: list[str]) -> set[str]:
    hits: set[str] = set()
    repo_r = repo.resolve()
    for item in raw:
        p = Path(item)
        cand = p if p.is_absolute() else (repo_r / item)
        try:
            rel = cand.resolve().relative_to(repo_r).as_posix()
        except Exception:
            rel = item.replace("\\", "/")
        hits.add(rel)
        hits.add(Path(rel).name)
        hits.add(Path(rel).stem)
    return hits


def _err_touches_target(line: str, targets: set[str]) -> bool:
    match = _ERR_LINE_RE.match(line)
    if not match:
        return False
    code = match.group(2)
    rel = match.group(3).replace("\\", "/")
    msg = match.group(4)
    names = {rel, Path(rel).name, Path(rel).stem}
    if names & targets:
        return True
    if code not in _FAMILY_CODES:
        return False
    blob = (rel + " " + msg).replace("\\", "/")
    for item in targets:
        if item and item in blob:
            return True
    return False


def _filter_errs(errs: list[str], targets: set[str]) -> list[str]:
    if not targets:
        return errs
    return [line for line in errs if _err_touches_target(line, targets)]


def _sdd(repo: Path) -> Path:
    return repo / "skills"


def _sdd1(repo: Path) -> Path:
    return _sdd(repo) / "lock-brief"


def _sdd2(repo: Path) -> Path:
    return _sdd(repo) / "freeze-contract"


def _sdd3(repo: Path) -> Path:
    return _sdd(repo) / "write-blueprint"


def _sdd4(repo: Path) -> Path:
    return _sdd(repo) / "land-source"


def _sdd5(repo: Path) -> Path:
    return _sdd(repo) / "replay-table"


def _sdd6(repo: Path) -> Path:
    return _sdd(repo) / "accept-build"


def _iter_skill_dirs(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    return [path.parent for path in sorted(root.rglob("SKILL.md"))]


def _iter_skill_py(skill_dir: Path) -> list[Path]:
    scripts = skill_dir / "scripts"
    if not scripts.is_dir():
        return []
    return sorted(p for p in scripts.glob("*.py") if p.is_file())


def _family_yaml_variants(path: Path) -> list[Path]:
    """家族阶段 yaml 放在工作区内容包 `packs/<type>/stage-yaml/<skill>/`。"""
    parts = path.parts
    if len(parts) >= 3 and parts[-2] == "yaml" and parts[-3] == "references":
        skill_name = path.parent.parent.parent.name
        try:
            from bootstrap import workspace_root
            from pack import discover_types

            found = []
            for family in discover_types():
                packed = workspace_root() / "packs" / family / "stage-yaml" / skill_name / path.name
                if packed.is_file():
                    found.append(packed)
            return found
        except Exception:
            return []
    return []


def _check_required(repo: Path, root: Path, required: tuple[str, ...], errs: list[str]) -> None:
    if not root.is_dir():
        _add(errs, "P0", "CATALOG_ROOT", _rel(repo, root), "required skill root missing")
        return
    for rel in required:
        path = root / rel
        if path.is_file():
            continue
        if path.suffix == ".yaml" and _family_yaml_variants(path):
            continue
        _add(errs, "P0", "CATALOG_MISSING", _rel(repo, path), "required file missing")


def _yaml_tpl_raw(raw: str) -> str | None:
    value = raw.strip().strip("'\"")
    if not value or "<" in value or value.startswith("{"):
        return None
    if value.lower() in _YAML_SKIP:
        return None
    return value


def _check_yaml_templates(repo: Path, skill_dir: Path, errs: list[str]) -> None:
    yaml_dir = skill_dir / "references" / "yaml"
    if not yaml_dir.is_dir():
        return
    for yaml_path in sorted(yaml_dir.rglob("*.yaml")):
        text = _read(yaml_path)
        for match in _YAML_TPL_RE.finditer(text):
            raw = _yaml_tpl_raw(match.group(1))
            if raw is None:
                continue
            target = (skill_dir / raw).resolve()
            if not target.is_file():
                _add(
                    errs,
                    "P0",
                    "YAML_TPL_MISSING",
                    _rel(repo, yaml_path),
                    "publish/rules/extract missing: %s" % raw,
                )


def _check_flow_skills(repo: Path, flow: Path, lookup, errs: list[str]) -> None:
    if not flow.is_file():
        return
    for name in _FLOW_SKILL_RE.findall(_read(flow)):
        name = name.strip().strip("'\"")
        if name in _DEPRECATED_DD:
            _add(
                errs,
                "P0",
                "DEPRECATED_ENTRY",
                _rel(repo, flow),
                "deprecated skill must not be an entry: %s" % name,
            )
            continue
        skill_md = lookup(name)
        if skill_md is None or not skill_md.is_file():
            _add(
                errs,
                "P0",
                "FLOW_SKILL_MISSING",
                _rel(repo, flow),
                "skill dir missing: %s" % name,
            )


def _flow_names(*flows: Path) -> set[str]:
    names: set[str] = set()
    for flow in flows:
        if not flow.is_file():
            continue
        for name in _FLOW_SKILL_RE.findall(_read(flow)):
            names.add(name.strip().strip("'\""))
    return names


def _check_orphans(repo: Path, root: Path, flows: tuple[Path, ...], errs: list[str]) -> None:
    if not root.is_dir():
        return
    names = _flow_names(*flows)
    for skill_dir in _iter_skill_dirs(root):
        name = skill_dir.name
        if name in _ORCH or name in names:
            continue
        if "validation" in name and name.endswith("-skill"):
            continue
        _add(
            errs,
            "P1",
            "ORPHAN_SKILL",
            _rel(repo, skill_dir),
            "skill exists but is not in flow.yaml",
        )


def _check_no_scripts_declared(repo: Path, skill_dir: Path, errs: list[str]) -> None:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return
    if not _NO_SCRIPTS_RE.search(_read(skill_md)):
        return
    for path in _iter_skill_py(skill_dir):
        _add(
            errs,
            "P0",
            "DECLARED_NO_SCRIPTS",
            _rel(repo, path),
            "SKILL.md says no scripts/ but this file exists",
        )


def _owned_scripts(repo: Path) -> dict[str, str]:
    owned: dict[str, str] = {}
    root = _sdd(repo)
    if not root.is_dir():
        return owned
    for skill_dir in _iter_skill_dirs(root):
        for path in _iter_skill_py(skill_dir):
            if not _OWNED_SCRIPT_RE.match(path.name):
                continue
            owned[path.name] = _rel(repo, path)
    return owned


def _check_old_probes(repo: Path, errs: list[str]) -> None:
    owned = _owned_scripts(repo)
    if not owned:
        return
    tools = repo / "scripts"
    if not tools.is_dir():
        return
    for path in sorted(tools.rglob("*.py")):
        if path.name not in owned:
            continue
        _add(
            errs,
            "P0",
            "OLD_PROBE",
            _rel(repo, path),
            "script belongs in %s; delete this leftover" % owned[path.name],
        )


def _check_skill_cmds(repo: Path, skill_dir: Path, errs: list[str]) -> None:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return
    text = _read(skill_md)
    rel_md = _rel(repo, skill_md)
    for raw in _PY_CMD_RE.findall(text):
        norm = raw.replace("\\", "/")
        path = repo / norm
        if not path.is_file():
            _add(errs, "P0", "SKILL_CMD_MISSING", rel_md, "command path missing: %s" % raw)
            continue
        local = skill_dir / "scripts" / Path(norm).name
        if norm.startswith("scripts/") and local.is_file():
            _add(
                errs,
                "P0",
                "OLD_ENTRY",
                rel_md,
                "command still points to tools/; use %s" % _rel(repo, local),
            )


def _check_architect_inject(repo: Path, skill_dir: Path, errs: list[str]) -> None:
    if skill_dir.name in _ORCH:
        return
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return
    for line in _read(skill_md).splitlines():
        if not _BARE_ARCHITECT_RE.search(line):
            continue
        if "禁止" in line or "不要" in line or "不得" in line:
            continue
        _add(
            errs,
            "P1",
            "ARCHITECT_INJECT",
            _rel(repo, skill_md),
            "numbered skill must not inject architect.md: %s" % line.strip()[:120],
        )
        break


def _check_knowledge_expand(repo: Path, skill_dir: Path, errs: list[str]) -> None:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return
    if _BAD_EXPAND_RE.search(_read(skill_md)):
        _add(
            errs,
            "P1",
            "EXPAND_KNOWLEDGE",
            _rel(repo, skill_md),
            "knowledge/ must expand to kb/",
        )


_SLOT_C = {"how-inherit-priority", "how-readonly"}
_ARCH_WRITE_HOW = {
    "how-proto",
    "how-define",
    "how-fantype",
    "how-data",
    "how-config",
    "how-init",
    "how-play-affix",
    "how-step-hook",
    "how-action",
    "how-hu",
    "how-scenario",
}
_CODE_ALLOW_FACT = {"fact-zhuang"}
_HLD_CONTRACT = {
    "how-config.md": {
        "needles": (
            "创房清单只认 Config 符号名（JSON key / `SetXxx`）",
            "禁止把 Data 口形参写进创房清单类型列",
            "写 Config 字段前先扫",
            "`LoadBox` / `LoadGold`",
            "清单**落点列**",
        ),
        "steps": (),
    },
    "how-init.md": {
        "needles": (
            "主清单只列独立 Step",
            "蓝图只给焊装表每个 ②/③",
            "`CreateStep` 该层类",
        ),
        "steps": (),
    },
    "how-proto.md": {
        "needles": (
            "① 复用 → ② 系列",
            "一对一：",
            "流水袋与局终袋",
            "保持 `int32`",
            "已冻结阶段宏",
            "② Relink 只嵌本层或 ①",
        ),
        "steps": (),
    },
    "how-fantype.md": {
        "needles": (
            "冻结清单只收需求已有独立编号的行",
            "逐字抄冻结表",
            "倍率列只认已写数字",
        ),
        "steps": (),
    },
}
_FAMILY_CODES = {"KB_RC_DUP", "KB_INDEX", "KB_DUP_QUESTION"}
_BASELINE_NAME = "kb_hardcard_baseline.json"
_ERR_LINE_RE = re.compile(r"^(P0|P1|WATCH) (\S+) (\S+): (.*)$")
_STEP_RE = re.compile(r"^\d+\.\s")
_RC_TOKEN_IN_LINE = re.compile(r"RC-[A-Z0-9-]+")
_ANTI_EXEMPT = {
    "how-inherit-priority",
    "how-readonly",
    "how-stub",
    "how-step-api",
    "how-context",
}
_STEP_GROUP_EXEMPT = {"how-guoshou", "how-result", "how-readonly"}
_TITLE_BAN_RE = re.compile(r"禁止|必须|只认|不写|，|。")
_TITLE_ATOM_RE = re.compile(r"[A-Za-z0-9_*]+|[\u4e00-\u9fff]")
_FW_SERVER_RE = re.compile(r"knowledge/frameworks/server/")


def _yaml_stage(path: Path) -> str | None:
    text = path.as_posix()
    if "/contract/" in text:
        return "contract"
    if "/blueprint/" in text:
        return "blueprint"
    if "/land-source/" in text:
        return "land-source"
    return None


def _kb_card_re(profile: str) -> re.Pattern[str]:
    return re.compile(
        r"knowledge/frameworks/server/(?:(?:%s|<profile>)/)?base/[^/\s]+/((?:fact|how|ref)-[a-z0-9-]+)\.md"
        % re.escape(profile)
    )


def _try_profile(repo: Path) -> tuple[str, Path] | None:
    try:
        return load_profile(repo)
    except SystemExit:
        return None


def _kb_base_dir(repo: Path) -> Path | None:
    loaded = _try_profile(repo)
    if loaded is None:
        return None
    base = loaded[1] / "base"
    return base if base.is_dir() else None


def _profile_err(repo: Path, errs: list[str], rel: str, exc: BaseException) -> None:
    _add(errs, "P0", "KB_PROFILE", rel, str(exc) or "project_profile missing")


def _check_kb_inject_kind(repo: Path, root: Path, errs: list[str]) -> None:
    if not root.is_dir():
        return
    try:
        profile, _kb = load_profile(repo)
    except SystemExit as exc:
        hits = [p for p in sorted(root.rglob("*.yaml")) if _FW_SERVER_RE.search(_read(p))]
        if hits:
            _profile_err(repo, errs, _rel(repo, hits[0]), exc)
        return
    card_re = _kb_card_re(profile)
    for yaml_path in sorted(root.rglob("*.yaml")):
        stage = _yaml_stage(yaml_path)
        text = _read(yaml_path)
        rel = _rel(repo, yaml_path)
        for fw in _FW_SERVER_RE.findall(text):
            _add(errs, "P0", "KB_PROFILE", rel, "yaml writes %s; use <profile>" % fw)
        if stage is None:
            continue
        for match in card_re.finditer(text):
            stem = match.group(1)
            if (
                stage == "contract"
                and stem.startswith("how-")
                and stem not in _SLOT_C
                and stem not in _ARCH_WRITE_HOW
            ):
                _add(errs, "P0", "KB_INJECT_KIND", rel, "contract injects %s" % stem)
            if stage == "land-source" and stem.startswith("fact-") and stem not in _CODE_ALLOW_FACT:
                _add(errs, "P0", "KB_INJECT_KIND", rel, "land-source injects %s" % stem)


def _check_knowledge_refs(repo: Path, root: Path, errs: list[str]) -> None:
    if not root.is_dir():
        return
    seen: set[str] = set()
    for yaml_path in sorted(root.rglob("*.yaml")):
        for raw in _KNOWLEDGE_FW_RE.findall(_read(yaml_path)):
            raw = raw.rstrip(".,;:)'\"")
            if not raw or "<" in raw:
                continue
            key = "%s|%s" % (_rel(repo, yaml_path), raw)
            if key in seen:
                continue
            seen.add(key)
            target = repo / raw
            if not target.is_file():
                _add(
                    errs,
                    "P0",
                    "KNOWLEDGE_MISSING",
                    _rel(repo, yaml_path),
                    "frameworks path missing: %s" % raw,
                )


def _check_dd_validation_skill(repo: Path, sdd4: Path, errs: list[str]) -> None:
    if not sdd4.is_dir():
        return
    for skill_md in sdd4.rglob("SKILL.md"):
        name = skill_md.parent.name
        if "validation" in name and name.endswith("-skill"):
            _add(
                errs,
                "P0",
                "DD_VALIDATION_SKILL",
                _rel(repo, skill_md.parent),
                "blueprint must not open a standalone validation skill",
            )


def _lookup_flat(root: Path):
    def lookup(name: str) -> Path | None:
        path = root / name / "SKILL.md"
        return path if path.is_file() else None

    return lookup


def _lookup_lane(root: Path, lane: str):
    def lookup(name: str) -> Path | None:
        path = root / lane / name / "SKILL.md"
        return path if path.is_file() else None

    return lookup


def _rule_tpl_files(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    return [p for p in sorted(root.rglob("*.md")) if p.is_file() and _RULE_TPL_RE.match(p.name)]


def _nonempty_lines(path: Path) -> set[str]:
    return {ln.strip() for ln in _read(path).splitlines() if ln.strip()}


def _check_sk_clone(repo: Path, root: Path, errs: list[str]) -> None:
    files = _rule_tpl_files(root)
    if len(files) < 2:
        return
    packed = [(path, _nonempty_lines(path)) for path in files]
    for i, (a_path, a_lines) in enumerate(packed):
        if len(a_lines) < _SK_CLONE_MIN_SAME:
            continue
        for b_path, b_lines in packed[i + 1 :]:
            denom = max(len(a_lines), len(b_lines))
            if denom == 0:
                continue
            same = a_lines & b_lines
            if len(same) < _SK_CLONE_MIN_SAME:
                continue
            ratio = float(len(same)) / float(denom)
            if ratio < _SK_CLONE_RATIO:
                continue
            _add(
                errs,
                "P1",
                "SK_CLONE",
                _rel(repo, a_path),
                "same-line ratio %.2f vs %s (same=%d diff=%d)"
                % (ratio, _rel(repo, b_path), len(same), len(a_lines ^ b_lines)),
            )


def _section_has_hardcard(lines: list[str], idx: int) -> bool:
    start = 0
    for k in range(idx, -1, -1):
        if _ITEM_RE.match(lines[k]) or _HEAD_RE.match(lines[k]):
            start = k
            break
    end = len(lines)
    for k in range(idx + 1, len(lines)):
        if _ITEM_RE.match(lines[k]) or _HEAD_RE.match(lines[k]):
            end = k
            break
    return "硬卡" in "\n".join(lines[start:end])


def _in_symbol_section(lines: list[str], idx: int) -> bool:
    for k in range(idx, -1, -1):
        if _HEAD_RE.match(lines[k]):
            return bool(_SYMBOL_HEAD_RE.match(lines[k]))
    return False


def _h2_role(title: str) -> int | None:
    title = title.strip()
    for name, num in _SEC_ROLE.items():
        if title == name or title.startswith(name):
            return num
    if title.startswith("RC") or "RC-" in title or title.startswith("纪律"):
        return 5
    return None


def _opening_has_hardcard(lines: list[str]) -> bool:
    started = False
    for raw in lines:
        if raw.startswith("# "):
            started = True
            continue
        if not started:
            continue
        if raw.startswith("## "):
            break
        if "**硬卡**" in raw:
            return True
    return False


def _opening_plain_lines(lines: list[str]) -> list[str]:
    started = False
    out: list[str] = []
    for raw in lines:
        if raw.startswith("# "):
            started = True
            continue
        if not started:
            continue
        if raw.startswith("## "):
            break
        text = raw.strip()
        if text.startswith(">"):
            text = text[1:].strip()
        if text:
            out.append(text)
    return out


def _opening_is_see_scope(lines: list[str]) -> bool:
    got = _opening_plain_lines(lines)
    return got == ["见对照。"] or got == ["见对照"]


def _has_scope_section(lines: list[str]) -> bool:
    for _idx, _num, title in _iter_h2(lines):
        if _h2_role(title) == 1:
            return True
    return False


def _scope_section_lines(lines: list[str]) -> list[str]:
    start = None
    for idx, _num, title in _iter_h2(lines):
        if _h2_role(title) == 1:
            start = idx
            break
    if start is None:
        return []
    end = len(lines)
    for k in range(start + 1, len(lines)):
        if lines[k].startswith("## "):
            end = k
            break
    return lines[start + 1 : end]


def _scope_format_ok(stem: str, lines: list[str]) -> bool:
    body = [ln.strip() for ln in _scope_section_lines(lines) if ln.strip()]
    if len(body) != 2:
        return False
    return body[0].startswith("- 对照：") and body[1].startswith("- 不对照：")


def _iter_h2(lines: list[str]) -> list[tuple[int, int | None, str]]:
    found: list[tuple[int, int | None, str]] = []
    for idx, raw in enumerate(lines):
        match = _H2_NAMED_RE.match(raw)
        if not match:
            continue
        num = int(match.group(1)) if match.group(1) else None
        found.append((idx, num, match.group(2).strip()))
    return found


def _anti_count(lines: list[str], start: int) -> int:
    end = len(lines)
    for k in range(start + 1, len(lines)):
        if lines[k].startswith("## "):
            end = k
            break
    return sum(1 for raw in lines[start + 1 : end] if _ANTI_ITEM_RE.match(raw))


def _check_kb_card_format(repo: Path, errs: list[str]) -> None:
    base = _kb_base_dir(repo)
    if base is None:
        return
    yilei: dict[str, list[str]] = {}
    for path in sorted(base.rglob("*.md")):
        stem = path.stem
        rel = _rel(repo, path)
        text = _read(path)
        for rc_id in _YILEI_RE.findall(text):
            yilei.setdefault(rc_id, [])
            if rel not in yilei[rc_id]:
                yilei[rc_id].append(rel)
        if not (stem.startswith("how-") or stem.startswith("fact-")):
            continue
        lines = text.splitlines()
        if _opening_has_hardcard(lines):
            _add(errs, "P0", "KB_OPEN_HARD", rel, "opening has **硬卡**")
        if not _opening_is_see_scope(lines):
            _add(errs, "P0", "KB_OPEN_SCOPE", rel, "opening must be 见对照")
        if not _has_scope_section(lines):
            _add(errs, "P0", "KB_NO_SCOPE", rel, "missing ## 1. 对照")
        elif not _scope_format_ok(stem, lines):
            _add(errs, "P0", "KB_SCOPE_FMT", rel, "## 1 not 对照/不对照 summary")
        for idx, raw in enumerate(lines):
            if raw.lstrip().startswith("一类："):
                continue
            if _RC_BARE_RE.search(raw):
                _add(errs, "P0", "KB_RC_BARE", rel, "line %d 认/见 RC-" % (idx + 1))
            stripped = _RC_TOKEN_RE.sub("", raw)
            hit = _SPEC_PREFIX_RE.search(stripped)
            if hit:
                _add(
                    errs,
                    "P0",
                    "KB_SPEC_PREFIX",
                    rel,
                    "line %d names %s" % (idx + 1, hit.group(0)),
                )
        last_role = 0
        for idx, num, title in _iter_h2(lines):
            role = _h2_role(title)
            if num is not None and num >= 6:
                _add(errs, "P0", "KB_SEC_ORDER", rel, "line %d ## %d" % (idx + 1, num))
                continue
            if role is None:
                _add(errs, "P0", "KB_SEC_ORDER", rel, "line %d extra ## %s" % (idx + 1, title))
                continue
            if num is not None and num != role:
                _add(
                    errs,
                    "P0",
                    "KB_SEC_ORDER",
                    rel,
                    "line %d ## %d. %s" % (idx + 1, num, title),
                )
            if role <= last_role:
                _add(errs, "P0", "KB_SEC_ORDER", rel, "line %d section not increasing" % (idx + 1))
            last_role = role
            if role == 4 and stem not in _ANTI_EXEMPT:
                n = _anti_count(lines, idx)
                if n > _ANTI_MAX:
                    _add(errs, "P0", "KB_ANTI_CAP", rel, "anti=%d (>8)" % n)
    for rc_id, files in sorted(yilei.items()):
        if len(files) < 2:
            continue
        _add(
            errs,
            "P0",
            "KB_RC_DUP",
            files[0],
            "%s also in %s" % (rc_id, ", ".join(files[1:])),
        )


def _check_kb_long_ban(repo: Path, errs: list[str]) -> None:
    base = _kb_base_dir(repo)
    if base is None:
        return
    for path in sorted(base.rglob("*.md")):
        lines = _read(path).splitlines()
        rel = _rel(repo, path)
        for idx, raw in enumerate(lines):
            stripped = raw.lstrip()
            if stripped.startswith("|") or _HEAD_RE.match(raw):
                continue
            if _in_symbol_section(lines, idx):
                continue
            n = len(raw)
            if n < 300:
                continue
            if "禁止" not in raw and "必须" not in raw:
                continue
            if _section_has_hardcard(lines, idx):
                continue
            if n >= 400:
                _add(errs, "P1", "KB_LONG_BAN", rel, "line %d len=%d no 硬卡" % (idx + 1, n))
            else:
                _add(errs, "WATCH", "KB_LONG_BAN", rel, "line %d len=%d watch" % (idx + 1, n))


def _check_slot_rules_agent(repo: Path, skill_dir: Path, errs: list[str]) -> None:
    pairs = (
        (skill_dir / "references" / "rules", "SK_SLOT_RULES"),
        (skill_dir / "agents", "SK_SLOT_AGENT"),
        (skill_dir / "references" / "agents", "SK_SLOT_AGENT"),
    )
    for folder, code in pairs:
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*.md")):
            if not path.is_file():
                continue
            text = _read(path)
            rel = _rel(repo, path)
            seen: set[str] = set()
            for match in _SK_SLOT_FILE_RE.finditer(text):
                name = match.group(0)
                if name in _PRODUCT_WHITELIST or name in seen:
                    continue
                seen.add(name)
                _add(errs, "P1", code, rel, "body names %s" % name)
            for match in _SK_SLOT_DD_SEC_RE.finditer(text):
                name = match.group(0).strip()
                if name in seen:
                    continue
                seen.add(name)
                _add(errs, "P1", code, rel, "body names %s" % name)
            if code == "SK_SLOT_RULES":
                for match in _RULE_BIZ_RE.finditer(text):
                    word = match.group(0)
                    if word in seen:
                        continue
                    seen.add(word)
                    _add(errs, "P1", code, rel, "rules restates knowledge: %s" % word)


def _front_description(text: str) -> str | None:
    if not text.startswith("---"):
        return None
    rest = text[3:]
    if rest.startswith("\n"):
        rest = rest[1:]
    end = rest.find("\n---")
    if end < 0:
        return None
    chunks: list[str] = []
    grab = False
    for ln in rest[:end].splitlines():
        if not grab:
            match = _DESC_KEY_RE.match(ln)
            if not match:
                continue
            grab = True
            tail = match.group(1).strip()
            if tail in {"", ">", "|"}:
                continue
            chunks.append(tail)
            continue
        if ln[:1] in {" ", "\t"}:
            chunks.append(ln.strip())
            continue
        break
    return "".join(chunks)


def _check_sk_plain(repo: Path, skill_dir: Path, errs: list[str]) -> None:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return
    desc = _front_description(_read(skill_md))
    rel = _rel(repo, skill_md)
    if desc is None or not desc:
        _add(errs, "P1", "SK_PLAIN", rel, "description missing")
        return
    compact = re.sub(r"\s+", "", desc)
    if not _CJK_RE.search(desc):
        _add(errs, "P1", "SK_PLAIN", rel, "description has no 汉字")
        return
    if len(compact) >= _SK_PLAIN_MAX:
        _add(
            errs,
            "P1",
            "SK_PLAIN",
            rel,
            "description compact=%d (>=%d)" % (len(compact), _SK_PLAIN_MAX),
        )


def _check_slot_skill(repo: Path, skill_dir: Path, errs: list[str]) -> None:
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return
    text = _read(skill_md)
    rel = _rel(repo, skill_md)
    if _SUBAGENT_ASSIGN_RE.search(text):
        _add(errs, "P1", "SK_SLOT_SKILL", rel, "writes subagent_type=")
    for match in _PROXY_WRITE_RE.finditer(text):
        window = text[max(0, match.start() - 8) : match.end() + 2]
        if "禁止" in window:
            continue
        _add(errs, "P1", "SK_SLOT_SKILL", rel, "主 Agent 代写 without 禁止")
        break
    seen: set[str] = set()
    for raw in text.splitlines():
        if "禁止" in raw:
            continue
        for match in _SK_SLOT_FILE_RE.finditer(raw):
            name = match.group(0)
            if name in _PRODUCT_WHITELIST or name in seen:
                continue
            seen.add(name)
            _add(errs, "P1", "SK_SLOT_SKILL", rel, "body names %s" % name)


def _walk_skills(repo: Path, root: Path, errs: list[str]) -> None:
    for skill_dir in _iter_skill_dirs(root):
        _check_yaml_templates(repo, skill_dir, errs)
        _check_no_scripts_declared(repo, skill_dir, errs)
        _check_skill_cmds(repo, skill_dir, errs)
        _check_architect_inject(repo, skill_dir, errs)
        _check_knowledge_expand(repo, skill_dir, errs)
        _check_slot_rules_agent(repo, skill_dir, errs)
        _check_slot_skill(repo, skill_dir, errs)
        _check_sk_plain(repo, skill_dir, errs)
    _check_knowledge_refs(repo, root, errs)
    _check_kb_inject_kind(repo, root, errs)


def _check_1_spec(repo: Path, errs: list[str]) -> None:
    root = _sdd1(repo)
    _check_required(repo, root, _REQUIRED_1_SPEC, errs)
    if not root.is_dir():
        return
    flow = root / "brief-skill" / "references" / "yaml" / "flow.yaml"
    _check_flow_skills(repo, flow, _lookup_flat(root), errs)
    _check_orphans(repo, root, (flow,), errs)
    _walk_skills(repo, root, errs)


def _check_2_arch(repo: Path, errs: list[str]) -> None:
    root = _sdd2(repo)
    _check_required(repo, root, _REQUIRED_3_ARCH, errs)
    if not root.is_dir():
        return
    flow = root / "contract-skill" / "references" / "yaml" / "flow.yaml"
    _check_flow_skills(repo, flow, _lookup_flat(root), errs)
    _check_orphans(repo, root, (flow,), errs)
    _walk_skills(repo, root, errs)
    _check_sk_clone(repo, root, errs)


def _check_3_design(repo: Path, errs: list[str]) -> None:
    root = _sdd3(repo)
    _check_required(repo, root, _REQUIRED_4_DESIGN, errs)
    if not root.is_dir():
        return
    _check_dd_validation_skill(repo, root, errs)
    flow_s = root / "blueprint-skill" / "references" / "yaml" / "flow-server.yaml"
    flow_c = root / "blueprint-skill" / "references" / "yaml" / "flow-client.yaml"
    flow_t = root / "blueprint-skill" / "references" / "yaml" / "flow-test.yaml"
    _check_flow_skills(repo, flow_s, _lookup_lane(root, "server"), errs)
    _check_flow_skills(repo, flow_c, _lookup_lane(root, "client"), errs)
    _check_flow_skills(repo, flow_t, _lookup_lane(root, "test"), errs)
    # test-design-skill 在 _ORCH；叶子以 flow-test 为准，避免误报 ORPHAN
    _check_orphans(repo, root, (flow_s, flow_c, flow_t), errs)
    _walk_skills(repo, root, errs)
    _check_sk_clone(repo, root, errs)


def _check_4_code(repo: Path, errs: list[str]) -> None:
    root = _sdd4(repo)
    _check_required(repo, root, _REQUIRED_5_CODE, errs)
    if not root.is_dir():
        return
    flow_s = root / "code-skill" / "references" / "yaml" / "flow-server.yaml"
    flow_c = root / "code-skill" / "references" / "yaml" / "flow-client.yaml"
    _check_flow_skills(repo, flow_s, _lookup_lane(root, "server"), errs)
    _check_flow_skills(repo, flow_c, _lookup_lane(root, "client"), errs)
    _check_orphans(repo, root, (flow_s, flow_c), errs)
    _walk_skills(repo, root, errs)
    _check_sk_clone(repo, root, errs)


def _check_5_test_rule(repo: Path, errs: list[str]) -> None:
    root = _sdd5(repo)
    _check_required(repo, root, _REQUIRED_5_TEST, errs)
    if not root.is_dir():
        return
    flow = root / "test-rule-skill" / "references" / "yaml" / "flow-gamelogic.yaml"
    _check_flow_skills(repo, flow, _lookup_lane(root, "gamelogic"), errs)
    # 1→7 / fan-regen 已在 _ORCH：编排卡自循环派，不进 flow，禁止 ORPHAN 误报
    _check_orphans(repo, root, (flow,), errs)
    _walk_skills(repo, root, errs)


def _check_5_test(repo: Path, errs: list[str]) -> None:
    root = _sdd6(repo)
    _check_required(repo, root, _REQUIRED_6_TEST, errs)
    if not root.is_dir():
        return
    _walk_skills(repo, root, errs)


def _check_knowledge_body(repo: Path, errs: list[str]) -> None:
    try:
        _profile, kb = load_profile(repo)
    except SystemExit as exc:
        info = workspace_root() / "req" / "xc_spce_info.json"
        _profile_err(repo, errs, _rel(repo, info), exc)
        return
    base = kb / "base"
    if not base.is_dir():
        return
    for path in sorted(base.rglob("*.md")):
        stem = path.stem
        text = _read(path)
        found: set[str] = set()
        for match in _KB_ID_RE.finditer(text):
            name = match.group(0)
            if name != stem:
                found.add(name)
        for match in _KB_DD_RE.finditer(text):
            found.add(match.group(0))
        rel = _rel(repo, path)
        for name in sorted(found):
            _add(errs, "P1", "KB_CROSS_REF", rel, "body names %s" % name)
    _check_kb_long_ban(repo, errs)
    _check_kb_card_format(repo, errs)
    _check_kb_hard_density(repo, errs)
    _check_hld_contract(repo, errs)
    _check_kb_step_run(repo, errs)


def _check_knowledge_only(repo: Path, errs: list[str]) -> None:
    root = _sdd(repo)
    _check_knowledge_refs(repo, root, errs)
    _check_kb_inject_kind(repo, root, errs)
    _check_knowledge_body(repo, errs)
    for skill_dir in _iter_skill_dirs(root):
        _check_knowledge_expand(repo, skill_dir, errs)


def check(
    repo_root: Path | None = None,
    scope: str = "all",
    targets: list[str] | None = None,
) -> list[str]:
    repo = Path(repo_root) if repo_root is not None else REPO_ROOT
    errs: list[str] = []
    if scope == "knowledge":
        _check_knowledge_only(repo, errs)
    else:
        if scope in {"all", "brief"}:
            _check_1_spec(repo, errs)
        if scope in {"all", "contract"}:
            _check_2_arch(repo, errs)
        if scope in {"all", "blueprint"}:
            _check_3_design(repo, errs)
        if scope in {"all", "land-source"}:
            _check_4_code(repo, errs)
        if scope in {"all", "replay-table"}:
            _check_5_test_rule(repo, errs)
        if scope in {"all", "accept-build"}:
            _check_5_test(repo, errs)
        if scope != "knowledge":
            _check_old_probes(repo, errs)
            _check_knowledge_body(repo, errs)
    if targets:
        errs = _filter_errs(errs, _resolve_targets(repo, targets))
    return errs


def _sign_baseline(repo: Path, targets: list[str] | None) -> tuple[int, str]:
    ledger = _load_baseline(repo)
    seed = _collect_seed_metrics(repo)
    if not targets:
        if ledger:
            return 2, "sign-baseline without --target only allowed when ledger is empty"
        _dump_baseline(repo, seed)
        return 0, "init baseline %d files" % len(seed)
    want = _resolve_targets(repo, targets)
    picked: dict = {}
    for rel, metrics in seed.items():
        names = {rel, Path(rel).name, Path(rel).stem}
        if names & want:
            picked[rel] = metrics
    if not picked:
        return 2, "sign-baseline: no how/fact matched --target"
    for rel, cur in picked.items():
        old = ledger.get(rel)
        if old is None:
            ledger[rel] = cur
            continue
        probe = check(repo, "knowledge", [rel])
        if any(line.startswith("P0 ") for line in probe):
            return 2, "sign-baseline blocked by P0 on %s" % rel
        if _worse(cur, old):
            return 2, "KB_BASELINE_TAMPER %s worse than ledger" % rel
        ledger[rel] = cur
    _dump_baseline(repo, ledger)
    return 0, "signed %d files" % len(picked)


def _summary_line(
    n_p0: int,
    n_p1: int,
    n_other: int,
    scope: str,
    n_target: int | None,
) -> str:
    if n_target is None:
        loc = "scope=%s" % scope
    else:
        loc = "target=%d" % n_target
    return "skill-layout: P0=%d P1=%d other=%d %s\n" % (n_p0, n_p1, n_other, loc)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=str(REPO_ROOT))
    parser.add_argument("--scope", choices=_SCOPES, default="all")
    parser.add_argument(
        "--target",
        action="append",
        default=[],
        help="only keep findings that touch these files (repeatable)",
    )
    parser.add_argument(
        "--sign-baseline",
        action="store_true",
        help="write hardcard ledger; no --target seeds all when ledger empty",
    )
    parser.add_argument(
        "--block-on-p1",
        action="store_true",
        help="P1 also exits 2 (default: only P0 blocks)",
    )
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    repo = Path(args.repo_root).resolve()
    if args.sign_baseline:
        code, msg = _sign_baseline(repo, args.target or None)
        sys.stdout.write(msg + "\n")
        return code
    errs = check(repo, args.scope, args.target or None)
    p0 = [e for e in errs if e.startswith("P0 ")]
    p1 = [e for e in errs if e.startswith("P1 ")]
    other = [e for e in errs if not e.startswith("P0 ") and not e.startswith("P1 ")]
    for line in p0 + p1 + other:
        stream = sys.stderr if line.startswith("P0 ") else sys.stdout
        stream.write(line + "\n")
    sys.stdout.write(
        _summary_line(
            len(p0),
            len(p1),
            len(other),
            args.scope,
            len(args.target) if args.target else None,
        )
    )
    if p0:
        return 2
    if args.block_on_p1 and p1:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

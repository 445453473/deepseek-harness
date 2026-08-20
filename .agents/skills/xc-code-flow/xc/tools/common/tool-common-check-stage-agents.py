# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-check-stage-agents
# @layer: tool
# @stage: -
# @profile: -
# @purpose: Fail if 4-design-detail is wired to xc_architect / xc_architect.md
# @owners: tools/common
# @xc.role: generic-engine

"""机械拦住「3 的角色 Prompt 套到 4」：详设 bundle / command / skill 正文不得绑 xc_architect。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[3]
DESIGNER = SKILL_ROOT / "agents" / "xc_designer.md"
ARCHITECT = SKILL_ROOT / "agents" / "xc_architect.md"
COMMAND_04 = SKILL_ROOT / "commands" / "4-design-detail.md"
SKILL_DETAIL = SKILL_ROOT / "skills" / "design-detail-skill" / "SKILL.md"
TEMPLATE_ROOT = SKILL_ROOT / "xc" / "knowledge" / "template"

AGENT_ROLE_RE = re.compile(r"agent_role:\s*(\S+)")
_PROFILE_LEAKS = ("TestHu", "CheckHu", "擦挂")


def _err(msg: str) -> str:
    return "stage-agents: " + msg


def _check_agent_no_profile_leak(path: Path, label: str, errs: list[str]) -> None:
    """Skill agents stay generic; mahjong key points live in knowledge closing_card."""
    if not path.is_file():
        return
    body = path.read_text(encoding="utf-8", errors="replace")
    if "收尾硬卡" not in body:
        errs.append(_err("%s must include 收尾硬卡" % label))
    for tok in _PROFILE_LEAKS:
        if tok in body:
            errs.append(
                _err(
                    "%s must not contain profile-specific %s; "
                    "put it in knowledge closing_card" % (label, tok)
                )
            )


def check(skill_root: Path | None = None) -> list[str]:
    root = skill_root or SKILL_ROOT
    errs: list[str] = []
    designer = root / "agents" / "xc_designer.md"
    command_04 = root / "commands" / "4-design-detail.md"
    skill_detail = root / "skills" / "design-detail-skill" / "SKILL.md"
    template_root = root / "xc" / "knowledge" / "template"

    if not designer.is_file():
        errs.append(_err("missing agents/xc_designer.md (4-design-detail role)"))
    else:
        body = designer.read_text(encoding="utf-8", errors="replace")
        if "HC-A1" in body and "禁止" not in body:
            errs.append(_err("agents/xc_designer.md must reject HC-A1, not adopt it"))
        if "agents/xc_architect.md" not in body:
            errs.append(
                _err("agents/xc_designer.md must explicitly forbid agents/xc_architect.md")
            )
        _check_agent_no_profile_leak(designer, "agents/xc_designer.md", errs)

    if not command_04.is_file():
        errs.append(_err("missing commands/4-design-detail.md"))
    else:
        text = command_04.read_text(encoding="utf-8", errors="replace")
        if "agents/xc_designer.md" not in text:
            errs.append(
                _err("commands/4-design-detail.md must inject agents/xc_designer.md")
            )
        if "禁止" not in text or "architect.md" not in text:
            errs.append(
                _err(
                    "commands/4-design-detail.md must forbid injecting agents/xc_architect.md"
                )
            )

    if not skill_detail.is_file():
        errs.append(_err("missing skills/design-detail-skill/SKILL.md"))
    else:
        text = skill_detail.read_text(encoding="utf-8", errors="replace")
        if re.search(r"子 Agent（`xc_architect`）", text):
            errs.append(
                _err(
                    "skills/design-detail-skill/SKILL.md still names xc_architect as "
                    "the child role; use xc_designer"
                )
            )
        if "xc_designer" not in text:
            errs.append(_err("skills/design-detail-skill/SKILL.md must name xc_designer"))
        if "agents/xc_designer.md" not in text:
            errs.append(
                _err(
                    "skills/design-detail-skill/SKILL.md must point to agents/xc_designer.md"
                )
            )

    if template_root.is_dir():
        for path in sorted(template_root.glob("*/design-detail/**/bundle*.yaml")):
            text = path.read_text(encoding="utf-8", errors="replace")
            rel = path.relative_to(root).as_posix()
            for m in AGENT_ROLE_RE.finditer(text):
                role = m.group(1).strip().strip("'\"")
                if role == "architect":
                    errs.append(
                        _err(
                            "%s agent_role=architect is forbidden on design-detail; "
                            "use designer" % rel
                        )
                    )
                elif role != "designer":
                    errs.append(
                        _err(
                            "%s agent_role=%s; design-detail must use designer"
                            % (rel, role)
                        )
                    )

    architect = root / "agents" / "xc_architect.md"
    if architect.is_file():
        text = architect.read_text(encoding="utf-8", errors="replace")
        if "4-design-detail" not in text or "禁止" not in text:
            errs.append(
                _err(
                    "agents/xc_architect.md must state it is forbidden on 4-design-detail"
                )
            )
        _check_agent_no_profile_leak(architect, "agents/xc_architect.md", errs)

    tasker = root / "agents" / "xc_tasker.md"
    command_05 = root / "commands" / "5-task.md"
    skill_task = root / "skills" / "task-skill" / "SKILL.md"
    if not tasker.is_file():
        errs.append(_err("missing agents/xc_tasker.md (5-task role)"))
    else:
        body = tasker.read_text(encoding="utf-8", errors="replace")
        if "agents/xc_architect.md" not in body:
            errs.append(
                _err("agents/xc_tasker.md must explicitly forbid agents/xc_architect.md")
            )
        _check_agent_no_profile_leak(tasker, "agents/xc_tasker.md", errs)
    if command_05.is_file():
        text = command_05.read_text(encoding="utf-8", errors="replace")
        if "agents/xc_tasker.md" not in text:
            errs.append(_err("commands/5-task.md must inject agents/xc_tasker.md"))
        if "禁止" not in text or "architect.md" not in text:
            errs.append(
                _err("commands/5-task.md must forbid injecting agents/xc_architect.md")
            )
    if skill_task.is_file():
        text = skill_task.read_text(encoding="utf-8", errors="replace")
        if "xc_tasker" not in text:
            errs.append(_err("skills/task-skill/SKILL.md must name xc_tasker"))
        if "禁止全文粘贴" not in text:
            errs.append(
                _err("skills/task-skill/SKILL.md §5.2 must forbid pasting rules full text")
            )

    impl = root / "agents" / "xc_implementer.md"
    if impl.is_file():
        _check_agent_no_profile_leak(impl, "agents/xc_implementer.md", errs)

    return errs


def main() -> int:
    errs = check()
    if errs:
        sys.stderr.write("\n".join(errs) + "\n")
        return 2
    sys.stdout.write("stage-agents: ok (design-detail → designer, not architect)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

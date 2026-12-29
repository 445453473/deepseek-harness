# -*- coding: utf-8 -*-

# @xc.asset id: tool-gr-resolve-kb
# @layer: skill
# @purpose: Infer card kind; kb prefix from xc_spce_info, not hand-passed
# @owners: governance-svr

"""按路径认 fact/how/ref；知识库前缀只认 project_profile。禁止手传框架夹名。

用法：

  py -3 skills/playline/governance-svr/scripts/tool-gr-resolve-kb.py --infer-path <path>
  py -3 skills/playline/governance-svr/scripts/tool-gr-resolve-kb.py --print-root
  py -3 skills/playline/governance-svr/scripts/tool-gr-resolve-kb.py --expand-path <raw>
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))
from _kb_profile import load_profile  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[4]


def infer_card(path: str) -> str:
    name = Path(path.replace("\\", "/")).name
    if name == "SKILL.md":
        return "skill"
    if name.startswith("tool-") and name.endswith(".py"):
        return "script"
    if name.startswith("fact-"):
        return "fact"
    if name.startswith("how-"):
        return "how"
    if name.startswith("ref-"):
        return "ref"
    if name in {"spec-format.md", "spec-index.md", "README.md"}:
        return "nav"
    raise SystemExit("cannot infer card kind: %s" % path)


_FW_DIR_RE = re.compile(r"knowledge/frameworks/server/<profile>/")


def kb_prefix(repo: Path | None = None) -> str:
    root = Path(repo) if repo is not None else REPO_ROOT
    load_profile(root)
    return "knowledge/frameworks/server"


def expand_kb_path(raw: str, repo: Path | None = None) -> str:
    text = raw.replace("\\", "/")
    if "knowledge/frameworks/server/" not in text:
        return text
    profile, _kb = load_profile(Path(repo) if repo is not None else REPO_ROOT)
    text = _FW_DIR_RE.sub(kb_prefix(repo) + "/", text)
    leftover = "knowledge/frameworks/server/%s/" % profile
    return text.replace(leftover, kb_prefix(repo) + "/")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--infer-path")
    parser.add_argument("--print-root", action="store_true")
    parser.add_argument("--expand-path")
    parser.add_argument("--repo-root", default=str(REPO_ROOT))
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.infer_path:
        sys.stdout.write(infer_card(args.infer_path) + "\n")
        return 0
    if args.print_root:
        sys.stdout.write(kb_prefix(Path(args.repo_root)) + "\n")
        return 0
    if args.expand_path:
        sys.stdout.write(expand_kb_path(args.expand_path, Path(args.repo_root)) + "\n")
        return 0
    parser.error("need --infer-path, --print-root, or --expand-path")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-check-asset-layout
# @layer: tool
# @stage: -
# @profile: -
# @purpose: Check tool/tpl script layout, @xc.asset headers, and test colocation
# @owners: tools/common
# @xc.role: generic-engine

"""开发期自检：脚本命名 / 文件头 / 目录归属 / tool↔tpl 映射。

不接入 0～6 command 硬闸。用法：

  py -3 scripts/common/tool-common-check-asset-layout.py
  py -3 scripts/common/tool-common-check-asset-layout.py --repo-root .
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# scripts/common/this.py → repo root
REPO_ROOT = Path(__file__).resolve().parents[2]

_ASSET_ID_RE = re.compile(r"@xc\.asset\s+id:\s*(\S+)")
_TPL_SCRIPT_RE = re.compile(r"^tpl-([a-z]+)-script-(.+)\.py$")
_TEST_TOOL_RE = re.compile(r"^test_(tool_.+)\.py$")

_STAGE_DIRS = {
    "da": "contract",
    "dd": "blueprint",
    "tk": "task",
    "ci": "code-implement",
}
_TPL_NAME_ALIASES = {
    ("ci", "run-gates"): "check-gates",
}

_HEADER_LINES = 40


def _err(msg: str) -> str:
    return "asset-layout: " + msg


def _rel(repo: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _read_head(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.splitlines()[:_HEADER_LINES])


def _asset_id(path: Path) -> str | None:
    m = _ASSET_ID_RE.search(_read_head(path))
    return m.group(1) if m else None


def _iter_header_targets(repo: Path) -> list[Path]:
    out: list[Path] = []
    tools = repo / "scripts"
    if tools.is_dir():
        for path in sorted(tools.rglob("*.py")):
            name = path.name
            if name.startswith("test_"):
                continue
            if name.startswith("tool-") or name.startswith("gate-g"):
                out.append(path)
    from pack import knowledge_root

    tpl = knowledge_root() / "template"
    if tpl.is_dir():
        for path in sorted(tpl.rglob("*.py")):
            name = path.name
            if name.startswith("test_"):
                continue
            if _TPL_SCRIPT_RE.match(name) or name.startswith("gate-g"):
                out.append(path)
    return out


def _check_headers(repo: Path, errs: list[str]) -> None:
    for path in _iter_header_targets(repo):
        found = _asset_id(path)
        stem = path.stem
        rel = _rel(repo, path)
        if not found:
            errs.append(_err("%s missing @xc.asset id (asset header required)" % rel))
            continue
        if found != stem:
            errs.append(
                _err(
                    "%s @xc.asset id=%s must equal stem %s"
                    % (rel, found, stem)
                )
            )


def _check_common_placement(repo: Path, errs: list[str]) -> None:
    tools = repo / "scripts"
    if not tools.is_dir():
        return
    for path in sorted(tools.glob("tool-common-*.py")):
        errs.append(
            _err(
                "%s must live in tools/common/"
                % _rel(repo, path)
            )
        )


def _check_test_colocation(repo: Path, errs: list[str]) -> None:
    tools = repo / "scripts"
    if not tools.is_dir():
        return
    for path in sorted(tools.glob("test_*.py")):
        errs.append(
            _err(
                "%s must not sit at tools root; colocate with the script it tests"
                % _rel(repo, path)
            )
        )
    for path in sorted(tools.rglob("test_*.py")):
        m = _TEST_TOOL_RE.match(path.name)
        if not m:
            continue
        impl_name = m.group(1).replace("_", "-") + ".py"
        impl = path.with_name(impl_name)
        if impl.is_file():
            continue
        errs.append(
            _err(
                "%s missing colocated %s"
                % (_rel(repo, path), impl_name)
            )
        )


def _check_tool_tpl_mapping(repo: Path, errs: list[str]) -> None:
    from pack import knowledge_root

    tpl_root = knowledge_root() / "template"
    tools = repo / "scripts"
    if not tpl_root.is_dir():
        return
    seen: set[tuple[str, str]] = set()
    for path in sorted(tpl_root.rglob("tpl-*-script-*.py")):
        m = _TPL_SCRIPT_RE.match(path.name)
        if not m:
            continue
        prefix, script_name = m.group(1), m.group(2)
        if prefix not in _STAGE_DIRS:
            continue
        key = (prefix, script_name)
        if key in seen:
            continue
        seen.add(key)
        tool_body = _TPL_NAME_ALIASES.get(key, script_name)
        tool_name = "tool-%s-%s.py" % (prefix, tool_body)
        stage_dir = tools / _STAGE_DIRS[prefix]
        expected = stage_dir / tool_name
        if expected.is_file():
            continue
        errs.append(
            _err(
                "%s missing matching launcher %s"
                % (_rel(repo, path), tool_name)
            )
        )


def check(repo_root: Path | None = None) -> list[str]:
    repo = Path(repo_root) if repo_root is not None else REPO_ROOT
    errs: list[str] = []
    _check_headers(repo, errs)
    _check_common_placement(repo, errs)
    _check_test_colocation(repo, errs)
    _check_tool_tpl_mapping(repo, errs)
    return errs


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo-root", default=str(REPO_ROOT))
    args = p.parse_args(list(sys.argv[1:] if argv is None else argv))
    repo = Path(args.repo_root).resolve()
    errs = check(repo)
    if errs:
        sys.stderr.write("\n".join(errs) + "\n")
        return 2
    sys.stdout.write("asset-layout: ok\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

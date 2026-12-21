# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-check-send-channel
# @layer: tool
# @stage: code
# @profile: -
# @purpose: Fail when non-Relink SendXxx in *context.cpp calls SendScene
# @owners: template

"""Fail when business SendXxx uses SendScene instead of SendMessage.

Usage:
  py -3 tool-ci-check-send-channel.py --code-root <code_root> --series <series>
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_COMMON = next(
    (x / 'xc' / 'tools' / 'common' for x in Path(__file__).resolve().parents
     if (x / 'xc' / 'tools' / 'common').is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import file_path, layout_path  # noqa: E402

_FUNC_HEAD = re.compile(r"(?:void|bool)\s+\w+::(Send\w+)\s*\(")


def _norm_series(s: str) -> str:
    s = s.strip().lower()
    return s[5:] if s.startswith("game_") else s


def iter_send_funcs(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for match in _FUNC_HEAD.finditer(text):
        name = match.group(1)
        brace = text.find("{", match.end())
        if brace < 0:
            continue
        depth = 0
        end = -1
        for i in range(brace, len(text)):
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        if end < 0:
            continue
        out.append((name, text[brace : end + 1]))
    return out


def check_text(text: str) -> list[str]:
    hits: list[str] = []
    for name, body in iter_send_funcs(text):
        if name.startswith("SendSceneOnRelink"):
            continue
        if "SendScene(" in body:
            hits.append(name)
    return hits


def series_dir(code_root: Path, series: str) -> Path:
    return layout_path(code_root, "series_dir", series=series) or (code_root / "src")


def find_context_cpp(code_root: Path, series: str) -> list[Path]:
    root = series_dir(code_root, _norm_series(series))
    if not root.is_dir():
        return []
    return sorted(path for path in root.rglob("*context.cpp") if path.is_file())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--code-root", required=True)
    parser.add_argument("--series", required=True)
    args = parser.parse_args(argv)
    code_root = Path(args.code_root)
    files = find_context_cpp(code_root, args.series)
    if not files:
        print("FAIL no *context.cpp under %s" % code_root)
        return 1
    bad: list[str] = []
    for path in files:
        hits = check_text(path.read_text(encoding="utf-8"))
        for name in hits:
            bad.append("%s:%s" % (path.as_posix(), name))
    if bad:
        print("FAIL SendScene in non-Relink SendXxx:")
        for item in bad:
            print("  %s" % item)
        return 1
    print("ok send-channel %d file(s)" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())

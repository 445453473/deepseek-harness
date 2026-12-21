# -*- coding: utf-8 -*-
"""json API 硬检查：nlohmann::json 上禁止 jsoncpp 风格与 get<T>() 直取。

扫描 `src/game_<series>/**/*.cpp|h`，命中即 exit 1，报告写 `<module>/4-code/runtime/json_api_check.md`。

用法：
  py -3 tool-ci-json-api-check.py --module-dir xtemp/<module> --code-root <code_root> --series <series>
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

BAD = re.compile(r"\.(asInt64|asUInt64|asInt|asUInt|asDouble|asBool|asString|asArray|asObject)\s*\(")
BAD2 = re.compile(r"\b(?:config|cfg|json_cfg|box_json)\s*\[[^\]]*\]\s*\.(?:get|value)\s*[<(]")


def series_dir(code_root: Path, series: str) -> Path:
    return layout_path(code_root, "series_dir", series=series) or (code_root / "src")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    args = ap.parse_args(argv)

    root = series_dir(Path(args.code_root), args.series)
    hits: list[str] = []
    files = list(root.rglob("*.cpp")) + list(root.rglob("*.h")) if root.is_dir() else []
    for path in files:
        if path.name.endswith(".pb.h") or path.name.endswith(".pb.cc"):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for no, line in enumerate(text.splitlines(), 1):
            if BAD.search(line) or BAD2.search(line):
                rel = path.relative_to(Path(args.code_root)).as_posix()
                hits.append("%s:%d: %s" % (rel, no, line.strip()[:160]))

    out = Path(args.module_dir) / "4-code" / "runtime" / "json_api_check.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    body = ["# JSON API 检查", "", "规则：配置 JSON 只用 `CommonUtils::SafeGetJsonInt64`；禁止 jsoncpp 的 `asInt/asBool/...`，禁止 `config[...].get<T>()` / `value()`。", ""]
    if hits:
        body.append("命中 %d 处：" % len(hits))
        body.extend("- `%s`" % h for h in hits)
    else:
        body.append("命中 0 处。")
    out.write_text("\n".join(body) + "\n", encoding="utf-8", newline="\n")
    print("json_api %s hits=%d report=%s" % ("FAIL" if hits else "OK", len(hits), out.as_posix()))
    return 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main())

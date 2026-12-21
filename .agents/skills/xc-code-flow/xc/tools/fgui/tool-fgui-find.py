#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-fgui-find
# @layer: tool
# @stage: dd,code
# @profile: -
# @purpose: FGUI 组件/控件名检索：替代把整个 fgui_game assets 目录当输入
# @owners: tools

"""FGUI 组件/控件名检索。

FGUI 工程 assets 目录通常十几 MB（绝大部分是图片），把整目录当 skill 输入毫无意义。
本工具只扫 XML（几十 KB～几百 KB），按名字返回组件/控件所在文件。

用法：
  py -3 xc/tools/fgui/tool-fgui-find.py --module-dir xtemp/<module> \
      --pattern KW_Text_LaoShu [--pattern C_Bank] [--limit 40] [--json] [--out <file>]

退出码：0 正常（含 0 命中）；2 配置/路径错误。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "xc/tools/client"))
import client_scope_lib as L  # noqa: E402

_NAME_ATTR = re.compile(r'\bname="([^"]+)"')
_COMPONENT_TAG = re.compile(r"<component\b[^>]*?name=\"([^\"]+)\"", re.S)


def assets_root(module_dir: Path) -> Path | None:
    ident = L.identity(module_dir)
    root = Path(ident.get("client_code_root") or "")
    if not root.is_absolute():
        root = Path(ident.get("client_code_root") or root)
    res = str(ident.get("client_res_id") or "")
    if not res:
        return None
    candidate = root / "fgui_game" / ("fgui_game_%s" % res) / "assets"
    return candidate if candidate.is_dir() else None


def scan(root: Path, patterns: list[str], limit: int) -> dict:
    needles = [p.lower() for p in patterns if p]
    matches = []
    seen = set()
    files = sorted(root.rglob("*.xml"))
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = str(path.relative_to(root))
        package = rel.split("/")[0] if "/" in rel else ""
        # 组件：package.xml 里的 <component name="X.xml">
        for m in _COMPONENT_TAG.finditer(text):
            name = m.group(1)
            if any(n in name.lower() for n in needles):
                key = (rel, "component", name)
                if key not in seen:
                    seen.add(key)
                    matches.append({"file": rel, "package": package,
                                    "kind": "component", "name": name})
        # 控件：所有 name 属性；跳过已经作为 component 命中的
        for m in _NAME_ATTR.finditer(text):
            name = m.group(1)
            if not any(n in name.lower() for n in needles):
                continue
            key = (rel, "node", name)
            if key in seen:
                continue
            seen.add(key)
            matches.append({"file": rel, "package": package, "kind": "node", "name": name})
    matches.sort(key=lambda r: (r["kind"] != "component", r["file"], r["name"]))
    return {"assets_root": str(root), "scanned_xml": len(files),
            "patterns": patterns, "count": len(matches),
            "truncated": len(matches) > limit, "matches": matches[:limit]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="FGUI 组件/控件名检索")
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--pattern", required=True, action="append",
                        help="关键字；可重复传多个")
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--out", default="")
    args = parser.parse_args(argv)

    module_dir = Path(args.module_dir)
    if not module_dir.is_absolute():
        module_dir = L.module_dir(str(module_dir))
    root = assets_root(module_dir)
    if root is None:
        print("[ERROR] 找不到 FGUI assets（检查 project_info.client_code_root / game_info.client_res_id）")
        return 2
    result = scan(root, [str(p) for p in args.pattern], max(1, int(args.limit)))
    if args.out:
        out = Path(args.out)
        if not out.is_absolute():
            out = module_dir / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("fgui-find: %d 命中（扫 %d 个 xml）%s"
              % (result["count"], result["scanned_xml"], "（已截断）" if result["truncated"] else ""))
        for row in result["matches"]:
            print("  %-9s %-46s %s" % (row["kind"], row["file"], row["name"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

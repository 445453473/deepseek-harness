#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""blueprint 落点层 + 跨篇一致性校验（通用，不绑定玩法）。

规则：
  1. dd 的「落点/文件」只能是玩法层（<game>_server/**）或显式标 ①/② 只读。
     series_state=existing（或缺省）时，系列公共层（common_game/**）与框架层（*_frame/**）视为越界。
     series_state=new 时系列公共层可写，不报只读；框架层仍只读。
  2. 同一文件/符号在不同 dd 里不得同时出现「调整/新增」与「禁止改」。
  3. Step 文件名由 tool-step-naming.py 检查。

用法：
  py -3 tool-dd-check-landing.py --module-dir run/<module>
退出码 0 通过；1 有缺口。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_COMMON = next((p / "scripts" / "common" for p in Path(__file__).resolve().parents
                if (p / "scripts" / "common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import resolve_workspace_path  # noqa: E402

ROOT = Path(__file__).resolve()
for _p in ROOT.parents:
    if ((_p / "SKILL.md").is_file() and (_p / "scripts").is_dir()):
        ROOT = _p
        break

SERIES_PATH = re.compile(r"(?:^|[\s`(（])((?:src/)?(?:game_[a-z0-9]+/)?common_game/[\w./-]+\.(?:h|cpp))")
SERIES_STATE = re.compile(r"(?m)^series_state:\s*(\w+)\s*$")
FRAME_PATH = re.compile(r"(?:^|[\s`(（])((?:src/)?[a-z0-9_]+_frame/[\w./-]+\.(?:h|cpp))")
GAME_PATH = re.compile(r"(?:^|[\s`(（])((?:src/)?game_[a-z0-9]+/([a-z0-9]+)_server/[\w./-]+\.(?:h|cpp))")
CHANGE_WORDS = ("调整", "新增")
FORBID_WORDS = ("禁止改", "禁改", "禁止修改")


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def series_state(module: Path) -> str:
    """与 code_ownership.yaml 同一份。new 时系列公共层可写，不报只读。"""
    for rel in ("blueprint/runtime/code_ownership.yaml", "contract/runtime/code_ownership.yaml"):
        path = module / rel
        if not path.is_file():
            continue
        matched = SERIES_STATE.search(read(path))
        if matched:
            return matched.group(1)
    return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--gate", action="store_true",
                    help="严格模式：有缺口即非 0；默认只告警不阻断流程")
    args = ap.parse_args()

    module = resolve_workspace_path(str(args.module_dir)).resolve() if not Path(args.module_dir).is_absolute() else Path(args.module_dir)
    design = module / "blueprint" / "server"
    errors: list[str] = []
    if not design.is_dir():
        print("FAIL 缺 %s" % design)
        return 1

    changed: dict[str, str] = {}
    forbidden: dict[str, str] = {}
    series_writable = series_state(module) == "new"

    for p in sorted(design.glob("dd_*.md")):
        text = read(p)
        name = p.name
        header: list[str] = []
        for line in text.splitlines():
            if not line.strip().startswith("|"):
                header = []
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not header:
                header = cells
                continue
            if all(set(c) <= set("-: ") for c in cells):
                continue
            # 只取「落点/文件」列判层，避免描述列提到系列路径误报
            idxs = [i for i, h in enumerate(header) if ("落点" in h or "文件" in h)]
            scope = " ".join(cells[i] for i in idxs if i < len(cells)) if idxs else " ".join(cells)
            row = " ".join(cells)
            is_change = any(w in scope for w in CHANGE_WORDS) or any(w in row for w in ("新增", "调整"))
            is_forbid = any(w in scope for w in FORBID_WORDS)
            targets = " ".join(cells[i] for i, h in enumerate(header) if h in ("target_h", "target_cpp") and i < len(cells))
            row_for_scan = " ".join((scope, targets)) if idxs else row
            for m in SERIES_PATH.finditer(row_for_scan):
                path = m.group(1)
                if is_change and not is_forbid and not series_writable:
                    errors.append("%s: 落点在系列公共层（%s），系列层只读，只能标 ①/② 或改为玩法层派生" % (name, path))
                if is_forbid and is_change:
                    errors.append("%s: 同一行既「调整/新增」又「禁止改」（%s）" % (name, path))
            for m in FRAME_PATH.finditer(row_for_scan):
                path = m.group(1)
                if is_change and not is_forbid:
                    errors.append("%s: 落点在框架层（%s），框架层只读" % (name, path))
            for m in GAME_PATH.finditer(row_for_scan):
                path = m.group(1)
                if is_change:
                    changed.setdefault(path, name)
                if is_forbid:
                    forbidden.setdefault(path, name)
        # 非表格正文：形如「落 src/.../common_game/xxx.h」「实现文件：common_game/...」也算落点
        for line in text.splitlines():
            if line.strip().startswith("|"):
                continue
            if not re.search(r"(落点|实现文件|文件[：:])", line):
                continue
            if "落 `" not in line and "落`" not in line and "落点" not in line and "实现文件" not in line and "文件：" not in line:
                continue
            if any(w in line for w in FORBID_WORDS):
                continue
            if any(w in line for w in ("复用", "沿用", "继承", "父类")):
                continue
            for m in SERIES_PATH.finditer(line):
                if not series_writable:
                    errors.append("%s: 正文落点在系列公共层（%s），系列层只读" % (name, m.group(1)))
            for m in FRAME_PATH.finditer(line):
                errors.append("%s: 正文落点在框架层（%s），框架层只读" % (name, m.group(1)))

    for path, n1 in sorted(changed.items()):
        if path in forbidden:
            errors.append("跨篇冲突：%s 在 %s 作为落点，在 %s 又被禁止改" % (path, n1, forbidden[path]))

    report = module / "blueprint" / "runtime" / "landing_check.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# 落点层与跨篇一致性校验", "", "结果：%s" % ("通过" if not errors else "失败"), ""]
    lines += ["- %s" % e for e in errors] if errors else ["- 无"]
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if args.json:
        import json
        print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False))
    else:
        for e in errors[:20]:
            print("[ERR] " + e)
        print("[%s] errors=%d report=%s" % ("OK" if not errors else "FAIL", len(errors), report))
    if errors and not args.gate:
        print("[WARN] 落点层存在 %d 处待确认（未阻断流程；需要阻断时用 --gate）" % len(errors))
        return 0
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())

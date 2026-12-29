#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""blueprint 归属闸门：dd 的 `落点` + `策略` + `target_h/target_cpp` 必须落在 writable。

规则（与 land-source 的 ownership 语义一致）：
  - `series_state=existing`：落点 ②（系列公共层）的「调整 / 新增」= 越权；
  - 落点 ①（框架层）的「调整 / 新增」= 越权（框架永远只读）；
  - 落点 ③（玩法层）允许；「复用 / 删」不算改动。
  - 调整 / 新增必须填 `target_h/target_cpp`；目标必须 ownership=writable，
    且与落点一致：① → 框架层、② → common_game、③ → <game>_server。
  - 缺 code_ownership.yaml（land-source 优先，回落 contract）时判失败：无法证明归属。

报告：blueprint/runtime/ownership_check.md
用法：
  py -3 tool-dd-check-ownership.py --module-dir run/<module> [--gate]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import yaml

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

CHANGE = ("调整", "新增")
FRAME_WORDS = ("①", "框架")
SERIES_WORDS = ("②", "系列")
GAME_WORDS = ("③", "玩法")
FRAME_RE = re.compile(r"(?:^|/)[a-z0-9_]+_frame/", re.I)
COMMON_RE = re.compile(r"(?:^|/)common_game/")
GAME_RE = re.compile(r"(?:^|/)game_[a-z0-9]+/[a-z0-9_]+_server/")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def load_ownership(module: Path) -> dict:
    for rel in ("blueprint/runtime/code_ownership.yaml", "contract/runtime/code_ownership.yaml"):
        path = module / rel
        if path.is_file():
            try:
                return yaml.safe_load(read(path)) or {}
            except yaml.YAMLError:
                return {}
    return {}


def tables(text: str):
    header: list[str] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            header = None
            continue
        cells = [c.strip().strip("`") for c in line.strip("|").split("|")]
        if not header:
            header = cells
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        row = {header[i]: cells[i] for i in range(min(len(header), len(cells)))}
        yield row


def has_any(text: str, words: tuple[str, ...]) -> bool:
    return any(w in text for w in words)


def owner_of(rel: str, own: dict) -> str:
    for kind in ("writable", "readonly"):
        for prefix in own.get(kind) or []:
            p = str(prefix).strip().rstrip("/")
            if p and (rel == p or rel.startswith(p + "/")):
                return kind
    return "unknown"


def rel_src(path: str, src_dir: str) -> str:
    p = str(path or "").strip().strip("`").replace("\\", "/")
    if not p or p in ("—", "-"):
        return ""
    if os.path.isabs(p) and src_dir:
        try:
            p = os.path.relpath(p, src_dir)
        except ValueError:
            pass
    p = p.lstrip("./")
    m = re.search(r"(?:^|/)src/(.+)$", p)
    if m:
        p = m.group(1)
    return p


def landing_kind(landing: str) -> str:
    if has_any(landing, FRAME_WORDS):
        return "frame"
    if has_any(landing, SERIES_WORDS):
        return "series"
    if has_any(landing, GAME_WORDS):
        return "game"
    return ""


def landing_ok(rel: str, kind: str) -> bool:
    if kind == "frame":
        return bool(FRAME_RE.search("/" + rel))
    if kind == "series":
        return bool(COMMON_RE.search("/" + rel))
    if kind == "game":
        return bool(GAME_RE.search("/" + rel))
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--gate", action="store_true", help="有缺口即非 0；默认只报告")
    args = ap.parse_args()

    module = Path(args.module_dir)
    if not module.is_absolute():
        module = resolve_workspace_path(str(module)).resolve()
    design = module / "blueprint" / "server"
    errors: list[str] = []
    if not design.is_dir():
        print("FAIL 缺 %s" % design)
        return 1

    own = load_ownership(module)
    series_state = str(own.get("series_state") or "").strip()
    src_dir = str(own.get("src_dir") or "").strip()

    for p in sorted(design.glob("dd_*.md")):
        for row in tables(read(p)):
            if "落点" not in row or "策略" not in row:
                continue
            landing = str(row.get("落点") or "").strip()
            strategy = str(row.get("策略") or "").strip()
            if not landing or landing in ("—", "-"):
                continue
            if not has_any(strategy, CHANGE):
                continue
            sym = str(row.get("符号") or row.get("StepKey") or row.get("一句话") or "").strip()[:40]
            where = "%s: %s 策略=%s 落点=%s" % (p.name, sym, strategy, landing)
            kind = landing_kind(landing)
            if not kind:
                errors.append(where + "；无法识别落点，必须写 ①/②/③")
                continue

            if kind == "frame":
                errors.append(where + "；框架层只读，只能复用")
                continue
            if kind == "series":
                if series_state == "existing":
                    errors.append(where + "；existing 系列公共层只读，调整/新增必须落 ③ 玩法层")
                    continue
                if not series_state:
                    errors.append(where + "；缺 code_ownership.yaml/series_state，无法证明系列公共层可写")
                    continue

            # Step / Init 的类创建行必须显式声明目标文件；其它 dd 的目标可选，有则校验
            has_class = bool(row.get("StepKey") or row.get("符号")) and any(
                str(row.get(k) or "").strip() not in ("", "—")
                for k in ("系列类", "玩法类", "符号")
            )
            need_target = has_class and (p.name.startswith("dd_step_") or p.name == "dd_init.md")
            targets = [
                str(row.get(k) or "").strip()
                for k in ("target_h", "target_cpp")
                if str(row.get(k) or "").strip() not in ("", "—", "-")
            ]
            if need_target and not targets:
                errors.append(where + "；调整/新增必须填 target_h/target_cpp，否则 blueprint 无法校验落盘层")
                continue
            if not targets:
                continue
            if not own:
                errors.append(where + "；缺 code_ownership.yaml，无法校验目标归属")
                continue

            for target in targets:
                rel = rel_src(target, src_dir)
                if not rel:
                    errors.append(where + "；目标路径无法解析：%s" % target)
                    continue
                owner = owner_of(rel, own)
                if owner != "writable":
                    errors.append(where + "；target=%s 归属=%s，非 writable" % (target, owner))
                if not landing_ok(rel, kind):
                    errors.append(where + "；target=%s 与落点不一致（%s）" % (target, kind))

    report = module / "blueprint" / "runtime" / "ownership_check.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# blueprint 归属校验",
        "",
        "结果：%s" % ("通过" if not errors else "失败"),
        "",
        "- series_state：%s" % (series_state or "缺"),
    ]
    lines += ["- %s" % e for e in errors] if errors else ["- 无"]
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False))
    else:
        for e in errors[:30]:
            print("[ERR] " + e)
        print("[%s] errors=%d report=%s" % ("OK" if not errors else "FAIL", len(errors), report))
    return 0 if (not errors or not args.gate) else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 命名的唯一校验入口（generic，不绑定玩法）。

规则：
  1. StepKey 必须以 Step 结尾。
  2. 覆盖框架已有 Step：系列类 = CommonGame + StepKey 去掉末尾 Step。
     例：SelfTakeStep -> CommonGameSelfTake，ZhuangSelfTakeStep -> CommonGameZhuangSelfTake。
  3. 自建阶段（框架无同名 Step）：系列类 = CommonGame + StepKey，保留 Step。
     例：PiaoStep -> CommonGamePiaoStep，TKongTallyStep -> CommonGameTKongTallyStep。
  4. 玩法/变体类保留 Step，且不得用 CommonGame 前缀；只放玩法层。
  5. 文件名不得是 *_step.h/.cpp；系列/玩法分别用 com_<kind> / game_com_<kind>。

用法：
  py -3 skills/write-blueprint/6-blueprint-check-skill/scripts/tool-step-naming.py --module <module> --stage design
  py -3 skills/write-blueprint/6-blueprint-check-skill/scripts/tool-step-naming.py --module <module> --stage code
  py -3 skills/write-blueprint/6-blueprint-check-skill/scripts/tool-step-naming.py --module-dir <dir> --code-root <src> --json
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
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402

import argparse
import sys
import json
import re
import sys
from pathlib import Path
import yaml

_COMMON = next(
    (x / 'scripts' / 'common' for x in Path(__file__).resolve().parents
     if (x / 'scripts' / 'common').is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from profile_yaml import layout_path  # noqa: E402

ID_RE = re.compile(r"(?m)^\s*(?:game_id|id)\s*:\s*['\"]?([A-Za-z0-9_][\w-]*)")
SERIES_RE = re.compile(r"(?m)^\s*logic_series\s*:\s*['\"]?([A-Za-z0-9_][\w-]*)")
CLASS_RE = re.compile(r"^\s*class\s+(\w+)\s*:\s*public\s+(\w+)", re.M)
STEP_CLASS_RE = re.compile(r"^\s*class\s+(\w+Step)\b", re.M)
ANY_CLASS_RE = re.compile(r"^\s*class\s+(\w+)", re.M)
CREATE_RE = re.compile(r"CreateStep\s*<\s*([A-Za-z_]\w*)\s*>")

FALLBACK_FRAMEWORK = {
    "StartStep", "ZhuangStep", "ChipStep", "TakeFirstStep",
    "NextTakeStep", "SelfTakeStep", "ZhuangSelfTakeStep",
    "PlayStep", "WaitStep", "ActionStep", "ChowStep", "PungStep",
    "MKongStep", "CKongStep", "TKongStep", "HuStep", "HuChooseStep",
    "ResultStep", "JokerStep", "SpecfHandStep",
}


def find_root() -> Path:
    here = Path(__file__).resolve()
    for p in [here, *here.parents]:
        if ((p / "SKILL.md").is_file() and (p / "scripts").is_dir()):
            return p
    for p in [Path.cwd(), *Path.cwd().parents]:
        if ((p / "SKILL.md").is_file() and (p / "scripts").is_dir()):
            return p
    raise SystemExit("[ERR] cannot find skill package root containing xc/")


def module_id(root: Path) -> str:
    change = workspace_root() / "run" / "change.yaml"
    if change.is_file():
        m = ID_RE.search(change.read_text(encoding="utf-8", errors="replace"))
        if m:
            return m.group(1)
    return ""


def read_series(root: Path) -> str:
    change = workspace_root() / "run" / "change.yaml"
    if change.is_file():
        m = SERIES_RE.search(change.read_text(encoding="utf-8", errors="replace"))
        if m:
            return m.group(1)
    return ""


def read_game(root: Path) -> str:
    change = workspace_root() / "run" / "change.yaml"
    if change.is_file():
        import re as _re
        m = _re.search(r"(?m)^\s*logic_game\s*:\s*['\"]?([A-Za-z0-9_][\w-]*)",
                       change.read_text(encoding="utf-8", errors="replace"))
        if m:
            return m.group(1)
    return ""


def _series_dir(src: Path, series: str) -> Path:
    return layout_path(src.parent, "series_dir", series=series) or (src / ("game_%s" % series))


def find_code_root(root: Path, explicit: str) -> Path | None:
    if explicit:
        p = Path(explicit)
        return resolve_workspace_path(explicit) if not p.is_absolute() else p.resolve()
    change = workspace_root() / "run" / "change.yaml"
    if change.is_file():
        text = change.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(?m)^\s*server_code_root:\s*[\"']?([^\"'\n]+)", text)
        if m:
            cand = resolve_workspace_path(m.group(1).strip())
            if cand.is_dir():
                return cand.resolve()
    base = workspace_root() / "xcodeDev"
    if not base.is_dir():
        return None
    for p in sorted(base.rglob("*_frame")):
        if not p.is_dir() or ".git" in p.parts:
            continue
        cand = p.parent.parent if (p.parent.parent / "src").is_dir() else p.parent
        if cand.name.endswith("_server") or (cand / "src").is_dir():
            return cand
    return None


def framework_steps(code_root: Path | None) -> set[str]:
    out: set[str] = set()
    if code_root is not None:
        src = code_root / "src" if (code_root / "src").is_dir() else code_root
        for p in src.rglob("*.h"):
            if not any(part.endswith("_frame") for part in p.parts):
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            out.update(STEP_CLASS_RE.findall(text))
    return out or set(FALLBACK_FRAMEWORK)


def existing_classes(code_root: Path | None) -> set[str]:
    """code_root 里已存在的类名：存量类只复用、不按新类命名校验。"""
    out: set[str] = set()
    if code_root is None:
        return out
    src = code_root / "src" if (code_root / "src").is_dir() else code_root
    for p in src.rglob("*.h"):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        out.update(ANY_CLASS_RE.findall(text))
    return out


def parse_table(path: Path) -> tuple[list[str], list[list[str]]]:
    if not path.is_file():
        return [], []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    header: list[str] = []
    rows: list[list[str]] = []
    for line in lines:
        s = line.strip()
        if not s.startswith("|"):
            if header and rows:
                break
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not header:
            if "StepKey" in cells:
                header = cells
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
    return header, rows


def cell(row: list[str], header: list[str], name: str) -> str:
    try:
        return row[header.index(name)].strip().strip("`")
    except (ValueError, IndexError):
        return ""


def _stem(step_key: str) -> str:
    return step_key[:-4] if step_key.endswith("Step") else step_key


def expected_class(step_key: str, fw: set[str]) -> str:
    """系列类 CommonGame + StepKey 去掉 Step，与族文档覆盖类不带 Step 一致。"""
    del fw
    return "CommonGame" + _stem(step_key)


def expected_play_class(step_key: str) -> str:
    """玩法类 Game + 同一词干，同样去掉 Step。"""
    return "Game" + _stem(step_key)


def target_path(value: str) -> str:
    return value.strip().strip("`").replace("\\", "/")


def check_targets(module_dir: Path, code_root: Path | None, errors: list[str], require_plan: bool = False) -> None:
    server = module_dir / "blueprint" / "server"
    units = server / "units.yaml"
    paths = [] if require_plan else sorted(server.glob("dd_step_*.md")) + [server / "dd_init.md"]
    claims: list[tuple[str, str, str, str]] = []
    for path in paths:
        if not path.is_file():
            continue
        header = []
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            if not line.strip().startswith("|"):
                header = []
                continue
            cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
            if not header:
                header = cells
                continue
            if all(set(c) <= set("-: ") for c in cells):
                continue
            row = dict(zip(header, cells))
            if "target_h" not in row and "target_cpp" not in row:
                continue
            if not any(x in row.get("策略", "") for x in ("调整", "新增")):
                continue
            kind = "玩法类" if "③" in row.get("落点", "") else "系列类" if "②" in row.get("落点", "") else ""
            cls = row.get(kind, "") if kind else ""
            if not kind:
                continue
            h, cpp = (target_path(row.get(k, "")) for k in ("target_h", "target_cpp"))
            if not cls or cls in ("—", "-", "无"):
                errors.append("%s:%d: 调整/新增缺目标层类名" % (path.name, number))
                continue
            claims.append((cls, h, cpp, "%s:%d" % (path.name, number)))
    try:
        doc = yaml.safe_load(units.read_text(encoding="utf-8-sig")) or {}
        plan = doc.get("step_landings") if isinstance(doc, dict) else None
    except (OSError, yaml.YAMLError) as exc:
        if require_plan:
            errors.append("无法读取统一落点 %s: %s" % (units, exc))
            return
        plan = {}
    if not isinstance(plan, dict):
        plan = {}
    for cls, h, cpp, where in claims:
        if cls not in plan:
            plan[cls] = {"target_h": h, "target_cpp": cpp, "evidence": where}
    for cls, row in plan.items():
        if not isinstance(row, dict):
            errors.append("step_landings %s 格式错误" % cls)
            continue
        h, cpp = (target_path(str(row.get(k) or "")) for k in ("target_h", "target_cpp"))
        evidence = str(row.get("evidence") or "").strip()
        if evidence in ("", "—", "-", "TBD") or not h or not cpp or not h.endswith(".h") or not cpp.endswith(".cpp") or h[:-2] != cpp[:-4]:
            errors.append("step_landings %s 缺依据或目标文件不成对" % cls)
            continue
        header = code_root / h if code_root else None
        legacy = bool(header and header.is_file() and re.search(r"\b(?:class|struct)\s+" + re.escape(cls) + r"\b[^;{]*[{: ]", header.read_text(encoding="utf-8", errors="replace")))
        for target in (h, cpp):
            rel = Path(target)
            if rel.is_absolute() or ".." in rel.parts or not target.startswith("src/"):
                errors.append("step_landings %s 目标路径无效: %s" % (cls, target))
                continue
            if not legacy and re.search(r"(?:^|/)[^/]+_server/", target) and not rel.name.startswith("game_com_"):
                errors.append("step_landings %s: 玩法 Step 文件应为 game_com_<kind>.*: %s" % (cls, target))
            if not legacy and "/common_game/" in target and not rel.name.startswith("common_game_com_"):
                errors.append("step_landings %s: 系列 Step 文件应为 common_game_com_<kind>.*: %s" % (cls, target))
            if not legacy and rel.stem.endswith("_step"):
                errors.append("step_landings %s: 文件名不得以 _step 结尾: %s" % (cls, target))
    seen: dict[str, tuple[str, str, str]] = {}
    for cls, h, cpp, where in claims:
        if not h or not cpp or h in ("—", "-") or cpp in ("—", "-"):
            errors.append("%s: %s 缺 target_h/target_cpp" % (where, cls))
            continue
        if cls in seen and (h, cpp) != seen[cls][:2]:
            errors.append("%s: %s 目标文件与 %s 不一致" % (where, cls, seen[cls][2]))
        else:
            seen[cls] = (h, cpp, where)
        row = plan.get(cls)
        if not isinstance(row, dict):
            errors.append("%s: %s 缺统一落点" % (where, cls))
        elif (h, cpp) != tuple(target_path(str(row.get(k) or "")) for k in ("target_h", "target_cpp")):
            errors.append("%s: %s 目标文件与统一落点不一致" % (where, cls))


def check_design(module_dir: Path, fw: set[str], errors: list[str], warns: list[str],
                 existing: set[str] | None = None) -> None:
    existing = existing or set()
    header, rows = parse_table(module_dir / "blueprint" / "server" / "dd_init.md")
    if not header:
        warns.append("dd_init.md not found / no StepKey table")
        return
    for row in rows:
        step_key = cell(row, header, "StepKey")
        if not step_key:
            continue
        landing = cell(row, header, "落点")
        strategy = cell(row, header, "策略")
        series = cell(row, header, "系列类")
        play = cell(row, header, "玩法类")
        if not step_key.endswith("Step"):
            errors.append("StepKey must end with Step: %s" % step_key)
            continue
        expected = expected_class(step_key, fw)
        is_reuse_base = series == step_key and "①" in landing and step_key in fw
        is_existing = bool(series) and series not in ("-", "—", "无") and series in existing
        if series and series not in ("-", "—", "无") and not is_reuse_base:
            if series != expected:
                if is_existing:
                    warns.append("%s: 存量类 %s 复用，不按新增类命名校验" % (step_key, series))
                elif series.startswith("CommGame"):
                    warns.append(
                        "%s: legacy series prefix %s (target CommonGame); see knowledge/server/_common/naming.md"
                        % (step_key, series)
                    )
                else:
                    errors.append(
                        "%s: series class should be %s, got %s (landing=%s)"
                        % (step_key, expected, series, landing)
                    )
        if play and play not in ("-", "—", "无") and ("玩法" in landing or "③" in landing):
            want_play = expected_play_class(step_key)
            if play.startswith("CommonGame"):
                errors.append("%s: play class must not start CommonGame: %s" % (step_key, play))
            elif play != want_play and play not in existing:
                errors.append("%s: play class should be %s, got %s" % (step_key, want_play, play))


def check_code(module_dir: Path, code_root: Path | None, series: str, fw: set[str],
               errors: list[str], warns: list[str]) -> None:
    if code_root is None:
        warns.append("code_root not found; skip code naming")
        return
    src = code_root / "src" if (code_root / "src").is_dir() else code_root
    sdir = _series_dir(src, series) if series else None
    if sdir is None or not sdir.is_dir():
        cands = []
        if series:
            cands += [src / ("game_%s" % series), src / series]
        cands += [d for d in src.glob("game_*") if d.is_dir()]
        sdir = next((d for d in cands if d.is_dir()), None)
    if sdir is None or not sdir.is_dir():
        warns.append("series dir not found; skip code naming")
        return

    init_files = [sdir / "common_game" / "common_game_init.cpp"]
    init_files += sorted(sdir.glob("*/game_init.cpp"))
    created: set[str] = set()
    for init in init_files:
        if init.is_file():
            text = init.read_text(encoding="utf-8", errors="replace")
            created.update(CREATE_RE.findall(text))
    if init_files and created:
        header, rows = parse_table(module_dir / "blueprint" / "server" / "dd_init.md")
        for row in rows:
            step_key = cell(row, header, "StepKey")
            if not step_key or not step_key.endswith("Step"):
                continue
            landing2 = cell(row, header, "落点")
            game_cls = cell(row, header, "玩法类")
            series_cls = cell(row, header, "系列类")
            if game_cls and game_cls not in ("-", "—", "无") and game_cls in created:
                continue
            if series_cls and series_cls not in ("-", "—", "无") and series_cls in created:
                continue
            expected = expected_class(step_key, fw)
            if "①" in landing2 and step_key in fw:
                continue
            if expected not in created:
                errors.append("CreateStep<%s> missing for %s" % (expected, step_key))

    game = read_game(find_root())
    game_dir = sdir / ("%s_server" % game) if game else None
    if game_dir is not None and game_dir.is_dir():
        for f in sorted(list(game_dir.rglob("*.h")) + list(game_dir.rglob("*.cpp"))):
            if f.name.endswith("_step.h") or f.name.endswith("_step.cpp"):
                errors.append("%s: 文件名不得以 _step 结尾" % f.name)
                continue
            try:
                body = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if STEP_CLASS_RE.search(body) and not f.name.startswith("game_com_"):
                errors.append("%s: 玩法 Step 文件应为 game_com_<kind>.*" % f.name)

    for p in sdir.rglob("common_game/**/*.h"):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in CLASS_RE.finditer(text):
            cls, base = m.group(1), m.group(2)
            if not cls.startswith("CommonGame") or base not in fw:
                continue
            expected = "CommonGame" + base[:-4]
            if cls != expected:
                errors.append("%s: class %s should be %s (base %s)" % (p.name, cls, expected, base))

    for p in sdir.rglob("common_game_com_*_step.*"):
        errors.append("file name must not end with _step: %s" % p.name)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--code-root", default="")
    ap.add_argument("--series", default="")
    ap.add_argument("--stage", choices=["unit", "design", "code", "all"], default="all")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    root = find_root()
    if args.module_dir:
        module_dir = Path(args.module_dir)
        if not module_dir.is_absolute():
            module_dir = resolve_workspace_path(str(args.module_dir))
    else:
        mid = args.module.strip() or module_id(root)
        if not mid:
            print("[ERR] need --module / --module-dir", file=sys.stderr)
            return 2
        module_dir = workspace_root() / "run" / mid

    series = args.series or read_series(root)
    code_root = find_code_root(root, args.code_root)
    fw = framework_steps(code_root)
    errors: list[str] = []
    warns: list[str] = []
    if args.stage in ("unit", "design", "all"):
        check_targets(module_dir, code_root, errors, require_plan=args.stage == "unit")
    if args.stage in ("design", "all"):
        check_design(module_dir, fw, errors, warns, existing_classes(code_root))
    if args.stage in ("code", "all"):
        check_code(module_dir, code_root, series, fw, errors, warns)

    result = {"ok": not errors, "errors": errors, "warnings": warns}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for e in errors:
            print("[ERR] " + e)
        for w in warns:
            print("[WARN] " + w)
        print("[%s] errors=%d warnings=%d" % ("OK" if not errors else "FAIL", len(errors), len(warns)))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())

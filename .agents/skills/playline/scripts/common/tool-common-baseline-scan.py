#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""@purpose 基线能力扫描：从框架/样本/系列代码生成确定性 baseline_manifest.yaml。

确定性：能力按 id 排序，路径用相对路径，不含时间戳。
用法：
  py -3 tool-common-baseline-scan.py --module <module> [--out <path>] [--check]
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
import json
import re
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("[ERR] need PyYAML", file=sys.stderr)
    raise SystemExit(2)

COMMON = Path(__file__).resolve().parent
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))
import profile_yaml  # noqa: E402

SCHEMA_VERSION = 1
TOOL_VERSION = "1.0.0"

CLASS_RE = re.compile(r"(?m)^\s*class\s+(\w+)\s*:\s*public\s+(\w+)")
STEP_RE = re.compile(r"CreateStep\s*<\s*([A-Za-z_]\w*)\s*>")
CTX_METHOD_RE = re.compile(
    r"\b(?:bool|void|int8_t|int16_t|int32_t|int64_t|uint8_t|uint16_t|uint32_t|uint64_t)\s+"
    r"((?:Send|Fill)\w+)\s*\("
)
MSG_RE = re.compile(r"(?m)^\s*message\s+([A-Za-z_]\w*)\s*\{")
FIELD_RE = re.compile(
    r"^\s*(?:repeated\s+|optional\s+|required\s+)?[\w.]+(?:<[^>]*>)?\s+([A-Za-z_]\w*)\s*=\s*\d+"
)
PROP_RE = re.compile(r"AutoProperty(?:BySeat)?\s*\(\s*[^,]+,\s*(\w+)")
FAN_RE = re.compile(r"\b(IsFanType\w*)\s*\(")
ENUM_RE = re.compile(r"enum\s+(\w+)\s*(?::[^{]+)?\{(.*?)\}", re.S)
DATA_RE = re.compile(r"virtual\s+[\w:<>]+\s+((?:Get|Is)\w+)\s*\(")


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def load_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}


def module_change(module: str) -> dict:
    root = profile_yaml.repo_root()
    candidates = [workspace_root() / "run" / module / "change.yaml",
                  workspace_root() / "run" / "change.yaml"]
    for path in candidates:
        if path.is_file():
            try:
                return yaml.safe_load(read_text(path)) or {}
            except Exception:  # noqa: BLE001
                return {}
    return {}


def resolve_profile(args) -> tuple[dict, dict]:
    root = profile_yaml.repo_root()
    change = module_change(args.module) if args.module else {}
    profile = args.profile or str(change.get("project_profile") or "") or profile_yaml.project_profile(root)
    path = profile_yaml.profile_yaml_path(profile) if hasattr(profile_yaml, "profile_yaml_path") else __import__("pack").profile_yaml_path(profile)
    return profile_yaml.normalize_profile(load_yaml(path)), {"profile": profile, "change": change}


def resolve_game(args, change: dict) -> tuple[str, str]:
    if args.framework_only:
        return "", ""
    info = (change.get("game_info") or {}) if change else {}
    series = args.series or str(info.get("logic_series") or "")
    game = args.game or str(info.get("logic_game") or "")
    return series, game


def repo_rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def is_under(path: Path, base: Path | None) -> bool:
    if base is None:
        return False
    try:
        path.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def files_under(base: Path | None, suffixes: tuple[str, ...]) -> list[Path]:
    if base is None or not base.is_dir():
        return []
    return [p for p in sorted(base.rglob("*")) if p.is_file() and p.suffix.lower() in suffixes]


def role_for(path: Path, dirs: dict) -> str | None:
    if is_under(path, dirs.get("framework")):
        return "framework"
    ref = dirs.get("reference")
    if is_under(path, ref):
        rel = path.as_posix()
        return "scaffold" if "/common_game/" in rel else "reference"
    if is_under(path, dirs.get("game")):
        return "game"
    if is_under(path, dirs.get("series")):
        return "series"
    return None


def add(caps: list[dict], cap_id: str, kind: str, role: str | None, path: Path, root: Path,
        symbol: str, meta: dict | None = None) -> None:
    if role is None:
        return
    caps.append({
        "id": cap_id,
        "kind": kind,
        "role": role,
        "file": repo_rel(path, root),
        "symbol": symbol,
        "meta": meta or {},
    })


def scan_classes(base: Path | None, dirs: dict, root: Path, caps: list[dict], scanned: set[Path]) -> None:
    for p in files_under(base, (".h",)):
        scanned.add(p)
        text = read_text(p)
        matches = list(CLASS_RE.finditer(text))
        for i, m in enumerate(matches):
            body = text[m.end(): matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            methods = []
            for line in body.splitlines():
                if "virtual" not in line and "override" not in line:
                    continue
                mm = re.search(r"([A-Za-z_]\w*)\s*\(", line)
                if mm and not line.strip().startswith("virtual ~"):
                    if mm.group(1) not in methods:
                        methods.append(mm.group(1))
            role = role_for(p, dirs)
            cls = m.group(1)
            add(caps, "class:%s" % cls, "class", role, p, root, cls,
                {"base": m.group(2), "methods": methods})
            if cls.endswith("Step"):
                add(caps, "step:%s" % cls, "step", role, p, root, cls)
            for method in methods:
                add(caps, "hook:%s#%s" % (cls, method), "hook", role, p, root, method,
                    {"class": cls})


def scan_steps(base: Path | None, dirs: dict, root: Path, caps: list[dict], scanned: set[Path]) -> None:
    for p in files_under(base, (".cpp", ".cc")):
        text = read_text(p)
        found = STEP_RE.findall(text)
        if not found:
            continue
        scanned.add(p)
        role = role_for(p, dirs)
        for cls in sorted(set(found)):
            add(caps, "step:%s" % cls, "step", role, p, root, cls)


def scan_context(base: Path | None, dirs: dict, root: Path, caps: list[dict], scanned: set[Path]) -> None:
    for p in files_under(base, (".h", ".hpp")):
        text = read_text(p)
        found = CTX_METHOD_RE.findall(text)
        if not found:
            continue
        scanned.add(p)
        role = role_for(p, dirs)
        for name in sorted(set(found)):
            add(caps, "context:%s" % name, "context", role, p, root, name)


def scan_proto(base: Path | None, dirs: dict, root: Path, caps: list[dict], scanned: set[Path]) -> None:
    for p in files_under(base, (".proto",)):
        scanned.add(p)
        text = read_text(p)
        role = role_for(p, dirs)
        for m in MSG_RE.finditer(text):
            name = m.group(1)
            add(caps, "proto:%s" % name, "protocol", role, p, root, name)
            depth = 0
            end = len(text)
            for i in range(m.end() - 1, len(text)):
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                    if depth == 0:
                        end = i
                        break
            for line in text[m.end():end].splitlines():
                fm = FIELD_RE.match(line)
                if fm:
                    add(caps, "field:%s.%s" % (name, fm.group(1)), "field", role, p, root,
                        fm.group(1), {"message": name})


_CN_RE = re.compile(r"[\u4e00-\u9fff]{2,10}")
_CN_STOP = {"用于", "参数", "返回", "说明", "默认", "当前", "是否", "如果", "然后", "进行", "以及", "一个", "可以", "支持", "处理"}
_HINT_SYM_RES = (
    re.compile(r"AutoProperty(?:BySeat)?\s*\(\s*[^,]+,\s*([A-Za-z_]\w*)"),
    re.compile(r"^\s*message\s+([A-Za-z_]\w*)"),
    re.compile(r"\bclass\s+([A-Za-z_]\w*)\s*[:{]"),
    re.compile(r"\benum\s+([A-Za-z_]\w*)"),
    re.compile(r"\b([A-Za-z_]\w*::[A-Za-z_]\w*)\s*\("),
)
_HINT_LINE_CAP = 4000


def scan_capability_hints(base: Path | None, dirs: dict, root: Path,
                          caps: list[dict], scanned: set[Path]) -> None:
    """从源码注释动态抽取「符号 ↔ 中文释义」提示（不读知识库、不写死别名）。

    只产出 kind=capability_hint 的候选，供 brief/contract 判「基线是否已有同类能力」；
    不是协议/符号权威，不参与 field:/proto: 的合并口径。
    """
    if base is None or not base.is_dir():
        return
    emitted = sum(1 for c in caps if c.get("kind") == "capability_hint")
    if emitted >= _HINT_LINE_CAP:
        return
    for path in files_under(base, (".h", ".hpp", ".cpp", ".cc", ".proto")):
        scanned.add(path)
        role = role_for(path, dirs)
        if role is None:
            continue
        for lineno, line in enumerate(read_text(path).splitlines(), 1):
            if emitted >= _HINT_LINE_CAP:
                return
            cpos = line.find("//")
            comment = line[cpos + 2:] if cpos >= 0 else ""
            if not comment:
                continue
            aliases = [a for a in _CN_RE.findall(comment) if a not in _CN_STOP]
            if not aliases:
                continue
            symbols: list[str] = []
            for rx in _HINT_SYM_RES:
                symbols.extend(rx.findall(line[:cpos] if cpos >= 0 else line))
            if not symbols:
                continue
            for symbol in dict.fromkeys(symbols):
                for alias in dict.fromkeys(aliases[:4]):
                    caps.append({
                        "id": "capability_hint:%s:%s" % (symbol, alias),
                        "kind": "capability_hint",
                        "role": role,
                        "file": repo_rel(path, root),
                        "symbol": symbol,
                        "meta": {"aliases": [alias], "line": lineno},
                    })
                    emitted += 1


def scan_props(base: Path | None, dirs: dict, root: Path, caps: list[dict], scanned: set[Path]) -> None:
    for p in files_under(base, (".h",)):
        text = read_text(p)
        found = PROP_RE.findall(text)
        if not found:
            continue
        scanned.add(p)
        role = role_for(p, dirs)
        for name in sorted(set(found)):
            add(caps, "prop:%s" % name, "config", role, p, root, name)


def scan_enums(base: Path | None, dirs: dict, root: Path, caps: list[dict], scanned: set[Path]) -> None:
    for p in files_under(base, (".h",)):
        text = read_text(p)
        found = list(ENUM_RE.finditer(text))
        if not found:
            continue
        scanned.add(p)
        role = role_for(p, dirs)
        for block in found:
            enum_name = block.group(1)
            value = -1
            for raw in block.group(2).splitlines():
                line = raw.split("//", 1)[0].strip().rstrip(",")
                m = re.match(r"(\w+)\s*(?:=\s*([^,]+))?", line)
                if not m or not m.group(1).startswith("k"):
                    continue
                literal = (m.group(2) or "").strip()
                if literal:
                    try:
                        value = int(literal, 0)
                    except ValueError:
                        value += 1
                else:
                    value += 1
                add(caps, "enum:%s.%s" % (enum_name, m.group(1)), "enum", role, p, root,
                    m.group(1), {"enum": enum_name, "value": value, "raw": literal})


def scan_data_ports(base: Path | None, dirs: dict, root: Path, caps: list[dict], scanned: set[Path]) -> None:
    for p in files_under(base, (".h", ".hpp")):
        text = read_text(p)
        found = DATA_RE.findall(text)
        if not found:
            continue
        scanned.add(p)
        role = role_for(p, dirs)
        for name in sorted(set(found)):
            add(caps, "data:%s" % name, "data", role, p, root, name)


def scan_fans(base: Path | None, dirs: dict, root: Path, caps: list[dict], scanned: set[Path]) -> None:
    for p in files_under(base, (".h", ".cpp", ".cc")):
        text = read_text(p)
        found = FAN_RE.findall(text)
        if not found:
            continue
        scanned.add(p)
        role = role_for(p, dirs)
        for name in sorted(set(found)):
            add(caps, "fan:%s" % name, "fan", role, p, root, name)


def git_state(root: Path) -> dict:
    out = {"commit": None, "tree_clean": None}
    try:
        commit = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                                capture_output=True, text=True, timeout=10)
        if commit.returncode == 0:
            out["commit"] = commit.stdout.strip()
        status = subprocess.run(["git", "-C", str(root), "status", "--porcelain"],
                                capture_output=True, text=True, timeout=10)
        if status.returncode == 0:
            out["tree_clean"] = status.stdout.strip() == ""
    except (OSError, subprocess.SubprocessError):
        pass
    return out


def resolve_dirs(profile: dict, code_root: Path, series: str, game: str,
                 game_dir_override: Path | None = None) -> dict:
    layout = profile.get("layout") or {}
    dirs: dict[str, Path | None] = {}
    frame = str(layout.get("frame_dir") or "").format(series=series, game=game)
    dirs["framework"] = (code_root / frame) if frame else None
    ref = str(profile.get("reference_root") or "").replace("{code_root}", str(code_root))
    dirs["reference"] = Path(ref) if ref else None
    if dirs["reference"] is not None and not dirs["reference"].is_absolute():
        dirs["reference"] = resolve_workspace_path(str(dirs["reference"]))
    series_dir = str(layout.get("series_dir") or "").format(series=series, game=game)
    dirs["series"] = (code_root / series_dir) if (series_dir and series) else None
    if game_dir_override is not None:
        dirs["game"] = game_dir_override
    else:
        game_dir = str(layout.get("game_dir") or "").format(series=series, game=game)
        dirs["game"] = (code_root / game_dir) if (game_dir and series and game) else None
    return dirs


def scan(profile: dict, code_root: Path, series: str, game: str, root: Path,
         game_dir_override: Path | None = None, *, shared_only: bool = False) -> dict:
    dirs = resolve_dirs(profile, code_root, series, game, game_dir_override)
    if shared_only:
        layout = profile.get("layout") or {}
        frame = str(layout.get("frame_dir") or "").strip()
        common = str(layout.get("common_dir") or "").strip()
        if not frame or (series and not common):
            raise ValueError("shared-only requires frame_dir and common_dir")
        dirs = {"framework": code_root / frame.format(series=series, game=game),
                "series": code_root / common.format(series=series, game=game) if series else None}
        for name, path in dirs.items():
            if path is not None and not path.is_dir():
                raise ValueError("shared-only %s directory missing: %s" % (name, path))
    caps: list[dict] = []
    scanned: set[Path] = set()
    for base in (dirs.get("framework"), dirs.get("reference"), dirs.get("series"), dirs.get("game")):
        scan_classes(base, dirs, root, caps, scanned)
        scan_steps(base, dirs, root, caps, scanned)
        scan_context(base, dirs, root, caps, scanned)
        scan_proto(base, dirs, root, caps, scanned)
        scan_props(base, dirs, root, caps, scanned)
        scan_enums(base, dirs, root, caps, scanned)
        scan_data_ports(base, dirs, root, caps, scanned)
        scan_fans(base, dirs, root, caps, scanned)
        scan_capability_hints(base, dirs, root, caps, scanned)
    rank = {"game": 5, "series": 4, "framework": 3, "reference": 2, "scaffold": 1}
    uniq: dict[str, dict] = {}
    for cap in caps:
        cap.setdefault("meta", {})["layers"] = [cap["role"]]
        # 同名消息/字段在不同文件是不同定义：按 (id, file) 保留，禁止跨文件合并
        key = cap["id"]
        if cap.get("kind") in ("protocol", "field"):
            key = "%s\0%s" % (cap["id"], cap.get("file") or "")
        old = uniq.get(key)
        if old is None:
            uniq[key] = cap
            continue
        layers = sorted(set(old["meta"].get("layers", [])) | set(cap["meta"].get("layers", [])) | {old["role"], cap["role"]})
        if rank.get(cap["role"], 0) > rank.get(old["role"], 0):
            cap["meta"]["layers"] = layers
            uniq[key] = cap
        else:
            old["meta"]["layers"] = layers
    caps = sorted(uniq.values(), key=lambda c: c["id"])
    return {
        "version": SCHEMA_VERSION,
        "generated_by": {"tool": "tool-common-baseline-scan", "version": TOOL_VERSION},
        "profile": profile.get("profile") or "",
        "code_root": repo_rel(code_root, root),
        "series": series,
        "game": game,
        "source": git_state(root),
        "scopes": {k: repo_rel(v, root) for k, v in dirs.items() if v is not None},
        "capabilities": caps,
        "coverage": {
            "scanned_files": len(scanned),
            "scanned_symbols": len(caps),
            "unscanned": ["macro", "template", "conditional", "runtime_call"],
            "confidence": "medium",
        },
    }


def dump_data(data: dict, path: Path) -> str:
    if path.suffix.lower() == ".json":
        return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=True, default_flow_style=False)


def load_data(path: Path) -> dict:
    text = read_text(path)
    if path.suffix.lower() == ".json":
        return json.loads(text)
    return yaml.safe_load(text) or {}


def diff_manifest(old: dict, new: dict) -> list[str]:
    old_map = {c["id"]: c for c in old.get("capabilities") or []}
    new_map = {c["id"]: c for c in new.get("capabilities") or []}
    rows = []
    for cid in sorted(set(old_map) - set(new_map)):
        rows.append("removed: %s" % cid)
    for cid in sorted(set(new_map) - set(old_map)):
        rows.append("added: %s" % cid)
    for cid in sorted(set(old_map) & set(new_map)):
        if old_map[cid].get("role") != new_map[cid].get("role"):
            rows.append("role: %s %s -> %s" % (cid, old_map[cid].get("role"), new_map[cid].get("role")))
        if old_map[cid].get("file") != new_map[cid].get("file"):
            rows.append("file: %s %s -> %s" % (cid, old_map[cid].get("file"), new_map[cid].get("file")))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default="")
    ap.add_argument("--profile", default="")
    ap.add_argument("--series", default="")
    ap.add_argument("--game", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--framework-only", action="store_true", help="只扫框架+样本，忽略 change.yaml 的 series/game")
    ap.add_argument("--shared-only", action="store_true", help="仅扫描 profile 的框架和系列公共目录")
    args = ap.parse_args()

    profile, ctx = resolve_profile(args)
    root = profile_yaml.repo_root()
    change = ctx["change"]
    series, game = resolve_game(args, change)
    code_root_raw = str(profile.get("code_root") or "")
    if not code_root_raw:
        print("[ERR] profile.code_root missing", file=sys.stderr)
        return 2
    code_root = Path(code_root_raw)
    if not code_root.is_absolute():
        code_root = resolve_workspace_path(code_root_raw)
    override_raw = str((change.get("project_info") or {}).get("template_server_code") or "").strip()
    game_dir_override = None
    if override_raw:
        game_dir_override = Path(override_raw)
        if not game_dir_override.is_absolute():
            game_dir_override = resolve_workspace_path(override_raw)

    try:
        data = scan(profile, code_root, series, game, root, game_dir_override, shared_only=args.shared_only)
    except ValueError as exc:
        print("[ERR] %s" % exc, file=sys.stderr)
        return 2
    if args.out:
        out = Path(args.out)
    else:
        module = args.module or str((change.get("game_info") or {}).get("game_id") or "")
        if not module:
            print("[ERR] need --module or --out", file=sys.stderr)
            return 2
        out = workspace_root() / "run" / "stable" / (series or "unknown") / module / "baseline_manifest.yaml"

    text = dump_data(data, out)
    if args.check:
        if not out.is_file():
            print("[FAIL] manifest missing: %s" % out, file=sys.stderr)
            return 1
        old = load_data(out)
        rows = diff_manifest(old, data)
        if rows:
            print("[FAIL] baseline drift (%d)" % len(rows), file=sys.stderr)
            for row in rows[:200]:
                print("  - %s" % row, file=sys.stderr)
            return 1
        print("[OK] baseline unchanged: %s" % out)
        return 0

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print("OK capabilities=%d files=%d -> %s" % (
        len(data["capabilities"]), data["coverage"]["scanned_files"], out))
    return 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-

# @xc.asset id: tool-ac-compare-artifacts
# @layer: skill
# @stage: -
# @profile: -
# @purpose: Compare spec / hld / dd / code for one run module
# @owners: review-svr

"""抽检一局产物：spec → hld → dd → 代码。

规则：同 skill `references/rules.md`
用法：

  py -3 skills/playline/review-svr/scripts/tool-ac-svr-compare-artifacts.py --module 42272
  py -3 skills/playline/review-svr/scripts/tool-ac-svr-compare-artifacts.py --module 42272 --scope arch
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
import re
import sys
from pathlib import Path

_COMMON = next((p / "scripts" / "common" for p in Path(__file__).resolve().parents
                if (p / "scripts" / "common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from text_scan import extract_idents  # noqa: E402

# scripts/ → skill → review → skills → .dsh → repo
REPO_ROOT = Path(__file__).resolve().parents[4]
CHANGE_YAML_REL = workspace_root() / "run" / "change.yaml"
_SCOPES = ("all", "arch", "design", "code")
_ID_FULL_RE = re.compile(r"(?:CFG|FAN|HU|FLOW|OP|SETTLE|BASE)-\d{3}")
_TABLE_ROW_RE = re.compile(r"^\|")
_SEP_RE = re.compile(r"^\|\s*:?-{3,}")
_STEP_RE = re.compile(r"(?m)^\d+\.\s+\S")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_XYID_ASSIGN_RE = re.compile(r"=\s*(\d+)\s*;")
_PREFERRED = ("CFG-003", "HU-014", "FAN-012")
_HLD_BY_PREFIX = {
    "CFG": "hld_config.md",
    "FAN": "hld_fan.md",
    "FLOW": "hld_flow.md",
}
_CODE_PREFIXES = ("CFG", "FAN", "HU", "OP", "FLOW", "SETTLE", "BASE")
_SKIP_SPEC = {"spec_index.md", "spec_source.md"}
_SKIP_SYMBOLS = {"", "—", "-", "无", "{符号}", "{落点}", "{查询函数名}"}
_PLACEHOLDER_RE = re.compile(r"\{(?:符号|落点|查询函数名|field_name|fan_name|N|kFTXxx)\}")
_VAGUE_RE = re.compile(r"按需求|号段\s*\d+\s*[-–—]\s*\d+")
_SEE_SPEC = (
    ("见 spec", re.compile(r"见\s*spec")),
    ("细则不展开", re.compile(r"细则不展开")),
    ("依赖 HU-* 不展开", re.compile(r"依赖\s*`?HU-\*?`?\s*不展开")),
    ("依赖 HU-* 不展开", re.compile(r"依赖\s*`HU-[^`]+`\s*不展开")),
    ("同上", re.compile(r"同上|同前|见上文?")),
)
_LAYER_HLD = (
    ("Judge/TestHu 标题", re.compile(r"(?m)^#{2,3}\s+.*\b(Judge|TestHu|CheckHu|TestFan)\b")),
    ("编号步骤写成钩子", re.compile(r"(?m)^\d+\.\s+.*(TestHu|CheckHu|TestFan|Judge[A-Z])")),
    (".cpp 路径", re.compile(r"\b[\w./\\]+\.cpp\b")),
)
_GETTER_RE = re.compile(r"\b(?:Get|Set|Is|Test|Check|Send|Fill|Add|Create)[A-Z][A-Za-z0-9_]*")
_WELD = {"CreateStep", "AddNext", "AddNexts", "SetFirstStep", "DelAllStep", "SetNexts", "SetResultStep"}
_SAMPLE_N = 3
_LAYER_RANK = {"框架": 0, "系列": 1, "玩法": 2}
_LAYER_NAME = {0: "框架", 1: "系列", 2: "玩法"}
# 宿主落点 L：被用类型必须有同层或更上层（数值更小），禁止只有下一层
_USES = (
    ("context", "data"),
    ("context", "config"),
    ("algorithm", "data"),
    ("fantype", "data"),
    ("logic", "data"),
    ("logic", "config"),
    ("step", "data"),
    ("step", "context"),
)


def _rel(repo: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _yaml_server_code_root(text: str) -> str:
    """从 change.yaml 取 project_info.server_code_root，兼容顶层同名键；无则返回空串"""
    in_project_info = False
    top_level = ""
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        key, sep, value = line.strip().partition(":")
        if not sep:
            continue
        key = key.strip()
        value = value.strip().strip("'\"")
        if indent == 0:
            in_project_info = key == "project_info"
            if key == "server_code_root":
                top_level = value
            continue
        if in_project_info and key == "server_code_root" and value:
            return value
    return top_level


def _spce_server_code_root(repo: Path) -> str:
    """change.yaml 没有 project_info 时，回落到 xc_spce_info.json 的 project_info。"""
    import json

    path = workspace_root() / "req" / "xc_spce_info.json"
    try:
        info = json.loads(_read(path)) or {}
    except ValueError:
        return ""
    project = info.get("project_info") or {}
    return str(project.get("server_code_root") or "").strip()


def _resolve_code_root(repo: Path, explicit: str | None = None) -> Path | None:
    """显式 --code-root 优先，其次 change.yaml / xc_spce_info.json；都没有返回 None（禁止写死路径）"""
    raw = (explicit or "").strip() or _yaml_server_code_root(_read(repo / CHANGE_YAML_REL))
    if not raw:
        raw = _spce_server_code_root(repo)
    if not raw:
        return None
    path = Path(raw)
    return path if path.is_absolute() else resolve_workspace_path(raw)


def _add(errs: list[str], severity: str, code: str, rel: str, msg: str) -> None:
    errs.append("%s %s %s: %s" % (severity, code, rel, msg))


def _module_dir(repo: Path, module: str) -> Path:
    return workspace_root() / "run" / module


def _first_existing(candidates: list[Path], fallback: Path) -> Path:
    for path in candidates:
        if path.is_dir():
            return path
    return fallback


def _spec_dir(module_dir: Path) -> Path:
    return _first_existing(
        [module_dir / "brief", module_dir / "lock-brief"],
        module_dir / "brief",
    )


def _arch_dir(module_dir: Path) -> Path:
    return _first_existing(
        [module_dir / "contract", module_dir / "3-contract", module_dir / "3-arch"],
        module_dir / "contract",
    )


def _dd_dir(module_dir: Path) -> Path:
    return _first_existing(
        [
            module_dir / "blueprint" / "server",
            module_dir / "blueprint" / "blueprint" / "server",
            module_dir / "write-blueprint" / "server",
            module_dir / "4-blueprint" / "server",
            module_dir / "4-blueprint" / "4-blueprint" / "server",
        ],
        module_dir / "blueprint" / "server",
    )


def parse_table(section: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    header: list[str] = []
    for raw in section.splitlines():
        line = raw.strip()
        if _SEP_RE.match(line):
            continue
        if not _TABLE_ROW_RE.match(line):
            header = []
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not header:
            header = cells
            continue
        if len(cells) < len(header):
            cells.extend([""] * (len(header) - len(cells)))
        rows.append({header[i]: cells[i] for i in range(min(len(header), len(cells)))})
    return rows


def _row_id(row: dict[str, str]) -> str | None:
    raw = row.get("原子项 ID", "") or row.get("编号", "") or row.get("需求编号", "") or row.get("XYID", "")
    match = _ID_FULL_RE.search(raw)
    return match.group(0) if match else None


def _row_name(row: dict[str, str]) -> str:
    for key in ("配置项", "番型", "类型", "操作", "节点", "一句话", "功能点"):
        value = row.get(key, "").strip().strip("`")
        if value:
            return value
    return ""


def _spec_files(spec: Path) -> list[Path]:
    if not spec.is_dir():
        return []
    files = []
    for path in sorted(spec.glob("spec_*.md")):
        if path.name in _SKIP_SPEC:
            continue
        files.append(path)
    return files


def collect_spec_items(spec: Path) -> list[dict[str, str]]:
    items: dict[str, dict[str, str]] = {}
    for path in _spec_files(spec):
        text = _read(path)
        for row in parse_table(text):
            rid = _row_id(row)
            if not rid:
                continue
            name = _row_name(row)
            group = (row.get("分组", "") or row.get("来源分组", "") or row.get("子分类", "")).strip()
            prev = items.get(rid)
            if prev is None or (name and not prev.get("name")):
                items[rid] = {
                    "id": rid,
                    "prefix": rid.split("-", 1)[0],
                    "name": name,
                    "group": group,
                    "file": path.name,
                }
    for path in _spec_files(spec):
        text = _read(path)
        for rid in _ID_FULL_RE.findall(text):
            if rid in items:
                continue
            items[rid] = {
                "id": rid,
                "prefix": rid.split("-", 1)[0],
                "name": "",
                "group": "",
                "file": path.name,
            }
    return list(items.values())


def pick_sample(items: list[dict[str, str]], ids: list[str] | None) -> list[str]:
    if ids:
        return list(dict.fromkeys(ids))
    by_prefix: dict[str, list[str]] = {}
    for item in items:
        by_prefix.setdefault(item["prefix"], []).append(item["id"])
    chosen: list[str] = []
    for pref in _PREFERRED:
        prefix = pref.split("-", 1)[0]
        pool = by_prefix.get(prefix, [])
        if pref in pool and pref not in chosen:
            chosen.append(pref)
        elif pool:
            if pool[0] not in chosen:
                chosen.append(pool[0])
        if len(chosen) >= _SAMPLE_N:
            break
    if len(chosen) < _SAMPLE_N:
        for item in items:
            if item["id"] not in chosen:
                chosen.append(item["id"])
            if len(chosen) >= _SAMPLE_N:
                break
    return chosen[:_SAMPLE_N]


def _hld_text(arch: Path, name: str) -> str:
    return _read(arch / name)


def _needles(rid: str, name: str) -> list[str]:
    out: list[str] = []
    if rid:
        out.append(rid)
    if name:
        out.append(name)
        for part in re.split(r"[（）()/，,、]+", name):
            part = part.strip().strip("`")
            if len(part) >= 2 and part not in out:
                out.append(part)
    return out


def _contains(text: str, rid: str, name: str) -> bool:
    return any(needle and needle in text for needle in _needles(rid, name))


def _check_arch(
    repo: Path,
    arch: Path,
    items: list[dict[str, str]],
    errs: list[str],
    required: bool,
) -> None:
    rel_arch = _rel(repo, arch)
    if not arch.is_dir():
        _add(
            errs,
            "P0" if required else "P1",
            "STAGE_MISSING" if required else "STAGE_ABSENT",
            rel_arch,
            "contract missing",
        )
        return
    prefixes = {item["prefix"] for item in items}
    for prefix, fname in _HLD_BY_PREFIX.items():
        if prefix not in prefixes:
            continue
        path = arch / fname
        if not path.is_file():
            _add(errs, "P0", "HLD_FILE_MISSING", _rel(repo, path), "spec has %s-* but this file is missing" % prefix)
    for item in items:
        fname = _HLD_BY_PREFIX.get(item["prefix"])
        if not fname:
            continue
        if item["prefix"] == "FLOW":
            continue
        if item["prefix"] == "FAN" and ("互斥" in (item.get("group") or "") or "互斥" in (item.get("name") or "")):
            continue
        path = arch / fname
        if not path.is_file():
            continue
        text = _read(path)
        if not _contains(text, item["id"], item["name"]):
            _add(
                errs,
                "P0",
                "ID_MISSING_HLD",
                _rel(repo, path),
                "%s %s not frozen" % (item["id"], (item["name"] or "")),
            )
    for fname in ("hld_config.md", "hld_fan.md", "hld_flow.md", "hld_proto.md"):
        path = arch / fname
        if not path.is_file():
            continue
        text = _read(path)
        rel = _rel(repo, path)
        if _PLACEHOLDER_RE.search(text) or _VAGUE_RE.search(text):
            _add(errs, "P0", "FREEZE_VAGUE", rel, "freeze is still a placeholder or 按需求/号段")
        for label, pattern in _LAYER_HLD:
            if pattern.search(text):
                _add(errs, "P0", "LAYER_HLD", rel, label)
                break
        if fname == "hld_fan.md":
            for row in parse_table(text):
                enum_val = row.get("枚举值", "").strip()
                if not enum_val:
                    continue
                if not re.search(r"\d+", enum_val) or enum_val in {"{N}", "N"}:
                    _add(errs, "P0", "FREEZE_VAGUE", rel, "fan enum not a concrete number: %s" % enum_val)
                    break
    _check_proto_xyid(repo, arch, errs)


def _hld_xyids(text: str) -> list[int]:
    nums: list[int] = []
    for row in parse_table(text):
        msg = " ".join(row.values())
        if "lml_protocol" in msg:
            continue
        raw = row.get("XYID", "") or next(iter(row.values()), "")
        match = re.search(r"\b(\d{3,5})\b", raw)
        if not match:
            continue
        nums.append(int(match.group(1)))
    return nums


def _check_proto_xyid(repo: Path, arch: Path, errs: list[str]) -> None:
    hld = arch / "hld_proto.md"
    proto_dir = arch / "protocol"
    if not hld.is_file() or not proto_dir.is_dir():
        return
    wanted = _hld_xyids(_read(hld))
    if not wanted:
        return
    found: set[int] = set()
    for path in sorted(proto_dir.glob("*.proto")):
        for match in _XYID_ASSIGN_RE.finditer(_read(path)):
            found.add(int(match.group(1)))
    missing = [n for n in wanted if n not in found]
    if missing:
        _add(
            errs,
            "P0",
            "XYID_MISSING_PROTO",
            _rel(repo, hld),
            "XYID not in local proto: %s" % ",".join(str(n) for n in missing[:12]),
        )


def _split_h2(text: str) -> dict[str, str]:
    parts = re.split(r"(?m)^##\s+", text)
    out: dict[str, str] = {}
    for part in parts[1:]:
        line, _, rest = part.partition("\n")
        title = line.strip()
        if title.startswith("1.") or title.startswith("1 "):
            out["list"] = rest
        elif title.startswith("2.") or title.startswith("2 "):
            out["blueprint"] = rest
    return out


def _is_adj(strategy: str) -> bool:
    return "②" in strategy or "③" in strategy


def _idents(cell: str) -> list[str]:
    return extract_idents(cell, _IDENT_RE, _SKIP_SYMBOLS)


def _slot_bodies(blueprint: str) -> dict[str, str]:
    parts = re.split(r"(?m)^###\s+", blueprint)
    out: dict[str, str] = {}
    for part in parts[1:]:
        title, _, rest = part.partition("\n")
        names: list[str] = []
        for seg in re.findall(r"`([^`]+)`", title):
            names.extend(piece.strip() for piece in seg.split("/"))
        for name in names:
            if not name or name in _SKIP_SYMBOLS:
                continue
            out.setdefault(name, rest)
    return out


def _dd_files(dd: Path) -> list[Path]:
    if not dd.is_dir():
        return []
    return sorted(dd.glob("dd_*.md"))


def _dd_kind(name: str) -> str:
    if name.startswith("dd_step_") and name.endswith(".md"):
        return "step"
    if name.startswith("dd_") and name.endswith(".md"):
        return name[3:-3]
    return name


def _row_ranks(cell: str) -> list[int]:
    ranks: list[int] = []
    for name, rank in _LAYER_RANK.items():
        if name in (cell or ""):
            ranks.append(rank)
    return ranks


def _kind_layers(dd: Path) -> dict[str, set[int]]:
    out: dict[str, set[int]] = {}
    for path in _dd_files(dd):
        kind = _dd_kind(path.name)
        sections = _split_h2(_read(path))
        ranks: set[int] = set()
        for row in parse_table(sections.get("list", "")):
            ranks.update(_row_ranks(row.get("落点", "")))
        if ranks:
            out.setdefault(kind, set()).update(ranks)
    return out


def _check_landing_downward(repo: Path, dd: Path, errs: list[str]) -> None:
    layers = _kind_layers(dd)
    for host, dep in _USES:
        host_layers = layers.get(host)
        dep_layers = layers.get(dep)
        if not host_layers or not dep_layers:
            continue
        for host_rank in sorted(host_layers):
            if any(dep_rank <= host_rank for dep_rank in dep_layers):
                continue
            _add(
                errs,
                "P0",
                "LANDING_DOWNWARD",
                _rel(repo, dd),
                "%s@%s uses %s only@%s (must be same or upper layer)"
                % (
                    host,
                    _LAYER_NAME[host_rank],
                    dep,
                    "/".join(_LAYER_NAME[r] for r in sorted(dep_layers)),
                ),
            )


def _dd_corpus(dd: Path) -> str:
    return "\n".join(_read(path) for path in _dd_files(dd))


def _dd_rows_for_id(dd: Path, rid: str) -> list[tuple[Path, dict[str, str]]]:
    found: list[tuple[Path, dict[str, str]]] = []
    for path in _dd_files(dd):
        sections = _split_h2(_read(path))
        for row in parse_table(sections.get("list", "")):
            if rid in " ".join(row.values()):
                found.append((path, row))
    return found


def _check_design(
    repo: Path,
    dd: Path,
    items: list[dict[str, str]],
    errs: list[str],
    required: bool,
) -> None:
    rel = _rel(repo, dd)
    if not dd.is_dir() or not _dd_files(dd):
        _add(
            errs,
            "P0" if required else "P1",
            "STAGE_MISSING" if required else "STAGE_ABSENT",
            rel,
            "blueprint/server missing dd_*.md",
        )
        return
    corpus = _dd_corpus(dd)
    for item in items:
        if item["prefix"] not in _CODE_PREFIXES:
            continue
        if item["id"] not in corpus and not (item["name"] and item["name"] in corpus):
            _add(errs, "P0", "ID_MISSING_DD", rel, "%s not in any dd_*" % item["id"])
    for path in _dd_files(dd):
        text = _read(path)
        rel_file = _rel(repo, path)
        for label, pattern in _SEE_SPEC:
            if pattern.search(text):
                _add(errs, "P0", "SEE_SPEC", rel_file, label)
                break
        if _PLACEHOLDER_RE.search(text) and "填写说明" not in text[:200]:
            _add(errs, "P1", "PLACEHOLDER", rel_file, "still has {符号}/{落点} placeholder")
        kind = path.name[3:-3] if path.name.startswith("dd_") else path.name
        if kind == "algorithm" and re.search(r"\bIsFanType\w*", text):
            _add(errs, "P0", "NAIL_LAYER", rel_file, "IsFanType* belongs in dd_fantype")
        if kind == "logic" and any(verb in text for verb in _WELD) and "CreateStep" in text:
            if re.search(r"(?m)^###\s+`?(CreateStep|AddNext)", text):
                _add(errs, "P0", "NAIL_LAYER", rel_file, "weld ring belongs in dd_init")
        sections = _split_h2(text)
        listing = sections.get("list", "")
        blueprint = sections.get("blueprint", "")
        rows = parse_table(listing)
        adj = [row for row in rows if _is_adj(row.get("策略", ""))]
        if kind == "config":
            continue
        if kind == "define":
            continue
        if not adj:
            continue
        slots = _slot_bodies(blueprint)
        symbol_key = "符号" if any("符号" in row for row in rows) else (
            "StepKey" if any("StepKey" in row for row in rows) else "字段"
        )
        missing: list[str] = []
        empty: list[str] = []
        for row in adj:
            idents = _idents(row.get(symbol_key, "") or row.get("字段", ""))
            if not idents:
                continue
            if any(ident in slots and _STEP_RE.search(slots[ident]) for ident in idents):
                continue
            if any(ident in slots for ident in idents):
                empty.append("/".join(idents))
            else:
                missing.append("/".join(idents))
        if missing:
            _add(errs, "P0", "SLOT_MISSING", rel_file, "②/③ missing ### slot: %s" % ",".join(missing[:8]))
        if empty:
            _add(errs, "P0", "SLOT_MISSING", rel_file, "slot has no numbered steps: %s" % ",".join(empty[:8]))
        compact = re.sub(r"\s+", "", re.sub(r"(?m)^#{2,3}.*$", "", blueprint))
        if adj and compact not in {"", "无"} and not _GETTER_RE.search(blueprint):
            if re.search(r"读配置|对齐已有\s*API", blueprint):
                _add(errs, "P1", "READ_WHERE_VAGUE", rel_file, "blueprint says 读配置 without GetXxx")
    _check_landing_downward(repo, dd, errs)


def _infer_series_game(
    repo: Path,
    arch: Path,
    series: str | None,
    game: str | None,
    code_root: Path,
) -> tuple[str, str]:
    if series and game:
        return series, game
    src = (code_root / "src").resolve()
    proto_stems: set[str] = set()
    proto_dir = arch / "protocol"
    if proto_dir.is_dir():
        for path in proto_dir.glob("*_protocol.proto"):
            proto_stems.add(path.name[: -len("_protocol.proto")])
    if src.is_dir():
        for game_dir in sorted(src.glob("game_*")):
            ser = game_dir.name[5:]
            if series and series != ser:
                continue
            for server in sorted(game_dir.glob("*_server")):
                gam = server.name[: -len("_server")]
                if proto_stems and ser not in proto_stems and gam not in proto_stems:
                    continue
                if game and game != gam:
                    continue
                return ser, gam
    if proto_stems:
        names = sorted(proto_stems)
        if len(names) >= 2:
            return names[0], names[1]
        if len(names) == 1:
            return names[0], names[0]
    return series or "", game or ""


def _code_dirs(code_root: Path, series: str, game: str) -> tuple[Path | None, Path | None]:
    src = code_root / "src"
    if not series:
        return None, None
    common = src / ("game_%s" % series) / "common_game"
    play = src / ("game_%s" % series) / ("%s_server" % game) if game else None
    return (common if common.is_dir() else None, play if play is not None and play.is_dir() else None)


def _search_symbol(root: Path | None, symbol: str) -> list[Path]:
    if root is None or not symbol or symbol in _SKIP_SYMBOLS:
        return []
    hits: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix not in {".h", ".cpp", ".cc", ".hpp"}:
            continue
        if symbol in _read(path):
            hits.append(path)
    return hits


def _check_code(
    repo: Path,
    dd: Path,
    arch: Path,
    sample: list[str],
    errs: list[str],
    required: bool,
    series: str,
    game: str,
    code_root: Path,
) -> None:
    common, play = _code_dirs(code_root, series, game)
    if common is None and play is None:
        _add(
            errs,
            "P0" if required else "P1",
            "CODE_PATH_UNKNOWN" if not required else "STAGE_MISSING",
            _rel(repo, code_root / "src"),
            "cannot resolve game_<series>/<game>_server",
        )
        return
    if not dd.is_dir() or not _dd_files(dd):
        if required:
            _add(errs, "P0", "STAGE_MISSING", _rel(repo, dd), "code compare needs dd_*")
        return
    for rid in sample:
        rows = _dd_rows_for_id(dd, rid)
        if not rows:
            continue
        for path, row in rows:
            if not _is_adj(row.get("策略", "")):
                continue
            landing = row.get("落点", "")
            if "框架" in landing and "系列" not in landing and "玩法" not in landing:
                _add(errs, "P1", "SKIP_FRAME", _rel(repo, path), "%s 落点=框架, not searched" % rid)
                continue
            symbol_cell = row.get("符号", "") or row.get("StepKey", "") or row.get("SetXxx", "")
            idents = _idents(symbol_cell)
            if not idents:
                continue
            play_class = row.get("玩法类", "").strip()
            for symbol in idents:
                in_common = _search_symbol(common, symbol)
                in_play = _search_symbol(play, symbol)
                if "系列" in landing and not in_common:
                    if in_play:
                        _add(
                            errs,
                            "P0",
                            "LANDING_WRONG",
                            _rel(repo, path),
                            "%s %s only in <game>_server" % (rid, symbol),
                        )
                    else:
                        _add(
                            errs,
                            "P0",
                            "SYMBOL_MISSING_CODE",
                            _rel(repo, common or path),
                            "%s %s not in common_game" % (rid, symbol),
                        )
                elif "玩法" in landing and not in_play and not in_common:
                    _add(
                        errs,
                        "P0",
                        "SYMBOL_MISSING_CODE",
                        _rel(repo, play or path),
                        "%s %s not in whitelist dirs" % (rid, symbol),
                    )
                elif "系列" not in landing and "玩法" not in landing:
                    if not in_common and not in_play:
                        _add(
                            errs,
                            "P0",
                            "SYMBOL_MISSING_CODE",
                            _rel(repo, common or play or path),
                            "%s %s not in whitelist dirs" % (rid, symbol),
                        )
                if play_class in {"—", "-", "无"} and play is not None:
                    stem_hits = [
                        p
                        for p in in_play
                        if symbol.lower() in p.stem.lower() or rid.lower().replace("-", "") in p.stem.lower()
                    ]
                    if stem_hits:
                        _add(
                            errs,
                            "P0",
                            "PLAY_FILE_UNEXPECTED",
                            _rel(repo, stem_hits[0]),
                            "%s 玩法类=— but %s exists" % (rid, stem_hits[0].name),
                        )


def check(
    repo_root: Path | None = None,
    module: str = "",
    scope: str = "all",
    ids: list[str] | None = None,
    series: str | None = None,
    game: str | None = None,
    code_root: Path | None = None,
) -> tuple[list[str], list[str]]:
    repo = Path(repo_root) if repo_root is not None else REPO_ROOT
    resolved_root = code_root if code_root is not None else _resolve_code_root(repo)
    module_dir = _module_dir(repo, module)
    spec = _spec_dir(module_dir)
    arch = _arch_dir(module_dir)
    dd = _dd_dir(module_dir)
    errs: list[str] = []
    if not _spec_files(spec):
        _add(errs, "P0", "SPEC_MISSING", _rel(repo, spec), "no spec_*.md")
        return errs, []
    items = collect_spec_items(spec)
    sample = pick_sample(items, ids)
    need_arch = scope in {"all", "arch"}
    need_design = scope in {"all", "design"}
    need_code = scope in {"all", "code"}
    if need_arch:
        _check_arch(repo, arch, items, errs, required=(scope == "arch"))
    if need_design:
        _check_design(repo, dd, items, errs, required=(scope == "design"))
    if need_code:
        if resolved_root is None:
            _add(
                errs,
                "P0",
                "CODE_ROOT_UNKNOWN",
                _rel(repo, repo / CHANGE_YAML_REL),
                "server_code_root 未配置：传 --code-root 或在 change.yaml 的 project_info 下配置",
            )
        else:
            ser, gam = _infer_series_game(repo, arch, series, game, resolved_root)
            _check_code(
                repo,
                dd,
                arch,
                sample,
                errs,
                required=(scope == "code"),
                series=ser,
                game=gam,
                code_root=resolved_root,
            )
    return errs, sample


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=str(REPO_ROOT))
    parser.add_argument("--module", default="")
    parser.add_argument("--module-dir", default="")
    parser.add_argument("--scope", choices=_SCOPES, default="all")
    parser.add_argument("--ids", default="", help="comma-separated ids")
    parser.add_argument("--series", default="")
    parser.add_argument("--game", default="")
    parser.add_argument("--code-root", default="", help="服务端代码根；缺省读 change.yaml 的 project_info.server_code_root")
    parser.add_argument("--block-on-p1", action="store_true")
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8")
            except Exception:
                pass
    repo = Path(args.repo_root).resolve()
    module = args.module.strip()
    if args.module_dir:
        module_dir = Path(args.module_dir)
        if not module:
            module = module_dir.name
        # allow pointing at run/<module> outside default layout via copy? keep module name
    if not module:
        change = workspace_root() / "run" / "change.yaml"
        text = _read(change)
        match = re.search(r"game_id:\s*(\S+)", text)
        module = match.group(1).strip().strip("'\"") if match else ""
    if not module:
        sys.stderr.write("artifact-compare: missing --module\n")
        return 2
    ids = [item.strip() for item in args.ids.split(",") if item.strip()] or None
    code_root = _resolve_code_root(repo, args.code_root)
    if args.scope in {"all", "code"} and code_root is None:
        sys.stderr.write(
            "artifact-compare: cannot resolve server_code_root; "
            "pass --code-root or set project_info.server_code_root in %s\n" % CHANGE_YAML_REL.as_posix()
        )
        return 2
    errs, sample = check(
        repo,
        module,
        args.scope,
        ids,
        args.series or None,
        args.game or None,
        code_root,
    )
    p0 = [e for e in errs if e.startswith("P0 ")]
    p1 = [e for e in errs if e.startswith("P1 ")]
    other = [e for e in errs if not e.startswith("P0 ") and not e.startswith("P1 ")]
    if sample:
        sys.stdout.write("SAMPLE %s\n" % " ".join(sample))
    for line in p0 + p1 + other:
        stream = sys.stderr if line.startswith("P0 ") else sys.stdout
        stream.write(line + "\n")
    sys.stdout.write(
        "artifact-compare: P0=%d P1=%d other=%d scope=%s module=%s\n"
        % (len(p0), len(p1), len(other), args.scope, module)
    )
    if p0:
        return 2
    if args.block_on_p1 and p1:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

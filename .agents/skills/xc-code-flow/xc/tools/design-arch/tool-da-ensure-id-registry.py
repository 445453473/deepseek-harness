# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-ensure-id-registry
# @layer: tool
# @stage: da
# @profile: -
# @purpose: tool-da-ensure-id-registry
# @owners: tools

"""Ensure / apply ID segments for a game series (profile-agnostic engine).

**Authority owner: design-arch Phase B**（tools 本脚本；落盘协议前必须登记）。
task / code-implement 仅委托本入口，不再各自维护实现。

Authority (default write target — ONLY this):
  - Machine: template/<profile>/code-implement/series/server/id_registry.yaml
    （lane-aware：knowledge_paths.id_registry_path() 先试 series/<lane>/，
    未拆 lane 的 profile 退回扁平 series/id_registry.yaml）

默认禁止改 mahjong_server（code_root）内任何文件，包括：
  - src/mah_frame/**、他系列 src/game_*/**
  - code_root/.cursor/skills/**（glg / logic-flow 等）

可选（须显式 --allow-code-root-skills）：
  - Human/GLG: {code_root}/.cursor/skills/game-logic-generator/.../id-registry.md
  - Mirror: {code_root}/.cursor/skills/logic-flow/.../id_registry.yaml

本文件是**引擎**（通用调度 + 号段/文案渲染逻辑）；具体系列的号段预设、全新系列的命名/路径
模板（`naming_template`）、仓库内嵌 skill 的领域子目录名（`glg_domain`/`logic_flow_domain`）
都是**数据**，存放在 `knowledge/template/<profile>/design-arch/series_id_presets.yaml`
（无内嵌 dict/字面量兜底——治理约束见 AGENTS.md §3.8）。新系列先在该 YAML 里补一条，
或者 --apply 时显式传 --fan/--state/--liushui/--proto-common/--proto-game 号段
（命名走 `naming_template` 渲染，不在 Python 里写 `kFT<Series>` 之类字面量）。

Usage（design-arch Phase B）:
  py -3 ensure_id_registry.py --series hzmj --repo-root <mahjong_server> --apply
  py -3 ensure_id_registry.py --profile game-mahjong --series hzmj --repo-root … --apply

Exit: 0 ok; 2 bad args; 3 missing registration; 1 other.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

_COMMON = Path(__file__).resolve().parents[1] / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from knowledge_paths import id_registry_path  # noqa: E402
from bootstrap import read_project_profile, template_dir  # noqa: E402

YAML_SKILL = id_registry_path()

_RANGE_KEYS = (
    "fan",
    "fan_next",
    "state",
    "state_next",
    "liushui",
    "liushui_next",
    "proto_common",
    "proto_game",
    "proto_next",
)


def _presets_path(profile: str) -> Path:
    return template_dir(profile, "design-arch") / "series_id_presets.yaml"


def _load_presets_root(profile: str | None) -> Dict[str, Any]:
    if not profile or yaml is None:
        return {}
    path = _presets_path(profile)
    if not path.is_file():
        return {}
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def load_presets(profile: str | None) -> Dict[str, Dict[str, Any]]:
    """读 profile 的 series_id_presets.yaml；缺文件/缺 profile 时返回空（无内嵌兜底）。"""
    raw = _load_presets_root(profile)
    out: Dict[str, Dict[str, Any]] = {}
    for series, p in (raw.get("presets") or {}).items():
        if not isinstance(p, dict):
            continue
        conv = dict(p)
        for key in _RANGE_KEYS:
            if key in conv and isinstance(conv[key], list):
                conv[key] = tuple(conv[key])
        out[series] = conv
    return out


def _naming_template(profile: str | None, series: str, game: str) -> Dict[str, str]:
    """渲染 `series_id_presets.yaml.naming_template`（全新系列局部覆盖时的命名兜底）。

    缺该配置块时返回空 dict——调用方需再兜底成 `game`/`series` 本身，不在此处内嵌
    `kFT<Series>` 之类的具体命名规则。
    """
    raw = _load_presets_root(profile)
    tmpl = raw.get("naming_template") or {}
    if not isinstance(tmpl, dict):
        return {}
    fmt = {"series": series, "Series": series.title(), "game": game}
    out: Dict[str, str] = {}
    for k, v in tmpl.items():
        if isinstance(v, str):
            try:
                out[k] = v.format(**fmt)
            except (KeyError, IndexError):
                out[k] = v
    return out


def _parse_range(s: str) -> Tuple[int, int]:
    m = re.match(r"^\s*(\d+)\s*[-~～]\s*(\d+)\s*$", s)
    if not m:
        raise ValueError("bad range %r (want begin-end)" % s)
    return int(m.group(1)), int(m.group(2))


def _load_yaml(path: Path) -> Dict[str, Any]:
    if yaml is None:
        raise RuntimeError("PyYAML required for ensure_id_registry.py")
    if not path.is_file():
        return {
            "rules": {},
            "fantype": {},
            "gamestate_ex": {},
            "liushui": {},
            "proto": {},
            "game_ids": {},
        }
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for k in ("fantype", "gamestate_ex", "liushui", "proto", "game_ids"):
        data.setdefault(k, {})
    return data


def _dump_yaml(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # keep readable block style
    text = yaml.safe_dump(
        data,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )
    header = (
        "# source: design-arch-skill ensure_id_registry.py / glg id-registry.md\n"
        "# 执行期以本文件为准；扩段先跑本脚本 --apply，再写业务代码。禁止 game_id×1000。\n\n"
    )
    # strip duplicate header if dump includes nothing
    path.write_text(header + text, encoding="utf-8")


def series_registered(data: Dict[str, Any], series: str) -> List[str]:
    """Return missing section names."""
    missing: List[str] = []
    for key, section in (
        ("fantype", data.get("fantype") or {}),
        ("gamestate_ex", data.get("gamestate_ex") or {}),
        ("liushui", data.get("liushui") or {}),
        ("proto", data.get("proto") or {}),
    ):
        rows = section.get(series)
        if not rows or (isinstance(rows, dict) and rows.get("note") and len(rows) == 1):
            missing.append(key)
            continue
        if isinstance(rows, list):
            commons = [r for r in rows if isinstance(r, dict) and r.get("layer") == "common"]
            if not commons:
                missing.append(key + "(no common layer)")
    return missing


def apply_preset(data: Dict[str, Any], series: str, preset: Dict[str, Any]) -> None:
    fan_b, fan_e, fan_p, fan_path = preset["fan"]
    fn_b, fn_e, fn_p, fn_path = preset["fan_next"]
    st_b, st_e, st_n, st_path = preset["state"]
    sn_b, sn_e, sn_n, sn_path = preset["state_next"]
    ls_b, ls_e, ls_p, ls_path = preset["liushui"]
    ln_b, ln_e, ln_p, ln_path = preset["liushui_next"]
    pc_b, pc_e, pc_path = preset["proto_common"]
    pg_b, pg_e, pg_path = preset["proto_game"]
    pn_b, pn_e, pn_path = preset["proto_next"]
    game = preset.get("game") or "game"

    data["fantype"][series] = [
        {
            "layer": "common",
            "prefix": fan_p,
            "begin": fan_b,
            "end": fan_e,
            "path": fan_path,
        },
        {
            "layer": "next",
            "prefix": fn_p,
            "begin": fn_b,
            "end": fn_e,
            "path": fn_path,
        },
    ]
    data["gamestate_ex"][series] = [
        {
            "layer": "common",
            "name": st_n,
            "begin": st_b,
            "end": st_e,
            "path": st_path,
        },
        {
            "layer": "next",
            "name": sn_n,
            "begin": sn_b,
            "end": sn_e,
            "path": sn_path,
        },
    ]
    data["liushui"][series] = [
        {
            "layer": "common",
            "prefix": ls_p,
            "begin": ls_b,
            "end": ls_e,
            "path": ls_path,
        },
        {
            "layer": "next",
            "prefix": ln_p,
            "begin": ln_b,
            "end": ln_e,
            "path": ln_path,
        },
    ]
    data["proto"][series] = [
        {"layer": "common", "begin": pc_b, "end": pc_e, "path": pc_path},
        {"layer": game, "begin": pg_b, "end": pg_e, "path": pg_path},
        {"layer": "next", "begin": pn_b, "end": pn_e, "path": pn_path},
    ]
    data.setdefault("game_ids", {})
    if preset.get("game_ids"):
        data["game_ids"][series] = preset["game_ids"]
    else:
        data["game_ids"][series] = {
            "note": "%s 系列；新建子游戏先占四表 next 行；game_id 以 version/*.cpp 为准"
            % series
        }


def _md_has_series(md_text: str, series: str) -> bool:
    return bool(
        re.search(r"game_%s\s*系列|公共层\s*%s\b" % (re.escape(series), re.escape(series)), md_text)
    )


def patch_id_registry_md(md_path: Path, series: str, preset: Dict[str, Any]) -> bool:
    """Append game_<series> subsections if missing. Returns True if wrote."""
    if not md_path.is_file():
        print("[WARN] missing id-registry.md: %s" % md_path, flush=True)
        return False
    text = md_path.read_text(encoding="utf-8")
    if _md_has_series(text, series):
        print("[OK] id-registry.md already has %s" % series, flush=True)
        return False

    title = preset.get("title") or series
    fan_b, fan_e, fan_p, fan_path = preset["fan"]
    fn_b, fn_e, fn_p, fn_path = preset["fan_next"]
    st_b, st_e, st_n, st_path = preset["state"]
    sn_b, sn_e, sn_n, sn_path = preset["state_next"]
    ls_b, ls_e, ls_p, ls_path = preset["liushui"]
    ln_b, ln_e, ln_p, ln_path = preset["liushui_next"]
    pc_b, pc_e, pc_path = preset["proto_common"]
    pg_b, pg_e, pg_path = preset["proto_game"]
    pn_b, pn_e, pn_path = preset["proto_next"]
    game = preset.get("game") or "game"

    fan_block = f"""
### game_{series} 系列（{title}）

| 层 / 游戏 | 枚举前缀 | 段起 | 段止 | 定义位置 |
|----------|---------|------|------|---------|
| 公共层 {series} | `{fan_p}` | {fan_b} | {fan_e} | `{fan_path}` |
| 下一个新游戏（{series} 系） | `{fn_p}` | {fn_b} | {fn_e} | `{fn_path}` |
"""
    state_block = f"""
### game_{series} 系列（{title}）

| 层 / 游戏 | 枚举名 | 段起 | 段止 | 定义位置 |
|----------|--------|------|------|---------|
| 公共层 {series} | `{st_n}` | {st_b} | {st_e} | `{st_path}` |
| 下一个新游戏（{series} 系） | `{sn_n}` | {sn_b} | {sn_e} | `{sn_path}` |
"""
    liushui_block = f"""
### game_{series} 系列（{title}）

| 层 / 游戏 | 枚举前缀 | 段起 | 段止 | 定义位置 |
|----------|---------|------|------|---------|
| 公共层 {series} | `{ls_p}` | {ls_b} | {ls_e} | `{ls_path}` |
| 下一个新游戏（{series} 系） | `{ln_p}` | {ln_b} | {ln_e} | `{ln_path}` |
"""
    proto_block = f"""
### game_{series} 系列（{title}）

| 层 / 游戏 | 段起 | 段止 | 定义位置 |
|----------|------|------|---------|
| 公共层 {series} | {pc_b} | {pc_e} | `{pc_path}` |
| {game} | {pg_b} | {pg_e} | `{pg_path}` |
| 下一个新游戏（{series} 系） | {pn_b} | {pn_e} | `{pn_path}` |
"""

    # Insert before next ## after each section, or before "新增玩法时"
    def _insert_after_section(src: str, section_re: str, block: str) -> str:
        m = re.search(section_re, src)
        if not m:
            return src + "\n" + block
        # find next ## at same level after this section header
        start = m.end()
        nxt = re.search(r"\n## ", src[start:])
        if not nxt:
            return src + "\n" + block
        pos = start + nxt.start()
        return src[:pos] + "\n" + block + src[pos:]

    # Prefer insert before "### game_id" under §4, and before ## 2/3/4 for §1-3
    text2 = text
    if f"game_{series} 系列" not in text2:
        # §1 fan: before ## 2.
        text2 = _insert_after_section(text2, r"## 1\.[^\n]*\n", fan_block)
        # After insert, ## 2 may have shifted; do state before ## 3
        text2 = _insert_after_section(text2, r"## 2\.[^\n]*\n", state_block)
        text2 = _insert_after_section(text2, r"## 3\.[^\n]*\n", liushui_block)
        # proto: before ### game_id or ## 新增
        if "### game_id" in text2:
            text2 = text2.replace("### game_id", proto_block + "\n### game_id", 1)
        else:
            text2 = _insert_after_section(text2, r"## 4\.[^\n]*\n", proto_block)

    md_path.write_text(text2, encoding="utf-8")
    print("[OK] patched %s" % md_path, flush=True)
    return True


def resolve_glg_md(repo_root: Path, profile: str | None) -> Path | None:
    domain = (_load_presets_root(profile) or {}).get("glg_domain")
    if not domain:
        return None
    return (
        repo_root
        / ".cursor"
        / "skills"
        / "game-logic-generator"
        / "common"
        / "domains"
        / str(domain)
        / "id-registry.md"
    )


def resolve_logic_flow_yaml(repo_root: Path, profile: str | None) -> Path | None:
    domain = (_load_presets_root(profile) or {}).get("logic_flow_domain")
    if not domain:
        return None
    return (
        repo_root
        / ".cursor"
        / "skills"
        / "logic-flow"
        / "domains"
        / str(domain)
        / "id_registry.yaml"
    )


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Ensure game series ID registry rows")
    p.add_argument("--profile", default=None, help="默认取 change.yaml project_profile")
    p.add_argument("--series", required=True, help="e.g. <series> (see series_id_presets.yaml)")
    p.add_argument("--repo-root", required=True, help="profile code_root")
    p.add_argument(
        "--apply",
        action="store_true",
        help="write knowledge template series/server/id_registry.yaml only",
    )
    p.add_argument(
        "--allow-code-root-skills",
        action="store_true",
        help="允许改 code_root/.cursor/skills（默认禁止；T000 不要开）",
    )
    p.add_argument(
        "--apply-md",
        action="store_true",
        help="patch GLG id-registry.md（须同时 --allow-code-root-skills）",
    )
    p.add_argument(
        "--run-check-skill",
        action="store_true",
        help="run code_root check_skill.py（须同时 --allow-code-root-skills）",
    )
    p.add_argument(
        "--yaml",
        default=str(YAML_SKILL),
        help="id_registry.yaml path (default: code-implement/series/)",
    )
    p.add_argument("--fan", default=None, help="override fan begin-end")
    p.add_argument("--state", default=None)
    p.add_argument("--liushui", default=None)
    p.add_argument("--proto-common", default=None)
    p.add_argument("--proto-game", default=None)
    p.add_argument("--game", default=None, help="game layer name under series")
    args = p.parse_args(argv)

    series = args.series.strip().lower()
    if series.startswith("game_"):
        series = series[5:]
    repo_root = Path(args.repo_root).resolve()
    yaml_path = Path(args.yaml)

    if yaml is None:
        print("[ERR] PyYAML not installed", flush=True)
        return 1

    profile = args.profile or read_project_profile()
    presets = load_presets(profile)
    preset = dict(presets.get(series) or {})
    if not preset and not args.apply:
        print(
            "[ERR] no preset for series=%s under profile=%s (%s); pass --apply with "
            "--fan/--state/--liushui/--proto-common/--proto-game, or add a preset row to "
            "%s"
            % (
                series,
                profile,
                _presets_path(profile).as_posix() if profile else "<no profile resolved>",
                _presets_path(profile).as_posix() if profile else "<no profile resolved>",
            ),
            flush=True,
        )
        return 2

    # CLI overrides（全新系列局部覆盖时的命名/路径兜底渲染自 series_id_presets.yaml.naming_template）
    game_for_tmpl = args.game or preset.get("game") or "game"
    nt = _naming_template(profile, series, game_for_tmpl)
    if args.game:
        preset["game"] = args.game
    if args.fan:
        b, e = _parse_range(args.fan)
        old = preset.get("fan") or (b, e, nt.get("fan_prefix", series), nt.get("fan_path", ""))
        preset["fan"] = (b, e, old[2], old[3])
    if args.state:
        b, e = _parse_range(args.state)
        old = preset.get("state") or (b, e, nt.get("state_name", series), nt.get("state_path", ""))
        preset["state"] = (b, e, old[2], old[3])
    if args.liushui:
        b, e = _parse_range(args.liushui)
        old = preset.get("liushui") or (b, e, nt.get("liushui_prefix", series), nt.get("liushui_path", ""))
        preset["liushui"] = (b, e, old[2], old[3])
    if args.proto_common:
        b, e = _parse_range(args.proto_common)
        old = preset.get("proto_common") or (b, e, nt.get("proto_common_path", ""))
        preset["proto_common"] = (b, e, old[2])
    if args.proto_game:
        b, e = _parse_range(args.proto_game)
        old = preset.get("proto_game") or (b, e, nt.get("proto_game_path", ""))
        preset["proto_game"] = (b, e, old[2])

    # fill minimal next rows if custom apply without full preset
    if args.apply and series not in presets:
        for key, default in (
            ("fan_next", (preset["fan"][1] + 1, preset["fan"][1] + 100, nt.get("fan_next_prefix", series), nt.get("fan_next_path", ""))),
            ("state_next", (preset["state"][1] + 1, preset["state"][1] + 100, nt.get("state_next_name", series), nt.get("state_next_path", ""))),
            ("liushui_next", (preset["liushui"][1] + 1, preset["liushui"][1] + 1000, nt.get("liushui_next_prefix", series), nt.get("liushui_next_path", ""))),
            ("proto_next", (preset["proto_game"][1], preset["proto_game"][1] + 200, nt.get("proto_next_path", ""))),
        ):
            preset.setdefault(key, default)
        preset.setdefault("title", series)

    data = _load_yaml(yaml_path)
    missing = series_registered(data, series)

    if not args.apply:
        if missing:
            print(
                "[ERR] series=%s missing in %s: %s\n"
                "  Fix via skill script (do NOT hand-edit generated proto/define;\n"
                "  do NOT patch code_root/.cursor/skills):\n"
                "  py -3 %s --series %s --repo-root %s --apply"
                % (series, yaml_path, ", ".join(missing), Path(__file__).name, series, repo_root),
                flush=True,
            )
            return 3
        print("[OK] series=%s registered in %s" % (series, yaml_path), flush=True)
        return 0

    if not preset.get("fan") or not preset.get("proto_common"):
        print("[ERR] incomplete preset; need fan/state/liushui/proto ranges", flush=True)
        return 2

    if (args.apply_md or args.run_check_skill) and not args.allow_code_root_skills:
        print(
            "[ERR] --apply-md / --run-check-skill 会改 code_root/.cursor/skills，默认禁止。\n"
            "  T000 只需: --apply（写 code-implement/series/server/id_registry.yaml）。\n"
            "  确需同步仓库内嵌 skill 时再加 --allow-code-root-skills。",
            flush=True,
        )
        return 2

    apply_preset(data, series, preset)
    _dump_yaml(yaml_path, data)
    print("[OK] wrote %s" % yaml_path, flush=True)

    # 默认不镜像/不改 code_root；避免污染 mahjong_server 内框架 skill
    if args.allow_code_root_skills:
        lf = resolve_logic_flow_yaml(repo_root, profile)
        if lf is None:
            print(
                "[WARN] profile=%s 未配置 logic_flow_domain（series_id_presets.yaml）；skip mirror"
                % profile,
                flush=True,
            )
        elif lf.parent.is_dir():
            _dump_yaml(lf, data)
            print("[OK] mirrored %s" % lf, flush=True)
        elif args.apply_md or args.run_check_skill:
            print("[WARN] logic-flow yaml dir missing under code_root; skip mirror", flush=True)

        if args.apply_md:
            glg_md = resolve_glg_md(repo_root, profile)
            if glg_md is None:
                print(
                    "[WARN] profile=%s 未配置 glg_domain（series_id_presets.yaml）；skip apply-md"
                    % profile,
                    flush=True,
                )
            else:
                patch_id_registry_md(glg_md, series, preset)

        if args.run_check_skill:
            check_py = (
                repo_root
                / ".cursor"
                / "skills"
                / "game-logic-generator"
                / "scripts"
                / "check_skill.py"
            )
            if check_py.is_file():
                import subprocess

                rc = subprocess.call(
                    ["py", "-3", str(check_py), "--series", "game_%s" % series],
                    cwd=str(repo_root),
                )
                if rc != 0:
                    print("[ERR] check_skill.py exit %d" % rc, flush=True)
                    return rc
                print("[OK] check_skill.py passed", flush=True)
            else:
                print("[WARN] check_skill.py not found: %s" % check_py, flush=True)
    else:
        print(
            "[OK] skipped code_root/.cursor sync (default; use --allow-code-root-skills to opt in)",
            flush=True,
        )

    missing2 = series_registered(_load_yaml(yaml_path), series)
    if missing2:
        print("[ERR] still missing after apply: %s" % missing2, flush=True)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())

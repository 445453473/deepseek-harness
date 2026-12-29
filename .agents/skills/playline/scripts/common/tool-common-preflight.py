# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-preflight
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 阶段前置环境检查：profile / code_root / 基线 / 协议 / 工程文件
# @owners: tools/common

"""阶段前置检查。失败即停，给出缺什么、从哪补、是否阻断。

用法:
  py -3 scripts/common/tool-common-preflight.py --module 42295 --stage 4 --lane server
  py -3 scripts/common/tool-common-preflight.py --module 42295 --stage 4 --lane client
  py -3 scripts/common/tool-common-preflight.py --module 42295 --stage 3 --strict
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
import importlib.util
import json
import sys
from pathlib import Path

import yaml

_COMMON = Path(__file__).resolve().parent
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from lane_lib import assert_lane_enabled, expand_run_lanes, lane_enabled  # noqa: E402
from profile_yaml import layout_path, file_path, profile_data, repo_root  # noqa: E402

STAGE_ORDER = {"1": 1, "brief": 1, "2": 2, "contract": 2, "3": 3, "blueprint": 3, "4": 4, "land-source": 4,
               "5": 5, "replay-table": 5, "test-rule": 5,
               "6": 6, "accept-build": 6, "test-verify": 6, "verify": 6}


def read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, ValueError):
        return {}


def add(checks: list[dict], cid: str, status: str, detail: str, fix: str = "") -> None:
    checks.append({"id": cid, "status": status, "detail": detail,
                   "fix": ("" if status == "ok" else fix)})


def selected_lanes(lane: str) -> set[str]:
    if lane in ("both", "three"):
        return {"server", "client"}
    if "," in lane:
        return {part.strip() for part in lane.split(",") if part.strip() in ("server", "client")}
    return {lane}


def profile_flows(root: Path, profile: str) -> dict:
    del root
    from pack import profile_yaml_path

    return read_yaml(profile_yaml_path(profile)).get("flows") or {}


def required_lanes(stage: str, flows: dict, lanes: dict | None = None) -> set[str]:
    if stage == "brief":
        return {"server"}
    if stage not in ("contract", "blueprint", "land-source", "replay-table", "accept-build"):
        return {"server"}
    del flows
    return {lane for lane in ("server", "client") if (lanes or {}).get(lane) is not False}


def resolve_lane(stage: str, requested: str, flows: dict, lanes: dict | None = None) -> str:
    if requested != "auto":
        if requested == "three" or "," in requested:
            expand_run_lanes(requested, lanes, "blueprint" if stage in ("3", "blueprint") else "land-source")
            return requested
        return assert_lane_enabled(lanes, requested)
    if stage in ("3", "blueprint") and all(lane_enabled(lanes, name) for name in ("server", "client", "test")):
        return "three"
    required = required_lanes(stage, flows, lanes)
    if not required:
        raise SystemExit("profile.common.lanes 未启用可执行端")
    return "both" if len(required) == 2 else next(iter(required))


def report_paths(runtime: Path, lane: str) -> tuple[Path, Path]:
    suffix = "." + lane if lane in ("client", "server") else ""
    return runtime / ("preflight" + suffix + ".json"), runtime / ("preflight" + suffix + ".md")


def configured_reference(data: dict, root: Path, code_root: Path) -> tuple[Path | None, bool]:
    raw = str(data.get("reference_root") or "").strip()
    if not raw:
        return None, False
    path = Path(raw.replace("{code_root}", str(code_root)))
    if not path.is_absolute():
        path = resolve_workspace_path(str(path))
    return (path if path.is_dir() else None), True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default="")
    ap.add_argument("--stage", default="4", help="1/brief, 2/contract, 3/blueprint, 4/land-source, 5/replay-table, 6/accept-build")
    ap.add_argument("--lane", default="auto", help="server|client|both|three|server,test")
    ap.add_argument("--strict", action="store_true", help="warn 也失败")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--tools-only", action="store_true", help="只检查阶段工具引用，不检查骨架产物")
    args = ap.parse_args(argv)

    root = repo_root()
    change_path = workspace_root() / "run" / "change.yaml"
    change = read_yaml(change_path)
    game_info = change.get("game_info") or {}
    module = args.module or str(game_info.get("game_id") or "").strip()
    series = str(game_info.get("logic_series") or "").strip()
    game = str(game_info.get("logic_game") or "").strip()
    profile = str(change.get("project_profile") or "").strip()
    stage_no = STAGE_ORDER.get(str(args.stage), 4)
    if stage_no > 4:
        stage_no = 4  # replay-table / accept-build 复用 land-source 的代码/协议/资源前置检查

    checks: list[dict] = []

    if not change_path.is_file():
        add(checks, "change.yaml", "fail", "缺 %s" % change_path, "先跑 brief 生成 change.yaml")
    else:
        add(checks, "change.yaml", "ok", str(change_path))
    if not module:
        add(checks, "module", "fail", "change.yaml 缺 game_info.game_id", "补齐 game_id")
    if not profile:
        add(checks, "profile", "fail", "change.yaml 缺 project_profile", "补齐 project_profile")
    elif not __import__("pack").profile_yaml_path(profile).is_file():
        add(checks, "profile", "fail", "缺内容包 profile.yaml: packs/%s/" % profile, "按 pack-standard 补工作区内容包")
    else:
        add(checks, "profile", "ok", profile)

    stage_key = {1: "brief", 2: "contract", 3: "blueprint", 4: "land-source"}.get(stage_no, "land-source")
    if str(args.stage) in STAGE_ORDER and STAGE_ORDER[str(args.stage)] == 5:
        stage_key = "replay-table"
    elif str(args.stage) in STAGE_ORDER and STAGE_ORDER[str(args.stage)] == 6:
        stage_key = "accept-build"
    catalog_path = _COMMON / "tool-common-check-gate-catalog.py"
    if not catalog_path.is_file():
        add(checks, "gate-catalog", "fail", "缺闸门目录检查器：%s" % catalog_path, "补齐源码")
    else:
        try:
            spec = importlib.util.spec_from_file_location("preflight_gate_catalog", catalog_path)
            catalog = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(catalog)
            issues = catalog.stage_errors(root, stage_key)
        except Exception as exc:  # noqa: BLE001
            issues = ["闸门目录检查器无法加载：%s" % exc]
        add(checks, "gate-catalog", "fail" if issues else "ok",
            "；".join(issues) if issues else "阶段清单与引用源码存在",
            "按报告补齐阶段工具和清单")
    if args.tools_only:
        item = next(x for x in checks if x["id"] == "gate-catalog")
        print("[%s] %s" % (item["status"].upper(), item["detail"]))
        return 1 if item["status"] == "fail" else 0
    data = profile_data(root, profile)
    lane = resolve_lane(stage_key, args.lane, profile_flows(root, profile), data.get("lanes"))
    lanes = selected_lanes(lane)
    code_root = None
    if "server" in lanes:
        code_root_raw = str(data.get("code_root") or "").strip()
        code_root = resolve_workspace_path(code_root_raw) if code_root_raw else None
        if not code_root or not code_root.is_dir():
            add(checks, "code_root", "fail", "code_root 不存在: %s" % code_root_raw, "修 profile.code_root")
            code_root = None
        else:
            add(checks, "code_root", "ok", str(code_root))

    if code_root and series:
        series_dir = layout_path(code_root, "series_dir", series=series)
        if not series_dir or not series_dir.is_dir():
            # 系列/玩法目录由 contract 骨架创建；brief 只提示不阻断
            level = "skip" if stage_key == "brief" else "fail"
            add(checks, "series_dir", level, "系列目录不存在: %s" % (series_dir or ""),
                "contract 骨架阶段会创建；brief 阶段不阻断")
        else:
            add(checks, "series_dir", "ok", str(series_dir))

        frame_dir = layout_path(code_root, "frame_dir")
        if not frame_dir or not frame_dir.is_dir():
            add(checks, "frame_dir", "fail", "frame 目录不存在: %s" % (frame_dir or ""), "检查 zi_frame 子模块 / profile.layout.frame_dir")
        else:
            add(checks, "frame_dir", "ok", str(frame_dir))

        for key, title, hard in (("frame_proto", "frame 协议", True), ("common_proto", "系列公共协议", stage_no >= 2)):
            fp = file_path(code_root, key, series=series, game=game)
            if fp and fp.is_file():
                add(checks, key, "ok", str(fp))
            else:
                level = "fail" if hard else ("skip" if stage_no < 2 else "warn")
                add(checks, key, level,
                    "%s 不存在: %s" % (title, fp or key),
                    "补协议文件或修 profile.files.%s" % key)

        game_dir = layout_path(code_root, "game_dir", series=series, game=game)
        game_exists = bool(game_dir and game_dir.is_dir())
        game_level = "ok" if game_exists else ("skip" if stage_no < 2 else ("fail" if stage_no >= 4 else "warn"))
        add(checks, "game_dir", game_level,
            str(game_dir or ""),
            "先实例化玩法目录（scaffold / 从基类复制）" if not game_exists else "")

        base, declared = configured_reference(data, root, code_root)
        if base is not None:
            add(checks, "reference_root", "ok", str(base))
        else:
            add(checks, "reference_root", "warn" if game_exists else "fail",
                "参考目录不存在或未声明: %s" % data.get("reference_root", ""),
                "检查 profile.reference_root" if declared else "配置 profile.reference_root")

        if game_dir and game_dir.is_dir():
            props = code_root / "proj_win32" / "simulator" / "props" / ("%s.props" % game_dir.name)
            if not props.is_file():
                props = code_root / "proj_win32" / "simulator" / "props" / ("%s_server.props" % game)
            add(checks, "vs_props", "ok" if props.is_file() else "warn",
                str(props), "本地编译前补 VS props")

    if "client" in lanes:
        project_info = change.get("project_info") or {}
        client_root_raw = str(
            project_info.get("client_code_root")
            or data.get("client_code_root")
            or ""
        ).strip()
        client_root = resolve_workspace_path(client_root_raw) if client_root_raw else None
        if not client_root or not client_root.is_dir():
            add(checks, "client_code_root", "fail",
                "client_code_root 不存在: %s" % client_root_raw, "修 profile.client_code_root")
        else:
            add(checks, "client_code_root", "ok", str(client_root))
            for rel in ("assets", "settings"):
                target = client_root / rel
                add(checks, "client_" + rel, "ok" if target.is_dir() else "fail",
                    str(target), "补客户端工程 %s/" % rel)
            client_res_id = str((game_info or {}).get("client_res_id") or module).strip()
            module_assets = client_root / "assets" / client_res_id
            add(checks, "client_module",
                "ok" if module_assets.is_dir() else ("fail" if stage_no >= 4 else "warn"),
                str(module_assets), "先跑 contract scaffold 生成 assets/%s" % client_res_id)

        template_id = str(
            project_info.get("baseline_game_id") or project_info.get("template_id") or ""
        ).strip()
        from pack import knowledge_root as pack_knowledge_root

        kb_root = pack_knowledge_root(profile)
        if not template_id and kb_root:
            frameworks = read_yaml(kb_root / "frameworks" / "client" / "frameworks.yaml")
            if isinstance(frameworks, dict):
                template_id = str(frameworks.get("default_template_id") or "").strip()
            template_id = template_id or "10001"
        client_kb_family = (kb_root / "frameworks" / "client") if kb_root else None
        if client_kb_family and client_kb_family.is_dir():
            template_dir = client_kb_family / template_id
            if not template_dir.is_dir():
                add(checks, "client_kb_template", "fail",
                    "客户端知识库模板目录不存在: %s" % template_dir,
                    "迁移到 frameworks/client/<template_id>/ 或修 change.yaml project_info.baseline_game_id")
            elif not (template_dir / "kb.yaml").is_file():
                add(checks, "client_kb_template", "fail",
                    "客户端知识库模板缺 kb.yaml: %s" % template_dir,
                    "补 kb.yaml（template_id 必须等于目录名）")
            else:
                add(checks, "client_kb_template", "ok", str(template_dir))
        else:
            add(checks, "client_kb_template", "warn",
                "客户端知识库未建: %s" % (client_kb_family or ""),
                "如本玩法有客户端 lane，先建 frameworks/client/<template_id>/")

        if client_root and client_root.is_dir():
            template_assets = client_root / "assets" / template_id
            template_fgui = client_root / "fgui_game" / ("fgui_game_" + template_id)
            fallback_assets = client_root / "assets" / "10001"
            fallback_fgui = client_root / "fgui_game" / "fgui_game_10001"
            for cid, target, fallback, label in (
                ("client_template_assets", template_assets, fallback_assets, "assets"),
                ("client_template_fgui", template_fgui, fallback_fgui, "FGUI"),
            ):
                if target.is_dir():
                    add(checks, cid, "ok", str(target))
                elif fallback.is_dir():
                    add(checks, cid, "warn",
                        "%s 模板 %s 不存在，降级 10001" % (label, template_id),
                        "补 %s 或修 change.yaml project_info.baseline_game_id" % target)
                else:
                    add(checks, cid, "fail",
                        "%s 模板不存在: %s" % (label, target),
                        "补模板资源或修 change.yaml project_info.baseline_game_id")

    counts = {s: sum(1 for c in checks if c["status"] == s) for s in ("ok", "warn", "fail")}
    status = "fail" if counts["fail"] else ("warn" if counts["warn"] else "ok")
    if args.strict and counts["warn"]:
        status = "fail"

    runtime = workspace_root() / "run" / module / "runtime" if module else workspace_root() / "run" / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "module": module, "stage": args.stage, "lane": lane,
               "status": status, "counts": counts, "checks": checks}
    json_path, md_path = report_paths(runtime, lane)
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# 前置检查（stage=%s）" % args.stage, "", "结果：%s" % status, "",
             "| 项 | 状态 | 说明 | 修复 |", "| --- | --- | --- | --- |"]
    lines += ["| %s | %s | %s | %s |" % (c["id"], c["status"], c["detail"], c["fix"]) for c in checks]
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        for c in checks:
            print("[%s] %s: %s%s" % (c["status"].upper(), c["id"], c["detail"],
                                     (" | fix: " + c["fix"]) if c["fix"] else ""))
        print("preflight stage=%s status=%s (ok=%d warn=%d fail=%d)"
              % (args.stage, status, counts["ok"], counts["warn"], counts["fail"]))
    return 1 if status == "fail" else 0


if __name__ == "__main__":
    raise SystemExit(main())

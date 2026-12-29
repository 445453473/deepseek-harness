#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-verify-build-plan
# @layer: tool
# @stage: accept-build
# @profile: -
# @purpose: 按 verify.yaml + profile 生成 accept-build 执行计划（lanes / 路径 / 拓扑分层）
# @owners: tools/test-verify

"""accept-build 执行计划生成/校验。

  change.yaml + profile.yaml + verify.yaml
        |
        v
  resolve_lane()        按 profile.common.lanes 收窄
        v
  verify_context()      profile.verify -> 绝对路径 + capabilities
        v
  build_nodes()         过滤端、拓扑分层、能力缺失标 not_applicable
        v
  verify_plan.json      workflow 与 phase-gate 共读

用法：
  py -3 scripts/test-verify/build_verify_plan.py --lane auto --write
  py -3 scripts/test-verify/build_verify_plan.py --lane server --json
  py -3 scripts/test-verify/build_verify_plan.py --check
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
from bootstrap import workspace_root  # noqa: E402

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "scripts" / "common"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

from lane_lib import resolve_profile_lane  # noqa: E402
from profile_yaml import profile_data, repo_root, verify_context  # noqa: E402

STAGE = "accept-build"
SKILL_DIR = ROOT / "skills" / "accept-build" / "test-verify-skill"
YAML_DIR = SKILL_DIR / "references" / "yaml"
TERMINAL = "all-executed"
LANES = ("server", "client")


def read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}


def change_info() -> dict:
    return read_yaml(workspace_root() / "run" / "change.yaml")


def module_dir_of(module: str) -> Path:
    return workspace_root() / "run" / module


def nodes_path(family: str) -> Path:
    """族专属 verify.yaml 存在则优先，否则用通用清单。"""
    if family:
        candidate = YAML_DIR / family / "verify.yaml"
        if candidate.is_file():
            return candidate
    return YAML_DIR / "verify.yaml"


def resolve_lane(requested: str, lanes: dict) -> str:
    return resolve_profile_lane(requested, lanes)


def effective_lanes(lane: str) -> list[str]:
    return list(LANES) if lane == "both" else [lane]


def load_nodes(path: Path) -> list[dict]:
    doc = read_yaml(path)
    nodes = doc.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise SystemExit("FAIL verify.yaml 缺 nodes 列表：%s" % path)
    seen: set[str] = set()
    for node in nodes:
        nid = str((node or {}).get("id") or "").strip()
        if not nid:
            raise SystemExit("FAIL verify.yaml 存在无 id 节点：%s" % path)
        if nid in seen:
            raise SystemExit("FAIL verify.yaml 节点 id 重复：%s" % nid)
        if nid == TERMINAL:
            raise SystemExit("FAIL 节点 id 不能是保留字 %s" % TERMINAL)
        seen.add(nid)
    for node in nodes:
        nid = str(node["id"])
        for dep in node.get("depends_on") or []:
            dep = str(dep)
            if dep != TERMINAL and dep not in seen:
                raise SystemExit("FAIL 节点 %s 依赖未知节点 %s" % (nid, dep))
    return nodes


def layer_nodes(nodes: list[dict]) -> list[dict]:
    """按 depends_on 分层；返回带 layer 字段的有序节点列表。循环依赖直接报错。"""
    by_id = {str(n["id"]): n for n in nodes}
    deps = {nid: [str(d) for d in (node.get("depends_on") or [])] for nid, node in by_id.items()}
    # all-executed 视作依赖所有"尚未经过它"的节点；经它的下游节点不参与该集合
    sentinel_dependents = {nid for nid, ds in deps.items() if TERMINAL in ds}

    def touches_terminal(nid: str, seen: set[str]) -> bool:
        if nid in seen:
            return False
        if TERMINAL in deps[nid]:
            return True
        seen.add(nid)
        return any(touches_terminal(dep, seen) for dep in deps[nid] if dep != TERMINAL)

    base = [nid for nid in by_id if not touches_terminal(nid, set())]

    layers: dict[str, int] = {}

    def resolve(nid: str, stack: tuple[str, ...]) -> int:
        if nid in layers:
            return layers[nid]
        if nid in stack:
            raise SystemExit("FAIL verify.yaml 依赖成环：%s" % " -> ".join(stack + (nid,)))
        ds = [d for d in deps[nid] if d != TERMINAL]
        if TERMINAL in deps[nid]:
            ds = ds + [b for b in base if b != nid]
        depth = 0
        for dep in ds:
            depth = max(depth, resolve(dep, stack + (nid,)) + 1)
        layers[nid] = depth
        return depth

    for nid in by_id:
        resolve(nid, ())
    ordered = sorted(by_id, key=lambda n: (layers[n], list(by_id).index(n)))
    return [dict(by_id[nid], layer=layers[nid]) for nid in ordered]


def build_plan(module: str, requested_lane: str, client_dir: str = "") -> dict:
    change = change_info()
    info = change.get("game_info") or {}
    module = module or str(info.get("game_id") or "").strip()
    if not module:
        raise SystemExit("FAIL 缺 module（change.yaml.game_info.game_id）")
    profile = str(change.get("project_profile") or "").strip()
    series = str(info.get("logic_series") or "").strip()
    game = str(info.get("logic_game") or "").strip()
    client_res_id = str(info.get("client_res_id") or module).strip()

    flat = profile_data(ROOT, profile)
    if not flat:
        raise SystemExit("FAIL 缺 profile.yaml：%s" % (profile or "<empty>"))
    lane = resolve_lane(requested_lane, flat.get("lanes") or {})
    lanes = effective_lanes(lane)

    ctx = verify_context(ROOT, profile=profile, series=series, game=game, client_res_id=client_res_id)
    if not ctx["ok"]:
        raise SystemExit("FAIL profile 路径契约不完整：%s %s"
                         % (ctx["error"], ", ".join(ctx["missing"]) or ""))

    paths = dict(ctx["paths"])
    if client_dir:
        paths["client_project_root"] = str(Path(client_dir).resolve())
    missing_paths = [key for key in ("server_series_root", "server_frame_root") if not paths.get(key)]

    nodes = load_nodes(nodes_path(profile))
    selected = []
    for node in nodes:
        node_lanes = [str(x) for x in (node.get("lanes") or LANES)]
        if set(node_lanes) & set(lanes):
            selected.append(dict(node, lanes=node_lanes))
    if not selected:
        raise SystemExit("FAIL verify.yaml 在当前 lane=%s 下没有任何节点" % lane)
    # 先按端裁剪，再分层：跨端依赖（如 client-preview -> server-startup）在单端运行下自动移除
    kept = {str(n["id"]) for n in selected}
    for node in selected:
        node["depends_on"] = [str(d) for d in (node.get("depends_on") or [])
                              if str(d) == TERMINAL or str(d) in kept]

    plan_nodes: list[dict] = []
    for node in layer_nodes(selected):
        requires = [str(x) for x in (node.get("requires") or [])]
        missing_caps = [cap for cap in requires if not ctx["capabilities"].get(cap)]
        plan_nodes.append({
            "id": str(node["id"]),
            "runner": str(node.get("runner") or "main"),
            "agent": str(node.get("agent") or ""),
            "lanes": node_lanes,
            "depends_on": [str(x) for x in (node.get("depends_on") or [])],
            "requires": requires,
            "result": str(node.get("result") or ""),
            "max_fix_rounds": node.get("max_fix_rounds"),
            "optional": bool(node.get("optional")),
            "layer": int(node.get("layer") or 0),
            "status": "not_applicable" if missing_caps else "pending",
            "reason": ("缺能力：" + ",".join(missing_caps)) if missing_caps else "",
        })

    # 依赖了 not_applicable 节点的，同样不可执行
    by_id = {n["id"]: n for n in plan_nodes}
    for node in plan_nodes:
        for dep in node["depends_on"]:
            upstream = by_id.get(dep)
            if upstream and upstream["status"] == "not_applicable" and node["status"] == "pending":
                node["status"] = "not_applicable"
                node["reason"] = "上游 %s 不可执行" % dep

    plan = {
        "version": 2,
        "stage": STAGE,
        "module": module,
        "module_dir": str(module_dir_of(module)),
        "profile": profile,
        "lane": lane,
        "effective_lanes": lanes,
        "series": series,
        "game": game,
        "client_res_id": client_res_id,
        "paths": paths,
        "missing_paths": missing_paths,
        "capabilities": ctx["capabilities"],
        "nodes": plan_nodes,
        "node_ids": [n["id"] for n in plan_nodes],
        "not_applicable": [n["id"] for n in plan_nodes if n["status"] == "not_applicable"],
    }
    return plan


def plan_path(module: str) -> Path:
    return module_dir_of(module) / STAGE / "runtime" / "verify_plan.json"


def write_plan(plan: dict) -> Path:
    path = plan_path(plan["module"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


def check_plan(module: str) -> int:
    """phase-gate 用：校验已落盘计划与当前配置一致，且应执行的节点都有结果文件。"""
    path = plan_path(module)
    if not path.is_file():
        print("FAIL 缺执行计划：%s（先跑 build_verify_plan.py --write）" % path)
        return 2
    plan = json.loads(path.read_text(encoding="utf-8"))
    if str(plan.get("stage") or "") != STAGE:
        print("FAIL 计划 stage 不是 %s" % STAGE)
        return 2

    current = build_plan(module, str(plan.get("lane") or "auto"))
    if current["node_ids"] != plan["node_ids"]:
        print("FAIL verify.yaml 节点已变化，计划过期：计划 %s / 当前 %s"
              % (plan["node_ids"], current["node_ids"]))
        return 2
    if current["profile"] != plan["profile"] or current["effective_lanes"] != plan["effective_lanes"]:
        print("FAIL profile / lane 已变化，计划过期")
        return 2

    base = module_dir_of(module)
    missing: list[str] = []
    optional_missing: list[str] = []
    for node in plan["nodes"]:
        if node["status"] != "pending" or not node["result"]:
            continue
        result = Path(node["result"])
        target = result if result.is_absolute() else base / result
        if target.is_file():
            continue
        row = "%s -> %s" % (node["id"], node["result"])
        (optional_missing if node.get("optional") else missing).append(row)
    if optional_missing:
        print("[warn] 可选节点未产出（不影响 gate）：")
        for row in optional_missing:
            print("- " + row)
    if missing:
        print("FAIL 缺节点结果文件：")
        for row in missing:
            print("- " + row)
        return 1

    absent = [key for key in ("server_series_root", "server_frame_root") if not plan["paths"].get(key)]
    if absent:
        print("FAIL 计划缺路径：" + ",".join(absent))
        return 2
    print("OK verify plan %s lane=%s nodes=%d" % (plan["module"], plan["lane"], len(plan["nodes"])))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default="")
    ap.add_argument("--lane", default="auto", choices=("auto", "server", "client", "both"))
    ap.add_argument("--dir", default="", help="仅诊断运行可覆盖 client 工程根")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    root = repo_root()
    if root != ROOT:
        # 保持与其它工具一致的仓库根判定
        pass

    if args.check:
        change = change_info()
        module = args.module or str((change.get("game_info") or {}).get("game_id") or "")
        if not module:
            print("FAIL 缺 module")
            return 2
        return check_plan(module)

    plan = build_plan(args.module, args.lane, args.dir)
    if args.write:
        path = write_plan(plan)
        plan["plan_path"] = str(path)
    if args.json:
        print(json.dumps(plan, ensure_ascii=False))
    else:
        print("OK verify plan module=%s lane=%s nodes=%d not_applicable=%d"
              % (plan["module"], plan["lane"], len(plan["nodes"]), len(plan["not_applicable"])))
        for node in plan["nodes"]:
            print("  L%d %-20s %-6s %s" % (node["layer"], node["id"], node["status"], node["reason"]))
        if plan.get("plan_path"):
            print("[plan] %s" % plan["plan_path"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

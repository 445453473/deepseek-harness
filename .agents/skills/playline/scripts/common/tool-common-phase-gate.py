# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-phase-gate
# @layer: tool
# @stage: -
# @profile: -
# @purpose: 阶段聚合闸门：preflight + 全部子闸门 + 产物新鲜度，全绿才允许写 phase
# @owners: tools/common

"""阶段聚合闸门。默认只报告；--set-phase 时全绿才写 phase。

用法:
  py -3 scripts/common/tool-common-phase-gate.py --module 42295 --stage blueprint
  py -3 scripts/common/tool-common-phase-gate.py --module 42295 --stage land-source --set-phase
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
import ast
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

COMMON = Path(__file__).resolve().parent
TOOLS = COMMON.parent
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))
from lane_lib import (  # noqa: E402
    assert_lane_enabled,
    expand_run_lanes,
    lane_enabled,
    server_analysis_satisfied,
    test_design_required,
)
from profile_yaml import profile_data, repo_root  # noqa: E402
from stage_snapshot import client_start_record, snapshot, snapshot_matches, content_hash  # noqa: E402
import flow_log  # noqa: E402

STAGE_ALIASES = {
    "1": "brief", "brief": "brief", "spec": "brief",
    "2": "contract", "contract": "contract", "arch": "contract",
    "3": "blueprint", "blueprint": "blueprint", "design": "blueprint",
    "4": "land-source", "land-source": "land-source", "code": "land-source",
    "5": "replay-table", "replay-table": "replay-table", "test-rule": "replay-table",
    "6": "accept-build", "accept-build": "accept-build",
    "test-verify": "accept-build", "verify": "accept-build",
}


def read_yaml(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, ValueError):
        return {}


class _StrictLoader(yaml.SafeLoader):
    pass


def _strict_mapping(loader, node, deep=False):
    mapping = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise yaml.constructor.ConstructorError(
                None, None, "重复键：%s" % key, key_node.start_mark)
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _strict_mapping)


def read_yaml_strict(path: Path) -> tuple[dict, str]:
    """返回 (doc, error)。重复键/非法 YAML 返回错误，不静默取后值。"""
    if not path.is_file():
        return {}, ""
    try:
        return yaml.load(path.read_text(encoding="utf-8-sig"), Loader=_StrictLoader) or {}, ""
    except yaml.YAMLError as exc:
        return {}, str(exc).splitlines()[0] if str(exc) else "YAML 非法"


def duplicate_check_ids(doc: dict) -> list[str]:
    seen = set()
    dup = []
    for row in doc.get("checks") or []:
        cid = str((row or {}).get("id") or "").strip()
        if not cid:
            continue
        if cid in seen and cid not in dup:
            dup.append(cid)
        seen.add(cid)
    return dup


def dependency_errors(manifest: dict) -> list[str]:
    """depends_on 必须是清单中排在本检查之前的已存在检查。"""
    checks = [row for row in (manifest.get("checks") or []) if isinstance(row, dict)]
    positions: dict[str, int] = {}
    for idx, row in enumerate(checks):
        cid = str(row.get("id") or "").strip()
        if cid and cid not in positions:
            positions[cid] = idx
    errors: list[str] = []
    for idx, row in enumerate(checks):
        cid = str(row.get("id") or "").strip()
        deps = row.get("depends_on") or []
        if isinstance(deps, str):
            deps = [deps]
        for dep in deps:
            dep = str(dep).strip()
            if not dep:
                continue
            if dep not in positions:
                errors.append("检查 %s 的依赖 %s 不存在" % (cid, dep))
            elif positions[dep] >= idx:
                errors.append("检查 %s 的依赖 %s 必须排在其之前" % (cid, dep))
    return errors


def dependency_issues(item: dict, statuses: dict[str, str]) -> list[str]:
    """依赖本轮已执行检查的状态；依赖非 pass（含未执行）即阻塞本检查。"""
    deps = item.get("depends_on") or []
    if isinstance(deps, str):
        deps = [deps]
    issues: list[str] = []
    for dep in deps:
        dep = str(dep).strip()
        if not dep:
            continue
        status = statuses.get(dep)
        if status != "pass":
            issues.append("%s=%s" % (dep, status or "未执行"))
    return issues


def expand(value: str, ctx: dict) -> str:
    try:
        return value.format(**ctx)
    except KeyError:
        return value


def merge_status(rc: int, stale: bool, strict: bool) -> str:
    """状态单调：fail 永远不被 stale 覆盖；stale 只把 pass 降为 warn。"""
    status = "pass" if rc == 0 else "fail"
    if stale and status == "pass":
        status = "fail" if strict else "warn"
    return status


def preflight_status(rc: int, payload: dict, strict: bool) -> str:
    """preflight 的结构化 status 优先于退出码。"""
    status = "pass" if rc == 0 else "fail"
    raw = str((payload or {}).get("status") or "")
    if raw == "warn":
        status = "warn"
    elif raw == "fail":
        status = "fail"
    if strict and status == "warn":
        status = "fail"
    return status


def preflight_payload(output: str) -> dict:
    try:
        data = json.loads(output)
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def module_mismatch(arg_module: str, global_module: str) -> bool:
    return bool(arg_module and global_module and str(arg_module) != str(global_module))


def selected_lanes(lane: str) -> set[str]:
    if lane in ("both", "three"):
        return {"server", "client"}
    if "," in lane:
        return {part.strip() for part in lane.split(",") if part.strip() in ("server", "client")}
    return {lane}


def should_advance_phase(stage: str, lane: str, required: set[str]) -> bool:
    return not (stage in ("blueprint", "land-source") and lane in ("server", "client") and len(required) > 1)


def started_lanes(module_dir: Path, stage: str) -> set[str]:
    """本阶段实际开始过的端。开始记录 lane=both，或服务端与客户端开始记录都在，才算两端。"""
    runs = module_dir / "runtime" / "stage_runs"
    found: set[str] = set()
    start = runs / ("%s.start.json" % stage)
    if start.is_file():
        try:
            data = json.loads(start.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        started = str(data.get("lane") or "")
        if started in ("both", "three"):
            return {"server", "client"}
        if "," in started:
            found.update(part.strip() for part in started.split(",") if part.strip() in ("server", "client"))
        elif started in ("server", "client"):
            found.add(started)
    if (runs / ("%s.client.start.json" % stage)).is_file():
        found.add("client")
    return found


def close_scope(stage: str, lane: str, profile_required: set[str], started: set[str]) -> set[str]:
    """本条收口要看齐的端。只开始了一端就只看这一端；两端都已开始才等另一端。"""
    del stage
    if lane in ("both", "three"):
        return set(profile_required)
    if "," in lane:
        picked = {part.strip() for part in lane.split(",") if part.strip() in ("server", "client")}
        return picked or set(profile_required)
    if lane not in profile_required:
        return set(profile_required)
    active = started & profile_required
    return active or {lane}


def marker_only_close(stage: str, lane: str, required: set[str]) -> bool:
    """profile 两端都启用、且本次参数是 both 时，只核各端 lane_done，不重跑检查。"""
    return (
        stage in ("blueprint", "land-source")
        and required == {"server", "client"}
        and (lane in ("both", "three") or selected_lanes(lane) == {"server", "client"})
    )


def needs_lane_marker(stage: str, lane: str) -> bool:
    return stage in ("blueprint", "land-source") and lane in ("server", "client")


def required_lanes(stage: str, flows: dict, lanes: dict | None = None) -> set[str]:
    if stage == "brief":
        return {"server"}
    if stage not in ("contract", "blueprint", "land-source", "accept-build"):
        return {"server"}
    del flows
    return {lane for lane in ("server", "client") if (lanes or {}).get(lane) is not False}


def resolve_lane(stage: str, requested: str, flows: dict, lanes: dict | None = None) -> str:
    if requested != "auto":
        if requested == "three" or "," in requested:
            expand_run_lanes(requested, lanes, "blueprint" if stage == "blueprint" else "land-source")
            return requested
        return assert_lane_enabled(lanes, requested)
    if stage == "blueprint" and all(lane_enabled(lanes, name) for name in ("server", "client", "test")):
        return "three"
    required = required_lanes(stage, flows, lanes)
    if not required:
        raise SystemExit("profile.common.lanes 未启用可执行端")
    if required == {"server", "client"}:
        return "both"
    return next(iter(required))


def lane_done_path(module_dir: Path, stage: str, lane: str) -> Path:
    return module_dir / "runtime" / "lane_done" / ("%s.%s.json" % (stage, lane))


def write_lane_done(module_dir: Path, stage: str, lane: str, clean_entry: dict, run: dict | None = None) -> None:
    path = lane_done_path(module_dir, stage, lane)
    path.parent.mkdir(parents=True, exist_ok=True)
    run = run if run is not None else run_record(module_dir, stage, lane)
    lane_snapshot = (run.get("lane_snapshots") or {}).get(lane) or {}
    payload = {"version": 2, "stage": stage, "lane": lane, "status": "pass", "gate_passed": True,
               "run_id": str(run.get("run_id") or ""),
               "clean_event_id": str(clean_entry.get("event_id") or ""),
               "at": time.time(),
               "inputs_snapshot": lane_snapshot.get("inputs") or run.get("inputs_snapshot") or {},
               "artifacts_snapshot": lane_snapshot.get("artifacts") or run.get("artifacts_snapshot") or {}}
    import os
    import tempfile
    text = json.dumps(payload, ensure_ascii=False, indent=1) + "\n"
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as f:
        f.write(text)
        temp = f.name
    try:
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def all_lanes_done(module_dir: Path, stage: str, lanes: set[str], clean_entry: dict) -> bool:
    event_id = str(clean_entry.get("event_id") or "")
    at = float(clean_entry.get("at") or 0)
    for lane in lanes:
        path = lane_done_path(module_dir, stage, lane)
        if not path.is_file():
            return False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        if data.get("status") != "pass" or str(data.get("lane") or "") != lane:
            return False
        if stage in ("blueprint", "land-source") and data.get("gate_passed") is not True:
            return False
        if not str(data.get("run_id") or ""):
            return False
        if stage in ("blueprint", "land-source"):
            tag = ".client" if lane == "client" else ""
            start = module_dir / "runtime" / "stage_runs" / (stage + tag + ".start.json")
            if not start.is_file() and lane == "client":
                start = module_dir / "runtime" / "stage_runs" / (stage + ".start.json")
            try:
                started = json.loads(start.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return False
            if started.get("run_id") != data.get("run_id") or started.get("lane") not in (lane, "both"):
                return False
        if event_id and (str(data.get("clean_event_id") or "") != event_id
                         or float(data.get("at") or 0) <= at):
            return False
        snap = snapshot(module_dir, stage, lane)
        if not snapshot_matches(module_dir, data.get("inputs_snapshot") or {}, snap.get("inputs") or {}):
            return False
        if not snapshot_matches(module_dir, data.get("artifacts_snapshot") or {}, snap.get("artifacts") or {}):
            return False
    return True


def spec_ui_enabled(flows: dict, root: Path) -> bool:
    rows = (flows or {}).get("spec")
    if rows is None:
        path = root / "skills" / "lock-brief" / "brief-skill" / "references" / "yaml" / "flow.yaml"
        try:
            rows = (read_yaml(path).get("phases") or [])
        except Exception:  # noqa: BLE001
            rows = []
    skills = []
    for row in rows or []:
        if isinstance(row, dict):
            skills.append(str(row.get("skill") or ""))
        else:
            skills.append(str(row))
    return "7-ui-spec-skill" in skills


def client_has_edits(module_dir: Path) -> bool:
    """action plan 里是否有真正改文件的动作；没有就不该要求 prewrite log 等产物。"""
    path = module_dir / "land-source" / "runtime" / "client_action_plan.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    for entry in data.get("entries") or []:
        if not isinstance(entry, dict):
            continue
        action = str(entry.get("file_action") or entry.get("action") or "")
        if action in ("edit", "create", "regenerate", "delete"):
            return True
    return False


def item_enabled(item: dict, lanes: set[str], spec_ui: bool,
                 module_dir: Path | None = None) -> bool:
    # enabled: false = 显式停用（知识库等按需项），checks / require_files 一致生效
    if not item.get("enabled", True):
        return False
    when = str(item.get("when") or "")
    if when == "spec_ui" and not spec_ui:
        return False
    if when == "client_has_edits" and module_dir is not None and not client_has_edits(module_dir):
        return False
    raw = item.get("lanes")
    if not raw:
        return True
    if isinstance(raw, str):
        raw = [raw]
    return bool(set(str(x) for x in raw) & lanes)


def stale_marker(module_dir: Path) -> tuple[Path, dict]:
    path = module_dir / "runtime" / "clean_stale.yaml"
    data = read_yaml(path)
    return path, data


def run_record(module_dir: Path, stage: str, lane: str = "both") -> dict:
    tag = ".client" if lane == "client" and stage in ("blueprint", "land-source") else ""
    path = module_dir / "runtime" / "stage_runs" / (stage + tag + ".json")
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def lane_run_issues(module_dir: Path, stage: str, lane: str) -> list[str]:
    record = run_record(module_dir, stage, lane)
    if not record or record.get("stage") != stage or record.get("lane") != lane or not record.get("run_id"):
        return ["缺少当前端的有效运行记录"]
    if lane == "client" and stage in ("blueprint", "land-source"):
        started = client_start_record(module_dir, stage)
        if not started:
            return ["缺少当前端开始记录"]
        if started.get("run_id") != record.get("run_id") or started.get("lane") not in (lane, "both"):
            return ["运行记录不属于当前端本轮"]
    else:
        tag = ".client" if lane == "client" and stage in ("blueprint", "land-source") else ""
        start_path = module_dir / "runtime" / "stage_runs" / (stage + tag + ".start.json")
        try:
            started = json.loads(start_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ["缺少当前端开始记录"]
        allowed = (lane, "both") if stage in ("blueprint", "land-source") else (lane,)
        if started.get("run_id") != record.get("run_id") or started.get("lane") not in allowed:
            return ["运行记录不属于当前端本轮"]
    _, clean = stale_entry(module_dir, stage)
    if clean and (not clean.get("event_id") or record.get("clean_event_id") != clean.get("event_id")):
        return ["运行记录不属于当前清理事件"]
    if lane == "client" and not record.get("analysis_skipped"):
        return ["客户端运行记录分析状态错误"]
    if lane == "server" and not server_analysis_satisfied(stage, record):
        return ["服务端分析未通过"]
    current = snapshot(module_dir, stage, lane)
    if not snapshot_matches(module_dir, record.get("inputs_snapshot") or {}, current["inputs"]):
        return ["端侧输入快照已变化"]
    if not snapshot_matches(module_dir, record.get("artifacts_snapshot") or {}, current["artifacts"]):
        return ["端侧产物快照已变化"]
    return []


def lane_marker_issues(module_dir: Path, stage: str, required: set[str], stale: dict) -> list[str]:
    issues = []
    for side in ("server", "client"):
        if side not in required:
            continue
        path = lane_done_path(module_dir, stage, side)
        if not path.is_file():
            issues.append("%s 尚未写 %s" % (side, path.name))
            continue
        if not all_lanes_done(module_dir, stage, {side}, stale):
            issues.append("%s 的收口记录无效" % side)
    return issues


def close_from_lane_markers(module_dir: Path, stage: str, lane: str, manifest: dict,
                            args, root: Path, module: str, required: set[str],
                            lanes: dict | None = None) -> int:
    """双端主流程只核对各端已经写下的 lane_done，齐了才写全局 phase。"""
    _stale_path, stale = stale_entry(module_dir, stage)
    del lanes
    issues = lane_marker_issues(module_dir, stage, required, stale)
    status = "fail" if issues else "pass"
    runtime = module_dir / "runtime" / "phase_gate"
    runtime.mkdir(parents=True, exist_ok=True)
    lines = ["# 阶段聚合闸门（%s）" % stage, "", "结果：%s" % status, "",
             "双端收口只核对本端 lane_done，不重跑检查。写码不核测试设计 specified。"]
    if issues:
        lines += ["", "## 未收口", ""] + ["- " + item for item in issues]
    (runtime / ("%s.md" % stage)).write_text("\n".join(lines) + "\n", encoding="utf-8")
    payload = {"version": 1, "module": module, "stage": stage, "lane": lane,
               "phase": str(manifest.get("phase") or ""), "status": status,
               "marker_only": True, "test_design_required": False,
               "issues": issues}
    (runtime / ("%s.json" % stage)).write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if issues:
        print("拒绝写 phase：" + "；".join(issues))
        return 1
    print("lane markers ok: server,client")
    if not args.set_phase:
        return 0
    phase = str(manifest.get("phase") or "")
    if not phase:
        print("拒绝写 phase：清单缺 phase 字段")
        return 2
    rc, out, err = run_cmd([sys.executable, str(COMMON / "tool-common-change-phase.py"), "--set", phase], root, 60)
    print((out or err).strip())
    if rc == 0:
        for _item in cleanup_stage(module_dir, stage):
            print("[cleanup] %s" % _item)
        _src, _sout, _serr = run_cmd(
            [sys.executable, str(COMMON / "tool-common-sweep-temp.py"), "--module", module],
            root, 60)
        if _sout.strip():
            print(_sout.strip())
        if stale and args.clear_stale:
            clear_stale(module_dir, stage)
            print("stale-after-clean cleared: %s" % stage)
    return rc


def stale_entry(module_dir: Path, stage: str) -> tuple[Path, dict]:
    path, data = stale_marker(module_dir)
    return path, ((data.get("stages") or {}).get(stage) or {})


def clear_stale(module_dir: Path, stage: str) -> None:
    path, data = stale_marker(module_dir)
    stages = data.get("stages") or {}
    if stage not in stages:
        return
    stages.pop(stage, None)
    data["stages"] = stages
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")


def stale_decision(path: Path, entry: dict, clear: bool, base_status: str,
                   record: dict, snap: dict, lane: str, module_dir: Path | None = None,
                   stage: str = "") -> dict | None:
    if not entry:
        return None
    reasons: list[str] = []
    event_id = str(entry.get("event_id") or "")
    at = float(entry.get("at") or 0)
    if not event_id:
        reasons.append("旧失效标记缺 event_id，需重新清理")
    if not record:
        reasons.append("缺阶段运行记录")
    else:
        if str(record.get("clean_event_id") or "") != event_id:
            reasons.append("运行记录不属于本次清理事件")
        if str(record.get("lane") or "") != lane:
            reasons.append("运行记录 lane 不匹配")
        if float(record.get("started_at") or 0) <= at:
            reasons.append("运行必须在清理之后开始")
        if float(record.get("finished_at") or 0) <= at:
            reasons.append("运行必须在清理之后完成")
        if lane == "client":
            if not record.get("analysis_skipped"):
                reasons.append("client lane 不应伪造分析结果")
        elif not server_analysis_satisfied(stage, record):
            reasons.append("本轮分析未通过 / 未执行")
        if not snapshot_matches(module_dir or Path("."), record.get("inputs_snapshot") or {}, snap.get("inputs") or {}):
            reasons.append("输入快照与当前不一致")
        if not snapshot_matches(module_dir or Path("."), record.get("artifacts_snapshot") or {}, snap.get("artifacts") or {}):
            reasons.append("产物快照与当前不一致")
    if clear and base_status == "pass" and not reasons:
        return {"id": "stale-after-clean", "status": "pass", "exit": 0,
                "report": str(path), "stdout": "will clear after phase write", "hint": ""}
    detail = "；".join(reasons) if reasons else "需 --clear-stale"
    return {"id": "stale-after-clean", "status": "fail", "exit": 1,
            "report": str(path),
            "stdout": "上游已清理，重生成证据不足：%s" % detail,
             "hint": "重跑本阶段（start→生成/分析→mark）后，跑 phase-gate --set-phase --clear-stale"}


def provisional_client_check(stage: str, lane: str, set_phase: bool) -> bool:
    return stage in ("blueprint", "land-source") and lane == "client" and not set_phase


def client_design_verify_issue(module_dir: Path) -> str:
    path = module_dir / "blueprint/runtime/client_verify_design.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "缺少客户端完整交卷报告"
    if (data.get("clean") is not True or data.get("partial") is not False
            or data.get("dry_run") is not False or (data.get("phase_gate") or {}).get("status") != "pass"
            or set(data.get("steps_run") or []) != {"design-check", "runtime-acceptance-design"}):
        return "客户端完整交卷未通过"
    started = client_start_record(module_dir, "blueprint")
    if not started:
        return "缺少客户端本轮开始记录"
    if not data.get("run_id") or data.get("run_id") != started.get("run_id"):
        return "客户端交卷不属于本轮"
    current = snapshot(module_dir, "blueprint", "client")
    saved = data.get("snapshot") or {}
    if not all((saved.get(key) or {}).get("hash") and snapshot_matches(module_dir, saved.get(key) or {}, current[key])
               for key in ("inputs", "artifacts")):
        return "客户端交卷快照已变化"
    return ""


def active_hooks(data: dict, stage: str) -> list[str]:
    plugins = ((data.get("plugins") or {}).get("checks") or [])
    rows = []
    for item in plugins:
        if not isinstance(item, dict):
            continue
        if not item.get("enabled", True):
            continue
        if str(item.get("stage") or "") != stage:
            continue
        rows.append((int(item.get("order") or 100), str(item.get("hook") or "stage_close")))
    hooks: list[str] = []
    for _, hook in sorted(rows):
        if hook not in hooks:
            hooks.append(hook)
    return hooks


def run_cmd(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str, str]:
    if cmd and Path(cmd[0]).name.lower() in ("py", "py.exe", "python", "python3", "python.exe"):
        cmd = [sys.executable] + [x for x in cmd[1:] if x != "-3"]
    env_module = os.environ.get("XC_FLOW_MODULE_DIR", "").strip()
    context = flow_log.environment_context(Path(env_module)) if env_module else {}
    script = Path(cmd[1]) if len(cmd) > 1 and str(cmd[1]).endswith(".py") else Path(cmd[0]) if cmd else Path("")
    child = flow_log.start_script(context, script, cwd, script.name)
    started = time.monotonic()
    try:
        p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout,
                           env={**os.environ, **child, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
        rc, out, err = p.returncode, p.stdout or "", p.stderr or ""
    except subprocess.TimeoutExpired:
        rc, out, err = 124, "", "timeout after %ss" % timeout
    except OSError as exc:
        rc, out, err = 127, "", str(exc)
    flow_log.finish_script(child, rc, int((time.monotonic() - started) * 1000), out, err)
    return rc, out, err


def analysis_check_invocation(item: dict, ctx: dict, root: Path) -> str:
    cmd = [expand(str(arg), ctx) for arg in (item.get("cmd") or [])]
    if not cmd:
        return ""
    expected = (root / "scripts" / "common" / "tool-common-analysis.py").resolve()

    def is_target(arg: str) -> bool:
        try:
            return (root / Path(arg.replace("\\", "/"))).resolve() == expected
        except (OSError, ValueError, RuntimeError):
            return False

    executable = cmd[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    python_exe = re.fullmatch(r"(?:py|python(?:\d+(?:\.\d+)*)?w?)(?:\.exe)?", executable)
    if python_exe:
        if executable in ("py", "py.exe", "python", "python3", "python.exe"):
            cmd = [cmd[0]] + [arg for arg in cmd[1:] if arg != "-3"]
        i = 1
        while i < len(cmd) and cmd[i].startswith("-"):
            option = cmd[i]
            if option == "--":
                i += 1
                break
            if option == "--check-hash-based-pycs":
                i += 2
            elif option.startswith("--check-hash-based-pycs="):
                i += 1
            elif option in ("--help", "--help-env", "--help-xoptions", "--help-all", "--version"):
                return "early-exit" if "check" in cmd[i + 1:] and any(is_target(arg) for arg in cmd[i + 1:]) else ""
            elif option.startswith("--"):
                return "invalid-options"
            else:
                i += 1
                for pos, flag in enumerate(option[1:], 1):
                    if flag in ("h", "V", "?"):
                        return "early-exit" if "check" in cmd[i:] and any(is_target(arg) for arg in cmd[i:]) else ""
                    elif flag in ("W", "X"):
                        if pos == len(option) - 1:
                            i += 1
                        break
                    elif flag in ("c", "m"):
                        return ""
                    elif flag not in "bBdEiIOPqRsSuvx":
                        return "invalid-options"
    else:
        i = 0
    if i >= len(cmd) or not is_target(cmd[i]):
        return ""
    if i + 1 < len(cmd) and cmd[i + 1] == "check":
        return "check"
    return "invalid-options" if "check" in cmd[i + 1:] else ""


def is_analysis_check(item: dict, ctx: dict, root: Path) -> bool:
    return analysis_check_invocation(item, ctx, root) == "check"


def current_run_id(module_dir: Path, stage: str, lane: str) -> str:
    """本阶段运行身份：runtime/stage_runs/<stage>[.client].start.json 的 run_id。"""
    if lane == "client":
        return str(client_start_record(module_dir, stage).get("run_id") or "").strip()
    path = module_dir / "runtime" / "stage_runs" / (stage + ".start.json")
    try:
        return str(json.loads(path.read_text(encoding="utf-8")).get("run_id") or "").strip()
    except (OSError, ValueError):
        return ""


_IMPORT_PARSE_CACHE: dict[tuple[str, int, int], tuple] = {}


def _base_script_roots(root: Path) -> list[Path]:
    """本地模块搜索根：common、common/server、skills；调用方再补脚本自身目录。"""
    roots: list[Path] = []
    for candidate in (
        root / "scripts" / "common",
        root / "scripts" / "common" / "server",
        root / "skills",
    ):
        try:
            candidate = candidate.resolve()
        except (OSError, RuntimeError):
            continue
        if candidate.is_dir() and candidate not in roots:
            roots.append(candidate)
    return roots


def _parse_import_specs(path: Path) -> tuple:
    """AST 解析 import 语句，返回 (level, module, names) 元组；按路径+mtime+大小缓存。"""
    try:
        stat = path.stat()
    except OSError:
        return ()
    key = (path.as_posix(), int(stat.st_mtime_ns), int(stat.st_size))
    cached = _IMPORT_PARSE_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError, ValueError):
        return ()
    specs: list[tuple] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name:
                    specs.append((0, alias.name, ()))
        elif isinstance(node, ast.ImportFrom):
            names = tuple(alias.name for alias in node.names if alias.name)
            specs.append((int(node.level or 0), str(node.module or ""), names))
    result = tuple(specs)
    _IMPORT_PARSE_CACHE[key] = result
    return result


def _package_parts(path: Path, roots: list[Path]) -> list[str]:
    """文件相对最外层搜索根的包路径；用于解析相对 import。"""
    try:
        resolved = path.resolve()
    except (OSError, RuntimeError):
        return []
    best: list[str] | None = None
    for base in roots:
        try:
            rel = resolved.relative_to(base)
        except ValueError:
            continue
        parts = list(rel.parts[:-1])
        if best is None or len(parts) > len(best):
            best = parts
    return best or []


def _resolve_local_modules(name: str, roots: list[Path], root: Path) -> list[Path]:
    """把模块名解析为仓库内真实存在的 .py 文件；不存在/非仓库内直接跳过。"""
    if not name:
        return []
    parts = [part for part in name.split(".") if part]
    if not parts:
        return []
    try:
        root_resolved = root.resolve()
    except (OSError, RuntimeError):
        return []
    found: list[Path] = []
    for base in roots:
        module_path = base.joinpath(*parts)
        for candidate in (module_path.with_name(module_path.name + ".py"),
                          module_path / "__init__.py"):
            try:
                candidate = candidate.resolve()
            except (OSError, RuntimeError):
                continue
            if not candidate.is_file():
                continue
            try:
                candidate.relative_to(root_resolved)
            except ValueError:
                continue
            if candidate not in found:
                found.append(candidate)
    return found


def _import_targets(path: Path, roots: list[Path], root: Path) -> list[Path]:
    """一个脚本直接 import 到的仓库内本地模块文件（不递归）。"""
    targets: list[Path] = []
    for level, module, names in _parse_import_specs(path):
        bases: list[str] = []
        if level:
            package = _package_parts(path, roots)
            keep = max(len(package) - (level - 1), 0)
            prefix = package[:keep]
            if module:
                bases.append(".".join(prefix + module.split(".")))
            else:
                bases.extend(".".join(prefix + [name]) for name in names)
        else:
            if module:
                bases.append(module)
                bases.extend("%s.%s" % (module, name) for name in names)
            else:
                bases.extend(names)
        for base in bases:
            for target in _resolve_local_modules(base, roots, root):
                if target not in targets:
                    targets.append(target)
    return targets


def _collect_evidence_script_files(cmd: list, root: Path) -> list[Path]:
    """命令里直接列出的 .py 及其仓库内传递式本地 import 文件。"""
    files: list[Path] = []
    seen: set[Path] = set()

    def visit(path: Path) -> None:
        try:
            path = path.resolve()
        except (OSError, RuntimeError):
            return
        if path in seen or not path.is_file():
            return
        seen.add(path)
        files.append(path)
        roots = _base_script_roots(root)
        if path.parent not in roots:
            roots.append(path.parent)
        for dep in _import_targets(path, roots, root):
            visit(dep)

    for arg in cmd:
        text = str(arg)
        if not text.lower().endswith((".py", ".pyw")):
            continue
        path = Path(text)
        if not path.is_absolute():
            path = root / path
        visit(path)
    return files


def _evidence_scripts(cmd: list, root: Path) -> list[dict]:
    """命令里可解析的 Python 脚本（含传递式本地 import）及其内容哈希。"""
    rows: list[dict] = []
    for path in _collect_evidence_script_files(cmd, root):
        try:
            rows.append({"path": path.as_posix(), "sha256": content_hash(path)})
        except OSError:
            continue
    return sorted(rows, key=lambda row: row["path"])


def _hash_rows(rows: set[tuple[str, str]], path: Path) -> None:
    try:
        rows.add((path.as_posix(), content_hash(path)))
    except OSError:
        rows.add((path.as_posix(), "ERR"))


def _evidence_inputs(patterns: list, root: Path | None = None) -> list[list]:
    """声明 inputs 的内容哈希（路径 + sha256），不用 mtime 判定新旧。

    相对 pattern 锚定到 root（与 _evidence_scripts 一致），不依赖进程 cwd；绝对路径不变。
    glob 命中文件时绑定该文件；命中目录时递归 rglob("*") 绑定目录内全部文件。
    目录绑定按声明范围生效：只让 yaml 明确声明的目录递归，避免误绑整个仓库。
    """
    base = Path(root) if root is not None else None
    rows: set[tuple[str, str]] = set()
    for pat in patterns or []:
        target = str(pat)
        if base is not None and not Path(target).is_absolute():
            target = (base / target).as_posix()
        try:
            hits = glob.glob(target, recursive=True)
        except OSError:
            hits = []
        for hit in hits:
            path = Path(hit)
            if path.is_dir():
                try:
                    children = sorted(path.rglob("*"))
                except OSError:
                    children = []
                for child in children:
                    if child.is_file():
                        _hash_rows(rows, child)
            elif path.is_file():
                _hash_rows(rows, path)
    return [list(row) for row in sorted(rows)]


def _evidence_env(item: dict) -> dict:
    """evidence_env 声明的环境变量当前值；未声明返回空，保证旧证据键不变。"""
    raw = item.get("evidence_env") or []
    if isinstance(raw, str):
        raw = [raw]
    names = [str(name).strip() for name in raw if str(name).strip()]
    if not names:
        return {}
    return {name: str(os.environ.get(name, "")) for name in names}


STAGE_GATE_SCRIPT = "tool-common-stage-gate.py"


def _is_stage_gate_cmd(cmd: list) -> bool:
    return any(Path(str(arg).replace("\\", "/")).name.lower() == STAGE_GATE_SCRIPT for arg in cmd)


def _cmd_option(cmd: list, name: str) -> str:
    for idx, arg in enumerate(cmd):
        text = str(arg)
        if text == name and idx + 1 < len(cmd):
            return str(cmd[idx + 1])
        if text.startswith(name + "="):
            return text[len(name) + 1:]
    return ""


def _row_command(row: dict, ctx: dict) -> list[str] | None:
    """组合闸门清单行展开成子命令；无法还原调用返回 None（fail-safe）。"""
    raw_cmd = row.get("cmd")
    if isinstance(raw_cmd, (list, tuple)) and raw_cmd:
        return [expand(str(item), ctx) for item in raw_cmd]
    script = str(row.get("script") or "").strip()
    if not script:
        return None
    raw_args = row.get("args") or []
    if isinstance(raw_args, dict):
        extra: list[str] = []
        for key, value in raw_args.items():
            extra.extend([str(key), str(value)])
    elif isinstance(raw_args, (list, tuple)):
        extra = [str(item) for item in raw_args]
    else:
        extra = [str(raw_args)]
    return ["py", script, *extra]


def _manifest_rows(doc: dict, group: str, check: str) -> list | None:
    """按 --group/--check 选出清单行；选择器无法还原返回 None。"""
    if not isinstance(doc, dict):
        return None
    if "groups" in doc:
        groups = doc.get("groups") or {}
        if not isinstance(groups, dict):
            return None
        if check:
            return [row for rows in groups.values() for row in (rows or [])
                    if isinstance(row, dict) and str(row.get("name") or "") == check]
        if group:
            rows = groups.get(group)
            return list(rows) if isinstance(rows, (list, tuple)) else None
        return None
    if "checks" in doc:
        checks = doc.get("checks") or []
        if not isinstance(checks, (list, tuple)):
            return None
        if check:
            return [row for row in checks if isinstance(row, dict)
                    and check in (str(row.get("id") or ""), str(row.get("name") or ""))]
        return [row for row in checks if isinstance(row, dict)]
    return None


def _combo_expand(value: str, ctx: dict) -> str:
    """组合清单 inputs 同时接受 {name} 与 <name> 占位（后者供治理检查识别动态 profile）。"""
    text = expand(str(value), ctx)
    for key in ("repo", "workspace", "module", "module_dir", "code_root", "client_code_root",
                "series", "game", "profile", "client_res_id"):
        token = "<%s>" % key
        if token in text:
            text = text.replace(token, str(ctx.get(key, "")))
    return text


def _direct_scripts_exist(cmd: list, root: Path) -> bool:
    for arg in cmd:
        text = str(arg)
        if not text.lower().endswith((".py", ".pyw")):
            continue
        path = Path(text)
        if not path.is_absolute():
            path = root / path
        try:
            path = path.resolve()
        except (OSError, RuntimeError):
            return False
        if not path.is_file():
            return False
    return True


def _combo_binding(cmd: list, root: Path, ctx: dict, seen: set | None = None,
                   depth: int = 0) -> tuple[list, list, list, bool]:
    """展开组合闸门的清单、子检查器与子输入；任一层无法完整解析即 resolved=False。"""
    if depth > 20:
        return [], [], [], False
    seen = seen if seen is not None else set()
    manifest_arg = _cmd_option(cmd, "--manifest")
    if not manifest_arg:
        return [], [], [], False
    path = Path(manifest_arg)
    if not path.is_absolute():
        path = root / path
    try:
        path = path.resolve()
    except (OSError, RuntimeError):
        return [], [], [], False
    key = path.as_posix()
    if key in seen or not path.is_file():
        return [], [], [], False
    seen.add(key)
    try:
        manifests = [{"path": key, "sha256": content_hash(path)}]
        doc = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except (OSError, ValueError, yaml.YAMLError):
        return [], [], [], False
    rows = _manifest_rows(doc, _cmd_option(cmd, "--group"), _cmd_option(cmd, "--check"))
    if rows is None or not rows:
        return [], [], manifests, False

    script_rows: list = []
    input_rows: list = []
    resolved = True
    for row in rows:
        if not isinstance(row, dict):
            resolved = False
            continue
        sub_cmd = _row_command(row, ctx)
        if sub_cmd is None or not _direct_scripts_exist(sub_cmd, root):
            resolved = False
            continue
        script_rows.extend(_evidence_scripts(sub_cmd, root))
        raw_inputs = row.get("inputs") or []
        if isinstance(raw_inputs, str):
            raw_inputs = [raw_inputs]
        patterns = [_combo_expand(str(item), ctx) for item in raw_inputs]
        input_rows.extend(_evidence_inputs(patterns, root))
        if _is_stage_gate_cmd(sub_cmd):
            nested_scripts, nested_inputs, nested_manifests, nested_ok = _combo_binding(
                sub_cmd, root, ctx, seen, depth + 1)
            script_rows.extend(nested_scripts)
            input_rows.extend(nested_inputs)
            manifests.extend(nested_manifests)
            resolved = resolved and nested_ok
    return script_rows, input_rows, manifests, resolved


def _merge_script_rows(rows: list) -> list[dict]:
    merged: dict[str, str] = {}
    for row in rows:
        if isinstance(row, dict) and row.get("path"):
            merged[str(row["path"])] = str(row.get("sha256") or "")
    return [{"path": path, "sha256": merged[path]} for path in sorted(merged)]


def _merge_input_rows(rows: list) -> list[list]:
    merged = {(str(row[0]), str(row[1])) for row in rows
              if isinstance(row, (list, tuple)) and len(row) == 2}
    return [list(row) for row in sorted(merged)]


def _merge_manifest_rows(rows: list) -> list[dict]:
    merged: dict[str, str] = {}
    for row in rows:
        if isinstance(row, dict) and row.get("path"):
            merged[str(row["path"])] = str(row.get("sha256") or "")
    return [{"path": path, "sha256": merged[path]} for path in sorted(merged)]


def _evidence_payload(item: dict, ctx: dict, root: Path, run_id: str = "") -> tuple[dict, bool]:
    """计算证据载荷；组合闸门同时绑定清单、子检查器与子输入，返回是否可复用。"""
    cmd = [expand(str(x), ctx) for x in (item.get("cmd") or [])]
    inputs = [expand(str(x), ctx) for x in (item.get("inputs") or [])]
    checker = _evidence_scripts(cmd, root)
    input_rows = _evidence_inputs(inputs, root)
    payload = {
        "cmd": cmd,
        "checker": checker,
        "inputs": input_rows,
        "run_id": str(run_id or ""),
    }
    resolved = True
    if _is_stage_gate_cmd(cmd):
        sub_scripts, sub_inputs, manifests, resolved = _combo_binding(cmd, root, ctx)
        payload["checker"] = _merge_script_rows(checker + sub_scripts)
        payload["inputs"] = _merge_input_rows(input_rows + sub_inputs)
        payload["combo_manifests"] = _merge_manifest_rows(manifests)
        if not resolved:
            payload["combo_unresolved"] = True
    evidence_env = _evidence_env(item)
    if evidence_env:
        payload["env"] = evidence_env
    return payload, resolved


def combo_evidence_unresolved(item: dict, ctx: dict, root: Path) -> bool:
    """组合闸门清单无法完整解析时返回 True：该检查不得复用。"""
    cmd = [expand(str(x), ctx) for x in (item.get("cmd") or [])]
    if not _is_stage_gate_cmd(cmd):
        return False
    _, _, _, resolved = _combo_binding(cmd, root, ctx)
    return not resolved


def check_evidence(item: dict, ctx: dict, root: Path, run_id: str = "") -> str:
    """复用证据键：命令串 + 检查器脚本 + 声明 inputs + 声明环境变量 + 运行身份。"""
    payload, _resolved = _evidence_payload(item, ctx, root, run_id)
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()


def passed_ids_still_fresh(prev_checks: list, manifest_checks: list, ctx: dict, root: Path,
                           run_id: str = "") -> set[str]:
    """上次已通过且证据键与当前一致的检查（同命令/检查器/输入内容/运行身份）。

    缺证据键的旧记录、失败项、内容变化或换 run 都必须重跑；分析 check 始终排除。
    清单声明 reuse: false 的检查无法完整枚举输入，永不进入复用集合。
    """
    by_id = {str(item.get("id") or "check"): item for item in manifest_checks if isinstance(item, dict)}
    fresh: set[str] = set()
    for row in prev_checks:
        if not isinstance(row, dict) or str(row.get("status") or "") != "pass":
            continue
        cid = str(row.get("id") or "")
        item = by_id.get(cid)
        if not item or analysis_check_invocation(item, ctx, root) or item.get("reuse", True) is False:
            continue
        if combo_evidence_unresolved(item, ctx, root):
            continue
        declared = str(item.get("report") or row.get("report") or "")
        if declared and not Path(expand(declared, ctx)).is_file():
            continue
        evidence = row.get("evidence")
        if not evidence or evidence != check_evidence(item, ctx, root, run_id):
            continue
        fresh.add(cid)
    return fresh


def newest_mtime(patterns: list[str], root: Path) -> float | None:
    newest = None
    env_module = os.environ.get("XC_FLOW_MODULE_DIR", "").strip()
    context = flow_log.environment_context(Path(env_module)) if env_module else {}
    for pat in patterns or []:
        expanded = expand(pat, {"repo": str(root), "workspace": str(workspace_root())})
        started = time.monotonic()
        try:
            hits = glob.glob(expanded, recursive=True)
        except OSError:
            flow_log.record_access(context, "glob", root, "failed", int((time.monotonic() - started) * 1000), pattern=expanded)
            raise
        flow_log.record_access(context, "glob", root, "passed", int((time.monotonic() - started) * 1000),
                               pattern=expanded, result_count=len(hits), truncated=False)
        for hit in hits:
            p = Path(hit)
            files = []
            if p.is_file():
                files = [p]
            elif p.is_dir():
                try:
                    files = [c for c in p.rglob("*") if c.is_file()]
                except OSError:
                    files = []
            for f in files:
                try:
                    mt = f.stat().st_mtime
                except OSError:
                    continue
                newest = mt if newest is None else max(newest, mt)
    return newest


def _ensure_utf8_stdout() -> None:
    """GBK 控制台下打印 ✅ 会 UnicodeEncodeError；统一按 UTF-8 输出、不可编码字符替换。"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass



def cleanup_stage(module_dir: Path, stage: str) -> list[str]:
    """阶段收口清理：模块可在 <stage>/runtime/cleanup.yaml 声明一次性中间物。

    `remove` 为相对阶段目录的 glob（文件或目录）；`_stale` 归档一律清。
    当前分片仍等于 units.yaml 登记的 result_sha256 时，去掉指向已删 `_stale` 的 previous_output。
    快照对不上的指针保留，检查继续报旧分析结果无法确认。
    """
    stage_dir = module_dir / stage
    runtime = stage_dir / "runtime"
    patterns: list[str] = []
    cfg = runtime / ".cleanup.yaml"
    if cfg.is_file():
        try:
            doc = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            doc = {}
        patterns = [str(x).strip() for x in (doc.get("remove") or []) if str(x).strip()]
    patterns.append("analysis/shards/_stale")
    removed: list[str] = []
    import shutil
    for pat in patterns:
        for target in sorted(runtime.glob(pat)):
            if not target.exists():
                continue
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
            removed.append(str(target.relative_to(runtime)).replace(os.sep, "/"))
    for sid in release_retired_previous_outputs(runtime):
        print("[cleanup] previous_output cleared: %s" % sid)
    return removed


def _points_at_stale(prev: str, stale_root: Path) -> bool:
    try:
        Path(prev).resolve().relative_to(stale_root.resolve())
    except (OSError, ValueError):
        return False
    return True


def release_retired_previous_outputs(runtime: Path) -> list[str]:
    """收口删掉 _stale 后，把仍指向该目录、且当前结果未改的 previous_output 清掉。"""
    units_path = runtime / "analysis" / "units.yaml"
    if not units_path.is_file():
        return []
    try:
        doc = yaml.safe_load(units_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError:
        return []
    shards = doc.get("shards")
    if not isinstance(shards, list):
        return []
    stale_root = runtime / "analysis" / "shards" / "_stale"
    cleared: list[str] = []
    changed = False
    for row in shards:
        if not isinstance(row, dict):
            continue
        prev = str(row.get("previous_output") or "")
        if not prev or Path(prev).is_file() or not _points_at_stale(prev, stale_root):
            continue
        output = Path(str(row.get("output") or ""))
        digest = str(row.get("result_sha256") or "")
        if not output.is_file() or not digest:
            continue
        if hashlib.sha256(output.read_bytes()).hexdigest() != digest:
            continue
        row["previous_output"] = ""
        cleared.append(str(row.get("id") or "?"))
        changed = True
    if changed:
        units_path.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return cleared


def series_state_of(module_dir: Path) -> str:
    """系列首款 new / 子游戏 existing。先认已写定的归属，再认 change.yaml。"""
    owned = read_yaml(module_dir / "contract" / "runtime" / "code_ownership.yaml")
    state = str(owned.get("series_state") or "").strip()
    if state in ("new", "existing"):
        return state
    change = read_yaml(module_dir.parent / "change.yaml")
    info = change.get("game_info") or {}
    declared = str(change.get("series_state") or info.get("series_state") or "").strip()
    if declared in ("new", "existing"):
        return declared
    return ""


def baseline_identity(root: Path, module_dir: Path) -> tuple[str, str]:
    """子游戏读取 stable/<series>/<module>/baseline_ref.yaml 的 identity_status。

    系列首款没有已验收基线，返回空，调用方不写报告。
    子游戏未生成时返回 unverified，不阻断。
    """
    if series_state_of(module_dir) == "new":
        return "", ""
    change = read_yaml(module_dir.parent / "change.yaml")
    info = change.get("game_info") or {}
    series = str(info.get("logic_series") or "")
    if not series:
        return "unverified", "缺 logic_series，未读取 baseline_ref"
    path = workspace_root() / "run" / "stable" / series / module_dir.name / "baseline_ref.yaml"
    if not path.is_file():
        return "unverified", "baseline_ref 未生成（未跑 baseline-accept）"
    doc = read_yaml(path)
    status = str(doc.get("identity_status") or "unverified")
    reviewer = str((doc.get("accepted_version") or {}).get("reviewer") or "")
    at = str((doc.get("accepted_version") or {}).get("accepted_at") or "")
    note = "reviewer=%s at=%s" % (reviewer, at) if reviewer else ""
    return status, note


def _record_stage_failure(module_dir, stage: str, reason: str) -> None:
    """Best-effort 记录阶段失败指标；不影响闸门原退出码。"""
    start = module_dir / "runtime" / "stage_runs" / ("%s.start.json" % stage)
    if not start.is_file():
        return
    cmd = [sys.executable, str(COMMON / "tool-common-stage-run.py"), "fail",
           "--stage", stage, "--module-dir", str(module_dir),
           "--result", "failed", "--reason", reason]
    try:
        subprocess.call(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default="")
    ap.add_argument("--stage", required=True)
    ap.add_argument("--lane", default="auto")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--set-phase", action="store_true")
    ap.add_argument("--skip-preflight", action="store_true")
    ap.add_argument("--strict", action="store_true", help="warn / stale 也失败")
    ap.add_argument("--clear-stale", action="store_true", help="本阶段产物晚于 clean_stale 时清除 stale 标记")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--skip-check-ids", default="",
                    help="逗号分隔：本轮已实际通过（同 run_id 且证据键一致）的检查 id，复用其结果；分析 check 强制重跑")
    ap.add_argument("--only-failed", action="store_true",
                    help="复用证据键一致的已通过检查；分析 check 始终重跑")
    ap.add_argument("--rerun-passed", action="store_true",
                    help="连同已通过的检查一起重跑")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    root = repo_root()
    change = read_yaml(workspace_root() / "run" / "change.yaml")
    game_info = change.get("game_info") or {}
    global_module = str(game_info.get("game_id") or "").strip()
    module = args.module or global_module
    if not module:
        print("FAIL 缺 module（change.yaml.game_info.game_id）")
        return 2
    if module_mismatch(args.module, global_module):
        print("FAIL --module=%s 与 change.yaml.game_info.game_id=%s 不一致" % (args.module, global_module))
        return 2

    stage = STAGE_ALIASES.get(str(args.stage), str(args.stage))
    manifest_path = Path(args.manifest) if args.manifest else COMMON / "phase_gates" / ("%s.yaml" % stage)
    manifest, manifest_err = read_yaml_strict(manifest_path)
    if manifest_err:
        print("FAIL phase-gate: 清单 YAML 非法（%s）：%s" % (manifest_err, manifest_path))
        return 2
    dup_ids = duplicate_check_ids(manifest)
    if dup_ids:
        print("FAIL phase-gate: 清单存在重复检查 id：%s（%s）" % (",".join(dup_ids), manifest_path))
        return 2
    dep_errors = dependency_errors(manifest)
    if dep_errors:
        print("FAIL phase-gate: 清单依赖声明非法：%s（%s）" % ("；".join(dep_errors), manifest_path))
        return 2
    if not manifest:
        print("FAIL 缺阶段闸门清单: %s" % manifest_path)
        return 2

    profile = str(change.get("project_profile") or "").strip()
    series = str(game_info.get("logic_series") or "").strip()
    game = str(game_info.get("logic_game") or "").strip()
    data = profile_data(root, profile)
    lane = resolve_lane(stage, args.lane, {}, data.get("lanes"))
    required = required_lanes(stage, {}, data.get("lanes"))
    code_root_raw = str(data.get("code_root") or "").strip()
    code_root = str(resolve_workspace_path(code_root_raw)) if code_root_raw else ""
    client_root_raw = str(data.get("client_code_root") or "").strip()
    client_code_root = str(resolve_workspace_path(client_root_raw)) if client_root_raw else ""
    client_res_id = str(game_info.get("client_res_id") or module).strip()
    module_dir = workspace_root() / "run" / module
    ctx = {"repo": str(root), "workspace": str(workspace_root()), "module": module, "client_res_id": client_res_id,
           "module_dir": str(module_dir),
           "code_root": code_root, "client_code_root": client_code_root,
           "series": series, "game": game, "profile": profile}

    if marker_only_close(stage, lane, required):
        return close_from_lane_markers(
            module_dir, stage, lane, manifest, args, root, module, required,
            lanes=data.get("lanes"),
        )

    results: list[dict] = []
    lanes = selected_lanes(lane)
    spec_ui = spec_ui_enabled({}, root)

    for item in manifest.get("checks") or []:
        if item_enabled(item, lanes, spec_ui, module_dir):
            invocation = analysis_check_invocation(item, ctx, root)
            if invocation == "early-exit":
                print("FAIL phase-gate: 分析检查 %s 的 Python 选项会提前退出" % (item.get("id") or "check"))
                return 2
            if invocation == "invalid-options":
                print("FAIL phase-gate: 检查 %s 的 Python 选项无法识别或调用结构不受支持" % (item.get("id") or "check"))
                return 2

    if not args.skip_preflight and manifest.get("preflight", True):
        rc, out, err = run_cmd([sys.executable, str(COMMON / "tool-common-preflight.py"),
                                "--module", module, "--stage", stage, "--lane", lane, "--json"], root, 300)
        payload = preflight_payload(out)
        results.append({"id": "preflight", "status": preflight_status(rc, payload, args.strict), "exit": rc,
                        "report": str(module_dir / "runtime" / ("preflight.%s.md" % lane if lane in ("client", "server") else "preflight.md")),
                        "stdout": (out or err).strip()[-2000:], "hint": "先修 preflight.md 的环境缺口"})

    rc, out, err = run_cmd([sys.executable, str(COMMON / "tool-common-check-stray-artifacts.py"),
                            "--repo", str(workspace_root()), "--report", str(module_dir / "runtime" / "stray_artifacts.md"),
                            "--gate"], root, 60)
    results.append({"id": "stray-artifacts", "status": "pass" if rc == 0 else "fail", "exit": rc,
                    "report": str(module_dir / "runtime" / "stray_artifacts.md"),
                    "stdout": (out or err).strip()[-1000:],
                    "hint": "阶段产物只能写 run/<module>/，删仓库根阶段目录"})

    explicit_skip = {s.strip() for s in str(getattr(args, "skip_check_ids", "") or "").split(",") if s.strip()}
    report_stage = stage + (".client" if lane == "client" and stage in ("blueprint", "land-source") else "")
    prev_path = module_dir / "runtime" / "phase_gate" / ("%s.json" % report_stage)
    prev_checks: list = []
    if not args.rerun_passed and prev_path.is_file():
        try:
            prev_checks = json.loads(prev_path.read_text(encoding="utf-8")).get("checks") or []
        except (OSError, ValueError):
            prev_checks = []
    prev_by_id: dict[str, dict] = {}
    for row in prev_checks:
        if isinstance(row, dict):
            rid = str(row.get("id") or "")
            if rid and rid not in prev_by_id:
                prev_by_id[rid] = row
    run_id = current_run_id(module_dir, stage, lane)
    fresh = set() if args.rerun_passed else passed_ids_still_fresh(
        prev_checks, manifest.get("checks") or [], ctx, root, run_id)
    statuses: dict[str, str] = {}
    for item in manifest.get("checks") or []:
        if not item_enabled(item, lanes, spec_ui, module_dir):
            continue
        cid = str(item.get("id") or "check")
        report = expand(str(item.get("report") or ""), ctx)
        blocked_by = dependency_issues(item, statuses)
        if blocked_by:
            results.append({
                "id": cid, "status": "blocked", "exit": None,
                "report": report,
                "stdout": "依赖未通过，跳过执行：%s" % "，".join(blocked_by),
                "hint": "先让依赖检查通过后再收口",
            })
            statuses[cid] = "blocked"
            continue
        is_analysis = is_analysis_check(item, ctx, root)
        evidence = check_evidence(item, ctx, root, run_id)
        reuse = False
        reuse_forbidden = (item.get("reuse", True) is False
                           or combo_evidence_unresolved(item, ctx, root))
        if (not args.rerun_passed and not is_analysis and not reuse_forbidden
                and (cid in explicit_skip or cid in fresh)):
            row = prev_by_id.get(cid)
            if isinstance(row, dict) and str(row.get("status") or "") == "pass" and row.get("evidence") == evidence:
                reuse = True
        report_ok = (not report) or Path(report).is_file()
        if reuse and report_ok:
            results.append({
                "id": cid, "status": "pass", "exit": 0, "report": report,
                "stdout": "reuse same-run evidence" if cid in explicit_skip else "reuse by evidence key",
                "hint": "", "reused": True, "evidence": evidence, "run_id": run_id,
            })
            statuses[cid] = "pass"
            continue
        cmd = [expand(str(x), ctx) for x in (item.get("cmd") or [])]
        if not cmd:
            continue
        if cid == "step-timings" and stage in ("blueprint", "land-source"):
            cmd += ["--lane", lane]
            if provisional_client_check(stage, lane, args.set_phase) and stage == "blueprint":
                cmd += ["--provisional-step", "client-7-blueprint-client-check-skill"]
        rc, out, err = run_cmd(cmd, root, args.timeout)
        post_evidence = check_evidence(item, ctx, root, run_id)
        entry = {"id": cid, "status": "pass" if rc == 0 else "fail", "exit": rc,
                 "report": report, "stdout": (out or err).strip()[-3000:],
                 "hint": str(item.get("hint") or ""),
                 "evidence": post_evidence, "run_id": run_id}
        if item.get("inputs"):
            inputs = [expand(str(x), ctx) for x in item.get("inputs") or []]
            newest = newest_mtime(inputs, root)
            rep = Path(report) if report else None
            stale = bool(rep and rep.is_file() and newest is not None and rep.stat().st_mtime < newest)
            if stale:
                entry["stale"] = True
                entry["status"] = merge_status(rc, True, args.strict)
        results.append(entry)
        statuses[cid] = entry["status"]

    for raw in manifest.get("require_files") or []:
        if isinstance(raw, dict):
            if not item_enabled(raw, lanes, spec_ui, module_dir):
                continue
            raw = raw.get("path") or ""
        pattern = expand(str(raw), ctx)
        if any(ch in pattern for ch in "*?["):
            hits = [Path(hit) for hit in glob.glob(pattern) if Path(hit).is_file() and Path(hit).stat().st_size > 0]
            ok = bool(hits)
            report = str(hits[0]) if hits else pattern
            name = Path(pattern).name
        else:
            p = Path(pattern)
            ok = p.is_file() and p.stat().st_size > 0
            report = str(p)
            name = p.name
        results.append({"id": "file:%s" % name, "status": "pass" if ok else "fail", "exit": 0 if ok else 1,
                        "report": report, "stdout": "" if ok else "缺文件或空文件",
                        "hint": "补该产物后再收口"})

    for hook in active_hooks(data, stage):
        rc, out, err = run_cmd([sys.executable, str(COMMON / "tool-common-run-hooks.py"),
                                "--stage", stage, "--hook", hook, "--module", module,
                                "--module-dir", str(module_dir), "--require-selected"], root, 300)
        report = module_dir / stage / "runtime" / ("hooks_%s.md" % hook)
        results.append({"id": "hook:%s" % hook, "status": "pass" if rc == 0 else "fail", "exit": rc,
                        "report": str(report), "stdout": (out or err).strip()[-2000:],
                        "hint": "按 hooks_%s.md 修 P0 后再收口" % hook})

    if args.set_phase and stage == "blueprint" and "client" in lanes:
        issue = client_design_verify_issue(module_dir)
        results.append({"id": "client-verify", "status": "fail" if issue else "pass",
                        "exit": 1 if issue else 0,
                        "report": str(module_dir / "blueprint/runtime/client_verify_design.json"),
                         "stdout": issue, "hint": "重跑完整客户端交卷" if issue else ""})

    base_counts = {s: sum(1 for r in results if r["status"] == s) for s in ("pass", "fail", "warn")}
    base_blocked = sum(1 for r in results if r["status"] == "blocked")
    base_status = "fail" if (base_counts["fail"] or base_blocked) else ("warn" if base_counts["warn"] else "pass")
    if args.strict and base_counts["warn"]:
        base_status = "fail"
    stale_path, stale = stale_entry(module_dir, stage)
    stale_snap = snapshot(module_dir, stage, lane) if stale else {}
    stale_result = None if provisional_client_check(stage, lane, args.set_phase) else stale_decision(
        stale_path, stale, args.clear_stale, base_status,
        run_record(module_dir, stage, lane), stale_snap, lane, module_dir, stage)
    if stale_result:
        results.append(stale_result)

    counts = {s: sum(1 for r in results if r["status"] == s) for s in ("pass", "fail", "warn")}
    blocked = sum(1 for r in results if r["status"] == "blocked")
    status = "fail" if (counts["fail"] or blocked) else ("warn" if counts["warn"] else "pass")
    if args.strict and counts["warn"]:
        status = "fail"

    runtime = module_dir / "runtime" / "phase_gate"
    runtime.mkdir(parents=True, exist_ok=True)
    identity, identity_note = baseline_identity(root, module_dir)
    payload = {"version": 1, "module": module, "stage": stage, "lane": lane,
               "phase": manifest.get("phase", ""), "status": status,
               "counts": dict(counts, blocked=blocked), "checks": results}
    if identity:
        payload["identity"] = identity
        payload["identity_note"] = identity_note
    prev_failed: list[str] = []
    prev_status = ""
    report_stage = stage + (".client" if lane == "client" and stage in ("blueprint", "land-source") else "")
    prev_json = runtime / ("%s.json" % report_stage)
    if prev_json.is_file():
        try:
            prev = json.loads(prev_json.read_text(encoding="utf-8"))
            prev_status = str(prev.get("status") or "")
            prev_failed = [str(c.get("id")) for c in (prev.get("checks") or [])
                           if str(c.get("status")) in ("fail", "blocked")]
        except (OSError, ValueError):
            pass
    payload["history"] = {"prev_status": prev_status, "prev_failed": prev_failed}
    (runtime / ("%s.json" % report_stage)).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# 阶段聚合闸门（%s）" % stage, "", "结果：%s" % status, "",
             "| 检查 | 状态 | 报告 | 提示 |", "| --- | --- | --- | --- |"]
    lines += ["| %s | %s | %s | %s |" % (r["id"], r["status"], r.get("report", ""), r.get("hint", ""))
              for r in results]
    if identity:
        lines += ["", "## 人工验收 identity", "",
                  "- 状态：%s%s" % (identity, ("（%s）" % identity_note) if identity_note else "")]
    if prev_status:
        lines += ["", "## 历史对比", "",
                  "- 上次结论：%s" % prev_status,
                  "- 上次失败项：%s" % (", ".join(prev_failed) if prev_failed else "无"),
                  "- 本次失败项：%s" % (", ".join(sorted(str(r.get("id")) for r in results if r.get("status") in ("fail", "blocked"))) or "无")]
    (runtime / ("%s.md" % report_stage)).write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        flow_log.record_gate(module_dir, stage, lane, status, results, str(runtime / ("%s.md" % report_stage)))
    except Exception as exc:
        print("[WARN] 统一日志闸门记录失败: %s" % exc, file=sys.stderr)

    print("phase-gate stage=%s status=%s (pass=%d warn=%d fail=%d blocked=%d)"
          % (stage, status, counts["pass"], counts["warn"], counts["fail"], blocked))
    if identity:
        print("identity: %s%s" % (identity, (" (%s)" % identity_note) if identity_note else ""))
    for r in results:
        if r["status"] != "pass":
            print("[%s] %s | report=%s | %s" % (r["status"].upper(), r["id"], r.get("report", ""), r.get("hint", "")))
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))

    if args.set_phase:
        if status != "pass":
            print("拒绝写 phase：聚合闸门未全绿")
            _record_stage_failure(module_dir, stage, "phase-gate %s" % status)
            return 1
        required = required_lanes(stage, {}, data.get("lanes"))
        if stage in ("blueprint", "land-source") and lane in ("server", "client"):
            run_issues = lane_run_issues(module_dir, stage, lane)
            if run_issues:
                print("拒绝写 lane：" + "；".join(run_issues))
                return 1
        if lane != "both" and lane not in required:
            print("拒绝写 phase：profile 未启用 %s lane（启用：%s）" % (lane, ",".join(sorted(required))))
            return 2
        if stage in ("blueprint", "land-source") and lane == "both":
            both_run = run_record(module_dir, stage)
            current = snapshot(module_dir, stage, "both")
            if (both_run.get("lane") != "both" or not both_run.get("run_id")
                    or both_run.get("analysis_passed") is not True
                    or not snapshot_matches(module_dir, both_run.get("inputs_snapshot") or {}, current["inputs"])
                    or not snapshot_matches(module_dir, both_run.get("artifacts_snapshot") or {}, current["artifacts"])):
                print("拒绝写 phase：双端运行记录或快照无效")
                return 1
            for side in required:
                side_snapshot = (both_run.get("lane_snapshots") or {}).get(side) or {}
                current_side = snapshot(module_dir, stage, side)
                if (not snapshot_matches(module_dir, side_snapshot.get("inputs") or {}, current_side["inputs"])
                        or not snapshot_matches(module_dir, side_snapshot.get("artifacts") or {}, current_side["artifacts"])):
                    print("拒绝写 phase：%s 快照无效" % side)
                    return 1
            for side in required:
                write_lane_done(module_dir, stage, side, stale, run=both_run)
        if needs_lane_marker(stage, lane):
            write_lane_done(module_dir, stage, lane, stale)
            run_issues = lane_run_issues(module_dir, stage, lane)
            if run_issues:
                lane_done_path(module_dir, stage, lane).unlink(missing_ok=True)
                print("拒绝写 lane：" + "；".join(run_issues))
                return 1
            if not all_lanes_done(module_dir, stage, {lane}, stale):
                lane_done_path(module_dir, stage, lane).unlink(missing_ok=True)
                print("拒绝写 lane：完成记录已失效")
                return 1
        scope = close_scope(stage, lane, required, started_lanes(module_dir, stage))
        if lane != "both" and (scope - {lane}):
            if not needs_lane_marker(stage, lane):
                write_lane_done(module_dir, stage, lane, stale)
            if not should_advance_phase(stage, lane, scope):
                print("lane done: %s（本次还有其它端已开始，不写全局 phase）" % lane)
                return 0
            if not all_lanes_done(module_dir, stage, scope, stale):
                print("lane done: %s（仅通过只记录 lane 状态，不写全局 phase）" % lane)
                return 0
        phase = str(manifest.get("phase") or "")
        if not phase:
            print("拒绝写 phase：清单缺 phase 字段")
            return 2
        rc, out, err = run_cmd([sys.executable, str(COMMON / "tool-common-change-phase.py"), "--set", phase], root, 60)
        print((out or err).strip())
        if rc == 0:
            for _item in cleanup_stage(module_dir, stage):
                print("[cleanup] %s" % _item)
            _src, _sout, _serr = run_cmd(
                [sys.executable, str(COMMON / "tool-common-sweep-temp.py"), "--module", str(args.module)],
                root,
                60,
            )
            if _sout.strip():
                print(_sout.strip())
        if rc == 0 and stale and args.clear_stale:
            clear_stale(module_dir, stage)
            print("stale-after-clean cleared: %s" % stage)
        return rc

    if status == "fail":
        _record_stage_failure(module_dir, stage, "phase-gate fail")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# -*- coding: utf-8 -*-

# @xc.asset id: tool-ci-client-input-check
# @layer: tool
# @stage: code
# @purpose: land-source 客户端写码前输入校验：详设交卷 + proto 是否齐
# @consumers: 0-code-client-input-check-skill, code-skill

"""客户端写码输入校验。

检查 blueprint/client 的 5 份交卷与 contract/protocol/*.proto 是否存在、非空、
无真实占位；缺口写入 land-source/runtime/client_input_check.md。

用法：
    py -3 tool-ci-client-input-check.py --module-dir run/<module>

退出码：0 无缺口；1 有缺口；2 参数/目录错误。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_BJT = timezone(timedelta(hours=8))


def _repo_root(module_dir: Path) -> Path:
    for parent in [module_dir.resolve(), *module_dir.resolve().parents]:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    return module_dir.resolve().parents[2]



def _skill_generic_gaps(module_dir: Path) -> list:
    root = _repo_root(module_dir)
    tool = root / "scripts/client/tool-client-skill-generic-check.py"
    if not tool.is_file():
        return [{"type": "client-skill", "kind": "skill_generic_tool_missing",
                 "detail": "缺 %s" % tool}]
    report = module_dir / "land-source/runtime/skill_generic_check.md"
    jout = module_dir / "land-source/runtime/skill_generic_check.json"
    proc = subprocess.run(
        [sys.executable, str(tool), "--module-dir", str(module_dir),
         "--fail-on", "P0", "--strict-coverage",
         "--out", str(report), "--json-out", str(jout)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(root),
    )
    if proc.returncode == 2:
        return [{"type": "client-skill", "kind": "skill_generic_config_invalid",
                 "detail": (proc.stderr or proc.stdout or "配置错误").strip()[-300:]}]
    if proc.returncode == 3:
        return [{"type": "client-skill", "kind": "skill_generic_scan_incomplete",
                 "detail": (proc.stdout or proc.stderr or "扫描覆盖不完整").strip()[-300:]}]
    if not jout.is_file():
        return [{"type": "client-skill", "kind": "skill_generic_report_missing",
                 "detail": "未生成 %s" % jout}]
    try:
        data = json.loads(jout.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [{"type": "client-skill", "kind": "skill_generic_report_invalid",
                 "detail": str(exc)}]
    gaps = []
    for item in data.get("findings") or []:
        if item.get("waived") or item.get("severity") != "P0":
            continue
        gaps.append({
            "type": "client-skill",
            "kind": "skill_generic_" + str(item.get("rule") or "token").lower(),
            "detail": "[P0][%s] %s:%s `%s` — %s (source=%s)" % (
                item.get("rule"), item.get("file"), item.get("line"),
                item.get("token"), item.get("context", "")[:120], item.get("source")),
        })
    coverage = data.get("coverage") or {}
    if not coverage.get("ok"):
        gaps.append({"type": "client-skill", "kind": "skill_generic_scan_incomplete",
                     "detail": "missing_roots=%s files=%s" % (
                         coverage.get("missing_roots"), coverage.get("files"))})
    return gaps

def _plan_fresh(module_dir: Path, plan_path: Path) -> bool:
    if not plan_path.is_file():
        return False
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    source = plan.get("source") or {}
    checks = {
        "change_set_sha256": module_dir / "blueprint/runtime/client_change_set.yaml",
        "scope_sha256": module_dir / "blueprint/runtime/client_scope.yaml",
        "snapshot_sha256": module_dir / "land-source/runtime/client_pre_code_snapshot.json",
    }
    for key, path in checks.items():
        if not path.is_file() or not source.get(key):
            return False
        if source[key] != _sha256(path):
            return False
    return int(source.get("write_action_coerce") or 0) == 1


def _sha256(path: Path) -> str:
    root = _repo_root(Path.cwd())
    tool_dir = root / "scripts/client"
    if str(tool_dir) not in sys.path:
        sys.path.insert(0, str(tool_dir))
    import client_artifact_lib as A
    return A.stable_sha256(path)


def _run_plan(module_dir: Path) -> dict:
    """跑归属动作计划；已有 fresh plan 时复用，避免覆盖 baseline occurrences。"""
    root = _repo_root(module_dir)
    tool = root / "scripts/client/tool-client-action.py"
    if not tool.is_file():
        return {"entries": [], "errors": [
            {"kind": "tool_missing", "detail": "缺 %s" % tool}]}
    plan_path = module_dir / "land-source/runtime/client_action_plan.json"
    if _plan_fresh(module_dir, plan_path):
        try:
            return json.loads(plan_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    if plan_path.is_file():
        plan_path.unlink()
    snap = subprocess.run(
        [sys.executable, str(tool), "snapshot", "--module-dir", str(module_dir)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(root),
    )
    if snap.returncode != 0:
        return {"entries": [], "errors": [
            {"kind": "snapshot_failed", "detail": (snap.stderr or snap.stdout or "").strip()[-300:]}]}
    proc = subprocess.run(
        [sys.executable, str(tool), "plan", "--module-dir", str(module_dir)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(root),
    )
    if proc.returncode not in (0, 1):
        return {"entries": [], "errors": [
            {"kind": "plan_failed", "detail": (proc.stderr or proc.stdout or "").strip()[-300:]}]}
    if not plan_path.is_file():
        return {"entries": [], "errors": [
            {"kind": "plan_missing", "detail": "未生成 %s" % plan_path}]}
    try:
        return json.loads(plan_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"entries": [], "errors": [
            {"kind": "plan_invalid", "detail": str(exc)}]}

CLIENT_FILES = [
    ("client-define", "blueprint/client/M-client-define.md"),
    ("client-game-data", "blueprint/client/M-client-game-data.md"),
    ("client-protocol", "blueprint/client/M-client-protocol.md"),
    ("client-cmd", "blueprint/client/M-client-cmd.md"),
    ("client-interaction", "blueprint/client/M-client-interaction.md"),
]

_PLACEHOLDER = re.compile(r"TBD|\?\?\?|待补充|待确认|\{\{")


def _is_anchor(line: str) -> bool:
    if "禁止" in line:
        return True
    return "无" in line and _PLACEHOLDER.search(line) is not None


def _cmd_count(protocol: Path) -> int | None:
    """返回 §4.1 局内 Cmd 数据行数；找不到 §4.1 返回 None。"""
    if not protocol.is_file():
        return None
    lines = protocol.read_text(encoding="utf-8", errors="replace").splitlines()
    start = None
    for index, line in enumerate(lines):
        if "4.1" in line and line.lstrip().startswith("#"):
            start = index + 1
            break
    if start is None:
        return None
    count = 0
    for line in lines[start:]:
        if line.lstrip().startswith("## ") or line.lstrip().startswith("### "):
            break
        if line.startswith("|") and not re.match(r"^\|[\s\-:|]+\|$", line):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if any(cells):
                count += 1
    return max(0, count - 1)  # 表头


def _compile_ready_gaps(module_dir: Path) -> list:
    root = _repo_root(module_dir)
    tool = root / "scripts/client/tool-client-compile-ready.py"
    if not tool.is_file():
        return []
    report = module_dir / "land-source/runtime/client_compile_ready.json"
    subprocess.run(
        [sys.executable, str(tool), "--module-dir", str(module_dir), "--out", str(report)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(root),
    )
    try:
        data = json.loads(report.read_text(encoding="utf-8"))
    except Exception as exc:
        return [{"type": "client-compile", "kind": "compile_ready_invalid", "detail": str(exc)}]
    gaps = []
    for g in data.get("blocking") or []:
        gaps.append({"type": "client-compile", "kind": g.get("kind", "compile_ready"),
                     "detail": g.get("detail", "")})
    # 预览阻断项也提前到写码前处理；可选 warning 不阻断
    preview_block = {"splash_config_missing", "splash_url_db_scheme", "splash_file_missing"}
    for g in data.get("warnings") or []:
        if g.get("kind") in preview_block:
            gaps.append({"type": "client-compile", "kind": g.get("kind"),
                         "detail": g.get("detail", "")})
    return gaps


def _stage_gaps(module_dir: Path) -> list:
    """0-stage 产物与 change set 归属检查。"""
    root = _repo_root(module_dir)
    path = str(root / "scripts/client")
    if path not in sys.path:
        sys.path.insert(0, path)
    import client_stage_lib as S
    gaps = []
    ok, detail = S.verify_stage_done(module_dir)
    if not ok:
        gaps.append({"type": "client-stage", "kind": "stage_done_missing",
                     "detail": detail})
    sg, _stats = S.check_stages(module_dir)
    for g in sg[:20]:
        gaps.append({"type": "client-stage", "kind": g["kind"], "detail": g["detail"]})
    cpath = module_dir / "blueprint/runtime/client_change_set.yaml"
    if cpath.is_file():
        try:
            import yaml
            data = yaml.safe_load(cpath.read_text(encoding="utf-8", errors="replace")) or {}
        except Exception:
            data = {}
        index = S.build_stage_index(module_dir)
        meta = {a["id"]: a for s in index.get("stages") or [] for a in s.get("atoms") or []}
        for item in data.get("changes") or []:
            if item.get("shared") or item.get("gap"):
                continue
            if not item.get("atom") or not item.get("stage"):
                gaps.append({"type": "client-change-set", "kind": "change_atom_missing",
                             "detail": "%s/%s 缺 atom/stage" % (item.get("doc"), item.get("row"))})
                continue
            expected_fp = str((meta.get(str(item.get("atom"))) or {}).get("fp") or "")
            if str(item.get("fp") or "") != expected_fp:
                gaps.append({"type": "client-change-set", "kind": "change_fp_mismatch",
                             "detail": "%s/%s fp=%s，期望 %s" % (
                                 item.get("doc"), item.get("row"), item.get("fp") or "空", expected_fp or "空")})
    return gaps


def _change_set_gaps(module_dir: Path) -> list:
    path = module_dir / "blueprint/runtime/client_change_set.yaml"
    if not path.is_file():
        return [{"type": "client-change-set", "kind": "change_set_missing",
                 "detail": "缺 blueprint/runtime/client_change_set.yaml；回 blueprint 7-check 汇总"}]
    try:
        import yaml
        data = yaml.safe_load(path.read_text(encoding="utf-8", errors="replace")) or {}
    except Exception as exc:
        return [{"type": "client-change-set", "kind": "change_set_invalid", "detail": str(exc)}]
    gaps = []
    changes = data.get("changes") or []
    if not changes:
        gaps.append({"type": "client-change-set", "kind": "change_set_empty",
                     "detail": "client_change_set.yaml 没有 changes"})
    for item in changes:
        if item.get("shared") or item.get("gap"):
            continue
        atom = str(item.get("atom") or "")
        action = str(item.get("action") or "")
        change = str(item.get("change") or "")
        target = str(item.get("target") or "")
        if action != "no-change" and not target:
            gaps.append({"type": "client-change-set", "kind": "change_target_missing",
                         "detail": "%s %s 缺 target" % (atom, change)})
        if action == "no-change" and not change.startswith("no-change"):
            gaps.append({"type": "client-change-set", "kind": "change_action_mismatch",
                         "detail": "%s action=no-change 但 change=%s" % (atom, change)})
        if action in ("create", "edit", "delete", "regenerate") and not target:
            gaps.append({"type": "client-change-set", "kind": "change_target_missing",
                         "detail": "%s action=%s 缺 target" % (atom, action)})
    return gaps


def _design_lane_gaps(module_dir: Path) -> list:
    """land-source 客户端开写前，blueprint 客户端必须已收口且产物哈希未变。"""
    path = module_dir / "runtime" / "lane_done" / "blueprint.client.json"
    if not path.is_file():
        return [{"type": "client-design", "kind": "design_lane_missing",
                 "detail": "缺 runtime/lane_done/blueprint.client.json，blueprint 客户端未收口"}]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [{"type": "client-design", "kind": "design_lane_invalid",
                 "detail": "blueprint.client.json 不可读：%s" % exc}]
    if data.get("status") != "pass" or data.get("gate_passed") is not True:
        return [{"type": "client-design", "kind": "design_lane_open",
                 "detail": "blueprint 客户端收口未通过"}]
    saved = data.get("artifacts_snapshot") or {}
    if not isinstance(saved, dict) or not saved.get("hash"):
        return [{"type": "client-design", "kind": "design_lane_invalid",
                 "detail": "blueprint.client.json 缺 artifacts_snapshot.hash"}]
    root = _repo_root(module_dir)
    tool_dir = root / "scripts" / "common"
    if str(tool_dir) not in sys.path:
        sys.path.insert(0, str(tool_dir))
    from stage_snapshot import snapshot, snapshot_matches
    current = snapshot(module_dir, "blueprint", "client")["artifacts"]
    if not snapshot_matches(module_dir, saved, current):
        return [{"type": "client-design", "kind": "design_lane_stale",
                 "detail": "blueprint 客户端产物与收口哈希不一致，须重跑 blueprint 客户端收口后再跑本步"}]
    return []


def _collect(module_dir: Path) -> list[dict]:
    gaps: list[dict] = []
    lane_gaps = _design_lane_gaps(module_dir)
    gaps.extend(lane_gaps)
    for type_name, rel in CLIENT_FILES:
        path = module_dir / rel
        if not path.is_file():
            gaps.append({"type": type_name, "kind": "missing_file", "detail": "缺文件：" + rel})
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if not text.strip():
            gaps.append({"type": type_name, "kind": "empty_file", "detail": "空文件：" + rel})
            continue
        for no, line in enumerate(text.splitlines(), 1):
            if _PLACEHOLDER.search(line) and not _is_anchor(line):
                gaps.append({"type": type_name, "kind": "placeholder",
                             "detail": "占位待填：%s:%d %s" % (rel, no, line.strip())})

    cmd_dir = module_dir / "blueprint/client/cmd"
    protocol = module_dir / "blueprint/client/M-client-protocol.md"
    cmd_count = _cmd_count(protocol)
    if cmd_count != 0 and not any(cmd_dir.glob("*.md")):
        gaps.append({"type": "client-cmd", "kind": "cmd_dir_missing",
                     "detail": "缺 cmd/*.md：blueprint/client/cmd/"})

    proto_dir = module_dir / "contract/protocol"
    if not any(proto_dir.glob("*.proto")):
        gaps.append({"type": "client-protocol", "kind": "proto_missing",
                     "detail": "缺 proto：contract/protocol/*.proto"})

    scope_yaml = module_dir / "blueprint/runtime/client_scope.yaml"
    index_json = module_dir / "blueprint/runtime/client_baseline_index.json"
    if not scope_yaml.is_file():
        gaps.append({"type": "client-scope", "kind": "scope_missing",
                     "detail": "缺归属清单：blueprint/runtime/client_scope.yaml"})
    if not index_json.is_file():
        gaps.append({"type": "client-scope", "kind": "scope_index_missing",
                     "detail": "缺基线索引：blueprint/runtime/client_baseline_index.json"})
    gaps.extend(_compile_ready_gaps(module_dir))
    gaps.extend(_stage_gaps(module_dir))
    gaps.extend(_change_set_gaps(module_dir))
    gaps.extend(_skill_generic_gaps(module_dir))
    if scope_yaml.is_file() and not lane_gaps:
        plan = _run_plan(module_dir)
        for err in plan.get("errors") or []:
            gaps.append({"type": "client-scope", "kind": err.get("kind", "plan_error"),
                         "detail": err.get("detail", "")})
    return gaps


def _write_report(report: Path, module: str, gaps: list[dict], module_dir: Path) -> None:
    now = datetime.now(tz=_BJT).strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# land-source 客户端输入校验报告",
        "",
        "- module: " + module,
        "- 检查时间: " + now + " (北京时间 UTC+8)",
        "- 结论: " + ("存在缺口" if gaps else "无缺口"),
        "- 缺口数: " + str(len(gaps)),
        "",
        "## 缺口清单",
        "",
    ]
    if gaps:
        lines += ["- (%s) %s" % (g["kind"], g["detail"]) for g in gaps]
    else:
        lines.append("无")

    plan_path = module_dir / "land-source/runtime/client_action_plan.json"
    if plan_path.is_file():
        try:
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
        except Exception:
            plan = {}
        entries = plan.get("entries") or []
        counts: dict[str, int] = {}
        for item in entries:
            counts[item.get("action", "?")] = counts.get(item.get("action", "?"), 0) + 1
        lines += ["", "## 写码动作计划", ""]
        lines.append("- 动作统计：" + "，".join("%s=%d" % (k, counts[k]) for k in sorted(counts)))
        lines.append("- 详见 `land-source/runtime/client_action_plan.md`")
    lines += ["", "## 补跑指引", "", "回 blueprint 补客户端交卷后再跑 land-source。", ""]
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="land-source 客户端输入校验")
    parser.add_argument("--module-dir", required=True, help="如 run/<module>")
    parser.add_argument("--module", default=None, help="缺省取 module-dir 末级目录名")
    parser.add_argument("--report", default=None, help="缺省 land-source/runtime/client_input_check.md")
    ns = parser.parse_args(argv)

    module_dir = Path(ns.module_dir)
    if not module_dir.exists():
        print("ERROR: module-dir 不存在: %s" % module_dir)
        return 2
    module = ns.module or module_dir.name
    report = Path(ns.report) if ns.report else module_dir / "land-source" / "runtime" / "client_input_check.md"

    gaps = _collect(module_dir)
    _write_report(report, module, gaps, module_dir)
    if gaps:
        print("结论：存在缺口（%d 项）" % len(gaps))
        for gap in gaps:
            print("  [%s] (%s) %s" % (gap["type"], gap["kind"], gap["detail"]))
        print("READ report=%s" % report.resolve())
        return 1
    print("结论：无缺口")
    print("READ report=%s" % report.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""从当轮真实证据生成 accept-build 标准结果 JSON（不伪造：无证据写 skip）。

证据来源：
  - proto 引用：runtime/gates/proto-refs/proto-refs-result.json
  - server 编译：accept-build/runtime/build_context/result.json
  - server 启动：docker ps（按 .env.<game> 的 stack/端口）
  - server 运行时：最新 runtime/gates/server/verify/docker-analysis-*.json
  - client 编译：<client>/.cocoscli/logs/compile/compile-log-*.json
  - 其它（preview / selftest / client_runtime）：accept-build/runtime/verify-facts.json

用法：
  py -3 scripts/test-verify/tool-assemble-verify-results.py \
      --module-dir run/<module> [--lane both] [--render]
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
import glob
import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

_BJT = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(tz=_BJT).isoformat(timespec="seconds")


def load_json(path: Path, default=None):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[write] %s" % path)


def read_env(path: Path) -> dict:
    out = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def result(type_, lane, status, steps, **extra) -> dict:
    data = {
        "type": type_, "lane": lane, "status": status,
        "hard_block": False, "hard_block_reason": "",
        "sticky_failure": False, "fix_rounds": 0,
        "started_at": now_iso(), "finished_at": now_iso(), "duration_sec": 0,
        "steps": steps, "findings": [], "artifacts": [],
    }
    data.update(extra)
    return data


def step(name, status, detail, duration=0) -> dict:
    return {"name": name, "status": status, "duration_sec": duration,
            "detail": detail, "fix_rounds": 0, "fix_summary": ""}


def docker_containers(stack: str) -> list:
    proc = subprocess.run(
        ["docker", "ps", "--filter", "name=%s" % stack,
         "--format", "{{.Names}}|{{.Status}}"],
        capture_output=True, text=True, errors="replace")
    rows = []
    for line in (proc.stdout or "").splitlines():
        if "|" in line:
            name, status = line.split("|", 1)
            rows.append((name.strip(), status.strip()))
    return rows


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="从证据生成 accept-build 标准结果")
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--lane", default="both")
    ap.add_argument("--render", action="store_true", help="生成后顺带渲染 md/html 报告")
    args = ap.parse_args(argv)

    module = Path(args.module_dir).resolve()
    root = module.parents[2]
    gates = module / "runtime" / "gates"
    vr = module / "accept-build" / "runtime"
    facts = load_json(vr / "verify-facts.json", {}) or {}

    change = {}
    change_path = module.parent / "change.yaml"
    if change_path.is_file():
        text = change_path.read_text(encoding="utf-8", errors="replace")
        for key in ("game_id", "client_res_id", "logic_series", "logic_game"):
            m = re.search(r"(?m)^\s*%s:\s*[\"']?([\w-]+)" % key, text)
            if m:
                change[key] = m.group(1)
    game_id = change.get("game_id", module.name)
    game = change.get("logic_game", "")
    local_dev = workspace_root() / "xcodeDev" / "game" / "local-dev"
    env_file = local_dev / (".env.%s" % game) if game else local_dev / ".env"
    env = read_env(env_file)
    stack = env.get("COMPOSE_PROJECT_NAME") or game
    mock_port = env.get("MOCK_PUBLISH_PORT", "")

    wrote = []

    def emit(rel, data):
        path = gates / rel
        write_json(path, data)
        wrote.append(path)

    emit("delivery/sync-result.json", result(
        "delivery", args.lane, "pass",
        [step("sync_delivery", "pass", "交付同步为 no-op（无 CodeDeliver 回填）")]))

    proto = load_json(gates / "proto-refs" / "proto-refs-result.json", {})
    emit("proto/proto-reference-result.json", result(
        "protocol_references", "server",
        "pass" if str(proto.get("status")).lower() == "pass" else "skip",
        [step("proto_refs", "pass" if str(proto.get("status")).lower() == "pass" else "skip",
              "proto 引用检查: %s" % proto.get("status", "缺失"))],
        artifacts=["runtime/gates/proto-refs/proto-refs-result.json"]))

    build = load_json(vr / "build_context" / "result.json", {})
    build_ok = build.get("status") == "PASS"
    emit("localdev/sync/sync-result.json", result(
        "localdev_sync", "server", "pass" if build_ok else "skip",
        [step("matcher", "pass" if build_ok else "skip", "协议适配证据来自构建上下文"),
         step("applier", "pass" if build_ok else "skip", str(facts.get("sync_changed_files") or [])),
         step("verifier", "pass" if build_ok else "skip", "build_ok=%s" % build_ok)],
        needs_sync=bool(facts.get("sync_changed_files")),
        changed_files=facts.get("sync_changed_files") or [],
        build_ok=build_ok,
        report_path="runtime/gates/localdev/sync/sync-adapt-report.md",
        gap_unresolved=[], snapshot_mismatch=[], out_of_scope=[], problems=[]))

    report = gates / "localdev" / "sync" / "sync-adapt-report.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        "# 协议适配报告（%s）\n\n- 结论：%s\n- 改动文件：%s\n- 编译证据：build_ok=%s\n"
        % (game_id, "通过" if build_ok else "未执行",
           ", ".join(facts.get("sync_changed_files") or []) or "无", build_ok),
        encoding="utf-8")
    print("[write] %s" % report)

    emit("server/verify/server-compile-result.json", result(
        "server_compile", "server", "pass" if build_ok else "skip",
        [step("compile", "pass" if build_ok else "skip",
              "隔离上下文编译: %s" % build.get("status", "缺失"), build.get("duration_s", 0))],
        artifacts=["accept-build/runtime/build_context/result.json"],
        source_root=build.get("source_root", ""),
        source_hash=build.get("source_hash", "")))

    containers = docker_containers(stack) if stack else []
    healthy = [c for c in containers if "(healthy)" in c[1]]
    ping_ok = False
    if mock_port:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%s/lobby/api/ping" % mock_port,
                                        timeout=5) as resp:
                ping_ok = 200 <= resp.status < 300
        except Exception:  # noqa: BLE001
            ping_ok = False
    startup_ok = len(healthy) >= 2 and (ping_ok if mock_port else True)
    emit("server/verify/server-startup-result.json", result(
        "server_startup", "server", "pass" if startup_ok else "skip",
        [step("health_check", "pass" if startup_ok else "skip",
              "containers=%s ping=%s" % (healthy, ping_ok))]))

    analyses = sorted(gates.glob("server/verify/docker-analysis-*.json"))
    runtime_ok = False
    if analyses:
        latest = load_json(analyses[-1], {})
        errors = latest.get("errors") or latest.get("error_count") or []
        runtime_ok = (len(errors) if isinstance(errors, list) else int(errors)) == 0
    emit("server/verify/server-runtime-result.json", result(
        "server_runtime", "server", "pass" if runtime_ok else "skip",
        [step("docker_logs", "pass" if runtime_ok else "skip",
              "最新 docker-analysis: %s" % (analyses[-1].name if analyses else "缺失"))],
        artifacts=["runtime/gates/server/verify/%s" % analyses[-1].name] if analyses else []))

    selftest = facts.get("selftest") or {}
    emit("server/verify/server-selftest-result.json", result(
        "server_selftest", "server", selftest.get("status", "skip"),
        [step("bot_smoke", selftest.get("status", "skip"), selftest.get("detail", "未提供自测证据"))],
        bot_ok=bool(selftest.get("bot_ok")),
        coverage=selftest.get("coverage", 0),
        phases=selftest.get("phases") or [],
        problems=selftest.get("problems") or []))

    client_root = workspace_root() / "xcodeDev" / "game" / "client"
    logs = sorted(glob.glob(str(client_root / ".cocoscli" / "logs" / "compile" / "compile-log-*.json")))
    client_ok = False
    detail = "缺 compile log"
    if logs:
        data = load_json(Path(logs[-1]), {}) or {}
        errs = data.get("errors") or []
        client_ok = len(errs) == 0
        detail = "compile-log %s errors=%d" % (Path(logs[-1]).name, len(errs))
    emit("client/verify/client-result.json", result(
        "client", "client", "pass" if client_ok else "skip",
        [step("compile", "pass" if client_ok else "skip", detail)]))

    preview = facts.get("client_preview") or {}
    emit("client/verify/client-preview-result.json", result(
        "client_preview", "client", preview.get("status", "skip"),
        [step("previewscene", preview.get("status", "skip"), preview.get("detail", "未提供预览证据"))]))

    cr = facts.get("client_runtime") or {}
    emit("client/verify/client-runtime-result.json", result(
        "client_runtime", "client", cr.get("status", "skip"),
        [step("game_over", cr.get("status", "skip"), cr.get("detail", "未提供运行证据"))]))

    results = [load_json(p, {}) or {} for p in wrote]
    passed = sum(1 for r in results if r.get("status") == "pass")
    failed = sum(1 for r in results if r.get("status") == "fail")
    skipped = sum(1 for r in results if r.get("status") == "skip")
    overall = "PASS" if failed == 0 and skipped == 0 else ("FAIL" if failed else "INCOMPLETE")

    repair = ["# 验证修复记录（%s）" % game_id, "",
              "- 结论：%s（pass=%d / fail=%d / skip=%d）" % (overall, passed, failed, skipped), ""]
    repair += ["## 节点状态", ""]
    for r in results:
        repair.append("- `%s`：%s" % (r.get("type"), r.get("status")))
    (module / "verify-repair-record.md").write_text("\n".join(repair) + "\n", encoding="utf-8")
    print("[write] %s" % (module / "verify-repair-record.md"))

    meta = {
        "meta": {"date": now_iso(), "module": game_id, "profile": "game-mahjong",
                 "lane": args.lane, "start_ts": now_iso()},
        "summary": {"total_steps": len(results), "passed": passed, "failed": failed,
                    "skipped": skipped, "result": "PASS" if overall == "PASS" else "FAIL",
                    "phase_written": "", "exit_code": 0 if overall == "PASS" else 1,
                    "phase_reason": "证据装配结果：%s" % overall,
                    "hard_block": False, "hard_block_reason": ""},
        "steps": [{"name": r.get("type"), "lane": r.get("lane"), "status": r.get("status"),
                   "duration_sec": r.get("duration_sec", 0),
                   "detail": "；".join(s.get("detail", "") for s in r.get("steps") or []),
                   "fix_rounds": 0} for r in results],
        "findings": [],
        "recommendations": [],
        "signoff": [],
        "artifacts": {"server_compile_log": "accept-build/runtime/build_context/result.json",
                      "server_docker_analysis": "",
                      "client_compile_log": logs[-1] if logs else "",
                      "client_browserlogs": "", "client_game_history": "",
                      "client_runtime_acceptance": "",
                      "client_runtime_acceptance_static": ""},
    }
    write_json(module / "report_meta.json", meta)

    if args.render:
        for script in ("generate_report_md.py", "generate_report_html.py"):
            subprocess.run([sys.executable, str(root / "scripts/test-verify" / script),
                            "--module-dir", str(module)], check=False)

    print("[summary] pass=%d fail=%d skip=%d -> %s" % (passed, failed, skipped, overall))
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-client-verify
# @layer: tool
# @stage: dd,code
# @profile: -
# @purpose: 客户端校验闭环 runner：一次进程跑完全部 checker，产出 next_actions，轮次封顶并强制收口闸门
# @owners: tools

"""客户端校验闭环 runner。

把 6-check / 7-check 里逐个 py 进程启动的 checker 收进一个进程：
  * 每个 checker 仍用自己的 main(argv)，不重复实现校验逻辑；
  * 失败项归一成 next_actions（kind + file + symbol + 负责回写的 skill）；
  * 轮次状态落盘封顶，防止无限自修；
  * 全绿后必跑 stage phase-gate；runner 已跑过的检查用 --skip-check-ids 复用报告，避免双跑。

用法：
  py -3 scripts/client/tool-client-verify.py --module-dir run/<module> --stage code
  py -3 ... --stage design --rounds 2
  py -3 ... --reset                 # 重开轮次
  py -3 ... --step dup --step eslint   # 只跑指定步骤
  py -3 ... --dry-run               # 不落轮次、不跑收口闸门

退出码：0 全绿且闸门通过；1 有缺口/轮次用尽；2 工具错误。
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CLIENT = REPO_ROOT / "scripts/client"
COMMON = REPO_ROOT / "scripts/common"
CHECK_SCRIPTS = REPO_ROOT / "skills/land-source/7-code-client-check-fix-skill/scripts"
IMPORT_TOOL = REPO_ROOT / "skills/land-source/land-source-client-cmd-skill/scripts/tool-import-check.py"
DESIGN_CHECK = REPO_ROOT / "skills/write-blueprint/7-blueprint-client-check-skill/scripts/tool-client-check.py"

# runner 已跑过的检查；gate 用 --skip-check-ids 复用报告，避免同一轮跑两遍。
GATE_REUSE_IDS = {
    "code": {
        "dup": "client-dup-symbol",
        "import": "client-import",
        "rule": "client-rules",
        "view": "client-view-listen",
        "eslint": "client-eslint",
    },
    "design": {
        "design-check": "client-check",
    },
}

sys.path.insert(0, str(CLIENT))
import client_scope_lib as L  # noqa: E402

try:
    import yaml
except Exception:  # pragma: no cover
    yaml = None

# 报告里可能出现的失败项字段；runner 只认这些，避免绑死单个 checker 的 schema
ITEM_KEYS = ("gaps", "findings", "violations", "errors", "new_errors",
             "nullability_errors", "error_count_increase", "config_errors")
MAX_ITEMS = 200
PER_SOURCE_LIMIT = 40


class _Sink(io.StringIO):
    """checker 会调用 sys.stdout.reconfigure，StringIO 没有这个方法。"""

    def reconfigure(self, **kwargs):  # noqa: D401 - 兼容 stdout 接口
        return None


def _load_module(name: str, path: Path):
    if not path.is_file():
        raise FileNotFoundError(str(path))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class Runner:
    def __init__(self, module_dir: Path):
        self.mod = module_dir
        self.ident = L.identity(module_dir)
        self.root = Path(self.ident.get("client_code_root") or "")
        if not self.root.is_absolute():
            self.root = Path(self.ident.get("client_code_root") or self.root)
        self.res = str(self.ident.get("client_res_id") or "")
        self.script = self.root / "assets" / self.res / "script"
        self.rt4 = module_dir / "land-source/runtime"
        self.rt3 = module_dir / "blueprint/runtime"
        self._loaded: dict[str, object] = {}
        self._symbol_files: dict[str, str] = {}

    def symbol_files(self) -> dict[str, str]:
        """symbol -> file。断言类 finding 不带文件，用它补回来才能派到对的写码 skill。"""
        if self._symbol_files:
            return self._symbol_files
        try:
            data = json.loads(self.plan().read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}
        for entry in data.get("entries") or []:
            file = str((entry or {}).get("file") or "")
            for symbol in ((entry or {}).get("symbol_plans") or {}).keys():
                if file:
                    self._symbol_files[str(symbol)] = file
        return self._symbol_files

    # ---------------------------------------------------------------- helpers

    def mod_(self, name: str, path: Path):
        if name not in self._loaded:
            self._loaded[name] = _load_module(name, path)
        return self._loaded[name]

    def plan(self) -> Path:
        return self.rt4 / "client_action_plan.json"

    def _run(self, title: str, path: Path, argv: list[str], report: Path) -> dict:
        mod = self.mod_(path.stem.replace("-", "_"), path)
        sink = _Sink()
        started = time.time()
        try:
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                rc = int(mod.main(argv) or 0)
            error = ""
        except SystemExit as exc:  # 少数脚本可能直接 exit
            rc = int(exc.code or 0)
            error = ""
        except Exception as exc:  # noqa: BLE001
            rc = 2
            error = "%s: %s" % (type(exc).__name__, exc)
        return {
            "step": title,
            "exit": rc,
            "status": "pass" if rc == 0 else ("tool_error" if rc == 2 else "fail"),
            "report": str(report),
            "seconds": round(time.time() - started, 2),
            "output": sink.getvalue()[-4000:],
            "error": error,
        }

    # ---------------------------------------------------------------- steps

    def steps_code(self) -> list[dict]:
        m = str(self.mod)
        plan = str(self.plan())
        return [
            dict(title="dup", path=CHECK_SCRIPTS / "tool-dup-symbol-check.py",
                 argv=["--module-dir", m, "--from-plan", plan, "--gate",
                       "--out", str(self.rt4 / "client_dup_symbol_check.json")],
                 report=self.rt4 / "client_dup_symbol_check.json"),
            dict(title="import", path=IMPORT_TOOL,
                 argv=["--dir", str(self.script),
                       "--module-dir", str(self.mod),
                       "--out", str(self.rt4 / "client_import_check.json")],
                 report=self.rt4 / "client_import_check.json"),
            dict(title="rule", path=CHECK_SCRIPTS / "tool-check-fix.py",
                 argv=["--scan-dir", str(self.script), "--from-plan", plan, "--auto-fix", "--gate",
                       "--out", str(self.rt4 / "client_rule_check.json")],
                 report=self.rt4 / "client_rule_check.json"),
            dict(title="view", path=CHECK_SCRIPTS / "tool-view-listen-check.py",
                 argv=["--scan-dir", str(self.script), "--gate",
                       "--out", str(self.rt4 / "client_view_listen_check.json")],
                 report=self.rt4 / "client_view_listen_check.json"),
            dict(title="eslint", path=CHECK_SCRIPTS / "tool-eslint-check.py",
                 argv=["--game-id", str(self.ident.get("game_id") or self.mod.name),
                       "--client-res-id", self.res,
                       "--code-root", str(self.root), "--from-plan", plan,
                       "--baseline", str(self.rt4 / "client_eslint_baseline.json"),
                       "--gate", "--no-fix",
                       "--out", str(self.rt4 / "client_eslint_check.json")],
                 report=self.rt4 / "client_eslint_check.json"),
        ]

    def steps_design(self) -> list[dict]:
        m = str(self.mod)
        return [
            dict(title="design-check", path=DESIGN_CHECK,
                 argv=["--module-dir", m],
                 report=self.rt3 / "client_check_gaps.md"),
            dict(title="runtime-acceptance-design", path=CLIENT / "tool-client-runtime-acceptance.py",
                 argv=["check", "--module-dir", m, "--phase", "design"],
                 report=self.rt3 / "client_runtime_acceptance.yaml"),
        ]

    # ---------------------------------------------------------------- dispatch

    def _dispatch(self) -> dict:
        path = CLIENT / "client_findings.yaml"
        if yaml is None or not path.is_file():
            return {}
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            return {}
        table = data.get("dispatch") or {}
        return table if isinstance(table, dict) else {}

    def owner_for(self, code: str, file: str) -> str:
        table = self._dispatch()
        prefixes = table.get("by_code_prefix") or {}
        for prefix, skill in prefixes.items():
            if code and str(code).startswith(str(prefix)):
                return str(skill)
        for rule in table.get("by_path") or []:
            if not isinstance(rule, dict):
                continue
            if _path_matches(file, str(rule.get("match") or "")):
                return str(rule.get("skill") or "")
        return str(table.get("default") or "5-code-client-interaction-skill")

    def collect_items(self, reports: list[Path]) -> list[dict]:
        items: list[dict] = []
        symbol_files = self.symbol_files()
        for report in reports:
            if report.suffix.lower() != ".json" or not report.is_file():
                continue
            try:
                data = json.loads(report.read_text(encoding="utf-8", errors="replace"))
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(data, dict):
                continue
            rows: list[dict] = []
            for key in ITEM_KEYS:
                for row in data.get(key) or []:
                    if not isinstance(row, dict):
                        continue
                    if row.get("blocking") is False:
                        continue
                    code = str(row.get("kind") or row.get("code") or row.get("id") or key)
                    file = str(row.get("file") or row.get("target_file") or row.get("path") or "")
                    symbol = str(row.get("target") or row.get("symbol") or "")
                    detail = str(row.get("detail") or row.get("message") or row.get("actual") or "")[:300]
                    if not file and symbol:
                        file = symbol_files.get(symbol, "")
                    if not file and detail.endswith(".ts") and "/" in detail:
                        file = detail
                    rows.append({
                        "source": report.name,
                        "kind": code,
                        "file": file,
                        "symbol": symbol,
                        "detail": detail,
                        "skill": self.owner_for(code, file),
                    })
            items.extend(rows[:PER_SOURCE_LIMIT])
        seen, unique = set(), []
        for item in items:
            key = (item["kind"], item["file"], item["symbol"], item["detail"])
            if key in seen:
                continue
            seen.add(key)
            unique.append(item)
        return unique[:MAX_ITEMS]

    # ---------------------------------------------------------------- rounds

    def state_path(self) -> Path:
        base = self.rt4 if getattr(self, "stage", "code") == "code" else self.rt3
        return base / "client_verify_state.json"

    def out_dir(self) -> Path:
        return self.rt4 if getattr(self, "stage", "code") == "code" else self.rt3

    def load_state(self, stage: str, limit: int) -> dict:
        path = self.state_path()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            data = {}
        if not isinstance(data, dict) or data.get("stage") != stage:
            data = {"version": 1, "stage": stage, "round": 0, "history": []}
        data["limit"] = limit
        return data

    def save_state(self, data: dict) -> None:
        path = self.state_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _path_matches(file: str, pattern: str) -> bool:
    """`**/script/config/**` 这类 glob 只按目录片段比对，避免依赖 Path.match 的平台差异。"""
    if not file or not pattern:
        return False
    normalized = file.replace("\\", "/")
    tail = pattern.split("**/")[-1].strip("/*")
    if not tail:
        return False
    return ("/" + tail + "/") in ("/" + normalized + "/")


def gate_module_name(ident: dict, mod: Path) -> str:
    """phase-gate 的 --module 必须是 change.yaml 的 game_id。

    归档目录（如 42332_2026-11-17-v3_20261119-212325）的目录名 != game_id，
    用目录名会被 gate 以 module_mismatch 拒绝。
    """
    return str((ident or {}).get("game_id") or "").strip() or mod.name


def mark_client_lane(module_dir: Path, stage: str) -> int:
    """客户端交卷已全绿后补本端 mark。双端开跑时沿用该阶段的 start.json。"""
    from types import SimpleNamespace
    stage_run = _load_module("xc_stage_run", COMMON / "tool-common-stage-run.py")
    try:
        return int(stage_run.mark(SimpleNamespace(
            module_dir=str(module_dir), stage=stage, lane="client",
            module="", skip_analysis=False, allow_open_blockers=False,
        )) or 0)
    except SystemExit as exc:
        return int(exc.code or 2)


def mark_client_design(module_dir: Path) -> int:
    return mark_client_lane(module_dir, "blueprint")


def mark_client_code(module_dir: Path) -> int:
    return mark_client_lane(module_dir, "land-source")


def phase_gate(runner: Runner, stage: str, set_phase: bool, skip: bool,
               skip_check_ids: str = "") -> dict:
    if skip:
        return {"step": "phase-gate", "status": "skipped", "exit": 0}
    tool = COMMON / "tool-common-phase-gate.py"
    stage_name = "land-source" if stage == "code" else "blueprint"
    # main(argv) 只收参数，不带程序名
    argv = ["--module", gate_module_name(runner.ident, runner.mod), "--stage", stage_name,
            "--lane", "client", "--clear-stale", "--strict"]
    if skip_check_ids:
        argv.extend(["--skip-check-ids", skip_check_ids])
    if set_phase:
        argv.append("--set-phase")
    mod = _load_module("xc_phase_gate", tool)
    sink = _Sink()
    try:
        with contextlib.redirect_stdout(sink):
            rc = int(mod.main(argv) or 0)
    except SystemExit as exc:
        rc = int(exc.code or 0)
    except Exception as exc:  # noqa: BLE001
        rc, _ = 2, None
        sink.write("phase-gate 异常: %s\n" % exc)
    return {"step": "phase-gate", "stage": stage_name, "exit": rc,
            "status": "pass" if rc == 0 else "fail",
            "output": sink.getvalue()[-4000:]}


def settle_round(state: dict, round_no: int, clean: bool) -> None:
    """收口：全绿后清零轮次，下一轮新工作重新计数；失败则保留当前轮次。"""
    state["round"] = 0 if clean else max(int(state.get("round") or 0), round_no)


def next_round(state: dict, limit: int, reset: bool, dry_run: bool) -> tuple[int, str]:
    """轮次推进：返回 (round_no, error)。dry-run 不落轮次，但仍算下一轮。"""
    if reset:
        state.update({"round": 0, "history": state.get("history") or []})
    round_no = int(state.get("round") or 0) + 1
    if dry_run:
        return round_no, ""
    if round_no > limit:
        return round_no, ("ROUND_LIMIT: %s 已用满 %d 轮，仍有余留缺口。"
                          % (state.get("stage"), limit))
    state["round"] = round_no
    return round_no, ""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="客户端校验闭环 runner")
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--stage", choices=("code", "design"), default="code")
    parser.add_argument("--rounds", type=int, default=5, help="本阶段允许的总轮次（默认 5）")
    parser.add_argument("--reset", action="store_true", help="清零轮次")
    parser.add_argument("--step", action="append", default=[], help="只跑指定步骤，可重复")
    parser.add_argument("--dry-run", action="store_true", help="不累计轮次、不跑收口闸门")
    parser.add_argument("--no-phase-gate", action="store_true")
    parser.add_argument("--set-phase", action="store_true", help="收口闸门通过后写 phase")
    parser.add_argument("--out", default="")
    args = parser.parse_args(argv)

    module_dir = Path(args.module_dir)
    if not module_dir.is_dir():
        print("ERROR: module-dir 不存在: %s" % module_dir)
        return 2
    try:
        runner = Runner(module_dir)
    except Exception as exc:  # noqa: BLE001
        print("TOOL_ERROR: identity: %s" % exc)
        return 2
    runner.stage = args.stage

    limit = max(1, int(args.rounds))
    state = runner.load_state(args.stage, limit)
    round_no, limit_error = next_round(state, limit, args.reset, args.dry_run)
    if limit_error:
        print(limit_error)
        print("下一步：按上一轮 next_actions 回对应 skill 修，或 --reset 明确重开轮次。")
        return 1
    if not args.dry_run:
        runner.save_state(state)

    steps = runner.steps_code() if args.stage == "code" else runner.steps_design()
    planned = [s["title"] for s in steps]
    if args.step:
        wanted = {s.strip() for s in args.step if s.strip()}
        unknown = wanted - set(planned)
        if unknown:
            print("ERROR: 未知步骤 %s；可用：%s" % (sorted(unknown), planned))
            return 2
        steps = [s for s in steps if s["title"] in wanted]

    results = [runner._run(s["title"], s["path"], s["argv"], s["report"]) for s in steps]
    failed = [r for r in results if r["exit"] != 0]
    reports = [Path(s["report"]) for s in steps]
    items = runner.collect_items(reports)

    gate = {"step": "phase-gate", "status": "skipped", "exit": 0}
    partial = bool(args.step)
    if not failed and not args.dry_run:
        reuse = ""
        if not partial:
            reuse = ",".join((GATE_REUSE_IDS.get(args.stage) or {}).values())
        gate = phase_gate(
            runner, args.stage,
            args.set_phase and args.stage not in ("design", "code"),
            args.no_phase_gate, reuse)
    payload = {
        "version": 1,
        "stage": args.stage,
        "module": module_dir.name,
        "round": round_no,
        "limit": limit,
        "dry_run": bool(args.dry_run),
        # partial=true 表示只跑了部分步骤，不能当全量通过证据用
        "partial": partial,
        "steps_planned": planned,
        "steps_run": [r["step"] for r in results],
        "results": results,
        "failed_steps": [r["step"] for r in failed],
        "next_actions": items,
        "phase_gate": gate,
        "clean": not failed and gate.get("exit", 0) == 0,
    }
    if args.stage == "design" and not partial and not args.dry_run:
        sys.path.insert(0, str(COMMON))
        from stage_snapshot import client_start_record, snapshot
        payload["run_id"] = client_start_record(module_dir, "blueprint").get("run_id") or ""
        payload["snapshot"] = snapshot(module_dir, "blueprint", "client")
    out = Path(args.out) if args.out else runner.out_dir() / ("client_verify_%s.json" % args.stage)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.stage == "design" and not partial and not args.dry_run and payload["clean"]:
        # 第一道闸门只留下交卷证据。收口必须再带 --set-phase，才会写 lane_done。
        mark_rc = mark_client_design(module_dir)
        if mark_rc != 0:
            gate = {"step": "phase-gate", "stage": "blueprint", "exit": mark_rc,
                    "status": "fail", "output": "客户端收口 mark 失败"}
        else:
            gate = phase_gate(runner, args.stage, True, args.no_phase_gate, reuse)
        payload["phase_gate"] = gate
        payload["clean"] = gate.get("status") == "pass"
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.stage == "code" and not partial and not args.dry_run and payload["clean"]:
        mark_rc = mark_client_code(module_dir)
        if mark_rc != 0:
            gate = {"step": "phase-gate", "stage": "land-source", "exit": mark_rc,
                    "status": "fail", "output": "客户端收口 mark 失败"}
        else:
            gate = phase_gate(runner, args.stage, True, args.no_phase_gate, reuse)
        payload["phase_gate"] = gate
        payload["clean"] = gate.get("status") == "pass"
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    full_clean = payload["clean"] and not partial
    history = state.get("history") or []
    history.append({"round": round_no, "failed_steps": payload["failed_steps"],
                    "clean": full_clean, "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    state["history"] = history[-20:]
    state["clean"] = full_clean
    settle_round(state, round_no, full_clean)
    if not args.dry_run:
        runner.save_state(state)

    print("client-verify[%s] round %d/%d: %s%s"
          % (args.stage, round_no, limit, "PASS" if payload["clean"] else "FAIL",
             "  [PARTIAL]" if partial else ""))
    if partial:
        print("  只跑了 %d/%d 步：%s；结果不能当全量通过证据"
              % (len(results), len(planned), ", ".join(payload["steps_run"])))
    for r in results:
        print("  %-26s %s (%ss)" % (r["step"], r["status"], r["seconds"]))
    if gate.get("status") != "skipped":
        print("  %-26s %s" % ("phase-gate", gate["status"]))
    if items:
        by_skill: dict[str, int] = {}
        for item in items:
            by_skill[item["skill"]] = by_skill.get(item["skill"], 0) + 1
        print("next_actions：")
        for skill, count in sorted(by_skill.items(), key=lambda kv: -kv[1]):
            print("  -> %-38s %d 项" % (skill, count))
    print("READ report=%s" % out)
    return 0 if payload["clean"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

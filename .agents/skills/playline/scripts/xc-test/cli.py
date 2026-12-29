#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""xc-test 唯一入口。闸、ID 与产物路径以本工具代码和 skill references 为准。

用法：
  XCT="python3 scripts/xc-test/cli.py"
  $XCT sources --module <module>
  $XCT check   --module <module>
  $XCT run     --module <module> --stage <stage-id>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from adapters import format as format_adapter  # noqa: E402
from core import artifacts, module as module_adapter, paths, sources  # noqa: E402
from core.pipeline import data as data_mod  # noqa: E402
from core.pipeline import flow  # noqa: E402


def _add_module(p: argparse.ArgumentParser) -> None:
    p.add_argument("--module", required=True, help="模块名（run/<module>）")


def _results(path: str) -> list[dict]:
    data = artifacts.read_json(path)
    return data if isinstance(data, list) else data.get("results") or data.get("items") or []


# ── 设计面 ────────────────────────────────────────────────────────────────

def _cmd_sources(args: argparse.Namespace) -> int:
    if args.init:
        path = module_adapter.init_test_config(args.module, change_path=args.change, force=args.force)
        draft = module_adapter.draft_test_config(args.module, args.change)
        print("sources --init: 已写入 %s" % path)
        meta = draft.get("_meta") or {}
        axis = "cai_shen_modes"
        print("features=%s players=%s %s=%s（来源 %s）"
              % (draft.get("features"), draft.get("players"), axis,
                 draft.get(axis), meta.get("mode_source")))
        print("建议全集 suggested_modes=%s；收窄须写非空 cai_shen_modes_note（人确认），"
              "禁止静默改成仅 none；game_def 未声明的模式（如 flip）不可写入"
              % (meta.get("suggested_modes") or draft.get(axis)))
        if meta.get("unsupported_by_base"):
            print("[warn] 基座 %s 知识库只有 %s 模式；%s 需先补基座或由 Agent 从 test-config 删去"
                  % (meta.get("base"), meta.get("base_modes"), meta.get("unsupported_by_base")))
        return 0
    model, problems = sources.load(args.module, change=args.change,
                                   seed=Path(args.seed) if args.seed else None, write=True)
    if args.json:
        print(json.dumps({"module": model.module.as_dict(), "format_commit": model.format.get("commit"),
                          "requirements": len(model.requirements), "kb_cases": len(model.kb_cases),
                          "problems": problems}, ensure_ascii=False, indent=2))
    else:
        print("module=%s base=%s modes=%s players=%s features=%s"
              % (model.module.module, model.module.base, model.module.modes,
                 model.module.players, model.module.features))
        print("format_commit=%s requirements=%d kb_cases=%d"
              % (model.format.get("commit", ""), len(model.requirements), len(model.kb_cases)))
        for problem in problems:
            print("[warn] %s" % problem)
        print("sources: %s" % paths.sources_dir(args.module))
    return 2 if any(p.startswith("base_kb_missing") for p in problems) else 0


def _cmd_check(args: argparse.Namespace) -> int:
    out = flow.check(args.module)
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print("gates: %s" % "，".join("%s=%s" % kv for kv in out["gates"].items()))
        vg = out.get("verify_gates") or {}
        if vg:
            print("verify: %s" % "，".join("%s=%s" % kv for kv in vg.items()))
        # 人读默认只打非绿阶，避免大 census 刷屏；全量看 --json
        pending_stages = [(sid, row) for sid, row in out["stages"].items()
                          if row.get("exec") not in ("passed", "waived")
                          or row.get("data_ready") == "fail"
                          or row.get("fixture_ready") == "fail"]
        print("stages: total=%d pending_or_failed=%d（详情用 --json）"
              % (len(out["stages"]), len(pending_stages)))
        for sid, row in pending_stages[:24]:
            print("  %s design=%s data=%s fixture=%s exec=%s"
                  % (sid, row["design"], row.get("data_ready"), row.get("fixture_ready"), row["exec"]))
        if len(pending_stages) > 24:
            print("  …其余 %d 阶见 --json" % (len(pending_stages) - 24))
        sched = out.get("schedule") or {}
        pool = list(sched.get("wave_pool") or [])
        if pool:
            print("schedule.wave_pool: %s" % "；".join(
                "%s:%s/%s" % (w.get("kind"), w.get("action"), w.get("stage_id"))
                for w in pool[:12]))
        if sched.get("ready_repair"):
            print("schedule.ready_repair: %s" % "、".join(sched["ready_repair"][:8]))
        if sched.get("ready_execute"):
            print("schedule.ready_execute: %s" % "、".join(sched["ready_execute"][:12]))
        if sched.get("failed_exhausted"):
            print("schedule.failed_exhausted: %s" % "、".join(sched["failed_exhausted"][:8]))
        # runnable_now 仅诊断回落；派发真源是 wave_pool
        if sched.get("runnable_now") and not pool:
            print("schedule.runnable_now(diag): %s" % "、".join(sched["runnable_now"][:12]))
        if sched.get("failed_fix") and not sched.get("ready_repair"):
            print("schedule.failed_fix: %s" % "、".join(sched["failed_fix"][:8]))
        if sched.get("blocked"):
            print("schedule.blocked: %s" % "；".join(
                "%s←%s" % (b["stage_id"], "、".join((b.get("pending") or [])[:3]))
                for b in sched["blocked"][:6]))
        if out.get("next"):
            print("next: %s" % out["next"])
        for step in (out.get("next_steps") or [])[1:]:
            print("next: %s" % step)
    return 0 if all(v == "pass" for v in out["gates"].values()) else 1


def _cmd_fan_match(args: argparse.Namespace) -> int:
    """3-req 组合行 × 知识库组合 → fan-match.json；`--apply` 把建议写回「组合匹配」。"""
    from core.pipeline import fan_match
    doc = fan_match.apply(args.module) if args.apply else fan_match.write(args.module)
    if args.json:
        print(json.dumps(doc, ensure_ascii=False, indent=2))
    else:
        for row in doc["rows"]:
            if row.get("problems"):
                print("  [problem] %s %s" % (row["req_id"], "；".join(row["problems"])))
            if "suggestion" in row:
                mark = "" if row["agrees"] else "  ≠ Agent %s" % (row["agent_match"] or "—")
                print("  %s %s %s %s%s" % (row["req_id"], row["suggestion"], row["kb_ref"] or "—",
                                           row["diff_text"], mark))
        for problem in doc["problems"]:
            print("  [problem] %s" % problem)
        extra = " applied=%d" % doc["applied"] if args.apply else ""
        print("fan-match%s: %s → %s" % (extra, " ".join("%s=%d" % kv for kv in doc["summary"].items()),
                                        fan_match.path(args.module).relative_to(paths.ROOT)))
    return 1 if doc["problems"] or any(r.get("problems") for r in doc["rows"]) else 0


def _cmd_draft(args: argparse.Namespace) -> int:
    if args.fill_defaults:
        n = flow.fill_draft_defaults(args.module, args.stage)
        print("draft --fill-defaults: %d file(s)" % n)
        return 0
    for path in flow.draft(args.module, args.stage, refresh_lock=args.refresh_lock):
        print("draft: %s" % path)
    return 0


def _cmd_cases(args: argparse.Namespace) -> int:
    from core.pipeline import case_scaffold
    if args.cases_action != "scaffold":
        print("cases: unknown action %s" % args.cases_action, file=sys.stderr)
        return 2
    try:
        out = case_scaffold.write(args.module, force=args.force)
    except case_scaffold.ScaffoldError as e:
        print("cases scaffold: %s" % e, file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print("cases scaffold: base=%d derived=%d deltas=%s"
              % (out["base_rows"], out["derived_rows"], ",".join(out["deltas"]) or "—"))
        for p in out["paths"]:
            print("  %s" % p)
    return 0


_DATA_NOTE_PREFIXES = (
    "settlement 已按本游 settlement.point=",
    "settlement 番型ID 按本游番表",
    "已按本阶改什么重写",
    "已按改什么",
    "已按连杠次数",
    "番型名改为",
)


def split_data_messages(messages: list[str]) -> tuple[list[str], list[str]]:
    """出稿提示和真错误分开。提示退出码 0；「须改 new」类仍是错误。"""
    notes, errors = [], []
    for message in messages or []:
        if any(str(message).startswith(prefix) for prefix in _DATA_NOTE_PREFIXES):
            notes.append(message)
        else:
            errors.append(message)
    return notes, errors


def _cmd_data(args: argparse.Namespace) -> int:
    from core import paths as pp
    from core.pipeline import gates
    cases = list(args.case or [])
    batch = not cases
    skipped_existing = 0
    if not cases:
        ctx = gates.Ctx(args.module)
        if args.stage:
            for sid in args.stage:
                for c in ctx.stage_cases(sid):
                    cid = c["case_id"]
                    if (args.draft and not args.force
                            and pp.case_scenario(args.module, sid, cid).is_file()):
                        skipped_existing += 1
                        continue
                    cases.append(cid)
        elif args.draft:
            # D1：无 --case/--stage 时批出缺 scenario 的用例
            for c in ctx.cases:
                sp = pp.case_scenario(args.module, c["stage_id"], c["case_id"])
                if not sp.is_file():
                    cases.append(c["case_id"])
        if not cases:
            if skipped_existing:
                print("data: 已存在 scenario，跳过 %d 条（--force 已取消）" % skipped_existing)
                return 0
            print("data: 需 --case / --stage，或 --draft 且存在缺 scenario 的用例", file=sys.stderr)
            return 2
    if skipped_existing:
        print("[data] 已存在 scenario，跳过 %d 条" % skipped_existing)
    # 去重保序
    seen, ordered = set(), []
    for cid in cases:
        if cid not in seen:
            seen.add(cid)
            ordered.append(cid)
    any_err = False
    for cid in ordered:
        try:
            if args.draft:
                messages = flow.data_draft(args.module, cid, force=args.force)
            else:
                if args.force:
                    print("data: --force 仅与 --draft 联用", file=sys.stderr)
                    return 2
                messages = flow.data_render(args.module, cid)
        except (flow.FlowError, data_mod.DataError) as exc:
            if not batch:
                raise
            print("[data] %s: %s" % (cid, exc), file=sys.stderr)
            any_err = True
            continue
        notes, errors = split_data_messages(messages)
        for note in notes:
            print("[data] %s: %s" % (cid, note))
        for err in errors:
            print("[data] %s: %s" % (cid, err), file=sys.stderr)
            any_err = True
    return 1 if any_err else 0


def _cmd_limits(args: argparse.Namespace) -> int:
    doc = flow.limits(args.module, args.case, artifacts.read_json(args.results))
    print("limits: %s %s" % (args.case, doc["status"]))
    for p in doc["problems"]:
        print("  - %s" % p)
    if doc.get("reason"):
        print("  - %s" % doc["reason"])
    return 0 if doc["status"] in ("pass", "skipped") else 1


def _auto_check(args: argparse.Namespace) -> None:
    """fixtures / run 前先刷新闸（`--no-check` 跳过），免得按旧 status 判 fixture_ready。"""
    if args.no_check:
        return
    status = flow.check(args.module)
    st = (status.get("stages") or {}).get(args.stage) or {}
    print("check: %s design=%s" % (args.stage, st.get("design") or "todo"))


def _cmd_fixtures(args: argparse.Namespace) -> int:
    _auto_check(args)
    if args.diagnose:
        rep = flow.diagnose_fixtures(args.module, args.stage)
        for key, row in rep.items():
            print("  [diagnose] %s %s %s" % (key, row["status"], row.get("error") or ""))
        print("预检 fixture → %s（不是证据，不进 index.yaml）" % (paths.diagnostics_dir(args.module) / "4-fixtures"))
        return 0 if all(r["status"] == "generated" for r in rep.values()) else 1
    rep = flow.fixtures(args.module, args.stage)
    for cid, row in rep.items():
        print("  %s %s %s" % (cid, row["status"], row.get("error") or ""))
    reset = [cid for cid, row in rep.items() if row.get("exec_reset")]
    if reset:
        print("fixture 已变、旧回放结果作废（其余用例结果保留）：%s；下一步：run --module %s --stage %s %s"
              % ("、".join(reset), args.module, args.stage, " ".join("--case %s" % c for c in reset)))
    return 0 if all(r["status"] == "generated" for r in rep.values()) else 1


# ── 验证面 ────────────────────────────────────────────────────────────────

def _cmd_run(args: argparse.Namespace) -> int:
    from core.pipeline import run as run_mod
    from core.pipeline import state as state_mod
    require_debug = not bool(getattr(args, "allow_release_so", False))
    if args.diagnose:
        out = run_mod.diagnose(args.module, args.stage, so=args.so, allow_temp_so=args.allow_temp_so,
                               require_debug=require_debug, image=args.image, only=args.case or None)
        for row in out["rows"]:
            print("  [diagnose] %s/%dp %s %s" % (row["case_id"], row["players"], row["result"], row["summary"] or ""))
        for problem in state_mod.engine_exit_problems(out["rows"]):
            print("  [problem] %s" % problem)
        print("预检回放：不写 run-result / state，不计 passed")
        return 0 if all(r["result"] == "pass" for r in out["rows"]) else 1
    if args.regression:
        doc = run_mod.run_regression(args.module, stage=args.stage, so=args.so, allow_temp_so=args.allow_temp_so,
                                     require_debug=require_debug, image=args.image)
        for row in doc["items"]:
            print("  [regression] %s/%dp %s%s%s" % (row["case_id"], row["players"], row["result"],
                                                    " 回归" if row["regressed"] else "",
                                                    " fixture已变" if row["fixture_changed"] else ""))
        print("regression: %d/%d 回归 → %s" % (doc["regressed"], doc["total"], paths.regression_result(args.module)))
        return 0 if not doc["regressed"] and not any(r["fixture_changed"] for r in doc["items"]) else 1
    if not args.stage:
        print("run 需 --stage（或 --regression）", file=sys.stderr)
        return 2
    _auto_check(args)
    out = run_mod.run(args.module, args.stage, so=args.so, allow_temp_so=args.allow_temp_so,
                      require_debug=require_debug, image=args.image, only=args.case or None,
                      rerun=args.rerun)
    skipped = out.get("skipped") or []
    if len(skipped) > 5:
        print("  沿用上次通过 %d 条（场景未改、程序未换）" % len(skipped))
    else:
        for row in skipped:
            print("  %s/%dp 沿用上次通过（场景未改、程序未换）" % (row["case_id"], row["players"]))
    for row in out["rows"]:
        print("  %s/%dp %s %s" % (row["case_id"], row["players"], row["result"], row["summary"] or ""))
    for problem in state_mod.engine_exit_problems(out["rows"]):
        print("  [problem] %s" % problem)
    print("run: %s exec=%s fix_attempt=%d formal_so=%s"
          % (out["stage_id"], out["exec"], out["fix_attempt"], out["formal_so"]))
    return 0 if out["exec"] == "passed" else 1


def _cmd_record(args: argparse.Namespace) -> int:
    if not args.results and not args.diagnosis:
        print("record 需 --results 或 --diagnosis", file=sys.stderr)
        return 2
    if args.diagnosis:
        doc = flow.diagnosis(args.module, args.stage, _results(args.diagnosis))
        print("diagnosis: %d 条 → %s" % (len(doc["items"]), paths.diagnosis_path(args.module)))
        if not args.results:
            return 0
    results = _results(args.results)
    bad = flow.manual_pass_problems(args.module, results)
    if bad:
        print("record 拒收：\n  " + "\n  ".join(bad), file=sys.stderr)
        return 2
    out = flow.record(args.module, args.stage, results)
    print("record: %s exec=%s fix_attempt=%d" % (out["stage_id"], out["exec"], out["fix_attempt"]))
    return 0 if out["exec"] == "passed" else 1


def _cmd_env(args: argparse.Namespace) -> int:
    """1-test-env：回放通道 + host + so_action → replay-table/1-env/。"""
    from core.pipeline import env as env_mod
    out = env_mod.check(args.module)
    print(
        "env: status=%s replay_ready=%s so_action=%s report=%s"
        % (
            out["status"],
            out.get("replay_ready"),
            out.get("so_action"),
            paths.env_dir(args.module) / "report.md",
        )
    )
    for item in out.get("items") or []:
        print("  %s=%s %s" % (item.get("id"), item.get("status"), item.get("note")))
    return 0 if out.get("status") == "pass" else 1


def _cmd_report(args: argparse.Namespace) -> int:
    flow.report(args.module)
    print("report: %s" % paths.run_report(args.module))
    return 0


def _cmd_so_prep(args: argparse.Namespace) -> int:
    """2-test-so-prep：按 env.so_action 调度 → replay-table/2-so/。"""
    from core.pipeline import so_prep
    try:
        out = so_prep.prepare(
            args.module,
            game_id=args.game_id,
            compile=not args.no_compile,
            reuse_cache=args.reuse_cache,
            rebuild=bool(getattr(args, "rebuild", False)),
            publish=bool(getattr(args, "publish", False)) and not args.no_publish,
            up=args.up,
        )
    except so_prep.SoPrepError as exc:
        print("so-prep: %s" % exc, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print("so-prep: game_id=%s" % out["game_id"])
        if out.get("code_root"):
            print("  code_root=%s" % out["code_root"])
        if out.get("series_dir"):
            se = out.get("series_ensure") or {}
            print("  series=%s (%s)" % (out["series_dir"], se.get("action") or "-"))
        if out.get("cmake_ensure"):
            print("  cmake=%s" % (out["cmake_ensure"].get("action") or "-"))
        if out.get("compile_via"):
            print("  compile_via=%s" % out["compile_via"])
        if out.get("rebuild"):
            print("  rebuild=true")
        if out.get("cleared_so"):
            for path in out["cleared_so"]:
                print("  cleared=%s" % path)
        for path in out.get("ignored_so") or []:
            print("  ignored_so=%s（非本 game_id，未选用）" % path)
        print("  cache=%s" % out["cache_source"])
        print("  so=%s" % out["so_path"])
        if out.get("publish_dir"):
            print("  publish=%s" % out["publish_dir"])
    return 0


def _cmd_advance(args: argparse.Namespace) -> int:
    from core.pipeline import advance as advance_mod
    out = advance_mod.advance(args.module, mode=args.mode)
    print("advance: mode=%s step=%s" % (out["mode"], out["step"]))
    if out.get("next"):
        print("next: step=%s %s (%s)" % (out["next"]["step"], out["next"]["id"], out["next"]["skill"]))
    else:
        print("next: done")
    print("progress: %s" % paths.progress_path(args.module))
    return 0


def _cmd_topo_run(args: argparse.Namespace) -> int:
    out = flow.topo_run(args.module, max_iters=args.max_iters, dry_run=args.dry_run)
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print("topo_run: iters=%s ran=%d unlocked=%d drafted=%d fixtures=%d errors=%d" % (
            out.get("iters"), len(out.get("ran") or []), len(out.get("unlocked") or []),
            len(out.get("drafted") or []), len(out.get("fixtures") or []), len(out.get("errors") or [])))
        print("coverage: %s" % out.get("coverage"))
        for sid in out.get("ran") or []:
            print("  ran %s" % sid)
        for err in out.get("errors") or []:
            print("  err %s" % err, file=sys.stderr)
    return 0 if not out.get("errors") else 1


def _cmd_promote(args: argparse.Namespace) -> int:
    if args.apply:
        out = flow.promote_apply(args.module)
        print("promote --apply: 写入 %d 条 → %s" % (len(out["applied"]), paths.kb_evolve_record(args.module)))
        for cid, why in out["skipped"].items():
            print("  跳过 %s：%s" % (cid, why))
        if out["applied"]:
            print("已重锁 1-sources" if out.get("relocked") else "下一步：sources 重锁 1-sources")
            from core import kb_catalog
            kb_probs = out.get("kb_check") or kb_catalog.check()
            for problem in kb_probs:
                print("[kb] %s" % problem)
            for warn in out.get("kb_warns") or kb_catalog.warnings():
                print("[kb-warn] %s" % warn)
            if kb_probs:
                print("promote 后 kb --check 未过（先 kb --write / 消冲突）")
                return 1
            print("下一步：核对 _common/CONSUME.md 与操作清单/挂阶（见 skill 必查）")
        return 0 if not out["skipped"] else 1
    if not args.kind:
        print("promote: 没有 --kind，不生成计划。先逐条定种，再 --kind CASE=confirm|fix|add",
              file=sys.stderr)
        return 2
    kinds = {}
    for spec in args.kind or []:
        cid, sep, kind = str(spec).partition("=")
        if not sep or not cid.strip() or kind.strip() not in flow.PROMOTE_KINDS:
            print("--kind 须形如 CASE=%s: %s" % ("|".join(flow.PROMOTE_KINDS), spec), file=sys.stderr)
            return 2
        kinds[cid.strip()] = kind.strip()
    targets = {}
    for spec in args.target_base or []:
        cid, sep, base = str(spec).partition("=")
        if not sep or not cid.strip() or not base.strip():
            print("--target-base 须形如 CASE=BASE: %s" % spec, file=sys.stderr)
            return 2
        targets[cid.strip()] = base.strip()
    doc = flow.promote_plan(args.module, kinds, targets, kind_by=getattr(args, "kind_by", None) or "agent")
    print("promote: %d 条 → %s" % (len(doc["items"]), paths.promote_path(args.module)))
    return 0


# ── 知识库 / 基础设施 ──────────────────────────────────────────────────────

def _cmd_kb(args: argparse.Namespace) -> int:
    """KB 标准生成/校验：卡 → index → 家族/操作目录。"""
    from core import kb_catalog, registry

    write = bool(args.write)
    bases = args.base or kb_catalog.game_bases()
    features = args.feature or list(registry.names())
    errors = changed = 0
    for base in bases:
        for feature in features:
            if not (paths.base_dir(base) / feature / "index.md").is_file():
                continue
            argv = ["--base", base, "--feature", feature, "--write" if write else "--check"]
            rc = registry.hook(feature, "cardgen_main")(argv)
            if rc == 2:
                errors += 1
            elif rc == 1:
                changed += 1
    if write:
        problems = kb_catalog.write(args.module)
        if args.module:
            sources.load(args.module, write=True)
    else:
        problems = kb_catalog.check()
    for problem in problems:
        print("[kb] %s" % problem)
    for warn in kb_catalog.warnings():
        print("[kb-warn] %s" % warn)
    if errors:
        print("kb: error（%d 个基座/feature 生成失败）" % errors)
        return 2
    if problems or changed:
        print("kb: fail（%d 个待更新，%d 个目录问题）" % (changed, len(problems)))
        return 1
    print("kb: pass（bases=%s features=%s）" % (",".join(bases), ",".join(features)))
    return 0


def _feature_doc(key: str) -> int:
    """`features --doc <type>`：插件 feature.yaml + README.md + 知识库 `_common/<name>/` 文档清单。"""
    for path in sorted((HERE / "features").glob("*/feature.yaml")):
        doc = artifacts.read_yaml(path) or {}
        if key.lower() not in {str(doc.get("name") or path.parent.name).lower(), str(doc.get("type") or "").lower()}:
            continue
        print("## KB 优先（全类型）\n")
        print("- `kb_first`：默认 true；有同名同功能 → exact，仅无卡/功能不同 → new")
        print("- `new_requires_kb`：false（默认）=new 自写→全绿 promote；true=须先补 KB（遗留，见 ladder/req-coverage）\n")
        print("## feature.yaml（%s）\n" % path.relative_to(paths.ROOT))
        print(artifacts.read_text(path).rstrip() + "\n")
        readme = path.parent / "README.md"
        if readme.is_file():
            print("## 插件文档（%s）\n" % readme.relative_to(paths.ROOT))
            print(artifacts.read_text(readme).rstrip() + "\n")
        kb_docs = sorted((paths.KB_ROOT / "_common" / path.parent.name).rglob("*.md"))
        ladder = paths.KB_ROOT / "_common" / "ladder"
        ladder_docs = []
        if ladder.is_dir():
            for name in ("req-coverage.md", "new-game-onboarding.md", "ladder-list.md", "README.md"):
                p = ladder / name
                if p.is_file():
                    ladder_docs.append(p)
        if kb_docs or ladder_docs:
            print("## 知识库文档\n")
            for p in kb_docs:
                print("- %s" % p.relative_to(paths.ROOT))
            if ladder_docs:
                print("\n## ladder（覆盖 / KB 优先，必读）\n")
                for p in ladder_docs:
                    print("- %s" % p.relative_to(paths.ROOT))
        return 0
    print("[invalid] 未注册的插件类型: %s" % key, file=sys.stderr)
    return 2


def _cmd_features(args: argparse.Namespace) -> int:
    if args.doc:
        return _feature_doc(args.doc)
    print("| feature | type | scenario_kind | scope | assertion_profiles |")
    print("| --- | --- | --- | --- | --- |")
    for path in sorted((HERE / "features").glob("*/feature.yaml")):
        doc = artifacts.read_yaml(path) or {}
        print("| %s | %s | %s | %s | %s |" % (
            doc.get("name"), doc.get("type"), doc.get("scenario_kind"), doc.get("scenario_scope"),
            ",".join(doc.get("allowed_assertion_profiles") or [])))
    return 0


def _cmd_format(args: argparse.Namespace) -> int:
    action = args.format_action
    if action == "init":
        path = format_adapter.init_config(args.user, args.token, url=args.url,
                                          global_scope=args.global_scope)
        print("format 凭据已写入: %s" % path)
        return 0
    if action == "status":
        print(json.dumps(format_adapter.status(), ensure_ascii=False, indent=2))
        return 0
    if action == "sync":
        doc = format_adapter.sync(args.module, commit=args.commit,
                                  seed=Path(args.seed) if args.seed else None)
        print("format synced: commit=%s files=%s" % (doc["commit"], doc["files"]))
        return 0
    if action == "prune":
        removed = format_adapter.prune(args.keep)
        print("pruned: %s" % (removed or "无"))
        return 0
    raise SystemExit("未知 format 动作")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="xc-test", description="测试管线统一入口")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("sources", help="锁 1-sources（含 ladder.yaml / taxonomy.yaml / kb-catalog.json）")
    _add_module(p)
    p.add_argument("--init", action="store_true", help="生成 blueprint/test/test-config.yaml 草稿")
    p.add_argument("--force", action="store_true", help="与 --init 联用：覆盖已有 test-config")
    p.add_argument("--change")
    p.add_argument("--seed")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=_cmd_sources)

    p = sub.add_parser("check", help="设计闸 + data/fixture 就绪 → 7-check/{status,coverage}.json / PLAN.md")
    _add_module(p)
    p.add_argument("--json", action="store_true")
    p.add_argument("--exit-code", action="store_true",
                   help="兼容参数；check 默认已按设计四闸全绿返 0、否则返 1")
    p.set_defaults(func=_cmd_check)

    p = sub.add_parser("fan-match", help="3-req 组合行 × 知识库 composition.md → runtime/test/3-req/fan-match.json（机械建议）")
    _add_module(p)
    p.add_argument("--json", action="store_true")
    p.add_argument("--apply", action="store_true",
                   help="把建议写回 requirements.md「组合匹配」并刷新 json（只改该列）")
    p.set_defaults(func=_cmd_fan_match)

    p = sub.add_parser("cases", help="4-case 脚手架（base-cases.md + derived-cases.md）")
    csub = p.add_subparsers(dest="cases_action", required=True)
    cs = csub.add_parser("scaffold", help="按 kb-catalog / 3-req / assets / fan-match 生成用例表")
    _add_module(cs)
    cs.add_argument("--force", action="store_true", help="覆盖已有 4-case")
    cs.add_argument("--json", action="store_true")
    cs.set_defaults(func=_cmd_cases)

    p = sub.add_parser("draft", help="写缺失的阶段 / 用例 index.md 草稿（不覆盖）")
    _add_module(p)
    p.add_argument("--stage", action="append", default=None)
    p.add_argument("--refresh-lock", action="store_true", help="Agent 复核后更新草稿时阶梯清单行哈希")
    p.add_argument("--fill-defaults", action="store_true",
                   help="用 assets 差异 / 阶必须看见填充已有草稿中的占位（可重复）")
    p.set_defaults(func=_cmd_draft)

    p = sub.add_parser("data", help="scenario.md[+settlement.md]：--draft 出稿 / --render 重渲染状态行")
    _add_module(p)
    p.add_argument("--case", action="append", default=[],
                   help="用例 ID（可重复）；与 --stage 可并用")
    p.add_argument("--stage", action="append", default=None,
                   help="阶段 ID：批处理该阶全部用例（可重复）")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--draft", action="store_true",
                   help="出稿；无 --case/--stage 时批出缺 scenario 的用例")
    g.add_argument("--render", action="store_true")
    p.add_argument("--force", action="store_true",
                   help="已废弃（adapt 移除）；保留参数但会报错")
    p.set_defaults(func=_cmd_data)

    p = sub.add_parser("limits", help="Agent 限制核对结果（json）→ limits-check.json")
    _add_module(p)
    p.add_argument("--case", required=True)
    p.add_argument("--results", required=True)
    p.set_defaults(func=_cmd_limits)

    p = sub.add_parser("fixtures", help="本阶 scenario[+settlement] → 4-fixtures/{case_id}/{N}p/")
    _add_module(p)
    p.add_argument("--stage", required=True)
    p.add_argument("--diagnose", action="store_true", help="预检：data_ready 即编码到 diagnostics/4-fixtures/")
    p.add_argument("--no-check", action="store_true", help="跳过编码前自动 check")
    p.set_defaults(func=_cmd_fixtures)

    p = sub.add_parser("run", help="本阶 4-fixtures → 回放 → 5-run/run-result.json / state.json")
    _add_module(p)
    p.add_argument("--stage", help="阶段ID（--regression 时可省）")
    p.add_argument("--case", action="append", default=[], help="只跑指定用例（可重复）")
    p.add_argument("--so", help="SO 文件（默认读 2-so 下 debug Logic）")
    p.add_argument("--allow-temp-so", action="store_true", help="允许 temp SO（仅 smoke，不计 passed）")
    p.add_argument("--allow-release-so", action="store_true",
                   help="允许非 debug（默认只要 debug）")
    p.add_argument("--image", help="autogp 镜像")
    p.add_argument("--rerun", action="store_true", help="修复复跑：证据写 6-fixed/replay-rerun/")
    p.add_argument("--diagnose", action="store_true", help="回放预检 fixture，不写 state")
    p.add_argument("--regression", action="store_true", help="只回放 regression.yaml → 5-run/regression-result.json")
    p.add_argument("--no-check", action="store_true", help="跳过回放前自动 check")
    p.set_defaults(func=_cmd_run)

    p = sub.add_parser("record", help="外部回放结果 → run-result.json / state.json / report.md")
    _add_module(p)
    p.add_argument("--stage", required=True)
    p.add_argument("--results", help="回放结果 json 数组")
    p.add_argument("--diagnosis", help="失败分类 json → 6-fixed/diagnosis.json")
    p.set_defaults(func=_cmd_record)

    p = sub.add_parser("report", help="5-run/report.md + 验证 PLAN.md")
    _add_module(p)
    p.set_defaults(func=_cmd_report)

    p = sub.add_parser(
        "so-prep",
        help="2-test-so-prep：按 1-env so_action 调度 → 2-so；默认尊重 env，--rebuild 强制编译",
    )
    _add_module(p)
    p.add_argument("--game-id", dest="game_id", default=None, help="默认与 --module 相同")
    p.add_argument("--reuse-cache", action="store_true",
                   help="禁止编译；仅当 land-source/runtime/build_context 已有本 game_id SO 时拷到 2-so")
    p.add_argument("--no-compile", action="store_true", help="同 --reuse-cache")
    p.add_argument("--rebuild", action="store_true",
                   help="强制再编一次并覆盖 replay-table/2-so/（fixcode 改完 Logic 后必用；不可与 --reuse-cache 同开）")
    p.add_argument("--publish", action="store_true",
                   help="额外镜像到 OUTPUT_ROOT/<game>/requirements/replay-table/2-so/（默认不写）")
    p.add_argument("--no-publish", action="store_true",
                   help="不镜像到 OUTPUT_ROOT（默认即如此）")
    p.add_argument("--up", action="store_true",
                   help="需要编译时，编译后启动/刷新该 stack")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=_cmd_so_prep)

    p = sub.add_parser("env", help="1-test-env：回放通道核心流 + host + so_action → replay-table/1-env/")
    _add_module(p)
    p.set_defaults(func=_cmd_env)

    p = sub.add_parser("advance", help="case-advance：env → so-prep → 推进 progress")
    _add_module(p)
    p.add_argument("--mode", default="advance", choices=("advance", "rerun_all", "done"))
    p.set_defaults(func=_cmd_advance)

    p = sub.add_parser(
        "topo-run",
        help="有序推进：refresh/unlock → fixtures → run（按依赖 runnable）",
    )
    _add_module(p)
    p.add_argument("--max-iters", type=int, default=80)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=_cmd_topo_run)

    p = sub.add_parser("promote", help="定种后写入 promote.json；没有 --kind 不生成计划；--apply 回写知识库")
    _add_module(p)
    p.add_argument("--apply", action="store_true", help="confirm 不改卡；fix 备份覆盖原卡；add 新卡 + index.md 行（派生另挂阶）；写入后重锁 1-sources")
    p.add_argument("--kind", action="append", metavar="CASE=KIND",
                   help="改判回写种类（可重复），如 YN-FAN-MENQING=confirm；按种类规则即时校验")
    p.add_argument("--kind-by", default="agent", choices=("agent",),
                   help="定种来源。缺省为 agent")
    p.add_argument("--target-base", action="append", default=[], dest="target_base", metavar="CASE=BASE",
                   help="改判 add 写入库（可重复），如 CASE=<base>；默认 target_base=module（游戏库）")
    p.set_defaults(func=_cmd_promote)

    p = sub.add_parser("kb", help="KB 标准生成/校验：卡/index/家族目录/操作清单")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true")
    g.add_argument("--write", action="store_true")
    p.add_argument("--module", default=None, help="--write 时同步刷新该模块 1-sources")
    p.add_argument("--base", action="append", default=[], help="基座（可重复；默认全部游戏基座）")
    p.add_argument("--feature", action="append", default=[], help="feature（可重复；默认全部类型插件）")
    p.set_defaults(func=_cmd_kb)

    p = sub.add_parser("features", help="feature 元数据")
    p.add_argument("--doc", help="类型码或插件名：输出 feature.yaml、插件文档与知识库文档清单")
    p.set_defaults(func=_cmd_features)

    p = sub.add_parser("format", help="game_format 源")
    fsub = p.add_subparsers(dest="format_action", required=True)
    f = fsub.add_parser("init")
    f.add_argument("--user", required=True)
    f.add_argument("--token", required=True)
    f.add_argument("--url", default=format_adapter.DEFAULT_URL)
    f.add_argument("--global", dest="global_scope", action="store_true")
    f.set_defaults(func=_cmd_format)
    fsub.add_parser("status").set_defaults(func=_cmd_format)
    f = fsub.add_parser("sync")
    _add_module(f)
    f.add_argument("--commit")
    f.add_argument("--seed")
    f.set_defaults(func=_cmd_format)
    f = fsub.add_parser("prune")
    f.add_argument("--keep", type=int, default=3)
    f.set_defaults(func=_cmd_format)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except format_adapter.FormatAuthMissing as exc:
        print("[format_auth_missing] %s" % exc, file=sys.stderr)
        return 2
    except module_adapter.InputError as exc:
        print("[input] %s" % exc, file=sys.stderr)
        return 2
    except (flow.FlowError, data_mod.DataError) as exc:
        print("[flow] %s" % exc, file=sys.stderr)
        return 2
    except format_adapter.FormatError as exc:
        print("[format] %s" % exc, file=sys.stderr)
        return 1
    except (FileNotFoundError, KeyError) as exc:
        print("[missing] %s" % exc, file=sys.stderr)
        return 2
    except ValueError as exc:
        print("[invalid] %s" % exc, file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        from execution.autogp import BackendError
        if isinstance(exc, BackendError):
            print("[backend] %s" % exc, file=sys.stderr)
            return 1
        raise


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-

# @xc.asset id: tool-eslint-check
# @layer: tool
# @stage: ci
# @profile: -
# @purpose: land-source 客户端 ESLint 检测与自动修复
# @owners: tools
# @xc.role: generic-engine

"""对指定 client_res_id 资源包的 .ts 文件跑 ESLint 检测，--fix 自动修复，输出剩余问题。

Usage:
  py -3 tool-eslint-check.py --game-id <game_id> --client-res-id <client_res_id> --code-root <client_root>
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# npx 首次解析/冷启动可能很慢，但绝不允许无限挂住通道
ESLINT_TIMEOUT = 600

if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def eslint_launcher(code_root: Path) -> list[str]:
    """定位 eslint 可执行文件（跨平台）。

    优先项目本地 node_modules/.bin/eslint（Windows 为 eslint.cmd），
    其次 PATH 上解析到的 npx（Windows 为 npx.cmd）；裸 "npx" 在 Windows
    下无法被 subprocess 解析（WinError 2），必须用绝对路径。
    """
    local = code_root / "node_modules" / ".bin" / ("eslint.cmd" if os.name == "nt" else "eslint")
    if local.is_file():
        return [str(local)]
    npx = shutil.which("npx")
    if npx:
        return [npx, "eslint"]
    return ["npx", "eslint"]


def run_eslint(code_root: Path, res_id: str, fix: bool = False,
               targets: list[str] | None = None) -> tuple[int, str]:
    target_list = targets or [f"assets/{res_id}"]
    cmd = eslint_launcher(code_root)
    if fix:
        cmd.append("--fix")
    cmd += ["--ext", ".ts", *target_list]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(code_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=ESLINT_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, str(exc)
    return proc.returncode, (proc.stdout + "\n" + proc.stderr).strip()


def _targets_from_plan(plan_path: Path, code_root: Path) -> list[str]:
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    out = []
    for item in plan.get("entries") or []:
        if item.get("action") not in ("edit", "create", "regenerate"):
            continue
        rel = str(item.get("file") or "").replace("\\", "/").lstrip("./")
        if rel and (code_root / rel).is_file():
            out.append(rel)
    return sorted(set(out))


def parse_errors(output: str) -> list[dict]:
    errors: list[dict] = []
    current_file = ""
    # ESLint 默认 formatter：文件路径单独一行，随后是 "  行:列  error  描述" 的明细行
    detail_re = re.compile(r"^\s*(\d+):(\d+)\s+(error|warning)\s+(.*)$")
    for raw_line in output.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        if not line.startswith((" ", "\t")) and stripped.endswith((".ts", ".tsx", ".js")):
            current_file = stripped
            continue
        m = detail_re.match(line)
        if m:
            if m.group(3) != "error":
                continue
            errors.append({
                "file": current_file,
                "line": m.group(1),
                "column": m.group(2),
                "severity": m.group(3),
                "message": m.group(4).strip(),
            })
            continue
        # 兼容单行 formatter：path:line:col  error  message
        if " error " not in line.lower():
            continue
        parts = stripped.split(None, 2)
        if len(parts) < 3:
            continue
        location, severity, msg = parts[0], parts[1], parts[2]
        if severity != "error":
            continue
        location_parts = location.rsplit(":", 1)
        if len(location_parts) != 2:
            continue
        file_path, line_col = location_parts
        errors.append({
            "file": file_path,
            "line": line_col.split(":")[0],
            "severity": severity,
            "message": msg.strip(),
        })
    return errors


def _rel_path(raw: str, code_root: Path) -> str:
    path = Path(str(raw or ""))
    try:
        if path.is_absolute():
            return path.resolve().relative_to(code_root.resolve()).as_posix()
    except Exception:  # noqa: BLE001
        pass
    return str(raw or "").replace("\\", "/").lstrip("./")


def error_fingerprint(err: dict, code_root: Path) -> dict:
    """忽略行号，用 文件 + 规则 + 归一化文案 定位存量错误。"""
    message = " ".join(str(err.get("message") or "").split())
    parts = message.split(" ")
    rule = parts[-1] if parts else ""
    if "/" not in rule:
        rule = ""
    text = " ".join(parts[:-1]) if rule else message
    return {"file": _rel_path(err.get("file"), code_root), "rule": rule, "text": text}


def load_baseline(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    counts: dict[tuple[str, str, str], int] = {}
    for item in data.get("errors") or []:
        key = (str(item.get("file") or ""), str(item.get("rule") or ""), str(item.get("text") or ""))
        counts[key] = counts.get(key, 0) + int(item.get("count") or 1)
    return counts


def apply_baseline(errors: list[dict], baseline: dict, code_root: Path) -> tuple[list[dict], int, int]:
    """返回 (新增错误, baseline 命中数, baseline 中已消失数)。"""
    counts = dict(baseline)
    new_errors: list[dict] = []
    matched = 0
    for err in errors:
        fp = error_fingerprint(err, code_root)
        key = (fp["file"], fp["rule"], fp["text"])
        if counts.get(key, 0) > 0:
            counts[key] -= 1
            matched += 1
        else:
            new_errors.append(err)
    return new_errors, matched, sum(counts.values())


def write_baseline(path: Path, errors: list[dict], code_root: Path) -> list[dict]:
    grouped: dict[tuple[str, str, str], dict] = {}
    for err in errors:
        fp = error_fingerprint(err, code_root)
        key = (fp["file"], fp["rule"], fp["text"])
        if key not in grouped:
            grouped[key] = {**fp, "count": 0}
        grouped[key]["count"] += 1
    items = sorted(grouped.values(), key=lambda x: (x["file"], x["rule"], x["text"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "version": 1,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "errors": items,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return items


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--game-id", required=True, help="服务端模块/玩法 id（兼容旧调用）")
    p.add_argument("--client-res-id", default="", help="客户端 bundle id（client_res_id）；缺省回落 --game-id")
    p.add_argument("--code-root", required=True)
    p.add_argument("--out", default=None)
    p.add_argument("--gate", action="store_true", help="仍有 ESLint error 时返回非 0")
    p.add_argument("--no-fix", action="store_true", help="闸门模式：只检查，不执行 --fix")
    p.add_argument("--from-plan", default="", help="client_action_plan.json；只检查 edit/create 文件")
    p.add_argument("--allow-files", default="", help="逗号分隔的允许文件（相对 code_root 或绝对路径）")
    p.add_argument("--baseline", default="", help="ESLint 存量错误基线 JSON；只阻断新增错误")
    p.add_argument("--write-baseline", action="store_true", help="把当前剩余错误写成基线")
    args = p.parse_args(argv)

    code_root = Path(args.code_root).resolve()
    if not code_root.is_dir():
        print(f"[ERROR] code_root 不存在: {code_root}", flush=True)
        return 1

    res_id = args.client_res_id.strip() or args.game_id
    targets: list[str] | None = None
    if args.from_plan or args.allow_files:
        targets = []
        if args.from_plan:
            plan_path = Path(args.from_plan)
            if plan_path.is_file():
                targets.extend(_targets_from_plan(plan_path, code_root))
            else:
                print(f"[WARN] --from-plan 不存在: {plan_path}", flush=True)
        if args.allow_files:
            for item in args.allow_files.split(","):
                item = item.strip().lstrip("./")
                if item and (code_root / item).is_file():
                    targets.append(item)
        targets = sorted(set(targets))
        if not targets:
            print("[WARN] 没有允许文件，退回整包检查", flush=True)
            targets = None
    # 第一步：检测
    print(f"[STEP 1] ESLint 检测 {targets or ('assets/' + res_id)} ...", flush=True)
    rc1, out1 = run_eslint(code_root, res_id, targets=targets)
    initial_errors = parse_errors(out1)
    tool_error = rc1 != 0 and not initial_errors

    # 第二步：--fix 自动修复（--no-fix 时跳过）
    if initial_errors and not args.no_fix:
        print("[STEP 2] ESLint --fix 尝试自动修复 ...", flush=True)
        rc_fix, _ = run_eslint(code_root, res_id, fix=True, targets=targets)

        # 第三步：修复后重新检测
        print("[STEP 3] 修复后重新检测 ...", flush=True)
        rc2, out2 = run_eslint(code_root, res_id, targets=targets)
        remaining_errors = parse_errors(out2)
        tool_error = tool_error or (rc2 != 0 and not remaining_errors)
    elif args.no_fix:
        remaining_errors = initial_errors
    else:
        remaining_errors = []

    fixed_count = len(initial_errors) - len(remaining_errors)

    baseline_path = Path(args.baseline) if args.baseline else None
    if args.write_baseline:
        if baseline_path is None:
            print("[ERROR] --write-baseline 需要 --baseline 路径", flush=True)
            return 2
        items = write_baseline(baseline_path, remaining_errors, code_root)
        print("BASELINE %s（%d 条）" % (baseline_path, sum(item["count"] for item in items)))
    baseline = load_baseline(baseline_path) if baseline_path else {}
    new_errors, baseline_matched, baseline_fixed = apply_baseline(remaining_errors, baseline, code_root)

    report = {
        "status": "TOOL_ERROR" if tool_error else ("PASS" if not new_errors else "HAS_REMAINING"),
        "tool_error": tool_error,
        "initial_errors": len(initial_errors),
        "fixed_by_eslint": fixed_count,
        "remaining_errors": len(new_errors),
        "remaining": new_errors,
        "baseline_errors": len(remaining_errors) - len(new_errors),
        "baseline_total": sum(baseline.values()),
        "baseline_matched": baseline_matched,
        "baseline_fixed": baseline_fixed,
        "baseline": str(baseline_path) if baseline_path else "",
    }

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # 输出摘要
    print(f"\n初始: {len(initial_errors)} 处, ESLint 自动修复: {fixed_count} 处, "
          f"剩余: {len(remaining_errors)} 处（baseline 命中 {baseline_matched}，新增 {len(new_errors)}）")
    for err in new_errors:
        print(f"  [TODO] {err['file']}:{err['line']}  {err['message']}")
    if tool_error:
        print("[ERROR] ESLint 执行失败或输出无法解析", flush=True)
    elif not new_errors and baseline_matched:
        print(f"ESLint 无新增错误（baseline 命中 {baseline_matched} 处）", flush=True)
    elif not new_errors:
        print("ESLint 全部通过", flush=True)
    if args.gate and (tool_error or new_errors):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
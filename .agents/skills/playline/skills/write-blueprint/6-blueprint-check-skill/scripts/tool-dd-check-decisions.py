# -*- coding: utf-8 -*-
"""设计口径裁定表校验（只验结构与闭环状态，不做语义判断）。

缺 blueprint/runtime/design_decisions.yaml → 阻断（有设计冲突时必须逐条裁定）。
每条：id / question / authority / decision / landing / evidence / status / code_status
  - 只校验 landing 等于 --stage 的条目（其余阶段跳过，由该阶段自校验）
  - status=open      → 未裁定：本阶段可修，必须当场裁定
  - status=deferred  → 只允许 landing=framework（外部依赖），必须写 defer_reason
  - status=decided   → evidence 的 file#symbol 必须可核对；affected_files 里的非权威篇必须写「归属：<id>」
报告：blueprint/runtime/decisions_check.md
"""

import argparse
import io
import glob
import re
import os
import sys
from pathlib import Path

_COMMON = next(
    (x / "scripts" / "common" for x in Path(__file__).resolve().parents
     if (x / "scripts" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

import yaml

LANDING = {"contract", "blueprint", "land-source", "framework"}
STATUS = {"decided", "deferred", "open"}
CODE_STATUS = {"done", "pending"}


def read(path):
    if not os.path.isfile(path):
        return ""
    return io.open(path, encoding="utf-8-sig", errors="replace").read()


def _check_evidence(module_dir, did, evidence, issues):
    """evidence 形如 `dd_step_result#CheckCap`：文件存在且符号出现。"""
    if evidence.startswith("code:"):
        return  # 代码侧证据由 land-source 自校验（断言/契约），这里不解析
    if "#" not in evidence:
        issues.append("%s.evidence 需写成 `文件#符号` 或 `code:<符号>`：%r" % (did, evidence))
        return
    rel, symbol = evidence.split("#", 1)
    path = rel if os.path.isabs(rel) else os.path.join(module_dir, rel.replace("\\", "/"))
    if not os.path.isfile(path):
        issues.append("%s.evidence 文件不存在：%s" % (did, rel))
        return
    text = io.open(path, encoding="utf-8-sig", errors="replace").read()
    if symbol and symbol not in text:
        issues.append("%s.evidence 符号不在 %s 里：%s" % (did, rel, symbol))


def _check_pointer(module_dir, did, rel, authority, issues):
    """非权威篇必须写一句约束口 `归属：<id>`，避免两篇各说一套。"""
    if not rel:
        return
    path = rel if os.path.isabs(rel) else os.path.join(module_dir, rel.replace("\\", "/"))
    if not os.path.isfile(path):
        issues.append("%s.affected_files 不存在：%s" % (did, rel))
        return
    if os.path.normpath(path) == os.path.normpath(os.path.join(module_dir, authority.replace("\\", "/"))):
        return
    text = io.open(path, encoding="utf-8-sig", errors="replace").read()
    if ("归属：" + did) not in text:
        issues.append("%s 的非权威篇 %s 缺约束口「归属：%s」" % (did, os.path.basename(path), did))



def _series_state(module_dir):
    for rel in ("blueprint/runtime/code_ownership.yaml", "contract/runtime/code_ownership.yaml"):
        path = os.path.join(module_dir, *rel.split("/"))
        if not os.path.isfile(path):
            continue
        try:
            doc = yaml.safe_load(read(path)) or {}
        except yaml.YAMLError:
            return ""
        return str(doc.get("series_state") or "").strip()
    return ""


def _shared_mark(module_dir):
    """框架目录名。系列未定型时，改系列公共层不是冲突。"""
    try:
        from profile_yaml import layout
        lay = layout() or {}
    except Exception:
        return re.compile(r"(?!)")
    keys = ["frame_dir"]
    if _series_state(module_dir) != "new":
        keys.append("common_dir")
    names = [Path(str(lay.get(k) or "")).name for k in keys]
    names = [n for n in names if n]
    if not names:
        return re.compile(r"(?!)")
    return re.compile("|".join(re.escape(n) for n in names))


SHARED_CHANGE = re.compile(r"追加|新增|改动|修改")


def shared_layer_warnings(module_dir, items):
    """dd 里出现“改共享层”的声明时，要求有 landing=land-source/framework 的决策登记。

    只做机械提示：同一 dd 同时命中共享层路径与改动动词即视为声明。
    """
    server = os.path.join(module_dir, "blueprint", "server")
    out = []
    covered = set()
    for it in items:
        if not isinstance(it, dict):
            continue
        if str(it.get("landing") or "") not in ("land-source", "framework"):
            continue
        for rel in it.get("affected_files") or []:
            covered.add(os.path.normpath(str(rel).replace("\\", "/")))
        ev = str(it.get("evidence") or "").split("#", 1)[0]
        if ev:
            covered.add(os.path.normpath(ev.replace("\\", "/")))
    for path in sorted(glob.glob(os.path.join(server, "dd_*.md"))):
        text = read(path)
        if not (_shared_mark(module_dir).search(text) and SHARED_CHANGE.search(text)):
            continue
        rel = os.path.normpath("blueprint/server/" + os.path.basename(path))
        if rel in covered:
            continue
        out.append("共享层改动未登记决策：%s（建议加 landing=land-source 的 decision）" % rel)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--stage", default="", help="当前阶段；landing 不是本阶段时必须 deferred（禁止跨阶段改上游）")
    ap.add_argument("--gate", action="store_true", help="有 issues 时 exit 1；默认只报告")
    ap.add_argument("--block-shared-layer", action="store_true", help="共享层改动未登记决策时阻断")
    args = ap.parse_args()

    runtime = os.path.join(args.module_dir, "blueprint", "runtime")
    path = os.path.join(runtime, "design_decisions.yaml")
    issues, warnings = [], []

    shared_now = shared_layer_warnings(args.module_dir, [])
    if not os.path.isfile(path):
        if shared_now:
            issues.append("缺 design_decisions.yaml：共享层改动必须逐条裁定")
            issues.extend(shared_now)
        doc = {}
    else:
        try:
            doc = yaml.safe_load(read(path)) or {}
        except yaml.YAMLError as exc:
            issues.append("design_decisions.yaml YAML 非法：%s" % exc)
            doc = {}

    stage = args.stage or "blueprint"
    items = doc.get("decisions") or []
    checked = 0
    ids = set()
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            issues.append("decisions[%d] 不是映射" % i)
            continue
        did = str(it.get("id") or "").strip()
        if not did:
            issues.append("decisions[%d] 缺 id" % i)
            continue
        if did in ids:
            issues.append("decision 重复：%s" % did)
        ids.add(did)
        landing = it.get("landing")
        if landing not in LANDING:
            issues.append("%s.landing 非法：%r（contract|blueprint|land-source|framework）" % (did, landing))
            continue
        # 跨阶段条目不在本阶段校验：各阶段只自校验自己的落地
        if landing != stage:
            continue
        checked += 1
        for key in ("question", "authority", "decision"):
            if not str(it.get(key) or "").strip():
                issues.append("%s 缺 %s" % (did, key))
        status = it.get("status")
        if status not in STATUS:
            issues.append("%s.status 非法：%r（decided|deferred|open）" % (did, status))
        if status == "open":
            issues.append("%s 仍是 open：本阶段能修就必须当场裁定（不允许留给下一阶段）" % did)
        if status == "deferred":
            if landing != "framework":
                issues.append("%s landing=%s 属本阶段可修，不允许 deferred" % (did, landing))
            if not str(it.get("defer_reason") or "").strip():
                issues.append("%s 标 deferred 但没写 defer_reason" % did)
        if status == "decided":
            if not str(it.get("evidence") or "").strip():
                issues.append("%s 标 decided 但没写 evidence" % did)
            if landing == "land-source":
                cs = it.get("code_status")
                if cs not in CODE_STATUS:
                    issues.append("%s.code_status 非法：%r（done|pending）" % (did, cs))
                elif cs == "pending":
                    warnings.append("%s 已裁定但代码未落地（code_status=pending）" % did)
            else:
                # blueprint 落地看产物，不看 code_status
                if str(it.get("artifact_status") or "") == "pending":
                    warnings.append("%s 已裁定但详设未改（artifact_status=pending）" % did)
            evidence = str(it.get("evidence") or "").strip()
            if evidence:
                _check_evidence(args.module_dir, did, evidence, issues)
            for rel in it.get("affected_files") or []:
                _check_pointer(args.module_dir, did, str(rel), str(it.get("authority") or ""), issues)

    shared = shared_layer_warnings(args.module_dir, items)
    warnings.extend(shared)
    if args.block_shared_layer:
        issues.extend(shared)

    report = os.path.join(runtime, "decisions_check.md")
    os.makedirs(runtime, exist_ok=True)
    lines = ["# 设计口径裁定校验\n", "\n| 指标 | 数量 |\n| --- | --- |\n",
             "| 本阶段裁定项 | %d |\n| 问题 | %d |\n| 待落地 | %d |\n" % (checked, len(issues), len(warnings)),
             "\n## 问题\n\n"]
    lines.extend("- %s\n" % x for x in issues) if issues else lines.append("- 无\n")
    lines.append("\n## 待落地（不阻断本步）\n\n")
    lines.extend("- %s\n" % x for x in warnings) if warnings else lines.append("- 无\n")
    io.open(report, "w", encoding="utf-8", newline="\n").write("".join(lines))
    print("[%s] stage=%s checked=%d issues=%d pending=%d report=%s"
          % ("FAIL" if (issues and args.gate) else "OK", stage, checked, len(issues), len(warnings), report))
    return 1 if (issues and args.gate) else 0


if __name__ == "__main__":
    sys.exit(main())

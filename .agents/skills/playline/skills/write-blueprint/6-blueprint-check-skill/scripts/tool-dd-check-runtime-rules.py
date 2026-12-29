# -*- coding: utf-8 -*-
"""阶段口径表结构校验（只验结构，不做语义判断）。

校验 checkout：
  - settle_matrix.yaml：分项枚举被覆盖；每项有 payers / mult_source / cap / relation
  - zhuang_fsm.yaml：first / next / lian_zhuang / last_round / end 五段非空
  - window_matrix.yaml：id 唯一；阶段和消息对照 HLD

缺表按「触发条件」判：dd_step_result 存在 → settle 表必填；dd_step_zhuang 存在 → zhuang 表必填；
窗口是否适用由设计者确定。报告写 blueprint/runtime/runtime_rules_check.md。
"""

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
from bootstrap import skill_root, workspace_root  # noqa: E402

import argparse
import io
import os
import re
import sys
from pathlib import Path

import yaml

_COMMON = next((p / "scripts/common" for p in Path(__file__).resolve().parents
                if (p / "scripts/common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from server import hld_proto_contract  # noqa: E402

def _profile():
    """从 change.yaml 读 project_profile；读不到返回空串（知识库路径退化为不校验）。"""
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), *([".."] * 7)))
    path = os.path.join(str(workspace_root() / "run"), "change.yaml")
    if not os.path.isfile(path):
        return ""
    txt = io.open(path, encoding="utf-8-sig", errors="replace").read()
    m = re.search(r"(?m)^\s*project_profile\s*:\s*['\"]?([A-Za-z0-9_-]+)", txt)
    return m.group(1) if m else ""


PROFILE = _profile()

PAYERS = {"scope", "single", "all_except_self", "fixed"}
RELATION = {"main", "add", "standalone"}
NEXT_RULE = {"winner", "pao_seat", "order", "fixed"}


def read(path):
    if not os.path.isfile(path):
        return ""
    return io.open(path, encoding="utf-8-sig", errors="replace").read()


def load(path):
    text = read(path)
    if not text:
        return None
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        return {"__error__": str(exc)}


PROFILE_ROOT = str(skill_root())


def sec_path(rel):
    """知识库相对路径：base/... 拼到 kb/frameworks/server/ 下。"""
    rel = rel.replace("\\", "/")
    if rel.startswith("knowledge/"):
        return "xc/" + rel
    from pack import knowledge_root

    return str(knowledge_root(PROFILE) / "frameworks" / "server" / rel)


def check_settle(path, issues):
    doc = load(path)
    if doc is None:
        issues.append("settle_matrix.yaml 缺失（本轮有 dd_step_result，必须给逐分项口径）")
        return 0
    if "__error__" in doc:
        issues.append("settle_matrix.yaml YAML 非法：%s" % doc["__error__"])
        return 0
    enum_source = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(path))), doc.get("enum_source") or "")
    prefix = doc.get("enum_prefix") or "kSettleItem"
    tokens = set()
    src_text = read(enum_source)
    if src_text:
        tokens = set(re.findall(re.escape(prefix) + r"[A-Za-z0-9_]+", src_text))
    items = doc.get("items") or []
    excluded = {e.get("id") for e in (doc.get("excluded") or []) if isinstance(e, dict)}
    seen = set()
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            issues.append("settle items[%d] 不是映射" % i)
            continue
        iid = str(it.get("id") or "")
        if not iid:
            issues.append("settle items[%d] 缺 id" % i)
            continue
        if iid in seen:
            issues.append("settle 分项重复：%s" % iid)
        seen.add(iid)
        if not str(it.get("name") or "").strip():
            issues.append("%s 缺 name" % iid)
        if it.get("payers") not in PAYERS:
            issues.append("%s.payers 非法：%r（闭集 %s）" % (iid, it.get("payers"), "/".join(sorted(PAYERS))))
        ms = str(it.get("mult_source") or "")
        if not re.fullmatch(r"fan_point|config:\w+|fixed:\d+", ms):
            issues.append("%s.mult_source 非法：%r（fan_point|config:<key>|fixed:<n>）" % (iid, ms))
        if not isinstance(it.get("cap"), bool):
            issues.append("%s.cap 必须是布尔" % iid)
        if it.get("relation") not in RELATION:
            issues.append("%s.relation 非法：%r（闭集 %s）" % (iid, it.get("relation"), "/".join(sorted(RELATION))))
    if tokens:
        missing = sorted(t for t in tokens if t not in seen and t not in excluded)
        if missing:
            issues.append("settle 枚举未覆盖：%s" % ", ".join(missing))
    return len(items)


def check_zhuang(path, issues):
    doc = load(path)
    if doc is None:
        issues.append("zhuang_fsm.yaml 缺失（本轮有 dd_step_zhuang / 轮庄需求，必须给庄家流转）")
        return 0
    if "__error__" in doc:
        issues.append("zhuang_fsm.yaml YAML 非法：%s" % doc["__error__"])
        return 0
    inherits = str(doc.get("inherits") or "").strip()
    if inherits:
        overrides = doc.get("overrides")
        if not isinstance(overrides, dict) or not overrides:
            issues.append("zhuang_fsm 声明了 inherits，但 overrides 为空（差异必须显式写出）")
            return 0
        allowed = {"first", "next", "lian_zhuang", "last_round", "end"}
        for key, val in overrides.items():
            if key not in allowed:
                issues.append("zhuang_fsm.overrides.%s 不是可覆盖段（闭集 %s）" % (key, "/".join(sorted(allowed))))
                continue
            if not isinstance(val, dict) or not val:
                issues.append("zhuang_fsm.overrides.%s 必须是非空映射" % key)
        nxt = overrides.get("next") or {}
        if isinstance(nxt, dict) and nxt.get("rule") and nxt.get("rule") not in NEXT_RULE:
            issues.append("zhuang_fsm.overrides.next.rule 非法：%r（闭集 %s）" % (nxt.get("rule"), "/".join(sorted(NEXT_RULE))))
        ref = inherits if inherits.endswith(".md") else inherits + ".md"
        kb_path = sec_path(ref)
        if PROFILE and kb_path and not os.path.isfile(os.path.join(PROFILE_ROOT, kb_path)):
            issues.append("zhuang_fsm.inherits 指向的知识库卡不存在：%s" % inherits)
        return len(overrides)
    for key in ("first", "next", "lian_zhuang", "last_round", "end"):
        val = doc.get(key)
        if not isinstance(val, dict) or not val:
            issues.append("zhuang_fsm 缺 %s（五个必填段：first/next/lian_zhuang/last_round/end）" % key)
            continue
        if not any(str(v).strip() for v in val.values() if not isinstance(v, (list, dict))):
            issues.append("zhuang_fsm.%s 全为空值" % key)
    nxt = doc.get("next") or {}
    if isinstance(nxt, dict) and nxt.get("rule") and nxt.get("rule") not in NEXT_RULE:
        issues.append("zhuang_fsm.next.rule 非法：%r（闭集 %s）" % (nxt.get("rule"), "/".join(sorted(NEXT_RULE))))
    return len(doc)


def check_window(path, stages, messages, issues):
    doc = load(path)
    if doc is None:
        return 0
    if "__error__" in doc:
        issues.append("window_matrix.yaml YAML 非法：%s" % doc["__error__"])
        return 0
    seen = set()
    windows = doc.get("windows") or []
    for i, w in enumerate(windows):
        if not isinstance(w, dict):
            issues.append("windows[%d] 不是映射" % i)
            continue
        wid = str(w.get("id") or "")
        if not wid:
            issues.append("windows[%d] 缺 id" % i)
            continue
        if wid in seen:
            issues.append("窗口 id 重复：%s" % wid)
        seen.add(wid)
        if w.get("opens_at") not in stages:
            issues.append("%s.opens_at 不在概要流程中：%r" % (wid, w.get("opens_at")))
        for key in ("submit_message", "result_message"):
            value = str(w.get(key) or "").strip()
            if not value:
                issues.append("%s 缺 %s（无消息填 —）" % (wid, key))
            elif value not in {"—", "-"} and value not in messages:
                issues.append("%s.%s 未在概要冻结：%s" % (wid, key, value))
        for key in ("can_hu", "can_peng"):
            if w.get(key) not in (True, False, "conditional"):
                issues.append("%s.%s 非法：%r（true|false|conditional）" % (wid, key, w.get(key)))
    return len(windows)


def hld_window_refs(module):
    flow = Path(module) / "contract/hld_flow.md"
    proto = Path(module) / "contract/hld_proto.md"
    stages = set()
    for header, rows in hld_proto_contract.tables(flow.read_text(encoding="utf-8-sig")):
        if "Step" in header:
            stages.update(row["Step"].strip().strip("`") for row in rows if row["Step"].strip())
    frozen = hld_proto_contract.parse(proto.read_text(encoding="utf-8-sig"))
    if not stages or not frozen["freeze_table"]:
        raise ValueError("概要缺步骤链或协议冻结表")
    return stages, set(frozen["messages"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True)
    ap.add_argument("--gate", action="store_true", help="有 issues 时 exit 1；默认只报告")
    args = ap.parse_args()

    module = args.module_dir
    design = os.path.join(module, "blueprint")
    runtime = os.path.join(design, "runtime")
    server = os.path.join(design, "server")
    dd = sorted(os.path.basename(p) for p in
                __import__("glob").glob(os.path.join(server, "dd_*.md")))

    issues = []
    need_settle = any(name == "dd_step_result.md" for name in dd)
    need_zhuang = any(name == "dd_step_zhuang.md" for name in dd)

    n_items = 0
    if need_settle:
        n_items = check_settle(os.path.join(runtime, "settle_matrix.yaml"), issues)
    n_zhuang = 0
    if need_zhuang:
        n_zhuang = check_zhuang(os.path.join(runtime, "zhuang_fsm.yaml"), issues)
    n_win = 0
    if os.path.isfile(os.path.join(runtime, "window_matrix.yaml")):
        try:
            stages, messages = hld_window_refs(module)
            n_win = check_window(os.path.join(runtime, "window_matrix.yaml"), stages, messages, issues)
        except (OSError, ValueError) as exc:
            issues.append("窗口概要不可读取：%s" % exc)

    report = os.path.join(runtime, "runtime_rules_check.md")
    os.makedirs(runtime, exist_ok=True)
    lines = ["# 阶段口径表校验\n", "\n| 指标 | 数量 |\n| --- | --- |\n",
             "| settle 分项 | %d |\n| zhuang 段 | %d |\n| window 窗口 | %d |\n| 问题 | %d |\n" % (n_items, n_zhuang, n_win, len(issues))]
    lines.append("\n## 问题\n\n")
    lines.extend("- %s\n" % x for x in issues) if issues else lines.append("- 无\n")
    io.open(report, "w", encoding="utf-8", newline="\n").write("".join(lines))

    print("[%s] settle=%d zhuang=%d window=%d issues=%d report=%s"
          % ("FAIL" if (issues and args.gate) else "OK", n_items, n_zhuang, n_win, len(issues), report))
    return 1 if (issues and args.gate) else 0


if __name__ == "__main__":
    sys.exit(main())

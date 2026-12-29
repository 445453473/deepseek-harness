#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""通用 IR 校验：只认节点/边/消息/key/不变量，不认具体玩法名。

用法：
  py -3 scripts/common/server/tool-common-ir-check.py --module <module>
  py -3 scripts/common/server/tool-common-ir-check.py --module-dir run/<module> --strict
  py -3 scripts/common/server/tool-common-ir-check.py --module <module> --json

检查：
  1) contract/ir/model.yaml：节点唯一、边引用存在、可达、配置 key 唯一、消息唯一、结算分项唯一；
  2) contract/ir/reuse_map.yaml：节点存在、op/status 合法；
  3) blueprint/ir/frozen.yaml：decision id 唯一、open 列表；
  4) land-source/ir/patch_plan.yaml：节点存在、op/status 合法、Y 引用存在、blocked 必须挂 Y；
  5) accept-build/ir/checks.yaml：不变量 id 唯一、covers 引用存在；
  6) 可选：与 hld_flow/hld_config 的表做一次集合对账（--hld）。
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

try:
    import yaml
except ImportError:  # pragma: no cover
    print("[ERR] need PyYAML", file=sys.stderr)
    raise SystemExit(2)

OPS = {"reuse", "extend", "new", "replace", "delete"}
STATUS_STEP = {"ok", "review", "mismatch", "missing", "new", "blocked"}
STATUS_PLAN = {"done", "pending", "blocked", "mismatch"}
ID_RE = re.compile(r"(?m)^\s*(?:game_id|id)\s*:\s*['\"]?([A-Za-z0-9_][\w-]*)")


def find_root() -> Path:
    here = Path(__file__).resolve()
    for p in [here, *here.parents]:
        if ((p / "SKILL.md").is_file() and (p / "scripts").is_dir()):
            return p
    for p in [Path.cwd(), *Path.cwd().parents]:
        if ((p / "SKILL.md").is_file() and (p / "scripts").is_dir()):
            return p
    raise SystemExit("[ERR] cannot find skill package root containing xc/")


def load(path: Path) -> dict:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data if isinstance(data, dict) else {}


def module_id(root: Path) -> str:
    change = workspace_root() / "run" / "change.yaml"
    if change.is_file():
        m = ID_RE.search(change.read_text(encoding="utf-8", errors="replace"))
        if m:
            return m.group(1)
    return ""


def parse_md_table(path: Path, header_kw: str) -> tuple[list[str], list[list[str]]]:
    """极简 markdown 表解析：返回 (表头, 表体行)。"""
    if not path.is_file():
        return [], []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    header: list[str] = []
    rows: list[list[str]] = []
    for line in lines:
        s = line.strip()
        if not s.startswith("|"):
            if header and rows:
                break
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if not header:
            if any(header_kw in c for c in cells):
                header = cells
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
    return header, rows


def add(errors: list[str], warns: list[str], cond: bool, msg: str, warn: bool = False) -> None:
    if cond:
        return
    (warns if warn else errors).append(msg)


def check_model(model: dict, errors: list[str], warns: list[str], module_dir: Path | None = None) -> None:
    steps = model.get("steps") or []
    ids = [str(s.get("id") or "") for s in steps if isinstance(s, dict)]
    add(errors, warns, len(ids) == len(set(ids)), "model.steps: duplicate id")
    idset = {x for x in ids if x}
    for s in steps:
        sid = str(s.get("id") or "")
        if not sid:
            errors.append("model.steps: empty id")
            continue
        for key in ("prev", "next", "next_set", "child"):
            for ref in s.get(key) or []:
                add(errors, warns, str(ref) in idset, f"model.steps[{sid}].{key}: unknown ref {ref}")
    # reachability from roots (no prev)
    roots = [str(s.get("id")) for s in steps if isinstance(s, dict) and not (s.get("prev") or [])]
    add(errors, warns, bool(roots), "model.steps: no root (prev empty)")
    seen: set[str] = set()
    stack = list(roots)
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        st = next((x for x in steps if str(x.get("id")) == cur), {})
        for key in ("next", "next_set", "child"):
            stack.extend(str(x) for x in (st.get(key) or []))
    for sid in idset - seen:
        warns.append(f"model.steps: unreachable {sid}")

    keys = [str(k.get("key") or "") for k in (model.get("config") or {}).get("keys") or [] if isinstance(k, dict)]
    add(errors, warns, len(keys) == len(set(keys)), "model.config.keys: duplicate key")
    for k in (model.get("config") or {}).get("keys") or []:
        if not isinstance(k, dict):
            continue
        if k.get("scope") != "client_only":
            add(errors, warns, bool(k.get("authority")), f"model.config[{k.get('key')}]: missing authority")
            add(errors, warns, "mode_scope" in k, f"model.config[{k.get('key')}]: missing mode_scope", warn=True)

    msgs = [str(m.get("id") or "") for m in (model.get("protocol") or {}).get("messages") or [] if isinstance(m, dict)]
    add(errors, warns, len(msgs) == len(set(msgs)), "model.protocol: duplicate message id")
    for m in (model.get("protocol") or {}).get("messages") or []:
        if not isinstance(m, dict):
            continue
        for st in m.get("stage") or []:
            add(errors, warns, str(st) in idset, f"model.protocol[{m.get('id')}].stage: unknown {st}")

    items = [str(i.get("id") or "") for i in (model.get("settlement") or {}).get("items") or [] if isinstance(i, dict)]
    add(errors, warns, len(items) == len(set(items)), "model.settlement: duplicate item id")


def check_reuse(reuse: dict, model_ids: set[str], errors: list[str], warns: list[str]) -> None:
    for sid, node in (reuse.get("steps") or {}).items():
        if not isinstance(node, dict):
            continue
        add(errors, warns, sid in model_ids, f"reuse_map.steps: unknown {sid}")
        add(errors, warns, node.get("op") in OPS, f"reuse_map[{sid}]: bad op {node.get('op')}")
        add(errors, warns, node.get("status") in STATUS_STEP, f"reuse_map[{sid}]: bad status {node.get('status')}")


def check_frozen(frozen: dict, errors: list[str], warns: list[str]) -> set[str]:
    ids: set[str] = set()
    for d in frozen.get("decisions") or []:
        if not isinstance(d, dict):
            continue
        did = str(d.get("id") or "")
        add(errors, warns, bool(did), "frozen: decision without id")
        add(errors, warns, did not in ids, f"frozen: duplicate {did}")
        ids.add(did)
        add(errors, warns, d.get("status") in {"frozen", "open", "rejected"}, f"frozen[{did}]: bad status")
    return ids


def check_plan(plan: dict, model_ids: set[str], yids: set[str], errors: list[str], warns: list[str]) -> None:
    for sid, node in (plan.get("steps") or {}).items():
        if not isinstance(node, dict):
            continue
        add(errors, warns, sid in model_ids, f"patch_plan.steps: unknown {sid}")
        add(errors, warns, node.get("op") in OPS, f"patch_plan[{sid}]: bad op {node.get('op')}")
        add(errors, warns, node.get("status") in STATUS_PLAN, f"patch_plan[{sid}]: bad status {node.get('status')}")
        for y in node.get("y") or []:
            add(errors, warns, str(y) in yids, f"patch_plan[{sid}]: unknown Y {y}")
        if node.get("status") == "blocked":
            add(errors, warns, bool(node.get("y")), f"patch_plan[{sid}]: blocked without Y", warn=True)


def check_checks(checks: dict, model_ids: set[str], yids: set[str], errors: list[str], warns: list[str]) -> None:
    inv = [str(i.get("id") or "") for i in checks.get("invariants") or [] if isinstance(i, dict)]
    add(errors, warns, len(inv) == len(set(inv)), "checks.invariants: duplicate id")
    for sc in checks.get("scenarios") or []:
        if not isinstance(sc, dict):
            continue
        for ref in sc.get("covers") or []:
            add(errors, warns, str(ref) in model_ids or str(ref) in yids,
                f"checks[{sc.get('id')}].covers: unknown {ref}", warn=True)


def check_hld(root: Path, module_dir: Path, model: dict, errors: list[str], warns: list[str]) -> None:
    flow_h, flow = parse_md_table(module_dir / "contract" / "hld_flow.md", "Step")
    if flow:
        idx = next((i for i, h in enumerate(flow_h) if "Step" in h), -1)
        if idx >= 0:
            hld_steps = {row[idx].strip("` ") for row in flow
                         if idx < len(row) and re.fullmatch(r"[a-z][a-z0-9_]*", row[idx].strip("` "))}
            model_steps = {str(s.get("id")) for s in model.get("steps") or [] if isinstance(s, dict)}
            for missing in sorted(hld_steps - model_steps):
                warns.append(f"hld_flow step not in IR: {missing}")
            for extra in sorted(model_steps - hld_steps):
                warns.append(f"IR step not in hld_flow: {extra}")

    cfg_h, cfg = parse_md_table(module_dir / "contract" / "hld_config.md", "JSON")
    if cfg:
        idx = next((i for i, h in enumerate(cfg_h) if "JSON" in h), -1)
        if idx >= 0:
            hld_keys = {row[idx].strip("` ") for row in cfg
                        if idx < len(row) and re.fullmatch(r"[a-z][a-z0-9_]*", row[idx].strip("` "))}
            ir_keys = {str(k.get("key")) for k in (model.get("config") or {}).get("keys") or [] if isinstance(k, dict)}
            for missing in sorted(hld_keys - ir_keys):
                warns.append(f"hld_config key not in IR: {missing}")


def project_from_hld(module_dir: Path) -> dict:
    """从已落盘 HLD 生成可重建 IR 投影；投影不落盘、不作第二权威。"""
    arch = module_dir / "contract"

    def refs(value: str) -> list[str]:
        value = str(value or "").strip().strip("` ")
        if value in {"", "—", "-"}:
            return []
        value = re.sub(r"^[^{]*\{", "", value).rstrip("}")
        return [x.strip().strip("` ") for x in value.split(",") if x.strip().strip("` ")]

    steps = []
    flow_h, flow = parse_md_table(arch / "hld_flow.md", "Step")
    if flow and "Step" in flow_h:
        i_step = flow_h.index("Step")
        i_state = next((i for i, h in enumerate(flow_h) if h == "state_key"), -1)
        i_prev = next((i for i, h in enumerate(flow_h) if h == "前一步"), -1)
        i_next = next((i for i, h in enumerate(flow_h) if h == "后一步"), -1)
        for row in flow:
            if i_step >= len(row):
                continue
            step = row[i_step].strip("` ")
            if not step:
                continue
            steps.append({
                "id": step,
                "state": row[i_state].strip("` ") if 0 <= i_state < len(row) else "",
                "prev": refs(row[i_prev]) if 0 <= i_prev < len(row) else [],
                "next": refs(row[i_next]) if 0 <= i_next < len(row) else [],
            })

    keys = []
    cfg_h, cfg = parse_md_table(arch / "hld_config.md", "JSON")
    if cfg and any("JSON" in h for h in cfg_h):
        i_key = next(i for i, h in enumerate(cfg_h) if "JSON" in h)
        i_field = next((i for i, h in enumerate(cfg_h) if "代码字段" in h), -1)
        for row in cfg:
            key = row[i_key].strip("` ") if i_key < len(row) else ""
            if key and key not in {"—", "-"}:
                field = row[i_field].strip("` ") if 0 <= i_field < len(row) else ""
                keys.append({"key": key, "mode_scope": "both", "authority": field or "hld_config"})

    messages = []
    proto_h, proto = parse_md_table(arch / "hld_proto.md", "XYID")
    if proto and any("XYID" in h for h in proto_h):
        i_name = next(i for i, h in enumerate(proto_h) if "消息" in h)
        i_layer = next((i for i, h in enumerate(proto_h) if h == "层"), -1)
        for row in proto:
            name = row[i_name].strip("` ") if i_name < len(row) else ""
            if name and name not in {"—", "-"}:
                messages.append({
                    "id": name,
                    "layer": row[i_layer].strip("` ") if 0 <= i_layer < len(row) else "",
                    "stage": [],
                })

    return {"steps": steps, "config": {"keys": keys},
            "protocol": {"messages": messages}, "settlement": {"items": []}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module", default="")
    ap.add_argument("--module-dir", default="")
    ap.add_argument("--stage", choices=("brief", "contract", "blueprint", "land-source"), default="contract")
    ap.add_argument("--strict", action="store_true", help="warning 也失败")
    ap.add_argument("--no-hld", action="store_true", help="跳过 hld 表对账")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--checks", default="", help="显式传入 checks.yaml（仅收口阶段使用）")
    args = ap.parse_args(argv)

    root = find_root()
    if args.module_dir:
        module_dir = Path(args.module_dir)
        if not module_dir.is_absolute():
            from bootstrap import resolve_workspace_path
            module_dir = resolve_workspace_path(str(module_dir))
    else:
        mid = args.module.strip() or module_id(root)
        if not mid:
            print("[ERR] need --module / --module-dir", file=sys.stderr)
            return 2
        module_dir = workspace_root() / "run" / mid

    model = load(module_dir / "contract" / "ir" / "model.yaml") if args.stage != "brief" else {}
    reuse = load(module_dir / "contract" / "ir" / "reuse_map.yaml") if args.stage != "brief" else {}
    frozen = load(module_dir / "blueprint" / "ir" / "frozen.yaml") if args.stage in ("blueprint", "land-source") else {}
    plan = load(module_dir / "land-source" / "ir" / "patch_plan.yaml") if args.stage == "land-source" else {}
    checks = load(Path(args.checks)) if getattr(args, "checks", "") else {}

    errors: list[str] = []
    warns: list[str] = []
    if not model and args.stage != "brief":
        model = project_from_hld(module_dir)
        if not (model["steps"] or model["config"]["keys"] or model["protocol"]["messages"]):
            warns.append("missing contract/ir/model.yaml (no HLD projection available)")
        else:
            print("[INFO] IR 由 HLD 投影（可重建，不作第二权威）", file=sys.stderr)
    if model:
        check_model(model, errors, warns, module_dir)
    model_ids = {str(s.get("id")) for s in model.get("steps") or [] if isinstance(s, dict)}
    if reuse:
        check_reuse(reuse, model_ids, errors, warns)
    yids = check_frozen(frozen, errors, warns) if frozen else set()
    if plan:
        check_plan(plan, model_ids, yids, errors, warns)
    if checks:
        check_checks(checks, model_ids, yids, errors, warns)
    if model and not args.no_hld:
        check_hld(root, module_dir, model, errors, warns)

    result = {
        "module_dir": str(module_dir),
        "ok": not errors and not (args.strict and warns),
        "errors": errors,
        "warnings": warns,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for e in errors:
            print("[ERR] " + e)
        for w in warns:
            print("[WARN] " + w)
        print("[%s] errors=%d warnings=%d" % ("OK" if result["ok"] else "FAIL", len(errors), len(warns)))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

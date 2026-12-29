#!/usr/bin/env python3
"""@xc.asset tool-dd-step-dispatch
@purpose 转写已核实的 Step 派发计划为 sdd_pool 参数。
用法：py -3 tool-dd-step-dispatch.py --module-dir <目录> --plan <计划.json> --out <参数.json>
"""
from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import re
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
TYPE = re.compile(r"^[a-z][a-z0-9_]*$")


def block(text: str, title: str) -> str:
    section = text.split("## " + title, 1)[1]
    return section.split("```", 2)[1].strip()


def existing_file(raw: str) -> bool:
    return any(Path(path).is_file() for path in glob.iglob(raw, recursive=True)) if glob.has_magic(raw) else Path(raw).is_file()


def build_args(plan: dict, module: Path, roster: list[str]) -> dict:
    steps = plan.get("steps")
    if not isinstance(steps, list):
        raise ValueError("派发计划格式无效")
    module = module.resolve()
    units_path = module / "blueprint" / "server" / "units.yaml"
    units = None
    if units_path.is_file():
        document = yaml.safe_load(units_path.read_text(encoding="utf-8-sig")) or {}
        if not isinstance(document, dict) or not isinstance(document.get("units"), dict):
            raise ValueError("单元清单格式无效")
        units = document["units"]
    rows = {}
    for row in steps:
        if not isinstance(row, dict) or not TYPE.fullmatch(str(row.get("type") or "")):
            raise ValueError("Step type 无效")
        name = row["type"]
        if name in rows:
            raise ValueError("Step type 重复：%s" % name)
        rows[name] = row
    blocked = plan.get("blocked") or []
    if not isinstance(blocked, list):
        raise ValueError("阻塞清单无效")
    blockers = {}
    for row in blocked:
        if (not isinstance(row, dict) or not TYPE.fullmatch(str(row.get("type") or ""))
                or not isinstance(row.get("reason"), str) or not row["reason"].strip()):
            raise ValueError("阻塞项缺 type 或原因")
        if row["type"] in blockers or row["type"] in rows:
            raise ValueError("Step type 重复：%s" % row["type"])
        blockers[row["type"]] = row
    planned = set(rows) | set(blockers)
    if planned != set(roster):
        raise ValueError("派发计划与名册不一致：缺=%s 多=%s" %
                         (sorted(set(roster) - planned), sorted(planned - set(roster))))
    selected = plan.get("redispatch")
    if selected is not None:
        if (not isinstance(selected, list) or not selected
                or any(not isinstance(name, str) or name not in rows for name in selected)
                or len(set(selected)) != len(selected)):
            raise ValueError("重派清单无效或含阻塞项")
        rows = {name: rows[name] for name in selected}
    role = (SKILL / "agents" / "step-designer.md").read_text(encoding="utf-8-sig")
    template = block(role, "标准 Prompt 模板")
    closing = block(role, "收尾硬卡")
    items = []
    pending = {}
    for index, name in enumerate(rows, 1):
        row = rows[name]
        inputs = row.get("input_files")
        if not isinstance(inputs, list) or not inputs:
            pending[name] = {"type": name, "reason": "条目未带逐 type 展开路径：%s" % name}
            continue
        lookup = row.get("lookup_paths", plan.get("lookup_paths"))
        if lookup is None:
            pending[name] = {"type": name, "reason": "条目未带 lookup_paths：%s" % name}
            continue
        if not isinstance(lookup, list) or any(not isinstance(x, str) or not Path(x).is_absolute() for x in lookup):
            pending[name] = {"type": name, "reason": "条目未带绝对检索路径：%s" % name}
            continue
        if any(not Path(x).exists() for x in lookup):
            blockers[name] = {"type": name, "reason": "检索路径不存在：%s" % name}
            continue
        relative = [str(raw) for raw in inputs if not isinstance(raw, str) or not Path(raw).is_absolute()]
        if relative:
            pending[name] = {"type": name, "reason": "条目未带逐 type 绝对路径：%s" % ", ".join(relative)}
            continue
        missing = [str(raw) for raw in inputs if not existing_file(raw)]
        if missing:
            blockers[name] = {"type": name, "reason": "缺输入：%s" % ", ".join(missing)}
            continue
        if units is not None:
            unit_pages = [Path(x).name for x in inputs if Path(x).name.startswith("unit_") and Path(x).name.endswith(".md")]
            if unit_pages:
                pending[name] = {"type": name, "reason": "禁止注入 unit_*.md：%s" % name}
                continue
            registered = ("UNIT-S-" + name.upper()) in units
            has_roster = any(Path(x).name == "units.yaml" for x in inputs)
            if registered and not has_roster:
                pending[name] = {"type": name, "reason": "已登记单元未注入 units.yaml：%s" % name}
                continue
        unfinished = []
        absent = []
        for key in ("publish", "rules"):
            raw = row.get(key)
            if not isinstance(raw, str) or not Path(raw).is_absolute():
                unfinished.append(key)
            elif not Path(raw).is_file():
                absent.append(str(raw))
        if unfinished:
            pending[name] = {"type": name, "reason": "条目未带逐 type 展开路径：%s" % ", ".join(unfinished)}
            continue
        if absent:
            blockers[name] = {"type": name, "reason": "缺输入：%s" % ", ".join(absent)}
            continue
        code_root = row.get("code_root")
        if not isinstance(code_root, str) or not Path(code_root).is_absolute():
            pending[name] = {"type": name, "reason": "条目未带 code_root 绝对路径：%s" % name}
            continue
        if not Path(code_root).is_dir():
            blockers[name] = {"type": name, "reason": "缺输入：code_root"}
            continue
        output = row.get("output")
        expected = module / "blueprint" / "server" / ("dd_step_%s.md" % name)
        if not isinstance(output, str) or not Path(output).is_absolute() or Path(output).resolve() != expected:
            raise ValueError("输出路径不匹配：%s" % name)
        values = {"type": name, "n": str(index), "total": str(len(roster)),
                  "input_files": "\n" + "\n".join("  - " + x for x in inputs),
                  "lookup_paths": "\n" + "\n".join("  - " + x for x in lookup) if lookup else "无",
                  "publish_template_path": row["publish"], "rules_path": row["rules"],
                  "code_root": code_root, "output_path": str(expected)}
        prompt = template + "\n\n" + closing
        for key, value in values.items():
            prompt = prompt.replace("{" + key + "}", value)
        prompt = prompt.replace("--module-dir run/<module>",
                                '--module-dir "%s"' % module.as_posix())
        prompt = prompt.replace("--file " + str(expected), '--file "%s"' % expected)
        prompt = prompt.replace("blueprint/runtime/blueprint_gaps_<stem>.md",
                                (module / "blueprint" / "runtime" / ("blueprint_gaps_dd_step_%s.md" % name)).as_posix())
        repair = row.get("repair")
        if repair is not None:
            if (not isinstance(repair, dict) or not isinstance(repair.get("anchors"), str)
                    or not repair["anchors"].strip() or not isinstance(repair.get("evidence"), str)
                    or not repair["evidence"].strip()):
                raise ValueError("补跑缺锚点或依据：%s" % name)
            prompt += ("\n\n【补跑】只修已裁定锚点，禁止整篇覆盖；完成后按本条自检。"
                       "\n锚点：%s\n依据：%s" % (repair["anchors"], repair["evidence"]))
        items.append({"key": name, "prompt": prompt, "files": [str(expected)]})
    return {"phase": "blueprint-step", "concurrency": 8, "items": items,
            "blocked": list(blockers.values()), "pending": list(pending.values())}


def roster_types(module: Path) -> dict:
    spec = importlib.util.spec_from_file_location("dd_list_steps", HERE / "tool-dd-list-steps.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    import contextlib
    import io
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        old = sys.argv
        try:
            sys.argv = [str(HERE / "tool-dd-list-steps.py"), "--module-dir", str(module), "--partial"]
            code = script.main()
        finally:
            sys.argv = old
    if code:
        raise ValueError("Step 名册校验失败")
    return json.loads(output.getvalue())


def plan_pending(result: dict) -> list:
    """没带逐 type 展开路径。这是计划没写完，不是阻断。"""
    rows = result.get("pending") or []
    return [row for row in rows if isinstance(row, dict)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--plan", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    try:
        module = Path(args.module_dir).resolve(strict=True)
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
        checked = roster_types(module)
        roster = checked["types"]
        if plan.get("type"):
            if plan["type"] not in roster:
                raise ValueError("指定 type 不在名册")
            roster = [plan["type"]]
        blocked_types = {row.get("type") for row in (plan.get("blocked") or []) if isinstance(row, dict)}
        unexpected = set(checked["unexpected"]) & set(roster)
        if unexpected - blocked_types:
            raise ValueError("流程不一致的 Step 必须登记阻塞：%s" % sorted(unexpected - blocked_types))
        result = build_args(plan, module, roster)
        result["roster_missing"] = checked["missing"]
        output = Path(args.out).resolve()
        if output.parent != (module / "blueprint" / "runtime").resolve():
            raise ValueError("参数文件必须位于本模块 blueprint/runtime")
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        pending = [row.get("type") for row in plan_pending(result)]
        if pending:
            print("FAIL 派发计划未展开完 steps=%d pending=%s；条目没带逐 type 路径，不是阻断、不是闸门失败，补全绝对路径后重跑" % (len(result["items"]), pending), file=sys.stderr)
            return 2
        print("OK steps=%d args=%s" % (len(result["items"]), output))
        return 0
    except (OSError, ValueError, TypeError, KeyError, IndexError, yaml.YAMLError) as exc:
        print("FAIL %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

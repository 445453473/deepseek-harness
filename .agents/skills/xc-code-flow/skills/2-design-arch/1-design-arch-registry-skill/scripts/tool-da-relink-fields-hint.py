# -*- coding: utf-8 -*-
"""重连快照字段提示（只转写，不做决策）。

读 slot_vocab.render.relink 与 hld_flow.md，输出：
- 阶段顺序（relink_order）
- 每个阶段必带 / 禁带的现场消息
- 快照字段命名与「产生阶段 ≤ 使用阶段」规则

产物：runtime/relink_fields_hint.md。字段归属仍由主 Agent 写 relink_fields.yaml。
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
from bootstrap import workspace_root  # noqa: E402

import argparse
import io
import os
import re
import sys
from pathlib import Path

import yaml

_COMMON = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
                if (p / "xc" / "tools" / "common").is_dir()), None)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from server import hld_proto_contract  # noqa: E402


def read(path):
    if not os.path.isfile(path):
        return ""
    return io.open(path, encoding="utf-8-sig", errors="replace").read()


def flow_steps(flow_path):
    lines = read(flow_path).splitlines()
    header_at = None
    col = {}
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if "序" in cells and "Step" in cells:
            header_at = i
            col = {"序": cells.index("序"), "Step": cells.index("Step")}
            break
    steps = []
    if header_at is not None:
        for line in lines[header_at + 2:]:
            if not line.strip().startswith("|"):
                break
            cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
            if len(cells) <= col["Step"] or not re.fullmatch(r"\d+", cells[col["序"]]):
                continue
            name = cells[col["Step"]]
            if name and name not in steps:
                steps.append(name)
        return steps
    for line in lines:
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if len(cells) < 6 or not re.fullmatch(r"\d+", cells[2]):
            continue
        name = cells[3]
        if name and name not in steps:
            steps.append(name)
    return steps


def append_parent_relink(out, module_dir):
    """父 Relink 的消息名和字段由检查器同一套解析写出，主流程照这节填 parent_covers。"""
    out.append("\n## 父 Relink 字段\n\n")
    try:
        import importlib.util
        repo = next(p for p in Path(module_dir).resolve().parents
                    if (p / "xc" / "tools" / "common" / "tool_da_common.py").is_file())
        import tool_da_common as common
        root = common.code_root(repo)
        change = repo / workspace_root() / "xtemp" / "change.yaml"
        series = ""
        if change.is_file():
            info = yaml.safe_load(read(str(change))) or {}
            series = str((info.get("game_info") or {}).get("logic_series") or "")
        ownership = os.path.join(module_dir, "2-arch", "runtime", "code_ownership.yaml")
        state = ""
        if os.path.isfile(ownership):
            state = str((yaml.safe_load(read(ownership)) or {}).get("series_state") or "")
        checker = (repo / "skills/2-design-arch/4-design-arch-proto-skill/scripts/tool-da-check-relink.py")
        spec = importlib.util.spec_from_file_location("xc_relink_check", checker)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        paths = mod.resolve_parent_proto_paths([], str(root or ""), series, state)
        rows = []
        for path in paths:
            if not path.is_file():
                continue
            messages = {name: body for name, _xyid, body in mod.proto_messages(read(str(path)))}
            for name in mod.parent_relink_names(messages):
                rows.append((path, name, mod.fields_of(messages[name])))
        if not rows:
            out.append("未从父协议抽出非 Idle Relink。parent_covers 改按系列 common，没有再改框架 `lml_protocol.proto`。\n")
            return
        out.append("| 父协议 | 消息 | 字段 |\n| --- | --- | --- |\n")
        for path, name, fields in rows:
            out.append("| %s | %s | %s |\n" % (path, name, ", ".join(fields) or "—"))
        out.append("\n`parent_covers.fields` 照上表全量写入。\n")
    except Exception as exc:  # noqa: BLE001
        out.append("父协议字段未能抽出（%s）。parent_covers 改按系列 common，没有再改框架 `lml_protocol.proto`。\n" % exc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True, help="模块产物根，如 xtemp/<module>")
    ap.add_argument("--flow", default=None, help="hld_flow.md；缺省 <module-dir>/2-arch/hld_flow.md")
    args = ap.parse_args()

    arch = os.path.join(args.module_dir, "2-arch")
    runtime = os.path.join(arch, "runtime")
    flow = args.flow or os.path.join(arch, "hld_flow.md")
    vocab_path = os.path.join(runtime, "slot_vocab.yaml")
    vocab = (yaml.safe_load(read(vocab_path)) or {}) if os.path.isfile(vocab_path) else {}
    render = vocab.get("render") or {}
    relink_cfg = render.get("relink") or {}
    steps = flow_steps(flow)
    order = list(vocab.get("relink_order") or [])
    if not order:
        order = ["GameIdle"] + ["".join(p[:1].upper() + p[1:] for p in s.split("_")) for s in steps]

    req = relink_cfg.get("required_by_stem") or {}
    forb = relink_cfg.get("forbidden_by_stem") or {}
    stem_of = dict(relink_cfg.get("step_stem") or {})
    for st in (relink_cfg.get("action_steps") or []):
        stem_of.setdefault(st, "Action")

    out = []
    out.append("# 重连快照字段提示（只转写，不做决策）\n")
    out.append("字段归属仍由主 Agent 写 `runtime/relink_fields.yaml`（base + state_stage + one_off）。\n")
    if not relink_cfg:
        out.append("\n> **警告**：槽位词表已退出。必带字段按注入知识卡与 `hld_flow` 逐阶段核对，禁止把空表当完整依据。\n")
    out.append("\n## 阶段顺序\n\n")
    out.append(" → ".join(order) + "\n")

    out.append("\n## 全局规则\n\n")
    out.append("- 快照字段的产生阶段必须早于或等于使用阶段；晚于使用阶段会渲染失败。\n")
    out.append("- 现场广播消息（本阶段只广播一次的消息）不得进快照；重连只能带状态与候选。\n")
    out.append("- 阶段名只能取自上面的顺序；未列出的名字判失败。\n")
    out.append("- 只在单阶段生效的字段写 `one_off`，逐阶段累积的写 `state_stage`。\n")

    out.append("\n## 各阶段必带 / 禁带（来自 slot_vocab.render.relink）\n\n")
    out.append("| 阶段 | 必带消息 | 禁带消息 |\n| --- | --- | --- |\n")
    for stem in order:
        if stem not in (relink_cfg.get("step_stem") or {}).values() and stem not in req and stem not in forb:
            continue
        out.append("| %s | %s | %s |\n" % (
            stem,
            ", ".join(req.get(stem) or []) or "—",
            ", ".join(forb.get(stem) or []) or "—",
        ))

    def snake(msg):
        return re.sub(r"(?<!^)(?=[A-Z])", "_", msg[3:]).lower()

    all_names = list(relink_cfg.get("required_all") or [])
    snapshot = set(relink_cfg.get("snapshot_stems") or [])
    action_req = list(relink_cfg.get("action_required") or [])
    out.append("\n## 各阶段必带字段名（由必带消息 snake 化，可直接写进 state_stage / one_off）\n\n")
    out.append("| 阶段 | 必带字段名 |\n| --- | --- |\n")
    for stem in order:
        if stem not in (relink_cfg.get("step_stem") or {}).values() and stem not in req and stem not in forb:
            continue
        names = list(all_names) + list(req.get(stem) or [])
        if stem in snapshot:
            names += action_req
        fields = [snake(n) for n in dict.fromkeys(names)]
        out.append("| %s | %s |\n" % (stem, ", ".join(fields) or "—"))
    out.append("\n> 配置袋按 `Msg<系列>Config` → `<系列>_config` 命名，一并写进每只 Relink 的 `state_stage`。\n")

    reg = yaml.safe_load(read(os.path.join(runtime, "registry.yaml"))) or {}
    proto_rows = list(reg.get("protocol") or [])
    if not proto_rows:
        hld = read(os.path.join(arch, "hld_proto.md"))
        for header, rows in hld_proto_contract.tables(hld):
            if {"消息", "XYID", "方向", "层", "角色", "字段"}.issubset(header):
                for r in rows:
                    proto_rows.append({"name": r["消息"], "direction": r["方向"], "role": r["角色"]})
    stem_index = {s: i for i, s in enumerate(order)}
    stage_msgs = {}
    for row in proto_rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "")
        if not name or "Relink" in name:
            continue
        if not str(row.get("direction") or "").startswith("S"):
            continue
        if str(row.get("role") or "") != "state":
            continue
        low = name.lower()
        stage = next((stem for step, stem in stem_of.items() if step.lower() in low), None)
        if stage is None:
            stage = next((s for s in order if s != "Idle" and s.lower() in low), None)
        if stage in stem_index:
            stage_msgs.setdefault(stage, []).append(name)
    out.append("\n## 阶段级 S 累积提示（来自本模块 registry，只提醒）\n\n")
    out.append("| 阶段 | 本阶段及更早的阶段级 S |\n| --- | --- |\n")
    for stem in order:
        acc = []
        for st in order[: stem_index[stem] + 1]:
            for msg in stage_msgs.get(st, []):
                if msg not in acc:
                    acc.append(msg)
        out.append("| %s | %s |\n" % (stem, ", ".join(acc) or "—"))
    out.append("\n> ① 框架阶段通知（如财神 / 摸牌 / 出牌区）不在 registry，按注入知识卡补。\n")

    if steps:
        out.append("\n## hld_flow 阶段映射\n\n")
        out.append("| flow 步骤 | 快照阶段 |\n| --- | --- |\n")
        for st in steps:
            out.append("| %s | %s |\n" % (st, stem_of.get(st, st)))

    append_parent_relink(out, args.module_dir)

    target = os.path.join(runtime, "relink_fields_hint.md")
    os.makedirs(runtime, exist_ok=True)
    io.open(target, "w", encoding="utf-8", newline="\n").write("".join(out))
    print("OK hint -> %s（阶段 %d 个，flow 步骤 %d 个）" % (target, len(order), len(steps)))


if __name__ == "__main__":
    main()

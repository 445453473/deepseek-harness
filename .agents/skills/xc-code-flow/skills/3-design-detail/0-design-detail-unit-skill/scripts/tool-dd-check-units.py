#!/usr/bin/env python3
"""校验原卡是否都进了焊环步骤或分拣桶。只做机械校验。"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

_COMMON = next(
    (p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
     if (p / "xc" / "tools" / "common").is_dir()),
    None,
)
if _COMMON and str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
_SCRIPTS = str(Path(__file__).resolve().parent)
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
from profile_yaml import load_unit_config, resolve_skill_yaml  # noqa: E402
from bootstrap import workspace_root  # noqa: E402
from merge_unit_routes import allowed_unit_ids  # noqa: E402
import requirement_cards as cards  # noqa: E402
from server import hld_proto_contract  # noqa: E402

ATOM_RE = cards.REFERENCE


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir() or (parent / "opencode.json").is_file():
            return parent
    return here.parents[4]


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def load_yaml(path: Path):
    return yaml.safe_load(read_text(path)) or {}


def norm(value) -> str:
    return "" if value is None else str(value).strip().strip("`")


def as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [norm(x) for x in value if norm(x)]
    return [norm(value)] if norm(value) else []


def game_id(repo: Path) -> str:
    change = workspace_root() / "xtemp/change.yaml"
    for raw in read_text(change).splitlines():
        if raw.strip().startswith("game_id:"):
            return raw.split(":", 1)[1].split("#", 1)[0].strip().strip("'\"")
    raise SystemExit("missing game_id")


def resolve_module(repo: Path, raw: str | None) -> Path:
    if raw:
        path = Path(raw)
        if not path.is_absolute():
            path = (workspace_root() / path).resolve()
        if (path / "2-arch").is_dir():
            return path
        return path
    return workspace_root() / "xtemp" / game_id(repo)


def ledger_atoms(spec_dir: Path) -> set[str]:
    return {card["id"] for doc in cards.read_delivery(spec_dir) for card in doc["cards"]}


def frozen_messages(module: Path) -> dict:
    path = module / "2-arch" / "hld_proto.md"
    parsed = hld_proto_contract.parse(path.read_text(encoding="utf-8-sig"))
    if not parsed["freeze_table"]:
        raise ValueError(f"{path}: 缺协议冻结表")
    return parsed["messages"]


NEG_DUTY = ("不参与", "不裁决", "不下发", "不处理", "无独立", "不计算", "不校验", "无需")
EVIDENCE = ("通用", "复用", "覆盖", "框架", "无独立", "模板", "已有", "不新增",
            "纯", "无需", "只下发", "UNIT-", "MSG-")


def load_server_duty(module: Path) -> dict[str, str]:
    return {card["id"]: card["analysis_fields"].get("服务端职责", "")
            for doc in cards.read_delivery(module / "1-spec") for card in doc["cards"]}



def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", default=None)
    args = parser.parse_args()
    repo = repo_root()
    module = resolve_module(repo, args.module_dir)
    server_dir = module / "3-design" / "server"
    errors: list[str] = []

    ledger = ledger_atoms(module / "1-spec")
    entries = frozen_messages(module)
    design_bindings = module / "3-design" / "runtime" / "bindings.yaml"
    if not design_bindings.is_file():
        raise ValueError(f"缺详设绑定：{design_bindings}")
    bindings = load_yaml(design_bindings).get("atoms") or {}
    units_doc = load_yaml(server_dir / "units.yaml")
    raw_units = units_doc.get("units") or {}
    units = (
        {norm(row.get("id")): row for row in raw_units if isinstance(row, dict)}
        if isinstance(raw_units, list)
        else raw_units
    )
    config = load_unit_config(module, Path(__file__).resolve().parents[1])
    allowed = allowed_unit_ids(module, config)
    # 框架默认能力 unit：无需求原子项，registry_refs 由 unit.yaml 的 default_units 声明，不与 bindings 对账
    default_units = set((config.get("default_units") or {}).keys())
    step_waivers = config.get("step_waivers") or {}

    if not ledger:
        errors.append("账本未解析到原子项")

    # 原子项归属
    atoms_by_unit: dict[str, set[str]] = {}
    registry_by_unit: dict[str, set[str]] = {}
    duty = load_server_duty(module)
    suspicious: list[tuple[str, str, str]] = []
    for atom in sorted(ledger):
        record = bindings.get(atom) or {}
        atom_units = as_list(record.get("units"))
        no_code = norm(record.get("no_code"))
        if no_code:
            if atom_units or (record.get("registry") or []):
                errors.append(f"{atom}: no_code 时 units/registry 必须为空")
            d = duty.get(atom, "")
            if d and not any(n in d for n in NEG_DUTY) and not any(e in no_code for e in EVIDENCE) and not any(x in no_code for x in ("客户端", "房间层", "框架", "基类", "服务端", "对局服务")):
                suspicious.append((atom, no_code, d))
            continue
        if not atom_units:
            errors.append(f"{atom}: 缺实现单元或 no_code")
        for unit_id in atom_units:
            if unit_id not in allowed:
                errors.append(f"{atom}: 单元不是焊环步骤或分拣桶：{unit_id}")
            if unit_id not in units:
                errors.append(f"{atom}: units.yaml 缺单元 {unit_id}")
            atoms_by_unit.setdefault(unit_id, set()).add(atom)
            registry_by_unit.setdefault(unit_id, set()).update(as_list(record.get("registry")))

    # no_code 证据闸门：服务端职责不是“不参与”时，必须有可核对的理由并人工确认
    if suspicious:
        design_runtime = module / "3-design" / "runtime"
        design_runtime.mkdir(parents=True, exist_ok=True)
        review = design_runtime / "no_code_review.md"
        lines = ["# no_code 待确认", "",
                 "| 原子项 | 服务端职责 | no_code 理由 |", "| --- | --- | --- |"]
        lines += ["| `%s` | %s | %s |" % (a, d.replace("|", "/"), r.replace("|", "/"))
                  for a, r, d in suspicious]
        review.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
        done_file = design_runtime / "no_code_review.done"
        acked: set[str] = set()
        if done_file.is_file():
            acked = set(ATOM_RE.findall(done_file.read_text(encoding="utf-8-sig")))
        unacked = [a for a, _, _ in suspicious if a not in acked]
        if unacked:
            errors.append(
                "no_code 理由不足，需补 unit 或在 no_code_review.done 确认：%s"
                % ",".join(unacked)
            )

    # 单元索引与详设
    phase_refs_all: set[str] = set()
    for unit_id, row in units.items():
        if unit_id not in allowed:
            errors.append(f"units.yaml: 单元不是焊环步骤或分拣桶：{unit_id}")
        atom_refs = set(as_list(row.get("atom_refs")))
        registry_refs = set(as_list(row.get("registry_refs")))
        phase_refs = set(as_list(row.get("phase_refs")))
        phase_refs_all.update(phase_refs)
        expected_atoms = atoms_by_unit.get(unit_id, set())
        if atom_refs != expected_atoms:
            errors.append(
                f"{unit_id}: atom_refs 与 bindings 不一致 {sorted(atom_refs)} != {sorted(expected_atoms)}"
            )
        expected_registry = registry_by_unit.get(unit_id, set())
        if registry_refs != expected_registry and not (
            unit_id in default_units and not expected_atoms
        ):
            errors.append(
                f"{unit_id}: registry_refs 与 bindings 不一致 {sorted(registry_refs)} != {sorted(expected_registry)}"
            )
        for ref in registry_refs:
            if ref not in entries:
                errors.append(f"{unit_id}: 名册不存在 {ref}")

    warnings: list[str] = []
    stages_dir = module / "1-spec" / "stages"
    if stages_dir.is_dir():
        stage_ids: set[str] = set()
        atom_stage: dict[str, str] = {}
        for doc in cards.read_delivery(module / "1-spec"):
            sid = doc["stage"]
            if not sid:
                continue
            stage_ids.add(sid)
            for card in doc["cards"]:
                atom_stage[card["id"]] = sid
        for sid in sorted(stage_ids):
            if sid in phase_refs_all:
                continue
            stage_atoms = [atom for atom, owner in atom_stage.items() if owner == sid]
            if stage_atoms and all(
                (bindings.get(atom) or {}).get("no_code") for atom in stage_atoms
            ):
                continue
            warnings.append(f"{sid}: 没有实现单元引用该阶段")

    # 阶段链 ↔ 单元覆盖：hld_flow 的每个 Step 必须有 owning unit 或 unit.yaml 显式 waiver（数据驱动，不写死阶段名）
    flow_path = module / "2-arch" / "hld_flow.md"
    if flow_path.is_file():
        rows: list[list[str]] = []
        header: list[str] | None = None
        for line in read_text(flow_path).splitlines():
            s = line.strip()
            if not s.startswith("|"):
                if header is not None and rows:
                    break
                continue
            cells = [c.strip().strip("`") for c in s.strip("|").split("|")]
            if "Step" in cells and "前一步" in cells:
                header = cells
                continue
            if header is None:
                continue
            if all(set(c) <= set("-: ") for c in cells):
                continue
            rows.append(cells)
        if header:
            idx = header.index("Step")
            known: dict[str, str] = {}
            for uid in units:
                token = norm(uid).split("-")[-1].lower().replace("_", "")
                known[token] = uid
            for cells in rows:
                if len(cells) <= idx:
                    continue
                parts = re.sub(r"\{.*\}", "", cells[idx]).split()
                if not parts:
                    continue
                tok = parts[0].lower()
                key = tok.replace("_", "")
                waived = step_waivers.get(tok) or step_waivers.get(key)
                if waived:
                    if not isinstance(waived, dict) or not str(waived.get("reason") or "").strip():
                        errors.append(f"step_waivers[{tok}]: 必须写 reason（说明由谁承接）")
                    continue
                if key in known:
                    continue
                errors.append(
                    f"hld_flow 阶段 '{tok}' 无实现单元（units.yaml 无 UNIT-*-{key.upper()}）且未在 unit.yaml step_waivers 声明归属；回 2-arch 补阶段承接，禁止在本阶段改 hld"
                )

    return report(module / "3-design" / "runtime", errors, {
        "atoms": len(ledger),
        "units": len(units),
        "bound_atoms": len(bindings),
    }, warnings)


def report(runtime: Path, errors: list[str], stats: dict, warnings: list[str] | None = None) -> int:
    runtime.mkdir(parents=True, exist_ok=True)
    path = runtime / "unit_check.md"
    lines = [
        "# 实现单元校验",
        "",
        f"结果：{'通过' if not errors else '失败'}",
        "",
        "| 指标 | 数量 |",
        "| --- | --- |",
    ]
    for key, value in stats.items():
        lines.append(f"| {key} | {value} |")
    lines.extend(["", "## 问题", ""])
    lines.extend(f"- {item}" for item in errors) if errors else lines.append("- 无")
    if warnings:
        lines.extend(["", "## 提醒", ""])
        lines.extend(f"- {item}" for item in warnings)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        print(f"FAIL {len(errors)} issue(s)")
        for item in errors:
            print(f"- {item}")
        print(f"report={path}")
        return 1
    print(f"OK atoms={stats.get('atoms')} units={stats.get('units')}")
    print(f"report={path}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL {exc}")
        sys.exit(1)

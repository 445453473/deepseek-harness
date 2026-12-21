#!/usr/bin/env python3
"""合并 unit router 分片，回填 bindings，生成 units.yaml 和每单元输入。"""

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
from profile_yaml import load_unit_config, project_profile, repo_root, resolve_skill_yaml  # noqa: E402
from bootstrap import resolve_workspace_path, workspace_root  # noqa: E402


def unit_id_from_token(token: str) -> str:
    return "UNIT-S-" + re.sub(r"[^A-Za-z0-9]", "", token).upper()


def flow_step_tokens(flow_text: str) -> list[str]:
    """焊环步骤链的 Step 列原文，不读取预制名单。"""
    rows: list[list[str]] = []
    header: list[str] | None = None
    tokens: list[str] = []
    for line in flow_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            if header is not None and rows:
                break
            continue
        cells = [cell.strip().strip("`") for cell in stripped.strip("|").split("|")]
        if "Step" in cells and "前一步" in cells:
            header = cells
            continue
        if header is None:
            continue
        if all(set(cell) <= set("-: ") for cell in cells):
            continue
        rows.append(cells)
    if not header:
        return tokens
    index = header.index("Step")
    for cells in rows:
        if len(cells) <= index:
            continue
        parts = re.sub(r"\{.*\}", "", cells[index]).split()
        if not parts or parts[0] in {"—", "-"}:
            continue
        if parts[0] not in tokens:
            tokens.append(parts[0])
    return tokens


def flow_step_units(flow_text: str) -> set[str]:
    """焊环步骤链的 Step 列推导单元名，不读取预制名单。"""
    return {unit_id_from_token(token) for token in flow_step_tokens(flow_text)}


def additional_unit_errors(config: dict, flow_text: str) -> list[str]:
    """覆盖单元必须对上焊环里的步骤，不能靠 reason 放进无关名字。"""
    token_by_norm = {token.lower().replace("_", ""): token for token in flow_step_tokens(flow_text)}
    errors: list[str] = []
    for unit, spec in (config.get("additional_units") or {}).items():
        if not isinstance(spec, dict):
            errors.append(f"{unit}: additional_units 缺 step")
            continue
        step = str(spec.get("step") or "").strip().strip("`")
        norm = step.lower().replace("_", "")
        if not step or norm not in token_by_norm:
            errors.append(f"{unit}: additional_units.step 不在焊环：{step or '空'}")
            continue
        derived = unit_id_from_token(token_by_norm[norm]).removeprefix("UNIT-S-")
        suffix = str(unit).removeprefix("UNIT-S-")
        if suffix != derived and not suffix.startswith(derived):
            errors.append(f"{unit}: 对不上焊环步骤 {step}")
    return errors


def route_role_units(route_text: str) -> set[str]:
    """非步骤分拣桶取分类表的详设落点或单元列。紧挨 Step 的词是步骤，不进桶。"""
    rows: list[list[str]] = []
    header: list[str] | None = None
    names: set[str] = set()
    for line in route_text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            if header is not None and rows:
                break
            continue
        cells = [cell.strip().strip("`") for cell in stripped.strip("|").split("|")]
        if header is None and ({"详设落点", "单元"} & set(cells)):
            header = cells
            continue
        if header is None:
            continue
        if all(set(cell) <= set("-: ") for cell in cells):
            continue
        rows.append(cells)
    if not header:
        return names
    key = "详设落点" if "详设落点" in header else "单元"
    index = header.index(key)
    for cells in rows:
        if len(cells) <= index:
            continue
        parts = [part for part in re.split(r"[/、\s]+", cells[index]) if part and part not in {"—", "-"}]
        cursor = 0
        while cursor < len(parts):
            token = parts[cursor].strip("`")
            if token in {"", "各", "Step"}:
                cursor += 1
                continue
            if cursor + 1 < len(parts) and parts[cursor + 1] == "Step":
                cursor += 2
                continue
            names.add(unit_id_from_token(token))
            cursor += 1
    return names


def sort_role_units(root: Path | None = None) -> set[str]:
    profile = project_profile(root)
    path = (root or repo_root()) / "xc/knowledge/frameworks/server" / profile / "base/arch/ref-design-route.md"
    if not path.is_file():
        return set()
    return route_role_units(path.read_text(encoding="utf-8-sig"))


def allowed_unit_ids(module: Path, config: dict, root: Path | None = None) -> set[str]:
    flow = module / "2-arch" / "hld_flow.md"
    flow_text = flow.read_text(encoding="utf-8-sig") if flow.is_file() else ""
    names = set(config.get("units") or [])
    for item in additional_unit_errors(config, flow_text):
        names.discard(item.split(":", 1)[0])
    names |= sort_role_units(root)
    if flow_text:
        names |= flow_step_units(flow_text)
    return names
import requirement_cards as cards  # noqa: E402
from server import hld_proto_contract  # noqa: E402
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_unit_input import refresh_design_bindings, route_fingerprint  # noqa: E402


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


def as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    return [str(value).strip()] if str(value).strip() else []


def game_id(repo: Path) -> str:
    change = workspace_root() / "xtemp/change.yaml"
    for raw in read_text(change).splitlines():
        if raw.strip().startswith("game_id:"):
            return raw.split(":", 1)[1].split("#", 1)[0].strip().strip("'\"")
    raise SystemExit("missing game_id")


def module_root(repo: Path, raw: str | None) -> Path:
    if raw:
        path = Path(raw)
        if not path.is_absolute():
            path = (workspace_root() / path).resolve()
        return path.parent if path.name == "2-arch" else path
    return workspace_root() / "xtemp" / game_id(repo)


def default_unit_entries(default_units: dict, existing: dict) -> dict:
    """框架默认能力 unit：无原子项也保留，未被路由引用时补空 atom 条目。"""
    entries = {}
    for unit, spec in sorted((default_units or {}).items()):
        if unit in existing:
            continue
        spec = spec or {}
        entries[unit] = {
            "registry_refs": sorted(str(x) for x in (spec.get("registry") or [])),
            "reason": str(spec.get("reason") or ""),
        }
    return entries


def apply_route(record: dict, units: list[str], messages: list[str]) -> dict:
    """按本轮已裁定路由替换旧处置，保留概要消息关联。"""
    record.pop("no_code", None)
    record["registry"] = list(messages)
    record["units"] = units
    return record


def validate_route_chunk(data: dict, expected: set[str], name: str) -> list[str]:
    """核对路由归属及每张卡的明确处置，不判断业务语义。"""
    if not isinstance(data, dict):
        return [f"{name}: 路由不是映射"]
    routed = data.get("atoms") or {}
    no_code = data.get("no_code") or {}
    if not isinstance(routed, dict) or not isinstance(no_code, dict):
        return [f"{name}: atoms/no_code 必须是映射"]
    errors = []
    actual = set(routed) | set(no_code)
    for card in sorted(expected - actual):
        errors.append(f"{name}: 缺原卡 {card}")
    for card in sorted(actual - expected):
        errors.append(f"{name}: 原卡不属于本分片 {card}")
    for card in sorted(set(routed) & set(no_code)):
        errors.append(f"{name}: {card} 同时声明单元和 no_code")
    for card, units in routed.items():
        if not isinstance(units, list) or not units or any(not isinstance(unit, str) or not unit.strip() for unit in units):
            errors.append(f"{name}: {card} 单元列表为空或无效")
    for card, reason in no_code.items():
        if not isinstance(reason, str) or not reason.strip():
            errors.append(f"{name}: {card} no_code 缺原因")
    return errors


def check_input_freshness(module: Path, manifest: dict, repo: Path) -> list[str]:
    """核对交付卡、分片及路由声明的输入指纹。"""
    if manifest.get("version") != 4:
        return ["单元分片版本无效，请重新准备输入"]
    try:
        current = {card["id"]: card for doc in cards.read_delivery(module / "1-spec") for card in doc["cards"]}
        contract = hld_proto_contract.load(module / "2-arch", set(current))
        arch = contract["bindings"]
        seen = set()
        for chunk in manifest.get("chunks", []):
            path = Path(chunk["path"])
            if not path.is_absolute():
                path = resolve_workspace_path(str(path))
            data = json.loads(read_text(path))
            atoms = data["atoms"]
            digest = route_fingerprint(module, atoms)
            if digest != chunk.get("input_sha256") or digest != data.get("input_sha256"):
                return [f"{chunk['chunk']}: 分片指纹不一致"]
            route = module / "3-design" / "runtime" / "unit_routes" / (chunk["chunk"] + ".yaml")
            if not route.is_file():
                return [f"{chunk['chunk']}: 路由缺失或输入指纹过期"]
            route_doc = load_yaml(route)
            if not isinstance(route_doc, dict) or route_doc.get("input_sha256") != digest:
                return [f"{chunk['chunk']}: 路由缺失或输入指纹过期"]
            errors = validate_route_chunk(route_doc, {atom["id"] for atom in atoms}, chunk["chunk"])
            if errors:
                return errors
            for atom in atoms:
                card = current.get(atom["id"])
                if not card or atom["id"] in seen:
                    return [f"{atom['id']}: 分片原卡缺失或重复"]
                seen.add(atom["id"])
                expected = {"name": card["title"], "stage": card["stage"], "path": card["path"],
                            "line": card["line"], "text": card["original"], "references": card["references"],
                            "registry": list(arch[atom["id"]]),
                            "hld_duty": list(contract["duties"].get(atom["id"], [])),
                            "hld_disposition": list(contract["dispositions"].get(atom["id"], [])),
                            "hld_evidence": list(contract["evidence"].get(atom["id"], []))}
                if any(atom.get(key) != value for key, value in expected.items()):
                    return [f"{atom['id']}: 原卡或概要绑定变化"]
        if seen != set(current):
            return ["单元分片未覆盖全部原卡"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return [f"单元输入不可读取：{exc}"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", default=None)
    args = parser.parse_args()
    repo = repo_root()
    module = module_root(repo, args.module_dir)
    runtime = module / "3-design" / "runtime"
    manifest_path = runtime / "unit_input" / "manifest.json"
    if not manifest_path.is_file():
        print(f"FAIL 缺 manifest：{manifest_path}")
        return 1
    manifest = json.loads(read_text(manifest_path))
    freshness_errors = check_input_freshness(module, manifest, repo)
    if freshness_errors:
        return report(runtime, freshness_errors)
    chunk_atoms: dict[str, dict] = {}
    for chunk in manifest.get("chunks", []):
        path = resolve_workspace_path(str(chunk["path"])) if not Path(chunk["path"]).is_absolute() else Path(chunk["path"])
        data = json.loads(read_text(path))
        for atom in data.get("atoms", []):
            chunk_atoms[atom["id"]] = atom
    expected = set(chunk_atoms)

    config = load_unit_config(module, Path(__file__).resolve().parents[1])
    allowed = allowed_unit_ids(module, config)
    default_units = config.get("default_units") or {}
    # 3-design 只改自己的 bindings 副本，2-arch 的 bindings 冻结
    bindings_path = runtime / "bindings.yaml"
    refresh_design_bindings(module, bindings_path)
    bindings_doc = load_yaml(bindings_path)
    bindings = bindings_doc.get("atoms") or {}

    routes_dir = runtime / "unit_routes"
    files = sorted(routes_dir.glob("chunk_*.yaml"))
    if not files:
        print(f"FAIL 缺分片路由：{routes_dir}")
        return 1

    errors: list[str] = []
    flow_path = module / "2-arch" / "hld_flow.md"
    flow_text = flow_path.read_text(encoding="utf-8-sig") if flow_path.is_file() else ""
    errors.extend(additional_unit_errors(config, flow_text))
    routes: dict[str, list[str]] = {}
    no_code: dict[str, str] = {}
    for path in files:
        data = load_yaml(path)
        for atom, units in (data.get("atoms") or {}).items():
            atom = str(atom).strip()
            if atom in routes or atom in no_code:
                errors.append(f"{atom}: 在多个路由分片重复出现")
                continue
            values = as_list(units)
            for unit in values:
                if unit not in allowed:
                    errors.append(f"{atom}: 单元不是焊环步骤或分拣桶：{unit}")
            routes[atom] = values
        for atom, reason in (data.get("no_code") or {}).items():
            atom = str(atom).strip()
            if atom in routes or atom in no_code:
                errors.append(f"{atom}: 在多个路由分片重复出现")
                continue
            if not str(reason or "").strip():
                errors.append(f"{atom}: no_code 缺原因")
            no_code[atom] = str(reason or "").strip()

    for atom in sorted(expected):
        if atom not in routes and atom not in no_code:
            errors.append(f"{atom}: router 未给单元或 no_code")
    for atom in sorted(set(routes) | set(no_code)):
        if atom not in expected:
            errors.append(f"{atom}: router 多出账本原子项")

    for unit in default_units:
        if unit not in allowed:
            errors.append(f"{unit}: 默认能力 unit 不是焊环步骤或分拣桶")

    if errors:
        return report(runtime, errors)

    atoms_by_unit: dict[str, list[dict]] = {}
    registry_by_unit: dict[str, set[str]] = {}
    for atom, units in routes.items():
        record = apply_route(bindings.get(atom) or {}, units, chunk_atoms[atom]["registry"])
        bindings[atom] = record
        for unit in units:
            atoms_by_unit.setdefault(unit, []).append(chunk_atoms[atom])
            registry_by_unit.setdefault(unit, set()).update(record["registry"])
    for atom, reason in no_code.items():
        record = bindings.get(atom) or {}
        record["registry"] = []
        record["units"] = []
        record["no_code"] = reason
        bindings[atom] = record

    units_doc: dict[str, dict] = {}
    unit_inputs = runtime / "unit_inputs"
    unit_inputs.mkdir(parents=True, exist_ok=True)
    for old in unit_inputs.glob("*.json"):
        old.unlink()
    for unit in sorted(atoms_by_unit):
        atoms = atoms_by_unit[unit]
        registry_refs = sorted(registry_by_unit.get(unit, set()))
        phase_refs = sorted(
            {
                str(item.get("stage") or "").strip()
                for item in atoms
                if str(item.get("stage") or "").strip()
            }
        )
        units_doc[unit] = {
            "atom_refs": [item["id"] for item in atoms],
            "registry_refs": registry_refs,
            "phase_refs": phase_refs,
        }
        path = unit_inputs / f"{unit}.json"
        path.write_text(
            json.dumps(
                {
                    "unit": unit,
                    "atoms": atoms,
                    "registry_refs": registry_refs,
                    "phase_refs": phase_refs,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    for unit, entry in default_unit_entries(default_units, units_doc).items():
        units_doc[unit] = {
            "atom_refs": [],
            "registry_refs": entry["registry_refs"],
            "phase_refs": [],
        }
        (unit_inputs / f"{unit}.json").write_text(
            json.dumps(
                {
                    "unit": unit,
                    "atoms": [],
                    "registry_refs": entry["registry_refs"],
                    "phase_refs": [],
                    "default_reason": entry["reason"],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    bindings_path.write_text(
        yaml.safe_dump({"version": 1, "atoms": bindings}, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    (module / "3-design" / "server" / "units.yaml").write_text(
        yaml.safe_dump({"version": 1, "units": units_doc}, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    (runtime / "owner_scope.yaml").write_text(
        yaml.safe_dump(owner_scope_doc(units_doc, core_domains()), allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    (runtime / "unit_routes.yaml").write_text(
        yaml.safe_dump(
            {"version": 1, "atoms": routes, "no_code": no_code},
            allow_unicode=True,
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    return report(runtime, [], {
        "atoms": len(expected),
        "units": len(units_doc),
        "no_code": len(no_code),
    })


def core_domains() -> list[str]:
    """非 Step 的归属域：从 data/core/logic/ai 四个 skill 的 modules[].type 动态收集。"""
    out: list[str] = []
    try:
        from profile_yaml import resolve_skill_yaml, repo_root
        base = repo_root() / "skills" / "3-design-detail"
        for skill, yname in (("1-design-detail-data-skill", "data.yaml"),
                             ("2-design-detail-core-skill", "core.yaml"),
                             ("4-design-detail-logic-skill", "logic.yaml"),
                             ("5-design-detail-ai-skill", "ai.yaml")):
            path = resolve_skill_yaml(base / skill, yname)
            if not path.is_file():
                continue
            doc = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
            for mod in doc.get("modules") or []:
                if isinstance(mod, dict):
                    typ = str(mod.get("type") or "").strip()
                    if typ and "<" not in typ and typ not in out:
                        out.append(typ)
    except Exception:  # noqa: BLE001
        pass
    return out


def unit_domain(unit_id: str, domains: list[str]) -> tuple[str, str]:
    """单元 -> (type, domain)：命中非 Step 域即该域，否则归 step。"""
    typ = unit_id.split("-")[-1].lower().replace("_", "")
    for dom in domains:
        if typ == dom or dom.startswith(typ) or typ.startswith(dom):
            return typ, dom
    return typ, "step"


def owner_scope_doc(units_doc: dict, domains: list[str]) -> dict:
    units: dict[str, dict] = {}
    for unit, row in units_doc.items():
        typ, domain = unit_domain(unit, domains)
        units[unit] = {
            "type": typ,
            "domain": domain,
            "atoms": list(row.get("atom_refs") or []),
            "may_not": [d for d in domains + ["step"] if d != domain],
        }
    return {"version": 1, "source": "3-design/server/units.yaml",
            "domains": domains + ["step"], "units": units}


def report(runtime: Path, errors: list[str], stats: dict | None = None) -> int:
    path = runtime / "unit_route_check.md"
    lines = ["# unit 路由合并", "", f"结果：{'通过' if not errors else '失败'}", ""]
    if stats:
        for key, value in stats.items():
            lines.append(f"- {key}: {value}")
        lines.append("")
    lines.extend(f"- {item}" for item in errors) if errors else lines.append("- 无")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        print(f"FAIL {len(errors)} issue(s)")
        for item in errors:
            print(f"- {item}")
        print(f"report={path}")
        return 1
    print(f"OK atoms={stats.get('atoms') if stats else 0} units={stats.get('units') if stats else 0}")
    print(f"report={path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

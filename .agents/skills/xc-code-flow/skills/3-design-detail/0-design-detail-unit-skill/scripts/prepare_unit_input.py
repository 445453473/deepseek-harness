#!/usr/bin/env python3
"""将需求交付中的原卡和概要绑定切成单元路由分片。"""

from __future__ import annotations

import argparse
import hashlib
import json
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
import requirement_cards as cards  # noqa: E402
from server import hld_proto_contract  # noqa: E402
from bootstrap import workspace_root  # noqa: E402


def refresh_design_bindings(module: Path, design_path: Path) -> None:
    ids = {card["id"] for doc in cards.read_delivery(module / "1-spec") for card in doc["cards"]}
    arch = hld_proto_contract.load(module / "2-arch", ids)["bindings"]
    data = (yaml.safe_load(read_text(design_path)) or {}) if design_path.is_file() else {}
    atoms = data.setdefault("atoms", {})
    for atom, rec in arch.items():
        tgt = atoms.setdefault(atom, {})
        tgt.setdefault("units", [])
        if not tgt.get("no_code"):
            tgt["registry"] = list(rec)
    for atom in list(atoms):
        if atom not in arch:
            atoms.pop(atom)
    data["version"] = data.get("version") or 1
    design_path.parent.mkdir(parents=True, exist_ok=True)
    design_path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
                           encoding="utf-8")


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


def overview_files() -> tuple[str, ...]:
    """路由指纹覆盖的概要。配置、番型、define 或基线变化后不得复用旧分片。"""
    return (
        "hld_proto.md",
        "hld_flow.md",
        "hld_config.md",
        "hld_fan.md",
        "hld_define.md",
        "runtime/baseline_manifest.yaml",
    )


def route_fingerprint(module: Path, atoms: list[dict]) -> str:
    """路由读取原卡和概要正文；任一列入概要变更都不能复用旧路由。"""
    missing = [name for name in overview_files() if not (module / "2-arch" / name).is_file()]
    if missing:
        raise ValueError("缺概要：" + "、".join(missing))
    inputs = {name: hashlib.sha256((module / "2-arch" / name).read_bytes()).hexdigest()
              for name in overview_files()}
    payload = {"atoms": atoms, "hld": inputs}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", default=None)
    parser.add_argument("--chunk-size", type=int, default=80)
    args = parser.parse_args()
    repo = repo_root()
    module = module_root(repo, args.module_dir)
    try:
        documents = cards.read_delivery(module / "1-spec")
        ids = {card["id"] for doc in documents for card in doc["cards"]}
        contract = hld_proto_contract.load(module / "2-arch", ids)
        bindings = contract["bindings"]
        atoms = [{"id": card["id"], "name": card["title"], "stage": card["stage"],
                  "path": card["path"], "line": card["line"], "text": card["original"],
                  "references": card["references"],
                  "hld_duty": list(contract["duties"].get(card["id"], [])),
                  "hld_disposition": list(contract["dispositions"].get(card["id"], [])),
                  "hld_evidence": list(contract["evidence"].get(card["id"], [])),
                  "registry": list(bindings.get(card["id"], []))}
                 for doc in documents for card in doc["cards"]]
        ids = {item["id"] for item in atoms}
        if not ids:
            raise ValueError("需求交付未解析到原卡")
        if ids != set(bindings):
            raise ValueError(f"概要绑定与需求原卡不一致：缺少 {sorted(ids - set(bindings))}；多出 {sorted(set(bindings) - ids)}")
        if args.chunk_size < 1:
            raise ValueError("分片大小必须大于零")
        missing = [name for name in overview_files() if not (module / "2-arch" / name).is_file()]
        if missing:
            raise ValueError("缺概要：" + "、".join(missing))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"FAIL 单元输入不可读取：{exc}")
        return 1

    out_dir = module / "3-design" / "runtime" / "unit_input"
    size = args.chunk_size
    chunks = []
    payloads = {}
    for offset in range(0, len(atoms), size):
        part = atoms[offset:offset + size]
        name = f"chunk_{len(chunks) + 1:02d}"
        path = out_dir / f"{name}.json"
        digest = route_fingerprint(module, part)
        payloads[path.name] = json.dumps({"chunk": name, "input_sha256": digest, "atoms": part}, ensure_ascii=False, indent=2) + "\n"
        chunks.append(
            {
                "chunk": name,
                "path": str(path.relative_to(repo)).replace("\\", "/") if path.is_relative_to(repo) else str(path),
                "atom_count": len(part),
                "input_sha256": digest,
                "atoms": [item["id"] for item in part],
            }
        )

    manifest = {"version": 4, "total_atoms": len(atoms), "chunk_size": size, "chunks": chunks}
    manifest_path = out_dir / "manifest.json"
    payloads[manifest_path.name] = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    existed = out_dir.exists() and any(out_dir.iterdir())
    stale = existed and (
        {p.name for p in out_dir.iterdir()} != set(payloads)
        or any(not (out_dir / name).is_file()
               or (out_dir / name).read_text(encoding="utf-8-sig") != text
               for name, text in payloads.items()))
    if not existed or stale:
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, text in payloads.items():
            (out_dir / name).write_text(text, encoding="utf-8")
        for old in list(out_dir.iterdir()):
            if old.name not in payloads:
                old.unlink()
    if stale:
        routes = module / "3-design" / "runtime" / "unit_routes"
        if routes.is_dir():
            for route in routes.glob("*.yaml"):
                route.unlink()
    refresh_design_bindings(module, module / "3-design" / "runtime" / "bindings.yaml")
    print(f"OK atoms={len(atoms)} chunks={len(chunks)} manifest={manifest_path}"
          + (" rebuilt=1" if stale else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

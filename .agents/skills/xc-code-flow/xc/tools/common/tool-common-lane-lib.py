# -*- coding: utf-8 -*-

# @xc.asset id: tool-common-lane-lib
# @layer: tool
# @stage: -
# @profile: -
# @purpose: tool-common-lane-lib
# @owners: tools

"""Lane helpers for task / code-implement (server|client|both)."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, List, Optional

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

VALID_LANES = ("server", "client", "both", "integration")
LANE_TASK_FILES = {
    "server": "task_server.md",
    "client": "task_client.md",
}
LEGACY_TASK = "task.md"
LANE_STATUS = "runtime/lane_status.yaml"


def norm_lane(lane: Optional[str]) -> str:
    s = (lane or "both").strip().lower()
    aliases = {
        "s": "server",
        "srv": "server",
        "逻辑": "server",
        "服务端": "server",
        "c": "client",
        "cli": "client",
        "客户端": "client",
        "all": "both",
        "双端": "both",
        "b": "both",
        "i": "integration",
        "联调": "integration",
    }
    s = aliases.get(s, s)
    if s not in VALID_LANES:
        raise ValueError("lane must be server|client|both|integration, got %r" % lane)
    return s


def expand_lanes(lane: str) -> List[str]:
    """Concrete work lanes (excludes integration meta)."""
    lane = norm_lane(lane)
    if lane == "both":
        return ["server", "client"]
    if lane == "integration":
        return []
    return [lane]


def resolve_task_file(module_dir: Path, lane: str) -> Path:
    """Resolve task md for a concrete lane with legacy fallback for server."""
    lane = norm_lane(lane)
    if lane in ("both", "integration"):
        raise ValueError("resolve_task_file needs concrete server|client")
    preferred = module_dir / LANE_TASK_FILES[lane]
    if preferred.is_file():
        return preferred
    legacy = module_dir / LEGACY_TASK
    if lane == "server" and legacy.is_file():
        return legacy
    return preferred  # may not exist yet


def task_files_for_check(module_dir: Path, lane: str) -> List[Path]:
    lane = norm_lane(lane)
    if lane == "integration":
        p = module_dir / "integration.md"
        return [p] if p.is_file() else []
    out: List[Path] = []
    for ln in expand_lanes(lane):
        p = resolve_task_file(module_dir, ln)
        if p.is_file():
            out.append(p)
    return out


def write_lane_status(
    module_dir: Path,
    *,
    server: Optional[str] = None,
    client: Optional[str] = None,
    integration: Optional[str] = None,
) -> Path:
    """Merge-update runtime/lane_status.yaml."""
    if yaml is None:
        raise RuntimeError("PyYAML required for lane_status")
    path = module_dir / LANE_STATUS
    path.parent.mkdir(parents=True, exist_ok=True)
    data: Dict = {}
    if path.is_file():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    # 只保留 lanes.*，去掉历史顶层 server/client 避免与 lanes 双写不一致
    for k in ("server", "client", "integration"):
        data.pop(k, None)
    data.setdefault("lanes", {})
    if not isinstance(data["lanes"], dict):
        data["lanes"] = {}
    if server is not None:
        data["lanes"]["server"] = server
    if client is not None:
        data["lanes"]["client"] = client
    if integration is not None:
        data["lanes"]["integration"] = integration
    # 缺省端标 absent，便于一眼看状态
    data["lanes"].setdefault("server", "absent")
    data["lanes"].setdefault("client", "absent")
    path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return path


def write_task_index_shell(module_dir: Path, lanes_present: Iterable[str]) -> Path:
    """Compat task.md index pointing at lane files."""
    lanes = list(lanes_present)
    lines = [
        "# 任务索引（兼容壳）",
        "",
        "> 正式清单已按端拆分。请使用 `task_server.md` / `task_client.md`；",
        "> `6-code-implement --lane server`（code-implement-skill；client 写码未落地）。",
        "",
        "| 端 | 文件 |",
        "| --- | --- |",
    ]
    if "server" in lanes or (module_dir / "task_server.md").is_file():
        lines.append("| server | [task_server.md](./task_server.md) |")
    elif (module_dir / LEGACY_TASK).is_file() and not (module_dir / "task_server.md").is_file():
        lines.append("| server（旧单体） | [task.md](./task.md) |")
    if "client" in lanes or (module_dir / "task_client.md").is_file():
        lines.append("| client | [task_client.md](./task_client.md) |")
    if (module_dir / "integration.md").is_file():
        lines.append("| integration | [integration.md](./integration.md) |")
    lines.append("")
    path = module_dir / LEGACY_TASK
    # Only overwrite if we have lane files; if only legacy content, leave it
    if (module_dir / "task_server.md").is_file() or (module_dir / "task_client.md").is_file():
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def runtime_tasks_dir(module_dir: Path, lane: Optional[str] = None) -> Path:
    base = module_dir / "runtime" / "tasks"
    if not lane or norm_lane(lane) in ("both", "integration"):
        return base
    return base / norm_lane(lane)

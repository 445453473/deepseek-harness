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

VALID_LANES = ("server", "client", "test", "both", "three", "integration")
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
        "t": "test",
        "测试": "test",
        "测试端": "test",
        "all": "both",
        "双端": "both",
        "三端": "three",
        "b": "both",
        "i": "integration",
        "联调": "integration",
    }
    s = aliases.get(s, s)
    if s not in VALID_LANES:
        raise ValueError("lane must be server|client|test|both|three|integration, got %r" % lane)
    return s


def lane_enabled(lanes: Optional[dict], lane: str) -> bool:
    """profile.common.lanes 是能力上限：显式 lane 只能收窄，不能突破。"""
    if not lanes:
        return True
    if lane in ("server", "both") and lanes.get("server") is False:
        return False
    if lane in ("client", "both") and lanes.get("client") is False:
        return False
    if lane == "test" and lanes.get("test") is False:
        return False
    return True


def test_design_required(lanes: Optional[dict]) -> bool:
    """测试设计闸：缺省键视为启用；仅显式 test: false 才跳过 specified。"""
    return (lanes or {}).get("test") is not False


def design_specified_issues(
    module_dir: Path,
    root: Path,
    module: str,
    timeout: int = 120,
) -> List[str]:
    """核 blueprint 测试设计已到 specified。调用方先用 test_design_required 决定是否检查。"""
    import subprocess
    import sys

    issues: List[str] = []
    plan = module_dir / "blueprint" / "test" / "7-check" / "PLAN.md"
    status = module_dir / "blueprint" / "runtime" / "test" / "7-check" / "status.json"
    if not plan.is_file() or plan.stat().st_size == 0:
        issues.append("缺 blueprint/test/7-check/PLAN.md")
    if not status.is_file() or status.stat().st_size == 0:
        issues.append("缺 blueprint/runtime/test/7-check/status.json")
    cli = root / "scripts" / "xc-test" / "cli.py"
    try:
        proc = subprocess.run(
            [sys.executable, str(cli), "check", "--module", module],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        issues.append("测试设计 check 超时（%ss）" % timeout)
        return issues
    if proc.returncode != 0:
        detail = ((proc.stdout or "") + (proc.stderr or "")).strip()[-400:]
        issues.append("测试设计尚未 specified" + (("：" + detail) if detail else ""))
    return issues


def assert_lane_enabled(lanes: Optional[dict], lane: str) -> str:
    if not lane_enabled(lanes, lane):
        raise SystemExit(
            "lane %s 被 profile.common.lanes 关闭（server=%r client=%r test=%r）"
            % (
                lane,
                (lanes or {}).get("server"),
                (lanes or {}).get("client"),
                (lanes or {}).get("test"),
            )
        )
    return lane


def request_includes_test(requested: str) -> bool:
    """本次要不要跑测试设计。both 不算。"""
    text = (requested or "").strip()
    if text in ("three", "test"):
        return True
    if "," not in text:
        return False
    return any(norm_lane(part.strip()) == "test" for part in text.split(",") if part.strip())


def expand_run_lanes(requested: str, lanes: Optional[dict], stage: str) -> list[str]:
    """both 只含服务端和客户端。three 是三端。逗号列表是口述组合。"""
    text = (requested or "").strip()
    if text == "auto":
        text = resolve_profile_lane("auto", lanes)
    strict = False
    if "," in text:
        names: list[str] = []
        for part in text.split(","):
            name = norm_lane(part.strip())
            if name not in ("server", "client", "test"):
                raise SystemExit("组合里只能写 server、client、test")
            if name not in names:
                names.append(name)
        strict = True
    elif text == "three":
        names = ["server", "client", "test"]
        strict = True
    elif text == "both":
        names = ["server", "client"]
    else:
        names = [norm_lane(text)]
        strict = True
    if stage != "blueprint":
        names = [name for name in names if name != "test"]
        if not names:
            raise SystemExit("test 端只存在于详设")
    chosen: list[str] = []
    closed: list[str] = []
    for name in names:
        if lane_enabled(lanes, name):
            chosen.append(name)
        else:
            closed.append(name)
    if strict and closed:
        raise SystemExit(
            "lane %s 被 profile.common.lanes 关闭（server=%r client=%r test=%r）"
            % (
                ",".join(closed),
                (lanes or {}).get("server"),
                (lanes or {}).get("client"),
                (lanes or {}).get("test"),
            )
        )
    if text == "three" and stage == "blueprint" and set(chosen) != {"server", "client", "test"}:
        raise SystemExit("三端需要 server、client、test 都启用")
    if not chosen:
        raise SystemExit("profile.common.lanes 未启用可执行端")
    return chosen


def resolve_profile_lane(requested: str, lanes: Optional[dict]) -> str:
    """未指定端时按 profile 的服务端/客户端开关选择；缺省开关保持启用。不含测试端。"""
    if requested != "auto":
        if requested == "three" or "," in requested:
            expand_run_lanes(requested, lanes, "blueprint")
            return requested
        return assert_lane_enabled(lanes, requested)
    configured = lanes or {}
    enabled = [name for name in ("server", "client") if configured.get(name) is not False]
    if not enabled:
        raise SystemExit("profile.common.lanes 未启用任何端")
    return "both" if len(enabled) == 2 else enabled[0]


def resolve_stage_lane(stage: str, requested: str, lanes: Optional[dict]) -> str:
    """按阶段解析端别。blueprint 的 auto 在三端都启用时为 three；显式 both 仍只有服务端和客户端。"""
    text = (requested or "auto").strip() or "auto"
    design = stage in ("3", "blueprint")
    if text != "auto":
        if text == "three" or "," in text:
            expand_run_lanes(text, lanes, "blueprint" if design else "land-source")
            return text
        return assert_lane_enabled(lanes, text)
    if stage in ("1", "brief"):
        return "server"
    if design and all(lane_enabled(lanes, name) for name in ("server", "client", "test")):
        return "three"
    return resolve_profile_lane("auto", lanes)


# 服务端详设、写码不做分片。运行记录按阶段和端分开，这两段的服务端记录不带 analysis_passed。
SERVER_ANALYSIS_OPTIONAL_STAGES = ("blueprint", "land-source")


def server_analysis_satisfied(stage: str, record: dict) -> bool:
    """服务端运行记录的分片栏。blueprint / land-source 没有这栏；其余阶段必须分析通过。"""
    if stage in SERVER_ANALYSIS_OPTIONAL_STAGES:
        return True
    return bool(record.get("analysis_passed")) and not record.get("analysis_skipped")


def expand_lanes(lane: str) -> List[str]:
    """Concrete work lanes (excludes integration meta). both 不含 test（test 仅 blueprint）。"""
    lane = norm_lane(lane)
    if lane == "both":
        return ["server", "client"]
    if lane == "integration":
        return []
    return [lane]


def resolve_task_file(module_dir: Path, lane: str) -> Path:
    """Resolve task md for a concrete lane with legacy fallback for server."""
    lane = norm_lane(lane)
    if lane in ("both", "integration", "test"):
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
        "> 写码走 `land-source --lane server|client|both`；规则测试走 `replay-table`。",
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

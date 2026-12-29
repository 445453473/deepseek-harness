# -*- coding: utf-8 -*-
"""1-test-env：回放通道可达性闸 + host + so_action，写入 1-env。

核心是 replay_ready（源码静态核心流）。不过不得进 2-so / run。
host（docker/镜像）同挡。so_action 仅建议 2-so 执行 skip|copy|compile。
占位项 id=bootstrap 不算通过。
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path
from typing import Any

from core import artifacts, paths
from core.pipeline import ids, replay_ready, so_prep
from execution.autogp import DEFAULT_IMAGE

def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run(argv: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


def _logic_host_item() -> dict[str, str]:
    if shutil.which("docker") is None:
        return {"id": "logic-host", "status": "fail", "note": "docker 不在 PATH"}
    try:
        info = _run(["docker", "info"])
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"id": "logic-host", "status": "fail", "note": "docker info 失败：%s" % exc}
    if info.returncode != 0:
        tail = (info.stderr or info.stdout or "").strip().splitlines()
        return {
            "id": "logic-host",
            "status": "fail",
            "note": "docker 不可用：%s" % (tail[-1] if tail else "info exit %s" % info.returncode),
        }
    try:
        image = _run(["docker", "image", "inspect", DEFAULT_IMAGE])
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"id": "logic-host", "status": "fail", "note": "检查回放镜像失败：%s" % exc}
    if image.returncode != 0:
        return {
            "id": "logic-host",
            "status": "fail",
            "note": "回放镜像不在本机：%s" % DEFAULT_IMAGE,
        }
    return {"id": "logic-host", "status": "pass", "note": "docker info 可用；镜像 %s" % DEFAULT_IMAGE}


def _expand_globs(root: Path) -> list[Path]:
    seen: set[Path] = set()
    files: list[Path] = []
    for pattern in (
        "**/common_game/*init*.cpp",
        "**/common_game/*logic*.cpp",
        "**/common_ai_model/**/*.cpp",
        "**/common_ai_model/**/*.h",
        "**/common_ai_model/**/*.hpp",
        "**/ai_model_game/**/*.cpp",
        "**/ai_model_game/**/*.h",
        "**/ai_model_game/**/*.hpp",
    ):
        for path in root.glob(pattern):
            if path.is_file() and path not in seen:
                seen.add(path)
                files.append(path)
    files.sort(key=lambda p: str(p.relative_to(root)).replace("\\", "/"))
    return files


def source_fingerprint(series_root: Path) -> dict[str, Any]:
    """系列回放相关源指纹（相对路径 + sha256）。"""
    root = Path(series_root)
    if not root.is_dir():
        return {"algo": "sha256-paths", "digest": "", "files": []}
    entries = []
    digest = hashlib.sha256()
    for path in _expand_globs(root):
        rel = str(path.relative_to(root)).replace("\\", "/")
        file_hash = _sha256(path)
        entries.append({"path": rel, "sha256": file_hash})
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("utf-8"))
        digest.update(b"\n")
    return {"algo": "sha256-paths", "digest": digest.hexdigest() if entries else "", "files": entries}


def decide_so_action(
    module: str,
    *,
    game_id: str,
    fingerprint: dict[str, Any],
    rebuild: bool = False,
) -> dict[str, str]:
    """在 replay_ready 已通过的前提下建议 skip|copy|compile。"""
    if rebuild:
        return {"id": "so_action", "status": "pass", "action": "compile", "note": "强制 rebuild"}
    digest = str(fingerprint.get("digest") or "")
    prev = artifacts.read_json_or(paths.env_fingerprint(module), {}) or {}
    prev_digest = str(prev.get("digest") or "")
    auth = paths.authority_debug_so(module, game_id)
    if auth is not None and digest and digest == prev_digest:
        return {
            "id": "so_action",
            "status": "pass",
            "action": "skip",
            "note": "权威 SO 已在且源指纹未变：%s" % auth.name,
        }
    try:
        logic_dir = so_prep.resolve_identity(module, game_id)["logic_dir"]
        cached = so_prep.find_4code_debug_so(module, game_id, logic_dir=logic_dir)
    except Exception as exc:  # noqa: BLE001
        cached = None
        cache_note = "解析 land-source SO 失败：%s" % str(exc)[:120]
    else:
        cache_note = ""
    if cached is not None and digest and digest == prev_digest:
        return {
            "id": "so_action",
            "status": "pass",
            "action": "copy",
            "note": "land-source SO 可拷且指纹未变：%s" % cached.name,
        }
    if cached is not None and not digest:
        return {
            "id": "so_action",
            "status": "pass",
            "action": "copy",
            "note": "有 land-source SO，系列指纹空：%s" % cached.name,
        }
    if cached is not None:
        return {
            "id": "so_action",
            "status": "pass",
            "action": "copy",
            "note": "有 land-source SO，指纹已变或首次：%s（默认先拷；需新编用 so-prep --rebuild）" % cached.name,
        }
    note = cache_note or "无权威 SO 且无 land-source SO，须编译"
    return {"id": "so_action", "status": "pass", "action": "compile", "note": note}


def check(module: str, *, rebuild_hint: bool = False) -> dict[str, Any]:
    """实检并覆盖写入 report.md、status.json、replay-defects、fingerprint。"""
    items: list[dict[str, Any]] = []
    defects: list[dict[str, Any]] = []
    fingerprint: dict[str, Any] = {"algo": "sha256-paths", "digest": "", "files": []}
    so_action = {"id": "so_action", "status": "fail", "action": "blocked", "note": "replay_ready 未过"}
    game_id = str(module)

    try:
        roots = replay_ready.resolve_scan_roots(module)
        game_id = so_prep.resolve_identity(module).get("game_id") or game_id
        series_root = Path(roots["series_root"])
        scan = replay_ready.scan_replay_ready(
            module,
            series_root=series_root,
            code_root=roots.get("code_root"),
            framework_roots=roots.get("framework_roots"),
        )
        fingerprint = source_fingerprint(series_root)
        for item in scan.get("items") or []:
            items.append({
                "id": "replay-%s" % item["id"],
                "status": item["status"],
                "note": item.get("note") or "",
                **({"file": item["file"]} if item.get("file") else {}),
            })
        defects = list(scan.get("defects") or [])
        replay_ok = scan.get("status") == "pass"
    except Exception as exc:  # noqa: BLE001
        items.append({
            "id": "replay-ready",
            "status": "fail",
            "note": "回放通道扫描失败：%s" % str(exc)[:200],
        })
        defects = [{"id": "replay-ready", "note": str(exc)[:200]}]
        replay_ok = False

    host = _logic_host_item()
    items.append(host)

    if replay_ok:
        so_action = decide_so_action(
            module, game_id=game_id, fingerprint=fingerprint, rebuild=rebuild_hint,
        )
    items.append({
        "id": so_action["id"],
        "status": so_action["status"],
        "note": "%s（%s）" % (so_action.get("action"), so_action.get("note")),
        "action": so_action.get("action"),
    })

    core_ok = replay_ok and host["status"] == "pass"
    status = "pass" if core_ok else "fail"
    doc = {
        "schema_version": "xflow-test-env",
        "module": module,
        "status": status,
        "replay_ready": "pass" if replay_ok else "fail",
        "so_action": so_action.get("action"),
        "source_fingerprint": fingerprint.get("digest") or "",
        "items": items,
    }
    artifacts.write_json(paths.env_status(module), doc)
    artifacts.write_json(paths.env_replay_defects(module), {
        "schema_version": "xflow-test-replay-defects",
        "module": module,
        "status": "pass" if not defects else "fail",
        "defects": defects,
    })
    if replay_ok and fingerprint.get("digest"):
        artifacts.write_json(paths.env_fingerprint(module), fingerprint)

    lines = [
        "# 环境验收（回放通道闸）",
        "",
        "结论：%s" % ids.show(status, ids.GATE_VALUE_LABEL),
        "",
        "## replay_ready",
        "",
    ]
    for item in items:
        if str(item.get("id") or "").startswith("replay-") or item.get("id") == "replay-ready":
            lines.append(
                "- %s：%s（%s）"
                % (item["id"], ids.show(item["status"], ids.GATE_VALUE_LABEL), item.get("note") or "")
            )
    lines.extend(["", "## host", ""])
    lines.append(
        "- %s：%s（%s）"
        % (host["id"], ids.show(host["status"], ids.GATE_VALUE_LABEL), host.get("note") or "")
    )
    lines.extend(["", "## so_action", ""])
    lines.append(
        "- action=%s：%s"
        % (so_action.get("action"), so_action.get("note") or "")
    )
    if defects:
        lines.extend(["", "## defects", ""])
        for defect in defects:
            loc = defect.get("file") or ""
            lines.append("- %s：%s%s" % (
                defect.get("id"),
                defect.get("note") or "",
                (" @ %s" % loc) if loc else "",
            ))
    lines.append("")
    artifacts.write_text(paths.env_dir(module) / "report.md", "\n".join(lines))
    return doc

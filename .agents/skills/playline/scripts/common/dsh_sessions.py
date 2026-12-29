# -*- coding: utf-8 -*-
"""读取 DSH 会话投影缓存：token、耗时和子 Agent 身份。"""
from __future__ import annotations

import json
import os
from pathlib import Path

SAFE_SESSION = __import__("re").compile(r"^[A-Za-z0-9_-]{1,100}$")


def dsh_home() -> Path | None:
    env = os.environ.get("DSH_HOME", "").strip()
    if env:
        path = Path(env).expanduser()
        return path if path.is_dir() else None
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / ".dshhome"
        if candidate.is_dir():
            return candidate
    return None


def session_cache_dir(home: Path | None = None) -> Path | None:
    root = home or dsh_home()
    if root is None:
        return None
    path = root / "storages" / "session_projcache" / "sessions"
    return path if path.is_dir() else None


def _norm(path: str | Path) -> str:
    return str(Path(path).expanduser().resolve()).replace("\\", "/").casefold()


def _row(rows: dict, key: str):
    item = rows.get(key) if isinstance(rows, dict) else None
    return item.get("val") if isinstance(item, dict) else None


def _read_session(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    record = data.get("record") if isinstance(data, dict) else None
    if not isinstance(record, dict):
        return None
    identity = record.get("identity") if isinstance(record.get("identity"), dict) else {}
    rows = record.get("rows") if isinstance(record.get("rows"), dict) else {}
    session_id = path.stem
    if not SAFE_SESSION.fullmatch(session_id):
        return None
    created = identity.get("createdAt")
    times = _row(rows, "timeContext") if isinstance(_row(rows, "timeContext"), dict) else {}
    last = times.get("lastMessageTime") if isinstance(times, dict) else None
    stats = _row(rows, "sessionStats") if isinstance(_row(rows, "sessionStats"), dict) else {}
    usage = _row(rows, "tokenUsage") if isinstance(_row(rows, "tokenUsage"), dict) else {}
    totals = usage.get("totals") if isinstance(usage.get("totals"), dict) else {}
    subagent = _row(rows, "subagent") if isinstance(_row(rows, "subagent"), dict) else {}
    ident = subagent.get("identity") if isinstance(subagent.get("identity"), dict) else {}
    catalog = _row(rows, "subagentCatalog") if isinstance(_row(rows, "subagentCatalog"), dict) else {}
    children = []
    head = catalog.get("head") if isinstance(catalog.get("head"), dict) else {}
    for item in head.get("values") or []:
        if isinstance(item, dict) and item.get("childId"):
            children.append(item)
    cwd = identity.get("cwd") or _row(rows, "workingDirectory") or ""
    return {
        "session_id": session_id,
        "cwd": str(cwd or ""),
        "created_at_ms": int(created) if isinstance(created, (int, float)) else None,
        "last_message_ms": int(last) if isinstance(last, (int, float)) else None,
        "title": _row(rows, "title"),
        "label": ident.get("label") or "",
        "children": children,
        "turns": stats.get("turns"),
        "steps": stats.get("steps"),
        "llm_ms": stats.get("llmMs"),
        "tool_ms": stats.get("toolMs"),
        "open_step": stats.get("openStep"),
        "input": totals.get("uncachedInputTokens"),
        "output": totals.get("outputTokens"),
        "cache_read": totals.get("cacheReadTokens"),
        "source": str(path),
    }


def list_workspace_sessions(workspace: Path, *, start_ms: int | None = None,
                            end_ms: int | None = None, home: Path | None = None) -> list[dict]:
    cache = session_cache_dir(home)
    if cache is None:
        return []
    wanted = _norm(workspace)
    found = []
    for path in sorted(cache.glob("*.json")):
        row = _read_session(path)
        if not row or not row["cwd"] or _norm(row["cwd"]) != wanted:
            continue
        created = row["created_at_ms"] or 0
        last = row["last_message_ms"] or created
        if start_ms is not None and last < start_ms:
            continue
        if end_ms is not None and created > end_ms:
            continue
        found.append(row)
    names = {}
    for row in found:
        for child in row["children"]:
            child_id = str(child.get("childId") or "")
            if child_id:
                names[child_id] = str(child.get("name") or child.get("label") or "")
    for row in found:
        row["agent_name"] = names.get(row["session_id"]) or row["label"] or row["title"] or row["session_id"]
        row["is_child"] = bool(row["label"] or row["session_id"] in names)
    return found


def sessions_root(home: Path | None = None) -> Path | None:
    root = home or dsh_home()
    if root is None:
        return None
    path = root / "sessions"
    return path if path.is_dir() else None


def session_log_path(session_id: str, home: Path | None = None) -> Path | None:
    if not session_id or not SAFE_SESSION.fullmatch(session_id):
        return None
    root = sessions_root(home)
    if root is None:
        return None
    names = ("session.v4.jsonl", "session.v4.jsonl.zstd")
    for folder in root.glob("*"):
        if not folder.is_dir():
            continue
        session_dir = folder / session_id
        if not session_dir.is_dir():
            continue
        for name in names:
            path = session_dir / name
            if path.is_file():
                return path
    return None


def _decode_log(path: Path) -> str:
    raw = path.read_bytes()
    if path.name.endswith(".zstd"):
        from compression import zstd
        raw = zstd.decompress(raw)
    return raw.decode("utf-8", errors="replace")


def read_session_events(session_id: str, home: Path | None = None) -> list[dict]:
    path = session_log_path(session_id, home)
    if path is None:
        return []
    try:
        text = _decode_log(path)
    except (OSError, ValueError):
        return []
    events = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            events.append(item)
    return events


def token_totals(sessions: list[dict]) -> dict:
    keys = ("input", "output", "cache_read")
    values = {key: 0 for key in keys}
    if not sessions:
        return {"status": "unavailable", "input": None, "output": None, "cache_read": None,
                "reason": "没有匹配的 DSH 会话"}
    for row in sessions:
        if any(not isinstance(row.get(key), (int, float)) or isinstance(row.get(key), bool) for key in keys):
            return {"status": "unavailable", "input": None, "output": None, "cache_read": None,
                    "reason": "DSH 会话缺 tokenUsage.totals"}
        for key in keys:
            values[key] += int(row[key])
    return {"status": "actual", **values, "source": "dsh.session_projcache.tokenUsage.totals"}

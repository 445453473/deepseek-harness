# -*- coding: utf-8 -*-
"""本机控制台：调用现成的 xc-flow-driver，读取任务状态和 OpenCode 日志。"""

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
from bootstrap import workspace_root  # noqa: E402

import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from run_commands import command_plan
from run_workspace import WorkspaceError, allocate_ports, create_run_workspace, isolate_local_dev, pin_identity, remove_run_workspace

_BJT = timezone(timedelta(hours=8))
STAGES = ("1-spec", "2-arch", "3-design", "4-code")
LANES = ("shared", "server", "client")
RUN_ACTIONS = {"run", "fix", "resolve", "rerun", "recheck"}
LOG_TAIL_BYTES = 1_500_000


class ConsoleError(Exception):
    """调用方能直接展示的失败。"""


def _console_lane_ok(lane: str) -> bool:
    if lane in ("server", "client", "both", "three"):
        return True
    if "," not in lane:
        return False
    parts = [part.strip() for part in lane.split(",") if part.strip()]
    return bool(parts) and all(part in ("server", "client", "test") for part in parts)


def parse_plan(text: str) -> list[dict]:
    steps = []
    for raw in text.splitlines():
        line = raw.strip()
        if "[" not in line or not line.endswith("]"):
            continue
        body, mark = line.rsplit("[", 1)
        parts = body.split()
        if len(parts) < 4 or not parts[0].isdigit():
            continue
        skill = " ".join(parts[3:])
        stage, lane = parts[1], parts[2]
        steps.append(
            {
                "number": int(parts[0]),
                "stage": stage,
                "lane": lane,
                "skill": skill,
                "mark": mark[:-1],
                "key": "%s/%s/%s" % (stage, lane, skill),
            }
        )
    return steps


def split_log_name(name: str) -> dict | None:
    stem = name[:-4] if name.endswith(".log") else name
    for stage in STAGES:
        prefix = stage + "-"
        if not stem.startswith(prefix):
            continue
        rest = stem[len(prefix) :]
        for lane in LANES:
            lane_prefix = lane + "-"
            if rest.startswith(lane_prefix):
                skill = rest[len(lane_prefix) :]
                if not skill:
                    return None
                return {
                    "stage": stage,
                    "lane": lane,
                    "skill": skill,
                    "key": "%s/%s/%s" % (stage, lane, skill),
                }
    return None


def _brief(text: str, limit: int = 160) -> str:
    flat = " ".join(str(text).split())
    if len(flat) <= limit:
        return flat
    return flat[:limit] + "…"


def _text_of(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("message", "text", "reason"):
            found = value.get(key)
            if isinstance(found, str) and found.strip():
                return found
    return ""


def _agent_name(title: str) -> str:
    name = str(title or "").strip()
    suffix = " (@general subagent)"
    if name.endswith(suffix):
        name = name[: -len(suffix)].strip()
    return name


def _tool_text(part: dict) -> str:
    name = str(part.get("tool") or part.get("name") or "tool")
    if name in ("task", "subagent"):
        name = "子 agent"
    state = part.get("state") if isinstance(part.get("state"), dict) else {}
    title = str(state.get("title") or "").strip()
    if not title:
        raw = state.get("input")
        if isinstance(raw, dict):
            title = str(raw.get("description") or raw.get("filePath") or raw.get("command") or "")
        elif isinstance(raw, str):
            title = raw
    status = str(state.get("status") or "").strip()
    bits = [name]
    if title.strip():
        bits.append(_brief(title))
    if status:
        bits.append(status)
    return " · ".join(bits)


def message_from_event(obj: dict) -> dict | None:
    """把一行 OpenCode JSON 收成一条可展示的话。认不出的事件丢掉。"""
    if not isinstance(obj, dict):
        return None
    typ = str(obj.get("type") or obj.get("event") or "")
    props = obj.get("properties") if isinstance(obj.get("properties"), dict) else {}
    err = obj.get("error") if obj.get("error") is not None else props.get("error")
    if typ.endswith("error") or err:
        text = _text_of(err) or _text_of(obj.get("message"))
        if text.strip():
            return _with_time(obj, {"role": "system", "text": text.strip()})
    part = props.get("part") if isinstance(props.get("part"), dict) else obj.get("part")
    if not isinstance(part, dict):
        part = None
    delta = props.get("delta")
    if isinstance(delta, str) and delta:
        part_id = str((part or {}).get("id") or "delta")
        role = "thinking" if (part and str(part.get("type") or "") == "reasoning") or "reasoning" in typ else "assistant"
        return _with_time(obj, {"role": role, "text": delta, "partial": True, "id": part_id})
    if part:
        part_type = str(part.get("type") or "")
        part_id = str(part.get("id") or part_type or "part")
        if part_type in ("text", "reasoning") and isinstance(part.get("text"), str) and part["text"]:
            return _with_time(obj, {
                "role": "thinking" if part_type == "reasoning" else "assistant",
                "text": part["text"],
                "partial": True,
                "replace": True,
                "id": part_id,
            })
        if part_type in ("tool", "tool-invocation", "tool_use"):
            return _with_time(obj, {"role": "tool", "text": _tool_text(part)})
    text = props.get("text") if isinstance(props.get("text"), str) else obj.get("text")
    if isinstance(text, str) and text.strip() and typ in ("text", "message", ""):
        return _with_time(obj, {"role": "assistant", "text": text, "partial": True, "replace": True, "id": "plain"})
    return None


def _with_time(obj: dict, piece: dict) -> dict:
    stamp = obj.get("timestamp")
    if isinstance(stamp, (int, float)):
        piece["time"] = int(stamp)
    return piece


def _public_message(piece: dict) -> dict:
    item = {"role": piece.get("role") or "assistant", "text": piece.get("text") or ""}
    if isinstance(piece.get("time"), int):
        item["time"] = piece["time"]
    return item


def parse_log(text: str, prompt: str = "") -> list[dict]:
    messages: list[dict] = []
    if prompt.strip():
        messages.append({"role": "user", "text": prompt.strip()})
    buf: dict | None = None

    def flush() -> None:
        nonlocal buf
        if buf and str(buf.get("text") or "").strip():
            messages.append(_public_message(buf))
        buf = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("$ "):
            flush()
            messages.append({"role": "system", "text": "启动 OpenCode"})
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            flush()
            messages.append({"role": "system", "text": line[:500]})
            continue
        piece = message_from_event(obj)
        if piece is None:
            continue
        if piece.get("partial"):
            same = buf and buf.get("id") == piece.get("id")
            if not same:
                flush()
                buf = {"role": piece.get("role") or "assistant", "text": piece["text"], "id": piece.get("id")}
            elif piece.get("replace"):
                buf["text"] = piece["text"]
                buf["role"] = piece.get("role") or buf.get("role")
            else:
                buf["text"] += piece["text"]
            if isinstance(piece.get("time"), int):
                buf["time"] = piece["time"]
            continue
        flush()
        messages.append(_public_message(piece))
    flush()
    if len(messages) > 400:
        return messages[-400:]
    return messages


def opencode_db_candidates(platform: str | None = None) -> list[Path]:
    """按 OpenCode 的数据目录列出 opencode.db。设了 XDG_DATA_HOME 时各系统都先用它。"""
    system = platform or sys.platform
    home = Path.home()
    found: list[Path] = []
    seen: set[str] = set()

    def add(path: Path) -> None:
        key = str(path)
        if key in seen:
            return
        seen.add(key)
        found.append(path)

    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    if xdg:
        add(Path(xdg) / "opencode" / "opencode.db")
    if system == "win32":
        local = os.environ.get("LOCALAPPDATA", "").strip()
        add(Path(local) / "opencode" / "opencode.db" if local else home / "AppData" / "Local" / "opencode" / "opencode.db")
    elif system == "darwin":
        add(home / "Library" / "Application Support" / "opencode" / "opencode.db")
        # npm 安装的 opencode 在 macOS 上仍写 XDG 默认目录，不写 Application Support。
        add(home / ".local" / "share" / "opencode" / "opencode.db")
    else:
        add(home / ".local" / "share" / "opencode" / "opencode.db")
    return found


def opencode_db_path() -> Path:
    override = os.environ.get("OPENCODE_DB", "").strip()
    if override:
        return Path(override)
    candidates = opencode_db_candidates()
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    if xdg:
        preferred = Path(xdg) / "opencode" / "opencode.db"
        if preferred.is_file():
            return preferred
    existing = [path for path in candidates if path.is_file()]
    if not existing:
        return candidates[0]
    return max(existing, key=lambda path: path.stat().st_mtime)


def _messages_from_parts(rows: list, parent_id: str = "", agent: str = "", labels: dict | None = None) -> list[dict]:
    """labels 是子会话 id → 按钮名。复用同一会话时，名字以最后一次派出为准，不看会话标题。"""
    labels = labels or {}
    messages: list[dict] = []
    for row in rows:
        role, raw, created = row[0], row[1], row[2]
        title = row[3] if len(row) > 3 else ""
        session_id = str(row[4] if len(row) > 4 else "")
        try:
            data = json.loads(raw) if isinstance(raw, str) else {}
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        kind = str(data.get("type") or "")
        item = None
        if kind == "reasoning":
            text = str(data.get("text") or "").strip()
            if text:
                item = {"role": "thinking", "text": text}
        elif kind == "text":
            text = str(data.get("text") or "").strip()
            if text:
                item = {"role": "user" if role == "user" else "assistant", "text": text}
        elif kind == "tool":
            item = {"role": "tool", "text": _tool_text(data)}
        if item is None:
            continue
        if isinstance(created, (int, float)):
            item["time"] = int(created)
        if session_id and session_id in labels:
            label = labels[session_id]
        elif parent_id and session_id and session_id != parent_id:
            label = _agent_name(title)
        else:
            label = ""
        if agent == "main":
            if label:
                continue
        elif agent and label != agent:
            continue
        if label:
            item["agent"] = label
        messages.append(item)
    if len(messages) > 400:
        return messages[-400:]
    return messages


def _db_schema(conn) -> str:
    names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if "session_v2" in names and "session_part" in names:
        return "v2"
    return "v1"


def _step_parents(conn, repo: str, title: str) -> list[str]:
    """同一步可能因继续而有多条主会话。新的在前。"""
    table = "session_v2" if _db_schema(conn) == "v2" else "session"
    rows = conn.execute(
        "SELECT id FROM %s WHERE directory = ? AND title = ? AND (parent_id IS NULL OR parent_id = '') ORDER BY time_updated DESC" % table,
        (repo, title),
    ).fetchall()
    return [str(row[0]) for row in rows if row and row[0]]


def _parent_session(conn, repo: str, title: str) -> str:
    found = _step_parents(conn, repo, title)
    return found[0] if found else ""


def _child_busy(conn, session_id: str):
    """2.x 的子 agent 工具回执会提前写成 completed。子会话还在忙才算进行中。"""
    if not session_id or _db_schema(conn) != "v2":
        return None
    try:
        row = conn.execute(
            "SELECT time_busy, time_idle, time_updated FROM session_v2 WHERE id = ?",
            (session_id,),
        ).fetchone()
    except sqlite3.Error:
        return None
    if not row or not row[0]:
        return None
    busy, idle, updated = row
    if isinstance(updated, (int, float)) and updated > 0:
        age_ms = datetime.now().timestamp() * 1000 - updated
        if age_ms > 120_000:
            return False
    return idle is None or idle < busy


def live_session_messages(repo: str, title: str, agent: str = "") -> list[dict] | None:
    """从本机 OpenCode 会话读出思考、回复和工具。日志文件还没刷出来时用这个。"""
    path = opencode_db_path()
    if not repo or not title or not path.is_file():
        return None
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=1)
    except sqlite3.Error:
        return None
    try:
        parents = _step_parents(conn, repo, title)
        if not parents:
            return None
        session_id = parents[0]
        if agent == "main":
            where, args = "p.session_id = ?", (session_id,)
        elif agent:
            marks = ",".join("?" * len(parents))
            where, args = "s.parent_id IN (%s)" % marks, tuple(parents)
        else:
            where, args = "p.session_id = ? OR s.parent_id = ?", (session_id, session_id)
        if _db_schema(conn) == "v2":
            sql = """
            SELECT m.type, p.data, p.time_created, s.title, s.id
            FROM session_part p
            JOIN session_message m ON m.id = p.message_id
            JOIN session_v2 s ON s.id = p.session_id
            WHERE %s
            ORDER BY p.time_created
            """
        else:
            sql = """
            SELECT json_extract(m.data, '$.role'), p.data, p.time_created, s.title, s.id
            FROM part p
            JOIN message m ON m.id = p.message_id
            JOIN session s ON s.id = p.session_id
            WHERE %s
            ORDER BY p.time_created
            """
        rows = conn.execute(sql % where, args).fetchall()
        labels = _child_labels(conn, parents)
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    return _messages_from_parts(rows, session_id, agent, labels)


def _open_db():
    path = opencode_db_path()
    if not path.is_file():
        return None
    try:
        return sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=1)
    except sqlite3.Error:
        return None


def _latest_action(conn, session_id: str) -> str:
    table = "session_part" if _db_schema(conn) == "v2" else "part"
    rows = conn.execute(
        "SELECT data FROM %s WHERE session_id = ? ORDER BY time_created DESC LIMIT 12" % table,
        (session_id,),
    ).fetchall()
    for (raw,) in rows:
        try:
            data = json.loads(raw) if isinstance(raw, str) else {}
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        kind = str(data.get("type") or "")
        tool = str(data.get("tool") or data.get("name") or "")
        if kind == "tool" and tool not in ("task", "subagent"):
            return _tool_text(data)
        text = str(data.get("text") or "").strip()
        if kind in ("reasoning", "text") and text:
            return _brief(text, 80)
    return ""


def _dispatch_name(data: dict, session_titles: dict) -> tuple[str, str]:
    """子 agent 按钮名。工具上的 title / description 优先于会话标题。"""
    state = data.get("state") if isinstance(data.get("state"), dict) else {}
    meta = state.get("metadata") if isinstance(state.get("metadata"), dict) else {}
    child = str(meta.get("sessionId") or meta.get("sessionID") or "")
    raw_input = state.get("input") if isinstance(state.get("input"), dict) else {}
    name = _agent_name(str(state.get("title") or raw_input.get("description") or session_titles.get(child) or "子 agent"))
    return child, name


def _child_labels(conn, parents: list[str]) -> dict[str, str]:
    """子会话 id → 当前按钮名。同一会话被再次派出时，用最后一次的名字。"""
    if not parents:
        return {}
    session_table = "session_v2" if _db_schema(conn) == "v2" else "session"
    part_table = "session_part" if session_table == "session_v2" else "part"
    marks = ",".join("?" * len(parents))
    titles = {}
    for row in conn.execute(
        "SELECT id, title FROM %s WHERE parent_id IN (%s)" % (session_table, marks),
        tuple(parents),
    ):
        titles[str(row[0])] = _agent_name(str(row[1] or ""))
    labels: dict[str, str] = {}
    for (raw,) in conn.execute(
        """
        SELECT data
        FROM %s
        WHERE session_id IN (%s) AND (
            instr(data, '"tool":"task"') > 0 OR instr(data, '"tool": "task"') > 0
            OR instr(data, '"name":"subagent"') > 0 OR instr(data, '"name": "subagent"') > 0
        )
        ORDER BY time_created
        """ % (part_table, marks),
        tuple(parents),
    ):
        try:
            data = json.loads(raw) if isinstance(raw, str) else {}
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        tool = str(data.get("tool") or data.get("name") or "")
        if tool not in ("task", "subagent"):
            continue
        child, name = _dispatch_name(data, titles)
        if child:
            labels[child] = name
    return labels


def live_agents(repo: str, title: str) -> list[dict]:
    """这一步派出的子 agent。同时处于 running 的就是当前并行的几路。"""
    if not repo or not title:
        return []
    conn = _open_db()
    if conn is None:
        return []
    try:
        parents = _step_parents(conn, repo, title)
        if not parents:
            return []
        session_table = "session_v2" if _db_schema(conn) == "v2" else "session"
        part_table = "session_part" if session_table == "session_v2" else "part"
        names = {}
        rows = []
        marks = ",".join("?" * len(parents))
        for row in conn.execute(
            "SELECT id, title FROM %s WHERE parent_id IN (%s)" % (session_table, marks),
            tuple(parents),
        ):
            names[str(row[0])] = _agent_name(str(row[1] or ""))
        rows = conn.execute(
            """
            SELECT data, time_created, time_updated
            FROM %s
            WHERE session_id IN (%s) AND (
                instr(data, '"tool":"task"') > 0 OR instr(data, '"tool": "task"') > 0
                OR instr(data, '"name":"subagent"') > 0 OR instr(data, '"name": "subagent"') > 0
            )
            ORDER BY time_created
            """ % (part_table, marks),
            tuple(parents),
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()
    agents = []
    for raw, created, updated in rows:
        try:
            data = json.loads(raw) if isinstance(raw, str) else {}
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        tool = str(data.get("tool") or data.get("name") or "")
        if tool not in ("task", "subagent"):
            continue
        state = data.get("state") if isinstance(data.get("state"), dict) else {}
        child, name = _dispatch_name(data, names)
        status = str(state.get("status") or "")
        if status == "streaming":
            status = "running"
        started = int(created) if isinstance(created, (int, float)) else 0
        ended = int(updated) if isinstance(updated, (int, float)) and status != "running" else 0
        agents.append({"name": name, "status": status, "started": started, "ended": ended, "session": child, "action": ""})
    if not agents:
        return []
    conn = _open_db()
    if conn is not None:
        try:
            for agent in agents:
                if not agent["session"]:
                    continue
                agent["action"] = _latest_action(conn, agent["session"])
                busy = _child_busy(conn, agent["session"])
                if busy is True:
                    agent["status"] = "running"
                    agent["ended"] = 0
                elif busy is False and agent["status"] == "running":
                    agent["status"] = "completed"
        except sqlite3.Error:
            pass
        finally:
            conn.close()
    latest = {}
    for agent in agents:
        key = agent.get("session") or "%s-%s" % (agent.get("name"), agent.get("started"))
        latest[key] = agent
    agents = list(latest.values())
    for agent in agents:
        agent.pop("session", None)
    agents.sort(key=lambda item: item.get("started") or 0, reverse=True)
    running = [item for item in agents if item.get("status") == "running"]
    finished = [item for item in agents if item.get("status") != "running"]
    return (running + finished)[:40]


def pid_alive(pid) -> bool:
    if isinstance(pid, str) and pid.isdigit():
        pid = int(pid)
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _mentions_repo(text: str, repo: str) -> bool:
    if not text or not repo:
        return False
    start = 0
    while True:
        index = text.find(repo, start)
        if index < 0:
            return False
        after = index + len(repo)
        if after >= len(text) or text[after] not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-":
            return True
        start = after


def _session_ids_for_repo(repo: str) -> set[str]:
    """这个工作目录里的 OpenCode 会话，含它派出去的子会话。"""
    if not repo:
        return set()
    path = opencode_db_path()
    if not path.is_file():
        return set()
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % path.as_posix(), uri=True)
    except sqlite3.Error:
        return set()
    found: set[str] = set()
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for table in ("session_v2", "session"):
            if table not in tables:
                continue
            columns = {row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)}
            if "id" not in columns or "directory" not in columns:
                continue
            roots = [row[0] for row in conn.execute("SELECT id FROM %s WHERE directory = ?" % table, (repo,)) if row[0]]
            found.update(str(item) for item in roots)
            if "parent_id" not in columns:
                continue
            pending = list(roots)
            seen = set(roots)
            while pending:
                batch = pending[:100]
                pending = pending[100:]
                marks = ",".join("?" for _ in batch)
                children = conn.execute(
                    "SELECT id FROM %s WHERE parent_id IN (%s)" % (table, marks),
                    batch,
                ).fetchall()
                for (child,) in children:
                    if child and child not in seen:
                        seen.add(child)
                        found.add(str(child))
                        pending.append(child)
    except sqlite3.Error:
        return found
    finally:
        conn.close()
    return found


def _list_processes(fresh: bool = False) -> list[dict]:
    now = time.monotonic()
    cached = getattr(_list_processes, "cache", None)
    if not fresh and cached and now - cached[0] < 1:
        return cached[1]
    rows: list[dict] = []
    proc = Path("/proc")
    if proc.is_dir():
        for name in proc.iterdir():
            if not name.name.isdigit():
                continue
            pid = int(name.name)
            try:
                stat = (name / "stat").read_text(encoding="utf-8", errors="replace")
                cmd = (name / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace").strip()
            except OSError:
                continue
            end = stat.rfind(")")
            fields = stat[end + 2 :].split()
            if fields and fields[0] == "Z":
                continue
            ppid = int(fields[1]) if len(fields) > 1 and fields[1].isdigit() else 0
            sid = int(fields[3]) if len(fields) > 3 and fields[3].isdigit() else 0
            try:
                cwd = os.readlink(name / "cwd")
            except OSError:
                cwd = ""
            session_id = ""
            try:
                for item in (name / "environ").read_bytes().split(b"\0"):
                    if item.startswith(b"OPENCODE_SESSION_ID="):
                        session_id = item.split(b"=", 1)[1].decode("utf-8", "replace")
                        break
            except OSError:
                pass
            rows.append({"pid": pid, "ppid": ppid, "sid": sid, "cwd": cwd, "cmd": cmd, "session_id": session_id})
    _list_processes.cache = (now, rows)
    return rows


def pids_to_stop(processes: list[dict], repo: str, session_ids: set[str], root_pid: int, protected: set[int]) -> set[int]:
    """终止时要带走的进程。OpenCode 2 的 serve 会脱离原来的进程组，只杀记录下来的 pid 停不干净。"""
    repo = str(repo or "").rstrip("/")
    blocked = {1}
    for pid in protected or set():
        if isinstance(pid, int) and pid > 0:
            blocked.add(pid)
        elif str(pid).isdigit():
            blocked.add(int(pid))
    by_pid = {}
    for item in processes:
        try:
            pid = int(item.get("pid") or 0)
        except (TypeError, ValueError):
            continue
        if pid > 0:
            by_pid[pid] = item
    known = {str(item) for item in session_ids or set() if item}

    def shielded(item) -> bool:
        return "serve_flow.py" in str(item.get("cmd") or "")

    def direct(pid: int, item: dict) -> bool:
        if pid in blocked or shielded(item):
            return False
        if root_pid and (pid == int(root_pid) or int(item.get("sid") or 0) == int(root_pid)):
            return True
        cwd = str(item.get("cwd") or "")
        if repo and (cwd == repo or cwd.startswith(repo + "/")):
            return True
        if _mentions_repo(str(item.get("cmd") or ""), repo):
            return True
        session_id = str(item.get("session_id") or "")
        return bool(session_id and session_id in known)

    chosen = {pid for pid, item in by_pid.items() if direct(pid, item)}

    def toolish(cmd) -> bool:
        text = str(cmd or "").lower()
        if "serve_flow.py" in text:
            return False
        if "opencode" in text or "node" in text or "npm" in text:
            return True
        base = text.split()[0] if text.split() else ""
        return base in ("sh", "bash") or base.endswith("/sh") or base.endswith("/bash")

    extra = set()
    for pid in chosen:
        current = int(by_pid.get(pid, {}).get("ppid") or 0)
        seen = set()
        while current and current not in seen:
            seen.add(current)
            if current in blocked:
                break
            item = by_pid.get(current)
            if not item:
                break
            if toolish(item.get("cmd")):
                extra.add(current)
            current = int(item.get("ppid") or 0)
    chosen |= extra
    changed = True
    while changed:
        changed = False
        for pid, item in by_pid.items():
            if pid in chosen or pid in blocked or shielded(item):
                continue
            if int(item.get("ppid") or 0) in chosen:
                chosen.add(pid)
                changed = True
    return chosen


def _signal_pids(pids: set[int], root: int, sig: int) -> None:
    if os.name == "nt":
        if root and pid_alive(root):
            try:
                os.kill(int(root), sig)
            except OSError:
                pass
        return
    if root and root > 1 and pid_alive(root):
        try:
            os.killpg(int(root), sig)
        except OSError:
            try:
                os.kill(int(root), sig)
            except OSError:
                pass
    for pid in pids:
        if pid <= 1 or pid == root:
            continue
        try:
            os.kill(int(pid), sig)
        except OSError:
            pass


def _step_times(history: list, key: str) -> tuple[str, str]:
    started = ""
    ended = ""
    for item in history:
        if not isinstance(item, dict) or str(item.get("step") or "") != key:
            continue
        at = str(item.get("at") or "").strip()
        action = str(item.get("action") or "")
        if action == "run" and at and not started:
            started = at
        if action in ("pass", "park", "fail") and at:
            ended = at
    return started, ended


def build_progress(plan: list[dict], state: dict, receipts: dict, alive: bool) -> list[dict]:
    history = state.get("history") if isinstance(state.get("history"), list) else []
    last_by_step: dict[str, dict] = {}
    for item in history:
        if isinstance(item, dict) and item.get("step"):
            last_by_step[str(item["step"])] = item
    parked = state.get("parked") if isinstance(state.get("parked"), dict) else {}
    parked_step = str(parked.get("step") or "")
    status = str(state.get("status") or "")
    rows = []
    for step in plan:
        key = step["key"]
        receipt = receipts.get(key) if isinstance(receipts.get(key), dict) else None
        last = last_by_step.get(key) or {}
        action = str(last.get("action") or "")
        if receipt and receipt.get("status") == "pass":
            step_status = "pass"
        elif parked_step == key and status == "parked":
            step_status = "parked"
        elif action == "fail" or status == "failed" and action and action not in ("advance", "pass"):
            step_status = "failed"
        elif receipt and receipt.get("status") == "stop":
            step_status = "stop"
        elif action == "rewind" and not receipt:
            step_status = "rewind"
        elif action in RUN_ACTIONS and not (receipt and receipt.get("status") == "pass"):
            step_status = "running" if alive else "stale"
        else:
            step_status = "pending"
        reason = ""
        if receipt and receipt.get("reason"):
            reason = str(receipt.get("reason") or "")
        elif last.get("reason"):
            reason = str(last.get("reason") or "")
        started, ended = _step_times(history, key)
        if step_status == "running":
            ended = ""
        rows.append(
            {
                "number": step["number"],
                "key": key,
                "stage": step["stage"],
                "lane": step["lane"],
                "skill": step["skill"],
                "mark": step.get("mark") or "",
                "status": step_status,
                "reason": reason,
                "started": started,
                "ended": ended,
                "log": "%s-%s-%s.log" % (step["stage"], step["lane"], step["skill"]),
            }
        )
    return rows


class Console:
    def __init__(self, repo: Path, jobs_dir: Path, driver_dir: Path, runs_dir: Path | None = None, opencode_bin: str = "", role: str = ""):
        self.repo = Path(repo)
        self.jobs = Path(jobs_dir)
        self.driver_dir = Path(driver_dir)
        self.opencode_bin = str(opencode_bin or "")
        self.runs = Path(runs_dir) if runs_dir else self.repo.parent / "xc-flow-runs"
        self.role = str(role or os.environ.get("XC_FLOW_ROLE", "")).strip() or "local"
        self.lock = threading.RLock()
        self._reserved: dict[str, str] = {}

    def identity(self) -> dict:
        path = self.repo / workspace_root() / "doc" / "xc_spce_info.json"
        if not path.is_file():
            raise ConsoleError("缺少身份文件：%s" % path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConsoleError("身份文件无法解析") from exc
        game_id = str(data.get("game_id") or "").strip()
        profile = str(data.get("project_profile") or "").strip()
        if not game_id:
            raise ConsoleError("xc_spce_info.json 缺少 game_id")
        return {"module": game_id, "profile": profile, "repo": str(self.repo)}

    def meta(self) -> dict:
        info = self.identity()
        driver = self.driver_dir / "driver.py"
        info.update(
            {
                "from": 0,
                "to": 6,
                "model": "",
                "driver": driver.is_file(),
                "role": self.role,
            }
        )
        return info

    def _driver(self) -> Path:
        path = self.driver_dir / "driver.py"
        if not path.is_file():
            raise ConsoleError("找不到 driver：%s" % path)
        return path

    def _run_checked(self, args: list[str]) -> str:
        try:
            completed = subprocess.run(
                [sys.executable, str(self._driver()), *args],
                cwd=str(self.driver_dir),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=60,
            )
        except subprocess.TimeoutExpired as exc:
            raise ConsoleError("调度器 60 秒内没有返回") from exc
        except OSError as exc:
            raise ConsoleError("无法启动调度器：%s" % exc) from exc
        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout or "").strip()
            raise ConsoleError(detail or "driver 退出码 %s" % completed.returncode)
        return completed.stdout

    def _read_console(self, job_dir: Path) -> dict:
        path = job_dir / "console.json"
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write_console(self, job_dir: Path, updates: dict) -> None:
        path = job_dir / "console.json"
        with self.lock:
            data = self._read_console(job_dir)
            data.update(updates)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _runner_pid(self, job_dir: Path) -> int:
        raw = self._read_console(job_dir).get("pid")
        return int(raw) if str(raw).isdigit() else 0

    def _runner_alive(self, job_dir: Path) -> bool:
        meta = self._read_console(job_dir)
        if meta.get("exit_code") is not None:
            return False
        return pid_alive(meta.get("pid"))

    def _related_pids(self, job_dir: Path, fresh: bool = False) -> set[int]:
        meta = self._read_console(job_dir)
        repo = str(meta.get("repo") or "")
        root = self._runner_pid(job_dir) if self._runner_alive(job_dir) else 0
        return pids_to_stop(
            _list_processes(fresh),
            repo,
            _session_ids_for_repo(repo),
            root,
            {os.getpid()},
        )

    def _alive(self, job_dir: Path) -> bool:
        if self.role == "web":
            return self._reported_alive(job_dir)
        if self._runner_alive(job_dir):
            return True
        return bool(self._related_pids(job_dir))

    def _reported_alive(self, job_dir: Path) -> bool:
        """容器里看不到本机进程。靠心跳、认领文件和尚未被本机取走的启动请求判断。"""
        meta = self._read_console(job_dir)
        if meta.get("exit_code") is not None:
            return False
        if self._heartbeat_fresh(job_dir):
            return True
        if (job_dir / "control.claim").is_file():
            return True
        state = _read_json(job_dir / "state.json")
        control = _read_json(job_dir / "control.json")
        if str(state.get("status") or "") == "queued" and str(control.get("action") or "") in ("start", "resume"):
            return True
        return False

    def _job_module(self, job_dir: Path) -> str:
        meta = self._read_console(job_dir)
        module = str(meta.get("module") or "").strip()
        if module:
            return module
        path = job_dir / "job.yaml"
        if not path.is_file():
            return ""
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("module:"):
                return line.split(":", 1)[1].strip().strip('"').strip("'")
        return ""

    def _job_roots(self) -> list[Path]:
        roots = []
        seen = set()
        for path in (self.jobs, self.driver_dir / "jobs"):
            try:
                key = str(path.resolve())
            except OSError:
                key = str(path)
            if key in seen:
                continue
            seen.add(key)
            roots.append(path)
        return roots

    def _iter_job_dirs(self):
        found = []
        seen = set()
        for root in self._job_roots():
            if not root.is_dir():
                continue
            for path in root.iterdir():
                if not path.is_dir() or not (path / "job.yaml").is_file() or path.name in seen:
                    continue
                seen.add(path.name)
                found.append(path)
        return found

    def module_busy(self, module: str, ignore: str = "") -> str | None:
        if module in self._reserved and self._reserved[module] != ignore:
            return self._reserved[module]
        for path in self._iter_job_dirs():
            if path.name == ignore:
                continue
            if self._job_module(path) == module and self._alive(path):
                return path.name
        return None

    def active_job(self) -> str | None:
        alive = [path for path in self._iter_job_dirs() if self._alive(path)]
        if not alive:
            return None
        alive.sort(key=lambda item: item.stat().st_mtime, reverse=True)
        return alive[0].name

    def _spawn(self, job_dir: Path, args: list[str], direct: bool = False) -> None:
        log_path = job_dir / "driver.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        handle = log_path.open("a", encoding="utf-8")
        kwargs = {
            "cwd": str(self.repo),
            "stdin": subprocess.DEVNULL,
            "stdout": handle,
            "stderr": subprocess.STDOUT,
        }
        if os.name != "nt":
            kwargs["start_new_session"] = True
        command = [sys.executable, *args] if direct else [sys.executable, str(self._driver()), *args]
        proc = subprocess.Popen(command, **kwargs)
        self._write_console(
            job_dir,
            {"pid": proc.pid, "exit_code": None, "cmd": args[0], "started": _now()},
        )

        def watch() -> None:
            code = proc.wait()
            handle.close()
            self._write_console(job_dir, {"exit_code": code})

        threading.Thread(target=watch, daemon=True).start()

    def _spawn_commands(self, job_dir: Path) -> None:
        script = Path(__file__).with_name("run_commands.py")
        self._spawn(job_dir, [str(script), str(job_dir)], direct=True)

    def _heartbeat_fresh(self, job_dir: Path) -> bool:
        beat = job_dir / "heartbeat"
        try:
            return beat.is_file() and time.time() - beat.stat().st_mtime < 5
        except OSError:
            return False

    def _touch_heartbeat(self, job_dir: Path) -> None:
        path = job_dir / "heartbeat"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_now() + "\n", encoding="utf-8")

    def _clear_heartbeat(self, job_dir: Path) -> None:
        path = job_dir / "heartbeat"
        if path.is_file():
            path.unlink()

    def _write_control(self, job_dir: Path, action: str) -> None:
        payload = {
            "action": action,
            "token": int(time.time() * 1000),
            "status": "pending",
            "at": _now(),
        }
        tmp = job_dir / "control.json.tmp"
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(job_dir / "control.json")

    def _stop_requested(self, job_dir: Path) -> bool:
        return str(_read_json(job_dir / "control.json").get("action") or "") == "stop"

    def _materialize(self, job_dir: Path, binary: str) -> list:
        """在本机建 worktree 并写回运行目录。容器里的网页不调用这里。"""
        meta = self._read_console(job_dir)
        module = str(meta.get("module") or self._job_module(job_dir))
        job_id = job_dir.name
        work = self.runs / job_id
        if meta.get("workspace") and work.is_dir():
            if not meta.get("opencode_bin"):
                self._write_console(job_dir, {"opencode_bin": binary})
            return []
        with self.lock:
            used = []
            for path in self._iter_job_dirs():
                base = self._read_console(path).get("mock_base")
                if base:
                    used.append(base)
            mock_base, logic_base = allocate_ports(used)
        if work.exists():
            self._write_console(
                job_dir,
                {
                    "repo": str(work),
                    "opencode_bin": binary,
                    "mock_base": meta.get("mock_base") or mock_base,
                    "logic_base": meta.get("logic_base") or logic_base,
                    "workspace": True,
                },
            )
            return []
        created, linked = create_run_workspace(self.repo, work, "run/%s" % job_id)
        try:
            pin_identity(self.repo, work, module)
            isolate_local_dev(work, job_id, mock_base, logic_base)
        except Exception:
            remove_run_workspace(created)
            raise
        self._write_console(
            job_dir,
            {
                "module": module,
                "repo": str(work),
                "lane": str(meta.get("lane") or ""),
                "model": str(meta.get("model") or ""),
                "opencode_bin": binary,
                "mock_base": mock_base,
                "logic_base": logic_base,
                "nested": linked,
                "workspace": True,
            },
        )
        return created

    def _launch_job(self, job_dir: Path) -> None:
        binary = self.opencode_bin or shutil.which("opencode") or ""
        if not binary:
            self._mark_job_failed(job_dir, "找不到 OpenCode")
            return
        created: list = []
        try:
            if self._stop_requested(job_dir):
                self._cancel(job_dir)
                return
            created = self._materialize(job_dir, binary)
            if self._stop_requested(job_dir):
                remove_run_workspace(created)
                self._mark_job_failed(job_dir, "已取消")
                return
            self._spawn_commands(job_dir)
            self._touch_heartbeat(job_dir)
        except WorkspaceError as exc:
            remove_run_workspace(created)
            self._mark_job_failed(job_dir, str(exc))
        except Exception as exc:
            remove_run_workspace(created)
            self._mark_job_failed(job_dir, str(exc) or "准备运行目录失败")

    def _cancel(self, job_dir: Path) -> None:
        try:
            self._kill_job(job_dir)
        except ConsoleError as exc:
            if "没有在跑" not in str(exc):
                self._write_control(job_dir, "stop")
                raise
            state = _read_json(job_dir / "state.json")
            if str(state.get("status") or "") in ("queued", "running", ""):
                self._mark_job_failed(job_dir, "已取消")
        self._clear_heartbeat(job_dir)

    def drain(self) -> None:
        """本机执行器取走网页写下的启动、继续和终止。"""
        for path in self._iter_job_dirs():
            try:
                self._drain_one(path)
            except Exception as exc:
                print("[host] %s %s" % (path.name, exc), flush=True)

    def _drain_one(self, job_dir: Path) -> None:
        claim = job_dir / "control.claim"
        if claim.is_file():
            if self._runner_alive(job_dir):
                claim.unlink()
            else:
                meta = self._read_console(job_dir)
                state = _read_json(job_dir / "state.json")
                if meta.get("exit_code") is None and str(state.get("status") or "") == "queued":
                    data = _read_json(claim)
                    data["status"] = "pending"
                    (job_dir / "control.json").write_text(
                        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                    )
                claim.unlink()
        if self._runner_alive(job_dir):
            self._touch_heartbeat(job_dir)
        control_path = job_dir / "control.json"
        if not control_path.is_file():
            return
        try:
            control_path.replace(claim)
        except OSError:
            return
        action = str(_read_json(claim).get("action") or "")
        try:
            if action == "stop":
                self._cancel(job_dir)
            elif action in ("start", "resume"):
                if self._stop_requested(job_dir):
                    self._cancel(job_dir)
                elif not self._runner_alive(job_dir):
                    self._launch_job(job_dir)
                    if self._stop_requested(job_dir):
                        self._cancel(job_dir)
                else:
                    self._touch_heartbeat(job_dir)
        finally:
            if claim.is_file():
                claim.unlink()

    def start(self, stage_from: int, stage_to: int, lane: str, model: str, module: str = "") -> str:
        stage_from = int(stage_from)
        stage_to = int(stage_to)
        if stage_from not in range(0, 7) or stage_to not in range(0, 7) or stage_from > stage_to:
            raise ConsoleError("命令只接受 0 到 6，且起点不能晚于终点")
        if not _console_lane_ok(lane):
            raise ConsoleError("lane 只接受 server、client、both、three，或 server,test 这类组合")
        model = str(model or "").strip()
        if len(model) > 200 or any(ch in model for ch in "\n\r"):
            raise ConsoleError("模型名不合法")
        module = str(module or "").strip() or self.identity()["module"]
        if not module or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-" for ch in module):
            raise ConsoleError("模块号不合法")
        with self.lock:
            busy = self.module_busy(module)
            if busy:
                raise ConsoleError("模块 %s 已有一轮在跑：%s" % (module, busy))
            job_id = "%s-%s" % (module, datetime.now(tz=_BJT).strftime("%Y%m%d-%H%M%S"))
            self._reserved[module] = job_id
        job_dir = self.jobs / job_id
        created: list = []
        web = self.role == "web"
        try:
            plan = command_plan(stage_from, stage_to, lane)
            if not plan:
                raise ConsoleError("计划为空")
            binary = "" if web else (self.opencode_bin or shutil.which("opencode") or "")
            if not web and not binary:
                raise ConsoleError("找不到 OpenCode")
            job_dir.mkdir(parents=True, exist_ok=True)
            (job_dir / "job.yaml").write_text('module: "%s"\n' % module, encoding="utf-8")
            (job_dir / "inbox.md").write_text("# 收件箱\n\n", encoding="utf-8")
            (job_dir / "plan.json").write_text(
                json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            (job_dir / "state.json").write_text(
                json.dumps(
                    {
                        "version": 1,
                        "status": "queued" if web else "running",
                        "history": [
                            {
                                "at": _now(),
                                "step": plan[0]["key"],
                                "action": "run",
                                "reason": "等待本机执行器" if web else "正在准备运行目录",
                            }
                        ],
                        "parked": None,
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            self._write_console(
                job_dir,
                {
                    "pid": None if web else os.getpid(),
                    "exit_code": None,
                    "module": module,
                    "repo": "" if web else str(self.repo),
                    "lane": lane,
                    "model": model,
                    "opencode_bin": binary,
                },
            )
            if web:
                self._write_control(job_dir, "start")
                return job_id
            created = self._materialize(job_dir, binary)
            self._spawn_commands(job_dir)
            created = []
            return job_id
        except WorkspaceError as exc:
            remove_run_workspace(created)
            self._mark_job_failed(job_dir, str(exc))
            raise ConsoleError(str(exc)) from exc
        except Exception as exc:
            remove_run_workspace(created)
            self._mark_job_failed(job_dir, str(exc) or "准备运行目录失败")
            raise
        finally:
            with self.lock:
                if self._reserved.get(module) == job_id:
                    self._reserved.pop(module, None)

    def resume(self, job_id: str) -> None:
        job_dir = self._job_dir(job_id)
        module = self._job_module(job_dir)
        with self.lock:
            if not (job_dir / "job.yaml").is_file():
                raise ConsoleError("找不到任务单")
            if self._alive(job_dir):
                raise ConsoleError("这一轮已在跑")
            busy = self.module_busy(module, ignore=job_id) if module else None
            if busy:
                raise ConsoleError("模块 %s 已有一轮在跑：%s" % (module, busy))
            if self.role == "web":
                state = _read_json(job_dir / "state.json")
                if not isinstance(state, dict):
                    state = {}
                state["status"] = "queued"
                state["parked"] = None
                (job_dir / "state.json").write_text(
                    json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
                self._write_console(job_dir, {"exit_code": None})
                self._write_control(job_dir, "resume")
                return
            self._spawn_commands(job_dir)

    def stop(self, job_id: str) -> None:
        job_dir = self._job_dir(job_id)
        if self.role == "web":
            if not self._alive(job_dir):
                raise ConsoleError("没有在跑的进程")
            self._write_control(job_dir, "stop")
            if not self._heartbeat_fresh(job_dir) and not (job_dir / "control.claim").is_file():
                self._mark_job_failed(job_dir, "已取消")
                return
            deadline = time.time() + 8
            while time.time() < deadline:
                if not self._alive(job_dir):
                    return
                time.sleep(0.2)
            raise ConsoleError("还有进程没停掉")
        self._kill_job(job_dir)

    def _kill_job(self, job_dir: Path) -> None:
        if not self._alive(job_dir):
            raise ConsoleError("没有在跑的进程")
        root = self._runner_pid(job_dir) if self._runner_alive(job_dir) else 0
        targets = self._related_pids(job_dir, fresh=True)
        _signal_pids(targets, root, signal.SIGTERM)
        time.sleep(0.4)
        root = self._runner_pid(job_dir) if self._runner_alive(job_dir) else 0
        targets |= self._related_pids(job_dir, fresh=True)
        _signal_pids(targets, root, signal.SIGKILL)
        time.sleep(0.2)
        if self._runner_alive(job_dir) or self._related_pids(job_dir, fresh=True):
            raise ConsoleError("还有进程没停掉")

    def _mark_job_failed(self, job_dir: Path, reason: str) -> None:
        state = _read_json(job_dir / "state.json")
        if not isinstance(state, dict):
            state = {}
        state["status"] = "failed"
        state["parked"] = {"step": "", "reason": reason}
        job_dir.mkdir(parents=True, exist_ok=True)
        (job_dir / "state.json").write_text(
            json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        self._write_console(job_dir, {"exit_code": 1})

    def list_jobs(self) -> list[dict]:
        rows = []
        for path in self._iter_job_dirs():
            state = _read_json(path / "state.json")
            rows.append(
                {
                    "id": path.name,
                    "module": self._job_module(path),
                    "status": str(state.get("status") or ""),
                    "alive": self._alive(path),
                    "mtime": int(path.stat().st_mtime),
                }
            )
        rows.sort(key=lambda item: item["mtime"], reverse=True)
        return rows

    def status(self, job_id: str) -> dict:
        job_dir = self._job_dir(job_id)
        state = _read_json(job_dir / "state.json")
        plan = _read_json(job_dir / "plan.json")
        if not isinstance(plan, list):
            plan = []
        receipts = _load_receipts(job_dir)
        alive = self._alive(job_dir)
        inbox = ""
        inbox_path = job_dir / "inbox.md"
        if inbox_path.is_file():
            inbox = inbox_path.read_text(encoding="utf-8", errors="replace")
        return {
            "id": job_id,
            "module": self._job_module(job_dir),
            "lane": str(self._read_console(job_dir).get("lane") or ""),
            "model": str(self._read_console(job_dir).get("model") or ""),
            "alive": alive,
            "status": str(state.get("status") or ""),
            "parked": state.get("parked"),
            "steps": build_progress(plan, state, receipts, alive),
            "inbox": inbox,
            "driver_log": _tail(job_dir / "driver.log", 4000),
            "exit_code": self._read_console(job_dir).get("exit_code"),
            "activity": _activity_text(job_dir),
        }

    def conversation(self, job_id: str, file_name: str = "", agent: str = "") -> dict:
        job_dir = self._job_dir(job_id)
        logs_dir = job_dir / "logs"
        files = []
        if logs_dir.is_dir():
            for path in logs_dir.glob("*.log"):
                info = split_log_name(path.name) or {}
                files.append(
                    {
                        "name": path.name,
                        "key": info.get("key") or "",
                        "size": path.stat().st_size,
                        "mtime": int(path.stat().st_mtime),
                    }
                )
        files.sort(key=lambda item: item["mtime"], reverse=True)
        chosen = ""
        if file_name:
            if "/" in file_name or "\\" in file_name or file_name.startswith("."):
                raise ConsoleError("日志名不合法")
            chosen = file_name
        elif files:
            chosen = files[0]["name"]
        prompt = ""
        text = ""
        truncated = False
        if chosen:
            log_path = logs_dir / chosen
            prompt_path = logs_dir / (Path(chosen).stem + ".prompt.md")
            if prompt_path.is_file():
                prompt = prompt_path.read_text(encoding="utf-8", errors="replace")[:4000]
            if log_path.is_file():
                text, truncated = _read_log_tail(log_path)
        info = split_log_name(chosen) if chosen else None
        repo = str(self._read_console(job_dir).get("repo") or "")
        title = str((info or {}).get("key") or "") or _plan_title(job_dir, chosen)
        agent = str(agent or "").strip()
        if len(agent) > 200 or any(ch in agent for ch in "\n\r"):
            raise ConsoleError("子 agent 名称不合法")
        scope = agent or "main"
        live = live_session_messages(repo, title, scope) if repo and title else None
        if live is not None:
            messages = live
            truncated = False
        else:
            messages = parse_log(text, prompt)
            if scope != "main":
                messages = [item for item in messages if item.get("agent") == scope]
        return {
            "file": chosen,
            "files": files,
            "messages": messages,
            "agents": live_agents(repo, title) if repo and title else [],
            "truncated": truncated,
        }

    def _job_dir(self, job_id: str) -> Path:
        if not job_id or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-" for ch in job_id):
            raise ConsoleError("任务编号不合法")
        for root in self._job_roots():
            path = root / job_id
            if path.is_dir() and (path / "job.yaml").is_file():
                return path
        raise ConsoleError("找不到任务")


def _now() -> str:
    return datetime.now(tz=_BJT).isoformat(timespec="seconds")


def _plan_title(job_dir: Path, filename: str) -> str:
    plan = _read_json(job_dir / "plan.json")
    if not isinstance(plan, list) or not filename:
        return ""
    for step in plan:
        if not isinstance(step, dict):
            continue
        log_name = "%s-%s-%s.log" % (step.get("stage"), step.get("lane"), step.get("skill"))
        if log_name == filename:
            return str(step.get("key") or "")
    return ""


def _read_json(path: Path):
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _load_receipts(job_dir: Path) -> dict:
    root = job_dir / "receipts"
    found = {}
    if not root.is_dir():
        return found
    for path in root.rglob("*.json"):
        try:
            rel = path.relative_to(root)
        except ValueError:
            continue
        if len(rel.parts) != 3:
            continue
        stage, lane, filename = rel.parts
        skill = filename[:-5] if filename.endswith(".json") else filename
        data = _read_json(path)
        if isinstance(data, dict):
            found["%s/%s/%s" % (stage, lane, skill)] = data
    return found


def _activity_text(job_dir: Path) -> str:
    logs = job_dir / "logs"
    latest = 0
    if logs.is_dir():
        for path in logs.glob("*.log"):
            try:
                latest = max(latest, int(path.stat().st_mtime))
            except OSError:
                continue
    if not latest:
        return ""
    return datetime.fromtimestamp(latest, tz=_BJT).strftime("%H:%M:%S")


def _tail(path: Path, limit: int) -> str:
    if not path.is_file():
        return ""
    data = path.read_text(encoding="utf-8", errors="replace")
    if len(data) <= limit:
        return data
    return data[-limit:]


def _read_log_tail(path: Path) -> tuple[str, bool]:
    size = path.stat().st_size
    with path.open("rb") as handle:
        if size > LOG_TAIL_BYTES:
            handle.seek(size - LOG_TAIL_BYTES)
            raw = handle.read()
            text = raw.decode("utf-8", errors="replace")
            cut = text.find("\n")
            if cut >= 0:
                text = text[cut + 1 :]
            return text, True
        return handle.read().decode("utf-8", errors="replace"), False

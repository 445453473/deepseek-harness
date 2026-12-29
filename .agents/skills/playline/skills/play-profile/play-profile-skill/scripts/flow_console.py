# -*- coding: utf-8 -*-
"""本机控制台：读取任务状态。阶段由当前 DSH 会话执行。"""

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
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

_COMMON = _xc_Path(__file__).resolve().parents[4] / "scripts" / "common"
if str(_COMMON) not in _xc_sys.path:
    _xc_sys.path.insert(0, str(_COMMON))
import dsh_sessions  # noqa: E402

import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from run_commands import command_plan
from run_workspace import WorkspaceError, allocate_ports, create_run_workspace, isolate_local_dev, pin_identity, remove_run_workspace

_BJT = timezone(timedelta(hours=8))
STAGES = ("brief", "contract", "blueprint", "land-source")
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
    """把一行 DSH JSON 收成一条可展示的话。认不出的事件丢掉。"""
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
            messages.append({"role": "system", "text": "启动阶段会话"})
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


def dsh_home_path() -> Path | None:
    """当前 DSH 数据目录。控制台从这里读会话缓存和 JSONL。"""
    return dsh_sessions.dsh_home()


def _content_text(content) -> str:
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ""
    bits = []
    for item in content:
        if isinstance(item, str) and item.strip():
            bits.append(item.strip())
        elif isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip():
            bits.append(item["text"].strip())
    return "\n".join(bits)


def _title_hit(row: dict, title: str) -> bool:
    wanted = str(title or "").strip()
    if not wanted:
        return False
    for key in ("title", "label", "agent_name"):
        text = str(row.get(key) or "").strip()
        if text == wanted or wanted in text:
            return True
    return False


def _workspace_sessions(repo: str) -> list[dict]:
    if not repo:
        return []
    try:
        return dsh_sessions.list_workspace_sessions(Path(repo))
    except (OSError, ValueError):
        return []


def _step_parents(repo: str, title: str) -> list[dict]:
    rows = [row for row in _workspace_sessions(repo) if not row.get("is_child") and _title_hit(row, title)]
    rows.sort(key=lambda item: item.get("last_message_ms") or item.get("created_at_ms") or 0, reverse=True)
    return rows


def _child_rows(parent: dict, sessions: list[dict]) -> list[tuple[dict, dict]]:
    by_id = {row["session_id"]: row for row in sessions}
    found = []
    for child in parent.get("children") or []:
        child_id = str(child.get("childId") or "")
        if not child_id:
            continue
        found.append((child, by_id.get(child_id) or {}))
    return found


def _child_label(child: dict, row: dict) -> str:
    return _agent_name(str(child.get("name") or child.get("label") or row.get("agent_name") or row.get("label") or row.get("title") or "子 agent"))


def _event_time(event: dict) -> int | None:
    for key in ("time", "timestamp"):
        value = event.get(key)
        if isinstance(value, (int, float)):
            return int(value)
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    for key in ("time", "timestamp"):
        value = data.get(key)
        if isinstance(value, (int, float)):
            return int(value)
    return None


def _messages_from_events(events: list[dict], label: str = "") -> list[dict]:
    messages: list[dict] = []
    for event in events:
        typ = str(event.get("type") or "")
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        stamp = _event_time(event)
        items: list[dict] = []
        if typ == "user/message":
            source = data.get("source") if isinstance(data.get("source"), dict) else {}
            if str(source.get("kind") or "") in ("runtime-context", "system-prompt"):
                continue
            text = _content_text(data.get("content"))
            if text:
                items.append({"role": "user", "text": text})
        elif typ == "assistant/message":
            message = data.get("message") if isinstance(data.get("message"), dict) else data
            for block in message.get("content") or []:
                if not isinstance(block, dict):
                    continue
                kind = str(block.get("type") or "")
                if kind == "reasoning":
                    text = str(block.get("text") or "").strip()
                    if text:
                        items.append({"role": "thinking", "text": text})
                elif kind == "text":
                    text = str(block.get("text") or "").strip()
                    if text:
                        items.append({"role": "assistant", "text": text})
                elif kind in ("tool-call", "tool_use"):
                    items.append({"role": "tool", "text": _tool_text({
                        "name": block.get("name") or block.get("tool"),
                        "state": {"input": block.get("arguments") or block.get("input"), "status": "running"},
                    })})
        elif typ == "tool/call":
            # assistant/message 已经带了 tool-call，这里只补没有助手块的日志。
            if any(item.get("role") == "tool" for item in messages[-3:]):
                continue
            items.append({"role": "tool", "text": _tool_text({
                "name": data.get("name") or data.get("tool"),
                "state": {"input": data.get("arguments") or data.get("input"), "status": "running"},
            })})
        for item in items:
            if stamp is not None:
                item["time"] = stamp
            if label:
                item["agent"] = label
            messages.append(item)
    if len(messages) > 400:
        return messages[-400:]
    return messages


def _latest_action_from_events(events: list[dict]) -> str:
    for item in reversed(_messages_from_events(events)):
        text = str(item.get("text") or "").strip()
        if text:
            return _brief(text, 80)
    return ""


def live_session_messages(repo: str, title: str, agent: str = "") -> list[dict] | None:
    """从本机 DSH 会话 JSONL 读出思考、回复和工具。日志文件还没刷出来时用这个。"""
    if not repo or not title:
        return None
    parents = _step_parents(repo, title)
    if not parents:
        return None
    parent = parents[0]
    sessions = _workspace_sessions(repo)
    messages: list[dict] = []
    if agent in ("", "main"):
        messages.extend(_messages_from_events(dsh_sessions.read_session_events(parent["session_id"])))
    if agent != "main":
        for child, row in _child_rows(parent, sessions):
            label = _child_label(child, row)
            if agent and label != agent:
                continue
            child_id = str(child.get("childId") or "")
            messages.extend(_messages_from_events(dsh_sessions.read_session_events(child_id), label))
    if agent == "main":
        messages = [item for item in messages if not item.get("agent")]
    elif agent:
        messages = [item for item in messages if item.get("agent") == agent]
    messages.sort(key=lambda item: item.get("time") or 0)
    if len(messages) > 400:
        return messages[-400:]
    return messages


def live_agents(repo: str, title: str) -> list[dict]:
    """这一步派出的子 agent。同时处于 running 的就是当前并行的几路。"""
    if not repo or not title:
        return []
    parents = _step_parents(repo, title)
    if not parents:
        return []
    parent = parents[0]
    sessions = _workspace_sessions(repo)
    agents = []
    for child, row in _child_rows(parent, sessions):
        child_id = str(child.get("childId") or "")
        events = dsh_sessions.read_session_events(child_id)
        open_step = row.get("open_step")
        running = open_step not in (None, "", False)
        started = int(child.get("childCreatedAt") or row.get("created_at_ms") or 0)
        ended = 0 if running else int(row.get("last_message_ms") or 0)
        agents.append({
            "name": _child_label(child, row),
            "status": "running" if running else "completed",
            "started": started,
            "ended": ended,
            "action": _latest_action_from_events(events),
        })
    agents.sort(key=lambda item: item.get("started") or 0, reverse=True)
    running = [item for item in agents if item.get("status") == "running"]
    finished = [item for item in agents if item.get("status") != "running"]
    return (running + finished)[:40]


def _session_ids_for_repo(repo: str) -> set[str]:
    """这个工作目录里的 DSH 会话，含它派出去的子会话。"""
    return {str(row.get("session_id") or "") for row in _workspace_sessions(repo) if row.get("session_id")}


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
                    if item.startswith(b"DSH_SESSION_ID="):
                        session_id = item.split(b"=", 1)[1].decode("utf-8", "replace")
                        break
            except OSError:
                pass
            rows.append({"pid": pid, "ppid": ppid, "sid": sid, "cwd": cwd, "cmd": cmd, "session_id": session_id})
    _list_processes.cache = (now, rows)
    return rows


def _mentions_repo(cmd: str, repo: str) -> bool:
    repo = str(repo or "").rstrip("/\\")
    if not repo:
        return False
    text = str(cmd or "").replace("\\", "/")
    needle = repo.replace("\\", "/")
    start = 0
    while True:
        idx = text.find(needle, start)
        if idx < 0:
            return False
        nxt = text[idx + len(needle) : idx + len(needle) + 1]
        if nxt in ("", " ", '"', "'", "/", "\\"):
            return True
        start = idx + 1


def pids_to_stop(processes: list[dict], repo: str, session_ids: set[str], root_pid: int, protected: set[int]) -> set[int]:
    """终止时要带走的进程。DSH 2 的 serve 会脱离原来的进程组，只杀记录下来的 pid 停不干净。"""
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
        if "agent" in text or "node" in text or "npm" in text:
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
    def __init__(self, repo: Path, jobs_dir: Path, driver_dir: Path, runs_dir: Path | None = None, runner_bin: str = "", role: str = ""):
        self.repo = Path(repo)
        self.jobs = Path(jobs_dir)
        self.driver_dir = Path(driver_dir)
        self.runner_bin = str(runner_bin or "")
        self.runs = Path(runs_dir) if runs_dir else self.repo.parent / "playline-runs"
        self.role = str(role or os.environ.get("XC_FLOW_ROLE", "")).strip() or "local"
        self.lock = threading.RLock()
        self._reserved: dict[str, str] = {}

    def identity(self) -> dict:
        path = self.repo / "req" / "xc_spce_info.json"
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
        info.update(
            {
                "from": 0,
                "to": 6,
                "model": "",
                "driver": False,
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
            if not meta.get("runner_bin"):
                self._write_console(job_dir, {"runner_bin": binary})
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
                    "runner_bin": binary,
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
                "runner_bin": binary,
                "mock_base": mock_base,
                "logic_base": logic_base,
                "nested": linked,
                "workspace": True,
            },
        )
        return created

    def _launch_job(self, job_dir: Path) -> None:
        self._mark_job_failed(job_dir, "阶段请在当前 DSH 会话执行 /playline 或对应阶段 skill。控制台只展示进度。")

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
        del stage_from, stage_to, lane, model, module
        raise ConsoleError("阶段请在当前 DSH 会话执行 /playline 或对应阶段 skill。控制台只展示进度。")

    def resume(self, job_id: str) -> None:
        del job_id
        raise ConsoleError("阶段请在当前 DSH 会话执行 /playline 或对应阶段 skill。控制台只展示进度。")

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

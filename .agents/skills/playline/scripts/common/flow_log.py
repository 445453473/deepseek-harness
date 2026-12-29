"""统一流程事件：调用方传递事实，日志不参与业务判定。"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import io
import json
import os
import re
import sqlite3
import stat
import sys
import threading
import time
import uuid
from pathlib import Path

import yaml


SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
SECRET_KEY = re.compile(r"(?i)(password|passwd|secret|token|authorization|api[_-]?key|credential)")
SECRET_VALUE = r'''(?:"[^"\r\n]*"|'[^'\r\n]*'|[^\s,;&]+)'''
SECRET_TEXT = re.compile(r"(?i)(authorization\s*[:=]\s*(?:(?:bearer|basic)\s+)?|(?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*)(" + SECRET_VALUE + ")")
JSON_SECRET_TEXT = re.compile(r'''(?i)(["'](?:[^"']*(?:password|passwd|secret|token|authorization|api[_-]?key|credential)[^"']*)["']\s*:\s*)("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')''')
SECRET_ARG = re.compile(r"(?i)(--(?:password|passwd|secret|token|api[_-]?key)\s+)(" + SECRET_VALUE + ")")
SECRET_URL = re.compile(r"(?i)(https?://)[^/@\s]+:[^/@\s]+@")
PRIVATE_KEY = re.compile(r"(?s)-----BEGIN [^-\r\n]*PRIVATE KEY-----.*?-----END [^-\r\n]*PRIVATE KEY-----")
AUTH_BEARER = re.compile(r"(?i)\b(Bearer|Basic)\s+[^\s,;]+")
OPAQUE_SECRET = re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9_]{16,}|AKIA[A-Z0-9]{16})\b")
FLOW_LOG_CONFIG = Path(__file__).resolve().parents[2] / "profiles" / "flow-log.json"
_DIAGNOSTIC_PROCESS = uuid.uuid4().hex
_DIAGNOSTIC_WARNED = False


class QueuePending(TimeoutError):
    """请求已持久入队，等待写入者处理。"""


def new_id() -> str:
    return uuid.uuid4().hex


def new_pipeline_id() -> str:
    return "%d_%s" % (time.time_ns() // 1_000_000, uuid.uuid4().hex[:6])


def ensure_flow_log_config(path: Path | None = None) -> None:
    """配置不存在时写成默认开启。已有文件无论是否合法都不覆盖。"""
    target = FLOW_LOG_CONFIG if path is None else path
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write('{"enabled": true}\n')


def capture_enabled() -> bool:
    try:
        config = json.loads(FLOW_LOG_CONFIG.read_text(encoding="utf-8-sig"))
        if not isinstance(config, dict) or type(config.get("enabled")) is not bool:
            raise ValueError("enabled 必须是布尔值")
        return config["enabled"]
    except FileNotFoundError:
        try:
            ensure_flow_log_config(FLOW_LOG_CONFIG)
        except FileExistsError:
            return capture_enabled()
        except OSError as exc:
            print("[WARN] 日志配置无法生成，默认开启: %s" % exc, file=sys.stderr)
        return True
    except (OSError, ValueError) as exc:
        print("[WARN] 日志配置无法读取，默认开启: %s" % exc, file=sys.stderr)
        return True


def beijing_time() -> str:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).replace(tzinfo=None).isoformat(sep=" ", timespec="milliseconds")


def valid_unicode(text: str) -> str:
    """将单独代理码位转义，合法 UTF-16 配对还原为对应字符。"""
    def escape(match):
        value = match.group(0)
        if len(value) == 2:
            return chr(0x10000 + ((ord(value[0]) - 0xD800) << 10) + (ord(value[1]) - 0xDC00))
        return "\\u%04x" % ord(value)
    return re.sub(r"[\ud800-\udbff][\udc00-\udfff]|[\ud800-\udfff]", escape, text)


def _valid(value: str) -> str:
    if not SAFE_ID.fullmatch(value or ""):
        raise ValueError("日志身份无效")
    return value


def _logs_root(module_dir: Path) -> Path:
    """日志放在模块目录同级的 logs/<game_id>，避免扫模块目录时扫进日志。"""
    module = module_dir.resolve()
    game_id = _valid(module.name)
    base = (module.parent / "logs").resolve()
    result = (base / game_id).resolve()
    if result.parent != base or module == result or module in result.parents:
        raise ValueError("日志目录越界")
    return result


def log_dir(module_dir: Path, pipeline_id: str) -> Path:
    root = _logs_root(module_dir)
    result = (root / _valid(pipeline_id)).resolve()
    if root not in result.parents:
        raise ValueError("日志目录越界")
    return result


def _internal_dir(root: Path) -> Path:
    internal = root / ".internal"
    if internal.is_dir():
        return internal
    if any((root / name).exists() for name in ("events.jsonl", ".events.lock", ".queue", ".pending", ".events-index.sqlite3")):
        return root
    return internal




def redact(value, key=""):
    usage_count = isinstance(value, (int, float)) and not isinstance(value, bool) and re.fullmatch(r"(?i)(?:tokens|token_count|token_usage|input_tokens|output_tokens|reasoning_tokens|cache_read_tokens|cache_write_tokens)", key)
    normalized_key = re.sub(r"[\ud800-\udfff]", "", key)
    if SECRET_KEY.search(normalized_key) and not usage_count:
        return "[已脱敏]"
    if isinstance(value, dict):
        return {str(k): redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        value = PRIVATE_KEY.sub("[已脱敏的私钥]", value)
        value = re.sub(r"(?is)-----BEGIN [^-\r\n]*PRIVATE KEY-----.*", "[已脱敏的私钥]", value)
        value = OPAQUE_SECRET.sub("[已脱敏]", value)
        value = JSON_SECRET_TEXT.sub(r'\1"[已脱敏]"', value)
        value = SECRET_URL.sub(r"\1[已脱敏]@", SECRET_ARG.sub(r"\1[已脱敏]", SECRET_TEXT.sub(r"\1[已脱敏]", value)))
        return AUTH_BEARER.sub(r"\1 [已脱敏]", value)
    return value


def redact_output(value, key=""):
    if re.search(r"(?i)^(prompt|system|messages|instructions|environment|env|input)$", key):
        return "[未采集]"
    if isinstance(value, dict):
        return {str(k): redact_output(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_output(v) for v in value]
    return redact(value, key)


def _write_diagnostic(folder: Path, record: dict) -> None:
    target = folder / "diagnostics"
    target.mkdir(parents=True, exist_ok=True)
    path = target / ("%s-%s-%s.jsonl" % (os.getpid(), _DIAGNOSTIC_PROCESS, threading.get_ident()))
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n")


def diagnostic(folder: Path, kind: str, status: str, **metrics) -> None:
    global _DIAGNOSTIC_WARNED
    if os.environ.get("XC_FLOW_LOG_DIAGNOSTICS") != "1":
        return
    try:
        stage = metrics.get("stage", os.environ.get("XC_FLOW_STAGE") or "unknown")
        metrics["stage"] = stage if stage in ("brief", "contract", "blueprint", "land-source", "replay-table", "accept-build") else "unknown"
        _write_diagnostic(folder, {"time": beijing_time(), "kind": kind, "status": status,
                                   **metrics})
    except Exception as exc:
        if not _DIAGNOSTIC_WARNED:
            _DIAGNOSTIC_WARNED = True
            print("[WARN] 日志诊断写入失败: %s" % type(exc).__name__, file=sys.stderr)


def diagnostics_summary(module_dir: Path, pipeline_id: str) -> dict:
    folder = log_dir(module_dir, pipeline_id) / "diagnostics"
    result = {"metrics": {}, "stages": {}, "errors": [], "files": 0}
    if not folder.is_dir():
        return result
    for path in sorted(folder.glob("*.jsonl")):
        result["files"] += 1
        try:
            with path.open(encoding="utf-8") as stream:
                for line in stream:
                    row = json.loads(line)
                    if not isinstance(row, dict) or not isinstance(row.get("kind"), str) or not isinstance(row.get("status"), str):
                        raise ValueError("诊断记录格式无效")
                    key = row["kind"] + "." + row["status"]
                    stage = row.get("stage") if isinstance(row.get("stage"), str) else "unknown"
                    for group in (result["metrics"], result["stages"].setdefault(stage, {})):
                        metric = group.setdefault(key, {"count": 0})
                        metric["count"] += 1
                        for field in ("duration_ms", "wait_ms", "hold_ms", "recovered", "remaining"):
                            value = row.get(field)
                            if isinstance(value, (int, float)) and not isinstance(value, bool):
                                metric[field] = metric.get(field, 0) + value
                                metric["max_" + field] = max(metric.get("max_" + field, 0), value)
        except (OSError, ValueError, TypeError) as exc:
            result["errors"].append("%s: %s" % (path.name, type(exc).__name__))
    return result


@contextlib.contextmanager
def _locked_raw(path: Path, timeout: float | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as fh:
        deadline = None if timeout is None else time.monotonic() + timeout
        if os.name == "nt":
            import msvcrt
            while True:
                try:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if deadline is not None and time.monotonic() >= deadline:
                        raise TimeoutError("日志锁等待超时: %s" % path)
                    time.sleep(0.01)
            try:
                yield
            finally:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            if deadline is None:
                fcntl.flock(fh, fcntl.LOCK_EX)
            else:
                while True:
                    try:
                        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() >= deadline:
                            raise TimeoutError("日志锁等待超时: %s" % path)
                        time.sleep(0.01)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)


@contextlib.contextmanager
def locked(path: Path, timeout: float | None = None):
    names = {".events.lock": "events", ".pending.lock": "pending", ".recovery.lock": "recovery"}
    kind = names.get(path.name)
    if not kind or os.environ.get("XC_FLOW_LOG_DIAGNOSTICS") != "1":
        with _locked_raw(path, timeout=timeout):
            yield
        return
    folder = path.parent.parent if kind in ("pending", "recovery") else path.parent
    if folder.name == ".internal":
        folder = folder.parent
    start = time.monotonic()
    acquired = None
    status = "ok"
    try:
        with _locked_raw(path, timeout=timeout):
            acquired = time.monotonic()
            yield
    except TimeoutError:
        if acquired is None:
            status = "timeout"
        else:
            status = "error"
        raise
    except Exception:
        status = "error"
        raise
    finally:
        end = time.monotonic()
        diagnostic(folder, "lock." + kind, status,
                   wait_ms=round(((acquired or end) - start) * 1000, 3),
                   hold_ms=round((end - acquired) * 1000, 3) if acquired else 0)


def read_events(module_dir: Path, pipeline_id: str, *, allow_missing: bool = False):
    path = log_dir(module_dir, pipeline_id) / "events.jsonl"
    rows, errors = [], []
    if not path.exists():
        if allow_missing:
            return rows, errors
        raise FileNotFoundError("日志运行不存在: %s" % pipeline_id)
    with path.open("rb") as fh:
        for line_no, line in enumerate(fh, 1):
            try:
                if not line.endswith(b"\n"):
                    raise ValueError("不完整的末行")
                value = json.loads(line)
                if not isinstance(value, dict):
                    raise ValueError("事件不是对象")
                if value.get("sequence") != len(rows) + 1 or not value.get("event_id"):
                    raise ValueError("事件序号或身份无效")
                rows.append(value)
            except (ValueError, UnicodeDecodeError) as exc:
                errors.append("第 %d 行: %s" % (line_no, exc))
    return rows, errors


def _observation_dir(module_dir: Path, pipeline_id: str, stage_run_id: str) -> Path:
    """观测事件按阶段运行分目录。读某一阶段只打开该目录，不扫描其它阶段。"""
    scope = stage_run_id if SAFE_ID.fullmatch(stage_run_id or "") else "_unscoped"
    return _internal_dir(log_dir(module_dir, pipeline_id)) / ".observations" / scope


def read_observations(module_dir: Path, pipeline_id: str, stage_run_id: str) -> tuple[list, list]:
    folder = _observation_dir(module_dir, pipeline_id, stage_run_id)
    rows, errors = [], []
    if not folder.is_dir():
        return rows, errors
    resolved_folder = folder.resolve(strict=True)
    root = log_dir(module_dir, pipeline_id)
    if root not in resolved_folder.parents:
        return rows, ["观测目录越界"]
    for item in sorted(folder.glob("*.json")):
        try:
            mode = item.lstat().st_mode
            if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
                if resolved_folder not in item.resolve(strict=True).parents:
                    raise ValueError("观测事件路径越界")
            value = json.loads(item.read_text(encoding="utf-8"))
            if not isinstance(value, dict) or not value.get("event_id") or value.get("pipeline_id") != pipeline_id:
                raise ValueError("观测事件身份无效")
            if stage_run_id and value.get("stage_run_id") not in (None, "", stage_run_id):
                raise ValueError("观测事件阶段不匹配")
            rows.append(value)
        except FileNotFoundError:
            continue
        except (OSError, ValueError, TypeError) as exc:
            errors.append("观测事件 %s: %s" % (item.name, exc))
    return rows, errors


def read_output_events(module_dir: Path, pipeline_id: str) -> tuple[list, list]:
    """输出指针单独成册，不占主事件流序号。"""
    path = _internal_dir(log_dir(module_dir, pipeline_id)) / "output-index.jsonl"
    rows, errors = [], []
    if not path.exists():
        return rows, errors
    with path.open("rb") as fh:
        for line_no, line in enumerate(fh, 1):
            try:
                if not line.endswith(b"\n"):
                    raise ValueError("不完整的末行")
                value = json.loads(line)
                if (not isinstance(value, dict) or value.get("event") not in ("output.part", "output.captured")
                        or not value.get("event_id") or value.get("pipeline_id") != pipeline_id):
                    raise ValueError("输出索引事件无效")
                rows.append(value)
            except (ValueError, UnicodeDecodeError) as exc:
                errors.append("输出索引第 %d 行: %s" % (line_no, exc))
    return rows, errors


def read_timing_state(module_dir: Path, pipeline_id: str) -> dict | None:
    """最新计时快照。没有侧写文件时返回 None，由调用方再看旧事件流。"""
    path = _internal_dir(log_dir(module_dir, pipeline_id)) / "timing-state.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("event") != "timing.state" or data.get("pipeline_id") != pipeline_id:
        raise ValueError("计时快照无效")
    state = data.get("timer_state")
    if not isinstance(state, dict):
        raise ValueError("计时快照无效")
    return state


def _merge_side_events(rows: list, errors: list, extra: list, problems: list) -> None:
    identities = {row.get("event_id"): row for row in rows}
    ignored = {"time", "observed_time", "sequence", "schema_version", "process_id"}
    for event in extra:
        previous = identities.get(event.get("event_id"))
        if previous is not None:
            if any(previous.get(key) != value for key, value in event.items() if key not in ignored):
                errors.append("事件 ID 内容冲突: %s" % event.get("event_id"))
            continue
        rows.append(event)
        identities[event.get("event_id")] = event
    errors.extend(problems)


def read_combined_events(module_dir: Path, pipeline_id: str, *, allow_missing: bool = False,
                         stage_run_id: str | None = None) -> tuple[list, list]:
    """查询时合并独立观测和输出索引；主事件流的序号仍单独校验。"""
    rows, errors = read_events(module_dir, pipeline_id, allow_missing=allow_missing)
    output_rows, output_errors = read_output_events(module_dir, pipeline_id)
    if stage_run_id is not None:
        output_rows = [row for row in output_rows if row.get("stage_run_id") in (None, "", stage_run_id)]
    _merge_side_events(rows, errors, output_rows, output_errors)
    if stage_run_id is None:
        root = _internal_dir(log_dir(module_dir, pipeline_id)) / ".observations"
        scopes = []
        if root.is_dir():
            for folder in sorted(root.iterdir()):
                if folder.is_dir() and (SAFE_ID.fullmatch(folder.name) or folder.name == "_unscoped"):
                    scopes.append("" if folder.name == "_unscoped" else folder.name)
    else:
        scopes = [stage_run_id]
    identities = {row.get("event_id"): row for row in rows}
    for scope in scopes:
        observed, problems = read_observations(module_dir, pipeline_id, scope)
        for event in observed:
            previous = identities.get(event.get("event_id"))
            if previous is not None:
                ignored = {"time", "observed_time", "sequence", "schema_version", "process_id"}
                if any(previous.get(key) != value for key, value in event.items() if key not in ignored):
                    errors.append("事件 ID 内容冲突: %s" % event.get("event_id"))
                continue
            rows.append(event)
            identities[event.get("event_id")] = event
        errors.extend(problems)
    rows.sort(key=lambda row: (row.get("time") or "", row.get("observed_order") or 0, row.get("sequence") or 0))
    return rows, errors


def write_observations(module_dir: Path, pipeline_id: str, events: list[dict]) -> list[str]:
    ids = []
    buckets: dict[str, list] = {}
    for event in events:
        if not isinstance(event, dict) or not event.get("event"):
            raise ValueError("缺少观测事件类型")
        scope = str(event.get("stage_run_id") or "")
        buckets.setdefault(scope, []).append(event)
    for scope, batch in buckets.items():
        folder = _observation_dir(module_dir, pipeline_id, scope)
        folder.mkdir(parents=True, exist_ok=True)
        for event in batch:
            eid = str(event.get("event_id") or new_id())
            record = json.loads(valid_unicode(json.dumps(redact({**event, "event_id": eid}), ensure_ascii=False)))
            record["pipeline_id"] = pipeline_id
            record.setdefault("time", beijing_time())
            digest = hashlib.sha256(eid.encode("utf-8", errors="surrogatepass")).hexdigest()
            target = folder / (digest + ".json")
            temp = folder / (new_id() + ".tmp")
            try:
                with temp.open("x", encoding="utf-8", newline="\n") as stream:
                    stream.write(valid_unicode(json.dumps(record, ensure_ascii=False, sort_keys=True)) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                try:
                    os.link(temp, target)
                except FileExistsError:
                    existing = json.loads(target.read_text(encoding="utf-8"))
                    if any(existing.get(key) != value for key, value in record.items() if key not in ("time",)):
                        raise ValueError("观测事件 ID 内容冲突")
            finally:
                temp.unlink(missing_ok=True)
            ids.append(eid)
            if record.get("event") == "workflow.started" and record.get("workflow_run_id") and record.get("stage_run_id"):
                _write_workflow_link(module_dir, pipeline_id, str(record["workflow_run_id"]), str(record["stage_run_id"]))
    return ids


def _workflow_link_path(module_dir: Path, pipeline_id: str, workflow_run_id: str) -> Path:
    return _internal_dir(log_dir(module_dir, pipeline_id)) / ".workflow-links" / (_valid(workflow_run_id) + ".json")


def _write_workflow_link(module_dir: Path, pipeline_id: str, workflow_run_id: str, stage_run_id: str) -> None:
    """工作流挂在哪个阶段，单独记一个文件。同步时读这一份，不再扫观测目录。"""
    if not SAFE_ID.fullmatch(stage_run_id or ""):
        return
    path = _workflow_link_path(module_dir, pipeline_id, workflow_run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"workflow_run_id": workflow_run_id, "stage_run_id": stage_run_id}
    if path.is_file():
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            current = {}
        if current.get("stage_run_id") not in (None, "", stage_run_id):
            path.write_text(json.dumps({"workflow_run_id": workflow_run_id, "stage_run_ids": sorted({current.get("stage_run_id"), stage_run_id})}, ensure_ascii=False), encoding="utf-8")
            return
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _workflow_link_stages(module_dir: Path, pipeline_id: str, workflow_run_id: str) -> set[str]:
    try:
        data = json.loads(_workflow_link_path(module_dir, pipeline_id, workflow_run_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if isinstance(data, dict) and isinstance(data.get("stage_run_ids"), list):
        return {str(item) for item in data["stage_run_ids"] if SAFE_ID.fullmatch(str(item) or "")}
    stage_run_id = str(data.get("stage_run_id") or "") if isinstance(data, dict) else ""
    return {stage_run_id} if SAFE_ID.fullmatch(stage_run_id or "") else set()


def _find_workflow_link(module_dir: Path, pipeline_id: str, workflow_run_id: str) -> set[str]:
    """只补已写进阶段目录、还没有链接文件的关联。找到后记下，下次不再扫。"""
    root = _internal_dir(log_dir(module_dir, pipeline_id)) / ".observations"
    found: set[str] = set()
    if not root.is_dir():
        return found
    for folder in root.iterdir():
        if not folder.is_dir() or not SAFE_ID.fullmatch(folder.name):
            continue
        for item in folder.glob("*.json"):
            try:
                value = json.loads(item.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if value.get("event") == "workflow.started" and value.get("workflow_run_id") == workflow_run_id:
                found.add(folder.name)
                break
    if len(found) == 1:
        _write_workflow_link(module_dir, pipeline_id, workflow_run_id, next(iter(found)))
    return found


def emit(module_dir: Path, pipeline_id: str, event: dict, *, timeout: float | None = None) -> str:
    return emit_many(module_dir, pipeline_id, [event], timeout=timeout)[0]


def _index_tail(path: Path, offset: int) -> str:
    if not offset:
        return ""
    with path.open("rb") as stream:
        stream.seek(max(0, offset - 4096))
        return hashlib.sha256(stream.read(min(offset, 4096))).hexdigest()


def _sync_event_index(db, path: Path) -> tuple[int, int]:
    db.execute("CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, record TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    meta = dict(db.execute("SELECT key, value FROM meta"))
    offset = int(meta.get("offset", "0"))
    sequence = int(meta.get("sequence", "0"))
    size = path.stat().st_size if path.exists() else 0
    if offset > size or (offset and _index_tail(path, offset) != meta.get("tail")):
        db.execute("DELETE FROM events")
        offset = sequence = 0
    if path.exists():
        with path.open("rb") as stream:
            stream.seek(offset)
            for line in stream:
                if not line.endswith(b"\n"):
                    raise ValueError("日志存在损坏：不完整的末行")
                try:
                    row = json.loads(line)
                    if not isinstance(row, dict) or row.get("sequence") != sequence + 1 or not row.get("event_id"):
                        raise ValueError("事件序号或身份无效")
                    key = json.dumps(row["event_id"], ensure_ascii=True)
                    db.execute("INSERT INTO events(id, record) VALUES(?, ?)", (key, line.decode("utf-8")))
                except (ValueError, UnicodeDecodeError, sqlite3.IntegrityError) as exc:
                    raise ValueError("日志存在损坏：%s" % exc) from exc
                sequence += 1
                offset += len(line)
    db.executemany("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", [
        ("offset", str(offset)), ("sequence", str(sequence)), ("tail", _index_tail(path, offset))])
    return offset, sequence


def _prepare_side_event(pipeline_id: str, event: dict) -> dict:
    if not event.get("event"):
        raise ValueError("缺少事件类型")
    eid = str(event.get("event_id") or new_id())
    record = json.loads(valid_unicode(json.dumps(redact({**event, "event_id": eid}), ensure_ascii=False)))
    record.update(schema_version=1, event_id=eid, pipeline_id=pipeline_id, process_id=os.getpid(), time=beijing_time())
    return record


def _emit_output_index(module_dir: Path, pipeline_id: str, events: list[dict], *, timeout: float | None) -> list[str]:
    """输出指针直接追加到自己的日志，不进入主队列。"""
    prepared = [_prepare_side_event(pipeline_id, event) for event in events]
    root = log_dir(module_dir, pipeline_id)
    root.mkdir(parents=True, exist_ok=True)
    internal = _internal_dir(root)
    internal.mkdir(parents=True, exist_ok=True)
    path = internal / "output-index.jsonl"
    payload = "".join(valid_unicode(json.dumps(record, ensure_ascii=False, separators=(",", ":"))) + "\n" for record in prepared)
    with locked(internal / ".output-index.lock", timeout=timeout):
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(payload)
            fh.flush()
    return [record["event_id"] for record in prepared]


def _emit_timing_snapshot(module_dir: Path, pipeline_id: str, events: list[dict], *, timeout: float | None) -> list[str]:
    """计时全量状态只保留最新一份，不跟输出采集抢主队列。"""
    root = log_dir(module_dir, pipeline_id)
    root.mkdir(parents=True, exist_ok=True)
    internal = _internal_dir(root)
    internal.mkdir(parents=True, exist_ok=True)
    path = internal / "timing-state.json"
    ids = []
    with locked(internal / ".timing.lock", timeout=timeout):
        for event in events:
            if not isinstance(event.get("timer_state"), dict):
                raise ValueError("计时快照无效")
            record = _prepare_side_event(pipeline_id, event)
            _queue_file(path, record)
            ids.append(record["event_id"])
    return ids


def emit_many(module_dir: Path, pipeline_id: str, events: list[dict], *, timeout: float | None = None,
              rebuild_index: bool = False) -> list[str]:
    start = time.monotonic()
    status = "ok"
    try:
        output, timing, main = [], [], []
        order = []
        for event in events:
            kind = event.get("event") if isinstance(event, dict) else None
            if kind in ("output.part", "output.captured"):
                order.append(("output", len(output)))
                output.append(event)
            elif kind == "timing.state":
                order.append(("timing", len(timing)))
                timing.append(event)
            else:
                order.append(("main", len(main)))
                main.append(event)
        written = {}
        if output:
            written["output"] = _emit_output_index(module_dir, pipeline_id, output, timeout=timeout)
        if timing:
            written["timing"] = _emit_timing_snapshot(module_dir, pipeline_id, timing, timeout=timeout)
        if main:
            written["main"] = _queue_emit(module_dir, pipeline_id, main, timeout=timeout, rebuild_index=rebuild_index)
        return [written[kind][index] for kind, index in order]
    except sqlite3.Error as exc:
        status = "error"
        raise OSError("日志索引不可用: %s" % exc) from exc
    except TimeoutError as exc:
        status = "index_deferred" if str(exc) == "日志索引待后台构建" else "timeout"
        raise
    except Exception:
        status = "error"
        raise
    finally:
        try:
            stages = {event.get("stage") for event in events if isinstance(event, dict) and event.get("stage")}
            diagnostic(log_dir(module_dir, pipeline_id), "emit", status,
                       duration_ms=round((time.monotonic() - start) * 1000, 3), event_count=len(events),
                       stage=next(iter(stages)) if len(stages) == 1 else "unknown", background_rebuild=rebuild_index)
        except Exception:
            pass


def _queue_file(path: Path, data: dict) -> None:
    tmp = path.parent / (new_id() + ".tmp")
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(valid_unicode(json.dumps(data, ensure_ascii=False)) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _drain_queue(module_dir: Path, pipeline_id: str, *, timeout: float | None = None,
                 write_timeout: float | None = None, rebuild_index: bool = False) -> None:
    folder = _internal_dir(log_dir(module_dir, pipeline_id)) / ".queue"
    if not folder.is_dir():
        return
    with locked(folder / ".writer.lock", timeout=timeout):
        requests = []
        for request in folder.glob("*.json"):
            try:
                requests.append((request.stat().st_mtime_ns, request.name, request))
            except FileNotFoundError:
                continue
        for _, _, request in sorted(requests):
            reply = request.with_suffix(".result")
            if reply.exists():
                try:
                    prior = json.loads(reply.read_text(encoding="utf-8"))
                except FileNotFoundError:
                    continue
                except PermissionError:
                    continue
                if not prior.get("error"):
                    request.unlink(missing_ok=True)
                    continue
                if not rebuild_index or prior.get("type") not in ("TimeoutError", "OSError", "OperationalError", "PermissionError"):
                    continue
                reply.unlink()
            try:
                data = json.loads(request.read_text(encoding="utf-8"))
                if data.get("pipeline_id") != pipeline_id or not isinstance(data.get("events"), list):
                    raise ValueError("日志请求身份无效")
                ids = _emit_indexed(module_dir, pipeline_id, data["events"], timeout=write_timeout,
                                    rebuild_index=rebuild_index or data.get("rebuild_index", False))
                result = {"ids": ids}
            except PermissionError:
                # Windows 把正在写入的队列文件报成 PermissionError，下一轮再读。
                continue
            except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
                result = {"error": str(exc), "type": type(exc).__name__}
            _queue_file(reply, result)
            if not result.get("error"):
                request.unlink(missing_ok=True)


def _queue_emit(module_dir: Path, pipeline_id: str, events: list[dict], *, timeout: float | None,
                rebuild_index: bool) -> list[str]:
    root = log_dir(module_dir, pipeline_id)
    folder = _internal_dir(root) / ".queue"
    root.mkdir(parents=True, exist_ok=True)
    if root.resolve() not in folder.resolve().parents:
        raise ValueError("日志队列路径越界")
    folder.mkdir(parents=True, exist_ok=True)
    request = folder / (new_id() + ".json")
    reply = request.with_suffix(".result")
    events = [{**event, "event_id": str(event.get("event_id") or new_id())} for event in events]
    _queue_file(request, {"pipeline_id": pipeline_id, "events": redact(events), "rebuild_index": rebuild_index})
    start = time.monotonic()
    while True:
        if reply.is_file():
            try:
                result = json.loads(reply.read_text(encoding="utf-8"))
            except FileNotFoundError:
                continue
            except PermissionError:
                if timeout is not None and time.monotonic() - start >= timeout:
                    raise TimeoutError("日志回执读取超时")
                time.sleep(0.01)
                continue
            if result.get("error"):
                error = result["error"]
                try:
                    with locked(folder / ".writer.lock", timeout=timeout):
                        request.unlink(missing_ok=True)
                        reply.unlink(missing_ok=True)
                except TimeoutError:
                    pass
                if result.get("type") == "TimeoutError":
                    raise TimeoutError(error)
                if result.get("type") == "ValueError":
                    raise ValueError(error)
                raise OSError(error)
            # 写入者先提交事件和回执，再删除请求；回执读取不应等待后续批次释放写锁。
            if not request.exists():
                with contextlib.suppress(OSError):
                    reply.unlink(missing_ok=True)
            return result["ids"]
        try:
            _drain_queue(module_dir, pipeline_id, timeout=0, write_timeout=timeout)
        except TimeoutError:
            if timeout is not None and time.monotonic() - start >= timeout:
                raise QueuePending("日志队列等待超时")
            time.sleep(0.01)
        except OSError:
            if not reply.is_file():
                raise


def _emit_indexed(module_dir: Path, pipeline_id: str, events: list[dict], *, timeout: float | None = None,
                  rebuild_index: bool = False) -> list[str]:
    prepared = []
    for event in events:
        if not event.get("event"):
            raise ValueError("缺少事件类型")
        eid = str(event.get("event_id") or new_id())
        normalized = json.loads(valid_unicode(json.dumps(redact({**event, "event_id": eid}), ensure_ascii=False)))
        prepared.append((normalized["event_id"], normalized))
    folder = log_dir(module_dir, pipeline_id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "events.jsonl"
    internal = _internal_dir(folder)
    index = internal / ".events-index.sqlite3"
    with locked(internal / ".events.lock", timeout=timeout):
      if timeout is not None and not rebuild_index and not index.exists() and path.exists() and path.stat().st_size > 4 * 1024 * 1024:
        raise TimeoutError("日志索引待后台构建")
      with contextlib.closing(sqlite3.connect(index, timeout=0.5)) as db, db:
        if timeout is not None and not rebuild_index and path.exists() and path.stat().st_size > 4 * 1024 * 1024:
            has_meta = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='meta'").fetchone()
            meta = dict(db.execute("SELECT key, value FROM meta")) if has_meta else {}
            offset = int(meta.get("offset", "0"))
            size = path.stat().st_size
            if offset > size or size - offset > 4 * 1024 * 1024 or (offset and _index_tail(path, offset) != meta.get("tail")):
                raise TimeoutError("日志索引待后台构建")
        offset, sequence = _sync_event_index(db, path)
        ids, payloads, existing_by_id = [], [], {}
        for eid, normalized in prepared:
            ids.append(eid)
            existing = existing_by_id.get(eid)
            if existing is None:
                prior = db.execute("SELECT record FROM events WHERE id=?", (json.dumps(eid, ensure_ascii=True),)).fetchone()
                existing = json.loads(prior[0]) if prior else None
            if existing:
                if any(existing.get(key) != value for key, value in normalized.items()
                       if key != "observed_time" or key in existing):
                    raise ValueError("事件 ID 已被不同内容使用")
                continue
            record = dict(normalized)
            record.update(schema_version=1, event_id=eid, pipeline_id=pipeline_id,
                          sequence=sequence + len(payloads) + 1, process_id=os.getpid(),
                          time=beijing_time())
            payload = valid_unicode(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
            existing_by_id[eid] = record
            payloads.append(payload + "\n")
        if payloads:
            payload_bytes = "".join(payloads).encode("utf-8")
            with path.open("ab") as fh:
                fh.write(payload_bytes)
                fh.flush()
            db.executemany("INSERT INTO events(id, record) VALUES(?, ?)", [
                (json.dumps(record["event_id"], ensure_ascii=True),
                 valid_unicode(json.dumps(record, ensure_ascii=False, separators=(",", ":"))) + "\n")
                for record in existing_by_id.values()
            ])
            offset += len(payload_bytes)
            db.executemany("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", [
                ("offset", str(offset)), ("sequence", str(sequence + len(payloads))),
                ("tail", _index_tail(path, offset))])
        return ids


def start_pipeline(module_dir: Path, pipeline_id: str = "") -> str:
    pipeline_id = _valid(pipeline_id) if pipeline_id else new_pipeline_id()
    safe_emit(module_dir, pipeline_id, {"event_id": "pipeline-" + pipeline_id,
                                       "event": "pipeline.started", "status": "running"})
    return pipeline_id


def active_pipeline(module_dir: Path, requested: str = "", *, fresh: bool = False) -> str:
    """沿用明确登记的流程；不存在时创建，不按最近文件推测。"""
    state = _logs_root(module_dir) / "active.json"
    with locked(state.parent / ".active.lock", timeout=0.5):
        pipeline = requested
        if not pipeline and not fresh and state.is_file():
            data = json.loads(state.read_text(encoding="utf-8"))
            pipeline = str(data.get("pipeline_id") or "")
        pipeline = start_pipeline(module_dir, pipeline)
        temporary = state.with_name("active." + new_id() + ".tmp")
        try:
            temporary.write_text(json.dumps({"pipeline_id": pipeline}) + "\n", encoding="utf-8")
            os.replace(temporary, state)
        finally:
            temporary.unlink(missing_ok=True)
        return pipeline


def registered_pipeline(module_dir: Path) -> str:
    try:
        data = json.loads((_logs_root(module_dir) / "active.json").read_text(encoding="utf-8"))
        return _valid(str(data.get("pipeline_id") or ""))
    except (OSError, ValueError, TypeError):
        return ""


def indexed_active_pipeline(module_dir: Path) -> str:
    path = module_dir / "flow_index.yaml"
    if not path.is_file():
        return ""
    data = _read_projection(path, {})
    pipeline_id = data.get("active_pipeline_id") or ""
    if pipeline_id and any(row.get("pipeline_id") == pipeline_id for row in data.get("pipelines", [])):
        return _valid(pipeline_id)
    return ""


def _rework_events(module_dir: Path) -> list[dict]:
    root = _logs_root(module_dir)
    result = []
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        if not folder.is_dir() or not SAFE_ID.fullmatch(folder.name):
            continue
        if not (folder / "events.jsonl").exists():
            continue
        rows, errors = read_events(module_dir, folder.name)
        if errors:
            raise ValueError("日志存在损坏：%s" % folder.name)
        result.extend(row["legacy_record"] for row in rows if row.get("event") in ("repair.recorded", "repair.legacy")
                      and isinstance(row.get("legacy_record"), dict))
    return sorted(result, key=lambda item: item.get("_flow_rework_order", 0))


def _write_rework_projection(path: Path, rows: list[dict]) -> None:
    temporary = path.with_name(path.name + "." + new_id() + ".tmp")
    try:
        temporary.write_text("".join(valid_unicode(json.dumps(row, ensure_ascii=False)) + "\n" for row in rows), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def append_rework(module_dir: Path, record: dict, *, limit: int | None = None,
                  across_runs: bool = False, context: dict | None = None) -> None:
    """统一事件为权威；旧返工文件只做兼容投影。

    limit 判定与 append 在同一把 .rework.lock 内完成，避免并发下先统计后写入的 TOCTOU。
    across_runs=True 时按 stage+owner 跨运行累计 gate 轮次；默认仍按 stage+run_id+owner。
    """
    path = module_dir / "runtime" / "rework_events.jsonl"
    names = {"1": "brief", "2": "contract", "3": "blueprint", "4": "land-source", "5": "replay-table", "6": "accept-build",
             "arch": "contract", "design": "blueprint", "code": "land-source", "test-rule": "replay-table"}
    stage = names.get(str(record.get("stage") or ""), str(record.get("stage") or ""))
    run_id = str(record.get("run_id") or "")
    with locked(path.parent / ".rework.lock"):
        if not registered_pipeline(module_dir):
            count = 0
            if path.is_file():
                for line in path.read_text(encoding="utf-8").splitlines():
                    try:
                        old = json.loads(line)
                    except ValueError as exc:
                        raise ValueError("返工记录存在无效 JSON") from exc
                    if record.get("event_id") and old.get("event_id") == record["event_id"]:
                        if redact(old) != redact(record):
                            raise ValueError("返工事件 ID 已被不同记录使用")
                        return
                    if (str(old.get("stage") or "") == str(record.get("stage") or "")
                            and (across_runs or old.get("run_id") == record.get("run_id"))
                            and old.get("kind") == "gate" and old.get("owner") == record.get("owner")):
                        count += 1
            if limit is not None and (limit < 0 or count >= limit):
                raise ValueError("复检轮次已达上限：%s/%s" % (count, limit))
            with path.open("a", encoding="utf-8") as fh:
                fh.write(valid_unicode(json.dumps(record, ensure_ascii=False)) + "\n")
            return
        marker = _logs_root(module_dir) / "rework-migrated.json"
        if not marker.is_file():
            marker.parent.mkdir(parents=True, exist_ok=True)
            legacy = []
            if path.is_file():
                for line in path.read_text(encoding="utf-8").splitlines():
                    try:
                        row = json.loads(line)
                        if not isinstance(row, dict):
                            raise ValueError("事件不是对象")
                        legacy.append(row)
                    except ValueError as exc:
                        raise ValueError("返工记录存在无效 JSON") from exc
            existing = _rework_events(module_dir)
            if existing and legacy:
                expected = [json.dumps(redact(row), ensure_ascii=False, sort_keys=True) for row in existing]
                actual = [json.dumps(redact(row), ensure_ascii=False, sort_keys=True) for row in legacy]
                if actual != expected:
                    raise ValueError("返工迁移中断，兼容文件与事件不一致")
                legacy = []
            for index, row in enumerate(legacy):
                event_id = "legacy_" + hashlib.sha256((str(index) + json.dumps(row, ensure_ascii=True, sort_keys=True)).encode("utf-8")).hexdigest()[:32]
                emit(module_dir, "unassociated", {"event_id": event_id, "event": "repair.legacy", "legacy_record": row, "capture_status": "partial"})
            marker.write_text(json.dumps({"version": 1, "count": len(legacy)}) + "\n", encoding="utf-8")
        rows = _rework_events(module_dir)
        for old in rows:
            if record.get("event_id") and old.get("event_id") == record["event_id"]:
                prior = {key: value for key, value in old.items() if key != "_flow_rework_order"}
                if prior != redact(record):
                    raise ValueError("返工事件 ID 已被不同记录使用")
                _write_rework_projection(path, rows)
                return
        count = sum(1 for old in rows if str(old.get("stage") or "") == str(record.get("stage") or "")
                    and (across_runs or old.get("run_id") == record.get("run_id")) and old.get("kind") == "gate"
                    and old.get("owner") == record.get("owner"))
        if limit is not None and (limit < 0 or count >= limit):
            _write_rework_projection(path, rows)
            raise ValueError("复检轮次已达上限：%s/%s" % (count, limit))
        context = context or stage_context(module_dir, stage)
        pipeline = pipeline_for_stage_run(module_dir, stage, run_id) if run_id else (context.get("pipeline_id") or registered_pipeline(module_dir))
        pipeline = pipeline or "unassociated"
        stored = dict(record)
        stored["_flow_rework_order"] = max((int(row.get("_flow_rework_order") or 0) for row in rows), default=0) + 1
        event = dict(record)
        event.update(event="repair.recorded", stage=stage,
                     stage_run_id=run_id or context.get("stage_run_id") or None,
                     task_id=record.get("task_id") or context.get("task_id"),
                     repair_id=record.get("repair_id") or context.get("repair_id"),
                     legacy_record=stored, capture_status="partial")
        emit(module_dir, pipeline, event)
        _write_rework_projection(path, _rework_events(module_dir))


def snapshot_files(paths: list[Path]) -> list[dict]:
    result = []
    for path in paths:
        item = {"path": str(path)}
        try:
            item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            item["sha256"] = None
        result.append(item)
    return result


def collect_stage_lineage(module_dir: Path, pipeline_id: str, stage: str, lane: str, *, previous=None) -> tuple[dict, dict]:
    """快照只代表开工时可见输入；来源仅按交卷文件路径和哈希匹配。"""
    from stage_snapshot import snapshot
    rows, errors = read_events(module_dir, pipeline_id)
    if errors:
        raise ValueError("日志存在损坏：" + "; ".join(errors))
    views = ("server", "client") if lane == "both" else (lane,)
    files = {}
    for view in views:
        for entry in snapshot(module_dir, stage, view)["inputs"]["files"]:
            key = (entry["path"], entry["sha256"])
            item = files.setdefault(key, {**entry, "consumer_lanes": []})
            item["consumer_lanes"].append(view)
    for key, item in files.items():
        raw = Path(item["path"])
        path = raw if raw.is_absolute() else module_dir / raw
        try:
            item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            item["sha256"] = None
    # 同一路径和摘要若属于多个已完成阶段运行，不按时间猜测。
    producers = {}
    stage_order = {name: index for index, name in enumerate(("brief", "contract", "blueprint", "land-source", "replay-table", "accept-build"))}
    starts = {r.get("stage_run_id"): r for r in rows if r.get("event") == "stage.started" and r.get("stage_run_id")}
    for row in rows:
        if row.get("event") != "stage.marked" or row.get("status") != "passed":
            continue
        origin = starts.get(row.get("stage_run_id"))
        if not origin or origin.get("stage") != row.get("stage"):
            continue
        if row.get("stage") not in stage_order or stage not in stage_order or stage_order[row["stage"]] >= stage_order[stage]:
            continue
        lane_snapshots = row.get("lane_snapshots") or {}
        snapshots = [(side, (snap or {}).get("artifacts") or {}) for side, snap in lane_snapshots.items()]
        if not snapshots:
            snapshots = [(row.get("lane"), row.get("artifacts_snapshot") or {})]
        for source_lane, snap in snapshots:
            for entry in snap.get("files", []):
                if not isinstance(entry, dict):
                    continue
                entry_path = str(entry.get("path") or "").replace("\\", "/")
                # 阶段快照可能把输入也列为产物；仅将该阶段目录内文件视为来源候选。
                if not entry_path.startswith(str(row.get("stage")) + "/"):
                    continue
                key = (entry.get("path"), entry.get("sha256"))
                producers.setdefault(key, set()).add((row.get("stage"), row.get("stage_run_id"), source_lane))
    imported = {}
    for upstream, order in stage_order.items():
        if stage not in stage_order or order >= stage_order[stage]:
            continue
        path = module_dir / upstream / "generation_record.yaml"
        if not path.is_file():
            continue
        data = _read_projection(path, {})
        if data.get("stage") != upstream:
            raise ValueError("生成记录阶段不匹配：%s" % path)
        for run in data.get("runs", []):
            if run.get("pipeline_id") == pipeline_id or run.get("status") != "passed":
                continue
            for entry in run.get("artifacts", []):
                if isinstance(entry, dict) and str(entry.get("path") or "").replace("\\", "/").startswith(upstream + "/"):
                    key = (entry.get("path"), entry.get("sha256"))
                    imported.setdefault(key, set()).add((upstream, run.get("stage_run_id"), run.get("lane"), run.get("pipeline_id")))
    for key, item in files.items():
        matches = {p for p in producers.get(key, set()) if p[0] and p[1]
                   and (p[2] not in ("client", "server") or p[2] in item["consumer_lanes"])}
        if len(matches) == 1:
            item["source_stage"], item["stage_run_id"], item["source_lane"] = next(iter(matches))
        else:
            item.update(source_stage="unknown", stage_run_id="unknown", source_lane="unknown")
            external = {p for p in imported.get(key, set()) if p[1] and p[3]
                        and (p[2] not in ("client", "server") or p[2] in item["consumer_lanes"])}
            if not matches and len(external) == 1:
                item["source_stage"], item["stage_run_id"], item["source_lane"], item["source_pipeline_id"] = next(iter(external))
                item["source_status"] = "matched"
            elif not matches and not external:
                old = {p for (path, digest), origins in imported.items() if path == item["path"] and digest != item["sha256"]
                       for p in origins if p[2] not in ("client", "server") or p[2] in item["consumer_lanes"]}
                if len(old) == 1:
                    item["source_status"] = "content_changed"
    prior = {}
    ambiguous = []
    previous = previous or {}
    for view in views:
        matches = [r for r in rows if r.get("event") == "stage.started" and r.get("stage") == stage
                   and r.get("lane") in (view, "both") and r.get("stage_run_id")]
        ids = {row["stage_run_id"] for row in matches}
        chosen = previous.get(view)
        if chosen in ids:
            prior[view] = chosen
        elif len(ids) == 1:
            prior[view] = next(iter(ids))
        elif ids:
            ambiguous.append(view)
    return {"files": sorted(files.values(), key=lambda x: (x["path"], x["sha256"])),
            "rerun_unknown_lanes": ambiguous,
            "scope": "阶段启动时已存在的输入快照，实际读取仍以工具事件为准"}, prior


def start_stage(module_dir: Path, pipeline_id: str, stage: str, lane: str, *,
                inputs=None, rerun_of="", rerun_by_lane=None, stage_run_id="") -> str:
    if not SAFE_ID.fullmatch(stage or "") or lane not in ("shared", "server", "client", "both"):
        raise ValueError("阶段或端别无效")
    sid = _valid(stage_run_id) if stage_run_id else new_pipeline_id()
    event = {"event": "stage.started", "stage_run_id": sid, "stage": stage, "lane": lane,
             "status": "running", "inputs": inputs if inputs is not None else "unknown"}
    if rerun_of:
        event["rerun_of"] = _valid(rerun_of)
    if rerun_by_lane:
        event["rerun_by_lane"] = {key: _valid(value) for key, value in rerun_by_lane.items()}
    _write_stage_identity(module_dir, pipeline_id, sid, stage, lane)
    safe_emit(module_dir, pipeline_id, event)
    return sid


def _stage_identity_path(module_dir: Path, pipeline_id: str, stage_run_id: str) -> Path:
    return log_dir(module_dir, pipeline_id) / ".stages" / (_valid(stage_run_id) + ".json")


def _write_stage_identity(module_dir: Path, pipeline_id: str, stage_run_id: str, stage: str, lane: str) -> None:
    """阶段身份单独落一个文件。检测核对身份时只读它，不回放事件流，也不扫观测目录。"""
    path = _stage_identity_path(module_dir, pipeline_id, stage_run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"pipeline_id": pipeline_id, "stage_run_id": stage_run_id,
                                "stage": stage, "lane": lane}, ensure_ascii=False), encoding="utf-8")


def _read_stage_identity(module_dir: Path, pipeline_id: str, stage_run_id: str) -> dict | None:
    try:
        data = json.loads(_stage_identity_path(module_dir, pipeline_id, stage_run_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("stage_run_id") != stage_run_id or data.get("pipeline_id") != pipeline_id:
        return None
    if not SAFE_ID.fullmatch(str(data.get("stage") or "")) or data.get("lane") not in ("shared", "server", "client", "both"):
        return None
    return data


def _write_yaml_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + new_id() + ".tmp")
    try:
        temporary.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _read_projection(path: Path, empty: dict) -> dict:
    if not path.exists():
        return empty
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("生成记录格式无效：%s" % path)
    return data


def _write_stage_log_index(module_dir: Path, pipeline_id: str, stage: str, stage_run_id: str, name: str,
                           rows: list | None = None, errors: list | None = None) -> None:
    if rows is None:
        rows, errors = read_combined_events(module_dir, pipeline_id, stage_run_id=stage_run_id)
    data = summarize(module_dir, pipeline_id, rows=rows, errors=errors)
    if data["errors"]:
        raise ValueError("日志存在损坏：" + "; ".join(data["errors"]))
    root = log_dir(module_dir, pipeline_id)
    folder = root / stage / stage_run_id
    folder.mkdir(parents=True, exist_ok=True)
    paths = {}
    sessions = {}
    waves = {}
    for row in rows:
        if (row.get("event") != "workflow.agent" or row.get("stage_run_id") != stage_run_id
                or not row.get("session_id") or not row.get("workflow_phase") or not row.get("workflow_run_id")):
            continue
        phase = str(row["workflow_phase"])
        key = (str(row["workflow_run_id"]), phase)
        waves.setdefault(key, []).append(row)
    session_waves = {}
    for row in rows:
        if row.get("stage_run_id") == stage_run_id and row.get("event") == "task.session" and row.get("session_id") and row.get("wave_id"):
            if SAFE_ID.fullmatch(str(row["wave_id"])):
                session_waves.setdefault(row["session_id"], set()).add(row["wave_id"])
    for (run_id, phase), agents in waves.items():
        start = min((row.get("workflow_started_at_ms") for row in agents
                     if isinstance(row.get("workflow_started_at_ms"), int) and row["workflow_started_at_ms"] > 0), default=None)
        if not start:
            continue
        ident = hashlib.sha256((run_id + "\0" + phase).encode()).hexdigest()[:16]
        wave = "%s_%s" % (start, ident)
        for row in agents:
            session_waves.setdefault(row["session_id"], set()).add(wave)
    for row in rows:
        if row.get("stage_run_id") != stage_run_id or not row.get("session_id"):
            continue
        sessions.setdefault(row["session_id"], []).append(row)
    for session, events in sessions.items():
        if not SAFE_ID.fullmatch(session):
            continue
        first = next((row.get("time") for row in events if row.get("time")), "")
        stamp = re.sub(r"\D", "", first) or "unknown"
        names = {row.get("agent_name") for row in events if row.get("agent_name")}
        agent = next(iter(names)) if len(names) == 1 else "unknown"
        agent = re.sub(r"[^A-Za-z0-9_-]", "_", str(agent))[:64] or "unknown"
        candidates = session_waves.get(session, set())
        wave = next(iter(candidates)) if len(candidates) == 1 else "unassigned"
        target = folder / wave / "agents" / agent / (stamp + "_" + session + ".log")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.parent / ("." + new_id()[:12] + ".tmp")
        try:
            temporary.write_text("".join(valid_unicode(json.dumps(row, ensure_ascii=False)) + "\n" for row in events), encoding="utf-8")
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        for row in events:
            if row.get("task_id"):
                paths.setdefault(row["task_id"], []).append(target.relative_to(folder).as_posix())
    explicit_waves = {row.get("wave_id"): row for row in rows if row.get("event") == "wave.started"
                      and row.get("stage_run_id") == stage_run_id and SAFE_ID.fullmatch(str(row.get("wave_id") or ""))}
    for wave, origin in explicit_waves.items():
        wave_dir = folder / wave
        wave_dir.mkdir(parents=True, exist_ok=True)
        entries = [row for row in rows if row.get("event") == "task.session" and row.get("stage_run_id") == stage_run_id and row.get("wave_id") == wave]
        lines = ["# 波次索引", "", "- 波次：%s" % str(origin.get("name") or wave).replace("\n", " "), "", "| 任务 | 会话 | 类型 | 日志 |", "| --- | --- | --- | --- |"]
        for row in entries:
            links = [p for p in paths.get(row.get("task_id"), []) if p.startswith(wave + "/")]
            link = " ".join("[日志](%s)" % p[len(wave) + 1:].replace(" ", "%20") for p in dict.fromkeys(links)) or "—"
            values = (row.get("task_id"), row.get("session_id"), row.get("requested_agent_type"))
            cells = [str(value or "—").replace("|", "\\|").replace("\n", " ") for value in values]
            lines.append("| %s | %s | %s | %s |" % (*cells, link))
        temporary = wave_dir / ("." + new_id()[:12] + ".tmp")
        try:
            temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
            os.replace(temporary, wave_dir / "index.md")
        finally:
            temporary.unlink(missing_ok=True)
    for (run_id, phase), agents in waves.items():
        group = {next(iter(session_waves.get(row.get("session_id"), set())), "") for row in agents}
        group.discard("")
        if len(group) != 1:
            continue
        wave = next(iter(group))
        wave_dir = folder / wave
        wave_dir.mkdir(parents=True, exist_ok=True)
        lines = ["# 波次索引", "", "- Workflow：`%s`" % run_id, "- 波次：%s" % phase, "", "| Agent | 会话 | 任务 | 状态 | 日志 |", "| --- | --- | --- | --- | --- |"]
        for row in agents:
            links = [p for p in paths.get(row.get("task_id"), []) if p.startswith(wave + "/")]
            link = " ".join("[日志](%s)" % p[len(wave) + 1:].replace(" ", "%20") for p in dict.fromkeys(links)) or "—"
            values = (row.get("name"), row.get("session_id"), row.get("task_id"), row.get("status"))
            cells = [str(value or "—").replace("|", "\\|").replace("\n", " ") for value in values]
            lines.append("| %s | %s | %s | %s | %s |" % (*cells, link))
        index = wave_dir / "index.md"
        temporary = wave_dir / ("index." + new_id() + ".tmp")
        try:
            temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
            os.replace(temporary, index)
        finally:
            temporary.unlink(missing_ok=True)
    for row in rows:
        if row.get("stage_run_id") == stage_run_id and row.get("event") == "output.part":
            path = row.get("output_path", "")
            prefix = stage + "/" + stage_run_id + "/"
            if row.get("output_format") == "stage-lines-v1":
                paths.setdefault(row.get("task_id"), []).append("../../" + path)
            elif path.startswith(prefix):
                paths.setdefault(row.get("task_id"), []).append(path[len(prefix):])
    def cell(value):
        return str(value or "—").replace("|", "\\|").replace("\n", " ").replace("\r", " ")
    lines = ["# 阶段日志 " + name, "", "工具结果表示工具调用状态，业务结果以日志内容为准。", "", "| 时间 | 端 | 调用方任务 | 任务 ID | Agent | 操作 | 工具结果 | 输出 |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for task in data["tasks"].values():
        if task.get("stage_run_id") != stage_run_id:
            continue
        request = task.get("request") or {}
        label = task.get("name") or request.get("command") or request.get("filePath") or task.get("tool") or task.get("runner")
        links = " ".join("[日志](%s)" % path.replace(" ", "%20") for path in dict.fromkeys(paths.get(task.get("task_id"), [])))
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            cell(task.get("time")), cell(task.get("lane")), cell(task.get("parent_task_id")),
            cell(task.get("task_id")), cell(task.get("child_agent_name") or task.get("agent_name")),
            cell(label), cell(task.get("status")), links or "—"))
    path = folder / "index.md"
    temporary = folder / ("index." + new_id() + ".tmp")
    try:
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _stage_index_lock(module_dir: Path, pipeline_id: str, stage_run_id: str, timeout: float | None = 60):
    """阶段索引会整份重写会话日志。timeout 为 0 时锁被占用立刻返回，不把让路当成失败。"""
    return locked(_internal_dir(log_dir(module_dir, pipeline_id)) / (".stage-index-" + stage_run_id + ".lock"), timeout=timeout)


def _stage_from_run_record(module_dir: Path, stage_run_id: str) -> str:
    """事件流里还没有 stage.started 时，用本模块已写下的阶段运行记录。"""
    runs = module_dir / "runtime" / "stage_runs"
    if not runs.is_dir():
        return ""
    for path in runs.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        stage = str(data.get("stage") or "")
        if data.get("run_id") == stage_run_id and SAFE_ID.fullmatch(stage):
            return stage
    return ""


def _stage_named_by_run(rows: list[dict], stage_run_id: str, module_dir: Path | None = None) -> str:
    """阶段开始记录优先。开始行还没落盘时，用同一运行里唯一阶段，或阶段运行记录。"""
    start = next((row for row in rows if row.get("event") == "stage.started"
                  and row.get("stage_run_id") == stage_run_id), None)
    if start and SAFE_ID.fullmatch(str(start.get("stage") or "")):
        return start["stage"]
    if module_dir is not None:
        recorded = _stage_from_run_record(module_dir, stage_run_id)
        if recorded:
            return recorded
    named = {str(row.get("stage") or "") for row in rows
             if row.get("stage_run_id") == stage_run_id and SAFE_ID.fullmatch(str(row.get("stage") or ""))}
    if len(named) == 1:
        return next(iter(named))
    return ""


def _latest_named_stage(rows: list[dict], stage_run_id: str) -> str:
    """同一运行号上的事件阶段不一致时，用最后一条已经落盘的阶段，不把索引刷新当成失败。"""
    known = ("brief", "contract", "blueprint", "land-source", "replay-table", "accept-build")
    for row in reversed(rows):
        if row.get("stage_run_id") != stage_run_id:
            continue
        stage = str(row.get("stage") or "")
        if stage in known:
            return stage
    return ""


def _workspace_for_module(module_dir: Path) -> Path:
    module = module_dir.resolve()
    if module.parent.name == "run":
        return module.parent.parent
    env = os.environ.get("XC_WORKSPACE", "").strip()
    return Path(env).expanduser().resolve() if env else module


def _stage_window_ms(module_dir: Path, stage_run_id: str) -> tuple[int | None, int | None]:
    starts = module_dir / "runtime" / "stage_runs"
    if starts.is_dir():
        for path in starts.glob("*.start.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if str(data.get("run_id") or "") != stage_run_id:
                continue
            started = data.get("started_at")
            if isinstance(started, (int, float)):
                return int(float(started) * 1000), None
    return None, None


def sync_dsh_tasks(module_dir: Path, pipeline_id: str, stage_run_id: str) -> int:
    """把本阶段时间窗内的 DSH 会话补成 task.started / task.finished，供阶段索引列出。"""
    try:
        from dsh_sessions import list_workspace_sessions
    except ImportError:
        return 0
    identity = _read_stage_identity(module_dir, pipeline_id, stage_run_id) or {}
    stage = str(identity.get("stage") or "")
    lane = str(identity.get("lane") or "shared")
    if not stage:
        return 0
    start_ms, end_ms = _stage_window_ms(module_dir, stage_run_id)
    if start_ms is None:
        return 0
    sessions = list_workspace_sessions(_workspace_for_module(module_dir), start_ms=start_ms, end_ms=end_ms)
    if not sessions:
        return 0
    try:
        rows, _errors = read_combined_events(module_dir, pipeline_id, stage_run_id=stage_run_id)
    except (OSError, ValueError):
        rows = []
    seen = {str(row.get("session_id") or row.get("task_id") or "")
            for row in rows if row.get("event") == "task.started"}
    written = 0
    parent = next((row["session_id"] for row in sessions if not row.get("is_child")), "")
    for row in sessions:
        session_id = row["session_id"]
        if session_id in seen:
            continue
        name = str(row.get("agent_name") or session_id)
        duration = None
        if isinstance(row.get("llm_ms"), (int, float)) or isinstance(row.get("tool_ms"), (int, float)):
            duration = int(row.get("llm_ms") or 0) + int(row.get("tool_ms") or 0)
        status = "unknown" if row.get("open_step") else "passed"
        events = [
            {"event": "task.started", "stage_run_id": stage_run_id, "task_id": session_id,
             "parent_task_id": parent if row.get("is_child") and parent else None,
             "stage": stage, "lane": lane, "runner": "dsh", "name": name,
             "session_id": session_id, "agent_name": name, "status": "running"},
            {"event": "agent.observed", "stage_run_id": stage_run_id, "task_id": session_id,
             "session_id": session_id, "agent_name": name, "stage": stage, "lane": lane},
            {"event": "task.finished", "stage_run_id": stage_run_id, "task_id": session_id,
             "session_id": session_id, "status": status, "duration_ms": duration,
             "message": name},
        ]
        try:
            emit_many(module_dir, pipeline_id, events, timeout=0.5)
            written += 1
        except (OSError, ValueError, TimeoutError):
            continue
    return written


def refresh_stage_log_index(module_dir: Path, pipeline_id: str, stage_run_id: str, stage_hint: str = "") -> Path | None:
    """只刷新已登记阶段的可读日志，不改阶段状态。没有阶段名时跳过，不报失败。

    先占阶段索引锁再读事件。另一路刷新正占着锁时立刻返回已有索引路径，
    不读观测文件，也不把让路当成失败。
    """
    _valid(stage_run_id)
    known = ("brief", "contract", "blueprint", "land-source", "replay-table", "accept-build")
    recorded = _stage_from_run_record(module_dir, stage_run_id)
    fallback = recorded if recorded in known else (stage_hint if stage_hint in known else "")
    fallback_path = (log_dir(module_dir, pipeline_id) / fallback / stage_run_id / "index.md") if fallback else None
    holder = _stage_index_lock(module_dir, pipeline_id, stage_run_id, timeout=0)
    try:
        holder.__enter__()
    except TimeoutError:
        return fallback_path
    try:
        sync_dsh_tasks(module_dir, pipeline_id, stage_run_id)
        rows, errors = read_combined_events(module_dir, pipeline_id, stage_run_id=stage_run_id)
        if errors:
            raise ValueError("日志存在损坏：" + "; ".join(errors))
        stage = _stage_named_by_run(rows, stage_run_id, module_dir)
        if stage_hint in known and not stage:
            stage = stage_hint
        if not stage:
            stage = _latest_named_stage(rows, stage_run_id)
        if not stage:
            return None
        _write_stage_log_index(module_dir, pipeline_id, stage, stage_run_id, stage, rows=rows, errors=errors)
        return log_dir(module_dir, pipeline_id) / stage / stage_run_id / "index.md"
    finally:
        holder.__exit__(None, None, None)


def project_stage(module_dir: Path, pipeline_id: str, stage_run_id: str) -> None:
    """将已登记事实投影为可读索引和可随阶段复制的记录。"""
    _valid(pipeline_id)
    _valid(stage_run_id)
    sync_dsh_tasks(module_dir, pipeline_id, stage_run_id)
    rows, errors = read_events(module_dir, pipeline_id)
    if errors:
        raise ValueError("日志存在损坏：" + "; ".join(errors))
    start = next((row for row in rows if row.get("event") == "stage.started" and row.get("stage_run_id") == stage_run_id), None)
    stage_names = ("brief", "contract", "blueprint", "land-source", "replay-table", "accept-build")
    if not start or start.get("stage") not in stage_names:
        raise ValueError("阶段开始记录不存在或阶段未知")
    stage = start["stage"]
    latest = next((row for row in reversed(rows) if row.get("stage_run_id") == stage_run_id and row.get("event") in ("stage.marked", "stage.failed")), None)
    index_path = module_dir / "flow_index.yaml"
    record_path = module_dir / stage / "generation_record.yaml"
    with locked(_logs_root(module_dir) / ".projection.lock", timeout=0.5):
        index = _read_projection(index_path, {"version": 1, "pipelines": []})
        pipelines = index["pipelines"]
        pipeline = next((item for item in pipelines if item["pipeline_id"] == pipeline_id), None)
        if pipeline is None:
            used = [int(match.group(1)) for item in pipelines
                    if (match := re.fullmatch(r"main_(\d+)", str(item.get("name") or "")))]
            pipeline = {"name": "main_%03d" % (max(used, default=0) + 1), "pipeline_id": pipeline_id, "stages": []}
            pipelines.append(pipeline)
        stages = pipeline["stages"]
        record = next((item for item in stages if item["stage_run_id"] == stage_run_id), None)
        if record is None:
            number = sum(1 for item in stages if item.get("stage") == stage) + 1
            record = {"name": "%s_%02d" % (stage, number), "stage_run_id": stage_run_id}
            stages.append(record)
        old_log = log_dir(module_dir, pipeline_id) / (record["name"] + ".log")
        log_path = (old_log if old_log.is_file() else log_dir(module_dir, pipeline_id) / stage / stage_run_id / "index.md")
        record.update(stage=stage, lane=start.get("lane"), started_at=start.get("time"),
                      status=latest.get("status") if latest else "running",
                      logs=Path(os.path.relpath(log_path, module_dir)).as_posix())
        current = pipeline.setdefault("latest", {})
        for side in (("server", "client") if start.get("lane") == "both" else (start.get("lane"),)):
            key = "%s:%s" % (stage, side)
            old = current.get(key)
            previous = next((item for item in stages if item["stage_run_id"] == old), None)
            if previous is None or (record.get("started_at") or "") >= (previous.get("started_at") or ""):
                current[key] = stage_run_id
        index["active_pipeline_id"] = registered_pipeline(module_dir)
        stage_data = _read_projection(record_path, {"version": 1, "stage": stage, "runs": []})
        if stage_data.get("stage") != stage:
            raise ValueError("生成记录阶段不匹配：%s" % record_path)
        runs = stage_data["runs"]
        run = next((item for item in runs if item.get("pipeline_id") == pipeline_id and item.get("stage_run_id") == stage_run_id), None)
        if run is None:
            run = {"pipeline_id": pipeline_id, "stage_run_id": stage_run_id}
            runs.append(run)
        run.update(pipeline_name=pipeline["name"], name=record["name"], lane=start.get("lane"),
                   started_at=start.get("time"), status=record["status"], inputs=start.get("inputs"),
                   artifacts=(latest.get("artifacts_snapshot") or {}).get("files", []) if latest else [])
        if start.get("rerun_of"):
            run["rerun_of"] = start["rerun_of"]
        _write_yaml_atomic(record_path, stage_data)
        _write_yaml_atomic(index_path, index)
        with _stage_index_lock(module_dir, pipeline_id, stage_run_id):
            _write_stage_log_index(module_dir, pipeline_id, stage, stage_run_id, record["name"])


def rebuild_index(module_dir: Path) -> int:
    """按已有事件补建索引，不推断缺失事件或覆盖迁入的阶段记录。"""
    candidates = []
    root = _logs_root(module_dir)
    for folder in root.iterdir() if root.is_dir() else []:
        if not folder.is_dir() or not SAFE_ID.fullmatch(folder.name):
            continue
        rows, errors = read_events(module_dir, folder.name, allow_missing=True)
        if errors:
            raise ValueError("日志存在损坏：%s %s" % (folder.name, "; ".join(errors)))
        candidates.extend((row.get("time") or "", folder.name, row["stage_run_id"]) for row in rows
                          if row.get("event") == "stage.started" and row.get("stage_run_id"))
    for _, pipeline_id, stage_run_id in sorted(candidates):
        project_stage(module_dir, pipeline_id, stage_run_id)
        rebuild_legacy_stage_log(module_dir, pipeline_id, stage_run_id)
    index = _read_projection(module_dir / "flow_index.yaml", {"version": 1, "pipelines": []})
    for pipeline in index.get("pipelines", []):
        pipeline_id = pipeline.get("pipeline_id")
        if not pipeline_id or not (log_dir(module_dir, pipeline_id) / "events.jsonl").is_file():
            continue
        for stage in pipeline.get("stages", []):
            if stage.get("stage_run_id"):
                rebuild_legacy_stage_log(module_dir, pipeline_id, stage["stage_run_id"])
    return len(candidates)


def stage_context(module_dir: Path, stage: str, lane: str = "") -> dict:
    """只读取端别明确的阶段运行记录。"""
    runs = module_dir / "runtime" / "stage_runs"
    if not lane and stage in ("blueprint", "land-source") and (runs / (stage + ".client.start.json")).is_file():
        return {}
    names = ([stage + ".client.start.json", stage + ".start.json"] if lane == "client" and stage in ("blueprint", "land-source")
             else [stage + ".start.json"])
    for name in names:
        try:
            record = json.loads((runs / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if lane and record.get("lane") not in (lane, "both"):
            continue
        if not record.get("pipeline_id") or not record.get("run_id"):
            continue
        return {"pipeline_id": record["pipeline_id"], "stage_run_id": record["run_id"],
                "stage": stage, "lane": lane or record.get("lane") or "shared"}
    return {}


def record_gate(module_dir: Path, stage: str, lane: str, status: str, checks: list[dict], report: str) -> None:
    if not capture_enabled():
        return
    context = stage_context(module_dir, stage, lane if lane in ("server", "client") else "")
    if not context:
        return
    safe_emit(module_dir, context["pipeline_id"], {"event": "gate.finished", "stage": stage,
         "stage_run_id": context["stage_run_id"], "lane": lane, "status": status,
         "report": report, "checks": [{k: row.get(k) for k in ("id", "status", "exit", "report")}
                                       for row in checks], "capture_status": "partial"})


def start_task(module_dir: Path, pipeline_id: str, stage_run_id: str, lane: str,
               runner: str, name: str, parent_task_id="") -> str:
    stage = _read_stage_identity(module_dir, pipeline_id, stage_run_id)
    if stage is None:
        raise ValueError("阶段运行不存在")
    task = new_id()
    safe_emit(module_dir, pipeline_id, {"event": "task.started", "stage_run_id": _valid(stage_run_id),
        "task_id": task, "parent_task_id": _valid(parent_task_id) if parent_task_id else None,
        "stage": stage.get("stage"), "lane": lane, "runner": runner, "name": name, "status": "running"})
    return task


def finish_task(module_dir: Path, pipeline_id: str, stage_run_id: str, task_id: str,
                status: str, *, duration_ms=None, message="", extra=None) -> str:
    if status not in ("passed", "failed", "aborted", "unknown"):
        raise ValueError("任务状态无效")
    event = dict(extra or {})
    event.update(event="task.finished", stage_run_id=_valid(stage_run_id), task_id=_valid(task_id),
                 status=status, duration_ms=duration_ms, message=message)
    return emit_or_spool(module_dir, pipeline_id, event)


def summarize(module_dir: Path, pipeline_id: str, rows: list | None = None, errors: list | None = None) -> dict:
    if rows is None:
        rows, errors = read_combined_events(module_dir, pipeline_id)
    elif errors is None:
        errors = []
    stages, tasks, repairs, gaps = {}, {}, [], []
    workflow_sessions = {}
    session_agents = {}
    ambiguous_sessions = set()
    for row in rows:
        if row.get("event") == "agent.observed" and row.get("session_id") and row.get("agent_name"):
            session_agents.setdefault((row.get("stage_run_id"), row["session_id"]), set()).add(row["agent_name"])
        if row.get("event") != "workflow.agent" or not row.get("session_id") or not row.get("task_id"):
            continue
        key = (row.get("stage_run_id"), row["session_id"])
        if key in workflow_sessions and workflow_sessions[key] != row["task_id"]:
            ambiguous_sessions.add(key)
        else:
            workflow_sessions[key] = row["task_id"]
    for row in rows:
        sid, tid = row.get("stage_run_id"), row.get("task_id")
        if row.get("event") == "repair.recorded":
            repairs.append(row)
        if row.get("capture_status") in ("partial", "unavailable") or str(row.get("event", "")).endswith(".capture_gap"):
            gaps.append(row)
        if sid and str(row.get("event", "")).startswith("stage."):
            stage = stages.setdefault(sid, {})
            update = {k: v for k, v in row.items() if v is not None}
            if row.get("event") == "stage.marked":
                update["mark_status"] = update.pop("status", "unknown")
            stage.update(update)
        if tid and row.get("event") in ("task.started", "task.finished", "task.session", "workflow.agent", "tool.started", "tool.finished", "tool.result"):
            task = tasks.setdefault(tid, {})
            update = {k: v for k, v in row.items() if v is not None}
            if row.get("event") == "task.session":
                update["child_session_id"] = update.pop("session_id", None)
                update.pop("agent_name", None)
                update.pop("status", None)
            if update.get("status") == "unknown" and task.get("status") in ("passed", "failed", "aborted"):
                update.pop("status")
            task.update(update)
    for task in tasks.values():
        key = (task.get("stage_run_id"), task.get("session_id"))
        if key in workflow_sessions and key not in ambiguous_sessions and task.get("task_id") != workflow_sessions[key]:
            task["parent_task_id"] = workflow_sessions[key]
        child_key = (task.get("stage_run_id"), task.get("child_session_id"))
        observed = session_agents.get(child_key, set())
        if len(observed) == 1:
            task["child_agent_name"] = next(iter(observed))
        if task.get("event") == "workflow.agent":
            observed = session_agents.get(key, set())
            if len(observed) == 1:
                task["agent_name"] = next(iter(observed))
    try:
        pending_count = len(pending_events(module_dir, pipeline_id))
    except (OSError, ValueError, TypeError) as exc:
        pending_count = None
        errors.append("待恢复事件读取失败: %s" % exc)
    return {"pipeline_id": pipeline_id, "stages": stages, "tasks": tasks, "repairs": repairs, "capture_gaps": gaps,
            "pending_count": pending_count, "event_count": len(rows), "errors": errors}


def audit_links(module_dir: Path, pipeline_id: str) -> list[dict]:
    rows, errors = read_combined_events(module_dir, pipeline_id, allow_missing=True)
    if not rows:
        errors.append("事件流不存在或为空")
    findings = [{"code": "EVENT_STREAM_ERROR", "message": error} for error in errors]
    stages = {row.get("stage_run_id"): row for row in rows if row.get("event") == "stage.started" and row.get("stage_run_id")}
    tasks = {row.get("task_id") for row in rows if row.get("task_id") and row.get("event") in ("task.started", "tool.started", "workflow.agent")}
    events = {row.get("event_id") for row in rows}
    for item in stages.values():
        inputs = item.get("inputs")
        if isinstance(inputs, dict):
            for entry in inputs.get("files", []):
                source = entry.get("stage_run_id") if isinstance(entry, dict) else None
                external_pipeline = entry.get("source_pipeline_id") if isinstance(entry, dict) else None
                if source and source != "unknown" and source not in stages and not (external_pipeline and external_pipeline != pipeline_id):
                    findings.append({"code": "UPSTREAM_STAGE_MISSING", "event_id": item.get("event_id"), "stage_run_id": source})
    for row in rows:
        event, sid, tid = row.get("event", ""), row.get("stage_run_id"), row.get("task_id")
        if event.startswith("stage.") and not sid:
            findings.append({"code": "STAGE_ID_MISSING", "event_id": row.get("event_id")})
        if event in ("task.started", "task.finished", "script.started", "script.finished", "tool.started", "tool.finished", "tool.result", "workflow.agent") and not tid:
            findings.append({"code": "TASK_ID_MISSING", "event_id": row.get("event_id")})
        if event == "stage.started":
            reruns = set((row.get("rerun_by_lane") or {}).values())
            if row.get("rerun_of"):
                reruns.add(row["rerun_of"])
            for prior in reruns:
                if prior not in stages:
                    findings.append({"code": "RERUN_START_MISSING", "event_id": row.get("event_id"), "rerun_of": prior})
        if sid and sid not in stages:
            findings.append({"code": "STAGE_START_MISSING", "event_id": row.get("event_id"), "stage_run_id": sid})
        elif sid and row.get("stage") and row.get("stage") != stages[sid].get("stage"):
            findings.append({"code": "STAGE_MISMATCH", "event_id": row.get("event_id"), "stage_run_id": sid})
        if event in ("task.finished", "script.finished", "tool.finished", "tool.result") and tid and tid not in tasks:
            findings.append({"code": "TASK_START_MISSING", "event_id": row.get("event_id"), "task_id": tid})
        parent = row.get("parent_task_id")
        if parent and parent not in tasks:
            findings.append({"code": "PARENT_TASK_MISSING", "event_id": row.get("event_id"), "parent_task_id": parent})
        if event == "repair.recorded" and not row.get("repair_id"):
            findings.append({"code": "REPAIR_ID_MISSING", "event_id": row.get("event_id")})
        trigger = row.get("trigger_event_id")
        if trigger and trigger not in events:
            findings.append({"code": "TRIGGER_EVENT_MISSING", "event_id": row.get("event_id"), "trigger_event_id": trigger})
    try:
        for pending in pending_events(module_dir, pipeline_id):
            findings.append({"code": "EVENT_PENDING", "event_id": pending.get("event", {}).get("event_id")})
    except (OSError, ValueError, TypeError) as exc:
        findings.append({"code": "PENDING_READ_ERROR", "message": str(exc)})
    return findings


def summary_markdown(module_dir: Path, pipeline_id: str) -> str:
    data = summarize(module_dir, pipeline_id)
    def cell(value):
        return str(value if value is not None else "—").replace("|", "\\|").replace("\n", " ")
    lines = ["# 流程日志汇总", "", "- 流程：`%s`" % pipeline_id,
             "- 事件：%d" % data["event_count"], "- 待恢复事件：%s" % cell(data["pending_count"]), "", "## 阶段", "",
             "| 阶段 | 端 | 运行 ID | 状态 | 日志 |", "| --- | --- | --- | --- | --- |"]
    projection = _read_projection(module_dir / "flow_index.yaml", {"version": 1, "pipelines": []})
    registered = next((row for row in projection.get("pipelines", [])
                       if row.get("pipeline_id") == pipeline_id), {})
    stage_records = {row.get("stage_run_id"): row for row in registered.get("stages", [])}
    for sid, row in data["stages"].items():
        entry = stage_records.get(sid) or {}
        links = []
        if entry.get("name") and (log_dir(module_dir, pipeline_id) / (str(entry["name"]) + ".log")).is_file():
            name = _valid(str(entry["name"])) + ".log"
            links.append("[%s](%s)" % (name, name))
        stage = row.get("stage")
        if stage and (log_dir(module_dir, pipeline_id) / stage / sid / "index.md").is_file():
            links.append("[任务索引](%s/%s/index.md)" % (_valid(stage), _valid(sid)))
        lines.append("| %s | %s | %s | %s | %s |" % (cell(stage), cell(row.get("lane")), cell(sid),
                                                       cell(row.get("status")), " ".join(links) or "—"))
    lines += ["", "## 任务", "", "| 名称 | Agent | 子 Agent | 请求类型 | 会话 | 任务 ID | 阶段 | 端 | 状态 | 耗时(ms) |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for row in data["tasks"].values():
        values = (row.get("name") or row.get("task_label"), row.get("agent_name"), row.get("child_agent_name"),
                  row.get("requested_agent_type"), row.get("child_session_id") or row.get("session_id"),
                  row.get("task_id"), row.get("stage"), row.get("lane"), row.get("status"), row.get("duration_ms"))
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % tuple(cell(value) for value in values))
    lines += ["", "## 修复", ""]
    lines += ["- %s：%s" % (cell(row.get("name")), cell(row.get("detail"))) for row in data["repairs"]] or ["- 无已记录修复"]
    lines += ["", "## 采集缺口", ""]
    lines += ["- %s" % cell(row.get("message") or row.get("event")) for row in data["capture_gaps"]] or ["- 无已记录缺口；未记录不代表全部采集"]
    lines += ["", "## 读取错误", ""]
    lines += ["- %s" % cell(error) for error in data["errors"]] or ["- 无"]
    return "\n".join(lines) + "\n"


def list_pipelines(module_dir: Path) -> list[dict]:
    root = _logs_root(module_dir)
    if not root.is_dir():
        return []
    listing = []
    for path in sorted(root.iterdir()):
        if not path.is_dir() or not SAFE_ID.fullmatch(path.name):
            continue
        try:
            listing.append(summarize(module_dir, path.name))
        except FileNotFoundError:
            listing.append({"pipeline_id": path.name, "event_count": 0, "pending_count": len(pending_events(module_dir, path.name)),
                            "stages": {}, "tasks": {}, "repairs": [], "capture_gaps": [], "errors": ["事件流不存在"]})
    return listing


def pipeline_for_stage_run(module_dir: Path, stage: str, stage_run_id: str) -> str:
    _valid(stage_run_id)
    matches = []
    root = _logs_root(module_dir)
    for path in root.iterdir() if root.is_dir() else []:
        if not path.is_dir() or not SAFE_ID.fullmatch(path.name):
            continue
        rows, errors = read_events(module_dir, path.name)
        if errors:
            raise ValueError("日志存在损坏：%s" % path.name)
        if any(row.get("event") == "stage.started" and row.get("stage") == stage
               and row.get("stage_run_id") == stage_run_id for row in rows):
            matches.append(path.name)
    if len(matches) > 1:
        raise ValueError("阶段运行属于多个流程")
    return matches[0] if matches else ""


def import_workflow(module_dir: Path, pipeline_id: str, stage_run_id: str,
                    workflow_run_id: str, run: dict, journal: dict) -> None:
    """按明确 Workflow ID 接入可用元数据，不导入未经确认的 prompt/正文。"""
    _valid(workflow_run_id)
    _valid(stage_run_id)
    if run.get("runId") != workflow_run_id or journal.get("runId") != workflow_run_id:
        raise ValueError("Workflow 记录身份不一致")
    agents = run.get("agents") or []
    entries = journal.get("entries") or {}
    if not isinstance(agents, list) or not isinstance(entries, dict):
        raise ValueError("Workflow 记录格式无效")
    rows, errors = read_combined_events(module_dir, pipeline_id, stage_run_id=stage_run_id)
    if errors:
        raise ValueError("日志存在损坏：" + "; ".join(errors))
    links = [row for row in rows if row.get("event") == "workflow.started"
             and row.get("workflow_run_id") == workflow_run_id and row.get("stage_run_id") == stage_run_id]
    if len({row.get("task_id") for row in links}) > 1:
        raise ValueError("Workflow 父任务关联不唯一")
    link = links[-1] if links else {}
    stage_row = next((row for row in rows if row.get("event") == "stage.started"
                      and row.get("stage_run_id") == stage_run_id), {})
    if not stage_row:
        raise ValueError("Workflow 阶段运行不存在")
    events = []
    for agent in agents:
        if not isinstance(agent, dict) or not str(agent.get("id") or "").startswith(workflow_run_id + ":"):
            raise ValueError("Workflow 子任务身份无效")
        key = str(agent["id"])
        entry = entries.get(key) or {}
        if not isinstance(entry, dict):
            raise ValueError("Workflow journal 格式无效")
        identity = hashlib.sha256((workflow_run_id + "\0" + key).encode()).hexdigest()[:32]
        state = str(agent.get("status") or "unknown")
        attempt = agent.get("attempt") or entry.get("attempt")
        # 每个状态单独记账，重复读取相同状态幂等。
        eid = "wf_" + hashlib.sha256((identity + "\0" + state + "\0" + str(attempt or "")).encode()).hexdigest()[:32]
        events.append({"event_id": eid, "event": "workflow.agent",
             "stage_run_id": stage_run_id, "workflow_run_id": workflow_run_id,
             "task_id": "wf_" + identity, "parent_task_id": link.get("task_id"),
             "stage": link.get("stage") or stage_row.get("stage"),
             "lane": link.get("lane") or stage_row.get("lane"), "external_agent_id": key,
             "session_id": agent.get("sessionId") or entry.get("sessionId"),
             "name": agent.get("label") or entry.get("label"), "status": state,
             "workflow_phase": agent.get("phase") or entry.get("phase"),
             "workflow_started_at_ms": agent.get("startedAt") or entry.get("startedAt"),
             "attempt": attempt,
             "duration_ms": agent.get("durationMs") or entry.get("durationMs"),
             "capture_status": "partial"})
        for execution in entry.get("executions") or []:
            if not isinstance(execution, dict):
                continue
            execution_id = str(execution.get("executionId") or "")
            if not execution_id.startswith(key + ":"):
                continue
            attempt_id = "wfa_" + hashlib.sha256(execution_id.encode()).hexdigest()[:32]
            error = execution.get("error")
            events.append({"event_id": attempt_id, "event": "workflow.attempt",
                 "stage_run_id": stage_run_id, "workflow_run_id": workflow_run_id,
                 "task_id": "wf_" + identity, "parent_task_id": link.get("task_id"),
                 "stage": link.get("stage") or stage_row.get("stage"),
                 "lane": link.get("lane") or stage_row.get("lane"), "external_agent_id": key,
                 "execution_id": execution_id, "session_id": execution.get("sessionId"),
                 "name": agent.get("label") or entry.get("label"),
                 "status": execution.get("status") or "unknown", "attempt": execution.get("attempt"),
                 "started_at_ms": execution.get("startedAt"), "duration_ms": execution.get("durationMs"),
                 "error": redact(error[:2048]) if isinstance(error, str) else None,
                 "capture_status": "partial"})
    workflow_state = str(run.get("status") or "unknown")
    workflow_event_id = "wfr_" + hashlib.sha256((workflow_run_id + "\0" + workflow_state).encode()).hexdigest()[:32]
    events.append({"event_id": workflow_event_id, "event": "workflow.status",
         "workflow_run_id": workflow_run_id, "stage_run_id": stage_run_id,
         "task_id": link.get("task_id"), "stage": link.get("stage") or stage_row.get("stage"),
         "lane": link.get("lane") or stage_row.get("lane"), "status": workflow_state,
         "capture_status": "partial"})
    emit_many(module_dir, pipeline_id, events)


def sync_workflow(module_dir: Path, pipeline_id: str, workflow_run_id: str, workflow_root: Path) -> None:
    _valid(workflow_run_id)
    rows, errors = read_combined_events(module_dir, pipeline_id)
    if errors:
        raise ValueError("日志存在损坏：" + "; ".join(errors))
    stages = {row.get("stage_run_id") for row in rows if row.get("event") == "workflow.started"
              and row.get("workflow_run_id") == workflow_run_id and row.get("stage_run_id")}
    if len(stages) != 1:
        linked = _workflow_link_stages(module_dir, pipeline_id, workflow_run_id)
        if not linked:
            linked = _find_workflow_link(module_dir, pipeline_id, workflow_run_id)
        if linked:
            stages = linked
    if len(stages) != 1:
        raise ValueError("Workflow 阶段关联缺失或不唯一")
    run = json.loads((workflow_root / "runs" / (workflow_run_id + ".json")).read_text(encoding="utf-8"))
    journal = json.loads((workflow_root / "journal" / (workflow_run_id + ".json")).read_text(encoding="utf-8"))
    import_workflow(module_dir, pipeline_id, next(iter(stages)), workflow_run_id, run, journal)


def sync_linked_workflows(module_dir: Path, pipeline_id: str, workflow_root: Path) -> list[str]:
    rows, errors = read_combined_events(module_dir, pipeline_id)
    if errors:
        return errors
    run_ids = sorted({row.get("workflow_run_id") for row in rows
                      if row.get("event") == "workflow.started" and row.get("workflow_run_id")})
    for run_id in run_ids:
        try:
            sync_workflow(module_dir, pipeline_id, run_id, workflow_root)
        except (OSError, ValueError, TypeError) as exc:
            errors.append("Workflow %s 未同步: %s" % (run_id, exc))
    return errors


def launch_context(module_dir: Path, stage: str, lane: str, runner: str, name: str) -> dict:
    """从本次阶段开始记录建立子进程上下文，不从时间推断。"""
    if not capture_enabled():
        return {}
    runs = module_dir / "runtime" / "stage_runs"
    names = ([stage + ".client.start.json", stage + ".start.json"] if lane == "client"
             else [stage + ".start.json"])
    for name_of_record in names:
        try:
            record = json.loads((runs / name_of_record).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        accepted = (lane, "both", "server") if lane == "shared" else (lane, "both")
        if record.get("stage") not in (None, stage) or record.get("lane") not in accepted:
            continue
        pipeline, stage_run = record.get("pipeline_id"), record.get("run_id")
        if not pipeline or not stage_run:
            continue
        env_module = os.environ.get("XC_FLOW_MODULE_DIR", "")
        matches = (env_module and Path(env_module).resolve() == module_dir.resolve()
                   and os.environ.get("XC_FLOW_PIPELINE_ID") == pipeline
                   and os.environ.get("XC_FLOW_STAGE_RUN_ID") == stage_run
                   and os.environ.get("XC_FLOW_STAGE") == stage)
        parent = os.environ.get("XC_FLOW_TASK_ID", "") if matches else ""
        task = start_task(module_dir, pipeline, stage_run, lane, runner, name, parent)
        return {"XC_FLOW_MODULE_DIR": str(module_dir.resolve()), "XC_FLOW_PIPELINE_ID": pipeline,
                "XC_FLOW_STAGE_RUN_ID": stage_run, "XC_FLOW_TASK_ID": task,
                "XC_FLOW_STAGE": stage, "XC_FLOW_LANE": lane}
    return {}


def finish_launch(context: dict, status: str, duration_ms: int, *, message: str = "") -> None:
    if not context:
        return
    finish_task(Path(context["XC_FLOW_MODULE_DIR"]), context["XC_FLOW_PIPELINE_ID"],
                context["XC_FLOW_STAGE_RUN_ID"], context["XC_FLOW_TASK_ID"], status,
                duration_ms=duration_ms, message=message,
                extra={"stage": context["XC_FLOW_STAGE"], "lane": context["XC_FLOW_LANE"],
                       "capture_status": "partial"})


def output_folder(context: dict) -> tuple[Path, Path]:
    root = log_dir(Path(context["XC_FLOW_MODULE_DIR"]), context["XC_FLOW_PIPELINE_ID"])
    _valid(context["XC_FLOW_STAGE"])
    _valid(context["XC_FLOW_STAGE_RUN_ID"])
    _valid(context["XC_FLOW_LANE"])
    _valid(context["XC_FLOW_TASK_ID"])
    return root, root


def task_output_path(context: dict, channel: str) -> tuple[Path, Path]:
    root, _ = output_folder(context)
    stamp = "%d" % (time.time_ns() // 1_000_000)
    folder = root / _valid(context["XC_FLOW_STAGE"]) / _valid(context["XC_FLOW_STAGE_RUN_ID"]) / "unassigned" / "scripts"
    path = folder / (stamp + "_" + _valid(context["XC_FLOW_TASK_ID"]) + "_" + new_id()[:6] + "_" + _valid(channel) + ".log")
    if root.resolve() not in path.resolve().parents:
        raise ValueError("输出文件越界")
    return root, path


def stage_log_name(module_dir: Path, pipeline_id: str, stage_run_id: str) -> str:
    index = _read_projection(module_dir / "flow_index.yaml", {"version": 1, "pipelines": []})
    for pipeline in index.get("pipelines", []):
        if pipeline.get("pipeline_id") == pipeline_id:
            for stage in pipeline.get("stages", []):
                if stage.get("stage_run_id") == stage_run_id:
                    return _valid(stage["name"]) + ".log"
    rows, errors = read_events(module_dir, pipeline_id)
    if errors:
        raise ValueError("日志存在损坏：" + "; ".join(errors))
    start = next((row for row in rows if row.get("event") == "stage.started" and row.get("stage_run_id") == stage_run_id), None)
    if not start:
        raise ValueError("阶段开始记录不存在")
    project_stage(module_dir, pipeline_id, stage_run_id)
    index = _read_projection(module_dir / "flow_index.yaml", {})
    for pipeline in index.get("pipelines", []):
        if pipeline.get("pipeline_id") == pipeline_id:
            for stage in pipeline.get("stages", []):
                if stage.get("stage_run_id") == stage_run_id:
                    return _valid(stage["name"]) + ".log"
    raise ValueError("阶段日志名称不存在")


def rebuild_legacy_stage_log(module_dir: Path, pipeline_id: str, stage_run_id: str) -> None:
    """汇总旧版输出，保留原文件及事件引用。"""
    root = log_dir(module_dir, pipeline_id)
    rows, errors = read_events(module_dir, pipeline_id)
    output_rows, output_errors = read_output_events(module_dir, pipeline_id)
    errors.extend(output_errors)
    rows.extend(output_rows)
    if errors:
        raise ValueError("日志存在损坏：" + "; ".join(errors))
    sources = [row for row in rows if row.get("event") == "output.part"
               and row.get("stage_run_id") == stage_run_id and row.get("output_format") not in ("stage-lines-v1", "task-file-v1")]
    if not sources:
        return
    target = root / stage_log_name(module_dir, pipeline_id, stage_run_id)
    with locked(_internal_dir(root) / ".output.lock", timeout=0.5):
        marker = "[历史日志汇总:%s]" % stage_run_id
        if target.exists() and marker in target.read_text(encoding="utf-8"):
            return
        temporary = root / ("." + new_id() + ".tmp")
        try:
            seen = set()
            with temporary.open("w", encoding="utf-8", newline="\n") as output:
                output.write(marker + "\n")
                for row in sources:
                    relative = row.get("output_path") or ""
                    if relative in seen:
                        continue
                    seen.add(relative)
                    source = (root / relative).resolve()
                    if root.resolve() not in source.parents:
                        raise ValueError("输出路径越界")
                    prefix = "[%s:%s] " % (_valid(row.get("task_id") or "unknown"), row.get("channel") or "unknown")
                    if not source.is_file():
                        output.write(prefix + "[历史日志文件缺失]\n")
                        continue
                    for line in source.read_text(encoding="utf-8").splitlines(keepends=True):
                        output.write(prefix + line.rstrip("\r\n") + "\n")
            with target.open("a", encoding="utf-8", newline="\n") as output:
                with temporary.open("r", encoding="utf-8") as source:
                    for line in source:
                        output.write(line)
        finally:
            temporary.unlink(missing_ok=True)


def sanitize_output_line(raw: bytes) -> str:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return "[无法安全解码的输出已省略]\n"
    try:
        data = json.loads(text)
    except ValueError:
        if "-----BEGIN " in text and "PRIVATE KEY-----" in text:
            return "[私钥内容已省略]\n"
        return redact(text)
    return json.dumps(redact_output(data), ensure_ascii=False, separators=(",", ":")) + "\n"


def _sanitize_command_output_line(raw: bytes) -> tuple[str, bool]:
    original = sanitize_output_line(raw)
    text = valid_unicode(original)
    replaced = "\ufffd" in text
    if re.search(r"(?is)-----BEGIN [^-\r\n]*PRIVATE KEY-----", text):
        return "[无法确认安全的输出已省略]\n", replaced
    if re.search(r"(?i)(-----BEGIN [^-\r\n]*PRIVATE KEY-----|\b(?:bearer|basic)\s+\S+|\b(?:password|passwd|secret|token|api[_-]?key|credential)\b\s*[:=]\s*(?!\[已脱敏\]))", text):
        return "[无法确认安全的输出已省略]\n", replaced
    return text, replaced


def read_task_output(module_dir: Path, pipeline_id: str, task_id: str, channel: str) -> str:
    _valid(task_id)
    if channel not in ("stdout", "stderr"):
        raise ValueError("输出通道无效")
    root = log_dir(module_dir, pipeline_id)
    rows, errors = read_events(module_dir, pipeline_id)
    output_rows, output_errors = read_output_events(module_dir, pipeline_id)
    errors.extend(output_errors)
    rows.extend(output_rows)
    if errors:
        raise ValueError("日志存在损坏：" + "; ".join(errors))
    parts = []
    seen = set()
    for row in rows:
        if row.get("event") not in ("output.captured", "output.part") or row.get("task_id") != task_id or row.get("channel") != channel:
            continue
        names = ([row["output_path"]] if row.get("event") == "output.part" and row.get("output_path") else
                 (row.get("output_paths") or ([row["output_path"]] if row.get("output_path") else [])))
        for name in names:
            if name in seen:
                continue
            seen.add(name)
            path = (root / name).resolve()
            if root.resolve() not in path.parents:
                raise ValueError("输出路径越界")
            if row.get("output_format") == "stage-lines-v1":
                prefix = "[%s:%s] " % (task_id, channel)
                with path.open("r", encoding="utf-8") as fh:
                    parts.append("".join(line[len(prefix):] for line in fh if line.startswith(prefix)))
            else:
                parts.append(path.read_text(encoding="utf-8"))
    if not parts:
        raise FileNotFoundError("任务输出不存在")
    return "".join(parts)


def capture_stream(context: dict, stream, channel: str, compatibility_path: Path | None = None) -> None:
    """按完整行脱敏后写入；超长行和私钥块整体省略。"""
    if not capture_enabled():
        context = {}
    root = folder = output = legacy = path = None
    paths = []
    size = count = 0
    partial = False
    omitted = 0
    persisted = True
    private_block = False
    json_stream = False
    limit = 1024 * 1024
    try:
        if channel not in ("stdout", "stderr"):
            raise ValueError("输出通道无效")
        if context:
            root, path = task_output_path(context, channel)
            folder = path.parent
            folder.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError, KeyError) as exc:
        partial = True
        print("[WARN] 统一日志输出文件不可写: %s" % exc, file=sys.stderr)
    if compatibility_path:
        try:
            legacy = compatibility_path.open("w", encoding="utf-8")
        except OSError as exc:
            partial = True
            print("[WARN] 兼容输出文件不可写: %s" % exc, file=sys.stderr)
    try:
        while True:
            line = stream.readline(limit + 1)
            if not line:
                break
            size += len(line)
            count += 1
            if count == 1 and channel == "stdout":
                try:
                    first = json.loads(line)
                    json_stream = isinstance(first, dict) and first.get("type") in ("step_start", "step_finish", "text", "tool_use", "error", "result")
                    if json_stream:
                        partial = True
                except (ValueError, UnicodeDecodeError):
                    pass
            if len(line) > limit:
                partial = True
                omitted += 1
                if b"-----BEGIN " in line and b"PRIVATE KEY-----" in line:
                    private_block = True
                while not line.endswith(b"\n"):
                    line = stream.readline(limit + 1)
                    size += len(line)
                    if not line:
                        break
                    if b"-----END " in line and b"PRIVATE KEY-----" in line:
                        private_block = False
                text = "[超长输出行已省略]\n"
            elif b"-----BEGIN " in line and b"PRIVATE KEY-----" in line:
                private_block = b"-----END " not in line
                partial = True
                omitted += 1
                text = "[私钥内容已省略]\n"
            elif private_block:
                if b"-----END " in line and b"PRIVATE KEY-----" in line:
                    private_block = False
                continue
            else:
                if json_stream:
                    try:
                        json.loads(line)
                    except (ValueError, UnicodeDecodeError):
                        text = "[非结构化片段已省略]\n"
                        partial = True
                        omitted += 1
                    else:
                        text, replaced = _sanitize_command_output_line(line)
                        partial = partial or replaced
                else:
                    text, replaced = _sanitize_command_output_line(line)
                    partial = partial or replaced
            if text.startswith(("[无法安全解码", "[无法确认安全", "[私钥内容")):
                partial = True
                if not text.startswith("[私钥内容"):
                    omitted += 1
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            captured = "".join("[%s] %s" % (beijing_time(), part) for part in text.splitlines(keepends=True))
            if captured and not captured.endswith("\n"):
                captured += "\n"
            if folder and root:
                try:
                    if not paths:
                        with path.open("x", encoding="utf-8", newline="\n") as fh:
                            fh.write(captured)
                        paths.append(path.relative_to(root).as_posix())
                        safe_emit(Path(context["XC_FLOW_MODULE_DIR"]), context["XC_FLOW_PIPELINE_ID"],
                                  {"event": "output.part", "stage_run_id": context["XC_FLOW_STAGE_RUN_ID"],
                                   "task_id": context["XC_FLOW_TASK_ID"], "stage": context["XC_FLOW_STAGE"],
                                   "lane": context["XC_FLOW_LANE"], "channel": channel,
                                   "output_path": paths[-1], "output_format": "task-file-v1", "capture_status": "partial"})
                    else:
                        with path.open("a", encoding="utf-8", newline="\n") as fh:
                            fh.write(captured)
                except (OSError, ValueError) as exc:
                    partial = True
                    persisted = False
                    folder = None
                    print("[WARN] 统一日志输出写入失败: %s" % exc, file=sys.stderr)
            if legacy:
                try:
                    legacy.write(text)
                    legacy.flush()
                except OSError as exc:
                    partial = True
                    print("[WARN] 兼容输出写入失败: %s" % exc, file=sys.stderr)
                    legacy.close()
                    legacy = None
    except Exception as exc:
        partial = True
        print("[WARN] 统一日志输出采集失败: %s" % exc, file=sys.stderr)
    finally:
        stream.close()
        for handle in (output, legacy):
            if handle:
                try:
                    handle.close()
                except OSError:
                    partial = True
    if context:
        event = {"event": "output.captured", "stage_run_id": context["XC_FLOW_STAGE_RUN_ID"],
                 "task_id": context["XC_FLOW_TASK_ID"], "stage": context["XC_FLOW_STAGE"],
                 "lane": context["XC_FLOW_LANE"], "channel": channel, "bytes": size, "chunks": count,
                 "omitted": omitted,
                 "capture_status": "unavailable" if not paths else ("partial" if partial or not persisted else "complete"),
                 "message": "输出已脱敏；省略片段=%d%s" % (omitted, "；prompt 等输入字段未采集" if json_stream else ""), "output_paths": paths,
                 "output_format": "task-file-v1"}
        if paths:
            event["output_path"] = paths[0]
        safe_emit(Path(context["XC_FLOW_MODULE_DIR"]), context["XC_FLOW_PIPELINE_ID"], event)


def capture_process(context: dict, process, compatibility_path: Path) -> list:
    threads = []
    for channel, stream, path in (("stdout", process.stdout, compatibility_path),
                                  ("stderr", process.stderr, compatibility_path.with_suffix(".stderr.log"))):
        if stream is None:
            continue
        thread = threading.Thread(target=capture_stream, args=(context, stream, channel, path), daemon=True)
        thread.start()
        threads.append(thread)
    return threads


def safe_launch_context(module_dir: Path, stage: str, lane: str, runner: str, name: str) -> dict:
    if not capture_enabled():
        return {}
    try:
        result = launch_context(module_dir, stage, lane, runner, name)
        if not result:
            print("[WARN] 统一日志缺少匹配的阶段运行: %s/%s" % (stage, lane), file=sys.stderr)
        return result
    except Exception as exc:
        print("[WARN] 统一日志任务启动失败: %s" % exc, file=sys.stderr)
        return {}


def safe_finish_launch(context: dict, status: str, duration_ms: int, message: str = "") -> None:
    try:
        finish_launch(context, status, duration_ms, message=message)
    except Exception as exc:
        print("[WARN] 统一日志任务结束记录失败: %s" % exc, file=sys.stderr)


def pending_dir(module_dir: Path, pipeline_id: str) -> Path:
    root = log_dir(module_dir, pipeline_id)
    folder = _internal_dir(root) / ".pending"
    if root.resolve() not in folder.resolve().parents:
        raise ValueError("待恢复目录越界")
    return folder


def pending_events(module_dir: Path, pipeline_id: str) -> list[dict]:
    root = pending_dir(module_dir, pipeline_id)
    items = []
    for path in sorted(root.glob("*.json")) if root.is_dir() else []:
        if root.resolve() not in path.resolve().parents:
            raise ValueError("待恢复事件路径越界")
        try:
            items.append(json.loads(path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            # 恢复者可能已提交并删除该文件。
            continue
        except PermissionError:
            # 文件仍被写入方独占，这次快照跳过。
            continue
    queue = _internal_dir(log_dir(module_dir, pipeline_id)) / ".queue"
    if queue.is_dir():
        for path in sorted(queue.glob("*.json")):
            try:
                try:
                    resolved = path.resolve(strict=True)
                except FileNotFoundError:
                    # 仅跳过已消失的文件，不能把失效链接当作正常删除。
                    path.lstat()
                    raise ValueError("日志队列路径无法解析")
                if queue.resolve() not in resolved.parents:
                    path.lstat()
                    raise ValueError("日志队列路径越界")
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("pipeline_id") != pipeline_id or not isinstance(data.get("events"), list):
                    raise ValueError("日志请求身份无效")
                items.extend({"pipeline_id": pipeline_id, "event": event} for event in data["events"])
            except FileNotFoundError:
                continue
            except PermissionError:
                continue
    return items


def spool_event(module_dir: Path, pipeline_id: str, event: dict) -> Path:
    start = time.monotonic()
    status = "ok"
    try:
        return _spool_event(module_dir, pipeline_id, event)
    except Exception:
        status = "error"
        raise
    finally:
        try:
            diagnostic(log_dir(module_dir, pipeline_id), "spool", status,
                       duration_ms=round((time.monotonic() - start) * 1000, 3))
        except Exception:
            pass


def _spool_event(module_dir: Path, pipeline_id: str, event: dict) -> Path:
    eid = str(event.get("event_id") or new_id())
    record = redact({**event, "event_id": eid})
    record.setdefault("observed_time", beijing_time())
    folder = pending_dir(module_dir, pipeline_id)
    folder.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        folder.chmod(0o700)
    name = hashlib.sha256(eid.encode("utf-8", errors="surrogatepass")).hexdigest() + ".json"
    target = folder / name
    if folder.resolve() not in target.resolve().parents:
        raise ValueError("待恢复事件路径越界")
    data = valid_unicode(json.dumps({"pipeline_id": pipeline_id, "event": record}, ensure_ascii=False, sort_keys=True)) + "\n"
    tmp = folder / (new_id() + ".tmp")
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        existing = None
        with locked(folder / ".pending.lock", timeout=0.5):
            if target.exists():
                with target.open("rb") as fh:
                    existing = fh.read()
            else:
                os.replace(tmp, target)
        if existing is not None:
            existing = json.loads(existing)
            existing_event = dict(existing.get("event") or {})
            existing_event.pop("observed_time", None)
            candidate = dict(record)
            candidate.pop("observed_time", None)
            if existing.get("pipeline_id") != pipeline_id or existing_event != candidate:
                raise ValueError("待恢复事件 ID 内容冲突")
    finally:
        tmp.unlink(missing_ok=True)
    return target


def recover_events(module_dir: Path, pipeline_id: str, *, limit: int | None = None, timeout: float | None = None,
                   rebuild_index: bool = False) -> dict:
    start = time.monotonic()
    result = None
    try:
        queue = _internal_dir(log_dir(module_dir, pipeline_id)) / ".queue"
        if queue.is_dir() and next(queue.glob("*.json"), None):
            _drain_queue(module_dir, pipeline_id, timeout=timeout, write_timeout=timeout,
                         rebuild_index=rebuild_index)
        result = _recover_events(module_dir, pipeline_id, limit=limit, timeout=timeout, rebuild_index=rebuild_index)
        if queue.is_dir():
            for request in queue.glob("*.json"):
                reply = request.with_suffix(".result")
                if reply.is_file():
                    try:
                        message = json.loads(reply.read_text(encoding="utf-8")).get("error")
                        if message:
                            result["errors"].append("日志队列 %s: %s" % (request.name, message))
                    except FileNotFoundError:
                        continue
        return result
    finally:
        try:
            remaining = None
            if os.environ.get("XC_FLOW_LOG_DIAGNOSTICS") == "1":
                folder = pending_dir(module_dir, pipeline_id)
                remaining = sum(1 for _ in folder.glob("*.json")) if folder.is_dir() else 0
            diagnostic(log_dir(module_dir, pipeline_id), "recovery", "ok" if result is not None and not result["errors"] else "error",
                       duration_ms=round((time.monotonic() - start) * 1000, 3),
                       recovered=result["recovered"] if result is not None else 0,
                       remaining=remaining, background_rebuild=rebuild_index)
        except Exception:
            pass


def _recover_events(module_dir: Path, pipeline_id: str, *, limit: int | None = None, timeout: float | None = None,
                    rebuild_index: bool = False) -> dict:
    folder = pending_dir(module_dir, pipeline_id)
    result = {"recovered": 0, "errors": []}
    if not folder.is_dir():
        return result
    with locked(folder / ".recovery.lock", timeout=timeout):
        pending = []
        for path in sorted(folder.glob("*.json")):
            if limit is not None and len(pending) >= limit:
                break
            try:
                if folder.resolve() not in path.resolve().parents:
                    raise ValueError("待恢复事件路径越界")
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("pipeline_id") != pipeline_id or not isinstance(data.get("event"), dict):
                    raise ValueError("待恢复事件身份无效")
                pending.append((path, data["event"]))
            except FileNotFoundError:
                continue
            except (OSError, ValueError, TypeError) as exc:
                result["errors"].append("%s: %s" % (path.name, exc))
        pending.sort(key=lambda item: (item[1].get("observed_time", ""), item[0].name))
        if pending:
            try:
                emit_many(module_dir, pipeline_id, [event for _, event in pending], timeout=timeout,
                          rebuild_index=rebuild_index)
                with locked(folder / ".pending.lock", timeout=timeout):
                    for path, event in pending:
                        if not path.exists():
                            continue
                        current = json.loads(path.read_text(encoding="utf-8"))
                        if current.get("pipeline_id") != pipeline_id or current.get("event") != event:
                            raise ValueError("待恢复事件在写入后发生变化：%s" % path.name)
                        path.unlink()
                        result["recovered"] += 1
            except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
                result["errors"].append("批量恢复失败: %s" % exc)
    return result


def safe_emit(module_dir: Path, pipeline_id: str, event: dict) -> bool:
    start = time.monotonic()
    status = "error"
    event = {**event, "event_id": event.get("event_id") or new_id()}
    try:
        emit(module_dir, pipeline_id, event, timeout=0.5)
        status = "ok"
        return True
    except QueuePending:
        status = "queued"
        return False
    except Exception as exc:
        try:
            path = spool_event(module_dir, pipeline_id, event)
            status = "spooled"
            print("[WARN] 统一日志写入失败，已暂存 %s: %s" % (path, exc), file=sys.stderr)
        except Exception as spool_exc:
            print("[WARN] 统一日志写入及暂存均失败，事件 %s 丢失: %s / %s" % (event["event_id"], exc, spool_exc), file=sys.stderr)
        return False
    finally:
        try:
            diagnostic(log_dir(module_dir, pipeline_id), "safe_emit", status,
                       duration_ms=round((time.monotonic() - start) * 1000, 3),
                       stage=event.get("stage") or os.environ.get("XC_FLOW_STAGE") or "unknown")
        except Exception:
            pass


def emit_or_spool(module_dir: Path, pipeline_id: str, event: dict) -> str:
    eid = str(event.get("event_id") or new_id())
    if not safe_emit(module_dir, pipeline_id, {**event, "event_id": eid}):
        if not any(item.get("event", {}).get("event_id") == eid for item in pending_events(module_dir, pipeline_id)):
            rows, errors = read_events(module_dir, pipeline_id, allow_missing=True)
            if errors or not any(row.get("event_id") == eid for row in rows):
                raise OSError("事件写入及暂存均失败: %s" % eid)
    return eid


def environment_context(module_dir: Path) -> dict:
    """仅使用与当前模块和已登记阶段完全一致的环境身份。"""
    if not capture_enabled():
        return {}
    env = {key: os.environ.get(key, "").strip() for key in
           ("XC_FLOW_MODULE_DIR", "XC_FLOW_PIPELINE_ID", "XC_FLOW_STAGE_RUN_ID", "XC_FLOW_STAGE", "XC_FLOW_LANE", "XC_FLOW_TASK_ID")}
    if not all(env[key] for key in ("XC_FLOW_MODULE_DIR", "XC_FLOW_PIPELINE_ID", "XC_FLOW_STAGE_RUN_ID", "XC_FLOW_STAGE", "XC_FLOW_LANE")):
        if any(env.values()):
            print("[WARN] 日志上下文不完整，未关联脚本访问", file=sys.stderr)
        return {}
    if Path(env["XC_FLOW_MODULE_DIR"]).resolve() != module_dir.resolve():
        print("[WARN] 日志上下文模块不匹配，未关联脚本访问", file=sys.stderr)
        return {}
    try:
        identity = _read_stage_identity(module_dir, env["XC_FLOW_PIPELINE_ID"], env["XC_FLOW_STAGE_RUN_ID"])
    except (OSError, ValueError) as exc:
        print("[WARN] 日志上下文无法核验: %s" % exc, file=sys.stderr)
        return {}
    lane = env["XC_FLOW_LANE"]
    accepted = (lane, "both", "server") if lane == "shared" else (lane, "both")
    if (identity is None or identity.get("stage") != env["XC_FLOW_STAGE"]
            or identity.get("lane") not in accepted):
        print("[WARN] 日志上下文阶段或端别不匹配，未关联脚本访问", file=sys.stderr)
        return {}
    return env


def record_access(context: dict, operation: str, path: Path, status: str, duration_ms: int, *,
                  pattern: str | None = None, result_count: int | None = None, truncated: bool | None = None) -> None:
    if not context or not capture_enabled():
        return
    safe_emit(Path(context["XC_FLOW_MODULE_DIR"]), context["XC_FLOW_PIPELINE_ID"],
              {"event": "access.finished", "stage_run_id": context["XC_FLOW_STAGE_RUN_ID"],
               "stage": context["XC_FLOW_STAGE"], "lane": context["XC_FLOW_LANE"],
               "task_id": context.get("XC_FLOW_TASK_ID") or None, "operation": operation,
               "path": str(path), "pattern": pattern, "result_count": result_count, "truncated": truncated,
               "status": status, "duration_ms": duration_ms, "capture_status": "partial"})


def start_script(context: dict, path: Path, cwd: Path, name: str) -> dict:
    if not context or not capture_enabled():
        return {}
    module = Path(context["XC_FLOW_MODULE_DIR"])
    try:
        task = start_task(module, context["XC_FLOW_PIPELINE_ID"], context["XC_FLOW_STAGE_RUN_ID"],
                          context["XC_FLOW_LANE"], "script", name, context.get("XC_FLOW_TASK_ID") or "")
        child = {**context, "XC_FLOW_TASK_ID": task}
        safe_emit(module, child["XC_FLOW_PIPELINE_ID"], {"event": "script.started", "stage_run_id": child["XC_FLOW_STAGE_RUN_ID"],
                  "stage": child["XC_FLOW_STAGE"], "lane": child["XC_FLOW_LANE"], "task_id": task,
                  "parent_task_id": context.get("XC_FLOW_TASK_ID") or None, "path": str(path), "cwd": str(cwd),
                  "status": "running", "capture_status": "partial", "message": "脚本内部文件访问未采集"})
        return child
    except Exception as exc:
        print("[WARN] 脚本日志启动失败: %s" % exc, file=sys.stderr)
        return {}


def finish_script(context: dict, exit_code: int, duration_ms: int, stdout: str, stderr: str) -> None:
    if not context or not capture_enabled():
        return
    try:
        for channel, text in (("stdout", stdout), ("stderr", stderr)):
            if text:
                capture_stream(context, io.BytesIO(text.encode("utf-8")), channel)
        module = Path(context["XC_FLOW_MODULE_DIR"])
        safe_emit(module, context["XC_FLOW_PIPELINE_ID"], {"event": "script.finished", "stage_run_id": context["XC_FLOW_STAGE_RUN_ID"],
                  "stage": context["XC_FLOW_STAGE"], "lane": context["XC_FLOW_LANE"], "task_id": context["XC_FLOW_TASK_ID"],
                  "exit_code": exit_code, "duration_ms": duration_ms, "status": "passed" if exit_code == 0 else "failed", "capture_status": "partial"})
        finish_task(module, context["XC_FLOW_PIPELINE_ID"], context["XC_FLOW_STAGE_RUN_ID"], context["XC_FLOW_TASK_ID"],
                    "passed" if exit_code == 0 else "failed", duration_ms=duration_ms)
    except Exception as exc:
        print("[WARN] 脚本日志结束失败: %s" % exc, file=sys.stderr)

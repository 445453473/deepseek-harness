# -*- coding: utf-8 -*-
"""产物读写：哈希、原子替换、YAML/JSON/Markdown IO。"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

SCHEMA_MARKER = "schema_version"


_CLOCK_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?$"
)


def now_iso() -> str:
    """本地墙上时间：YYYY-MM-DD HH:MM:SS。"""
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")


def format_clock(value: Any) -> str:
    """人读时间。旧的 ISO 串去掉 T 和时区，保留原来的钟点。"""
    text = str(value or "").strip()
    if not text or text in ("—", "-"):
        return "—"
    matched = _CLOCK_RE.match(text)
    if matched:
        return "%s %s" % (matched.group(1), matched.group(2))
    return text


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: Path | str) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_text(path: Path | str) -> str:
    return Path(path).read_text(encoding="utf-8-sig")


_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
_YAML_CACHE: dict[str, tuple[tuple[int, int, int], Any]] = {}


def read_yaml(path: Path | str) -> Any:
    # 返回深拷贝：调用方会就地修改解析结果
    key = os.path.abspath(path)
    st = os.stat(key)
    stamp = (st.st_ino, st.st_mtime_ns, st.st_size)
    hit = _YAML_CACHE.get(key)
    if hit is None or hit[0] != stamp:
        hit = (stamp, yaml.load(read_text(key), Loader=_YAML_LOADER) or {})
        _YAML_CACHE[key] = hit
    return copy.deepcopy(hit[1])


def read_json(path: Path | str) -> Any:
    return json.loads(read_text(path))


def read_json_or(path: Path | str, default: Any) -> Any:
    p = Path(path)
    return read_json(p) if p.is_file() else default


def read_yaml_or(path: Path | str, default: Any) -> Any:
    p = Path(path)
    return read_yaml(p) if p.is_file() else default


def _atomic_write(path: Path, data: bytes) -> None:
    _YAML_CACHE.pop(os.path.abspath(path), None)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def write_text(path: Path | str, text: str) -> None:
    _atomic_write(Path(path), text.encode("utf-8"))


def write_yaml(path: Path | str, data: Any) -> None:
    text = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, default_flow_style=False)
    _atomic_write(Path(path), text.encode("utf-8"))


def dumps_readable(data: Any, indent: int = 2) -> str:
    """JSON 可读序列化：对象展开，简单数组/简单对象保持单行。"""
    def scalar(value: Any) -> bool:
        return value is None or isinstance(value, (str, int, float, bool))

    def simple_dict(value: dict[str, Any]) -> bool:
        return bool(value) and all(
            scalar(v) or (isinstance(v, list) and all(scalar(x) for x in v))
            for v in value.values()
        )

    def inline(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(", ", ": "))

    def render(value: Any, level: int) -> str:
        pad = " " * (indent * level)
        child = " " * (indent * (level + 1))
        if isinstance(value, dict):
            if not value:
                return "{}"
            # actions 的每个 step 压成一行
            if "step" in value and "action_items" in value:
                return inline(value)
            if simple_dict(value):
                return inline(value)
            lines = ["{"]
            items = list(value.items())
            for i, (key, val) in enumerate(items):
                comma = "," if i < len(items) - 1 else ""
                rendered = inline(val) if str(key) == "source" and isinstance(val, dict) else render(val, level + 1)
                lines.append(child + json.dumps(str(key), ensure_ascii=False) + ": " +
                             rendered + comma)
            lines.append(pad + "}")
            return "\n".join(lines)
        if isinstance(value, list):
            if not value:
                return "[]"
            if all(scalar(x) for x in value):
                text = inline(value)
                if len(text) <= 120:
                    return text
                # 长数组每行 16 个元素，便于查看墙/手牌
                chunks = [value[i:i + 16] for i in range(0, len(value), 16)]
                lines = ["["]
                for i, chunk in enumerate(chunks):
                    comma = "," if i < len(chunks) - 1 else ""
                    lines.append(child + inline(chunk)[1:-1].rstrip() + comma)
                lines.append(pad + "]")
                return "\n".join(lines)
            if all(isinstance(x, dict) and simple_dict(x) for x in value):
                lines = ["["]
                for i, item in enumerate(value):
                    comma = "," if i < len(value) - 1 else ""
                    lines.append(child + inline(item) + comma)
                lines.append(pad + "]")
                return "\n".join(lines)
            lines = ["["]
            for i, item in enumerate(value):
                comma = "," if i < len(value) - 1 else ""
                lines.append(child + render(item, level + 1) + comma)
            lines.append(pad + "]")
            return "\n".join(lines)
        return inline(value)

    return render(data, 0)


def write_json(path: Path | str, data: Any, indent: int = 2, *,
               compact: bool = False, sort_keys: bool = False) -> None:
    kwargs: dict[str, Any] = {"ensure_ascii": False, "sort_keys": sort_keys}
    if compact:
        kwargs["separators"] = (",", ":")
    else:
        kwargs["indent"] = indent
    text = json.dumps(data, **kwargs) + "\n"
    _atomic_write(Path(path), text.encode("utf-8"))


def write_markdown(path: Path | str, title: str, sections: list[tuple[str, str]]) -> None:
    lines = ["# %s" % title, ""]
    for heading, body in sections:
        lines.append("## %s" % heading)
        lines.append("")
        lines.append(body.rstrip())
        lines.append("")
    _atomic_write(Path(path), "\n".join(lines).encode("utf-8"))


def copy_file(src: Path | str, dst: Path | str) -> None:
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def ensure_dir(path: Path | str) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def lock_entry(path: Path | str, root: Path) -> dict[str, str]:
    p = Path(path)
    return {
        "path": str(p.relative_to(root)) if p.is_relative_to(root) else str(p),
        "sha256": sha256_file(p),
    }


def hash_map(files: list[Path], root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    for f in files:
        if not f.is_file():
            continue
        key = str(f.relative_to(root)) if f.is_relative_to(root) else str(f)
        out[key] = "sha256:" + sha256_file(f)
    return out


def file_digest(path: Path | str) -> str:
    return "sha256:" + sha256_file(path)

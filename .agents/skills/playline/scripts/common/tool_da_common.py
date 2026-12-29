#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-common
# @layer: tool
# @stage: da
# @profile: -
# @purpose: contract 脚本共用底座：编码兜底读取、写报告；避免同一逻辑在每个闸门各写一遍
# @owners: template

"""contract（contract）共用工具。

单一实现约定（governance rules §4）：同一判定只允许一处实现。
本模块收口「读文件编码兜底」「写 runtime 报告」这类每个闸门都要用的底座能力。

用法（skill 脚本）：
    sys.path.insert(0, str(Path(__file__).resolve().parents[N] / "scripts/common"))
    from tool_da_common import read_text, write_report
"""

from __future__ import annotations

import io
import json
from pathlib import Path


def read_text(path: Path) -> str:
    """读文本：utf-8-sig → utf-8 → gb18030 → utf-8(errors=replace)。"""
    data = Path(path).read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def write_report(report: Path, title: str, errors: list[str], stats: dict | None = None) -> Path:
    """写 runtime 校验报告：标题 + 结果 + 指标表 + 问题清单。"""
    report = Path(report)
    lines = ["# %s" % title, "", "结果：%s" % ("通过" if not errors else "失败"), ""]
    if stats:
        lines.extend(["| 指标 | 数量 |", "| --- | --- |"])
        lines.extend("| %s | %s |" % (k, v) for k, v in stats.items())
        lines.append("")
    lines.extend(["## 问题", ""])
    lines.extend("- %s" % e for e in errors) if errors else lines.append("- 无")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def _data_root() -> Path:
    import sys
    common = Path(__file__).resolve().parent
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import workspace_root
    return workspace_root()


def game_id(repo: Path) -> str:
    """change.yaml.game_id（首个匹配行，去注释/空白）。"""
    del repo
    change = _data_root() / "run/change.yaml"
    for raw in read_text(change).splitlines():
        if raw.strip().startswith("game_id:"):
            return raw.split(":", 1)[1].split("#", 1)[0].strip().strip("'\"")
    return ""


def module_root(repo: Path, raw: str | None) -> Path:
    """模块根：显式路径（可指向 contract）或 run/<game_id>。"""
    if raw:
        path = Path(raw)
        if not path.is_absolute():
            path = (_data_root() / path).resolve()
        return path.parent if path.name == "contract" else path
    return _data_root() / "run" / game_id(repo)

def code_root(repo: Path) -> Path | None:
    """server code_root：xc_spce_info.project_info.server_code_root，缺省回落 change.yaml。"""
    info = _data_root() / "req/xc_spce_info.json"
    raw = None
    if info.is_file():
        try:
            raw = (json.loads(read_text(info)).get("project_info") or {}).get("server_code_root")
        except Exception:  # noqa: BLE001
            raw = None
    if not raw:
        change = _data_root() / "run/change.yaml"
        if change.is_file():
            try:
                import yaml
                raw = ((yaml.safe_load(read_text(change)) or {}).get("project_info") or {}).get("server_code_root")
            except Exception:  # noqa: BLE001
                raw = None
    if not raw:
        return None
    path = Path(raw)
    return path if path.is_absolute() else (_data_root() / path)


def message_fields(text: str, name: str) -> set[str]:
    """proto 消息的顶层字段名集合（剔除嵌套 message / enum）。"""
    import re
    m = re.search(r"message\s+%s\s*\{" % re.escape(name), text)
    if not m:
        return set()
    i = m.end()
    depth = 1
    while i < len(text) and depth:
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
        i += 1
    body = re.sub(r"message\s+\w+\s*\{[^}]*\}", "", text[m.end(): i - 1], flags=re.S)
    body = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", body, flags=re.S)
    return {
        fm.group(1)
        for fm in re.finditer(r"^\s*(?:repeated\s+)?[\w.]+\s+(\w+)\s*=\s*\d+\s*;", body, re.M)
    }


def flow_steps_of(path: Path) -> list[str]:
    """hld_flow 焊环步骤链：按表头 Step 列取阶段名（反引号可选）。"""
    lines = read_text(path).splitlines()
    idx = None
    header = []
    for i, l in enumerate(lines):
        if not l.strip().startswith("|"):
            continue
        cells = [c.strip().strip("`") for c in l.strip().strip("|").split("|")]
        if "Step" in cells:
            idx, header = i, cells
            break
    if idx is None:
        return []
    col = header.index("Step")
    out = []
    for line in lines[idx + 2:]:
        if not line.strip().startswith("|"):
            break
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if col < len(cells) and cells[col]:
            out.append(cells[col])
    return out


def resolve_arch(repo: Path, raw: str | None) -> Path:
    """模块 contract 目录：显式路径（可指向模块根或 contract）或 run/<game_id>/contract。"""
    if raw:
        path = Path(raw)
        if not path.is_absolute():
            path = (_data_root() / path).resolve()
        if (path / "contract" / "runtime").is_dir():
            return path / "contract"
        return path
    return _data_root() / "run" / game_id(repo) / "contract"


def cells(line: str) -> list[str]:
    """markdown 表格行切格：去首尾竖线，逐格 strip。"""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]

def resolve_window(text: str, path: str = "") -> dict:
    """解析 xyid_window.md，返回两套游标（series / play）。

    series_state: existing（系列已落实质协议）| new（首建）。
    缺 play_relink_begin 且 series_state=existing 视为工具链缺项，直接失败。
    """
    import re

    def num(key: str):
        m = re.search(r"\|\s*%s\s*\|\s*(\d+)\s*\|" % key, text)
        return int(m.group(1)) if m else None

    state = re.search(r"\|\s*series_state\s*\|\s*([A-Za-z_]+)\s*\|", text)
    win = {
        "first": num("series_first"),
        "last": num("series_last"),
        "relink_begin": num("relink_begin"),
        "next_ordinary": num("next_ordinary"),
        "play_first": num("play_first"),
        "play_last": num("play_last"),
        "play_relink_begin": num("play_relink_begin"),
        "series_state": (state.group(1) if state else ""),
    }
    src = {"first": "series_first", "last": "series_last"}
    missing = [src.get(k, k) for k in ("first", "last", "relink_begin", "play_first") if win[k] is None]
    if missing:
        raise ValueError("FAIL XYID 窗表缺字段：%s（%s）" % (",".join(missing), path))
    if win["series_state"] == "existing" and win["play_relink_begin"] is None:
        raise ValueError("FAIL series_state=existing 且 xyid_window 缺 play_relink_begin（%s）" % path)
    return win

def proto_messages(text: str) -> dict[str, str]:
    """proto 文本 → {message 名: 消息体}（花括号配对，含嵌套）。"""
    out: dict[str, str] = {}
    import re
    for m in re.finditer(r"message\s+(\w+)\s*\{", text):
        name = m.group(1)
        i = m.end()
        depth = 1
        while i < len(text) and depth:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        out[name] = text[m.end(): i - 1]
    return out


def proto_msg_ids(text: str) -> dict[str, int]:
    """proto 文本 → {message 名: MSGID 值}（只取消息内嵌 enum MSGID 的 ID）。"""
    import re
    out: dict[str, int] = {}
    for name, body in proto_messages(text).items():
        m = re.search(r"enum\s+MSGID\s*\{(.*?)\}", body, re.S)
        if not m:
            continue
        v = re.search(r"\bID\s*=\s*(\d+)\s*;", m.group(1))
        if v:
            out[name] = int(v.group(1))
    return out


def _change_scalar(path: Path, key: str) -> str:
    """�� change.yaml ��ȡ����������ע��/�հף���"""
    path = Path(path)
    if not path.is_file():
        return ""
    for raw in read_text(path).splitlines():
        s = raw.strip()
        if s.startswith(key + ":"):
            return s.split(":", 1)[1].split("#", 1)[0].strip().strip('"').strip("'")
    return ""


def proto_baseline_locations(module_dir: Path) -> dict:
    """���Ӹ���������λ��Ψһ��Դ���鵵 durable > ��ʱ staging > ��λ�� legacy����"""
    import os

    module_dir = Path(module_dir)
    module = module_dir.parent if module_dir.name == "contract" else module_dir
    run = module.parent
    xc = module.parents[1] if len(module.parents) > 1 else None
    series = (
        _change_scalar(module / "change.yaml", "logic_series")
        or _change_scalar(run / "change.yaml", "logic_series")
        or "unknown"
    )
    env = os.environ.get("XC_BASELINE_ROOT")
    staging = Path(env) / "proto_baseline.json" if env else (
        run / "stable" / series / module.name / "proto_baseline.json"
    )
    durable = None
    if not env and xc is not None and series != "unknown":
        durable = xc / "stable" / "series" / series / "proto_baseline.json"
    legacy = module / "contract" / "runtime" / "proto_baseline.json"
    if env:
        waiver_durable = None
        waiver_staging = Path(env) / "proto_baseline_waiver.yaml"
    else:
        waiver_durable = durable.with_name("proto_baseline_waiver.yaml") if durable else None
        waiver_staging = staging.with_name("proto_baseline_waiver.yaml")
    return {
        "durable": durable,
        "staging": staging,
        "legacy": legacy,
        "series": series,
        "waiver_durable": waiver_durable,
        "waiver_staging": waiver_staging,
        "waiver_legacy": module / "contract" / "runtime" / "proto_baseline_waiver.yaml",
    }


def active_proto_baseline(module_dir: Path) -> Path | None:
    """本轮基线只认本次 staging，其次旧位。归档里的上一份不读。"""
    loc = proto_baseline_locations(module_dir)
    for key in ("staging", "legacy"):
        path = loc.get(key)
        if path is not None and Path(path).is_file():
            return Path(path)
    return None


def baseline_messages(module_dir: Path) -> dict[str, list]:
    """本轮冻结的消息和字段。没有本轮文件就空，不回退归档。"""
    import json
    path = active_proto_baseline(module_dir)
    if path is None:
        return {}
    try:
        data = json.loads(read_text(path))
    except (OSError, ValueError):
        return {}
    return dict(data.get("messages") or {})


def _proto_field_names(text: str) -> dict[str, list]:
    import re
    msgs: dict[str, list] = {}
    stack: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r"message\s+(\w+)\s*\{", line)
        if m:
            stack.append(m.group(1))
            msgs.setdefault(m.group(1), [])
            continue
        if re.match(r"enum\s+\w+\s*\{", line):
            stack.append("__enum__")
            continue
        if line.startswith("}"):
            if stack:
                stack.pop()
            continue
        if not stack or stack[-1] == "__enum__":
            continue
        m = re.match(r"(?:repeated\s+)?[\w.]+(?:\s*<[^>]*>)?\s+(\w+)\s*=\s*\d+\s*;", line)
        if m:
            msgs[stack[-1]].append(m.group(1))
    return msgs


def series_proto_messages(module_dir: Path) -> dict[str, list]:
    """现网系列协议里的消息和字段。冻结快照还没写时，② 复用认这份协议。"""
    try:
        from profile_yaml import file_path, profile_data, repo_root
    except Exception:  # noqa: BLE001
        return {}
    module_dir = Path(module_dir)
    module = module_dir.parent if module_dir.name == "contract" else module_dir
    series = (
        _change_scalar(module / "change.yaml", "logic_series")
        or _change_scalar(module.parent / "change.yaml", "logic_series")
    )
    if not series:
        return {}
    raw = str(profile_data().get("code_root") or "").strip()
    if not raw:
        return {}
    code_root = Path(raw)
    if not code_root.is_absolute():
        from bootstrap import resolve_workspace_path
        code_root = resolve_workspace_path(raw)
    path = file_path(code_root, "common_proto", series=series)
    if path is None or not path.is_file():
        return {}
    try:
        return _proto_field_names(read_text(path))
    except OSError:
        return {}


def baseline_message_names(module_dir: Path) -> set[str]:
    """环境已落基线的消息名集合（复用判定唯一实现）。"""
    return set(baseline_messages(module_dir))

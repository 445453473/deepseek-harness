# -*- coding: utf-8 -*-
"""blueprint 客户端交卷检查脚本。

检查 blueprint/client 下 M-client-*.md 的结构
（存在 / 非空 / 无真实占位），核对 M-client-protocol.md §4.1 局内 Cmd
清单与 cmd/*.md。不与原需求、brief 的 FGUI交付清单对账。

缺口写入 blueprint/runtime/client_check_gaps.md；stdout 打印结论与 READ report=。

用法：
    py -3 tool-client-check.py --module-dir run/<module>

退出码：0 无缺口；1 有缺口。
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover - 无 PyYAML 时只走显式 10001 回退
    yaml = None

_BJT = timezone(timedelta(hours=8))

# (type, 相对 client 目录的文件名)
CLIENT_FILES = [
    ("client-define", "M-client-define.md"),
    ("client-game-data", "M-client-game-data.md"),
    ("client-protocol", "M-client-protocol.md"),
    ("client-cmd", "M-client-cmd.md"),
    ("client-interaction", "M-client-interaction.md"),
]

_UI_ID = re.compile(r"^UI-\d+$")
_STEP = re.compile(r"^\d+$")
_NAME = re.compile(r"[A-Za-z_]\w*")
_TEMPLATE_TOKEN = re.compile(r"\{[A-Za-z_]+\}|<!--")
_IDENT = re.compile(r"`([A-Za-z_]\w*)`")
_EMPTY_BIND = {"", "-", "—", "－", "未写明"}
_SHOW_COLS = (
    "UI", "步", "功能点", "关联原子项", "时机", "事件", "监听类",
    "控件类", "赋值", "参数",
)
_SHOW_ALWAYS = ("步", "时机", "事件", "监听类", "控件类", "赋值", "参数")
_CLEAR_COLS = ("UI", "步", "时机", "事件", "监听类", "控件类", "赋值")
_CLEAR_MARK = ("关闭", "不可见", "清空", "selectedIndex", ".text", ".skin", "KW_")

_PLACEHOLDER = re.compile(r"TBD|\?\?\?|待补充|待确认|\{\{")
_TS_CELL = re.compile(r"`?([A-Za-z_]\w*)\.ts`?")
_MSG_CELL = re.compile(r"`?(Msg[A-Za-z_]\w*)`?")
_HEADING = re.compile(r"^(#{1,6})\s")
_SEPARATOR = re.compile(r"^\|[\s\-:|]+\|$")
_CARD_ID = r"(?!AT-ST-|FP-ST-)[A-Z][A-Z0-9]*-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d+"
_UI_HEAD = re.compile(rf"^###\s+`?((?:UI-[\w-]+)|(?:{_CARD_ID}))`?\s*(.*)$")
_STEP_HEAD = re.compile(
    r"^(\d+)\.\s+\*\*S(\d+)\s+(.+?)\*\*\s*[（(]\s*`?([A-Za-z0-9_-]+)`?\s*[）)]\s*$")
_FIELD_LINE = re.compile(r"^\s+-\s*([^：:]+?)[：:]\s*(.*)$")
_STEP_TYPES = ("显示", "解除", "继续", "退出")
_METHOD_CALL = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+\([^)]*\)")


def _heading_level(line: str) -> int:
    m = _HEADING.match(line)
    return len(m.group(1)) if m else 0


def _read_lines(path: Path) -> list:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def _is_anchor(line: str) -> bool:
    """交卷锚点行 / 规则描述行不算占位。"""
    if "禁止" in line:
        return True
    return "无" in line and _PLACEHOLDER.search(line) is not None


_FENCED = re.compile(r"```.*?```", re.S)
_INLINE = re.compile(r"`[^`]*`")


def _has_template_token(text: str) -> bool:
    """只看正文；代码块和行内代码里的 {seat} 是交付接口，不是未填占位。"""
    return _TEMPLATE_TOKEN.search(_INLINE.sub("", _FENCED.sub("", text))) is not None


def _placeholder_hits(path: Path) -> list:
    hits = []
    for no, line in enumerate(_read_lines(path), 1):
        if _PLACEHOLDER.search(line) and not _is_anchor(line):
            hits.append((no, line.strip()))
    return hits


def _slice_section(lines: list, keyword: str):
    """取标题含 keyword 的章节正文；同级或更高级标题即终止。"""
    for i, line in enumerate(lines):
        if _HEADING.match(line) and keyword in line:
            level = _heading_level(line)
            body = []
            for nxt in lines[i + 1:]:
                nxt_level = _heading_level(nxt)
                if nxt_level and nxt_level <= level:
                    break
                body.append(nxt)
            return body
    return None


def _table_rows(body: list) -> list:
    rows = []
    for line in body:
        s = line.strip()
        if not s.startswith("|") or _SEPARATOR.match(s):
            continue
        rows.append([c.strip() for c in s.strip("|").split("|")])
    return rows


def _data_rows(body: list) -> list:
    rows = _table_rows(body)
    if rows and ("文件" in rows[0][0] or "name" in rows[0][0] or "index" in rows[0][0]):
        rows = rows[1:]
    return rows


def _in_game_cmds(client_dir: Path):
    """返回 (items, err)；items = [(Cmd 文件名 stem, Msg 名或 None)]。"""
    proto = client_dir / "M-client-protocol.md"
    if not proto.is_file():
        return None, "M-client-protocol.md 不存在，无法解析 §4.1"
    lines = _read_lines(proto)
    body = _slice_section(lines, "4.1 局内 Cmd") or _slice_section(lines, "局内 Cmd")
    if body is None:
        return None, "未找到 M-client-protocol.md §4.1 局内 Cmd 清单章节"
    rows = _data_rows(body)
    if not rows:
        return None, "M-client-protocol.md §4.1 表格为空"
    items = []
    for cells in rows:
        joined = " ".join(cells)
        m = _TS_CELL.search(joined)
        if not m:
            continue
        mm = _MSG_CELL.search(joined)
        items.append((m.group(1), mm.group(1) if mm else None))
    if not items:
        return None, "M-client-protocol.md §4.1 未解析到 Cmd 行"
    return items, None


def _gap(kind: str, detail: str) -> dict:
    return {"type": "client-interaction", "kind": kind, "detail": detail}


def _client_identity() -> tuple[str, str]:
    """从 change.yaml 取 PlayKey 与协议层玩法 token（logic_game 的 PascalCase）。"""
    common = _repo_root() / "scripts/common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from bootstrap import workspace_root
    change = workspace_root() / "run/change.yaml"
    if yaml is None or not change.is_file():
        return "", ""
    try:
        data = yaml.safe_load(change.read_text(encoding="utf-8", errors="replace")) or {}
    except (OSError, yaml.YAMLError):
        return "", ""
    gi = data.get("game_info") or {}
    play_key = str(gi.get("play_key") or "").strip()
    logic_game = str(gi.get("logic_game") or "").strip()
    token = "".join(part.capitalize() for part in logic_game.split("_")) if logic_game else ""
    return play_key, token


def _cmd_naming_gaps(client_dir: Path, gaps: list) -> None:
    """校验 §4.1 Cmd 类名/文件名：{PlayKey}{语义}Cmd，语义不得含协议层玩法 token。"""
    play_key, play_token = _client_identity()
    if not play_key:
        return
    proto = client_dir / "M-client-protocol.md"
    if not proto.is_file():
        return
    body = _slice_section(_read_lines(proto), "4.1 局内 Cmd") or _slice_section(_read_lines(proto), "局内 Cmd")
    if body is None:
        return
    seen: set[str] = set()
    for cells in _data_rows(body):
        joined = " ".join(cells)
        file_match = re.search(r"`([A-Za-z_]\w*Cmd\.ts)`", joined)
        class_match = re.search(r"`([A-Za-z_]\w*Cmd)`", joined)
        if not class_match:
            continue
        class_name = class_match.group(1)
        file_name = file_match.group(1) if file_match else ""
        if play_token and play_token.lower() in class_name.lower():
            gaps.append(_gap("bad_cmd_naming",
                             "Cmd 类名包含协议层玩法 token %s：%s" % (play_token, class_name)))
        if not class_name.startswith(play_key):
            gaps.append(_gap("bad_cmd_naming",
                             "Cmd 类名未以 PlayKey %s 开头：%s" % (play_key, class_name)))
        if not class_name.endswith("Cmd"):
            gaps.append(_gap("bad_cmd_naming", "Cmd 类名未以 Cmd 结尾：%s" % class_name))
        if file_name and file_name != class_name + ".ts":
            gaps.append(_gap("bad_cmd_naming",
                             "Cmd 文件名与类名不一致：%s != %s.ts" % (file_name, class_name)))
        if class_name in seen:
            gaps.append(_gap("duplicate_cmd_class", "Cmd 类名重复：%s" % class_name))
        seen.add(class_name)


def _write_back(path: Path, original: str, updated: str) -> bool:
    """写回原文。换行与读入时一致，内容没变则不写。"""
    updated_lf = updated.replace("\r\n", "\n")
    if updated_lf == original.replace("\r\n", "\n"):
        return False
    if "\r\n" in original:
        updated_lf = updated_lf.replace("\n", "\r\n")
    path.write_bytes(updated_lf.encode("utf-8"))
    return True


def _set_kv_row(text: str, key: str, value: str) -> str:
    """替换 `| key | ... |` 的值。key 不带反引号。"""
    pattern = re.compile(r"^(\| %s \|)[^\n]*" % re.escape(key), re.M)
    return pattern.sub("| %s | %s |" % (key, value), text, count=1)


def _append_define_event(text: str, play_key: str, member: str, msg: str) -> tuple:
    """在定义表 §4 末行后加一条事件。已有则不改。找不到表则不改。"""
    event = "%sGameEvent.%s" % (play_key, member)
    if event in text:
        return text, True
    marker = "## 4. 事件枚举"
    start = text.find(marker)
    if start < 0:
        return text, False
    rest = text[start + len(marker):]
    nxt = re.search(r"\n## ", rest)
    end = start + len(marker) + (nxt.start() if nxt else len(rest))
    lines = text[start:end].split("\n")
    last = None
    for i, line in enumerate(lines):
        if line.startswith("|") and "---" not in line and "枚举成员" not in line:
            last = i
    if last is None:
        return text, False
    row = (
        "| `D-EVT-%s` | `%s` | `\"%s\"` | 服务端下发后派发，供界面监听 | 收口按 `%s` 补 |"
        % (member, event, member, msg)
    )
    lines.insert(last + 1, row)
    return text[:start] + "\n".join(lines) + text[end:], True


def _patch_cmd_doc(text: str, play_key: str, event: str) -> str:
    """把一份命令稿里写死的「缺口」派发改成算出的事件。"""
    text = re.sub(r"> 事件缺口：[^\n]*", "> 事件：`%s`，收口按消息名补。" % event, text, count=1)
    text = _set_kv_row(text, "事件名", "`%s`" % event)
    text = _set_kv_row(text, "定义文件", "`config/%sGameDefine.ts`" % play_key)
    text = _set_kv_row(text, "dispatch", "`this.dispatch(%s, data)`" % event)
    text = re.sub(
        r"缺口：无事件常量，[^|\n]*",
        "`this.dispatch(%s, data)` " % event,
        text,
        count=1,
    )
    text = re.sub(
        r"(\| `[^`]+` \| )缺口（[^|]*）( \|)",
        lambda m: m.group(1) + ("`@gf.listen(%s)`" % event) + m.group(2),
        text,
        count=1,
    )
    text = text.replace(
        "事件绑定待 define §4 补事件后写 `@gf.listen({EventName})`",
        "`@gf.listen(%s)`" % event,
    )
    text = text.replace(
        "事件绑定待 define §4 补事件后再写 `@gf.listen`",
        "`@gf.listen(%s)`" % event,
    )
    return text


def _patch_lines_mentioning(text: str, msg: str, event: str) -> str:
    """索引和交互里，只改提到这条消息的缺口行和事件来源。字段引用不动。"""
    out = []
    for line in text.split("\n"):
        if msg in line and "缺口" in line:
            line = re.sub(r"缺口（[^）]*）", "`%s`" % event, line)
            line = line.replace("（事件缺口）", "")
            line = line.replace(
                "事件绑定待 define §4 补事件后再写 `@gf.listen`",
                "`@gf.listen(%s)`" % event,
            )
            line = line.replace(
                "事件绑定待 define §4 补事件后写 `@gf.listen({EventName})`",
                "`@gf.listen(%s)`" % event,
            )
        if "事件：" in line and ("`%s`" % msg) in line:
            line = line.replace("`%s`" % msg, "`%s`" % event)
        if ("事件来源：%s" % msg) in line:
            line = line.replace("事件来源：%s" % msg, "事件来源：%s" % event)
        out.append(line)
    return "\n".join(out)


def _dispatch_needs_fill(text: str) -> bool:
    """§2 dispatch 没有 this.dispatch，也不是明确的「无」。"""
    match = re.search(r"^\| dispatch \|([^\n]*)", text, re.M)
    if not match:
        return False
    cell = match.group(1).strip().strip("|").strip()
    if "this.dispatch(" in cell:
        return False
    if cell.startswith("无") or cell.startswith("`无"):
        return False
    return True


def _fill_missing_cmd_events(client_dir: Path, play_key: str, gaps: list) -> list:
    """服务端下发的命令稿把派发写成缺口时，按 PlayKey + 去掉 Msg 的消息名补事件。

    客户端上抛没有 cmd/Msg*.md，不会进这里。dispatch 已是 this.dispatch 或明确写「无」的不改。
    """
    cmd_dir = client_dir / "cmd"
    if not cmd_dir.is_dir():
        return []
    notes = []
    define_path = client_dir / "M-client-define.md"
    index_path = client_dir / "M-client-cmd.md"
    interaction_path = client_dir / "M-client-interaction.md"

    def _load(path: Path) -> tuple:
        if not path.is_file():
            return "", ""
        raw = path.read_text(encoding="utf-8")
        return raw, raw.replace("\r\n", "\n")

    define_raw, define_text = _load(define_path)
    index_raw, index_text = _load(index_path)
    interaction_raw, interaction_text = _load(interaction_path)
    for path in sorted(cmd_dir.glob("Msg*.md")):
        original = path.read_text(encoding="utf-8")
        body = original.replace("\r\n", "\n")
        if not _dispatch_needs_fill(body):
            continue
        msg = path.stem
        if len(msg) <= 3:
            continue
        if not play_key:
            gaps.append({
                "type": "client-cmd",
                "kind": "cmd_dispatch_missing",
                "detail": "%s §2 派发是缺口，change.yaml 没有 play_key，无法补事件" % path.name,
            })
            continue
        member = play_key + msg[3:]
        event = "%sGameEvent.%s" % (play_key, member)
        if define_text:
            updated_define, ok = _append_define_event(define_text, play_key, member, msg)
            if not ok:
                gaps.append({
                    "type": "client-define",
                    "kind": "cmd_event_table_missing",
                    "detail": "M-client-define.md §4 没有事件表，无法为 %s 补 %s" % (msg, event),
                })
                continue
            define_text = updated_define
        updated = _patch_cmd_doc(body, play_key, event)
        _write_back(path, original, updated)
        if index_text:
            index_text = _patch_lines_mentioning(index_text, msg, event)
        if interaction_text:
            interaction_text = _patch_lines_mentioning(interaction_text, msg, event)
        notes.append("补 %s → %s" % (msg, event))
    if define_raw:
        _write_back(define_path, define_raw, define_text)
    if index_raw:
        _write_back(index_path, index_raw, index_text)
    if interaction_raw:
        _write_back(interaction_path, interaction_raw, interaction_text)
    return notes


def _cell(cells: list, index: int) -> str:
    if index is None or index >= len(cells):
        return ""
    return cells[index].strip().strip("`")


def _repo_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if ((parent / "SKILL.md").is_file() and (parent / "scripts").is_dir()):
            return parent
    return Path(__file__).resolve().parents[4]


def _event_names() -> set:
    root_dir = _repo_root()
    common = root_dir / "scripts/common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    profile = ""
    template_id = "10001"
    family = ""
    try:
        import profile_yaml
        profile = str(profile_yaml.project_profile(root_dir) or "").strip()
        if profile:
            contract = profile_yaml.contract_section("client", root=root_dir)
            knowledge = contract.get("knowledge") or {}
            family = str(knowledge.get("family") or profile)
            template_id = str(knowledge.get("default_template_id") or template_id)
    except Exception:  # noqa: BLE001
        profile = ""
    if not profile:
        return set()
    from pack import knowledge_root

    del family
    root = knowledge_root(profile) / "frameworks" / "client"
    path = None
    from bootstrap import workspace_root
    change = workspace_root() / "run/change.yaml"
    baseline = ""
    if yaml is not None and change.is_file():
        try:
            data = yaml.safe_load(change.read_text(encoding="utf-8", errors="replace")) or {}
        except (OSError, yaml.YAMLError):
            data = {}
        baseline = str(((data.get("project_info") or {}).get("baseline_game_id")) or "").strip()
    # 优先读 baseline_game_id 对应的模板卡
    if baseline:
        candidate = root / baseline / "step" / "fw-step-event.md"
        if candidate.is_file():
            path = candidate
    # 模板卡缺失时显式回退 contract 默认模板，不按目录排序猜
    if path is None:
        candidate = root / template_id / "step" / "fw-step-event.md"
        if candidate.is_file():
            path = candidate
    if path is None:
        return set()
    names = set()
    for cells in _table_rows(_read_lines(path)):
        if not cells:
            continue
        # 首列可能是单个事件，也可能是 `SpecfData` / `SpecfPower` 这类合并单元格；
        # 取该列全部反引号标识符，避免漏掉基座事件。
        names.update(re.findall(r"`([A-Za-z_]\w*)`", cells[0]))
    return names


def _is_local_event(cell: str) -> bool:
    return cell.strip().strip("`") == "本端"


_ASSIGN_CALL = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+\s*=")


def _is_delivery_call(cell: str) -> bool:
    if any(tok in cell for tok in ("selectedIndex", ".text", ".skin", ".playing", ".visible",
                                   "KW_Ani_", "KW_Text_", "dice01", "dice02",
                                   "gearIcon", "gearText", "gearXY", "gearDisplay")):
        return True
    if _ASSIGN_CALL.search(cell):
        return True
    if "调用" in cell and re.search(r"[A-Za-z_]\w{2,}", cell):
        return True
    return False


def _check_event(gaps: list, ui: str, step: str, event: str, events: set) -> None:
    event_names = _IDENT.findall(event) or _NAME.findall(event)
    if not _is_local_event(event) and (not event_names or any(name not in events for name in event_names)):
        gaps.append(_gap("bad_event", "%s 步 %s 的事件不在 fw-step-event.md，也不是本端" % (ui, step or "?")))


def _check_listener(gaps: list, ui: str, step: str, listener: str) -> None:
    if not _NAME.search(listener):
        gaps.append(_gap("bad_listener", "%s 步 %s 的监听类没有类名" % (ui, step or "?")))


def _is_clear_assign(cell: str) -> bool:
    return any(tok in cell for tok in _CLEAR_MARK) or _is_delivery_call(cell)


def _coverage_atoms(client_dir: Path) -> dict:
    """从模块文档业务表读取 row_id -> atoms（无索引时返回空）。"""
    S = _stage_lib()
    out: dict[str, list[str]] = {}
    for _type_name, filename in CLIENT_FILES:
        path = client_dir / filename
        if not path.is_file():
            continue
        parsed = S.parse_module_doc(path)
        for row in parsed["coverage"]:
            atom = row.get("atom") or ""
            rid = row.get("row_id") or ""
            if not rid or not atom or atom in ("共享", "—"):
                continue
            out.setdefault(rid, [])
            if atom not in out[rid]:
                out[rid].append(atom)
    return out


def _ui_table(client_dir: Path):
    path = client_dir / "M-client-ui.md"
    if not path.is_file():
        return None, "M-client-ui.md 不存在"
    body = _slice_section(_read_lines(path), "1. 交付赋值")
    if body is None:
        return None, "M-client-ui.md 未找到「1. 交付赋值」"
    rows = _table_rows(body)
    if not rows:
        return None, "M-client-ui.md §1 没有表"
    # 新结构业务表首列是 ID（值即 UI-*）；旧检查按 UI 列名读取，这里做兼容映射。
    if "ID" in rows[0] and "UI" not in rows[0]:
        rows[0][rows[0].index("ID")] = "UI"
    return rows, None


def _header_index(gaps: list, rows: list, cols: tuple, title: str):
    if not rows:
        gaps.append(_gap("header_missing", "M-client-interaction.md %s 没有表" % title))
        return None
    header = rows[0]
    missing_cols = [name for name in cols if name not in header]
    if missing_cols:
        gaps.append(_gap("header_missing", "%s 缺列：%s" % (title, "、".join(missing_cols))))
        return None
    return {name: header.index(name) for name in cols}


_UI_ID_FLEX = re.compile(r"^UI-[\w-]+$")


def _section_has_table(body: list) -> bool:
    rows = _table_rows(body)
    return bool(rows and "UI" in rows[0] and "步" in rows[0])


def _norm_field_key(key: str) -> str:
    return re.sub(r"\s+", "", key).replace("→", "->")


def _field(step: dict, *names: str) -> str:
    for name in names:
        values = step["fields"].get(_norm_field_key(name))
        if values:
            return values[0]
    return ""


def _is_method_call(value: str) -> bool:
    return bool(_METHOD_CALL.search(value or ""))


def _parse_interaction_blocks(body: list) -> list:
    """解析 `### UI-*` 步骤卡：卡头 `>` 元数据 + 顶级有序步骤 + 嵌套字段。"""
    blocks: list[dict] = []
    current_ui = None
    current_step = None
    for line in body:
        m = _UI_HEAD.match(line)
        if m:
            current_ui = {"id": m.group(1), "title": m.group(2).strip(),
                          "meta": {}, "steps": []}
            blocks.append(current_ui)
            current_step = None
            continue
        if line.startswith("## "):
            current_ui = None
            current_step = None
            continue
        if current_ui is None:
            continue
        if line.lstrip().startswith(">"):
            text = line.lstrip().lstrip(">").strip()
            if "：" in text:
                key, value = text.split("：", 1)
                current_ui["meta"][key.strip()] = value.strip()
            continue
        m = _STEP_HEAD.match(line)
        if m:
            num, s, title, rid = m.groups()
            current_step = {
                "list_no": int(num), "s": int(s), "title": title.strip(),
                "id": rid.strip(), "fields": {}, "extra": [],
            }
            current_ui["steps"].append(current_step)
            continue
        if current_step is None:
            continue
        fm = _FIELD_LINE.match(line)
        if fm:
            key = _norm_field_key(fm.group(1))
            current_step["fields"].setdefault(key, []).append(fm.group(2).strip())
        elif line.strip().startswith("-"):
            current_step["extra"].append(line.strip())
    return blocks


def _is_step_card(ui: str) -> bool:
    return bool(_UI_ID_FLEX.match(ui or "") or re.fullmatch(_CARD_ID, ui or ""))


def _expected_step_id(ui: str, step: int) -> str:
    if ui.startswith("UI-"):
        group = ui[3:]
        if group.isdigit():
            return "I-UI-%s-%d" % (group, step)
        return "I-%s-%d" % (group, step)
    return "%s-%d" % (ui, step)


def _check_step_block(
    block: dict, gaps: list, events: set, require_meta: bool,
) -> bool:
    """校验一个 UI 步骤卡；返回是否至少有一个解除/继续/退出步骤。"""
    ui = block["id"]
    if not _is_step_card(ui):
        gaps.append(_gap("bad_row", "步骤卡不是原子或 UI-*：%s" % (ui or "空")))
        return False
    if not block["steps"]:
        gaps.append(_gap("empty_ui", "%s 没有步骤" % ui))
        return False
    if require_meta:
        if not block["meta"].get("功能点") or not block["meta"].get("关联原子项"):
            gaps.append(_gap("empty_cell", "%s 卡头缺功能点或关联原子项" % ui))
    has_clear = False
    for index, step in enumerate(block["steps"], 1):
        if step["list_no"] != index or step["s"] != index:
            gaps.append(_gap(
                "bad_step", "%s 第 %d 步序号应为 %d，实际列表号 %d / S%d"
                % (ui, index, index, step["list_no"], step["s"])))
        expected_id = _expected_step_id(ui, index)
        if step["id"] != expected_id:
            gaps.append(_gap(
                "bad_step", "%s 第 %d 步 ID 应为 %s，实际 %s"
                % (ui, index, expected_id, step["id"] or "空")))
        for key in ("条件", "动作", "赋值", "控件"):
            if not _field(step, key):
                gaps.append(_gap("empty_cell", "%s S%d 缺「%s」" % (ui, index, key)))
        assign = _field(step, "赋值")
        if assign and not assign.startswith("无（") \
                and not _is_delivery_call(assign) and not _is_method_call(assign):
            gaps.append(_gap("unknown_method", "%s S%d 的赋值不是交付赋值/方法调用" % (ui, index)))
        event_listen = _field(step, "事件->监听", "事件→监听", "事件")
        if not event_listen:
            gaps.append(_gap("empty_cell", "%s S%d 缺「事件 → 监听」" % (ui, index)))
        else:
            parts = re.split(r"\s*(?:->|→)\s*", event_listen, maxsplit=1)
            _check_event(gaps, ui, str(index), parts[0].strip(), events)
            if len(parts) < 2 or not parts[1].strip():
                gaps.append(_gap("bad_listener", "%s S%d 缺监听类" % (ui, index)))
            else:
                _check_listener(gaps, ui, str(index), parts[1].strip())
        step_type = _field(step, "类型") or "显示"
        if step_type not in _STEP_TYPES:
            gaps.append(_gap("bad_step", "%s S%d 类型非法：%s" % (ui, index, step_type)))
        if step_type in ("解除", "继续", "退出"):
            has_clear = True
    return has_clear


def _check_interaction_steps(module_dir: Path, lines: list, client_dir: Path, gaps: list) -> str:
    show_body = _slice_section(lines, "1. 交互步骤")
    if show_body is None:
        show_body = _slice_section(lines, "1. 显示")
    if show_body is None:
        gaps.append(_gap("section_missing", "M-client-interaction.md 未找到「1. 交互步骤」"))
        return "章节缺失"
    blocks = _parse_interaction_blocks(show_body)
    if not blocks:
        return "0"
    events = _event_names()
    seen = []
    for block in blocks:
        ui = block["id"]
        if _is_step_card(ui):
            seen.append(ui)
        has_clear = _check_step_block(block, gaps, events, require_meta=True)
        if not has_clear:
            gaps.append(_gap("bad_clear", "%s 缺少解除/继续/退出步骤" % ui))
    duplicated = sorted({ui for ui in seen if seen.count(ui) > 1})
    for ui in duplicated:
        gaps.append(_gap("duplicate_step_card", "步骤卡 %s 重复" % ui))
    extra_body = _slice_section(lines, "2. 无 FGUI")
    if extra_body is not None:
        for block in _parse_interaction_blocks(extra_body):
            _check_step_block(block, gaps, events, require_meta=False)
    return str(len(seen))


def _check_interaction(module_dir: Path, client_dir: Path, gaps: list) -> str:
    path = client_dir / "M-client-interaction.md"
    if not path.is_file():
        return "缺失"
    text = path.read_text(encoding="utf-8", errors="replace")
    if "本次无变更" in text:
        return "本次无变更"
    if _has_template_token(text):
        gaps.append(_gap("template_token", "M-client-interaction.md 残留花括号或注释占位"))
    lines = text.splitlines()
    legacy_body = _slice_section(lines, "1. 显示")
    if legacy_body is not None and _section_has_table(legacy_body):
        return _check_interaction_legacy(module_dir, client_dir, gaps)
    return _check_interaction_steps(module_dir, lines, client_dir, gaps)


def _check_interaction_legacy(module_dir: Path, client_dir: Path, gaps: list) -> str:
    ui_rows, ui_err = _ui_table(client_dir)
    if ui_err:
        ui_rows = None
    path = client_dir / "M-client-interaction.md"
    if not path.is_file():
        return "缺失"
    text = path.read_text(encoding="utf-8", errors="replace")
    if "本次无变更" in text:
        return "本次无变更"
    if _has_template_token(text):
        gaps.append(_gap("template_token", "M-client-interaction.md 残留花括号或注释占位"))
    lines = text.splitlines()
    show_body = _slice_section(lines, "1. 显示")
    clear_body = _slice_section(lines, "2. 解除")
    if show_body is None:
        gaps.append(_gap("section_missing", "M-client-interaction.md 未找到「1. 显示」"))
        return "章节缺失"
    show_rows = _table_rows(show_body)
    index = _header_index(gaps, show_rows, _SHOW_COLS, "§1")
    if index is None:
        return "表头不完整"
    events = _event_names()
    seen = []
    seen_steps = set()
    for cells in show_rows[1:]:
        ui = _cell(cells, index["UI"])
        step = _cell(cells, index["步"])
        if ui == "基座":
            if not _STEP.match(step) or int(step) < 1:
                gaps.append(_gap("bad_row", "§1 基座行的步不是正整数：%s" % (step or "空")))
                continue
            for name in _SHOW_ALWAYS:
                if not _cell(cells, index[name]):
                    gaps.append(_gap("empty_cell", "基座 步 %s 的「%s」为空" % (step, name)))
            if step == "1":
                if not _cell(cells, index["功能点"]) or not _cell(cells, index["关联原子项"]):
                    gaps.append(_gap("empty_cell", "基座 步 1 的功能点或关联原子项为空"))
            elif _cell(cells, index["功能点"]) or _cell(cells, index["关联原子项"]):
                gaps.append(_gap("bad_row", "基座 步 %s 的功能点、关联原子项应留空" % step))
            _check_event(gaps, ui, step, _cell(cells, index["事件"]), events)
            _check_listener(gaps, ui, step, _cell(cells, index["监听类"]))
            if not _is_delivery_call(_cell(cells, index["赋值"])):
                gaps.append(_gap("unknown_method", "基座 步 %s 的赋值不是交付赋值" % step))
            continue
        if not _UI_ID.match(ui):
            gaps.append(_gap("bad_row", "§1 数据行 UI 不是 UI-*：%s" % (ui or "空")))
            continue
        if not _STEP.match(step):
            gaps.append(_gap("bad_row", "%s 的步不是正整数：%s" % (ui, step or "空")))
            continue
        key = (ui, step)
        if key in seen_steps:
            gaps.append(_gap("duplicate_ui", "交互详设 %s 步 %s 重复" % (ui, step)))
        seen_steps.add(key)
        for name in _SHOW_ALWAYS:
            if not _cell(cells, index[name]):
                gaps.append(_gap("empty_cell", "%s 步 %s 的「%s」为空" % (ui, step, name)))
        if step == "1":
            seen.append(ui)
            if not _cell(cells, index["功能点"]) or not _cell(cells, index["关联原子项"]):
                gaps.append(_gap("empty_cell", "%s 步 1 的功能点或关联原子项为空" % ui))
        elif _cell(cells, index["功能点"]) or _cell(cells, index["关联原子项"]):
            gaps.append(_gap("bad_row", "%s 步 %s 的功能点、关联原子项应留空" % (ui, step)))
        _check_event(gaps, ui, step, _cell(cells, index["事件"]), events)
        _check_listener(gaps, ui, step, _cell(cells, index["监听类"]))
        if not _is_delivery_call(_cell(cells, index["赋值"])):
            gaps.append(_gap("unknown_method", "%s 步 %s 的赋值不是交付赋值" % (ui, step)))
    expected = []
    by_ui = {}
    coverage = _coverage_atoms(client_dir)
    if ui_rows:
        ui_header = ui_rows[0]
        if "UI" in ui_header:
            ui_index = ui_header.index("UI")
            for cells in ui_rows[1:]:
                ui = _cell(cells, ui_index)
                if not _UI_ID.match(ui):
                    continue
                expected.append(ui)
                by_ui[ui] = coverage.get(ui, [])
    if ui_rows and seen != expected:
        missing = [ui for ui in expected if ui not in seen]
        extra = [ui for ui in seen if ui not in expected]
        duplicated = sorted({ui for ui in seen if seen.count(ui) > 1})
        for ui in missing:
            gaps.append(_gap("missing_ui", "交付赋值 %s 在交互详设中没有步 1" % ui))
        for ui in extra:
            gaps.append(_gap("extra_ui", "交互详设 %s 不是交付赋值行" % ui))
        for ui in duplicated:
            gaps.append(_gap("duplicate_ui", "交互详设 %s 步 1 重复" % ui))
        if not missing and not extra and not duplicated:
            gaps.append(_gap("order_mismatch", "交互详设步 1 的 UI 顺序与交付赋值不一致"))
    for cells in show_rows[1:]:
        ui = _cell(cells, index["UI"])
        if _cell(cells, index["步"]) != "1":
            continue
        atoms = by_ui.get(ui)
        if not coverage or atoms is None:
            continue
        got = set(_ATOM_ID.findall(_cell(cells, index["关联原子项"])))
        want = set(atoms)
        if got != want:
            gaps.append(_gap("atom_mismatch", "%s 的关联原子项与交付赋值不一致" % ui))
    cleared = set()
    if clear_body is None:
        gaps.append(_gap("section_missing", "M-client-interaction.md 未找到「2. 解除」"))
    else:
        clear_rows = _table_rows(clear_body)
        clear_index = _header_index(gaps, clear_rows, _CLEAR_COLS, "§2")
        if clear_index is not None:
            for cells in clear_rows[1:]:
                ui = _cell(cells, clear_index["UI"])
                step = _cell(cells, clear_index["步"])
                if not _UI_ID.match(ui):
                    gaps.append(_gap("bad_row", "§2 数据行 UI 不是 UI-*：%s" % (ui or "空")))
                    continue
                if not _STEP.match(step):
                    gaps.append(_gap("bad_row", "%s 解除步不是正整数：%s" % (ui, step or "空")))
                    continue
                for name in _CLEAR_COLS:
                    if not _cell(cells, clear_index[name]):
                        gaps.append(_gap("empty_cell", "%s 解除步 %s 的「%s」为空" % (ui, step, name)))
                _check_event(gaps, ui, step, _cell(cells, clear_index["事件"]), events)
                _check_listener(gaps, ui, step, _cell(cells, clear_index["监听类"]))
                assign = _cell(cells, clear_index["赋值"])
                if assign.strip() in {"—", "-", "－"} or not _is_clear_assign(assign):
                    gaps.append(_gap("bad_clear", "%s 解除步 %s 应写交互前默认值或打开方关闭" % (ui, step)))
                cleared.add(ui)
    for ui in seen:
        if ui not in cleared:
            gaps.append(_gap("bad_clear", "%s 改过控件，解除里没有步骤" % ui))
    return "%d / %d" % (len(seen), len(expected))


_ATOM_ID = re.compile(_CARD_ID)

def _yaml_field(text: str, key: str) -> str:
    m = re.search(r"(?m)^[ \t]*" + re.escape(key) + r":\s*[\"']?([^\"'\n#]+)", text)
    return m.group(1).strip() if m else ""


def _overlay(module_dir: Path):
    text = ""
    for path in (module_dir / "change.yaml", module_dir.parent / "change.yaml"):
        if path.is_file():
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            break
    if not text:
        return None
    game_id = _yaml_field(text, "game_id")
    play_mode_id = _yaml_field(text, "play_mode_id")
    baseline_label = _yaml_field(text, "baseline_label")
    game_label = _yaml_field(text, "game_label") or _yaml_field(text, "game_name")
    if not play_mode_id or not game_id or play_mode_id == game_id:
        return None
    if not baseline_label or not game_label:
        return None
    return {"baseline_label": baseline_label, "game_label": game_label}


def _overlay_gaps(module_dir: Path, client_dir: Path) -> list:
    ov = _overlay(module_dir)
    if not ov:
        return []
    gaps = []
    corpus = []
    for type_name, filename in CLIENT_FILES:
        path = client_dir / filename
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        corpus.append(text)
        missing = []
        if ov["baseline_label"] not in text:
            missing.append(ov["baseline_label"])
        if ov["game_label"] not in text:
            missing.append(ov["game_label"])
        if missing:
            gaps.append({
                "type": type_name,
                "kind": "overlay_label_missing",
                "detail": "缺标签 %s：blueprint/client/%s" % (" / ".join(missing), filename),
            })
    return gaps


def _asset_root_gaps(module_dir: Path, client_dir: Path) -> list:
    """客户端资产路径必须是 assets/<client_res_id>，不能用服务端 game_id。"""
    text = ""
    for path in (module_dir / "change.yaml", module_dir.parent / "change.yaml"):
        if path.is_file():
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            break
    if not text:
        return []
    client_res_id = _yaml_field(text, "client_res_id")
    if not client_res_id:
        return []
    gaps = []
    pat = re.compile(r"assets/(\d{4,})")
    for type_name, filename in CLIENT_FILES:
        path = client_dir / filename
        if not path.is_file():
            continue
        for no, line in enumerate(_read_lines(path), 1):
            for m in pat.finditer(line):
                if m.group(1) != client_res_id:
                    gaps.append({
                        "type": type_name,
                        "kind": "asset_root_mismatch",
                        "detail": "%s:%d 客户端资产目录 assets/%s != client_res_id=%s"
                        % (filename, no, m.group(1), client_res_id),
                    })
    return gaps


def _scope_gaps(module_dir: Path) -> list:
    """从新 change set 生成 client_scope.yaml / M-client-scope.md，并校验归属键。"""
    root = _repo_root()
    path = str(root / "scripts/client")
    if path not in sys.path:
        sys.path.insert(0, path)
    import client_scope_lib as L
    import client_artifact_lib as A
    change_path = module_dir / "blueprint/runtime/client_change_set.yaml"
    data = L.read_yaml(change_path)
    changes = data.get("changes") or []
    gaps = []
    if not changes:
        gaps.append({"type": "client-scope", "kind": "scope_change_set_empty",
                     "detail": "client_change_set.yaml 无 changes；先跑 stage/change-set 检查"})
    ident = L.identity(module_dir)
    features = []
    for c in changes:
        owner = str(c.get("owner") or "").replace("`", "").strip()
        if owner in ("缺口", "纯服务端"):
            continue
        if not L.owner_ok(owner, ident):
            gaps.append({"type": "client-scope", "kind": "scope_bad_owner",
                         "detail": "%s 归属键非法：%s" % (c.get("atom") or c.get("row"), owner)})
        features.append({
            "id": c.get("atom") or "",
            "stage": c.get("stage") or "",
            "fp": c.get("fp") or "",
            "owner": owner,
            "base": c.get("base") or "",
            "new": c.get("new") or "",
            "target": c.get("target") or "",
            "target_ref": c.get("target_ref") or {},
            "guard": c.get("guard") or "",
            "code_action": c.get("action") or "",
            "change": c.get("change") or "",
            "status": c.get("status") or "active",
            "merge_mode": c.get("merge_mode") or "",
            "events": list(c.get("events") or []),
            "field_writes": list(c.get("field_writes") or []),
            "code_assertion_ids": list(c.get("code_assertion_ids") or []),
            "evidence": ["%s:%s" % (c.get("doc") or "", c.get("row") or "")],
        })
    modules: dict[str, list[dict]] = {}
    for c in changes:
        owner = str(c.get("owner") or "").replace("`", "").strip()
        if owner in ("缺口", "纯服务端"):
            continue
        modules.setdefault(c.get("doc") or "scope", []).append({
            "归属键": owner,
            "基座落点": c.get("base") or "",
            "新玩法落点": c.get("new") or "",
            "目标代码": c.get("target") or "",
            "目标引用": c.get("target_ref") or {},
            "守卫": c.get("guard") or "",
            "代码动作": c.get("action") or "",
            "当前状态": c.get("current_state") or "",
            "变更类型": c.get("change") or "",
            "状态": c.get("status") or "active",
            "合并策略": c.get("merge_mode") or "",
            "监听事件": list(c.get("events") or []),
            "字段写入": list(c.get("field_writes") or []),
            "断言": list(c.get("code_assertion_ids") or []),
            "证据": c.get("evidence") or "",
            "cells": [c.get("atom") or "", c.get("row") or "", c.get("target") or ""],
        })
    source_hash = ""
    if change_path.is_file():
        source_hash = A.stable_sha256(change_path)
    out = {
        "version": 2,
        "module": module_dir.name,
        "client_res_id": ident.get("client_res_id") or "",
        "generated_at": datetime.now(tz=_BJT).isoformat(timespec="seconds"),
        "generated_by": "tool-client-check",
        "source": {"change_set_sha256": source_hash},
        "features": features,
        "modules": modules,
    }
    scope = module_dir / "blueprint/runtime/client_scope.yaml"
    scope.parent.mkdir(parents=True, exist_ok=True)
    if yaml is not None:
        scope.write_text(yaml.safe_dump(out, allow_unicode=True, sort_keys=False, width=140),
                         encoding="utf-8", newline="\n")
    else:
        scope.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    check = module_dir / "blueprint/runtime/client_scope_check.json"
    check.write_text(json.dumps({"version": 1, "gaps": gaps}, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8", newline="\n")
    md = ["# 客户端归属摘要", "", "- 模块: `%s`" % module_dir.name,
          "- 功能行: %d" % len(features), "- 缺口: %d" % len(gaps), "",
          "| 原子 | 阶段 | 功能点 | 归属键 | 代码动作 | 变更类型 | 证据 |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    for f in features:
        md.append("| `%s` | `%s` | `%s` | %s | `%s` | `%s` | %s |" % (
            f["id"] or "-", f["stage"] or "-", f["fp"] or "-", f["owner"],
            f["code_action"], f["change"], f["evidence"][0]))
    out_md = module_dir / "blueprint/runtime/M-client-scope.md"
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8", newline="\n")
    return gaps


def _skill_generic_gaps(module_dir: Path) -> list:
    """client skill 反定制 v2：动态游戏词表 + profile allow + 示例区 + 覆盖检查。"""
    root = _repo_root()
    tool = root / "scripts/client/tool-client-skill-generic-check.py"
    if not tool.is_file():
        return [{"type": "client-skill", "kind": "skill_generic_tool_missing",
                 "detail": "缺 %s" % tool}]
    report = module_dir / "blueprint/runtime/skill_generic_check.md"
    jout = module_dir / "blueprint/runtime/skill_generic_check.json"
    proc = subprocess.run(
        [sys.executable, str(tool), "--module-dir", str(module_dir),
         "--fail-on", "P0", "--strict-coverage",
         "--out", str(report), "--json-out", str(jout)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(root),
    )
    if proc.returncode == 2:
        return [{"type": "client-skill", "kind": "skill_generic_config_invalid",
                 "detail": (proc.stderr or proc.stdout or "配置错误").strip()[-300:]}]
    if proc.returncode == 3:
        return [{"type": "client-skill", "kind": "skill_generic_scan_incomplete",
                 "detail": (proc.stdout or proc.stderr or "扫描覆盖不完整").strip()[-300:]}]
    if not jout.is_file():
        return [{"type": "client-skill", "kind": "skill_generic_report_missing",
                 "detail": "未生成 %s" % jout}]
    try:
        data = json.loads(jout.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [{"type": "client-skill", "kind": "skill_generic_report_invalid",
                 "detail": str(exc)}]
    gaps = []
    for item in data.get("findings") or []:
        if item.get("waived") or item.get("severity") != "P0":
            continue
        gaps.append({
            "type": "client-skill",
            "kind": "skill_generic_" + str(item.get("rule") or "token").lower(),
            "detail": "[P0][%s] %s:%s `%s` — %s (source=%s)" % (
                item.get("rule"), item.get("file"), item.get("line"),
                item.get("token"), item.get("context", "")[:120], item.get("source")),
        })
    coverage = data.get("coverage") or {}
    if not coverage.get("ok"):
        gaps.append({"type": "client-skill", "kind": "skill_generic_scan_incomplete",
                     "detail": "missing_roots=%s files=%s" % (
                         coverage.get("missing_roots"), coverage.get("files"))})
    return gaps


def _field_gaps(module_dir: Path) -> list:
    tool = _repo_root() / "scripts/client/tool-client-scope.py"
    if not tool.is_file():
        return []
    subprocess.run(
        [sys.executable, str(tool), "fields", "--module-dir", str(module_dir), "--strict"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(_repo_root()),
    )
    report = module_dir / "blueprint/runtime/client_field_check.json"
    if not report.is_file():
        return [{"type": "client-cmd", "kind": "field_check_missing",
                 "detail": "未生成 %s" % report}]
    try:
        data = json.loads(report.read_text(encoding="utf-8"))
    except Exception as exc:
        return [{"type": "client-cmd", "kind": "field_check_invalid", "detail": str(exc)}]
    return [{"type": "client-cmd", "kind": g.get("kind", "field_error"),
             "detail": g.get("detail", "")} for g in data.get("gaps") or []]

def _load_scope_lib():
    root = _repo_root()
    path = root / "scripts/client"
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
    import client_scope_lib  # noqa: PLC0415
    return client_scope_lib


def _table_blocks(body: list) -> list:
    blocks = []
    current = []
    for line in body:
        if line.strip().startswith("|"):
            current.append(line)
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _compile_ready_gaps(module_dir: Path) -> list:
    root = _repo_root()
    tool = root / "scripts/client/tool-client-compile-ready.py"
    if not tool.is_file():
        return []
    report = module_dir / "blueprint/runtime/client_compile_ready.json"
    subprocess.run(
        [sys.executable, str(tool), "--module-dir", str(module_dir), "--out", str(report)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(root),
    )
    try:
        data = json.loads(report.read_text(encoding="utf-8"))
    except Exception as exc:
        return [{"type": "client-compile", "kind": "compile_ready_invalid", "detail": str(exc)}]
    gaps = []
    for g in data.get("blocking") or []:
        gaps.append({"type": "client-compile", "kind": g.get("kind", "compile_ready"),
                     "detail": g.get("detail", "")})
    preview_block = {"splash_config_missing", "splash_url_db_scheme", "splash_file_missing"}
    for g in data.get("warnings") or []:
        if g.get("kind") in preview_block:
            gaps.append({"type": "client-compile", "kind": g.get("kind"),
                         "detail": g.get("detail", "")})
    return gaps


_COMMON_CHANGE_COLS = ("归属键", "代码动作", "当前状态", "变更类型", "目标代码", "证据")


def _stage_lib():
    root = _repo_root()
    path = str(root / "scripts/client")
    if path not in sys.path:
        sys.path.insert(0, path)
    import client_stage_lib as S
    return S


def _action_tool():
    """写码动作计划。与 land-source 输入校验共用 build_plan_v2，不拍写前快照。"""
    root = _repo_root()
    path = root / "scripts/client/tool-client-action.py"
    name = "tool_client_action_for_design_check"
    cached = sys.modules.get(name)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("无法加载 %s" % path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _plan_gap_type(kind: str) -> str:
    if kind == "facts_unavailable":
        return "client-toolchain"
    if kind.startswith("scope_"):
        return "client-scope"
    return "client-change-set"


def _client_root(module_dir: Path) -> Path:
    tool_dir = str(_repo_root() / "scripts/client")
    if tool_dir not in sys.path:
        sys.path.insert(0, tool_dir)
    import client_scope_lib as L
    ident = L.identity(module_dir)
    root = Path(ident["client_code_root"])
    if not root.is_absolute():
        root = Path(ident["client_code_root"])
    return root


def _ensure_client_typescript(module_dir: Path) -> str | None:
    """客户端 node_modules/typescript 不在时，在客户端根执行一次 npm install。

    目录已在则不跑。装完仍没有则返回缺口说明。
    """
    client = _client_root(module_dir)
    ts_root = client / "node_modules" / "typescript"
    if ts_root.is_dir():
        return None
    if not (client / "package.json").is_file():
        return "typescript 不存在: %s（客户端根缺 package.json）" % ts_root
    proc = subprocess.run(
        ["npm", "install", "--prefix", str(client)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=str(_repo_root()),
    )
    if ts_root.is_dir():
        return None
    tail = (proc.stderr or proc.stdout or "").strip().splitlines()
    detail = tail[-1] if tail else "npm install 退出码 %s" % proc.returncode
    return "typescript 不存在: %s；已运行一次 npm install：%s" % (ts_root, detail)


def _action_plan_gaps(module_dir: Path) -> list:
    """详设收口前跑与 land-source 输入校验相同的动作计划错误。

    不拍 client_pre_code_snapshot，也不查 lane_done。那两件仍留在写码第 0 步。
    """
    scope = module_dir / "blueprint/runtime/client_scope.yaml"
    change = module_dir / "blueprint/runtime/client_change_set.yaml"
    if not scope.is_file() or not change.is_file() or yaml is None:
        return []
    try:
        data = yaml.safe_load(change.read_text(encoding="utf-8", errors="replace")) or {}
    except Exception:
        return []
    if not (data.get("changes") or []):
        return []
    missing = _ensure_client_typescript(module_dir)
    if missing:
        return [{"type": "client-toolchain", "kind": "facts_unavailable", "detail": missing}]
    try:
        _plan, errors = _action_tool().build_plan_v2(module_dir, strict_facts=True)
    except Exception as exc:  # noqa: BLE001
        return [{"type": "client-toolchain", "kind": "facts_unavailable", "detail": str(exc)}]
    gaps = []
    for err in errors or []:
        kind = str(err.get("kind") or "plan_error")
        gaps.append({
            "type": _plan_gap_type(kind),
            "kind": kind,
            "detail": str(err.get("detail") or ""),
        })
    return gaps


# 详设收口不与原需求对账。这些缺口仍由 0-stage 自己的 check 产生，本模块丢弃。
_REQUIREMENT_RECONCILE_KINDS = {
    "stage_requirement_slot_missing",
    "stage_display_interaction_missing",
    "stage_new_card_placeholder",
    "stage_atom_missing",
    "stage_atom_unknown",
    "stage_atom_server_forbidden",
    "stage_server_result_client_state",
    "bad_delivery",
    "atom_no_fgui",
    "bad_assign",
    "missing_how",
    "component_empty",
}


def _structural_gaps(gaps: list) -> list:
    return [g for g in gaps if g.get("kind") not in _REQUIREMENT_RECONCILE_KINDS]


def _seal_stage(module_dir: Path) -> None:
    """变更集已经写完、stage 结构无缺口时：打 BOM，再 accept。哈希盖住这两次写入。"""
    S = _stage_lib()
    content_gaps, _stats = S.check_stages(module_dir)
    if _structural_gaps(content_gaps):
        return
    root = _repo_root()
    bom = root / "scripts/common/tool-common-utf8-bom.py"
    accept = root / "scripts/client/tool-client-stage.py"
    subprocess.run(
        [sys.executable, str(bom), "--root", str(module_dir)],
        cwd=str(root), check=False,
    )
    subprocess.run(
        [sys.executable, str(accept), "accept", "--module-dir", str(module_dir)],
        cwd=str(root), check=False,
    )


def _stage_gaps(module_dir: Path) -> list:
    """0-stage 完整性 + 模块文档覆盖。"""
    S = _stage_lib()
    gaps = []
    ok, detail = S.verify_stage_done(module_dir)
    if not ok:
        gaps.append({"type": "client-stage", "kind": "stage_done_missing", "detail": detail})
    ok, detail = S.verify_module_filters(module_dir)
    if not ok:
        gaps.append({"type": "client-stage", "kind": "stage_filter_stale", "detail": detail})
    stage_gaps, _stats = S.check_stages(module_dir)
    for g in stage_gaps:
        gaps.append({"type": "client-stage", "kind": g["kind"], "detail": g["detail"]})
    module_gaps, _stats = S.check_modules(module_dir, None)
    for g in module_gaps:
        gaps.append({"type": "client-stage", "kind": g["kind"], "detail": g["detail"]})
    return gaps


def _change_set_gaps(module_dir: Path) -> list:
    """从 stage 原子链路生成 change set 并校验闭合。"""
    S = _stage_lib()
    data, raw_gaps = S.write_change_set(module_dir)
    gaps = [{"type": "client-change-set", "kind": g["kind"], "detail": g["detail"]}
            for g in raw_gaps]
    changes = data.get("changes") or []
    summary = data.get("summary") or {}
    lines = ["# 客户端变更集", "",
             "- 模块: `%s`" % module_dir.name,
             "- 变更行: %d" % len(changes),
             "- 结论: " + ("通过" if not gaps else "存在缺口"),
             "", "## 汇总", "", "| 变更类型 | 数量 |", "| --- | --- |"]
    for key in sorted(summary):
        lines.append("| `%s` | %d |" % (key, summary[key]))
    groups: dict[tuple, dict] = {}
    for c in changes:
        key = (c.get("stage") or "-", c.get("target") or "-",
               c.get("change") or "", c.get("how") or "-")
        g = groups.setdefault(key, {"atoms": [], "count": 0})
        g["count"] += 1
        atom = c.get("atom") or "共享"
        if atom not in g["atoms"]:
            g["atoms"].append(atom)
    lines += ["", "## 按变更分组", "",
              "| 阶段 | 目标代码 | 变更类型 | 原子数 | 原子 | 怎么做 |",
              "| --- | --- | --- | --- | --- | --- |"]
    for (stage, target, change, how), g in groups.items():
        lines.append("| `%s` | `%s` | `%s` | %d | %s | %s |" % (
            stage, target, change, g["count"],
            "、".join("`%s`" % a for a in g["atoms"]),
            how.replace("|", "\\|")))
    lines += ["", "## 变更行", "",
              "| 阶段 | 功能点 | 原子 | 模块行 ID | 文档 | 当前状态 | 变更类型 | 代码动作 | 目标代码 | 怎么做 | 证据 |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for c in changes:
        how = (c.get("how") or "-").replace("|", "\\|")
        lines.append("| `%s` | `%s` | `%s` | `%s` | %s | `%s` | `%s` | `%s` | `%s` | %s | %s |" % (
            c.get("stage") or "-", c.get("fp") or "-", c.get("atom") or "共享",
            c.get("row") or "-", c.get("doc") or "", c.get("current_state") or "",
            c.get("change") or "", c.get("action") or "", c.get("target") or "-",
            how, c.get("evidence") or ""))
    out = module_dir / "blueprint/runtime/M-client-change-set.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return gaps


def _artifact_gaps(module_dir: Path) -> list:
    """跨层契约校验：change set/scope/assertions/waivers 的 shape、边、新鲜度。"""
    root = _repo_root()
    path = str(root / "scripts/client")
    if path not in sys.path:
        sys.path.insert(0, path)
    import client_artifact_lib as A
    try:
        gaps, stats = A.validate_artifacts(module_dir, phase="design")
    except Exception as exc:  # noqa: BLE001
        return [{"type": "client-artifact", "kind": "tool_error", "detail": str(exc)}]
    out = module_dir / "blueprint/runtime/client_artifact_check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "version": 1, "module": module_dir.name, "phase": "design",
        "stats": stats, "gaps": gaps,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    md = out.with_suffix(".md")
    lines = ["# 客户端产物契约校验", "",
             "- module: `%s`" % module_dir.name,
             "- 结论: %s" % ("通过" if not gaps else "存在缺口"),
             "- 缺口: %d" % len(gaps), "", "## 缺口", ""]
    lines += ["- `%s` %s" % (g.get("kind"), g.get("detail")) for g in gaps] or ["无"]
    md.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return [{"type": "client-artifact", "kind": g.get("kind"), "detail": g.get("detail")}
            for g in gaps]


def _runtime_acceptance_gaps(module_dir: Path) -> list:
    """P0 运行时验收声明：生成/校验 client_runtime_acceptance.yaml。"""
    root = _repo_root()
    path = str(root / "scripts/client")
    if path not in sys.path:
        sys.path.insert(0, path)
    import client_runtime_acceptance_lib as R
    try:
        _data, build_gaps = R.build(module_dir)
        gaps = build_gaps + R.validate(module_dir, phase="design")
    except Exception as exc:  # noqa: BLE001
        return [{"type": "client-runtime-acceptance", "kind": "tool_error", "detail": str(exc)}]
    return [{"type": "client-runtime-acceptance", "kind": g.get("kind"), "detail": g.get("detail")}
            for g in gaps]


def _collect_gaps(module_dir: Path) -> tuple:
    client_dir = module_dir / "blueprint" / "client"
    gaps = []
    summary = []

    for type_name, filename in CLIENT_FILES:
        path = client_dir / filename
        if not path.is_file():
            gaps.append({"type": type_name, "kind": "missing_file",
                         "detail": "缺文件：blueprint/client/" + filename})
            summary.append((filename, False))
            continue
        if not path.read_text(encoding="utf-8", errors="replace").strip():
            gaps.append({"type": type_name, "kind": "empty_file",
                         "detail": "空文件：blueprint/client/" + filename})
            summary.append((filename, False))
            continue
        hits = _placeholder_hits(path)
        for no, text in hits:
            gaps.append({"type": type_name, "kind": "placeholder",
                         "detail": "占位待填：blueprint/client/%s:%d %s" % (filename, no, text)})
        summary.append((filename, not hits))

    protocol_text = (client_dir / "M-client-protocol.md").read_text(encoding="utf-8", errors="replace")
    if "本次无变更" in protocol_text:
        cmd_stat = "本次无变更"
    else:
        items, err = _in_game_cmds(client_dir)
        if err:
            gaps.append({"type": "client-protocol", "kind": "protocol_4_1_unparsed", "detail": err})
            cmd_stat = "解析失败"
        else:
            cmd_dir = client_dir / "cmd"
            if not cmd_dir.is_dir():
                gaps.append({"type": "client-cmd", "kind": "cmd_dir_missing",
                             "detail": "缺目录：blueprint/client/cmd/"})
                actual = set()
            else:
                actual = {p.stem for p in cmd_dir.glob("*.md")}
            expected = set()
            for stem, msg in items:
                # 详设文档统一按消息名命名：cmd/{MsgName}.md，不接受 Cmd 类名命名
                expected_name = msg or stem
                expected.add(expected_name)
                if expected_name not in actual:
                    gaps.append({"type": "client-cmd", "kind": "missing_cmd_file",
                                 "detail": "§4.1 清单 `%s.ts` 缺对应 cmd/%s.md" % (stem, expected_name)})
            for extra in sorted(actual - expected):
                gaps.append({"type": "client-cmd", "kind": "extra_cmd_file",
                             "detail": "cmd/%s.md 不在 §4.1 清单内，确属多余才删" % extra})
            cmd_stat = "%d / %d" % (len(items), len(actual))

    filled = []
    if "本次无变更" not in protocol_text:
        play_key, _token = _client_identity()
        filled = _fill_missing_cmd_events(client_dir, play_key, gaps)
        _cmd_naming_gaps(client_dir, gaps)

    gaps.extend(_compile_ready_gaps(module_dir))
    interaction_stat = _check_interaction(module_dir, client_dir, gaps)
    gaps.extend(_overlay_gaps(module_dir, client_dir))
    gaps.extend(_asset_root_gaps(module_dir, client_dir))
    change_gaps = _change_set_gaps(module_dir)
    _seal_stage(module_dir)
    gaps.extend(_stage_gaps(module_dir))
    gaps.extend(change_gaps)
    gaps.extend(_scope_gaps(module_dir))
    gaps.extend(_artifact_gaps(module_dir))
    gaps.extend(_runtime_acceptance_gaps(module_dir))
    gaps.extend(_field_gaps(module_dir))
    gaps.extend(_skill_generic_gaps(module_dir))
    gaps.extend(_action_plan_gaps(module_dir))
    return _structural_gaps(gaps), summary, cmd_stat, interaction_stat, filled


def _coverage_warnings(module_dir: Path) -> list:
    """把 0-stage 覆盖度报告里的待复核项转成非阻断提示（不进 REDISPATCH）。"""
    path = module_dir / "blueprint/runtime/client_stage_coverage.json"
    if not path.is_file():
        return [{"type": "client-coverage", "kind": "coverage_missing",
                 "detail": "未跑 tool-client-stage.py coverage（建议在 0-stage 收口时生成）"}]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return [{"type": "client-coverage", "kind": "coverage_unreadable",
                 "detail": str(path)}]
    if str(data.get("module") or "") not in ("", module_dir.name):
        return [{"type": "client-coverage", "kind": "coverage_other_module",
                 "detail": "报告属于 %s，不是 %s" % (data.get("module"), module_dir.name)}]
    warnings = []
    for row in (data.get("flagged") or [])[:30]:
        flags = ", ".join(row.get("flags") or [])
        warnings.append({
            "type": "client-coverage",
            "kind": flags or "coverage_flag",
            "detail": "%s duty=%s 新增行=%s 链路行=%s"
                      % (row.get("atom"), row.get("duty"),
                         row.get("new_rows"), row.get("chain_rows")),
        })
    for sid, stage in (data.get("stages") or {}).items():
        if stage.get("thin_documentation"):
            warnings.append({
                "type": "client-coverage", "kind": "coverage_thin_documentation",
                "detail": "%s 平均链路 %.2f 行/原子（<3），基线链路可能过薄" % (sid, stage.get("avg_chain") or 0),
            })
    # 报告比 stage 产物旧 → 提示重跑
    try:
        newest = max((p.stat().st_mtime for p in
                      (module_dir / "blueprint/client/stages").glob("spec_stage_*.md")), default=0)
        if newest > path.stat().st_mtime:
            warnings.append({"type": "client-coverage", "kind": "coverage_stale",
                             "detail": "stage 产物晚于覆盖度报告，建议重跑 coverage"})
    except OSError:
        pass
    return warnings


def _write_report(report: Path, module: str, gaps: list, summary: list, cmd_stat: str, interaction_stat: str, warnings: list | None = None) -> None:
    now = datetime.now(tz=_BJT).strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# blueprint 客户端交卷检查报告",
        "",
        "- module: " + module,
        "- 检查时间: " + now + " (北京时间 UTC+8)",
        "- 结论: " + ("存在缺口" if gaps else "无缺口"),
        "- 缺口数: " + str(len(gaps)),
        "",
        "## 检查摘要",
        "",
        "| 项 | 结果 |",
        "| --- | --- |",
    ]
    for name, ok in summary:
        lines.append("| blueprint/client/" + name + " | " + ("通过" if ok else "不通过") + " |")
    lines.append("| protocol §4.1 清单 / cmd 文件数 | " + cmd_stat + " |")
    lines.append("| FGUI交付 / 交互步骤卡 | " + interaction_stat + " |")
    lines.append("")
    lines.append("## 缺口清单")
    lines.append("")
    if gaps:
        cur = None
        for g in gaps:
            if g["type"] != cur:
                cur = g["type"]
                lines.append("### [" + cur + "]")
                lines.append("")
            lines.append("- (" + g["kind"] + ") " + g["detail"])
        lines.append("")
    else:
        lines.append("无")
        lines.append("")
    warnings = warnings or []
    lines.append("## 非阻断提示")
    lines.append("")
    if warnings:
        cur = None
        for w in warnings:
            if w["type"] != cur:
                cur = w["type"]
                lines.append("### [" + cur + "]")
                lines.append("")
            lines.append("- (" + w["kind"] + ") " + w["detail"])
        lines.append("")
    else:
        lines.append("无")
        lines.append("")
    types = []
    for g in gaps:
        if g["type"] not in types:
            types.append(g["type"])
    lines.append("## 补跑指引")
    lines.append("")
    lines.append("REDISPATCH: " + (",".join(types) if types else "空"))
    lines.append("")
    report.parent.mkdir(parents=True, exist_ok=True)
    with open(report, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="blueprint 客户端交卷检查")
    parser.add_argument("--module-dir", required=True, help="如 run/<module>")
    parser.add_argument("--module", default=None, help="缺省取 module-dir 末级目录名")
    parser.add_argument("--report", default=None, help="缺省 blueprint/runtime/client_check_gaps.md")
    ns = parser.parse_args(argv)

    module_dir = Path(ns.module_dir)
    if not module_dir.exists():
        print("ERROR: module-dir 不存在: %s" % module_dir)
        return 2
    module = ns.module or module_dir.name

    report = Path(ns.report) if ns.report else module_dir / "blueprint" / "runtime" / "client_check_gaps.md"
    gaps, summary, cmd_stat, interaction_stat, filled = _collect_gaps(module_dir)
    warnings = [
        {"type": "client-cmd", "kind": "cmd_event_filled", "detail": line}
        for line in filled
    ]
    warnings.extend(_coverage_warnings(module_dir))
    for line in filled:
        print("[cmd-event] " + line)
    _write_report(report, module, gaps, summary, cmd_stat, interaction_stat, warnings)
    if warnings:
        print("非阻断提示：%d 项（见报告「非阻断提示」）" % len(warnings))

    if gaps:
        print("结论：存在缺口（%d 项）" % len(gaps))
        for g in gaps:
            print("  [%s] (%s) %s" % (g["type"], g["kind"], g["detail"]))
        print("READ report=%s" % report.resolve())
        return 1
    print("结论：无缺口")
    print("READ report=%s" % report.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())

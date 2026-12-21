# -*- coding: utf-8 -*-

# @xc.asset id: tool-da-check-hld-define
# @layer: tool
# @stage: arch
# @purpose: 校验 2-arch/hld_define.md 的双端约定章节与占位
# @consumers: 3-design-arch-other-module-skill, 5-design-arch-gate-skill

"""hld_define.md 校验。

必需章节：玩法基本信息 / 游戏状态枚举 / 事件枚举 / 其它定义。
可选章节：番型映射 / 座位/方位映射；出现时必须非空或有“本玩法无”声明。
有数据行的节必须有「头文件」列。「其它定义」用类别加行，不按种类分节；没有的类别写「本玩法无」。其它定义的枚举行必须写完整名 `类型::成员`。
有上游依据的字段与 hld_flow / hld_fan / xc_spce_info 对账；无法对账即报缺口。

用法：
    py -3 tool-da-check-hld-define.py --module-dir xtemp/<module> --gate

退出码：0 通过；1 有缺口；2 参数错误。
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

_BJT = timezone(timedelta(hours=8))
_TABLE_ROW = re.compile(r"^\|.*\|$")
_SEPARATOR = re.compile(r"^\|[\s\-:|]+\|$")
_PLACEHOLDER = re.compile(r"TBD|\?\?\?|待确认|待补充|\{\{|\{[A-Za-z_][^}]*\}")
_HEADING = re.compile(r"^(#{1,6})\s")
_NO_ITEM = "本玩法无"

REQUIRED = ("玩法基本信息", "游戏状态枚举", "事件枚举", "其它定义")
OPTIONAL = ("番型映射", "座位/方位映射")
ALIASES = {
    "玩法基本信息": ("玩法常量",),
    "座位/方位映射": ("方位/座位映射",),
}
HEADER_SECTIONS = ("游戏状态枚举", "事件枚举", "番型映射", "座位/方位映射", "其它定义")
_QUALIFIED_ENUM = re.compile(r"^[A-Za-z_]\w*::k[A-Za-z0-9_]+$")


def _read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def _section(lines: list[str], keyword: str) -> list[str] | None:
    for index, line in enumerate(lines):
        match = _HEADING.match(line)
        if match and keyword in line:
            level = len(match.group(1))
            body = []
            for nxt in lines[index + 1:]:
                nxt_match = _HEADING.match(nxt)
                if nxt_match and len(nxt_match.group(1)) <= level:
                    break
                body.append(nxt)
            return body
    return None


def _section_any(lines: list[str], keyword: str) -> list[str] | None:
    for name in (keyword,) + ALIASES.get(keyword, ()):
        body = _section(lines, name)
        if body is not None:
            return body
    return None


def _has_no_item(body: list[str] | None) -> bool:
    return any(_NO_ITEM in line for line in (body or []))


def _data_rows(body: list[str]) -> int:
    count = 0
    for line in body:
        stripped = line.strip()
        if not _TABLE_ROW.match(stripped) or _SEPARATOR.match(stripped):
            continue
        count += 1
    return max(0, count - 1) if count else 0


def _clean(value: str) -> str:
    return value.strip().strip("`").strip()


def _subsections(body: list[str]) -> list[tuple[str, list[str]]]:
    found: list[tuple[str, list[str]]] = []
    title = ""
    bucket: list[str] = []
    for line in body:
        match = _HEADING.match(line)
        if match and len(match.group(1)) >= 3:
            if title:
                found.append((title, bucket))
            title = re.sub(r"^\d+\.\s*", "", line.strip().lstrip("#").strip())
            bucket = []
            continue
        if title:
            bucket.append(line)
    if title:
        found.append((title, bucket))
    return found


def _table(body: list[str] | None) -> tuple[list[str], list[dict[str, str]]]:
    headers: list[str] | None = None
    rows: list[dict[str, str]] = []
    for line in body or []:
        stripped = line.strip()
        if not _TABLE_ROW.match(stripped) or _SEPARATOR.match(stripped):
            continue
        cells = [_clean(x) for x in stripped.strip("|").split("|")]
        if headers is None:
            headers = cells
            continue
        rows.append({headers[i]: cells[i] for i in range(min(len(headers), len(cells)))})
    return headers or [], rows


def _cell(row: dict[str, str], *names: str) -> str:
    for key, value in row.items():
        if any(name in key for name in names):
            return value
    return ""


def _find_up(start: Path, relative: str) -> Path | None:
    for base in [start] + list(start.parents):
        target = base / relative
        if target.is_file():
            return target
    return None


def _game_info(module_dir: Path) -> dict:
    path = _find_up(module_dir, "doc/xc_spce_info.json")
    if path is None:
        return {}
    try:
        import json
        data = json.loads(path.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        return {}
    common = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents
                   if (p / "xc" / "tools" / "common").is_dir()), None)
    if common is not None and common.is_dir() and str(common) not in sys.path:
        sys.path.insert(0, str(common))
    try:
        from game_identity import load_spce_file
        data = load_spce_file(path)
    except Exception:  # noqa: BLE001
        pass
    gi = dict(data.get("game_info") or {})
    sv = data.get("server") or {}
    if str(data.get("game_id") or "").strip():
        gi["game_id"] = str(data.get("game_id")).strip()
    if str(data.get("game_name") or "").strip():
        gi["game_name"] = str(data.get("game_name")).strip()
    if str(sv.get("logic_series") or "").strip():
        gi["logic_series"] = str(sv.get("logic_series")).strip()
    if str(sv.get("logic_game") or "").strip():
        gi["logic_game"] = str(sv.get("logic_game")).strip()
    gi["game_key"] = str(gi.get("logic_game") or gi.get("game_key") or "").strip()
    return gi


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _check_sources(module_dir: Path, lines: list[str]) -> list[str]:
    gaps: list[str] = []
    info = _game_info(module_dir)
    game_key = str(info.get("game_key") or "")
    expected = {
        "GameID": str(info.get("game_id") or ""),
        "GameKey": game_key,
    }
    _, rows = _table(_section_any(lines, "玩法基本信息"))
    if rows:
        for key, want in expected.items():
            if not want:
                gaps.append("无法对账 %s：xc_spce_info.json 缺字段" % key)
                continue
            row = next((r for r in rows if key in r.values() or key in " ".join(r.keys())), None)
            if row is None:
                gaps.append("玩法基本信息缺 %s" % key)
                continue
            got = _cell(row, "值")
            if got != want:
                gaps.append("%s 与 xc_spce_info 不一致：%s != %s" % (key, got, want))
        for banned in ("ResBundle", "PlayKey"):
            if any(banned in _cell(row, "项") for row in rows):
                gaps.append("玩法基本信息不写客户端字段：%s" % banned)
    for keyword in HEADER_SECTIONS:
        body = _section_any(lines, keyword)
        if body is None:
            continue
        if keyword != "其它定义" and _has_no_item(body):
            continue
        bodies = [part for _title, part in _subsections(body)] if keyword == "其它定义" else [body]
        if keyword == "其它定义" and not bodies:
            bodies = [body]
        for part in bodies:
            if _has_no_item(part):
                continue
            headers, rows = _table(part)
            if not rows:
                continue
            if not any("头文件" in header for header in headers):
                gaps.append("%s 缺「头文件」列" % keyword)
                continue
            for row in rows:
                if not any(row.values()):
                    continue
                if _cell(row, "符号") in {"无", "—", "-"}:
                    continue
                if _cell(row, "头文件") in {"", "—", "-"}:
                    gaps.append("%s 缺头文件：%s" % (keyword, _cell(row, "名称", "状态名", "事件名", "番型名称", "映射名", "符号") or "未命名行"))
    other_body = _section_any(lines, "其它定义")
    if other_body is not None:
        subsections = _subsections(other_body)
        for title, part in subsections:
            if _has_no_item(part):
                continue
            _, other_rows = _table(part)
            for row in other_rows:
                symbol = _cell(row, "符号")
                if not symbol or symbol in {"无", "—", "-"}:
                    continue
                if not _QUALIFIED_ENUM.match(symbol):
                    gaps.append("其它定义符号须写完整名 类型::成员：%s %s" % (title, symbol))

    flow_dir = module_dir / "2-arch"
    flow_text = _text(flow_dir / "hld_flow.md")
    flow_body = _section(_read_lines(flow_dir / "hld_flow.md"), "流程宏定义")
    _, macro_rows = _table(flow_body)
    macros = {_cell(r, "宏名"): _cell(r, "值") for r in macro_rows if _cell(r, "宏名")}
    if flow_body is None:
        gaps.append("无法对账游戏状态枚举：缺 hld_flow.md 流程宏定义")
    else:
        _, state_rows = _table(_section(lines, "游戏状态枚举"))
        state_names = {_cell(row, "状态名", "名称") for row in state_rows}
        state_names.discard("")
        seen_vals = {}
        for _name, _val in macros.items():
            if not _val:
                continue
            seen_vals.setdefault(_val, []).append(_name)
        for _val, _names in sorted(seen_vals.items()):
            if len(_names) > 1:
                gaps.append("状态宏值重复：%s -> %s（DragonMah 以 state 为键，同值会互相覆盖）" % (_val, ",".join(_names)))
        state_macros = {name: value for name, value in macros.items() if "State" in name or "state" in name}
        for name in (state_macros or macros):
            if name and name not in state_names:
                gaps.append("游戏状态枚举漏项（hld_flow 有、define 无）：%s" % name)
        for row in state_rows:
            name = _cell(row, "状态名", "名称")
            value = _cell(row, "值")
            if not name:
                continue
            if name not in macros:
                gaps.append("状态枚举引用 hld_flow 不存在的宏：%s" % name)
            elif value and value != macros[name]:
                gaps.append("状态枚举值不一致：%s %s != %s" % (name, value, macros[name]))

    fan_path = flow_dir / "hld_fan.md"
    fan_body = _section(_read_lines(fan_path), "番型清单")
    _, fan_rows = _table(fan_body)
    fans = {_cell(r, "番型名称"): (_cell(r, "枚举字段"), _cell(r, "枚举值"))
            for r in fan_rows if _cell(r, "番型名称")}
    define_fan = _section_any(lines, "番型映射")
    if define_fan is None:
        if fans:
            gaps.append("缺番型映射章节：hld_fan 有 %d 个番型需要双端映射" % len(fans))
    elif fan_body is None:
        gaps.append("无法对账番型映射：缺 hld_fan.md 番型清单")
    else:
        _, define_rows = _table(define_fan)
        define_names = {_cell(row, "番型名称", "名称") for row in define_rows}
        define_names.discard("")
        for name in fans:
            if name and name not in define_names:
                gaps.append("番型映射漏项（hld_fan 有、define 无）：%s" % name)
        for row in define_rows:
            name = _cell(row, "番型名称", "名称")
            if not name:
                continue
            if name not in fans:
                gaps.append("番型映射引用 hld_fan 不存在的番型：%s" % name)
                continue
            field, value = fans[name]
            got_field = _cell(row, "枚举字段")
            got_value = _cell(row, "枚举值")
            if got_field and got_field != field:
                gaps.append("番型枚举字段不一致：%s %s != %s" % (name, got_field, field))
            if got_value and got_value != value:
                gaps.append("番型枚举值不一致：%s %s != %s" % (name, got_value, value))

    _, event_rows = _table(_section(lines, "事件枚举"))
    for row in event_rows:
        name = _cell(row, "事件名", "名称")
        if name and _cell(row, "触发时机", "触发条件") in {"", "—", "-"}:
            gaps.append("事件枚举缺触发时机：%s" % name)
        if name and _cell(row, "来源") in {"", "—", "-"}:
            gaps.append("事件枚举缺来源：%s" % name)

    config_text = _text(flow_dir / "hld_config.md") + "\n" + flow_text
    _, seat_rows = _table(_section_any(lines, "座位/方位映射"))
    for row in seat_rows:
        name = _cell(row, "映射名", "名称")
        if name and name not in config_text:
            tokens = [x for x in re.split(r"[与和及/、\s]+", name) if len(x) >= 2]
            if not any(x in config_text for x in tokens):
                gaps.append("座位/方位映射无法在 hld_config/hld_flow 找到：%s" % name)
    return gaps


def _collect(path: Path, module_dir: Path | None = None) -> list[str]:
    if not path.is_file():
        return ["缺文件：2-arch/hld_define.md"]
    lines = _read_lines(path)
    gaps: list[str] = []
    if not "\n".join(lines).strip():
        return ["空文件：2-arch/hld_define.md"]
    for keyword in REQUIRED + OPTIONAL:
        body = _section_any(lines, keyword)
        required = keyword in REQUIRED
        if body is None:
            if required:
                gaps.append("缺必需章节：%s" % keyword)
            continue
        if _data_rows(body) == 0 and not _has_no_item(body):
            gaps.append("章节无数据行且未写「%s」：%s" % (_NO_ITEM, keyword))
    for no, line in enumerate(lines, 1):
        if _PLACEHOLDER.search(line) and "禁止" not in line:
            gaps.append("占位待填：hld_define.md:%d %s" % (no, line.strip()))
    gaps.extend(_check_sources(module_dir or path.parent.parent, lines))
    return gaps


def _write_report(report: Path, module: str, gaps: list[str]) -> None:
    now = datetime.now(tz=_BJT).strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# hld_define 校验报告",
        "",
        "- module: " + module,
        "- 检查时间: " + now + " (北京时间 UTC+8)",
        "- 结论: " + ("存在缺口" if gaps else "通过"),
        "- 缺口数: " + str(len(gaps)),
        "",
        "## 缺口清单",
        "",
    ]
    lines += (["- " + gap for gap in gaps] if gaps else ["无"])
    lines.append("")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="hld_define 校验")
    parser.add_argument("--module-dir", required=True)
    parser.add_argument("--module", default=None)
    parser.add_argument("--report", default=None)
    parser.add_argument("--gate", action="store_true", help="有缺口返回非 0")
    ns = parser.parse_args(argv)

    module_dir = Path(ns.module_dir)
    if not module_dir.exists():
        print("ERROR: module-dir 不存在: %s" % module_dir)
        return 2
    module = ns.module or module_dir.name
    report = Path(ns.report) if ns.report else module_dir / "2-arch" / "runtime" / "hld_define_check.md"
    gaps = _collect(module_dir / "2-arch" / "hld_define.md")
    _write_report(report, module, gaps)
    if gaps:
        print("结论：存在缺口（%d 项）" % len(gaps))
        for gap in gaps:
            print("  " + gap)
        print("READ report=%s" % report.resolve())
        return 1 if ns.gate else 0
    print("结论：通过")
    print("READ report=%s" % report.resolve())
    return 0


if __name__ == "__main__":
    sys.exit(main())

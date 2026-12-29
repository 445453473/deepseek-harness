#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""共享协议归属闸门（fail-closed）。

覆盖四类共享层问题：
1. 重连归属：玩法新增 Relink 不得写进 common/系列 proto；系列 Relink 不得删改。
2. 号源一致：registry.yaml ↔ proto 枚举 ↔ message MSGID ↔ proto_roster.md 数值必须相等。
3. 编译新鲜度：proto 比同目录 pb.cc / pb.h 新即失败。
4. 存量留痕：系列共享 proto 相对基线有改动时，必须能在 access_audit.jsonl 找到该文件记录。

只读 baseline / code_root / contract；只写 runtime 报告。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

_DA_COMMON_DIR = next((p / "scripts" / "common" for p in Path(__file__).resolve().parents if (p / "scripts" / "common").is_dir()), None)
if _DA_COMMON_DIR and str(_DA_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_DA_COMMON_DIR))
from tool_da_common import active_proto_baseline, read_text, baseline_messages  # noqa: E402

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

REPO = Path(__file__).resolve().parents[4]

_FIELD_RE = re.compile(r"(?:repeated\s+)?[\w.]+(?:\s*<[^>]*>)?\s+(\w+)\s*=\s*\d+\s*;")
def parse_proto(text: str) -> dict:
    """返回 messages{名: [字段]}、enums{名: {项: 值}}、msg_ids{消息: MSGID}。"""
    messages: dict[str, list[str]] = {}
    enums: dict[str, dict[str, int]] = {}
    nested_enums: set[str] = set()
    msg_ids: dict[str, int] = {}
    stack: list[tuple[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        m = re.match(r"message\s+(\w+)\s*\{", line)
        if m:
            stack.append(("message", m.group(1)))
            messages.setdefault(m.group(1), [])
            continue
        m = re.match(r"enum\s+(\w+)\s*\{", line)
        if m:
            if stack and stack[-1][0] == "message":
                nested_enums.add(m.group(1))
            stack.append(("enum", m.group(1)))
            enums.setdefault(m.group(1), {})
            continue
        if line.startswith("}") and not line.startswith("};"):
            if stack:
                stack.pop()
            continue
        if not stack:
            continue
        kind, owner = stack[-1]
        if kind == "enum":
            me = re.match(r"(\w+)\s*=\s*(\d+)\s*;", line)
            if not me:
                continue
            enums[owner][me.group(1)] = int(me.group(2))
            if (
                me.group(1) == "ID"
                and len(stack) >= 2
                and stack[-2][0] == "message"
            ):
                msg_ids[stack[-2][1]] = int(me.group(2))
            continue
        mf = _FIELD_RE.match(line)
        if mf:
            messages[owner].append(mf.group(1))
    return {
        "messages": messages,
        "enums": enums,
        "nested_enums": sorted(nested_enums),
        "msg_ids": msg_ids,
    }


def _relink(name: str) -> bool:
    low = name.lower()
    return "relink" in low or name.startswith("MsgRelinkOn")


def relink_baseline_differences(series_text: str, game_text: str) -> list[str]:
    """同名阶段的字段差异只供人工判定，缺对应阶段不推断。"""
    series = parse_proto(series_text)["messages"]
    game = parse_proto(game_text)["messages"]
    rows = []
    for name, fields in sorted(game.items()):
        match = re.match(r"^Msg\w*RelinkOn(\w+)$", name)
        if not match:
            continue
        baseline = "MsgRelinkOn" + match.group(1)
        if baseline not in series:
            continue
        missing = sorted(set(series[baseline]) - set(fields))
        if missing:
            rows.append("%s 对照 %s：缺 %s（待判断适用性）" % (name, baseline, ", ".join(missing)))
    return rows


def _series_proto(code_root: Path, series: str) -> Path:
    return code_root / "src" / ("game_%s" % series) / "common_game" / "protocol" / (
        "%s_protocol.proto" % series
    )


def _game_proto(module_dir: Path, code_root: Path, series: str, game: str) -> Path:
    cand = module_dir / "protocol" / ("%s_protocol.proto" % game)
    if cand.is_file():
        return cand
    return code_root / "src" / ("game_%s" % series) / ("%s_server" % game) / "protocol" / (
        "%s_protocol.proto" % game
    )


def _baseline(module_dir: Path, code_root: Path, series: str) -> tuple[Path | None, dict]:
    """基线只认本轮 staging，其次旧位。不读归档里的上一份。"""
    path = active_proto_baseline(module_dir)
    msgs = baseline_messages(module_dir)
    if not msgs:
        return path, {}
    return path, {"messages": msgs}


def _load_registry(module_dir: Path) -> list[tuple[str, int]]:
    if yaml is None:
        return []
    path = module_dir / "runtime" / "registry.yaml"
    if not path.is_file():
        return []
    try:
        doc = yaml.safe_load(read_text(path)) or {}
    except ValueError:
        return []
    rows: list[tuple[str, int]] = []
    for row in doc.get("protocol") or []:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "").strip()
        try:
            xyid = int(str(row.get("xyid")).strip())
        except (TypeError, ValueError):
            continue
        if name.startswith("Msg"):
            rows.append((name, xyid))
    return rows


def _load_registry_state(module_dir: Path) -> list[str]:
    if yaml is None:
        return []
    path = module_dir / "runtime" / "registry.yaml"
    if not path.is_file():
        return []
    try:
        doc = yaml.safe_load(read_text(path)) or {}
    except ValueError:
        return []
    return [
        str(row.get("name") or "").strip()
        for row in doc.get("protocol") or []
        if isinstance(row, dict) and str(row.get("role") or "").strip() == "state"
    ]


def _load_registry_reuse(module_dir: Path) -> set[str]:
    """层=① 的消息为复用现网/框架：号由现网冻结，不与本模块候选 proto 对账。"""
    if yaml is None:
        return set()
    path = module_dir / "runtime" / "registry.yaml"
    if not path.is_file():
        return set()
    try:
        doc = yaml.safe_load(read_text(path)) or {}
    except ValueError:
        return set()
    return {
        str(row.get("name") or "").strip()
        for row in doc.get("protocol") or []
        if isinstance(row, dict) and str(row.get("layer") or "").strip() == "①"
    }


def _load_registry_own_state(module_dir: Path) -> list[str]:
    """本模块新写（层 ③）的 state 消息；空 = 全部复用现网，不需要玩法层 Relink。"""
    if yaml is None:
        return []
    path = module_dir / "runtime" / "registry.yaml"
    if not path.is_file():
        return []
    try:
        doc = yaml.safe_load(read_text(path)) or {}
    except ValueError:
        return []
    return [
        str(row.get("name") or "").strip()
        for row in doc.get("protocol") or []
        if isinstance(row, dict)
        and str(row.get("layer") or "").strip() == "③"
        and str(row.get("role") or "").strip() == "state"
    ]


def _load_roster(module_dir: Path) -> dict[str, int]:
    path = module_dir / "runtime" / "proto_roster.md"
    if not path.is_file():
        return {}
    rows: dict[str, int] = {}
    header: list[str] | None = None
    for raw in read_text(path).splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip().strip("`") for c in line.strip("|").split("|")]
        if header is None:
            if any("XYID" in c for c in cells):
                header = cells
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        try:
            name_i = next(i for i, c in enumerate(header) if "消息名" in c)
            xyid_i = next(i for i, c in enumerate(header) if "XYID" in c)
        except StopIteration:
            return {}
        if len(cells) <= max(name_i, xyid_i):
            continue
        name = cells[name_i]
        try:
            rows[name] = int(cells[xyid_i])
        except ValueError:
            continue
    return rows


def _collect_proto(module_dir: Path, paths: list[Path]) -> dict:
    merged = {"messages": {}, "enums": {}, "nested_enums": set(), "msg_ids": {}}
    seen: set[Path] = set()
    for path in paths:
        if not path or not path.is_file():
            continue
        real = path.resolve()
        if real in seen:
            continue
        seen.add(real)
        parsed = parse_proto(read_text(path))
        for key in merged:
            if key == "enums":
                for ename, items in parsed["enums"].items():
                    merged["enums"].setdefault(ename, {}).update(items)
            elif key == "nested_enums":
                merged[key].update(parsed["nested_enums"])
            else:
                merged[key].update(parsed[key])
    return merged


def _enum_values(merged: dict) -> set[int]:
    values: set[int] = set()
    for ename, items in merged["enums"].items():
        if ename in set(merged.get("nested_enums") or []):
            continue
        values.update(items.values())
    return values


def _check_number_consistency(
    registry: list[tuple[str, int]],
    roster: dict[str, int],
    merged: dict,
    skip: set[str] | None = None,
) -> list[str]:
    errors: list[str] = []
    enum_values = _enum_values(merged)
    msg_ids = merged["msg_ids"]
    reg = dict(registry)
    skip = skip or set()

    for name, mid in sorted(msg_ids.items()):
        if name in skip:
            continue
        if mid not in enum_values:
            errors.append("枚举缺项：%s 的 MSGID=%d 未出现在任何 proto 枚举" % (name, mid))
        if name in reg and reg[name] != mid:
            errors.append("号不一致：%s registry=%d，proto MSGID=%d" % (name, reg[name], mid))

    for name, xyid in sorted(reg.items()):
        if name in skip:
            continue
        if name in roster and roster[name] != xyid:
            errors.append("号不一致：%s registry=%d，roster=%d" % (name, xyid, roster[name]))
        if name in msg_ids and xyid not in enum_values:
            errors.append("枚举缺项：%s XYID=%d 未出现在 proto 枚举" % (name, xyid))

    for name, xyid in sorted(roster.items()):
        if name in skip:
            continue
        if name in msg_ids and msg_ids[name] != xyid:
            errors.append("号不一致：%s roster=%d，proto MSGID=%d" % (name, xyid, msg_ids[name]))
    return errors


def _check_pb_fresh(code_root: Path, series: str) -> list[str]:
    errors: list[str] = []
    base = code_root / "src" / ("game_%s" % series)
    if not base.is_dir():
        return errors
    for proto in base.rglob("*.proto"):
        proto_m = proto.stat().st_mtime
        for ext in (".pb.cc", ".pb.h"):
            pb = proto.with_suffix(ext)
            if pb.is_file() and pb.stat().st_mtime < proto_m:
                errors.append(
                    "编译产物滞后：%s 比 %s 旧" % (pb.relative_to(code_root).as_posix(), proto.name)
                )
    return errors


def _check_audit(module_dir: Path, series_path: Path, changed: bool) -> list[str]:
    if not changed:
        return []
    audit = module_dir / "runtime" / "access_audit.jsonl"
    needle = series_path.name
    if audit.is_file():
        for line in read_text(audit).splitlines():
            if needle in line:
                return []
    return ["改共享存量文件未留痕：%s 有改动但 access_audit.jsonl 无记录" % series_path.name]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--module-dir", required=True, help="<module>/contract")
    ap.add_argument("--code-root", required=True)
    ap.add_argument("--series", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--gate", action="store_true")
    args = ap.parse_args(argv)

    module_dir = Path(args.module_dir)
    if module_dir.name != "contract" and (module_dir / "contract").is_dir():
        module_dir = module_dir / "contract"
    code_root = Path(args.code_root)
    series = args.series.strip().lower().removeprefix("game_")
    game = args.game.strip().lower().removesuffix("_server")

    baseline_path, baseline = _baseline(module_dir, code_root, series)
    series_path = _series_proto(code_root, series)
    game_path = _game_proto(module_dir, code_root, series, game)
    errors: list[str] = []
    warnings: list[str] = []

    changed = False
    old = (baseline or {}).get("messages") or {}
    if not baseline_path or not baseline:
        if series_path.is_file() and args.gate:
            errors.append("存量系列 proto 存在但无基线，无法校验共享层（禁止跳过）")
        else:
            warnings.append("无系列 proto 基线（新系列首建，按跳过处理）")
    elif not series_path.is_file():
        warnings.append("系列 proto 不存在（新系列首建，跳过共享层比对）")
    elif not old:
        warnings.append("基线为空（新系列首建，跳过 Relink 增量比对）")
    else:
        new = parse_proto(read_text(series_path))["messages"]
        changed = {k: list(v or []) for k, v in old.items()} != {k: list(v or []) for k, v in new.items()}
        old_r = {k: v for k, v in old.items() if _relink(k)}
        new_r = {k: v for k, v in new.items() if _relink(k)}
        for name in sorted(old_r):
            if name not in new_r:
                errors.append("common/系列 Relink 被删除：%s" % name)
            elif list(new_r[name]) != list(old_r[name]):
                errors.append("common/系列 Relink 字段被修改：%s" % name)
        for name in sorted(set(new_r) - set(old_r)):
            errors.append("common/系列新增 Relink：%s（玩法独占应加在玩法层）" % name)

    merged = _collect_proto(
        module_dir,
        [series_path, game_path, *sorted((module_dir / "protocol").glob("*.proto"))],
    )

    game_msgs = parse_proto(read_text(game_path))["messages"] if game_path.is_file() else {}
    game_relink = sorted(n for n in game_msgs if _relink(n))
    differences = relink_baseline_differences(read_text(series_path), read_text(game_path)) if series_path.is_file() and game_path.is_file() else []

    registry = _load_registry(module_dir)
    roster = _load_roster(module_dir)
    # ① = 复用现网/框架消息：号由现网冻结，不做号源对账
    skip = _load_registry_reuse(module_dir)
    errors.extend(_check_number_consistency(registry, roster, merged, skip))
    pb_issues = _check_pb_fresh(code_root, series)
    if changed:
        errors.extend(pb_issues)
    else:
        warnings.extend(pb_issues)
    errors.extend(_check_audit(module_dir, series_path, changed))

    state_msgs = [n for n in _load_registry_state(module_dir) if n]
    own_state = _load_registry_own_state(module_dir)
    if own_state and state_msgs and game_path.is_file() and not game_relink:
        errors.append("玩法有 state 消息但玩法 proto 无 Relink 扩展：%s" % ",".join(state_msgs[:5]))

    lines = [
        "# 共享协议归属校验",
        "",
        "| 项 | 值 |",
        "| --- | --- |",
        "| baseline | `%s` |" % (baseline_path or "缺失"),
        "| series proto | `%s` |" % series_path,
        "| game proto | `%s` |" % game_path,
        "| registry 行 | %d |" % len(registry),
        "| roster 行 | %d |" % len(roster),
        "| game Relink | %s |" % (", ".join(game_relink) if game_relink else "无"),
        "",
        "## 错误",
        "",
    ]
    lines += ["- %s" % x for x in errors] or ["- 无"]
    lines += ["", "## 警告", ""]
    lines += ["- %s" % x for x in warnings] or ["- 无"]
    lines += ["", "## 同阶段基线字段差异（仅提示）", ""]
    lines += ["- %s" % x for x in differences] or ["- 无"]
    out = module_dir / "runtime" / "relink_common_guard.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        "%s errors=%d warnings=%d report=%s"
        % ("FAIL" if errors else "OK", len(errors), len(warnings), out)
    )
    return 1 if (args.gate and errors) else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重连协议闸门：按 hld_flow 阶段表核算 Relink 只数、顺序与必嵌字段。只校验，不改产物。"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import yaml

_DA_COMMON_DIR = next((p / "xc" / "tools" / "common" for p in Path(__file__).resolve().parents if (p / "xc" / "tools" / "common").is_dir()), None)
if _DA_COMMON_DIR and str(_DA_COMMON_DIR) not in sys.path:
    sys.path.insert(0, str(_DA_COMMON_DIR))
from tool_da_common import read_text, cells, baseline_message_names, proto_msg_ids  # noqa: E402
from bootstrap import workspace_root  # noqa: E402
from server import hld_proto_contract  # noqa: E402

POLICY: dict = {}


def policy() -> dict:
    return (POLICY.get("render") or {}).get("relink") or {}


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "xc" / "knowledge").is_dir() or (parent / "opencode.json").is_file():
            return parent
    return here.parents[4]
def norm(value) -> str:
    return "" if value is None else str(value).strip().strip("`").strip()


def flow_stems(flow_text: str) -> tuple[list[str], list[str]]:
    """从 hld_flow 的阶段表取 Step，按首次出现顺序折算 Relink 词根。"""
    stems: list[str] = []
    issues: list[str] = []
    lines = flow_text.splitlines()
    idx = None
    header: list[str] = []
    for i, line in enumerate(lines):
        if not line.strip().startswith("|"):
            continue
        cs = [c.strip().strip("`") for c in cells(line)]
        if "Step" in cs:
            idx, header = i, cs
            break
    if idx is None:
        return [], ["hld_flow.md 缺阶段表（表头含 Step）"]
    col = header.index("Step") if "Step" in header else -1
    i = idx + 2
    while i < len(lines) and lines[i].strip().startswith("|"):
        row = cells(lines[i])
        if col < len(row):
            raw = re.sub(r"\{.*\}", "", norm(row[col]))
            step = raw.split()[0].strip() if raw.split() else ""
            if step:
                pol = policy()
                if step in (pol.get("action_steps") or []):
                    stem = "Action"
                else:
                    stem = (pol.get("step_stem") or {}).get(step) or "".join(p[:1].upper() + p[1:] for p in step.split("_"))
                if stem not in stems:
                    stems.append(stem)
        i += 1
    return stems, issues
def window(text_win: str) -> tuple[int | None, int | None, int | None, int | None]:
    """从 xyid_window.md 读各层重连段位。

    返回 (series_relink_begin, series_last, play_relink_begin, play_last)；
    缺 key 返回 None，不设默认。
    """
    begin = None
    last = None
    play_begin = None
    play_last = None
    for line in text_win.splitlines():
        if not line.strip().startswith("|"):
            continue
        row = cells(line)
        if len(row) < 2:
            continue
        key = norm(row[0])
        value = re.match(r"(\d+)", norm(row[1]))
        if not value:
            continue
        if key == "relink_begin":
            begin = int(value.group(1))
        elif key == "series_last":
            last = int(value.group(1))
        elif key == "play_relink_begin":
            play_begin = int(value.group(1))
        elif key == "play_last":
            play_last = int(value.group(1))
    return begin, last, play_begin, play_last


def series_state_of(text_win: str) -> str:
    """xyid_window 的 series_state。缺省空，按已定型路径检查。"""
    for line in text_win.splitlines():
        if not line.strip().startswith("|"):
            continue
        row = cells(line)
        if len(row) >= 2 and norm(row[0]) == "series_state":
            return norm(row[1])
    return ""


def relink_stem(name: str) -> str:
    """MsgXsRelinkOnStart / MsgRelinkOnStart → Start（按层唯一前缀归一）。"""
    n = norm(name)
    m = re.match(r"^Msg(?:[A-Za-z0-9]*?)RelinkOn([A-Za-z0-9]+)$", n)
    return m.group(1) if m else ""


def is_idle_relink(name: str) -> bool:
    """Idle 继承不重写，不进入父层覆盖清单。"""
    stem = relink_stem(name)
    if stem in ("GameIdle", "Idle"):
        return True
    n = norm(name)
    return n.endswith("RelinkOnGameIdle") or n.endswith("RelinkIdle")


def embedded_parent_carries_state(parent_covers) -> bool:
    """整只嵌入且父字段含 state 时，本层不必再声明同名 state。"""
    if not isinstance(parent_covers, list):
        return False
    for item in parent_covers:
        if not isinstance(item, dict):
            continue
        if not str(item.get("field") or "").strip():
            continue
        if "state" in {str(x) for x in (item.get("fields") or [])}:
            return True
    return False


def parent_relink_names(parent_msgs: dict) -> list[str]:
    """父协议里除 Idle 外的全部 Relink，保持声明顺序。"""
    return [n for n in parent_msgs if "Relink" in n and not is_idle_relink(n)]


def play_single_relinks(protocol: list) -> list[dict]:
    """本玩法层、不带阶段词根的 Relink。分阶段 RelinkOn* 与系列层消息不算。"""
    rows = []
    for row in protocol:
        name = norm(row.get("name"))
        if "Relink" not in name or relink_stem(name):
            continue
        if norm(row.get("layer")) != "③":
            continue
        rows.append(row)
    return rows


def _proto_has_parent_relink(path: Path) -> bool:
    if not path.is_file():
        return False
    return any(parent_relink_names({n: [] for n, _x, _b in proto_messages(read_text(path))}))


def _frame_proto_path(root: Path, series: str = "") -> Path:
    """解析框架协议（<frame_proto>）；profile 未声明时回落框架约定路径。"""
    try:
        from profile_yaml import file_path
        path = file_path(root, "frame_proto")
        if path:
            return Path(path)
    except Exception:  # noqa: BLE001
        pass
    return root / "src" / "mah_frame" / "protocol" / "lml_protocol.proto"


def resolve_parent_proto_paths(explicit: list[str], code_root: str, series: str,
                               series_state: str = "") -> list[Path]:
    """按冻结的系列归属选择父协议；未提供归属时兼容历史调用。"""
    if explicit:
        return [Path(explicit[0])]
    if not code_root:
        return []
    root = Path(code_root)
    series_path = None
    if series:
        try:
            from profile_yaml import file_path
            series_path = file_path(root, "common_proto", series=series)
        except Exception:  # noqa: BLE001
            series_path = None
        if series_path is None:
            series_path = (
                root / "src" / ("game_%s" % series) / "common_game" / "protocol"
                / ("%s_protocol.proto" % series)
            )
    if series_state != "new" and (_proto_has_parent_relink(series_path) if series_path else False):
        return [series_path]
    frame = _frame_proto_path(root, series)
    if frame.is_file():
        return [frame]
    if series_state != "new" and series_path and series_path.is_file():
        return [series_path]
    return []


def band_for(layer: str, begin: int | None, last: int | None,
             play_begin: int | None, play_last: int | None) -> tuple[int | None, int | None]:
    """按 registry layer 选重连号段：③ 走玩法层段，其余走系列层段。"""
    if norm(layer) == "③":
        return play_begin, play_last
    return begin, last


def proto_messages(text: str) -> list[tuple[str, int | None, str]]:
    """返回 [(message 名, MSGID, 字段体)]，按声明顺序。"""
    out: list[tuple[str, int | None, str]] = []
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
        body = text[m.end(): i - 1]
        idm = re.search(r"enum\s+MSGID\s*\{([^}]*)\}", body, re.S)
        xyid = None
        if idm:
            v = re.search(r"ID\s*=\s*(\d+)", idm.group(1))
            if v:
                xyid = int(v.group(1))
        out.append((name, xyid, body))
    return out


def fields_of(body: str) -> list[str]:
    body = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", body, flags=re.S)
    return [
        m.group(2)
        for m in re.finditer(r"^\s*(?:repeated\s+)?([\w.]+)\s+(\w+)\s*=\s*\d+\s*;", body, re.M)
    ]


def types_of(body: str) -> list[str]:
    body = re.sub(r"enum\s+\w+\s*\{[^}]*\}", "", body, flags=re.S)
    return [
        m.group(1).split(".")[-1].strip()
        for m in re.finditer(r"^\s*(?:repeated\s+)?([\w.]+)\s+\w+\s*=\s*\d+\s*;", body, re.M)
    ]


def protocol_from_hld(path: Path) -> list[dict]:
    """名册缺失时，从协议概要冻结表取消息、号、层、角色与字段。"""
    data = hld_proto_contract.parse(path.read_text(encoding="utf-8-sig"))
    rows = []
    for name, row in data["messages"].items():
        stem = relink_stem(name)
        if stem:
            rid = "MSG-RELINK_" + re.sub(r"(?<!^)(?=[A-Z])", "_", stem).upper()
        else:
            rid = "MSG-" + re.sub(r"(?<!^)(?=[A-Z])", "_", name[3:] if name.startswith("Msg") else name).upper()
        rows.append({"id": rid, "name": name, "xyid": row["xyid"], "layer": row["layer"],
                     "role": row["role"], "fields": row["fields"]})
    return rows


def check_bodies(stem: str, types: list[str], errors: list[str], module_proto: str,
                 fields: list[str] | None = None, config_names: set[str] | None = None,
                 settle_names: set[str] | None = None) -> None:
    name = module_proto or ("MsgRelinkOn%s" % stem)
    tset = set(types)
    config_names = config_names or set()
    settle_names = settle_names or set()
    pol = policy()
    idle = pol.get("idle") or "GameIdle"
    if stem == idle:
        if types != ["int32"] or (fields is not None and fields != (pol.get("extra_fields") or {}).get(idle, ["flag"])):
            errors.append("%s: 空闲重连只允许 flag 字段" % name)
        return
    if config_names and not (tset & config_names):
        errors.append("%s: 缺配置袋 %s" % (name, "/".join(sorted(config_names))))
    for want in (pol.get("required_all") or []):
        if want not in tset:
            errors.append("%s: 缺 %s" % (name, want))
    for want in (pol.get("required_by_stem") or {}).get(stem, []):
        if want not in tset:
            errors.append("%s: 缺 %s" % (name, want))
    for bad in (pol.get("forbidden_by_stem") or {}).get(stem, []):
        if bad in tset:
            errors.append("%s: 不得嵌 %s" % (name, bad))
    if stem in (pol.get("snapshot_stems") or []):
        missing = [t for t in (pol.get("action_required") or []) if t not in tset]
        if missing:
            errors.append("%s: 缺快照消息 %s" % (name, ",".join(missing)))
        bad = tset & set(pol.get("action_forbidden") or [])
        if bad:
            errors.append("%s: 不得嵌现场广播 %s" % (name, ",".join(sorted(bad))))
    if stem == "Result" and settle_names and not (tset & settle_names):
        errors.append("%s: 结算重连必须嵌结算袋 %s" % (name, "/".join(sorted(settle_names))))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--module-dir", default=None)
    parser.add_argument("--ir-only", action="store_true",
                        help="只校验 hld_flow/hld_proto 与 relink_fields，不依赖 proto；需先开号")
    parser.add_argument("--parent-proto", action="append", default=[],
                        help="父协议路径，只读第一只。缺省时用系列那一份，没有则用框架 proto 一份")
    parser.add_argument("--code-root", default="", help="代码根；聚合闸门据此解析父协议")
    parser.add_argument("--series", default="", help="系列名；与 --code-root 一起解析父协议")
    args = parser.parse_args()
    data_root = workspace_root()
    arch = Path(args.module_dir) if args.module_dir else data_root / "xtemp"
    arch = arch if arch.name == "2-arch" else arch / "2-arch"
    if not arch.is_absolute():
        arch = (data_root / arch).resolve()
    runtime = arch / "runtime"
    errors: list[str] = []
    series_state = ""
    ownership_path = runtime / "code_ownership.yaml"
    if ownership_path.is_file():
        try:
            ownership = yaml.safe_load(read_text(ownership_path))
            if not isinstance(ownership, dict) or ownership.get("series_state") not in ("new", "existing"):
                raise ValueError("series_state 必须为 new 或 existing")
            series_state = ownership["series_state"]
        except (OSError, ValueError, yaml.YAMLError) as exc:
            return report(runtime, ["代码归属文件无效：%s" % exc], {})
    vocab_path = runtime / "slot_vocab.yaml"
    if vocab_path.is_file():
        POLICY.update(yaml.safe_load(read_text(vocab_path)) or {})
    if not policy().get("step_stem"):
        POLICY.setdefault("render", {})["relink"] = {
            "idle": "GameIdle", "step_stem": {}, "action_steps": [],
            "required_all": [], "required_by_stem": {}, "forbidden_by_stem": {},
        }

    flow_path = arch / "hld_flow.md"
    proto_path = arch / "protocol"
    hld_proto = arch / "hld_proto.md"
    reg_path = runtime / "registry.yaml"
    win_path = runtime / "xyid_window.md"
    rf_path = runtime / "relink_fields.yaml"
    required_paths = [flow_path, win_path, rf_path]
    for path in required_paths:
        if not path.is_file():
            errors.append("缺文件：%s" % path)
    if not reg_path.is_file() and not hld_proto.is_file():
        errors.append("缺文件：%s 或 %s" % (reg_path, hld_proto))
    if errors:
        return report(runtime, errors, {})

    stems, flow_issues = flow_stems(read_text(flow_path))
    errors.extend(flow_issues)
    begin, last, play_begin, play_last = window(read_text(win_path))
    missing_window = [k for k, v in (("relink_begin", begin), ("series_last", last)) if v is None]
    if reg_path.is_file():
        registry = yaml.safe_load(read_text(reg_path)) or {}
    else:
        registry = {"protocol": protocol_from_hld(hld_proto)}
    protocol = registry.get("protocol") or []
    has_play_relink = any(
        str(r.get("id", "")).startswith("MSG-RELINK") and norm(r.get("layer")) == "③"
        for r in protocol
    )
    if has_play_relink:
        missing_window += [k for k, v in
                           (("play_relink_begin", play_begin), ("play_last", play_last)) if v is None]
    if missing_window:
        errors.append(
            "xyid_window 缺 %s：%s（号只从本表读，禁止用默认窗）"
            % (" / ".join(missing_window), win_path)
        )
        return report(runtime, errors, {})

    config_names = {norm(r.get("name")) for r in protocol
                    if norm(r.get("name")).endswith("Config") and norm(r.get("layer")) == "②"}
    settle_names = {norm(r.get("name")) for r in protocol
                    if norm(r.get("name")).endswith("Settle") and norm(r.get("layer")) == "②"}
    rows = [r for r in protocol if str(r.get("id", "")).startswith("MSG-RELINK")]
    by_stem = {}
    for r in rows:
        st = relink_stem(r.get("name"))
        if st:
            by_stem[st] = r
    play_singles = play_single_relinks(protocol)
    play_staged = any(
        relink_stem(norm(r.get("name"))) and norm(r.get("layer")) == "③" for r in protocol
    )
    try:
        early_rf = yaml.safe_load(read_text(rf_path)) or {}
    except (OSError, yaml.YAMLError):
        early_rf = {}
    if not isinstance(early_rf, dict):
        early_rf = {}
    early_covers = early_rf.get("parent_covers")
    has_covers = isinstance(early_covers, list) and bool(early_covers)
    # 新框架只认单只非空闲 Relink（state 区分阶段）；按阶段拆消息的旧路径已删除。
    single_mode = True
    single = play_singles[0] if len(play_singles) == 1 else None
    series_new = series_state_of(read_text(win_path)) == "new"
    if series_new:
        if play_singles or play_staged:
            names = ",".join(norm(r.get("name")) or "?" for r in play_singles) or "分阶段"
            errors.append("系列未定型：Relink 只落②，③ 不得另建 Relink（实际 %s）" % names)
        series_singles = [
            r for r in protocol
            if "Relink" in norm(r.get("name"))
            and not relink_stem(norm(r.get("name")))
            and norm(r.get("layer")) == "②"
        ]
        if single_mode and len(series_singles) != 1:
            names = ",".join(norm(r.get("name")) or "?" for r in series_singles) or "无"
            errors.append("系列未定型：系列 Relink 必须恰好一条，实际 %d 条：%s" % (len(series_singles), names))
        elif len(series_singles) == 1:
            single = series_singles[0]
    elif single_mode and len(play_singles) != 1:
        names = ",".join(norm(r.get("name")) or "?" for r in play_singles) or "无"
        errors.append("本玩法 Relink 必须恰好一条，实际 %d 条：%s" % (len(play_singles), names))
    need_stems = [] if single_mode else [policy().get("idle") or "GameIdle"] + list(stems)
    shared_all = baseline_message_names(arch)
    frozen_ids = {}
    for path in sorted(proto_path.glob("*.proto")) if proto_path.is_dir() else []:
        for name, value in proto_msg_ids(read_text(path)).items():
            if name in frozen_ids and frozen_ids[name] != value:
                errors.append("已冻结消息号冲突：%s" % name)
            frozen_ids[name] = value

    for s in need_stems:
        if s not in by_stem:
            errors.append("registry 缺重连 Msg*RelinkOn%s（hld_flow 阶段会焊）" % s)
    for st, r in by_stem.items():
        if single_mode:
            continue
        if st not in need_stems:
            errors.append("registry 多出重连 %s（hld_flow 无对应焊装）" % r.get("name"))

    used_ids: dict[int, str] = {}
    for st in need_stems:
        row = by_stem.get(st)
        if not row:
            continue
        name = norm(row.get("name"))
        value = re.match(r"(\d+)", norm(row.get("xyid")))
        if not value:
            errors.append("%s: xyid 非数字" % name)
            continue
        num = int(value.group(1))
        if norm(row.get("layer")) == "③" and name in frozen_ids and frozen_ids[name] != num:
            errors.append("%s: 已冻结号=%d 与 registry=%d 不一致" % (name, frozen_ids[name], num))
        if num in used_ids and used_ids[num] != name:
            errors.append("重连号重复：%s 与 %s = %d" % (used_ids[num], name, num))
        used_ids[num] = name
        if name in shared_all and norm(row.get("layer")) != "③":
            continue
        layer = norm(row.get("layer")) or "②"
        lo, hi = band_for(layer, begin, last, play_begin, play_last)
        if not (lo <= num < hi):
            errors.append("%s: xyid=%d 不在%s重连窗 [%d,%d)"
                          % (name, num, "玩法层" if layer == "③" else "系列", lo, hi))
    msgs = []
    if not args.ir_only:
        for path in sorted(proto_path.glob("*.proto")) if proto_path.is_dir() else []:
            msgs.extend(proto_messages(read_text(path)))
        msg_map = {name: (xyid, body) for name, xyid, body in msgs}
        by_stem_msg = {relink_stem(name): name for name, _, _ in msgs if relink_stem(name)}
        order = [name for name, _, _ in msgs if relink_stem(name)]

        for stem in need_stems:
            name = by_stem_msg.get(stem)
            if not name:
                row = by_stem.get(stem) or {}
                # 系列已有实质协议时，② 重连消息定义只存在于 code_root 系列 proto（本模块只读复用），免在本模块 proto 重复定义
                if norm(row.get("name")) in shared_all and norm(row.get("layer")) != "③":
                    continue
                errors.append("proto 缺重连 Msg*RelinkOn%s" % stem)
                continue
            row = by_stem.get(stem)
            if row:
                want = re.match(r"(\d+)", norm(row.get("xyid")))
                got = msg_map[name][0]
                if want and got != int(want.group(1)):
                    errors.append("%s: proto ID=%s 与 registry=%s 不一致" % (name, got, want.group(1)))
            types = types_of(msg_map[name][1])
            # 现网 series 已落的重连消息属复用（非本模块新写）：字段契约由现网冻结，免检
            if name in shared_all and norm((row or {}).get("layer")) != "③":
                continue
            check_bodies(stem, types, errors, name, fields_of(msg_map[name][1]), config_names, settle_names)

        # 按本层号段过滤后比较声明顺序（同名跨层以 registry layer 为准）
        order_new = [n for n in order
                     if relink_stem(n) in need_stems
                     and norm((by_stem.get(relink_stem(n)) or {}).get("name")) == n
                     and n not in shared_all]
        expected_new = [norm((by_stem.get(stem) or {}).get("name")) for stem in need_stems
                        if norm((by_stem.get(stem) or {}).get("name")) in order_new]
        if order_new != expected_new:
            errors.append("proto 重连声明顺序与阶段序不一致：%s" % ",".join(order))

        for a_stem, b_stem in ((policy().get("distinct_pairs") or [])):
            a_msg = msg_map.get(by_stem_msg.get(a_stem, ""))
            b_msg = msg_map.get(by_stem_msg.get(b_stem, ""))
            if a_msg and b_msg and set(fields_of(a_msg[1])) == set(fields_of(b_msg[1])):
                errors.append("RelinkOn%s 与 RelinkOn%s 字段完全相同（必须区分）" % (a_stem, b_stem))

    def snake(n: str) -> str:
        return re.sub(r"(?<!^)(?=[A-Z])", "_", n[3:]).lower()

    # ② 状态袋/结果一旦出现，必须在其后每一阶段继续携带（Rec/C/结算袋除外）
    if rf_path.is_file():
        doc = {}
        try:
            raw = yaml.safe_load(rf_path.read_text(encoding="utf-8")) or {}
            if not isinstance(raw, dict):
                errors.append("relink_fields.yaml 必须是对象（base/state_stage/one_off）")
            else:
                doc = raw
        except (OSError, yaml.YAMLError) as exc:
            errors.append("relink_fields.yaml 无法解析：%s" % exc)
        for key in ("base", "state_stage", "one_off"):
            if key not in doc:
                errors.append("relink_fields.yaml 缺 %s 段" % key)
        base_raw = doc.get("base")
        base_raw = [] if base_raw is None else base_raw
        base_fields = set()
        if isinstance(base_raw, dict):
            base_fields = {str(k) for k in base_raw}
        elif isinstance(base_raw, (list, tuple, set)):
            base_fields = {str(x) for x in base_raw}
        else:
            errors.append("relink_fields.base 必须是列表或对象")
        state_field_stage = {}
        stage_fields = {}
        state_raw = doc.get("state_stage")
        state_raw = {} if state_raw is None else state_raw
        if isinstance(state_raw, dict):
            for key, value in state_raw.items():
                if isinstance(value, str):
                    state_field_stage[str(key)] = value
                elif isinstance(value, (list, tuple, set)):
                    stage_fields[str(key)] = [str(x) for x in value]
                else:
                    errors.append("relink_fields.state_stage[%s] 必须是阶段名或字段列表" % key)
        else:
            errors.append("relink_fields.state_stage 必须是对象")
        one_off_by_stage = {}
        one_raw = doc.get("one_off")
        one_raw = {} if one_raw is None else one_raw
        if isinstance(one_raw, dict):
            for key, value in one_raw.items():
                if not isinstance(value, (list, tuple, set)):
                    errors.append("relink_fields.one_off[%s] 必须是列表" % key)
                    continue
                one_off_by_stage[str(key)] = [str(x) for x in value]
        else:
            errors.append("relink_fields.one_off 必须是对象")
        scalar_by_stage = {}
        scalar_raw = doc.get("scalar_fields")
        scalar_raw = {} if scalar_raw is None else scalar_raw
        if isinstance(scalar_raw, dict):
            for key, value in scalar_raw.items():
                if isinstance(value, (list, tuple, set)):
                    scalar_by_stage[str(key)] = [str(x) for x in value]
                else:
                    errors.append("relink_fields.scalar_fields[%s] 必须是列表" % key)
        else:
            errors.append("relink_fields.scalar_fields 必须是对象")
        parent_covers = doc.get("parent_covers") or []
        if not isinstance(parent_covers, list):
            errors.append("relink_fields.parent_covers 必须是列表")
            parent_covers = []
        one_off_fields = {f for values in one_off_by_stage.values() for f in values}

        rf = {}
        single_body = ""
        if single_mode and single:
            rf["__play__"] = [str(x) for x in (single.get("fields") or [])]
        elif not single_mode:
            for row in registry.get("protocol") or []:
                nm = norm(row.get("name"))
                st = relink_stem(nm)
                if st:
                    rf[st] = list(row.get("fields") or [])
        order_stems = list(POLICY.get("relink_order") or list(POLICY.get("relink") or {})) or list(need_stems) or list(stems)
        order_index = {s: i for i, s in enumerate(order_stems)}
        for field, stage in state_field_stage.items():
            if stage not in order_index:
                errors.append("relink_fields.state_stage[%s]: 未知阶段 %s" % (field, stage))
        for stage in list(stage_fields) + list(one_off_by_stage) + list(scalar_by_stage):
            if stage not in order_index:
                errors.append("relink_fields: 未知阶段 %s" % stage)
        idle = policy().get("idle") or "GameIdle"
        for stem in order_stems:
            if single_mode:
                continue
            row = by_stem.get(stem)
            if not row:
                continue
            fields = {str(x) for x in (row.get("fields") or [])}
            expected = set()
            if stem != idle:
                expected.update(base_fields)
                for field, stage in state_field_stage.items():
                    if order_index.get(stage, 10 ** 9) <= order_index[stem] and field not in one_off_fields:
                        expected.add(field)
                for stage, names in stage_fields.items():
                    if order_index.get(stage, 10 ** 9) <= order_index[stem]:
                        expected.update(name for name in names if name not in one_off_fields)
            expected.update(scalar_by_stage.get(stem, []))
            missing = sorted(expected - fields)
            if missing:
                errors.append("%s: relink_fields 缺必带字段 %s"
                              % (row.get("name") or stem, ",".join(missing)))
        for stage, names in one_off_by_stage.items():
            if single_mode or stage not in order_index:
                continue
            row = by_stem.get(stage) or {}
            fields = {str(x) for x in (row.get("fields") or [])}
            missing = [name for name in names if name not in fields]
            if missing:
                errors.append("%s: one_off 字段不在本阶段 %s" % (stage, ",".join(missing)))
            later = set()
            for stem in order_stems[order_index[stage] + 1:]:
                later.update(str(x) for x in ((by_stem.get(stem) or {}).get("fields") or []))
            leaked = sorted(set(names) & later)
            if leaked:
                errors.append("%s: one_off 字段向后传播 %s" % (stage, ",".join(leaked)))
        for stage, names in scalar_by_stage.items():
            if single_mode or stage not in order_index:
                continue
            row = by_stem.get(stage) or {}
            fields = {str(x) for x in (row.get("fields") or [])}
            missing = [name for name in names if name not in fields]
            if missing:
                errors.append("%s: scalar_fields 不在本阶段 %s" % (stage, ",".join(missing)))
        seq = ["__play__"] if single_mode and single else [s for s in order_stems if s in rf]

        if single_mode and single:
            single_fields = {str(x) for x in (single.get("fields") or [])}
            declared_stages = (set(state_field_stage.values()) | set(stage_fields)
                               | set(one_off_by_stage) | set(scalar_by_stage))
            missing_stages = [s for s in stems if s not in declared_stages]
            if missing_stages:
                errors.append("单条 Relink 缺阶段承接：%s" % ",".join(missing_stages))
            expected = set(base_fields) | set(state_field_stage)
            for names in list(one_off_by_stage.values()) + list(scalar_by_stage.values()):
                expected.update(names)
            missing_fields = sorted(expected - single_fields)
            if missing_fields:
                errors.append("单条 Relink 缺字段：%s" % ",".join(missing_fields))
            if not parent_covers:
                errors.append("单条 Relink 缺 parent_covers：逐阶段声明嵌入的父层 Relink")
            parent_msgs = {}
            parent_paths = resolve_parent_proto_paths(args.parent_proto, args.code_root, args.series, series_state)
            if parent_covers and not parent_paths:
                errors.append("缺父协议，无法对账父层 Relink")
            for raw in parent_paths:
                if not raw.is_file():
                    errors.append("parent-proto 不存在：%s" % raw)
                    continue
                for name, _xyid, body in proto_messages(read_text(raw)):
                    parent_msgs[name] = fields_of(body)
            required_parents = parent_relink_names(parent_msgs)
            if parent_covers and parent_paths and any(p.is_file() for p in parent_paths) and not required_parents:
                errors.append("父协议没有可嵌入的 Relink")
            for path in sorted(proto_path.glob("*.proto")) if proto_path.is_dir() else []:
                for name, _xyid, body in proto_messages(read_text(path)):
                    if name == single.get("name"):
                        single_body = body
            field_types = dict(zip(fields_of(single_body), types_of(single_body))) if single_body else {}
            child_fields = set(fields_of(single_body)) if single_body else set(single_fields)
            embeds_scene_base = any(t.endswith("RelinkSceneBase") for t in field_types.values())
            if ("state" not in single_fields and "state" not in child_fields
                    and not embeds_scene_base
                    and not embedded_parent_carries_state(parent_covers)):
                errors.append("单条 Relink 缺 state，无法区分阶段")
            covered_stages = set()
            declared_parents = set()
            for item in parent_covers:
                if not isinstance(item, dict):
                    errors.append("parent_covers 项必须是对象")
                    continue
                stage = str(item.get("stage") or "").strip()
                message = str(item.get("message") or "").strip()
                field = str(item.get("field") or "").strip()
                if not stage or not message:
                    errors.append("parent_covers 项缺 stage/message")
                    continue
                if stage not in stems:
                    errors.append("parent_covers: 未知阶段 %s" % stage)
                    continue
                if parent_msgs and message not in required_parents:
                    errors.append("parent_covers: 父协议无此 Relink %s" % message)
                    continue
                covered_stages.add(stage)
                declared_parents.add(message)
                sub_fields = item.get("fields")
                expected_parent = set(parent_msgs.get(message) or [])
                if message in parent_msgs:
                    if not isinstance(sub_fields, list) or not sub_fields:
                        errors.append("parent_covers[%s]: 必须列出父消息 %s 的全部字段" % (stage, message))
                    else:
                        got_parent = {str(x) for x in sub_fields}
                        missing = sorted(expected_parent - got_parent)
                        extra = sorted(got_parent - expected_parent)
                        if missing:
                            errors.append("parent_covers[%s]: 父消息 %s 缺字段 %s" % (stage, message, ",".join(missing)))
                        if extra:
                            errors.append("parent_covers[%s]: 父消息 %s 多字段 %s" % (stage, message, ",".join(extra)))
                if field:
                    if field not in child_fields:
                        errors.append("parent_covers: 本层 Relink 缺嵌入字段 %s（%s）" % (field, message))
                    elif not args.ir_only and not field_types:
                        errors.append("parent_covers: proto 未找到本层 Relink %s，无法核对嵌入类型" % single.get("name"))
                    elif field_types:
                        ftype = field_types.get(field, "")
                        if ftype != message and not ftype.endswith("." + message):
                            errors.append("parent_covers: 字段 %s 类型 %s 不是父消息 %s" % (field, ftype, message))
                elif message in parent_msgs:
                    missing_flat = sorted(expected_parent - child_fields)
                    if missing_flat:
                        errors.append("parent_covers[%s]: 逐字段覆盖缺 %s" % (stage, ",".join(missing_flat)))
            if required_parents:
                missing_msgs = [n for n in required_parents if n not in declared_parents]
                if missing_msgs:
                    errors.append("parent_covers 漏父消息：%s" % ",".join(missing_msgs))
            missing_covers = [s for s in stems if s not in covered_stages]
            if parent_covers and missing_covers:
                errors.append("parent_covers 缺阶段：%s" % ",".join(missing_covers))

        if args.ir_only:
            idle = policy().get("idle") or "GameIdle"
            for stem in need_stems:
                if stem == idle:
                    continue
                row = by_stem.get(stem) or {}
                # 系列基线已落的重连消息属复用：字段由现网冻结，不按本模块契约复检（与 proto 分支同口径）
                if norm(row.get("name")) in shared_all and norm(row.get("layer")) != "③":
                    continue
                got = set(row.get("fields") or [])
                want = [snake(m) for m in (policy().get("required_all") or [])]
                want += [snake(m) for m in (policy().get("required_by_stem") or {}).get(stem, [])]
                if stem in (policy().get("snapshot_stems") or []):
                    want += [snake(m) for m in (policy().get("action_required") or [])]
                missing = [f for f in dict.fromkeys(want) if f not in got]
                if missing:
                    errors.append("%s: registry 缺必带字段 %s" % (row.get("name") or stem, ",".join(missing)))
                bad = [f for f in (policy().get("forbidden_by_stem") or {}).get(stem, []) if f in got]
                if bad:
                    errors.append("%s: registry 不得带 %s" % (row.get("name") or stem, ",".join(bad)))

        if not (single_mode and not single):
            state_fields = {}
            for row in registry.get("protocol") or []:
                name = norm(row.get("name"))
                if row.get("layer") != "②" or not name.startswith("Msg"):
                    continue
                if name.endswith(("Rec", "C", "Settle", "Config")):
                    continue
                if norm(row.get("role")) not in ("state", "success", "no_response"):
                    continue
                state_fields[snake(name)] = name
            for fld, msg in state_fields.items():
                if fld in one_off_fields:
                    continue
                # 系列基线已有消息（②）不向玩法层 ③ Relink 传播：③ 禁嵌 ②
                if msg in shared_all:
                    continue
                idxs = [i for i, s in enumerate(seq) if fld in (rf.get(s) or [])]
                if not idxs:
                    continue
                first = idxs[0]
                for s in seq[first + 1:]:
                    if fld not in (rf.get(s) or []):
                        errors.append("%s: %s 在 %s 出现后未继续携带（状态必须向后传播）"
                                      % (msg, fld, seq[first]))
                        break

            for fld, msg in state_fields.items():
                if not fld.endswith("_s"):
                    continue
                if not any(fld in (rf.get(s) or []) for s in seq):
                    errors.append("%s: %s 未进任何 Relink（状态结果必须随阶段重连）" % (msg, fld))

            # 自建三跳的本阶段 Rec 必须被至少一只 Relink 嵌入（否则断线拿不到候选）
            relink_bodies = [body for name, _, body in msgs if relink_stem(name)]
            if single_body:
                relink_bodies.append(single_body)
            for row in registry.get("protocol") or []:
                name = norm(row.get("name"))
                if not name.endswith("Rec") or row.get("layer") != "②":
                    continue
                if args.ir_only:
                    hit = any(snake(name) in (rf.get(s) or []) for s in seq)
                else:
                    hit = any(re.search(r"\b%s\b" % re.escape(name), body) for body in relink_bodies)
                if not hit:
                    errors.append("%s: 未进任何 Relink（重连拿不到候选）" % name)

    return report(
        runtime,
        errors,
        {"stems": len(stems), "registry": len(rows), "proto": 0 if args.ir_only else len(order)},
        ir_only=args.ir_only,
    )


def report(runtime: Path, errors: list[str], stats: dict, ir_only: bool = False) -> int:
    path = runtime / "relink_check.md"
    lines = ["# 重连协议校验", "", "结果：%s" % ("通过" if not errors else "失败"), ""]
    if stats:
        lines.extend(["| 指标 | 数量 |", "| --- | --- |"])
        lines.extend("| %s | %s |" % (k, v) for k, v in stats.items())
        lines.append("")
    lines.extend(["## 问题", ""])
    lines.extend("- %s" % e for e in errors) if errors else lines.append("- 无")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if errors:
        print("FAIL %d issue(s)" % len(errors))
        for e in errors:
            print("- %s" % e)
        print("report=%s" % path)
        return 1
    if ir_only:
        print("OK IR stems=%s relink=%s" % (stats.get("stems"), stats.get("registry")))
    else:
        print("OK stems=%s relink=%s" % (stats.get("stems"), stats.get("proto")))
    print("report=%s" % path)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print("FAIL %s" % exc)
        sys.exit(1)

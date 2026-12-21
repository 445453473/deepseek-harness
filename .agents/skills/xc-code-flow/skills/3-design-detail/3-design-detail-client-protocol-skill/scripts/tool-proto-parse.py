# -*- coding: utf-8 -*-
"""tool-proto-parse.py — 解析 proto + hld_proto.md → 结构化 JSON
由 3-design-detail-client-protocol-skill 调用，输出不依赖大模型推理。
用法：py -3 tool-proto-parse.py [--module <module>]
"""
import json
import re
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
_COMMON = next(p / "xc" / "tools" / "common" for p in SCRIPT_DIR.parents if (p / "xc" / "tools" / "common").is_dir())
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import skill_root, workspace_root  # noqa: E402
PROJECT_ROOT = skill_root()
XFLOW = workspace_root()

CONFIG_PATH = SCRIPT_DIR.parent / "references" / "yaml" / "proto-parse.yaml"


def _load_config():
    """按同级路径加载 proto-parse.yaml；缺文件或解析失败返回空表，不报错"""
    if not CONFIG_PATH.is_file():
        return {}
    try:
        import yaml
    except ImportError:
        return {}
    try:
        data = yaml.safe_load(CONFIG_PATH.read_text("utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


_CONFIG = _load_config()
# 中文拼音分词映射：连写拼音 → 分词后的 PascalCase（来自 yaml word_roots）
WORD_ROOTS = {
    str(k): str(v)
    for k, v in (_CONFIG.get("word_roots") or {}).items()
} if isinstance(_CONFIG.get("word_roots"), dict) else {}


def client_play_key(gi):
    """客户端类名前缀只认 play_key；game_key 是服务端身份，禁止用于客户端命名。"""
    return str(gi.get("play_key") or "").strip()


def load_game_info():
    """读目标 game_id 的配置，取 game_id / PlayKey / series / game"""
    spce = XFLOW / "doc" / "xc_spce_info.json"
    common = PROJECT_ROOT / "xc" / "tools" / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from game_identity import load_spce_file
    data = load_spce_file(spce)
    gi = data.get("game_info") or {}
    sv = data.get("server") or {}
    play_key = client_play_key(gi)
    return {
        "game_id": data.get("game_id") or gi.get("game_id", ""),
        "PlayKey": play_key,
        "series": sv.get("logic_series") or gi.get("logic_series", ""),  # 系列/基线
        "game": sv.get("logic_game") or gi.get("logic_game", ""),  # 玩法
        "client_res_id": str(gi.get("client_res_id") or data.get("game_id") or "").strip(),
    }


def parse_proto_enum(proto_path):
    """解析 proto 文件中的 XYID 枚举，返回 {成员名: 数值}"""
    text = proto_path.read_text("utf-8")
    result = {}
    in_enum = False
    for line in text.split("\n"):
        line = line.strip()
        if re.match(r"enum\s+\w+_XYID\s*\{", line):
            in_enum = True
            continue
        if in_enum and line == "}":
            in_enum = False
            continue
        if in_enum:
            m = re.match(r"(\w+)\s*=\s*(\d+)\s*;", line)
            if m:
                result[m.group(1)] = int(m.group(2))
    return result


def parse_proto_messages(proto_path):
    """解析 proto 文件中的 message 定义，返回 {消息名: {fields: [{name, type, number, comment}]}}"""
    text = proto_path.read_text("utf-8")
    messages = {}
    current_msg = None
    current_fields = []
    prev_comment = ""
    skip_nested_enum = 0  # 嵌套 enum 层级计数器
    skip_nested_msg = 0  # 嵌套 message 层级计数器（行消息嵌在父消息内）

    for line in text.split("\n"):
        stripped = line.strip()

        # 注释行
        if stripped.startswith("//"):
            prev_comment = stripped.lstrip("/ ").strip()
            continue

        # 嵌套 enum 开始（整行闭合的 enum MSGID { ... } 直接跳过，不计入层级）
        if current_msg and re.match(r"enum\s+\w+\s*\{", stripped):
            if re.match(r"enum\s+\w+\s*\{.*\}\s*$", stripped):
                continue
            skip_nested_enum += 1
            continue

        # 嵌套 enum 结束
        if skip_nested_enum > 0:
            if stripped == "}":
                skip_nested_enum -= 1
            continue

        # 嵌套 message 开始（父消息内定义行消息，整块跳过，不覆盖父消息）
        if current_msg and re.match(r"message\s+\w+\s*\{", stripped):
            skip_nested_msg += 1
            continue

        # 嵌套 message 结束
        if skip_nested_msg > 0:
            if stripped == "}":
                skip_nested_msg -= 1
            continue

        # message 开始
        m = re.match(r"message\s+(\w+)\s*\{", stripped)
        if m:
            current_msg = m.group(1)
            current_fields = []
            prev_comment = ""
            continue

        # message 结束
        if stripped == "}" and current_msg:
            messages[current_msg] = {"fields": current_fields}
            current_msg = None
            current_fields = []
            prev_comment = ""
            continue

        # 字段行
        if current_msg:
            field_m = re.match(
                r"(repeated\s+)?(\w+(?:\.\w+)*)\s+(\w+)\s*=\s*(\d+)\s*;",
                stripped,
            )
            if field_m:
                tail = stripped[field_m.end():].strip()
                inline = tail[2:].strip() if tail.startswith("//") else ""
                current_fields.append(
                    {
                        "repeated": field_m.group(1) is not None,
                        "type": field_m.group(2),
                        "name": field_m.group(3),
                        "number": int(field_m.group(4)),
                        "comment": inline or prev_comment,
                    }
                )
            prev_comment = ""

    return messages


def _header_index(cells):
    """按表头列名定位索引：XYID / 消息名 / 方向 / 说明 / 角色。"""
    idx = {}
    for i, cell in enumerate(cells):
        if cell.upper() == "XYID":
            idx["xyid"] = i
        elif "消息名" in cell or cell == "消息":
            idx["name"] = i
        elif cell == "方向":
            idx["direction"] = i
        elif cell == "说明":
            idx["semantic"] = i
        elif cell == "角色":
            idx["role"] = i
    return idx


def _section_bodies(text, predicate):
    """按标题切段。命中的标题只收集到下一个标题之前的正文。"""
    bodies = []
    capture = False
    buf = []

    def flush():
        if capture:
            bodies.append("\n".join(buf))

    for line in text.split("\n"):
        heading = re.match(r"^#{2,6}\s+(.+?)\s*$", line.strip())
        if heading:
            flush()
            buf = []
            capture = predicate(heading.group(1).strip())
            continue
        if capture:
            buf.append(line)
    flush()
    return bodies


def _parse_message_rows(text, semantic_from_role):
    """解析带 XYID / 消息 / 方向的表。无协议号或重复号跳过。"""
    result = []
    seen = set()
    idx = None
    for raw in text.split("\n"):
        line = raw.strip()
        if not line.startswith("|"):
            idx = None
            continue
        cells = [c.strip().strip("`") for c in line.split("|")[1:-1]]
        if not cells:
            continue
        if any(c.upper() == "XYID" for c in cells) and ("消息名" in line or "消息" in line):
            candidate = _header_index(cells)
            if "xyid" in candidate and "name" in candidate and "direction" in candidate:
                idx = candidate
                continue
            idx = None
        if idx is None:
            continue
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
            continue
        try:
            xyid = int(cells[idx["xyid"]])
        except (ValueError, IndexError):
            continue
        msg_name = cells[idx["name"]].split(".")[-1]
        if not msg_name or xyid in seen:
            continue
        seen.add(xyid)
        if semantic_from_role and "role" in idx and idx["role"] < len(cells):
            semantic = cells[idx["role"]]
        elif "semantic" in idx and idx["semantic"] < len(cells):
            semantic = cells[idx["semantic"]]
        else:
            semantic = cells[-1] if cells else ""
        role = cells[idx["role"]] if "role" in idx and idx["role"] < len(cells) else ""
        result.append(
            {
                "xyid": xyid,
                "message_name": msg_name,
                "direction": cells[idx["direction"]],
                "semantic": semantic,
                "role": role,
            }
        )
    return result


def parse_hld_proto(hld_path):
    """只解析 hld_proto.md「协议冻结」。语义取「角色」。没有该节则没有名单。"""
    text = hld_path.read_text("utf-8")
    freeze = _section_bodies(text, lambda title: title == "协议冻结" or title.startswith("协议冻结"))
    if not freeze:
        return []
    return _parse_message_rows("\n".join(freeze), semantic_from_role=True)


_EVENT_COLS = (
    ("原卡 ID", "card_id"),
    ("触发阶段/条件", "trigger"),
    ("事件", "event"),
    ("消息", "message"),
    ("字段", "fields"),
    ("本地触发依据", "local"),
    ("来源依据", "source"),
)
_CONSUME_COLS = (
    ("阶段", "stage"),
    ("客户端状态", "client_state"),
    ("需要的数据", "data"),
    ("承载消息 / 字段", "carrier"),
)


def _parse_mapped_table(body, columns):
    """解析第一张列名齐全的表，返回按 columns 映射后的行。"""
    wanted = [name for name, _key in columns]
    keys = {name: key for name, key in columns}
    result = []
    idx = None
    for raw in body.split("\n"):
        line = raw.strip()
        if not line.startswith("|"):
            idx = None
            continue
        cells = [c.strip().strip("`") for c in line.split("|")[1:-1]]
        if not cells:
            continue
        if all(name in cells for name in wanted):
            idx = {keys[name]: cells.index(name) for name in wanted}
            continue
        if idx is None:
            continue
        if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
            continue
        result.append({key: cells[i] if i < len(cells) else "" for key, i in idx.items()})
    return result


def parse_hld_relations(hld_path):
    """抽出「事件与消息」「客户端消费」，供协议详设原样抄入。"""
    text = hld_path.read_text("utf-8")
    events = []
    for body in _section_bodies(text, lambda title: title == "事件与消息" or title.startswith("事件与消息")):
        events.extend(_parse_mapped_table(body, _EVENT_COLS))
    consumption = []
    for body in _section_bodies(text, lambda title: "客户端消费" in title):
        consumption.extend(_parse_mapped_table(body, _CONSUME_COLS))
    return events, consumption


def stage_name(enum_val, series):
    """从枚举值提取阶段名，如 MSGID_RELINK_SWAP → Swap, <SERIES>_RELINK_ON_XXX → HuanZhang"""
    # 去掉枚举前缀 {series}_MSG_RELINK_ 或 {series}_RELINK_ 或 MSGID_RELINK_
    for prefix in [f"{series}_MSG_RELINK_", f"{series}_RELINK_", "MSGID_RELINK_"]:
        if enum_val.startswith(prefix):
            stage = enum_val[len(prefix):]
            break
    else:
        import re as _re
        stage = _re.sub(r"^[A-Z0-9]+_RELINK_", "", enum_val)
    # 去掉 ON_ 前缀
    stage = stage.replace("ON_", "")
    if stage in WORD_ROOTS:
        return WORD_ROOTS[stage]
    # fallback: 简单 pascal case
    return "".join(part.capitalize() for part in stage.split("_"))


def cmd_semantic(message_name: str, play_key: str, play_token: str = "") -> str:
    """消息名 -> Cmd 语义：去掉 Msg 前缀与玩法 token，保留客户端业务语义。

    标准命名用 play_key；play_token 只兼容旧消息名。
    """
    name = message_name[3:] if message_name.startswith("Msg") else message_name
    for token in (play_key, play_token):
        if token and name.lower().startswith(token.lower()):
            name = name[len(token):]
            break
    return name or message_name


def build_output(info, hld_messages, series_enum, series_msgs, game_enum, game_msgs=None, event_messages=None, client_consumption=None):
    """构建结构化 JSON"""
    play_key = info["PlayKey"]
    # 字段字典合并系列层与玩法层消息：两类消息的字段同取各自 proto 行尾注释
    msg_fields = dict(series_msgs)
    msg_fields.update(game_msgs or {})
    play_token = "".join(part.capitalize() for part in str(info.get("game") or "").split("_"))
    if not play_key:
        raise SystemExit("缺少 game_info.play_key：客户端 Cmd 类名禁止用 game_key 推导")
    series = info["series"].upper()  # 系列大写

    # 反向映射：数值 → 枚举名
    series_by_value = {v: k for k, v in series_enum.items()}
    series_by_value.update({v: k for k, v in game_enum.items()})

    def is_relink_msg(msg, enum_val):
        if "RELINK" in (enum_val or "").upper():
            return True
        if "relink" in (msg.get("message_name") or "").lower():
            return True
        return "重连" in (msg.get("role") or "")

    sc_messages = []
    cs_messages = []
    relink_messages = []

    for msg in hld_messages:
        xyid = msg["xyid"]
        enum_val = series_by_value.get(xyid, "")
        if not enum_val:
            continue

        is_relink = is_relink_msg(msg, enum_val)
        is_sc = msg["direction"] == "S→C"
        is_cs = msg["direction"] == "C→S" or msg["direction"] == "C↔S"

        if is_relink:
            relink_name = msg["message_name"]
            single_relink = "RelinkOn" not in relink_name
            stage = "All" if single_relink else stage_name(enum_val, series)
            # 系列 MsgRelinkOn* 与玩法新增 Msg<Game>RelinkOn* 必须用不同类名，避免覆盖基线。
            # 单只重连（无 RelinkOn<阶段>）用一个 Cmd 覆盖全部阶段；前缀从消息名派生。
            relink_prefix = (relink_name[3:] if relink_name.startswith("Msg") else relink_name) if single_relink else ""
            if not single_relink and relink_name.startswith("MsgRelinkOn"):
                relink_prefix = "MsgRelinkOn"
            elif not single_relink:
                m_prefix = re.match(r"Msg(\w+?)RelinkOn", relink_name)
                relink_prefix = (m_prefix.group(1) + "RelinkOn") if m_prefix else "RelinkOn"
            relink_messages.append(
                {
                    "xyid": xyid,
                    "enum_value": enum_val,
                    "message_name": msg["message_name"],
                    "cmd_class": (f"{play_key}{relink_name}Cmd" if single_relink
                                  else f"{play_key}{relink_prefix}{stage}Cmd"),
                    "cmd_file": (f"{play_key}{relink_name}Cmd.ts" if single_relink
                                 else f"{play_key}{relink_prefix}{stage}Cmd.ts"),
                    "stage": stage,
                    "single": single_relink,
                    "semantic": msg["semantic"],
                    "fields": msg_fields.get(msg["message_name"], {}).get("fields", []),
                }
            )
        elif is_sc:
            # S→C 局内消息：Cmd 名 = PlayKey + 业务语义 + Cmd；协议层玩法 token 不进类名
            semantic_key = cmd_semantic(msg["message_name"], play_key, play_token)
            sc_messages.append(
                {
                    "xyid": xyid,
                    "enum_value": enum_val,
                    "message_name": msg["message_name"],
                    "cmd_class": f"{play_key}{semantic_key}Cmd",
                    "cmd_file": f"{play_key}{semantic_key}Cmd.ts",
                    "semantic": msg["semantic"],
                    "fields": msg_fields.get(msg["message_name"], {}).get("fields", []),
                }
            )
        elif is_cs:
            cs_messages.append(
                {
                    "xyid": xyid,
                    "enum_value": enum_val,
                    "message_name": msg["message_name"],
                    "semantic": msg["semantic"],
                    "fields": msg_fields.get(msg["message_name"], {}).get("fields", []),
                }
            )

    seen_classes: dict[str, str] = {}
    for item in sc_messages + relink_messages:
        cls = item["cmd_class"]
        if play_token and play_token.lower() in cls.lower():
            raise SystemExit(
                "Cmd 类名包含协议层玩法 token %s：%s；类名只允许 %s 前缀"
                % (play_token, cls, play_key)
            )
        if not cls.startswith(play_key) or not cls.endswith("Cmd"):
            raise SystemExit("Cmd 类名必须为 {PlayKey}{语义}Cmd：%s" % cls)
        if cls in seen_classes:
            raise SystemExit(
                "Cmd 类名冲突：%s 同时由 %s 与 %s 生成，请调整 hld_proto 语义或命名"
                % (cls, seen_classes[cls], item["message_name"])
            )
        seen_classes[cls] = item["message_name"]

    return {
        "gameId": info["game_id"],
        "PlayKey": play_key,
        "series": info["series"],
        "series_enum": f"{series}_XYID",
        "series_first": series_enum.get(f"{series}_FIRST", 0),
        "series_last": series_enum.get(f"{series}_LAST", 99),
        "game": info["game"],
        "game_enum": f"{info['game'].upper()}_XYID",
        "game_first": game_enum.get(f"{info['game'].upper()}_FIRST", 0),
        "game_last": game_enum.get(f"{info['game'].upper()}_LAST", 1),
        "resBundle": info.get("client_res_id") or info["game_id"],
        "gameCmdDir": f"assets/{info.get('client_res_id') or info['game_id']}/script/protocol/gameCmd",
        "recoverCmdDir": "script/protocol/recoverCmd",
        "controller": f"{play_key}Controller",
        "gameStateEnum": f"{play_key}MahGameState",
        "messages": {
            "sc": sc_messages,
            "cs": cs_messages,
            "relink": relink_messages,
        },
        "event_messages": event_messages or [],
        "client_consumption": client_consumption or [],
    }


def main():
    module = ""
    for i, arg in enumerate(sys.argv):
        if arg == "--module" and i + 1 < len(sys.argv):
            module = sys.argv[i + 1]

    info = load_game_info()
    # module 缺省取 xc_spce_info.json 的 game_info.game_id（见 fw-rules-spce-info-mapping.md）
    module = module or info["game_id"]

    xtemp = workspace_root() / "xtemp" / module
    hld_path = xtemp / "2-arch" / "hld_proto.md"
    series_proto = xtemp / "2-arch" / "protocol" / f"{info['series']}_protocol.proto"
    game_proto = xtemp / "2-arch" / "protocol" / f"{info['game']}_protocol.proto"
    if not series_proto.is_file():
        candidates = sorted(
            (workspace_root() / "xcodeDev" / "game" / "server").rglob(f"{info['series']}_protocol.proto")
        )
        if candidates:
            series_proto = candidates[0]

    # 解析
    hld_messages = parse_hld_proto(hld_path)
    event_messages, client_consumption = parse_hld_relations(hld_path)
    series_enum = parse_proto_enum(series_proto)
    series_msgs = parse_proto_messages(series_proto)
    game_msgs = parse_proto_messages(game_proto)
    game_enum = parse_proto_enum(game_proto)

    # 构建输出
    output = build_output(
        info, hld_messages, series_enum, series_msgs, game_enum, game_msgs,
        event_messages, client_consumption,
    )

    # 输出 JSON（stdout + 落盘）
    json_text = json.dumps(output, ensure_ascii=False, indent=2)
    out_dir = xtemp / "3-design" / "client"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "proto_parse_result.json").write_text(json_text, "utf-8")
    print(json_text)


if __name__ == "__main__":
    main()
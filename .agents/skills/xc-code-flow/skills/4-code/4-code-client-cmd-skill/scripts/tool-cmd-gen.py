# -*- coding: utf-8 -*-

# @xc.asset id: tool-cmd-gen
# @layer: tool
# @stage: code
# @profile: -
# @purpose: tool-cmd-gen
# @owners: tools

"""客户端 Cmd 代码生成：读 M-client-protocol.md §4.1 + cmd/{MsgName}.md + proto → 生成 gameCmd/{ClassName}Cmd.ts。

每个 S→C 消息对应一个 Cmd 文件，落点 `assets/<client_res_id>/script/protocol/gameCmd/`。

- 枚举真相源：`2-arch/protocol/` 下 proto 文件的 XYID 枚举（消息名 → MSGID.ID 数值 → 枚举成员名）。
- 骨架对齐 base_mahjong/protocol/BaseMahCmdBase（dealXY / decodeData / dealData / xyid 字段）。
- dealData 写数据与 dispatch 均从 cmd/{MsgName}.md §2/§3 提取，不从消息名推导事件；字段名用 proto 消息字段定义做真值校验。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml
from typing import Optional

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[4]  # skills/4-code/4-code-client-cmd-skill/scripts → 技能包
_COMMON = PROJECT_ROOT / "xc" / "tools" / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from bootstrap import workspace_root  # noqa: E402
WORKSPACE = workspace_root()
SPCE_INFO_JSON_REL = "doc/xc_spce_info.json"

ENUM_OBJECT: str = ""
PROTO_NAME: str = ""

CMD_TEMPLATE = """import {{ {cmd_base_name} }} from "{cmd_base_import}";
{event_imports}{table_data_import}{game_data_import}import {{ {msg_type}, {enum_object} }} from "../{proto_base}";

/**
 * {responsibility}
 */
export class {class_name} extends {cmd_base_name} {{
    /**协议号 */
    xyid: number = {enum_object}.{xyid_member}

    /**
     * 解析并处理协议
     * @param buffer
     */
    dealXY(buffer: Uint8Array, justUpdateData: boolean = false): void {{
        this.dealData(this.decodeData(buffer), justUpdateData);
    }}

    /**
     * 解析协议
     * @param buffer
     * @returns decoded message
     */
    decodeData(buffer: Uint8Array): {msg_type} {{
        return {msg_type}.decode(buffer);
    }}

    /**
     * 处理协议数据
     * @param data
     */
    dealData(data: {msg_type}, justUpdateData: boolean = false): void {{
{deal_data_logic}
    }}
}}
"""


def _module_from_scope(scope: str) -> Path | None:
    """`<module>/3-design/runtime/client_scope.yaml` → `<module>`。"""
    if not scope:
        return None
    path = Path(scope).resolve()
    if path.name != "client_scope.yaml" or len(path.parents) < 3:
        return None
    return path.parents[2]


def _load_spce_info(module_dir: Path | None = None) -> dict:
    """读模块级 change.yaml（优先）/ 全局 change.yaml / xc_spce_info.json。"""
    candidates = []
    if module_dir is not None:
        candidates.append(Path(module_dir) / "change.yaml")
    candidates.append(WORKSPACE / "xtemp/change.yaml")
    for change in candidates:
        if not change.is_file():
            continue
        data = yaml.safe_load(change.read_text(encoding="utf-8")) or {}
        if data.get("project_info"):
            return data
    p = WORKSPACE / SPCE_INFO_JSON_REL
    if not p.is_file():
        raise FileNotFoundError("找不到 xc_spce_info.json: %s" % p)
    with open(p, encoding="utf-8") as fh:
        data = json.load(fh)
    common = PROJECT_ROOT / "xc" / "tools" / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    from game_identity import apply_game_config
    return apply_game_config(data, PROJECT_ROOT)


def _contract() -> dict:
    """读 profile contract 的 client 段；缺失时回退现有模板默认值。"""
    common = PROJECT_ROOT / "xc" / "tools" / "common"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    try:
        import profile_yaml
        return profile_yaml.contract_section("client", root=PROJECT_ROOT)
    except Exception:  # noqa: BLE001
        return {}


def _parse_md_table_value(content: str, section: str, key: str) -> Optional[str]:
    """从 md 表格中按表头列名提取 value（section 标题下所有表格，找到第一个含 key 列的表格）"""
    idx = content.find(section)
    if idx == -1:
        return None
    lines = content[idx:].split("\n")
    col_idx = -1
    header_done = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith("|"):
            if header_done:
                # 表格结束，重置状态，继续找下一个表格
                header_done = False
                col_idx = -1
            # 跳过 section 标题行自身，遇到下一个 section 标题则停止
            if i > 0 and stripped.startswith("## "):
                break
            continue
        if "---" in stripped:
            header_done = True
            continue
        parts = [p.strip() for p in stripped.split("|")]
        parts = [p for p in parts if p]
        if len(parts) < 2:
            continue
        if not header_done:
            # 表头行：找 key 所在列索引
            for j, h in enumerate(parts):
                if h.replace("`", "").strip().lower() == key.lower():
                    col_idx = j
                    break
            header_done = True
        else:
            # 数据行：取目标列
            if col_idx >= 0 and col_idx < len(parts):
                return parts[col_idx].replace("`", "").strip()
    return None


def _parse_md_kv_value(content: str, section: str, key: str) -> Optional[str]:
    """从 md 的“键 | 值”两列表格中按首列键名取原始值（保留反引号，供代码提取）"""
    idx = content.find(section)
    if idx == -1:
        return None
    for line in content[idx:].split("\n")[1:]:
        stripped = line.strip()
        if stripped.startswith("## "):
            break
        if not stripped.startswith("|"):
            continue
        parts = [p.strip() for p in stripped.split("|")]
        parts = [p for p in parts if p]
        norm = [p.replace("`", "").strip().lower() for p in parts]
        if len(parts) >= 2 and norm[0] == key.lower():
            return parts[1]
        # 兼容带 ID 列的业务表：| ID | 项 | 值 |
        if len(parts) >= 3 and norm[1] == key.lower():
            return parts[2]
    return None


def _split_md_row(line: str) -> list[str]:
    """把 markdown 表格行拆成单元格（去首尾竖线、反引号与空白）。"""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [cell.strip().replace("`", "").strip() for cell in s.split("|")]


def _extract_cmd_list(protocol_content: str) -> list[dict]:
    """从 M-client-protocol.md §4.1 提取局内 Cmd 清单（S→C）。

    按表头列名取值，兼容带 `ID` 列（7 列）与旧版无 `ID` 列（6 列）两种表。
    """
    cmds = []
    idx = protocol_content.find("### 4.1")
    if idx == -1:
        idx = protocol_content.find("4.1")
    if idx == -1:
        return cmds
    lines = protocol_content[idx:].split("\n")
    header: list[str] | None = None
    in_table = False
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            if in_table and stripped.startswith("#"):
                break
            continue
        cells = _split_md_row(stripped)
        if cells and all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
            in_table = True
            continue
        if not in_table:
            header = cells
            continue
        row = dict(zip(header, cells)) if header and len(cells) == len(header) else {}

        def _pick(*names: str) -> str:
            for name in names:
                value = row.get(name)
                if value:
                    return value
            return ""

        file_name = _pick("文件")
        class_name = _pick("类名")
        xyid = _pick("xyid", "XYID")
        message = _pick("消息")
        responsibility = _pick("职责")
        if not (file_name and class_name):
            # 无表头或表头不匹配时退回旧版 6 列顺序：文件|类名|xyid|消息|职责|来源
            parts = [c for c in cells if c]
            if len(parts) >= 6:
                file_name, class_name, xyid, message, responsibility = (
                    parts[0], parts[1], parts[2], parts[3], parts[4],
                )
            else:
                continue
        cmds.append({
            "file": file_name,
            "class_name": class_name,
            "xyid": xyid,
            "message": message,
            "responsibility": responsibility,
        })
    return cmds


def _parse_proto_xyid(proto_path: Path, enum_object: str | None = None) -> tuple[dict[int, str], dict[str, int]]:
    """解析 {layer}_protocol.proto：返回 ({数值: 枚举成员名}, {消息名: MSGID.ID 数值})

    enum_object 默认为系列枚举（向后兼容）；玩法层协议需显式传入 `{GAME}_XYID` 等。
    """
    content = proto_path.read_text(encoding="utf-8")
    enum_object = enum_object or ENUM_OBJECT

    enum_by_value: dict[int, str] = {}
    m = re.search(r"enum\s+%s\s*\{([^}]*)\}" % enum_object, content, re.S)
    if m:
        for name, val in re.findall(r"(\w+)\s*=\s*(\d+)\s*;", m.group(1)):
            enum_by_value[int(val)] = name

    msg_id_map: dict[str, int] = {}
    for mm in re.finditer(r"message\s+(\w+)\s*\{", content):
        msg_name = mm.group(1)
        # 限定在消息体内，避免把下一条消息的 MSGID 误配给无 MSGID 的内嵌消息
        brace_start = mm.end()
        depth = 1
        pos = brace_start
        while pos < len(content) and depth > 0:
            if content[pos] == "{":
                depth += 1
            elif content[pos] == "}":
                depth -= 1
            pos += 1
        body = content[brace_start:pos - 1]
        mid = re.search(r"enum\s+MSGID\s*\{([^}]*)\}", body, re.S)
        if mid:
            idm = re.search(r"ID\s*=\s*(\d+)\s*;", mid.group(1))
            if idm:
                msg_id_map[msg_name] = int(idm.group(1))

    return enum_by_value, msg_id_map


def _parse_proto_message_fields(proto_path: Path) -> dict[str, set[str]]:
    """解析 proto 文件中所有消息的字段名集合：{消息名: {字段名, ...}}

    从 proto 消息定义中提取字段名，作为字段名校验的真相源。
    例：MsgHuanZhangResult → {"direction", "seats", "out_mahs", "in_mahs", "is_timeout_submit", ...}
    """
    content = proto_path.read_text(encoding="utf-8")
    proto_fields: dict[str, set[str]] = {}

    for mm in re.finditer(r"message\s+(\w+)\s*\{", content):
        msg_name = mm.group(1)
        # 找到消息体的结束 }
        brace_start = mm.end()
        depth = 1
        pos = brace_start
        while pos < len(content) and depth > 0:
            if content[pos] == "{":
                depth += 1
            elif content[pos] == "}":
                depth -= 1
            pos += 1
        body = content[brace_start:pos - 1]

        fields: set[str] = set()
        # 匹配 proto 字段定义：repeated/optional/required type name = number;
        # 跳过 enum/oneof/message 内嵌定义
        for fm in re.finditer(r"^\s*(?:repeated|optional|required)?\s*[\w.]+\s+(\w+)\s*=\s*\d+\s*;", body, re.M):
            fields.add(fm.group(1))
        if fields:
            proto_fields[msg_name] = fields

    return proto_fields


def _validate_data_fields(deal_data_lines: list[str], msg_type: str, proto_fields: dict[str, set[str]], cmd_md_path: str) -> list[str]:
    """校验 dealData 写数据中 data.xxx / msg.xxx 字段引用是否存在于 proto 消息定义中

    返回错误列表，每个错误描述一个不存在的字段引用。
    """
    errors: list[str] = []
    valid_fields = proto_fields.get(msg_type)
    if not valid_fields:
        return errors

    # 只校验赋值右值（gameData.x = data.x / msg.x），不把说明文字里的 data.md 当字段
    data_ref_pattern = re.compile(r"=\s*(?:data|msg)\.(\w+)")
    for line in deal_data_lines:
        for m in data_ref_pattern.finditer(line):
            field_name = m.group(1)
            if field_name not in valid_fields:
                available = ", ".join(sorted(valid_fields))
                errors.append(
                    "[FAIL] 设计文档 %s 中引用字段 %s 不存在于 %s 消息定义中，"
                    "可用字段: [%s]" % (cmd_md_path, field_name, msg_type, available)
                )

    return errors


def _resolve_xyid_member(msg_name: str, enum_by_value: dict[int, str], msg_id_map: dict[str, int]) -> Optional[str]:
    """消息名 → MSGID.ID 数值 → {SERIES}_XYID 枚举成员名"""
    vid = msg_id_map.get(msg_name)
    if vid is None:
        return None
    return enum_by_value.get(vid)


def _build_deal_data_logic(cmd_md_content: str, play_key: str, msg_type: str) -> Optional[str]:
    """从 cmd/{MsgName}.md §3 提取 dealData 写数据，§2 提取 dispatch，规范化为方法体代码（含缩进）。

    返回 None 表示文档缺少 §2 dispatch 代码，调用方应报错而不是猜测事件名。
    """
    write_data = _parse_md_table_value(cmd_md_content, "## 3. Cmd", "dealData 写数据")
    dispatch_cell = _parse_md_kv_value(cmd_md_content, "## 2. 事件常量", "dispatch") or ""
    action_cell = _parse_md_table_value(cmd_md_content, "## 3. Cmd", "Controller 动作") or ""

    lines: list[str] = []

    if write_data and not write_data.strip().startswith("无"):
        raw = write_data.strip()
        # 只保留代码行；说明文字（含中文、非 gameData./this. 开头）不能进 Cmd 方法体
        picked = []
        for seg in re.split(r"<br\s*/?>", raw):
            code = seg.strip().strip("`").strip()
            if not code or re.search(r"[\u4e00-\u9fff]", code):
                continue
            if not (code.startswith("gameData.") or code.startswith("this.")):
                continue
            if "=" not in code and ".push(" not in code and ".length" not in code:
                continue
            picked.append(code)
        if picked:
            raw = "\n".join(picked)
        else:
            # 兼容极旧文档：去中文括号注释，截断 <br><br> 后说明文字
            raw = re.sub(r"[（][^）]*[）]", "", raw)
            raw = re.split(r"<br\s*/?>\s*<br\s*/?>", raw, maxsplit=1)[0].strip()
            raw = re.sub(r"<br\s*/?>", "\n", raw).strip()

        if raw:
            lines.append("        const gameData = this._gameData as %sGameData;" % play_key)
            # 替换 msg. → data.（参数名是 data）
            raw = re.sub(r"\bmsg\.", "data.", raw)
            if not raw.endswith(";"):
                raw += ";"
            # 为多行代码统一添加缩进（按花括号层级递进）
            indent = 0
            for code_line in raw.split("\n"):
                stripped = code_line.strip()
                if stripped.startswith("}"):
                    indent = max(0, indent - 1)
                lines.append("        " + "    " * indent + stripped)
                if stripped.endswith("{"):
                    indent += 1

    # 事件派发只认设计文档 §2 的 dispatch 代码；缺失即报错，禁止按消息名猜事件
    dispatch_code = None
    for code in re.findall(r"`([^`]+)`", dispatch_cell):
        if "this.dispatch(" in code:
            dispatch_code = code.strip()
            break

    if dispatch_code:
        if "winLost" in dispatch_code and "win_losts" in (dispatch_cell + action_cell):
            lines.append("        if (!justUpdateData) {")
            lines.append("            data.win_losts.forEach((winLost) => {")
            lines.append("                if (Number(winLost.score) !== 0) {")
            lines.append("                    %s;" % dispatch_code)
            lines.append("                }")
            lines.append("            });")
            lines.append("        }")
        else:
            lines.append("        if (!justUpdateData) {")
            lines.append("            %s;" % dispatch_code)
            lines.append("        }")
    elif dispatch_cell.strip().startswith("无"):
        # 设计明确“无事件派发”，只写数据
        pass
    else:
        return None

    if not lines:
        lines.append("        // 无持久化字段，无事件派发")
    if "justUpdateData" not in "\n".join(lines):
        lines.append("        void justUpdateData;")

    return "\n".join(lines)


def _get_play_key(define_content: str) -> Optional[str]:
    m = re.search(r"PlayKey[：:]\s*(\w+)", define_content)
    if m:
        return m.group(1)
    return None


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="客户端 Cmd 代码生成：读 xc_spce_info.json + proto + 设计文档 → 生成 gameCmd/{ClassName}Cmd.ts"
    )
    p.add_argument("--out", default=None)
    p.add_argument("--module-dir", default="",
                   help="模块目录；优先读其 change.yaml，缺省从 --scope 推导")
    p.add_argument("--scope", default="",
                   help="client_scope.yaml；按代码动作只生成 create/regenerate，跳过 no-change，edit 不覆盖")
    args = p.parse_args(argv)

    errors: list[str] = []
    generated: list[str] = []

    def _fail() -> int:
        result = {"gate_id": "CLIENT_CMD_GEN", "status": "FAIL", "errors": errors, "next_action": "fix_task"}
        if args.out:
            out = Path(args.out)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 2

    try:
        module_dir = Path(args.module_dir).resolve() if args.module_dir else _module_from_scope(args.scope)
        spce_info = _load_spce_info(module_dir)
        gi = spce_info.get("game_info") or {}
        sv = spce_info.get("server") or {}
        module = spce_info.get("game_id") or gi.get("game_id", "")
        client_res_id = str(gi.get("client_res_id") or module).strip()
        logic_series = str(sv.get("logic_series") or gi.get("logic_series") or "").strip()
        logic_game = str(gi.get("logic_game") or "").strip()
        client_code_root = (WORKSPACE / spce_info["project_info"]["client_code_root"]).resolve()
        global ENUM_OBJECT, PROTO_NAME, GAME_KEY
        raw_play = str(gi.get("play_key") or "").strip()
        GAME_KEY = raw_play
        if not GAME_KEY:
            errors.append("[FAIL] xc_spce_info.json 缺少 game_info.play_key，禁止猜测客户端类名前缀")
            return _fail()
        if not logic_series:
            errors.append("[FAIL] xc_spce_info.json 缺少 server.logic_series，禁止猜测协议系列")
            return _fail()
        ENUM_OBJECT = "%s_XYID" % logic_series.upper()
        PROTO_NAME = "%s_protocol.proto" % logic_series
    except Exception as exc:
        errors.append("[FAIL] 读 xc_spce_info.json 失败: %s" % exc)
        return _fail()

    if not client_code_root:
        errors.append("[FAIL] xc_spce_info.json 缺少 project_info.client_code_root")
        return _fail()

    xtemp_dir = WORKSPACE / "xtemp" / module
    design_dir = xtemp_dir / "3-design/client"
    protocol_md = design_dir / "M-client-protocol.md"
    define_md = design_dir / "M-client-define.md"
    cmd_dir = design_dir / "cmd"
    proto_dir = xtemp_dir / "2-arch/protocol"
    proto_path = proto_dir / PROTO_NAME

    if not protocol_md.is_file():
        errors.append("[FAIL] 找不到 M-client-protocol.md: %s" % protocol_md)
    if not define_md.is_file():
        errors.append("[FAIL] 找不到 M-client-define.md: %s" % define_md)
    if not proto_path.is_file():
        errors.append("[FAIL] 找不到协议真相源 %s: %s" % (PROTO_NAME, proto_path))
    if errors:
        return _fail()

    protocol_content = protocol_md.read_text(encoding="utf-8")
    define_content = define_md.read_text(encoding="utf-8")

    try:
        proto_paths = [proto_path]
        if logic_game and logic_game != logic_series:
            play_proto = proto_dir / ("%s_protocol.proto" % logic_game)
            if play_proto.is_file():
                proto_paths.append(play_proto)

        proto_index: dict[str, dict] = {}
        for pp in proto_paths:
            enum_object = "%s_XYID" % pp.stem.replace("_protocol", "").upper()
            enum_by_value, msg_id_map = _parse_proto_xyid(pp, enum_object)
            fields_by_msg = _parse_proto_message_fields(pp)
            for msg_name in set(msg_id_map) | set(fields_by_msg):
                if msg_name in proto_index and proto_index[msg_name]["proto_base"] != pp.stem:
                    print(
                        "[WARN] 消息 %s 同时出现在 %s 与 %s，使用后者的枚举/字段"
                        % (msg_name, proto_index[msg_name]["proto_base"], pp.stem),
                        flush=True,
                    )
                proto_index[msg_name] = {
                    "enum_object": enum_object,
                    "proto_base": pp.stem,
                    "enum_by_value": enum_by_value,
                    "msg_id_map": msg_id_map,
                    "fields": fields_by_msg.get(msg_name, set()),
                }
    except Exception as exc:
        errors.append("[FAIL] 解析协议真相源失败: %s" % exc)
        return _fail()

    proto_fields = {name: info["fields"] for name, info in proto_index.items()}

    play_key = _get_play_key(define_content)
    if not play_key:
        play_key = GAME_KEY
    contract = _contract()
    framework = contract.get("framework") or {}
    classes = framework.get("classes") or {}
    events = framework.get("events") or {}
    codegen = contract.get("codegen") or {}
    cmd_base_name = str(classes.get("cmd_base") or "BaseMahCmdBase")
    cmd_base_import = str(codegen.get("cmd_base_import") or "../../../base_mahjong/protocol/BaseMahCmdBase")
    define_import = str(codegen.get("define_import") or "../../../base_mahjong/config/BaseMahDefine")
    base_event = str(events.get("base") or "BaseMahGameEvent")
    cmd_list = _extract_cmd_list(protocol_content)

    scope_actions: dict[str, str] = {}
    if args.scope:
        scope_path = Path(args.scope)
        if not scope_path.is_file():
            errors.append("[FAIL] --scope 指定的文件不存在: %s" % scope_path)
            return _fail()
        try:
            scope_data = yaml.safe_load(scope_path.read_text(encoding="utf-8")) or {}
            for rows in (scope_data.get("modules") or {}).values():
                for row in rows or []:
                    action = str(row.get("代码动作") or "").strip()
                    for key in ("基座落点", "新玩法落点"):
                        for part in str(row.get(key) or "").split(","):
                            m = re.search(r"([A-Za-z0-9_./-]+\.ts)", part)
                            if m:
                                scope_actions[Path(m.group(1)).name] = action
        except Exception as exc:
            errors.append("[FAIL] 解析 --scope 失败: %s" % exc)
            return _fail()

    if not cmd_list:
        errors.append("[FAIL] 未从 M-client-protocol.md §4.1 提取到任何 Cmd 清单")
        return _fail()

    # 落点：script/protocol/gameCmd（按 client_res_id 动态落点）
    output_dir = (Path(client_code_root) / "assets" / client_res_id / "script/protocol/gameCmd").resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    for cmd_info in cmd_list:
        file_name = cmd_info["file"]
        class_name = cmd_info["class_name"]
        msg_type = cmd_info["message"]
        if "." in msg_type:
            msg_type = msg_type.rsplit(".", 1)[-1]

        output_path = output_dir / file_name
        action = scope_actions.get(file_name)
        if args.scope and not action:
            # 详设 §4.1 已点名、变更集/scope 没登记：文件不在就生成，已在就留给本步改内容。不当失败。
            detail = cmd_dir / ("%s.md" % msg_type)
            if output_path.is_file() or not detail.is_file():
                print("[cmd-gen] %s 不在 scope，保留现状" % file_name, flush=True)
                continue
            print("[cmd-gen] %s 不在 scope，按详设生成" % file_name, flush=True)
        elif args.scope:
            if action in ("no-change", "delete"):
                print("[cmd-gen] 跳过 %s（%s）" % (file_name, action), flush=True)
                continue
            if action == "edit" and output_path.is_file():
                print("[cmd-gen] %s 标记 edit，保留原文件，按补丁清单修改" % file_name, flush=True)
                continue
            if action == "edit" and not output_path.is_file():
                errors.append("[FAIL] %s 标记 edit 但文件不存在" % file_name)
                continue

        msg_meta = proto_index.get(msg_type)
        if not msg_meta:
            errors.append("[WARN] 两份协议真相源中均找不到消息 %s，跳过 %s" % (msg_type, class_name))
            continue

        enum_object = msg_meta["enum_object"]
        proto_base = msg_meta["proto_base"]
        xyid_member = _resolve_xyid_member(msg_type, msg_meta["enum_by_value"], msg_meta["msg_id_map"])
        if not xyid_member:
            errors.append("[WARN] 无法从 %s 解析 %s 的枚举成员名，跳过 %s" % (proto_base, msg_type, class_name))
            continue

        # 详设文档统一按消息名命名（cmd/MsgXxx.md）；不接受 Cmd 类名命名的旧文件
        cmd_md_path = cmd_dir / ("%s.md" % msg_type)
        cmd_md_content = ""
        if cmd_md_path.is_file():
            cmd_md_content = cmd_md_path.read_text(encoding="utf-8")
        if not cmd_md_content.strip():
            errors.append("[FAIL] 缺 Cmd 详设文档 %s，跳过 %s" % (cmd_md_path, class_name))
            continue

        # 校验设计文档中的 data.xxx 字段引用是否与 proto 定义一致
        write_data_raw = _parse_md_table_value(cmd_md_content, "## 3. Cmd", "dealData 写数据")
        if write_data_raw and not write_data_raw.strip().startswith("无"):
            writes_raw = [w.strip() for w in write_data_raw.replace("；", ";").split(";") if w.strip()]
            writes_raw = [re.sub(r"[（][^）]*[）]", "", w).strip() for w in writes_raw]
            field_errors = _validate_data_fields(writes_raw, msg_type, proto_fields, str(cmd_md_path))
            if field_errors:
                errors.extend(field_errors)
                continue  # 字段名错误，跳过生成，避免产出有编译错误的代码

        deal_data_logic = _build_deal_data_logic(cmd_md_content, play_key, msg_type)
        if deal_data_logic is None:
            errors.append("[FAIL] %s §2 未解析到 dispatch 代码，跳过 %s" % (cmd_md_path, class_name))
            continue

        event_imports = ""
        if ("%sGameEvent." % play_key) in deal_data_logic:
            event_imports += 'import { %sGameEvent } from "../../config/%sGameDefine";\n' % (play_key, play_key)
        if "BaseMahGameEvent." in deal_data_logic:
            event_imports += 'import { %s } from "%s";\n' % (base_event, define_import)
        if base_event != "BaseMahGameEvent" and ("%s." % base_event) in deal_data_logic and base_event not in event_imports:
            event_imports += 'import { %s } from "%s";\n' % (base_event, define_import)
        table_data_import = ""
        if "TableData." in deal_data_logic:
            table_data_import = 'import TableData from "../../../../common_game/data/TableData";\n'

        game_data_import = ""
        if "gameData" in deal_data_logic:
            game_data_import = 'import { %sGameData } from "../../data/%sGameData";\n' % (play_key, play_key)

        code = CMD_TEMPLATE.format(
            PlayKey=play_key,
            cmd_base_name=cmd_base_name,
            cmd_base_import=cmd_base_import,
            event_imports=event_imports,
            table_data_import=table_data_import,
            game_data_import=game_data_import,
            msg_type=msg_type,
            class_name=class_name,
            xyid_member=xyid_member,
            responsibility=cmd_info["responsibility"],
            deal_data_logic=deal_data_logic,
            enum_object=enum_object,
            proto_base=proto_base,
        )

        output_path = output_dir / file_name
        output_path.write_text(code, encoding="utf-8")
        generated.append(str(output_path))
        print("[cmd-gen] 生成 %s → %s (xyid=%s.%s)" % (file_name, output_path, enum_object, xyid_member), flush=True)

    if not generated and errors:
        return _fail()
    if not generated:
        print("[cmd-gen] 全部目标已在盘上且为 edit，无需生成", flush=True)

    result = {
        "gate_id": "CLIENT_CMD_GEN",
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "generated": generated,
        "output_dir": str(output_dir),
        "next_action": "continue" if not errors else "fix_task",
    }
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())

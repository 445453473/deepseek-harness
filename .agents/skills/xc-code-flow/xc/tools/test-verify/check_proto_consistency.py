#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_proto_consistency.py - 检查 server .proto 和 client .ts 协议定义是否一致

对比枚举（按值对齐比较名称）和消息名列表，发现不一致即 fail。

用法:
  py -3 check_proto_consistency.py [--module-dir <dir>] [--check]

退出码:
  0 = 一致
  1 = 不一致或文件缺失
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta

_BJT = timezone(timedelta(hours=8))

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_SKILL_ROOT = os.path.abspath(os.path.join(_SCRIPT_DIR, "..", "..", ".."))
_COMMON = os.path.join(_SKILL_ROOT, "xc", "tools", "common")
if _COMMON not in sys.path:
    sys.path.insert(0, _COMMON)
from bootstrap import workspace_root

_PROJECT_ROOT = str(workspace_root())

import _paths

_CLIENT_ROOT = os.path.join(
    _PROJECT_ROOT, "xcodeDev", "game", "client"
)


def _server_root():
    code_root = _paths.server_code_root()
    return str(code_root) if code_root else ""


def _frame_proto_stem():
    code_root = _paths.server_code_root()
    frame = _paths.frame_dir(code_root) if code_root else None
    if frame is None:
        return ""
    protos = sorted((frame / "protocol").glob("*_protocol.proto"))
    return protos[0].stem if protos else ""


def _client_base_dir():
    from profile_yaml import yaml_family
    family = yaml_family()
    return "base_%s" % family if family else ""


def log(msg):
    ts = datetime.now(tz=_BJT).strftime("%H:%M:%S")
    print("[proto] %s  %s" % (ts, msg))


def read_spce_info(project_root):
    """从目标 game_id 的 games/<id>.yaml 读 logic_series + logic_game + game_id + client_res_id"""
    common = os.path.join(_SKILL_ROOT, "xc", "tools", "common")
    if common not in sys.path:
        sys.path.insert(0, common)
    from game_identity import load_spce
    data = load_spce(_SKILL_ROOT)
    gi = dict(data.get("game_info") or {})
    sv = data.get("server") or {}
    if data.get("game_id"):
        gi["game_id"] = data["game_id"]
    if sv.get("logic_series"):
        gi["logic_series"] = sv["logic_series"]
    if sv.get("logic_game"):
        gi["logic_game"] = sv["logic_game"]
    return (gi.get("logic_series", ""), gi.get("logic_game", ""),
            gi.get("game_id", ""), gi.get("client_res_id", ""))


def parse_proto_enums(content):
    """从 .proto 内容提取枚举 {值: 名称}
    只提取外层 enum（如 <SERIES>_XYID），跳过 message 内部的 enum MSGID
    """
    result = {}
    # 用状态机逐行扫描，区分顶层 enum 和 message 内部 enum
    in_message = 0
    for line in content.split("\n"):
        stripped = line.strip()
        # 检测 message 开始
        if re.match(r"message\s+\w+\s*\{", stripped):
            in_message += 1
            continue
        # 检测 message 结束（简化：遇到 } 减层）
        if in_message > 0 and stripped == "}":
            in_message -= 1
            continue
        # 在 message 内部时跳过
        if in_message > 0:
            continue
        # 顶层 enum 的行
        mm = re.match(r"(\w+)\s*=\s*(\d+)\s*;", stripped)
        if mm and not stripped.startswith("//"):
            name = mm.group(1)
            value = int(mm.group(2))
            # 跳过 FIRST / LAST / NONE 等边界标记
            if name in ("NONE",):
                continue
            result[value] = name
    return result


def parse_ts_enums(content):
    """从 .ts 内容提取协议级枚举 {值: 名称}
    跳过消息级 MSGID 枚举（如 MsgXxxConfig_MSGID）和 UNRECOGNIZED
    """
    result = {}
    for m in re.finditer(r"export\s+enum\s+(\w+)\s*\{([^}]+)\}", content):
        enum_name = m.group(1)
        # 跳过消息级 MSGID 枚举
        if "_MSGID" in enum_name:
            continue
        body = m.group(2)
        for line in body.split("\n"):
            line = line.strip()
            if not line or line.startswith("//") or line.startswith("/**") or line.startswith("*"):
                continue
            mm = re.match(r"(\w+)\s*=\s*(-?\d+)", line)
            if mm:
                name = mm.group(1)
                value = int(mm.group(2))
                # 跳过 NONE / UNRECOGNIZED 等非协议值
                if name in ("NONE", "UNRECOGNIZED"):
                    continue
                result[value] = name
    return result


def parse_proto_messages(content):
    """从 .proto 内容提取 message 名列表"""
    names = set()
    for m in re.finditer(r"message\s+(\w+)\s*\{", content):
        names.add(m.group(1))
    return names


def parse_ts_messages(content):
    """从 .ts 内容提取 export interface / class 名列表"""
    names = set()
    for m in re.finditer(r"export\s+(?:interface|class)\s+(\w+)\s", content):
        names.add(m.group(1))
    return names


def compare_enums(server_enums, client_enums):
    """按值对齐比较枚举名，返回 diff 列表"""
    diffs = []
    all_values = set(server_enums.keys()) | set(client_enums.keys())
    for value in sorted(all_values):
        s_name = server_enums.get(value)
        c_name = client_enums.get(value)
        if s_name is None:
            diffs.append({"value": value, "server_name": None, "client_name": c_name, "type": "server_missing"})
        elif c_name is None:
            diffs.append({"value": value, "server_name": s_name, "client_name": None, "type": "client_missing"})
        elif s_name != c_name:
            diffs.append({"value": value, "server_name": s_name, "client_name": c_name, "type": "name_mismatch"})
    return diffs


def compare_messages(server_msgs, client_msgs):
    """比较消息名，返回 diff 列表
    过滤嵌套消息生成差异：server 的 Parent_Child 格式 vs client 的 Child 格式不算不一致
    ts-proto 将 .proto 嵌套 message（如 message MsgHands 在 message MsgDrawn 内）
    扁平化为 Parent_Child（如 MsgDrawn_MsgHands），需双向兼容。
    """
    diffs = []

    s_filtered = {n for n in server_msgs if "_" not in n}
    c_filtered = {n for n in client_msgs if "_" not in n}
    c_flat = {n for n in client_msgs if "_" in n}
    s_flat = {n for n in server_msgs if "_" in n}

    all_names = s_filtered | c_filtered
    for name in sorted(all_names):
        in_s = name in s_filtered
        in_c = name in c_filtered
        if in_s and not in_c:
            if any(f.endswith("_" + name) for f in c_flat):
                continue
            diffs.append({"server_name": name, "client_name": None, "type": "client_missing"})
        elif in_c and not in_s:
            if any(f.endswith("_" + name) for f in s_flat):
                continue
            diffs.append({"server_name": None, "client_name": name, "type": "server_missing"})
    return diffs


def check_pair(proto_name, server_path, client_path):
    """检查一对协议文件"""
    if not os.path.isfile(server_path):
        return {"proto": proto_name, "status": "error", "detail": "server 文件不存在: %s" % server_path}
    if not os.path.isfile(client_path):
        return {"proto": proto_name, "status": "error", "detail": "client 文件不存在: %s" % client_path}

    with open(server_path, "r", encoding="utf-8") as f:
        s_content = f.read()
    with open(client_path, "r", encoding="utf-8") as f:
        c_content = f.read()

    s_enums = parse_proto_enums(s_content)
    c_enums = parse_ts_enums(c_content)
    s_msgs = parse_proto_messages(s_content)
    c_msgs = parse_ts_messages(c_content)

    enum_diffs = compare_enums(s_enums, c_enums)
    msg_diffs = compare_messages(s_msgs, c_msgs)

    has_diff = len(enum_diffs) > 0 or len(msg_diffs) > 0
    return {
        "proto": proto_name,
        "server_path": os.path.relpath(server_path, _PROJECT_ROOT),
        "client_path": os.path.relpath(client_path, _PROJECT_ROOT),
        "status": "fail" if has_diff else "pass",
        "enum_diffs": enum_diffs,
        "message_diffs": msg_diffs,
    }


def main():
    parser = argparse.ArgumentParser(description="协议一致性检查")
    parser.add_argument("--module-dir", default=None, help="写预检日志路径")
    parser.add_argument("--check", action="store_true", help="只检查不写日志")
    args = parser.parse_args()

    logic_series, logic_game, game_id, client_res_id = read_spce_info(_PROJECT_ROOT)
    client_bundle = client_res_id or game_id
    log("logic_series=%s  logic_game=%s  game_id=%s  client_res_id=%s"
        % (logic_series, logic_game, game_id, client_bundle))

    # 推断协议文件对（服务端路径按 profile 解析）
    server_root = _server_root()
    frame_stem = _frame_proto_stem()
    series_dir = "game_%s" % logic_series
    game_server_dir = "%s_server" % logic_game
    server_proto_common = os.path.join(server_root, "src", series_dir, "common_game", "protocol")
    server_proto_game = os.path.join(server_root, "src", series_dir, game_server_dir, "protocol")
    client_proto_script = os.path.join(_CLIENT_ROOT, "assets", client_bundle, "script", "protocol")
    client_proto_base = os.path.join(_CLIENT_ROOT, "assets", client_bundle, _client_base_dir(), "protocol")

    pairs = [
        ("%s_protocol" % logic_series,
         os.path.join(server_proto_common, "%s_protocol.proto" % logic_series),
         os.path.join(client_proto_script, "%s_protocol.ts" % logic_series)),
        ("%s_protocol" % logic_game,
         os.path.join(server_proto_game, "%s_protocol.proto" % logic_game),
         os.path.join(client_proto_script, "%s_protocol.ts" % logic_game)),
    ]
    if frame_stem:
        frame = _paths.frame_dir(_paths.server_code_root())
        pairs.append(
            (frame_stem,
             os.path.join(str(frame), "protocol", "%s.proto" % frame_stem),
             os.path.join(client_proto_base, "%s.ts" % frame_stem))
        )

    results = []
    has_fail = False

    for name, s_path, c_path in pairs:
        result = check_pair(name, s_path, c_path)
        results.append(result)
        if result["status"] == "fail":
            has_fail = True
            log("[FAIL] %s" % name)
            for d in result.get("enum_diffs", []):
                if d["type"] == "name_mismatch":
                    log("  枚举不一致: %d  server=%s  client=%s" % (d["value"], d["server_name"], d["client_name"]))
                elif d["type"] == "server_missing":
                    log("  server 缺失: %d  client=%s" % (d["value"], d["client_name"]))
                elif d["type"] == "client_missing":
                    log("  client 缺失: %d  server=%s" % (d["value"], d["server_name"]))
            for d in result.get("message_diffs", []):
                if d["type"] == "client_missing":
                    log("  client 缺失消息: %s" % d["server_name"])
                elif d["type"] == "server_missing":
                    log("  server 缺失消息: %s" % d["client_name"])
        elif result["status"] == "error":
            has_fail = True
            log("[ERROR] %s: %s" % (name, result.get("detail", "")))
        else:
            log("[OK] %s 一致" % name)

    # 写预检日志
    if args.module_dir and not args.check:
        verify_dir = os.path.join(args.module_dir, "runtime", "gates", "proto")
        os.makedirs(verify_dir, exist_ok=True)
        ts = datetime.now(tz=_BJT).strftime("%Y-%m-%dT%H-%M-%S")
        log_path = os.path.join(verify_dir, "proto-verify-%s.json" % ts)
        data = {
            "timestamp": datetime.now(tz=_BJT).isoformat(),
            "status": "fail" if has_fail else "pass",
            "pairs": results,
        }
        with open(log_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    if has_fail:
        log("[FAIL] 协议不一致，后续步骤中止")
        sys.exit(1)
    else:
        log("[OK] 全部一致")
        sys.exit(0)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""autogp `messages.bin`（引擎 S→C / C→S 消息流）读取与 protobuf 线格式解码。

记录：u32 长度 | i32 座位 | u32 msg_id | i32 ask_id | u16 类型名长 | 类型名 | u32 载荷长 | 载荷（大端）。
只按字段号取值，不依赖 pb 描述文件；字段号由 game def 声明。
"""
from __future__ import annotations

import struct
from pathlib import Path
from typing import Any


class MessageError(RuntimeError):
    pass


def read_stream(path: Path) -> list[dict[str, Any]]:
    data = Path(path).read_bytes()
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(data):
        if i + 4 > len(data):
            raise MessageError("messages.bin 截断 @%d" % i)
        (size,) = struct.unpack(">I", data[i:i + 4])
        body = data[i + 4:i + 4 + size]
        i += 4 + size
        if len(body) < 18:
            raise MessageError("messages.bin 记录过短 @%d" % i)
        chair, msg_id, ask_id = struct.unpack(">iIi", body[:12])
        (name_len,) = struct.unpack(">H", body[12:14])
        kind = body[14:14 + name_len].decode("utf-8", "replace")
        j = 14 + name_len
        (payload_len,) = struct.unpack(">I", body[j:j + 4])
        out.append({"chair": chair, "msg_id": msg_id, "ask_id": ask_id, "kind": kind,
                    "payload": body[j + 4:j + 4 + payload_len]})
    return out


def _varint(buf: bytes, i: int) -> tuple[int, int]:
    shift = value = 0
    while True:
        if i >= len(buf):
            raise MessageError("varint 截断")
        b = buf[i]
        i += 1
        value |= (b & 0x7F) << shift
        if not b & 0x80:
            return value, i
        shift += 7


def _int32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - (1 << 32) if value & 0x80000000 else value


def decode(payload: bytes) -> dict[int, list[Any]]:
    """{字段号: [值…]}；varint 按 int32 归一，长度定界字段原样给 bytes。"""
    out: dict[int, list[Any]] = {}
    i = 0
    while i < len(payload):
        key, i = _varint(payload, i)
        field, wire = key >> 3, key & 7
        if wire == 0:
            value, i = _varint(payload, i)
            out.setdefault(field, []).append(_int32(value))
        elif wire == 2:
            size, i = _varint(payload, i)
            out.setdefault(field, []).append(payload[i:i + size])
            i += size
        elif wire == 5:
            out.setdefault(field, []).append(struct.unpack("<i", payload[i:i + 4])[0])
            i += 4
        elif wire == 1:
            out.setdefault(field, []).append(struct.unpack("<q", payload[i:i + 8])[0])
            i += 8
        else:
            raise MessageError("不支持的 wire type %d" % wire)
    return out


def ints(fields: dict[int, list[Any]], field: int) -> list[int]:
    """repeated 整数字段：兼容 packed（bytes）与非 packed。"""
    out: list[int] = []
    for value in fields.get(int(field)) or []:
        if isinstance(value, (bytes, bytearray)):
            i = 0
            while i < len(value):
                v, i = _varint(bytes(value), i)
                out.append(_int32(v))
        else:
            out.append(int(value))
    return out


def scalar(fields: dict[int, list[Any]], field: int, default: int = 0) -> int:
    values = ints(fields, field)
    return values[-1] if values else default


def plain(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """可 JSON 化视图（载荷转 hex）。"""
    return [{**m, "payload": bytes(m["payload"]).hex()} for m in messages]

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
协议引用一致性检查（跨阶段通用）

用途：静态扫描服务端源码中被引用、但当前 .proto 里已不存在的协议消息/枚举常量。
用于拦截「proto 换代但共享层引用未迁移」这类自相矛盾的交付物（land-source 交卷闸门 / accept-build 前置闸门）。

判定口径：
  1) 先收集 proto 定义集合：扫描 proto 目录下全部 .proto 的 message / enum 名、enum 成员常量。
  2) 再扫描源码引用：
     - <proto_pkg>::<Name> 形式：命名空间属于本项目 proto 包时，Name 必须存在于定义集合
     - 裸标识符 MsgXxx / MSG_XXX / SCMJ_XXX 等：不在任何已知 proto 定义集合中即记为失效引用
  3) 任一失效引用 → 退出码 1

用法：
  py -3 tool-common-check-proto-refs.py --series-dir <server_code_root>/src/game_<series>
  py -3 tool-common-check-proto-refs.py --series-dir <server_code_root>/src/game_<series> --extra-proto-dir <frame_dir>/protocol --output-json <path>
  py -3 tool-common-check-proto-refs.py --module-dir run/<module> --series-dir <server_code_root>/src/game_<series>   # 报告落 module-dir/runtime/gates/proto-refs/
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

_BJT = timezone(timedelta(hours=8))

SRC_EXT = (".h", ".hpp", ".hh", ".cpp", ".cc", ".cxx", ".inl")

RE_MESSAGE = re.compile(r"^\s*message\s+([A-Za-z_][A-Za-z0-9_]*)", re.M)
RE_ENUM = re.compile(r"^\s*enum\s+([A-Za-z_][A-Za-z0-9_]*)", re.M)
RE_ENUM_BODY = re.compile(r"^\s*enum\s+[A-Za-z_][A-Za-z0-9_]*\s*\{(.*?)\}", re.M | re.S)
RE_ENUM_VALUE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*=")
RE_PACKAGE = re.compile(r"^\s*(?:option\s+)?package\s+([A-Za-z_][A-Za-z0-9_.]*)\s*;", re.M)

# 源码里的候选引用：命名空间::名字
RE_QUALIFIED = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)::([A-Za-z_][A-Za-z0-9_]*)")
# 裸协议标识符：只认消息类命名（MsgXxx），避免把框架常量误判为协议名
RE_BARE_MSG = re.compile(r"\b(Msg[A-Z][A-Za-z0-9_]*)\b")
# 字符串字面量（日志串里出现消息名不是引用；pb 的 FileDescriptor 串尤其多）
RE_STRING_LITERAL = re.compile(r'"(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'')
# 源码内 class/struct 定义（本地/框架定义的消息类也算有效，避免误报）
RE_TYPE_DEF = re.compile(r"\b(?:class|struct)\s+([A-Za-z_][A-Za-z0-9_]*)")

# 生成物：由 protoc 产出，禁手改；一致性由「重发 pb」保证，不参与引用判定
GENERATED_SUFFIXES = (".pb.h", ".pb.cc")


# protoc 生成的派生符号后缀：判基名是否存在于 proto 定义
PROTO_GEN_SUFFIXES = (
    "_descriptor",
    "_MSGID",
    "_field_number",
    "_inited",
    "_class_data_",
    "_default_instance_",
    "_kIndexInFileMessages",
    "_arg",
)


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def iter_files(root, exts):
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            if name.lower().endswith(exts):
                yield os.path.join(dirpath, name)


def collect_proto_defs(proto_dirs):
    """返回 (names, pkg_prefixes, files)"""
    names = set()
    pkgs = set()
    files = []
    for root in proto_dirs:
        if not root or not os.path.isdir(root):
            continue
        for path in iter_files(root, (".proto",)):
            files.append(path)
            text = read_text(path)
            for m in RE_MESSAGE.finditer(text):
                names.add(m.group(1))
            for m in RE_ENUM.finditer(text):
                names.add(m.group(1))
            for m in RE_ENUM_BODY.finditer(text):
                for v in RE_ENUM_VALUE.finditer(m.group(1)):
                    names.add(v.group(1))
            for m in RE_PACKAGE.finditer(text):
                pkgs.add(m.group(1))
            # 文件基名也作为潜在命名空间（如 scmj_protocol.proto → scmj_protocol）
            base = os.path.basename(path)
            if base.endswith(".proto"):
                pkgs.add(base[: -len(".proto")])
    # 命名空间别名：C++ 常见 `namespace x = x_protocol;` → x_protocol 也登记 x
    for pkg in list(pkgs):
        if pkg.endswith("_protocol") and len(pkg) > len("_protocol"):
            pkgs.add(pkg[: -len("_protocol")])
    return names, pkgs, files


def collect_source_types(src_roots):
    """收集源码中 class/struct 定义名（框架/本地定义的消息类也算有效引用目标）"""
    types = set()
    for root in src_roots:
        if not root or not os.path.isdir(root):
            continue
        for path in iter_files(root, SRC_EXT):
            for m in RE_TYPE_DEF.finditer(read_text(path)):
                types.add(m.group(1))
    return types


def normalize_ref(name):
    """把 protoc 生成的派生符号还原成基名（消息/枚举名）：
    MsgXxx_MSGID_descriptor -> MsgXxx；MsgXxx_MSGID_ID -> MsgXxx；Xxx_descriptor -> Xxx
    """
    base = name
    if "_MSGID_" in base:
        base = base.split("_MSGID_", 1)[0]
    changed = True
    while changed:
        changed = False
        for suf in PROTO_GEN_SUFFIXES:
            if base.endswith(suf) and len(base) > len(suf):
                base = base[: -len(suf)]
                changed = True
                break
    return base


def scan_sources(src_roots, names, pkgs, include_generated=False):
    """扫描源码引用。

    - 跳过 protoc 生成物（*.pb.h / *.pb.cc，除非 include_generated）：生成物一致性由「按新 proto 重发 pb」保证
    - 先剥掉字符串字面量（日志串 / FileDescriptor 串里出现消息名不算引用）
    - 三类判定：命名空间限定、裸 MsgXxx、裸枚举常量（SCMJ_XXX 等）
    返回 (hits, skipped_generated)。
    """
    hits = []
    skipped_generated = 0
    enum_prefixes = tuple(sorted({p.upper() + "_" for p in pkgs if p}))
    re_bare_enum = re.compile(r"\b(" + "|".join(re.escape(p) for p in enum_prefixes) + r"[A-Z0-9_]{2,})\b") if enum_prefixes else None
    for root in src_roots:
        if not root or not os.path.isdir(root):
            continue
        for path in iter_files(root, SRC_EXT):
            if not include_generated and path.lower().endswith(GENERATED_SUFFIXES):
                skipped_generated += 1
                continue
            text = read_text(path)
            macro_lines = set()
            in_macro = False
            for idx, raw in enumerate(text.splitlines(), start=1):
                if in_macro or raw.lstrip().startswith("#define"):
                    macro_lines.add(idx)
                    in_macro = raw.rstrip().endswith("\\")
                else:
                    in_macro = False
            for lineno, line in enumerate(text.splitlines(), start=1):
                if lineno in macro_lines:
                    continue
                code = RE_STRING_LITERAL.sub('""', line.split("//", 1)[0])
                stripped = code.strip()
                if not stripped:
                    continue
                # 1) 命名空间限定引用：只在命名空间属于本项目 proto 包（含别名）时判定
                for m in RE_QUALIFIED.finditer(code):
                    ns, name = m.group(1), m.group(2)
                    if name.startswith("protobuf_"):
                        continue
                    derived = any(name.startswith(d + "_") for d in names)
                    if ns in pkgs and normalize_ref(name) not in names and not derived:
                        hits.append({
                            "file": path, "line": lineno, "kind": "qualified",
                            "ref": ns + "::" + name, "line_text": stripped[:200],
                        })
                # 2) 裸 MsgXxx 消息类：proto 与源码定义都没有 → 失效引用
                for m in RE_BARE_MSG.finditer(code):
                    token = m.group(1)
                    if normalize_ref(token) in names:
                        continue
                    if code[m.end():].lstrip().startswith("("):
                        continue
                    if any(token.startswith(d + "_") for d in names):
                        continue
                    hits.append({
                        "file": path, "line": lineno, "kind": "bare_msg",
                        "ref": token, "line_text": stripped[:200],
                    })
                # 3) 裸枚举常量（SCMJ_XXX / XZMJ_XXX …）
                if re_bare_enum:
                    for m in re_bare_enum.finditer(code):
                        token = m.group(1)
                        if normalize_ref(token) in names:
                            continue
                        hits.append({
                            "file": path, "line": lineno, "kind": "bare_enum",
                            "ref": token, "line_text": stripped[:200],
                        })
    return hits, skipped_generated


def group(hits):
    by_file = {}
    for h in hits:
        by_file.setdefault(h["file"], []).append(h)
    return by_file


def main():
    ap = argparse.ArgumentParser(description="协议引用一致性检查")
    ap.add_argument("--series-dir", required=True, help="游戏系列源码目录（含 **/protocol/*.proto 与源码）")
    ap.add_argument("--extra-proto-dir", action="append", default=[],
                    help="额外 proto 目录（可多次，如 <frame_dir>/protocol），其定义也视为有效")
    ap.add_argument("--src-dir", action="append", default=[],
                    help="额外被扫描源码目录（可多次；默认只扫 --series-dir）")
    ap.add_argument("--module-dir", default="", help="模块目录；给了则把报告写到 <module-dir>/runtime/gates/proto-refs/")
    ap.add_argument("--output-json", default="", help="结果 JSON 输出路径（可选）")
    ap.add_argument("--scan-subdir", action="append", default=[],
                    help="只扫描 series-dir 下的这些子目录（可多次，如 common_game 与 xzmj_server）；"
                         "不给则扫描整个 series-dir（会带入其它玩法的历史不一致噪声）")
    ap.add_argument("--include-generated", action="store_true",
                    help="连 protoc 生成物（*.pb.h / *.pb.cc）一起判定；默认跳过")
    args = ap.parse_args()

    series_dir = args.series_dir
    if not os.path.isdir(series_dir):
        print("[失败] series-dir 不存在: %s" % series_dir, file=sys.stderr)
        return 2

    proto_dirs = [series_dir] + list(args.extra_proto_dir)
    missing = [d for d in args.scan_subdir if not os.path.isdir(os.path.join(series_dir, d))]
    if missing:
        print("[失败] scan-subdir 不存在于 series-dir: %s" % ", ".join(missing), file=sys.stderr)
        return 2
    subdirs = [os.path.join(series_dir, d) for d in args.scan_subdir]
    src_roots = (subdirs if subdirs else [series_dir]) + list(args.src_dir)

    names, pkgs, proto_files = collect_proto_defs(proto_dirs)
    if not names:
        print("[失败] 未从 %s 收集到任何 proto 定义，无法判定" % proto_dirs, file=sys.stderr)
        return 2

    # 源码本地/框架定义的 class/struct 也视为有效目标（排除非 proto 来源的消息类）
    src_types = collect_source_types(src_roots + list(args.src_dir))
    names = names | src_types

    hits, skipped_generated = scan_sources(src_roots, names, pkgs, include_generated=args.include_generated)
    by_file = group(hits)

    print("[proto-refs] proto 文件 %d 个，定义 %d 项，命名空间 %d 个" % (len(proto_files), len(names), len(pkgs)))
    print("[proto-refs] 源码目录: %s" % ", ".join(src_roots))
    print("[proto-refs] 跳过 protoc 生成物 %d 个（*.pb.h / *.pb.cc；一致性由重发 pb 保证）" % skipped_generated)
    if not hits:
        print("[完成] 未发现失效协议引用")
    else:
        print("[失败] 发现 %d 处失效协议引用，涉及 %d 个文件：" % (len(hits), len(by_file)))
        for path, items in sorted(by_file.items()):
            print("  %s (%d 处)" % (path, len(items)))
            for item in items[:10]:
                print("    :%d [%s] %s" % (item["line"], item["kind"], item["ref"]))
            if len(items) > 10:
                print("    ... 其余 %d 处见 JSON" % (len(items) - 10))

    result = {
        "check": "proto_refs",
        "series_dir": series_dir,
        "proto_files_count": len(proto_files),
        "defined_names_count": len(names),
        "packages": sorted(pkgs),
        "skipped_generated_files": skipped_generated,
        "hits_count": len(hits),
        "files_count": len(by_file),
        "status": "pass" if not hits else "fail",
        "checked_at": datetime.now(tz=_BJT).isoformat(),
        "hits": hits,
    }

    out_paths = []
    if args.output_json:
        out_paths.append(args.output_json)
    if args.module_dir:
        out_dir = os.path.join(args.module_dir, "runtime", "gates", "proto-refs")
        out_paths.append(os.path.join(out_dir, "proto-refs-result.json"))
    for path in out_paths:
        parent = os.path.dirname(path)
        if parent and not os.path.isdir(parent):
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print("[proto-refs] 结果写入 %s" % path)

    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())

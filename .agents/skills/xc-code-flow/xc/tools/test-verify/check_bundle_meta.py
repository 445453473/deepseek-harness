# -*- coding: utf-8 -*-
"""
check_bundle_meta.py - 检查 client_res_id 资源包的 .meta 是否设置了 isBundle。

Cocos Creator 的 Asset Bundle 机制要求:目录的 .meta 文件中
userData.isBundle 必须为 true,引擎才会将该目录识别为可加载的 Asset Bundle。
Game.ts 的 assetManager.loadBundle(id) 依赖此配置,缺失则 loadBundle 失败。

整体流程:
  main()
    ├─ 读 --dir <client_dir> --res-id <res_id>
    ├─ 检查 assets/<res_id>.meta 是否存在
    ├─ 解析 JSON,检查 userData.isBundle 是否为 true
    ├─ 未设置且 --fix: 自动写入 isBundle: true,返回码 2
    └─ 未设置且无 --fix: 阻断,返回码 1

返回码:
  0 - 通过(isBundle 已为 true)
  1 - 阻断(未设置且未修复,或 meta 文件不存在/JSON 损坏)
  2 - 已修复(写入 isBundle: true,需 close+open 刷新编辑器)

用法:
  py -3 xc/tools/test-verify/check_bundle_meta.py --dir <dir> --res-id <id>
  py -3 xc/tools/test-verify/check_bundle_meta.py --dir <dir> --res-id <id> --fix
"""

import argparse
import json
import os
import sys


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def check_bundle_meta(client_dir, res_id):
    """检查 assets/<res_id>.meta 的 userData.isBundle 是否为 true。

    返回 (is_ok, message, need_refresh):
      - is_ok=True: 已正确设置
      - is_ok=False, need_refresh=False: 未设置或 meta 不存在
      - is_ok=False, need_refresh=True: --fix 修复后调用方需刷新编辑器
    """
    res_id = str(res_id or "").strip()
    if not res_id:
        return False, "res_id 为空", False

    meta_path = os.path.join(client_dir, "assets", res_id + ".meta")
    if not os.path.isfile(meta_path):
        return False, "meta 文件不存在: assets/%s.meta (资源包目录未导入 Cocos)" % res_id, False

    try:
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
    except json.JSONDecodeError as e:
        return False, "meta 文件 JSON 损坏: %s (%s)" % (meta_path, e), False

    user_data = meta.get("userData")
    if not isinstance(user_data, dict):
        return False, "userData 字段缺失或非对象: %s" % meta_path, False

    if user_data.get("isBundle") is True:
        return True, "isBundle 已设置为 true: %s" % meta_path, False

    return False, "userData.isBundle 未设置(需设为 true 才能作为 Asset Bundle 加载): %s" % meta_path, False


def fix_bundle_meta(client_dir, res_id):
    """在 assets/<res_id>.meta 的 userData 中写入 isBundle: true。

    返回 (is_ok, message):
      - True: 写入成功,需 close+open 刷新编辑器
      - False: 写入失败(meta 不存在/JSON 损坏/已设置)
    """
    res_id = str(res_id or "").strip()
    if not res_id:
        return False, "res_id 为空"

    meta_path = os.path.join(client_dir, "assets", res_id + ".meta")
    if not os.path.isfile(meta_path):
        return False, "meta 文件不存在: %s" % meta_path

    try:
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
    except json.JSONDecodeError as e:
        return False, "meta 文件 JSON 损坏: %s (%s)" % (meta_path, e)

    user_data = meta.get("userData")
    if not isinstance(user_data, dict):
        user_data = {}
        meta["userData"] = user_data

    if user_data.get("isBundle") is True:
        return True, "isBundle 已为 true,无需修复: %s" % meta_path

    user_data["isBundle"] = True

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        f.write("\n")

    return True, "已写入 isBundle: true: %s (需 close+open 刷新编辑器)" % meta_path


def main():
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(
        description="检查 client_res_id 资源包的 .meta 是否设置了 isBundle")
    parser.add_argument("--dir", required=True,
                        help="Cocos 工程根目录")
    parser.add_argument("--res-id", required=True,
                        help="client_res_id(如 10000/42272)")
    parser.add_argument("--fix", action="store_true",
                        help="未设置时自动修复(写入 isBundle: true)")
    args = parser.parse_args()

    if not os.path.isdir(args.dir):
        print("[失败] 工程目录不存在: %s" % args.dir, file=sys.stderr)
        return 1

    is_ok, msg, need_refresh = check_bundle_meta(args.dir, args.res_id)

    if is_ok:
        print("[通过] %s" % msg)
        return 0

    # 未设置
    if args.fix:
        fixed, fix_msg = fix_bundle_meta(args.dir, args.res_id)
        if fixed:
            print("[修复] %s" % fix_msg)
            print("[提示] 需 cocoscli close -> cocoscli open -> wait_mcp_ready 刷新编辑器后重试")
            return 2
        else:
            print("[失败] 修复失败: %s" % fix_msg, file=sys.stderr)
            return 1
    else:
        print("[失败] %s" % msg, file=sys.stderr)
        print("[提示] 加 --fix 自动修复(写入 isBundle: true)", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

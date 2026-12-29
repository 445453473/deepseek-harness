#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
deploy_template.py - 将 land-source-template 产物覆盖到 server / client 目标目录

用法:
  py -3 deploy_template.py [--template-dir <dir>] [--dry-run]

默认 template-dir = run/land-source-template

覆盖映射（目标路径按 profile / xc_spce_info 解析）:
  server/CMakeLists.txt              -> <code_root>/CMakeLists.txt
  server/src/game_<series>           -> <code_root>/src/game_<series>
  client/<client_res_id>             -> client/assets/<client_res_id>
"""

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402

import argparse
import os
import shutil
import sys
from datetime import datetime, timezone, timedelta

_BJT = timezone(timedelta(hours=8))

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = str(workspace_root())

# 源模板根（可被 --template-dir 覆盖）
_DEFAULT_TEMPLATE_DIR = os.path.join(str(workspace_root() / "run"), "land-source-template")

import _paths

# client 工程根
_CLIENT_ROOT = os.path.join(str(workspace_root()), "xcodeDev", "game", "client")


def _server_root():
    code_root = _paths.server_code_root()
    return str(code_root) if code_root else ""


def _cli_defaults():
    info = _paths.game_info()
    return (
        str(info.get("logic_series") or "").strip(),
        str(info.get("logic_game") or "").strip(),
        str(info.get("client_res_id") or info.get("game_id") or "").strip(),
    )


def log(msg):
    ts = datetime.now(tz=_BJT).strftime("%H:%M:%S")
    print("[deploy] %s  %s" % (ts, msg))


def force_copy(src, dst):
    """覆盖单个文件：dst 存在则先删"""
    if os.path.exists(dst):
        os.remove(dst)
    shutil.copy2(src, dst)
    log("覆盖文件: %s" % os.path.relpath(dst, _PROJECT_ROOT))


def force_copytree(src, dst):
    """覆盖整个目录：dst 存在则先整体删除再复制"""
    if os.path.exists(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    log("覆盖目录: %s -> %s" % (
        os.path.relpath(src, _PROJECT_ROOT),
        os.path.relpath(dst, _PROJECT_ROOT),
    ))


def _template_series_dirs(template_dir, series):
    """模板里的 series 目录：优先 game_<series>，否则唯一的 game_*。"""
    base = os.path.join(template_dir, "server", "src")
    preferred = os.path.join(base, "game_%s" % series) if series else ""
    if preferred and os.path.isdir(preferred):
        return preferred
    if not os.path.isdir(base):
        return ""
    cands = sorted(d for d in os.listdir(base) if d.startswith("game_"))
    return os.path.join(base, cands[0]) if len(cands) == 1 else ""


def deploy(template_dir, dry_run=False, series="", client_res_id=""):
    if not os.path.isdir(template_dir):
        log("[FAIL] 模板目录不存在: %s" % template_dir)
        return 1
    server_root = _server_root()
    if not server_root:
        log("[FAIL] 未解析到服务端代码根（检查 profile.code_root）")
        return 1

    # 覆盖映射表: (源路径, 目标路径, 类型 file/dir)
    mappings = [
        (
            os.path.join(template_dir, "server", "CMakeLists.txt"),
            os.path.join(server_root, "CMakeLists.txt"),
            "file",
        ),
    ]
    series_src = _template_series_dirs(template_dir, series)
    if series_src:
        mappings.append(
            (series_src, os.path.join(server_root, "src", os.path.basename(series_src)), "dir")
        )
    if client_res_id:
        mappings.append(
            (
                os.path.join(template_dir, "client", client_res_id),
                os.path.join(_CLIENT_ROOT, "assets", client_res_id),
                "dir",
            )
        )

    errors = 0
    for src, dst, kind in mappings:
        if not os.path.exists(src):
            log("[FAIL] 源不存在: %s" % os.path.relpath(src, _PROJECT_ROOT))
            errors += 1
            continue

        if dry_run:
            log("[dry-run] %s -> %s" % (
                os.path.relpath(src, _PROJECT_ROOT),
                os.path.relpath(dst, _PROJECT_ROOT),
            ))
            continue

        try:
            if kind == "file":
                force_copy(src, dst)
            else:
                force_copytree(src, dst)
        except Exception as e:
            log("[FAIL] 覆盖失败: %s -> %s  %s" % (
                os.path.relpath(src, _PROJECT_ROOT),
                os.path.relpath(dst, _PROJECT_ROOT),
                e,
            ))
            errors += 1

    if errors > 0:
        log("[FAIL] 完成，%d 个错误" % errors)
        return 1

    log("[OK] 全部覆盖完成")
    return 0


def main():
    parser = argparse.ArgumentParser(description="部署 land-source-template 产物")
    parser.add_argument("--template-dir", default=_DEFAULT_TEMPLATE_DIR,
                        help="模板根目录（默认 run/land-source-template）")
    parser.add_argument("--dry-run", action="store_true", help="只打印不执行")
    parser.add_argument("--series", default="", help="系列短名（缺省读 xc_spce_info）")
    parser.add_argument("--client-res-id", default="", help="客户端资源 ID（缺省读 xc_spce_info）")
    args = parser.parse_args()

    series_default, _game, res_default = _cli_defaults()
    sys.exit(
        deploy(
            args.template_dir,
            args.dry_run,
            series=args.series or series_default,
            client_res_id=args.client_res_id or res_default,
        )
    )


if __name__ == "__main__":
    main()

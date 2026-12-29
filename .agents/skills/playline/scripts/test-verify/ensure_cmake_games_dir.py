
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
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
accept-build / local-dev stack 共用工具：
编译前预检 CMakeLists.txt 的 UNIFIED_GAMES_DIR 是否指向正确游戏系列目录。

从 xc_spce_info.json 读 logic_series，推断游戏目录 game_<series>，
检查 CMakeLists.txt 的 UNIFIED_GAMES_DIR 行是否匹配，不匹配则自动修复。

问题背景：
  CMakeLists.txt 的 UNIFIED_GAMES_DIR 固定为某个系列目录。
  切换系列后若不改，CMake 扫描不到游戏目录，报
  "No games registered" 致命错误。本脚本在编译前自动检测并修复。

流程:
  main()
    ├─ 读 xc_spce_info.json 的 logic_series
    ├─ 推断游戏目录 game_<series>
    ├─ 验证 <code_root>/src/game_<series> 目录存在
    ├─ 读 CMakeLists.txt 的 UNIFIED_GAMES_DIR 行
    ├─ 当前值 != game_<series> → 修复
    └─ 已匹配 → 跳过

返回码:
  0 - ok（已匹配或已修复）
  1 - error（文件不存在 / 解析失败 / 目录不存在）
  2 - arg 错误

用法:
  py -3 ensure_cmake_games_dir.py
  py -3 ensure_cmake_games_dir.py --check  # 只检查不修复
  py -3 ensure_cmake_games_dir.py --module-dir run/42272  # 写预检日志
"""
import argparse
import datetime
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
import _paths

DEFAULT_SPCE_INFO = os.path.join(
    str(workspace_root()), "req", "xc_spce_info.json"
)


def _default_cmakelists():
    code_root = _paths.server_code_root()
    return str(code_root / "CMakeLists.txt") if code_root else ""


def _default_server_src():
    code_root = _paths.server_code_root()
    return str(code_root / "src") if code_root else ""

# 匹配 set(UNIFIED_GAMES_DIR ${UNIFIED_SHARED_SRC_DIR}/<dir_name>)
GAMES_DIR_RE = re.compile(
    r'(set\s*\(\s*UNIFIED_GAMES_DIR\s+\$\{UNIFIED_SHARED_SRC_DIR\}/)(\w+)(\s*\))'
)

# 匹配 xc_spce_info.json 的 logic_series 字段
SERIES_RE = re.compile(
    r'"logic_series"\s*:\s*"([^"]+)"'
)


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def read_logic_series(spce_info_path):
    """从目标 game 配置读 logic_series。旧版把字段写在 JSON 里时仍认正则。

    返回 (series, error)。
    """
    if not os.path.isfile(spce_info_path):
        return None, "xc_spce_info.json 不存在: %s" % spce_info_path
    with open(spce_info_path, "r", encoding="utf-8") as f:
        text = f.read()
    m = SERIES_RE.search(text)
    if m:
        return m.group(1), None
    common = os.path.join(REPO_ROOT, "scripts", "common")
    if common not in sys.path:
        sys.path.insert(0, common)
    from game_identity import load_spce_file
    data = load_spce_file(spce_info_path)
    sv = data.get("server") or {}
    gi = data.get("game_info") or {}
    series = str(sv.get("logic_series") or gi.get("logic_series") or "").strip()
    if not series:
        return None, "目标游戏配置无 logic_series"
    return series, None


def extract_current_games_dir(cmakelists_text):
    """从 CMakeLists.txt 内容中提取 UNIFIED_GAMES_DIR 当前指向的目录名。

    返回 (dir_name, full_match, groups) 或 (None, None, None)。
    """
    m = GAMES_DIR_RE.search(cmakelists_text)
    if not m:
        return None, None, None
    return m.group(2), m.group(0), m.groups()


def fix_cmake_games_dir(cmakelists_path, expected_dir, check_only=False):
    """检查并修复 CMakeLists.txt 的 UNIFIED_GAMES_DIR。

    返回 (status, detail)：
      status="matched"  已匹配，无需修复
      status="fixed"    已修复
      status="mismatch" 不匹配且 check_only=True，未修复
      status="error"    文件不存在或解析失败
    """
    if not os.path.isfile(cmakelists_path):
        return "error", {"reason": "CMakeLists.txt 不存在: %s" % cmakelists_path}
    with open(cmakelists_path, "r", encoding="utf-8") as f:
        content = f.read()

    current_dir, full_match, groups = extract_current_games_dir(content)
    if current_dir is None:
        return "error", {
            "reason": "CMakeLists.txt 中未找到 UNIFIED_GAMES_DIR 行",
            "hint": "确认 CMakeLists.txt 含 set(UNIFIED_GAMES_DIR ${UNIFIED_SHARED_SRC_DIR}/<dir>) 行",
        }

    if current_dir == expected_dir:
        return "matched", {
            "current": current_dir,
            "expected": expected_dir,
        }

    if check_only:
        return "mismatch", {
            "current": current_dir,
            "expected": expected_dir,
            "cmakelists": cmakelists_path,
        }

    # 修复：替换目录名部分
    new_content = GAMES_DIR_RE.sub(
        lambda m: '%s%s%s' % (m.group(1), expected_dir, m.group(3)),
        content
    )
    with open(cmakelists_path, "w", encoding="utf-8") as f:
        f.write(new_content)

    return "fixed", {
        "current": current_dir,
        "expected": expected_dir,
        "cmakelists": cmakelists_path,
    }


def write_preflight_log(module_dir, status, detail):
    """写预检日志 JSON（module_dir 非空时）。

    路径：<module-dir>/runtime/gates/server/verify/cmake-preflight-<ts>.json
    """
    if not module_dir:
        return None
    ts = datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    log_dir = os.path.join(module_dir, "runtime", "gates", "server", "verify")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "cmake-preflight-%s.json" % ts)
    report = {
        "ok": status in ("matched", "fixed"),
        "status": status,
        "detail": detail,
        "generated_at": ts,
    }
    with open(log_file, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return log_file


def main():
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(
        description="编译前预检 CMakeLists.txt 的 UNIFIED_GAMES_DIR 是否匹配 logic_series"
    )
    parser.add_argument("--spce-info", default=DEFAULT_SPCE_INFO,
                        help="xc_spce_info.json 路径")
    parser.add_argument("--cmakelists", default="",
                        help="CMakeLists.txt 路径（缺省按 code_root）")
    parser.add_argument("--server-src", default="",
                        help="服务端 src 目录（缺省按 code_root）")
    parser.add_argument("--module-dir", default="",
                        help="产物目录（非空时写预检日志 JSON）")
    parser.add_argument("--check", action="store_true",
                        help="只检查不修复")
    args = parser.parse_args()
    args.cmakelists = args.cmakelists or _default_cmakelists()
    args.server_src = args.server_src or _default_server_src()
    if not args.cmakelists or not args.server_src:
        print("[失败] 未解析到服务端代码根（检查 profile.code_root）", file=sys.stderr)
        return 1

    # 1. 读 logic_series
    series, err = read_logic_series(args.spce_info)
    if err:
        print("[失败] %s" % err, file=sys.stderr)
        return 1
    expected_dir = "game_%s" % series
    print("[series] logic_series=%s -> 期望目录=%s" % (series, expected_dir))

    # 2. 验证游戏目录存在
    game_dir_path = os.path.join(args.server_src, expected_dir)
    if not os.path.isdir(game_dir_path):
        # 兼容新结构 src/games
        games_alt = os.path.join(args.server_src, "games")
        if os.path.isdir(games_alt):
            print("[提示] %s 不存在，但 src/games 新结构存在（兼容模式）" % expected_dir)
            # 新结构下 UNIFIED_GAMES_DIR 应指向 games，不修复
            status, detail = "matched", {
                "current": "games",
                "expected": "games",
                "note": "新结构 src/games/，无需修复",
            }
        else:
            print("[失败] 游戏目录不存在: %s" % game_dir_path, file=sys.stderr)
            print("[提示] 确认 xc_spce_info.json 的 logic_series 正确", file=sys.stderr)
            return 1
    else:
        # 3. 检查并修复 CMakeLists.txt
        status, detail = fix_cmake_games_dir(
            args.cmakelists, expected_dir, check_only=args.check
        )

    # 4. 输出结果
    if status == "matched":
        print("[预检] UNIFIED_GAMES_DIR 已匹配: %s" % expected_dir)
    elif status == "fixed":
        print("[修复] UNIFIED_GAMES_DIR: %s -> %s" % (
            detail["current"], detail["expected"]))
        print("[修复] 文件: %s" % detail["cmakelists"])
    elif status == "mismatch":
        print("[警告] UNIFIED_GAMES_DIR 不匹配: 当前=%s 期望=%s" % (
            detail["current"], detail["expected"]))
        print("[警告] --check 模式，未修复。去掉 --check 自动修复。")
    elif status == "error":
        print("[失败] %s" % detail.get("reason", "未知"), file=sys.stderr)
        if "hint" in detail:
            print("[提示] %s" % detail["hint"], file=sys.stderr)
        return 1

    # 5. 写预检日志（module_dir 非空时）
    log_file = write_preflight_log(args.module_dir, status, detail)
    if log_file:
        print("[日志] %s" % log_file)

    return 0 if status in ("matched", "fixed") else 1


if __name__ == "__main__":
    sys.exit(main())

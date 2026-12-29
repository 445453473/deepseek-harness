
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
# -*- coding: utf-8 -*-
"""
accept-build client lane: browserlogs 安全包装脚本

问题背景:
  previewscene 打开浏览器预览并记录 pageId 到 preview_page.json,
  auto_play 打完一局后, 下一步 browserlogs 读浏览器日志。
  但如果在这两步之间目标浏览器被关闭(CDP Chrome 崩溃/用户手关/进程被杀),
  browserlogs 会:
    1. 检测 CDP Chrome 不可达 -> 自动重启 Chrome(但新 Chrome 是空白页,
       旧预览页已丢失) -> 用旧 pageId 查 -> "Page not found" 假通过
    2. 某些场景下 cdp-cli 等待已不存在的页面响应 -> 流程卡死

三层防护:
  A. 预检预览页存活: 读 preview_page.json 的 pageId, 用 cdp-cli tabs 查当前
     页面列表, pageId 不在 -> 直接报 FAIL"预览页丢失", 不调 browserlogs(避免
     卡死/无效结果)
  B. 超时兜底: browserlogs 调用加 subprocess timeout, 卡死时杀进程报 FAIL
  C. 结果校验: browserlogs 返回后检测输出/JSON 含 "Page not found" /
     "LIST_CONSOLE_FAILED" -> 判 FAIL(不当作"通过")

用法:
  py -3 scripts/test-verify/run_browserlogs.py --dir <client_code_root>
      [--type error] [--all] [--timeout 120] [--before-ts <ISO>]

输出:
  退出码 0 = 成功(预览页存活 + browserlogs 无 error)
  退出码 1 = 预览页丢失 / browserlogs 超时 / 结果含 Page not found / 有 error
  整理日志: <module-dir 或 dir>/runtime/gates/client/verify/browserlogs.log
"""
import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys

# 北京时间 UTC+8
_BJT = datetime.timezone(datetime.timedelta(hours=8))

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DEFAULT_CLIENT_DIR = os.path.join(
    str(workspace_root()), "xcodeDev", "game", "client"
)
DEFAULT_MODULE_DIR = os.path.join(
    str(workspace_root()), "run", "test-verify-run"
)


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _now_bjt():
    return datetime.datetime.now(tz=_BJT)


def _find_cdp_cli(client_dir):
    """定位 cdp-cli 入口 js。"""
    candidates = [
        os.path.join(client_dir, "cocos_tools", "cocoscli", "deps",
                     "cdp-cli", "build", "index.js"),
        os.path.join(client_dir, "cocos_tools", "cocoscli", "vendor",
                     "cdp-cli", "build", "index.js"),
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


def read_preview_page_id(client_dir):
    """读 preview_page.json 的 pageId。返回 (pageId, raw_dict, error)。"""
    path = os.path.join(client_dir, ".cocoscli", "preview_page.json")
    if not os.path.isfile(path):
        return None, None, "preview_page.json 不存在(未跑过 previewscene?)"
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        return None, None, "解析 preview_page.json 失败: %s" % e
    pid = data.get("pageId") or data.get("page_id")
    if not pid:
        return None, data, "preview_page.json 无 pageId 字段"
    return pid, data, None


def cdp_tabs(cdp_path):
    """调 cdp-cli tabs 列出当前 CDP Chrome 页面。返回 (list_of_ids, error)。"""
    try:
        r = subprocess.run(
            ["node", cdp_path, "tabs"],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=30,
        )
    except subprocess.TimeoutExpired:
        return None, "cdp-cli tabs 超时(30s), Chrome 可能卡死"
    except FileNotFoundError:
        return None, "node 不可用"
    if r.returncode != 0:
        # Chrome 未启动时 cdp-cli tabs 可能非 0 退出, 视为无页面
        return [], None
    out = r.stdout.strip()
    if not out:
        return [], None
    ids = []
    # cdp-cli tabs 输出可能是单行 JSON 或 JSON 数组
    try:
        data = json.loads(out)
        if isinstance(data, list):
            for tab in data:
                tid = tab.get("id") if isinstance(tab, dict) else None
                if tid:
                    ids.append(tid)
        elif isinstance(data, dict):
            tid = data.get("id")
            if tid:
                ids.append(tid)
    except ValueError:
        # 非 JSON, 尝试正则提取 id
        import re
        for m in re.finditer(r'"id"\s*:\s*"([^"]+)"', out):
            ids.append(m.group(1))
    return ids, None


def run_browserlogs_cmd(client_dir, log_type, all_flag, timeout):
    """subprocess 调 cocoscli browserlogs, 带超时兜底。
    返回 (returncode, stdout, timed_out)。"""
    import shutil
    # Windows 上 subprocess.run 不查 PATH, 须用完整路径(npm link 的 .cmd)
    cocoscli_exe = shutil.which("cocoscli") or shutil.which("cocoscli.cmd")
    if not cocoscli_exe:
        return -1, "cocoscli 命令不在 PATH(跑 install_cocoscli.py --force 重 link)", False
    cmd = [cocoscli_exe, "browserlogs", client_dir]
    if log_type:
        cmd += ["--type", log_type]
    if all_flag:
        cmd.append("--all")
    print("[run] %s (timeout %ds)" % (" ".join(cmd), timeout))
    try:
        r = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout,
        )
        return r.returncode, r.stdout + r.stderr, False
    except subprocess.TimeoutExpired:
        return -1, "(browserlogs 超时 %ds, 进程已杀)" % timeout, True


def find_latest_browserlogs_json(client_dir, before_ts=None):
    """找最新的 browserlogs-*.json。before_ts 给定时只取该时间之后的。"""
    log_dir = os.path.join(client_dir, ".cocoscli", "logs", "browserlogs")
    if not os.path.isdir(log_dir):
        return None
    files = [f for f in os.listdir(log_dir) if f.endswith(".json")]
    if not files:
        return None
    # 按文件名时间戳排序(文件名含 ISO 时间)
    files.sort(reverse=True)
    if before_ts:
        # 只取 before_ts 之后的(by mtime)
        bt = os.path.getmtime(before_ts) if os.path.isfile(before_ts) else None
        if bt is not None:
            files = [f for f in files
                     if os.path.getmtime(os.path.join(log_dir, f)) >= bt]
        files.sort(reverse=True)
    if not files:
        return None
    return os.path.join(log_dir, files[0])


def check_page_not_found(stdout, json_path):
    """检测 browserlogs 结果是否含 Page not found(预览页丢失假通过)。
    返回 (is_invalid, reason)。"""
    markers = ["Page not found", "LIST_CONSOLE_FAILED"]
    for m in markers:
        if m in stdout:
            return True, "browserlogs 输出含 '%s'(预览页丢失, 结果无效)" % m
    if json_path and os.path.isfile(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            logs = data.get("logs") or []
            for lg in logs:
                msg = (lg.get("message") or "") if isinstance(lg, dict) else str(lg)
                code = (lg.get("code") or "") if isinstance(lg, dict) else ""
                for m in markers:
                    if m in msg or m in code:
                        return True, "browserlogs JSON 含 '%s'(预览页丢失)" % m
        except (OSError, ValueError):
            pass
    return False, None


def count_real_errors(json_path):
    """从 browserlogs JSON 统计真实 error 条数(排除 Page not found)。
    返回 (count, errors_list)。"""
    if not json_path or not os.path.isfile(json_path):
        return 0, []
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return 0, []
    logs = data.get("logs") or []
    real = []
    markers = ["Page not found", "LIST_CONSOLE_FAILED"]
    error_types = ("error", "severe", "critical")
    for lg in logs:
        if not isinstance(lg, dict):
            continue
        # cocoscli browserlogs 用 text/type；旧格式用 message/error/code。两者都兼容。
        msg = lg.get("message") or lg.get("text") or ""
        code = lg.get("code") or ""
        ltype = str(lg.get("type") or "").lower()
        if any(m in msg or m in code or m in ltype for m in markers):
            continue
        if lg.get("error") or code or ltype in error_types:
            real.append(lg)
    return len(real), real


def main():
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(
        description="accept-build client lane: browserlogs 安全包装(预检预览页+超时兜底+结果校验)"
    )
    parser.add_argument("--dir", default=DEFAULT_CLIENT_DIR,
                        help="client Cocos 工程根(默认 game-mahjong client)")
    parser.add_argument("--type", default="error",
                        help="日志类型(默认 error)")
    parser.add_argument("--all", action="store_true",
                        help="不限条数")
    parser.add_argument("--timeout", type=int, default=120,
                        help="browserlogs 超时秒数(默认 120, 卡死时杀进程)")
    parser.add_argument("--before-ts", default="",
                        help="ISO 时间戳, 只读该时间之后的 browserlogs JSON")
    parser.add_argument("--module-dir", default=DEFAULT_MODULE_DIR,
                        help="产物目录(整理日志落点, 默认 test-verify-run)")
    args = parser.parse_args()

    client_dir = os.path.abspath(args.dir)
    start = _now_bjt()

    # ===== A. 预检预览页存活 =====
    print("[预检] 读 preview_page.json 确认预览页是否存活")
    pid, pp_raw, err = read_preview_page_id(client_dir)
    if err:
        print("[失败] %s" % err)
        print("[提示] 先跑 run_preview_and_auto.py 打开预览再读日志")
        return 1
    print("[预检] preview_page.json pageId=%s" % pid)

    cdp_path = _find_cdp_cli(client_dir)
    if not cdp_path:
        print("[失败] 找不到 cdp-cli(build/index.js)")
        return 1

    tab_ids, tab_err = cdp_tabs(cdp_path)
    if tab_err:
        print("[失败] cdp-cli tabs 查询失败: %s" % tab_err)
        print("[提示] Chrome 可能卡死; 确认 CDP Chrome 可达后重跑")
        return 1
    if pid not in (tab_ids or []):
        print("[失败] 预览页已丢失: pageId=%s 不在当前 CDP Chrome 页面列表" % pid)
        print("[提示] 目标浏览器可能被关闭/崩溃. 须重跑 run_preview_and_auto.py"
              " 重新打开预览+打一局, 再读日志")
        if tab_ids:
            print("[提示] 当前可用页面: %s" % ", ".join(tab_ids))
        else:
            print("[提示] 当前 CDP Chrome 无任何页面(可能未启动或空白)")
        return 1
    print("[预检] 预览页存活: pageId=%s 在当前页面列表" % pid)

    # ===== B. 调 browserlogs(超时兜底) =====
    rc, output, timed_out = run_browserlogs_cmd(
        client_dir, args.type, args.all, args.timeout)
    if timed_out:
        print("[失败] browserlogs 超时 %ds, 进程已杀(可能卡死)" % args.timeout)
        print("[提示] Chrome/cdp-cli 可能挂起; 重跑 run_preview_and_auto.py")
        return 1
    # 打印 browserlogs 原始输出
    print(output)

    # ===== C. 结果校验(Page not found -> FAIL) =====
    json_path = find_latest_browserlogs_json(client_dir, args.before_ts or None)
    invalid, inv_reason = check_page_not_found(output, json_path)
    if invalid:
        print("[失败] %s" % inv_reason)
        print("[提示] 预览页在 browserlogs 执行期间丢失. 须重跑"
              " run_preview_and_auto.py 再读日志")
        return 1

    # 统计真实 error
    err_count, err_list = count_real_errors(json_path)
    if args.module_dir and json_path:
        dest_dir = os.path.join(os.path.abspath(args.module_dir), "accept-build", "runtime",
                                "gates", "client", "verify")
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, os.path.basename(json_path))
        try:
            shutil.copy2(json_path, dest)
            with open(os.path.join(dest_dir, "browserlogs-summary.json"), "w", encoding="utf-8") as fh:
                json.dump({"source": json_path, "copy": dest, "errors": err_count,
                           "items": err_list[:50]}, fh, ensure_ascii=False, indent=2)
            print("[证据] browserlogs -> %s" % dest)
        except OSError as exc:
            print("[提示] browserlogs 证据复制失败: %s" % exc)
    dur = (_now_bjt() - start).total_seconds()

    if rc != 0:
        print("[失败] browserlogs 退出码 %d, %d error(s)" % (rc, err_count))
        return 1
    if err_count > 0:
        print("[失败] browserlogs 检测到 %d 条 error" % err_count)
        for e in err_list[:5]:
            msg = e.get("message", "")
            print("  %s" % (msg[:120] if msg else str(e)[:120]))
        return 1

    print("[完成] browserlogs 无 error (耗时 %.1fs)" % dur)
    if json_path:
        print("[日志] %s" % json_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

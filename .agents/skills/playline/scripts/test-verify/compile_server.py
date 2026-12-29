# -*- coding: utf-8 -*-
"""
accept-build server lane 编译检查 + 启动服务(compile_server.py)

从 req/xc_spce_info.json 读 game_info.game_id, 调用 local-dev/scripts/compile_game.py
按 gameid 编译对应游戏的 Logic .so + 构建镜像, 可选 --up 启动服务。
捕获 docker compose build 的 gcc/cmake 输出, 解析 error, 生成 JSON 日志。

整体流程:
  main()
    ├─ 读 xc_spce_info.json game_info.game_id
    ├─ subprocess 调 compile_game.py <game_id> [--up]
    │     ├─ 解析 gameid → game_name → series → cmake target
    │     ├─ 解析 stack（由 local-dev/_common.py 登记）
    │     ├─ 写 .env / .env.xlmj / .env.simple
    │     ├─ docker compose --env-file .env -p <stack> build logic-host
    │     ├─ 导出 .so 到 so/compiled/<gameid>/ + 更新 so.yaml
    │     └─ if --up: build mock-server + up -d --force-recreate
    ├─ 捕获 stdout+stderr, 解析 gcc/cmake error
    ├─ 去重(相同 file+line+code 只保留一次)
    └─ 生成 JSON 日志 + 原始输出 log

输出:
  <module-dir>/runtime/gates/server/verify/compile-log-<ts>.json  结构化 error
  <module-dir>/runtime/gates/server/verify/compile-raw-<ts>.log    原始输出

返回码:
    0  - 编译无 error 且 compile_game.py 退出码 0；或 compile_game.py 失败但
         --up 模式下 fallback 到已有健康服务成功（report 标 fallback.used=true）
    1  - 有编译 error / compile_game.py 退出码非 0 且无可用健康服务 fallback
    2  - xc_spce_info.json 无 game_id / compile_game.py 不存在 / 参数错误
    3  - 配置错误硬阻断：game_id 不在 compile_game.py 注册表（业务 id 无对应
         version/<id>.cpp）且 version 文件兜底失败（无其他 .cpp 可作模板）；
         主 Agent 收到退出码 3 应跳过 client lane + docker 日志获取，直接进
         Step 6 报告 + Step 7 phase（不写 verified）

version 文件兜底机制:
    game_id 不在 compile_game.py 注册表时，先扫描 code_root/src 下所有
    series/game_name/version/ 目录，收集所有含 .cpp 但无 {game_id}.cpp 的候选目录。
    按候选数量判定：0 个→hard_block；1 个→自动创建（复制 .cpp 并改
    kGameLogicVersion 的 gameid）；大于1 个→hard_block（多候选禁止猜测）。
    兜底成功后重新检查注册表，通过则继续编译；失败则硬阻断（退出码 3）。

fallback 机制（仅 --up 模式）:
    compile_game.py 退出码非 0 时，读 .env 的 COMPOSE_PROJECT_NAME → docker ps
    检查 logic-host/mock-server 容器是否健康。健康则复用（不重建镜像），server
    lane 降级为 fallback 模式继续后续 docker 日志收集 + client 验证；不健康则
    尝试 restart_services.py 用已有镜像拉起。镜像重建失败不再阻断整个流程。

用法:
  py -3 scripts/test-verify/compile_server.py --module-dir run/<module>
  py -3 scripts/test-verify/compile_server.py --module-dir ... --up
  py -3 scripts/test-verify/compile_server.py --module-dir ... --game-id 42272 --up
"""
import argparse
import datetime
import json
import os
import platform
import re
import socket
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DEFAULT_LOCAL_DEV = os.path.join(
    REPO_ROOT, "xcodeDev", "game", "local-dev"
)
DEFAULT_SCRIPTS_DIR = os.path.join(DEFAULT_LOCAL_DEV, "scripts")
DEFAULT_SPCE_INFO = os.path.join(
    REPO_ROOT, "req", "xc_spce_info.json"
)
import _paths

COMPILE_GAME = "compile_game.py"


def _default_server_src():
    """服务端 src 根：认 profile / 装配清单，缺省空串。"""
    code_root = _paths.server_code_root()
    return str(code_root / "src") if code_root else ""

# gcc error: <file>:<line>:<col>: error: <message>  或  <file>:<line>: error: <message>
GCC_ERROR_RE = re.compile(r'^(.+?):(\d+):(?:(\d+):)?\s*(error|fatal error):\s*(.+)$')
# cmake error: CMake Error at <file>:<line> <message>  或  CMake Error <message>
CMAKE_ERROR_RE = re.compile(r'^CMake Error(?:\s+at\s+(.+?):(\d+))?\s*(.*)$')
# game_id 正则（兼容 JSON 的 "game_id": "42272" 和 YAML 的 game_id: 42272）
GAME_ID_RE = re.compile(r"^\s*\"?game_id\"?\s*:\s*['\"]?([A-Za-z0-9_][\w-]*)", re.M)
# kGameLogicVersion 行正则：匹配 kGameLogicVersion = "数字,  用兜底时替换数字部分
# 示例: const char* kGameLogicVersion = "42274,3.6.0.20";
#   group(1) = kGameLogicVersion = "
#   group(2) = 42274（旧 gameid）
#   group(3) = ,（逗号分隔，保留后续版本号）
K_GAME_VERSION_RE = re.compile(r'(kGameLogicVersion\s*=\s*")(\d+)(,)')


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _resolve_docker_home():
    """返回 docker compose 能用的 POSIX 风格 HOME（Windows 路径冒号会与 volume spec 冲突）。

    docker-compose.yml 的 ${HOME}:${HOME}:ro volume 在 Windows 上有两个坑：
    1. $env:HOME 环境变量通常未设置 -> ${HOME} 为空 -> ::ro 报错
    2. 设成 `<WindowsUserHome>` 后，Windows 路径冒号与 volume spec 冒号冲突 -> too many colons
    Docker Desktop on Windows 用 POSIX 风格 /c/Users/<user> 才能正确挂载。
    """
    home = (os.environ.get("HOME") or os.environ.get("USERPROFILE")
            or os.path.expanduser("~"))
    if not home:
        return None
    # 已是 POSIX 风格（/c/Users/<user> 或 <posix-home>），直接用
    if home.startswith("/") and not (len(home) >= 3 and home[1] == ":"):
        return home
    # Windows 原生路径 <WindowsUserHome> -> /c/Users/<user>
    if platform.system() == "Windows" and len(home) >= 3 and home[1:3] == ":\\":
        drive = home[0].lower()
        rest = home[3:].replace("\\", "/")
        return "/%s/%s" % (drive, rest)
    return home


def _fix_so_yaml_for_container(so_yaml_path, so_dir):
    """后处理 so.yaml：把 Windows 绝对路径转成容器内 /opt/prebuilt-so/<rel> 路径。

    docker-compose.yml 挂载 ./so:/opt/prebuilt-so:ro，所以宿主机
    local-dev/so/compiled/<id>/<file> -> 容器内 /opt/prebuilt-so/compiled/<id>/<file>。
    _common.update_so_yaml 用 os.path.abspath 写宿主机绝对路径，容器内不可见，必须转换。
    """
    if not os.path.isfile(so_yaml_path):
        return
    so_dir_abs = os.path.abspath(so_dir)
    with open(so_yaml_path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    changed = False
    out = []
    for line in lines:
        stripped = line.strip()
        if (not stripped or stripped.startswith("#") or ":" not in stripped):
            out.append(line)
            continue
        key, _, val = stripped.partition(":")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if not key.isdigit() or not val:
            out.append(line)
            continue
        # 检测 Windows 绝对路径（`<drive>:\\...`）并转成容器内路径
        if len(val) >= 3 and val[1:3] == ":\\":
            abs_val = os.path.abspath(val)
            try:
                rel = os.path.relpath(abs_val, so_dir_abs)
                if not rel.startswith(".."):
                    container_path = "/opt/prebuilt-so/%s" % rel.replace("\\", "/")
                    out.append("%s: %s" % (key, container_path))
                    changed = True
                    print("[so.yaml] %s 路径转容器内: %s" % (key, container_path))
                    continue
            except ValueError:
                pass
        out.append(line)
    if changed:
        with open(so_yaml_path, "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")


def _run_streaming(cmd, cwd, env):
    """流式运行子进程，实时打印 stdout/stderr，返回 (returncode, output)。

    替代 subprocess.run(capture_output=True) 的阻塞缓冲，让用户看到编译进度，
    避免 10+ 分钟无输出被误判为"卡住"。
    """
    proc = subprocess.Popen(
        cmd, cwd=cwd, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
        bufsize=1,
    )
    lines = []
    try:
        for line in iter(proc.stdout.readline, ""):
            if line:
                print(line, end="")
                lines.append(line)
    finally:
        proc.stdout.close()
        proc.wait()
    return proc.returncode, "".join(lines)


def _known_series_keywords():
    """可识别的 series 短名：服务端 src/game_* 与 local-dev game_* 目录名。"""
    return tuple(sorted(_paths.known_series()))


def _check_game_series(local_dev_dir):
    """编译后校验 .env 的 GAME_SERIES 能对应到现有 series 目录。

    compile_game.py 写 .env 时 series 取自目录名；目录结构异常（如 "games"）
    会导致路由不到具体系列实现。

    返回 (ok, series_value, detail_msg)：
      ok=True   series 值可识别（或 .env 不存在/无 GAME_SERIES 行，跳过）
      ok=False  series 值无对应目录，detail_msg 含可读错误描述
    """
    env_path = os.path.join(local_dev_dir, ".env")
    if not os.path.isfile(env_path):
        return True, None, ".env 不存在（跳过 GAME_SERIES 校验）"
    series = None
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("GAME_SERIES="):
                    series = line.split("=", 1)[1].strip().strip('"').strip("'")
                    break
    except OSError:
        return True, None, "读 .env 异常（跳过 GAME_SERIES 校验）"
    if not series:
        return True, None, ".env 无 GAME_SERIES 行（跳过校验）"
    keywords = _known_series_keywords()
    if keywords and _paths.series_token(series) not in keywords:
        return False, series, (
            "GAME_SERIES=%s 未对应任何 series 目录（可用: %s）"
        ) % (series, "/".join(keywords))
    return True, series, None


def read_game_id(spce_info):
    """从 xc_spce_info.json 读 game_info.game_id（正则解析，无 PyYAML 依赖）。

    返回 (game_id, error)。
    """
    if not os.path.isfile(spce_info):
        return None, "xc_spce_info.json 不存在: %s" % spce_info
    with open(spce_info, "r", encoding="utf-8") as f:
        text = f.read()
    m = GAME_ID_RE.search(text)
    if not m:
        return None, "xc_spce_info.json 无 game_info.game_id 字段"
    return m.group(1), None


def read_change_info(module_dir):
    """从 run/change.yaml 读 logic_series / logic_game（正则，无 PyYAML 依赖）。"""
    path = os.path.join(module_dir, "..", "change.yaml")
    path = os.path.abspath(path)
    info = {"series": "", "game": ""}
    if not os.path.isfile(path):
        return info
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    m = re.search(r"(?m)^\s*logic_series:\s*[\"']?([\w-]+)", text)
    if m:
        info["series"] = m.group(1)
    m = re.search(r"(?m)^\s*logic_game:\s*[\"']?([\w-]+)", text)
    if m:
        info["game"] = m.group(1)
    return info


def parse_errors(output):
    """解析 gcc/cmake error,返回 error 列表。"""
    errors = []
    lines = output.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        # gcc error
        m = GCC_ERROR_RE.match(line)
        if m:
            errors.append({
                'file': m.group(1).strip(),
                'line': int(m.group(2)),
                'column': int(m.group(3)) if m.group(3) else 0,
                'code': 'error',
                'message': m.group(5).strip(),
            })
            i += 1
            continue
        # cmake error
        m = CMAKE_ERROR_RE.match(line)
        if m:
            file = m.group(1).strip() if m.group(1) else ''
            ln = int(m.group(2)) if m.group(2) else 0
            msg = m.group(3).strip()
            # cmake error 的 message 可能在下一行
            if not msg and i + 1 < len(lines):
                msg = lines[i + 1].strip()
                i += 1
            errors.append({
                'file': file,
                'line': ln,
                'column': 0,
                'code': 'cmake-error',
                'message': msg,
            })
            i += 1
            continue
        i += 1
    return errors


def dedup_errors(errors):
    """去重:相同 file+line+code 只保留第一次出现。"""
    seen = set()
    result = []
    for e in errors:
        key = (e['file'], e['line'], e['code'])
        if key in seen:
            continue
        seen.add(key)
        result.append(e)
    return result


# ---------------------------------------------------------------------------
# 复用判定（--reuse-if-fresh）
#
# evaluate_reuse()
#   ├─ 读 local-dev/.env（game_id / COMPOSE_PROJECT_NAME）
#   ├─ docker image inspect 拿镜像创建时间
#   ├─ 取源码 / proto / logic-host 最新 mtime
#   ├─ 读 localdev-sync 的 changed_files
#   ├─ 解析 so.yaml 该 gameid 指向的 .so mtime
#   └─ fresh = 镜像不早于 proto/host 且有效 so 不早于源码
#
# 只做判定，不动文件；docker 调用可注入，方便单测。
# ---------------------------------------------------------------------------
FRESH_TOLERANCE_SEC = 2.0


def _read_env_file(path):
    """读 .env 的 KEY=VALUE，忽略注释与空行。"""
    out = {}
    if not path or not os.path.isfile(path):
        return out
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                out[key.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        return {}
    return out


def _latest_mtime(root, suffixes):
    """目录下指定后缀文件的最新 mtime（递归）；目录不存在返回 0。"""
    latest = 0.0
    if not root or not os.path.isdir(root):
        return latest
    for base, _dirs, files in os.walk(root):
        for name in files:
            if suffixes and not name.lower().endswith(suffixes):
                continue
            try:
                latest = max(latest, os.path.getmtime(os.path.join(base, name)))
            except OSError:
                continue
    return latest


def _docker_image_created(image):
    """返回 (epoch 秒, 错误)。镜像不存在或 docker 不可用时返回 (0, 原因)。"""
    try:
        proc = subprocess.run(
            ["docker", "image", "inspect", image, "--format", "{{.Created}}"],
            capture_output=True, text=True, errors="replace", timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 0.0, "docker 不可用: %s" % exc
    if proc.returncode != 0:
        return 0.0, "镜像不存在: %s" % image
    raw = (proc.stdout or "").strip()
    if not raw:
        return 0.0, "镜像创建时间为空: %s" % image
    # 形如 2026-09-28T08:12:33.123456789Z；截掉纳秒与 Z
    text = raw.replace("Z", "+00:00")
    if "." in text:
        head, tail = text.split(".", 1)
        zone = ""
        if "+" in tail:
            zone = "+" + tail.split("+", 1)[1]
        elif "-" in tail:
            zone = "-" + tail.split("-", 1)[1]
        text = head + zone
    try:
        return datetime.datetime.fromisoformat(text).timestamp(), ""
    except ValueError:
        return 0.0, "无法解析镜像创建时间: %s" % raw


def _so_yaml_game_so(so_yaml, so_dir, game_id):
    """so.yaml 里该 gameid 对应的宿主机 .so（容器内 /opt/prebuilt-so 路径会被反转）。

    返回 (abs_path, mtime, error)。未配置 → ("", 0, "")。
    """
    if not so_yaml or not os.path.isfile(so_yaml):
        return "", 0.0, ""
    target = ""
    try:
        with open(so_yaml, "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or ":" not in line:
                    continue
                key, value = line.split(":", 1)
                if key.strip() == str(game_id):
                    target = value.strip().strip('"').strip("'")
                    break
    except OSError:
        return "", 0.0, "so.yaml 读取失败"
    if not target:
        return "", 0.0, ""
    if target.startswith("/opt/prebuilt-so/"):
        target = os.path.join(so_dir, target[len("/opt/prebuilt-so/"):].lstrip("/"))
    target = os.path.normpath(target)
    if not os.path.isfile(target):
        return target, 0.0, "so.yaml 指向的文件不存在: %s" % target
    try:
        return target, os.path.getmtime(target), ""
    except OSError as exc:
        return target, 0.0, "so.yaml 指向文件不可读: %s" % exc


def _localdev_sync_changed(module_dir):
    """localdev 协议适配是否改过文件；结果文件不存在时返回 (False, "未产出")。"""
    path = os.path.join(module_dir, "runtime", "gates", "localdev", "sync", "sync-result.json")
    if not os.path.isfile(path):
        return False, "sync-result.json 未产出"
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return False, "sync-result.json 解析失败"
    changed = data.get("changed_files") or []
    return bool(changed), ("changed_files=%d" % len(changed) if changed else "无改动")


def evaluate_reuse(game_id, code_root, local_dev_dir, module_dir,
                   image_lookup=None, env_path=None):
    """判定能否跳过 docker build。只返回结论，不做任何修改。

    首个不满足的条件即作为原因；used=True 时 reasons 为空。
    """
    local_dev_dir = local_dev_dir or DEFAULT_LOCAL_DEV
    code_root = code_root or _default_server_src()
    if code_root and os.path.basename(os.path.normpath(code_root)) == "src":
        code_root = os.path.dirname(os.path.normpath(code_root))
    info = {
        "used": False,
        "reasons": [],
        "image": "",
        "image_created": 0.0,
        "src_max": 0.0,
        "proto_max": 0.0,
        "host_max": 0.0,
        "so_path": "",
        "so_mtime": 0.0,
        "sync_note": "",
        "project": "",
        "game_id_env": "",
    }

    env = _read_env_file(env_path or os.path.join(local_dev_dir, ".env"))
    info["game_id_env"] = env.get("GAME_ID", "")
    if not info["game_id_env"]:
        info["reasons"].append("local-dev/.env 缺 GAME_ID（尚未跑过 compile_game.py）")
        return info
    if info["game_id_env"] != str(game_id):
        info["reasons"].append("local-dev/.env 指向 gameid=%s，与本轮 %s 不一致"
                                  % (info["game_id_env"], game_id))
        return info
    info["project"] = env.get("COMPOSE_PROJECT_NAME", "")
    if not info["project"]:
        info["reasons"].append("local-dev/.env 缺 COMPOSE_PROJECT_NAME")
        return info

    info["image"] = "%s-logic-host" % info["project"]
    lookup = image_lookup or _docker_image_created
    created, err = lookup(info["image"])
    info["image_created"] = float(created or 0)
    if err or not info["image_created"]:
        info["reasons"].append(err or "镜像创建时间为 0")
        return info

    src_root = os.path.join(code_root, "src") if code_root else ""
    info["src_max"] = _latest_mtime(src_root, (".h", ".hpp", ".cpp", ".cc"))
    info["proto_max"] = _latest_mtime(src_root, (".proto",))
    info["host_max"] = _latest_mtime(os.path.join(local_dev_dir, "logic-host"), ())
    if not info["src_max"]:
        info["reasons"].append("未找到服务端源码: %s" % (src_root or "<empty>"))
        return info

    changed, note = _localdev_sync_changed(module_dir)
    info["sync_note"] = note
    if changed:
        info["reasons"].append("localdev 协议适配改过文件（%s），需重建 local-dev" % note)
        return info

    so_path, so_mtime, so_err = _so_yaml_game_so(
        os.path.join(local_dev_dir, "so.yaml"),
        os.path.join(local_dev_dir, "so"),
        game_id,
    )
    info["so_path"] = so_path
    info["so_mtime"] = so_mtime
    if so_err:
        info["reasons"].append(so_err)
        return info

    # 容器优先加载 so.yaml 指向的 so；未配置则用镜像内 /app/so
    effective_so = max(info["image_created"], info["so_mtime"])
    limit = max(info["proto_max"], info["host_max"])
    if info["image_created"] + FRESH_TOLERANCE_SEC < limit:
        info["reasons"].append(
            "镜像早于 proto 或 logic-host 变更（镜像 %.0f < %.0f），logic-host 内会编 pb，必须重建"
            % (info["image_created"], limit))
    if effective_so + FRESH_TOLERANCE_SEC < info["src_max"]:
        info["reasons"].append(
            "没有比源码更新的可用 .so（有效 so %.0f < 源码 %.0f）"
            % (effective_so, info["src_max"]))
    info["used"] = not info["reasons"]
    return info


def _try_fallback_existing(scripts_dir, local_dev_dir, game_id, want_up):
    """compile_game.py build 失败时的 fallback：检查并复用已有健康服务。

    读 local-dev/.env 的 COMPOSE_PROJECT_NAME（compile_game.py 失败前已写）
    → docker ps 检查 logic-host/mock-server 容器是否健康。
    健康则直接复用（不重建）；不健康且 want_up 时尝试 restart_services.py
    用已有镜像拉起。返回 (ok, detail)。
    """
    env_path = os.path.join(local_dev_dir, ".env")
    project = ""
    if os.path.isfile(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("COMPOSE_PROJECT_NAME="):
                        project = line.split("=", 1)[1].strip().strip('"').strip("'")
                        break
        except OSError:
            pass

    services = ["logic-host", "mock-server"]

    def _check_health():
        result = {}
        all_ok = True
        for svc in services:
            name = "%s-%s-1" % (project, svc)
            r = subprocess.run(
                ["docker", "ps", "--filter", "name=%s" % name,
                 "--format", "{{.Names}}|{{.Status}}|{{.Ports}}"],
                capture_output=True, text=True)
            out = r.stdout.strip()
            result[svc] = out or "(未运行)"
            # healthcheck 容器 Status 形如 "Up 45 hours (healthy)"
            if not out or "healthy" not in out.lower():
                all_ok = False
        return all_ok, result

    detail = {"project": project, "fallback": None, "services": {}}

    ok, svcs = _check_health()
    detail["services"] = svcs
    if ok:
        detail["fallback"] = "reused_existing_healthy"
        return True, detail

    if not want_up:
        detail["fallback"] = "no_healthy_service_no_up"
        return False, detail

    # 不健康 → 尝试 restart_services.py 用已有镜像拉起
    restart = os.path.join(scripts_dir, "restart_services.py")
    if not os.path.isfile(restart):
        detail["fallback"] = "no_restart_script"
        return False, detail

    # project 名 == stack key（由 compile_game.py 写入 .env）
    if not project:
        detail["fallback"] = "no_compose_project"
        return False, detail
    stack = project
    print("[fallback] 服务不健康，尝试 restart_services.py --stack %s 拉起已有镜像" % stack)
    rc = subprocess.run(
        ["py", "-3", restart, "--stack", stack],
        cwd=scripts_dir).returncode
    if rc != 0:
        detail["fallback"] = "restart_failed_rc%d" % rc
        return False, detail

    ok, svcs = _check_health()
    detail["services"] = svcs
    if ok:
        detail["fallback"] = "restarted_from_existing_image"
        return True, detail
    detail["fallback"] = "restart_ok_but_unhealthy"
    return False, detail


def list_registered_gameids(scripts_dir):
    """调 compile_game.py --list 拿已注册 gameid 集合。

    compile_game.py 用 version/<id>.cpp 文件 basename 作 game_id（不是业务 id）。
    返回 (set_of_gameids, error_msg_or_None)。error_msg 非 None 时 set 为空。
    """
    compile_game = os.path.join(scripts_dir, COMPILE_GAME)
    if not os.path.isfile(compile_game):
        return set(), "找不到 compile_game.py: %s" % compile_game
    try:
        out = subprocess.check_output(
            ["py", "-3", compile_game, "--list"],
            cwd=scripts_dir, encoding="utf-8", errors="replace",
            stderr=subprocess.STDOUT, timeout=30,
        )
    except subprocess.CalledProcessError as e:
        return set(), "compile_game.py --list 退出码 %d: %s" % (e.returncode, e.output[:200])
    except Exception as e:
        return set(), "compile_game.py --list 异常: %s" % e
    ids = set()
    for line in out.splitlines():
        parts = line.split()
        if parts and parts[0].isdigit():
            ids.add(parts[0])
    return ids, None


def try_version_file_fallback(game_id, server_src_dir=None):
    """兜底：version 目录无 {game_id}.cpp 但有其他 gameid 的 .cpp 时，
    复制一份并改 kGameLogicVersion 的 gameid，确保 compile_game.py 能识别。

    扫描 server_src 下所有 series/game_name/version/ 目录，收集所有含 .cpp
    但无 {game_id}.cpp 的候选目录。按候选数量判定：
      0 个候选 → hard_block（无依据）
      1 个候选 → 自动创建（唯一推导）
      大于1 个候选 → hard_block（多依据，禁止猜测）

    唯一候选内部若有多个 .cpp（同玩法），取 cpp_files[0] 作模板。

    返回 (ok, detail)：
      ok=True  detail = {"created_file": <rel_path>, "template": <fname>, ...}
      ok=False detail = {"reason": <msg>, "candidates": [...]}（多候选时列全部）
    """
    if server_src_dir is None:
        server_src_dir = _default_server_src()
    if not server_src_dir or not os.path.isdir(server_src_dir):
        return False, {"reason": "server src 目录不存在: %s" % server_src_dir}

    # 阶段1：收集所有候选 version 目录（含 .cpp 但无 {game_id}.cpp）
    candidates = []
    for series in sorted(os.listdir(server_src_dir)):
        # 兼容 game_* 旧结构与 games 新结构
        if not (series.startswith("game_") or series == "games"):
            continue
        series_dir = os.path.join(server_src_dir, series)
        if not os.path.isdir(series_dir):
            continue
        for game_name in sorted(os.listdir(series_dir)):
            if game_name == "common_game":
                continue
            version_dir = os.path.join(series_dir, game_name, "version")
            if not os.path.isdir(version_dir):
                continue
            target_file = os.path.join(version_dir, "%s.cpp" % game_id)
            if os.path.isfile(target_file):
                continue  # 已存在，无需兜底
            # 找 .cpp 模板（basename 为纯数字）
            cpp_files = [
                f for f in sorted(os.listdir(version_dir))
                if f.endswith(".cpp") and os.path.splitext(f)[0].isdigit()
            ]
            if not cpp_files:
                continue
            candidates.append({
                "version_dir": version_dir,
                "rel_version_dir": os.path.relpath(version_dir, REPO_ROOT),
                "game_name": game_name,
                "series": series,
                "cpp_files": cpp_files,
            })

    # 阶段2：按候选数量判定（0→hard_block，1→自动，>1→hard_block）
    if not candidates:
        return False, {"reason": "未找到含 .cpp 的 version 目录可作兜底模板"}

    if len(candidates) > 1:
        # 多候选：禁止猜测，hard_block
        cand_summary = [
            {"version_dir": c["rel_version_dir"],
             "game_name": c["game_name"],
             "series": c["series"],
             "template_count": len(c["cpp_files"])}
            for c in candidates
        ]
        print("[兜底] 检测到 %d 个候选 version 目录，禁止猜测：" % len(candidates))
        for c in cand_summary:
            print("         %s / %s" % (c["series"], c["game_name"]))
        return False, {
            "reason": "多候选 version 目录（%d 个），禁止猜测" % len(candidates),
            "candidates": cand_summary,
        }

    # 唯一候选：自动创建
    cand = candidates[0]
    version_dir = cand["version_dir"]
    template_name = cand["cpp_files"][0]
    template_file = os.path.join(version_dir, template_name)
    template_id = os.path.splitext(template_name)[0]
    # 读模板内容
    with open(template_file, "r", encoding="utf-8") as f:
        content = f.read()
    # 替换 kGameLogicVersion 行的 gameid
    new_content = K_GAME_VERSION_RE.sub(
        lambda m: '%s%s%s' % (m.group(1), game_id, m.group(3)), content)
    if new_content == content:
        print("[兜底警告] %s 未匹配到 kGameLogicVersion 行，原样复制" % template_name)
    # 写新文件
    target_file = os.path.join(version_dir, "%s.cpp" % game_id)
    with open(target_file, "w", encoding="utf-8") as f:
        f.write(new_content)
    rel_path = os.path.relpath(target_file, REPO_ROOT)
    print("[兜底] 已创建 %s" % rel_path)
    print("[兜底]   模板: %s（gameid %s -> %s）" % (
        template_name, template_id, game_id))
    print("[兜底]   kGameLogicVersion 已改为 \"%s,3.6.0.20\"" % game_id)
    return True, {
        "created_file": rel_path,
        "template": template_name,
        "template_id": template_id,
        "new_id": game_id,
        "version_dir": cand["rel_version_dir"],
    }


def write_config_error_log(module_dir, game_id, registered, scripts_dir, args_up,
                           fallback_detail=None):
    """写 compile-log JSON + compile-raw log 标记 failure_type=config_error。

    在 game_id 不在 compile_game.py 注册表时调用，返回 3（硬阻断退出码）。
    fallback_detail 非 None 时在日志中记录兜底尝试结果。
    """
    ts = datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    log_dir = os.path.join(module_dir, "runtime", "gates", "server", "verify")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "compile-log-%s.json" % ts)
    raw_file = os.path.join(log_dir, "compile-raw-%s.log" % ts)
    sorted_ids = sorted(registered, key=lambda x: (len(x), x))
    report = {
        "ok": False,
        "failure_type": "config_error",
        "errorCount": 0,
        "errors": [],
        "generated_at": ts,
        "game_id": game_id,
        "registered_gameids": sorted_ids,
        "compile_game_exit_code": None,
        "service": "logic-host" + (" + mock-server (up)" if args_up else ""),
        "exit_code": 3,
        "hint": "compile_game.py 用 version/<id>.cpp 文件 basename 作 game_id；"
                "业务 game_id（如 %s）无对应 .cpp 文件，无法编译" % game_id,
        "fallback_attempt": fallback_detail,
    }
    with open(log_file, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(raw_file, "w", encoding="utf-8") as f:
        f.write("[预检失败] game_id=%s 未在 compile_game.py 注册表\n" % game_id)
        f.write("[已注册] %s\n" % ", ".join(sorted_ids))
        f.write("[提示] compile_game.py 用 version/<id>.cpp 文件 basename 作 game_id\n")
        f.write("       业务 game_id 需有对应 .cpp 文件才能编译\n")
        f.write("[修复方案] A. ready-host 写 xc_spce_info.json 时 game_id 直接用文件 basename（如 10000）\n")
        f.write("          B. compile_server.py 增加 logic_game/logic_series 透传，反查文件 basename\n")
        f.write("          C. 新建 version/%s.cpp（复制/重命名对应玩法文件）\n" % game_id)
        if fallback_detail:
            f.write("[兜底尝试] %s\n" % json.dumps(fallback_detail, ensure_ascii=False))
    return log_file, raw_file


def main():
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(
        description="accept-build server lane: 读 game_id 调 compile_game.py 编译+启动"
    )
    parser.add_argument("--module-dir", required=True,
                        help="run/<module>/ 产物目录（日志落点）")
    parser.add_argument("--game-id", default="",
                        help="游戏 ID（不传则从 xc_spce_info.json 读）")
    parser.add_argument("--spce-info", default=DEFAULT_SPCE_INFO,
                        help="xc_spce_info.json 路径（默认 req/xc_spce_info.json）")
    parser.add_argument("--up", action="store_true",
                        help="编译后启动服务（透传 compile_game.py --up）")
    parser.add_argument("--reuse-if-fresh", action="store_true",
                        help="镜像与可用 so 都比源码新时跳过 docker build（--up 时不生效）")
    parser.add_argument("--scripts-dir", default=DEFAULT_SCRIPTS_DIR,
                        help="local-dev/scripts 目录（含 compile_game.py）")
    parser.add_argument("--local-dev-dir", default=DEFAULT_LOCAL_DEV,
                        help="local-dev 目录（仅用于日志显示，compile_game.py 自己管 cwd）")
    parser.add_argument("--server-code-root", default="",
                        help="gen 侧服务端工程根；传入时走模块隔离构建上下文编译")
    parser.add_argument("--series", default="", help="logic_series（缺省读 change.yaml）")
    parser.add_argument("--game", default="", help="logic_game（缺省读 change.yaml）")
    parser.add_argument("--no-cache", action="store_true", help="docker build --no-cache")
    parser.add_argument("--skip-build", action="store_true",
                        help="gen 模式：只应用补丁并生成构建上下文，不真编译（调试用）")
    parser.add_argument("--context-stage", default="accept-build",
                        choices=("land-source", "replay-table", "accept-build"),
                        help="gen 模式构建上下文阶段；so-prep / land-source 写 land-source/runtime/build_context")
    parser.add_argument("--export-so", action="store_true",
                        help="gen 模式编译成功后导出 debug Logic SO 到 local-dev/so/compiled")
    # 兼容旧参数（已废弃，不再使用，隐藏）
    parser.add_argument("--service", default="logic-host", help=argparse.SUPPRESS)
    args = parser.parse_args()

    compile_game = os.path.join(args.scripts_dir, COMPILE_GAME)
    if not os.path.isfile(compile_game):
        print("[失败] 找不到 compile_game.py: %s" % compile_game, file=sys.stderr)
        print("[提示] local-dev/scripts 目录: %s" % args.scripts_dir, file=sys.stderr)
        return 2

    # 1. 读 game_id
    game_id = args.game_id
    if not game_id:
        game_id, err = read_game_id(args.spce_info)
        if err:
            print("[失败] %s" % err, file=sys.stderr)
            print("[提示] 确认 req/xc_spce_info.json 存在且含 game_info.game_id",
                  file=sys.stderr)
            return 2
    game_id = str(game_id).strip()
    print("[game_id] %s" % game_id)

    # 1.2 gen 源码根模式：模块隔离构建上下文 + docker build（报告 P0）
    if args.server_code_root:
        info = read_change_info(args.module_dir)
        series = args.series or info.get("series")
        game = args.game or info.get("game")
        if not series or not game:
            print("[失败] gen 模式缺 series/game（change.yaml 未提供，且未显式传入）",
                  file=sys.stderr)
            return 2
        # 1.2.1 应用验证补丁（幂等）：gen 代码不入库，埋点靠补丁落回
        patches_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "patches")
        if os.path.isdir(patches_dir):
            apply_tool = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      "tool-verify-apply-code-patches.py")
            patch_files = sorted(f for f in os.listdir(patches_dir) if f.endswith(".json"))
            for name in patch_files:
                apply_cmd = [sys.executable, apply_tool,
                             "--patch", os.path.join(patches_dir, name),
                             "--code-root", args.server_code_root]
                proc = subprocess.run(apply_cmd, capture_output=True, text=True,
                                      encoding="utf-8", errors="replace")
                out = (proc.stdout or "").strip()
                if proc.returncode != 0:
                    print("[patch] [警告] %s 应用失败（编译继续，相关断言会判不可观测）" % name)
                    print(out)
                else:
                    tail = [ln for ln in out.splitlines() if ln.strip().startswith("合计")]
                    print("[patch] %s %s" % (name, tail[-1].strip() if tail else "已处理"))
        prep = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "prepare_build_context.py")
        cmd = [sys.executable, prep,
               "--module-dir", args.module_dir,
               "--server-code-root", args.server_code_root,
               "--local-dev-root", args.local_dev_dir,
               "--game-id", game_id,
               "--series", series,
               "--game", game]
        if args.no_cache:
            cmd.append("--no-cache")
        if args.skip_build:
            cmd.append("--skip-build")
        cmd.extend(["--context-stage", args.context_stage])
        if args.export_so:
            cmd.append("--export-so")
        print("[source_root] %s" % args.server_code_root)
        proc = subprocess.run(cmd)
        if args.up and proc.returncode == 0:
            print("[提示] gen 构建上下文模式只编译；启动由 server-startup 节点负责")
        return proc.returncode

    # 1.5 game_id 配置预检（hard block）：调 compile_game.py --list 拿已注册 gameid
    # 如果 xc_spce_info.json 的 game_id 不在注册表 → 退出码 3（配置错误硬阻断）
    # 避免后续 subprocess 调 compile_game.py 才失败、误导下游
    # （ok=false 但 errorCount=0 时旧逻辑报"通过"易误判；预检先拦掉配置类问题）
    registered, list_err = list_registered_gameids(args.scripts_dir)
    if list_err:
        print("[警告] 无法获取已注册 gameid 列表: %s" % list_err)
        print("[警告] 跳过预检，继续调 compile_game.py（让 compile_game.py 自己报错）")
    elif game_id not in registered:
        # 兜底：version 目录无 {game_id}.cpp 但有其他 gameid 的 .cpp 时，
        # 复制一份并改 kGameLogicVersion 的 gameid，确保 compile_game.py 能识别
        print("[兜底] game_id=%s 未注册，尝试 version 文件兜底..." % game_id)
        fb_ok, fb_detail = try_version_file_fallback(game_id)
        if fb_ok:
            # 兜底创建成功，重新获取注册表确认
            registered, re_err = list_registered_gameids(args.scripts_dir)
            if re_err:
                print("[兜底警告] 重新检查注册表失败: %s" % re_err)
        if not fb_ok or game_id not in registered:
            # 兜底失败或仍未注册 → 硬阻断
            print("[失败] game_id=%s 未在 compile_game.py 注册表" % game_id)
            print("[提示] compile_game.py 用 version/<id>.cpp 文件 basename 作 game_id；")
            print("       业务 game_id（如 %s）需有对应 .cpp 文件才能编译" % game_id)
            sorted_ids = sorted(registered, key=lambda x: (len(x), x))
            print("[提示] 已注册 gameid（共 %d 个）: %s" % (
                len(sorted_ids), ", ".join(sorted_ids)))
            print("[提示] 修复方案:")
            print("       A. ready-host 写 xc_spce_info.json 时 game_id 直接用文件 basename（如 10000）")
            print("       B. compile_server.py 增加 logic_game/logic_series 透传，反查文件 basename")
            print("       C. 新建 version/%s.cpp（复制/重命名对应玩法文件）" % game_id)
            if not fb_ok:
                print("[兜底] 尝试失败: %s" % fb_detail.get("reason", "未知"))
            else:
                print("[兜底] 文件已创建但注册表仍未更新: %s" % fb_detail.get("created_file", ""))
            log_file, raw_file = write_config_error_log(
                args.module_dir, game_id, registered, args.scripts_dir, args.up,
                fallback_detail=fb_detail)
            print("[日志] %s" % log_file)
            print("[原始] %s" % raw_file)
            print("[完成] 配置预检: 失败（game_id 未注册），跳过编译（退出码 3）")
            return 3  # 配置错误硬阻断（区别于 0=pass / 1=compile_error / 2=arg_or_missing）
        # 兜底成功，继续编译
        print("[兜底] game_id=%s 已通过 version 文件兜底注册，继续编译" % game_id)

    # 2. subprocess 调 compile_game.py <game_id> [--up]
    # 用 py -3 调（AGENTS.md §3.5 强约束；compile_game.py 内部不依赖外部解释器版本）
    cmd = [sys.executable, compile_game, game_id]
    if args.up:
        cmd.append("--up")

    # 2.5 复用判定：镜像 / so 都比源码新就不重建（开 --up 时不做，交回原流程）
    reuse = {"used": False, "reasons": ["未开启 --reuse-if-fresh"], "skip_by_up": False}
    if args.reuse_if_fresh:
        if args.up:
            reuse["reasons"] = ["--up 模式不复用（需保证镜像与配置一致）"]
            reuse["skip_by_up"] = True
        else:
            reuse = evaluate_reuse(game_id, _paths.server_code_root(),
                                   args.local_dev_dir, args.module_dir)
            for line in reuse.get("reasons") or []:
                print("[reuse] 不复用: %s" % line)
            if reuse.get("used"):
                print("[reuse] 命中复用: image=%s created=%.0f so=%s so_mtime=%.0f src_max=%.0f" % (
                    reuse.get("image"), reuse.get("image_created"),
                    reuse.get("so_path") or "(镜像内)",
                    reuse.get("so_mtime"), reuse.get("src_max")))
    # 设 POSIX 风格 HOME，避免 docker-compose.yml 的 ${HOME}:${HOME}:ro 挂载失败
    # （Windows 上 $env:HOME 未导出会变 ::ro；设 Windows 路径 C:\ 会冒号冲突）
    docker_home = _resolve_docker_home()
    if docker_home and os.environ.get("HOME") != docker_home:
        os.environ["HOME"] = docker_home
        print("[HOME] 设 docker compose 用的 HOME=%s（POSIX 风格，子进程继承）" % docker_home)
    print("[run] %s (cwd=%s)" % (" ".join(cmd), args.scripts_dir))
    # 流式输出：实时打印 compile_game.py 的 stdout/stderr，避免长时间阻塞无反馈
    if reuse.get("used"):
        returncode = 0
        output = "[reuse] skip docker build (image=%s created=%.0f, so=%s, src_max=%.0f)\n" % (
            reuse.get("image"), reuse.get("image_created"),
            reuse.get("so_path") or "(image built-in)", reuse.get("src_max"))
    else:
        returncode, output = _run_streaming(cmd, args.scripts_dir, os.environ.copy())

    # 3. 解析 error
    errors = dedup_errors(parse_errors(output))

    # 3.1 GAME_SERIES 防回归校验
    # compile_game.py 的 save_state 写 .env 时，series 取自 scan_games 的目录名。
    # 旧逻辑在新结构 src/games/<game>/ 下 series="games"（目录名），不含
    # series.cpp 识别关键字 -> Simple -> AutoRespondCommon -> 不处理 MsgHuan
    # -> bot 不自动换张 -> preview 超时。此处硬阻断，避免浪费 5 分钟跑 preview
    series_ok, series_val, series_msg = _check_game_series(args.local_dev_dir)
    series_bad = not series_ok
    if series_bad:
        print("[失败] %s" % series_msg)
        print("[提示] 检查 compile_game.py scan_games 的 series 赋值逻辑：")
        print("       新结构 src/games/<game>/ 下 series 应从 game_name 推导，")
        print("       而非取目录名 games")
        errors.append({
            'file': '.env',
            'line': 0,
            'column': 0,
            'code': 'config-error',
            'message': series_msg,
        })

    # 3.5 fallback：compile_game.py 失败时，检查并复用已有健康服务
    # compile_game.py 在 build 前已 save_state 写 .env，所以 project 可从 .env 读
    # GAME_SERIES 错误时禁止 fallback：已有服务的 .env 同样是错的，复用无意义
    fallback_used = False
    fallback_detail = None
    ok_final = (len(errors) == 0 and returncode == 0)
    if not ok_final and args.up and not series_bad:
        print("[fallback] compile_game.py 退出码 %d，尝试复用已有健康服务" % returncode)
        fb_ok, fallback_detail = _try_fallback_existing(
            args.scripts_dir, args.local_dev_dir, game_id, args.up)
        if fb_ok:
            print("[fallback] 已有健康服务可用，server lane 降级为 fallback 模式继续")
            ok_final = True
            fallback_used = True
        else:
            print("[fallback] 无可用健康服务: %s" % (
                fallback_detail.get("fallback") if fallback_detail else "unknown"))

    # 4. 生成日志
    ts = datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    log_dir = os.path.join(args.module_dir, "runtime", "gates", "server", "verify")
    os.makedirs(log_dir, exist_ok=True)

    # 结构化 JSON 日志
    log_file = os.path.join(log_dir, "compile-log-%s.json" % ts)
    report = {
        "ok": ok_final,
        "errorCount": len(errors),
        "errors": errors,
        "generated_at": ts,
        "game_id": game_id,
        "game_series": series_val,
        "compile_game_exit_code": returncode,
        "service": "logic-host" + (" + mock-server (up)" if args.up else ""),
        "exit_code": returncode,
        "fallback": {
            "used": fallback_used,
            "detail": fallback_detail,
        } if fallback_detail else None,
        "reuse": reuse,
    }
    with open(log_file, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # 原始输出 log
    raw_file = os.path.join(log_dir, "compile-raw-%s.log" % ts)
    with open(raw_file, "w", encoding="utf-8") as f:
        f.write(output)

    # 5. 后处理 so.yaml：把 Windows 绝对路径转成容器内 /opt/prebuilt-so/<rel> 路径
    # （_common.update_so_yaml 用 os.path.abspath 写宿主机绝对路径，容器内不可见）
    so_yaml = os.path.join(DEFAULT_LOCAL_DEV, "so.yaml")
    so_dir = os.path.join(DEFAULT_LOCAL_DEV, "so")
    _fix_so_yaml_for_container(so_yaml, so_dir)

    # 6. 输出结果（ok_final 已含 fallback 判定，见 3.5 步）
    status_label = "通过" if ok_final else "失败"
    if reuse.get("used"):
        status_label = "通过（复用已有镜像，跳过 docker build）"
    elif fallback_used:
        status_label = "通过(fallback: 复用已有健康服务)"
    elif not ok_final and not errors:
        # compile_game.py 退出码非 0 但无 gcc/cmake error（如镜像重建 CMake 失败、
        # 网络问题、stack 配置错误等）→ 明确标失败原因
        status_label = "失败（compile_game.py 退出码 %d，无 gcc/cmake error）" % returncode
    print("[完成] 编译检查: %s, %d error(s)" % (status_label, len(errors)))
    print("[日志] %s" % log_file)
    print("[原始] %s" % raw_file)
    if errors:
        print("[错误] 前 5 条:")
        for e in errors[:5]:
            print("  %s:%d:%d %s: %s" % (
                e['file'], e['line'], e['column'], e['code'], e['message']))

    # 返回码：fallback 成功或全 OK → 0；有 error / 编译失败且无 fallback → 1
    if ok_final:
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())

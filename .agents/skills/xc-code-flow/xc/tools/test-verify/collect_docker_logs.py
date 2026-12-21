# -*- coding: utf-8 -*-
"""
6-test-verify docker 运行日志收集(collect_docker_logs.py)

从 doc/xc_spce_info.json 读 game_info.game_id, 扫 local-dev 下的 .env /
.env.xlmj / .env.simple 找 GAME_ID 匹配的 stack, 用 --env-file + -p project 隔离
获取该 stack 的 logic-host + mock-server 运行日志。
粗筛 error/exception/panic/fatal 等, 去重后生成分析 JSON。

整体流程:
  main()
    ├─ 读 xc_spce_info.json game_info.game_id
    ├─ 扫 .env/.env.xlmj/.env.simple 找 GAME_ID 匹配的 stack
    │     → 拿到 env_file + COMPOSE_PROJECT_NAME
    ├─ docker compose --env-file <env> -p <project> logs --since <ts> --no-color
    │     logic-host mock-server
    ├─ 保存原始日志 docker-logs-<ts>.log
    ├─ 粗筛 error(error/exception/panic/fatal/segfault/crash)
    ├─ 去重(相同 message 只保留一次)
    └─ 生成分析 JSON docker-analysis-<ts>.json

输出:
  <module-dir>/runtime/gates/server/verify/docker-logs-<ts>.log       原始日志
  <module-dir>/runtime/gates/server/verify/docker-analysis-<ts>.json   分析结果

返回码:
  0  - 日志收集成功(不论有无 error)
  1  - 参数错误 / 无匹配 stack
  2  - docker 不可用

用法:
  py -3 xc/tools/test-verify/collect_docker_logs.py --module-dir xtemp/<module> --since 2026-08-11T10:00:00
  py -3 xc/tools/test-verify/collect_docker_logs.py --module-dir ... --since 10m  (相对时间,10 分钟前)
  py -3 xc/tools/test-verify/collect_docker_logs.py --module-dir ... --game-id 42272 --since 10m
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DEFAULT_LOCAL_DEV = os.path.join(
    REPO_ROOT, "xcodeDev", "game", "local-dev"
)
DEFAULT_SPCE_INFO = os.path.join(
    REPO_ROOT, "doc", "xc_spce_info.json"
)

# local-dev 下三套 stack 的 env 文件（与 _common.py STACKS 对齐）
STACK_ENV_FILES = [".env.xiaoshanmj", ".env.xlmj", ".env.simple", ".env"]

# error 关键词(粗筛,主 Agent 后续做更深入分析)
ERROR_KEYWORDS = [
    'error:', 'Error:', 'ERROR:',
    'exception', 'Exception', 'EXCEPTION',
    'panic:', 'Panic:',
    'fatal', 'FATAL',
    'segfault', 'Segmentation fault',
    'crash', 'CRASH',
    'core dumped',
    'undefined symbol',
    'cannot open shared object',
]

# infra 关键词(容器/网络/端口/Docker daemon/磁盘)
INFRA_KEYWORDS = [
    'connection refused', 'Connection refused',
    'no such container', 'No such container',
    'Cannot connect to the Docker daemon',
    'port is already allocated',
    'bind: address already in use',
    'Docker Desktop',
    'network not found',
    'no space left on device',
    'permission denied',
]

# config 关键词(配置文件/映射缺失)
CONFIG_KEYWORDS = [
    'No such file or directory',
    'so.yaml',
    'COMPOSE_PROJECT_NAME',
    'invalid compose project',
    'config error',
    'configuration error',
    'GAME_ID',
]


def classify_error(msg):
    """分类 error 为 code/config/infra（供 Step 2c.1 分流）。

    优先级：infra > config > code（基础设施问题先判，再配置，最后归源码）。
    """
    for kw in INFRA_KEYWORDS:
        if kw in msg:
            return 'infra_error'
    for kw in CONFIG_KEYWORDS:
        if kw in msg:
            return 'config_error'
    return 'code_error'

# docker compose logs 行格式:service-name  | message
LOG_LINE_RE = re.compile(r'^([^\s|]+)\s*\|\s*(.+)$')

# game_id 正则（与 compile_server.py 一致，兼容 JSON "game_id" 与 YAML game_id）
GAME_ID_RE = re.compile(r"^\s*\"?game_id\"?\s*:\s*['\"]?([A-Za-z0-9_][\w-]*)", re.M)


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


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


def parse_env_file(env_path):
    """解析 .env 文件为 dict（无 PyYAML 依赖）。

    格式：KEY=VALUE（# 开头是注释，值不带引号）。
    """
    data = {}
    if not os.path.isfile(env_path):
        return data
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            data[key.strip()] = val.strip().strip('"').strip("'")
    return data


def resolve_stack_env(game_id, local_dev_dir):
    """扫 .env / .env.xlmj / .env.simple 找 GAME_ID 匹配的 stack。

    返回 (env_path, project_name, error)。
      - 匹配: (env_path, COMPOSE_PROJECT_NAME, None)
      - 不匹配: (None, None, error)
    """
    game_id = str(game_id or "").strip()
    env_files = list(STACK_ENV_FILES)
    if os.path.isdir(local_dev_dir):
        for name in sorted(os.listdir(local_dev_dir)):
            if name.startswith(".env") and not name.endswith(".example") and name not in env_files:
                env_files.append(name)
    for env_file in env_files:
        env_path = os.path.join(local_dev_dir, env_file)
        env_data = parse_env_file(env_path)
        if env_data.get("GAME_ID") == game_id:
            project = env_data.get("COMPOSE_PROJECT_NAME", "")
            if not project:
                return None, None, ".env 匹配 GAME_ID=%s 但无 COMPOSE_PROJECT_NAME: %s" % (
                    game_id, env_path)
            return env_path, project, None
    return None, None, "local-dev 下无 GAME_ID=%s 的 .env（.env/.env.xlmj/.env.simple 都没匹配）" % game_id


def analyze_logs(raw):
    """粗筛 error 行,返回 [{source, message, error_type}]。"""
    errors = []
    for line in raw.splitlines():
        m = LOG_LINE_RE.match(line)
        service = m.group(1).strip() if m else ''
        msg = m.group(2).strip() if m else line.strip()
        for kw in ERROR_KEYWORDS:
            if kw in msg:
                errors.append({
                    'source': service,
                    'message': msg,
                    'error_type': classify_error(msg),
                })
                break
    return errors


def dedup_errors(errors):
    """去重:相同 message 只保留第一次出现。"""
    seen = set()
    result = []
    for e in errors:
        key = e['message']
        if key not in seen:
            seen.add(key)
            result.append(e)
    return result


def main():
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(
        description="6-test-verify: 读 game_id + stack 隔离获取 docker 运行日志"
    )
    parser.add_argument("--module-dir", required=True,
                        help="xtemp/<module>/ 产物目录")
    parser.add_argument("--since", required=True,
                        help="开始时间(ISO 如 2026-08-11T10:00:00,或相对如 10m)")
    parser.add_argument("--game-id", default="",
                        help="游戏 ID（不传则从 xc_spce_info.json 读）")
    parser.add_argument("--spce-info", default=DEFAULT_SPCE_INFO,
                        help="xc_spce_info.json 路径（默认 doc/xc_spce_info.json）")
    parser.add_argument("--local-dev-dir", default=DEFAULT_LOCAL_DEV,
                        help="docker-compose.yml 所在目录")
    parser.add_argument("--services", default="logic-host mock-server",
                        help="要收集的服务(空格分隔)")
    parser.add_argument("--tail", type=int, default=1000,
                        help="--since 获取到 0 行时 fallback 到 --tail(默认 1000)")
    args = parser.parse_args()

    if not os.path.isdir(args.local_dev_dir):
        print("[失败] local-dev 目录不存在: %s" % args.local_dev_dir, file=sys.stderr)
        return 1

    # docker 可用性检查
    try:
        subprocess.run(["docker", "info"], capture_output=True, check=True)
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("[失败] docker 不可用,请先启动 Docker Desktop", file=sys.stderr)
        return 2

    # 1. 读 game_id
    game_id = args.game_id
    if not game_id:
        game_id, err = read_game_id(args.spce_info)
        if err:
            print("[失败] %s" % err, file=sys.stderr)
            print("[提示] 确认 doc/xc_spce_info.json 存在且含 game_info.game_id",
                  file=sys.stderr)
            return 1
    game_id = str(game_id).strip()
    print("[game_id] %s" % game_id)

    # 2. 解析 stack（扫 .env 找 GAME_ID 匹配）
    env_path, project, err = resolve_stack_env(game_id, args.local_dev_dir)
    if err:
        print("[失败] %s" % err, file=sys.stderr)
        print("[提示] 先跑 6-test-verify server lane（compile_server.py --up）"
              " 让 compile_game.py 写 .env", file=sys.stderr)
        return 1
    print("[stack] env=%s project=%s" % (
        os.path.relpath(env_path, args.local_dev_dir), project))

    # 3. docker compose --env-file <env> -p <project> logs --since
    services = args.services.split()
    cmd = [
        "docker", "compose",
        "--env-file", env_path,
        "-p", project,
        "logs", "--since", args.since, "--no-color",
    ] + services
    print("[run] %s (cwd=%s)" % (" ".join(cmd), args.local_dev_dir))
    result = subprocess.run(
        cmd,
        cwd=args.local_dev_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    raw = (result.stdout or "") + (result.stderr or "")

    # 3b. --since 获取到 0 行时 fallback 到 --tail(容器在该时间段无新日志)
    used_fallback = False
    if not raw.strip():
        cmd2 = [
            "docker", "compose",
            "--env-file", env_path,
            "-p", project,
            "logs", "--tail", str(args.tail), "--no-color",
        ] + services
        print("[fallback] --since 获取到 0 行,改用 --tail %d" % args.tail)
        result2 = subprocess.run(
            cmd2,
            cwd=args.local_dev_dir,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        raw = (result2.stdout or "") + (result2.stderr or "")
        used_fallback = True

    # 4. 保存原始日志
    ts = datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    log_dir = os.path.join(args.module_dir, "runtime", "gates", "server", "verify")
    os.makedirs(log_dir, exist_ok=True)
    raw_file = os.path.join(log_dir, "docker-logs-%s.log" % ts)
    with open(raw_file, "w", encoding="utf-8") as f:
        f.write(raw)

    # 5. 粗筛 error + 去重
    errors = dedup_errors(analyze_logs(raw))

    # 6. 生成分析 JSON
    analysis_file = os.path.join(log_dir, "docker-analysis-%s.json" % ts)
    # 按 error_type 统计（供 Step 2c.1 分流）
    type_counts = {}
    for e in errors:
        t = e.get('error_type', 'code_error')
        type_counts[t] = type_counts.get(t, 0) + 1
    report = {
        "ok": len(errors) == 0,
        "errorCount": len(errors),
        "errors": errors,
        "error_types": type_counts,
        "generated_at": ts,
        "since": args.since,
        "services": services,
        "raw_log": raw_file,
        "line_count": len(raw.splitlines()),
        "used_fallback": used_fallback,
        "tail": args.tail if used_fallback else None,
        "game_id": game_id,
        "stack_project": project,
        "env_file": os.path.relpath(env_path, args.local_dev_dir),
    }
    with open(analysis_file, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("[完成] docker 日志收集: %d 行, %d error(s)%s" % (
        len(raw.splitlines()), len(errors),
        " (fallback --tail %d)" % args.tail if used_fallback else ""))
    print("[原始] %s" % raw_file)
    print("[分析] %s" % analysis_file)
    if errors:
        print("[错误] 前 5 条:")
        for e in errors[:5]:
            print("  [%s] %s" % (e['source'], e['message'][:120]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

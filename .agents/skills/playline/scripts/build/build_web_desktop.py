# -*- coding: utf-8 -*-
"""
web desktop 打包脚本（Python，纯标准库）。

目的：解决 auto_build.sh / autoBuild/build_helper.js 掩盖编译错误的问题。

根因（client/autoBuild/.build_manual.log 第 14092 至 14128 行实证）：
  Cocos 命令行构建遇到脚本或资源异常时，日志仍可能打印 build success，
  但进程返回非零退出码（实测 36），产物残缺。build_helper 在非零退出码时
  检查输出目录有文件就判定成功（web 平台直接 return），把真实失败当警告吞掉。

核心修正（策略 C）：以 -error 级真实错误为失败判据，绝不因产物存在而翻身。
  退出码非零时区分 -error 级真实错误（拦截）与 -warn 级无害提示（放行），
  避免 core 框架历史编译期 warn（如 gfcc/protobuf 未定义）误杀可用产物。
  判据与诊断分离：has_real_error 定成败，extract_errors 仅作疑似根因提示。

执行流程：
  main()
    ├─ 定位 client 项目根（脚本位置向上查找 xcodeDev/game/client）
    ├─ 读 build_settings.json + buildConfig（复用现有配置，不重复造）
    ├─ --self-test → 跑纯函数与历史日志回归
    ├─ --skip-build → 跳过构建，直接校验现有产物
    ├─ 正常构建：校验 CocosCreator.exe 存在
    ├─ 检测 Cocos 编辑器是否在运行（可选 --kill-editor 关闭）
    ├─ run_build() 双线程泵实时透传 stdout/stderr 并落带时间戳日志
    │     └─ 二进制读 + utf-8 解码 + 去 ANSI，规避 Windows gbk 控制台
    ├─ 退出码非零 → has_real_error 区分级别
    │     ├─ 有 -error 级真实错误 → 提取疑似根因 → 退出码 2
    │     └─ 仅 -warn 级提示 → 警告并放行，转入产物校验
    └─ validate_artifacts 校验产物（index.html / assets / cocos-js）
          ├─ 不完整 → 退出码 3
          └─ 完整 → 可选拷贝 Tomcat → 启动 poco bridge(5003) → 启动本地 HTTP 服务(8081) → 退出码 0

用法（仓库统一用 py -3 启动）：
  py -3 tools/build/build_web_desktop.py             默认构建，成功后启动 poco bridge(5003) 与 HTTP 服务(8081)
  py -3 tools/build/build_web_desktop.py --skip-build 跳过构建，用现有产物直接启动服务
  py -3 tools/build/build_web_desktop.py --no-serve  只构建不启动 HTTP 服务
  py -3 tools/build/build_web_desktop.py --no-poco   不启动 poco bridge（默认每次重启 bridge 到新窗口）
  py -3 tools/build/build_web_desktop.py --port 8090 指定 HTTP 服务端口
  py -3 tools/build/build_web_desktop.py --no-browser 不自动打开浏览器
  py -3 tools/build/build_web_desktop.py --copy-tomcat 额外拷贝到 Tomcat（默认不拷贝）
  py -3 tools/build/build_web_desktop.py --self-test 自检，不跑 Cocos
  py -3 tools/build/build_web_desktop.py --kill-editor 构建前关闭 Cocos 编辑器

退出码：
  0 构建成功
  1 参数或配置错误
  2 Cocos 构建失败（退出码非 0）
  3 产物校验失败
  4 拷贝到 Tomcat 失败
  5 未找到 CocosCreator.exe
  6 HTTP 服务器启动失败（端口被占用）
"""
from __future__ import annotations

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
import datetime
import functools
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple

# ============================================================
# 常量
# ============================================================

# 默认渠道与 profile（对应 build_settings.json 的 platforms.web-desktop）
DEFAULT_CHANNEL = "web-desktop"
DEFAULT_PROFILE = "game-mahjong"

# ANSI 颜色与光标控制序列，用于剥离 Cocos 输出的色码
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b[\(\)][AB012]|\x1b[=>]")

# 错误关键字：结构化正则列表 (pattern, 类别标签)
# 关键：必须含 JS 错误类名（ReferenceError 等）。本次 exit 36 的真实根因
# ReferenceError 出现在 -warn 级别（869 次），-error 级别仅 3 行，
# 只盯 error/ERROR 会漏掉根因。
ERROR_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"(Reference|Syntax|Type|Range|URI|Eval)Error\b"), "JS错误"),
    (re.compile(r"\berror\s+TS\d{3,5}\b"), "TS编译错误"),
    # 真实 Cocos 日志行首为 2026-7-31 17:03:04-error: （无方括号）
    (re.compile(r"\d{4}-\d{1,2}-\d{1,2}\s+[\d:]+\s*-error:"), "Cocos错误级"),
    (re.compile(r"\bCannot find (?:name|module)\b"), "找不到引用"),
    (re.compile(r"\bis not assignable to type\b"), "类型不匹配"),
    (re.compile(r"\bFailed to (?:load|compile|resolve)\b"), "加载或编译失败"),
    (re.compile(r"\[ERROR\]|\bFATAL\b"), "致命错误"),
    (re.compile(r"(?:编译错误|构建失败|打包失败|严重错误)"), "中文错误"),
]

# 负向排除：成功计数行不算错误（如 Found 0 errors）
NEGATIVE_RE = re.compile(r"\b0\s+errors?\b|Found\s+0\s+error|with\s+0\s+error|0\s+个\s*错误")
# TS 错误计数：Found N errors，N 大于 0 才算错
TS_COUNT_RE = re.compile(r"Found\s+(\d+)\s+error")

# Cocos -error: 级别标记（真实错误级别，区别于 -warn: -log: -debug:）
# 真实 Cocos 日志行首为 2026-8-3 11:55:06-error: （无方括号）
ERROR_LEVEL_RE = re.compile(r"\d{4}-\d{1,2}-\d{1,2}\s+[\d:]+\s*-error:")

# 内容型错误关键字：用于判定 -error: 级行是否为真实错误。
# 不含 Cocos 级别标记本身，BABEL Note 等无害提示不会命中这些。
CONTENT_ERROR_PATTERNS = [
    re.compile(r"(Reference|Syntax|Type|Range|URI|Eval)Error\b"),
    re.compile(r"\berror\s+TS\d{3,5}\b"),
    re.compile(r"\bCannot find (?:name|module)\b"),
    re.compile(r"\bis not assignable to type\b"),
    re.compile(r"\bFailed to (?:load|compile|resolve)\b"),
    re.compile(r"\[ERROR\]|\bFATAL\b"),
    re.compile(r"(?:编译错误|构建失败|打包失败|严重错误)"),
]

# 退出码
EXIT_OK = 0
EXIT_CONFIG = 1
EXIT_BUILD = 2
EXIT_ARTIFACT = 3
EXIT_COPY = 4
EXIT_NO_COCOS = 5
EXIT_SERVE = 6  # HTTP 服务器启动失败（端口被占用）

# Poco bridge 端口（打包成功后自动启动 bridge，已运行则跳过）
POCO_PORT = 5003       # bridge PC 端端口（CocosJsPoco 连接，存活检测用）
POCO_GAME_PORT = 5004  # bridge 游戏端端口（浏览器 Poco 客户端连接）


# ============================================================
# 纯函数层（无 I/O，供 build_web_desktop_Example.py 测试）
# ============================================================

def strip_ansi(text: str) -> str:
    """剥离 ANSI 颜色与光标控制序列。"""
    return ANSI_RE.sub("", text)


def normalize_error_line(line: str) -> str:
    """归一化错误行，用作去重 key。

    剥离我方日志前缀、chunk hash 前缀、Windows 绝对路径与 file URI，
    使同源错误（不同 chunk hash 或不同行号）归一为同一 key。
    超长调用栈截断为前 200 字符，只保留错误头。
    """
    s = strip_ansi(line)
    s = re.sub(r"^\[[\d: \-]+\]\s*\[(?:out|err)\]\s*", "", s)  # 我方 [HH:MM:SS][out] 前缀
    s = re.sub(r"\bpack:///chunks/[0-9a-fA-F]+/[0-9a-fA-F]+\.js", "", s)  # chunk hash 前缀
    s = re.sub(r"[A-Za-z]:\\[^\s]+", "<path>", s)  # Windows 绝对路径
    s = re.sub(r"file:///[^\s]+", "<path>", s)  # file URI
    if len(s) > 200:
        s = s[:200]
    return s.strip()


def classify_error(line: str) -> Optional[str]:
    """对单行分类，返回类别标签；非错误行返回 None。

    先过负向排除（成功计数行），再匹配结构化错误模式。
    """
    if NEGATIVE_RE.search(line):
        return None
    m = TS_COUNT_RE.search(line)
    if m and int(m.group(1)) == 0:
        return None
    for pat, label in ERROR_PATTERNS:
        if pat.search(line):
            return label
    return None


class ErrorFinding:
    """一条疑似根因：类别、原始行、该类别总命中数。"""
    __slots__ = ("label", "line", "count")

    def __init__(self, label: str, line: str, count: int) -> None:
        self.label = label
        self.line = line
        self.count = count


def extract_errors(log_text: str, max_per_class: int = 20) -> List[ErrorFinding]:
    """从日志全文提取疑似根因，按类别去重，返回 ErrorFinding 列表。

    按类别总命中数降序排列。同类错误（归一 key 相同）只保留首条，
    但 count 记录该类别总命中数，便于判断严重程度。
    """
    findings: Dict[str, ErrorFinding] = {}
    counts: Dict[str, int] = {}
    per_class: Dict[str, int] = {}
    for line in log_text.splitlines():
        label = classify_error(line)
        if label is None:
            continue
        counts[label] = counts.get(label, 0) + 1
        key = "{}::{}".format(label, normalize_error_line(line))
        if key not in findings and per_class.get(label, 0) < max_per_class:
            findings[key] = ErrorFinding(label, line, counts[label])
            per_class[label] = per_class.get(label, 0) + 1
    # 回填：count 反映该类别总命中数（而非创建时的累计值）
    for f in findings.values():
        f.count = counts.get(f.label, f.count)
    return sorted(findings.values(), key=lambda f: -counts.get(f.label, 0))


def has_real_error(log_text: str) -> bool:
    """是否存在 -error: 级且命中内容型错误关键字的真实错误（策略 C 核心判据）。

    -warn: 级提示（如 core 框架 gfcc/protobuf 编译期 warn）不算真错误；
    -error: 级的无害提示（如 BABEL Note）也不算；
    只有 -error: 级且命中 ReferenceError、error TS、Failed to 等明确错误关键字的才算，
    予以拦截。这样既不掩盖真错误，又不被 core 框架历史 warn 误杀。
    """
    for line in log_text.splitlines():
        if not ERROR_LEVEL_RE.search(line):
            continue
        for pat in CONTENT_ERROR_PATTERNS:
            if pat.search(line):
                return True
    return False


def parse_settings_dict(d: Dict[str, Any], channel: str = DEFAULT_CHANNEL) -> Dict[str, str]:
    """纯解析：从 build_settings.json 的 dict 取出打包所需字段。

    返回 dict：cocos_creator_path、build_config_file、output_name、copy_to_path。
    缺字段抛 KeyError 并指明缺什么（错误完整暴露，不做防御）。
    """
    if "cocosCreatorPath" not in d:
        raise KeyError("build_settings.json 缺少 cocosCreatorPath 字段")
    platforms = d.get("platforms", {})
    platform = platforms.get(channel)
    if not platform:
        avail = ", ".join(platforms.keys()) or "(空)"
        raise KeyError("build_settings.json 未配置平台 {}，可用：{}".format(channel, avail))
    channels = platform.get("channels") or []
    if not channels:
        raise KeyError("build_settings.json 中平台 {} 缺少 channels".format(channel))
    ch = channels[0]
    if "buildConfigFile" not in ch:
        raise KeyError("build_settings.json 中 {} 渠道缺少 buildConfigFile".format(channel))
    return {
        "cocos_creator_path": d["cocosCreatorPath"],
        "build_config_file": ch["buildConfigFile"],
        "output_name": ch.get("outputName", channel),
        "copy_to_path": ch.get("copyToPath", ""),
    }


def resolve_project_root(script_dir: Path, profile: str = DEFAULT_PROFILE) -> Path:
    """从脚本位置向上查找 client 项目根。

    命中条件：某层父目录 P 下存在 xcodeDev/client/assets
    或 xcodeDev/game/client/assets（兼容多一层代码组目录）。
    找不到抛 FileNotFoundError（错误完整暴露）。
    """
    xcode_dev = workspace_root() / "xcodeDev"
    candidates = [script_dir, *script_dir.parents]
    for p in candidates:
        base = p / xcode_dev
        if not base.is_dir():
            continue
        roots = [base / profile / "client", base / "client"]
        roots.extend(sorted(base.glob("*/client")))
        for client_root in roots:
            if (client_root / "assets").is_dir():
                return client_root.resolve()
    raise FileNotFoundError(
        "无法定位 client 项目根：从 {} 向上未找到 {}/game/client/assets".format(
            script_dir, xcode_dev
        )
    )


def expected_artifact_paths(output_dir: Path) -> List[Path]:
    """web-desktop 构建产物核心文件列表。"""
    return [output_dir / "index.html", output_dir / "assets", output_dir / "cocos-js"]


def validate_artifacts(output_dir: Path) -> List[str]:
    """校验产物完整性，返回缺失项列表（空列表表示齐全）。"""
    missing: List[str] = []
    if not (output_dir / "index.html").is_file():
        missing.append("index.html")
    assets_dir = output_dir / "assets"
    if not assets_dir.is_dir() or not any(assets_dir.iterdir()):
        missing.append("assets 目录缺失或为空")
    if not (output_dir / "cocos-js").is_dir():
        missing.append("cocos-js 目录缺失")
    return missing


def build_cocos_command(cocos_exe, project_root, config_rel) -> List[str]:
    """组装 Cocos 命令行（list），不执行。"""
    return [
        str(cocos_exe),
        "--project", str(project_root),
        "--build", "configPath={}".format(config_rel),
    ]


# ============================================================
# I/O 层（薄，主流程编排）
# ============================================================

class Settings:
    """解析后的打包配置。"""
    __slots__ = ("cocos_creator_path", "build_config_file", "output_name", "copy_to_path", "project_root")

    def __init__(self, cocos_creator_path: str, build_config_file: str,
                 output_name: str, copy_to_path: str, project_root: Path) -> None:
        self.cocos_creator_path = cocos_creator_path
        self.build_config_file = build_config_file
        self.output_name = output_name
        self.copy_to_path = copy_to_path
        self.project_root = project_root


def load_settings(project_root: Path, channel: str = DEFAULT_CHANNEL) -> Settings:
    """读 build_settings.json 与 buildConfig，返回 Settings。"""
    settings_path = project_root / "autoBuild" / "build_settings.json"
    with open(settings_path, "r", encoding="utf-8") as f:
        d = json.load(f)
    parsed = parse_settings_dict(d, channel)
    # outputName 以 buildConfig 为准（更权威）
    config_path = project_root / parsed["build_config_file"]
    with open(config_path, "r", encoding="utf-8") as f:
        build_cfg = json.load(f)
    output_name = build_cfg.get("outputName") or parsed["output_name"]
    return Settings(
        cocos_creator_path=parsed["cocos_creator_path"],
        build_config_file=parsed["build_config_file"],
        output_name=output_name,
        copy_to_path=parsed["copy_to_path"],
        project_root=project_root,
    )


def _reconfigure_stdio_utf8() -> None:
    """强制 stdout/stderr 为 utf-8。

    解决 Windows 控制台默认 gbk 导致 Cocos 日志中文与我方中文提示乱码、
    甚至抛 UnicodeEncodeError 的问题。沿用 check_phase_impl.py 的同款做法。
    """
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _kill_tree(pid: int) -> None:
    """整树杀 Cocos 进程（Electron 会派生子进程，单 kill 主 PID 会留孤儿）。"""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


def check_editor_running() -> bool:
    """检测 CocosCreator 编辑器是否在运行（可能锁住项目）。"""
    if os.name != "nt":
        return False
    try:
        r = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq CocosCreator.exe", "/NH"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )
        return "CocosCreator.exe" in (r.stdout or "")
    except (OSError, subprocess.SubprocessError):
        return False


def kill_editor() -> bool:
    """关闭所有 CocosCreator 编辑器进程（仅 --kill-editor 显式触发）。"""
    if os.name != "nt":
        return True
    r = subprocess.run(
        ["taskkill", "/F", "/IM", "CocosCreator.exe"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return r.returncode == 0


def run_build(cocos_exe, project_root: Path, config_rel: str,
              log_path: Path, timeout: Optional[float] = None) -> Tuple[int, Path]:
    """启动 Cocos 构建，实时透传 stdout/stderr 并落日志。返回 (退出码, 日志路径)。

    实现要点：
      - 二进制读 + utf-8 解码 + 去 ANSI，规避 gbk 控制台 UnicodeEncodeError；
      - stdout/stderr 各用一个线程泵，不合并，保留流语义（编译错误多走 stderr）；
      - 用 read1 按字节块读再自行按换行切，因为 Cocos 单行可达数万字符，
        readline 会卡或占内存；
      - 日志文件为 ground truth，先写日志再写控制台，控制台写失败不影响日志采集。
    """
    cmd = build_cocos_command(cocos_exe, project_root, config_rel)
    creationflags = 0
    if os.name == "nt":
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP  # 整树杀前提
    proc = subprocess.Popen(
        cmd,
        cwd=str(project_root),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=creationflags,
    )
    log_dir = log_path.parent
    log_dir.mkdir(parents=True, exist_ok=True)
    log_fh = open(log_path, "w", encoding="utf-8", buffering=1)
    lock = threading.Lock()

    def emit(raw: bytes, tag: str, sink) -> None:
        text = strip_ansi(raw.decode("utf-8", errors="replace"))
        line = "[{}][{}] {}\n".format(time.strftime("%H:%M:%S"), tag, text)
        with lock:
            log_fh.write(line)  # ground truth 先落盘
            try:
                sink.write(line)
                sink.flush()
            except (OSError, ValueError):
                # 控制台可能被关闭或重定向，不影响日志采集
                pass

    def pump(stream, tag: str, sink) -> None:
        buf = bytearray()
        while True:
            chunk = stream.read1(65536) if hasattr(stream, "read1") else stream.read(65536)
            if not chunk:
                break
            buf.extend(chunk)
            while b"\n" in buf:
                raw, _, buf = buf.partition(b"\n")
                emit(bytes(raw), tag, sink)
        if buf:
            emit(bytes(buf), tag, sink)

    t_out = threading.Thread(target=pump, args=(proc.stdout, "out", sys.stdout), daemon=True)
    t_err = threading.Thread(target=pump, args=(proc.stderr, "err", sys.stderr), daemon=True)
    t_out.start()
    t_err.start()
    try:
        code = proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc.pid)
        code = proc.wait()
    t_out.join(timeout=5)
    t_err.join(timeout=5)
    log_fh.close()
    return code, log_path


def copy_to_tomcat(src: Path, dst: str) -> None:
    """拷贝构建产物到 Tomcat（copyToPath），目标已存在则先清空。

    dst 路径含空格（如 `<Program Files 路径>`），
    用 pathlib.Path 处理，不手搓命令行。
    """
    dst_path = Path(dst)
    if dst_path.exists():
        shutil.rmtree(dst_path)  # 全量覆盖，避免脏文件残留
    shutil.copytree(src, dst_path)


def serve_web_desktop(directory: Path, port: int, open_browser: bool = True) -> int:
    """在 directory 启动本地 HTTP 服务器，前台阻塞，Ctrl+C 停止。

    打包成功后默认调用：让用户直接浏览器访问产物，无需拷贝到 Tomcat。
    open_browser 为真时，启动后延迟 1 秒用默认浏览器打开访问地址（后台线程，不阻塞 serve）。
    端口被占用时报错退出（错误完整暴露，不静默换端口）。
    """
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    try:
        httpd = http.server.ThreadingHTTPServer(("", port), handler)
    except OSError as e:
        print("[失败] 启动 HTTP 服务器失败，端口 {} 可能被占用：{}".format(port, e))
        print("       请释放该端口，或用 --port 指定其他端口。")
        return EXIT_SERVE
    url = "http://localhost:{}/".format(port)
    print("")
    print("[HTTP] 服务目录：{}".format(directory))
    print("[HTTP] 访问地址：{}".format(url))
    if open_browser:
        def _open():
            time.sleep(1.0)  # 等 server 完全就绪再打开
            try:
                webbrowser.open(url)
                print("[HTTP] 已用默认浏览器打开 {}".format(url))
            except Exception:
                pass
        threading.Thread(target=_open, daemon=True).start()
    print("[HTTP] 按 Ctrl+C 停止服务")
    print("-" * 50)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.shutdown()
        httpd.server_close()
        print("\n[HTTP] 已停止")
    return EXIT_OK


def is_port_listening(port: int, host: str = "localhost", timeout: float = 0.5) -> bool:
    """检测端口是否处于 LISTENING 状态。

    Windows 用 netstat 查 LISTENING（不建立连接，避免触发 poco bridge 等服务的
    握手错误——TCP connect 会连上立即关闭，被服务端当成无效客户端报 opening handshake failed）；
    其他平台退回 TCP connect。
    """
    if os.name == "nt":
        try:
            r = subprocess.run(
                ["netstat", "-ano", "-p", "TCP"],
                capture_output=True, text=True, timeout=5,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        marker = ":{}".format(port)
        for line in r.stdout.splitlines():
            if marker in line and "LISTENING" in line.upper():
                return True
        return False
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def resolve_poco_bridge(script_dir: Path) -> Path:
    """定位 poco_mahjong_bridge.py（位于 tools/poco 下）。"""
    return script_dir.parent / "poco" / "poco_mahjong_bridge.py"


def kill_poco_server(port: int = POCO_PORT) -> bool:
    """精准杀掉监听 port 的进程（按端口定位 PID，不误杀其他进程）。仅 Windows。"""
    if os.name != "nt":
        return False
    try:
        r = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True)
    except (OSError, subprocess.SubprocessError):
        return False
    marker = ":{}".format(port)
    pids = set()
    for line in r.stdout.splitlines():
        if marker in line and "LISTENING" in line.upper():
            parts = line.split()
            if parts:
                pids.add(parts[-1])
    for pid in pids:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    return len(pids) > 0


def start_poco_server(bridge_path: Path, port: int = POCO_PORT, wait: float = 10.0) -> str:
    """启动 poco bridge：默认重启（端口被现有 bridge 占用则先精准 kill 再起新窗口）。

    新 bridge 在独立控制台窗口运行（CREATE_NEW_CONSOLE）：可见 [bridge] 输出与交互菜单，
    用户可在窗口里输入 1/2/3/q 手动操作；关闭窗口即停 bridge。独立存活，脚本退出后保留。
    返回状态：started（本次启动成功）、failed（启动失败）。
    """
    if is_port_listening(port):
        print("[Poco] 端口 {} 已有 bridge，先停止再起新窗口...".format(port))
        kill_poco_server(port)
        time.sleep(1)
    if not bridge_path.is_file():
        print("[Poco] 未找到 bridge 脚本：{}".format(bridge_path))
        return "failed"
    creationflags = 0
    if os.name == "nt":
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NEW_CONSOLE
    try:
        subprocess.Popen(
            ["py", "-3", str(bridge_path)],
            creationflags=creationflags,
            close_fds=True,
        )
    except OSError as e:
        print("[Poco] 启动 bridge 失败：{}".format(e))
        return "failed"
    deadline = time.time() + wait
    while time.time() < deadline:
        if is_port_listening(port):
            return "started"
        time.sleep(0.5)
    print("[Poco] bridge 启动超时（{}s 内端口 {} 未就绪），请确认 websockets 是否安装".format(wait, port))
    return "failed"


def print_findings(findings: List[ErrorFinding], log_path: Path) -> None:
    """打印疑似根因（启发式，非定论），并指向完整日志。"""
    print("")
    print("[疑似根因 启发式 仅作提示 真正判据是退出码与完整日志]")
    if not findings:
        print("  未匹配到已知错误关键字，请打开完整日志人工排查：")
    else:
        for f in findings:
            preview = f.line.strip()
            if len(preview) > 180:
                preview = preview[:180] + " ..."
            print("  [{}] 命中 {} 次：{}".format(f.label, f.count, preview))
    print("")
    print("完整日志：{}".format(log_path))


# ============================================================
# 自检（--self-test，不跑 Cocos）
# ============================================================

def run_self_test(project_root: Path) -> int:
    """自检：验证项目根、配置解析、关键字提取（用历史故障日志回归）。

    无 Cocos 环境也能跑通（Cocos 路径不存在只警告不失败）。
    """
    ok = True
    print("[自检] 项目根：{}".format(project_root))
    if not (project_root / "assets").is_dir():
        print("[失败] 项目根下找不到 assets 目录")
        ok = False
    else:
        print("  [成功] 已定位 client/assets")

    print("[自检] 读 build_settings.json")
    settings: Optional[Settings]
    try:
        settings = load_settings(project_root)
        print("  cocosCreatorPath：{}".format(settings.cocos_creator_path))
        if not Path(settings.cocos_creator_path).is_file():
            print("  [警告] CocosCreator.exe 不存在（CI 或未装环境可忽略，真实构建需安装）")
        else:
            print("  [成功] 已找到 CocosCreator.exe")
        print("  buildConfigFile：{}".format(settings.build_config_file))
        print("  outputName：{}".format(settings.output_name))
        print("  copyToPath：{}".format(settings.copy_to_path or "(未配置)"))
        cmd = build_cocos_command(settings.cocos_creator_path, project_root, settings.build_config_file)
        print("  组装命令：{}".format(" ".join(cmd)))
    except (KeyError, FileNotFoundError, json.JSONDecodeError) as e:
        print("[失败] 配置解析出错：{}".format(e))
        settings = None
        ok = False

    # 历史故障日志回归：.build_manual.log 是已知 exit 36 的真实故障现场
    manual_log = project_root / "autoBuild" / ".build_manual.log"
    if manual_log.is_file():
        print("[自检] 用历史故障日志回归关键字提取：{}".format(manual_log.name))
        text = manual_log.read_text(encoding="utf-8", errors="replace")
        findings = extract_errors(text)
        hit_gfcc = any("gfcc" in f.line for f in findings)
        if findings and hit_gfcc:
            real = has_real_error(text)
            print("  [成功] 命中 ReferenceError gfcc 根因，共 {} 类疑似错误".format(len(findings)))
            for f in findings[:3]:
                print("    [{}] {} 次".format(f.label, f.count))
            if real:
                print("  [信息] 历史日志含 -error 级真错误，策略 C 会拦截")
            else:
                print("  [成功] 历史日志无 -error 级真错误，策略 C 放行（修正旧 build_helper 误判）")
        else:
            print("[失败] 未能在历史故障日志中提取到 gfcc 根因")
            ok = False
    else:
        print("[跳过] 未找到历史故障日志 .build_manual.log（首次环境无此夹具）")

    print("")
    print("[自检结果] {}".format("[通过]" if ok else "[未通过]"))
    return EXIT_OK if ok else EXIT_CONFIG


# ============================================================
# 主流程
# ============================================================

def main(argv=None) -> int:
    _reconfigure_stdio_utf8()
    here = Path(__file__).resolve().parent

    parser = argparse.ArgumentParser(
        description="web-desktop 打包脚本（修正 build_helper 掩盖编译错误）"
    )
    parser.add_argument("--copy-tomcat", action="store_true", help="构建后拷贝到 Tomcat（默认不拷贝，改为启动本地 HTTP 服务器）")
    parser.add_argument("--no-serve", action="store_true", help="打包成功后不启动本地 HTTP 服务器")
    parser.add_argument("--no-poco", action="store_true", help="不启动 poco bridge（默认每次重启 bridge 到新窗口）")
    parser.add_argument("--port", type=int, default=8081, help="本地 HTTP 服务器端口（默认 8081）")
    parser.add_argument("--no-browser", action="store_true", help="不自动用默认浏览器打开访问地址")
    parser.add_argument("--kill-editor", action="store_true", help="构建前关闭正在运行的 Cocos 编辑器")
    parser.add_argument("--self-test", action="store_true", help="自检：不跑 Cocos，验证配置与关键字提取")
    parser.add_argument("--project", default=None, help="覆盖 client 项目根（默认从脚本位置推算）")
    parser.add_argument("--channel", default=DEFAULT_CHANNEL, help="渠道 key（默认 web-desktop）")
    parser.add_argument("--timeout", type=int, default=0, help="构建超时秒数（0 表示不限制）")
    parser.add_argument("--skip-build", action="store_true", help="跳过 Cocos 构建，直接用现有 build/<outputName> 启动服务")
    args = parser.parse_args(argv)

    # 定位项目根
    try:
        if args.project:
            project_root = Path(args.project).resolve()
        else:
            project_root = resolve_project_root(here)
    except FileNotFoundError as e:
        print("[错误] {}".format(e))
        return EXIT_CONFIG

    if args.self_test:
        return run_self_test(project_root)

    # 读配置
    try:
        settings = load_settings(project_root, args.channel)
    except (KeyError, FileNotFoundError, json.JSONDecodeError) as e:
        print("[错误] 读配置失败：{}".format(e))
        return EXIT_CONFIG

    output_dir = project_root / "build" / settings.output_name

    if args.skip_build:
        # 跳过构建，直接用现有产物（便于改了服务逻辑后快速重启本地测试）
        print("[跳过构建] --skip-build，使用现有产物：{}".format(output_dir))
        missing = validate_artifacts(output_dir)
        if missing:
            print("[失败] 现有产物不完整：{}".format("，".join(missing)))
            print("       请先不带 --skip-build 执行一次完整构建。")
            return EXIT_ARTIFACT
        print("[成功] 现有产物完整，直接启动服务")
    else:
        # Cocos 是否存在
        cocos_exe = Path(settings.cocos_creator_path)
        if not cocos_exe.is_file():
            print("[错误] 未找到 CocosCreator.exe：{}".format(cocos_exe))
            return EXIT_NO_COCOS

        # 编辑器锁检查（默认只警告，--kill-editor 才关闭）
        if check_editor_running():
            if args.kill_editor:
                print("[警告] 检测到 Cocos 编辑器在运行，正在关闭...")
                kill_editor()
                time.sleep(2)
            else:
                print("[警告] 检测到 Cocos 编辑器在运行，可能锁住项目导致构建异常。")
                print("       若构建卡住或异常退出，请关闭编辑器后重试，或加 --kill-editor。")

        # 日志路径
        ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        log_dir = project_root / "autoBuild" / ".logs"
        log_path = log_dir / "pybuild_{}_{}.log".format(settings.output_name, ts)
        latest = log_dir / "pybuild_{}_latest.log".format(settings.output_name)

        print("[构建] 平台：{}  配置：{}".format(args.channel, settings.build_config_file))
        print("[构建] Cocos：{}".format(cocos_exe))
        print("[构建] 项目：{}".format(project_root))
        print("[构建] 日志：{}".format(log_path))
        print("[构建] 命令：{}".format(
            " ".join(build_cocos_command(cocos_exe, project_root, settings.build_config_file))))
        print("")

        timeout = args.timeout if args.timeout > 0 else None
        code, log_path = run_build(
            cocos_exe, project_root, settings.build_config_file, log_path, timeout
        )
        # 同步 latest 软引用（拷贝一份，不用符号链接避免权限问题）
        try:
            shutil.copyfile(log_path, latest)
        except OSError:
            pass

        print("")
        print("[构建] 进程退出码：{}".format(code))

        # 策略 C：退出码非零时，区分 -error 级真实错误与 -warn 级无害提示。
        log_text = log_path.read_text(encoding="utf-8", errors="replace")
        if code != 0 and has_real_error(log_text):
            print("[失败] 构建存在 -error 级真实错误（退出码 {}），产物不可信。".format(code))
            print("       （-warn 级提示已忽略，仅 -error 级真实错误才判定失败）")
            print_findings(extract_errors(log_text), log_path)
            return EXIT_BUILD

        if code != 0:
            # 退出码非零但仅 -warn 级提示：放行并提示
            findings = extract_errors(log_text)
            print("[警告] Cocos 退出码非零({})，但无 -error 级真实错误，仅 -warn 级提示。".format(code))
            if findings:
                print("       疑似 warn 根因 {} 类（已放行，仅供参考）：".format(len(findings)))
                for f in findings[:5]:
                    preview = f.line.strip()
                    if len(preview) > 120:
                        preview = preview[:120] + " ..."
                    print("         [{}] {} 次：{}".format(f.label, f.count, preview))
            print("       完整日志：{}".format(log_path))
            print("       按可用产物继续处理。")

        # 产物校验（退出码 0，或 退出码非零但仅 warn 级）
        missing = validate_artifacts(output_dir)
        if missing:
            print("[失败] 产物不完整：{}".format("，".join(missing)))
            print("  产物目录：{}".format(output_dir))
            print_findings(extract_errors(log_text), log_path)
            return EXIT_ARTIFACT

        print("[成功] 构建完成，产物目录：{}".format(output_dir))

    # 可选拷贝到 Tomcat（默认不拷贝，--copy-tomcat 显式触发）
    if args.copy_tomcat and settings.copy_to_path:
        print("[拷贝] 目标：{}".format(settings.copy_to_path))
        try:
            copy_to_tomcat(output_dir, settings.copy_to_path)
            print("[成功] 已拷贝到 {}".format(settings.copy_to_path))
        except (OSError, shutil.Error) as e:
            print("[失败] 拷贝失败：{}".format(e))
            print("       若 Tomcat 正在运行，请停止 Tomcat 后重试（webapp 文件可能被锁）。")
            return EXIT_COPY

    # 成功后：先启动 poco bridge（已运行则跳过），再启动本地 HTTP 服务器
    if not args.no_serve:
        if not args.no_poco:
            bridge = resolve_poco_bridge(here)
            print("[Poco] 检查 bridge（端口 {}）...".format(POCO_PORT))
            status = start_poco_server(bridge, POCO_PORT)
            if status == "started":
                print("[Poco] bridge 已在新窗口启动（PC 端口 {} / 游戏端口 {}）".format(POCO_PORT, POCO_GAME_PORT))
                print("[Poco] 新窗口里可输入 1/2/3 手动操作或 q 退出；关闭窗口即停 bridge。")
            else:
                print("[Poco] bridge 启动失败，继续启动 HTTP 服务（poco 测试可能不可用）")
        return serve_web_desktop(output_dir, args.port, open_browser=not args.no_browser)

    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())

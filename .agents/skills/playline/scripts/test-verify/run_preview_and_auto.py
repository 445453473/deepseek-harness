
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
accept-build Step 2b.4 封装:预览场景 + 自动打一局(5 分钟超时)。

启动前先读 xc_spce_info.json 的 client_res_id + game_id, 扫 local-dev/.env 取 mock 端口,
写 .cocoscli/preview.config.json（default + scenes.loading 都用
env=-1&gameid=<game_id>&ui=<client_res_id>&mock=127.0.0.1:<mock_port>）,
让 cocoscli previewscene 打开正确的目标 URL。

整体流程:
  main()
    ├─ 读 xc_spce_info.json client_res_id + game_id
    ├─ 写 .cocoscli/preview.config.json（default + scenes.loading）
    ├─ 后台启动 auto_play_once.py(中转 5003/5004 + 自动打牌)
    ├─ cocoscli previewscene <scene> <dir> 打开浏览器预览(1 分钟超时)
    │     超时则终止 previewscene + auto_play_once,不继续后续步骤
    │     游戏端 Poco.ts 连 ws://localhost:5004 → auto_play_once.py 检测到连接
    ├─ auto_play_once.py: 等发牌 → 自动打牌 → 一局结束(isGameOver)退出
    └─ 等 auto_play_once.py 退出(从启动起 5 分钟超时;超时杀进程)

返回码:
  0  - 一局正常结束,可进 Step 2b.5 browserlogs
  非 0 - cocoscli previewscene 失败或超时,或 auto_play_once.py 异常
  2  - 超时(5 分钟),auto_play_once.py 被杀,停止整个 accept-build 流程
  3  - previewscene 超时(1 分钟),previewscene 被杀,不继续 auto_play

用法:
  py -3 scripts/test-verify/run_preview_and_auto.py --scene <scene> --dir <dir> [--timeout <秒>]
  py -3 scripts/test-verify/run_preview_and_auto.py --scene <scene> --dir <dir> --auto-script run
  默认超时 300 秒(5 分钟);--timeout 可覆盖。
  previewscene 超时默认 60 秒;--preview-timeout 可覆盖。
  --auto-script default(默认)=auto_play_once.py(写死按钮名);
  --auto-script run=auto_play_generated.py(配置驱动,需先跑 gen_poco_script.py 生成)。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
AUTO_PLAY = os.path.join(REPO_ROOT, "scripts", "poco", "auto_play_once.py")
AUTO_PLAY_GENERATED = os.path.join(
    str(workspace_root()), "run", "test-verify-run", "auto_play_generated.py")
DEFAULT_SPCE_INFO = os.path.join(
    str(workspace_root()), "req", "xc_spce_info.json"
)
DEFAULT_LOCAL_DEV = os.path.join(
    str(workspace_root()), "xcodeDev", "game", "local-dev"
)
TIMEOUT = 300  # 5 分钟
PREVIEW_TIMEOUT = 60  # previewscene 1 分钟超时

# local-dev 下三套 stack 的 env 文件（与 collect_docker_logs.py / _common.py STACKS 对齐）
STACK_ENV_FILES = [".env", ".env.xlmj", ".env.simple"]

# 正则解析 xc_spce_info.json 的 client_res_id + game_id（无 PyYAML 依赖）
# key 两边加 \"? 兼容 JSON（"client_res_id": "10000"）与 YAML（client_res_id: 10000）
CLIENT_RES_ID_RE = re.compile(r"^\s*\"?client_res_id\"?\s*:\s*['\"]?([A-Za-z0-9_][\w-]*)", re.M)
GAME_ID_RE = re.compile(r"^\s*\"?game_id\"?\s*:\s*['\"]?([A-Za-z0-9_][\w-]*)", re.M)


def _reconfigure_stdio():
    # 子进程（auto_play / cocoscli / 各 py 脚本）统一 UTF-8 输出，
    # 避免父进程按 GBK 读取时抛 UnicodeDecodeError
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    os.environ.setdefault("PYTHONUTF8", "1")
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def read_spce_info_for_preview(spce_info):
    """从 xc_spce_info.json 读 game_info.client_res_id + game_info.game_id。

    返回 (client_res_id, game_id, error)。
    """
    if not os.path.isfile(spce_info):
        return None, None, "xc_spce_info.json 不存在: %s" % spce_info
    with open(spce_info, "r", encoding="utf-8") as f:
        text = f.read()
    m1 = CLIENT_RES_ID_RE.search(text)
    m2 = GAME_ID_RE.search(text)
    if m1 and m2:
        return m1.group(1), m2.group(1), None
    common = os.path.join(REPO_ROOT, "scripts", "common")
    if common not in sys.path:
        sys.path.insert(0, common)
    from game_identity import load_spce_file
    data = load_spce_file(spce_info)
    gi = data.get("game_info") or {}
    client_res_id = str(gi.get("client_res_id") or "").strip()
    game_id = str(data.get("game_id") or gi.get("game_id") or "").strip()
    if not client_res_id:
        return None, None, "目标游戏配置无 client_res_id"
    if not game_id:
        return None, None, "目标游戏配置无 game_id"
    return client_res_id, game_id, None


def resolve_mock_port(game_id, local_dev_dir):
    """扫 local-dev 下的 .env / .env.xlmj / .env.simple 找 GAME_ID 匹配的 stack，
    读 MOCK_PUBLISH_PORT（与 collect_docker_logs.py 思路一致）。

    返回 (mock_port, error)。匹配: (port_str, None)；不匹配: (None, error)。
    """
    game_id = str(game_id or "").strip()
    if not os.path.isdir(local_dev_dir):
        return None, "local-dev 目录不存在: %s" % local_dev_dir
    matches = []
    for env_file in sorted(os.listdir(local_dev_dir)):
        if not env_file.startswith(".env") or env_file.endswith(".example"):
            continue
        env_path = os.path.join(local_dev_dir, env_file)
        if not os.path.isfile(env_path):
            continue
        data = {}
        with open(env_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, _, v = line.partition("=")
                data[k.strip()] = v.strip().strip('"').strip("'")
        if data.get("GAME_ID") == game_id:
            matches.append((env_file, data))
    if not matches:
        return None, "local-dev 下无 GAME_ID=%s 的 .env（.env/.env.xlmj/.env.simple 都没匹配）" % game_id

    def rank(item):
        name, data = item
        gname = str(data.get("GAME_NAME") or "")
        short = gname[:-len("_server")] if gname.endswith("_server") else gname
        if short and name == ".env." + short:
            return 0          # 精确 stack 配置优先，避免 .env 被其它 stack 复用
        if name != ".env":
            return 1
        return 2

    env_file, data = sorted(matches, key=rank)[0]
    port = data.get("MOCK_PUBLISH_PORT", "").strip()
    if not port:
        return None, "%s 匹配 GAME_ID=%s 但无 MOCK_PUBLISH_PORT" % (env_file, game_id)
    return port, None


def check_client_res_entry(client_code_root, client_res_id):
    """校验 client_res_id 对应的资源包入口脚本是否存在。

    client 进桌时 Game.ts:314 的 startGameLogic 会:
      1. assetManager.loadBundle(this._gameSceneId)  -- 加载 assets/<id>/ 资源包
      2. (window)[`Game${this._gameSceneId}`]         -- 取入口脚本注册的全局变量
      3. viewPlugin.getImpl(bean).start()              -- 用入口脚本启动游戏

    _gameSceneId 被 LocalDevGameBootstrap.enterBloodWarAsync 用 URL ?ui= 覆盖为
    client_res_id。如果 assets/<id>/ 下没有 Game<id>.ts 注册 window["Game<id>"],
    则 loadBundle 成功(目录存在)但 window["Game<id>"] = undefined,
    getImpl(undefined) 读 .name 崩溃(TypeError: Cannot read properties of
    undefined)。

    本函数在预览前提前拦截这个必崩场景,避免浪费 5 分钟超时。

    返回 (entry_script_path, error)。存在: (path, None);不存在: (None, error)。
    """
    res_id = str(client_res_id or "").strip()
    if not res_id:
        return None, "client_res_id 为空"

    assets_dir = os.path.join(client_code_root, "assets", res_id)
    if not os.path.isdir(assets_dir):
        return None, "资源包目录不存在: assets/%s/ (client_code_root=%s)" % (
            res_id, client_code_root)

    entry_script = os.path.join(assets_dir, "Game%s.ts" % res_id)
    if not os.path.isfile(entry_script):
        entry_script = os.path.join(assets_dir, "script", "Game%s.ts" % res_id)
    if not os.path.isfile(entry_script):
        return None, (
            "资源包 assets/%s/ 缺入口脚本 Game%s.ts -- "
            "client 进桌时 window[\"Game%s\"] = undefined 会崩 "
            "TypeError: Cannot read properties of undefined (reading 'name'); "
            "client_res_id 必须指向含 Game<id>.ts 入口的完整游戏资源包, "
            "不是共享基础组件目录(如 10001/10002 只有 base_mahjong/ 子目录)"
        ) % (res_id, res_id, res_id)

    return entry_script, None


def configure_preview_config(client_code_root, client_res_id, game_id, mock_port, query_extra=""):
    """写 .cocoscli/preview.config.json（default + scenes.loading）。

    覆盖现有内容（从 xc_spce_info.json + local-dev .env 生成，保证 ui/gameid/mock 与当前活动一致）。
    query 格式与 compile_game.py 输出的客户端 URL 对齐:
        env=-1&gameid=<gid>&ui=<res_id>&mock=127.0.0.1:<mock_port>
      - env=-1: 让 client 的 srsReset 把 Srs.value 指向本机 mock（必需，否则连远程 SRS 不进桌）
      - mock=127.0.0.1:<port>: 显式指定 mock-server 地址（必需，否则默认连网页主机 :4105 可能连不上）
    query_extra: 追加场景专属参数（如 quick=1 跳过登录页），不含前导 ? 或 &。
    返回 (preview_config_path, error)。
    """
    cocoscli_dir = os.path.join(client_code_root, ".cocoscli")
    config_path = os.path.join(cocoscli_dir, "preview.config.json")
    os.makedirs(cocoscli_dir, exist_ok=True)

    query = "env=-1&gameid=%s&ui=%s&mock=127.0.0.1:%s" % (game_id, client_res_id, mock_port)
    extra = (query_extra or "").strip().lstrip("?&")
    # 自动打一局必须跳过登录页，否则 auto_play 永远等不到发牌。
    if not extra:
        extra = "quick=1"
    elif "quick=" not in extra and "autotest=" not in extra:
        extra += "&quick=1"
    if extra:
        query = "%s&%s" % (query, extra)
    config = {
        "$schema": "previewscene 预览地址参数配置。优先级：命令行 --query > scenes[场景名] > default > 不加参数。query 值不含 ? 前缀，多个参数用 & 连接。",
        "default": query,
        "scenes": {
            "loading": query,
        },
    }
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return config_path, None


def _run_ui_probe(args):
    """auto_play 成功后采集 UI 探针（原子审计的 ui_probe 证据，写在 ui-probe.json）。

    探针是可选证据层：失败只警告，不影响打牌退出码。
    退出码 2 = 场景卡无 ui_probe 项（无需采集，正常跳过）。
    """
    probe_script = os.path.join(HERE, "tool-verify-ui-probe.py")
    if not os.path.isfile(probe_script):
        print("[ui-probe] [警告] 找不到 tool-verify-ui-probe.py，跳过 UI 探针采集")
        return
    print("[ui-probe] 采集页面探针（对局结束态；过程类状态请用页面侧标志位探针）")
    try:
        r = subprocess.run(
            ["py", "-3", probe_script,
             "--module-dir", os.path.abspath(args.module_dir),
             "--client-dir", os.path.abspath(args.dir)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
        )
        if r.stdout:
            sys.stdout.write(r.stdout)
            sys.stdout.flush()
        if r.returncode == 2:
            print("[ui-probe] 场景卡无 ui_probe 探针项，跳过")
        elif r.returncode != 0:
            print("[ui-probe] [警告] 采集未完成(退出码 %d)，原子审计对 ui_probe 证据按不可得处理"
                  % r.returncode)
    except subprocess.TimeoutExpired:
        print("[ui-probe] [警告] 采集超时(120s)，跳过")
    except OSError as e:
        print("[ui-probe] [警告] 采集启动失败: %s" % e)


def main():
    _reconfigure_stdio()
    parser = argparse.ArgumentParser(
        description="accept-build Step 2b.4: 配置 preview.config.json + 预览场景 + 自动打一局"
    )
    parser.add_argument("--scene", required=True, help="Cocos 场景名(如 loading-quick)")
    parser.add_argument("--dir", required=True, help="Cocos 工程根目录")
    parser.add_argument("--timeout", type=int, default=TIMEOUT,
                        help="auto_play_once.py 超时秒数(默认 %d,即 5 分钟)" % TIMEOUT)
    parser.add_argument("--preview-timeout", type=int, default=PREVIEW_TIMEOUT,
                        help="previewscene 超时秒数(默认 %d,即 1 分钟)" % PREVIEW_TIMEOUT)
    parser.add_argument("--out", default=None,
                        help="牌局历史 JSON 输出路径(透传给 auto_play 脚本)")
    parser.add_argument("--module-dir", default="",
                        help="run module 目录；提供时默认把 game_history 写到 5-test runtime/gates/client/verify/")
    parser.add_argument("--query-extra", default="",
                        help="追加到预览 URL 的查询参数(如 quick=1 跳过登录页),不含前导 ? 或 &")
    parser.add_argument("--auto-script", choices=["default", "run"], default="default",
                        help="自动打牌脚本: default=auto_play_once.py(写死按钮名), "
                             "run=auto_play_generated.py(配置驱动,需先跑 gen_poco_script.py 生成)")
    parser.add_argument("--skip-ui-probe", action="store_true",
                        help="打牌成功后不采集 UI 探针（默认采集，场景卡无 ui_probe 项时自动跳过）")
    parser.add_argument("--spce-info", default=DEFAULT_SPCE_INFO,
                        help="xc_spce_info.json 路径(默认 req/xc_spce_info.json)")
    parser.add_argument("--local-dev-dir", default=DEFAULT_LOCAL_DEV,
                        help="local-dev 目录(默认 xcodeDev/game/local-dev，用于扫 .env 取 mock 端口)")
    args = parser.parse_args()
    if not args.out and args.module_dir:
        args.out = os.path.join(
            os.path.abspath(args.module_dir),
            "accept-build", "runtime", "gates", "client", "verify", "game_history.json")
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)

    if not os.path.isfile(AUTO_PLAY):
        print("[失败] 找不到 auto_play_once.py: %s" % AUTO_PLAY, file=sys.stderr)
        return 1

    # 0. 读 xc_spce_info.json 配置 preview.config.json
    client_res_id, game_id, err = read_spce_info_for_preview(args.spce_info)
    if err:
        print("[失败] %s" % err, file=sys.stderr)
        print("[提示] 确认 req/xc_spce_info.json 存在且含 game_info.client_res_id + game_id",
              file=sys.stderr)
        return 1
    print("[xc_spce_info.json] client_res_id=%s game_id=%s" % (client_res_id, game_id))

    # 0a. 预检查: client_res_id 对应的资源包入口脚本 Game<id>.ts 必须存在
    #     (否则进桌必崩 TypeError, 浪费 5 分钟超时)
    entry_script, err = check_client_res_entry(args.dir, client_res_id)
    if err:
        print("[失败] client_res_id 预检查: %s" % err, file=sys.stderr)
        print("[提示] 修改 run/change.yaml 的 client_res_id 为有 "
              "Game<id>.ts 入口脚本的资源包(如 10000), 同步改 doc/"
              "xc_spce_info.json 的源头值", file=sys.stderr)
        return 1
    print("[预检] 入口脚本存在: %s" % entry_script)

    # 0a2. 检查 client_res_id 的 .meta isBundle 配置
    #      (缺失 isBundle 会导致 assetManager.loadBundle 失败,进桌必崩)
    check_meta = os.path.join(HERE, "check_bundle_meta.py")
    meta_result = subprocess.run(
        ["py", "-3", check_meta, "--dir", args.dir, "--res-id", client_res_id],
        capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if meta_result.stdout:
        sys.stdout.write(meta_result.stdout)
        sys.stdout.flush()
    if meta_result.stderr:
        sys.stderr.write(meta_result.stderr)
        sys.stderr.flush()
    if meta_result.returncode != 0:
        print("[失败] bundle meta 检查未通过(运行 check_bundle_meta.py --fix 修复)", file=sys.stderr)
        return 1

    # 0b. 扫 local-dev/.env 取 mock 端口（与 compile_game.py 输出的客户端 URL 对齐）
    mock_port, err = resolve_mock_port(game_id, args.local_dev_dir)
    if err:
        print("[失败] %s" % err, file=sys.stderr)
        print("[提示] 先跑 accept-build --lane server 或 compile_game.py <game_id> --up 让其写 .env",
              file=sys.stderr)
        return 1
    print("[mock] port=%s (来自 local-dev .env, GAME_ID=%s)" % (mock_port, game_id))

    config_path, err = configure_preview_config(args.dir, client_res_id, game_id, mock_port,
                                                args.query_extra)
    if err:
        print("[失败] %s" % err, file=sys.stderr)
        return 1
    print("[配置] %s" % config_path)
    print("  default: env=-1&gameid=%s&ui=%s&mock=127.0.0.1:%s" % (game_id, client_res_id, mock_port))
    print("  scenes.loading: env=-1&gameid=%s&ui=%s&mock=127.0.0.1:%s" % (game_id, client_res_id, mock_port))

    # 选择自动打牌脚本
    if args.auto_script == "run":
        if os.path.isfile(AUTO_PLAY_GENERATED):
            auto_play_script = AUTO_PLAY_GENERATED
            print("[run] 使用配置驱动脚本(配置注入按钮名): %s" % auto_play_script)
        else:
            auto_play_script = AUTO_PLAY
            print("[run] [警告] 生成的脚本不存在,回退默认脚本: %s" % auto_play_script)
            print("[run] [提示] 先跑 py -3 scripts/poco/gen_poco_script.py 生成配置驱动脚本")
    else:
        auto_play_script = AUTO_PLAY
        print("[run] 使用默认脚本: %s" % auto_play_script)

    # 1. 后台启动自动打牌脚本(透传 --timeout/--out,中转 + 自动打牌,等游戏端连接)
    print("[run] 后台启动 %s(超时 %ds)" % (os.path.basename(auto_play_script), args.timeout))
    cmd = ["py", "-3", auto_play_script, "--timeout", str(args.timeout)]
    if args.out:
        cmd += ["--out", args.out]
    proc = subprocess.Popen(cmd)
    start = time.time()

    try:
        # 2. cocoscli previewscene 打开浏览器预览(1 分钟超时)
        print("[run] cocoscli previewscene %s %s (超时 %ds)" % (args.scene, args.dir, args.preview_timeout))
        cocoscli_exe = shutil.which("cocoscli")
        if not cocoscli_exe:
            print("[失败] 找不到 cocoscli 命令，请先运行 install_cocoscli.py", file=sys.stderr)
            return 1
        preview_proc = subprocess.Popen(
            [cocoscli_exe, "previewscene", args.scene, args.dir],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        try:
            stdout_data, _ = preview_proc.communicate(timeout=args.preview_timeout)
            if stdout_data:
                try:
                    sys.stdout.write(stdout_data.decode("utf-8", errors="replace"))
                    sys.stdout.flush()
                except Exception:
                    sys.stdout.write(stdout_data.decode("gbk", errors="replace"))
                    sys.stdout.flush()
        except subprocess.TimeoutExpired:
            preview_proc.kill()
            preview_proc.wait()
            print("[失败] cocoscli previewscene 超时(%ds 未完成),已终止" % args.preview_timeout, file=sys.stderr)
            return 3
        if preview_proc.returncode != 0:
            print("[失败] cocoscli previewscene 退出码 %d" % preview_proc.returncode, file=sys.stderr)
            return preview_proc.returncode

        # 3. 等 auto_play_once.py 退出(剩余时间 = args.timeout - 已用时间)
        elapsed = time.time() - start
        remaining = args.timeout - elapsed
        if remaining <= 0:
            print("[超时] auto_play_once.py 运行已超过 %ds" % args.timeout, file=sys.stderr)
            return 2
        print("[run] 等待 auto_play_once.py 退出(剩余 %.0fs)" % remaining)
        try:
            proc.wait(timeout=remaining)
            print("[完成] auto_play_once.py 退出码 %d" % proc.returncode)
            if proc.returncode == 0 and args.module_dir and not args.skip_ui_probe:
                _run_ui_probe(args)
            return proc.returncode
        except subprocess.TimeoutExpired:
            print("[超时] auto_play_once.py 运行超过 %ds,终止" % args.timeout, file=sys.stderr)
            return 2
    finally:
        # 输出耗时(供 accept-build 报告汇总)
        elapsed = time.time() - start
        print("[耗时] previewscene+auto_play: %.1f 秒" % elapsed)
        # 兜底:确保子进程被清理(异常退出时也不留孤儿进程)
        if proc.poll() is None:
            proc.kill()
            proc.wait()


if __name__ == "__main__":
    sys.exit(main())

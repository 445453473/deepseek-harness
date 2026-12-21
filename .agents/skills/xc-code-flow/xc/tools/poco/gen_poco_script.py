# -*- coding: utf-8 -*-
"""
gen_poco_script.py - 分析客户端 UI 代码,生成配置驱动的 poco 打牌脚本。

整体流程:
  main()
    ├─ 扫描玩法包 TS 文件,提取 KW_BTN_* 按钮名引用
    ├─ 按上下文(huanStart/dingQueStart/onBtnHsz/onBtnWan...)分类按钮
    ├─ 生成 poco_config.json(按钮名映射,提取不到的用默认值兜底)
    └─ 生成 auto_play_generated.py(配置驱动,连接后先注入配置再打牌)

用法:
  py -3 gen_poco_script.py [--game-id 10000] [--client-dir <dir>] [--output-dir <dir>]
  默认:
    game-id=10000
    client-dir=xcodeDev/game/client
    output-dir=xtemp/test-verify-run
"""

import os
import re
import json
import sys

# 北京时间
from datetime import datetime, timezone, timedelta
_BJT = timezone(timedelta(hours=8))

# 默认路径
HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DEFAULT_CLIENT_DIR = os.path.join(
    REPO_ROOT, "xcodeDev", "game", "client", "assets")
DEFAULT_OUTPUT_DIR = os.path.join(
    REPO_ROOT, "xtemp", "test-verify-run")

# 默认配置(与 poco_bridge.DEFAULT_POCO_CONFIG / MahjongPocoAgent.DEFAULT_CONFIG 一致)
DEFAULT_CONFIG = {
    "name": "默认配置(10000 血战麻将)",
    "game_id": "10000",
    "ui_names": {
        "hand_parent": "KW_HandMah_0",
        "btn_huan": "KW_BTN_HSZ",
        "btn_dingque_indicator": "KW_BTN_Tiao",
        "btn_dingque_wan": "KW_BTN_Wan",
        "btn_dingque_tiao": "KW_BTN_Tiao",
        "btn_dingque_tong": "KW_BTN_Tong",
        "btn_hu": "KW_BTN_Hu",
        "btn_guo": "KW_BTN_Guo",
        "btn_guo2": "KW_BTN_Guo2",
        "btn_peng": "KW_BTN_Peng",
        "btn_gang": "KW_BTN_Gang",
        "btn_chi": "KW_BTN_Chi",
        "game_over_parent": "GameBaseBoxMenuView",
    },
    "action_priority": ["hu", "gang", "peng", "guo"],
    "huan_touch_interval": 150,
    "auto_timeout": 300,
}

# 按钮名提取用的正则:匹配 KW_BTN_xxx 或 KW_HandMah_xxx 或 KW_BTN_xxx_yyy
BTN_RE = re.compile(r'["\']?(KW_BTN_[A-Za-z0-9_]+|KW_HandMah_[A-Za-z0-9_]+|GameBaseBoxMenuView)["\']?')
# 换三张上下文关键词
HUAN_KEYWORDS = ['huanStart', 'onBtnHsz', 'HuanSanZhang', 'huanEnd', 'KW_HuanTips', 'HSZ']
# 定缺上下文关键词
DINGQUE_KEYWORDS = ['dingQueStart', 'onBtnWan', 'onBtnTiao', 'onBtnTong',
                    'DingQueStart', 'DingQueEnd', 'KW_Que', 'QueWan', 'QueTiao', 'QueTong']
# 手牌区上下文关键词
HAND_KEYWORDS = ['KW_HandMah', 'selfHand', 'getHandCards', 'getMahsUp']


def _reconfigure_stdio():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def scan_ts_file(filepath):
    """扫描单个 TS 文件,提取按钮名引用及其上下文。

    返回 [{name, context, line}] 列表。
    context 取自最近的函数/方法定义或关键词。
    """
    results = []
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except Exception:
        return results

    current_func = ""
    for i, line in enumerate(lines):
        # 提取当前所在函数/方法名
        func_match = re.search(r'(?:async\s+|private\s+|public\s+|protected\s+)?(\w+)\s*\(', line)
        if func_match and not line.strip().startswith('//') and not line.strip().startswith('*'):
            current_func = func_match.group(1)

        # 找按钮名
        for m in BTN_RE.finditer(line):
            name = m.group(1)
            context = current_func or "global"
            results.append({
                "name": name,
                "context": context,
                "line": i + 1,
                "file": os.path.basename(filepath),
                "raw": line.strip(),
            })
    return results


def classify_buttons(findings):
    """将扫描到的按钮名按功能分类。

    返回 dict:
      btn_huan, btn_dingque_wan/tiao/tong, btn_hu/guo/peng/gang/chi,
      hand_parent, game_over_parent
    提取不到的返回 None。
    """
    classified = {}
    # 收集所有 KW_HandMah_N,选最小的 N(0=自己)
    hand_candidates = []

    for f in findings:
        name = f["name"]
        ctx = f["context"].lower()
        raw = f["raw"].lower()

        # 手牌区:收集所有 KW_HandMah_N,后面选最小的
        if name.startswith("KW_HandMah"):
            hand_candidates.append(name)

        # 换三张确认按钮:只匹配含 HSZ 的(排除 KW_BTN_Qi_Fu_Huan 等)
        if "HSZ" in name and name.startswith("KW_BTN"):
            classified.setdefault("btn_huan", name)

        # 定缺按钮
        if any(kw.lower() in ctx for kw in DINGQUE_KEYWORDS):
            if "Wan" in name or "wan" in ctx:
                classified.setdefault("btn_dingque_wan", name)
            if "Tiao" in name or "tiao" in ctx:
                classified.setdefault("btn_dingque_tiao", name)
            if "Tong" in name or "tong" in ctx:
                classified.setdefault("btn_dingque_tong", name)

        # 操作按钮(通用匹配)
        if name == "KW_BTN_Hu":
            classified.setdefault("btn_hu", name)
        elif name == "KW_BTN_Guo" or name == "KW_BTN_Guo2":
            if "btn_guo" not in classified:
                classified["btn_guo"] = name
            elif "btn_guo2" not in classified:
                classified["btn_guo2"] = name
        elif name == "KW_BTN_Peng":
            classified.setdefault("btn_peng", name)
        elif name == "KW_BTN_Gang":
            classified.setdefault("btn_gang", name)
        elif name == "KW_BTN_Chi":
            classified.setdefault("btn_chi", name)

        # 牌局结束容器
        if name == "GameBaseBoxMenuView":
            classified.setdefault("game_over_parent", name)

    # 手牌区:选 KW_HandMah_N 中 N 最小的(0=自己)
    if hand_candidates:
        def hand_sort_key(n):
            m = re.search(r'KW_HandMah_(\d+)', n)
            return int(m.group(1)) if m else 999
        hand_candidates.sort(key=hand_sort_key)
        classified["hand_parent"] = hand_candidates[0]

    # 定缺指示按钮:用条按钮(两/三花色玩法都可见)
    if "btn_dingque_tiao" in classified:
        classified.setdefault("btn_dingque_indicator", classified["btn_dingque_tiao"])

    return classified


def scan_game_package(game_id, client_assets_dir):
    """扫描指定玩法包的 TS 文件,提取按钮名映射。

    玩法包目录: assets/<client_res_id>/（客户端 bundle；缺省回落 game_id）
    同时扫描 Poco/ 目录(MahjongPocoAgent.ts 默认值来源)。
    """
    game_dir = os.path.join(client_assets_dir, game_id)
    poco_dir = os.path.join(client_assets_dir, "Poco")
    scan_dirs = []
    if os.path.isdir(game_dir):
        scan_dirs.append(game_dir)
    if os.path.isdir(poco_dir):
        scan_dirs.append(poco_dir)

    all_findings = []
    for d in scan_dirs:
        for root, dirs, files in os.walk(d):
            # 跳过 fgui_uideclare(自动生成声明,信息冗余)
            if "fgui_uideclare" in root:
                continue
            for fname in files:
                if fname.endswith(".ts") or fname.endswith(".d.ts"):
                    fpath = os.path.join(root, fname)
                    all_findings.extend(scan_ts_file(fpath))

    classified = classify_buttons(all_findings)
    return classified, all_findings


def generate_config(game_id, classified):
    """生成 poco_config.json 内容。提取不到的用默认值兜底。"""
    defaults = DEFAULT_CONFIG["ui_names"]
    ui_names = {}
    for key, default_val in defaults.items():
        ui_names[key] = classified.get(key, default_val)

    config = {
        "name": "生成配置(游戏ID %s)" % game_id,
        "game_id": game_id,
        "ui_names": ui_names,
        "action_priority": DEFAULT_CONFIG["action_priority"],
        "huan_touch_interval": DEFAULT_CONFIG["huan_touch_interval"],
        "auto_timeout": DEFAULT_CONFIG["auto_timeout"],
        "generated_at": datetime.now(tz=_BJT).strftime("%Y-%m-%d %H:%M:%S CST"),
        "source": "gen_poco_script.py 静态分析",
    }
    return config


# auto_play_generated.py 的模板(基于 auto_play_once.py,增加配置注入)
AUTO_PLAY_TEMPLATE = '''# -*- coding: utf-8 -*-
"""
auto_play_generated.py - 配置驱动的自动打牌脚本(由 gen_poco_script.py 生成)。

与 auto_play_once.py 的区别:
  - 游戏端连接后先调 inject_config 注入 poco_config.json 的按钮名映射
  - 其余打牌逻辑完全复用 poco_bridge.py / auto_play_once.py

整体流程:
  main()
    ├─ websockets.serve(bridge.pc_handler, 5003)    PC 端连接(中转)
    ├─ websockets.serve(bridge.game_handler, 5004)    浏览器游戏端连接
    └─ auto_play_once_with_config()
          ├─ 等游戏端连接(bridge.game_conn)
          ├─ inject_config(config_path)  注入按钮名配置
          ├─ 等发牌进对局(手牌非空)
          ├─ handle_huan_phase() 换三张前置阶段(若有)
          ├─ handle_dingque_phase() 定缺前置阶段(若有)
          ├─ getPower 决策 能胡就胡 出牌随机 其他默认过
          └─ sleep 1 秒

依赖: pip install "websockets>=10"
"""

import os
import time
import json
import asyncio
import websockets
from collections import Counter

import poco_bridge as bridge

AUTO_TIMEOUT = {auto_timeout}
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "poco_config.json")

game_history = {{"initial_hand": [], "actions": [], "result": ""}}
_seq = 0


def _record_action(atype, detail, card=None, hand=None):
    global _seq
    _seq += 1
    action = {{
        "seq": _seq,
        "time": time.strftime("%H:%M:%S"),
        "type": atype,
        "detail": str(detail),
    }}
    if card is not None:
        action["card"] = card
    if hand is not None:
        action["hand"] = list(hand)
    game_history["actions"].append(action)


async def auto_play_once_with_config(timeout=AUTO_TIMEOUT, strategy_path=None, config_path=None):
    priority, _ = bridge.load_strategy(strategy_path)
    print('[auto] 等待游戏端连接...')
    start = time.time()
    while bridge.game_conn is None:
        await asyncio.sleep(0.5)

    # 注入配置(按钮名映射;失败不阻断,用默认值)
    if config_path:
        print('[auto] 注入 Poco 配置: %s' % config_path)
        await bridge.inject_config(config_path)
    else:
        print('[auto] 未指定配置文件,使用默认配置')
        await bridge.inject_config(None)

    print('[auto] 游戏端已连接,等待发牌进对局...')
    prev_cnt = -1
    while True:
        hand, err = await bridge.rpc_call('getHandCards', [])
        if err:
            print('[auto] 读手牌失败: %s' % err)
            prev_cnt = -1
            await asyncio.sleep(1.0)
            continue
        if hand:
            cnt = len(hand)
            if cnt == prev_cnt:
                print('[auto] 已发牌完成(手牌 %d 张稳定),开始自动打牌(操作优先级 %s,出牌随机打)' % (cnt, priority))
                game_history["initial_hand"] = list(hand)
                last_hand = list(hand)
                break
            prev_cnt = cnt
            print('[auto] 发牌中(手牌 %d 张)...' % cnt)
        await asyncio.sleep(1.0)

    detail = await bridge.handle_huan_phase()
    if detail:
        _record_action("huan", "换三张前置阶段: %s" % detail)
    detail = await bridge.handle_dingque_phase()
    if detail:
        _record_action("dingque", "定缺前置阶段: %s" % detail)

    while True:
        if time.time() - start > timeout:
            game_history["result"] = "timeout"
            print('[auto] 全局超时(%d 秒),退出' % timeout)
            return
        over, oerr = await bridge.rpc_call('isGameOver', [])
        if not oerr and over:
            game_history["result"] = "gameover"
            print('[auto] 检测到牌局结束,退出')
            return
        on_huan, _ = await bridge.rpc_call('isOnHuanPai', [])
        if on_huan:
            detail = await bridge.handle_huan_phase()
            if detail:
                _record_action("huan", "换三张前置阶段(中途): %s" % detail)
            cur_hand, _ = await bridge.rpc_call('getHandCards', [])
            if cur_hand:
                last_hand = list(cur_hand)
            await asyncio.sleep(1.0)
            continue
        on_dq, _ = await bridge.rpc_call('isOnDingQue', [])
        if on_dq:
            detail = await bridge.handle_dingque_phase()
            if detail:
                _record_action("dingque", "定缺前置阶段(中途): %s" % detail)
            await asyncio.sleep(1.0)
            continue
        cur_hand, _ = await bridge.rpc_call('getHandCards', [])
        if cur_hand and len(cur_hand) > len(last_hand):
            mo_diff = Counter(cur_hand) - Counter(last_hand)
            if mo_diff:
                mo_card = list(mo_diff.elements())[0]
                _record_action("mo", "摸牌", card=mo_card, hand=cur_hand)
                print('[auto] 摸牌: %s' % mo_card)
        if cur_hand:
            last_hand = list(cur_hand)
        power, perr = await bridge.rpc_call('getPower', [])
        if perr:
            print('[auto] 读权限失败: %s' % perr)
        else:
            act = bridge.pick_action(power, priority)
            if act == 'hu':
                _record_action("hu", "能胡,点胡", hand=last_hand)
                if await bridge.send_hu_and_wait():
                    game_history["result"] = "hu"
                    print('[auto] 胡牌结算,退出')
                    return
            elif act is not None:
                r, e = await bridge.send_action(act)
                _record_action(act, "操作%s" % act, hand=last_hand)
            elif power & bridge.POWER_PLAY:
                power2, _ = await bridge.rpc_call('getPower', [])
                act2 = bridge.pick_action(power2, priority)
                if act2:
                    if act2 == 'hu':
                        _record_action("hu", "二次确认能胡,点胡", hand=last_hand)
                        if await bridge.send_hu_and_wait():
                            game_history["result"] = "hu"
                            print('[auto] 二次确认胡牌结算,退出')
                            return
                    else:
                        r, e = await bridge.send_action(act2)
                        _record_action(act2, "二次确认操作%s" % act2, hand=last_hand)
                else:
                    hand_before, _ = await bridge.rpc_call('getHandCards', [])
                    qsuit, _ = await bridge.rpc_call('getQueSuit', [])
                    if qsuit and hand_before:
                        que_cnt = sum(1 for m in hand_before if m // 16 == qsuit)
                        print('[auto] 出牌前手牌缺门牌数: %d (花色%d)' % (que_cnt, qsuit))
                    que = await bridge.pick_que_card()
                    if que:
                        method, params = que
                        r, e = await bridge.rpc_call(method, params)
                        detail = e if e else r
                        print('[auto] 缺门出牌: %s' % detail)
                    else:
                        r, e = await bridge.rpc_call('playRandomCard', [])
                        detail = e if e else r
                        print('[auto] 随机出牌: %s' % detail)
                    hand_after, _ = await bridge.rpc_call('getHandCards', [])
                    played = None
                    if hand_before and hand_after is not None:
                        diff = Counter(hand_before) - Counter(hand_after)
                        if diff:
                            played = list(diff.elements())[0]
                    _record_action("play", detail, card=played, hand=hand_after)
                    if hand_after:
                        last_hand = list(hand_after)
        await asyncio.sleep(1.0)


async def main(timeout=AUTO_TIMEOUT, out_path=None, strategy_path=None, config_path=None):
    async with websockets.serve(bridge.pc_handler, 'localhost', bridge.PC_PORT):
        async with websockets.serve(bridge.game_handler, 'localhost', bridge.GAME_PORT):
            print('========================================')
            print(' 配置驱动自动打一局服务已启动')
            print(' PC 端 CocosJsPoco 端口: %d' % bridge.PC_PORT)
            print(' 游戏端 浏览器 端口: %d' % bridge.GAME_PORT)
            if config_path:
                print(' Poco 配置: %s' % config_path)
            else:
                print(' Poco 配置: 默认(未指定配置文件)')
            print('========================================')
            await auto_play_once_with_config(timeout, strategy_path=strategy_path, config_path=config_path)
    print('[auto] 已退出')
    if out_path:
        out_dir = os.path.dirname(os.path.abspath(out_path))
        os.makedirs(out_dir, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(game_history, f, ensure_ascii=False, indent=2)
        print('[auto] 牌局历史已写入: %s' % out_path)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(
        description='配置驱动自动打一局麻将(中转 + 配置注入 + 自动打牌)')
    parser.add_argument('--timeout', type=int, default=AUTO_TIMEOUT,
                        help='全局超时秒数(默认 %d)' % AUTO_TIMEOUT)
    parser.add_argument('--out', default=None,
                        help='牌局历史 JSON 输出路径')
    parser.add_argument('--strategy', default=None,
                        help='策略配置 JSON 路径')
    parser.add_argument('--config', default=CONFIG_PATH,
                        help='Poco 配置 JSON 路径(默认同目录 poco_config.json)')
    args = parser.parse_args()
    try:
        asyncio.run(main(args.timeout, args.out, args.strategy, args.config))
    except KeyboardInterrupt:
        print('\\n[auto] 已停止')
'''


def generate_auto_play_script(config, output_dir):
    """生成 auto_play_generated.py。"""
    auto_timeout = config.get("auto_timeout", 300)
    script = AUTO_PLAY_TEMPLATE.format(auto_timeout=auto_timeout)
    script_path = os.path.join(output_dir, "auto_play_generated.py")
    with open(script_path, "w", encoding="utf-8") as f:
        f.write(script)
    return script_path


def main():
    _reconfigure_stdio()
    import argparse
    parser = argparse.ArgumentParser(
        description="分析客户端 UI 代码,生成配置驱动的 poco 打牌脚本")
    parser.add_argument("--game-id", default="10000",
                        help="玩法包 ID(默认 10000)")
    parser.add_argument("--client-res-id", default="",
                        help="客户端 bundle id（client_res_id）；缺省回落 --game-id")
    parser.add_argument("--client-dir", default=DEFAULT_CLIENT_DIR,
                        help="客户端 assets 目录(默认 xcodeDev/game/client/assets)")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR,
                        help="输出目录(默认 xtemp/test-verify-run)")
    args = parser.parse_args()

    res_id = args.client_res_id.strip() or args.game_id
    print("[gen] 游戏 ID: %s" % args.game_id)
    print("[gen] 客户端 bundle: %s" % res_id)
    print("[gen] 客户端目录: %s" % args.client_dir)
    print("[gen] 输出目录: %s" % args.output_dir)

    # 1. 扫描 UI 代码
    print("[gen] 扫描 UI 代码...")
    classified, all_findings = scan_game_package(res_id, args.client_dir)
    if all_findings:
        print("[gen] 扫描到 %d 处按钮名引用" % len(all_findings))
        # 打印提取到的非默认值
        defaults = DEFAULT_CONFIG["ui_names"]
        for key, val in classified.items():
            if val != defaults.get(key):
                print("[gen] [覆盖] %s = %s (默认: %s)" % (key, val, defaults.get(key)))
        if not any(classified.get(k) != defaults.get(k) for k in defaults):
            print("[gen] 所有按钮名与默认值一致(UI 代码未改动按钮名)")
    else:
        print("[gen] 未扫描到按钮名引用(将使用默认配置)")

    # 2. 生成配置文件
    config = generate_config(args.game_id, classified)
    os.makedirs(args.output_dir, exist_ok=True)
    config_path = os.path.join(args.output_dir, "poco_config.json")
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("[gen] 配置文件已生成: %s" % config_path)
    print("[gen] 配置内容:")
    for k, v in config["ui_names"].items():
        print("  %s = %s" % (k, v))

    # 3. 生成 Python 脚本
    script_path = generate_auto_play_script(config, args.output_dir)
    print("[gen] 脚本已生成: %s" % script_path)
    print("[gen] 使用方法: py -3 %s --timeout 300" % script_path)
    print("[gen] 完成")


if __name__ == "__main__":
    main()

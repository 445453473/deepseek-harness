"""
自动打一局麻将(auto_play_once.py)

复用 poco_bridge.py 的中转/RPC 公共逻辑,只保留"自动打一局"特有逻辑:
  - 一局结束(isGameOver)自动退出整个脚本(不回菜单)
  - 牌局历史记录(initial_hand + actions + result),退出时写 --out JSON
  - 换三张前置阶段:进桌后若 isOnHuanPai 则 sendHuan(自动选3张同花色)再正式打牌

自动打牌决策(操作选择按 strategy 配置优先级,默认 胡>杠>碰>过;出牌随机打):
  isGameOver 为真   -> 退出脚本
  isOnHuanPai 为真  -> sendHuan 换三张 + 等阶段结束(前置阶段)
  isOnDingQue 为真  -> sendDingQue 定缺 + 等阶段结束(前置阶段)
  pick_action 命中  -> 按优先级执行对应操作(hu/peng/gang/guo)
  power & PLAY      -> 二次确认无操作按钮后 playRandomCard
  power == 0        -> 等待

整体流程:
  main()
    ├─ websockets.serve(bridge.pc_handler, 5003)    PC 端连接(中转)
    ├─ websockets.serve(bridge.game_handler, 5004)    浏览器游戏端连接
    └─ auto_play_once()
          ├─ 等游戏端连接(bridge.game_conn)
          ├─ 等发牌进对局(手牌非空)
          ├─ handle_huan_phase() 换三张前置阶段(若有)
          ├─ isGameOver 为真 -> 退出
          ├─ isOnHuanPai 为真 -> sendHuan + 等阶段结束(中途进入换三张也处理)
          ├─ getPower 决策 能胡就胡 出牌随机 其他默认过
          └─ sleep 1 秒

依赖: pip install "websockets>=10"
启动顺序:
  1. 启动本脚本
  2. 浏览器预览游戏(看到 [bridge] 游戏端已连接)
  3. 进对局后自动换三张(若该玩法有) + 自动打牌,一局结束自动退出
"""

import os
import time
import json
import asyncio
import websockets
from collections import Counter

import poco_bridge as bridge

# 全局超时 5 分钟(防游戏卡死 isGameOver 不触发时无限跑)
AUTO_TIMEOUT = 300

# 牌局历史 (initial_hand + actions + result), 退出时写 --out JSON
game_history = {"initial_hand": [], "actions": [], "result": ""}
_seq = 0


def _record_action(atype, detail, card=None, hand=None):
    """记录一步牌局操作到 game_history。"""
    global _seq
    _seq += 1
    action = {
        "seq": _seq,
        "time": time.strftime("%H:%M:%S"),
        "type": atype,
        "detail": str(detail),
    }
    if card is not None:
        action["card"] = card
    if hand is not None:
        action["hand"] = list(hand)
    game_history["actions"].append(action)


async def auto_play_once(timeout=AUTO_TIMEOUT, strategy_path=None):
    """
    自动打一局牌,牌局结束(isGameOver)自动退出整个脚本。

    决策:
      - 等手牌非空(确认已发牌进对局),避免主界面/未开始时 isGameOver 拘留误判
      - 进桌后先 handle_huan_phase 处理换三张前置阶段(若有)
      - isGameOver 检测牌局结束 → 退出
      - isOnHuanPai 检测中途进入换三张阶段 → sendHuan(复盘/特殊玩法可能中途触发)
      - 操作选择(碰/杠/胡/过) → 按 strategy_path 配置的优先级执行(默认 胡>杠>碰>过)
       - 出牌(PLAY) → 先二次确认有无操作按钮(防 getPower 纯 UI 时序漏检,错把胡牌张打出)
                    → 无操作则 play_with_retry(缺门优先,否则随机):出牌后等手牌变(3s),
                      连续未生效达阈值跑兜底链(重读 power/换张/过),兜底仍失败判 stuck 退出
    strategy_path: 策略配置 json 路径,None 用内置默认优先级(胡>杠>碰>过)。
    """
    priority, _ = bridge.load_strategy(strategy_path)
    print('[auto] 等待游戏端连接...')
    start = time.time()
    while bridge.game_conn is None:
        await asyncio.sleep(0.5)
    print('[auto] 游戏端已连接,等待发牌进对局...')
    # 等手牌数稳定(连续两次读相同且非空),确认发牌完成,
    # 避免发牌中途读到少量手牌(如 4 张)误判进桌,导致换三张选不出3张同花色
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
                stuck_cnt = 0
                break
            prev_cnt = cnt
            print('[auto] 发牌中(手牌 %d 张)...' % cnt)
        await asyncio.sleep(1.0)
    # 换三张前置阶段:进桌后若该玩法有换三张(isOnHuanPai),先 sendHuan 再正式打牌
    detail = await bridge.handle_huan_phase()
    if detail:
        _record_action("huan", "换三张前置阶段: %s" % detail)
    # 定缺前置阶段:换三张后若该玩法有定缺(isOnDingQue),选数量最少花色当缺
    detail = await bridge.handle_dingque_phase()
    if detail:
        _record_action("dingque", "定缺前置阶段: %s" % detail)
    while True:
        # 全局超时保护(防 isGameOver 不触发时无限跑)
        if time.time() - start > timeout:
            game_history["result"] = "timeout"
            print('[auto] 全局超时(%d 秒),退出' % timeout)
            return
        # 优先检测牌局结束(结算数据已生成)
        over, oerr = await bridge.rpc_call('isGameOver', [])
        if not oerr and over:
            game_history["result"] = "gameover"
            print('[auto] 检测到牌局结束,退出')
            return
        # 换三张前置阶段(中途进入,如复盘/特殊玩法):sendHuan + 等阶段结束
        on_huan, _ = await bridge.rpc_call('isOnHuanPai', [])
        if on_huan:
            detail = await bridge.handle_huan_phase()
            if detail:
                _record_action("huan", "换三张前置阶段(中途): %s" % detail)
            # 换牌后手牌变化,刷新 last_hand 基准,避免摸牌 diff 误判
            cur_hand, _ = await bridge.rpc_call('getHandCards', [])
            if cur_hand:
                last_hand = list(cur_hand)
            await asyncio.sleep(1.0)
            continue
        # 定缺前置阶段(中途进入,如复盘/特殊玩法):sendDingQue + 等阶段结束
        on_dq, _ = await bridge.rpc_call('isOnDingQue', [])
        if on_dq:
            detail = await bridge.handle_dingque_phase()
            if detail:
                _record_action("dingque", "定缺前置阶段(中途): %s" % detail)
            await asyncio.sleep(1.0)
            continue
        # 摸牌监控: 手牌数增加说明摸了一张
        cur_hand, _ = await bridge.rpc_call('getHandCards', [])
        if cur_hand and len(cur_hand) > len(last_hand):
            mo_diff = Counter(cur_hand) - Counter(last_hand)
            if mo_diff:
                mo_card = list(mo_diff.elements())[0]
                _record_action("mo", "摸牌", card=mo_card, hand=cur_hand)
                print('[auto] 摸牌: %s' % mo_card)
        if cur_hand:
            last_hand = list(cur_hand)
        # 按操作权限位 + 策略优先级决策
        power, perr = await bridge.rpc_call('getPower', [])
        if perr:
            print('[auto] 读权限失败: %s' % perr)
        else:
            act = bridge.pick_action(power, priority)
            if act == 'hu':
                # 能胡就胡;sendHu 后等结算,避免胡后冗余出牌
                _record_action("hu", "能胡,点胡", hand=last_hand)
                if await bridge.send_hu_and_wait():
                    game_history["result"] = "hu"
                    print('[auto] 胡牌结算,退出')
                    return
            elif act is not None:
                # 碰/杠/过等操作选择,按策略优先级命中
                r, e = await bridge.send_action(act)
                _record_action(act, "操作%s" % act, hand=last_hand)
            elif power & bridge.POWER_PLAY:
                # 二次确认有无操作按钮(防 getPower 纯 UI 时序漏检,错把胡牌张打出)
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
                    # 出牌:缺门优先(血流必须打缺门),否则随机;play_with_retry 封装
                    # 手牌不变计数 + 单次 3s 超时 + 兜底动作链(重读 power/换张/过)
                    async def _pick():
                        que = await bridge.pick_que_card()
                        if que:
                            return que
                        return 'playRandomCard', []
                    stuck_cnt, pr = await bridge.play_with_retry(_pick, stuck_cnt)
                    _record_action("play", pr['detail'], card=pr.get('played'),
                                   hand=pr.get('hand_after'))
                    if pr.get('hand_after'):
                        last_hand = list(pr['hand_after'])
                    if pr['stuck']:
                        game_history["result"] = "stuck"
                        print('[auto] 卡死退出,手牌: %s' % pr.get('hand_after'))
                        return
            # power == 0:无操作权(别人回合或未开始),等待
        await asyncio.sleep(1.0)


async def main(timeout=AUTO_TIMEOUT, out_path=None, strategy_path=None):
    async with websockets.serve(bridge.pc_handler, 'localhost', bridge.PC_PORT):
        async with websockets.serve(bridge.game_handler, 'localhost', bridge.GAME_PORT):
            print('========================================')
            print(' 自动打一局服务已启动')
            print(' PC 端 CocosJsPoco 端口: %d' % bridge.PC_PORT)
            print(' 游戏端 浏览器 端口: %d' % bridge.GAME_PORT)
            print(' 顺序 先跑本脚本 浏览器预览 进对局后自动打牌 一局结束或超时退出')
            print('========================================')
            # 中转服务在后台 serve,前台跑自动打牌(一局结束或超时即退出)
            await auto_play_once(timeout, strategy_path=strategy_path)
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
        description='自动打一局麻将(中转 + 自动打牌,一局结束或超时退出)')
    parser.add_argument('--timeout', type=int, default=AUTO_TIMEOUT,
                        help='全局超时秒数(默认 %d,即 5 分钟)' % AUTO_TIMEOUT)
    parser.add_argument('--out', default=None,
                        help='牌局历史 JSON 输出路径(不传则不写文件)')
    parser.add_argument('--strategy', default=None,
                        help='策略配置 JSON 路径(定义操作优先级,不传用内置默认 胡>杠>碰>过)')
    args = parser.parse_args()
    try:
        asyncio.run(main(args.timeout, args.out, args.strategy))
    except KeyboardInterrupt:
        print('\n[auto] 已停止')

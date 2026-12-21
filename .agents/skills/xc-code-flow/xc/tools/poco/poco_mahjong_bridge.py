"""
Poco 麻将中转 + 交互控制(poco_mahjong_bridge.py)

复用 poco_bridge.py 的中转/RPC 公共逻辑,只保留"交互版"特有逻辑:
  - 命令行交互(1 随机打牌 / 2 获取手牌 / 3 自动打牌 / 4 做牌剧本 / q 停止退出)
  - 做牌剧本(load_specf/post_specf/specf_state/suit_of)
  - 自动打牌循环 auto_play_loop(keep_suit 守牌 + 胡牌优先 + 死循环防护 + 可中断)

自动打牌决策(操作选择按 strategy 配置优先级,默认 胡>杠>碰>过;出牌守牌):
  isGameOver 为真   -> 退出自动模式,重新显示菜单(结算数据已生成)
  isOnHuanPai 为真  -> sendHuan 换三张 + 等阶段结束(前置阶段,四川麻将等玩法)
  isOnDingQue 为真  -> sendDingQue 定缺 + 等阶段结束(前置阶段)
  pick_action 命中  -> 按优先级执行对应操作(hu/peng/gang/guo)
  power & PLAY      -> pick_play_card 守牌出牌(plays > keep_suit > 随机)
  power == 0        -> 等待          无操作权,别人回合或未开始

  牌局结束判定用 isGameOver(游戏端 GameData.getBoxResult 非 null),
  结算时写入、准备下一局时清空,比手牌是否为空可靠。
  换三张阶段判定用 isOnHuanPai(游戏端 KW_BTN_HSZ visible),
  四川麻将等玩法进桌后、正式打牌前下发 huanStart 触发。

整体流程:
  main()
    ├─ websockets.serve(bridge.pc_handler, 5003)     PC 端连接(原 bridge 功能)
    ├─ websockets.serve(bridge.game_handler, 5004)   浏览器游戏端连接
    │     ├─ 响应 id 在 pending 中 -> 拦截交给交互方
    │     └─ 其余消息 -> 转发给 PC 端
    └─ interact()                              命令行循环
          ├─ 1 -> rpc_call(playRandomCard)
          ├─ 2 -> rpc_call(getHandCards)
          ├─ 3 -> 启动 auto_play_loop 后台任务
          │     ├─ isGameOver 为真 -> 退出自动并 print_menu 回到菜单
          │     ├─ isOnHuanPai 为真 -> handle_huan_phase 换三张前置
          │     ├─ getPower 决策 能胡就胡 轮到出牌 守牌出牌 其他默认过
          │     └─ 可中断 sleep 1 秒(检查停止事件)
          └─ q -> 停止 auto_play_loop;未运行则退出交互

端口约定:
  5003 - PC 端 CocosJsPoco 连接(与 Poco 默认端口一致)
  5004 - 浏览器游戏端连接(Poco.ts Web 客户端模式默认连 ws://localhost:5004)

依赖: pip install "websockets>=10"
启动顺序:
  1. 启动本脚本
  2. 浏览器预览游戏(看到 [Poco] 已连接中转)
  3. 进对局后输入 3 开启自动打牌,或 1/2 手动操作;输入 q 停止自动
"""

import json
import asyncio
import urllib.request
from collections import Counter

import poco_bridge as bridge

# 自动打牌后台任务与停止事件
auto_task = None
auto_stop = None

# 做牌剧本(选项 4 加载;auto_play 按 keep_suit/plays 选牌,不依赖玩法包代码)
MOCK_HOST = "127.0.0.1"
MOCK_PORT = 4105
specf_state = {
    'loaded': False, 'name': '', 'hands': [], 'keep_suit': None,
    'takes': [], 'plays': [], 'play_idx': 0, 'prev_hand': [],
}
SUIT_MAP = {1: '万', 2: '条', 3: '筒'}


def suit_of(mah):
    """牌值 → 花色名(17//16=1万, 33//16=2条, 49//16=3筒)"""
    return SUIT_MAP.get(mah // 16)


def load_specf(path):
    cfg = json.load(open(path, encoding='utf-8'))
    specf_state.update(
        loaded=True, name=cfg.get('name', ''), hands=cfg.get('hands', []),
        keep_suit=cfg.get('keep_suit'), takes=cfg.get('takes', []),
        plays=cfg.get('plays', []), play_idx=0, prev_hand=list(cfg.get('hands', [])),
    )


def post_specf(script):
    """把剧本 POST 给 mock 的 /specf,由 mock 拦截 807 自动做牌"""
    data = json.dumps({'hands': script['hands'], 'takes': script['takes']}).encode()
    req = urllib.request.Request(
        f'http://{MOCK_HOST}:{MOCK_PORT}/specf',
        data=data, headers={'Content-Type': 'application/json'})
    return urllib.request.urlopen(req, timeout=5).read().decode()


def print_menu():
    """打印交互菜单选项。"""
    print('========================================')
    print(' 交互命令:')
    print('   1  随机打一张牌')
    print('   2  获取当前手牌牌局')
    print('   3  自动打牌(默认 胡>杠>碰>过;可 3 strategy/xx.json 指定优先级)')
    print('   4  读 JSON 做牌(清一色等) 下发 mock')
    print('   q  停止自动打牌 / 退出')
    print('========================================')


async def pick_play_card():
    """PLAY 权限时选要打的牌,返回 (rpc_method, params)。
    优先级: 缺门(必须打缺门) > plays(剧本固定序列) > keep_suit(守牌) > 随机。

    缺门优先: 血流"必须打缺门"规则,手牌有缺门花色牌时必须先打缺门,高于剧本/守牌/随机。
      getQueSuit 返回 0(未定缺/非川麻/定缺未提交)或手牌无缺门牌时跳过,走后续逻辑。
    keep_suit: 打非目标花色(清一色保万子打条筒);全目标花色时打刚摸的那张维持听牌。
    """
    # 缺门优先(血流必须打缺门):有缺门花色牌时必须先打,高于剧本/守牌/随机
    que = await bridge.pick_que_card()
    if que:
        return que
    st = specf_state
    if st['plays'] and st['play_idx'] < len(st['plays']):
        m = st['plays'][st['play_idx']]
        st['play_idx'] += 1
        return 'playCard', [m]
    if st['keep_suit']:
        hand, err = await bridge.rpc_call('getHandCards', [])
        if not err and hand:
            alien = [m for m in hand if suit_of(m) != st['keep_suit']]
            if alien:
                m = alien[0]
                new = Counter(hand); new[m] -= 1
                st['prev_hand'] = list(new.elements())
                return 'playCard', [m]
            diff = Counter(hand) - Counter(st['prev_hand'])
            if diff:
                m = next(iter(diff))
                new = Counter(hand); new[m] -= 1
                st['prev_hand'] = list(new.elements())
                return 'playCard', [m]
            return 'playCard', [hand[-1]]
    return 'playRandomCard', []


async def auto_play_loop(stop_event, strategy_path=None):
    """
    自动打牌后台循环(keep_suit 守牌 + 策略优先级 + 健壮性):
      - isGameOver 检测牌局结束 → 退出回菜单
      - isOnHuanPai 检测换三张前置阶段 → handle_huan_phase(在 getPower 前拦截,
        否则 getPower 会误判 PLAY 打乱换三张选牌)
      - 操作选择(碰/杠/胡/过) → 按 strategy_path 配置优先级执行(默认 胡>杠>碰>过)
       - 出牌(PLAY) → 先二次确认有无操作按钮(防 getPower 纯 UI 时序漏检,错把胡牌张打出)
                      → play_with_retry(pick_play_card):出牌后等手牌变(3s),
                        连续未生效达阈值跑兜底链(重读 power/换张/过),兜底仍失败判 stuck 退出
    strategy_path: 策略配置 json 路径,None 用内置默认优先级(胡>杠>碰>过)。
    """
    priority, _ = bridge.load_strategy(strategy_path)
    print('[auto] 自动打牌已开启(操作优先级 %s),输入 q 停止' % priority)
    stuck_cnt = 0
    while not stop_event.is_set():
        # 优先检测牌局结束(结算数据已生成)
        over, oerr = await bridge.rpc_call('isGameOver', [])
        if not oerr and over:
            print('[auto] 检测到牌局结束,已退出自动打牌,回到菜单')
            print_menu()
            return
        # 换三张前置阶段:四川麻将等玩法进桌后、正式打牌前下发 huanStart,
        # 此时 getPower 会误判为 PLAY(换牌按钮组下 KW_BTN_Hu/Guo 等不可见),
        # 必须在 getPower 决策前拦截处理,否则会误出牌打乱换三张选牌
        on_huan, _ = await bridge.rpc_call('isOnHuanPai', [])
        if on_huan:
            await bridge.handle_huan_phase(stop_event)
            # 换牌后手牌变化,跳过本轮 getPower,等下轮重新读手牌/权限
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass
            continue
        # 定缺前置阶段:四川麻将换三张后、正式打牌前下发 DingQueStart,
        # 此时 getPower 同样会误判为 PLAY(定缺按钮组下 KW_BTN_Hu/Guo 不可见),
        # 必须在 getPower 决策前拦截处理,否则会误出牌
        on_dq, _ = await bridge.rpc_call('isOnDingQue', [])
        if on_dq:
            await bridge.handle_dingque_phase(stop_event)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass
            continue
        # 按操作权限位 + 策略优先级决策
        power, perr = await bridge.rpc_call('getPower', [])
        if perr:
            print('[auto] 读权限失败: %s' % perr)
        else:
            act = bridge.pick_action(power, priority)
            if act == 'hu':
                # 能胡就胡;sendHu 后等结算,避免胡后冗余出牌
                if await bridge.send_hu_and_wait(stop_event):
                    print('[auto] 胡牌结算,退出')
                    print_menu()
                    return
            elif act is not None:
                # 碰/杠/过等操作选择,按策略优先级命中
                r, e = await bridge.send_action(act, stop_event)
            elif power & bridge.POWER_PLAY:
                # 二次确认有无操作按钮(防 getPower 纯 UI 时序漏检,错把胡牌张打出)
                power2, _ = await bridge.rpc_call('getPower', [])
                act2 = bridge.pick_action(power2, priority)
                if act2:
                    if act2 == 'hu':
                        if await bridge.send_hu_and_wait(stop_event):
                            print('[auto] 二次确认胡牌结算,退出')
                            print_menu()
                            return
                    else:
                        r, e = await bridge.send_action(act2, stop_event)
                else:
                    stuck_cnt, pr = await bridge.play_with_retry(
                        pick_play_card, stuck_cnt, stop_event)
                    print('[auto] 出牌: %s' % pr['detail'])
                    if pr['stuck']:
                        print('[auto] 卡死判定,退出自动打牌')
                        print_menu()
                        return
            # power == 0:无操作权(别人回合或未开始),等待
        # 可中断的 1 秒等待(stop_event.wait 立即返回则提前退出)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=1.0)
        except asyncio.TimeoutError:
            pass
    print('[auto] 自动打牌已停止')


async def interact():
    """命令行交互循环:读输入,分发到对应 RPC 或后台任务。input 放线程池避免阻塞事件循环。

    无 stdin(被 detached/后台启动)时 input 抛 EOFError,此处捕获后保持中转服务常驻、
    仅禁用交互菜单,使本脚本可被打包脚本等后台拉起。
    """
    global auto_task, auto_stop
    loop = asyncio.get_running_loop()
    print_menu()
    while True:
        try:
            cmd = await loop.run_in_executor(None, input, '> ')
        except EOFError:
            print('[bridge] 无 stdin(后台模式),交互菜单禁用,仅保持中转服务。Ctrl+C 退出。')
            await asyncio.Event().wait()
        cmd = cmd.strip()
        if cmd == '1':
            result, err = await bridge.rpc_call('playRandomCard', [])
            print('[mahjong] 随机打牌结果: %s' % (err or result))
        elif cmd == '2':
            result, err = await bridge.rpc_call('getHandCards', [])
            print('[mahjong] 当前手牌: %s' % (err or result))
        elif cmd == '3' or cmd.startswith('3 '):
            if auto_task is not None and not auto_task.done():
                print('[mahjong] 自动打牌已在运行,输入 q 停止')
            elif bridge.game_conn is None:
                print('[mahjong] 游戏端未连接,无法开启自动打牌')
            else:
                strat = cmd.split(maxsplit=1)[1] if ' ' in cmd else None
                auto_stop = asyncio.Event()
                auto_task = asyncio.create_task(auto_play_loop(auto_stop, strategy_path=strat))
        elif cmd == '4':
            path = cmd.split(maxsplit=1)[1] if ' ' in cmd else 'paixing/qingyise.json'
            try:
                load_specf(path)
                post_specf(specf_state)
            except Exception as ex:
                print('[mahjong] 选项4失败: %s' % ex)
                continue
            print('[mahjong] 剧本(%s)已下发 mock keep_suit=%s;进桌后自动做牌'
                  % (specf_state['name'], specf_state['keep_suit']))
        elif cmd == 'q':
            if auto_task is not None and not auto_task.done():
                auto_stop.set()
                await auto_task
                auto_task = None
                auto_stop = None
                print('[mahjong] 已停止自动打牌(交互继续,再输入 q 退出)')
            else:
                print('[mahjong] 已退出交互')
                break
        else:
            print('[mahjong] 未知命令: %s(1=随机打牌 2=获取牌局 3=自动打牌 q=停止/退出)' % cmd)


async def main():
    import websockets
    async with websockets.serve(bridge.pc_handler, 'localhost', bridge.PC_PORT):
        async with websockets.serve(bridge.game_handler, 'localhost', bridge.GAME_PORT):
            print('========================================')
            print(' Poco 麻将中转 + 交互服务已启动')
            print(' PC 端 CocosJsPoco 端口: %d' % bridge.PC_PORT)
            print(' 游戏端 浏览器 端口: %d' % bridge.GAME_PORT)
            print(' 顺序 先跑本脚本 浏览器预览 进对局后输入命令')
            print('========================================')
            # 中转服务在后台 serve,前台跑交互循环
            await interact()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print('\n[bridge] 已停止')

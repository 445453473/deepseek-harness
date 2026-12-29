"""
run_specf.py 一键做牌 + 自动守牌到胡（独立运行，不依赖 bridge 交互）。

流程: 读 JSON → POST mock 做牌 → 启动 Poco 中转 → 等 Cocos 进桌 → 自动 keep_suit 守牌 → 胡牌退出。

用法:
    python run_specf.py <做牌配置json> [策略配置json]
    python run_specf.py paixing/qingyise.json
    python run_specf.py paixing/qingyise.json strategy/baohu.json

前提:
    1. logic-host 开 is_open_preset=1, mock-server 在跑(LOGIC_MODE=real)
    2. Cocos 预览 ?env=-1 + localDevGame.enterBloodWar() 进桌
    3. 不要与 poco_mahjong_bridge.py 同时运行(端口 5003/5004 冲突)
中转/RPC 逻辑复用 poco_bridge.py,specf/auto_play_loop 复用 poco_mahjong_bridge.py。
"""

import sys
import time
import asyncio
import websockets
import poco_bridge as bridge
import poco_mahjong_bridge as br

# Windows 控制台默认 GBK，强制 UTF-8 输出避免中文乱码
sys.stdout.reconfigure(encoding='utf-8')


async def wait_game_conn(timeout=300):
    """等 Cocos 经中转连上(浏览器预览后)，最多等 timeout 秒"""
    start = time.time()
    while bridge.game_conn is None:
        if time.time() - start > timeout:
            return False
        await asyncio.sleep(0.5)
    return True


async def wait_in_game(timeout=300):
    """等 Cocos 进桌(isGameOver False 且有手牌);未进桌前 auto_play 会误判结束"""
    start = time.time()
    while time.time() - start < timeout:
        if bridge.game_conn is None:
            await asyncio.sleep(0.5)
            continue
        over, _ = await bridge.rpc_call('isGameOver', [])
        hand, _ = await bridge.rpc_call('getHandCards', [])
        if over is False and hand:
            return True
        await asyncio.sleep(1)
    return False


async def run(json_path, strategy_path=None):
    # 1. 读剧本 + POST mock 做牌
    br.load_specf(json_path)
    st = br.specf_state
    print('[run_specf] 剧本: %s (hands=%d keep_suit=%s takes=%d)'
          % (st['name'], len(st['hands']), st['keep_suit'], len(st['takes'])))
    try:
        br.post_specf(st)
    except Exception as e:
        print('[run_specf] POST mock 失败: %s (确认 mock-server 在跑)' % e)
        return 1
    print('[run_specf] 做牌剧本已下发 mock')

    # 2. 启动 Poco 中转(复用 poco_bridge 的 pc_handler/game_handler)
    print('[run_specf] 启动 Poco 中转 PC=%d GAME=%d' % (bridge.PC_PORT, bridge.GAME_PORT))
    print('[run_specf] >>> 请 Cocos 预览进桌: 浏览器 ?env=-1 → 登录 → 控制台 localDevGame.enterBloodWar()')
    try:
        async with websockets.serve(bridge.pc_handler, 'localhost', bridge.PC_PORT):
            async with websockets.serve(bridge.game_handler, 'localhost', bridge.GAME_PORT):
                # 3. 等 Cocos 连上
                if not await wait_game_conn(300):
                    print('[run_specf] 等待 Cocos 连接超时(5 分钟),退出')
                    return 1
                print('[run_specf] Cocos 已连接,等待进桌(控制台 localDevGame.enterBloodWar)...')
                # 4. 等进桌(isGameOver False 且有手牌);未进桌前 auto_play 会误判结束
                if not await wait_in_game(300):
                    print('[run_specf] 等待进桌超时(5 分钟),退出')
                    return 1
                print('[run_specf] 已进桌,自动守牌(keep_suit=%s)...' % st['keep_suit'])
                # 5. auto_play 到胡/结束(auto_play_loop 检测 isGameOver 自动退出)
                stop = asyncio.Event()
                await br.auto_play_loop(stop, strategy_path=strategy_path)
                print('[run_specf] 牌局结束,退出')
    except OSError as e:
        print('[run_specf] 启动中转失败: %s' % e)
        print('[run_specf] 端口 %d/%d 被占用,请先关闭 poco_mahjong_bridge.py(或上一次 run_specf) 再试'
              % (bridge.PC_PORT, bridge.GAME_PORT))
        return 1
    return 0


def main(argv):
    if len(argv) < 2:
        print('用法: python run_specf.py <做牌配置json> [策略配置json]')
        print('例如: python run_specf.py paixing/qingyise.json')
        print('      python run_specf.py paixing/qingyise.json strategy/baohu.json')
        return 1
    json_path = argv[1]
    strategy_path = argv[2] if len(argv) >= 3 else None
    try:
        return asyncio.run(run(json_path, strategy_path))
    except KeyboardInterrupt:
        print('\n[run_specf] 已中断')
        return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))

"""
Poco 麻将中转 + 交互控制(poco_mahjong_bridge.py)

在 poco_web_bridge.py 双向中转功能的基础上,增加命令行交互:
  输入 1: 触发随机打一张牌(RPC playRandomCard)
  输入 2: 获取当前手牌牌局(RPC getHandCards)
  输入 3: 自动打牌(后台循环,按操作权限位决策,覆盖碰过等操作选择)
  输入 q: 停止自动打牌;自动未运行时则退出交互

自动打牌决策:
  isGameOver 为真   -> 退出自动模式,重新显示菜单(结算数据已生成)
  power & HU        -> sendHu        能胡就胡(最高优先)
  power & PLAY      -> playRandomCard 轮到自己出牌,随机打一张
  power != 0        -> sendPass      其他操作选择(碰杠吃听过)默认过,让游戏继续
  power == 0        -> 等待          无操作权,别人回合或未开始

  牌局结束判定用 isGameOver(游戏端 GameData.getBoxResult 非 null),
  结算时写入、准备下一局时清空,比手牌是否为空可靠。

整体流程:
  main()
    ├─ websockets.serve(pc_handler, 5003)     PC 端连接(原 bridge 功能)
    ├─ websockets.serve(game_handler, 5004)   浏览器游戏端连接
    │     ├─ 响应 id 在 pending 中 -> 拦截交给交互方
    │     └─ 其余消息 -> 转发给 PC 端
    └─ interact()                              命令行循环
          ├─ 1 -> rpc_call(playRandomCard)
          ├─ 2 -> rpc_call(getHandCards)
          ├─ 3 -> 启动 auto_play_loop 后台任务
          │     ├─ isGameOver 为真 -> 退出自动并 print_menu 回到菜单
          │     ├─ getPower 决策 能胡就胡 轮到出牌 其他默认过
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

import sys
import json
import asyncio
import websockets

# 让 print 即时输出,避免后台/重定向运行时块缓冲导致看不到日志
sys.stdout.reconfigure(line_buffering=True)

PC_PORT = 5003      # PC 端 CocosJsPoco 连接端口(与原 bridge 一致)
GAME_PORT = 5004    # 浏览器游戏端连接端口

# 当前两端连接(中转一次只转发一对连接)
pc_conn = None
game_conn = None

# 本进程交互发出的 RPC 请求:等待响应的 Future。key = req id(字符串,避免和 PC 端数字 id 冲突)
pending = {}
_req_id = 0

# 自动打牌后台任务与停止事件
auto_task = None
auto_stop = None

# 操作权限位常量(与游戏端 BoxMahDefine.PowerType 对齐)
POWER_PLAY = 0x0004   # 出
POWER_HU = 0x0020     # 和


async def pc_handler(ws):
    """处理 PC 端连接:把 PC 发来的 RPC 请求转发给游戏端。"""
    global pc_conn
    pc_conn = ws
    print('[bridge] PC 端已连接: %s' % (ws.remote_address,))
    try:
        async for msg in ws:
            if game_conn is not None:
                await game_conn.send(msg)
    finally:
        print('[bridge] PC 端断开')
        pc_conn = None


async def game_handler(ws):
    """处理游戏端连接:响应先按 id 拦截交互结果,其余转发给 PC 端。"""
    global game_conn
    game_conn = ws
    print('[bridge] 游戏端已连接: %s' % (ws.remote_address,))
    try:
        async for msg in ws:
            try:
                resp = json.loads(msg)
                rid = resp.get('id')
                # 本进程交互的响应:交给等待方,不转发给 PC 端
                if rid is not None and rid in pending:
                    fut = pending.pop(rid)
                    if not fut.done():
                        fut.set_result(resp)
                    continue
            except Exception:
                pass
            # 其余消息原样转发给 PC 端(保持原 bridge 功能)
            if pc_conn is not None:
                await pc_conn.send(msg)
    finally:
        print('[bridge] 游戏端断开')
        game_conn = None


async def rpc_call(method, params):
    """
    经 game_conn 发一次 JSON-RPC,返回 (result, error)。
    用字符串 id(bridge-N)避免和 PC 端数字 id 冲突,响应在 game_handler 拦截。
    游戏端未连接或超时时返回错误。
    """
    global _req_id
    if game_conn is None:
        return None, '游戏端未连接,请先在浏览器预览游戏'
    _req_id += 1
    rid = 'bridge-%d' % _req_id
    req = {'id': rid, 'jsonrpc': '2.0', 'method': method, 'params': params}
    fut = asyncio.get_running_loop().create_future()
    pending[rid] = fut
    await game_conn.send(json.dumps(req))
    try:
        resp = await asyncio.wait_for(fut, timeout=10)
    except asyncio.TimeoutError:
        pending.pop(rid, None)
        return None, 'RPC 超时(10s),游戏端可能未处理该方法'
    return resp.get('result'), resp.get('error')


def print_menu():
    """打印交互菜单选项。"""
    print('========================================')
    print(' 交互命令:')
    print('   1  随机打一张牌')
    print('   2  获取当前手牌牌局')
    print('   3  自动打牌(能胡就胡,轮到自己随机打,其他默认过)')
    print('   q  停止自动打牌 / 退出')
    print('========================================')


async def auto_play_loop(stop_event):
    """
    自动打牌后台循环:
      - 优先用 isGameOver(游戏端 getBoxResult 非 null)检测牌局结束,结束即退出回菜单
      - 按 getPower 的操作权限位决策:
          能胡(HU) -> sendHu;轮到出牌(PLAY) -> 随机打;其他操作选择 -> 默认过
      - 每轮可中断等待 1 秒,stop_event 被设置后退出
    """
    print('[auto] 自动打牌已开启,输入 q 停止')
    while not stop_event.is_set():
        # 优先检测牌局结束(结算数据已生成)
        over, oerr = await rpc_call('isGameOver', [])
        if not oerr and over:
            print('[auto] 检测到牌局结束,已退出自动打牌,回到菜单')
            print_menu()
            return
        # 按操作权限位决策
        power, perr = await rpc_call('getPower', [])
        if perr:
            print('[auto] 读权限失败: %s' % perr)
        elif power & POWER_HU:
            r, e = await rpc_call('sendHu', [])
            print('[auto] 能胡,胡: %s' % (e if e else r))
        elif power & POWER_PLAY:
            r, e = await rpc_call('playRandomCard', [])
            print('[auto] %s' % (e if e else r))
        elif power != 0:
            # 其他操作选择(碰/杠/吃/听/过),默认过让游戏继续推进
            r, e = await rpc_call('sendPass', [])
            print('[auto] 操作选择默认过: %s' % (e if e else r))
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
            result, err = await rpc_call('playRandomCard', [])
            print('[mahjong] 随机打牌结果: %s' % (err or result))
        elif cmd == '2':
            result, err = await rpc_call('getHandCards', [])
            print('[mahjong] 当前手牌: %s' % (err or result))
        elif cmd == '3':
            if auto_task is not None and not auto_task.done():
                print('[mahjong] 自动打牌已在运行,输入 q 停止')
            elif game_conn is None:
                print('[mahjong] 游戏端未连接,无法开启自动打牌')
            else:
                auto_stop = asyncio.Event()
                auto_task = asyncio.create_task(auto_play_loop(auto_stop))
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
    async with websockets.serve(pc_handler, 'localhost', PC_PORT):
        async with websockets.serve(game_handler, 'localhost', GAME_PORT):
            print('========================================')
            print(' Poco 麻将中转 + 交互服务已启动')
            print(' PC 端 CocosJsPoco 端口: %d' % PC_PORT)
            print(' 游戏端 浏览器 端口: %d' % GAME_PORT)
            print(' 顺序 先跑本脚本 浏览器预览 进对局后输入命令')
            print('========================================')
            # 中转服务在后台 serve,前台跑交互循环
            await interact()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print('\n[bridge] 已停止')

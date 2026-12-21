"""
Poco 麻将中转 + RPC 公共基础(poco_bridge.py)

从 poco_mahjong_bridge.py / auto_play_once.py 提取的公共逻辑,供两者及 run_specf 复用:
  - 中转服务:pc_handler(转发 PC→游戏端) / game_handler(拦截本进程 RPC 响应,其余转发 PC)
  - RPC:rpc_call(method, params) 经 game_conn 发 JSON-RPC,返回 (result, error)
  - 权限位常量:POWER_PLAY / POWER_HU / POWER_PONG / POWER_KONG / POWER_CANCEL_S(与游戏端 BoxMahDefine.PowerType 对齐)
  - 策略配置:load_strategy(path) 读 json 配置操作优先级,pick_action(power, priority) 按优先级选操作
  - send_action(act) 按操作名发对应 RPC(hu/peng/gang/guo)
  - send_hu_and_wait(stop_event=None) 点胡 + 等结算
  - handle_huan_phase(stop_event=None, timeout=20) 换三张前置阶段

端口约定:
  5003 - PC 端 CocosJsPoco 连接(与 Poco 默认端口一致)
  5004 - 浏览器游戏端连接(Poco.ts Web 客户端模式默认连 ws://localhost:5004)

全局连接状态(pc_conn/game_conn/pending/_req_id)在本模块,调用方用
  import poco_bridge as bridge
  bridge.game_conn / bridge.rpc_call(...)
属性方式访问,避免 `from poco_bridge import game_conn` 在重新赋值后引用失效
(pc_handler/game_handler 里会 game_conn = ws 重新绑定)。

依赖: pip install "websockets>=10"
"""

import sys
import time
import json
import asyncio
import websockets
from collections import Counter

# 让 print 即时输出,避免后台/重定向运行时块缓冲导致看不到日志
sys.stdout.reconfigure(line_buffering=True)

PC_PORT = 5003      # PC 端 CocosJsPoco 连接端口(与原 bridge 一致)
GAME_PORT = 5004    # 浏览器游戏端连接端口

# 当前两端连接(中转一次只转发一对连接)
pc_conn = None
game_conn = None

# 本进程发出的 RPC 请求:等待响应的 Future。key = req id(字符串,避免和 PC 端数字 id 冲突)
pending = {}
_req_id = 0

# 操作权限位常量(与游戏端 BoxMahDefine/MahDefine.PowerType 对齐)
POWER_PLAY = 0x0004      # 出
POWER_CHOW = 0x0008      # 吃(四川麻将无,10001/10002 等玩法有)
POWER_PONG = 0x0010      # 碰
POWER_HU = 0x0020        # 和
POWER_KONG = 0x0040      # 杠
POWER_CANCEL_S = 0x0002  # 过

# 卡死检测阈值
PLAY_WAIT_TIMEOUT = 3      # 单次出牌后等手牌变化秒数(比 rpc_call 10s 更贴合"牌真打出"语义)
STUCK_FAIL_THRESHOLD = 3   # 连续出牌未生效次数,达此值启动兜底
FALLBACK_FAIL_LIMIT = 2    # 兜底动作连续失败次数,达此值判定真卡死

# 操作名 -> (权限位, RPC 方法名) 映射
# chi 需对应玩法有 KW_BTN_Chi 按钮才生效(四川麻将无吃按钮,chi 永不命中)
ACTION_MAP = {
    'hu':   (POWER_HU,       'sendHu'),
    'gang': (POWER_KONG,     'sendGang'),
    'peng': (POWER_PONG,     'sendPeng'),
    'chi':  (POWER_CHOW,     'sendChi'),
    'guo':  (POWER_CANCEL_S, 'sendPass'),
}

# 默认操作优先级(从高到低):胡 > 杠 > 碰 > 过
DEFAULT_ACTION_PRIORITY = ['hu', 'gang', 'peng', 'guo']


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


async def send_hu_and_wait(stop_event=None):
    """sendHu 后等 isGameOver(胡牌结算),期间不 PLAY,避免胡后冗余出牌。
    stop_event 非 None 时可中断等待(交互式自动打牌停止时用)。
    返回 True 表示检测到牌局结束(应退出)。"""
    r, e = await rpc_call('sendHu', [])
    print('[auto] 能胡,胡: %s' % (e if e else r))
    for _ in range(10):  # 最多等 5 秒(0.5s * 10)
        if stop_event is not None and stop_event.is_set():
            return False
        await asyncio.sleep(0.5)
        over, _ = await rpc_call('isGameOver', [])
        if over:
            return True
    return False


async def handle_huan_phase(stop_event=None, timeout=20):
    """换三张前置阶段:检测 isOnHuanPai,是则 sendHuan(自动选3张同花色)并等阶段结束。

    四川麻将等玩法进桌后、正式打牌前,服务端下发 huanStart 进入换三张阶段:
      - UI 显示 KW_BTN_HSZ(换三张确认按钮),isOnHuanPai 返回 True
      - 本函数调用 sendHuan(不传 cards,由游戏端自动选3张同花色或用服务端推荐牌)
      - sendHuan 内部按间隔 touchChild 提起3张 + simulateFguiClick("KW_BTN_HSZ") 确认
      - 之后等服务端 huanEnd,isOnHuanPai 返回 False,阶段结束

    stop_event 非 None 时可在等待阶段结束期间被中断(交互式自动打牌停止时用)。

    返回值:
      None  - 非换三张阶段(isOnHuanPai False 或检测失败),调用方无需记录
      str   - sendHuan 的结果 detail(成功或失败描述),调用方可记录到牌局历史
    """
    on_huan, herr = await rpc_call('isOnHuanPai', [])
    if herr:
        print('[auto] isOnHuanPai 检测失败: %s(若提示 No such rpc method,说明游戏端未加载新代码,请重新预览刷新)' % herr)
        return None
    if not on_huan:
        print('[auto] 当前非换三张阶段(isOnHuanPai=False),跳过换三张前置(确认该玩法是否有换三张)')
        return None

    r, e = await rpc_call('sendHuan', [])
    detail = e if e else r
    print('[auto] 换三张: %s' % detail)

    # 等换三张阶段结束(isOnHuanPai 转 False),最多 timeout 秒,可被 stop_event 中断
    start = time.time()
    while time.time() - start < timeout:
        if stop_event is not None and stop_event.is_set():
            return detail
        await asyncio.sleep(0.5)
        on_huan, _ = await rpc_call('isOnHuanPai', [])
        if not on_huan:
            print('[auto] 换三张阶段已结束(耗时 %.1fs)' % (time.time() - start))
            return detail
    print('[auto] 换三张阶段等待超时(%ds),继续后续流程' % timeout)
    return detail


async def handle_dingque_phase(stop_event=None, timeout=20):
    """定缺前置阶段:检测 isOnDingQue,是则 sendDingQue(自动选数量最少花色)并等阶段结束。

    四川麻将等玩法换三张后、正式打牌前,服务端下发 DingQueStart 进入定缺阶段:
      - UI 显示 KW_BTN_Wan/Tiao/Tong(万条筒选择按钮),isOnDingQue 返回 True
      - 本函数调用 sendDingQue(不传 suit,由游戏端自动选手牌中数量最少的花色当缺)
      - sendDingQue 内部 simulateFguiClick 点对应按钮 -> sendDingQue 协议
      - 之后等服务端 DingQueEnd,isOnDingQue 返回 False,阶段结束

    定缺后该花色必须全部打完,故选数量最少的花色(易打完,且<7张不触发确认弹窗)。
    stop_event 非 None 时可在等待阶段结束期间被中断(交互式自动打牌停止时用)。

    返回值:
      None  - 非定缺阶段(isOnDingQue False 或检测失败),调用方无需记录
      str   - sendDingQue 的结果 detail(成功或失败描述),调用方可记录到牌局历史
    """
    on_dq, derr = await rpc_call('isOnDingQue', [])
    if derr:
        print('[auto] isOnDingQue 检测失败: %s(若提示 No such rpc method,说明游戏端未加载新代码,请重新预览刷新)' % derr)
        return None
    if not on_dq:
        print('[auto] 当前非定缺阶段(isOnDingQue=False),跳过定缺前置(确认该玩法是否有定缺)')
        return None

    r, e = await rpc_call('sendDingQue', [])
    detail = e if e else r
    print('[auto] 定缺: %s' % detail)

    # 等定缺阶段结束(isOnDingQue 转 False),最多 timeout 秒,可被 stop_event 中断
    start = time.time()
    while time.time() - start < timeout:
        if stop_event is not None and stop_event.is_set():
            return detail
        await asyncio.sleep(0.5)
        on_dq, _ = await rpc_call('isOnDingQue', [])
        if not on_dq:
            print('[auto] 定缺阶段已结束(耗时 %.1fs)' % (time.time() - start))
            return detail
    print('[auto] 定缺阶段等待超时(%ds),继续后续流程' % timeout)
    return detail


async def pick_que_card():
    """缺门优先出牌:查 getQueSuit,有缺门则从手牌筛缺门花色牌,返回 (rpc_method, params) 或 None。

    血流"必须打缺门"规则:手牌里有缺门花色时必须先打缺门花色的牌。
    花色判定: mahValue // 16(1万 2条 3筒),与游戏端 MahjongPocoAgent.pickDingQueSuit 一致。

    跳过(返回 None)交由调用方走原逻辑(keep_suit / 随机)的场景:
      - getQueSuit 报错或返回 0(未定缺 / 非川麻玩法 / 定缺阶段未提交)
      - 读不到手牌
      - 手牌中已无缺门花色(已打完)

    返回 ('playCard', [牌值]) 时调用方发 playCard RPC 打指定缺门牌。
    """
    suit, qerr = await rpc_call('getQueSuit', [])
    if qerr or not suit:
        return None
    hand, _ = await rpc_call('getHandCards', [])
    if not hand:
        return None
    que_cards = [m for m in hand if m // 16 == suit]
    if not que_cards:
        return None
    return 'playCard', [que_cards[0]]


def load_strategy(path=None):
    """加载策略配置 json,返回 (priority_list, config_dict)。

    path 为 None 时用内置默认优先级(不读文件)。
    配置 json 格式:
        {
            "name": "默认策略",
            "action_priority": ["hu", "gang", "peng", "guo"]
        }
    校验:
      - action_priority 必须是 ACTION_MAP 的 key 子集,无效项被过滤
      - 缺失的默认项补到末尾,保证每种操作都有兜底
    """
    if path is None:
        return list(DEFAULT_ACTION_PRIORITY), {'action_priority': list(DEFAULT_ACTION_PRIORITY)}
    with open(path, 'r', encoding='utf-8') as f:
        cfg = json.load(f)
    raw = cfg.get('action_priority')
    if not isinstance(raw, list) or not raw:
        print('[strategy] action_priority 缺失或为空,用默认: %s' % DEFAULT_ACTION_PRIORITY)
        return list(DEFAULT_ACTION_PRIORITY), cfg
    valid = [a for a in raw if a in ACTION_MAP]
    for a in DEFAULT_ACTION_PRIORITY:
        if a not in valid:
            valid.append(a)
    print('[strategy] 加载策略: %s' % cfg.get('name', '未命名'))
    print('[strategy] 操作优先级: %s' % valid)
    return valid, cfg


def pick_action(power, priority):
    """按优先级遍历,返回第一个 power 命中的操作名(无匹配返回 None)。

    power=0 或只有 PLAY 位时返回 None,交由调用方出牌。
    """
    for act in priority:
        bit, _ = ACTION_MAP.get(act, (0, None))
        if bit and (power & bit):
            return act
    return None


async def send_action(act, stop_event=None, fallback_guo=True):
    """按操作名发对应 RPC。

    hu 特殊:点胡后等结算(send_hu_and_wait),返回 True 表示牌局已结束应退出。
    peng/gang/chi/guo:rpc_call 对应方法,返回 (result, error)。
    fallback_guo:非过操作 RPC 失败时(如方法未注册),自动降级为过(sendPass),
                  避免按钮仍在 -> 下轮又选同一操作 -> 无限重试卡死。
    """
    _, method = ACTION_MAP[act]
    if act == 'hu':
        ended = await send_hu_and_wait(stop_event)
        return ended, None
    r, e = await rpc_call(method, [])
    if e:
        if fallback_guo and act != 'guo':
            # 操作 RPC 失败(如 sendPeng 未注册,游戏端未加载新代码),降级为过避免卡死
            print('[auto] %s 失败,降级过: %s(若提示 No such rpc method,请重新预览刷新游戏端)' % (act, e))
            r, e = await rpc_call('sendPass', [])
            if e:
                print('[auto] 降级过也失败: %s' % e)
        else:
            print('[auto] %s(%s) 失败: %s' % (act, method, e))
    else:
        print('[auto] %s(%s): %s' % (act, method, r))
    return r, e


async def _wait_hand_change(hand_before, stop_event=None, timeout=PLAY_WAIT_TIMEOUT):
    """等手牌变化,返回 (hand_after, played_card)。超时未变返回 (hand_before, None)。

    played 从 hand_before - hand_after 差集提取(出牌后手牌应少一张)。
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if stop_event is not None and stop_event.is_set():
            return hand_before, None
        await asyncio.sleep(0.3)
        hand_after, _ = await rpc_call('getHandCards', [])
        if hand_after is not None and hand_after != hand_before:
            diff = Counter(hand_before) - Counter(hand_after)
            played = list(diff.elements())[0] if diff else None
            return hand_after, played
    return hand_before, None


async def play_with_retry(pick_func, stuck_cnt, stop_event=None):
    """出牌 + 等手牌变 + 卡死兜底。封装两脚本 PLAY 分支共用逻辑。

    play_with_retry 处理流程:
      pick_func 选牌 -> rpc 出牌 -> _wait_hand_change 等手牌变(3s)
        ├─ 手牌变了 -> 计数清零,返回 changed=True
        └─ 手牌没变 -> stuck_cnt+1
              ├─ 未达阈值 -> 返回 changed=False
              └─ 达阈值(STUCK_FAIL_THRESHOLD) -> 跑兜底链
                    ├─ 兜底1 重读 getPower,非 PLAY 则交回主循环(别人回合)
                    ├─ 兜底2 强制 playRandomCard 换张
                    └─ 兜底3 sendPass 过
                          ├─ 任一兜底生效 -> 计数清零返回
                          └─ 兜底连续失败 FALLBACK_FAIL_LIMIT 次 -> stuck=True 真卡死

    pick_func: async 无参 callable,返回 (rpc_method, params) 选牌逻辑(缺门/剧本/守牌/随机)。
    stuck_cnt: 调用方维护的连续失败计数(本轮前累计值)。
    返回 (new_stuck_cnt, result_dict):
      result_dict = {stuck, changed, detail, played, hand_after, power}
      stuck=True 表示真卡死,调用方应退出循环。
    """
    result = {'stuck': False, 'changed': False, 'detail': '',
              'played': None, 'hand_after': None, 'power': None}
    hand_before, _ = await rpc_call('getHandCards', [])
    method, params = await pick_func()
    r, e = await rpc_call(method, params)
    detail = e if e else r
    result['detail'] = detail
    print('[auto] 出牌尝试 %s %s: %s' % (method, params, detail))

    hand_after, played = await _wait_hand_change(hand_before, stop_event)
    result['hand_after'] = hand_after

    if hand_after is not None and hand_after != hand_before:
        result['changed'] = True
        result['played'] = played
        return 0, result

    # 手牌未变 = 本次出牌失败
    stuck_cnt += 1
    print('[auto] 出牌未生效(连续 %d 次)' % stuck_cnt)
    if stuck_cnt < STUCK_FAIL_THRESHOLD:
        return stuck_cnt, result

    # 达阈值,跑兜底链(以 hand_before 为基准判变化)
    print('[auto] 连续 %d 次出牌未生效,启动兜底' % stuck_cnt)
    fallback_fails = 0
    while fallback_fails < FALLBACK_FAIL_LIMIT:
        if stop_event is not None and stop_event.is_set():
            return stuck_cnt, result
        # 兜底1: 重读 getPower,可能已切别人回合(POWER_PLAY 失效)
        power, _ = await rpc_call('getPower', [])
        if not (power & POWER_PLAY):
            print('[auto] 兜底 getPower 已非 PLAY(power=%s),交回主循环' % power)
            result['power'] = power
            return 0, result
        # 兜底2: 强制 playRandomCard 换张(原选牌可能 UI 不可点)
        r, e = await rpc_call('playRandomCard', [])
        hb, played = await _wait_hand_change(hand_before, stop_event)
        if hb != hand_before:
            print('[auto] 兜底 playRandomCard 成功: %s' % played)
            result['changed'] = True
            result['played'] = played
            result['hand_after'] = hb
            result['detail'] = '兜底 playRandomCard: %s' % (e if e else r)
            return 0, result
        # 兜底3: 有"过"权限才 sendPass,否则会向服务端发无效 Cancel(日志报错)
        power3, _ = await rpc_call('getPower', [])
        if not (power3 & POWER_CANCEL_S):
            print('[auto] 兜底 getPower 无过按钮(power=%s),跳过 sendPass' % power3)
            fallback_fails += 1
            continue
        r, e = await rpc_call('sendPass', [])
        hb2, played2 = await _wait_hand_change(hand_before, stop_event)
        if hb2 != hand_before:
            print('[auto] 兜底 sendPass 成功: %s' % played2)
            result['changed'] = True
            result['played'] = played2
            result['hand_after'] = hb2
            result['detail'] = '兜底 sendPass: %s' % (e if e else r)
            return 0, result
        fallback_fails += 1
        print('[auto] 兜底未生效(第 %d/%d 次)' % (fallback_fails, FALLBACK_FAIL_LIMIT))

    # 兜底全部失败,判定真卡死
    power, _ = await rpc_call('getPower', [])
    result['stuck'] = True
    result['power'] = power
    print('[auto] 卡死判定: 连续出牌+兜底均失败 getPower=%s 手牌=%s' % (power, hand_before))
    return stuck_cnt, result


# Poco 配置(按钮名映射;与 TS 端 MahjongPocoAgent.PocoConfig 接口字段名对齐,camelCase)
# UI 改为动态生成后,外部可通过 inject_config 注入新按钮名,无需改 TS 代码
DEFAULT_POCO_CONFIG = {
    "handParent": "KW_HandMah_0",
    "btnHuan": "KW_BTN_HSZ",
    "btnDingqueIndicator": "KW_BTN_Tiao",
    "btnDingqueWan": "KW_BTN_Wan",
    "btnDingqueTiao": "KW_BTN_Tiao",
    "btnDingqueTong": "KW_BTN_Tong",
    "btnHu": "KW_BTN_Hu",
    "btnGuo": "KW_BTN_Guo",
    "btnGuo2": "KW_BTN_Guo2",
    "btnPeng": "KW_BTN_Peng",
    "btnGang": "KW_BTN_Gang",
    "btnChi": "KW_BTN_Chi",
    "gameOverParent": "GameBaseBoxMenuView",
    "huanTouchInterval": 150,
}


async def inject_config(config_path=None):
    """读配置文件并调 setPocoConfig RPC 注入到游戏端 MahjongPocoAgent。

    config_path 为 None 时用 DEFAULT_POCO_CONFIG(默认按钮名,与原硬编码值一致)。
    config_path 为 JSON 文件路径时,读 ui_names 字段(支持 snake_case 自动转 camelCase)。
    游戏端未连接或 RPC 失败时返回错误,不阻断后续流程(配置缺失回退默认值)。

    配置 JSON 格式(与 poco-script-gen-skill 的 config-template.json 对齐):
        {
            "ui_names": {
                "hand_parent": "KW_HandMah_0",
                "btn_huan": "KW_BTN_HSZ",
                ...
            },
            "huan_touch_interval": 150
        }
    snake_case 键名自动转 camelCase(hand_parent -> handParent)传给 TS 端。
    """
    if config_path is None:
        config = dict(DEFAULT_POCO_CONFIG)
    else:
        with open(config_path, 'r', encoding='utf-8') as f:
            raw = json.load(f)
        ui = raw.get('ui_names', {})
        # snake_case -> camelCase 转换
        config = {}
        for k, v in ui.items():
            parts = k.split('_')
            camel = parts[0] + ''.join(p.capitalize() for p in parts[1:])
            config[camel] = v
        if 'huan_touch_interval' in raw:
            config['huanTouchInterval'] = raw['huan_touch_interval']
        if 'auto_timeout' in raw:
            config['_autoTimeout'] = raw['auto_timeout']  # 非 TS 字段,Python 端用
    r, e = await rpc_call('setPocoConfig', [config])
    if e:
        print('[bridge] setPocoConfig 失败: %s(游戏端可能未加载新代码,使用默认配置)' % e)
        return False
    print('[bridge] setPocoConfig: %s' % r)
    return True

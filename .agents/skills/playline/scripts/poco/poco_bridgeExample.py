"""
poco_bridgeExample.py 测试 poco_bridge 公共逻辑(不发网络、不连 Cocos)。

用 monkey patch 替换 bridge.rpc_call,模拟游戏端响应,验证:
  - handle_huan_phase 换三张前置阶段(4 分支)
  - handle_dingque_phase 定缺前置阶段(2 分支)
  - pick_action 按优先级选操作(多种 power/优先级组合)
  - load_strategy 读策略 json(None 默认/读文件/缺失补全/无效过滤)

运行: python poco_bridgeExample.py
"""

import json
import asyncio
import poco_bridge as bridge


class MockRpc:
    """按调用顺序返回预设 (result, error) 的 mock rpc_call,记录调用方法名序列。"""

    def __init__(self, responses):
        # responses: 按调用顺序的 (result, error) 列表,耗尽后默认返回 (True, None)
        self.responses = list(responses)
        self.calls = []

    async def __call__(self, method, params):
        self.calls.append(method)
        if self.responses:
            return self.responses.pop(0)
        # 默认:isOnHuanPai 持续 True(用于超时测试)
        return (True, None)


async def test_not_on_huan():
    """分支1:非换三张阶段,isOnHuanPai 返回 None,应立即返回 None 且不调 sendHuan。"""
    mock = MockRpc([(False, None)])  # isOnHuanPai -> False
    bridge.rpc_call = mock
    stop = asyncio.Event()
    ret = await bridge.handle_huan_phase(stop, timeout=5)
    assert ret is None, '非换三张阶段应返回 None'
    assert mock.calls == ['isOnHuanPai'], '只应调一次 isOnHuanPai,实际: %s' % mock.calls
    assert 'sendHuan' not in mock.calls, '非换三张阶段不应调 sendHuan'
    print('[Example] 分支1 非换三张阶段 通过: ret=%s calls=%s' % (ret, mock.calls))


async def test_huan_success():
    """分支2:换三张阶段,isOnHuanPai True -> sendHuan -> 轮询转 False,应返回 detail。"""
    mock = MockRpc([
        (True, None),          # isOnHuanPai -> True (进入换三张)
        ('ok 换三张提起: [17,18,19]', None),  # sendHuan -> ok
        (False, None),         # 轮询 isOnHuanPai -> False (阶段结束)
    ])
    bridge.rpc_call = mock
    stop = asyncio.Event()
    ret = await bridge.handle_huan_phase(stop, timeout=10)
    assert ret is not None, '换三张完成应返回 detail(非 None)'
    assert ret == 'ok 换三张提起: [17,18,19]', '应返回 sendHuan 的 detail'
    assert mock.calls == ['isOnHuanPai', 'sendHuan', 'isOnHuanPai'], \
        '调用序列应为 isOnHuanPai->sendHuan->isOnHuanPai,实际: %s' % mock.calls
    print('[Example] 分支2 换三张成功 通过: ret=%s calls=%s' % (ret, mock.calls))


async def test_huan_timeout():
    """分支3:换三张阶段,isOnHuanPai 一直 True(阶段不结束),应超时返回 detail。"""
    mock = MockRpc([
        (True, None),          # isOnHuanPai -> True (进入换三张)
        ('ok 换三张提起: [33,34,35]', None),  # sendHuan -> ok
        # 之后 isOnHuanPai 默认持续 True(耗尽后默认返回),等待超时
    ])
    bridge.rpc_call = mock
    stop = asyncio.Event()
    ret = await bridge.handle_huan_phase(stop, timeout=2)  # 短超时让测试快
    assert ret is not None, '执行了换三张应返回 detail(即使超时)'
    assert 'sendHuan' in mock.calls, '应调过 sendHuan'
    assert mock.calls[0] == 'isOnHuanPai', '首次应调 isOnHuanPai'
    assert mock.calls[1] == 'sendHuan', '第二次应调 sendHuan'
    print('[Example] 分支3 换三张超时 通过: ret=%s calls=%s' % (ret, mock.calls))


async def test_stop_event_interrupt():
    """分支4:换三张等待期间 stop_event 被设置,应中断返回 detail。"""
    mock = MockRpc([
        (True, None),          # isOnHuanPai -> True
        ('ok', None),          # sendHuan -> ok
    ])
    bridge.rpc_call = mock
    stop = asyncio.Event()

    async def set_stop_later():
        await asyncio.sleep(0.2)
        stop.set()

    asyncio.create_task(set_stop_later())
    ret = await bridge.handle_huan_phase(stop, timeout=10)
    assert ret is not None, 'stop_event 中断应返回 detail(已执行换三张)'
    assert 'sendHuan' in mock.calls, '应调过 sendHuan'
    print('[Example] 分支4 stop_event 中断 通过: ret=%s calls=%s' % (ret, mock.calls))


async def test_dingque_success():
    """定缺分支1:isOnDingQue True -> sendDingQue -> 轮询转 False,应返回 detail。"""
    mock = MockRpc([
        (True, None),          # isOnDingQue -> True
        ('ok 定缺: KW_BTN_Tiao(花色2)', None),  # sendDingQue -> ok
        (False, None),         # 轮询 isOnDingQue -> False (阶段结束)
    ])
    bridge.rpc_call = mock
    stop = asyncio.Event()
    ret = await bridge.handle_dingque_phase(stop, timeout=10)
    assert ret is not None, '定缺完成应返回 detail(非 None)'
    assert ret == 'ok 定缺: KW_BTN_Tiao(花色2)', '应返回 sendDingQue 的 detail'
    assert mock.calls == ['isOnDingQue', 'sendDingQue', 'isOnDingQue'], \
        '调用序列应为 isOnDingQue->sendDingQue->isOnDingQue,实际: %s' % mock.calls
    print('[Example] 定缺分支1 定缺成功 通过: ret=%s calls=%s' % (ret, mock.calls))


async def test_dingque_not_on():
    """定缺分支2:非定缺阶段(isOnDingQue False),应返回 None 且不调 sendDingQue。"""
    mock = MockRpc([(False, None)])  # isOnDingQue -> False
    bridge.rpc_call = mock
    stop = asyncio.Event()
    ret = await bridge.handle_dingque_phase(stop, timeout=5)
    assert ret is None, '非定缺阶段应返回 None'
    assert mock.calls == ['isOnDingQue'], '只应调一次 isOnDingQue,实际: %s' % mock.calls
    assert 'sendDingQue' not in mock.calls, '非定缺阶段不应调 sendDingQue'
    print('[Example] 定缺分支2 非定缺阶段 通过: ret=%s calls=%s' % (ret, mock.calls))


async def test_pick_que_none():
    """缺门分支1:getQueSuit 返回 0(未定缺/非川麻玩法),应返回 None 且只调一次 getQueSuit。"""
    mock = MockRpc([(0, None)])  # getQueSuit -> 0
    bridge.rpc_call = mock
    ret = await bridge.pick_que_card()
    assert ret is None, '未定缺应返回 None'
    assert mock.calls == ['getQueSuit'], '只应调一次 getQueSuit,实际: %s' % mock.calls
    assert 'getHandCards' not in mock.calls, '未定缺不应读手牌'
    print('[Example] 缺门分支1 未定缺 通过: ret=%s calls=%s' % (ret, mock.calls))


async def test_pick_que_err():
    """缺门分支2:getQueSuit 报错(游戏端未加载新代码),应返回 None。"""
    mock = MockRpc([(None, 'No such rpc method getQueSuit')])  # getQueSuit -> err
    bridge.rpc_call = mock
    ret = await bridge.pick_que_card()
    assert ret is None, '查询报错应返回 None'
    assert mock.calls == ['getQueSuit'], '只应调一次 getQueSuit,实际: %s' % mock.calls
    print('[Example] 缺门分支2 查询报错 通过: ret=%s calls=%s' % (ret, mock.calls))


async def test_pick_que_no_card():
    """缺门分支3:定缺花色2(条),手牌无条(全是万筒),应返回 None。"""
    mock = MockRpc([
        (2, None),           # getQueSuit -> 2(条)
        ([17, 49], None),    # getHandCards -> 万一+筒一,无条
    ])
    bridge.rpc_call = mock
    ret = await bridge.pick_que_card()
    assert ret is None, '手牌无缺门花色应返回 None'
    assert mock.calls == ['getQueSuit', 'getHandCards'], '应调 getQueSuit+getHandCards,实际: %s' % mock.calls
    print('[Example] 缺门分支3 手牌无缺门牌 通过: ret=%s calls=%s' % (ret, mock.calls))


async def test_pick_que_play():
    """缺门分支4:定缺花色2(条),手牌含条,应返回 ('playCard', [条牌值])。
    牌值花色: mahValue//16(1万 2条 3筒);33=条一,17=万一,49=筒一。"""
    mock = MockRpc([
        (2, None),               # getQueSuit -> 2(条)
        ([17, 33, 49], None),    # getHandCards -> 万一+条一+筒一
    ])
    bridge.rpc_call = mock
    ret = await bridge.pick_que_card()
    assert ret is not None, '有缺门牌应返回 (method, params)'
    assert ret[0] == 'playCard', '应为 playCard,实际: %s' % (ret,)
    assert ret[1] == [33], '应打条一(33),实际: %s' % (ret[1],)
    assert mock.calls == ['getQueSuit', 'getHandCards'], '应调 getQueSuit+getHandCards,实际: %s' % mock.calls
    print('[Example] 缺门分支4 优先打缺门 通过: ret=%s calls=%s' % (ret, mock.calls))


async def test_pick_action():
    """pick_action:按优先级返回命中的操作名,无命中返回 None。"""
    # 默认优先级 hu>gang>peng>guo
    pri = list(bridge.DEFAULT_ACTION_PRIORITY)
    # 能胡:HU 位命中 -> hu
    assert bridge.pick_action(bridge.POWER_HU, pri) == 'hu'
    # 能碰能过:PONG|CANCEL,优先级 peng 在 guo 前 -> peng
    assert bridge.pick_action(bridge.POWER_PONG | bridge.POWER_CANCEL_S, pri) == 'peng'
    # 能杠能碰能过:KONG|PONG|CANCEL,gang 在 peng 前 -> gang
    assert bridge.pick_action(bridge.POWER_KONG | bridge.POWER_PONG | bridge.POWER_CANCEL_S, pri) == 'gang'
    # 只能过:CANCEL -> guo
    assert bridge.pick_action(bridge.POWER_CANCEL_S, pri) == 'guo'
    # 只能出牌:PLAY,无操作位 -> None(交由调用方出牌)
    assert bridge.pick_action(bridge.POWER_PLAY, pri) is None
    # power=0 -> None
    assert bridge.pick_action(0, pri) is None
    # 保守策略 hu>guo:能碰能过 -> guo(不碰)
    assert bridge.pick_action(bridge.POWER_PONG | bridge.POWER_CANCEL_S, ['hu', 'guo']) == 'guo'
    # 激进策略 hu>peng>gang:能杠能碰 -> peng(peng 优先于 gang)
    assert bridge.pick_action(bridge.POWER_KONG | bridge.POWER_PONG, ['hu', 'peng', 'gang']) == 'peng'
    # 吃碰胡策略 chi>peng>hu:能吃能碰能胡 -> chi(chi 优先)
    assert bridge.pick_action(bridge.POWER_CHOW | bridge.POWER_PONG | bridge.POWER_HU, ['chi', 'peng', 'hu']) == 'chi'
    # 能碰能胡但无吃 -> peng(chi 位不在 power 中)
    assert bridge.pick_action(bridge.POWER_PONG | bridge.POWER_HU, ['chi', 'peng', 'hu']) == 'peng'
    # 只能吃 -> chi
    assert bridge.pick_action(bridge.POWER_CHOW, ['chi', 'peng', 'hu', 'guo']) == 'chi'
    print('[Example] pick_action 全部分支 通过(含吃)')


async def test_load_strategy_default():
    """load_strategy(None) 用内置默认优先级,不读文件。"""
    pri, cfg = bridge.load_strategy(None)
    assert pri == ['hu', 'gang', 'peng', 'guo'], '默认优先级应为 hu>gang>peng>guo,实际: %s' % pri
    print('[Example] load_strategy(None) 默认优先级 通过: %s' % pri)


async def test_load_strategy_from_file():
    """load_strategy 读 strategy/default.json,返回配置的优先级。"""
    pri, cfg = bridge.load_strategy('strategy/default.json')
    assert pri == ['hu', 'gang', 'peng', 'guo'], 'default.json 优先级应为 hu>gang>peng>guo,实际: %s' % pri
    assert cfg.get('name'), '配置应含 name 字段'
    print('[Example] load_strategy(default.json) 通过: %s 名称=%s' % (pri, cfg.get('name')))


async def test_load_strategy_conservative():
    """load_strategy 读 strategy/conservative.json(只胡+过,缺失项补全到末尾)。"""
    pri, cfg = bridge.load_strategy('strategy/conservative.json')
    # 配置只列 hu>guo,缺失 gang/peng 应补到末尾 -> [hu,guo,gang,peng]
    assert pri == ['hu', 'guo', 'gang', 'peng'], \
        'conservative 应为 hu>guo+补全gang/peng,实际: %s' % pri
    assert pri.index('hu') < pri.index('guo'), 'hu 应在 guo 前(配置原序)'
    print('[Example] load_strategy(conservative.json) 通过: %s(含补全项)' % pri)


async def test_load_strategy_invalid_filtered():
    """load_strategy 配置含无效操作名(如 xyz),应被过滤;缺失项补全。
    注:chi 在 ACTION_MAP 中(预留吃,四川麻将 bit=0 不触发),属已知操作名不会被过滤。"""
    import tempfile, os
    tmp = os.path.join(tempfile.gettempdir(), '_test_strat.json')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'name': 'test', 'action_priority': ['xyz', 'hu', 'zzz']}, f)
    pri, cfg = bridge.load_strategy(tmp)
    os.remove(tmp)
    # xyz/zzz 不在 ACTION_MAP 被过滤,只剩 hu;缺失 gang/peng/guo 补到末尾
    assert pri == ['hu', 'gang', 'peng', 'guo'], \
        '过滤+补全后应为 [hu,gang,peng,guo],实际: %s' % pri
    assert 'xyz' not in pri, 'xyz 应被过滤'
    print('[Example] load_strategy 无效项过滤+补全 通过: %s' % pri)


async def main():
    # 保存原始 rpc_call,测试后恢复
    orig_rpc = bridge.rpc_call
    try:
        await test_not_on_huan()
        await test_huan_success()
        await test_huan_timeout()
        await test_stop_event_interrupt()
        await test_dingque_success()
        await test_dingque_not_on()
        await test_pick_que_none()
        await test_pick_que_err()
        await test_pick_que_no_card()
        await test_pick_que_play()
        await test_pick_action()
        await test_load_strategy_default()
        await test_load_strategy_from_file()
        await test_load_strategy_conservative()
        await test_load_strategy_invalid_filtered()
        print('[Example] 全部通过')
    finally:
        bridge.rpc_call = orig_rpc


if __name__ == '__main__':
    asyncio.run(main())

"""
run_specfExample.py 测试 run_specf 参数解析与剧本读取（不发网络、不连 Cocos）。

运行: python run_specfExample.py
"""

import poco_mahjong_bridge as br
import run_specf


def test_args():
    rc = run_specf.main([])
    assert rc == 1, '无参数应返回 1'
    print('[Example] 参数解析通过')


def test_load():
    br.load_specf('paixing/qingyise.json')
    st = br.specf_state
    assert len(st['hands']) == 13, 'hands 应 13 张'
    assert st['keep_suit'] == '万', '清一色 keep_suit 应为 万'
    print('[Example] load_specf 通过: hands=%d keep_suit=%s' % (len(st['hands']), st['keep_suit']))


if __name__ == '__main__':
    test_args()
    test_load()
    print('[Example] 全部通过')

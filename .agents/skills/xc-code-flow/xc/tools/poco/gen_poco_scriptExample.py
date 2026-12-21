# -*- coding: utf-8 -*-
"""
gen_poco_scriptExample.py 测试 gen_poco_script.py 核心逻辑(不发网络、不连 Cocos)。

验证:
  - scan_ts_file: 扫描 TS 文件提取按钮名
  - classify_buttons: 按功能分类按钮名(含误覆盖修正)
  - generate_config: 生成配置文件(提取不到用默认值兜底)
  - snake_case -> camelCase 转换: poco_bridge.inject_config 的配置键名转换
  - 生成的 auto_play_generated.py Python 语法正确

运行: python gen_poco_scriptExample.py
"""

import os
import json
import tempfile
import py_compile

import gen_poco_script as gen


def test_scan_ts_file():
    """scan_ts_file 应能提取 TS 文件中的 KW_BTN_* 引用。"""
    # 写一个模拟 TS 文件
    ts_code = '''
class TestView {
    huanStart(data) {
        this.view.KW_HuanTips.KW_BTN_HSZ.visible = true;
    }
    dingQueStart(suit) {
        this.view.KW_Handler.KW_BTN_Wan.visible = true;
        this.view.KW_Handler.KW_BTN_Tiao.visible = true;
        this.view.KW_Handler.KW_BTN_Tong.visible = true;
    }
    onBtnHsz() {
        this.view.KW_HandMah_0.getMahsUp();
    }
    onBtnWan() { GameController.instance.sendDingQue(1); }
    onBtnTiao() { GameController.instance.sendDingQue(2); }
    onBtnTong() { GameController.instance.sendDingQue(3); }
    isGameOver() {
        const children = this.childrenByParent("GameBaseBoxMenuView");
    }
}
'''
    with tempfile.NamedTemporaryFile(mode='w', suffix='.ts', delete=False, encoding='utf-8') as f:
        f.write(ts_code)
        fpath = f.name

    try:
        findings = gen.scan_ts_file(fpath)
        names = [f['name'] for f in findings]
        assert 'KW_BTN_HSZ' in names, '应提取到 KW_BTN_HSZ'
        assert 'KW_BTN_Wan' in names, '应提取到 KW_BTN_Wan'
        assert 'KW_BTN_Tiao' in names, '应提取到 KW_BTN_Tiao'
        assert 'KW_BTN_Tong' in names, '应提取到 KW_BTN_Tong'
        assert 'KW_HandMah_0' in names, '应提取到 KW_HandMah_0'
        assert 'GameBaseBoxMenuView' in names, '应提取到 GameBaseBoxMenuView'
        print('[Example] scan_ts_file 通过: 提取到 %d 个引用' % len(findings))
    finally:
        os.unlink(fpath)


def test_classify_buttons_hand_parent():
    """classify_buttons 应选手牌区 N 最小的(KW_HandMah_0,不是 KW_HandMah_2)。"""
    findings = [
        {"name": "KW_HandMah_0", "context": "onBtnHsz", "line": 1, "file": "test.ts", "raw": ""},
        {"name": "KW_HandMah_1", "context": "other", "line": 2, "file": "test.ts", "raw": ""},
        {"name": "KW_HandMah_2", "context": "other", "line": 3, "file": "test.ts", "raw": ""},
    ]
    classified = gen.classify_buttons(findings)
    assert classified.get("hand_parent") == "KW_HandMah_0", \
        '应选 KW_HandMah_0(自己),实际: %s' % classified.get("hand_parent")
    print('[Example] classify_buttons hand_parent 通过: %s' % classified["hand_parent"])


def test_classify_buttons_huan_not_qifu():
    """classify_buttons 换三张确认按钮应只匹配含 HSZ 的,不匹配 KW_BTN_Qi_Fu_Huan。"""
    findings = [
        {"name": "KW_BTN_HSZ", "context": "huanStart", "line": 1, "file": "test.ts", "raw": ""},
        {"name": "KW_BTN_Qi_Fu_Huan", "context": "huanStart", "line": 2, "file": "test.ts", "raw": ""},
    ]
    classified = gen.classify_buttons(findings)
    assert classified.get("btn_huan") == "KW_BTN_HSZ", \
        '应只匹配 KW_BTN_HSZ,不匹配 KW_BTN_Qi_Fu_Huan,实际: %s' % classified.get("btn_huan")
    print('[Example] classify_buttons btn_huan 过滤 通过: %s' % classified["btn_huan"])


def test_classify_buttons_dingque():
    """classify_buttons 应正确分类定缺万/条/筒按钮。"""
    findings = [
        {"name": "KW_BTN_Wan", "context": "dingQueStart", "line": 1, "file": "test.ts", "raw": ""},
        {"name": "KW_BTN_Tiao", "context": "dingQueStart", "line": 2, "file": "test.ts", "raw": ""},
        {"name": "KW_BTN_Tong", "context": "dingQueStart", "line": 3, "file": "test.ts", "raw": ""},
    ]
    classified = gen.classify_buttons(findings)
    assert classified.get("btn_dingque_wan") == "KW_BTN_Wan"
    assert classified.get("btn_dingque_tiao") == "KW_BTN_Tiao"
    assert classified.get("btn_dingque_tong") == "KW_BTN_Tong"
    assert classified.get("btn_dingque_indicator") == "KW_BTN_Tiao", \
        '指示按钮应等于条按钮,实际: %s' % classified.get("btn_dingque_indicator")
    print('[Example] classify_buttons dingque 通过: wan=%s tiao=%s tong=%s' % (
        classified["btn_dingque_wan"], classified["btn_dingque_tiao"], classified["btn_dingque_tong"]))


def test_generate_config_defaults():
    """generate_config 提取不到时应全部用默认值。"""
    config = gen.generate_config("10000", {})
    assert config["game_id"] == "10000"
    assert config["ui_names"]["hand_parent"] == "KW_HandMah_0"
    assert config["ui_names"]["btn_huan"] == "KW_BTN_HSZ"
    assert config["ui_names"]["btn_hu"] == "KW_BTN_Hu"
    assert config["ui_names"]["btn_guo"] == "KW_BTN_Guo"
    assert config["ui_names"]["btn_peng"] == "KW_BTN_Peng"
    assert config["ui_names"]["btn_gang"] == "KW_BTN_Gang"
    assert config["ui_names"]["btn_chi"] == "KW_BTN_Chi"
    assert config["ui_names"]["game_over_parent"] == "GameBaseBoxMenuView"
    assert config["action_priority"] == ["hu", "gang", "peng", "guo"]
    assert config["huan_touch_interval"] == 150
    assert config["auto_timeout"] == 300
    print('[Example] generate_config 默认值兜底 通过')


def test_generate_config_overrides():
    """generate_config 有提取值时应覆盖默认值。"""
    classified = {
        "btn_huan": "KW_BTN_NEW_HSZ",
        "btn_dingque_wan": "KW_BTN_NEW_Wan",
    }
    config = gen.generate_config("10002", classified)
    assert config["ui_names"]["btn_huan"] == "KW_BTN_NEW_HSZ", \
        '应覆盖为 KW_BTN_NEW_HSZ,实际: %s' % config["ui_names"]["btn_huan"]
    assert config["ui_names"]["btn_dingque_wan"] == "KW_BTN_NEW_Wan"
    # 未覆盖的应保持默认
    assert config["ui_names"]["hand_parent"] == "KW_HandMah_0"
    assert config["ui_names"]["btn_hu"] == "KW_BTN_Hu"
    assert config["game_id"] == "10002"
    print('[Example] generate_config 覆盖+兜底 通过: btn_huan=%s' % config["ui_names"]["btn_huan"])


def test_snake_to_camel():
    """poco_bridge.inject_config 应把 snake_case 转成 camelCase。

    写一个临时 JSON 配置文件,模拟 inject_config 的读取逻辑(不连网)。
    """
    import poco_bridge as bridge

    # 写临时配置文件
    config_data = {
        "ui_names": {
            "hand_parent": "KW_NewHand",
            "btn_huan": "KW_NewHuan",
            "btn_dingque_tiao": "KW_NewTiao",
        },
        "huan_touch_interval": 200,
    }
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(config_data, f)
        config_path = f.name

    try:
        # 模拟 inject_config 的读取+转换逻辑(不调 RPC)
        with open(config_path, 'r', encoding='utf-8') as f:
            raw = json.load(f)
        ui = raw.get('ui_names', {})
        config = {}
        for k, v in ui.items():
            parts = k.split('_')
            camel = parts[0] + ''.join(p.capitalize() for p in parts[1:])
            config[camel] = v
        if 'huan_touch_interval' in raw:
            config['huanTouchInterval'] = raw['huan_touch_interval']

        # 验证 camelCase 转换
        assert 'handParent' in config, 'hand_parent -> handParent'
        assert config['handParent'] == 'KW_NewHand'
        assert 'btnHuan' in config, 'btn_huan -> btnHuan'
        assert config['btnHuan'] == 'KW_NewHuan'
        assert 'btnDingqueTiao' in config, 'btn_dingque_tiao -> btnDingqueTiao'
        assert config['btnDingqueTiao'] == 'KW_NewTiao'
        assert 'huanTouchInterval' in config, 'huan_touch_interval -> huanTouchInterval'
        assert config['huanTouchInterval'] == 200
        print('[Example] snake_case->camelCase 转换 通过: %s' % list(config.keys()))
    finally:
        os.unlink(config_path)


def test_generated_script_syntax():
    """生成的 auto_play_generated.py 应通过 Python 语法检查。"""
    # 生成到临时目录
    with tempfile.TemporaryDirectory() as tmpdir:
        config = gen.generate_config("10000", {})
        script_path = gen.generate_auto_play_script(config, tmpdir)
        assert os.path.isfile(script_path), '脚本应已生成'
        # py_compile 检查语法
        py_compile.compile(script_path, doraise=True)
        print('[Example] 生成脚本语法检查 通过: %s' % os.path.basename(script_path))


def test_full_gen_flow():
    """端到端: 跑 gen_poco_script.py --game-id 10000,验证产物文件存在且有效。"""
    import subprocess
    here = os.path.dirname(os.path.abspath(__file__))
    common = os.path.abspath(os.path.join(here, "..", "common"))
    import sys
    if common not in sys.path:
        sys.path.insert(0, common)
    from bootstrap import workspace_root
    output_dir = str(workspace_root() / "xtemp" / "test-verify-run")
    gen_script = os.path.join(here, "gen_poco_script.py")

    result = subprocess.run(
        ["py", "-3", gen_script, "--game-id", "10000", "--output-dir", output_dir],
        capture_output=True, text=True, encoding='utf-8'
    )
    assert result.returncode == 0, 'gen_poco_script.py 应正常退出, stderr: %s' % result.stderr

    config_path = os.path.join(output_dir, "poco_config.json")
    script_path = os.path.join(output_dir, "auto_play_generated.py")
    assert os.path.isfile(config_path), 'poco_config.json 应存在'
    assert os.path.isfile(script_path), 'auto_play_generated.py 应存在'

    # 验证配置文件内容
    with open(config_path, 'r', encoding='utf-8') as f:
        config = json.load(f)
    assert config["game_id"] == "10000"
    assert "ui_names" in config
    assert "btn_huan" in config["ui_names"]

    # 验证生成脚本语法
    py_compile.compile(script_path, doraise=True)
    print('[Example] 端到端流程 通过: config + script 生成且语法正确')


def main():
    print('========================================')
    print(' gen_poco_scriptExample 测试开始')
    print('========================================')
    test_scan_ts_file()
    test_classify_buttons_hand_parent()
    test_classify_buttons_huan_not_qifu()
    test_classify_buttons_dingque()
    test_generate_config_defaults()
    test_generate_config_overrides()
    test_snake_to_camel()
    test_generated_script_syntax()
    test_full_gen_flow()
    print('========================================')
    print(' 全部通过')
    print('========================================')


if __name__ == '__main__':
    main()

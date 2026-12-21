# -*- coding: utf-8 -*-
"""
check_bundle_metaExample.py 测试 check_bundle_meta.py 核心逻辑(不发网络)。

用临时文件模拟 meta 文件,验证:
  - check_bundle_meta: isBundle=true 通过 / isBundle 缺失阻断 / meta 不存在阻断
  - fix_bundle_meta: 写入 isBundle: true / 已设置时不重复写 / JSON 损坏阻断

运行: python check_bundle_metaExample.py
"""

import os
import json
import tempfile

import check_bundle_meta as cbm


def _write_meta(dirpath, res_id, user_data):
    """在 dirpath/assets/ 下写一个模拟的 .meta 文件。"""
    assets_dir = os.path.join(dirpath, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    meta = {
        "ver": "1.1.0",
        "importer": "directory",
        "imported": True,
        "uuid": "test-uuid",
        "files": [],
        "subMetas": {},
        "userData": user_data,
    }
    meta_path = os.path.join(assets_dir, res_id + ".meta")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    return meta_path


def test_isbundle_true():
    """isBundle=true 时应通过。"""
    with tempfile.TemporaryDirectory() as d:
        _write_meta(d, "10000", {"isBundle": True, "compressionType": {}})
        ok, msg, refresh = cbm.check_bundle_meta(d, "10000")
        assert ok, 'isBundle=true 应通过, msg: %s' % msg
        assert not refresh, '已设置时 need_refresh 应为 False'
        print('[Example] isBundle=true 通过: %s' % msg)


def test_isbundle_missing():
    """isBundle 缺失时应阻断。"""
    with tempfile.TemporaryDirectory() as d:
        _write_meta(d, "42272", {"compressionType": {}, "isRemoteBundle": {}})
        ok, msg, refresh = cbm.check_bundle_meta(d, "42272")
        assert not ok, 'isBundle 缺失应阻断'
        assert not refresh, '未修复时 need_refresh 应为 False'
        assert 'isBundle' in msg or '未设置' in msg, 'msg 应提到 isBundle 未设置'
        print('[Example] isBundle 缺失阻断 通过: %s' % msg)


def test_meta_not_exist():
    """meta 文件不存在时应阻断。"""
    with tempfile.TemporaryDirectory() as d:
        ok, msg, refresh = cbm.check_bundle_meta(d, "99999")
        assert not ok, 'meta 不存在应阻断'
        assert '不存在' in msg, 'msg 应提到文件不存在'
        print('[Example] meta 不存在阻断 通过: %s' % msg)


def test_meta_json_corrupt():
    """meta JSON 损坏时应阻断。"""
    with tempfile.TemporaryDirectory() as d:
        assets_dir = os.path.join(d, "assets")
        os.makedirs(assets_dir, exist_ok=True)
        meta_path = os.path.join(assets_dir, "10000.meta")
        with open(meta_path, "w", encoding="utf-8") as f:
            f.write("{ this is not valid json ]")
        ok, msg, refresh = cbm.check_bundle_meta(d, "10000")
        assert not ok, 'JSON 损坏应阻断'
        assert '损坏' in msg, 'msg 应提到 JSON 损坏'
        print('[Example] JSON 损坏阻断 通过: %s' % msg)


def test_fix_writes_isbundle():
    """fix_bundle_meta 应在缺失时写入 isBundle: true。"""
    with tempfile.TemporaryDirectory() as d:
        _write_meta(d, "42272", {"compressionType": {}, "isRemoteBundle": {}})
        fixed, msg = cbm.fix_bundle_meta(d, "42272")
        assert fixed, '修复应成功'
        # 验证写入后的文件内容
        meta_path = os.path.join(d, "assets", "42272.meta")
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        assert meta["userData"]["isBundle"] is True, '写入后 isBundle 应为 True'
        # 其他字段不应丢失
        assert "compressionType" in meta["userData"], '修复不应破坏其他字段'
        assert "isRemoteBundle" in meta["userData"], '修复不应破坏其他字段'
        print('[Example] fix 写入 isBundle 通过: %s' % msg)


def test_fix_idempotent():
    """fix_bundle_meta 在已设置时不重复写。"""
    with tempfile.TemporaryDirectory() as d:
        _write_meta(d, "10000", {"isBundle": True})
        fixed, msg = cbm.fix_bundle_meta(d, "10000")
        assert fixed, '已设置应返回 True(无需修复)'
        assert '无需修复' in msg or '已为 true' in msg, 'msg 应提到无需修复'
        print('[Example] fix 幂等性 通过: %s' % msg)


def test_fix_corrupt_blocks():
    """fix_bundle_meta 在 JSON 损坏时应失败。"""
    with tempfile.TemporaryDirectory() as d:
        assets_dir = os.path.join(d, "assets")
        os.makedirs(assets_dir, exist_ok=True)
        meta_path = os.path.join(assets_dir, "10000.meta")
        with open(meta_path, "w", encoding="utf-8") as f:
            f.write("{ broken json }")
        fixed, msg = cbm.fix_bundle_meta(d, "10000")
        assert not fixed, 'JSON 损坏时修复应失败'
        assert '损坏' in msg, 'msg 应提到 JSON 损坏'
        print('[Example] fix JSON 损坏阻断 通过: %s' % msg)


def test_res_id_empty():
    """res_id 为空时应阻断。"""
    with tempfile.TemporaryDirectory() as d:
        ok, msg, refresh = cbm.check_bundle_meta(d, "")
        assert not ok, 'res_id 为空应阻断'
        assert '为空' in msg, 'msg 应提到 res_id 为空'
        print('[Example] res_id 空阻断 通过: %s' % msg)


def test_full_check_then_fix():
    """端到端: 检查阻断 -> 修复 -> 再检查通过。"""
    with tempfile.TemporaryDirectory() as d:
        _write_meta(d, "42272", {"compressionType": {}, "isRemoteBundle": {}})

        # 1. 检查: 应阻断
        ok, msg, _ = cbm.check_bundle_meta(d, "42272")
        assert not ok, '初始检查应阻断'

        # 2. 修复
        fixed, fix_msg = cbm.fix_bundle_meta(d, "42272")
        assert fixed, '修复应成功'

        # 3. 再检查: 应通过
        ok, msg, refresh = cbm.check_bundle_meta(d, "42272")
        assert ok, '修复后检查应通过'
        assert not refresh, '已设置时 need_refresh 应为 False'
        print('[Example] 端到端 检查->修复->通过 通过')


def main():
    print('========================================')
    print(' check_bundle_metaExample 测试开始')
    print('========================================')
    test_isbundle_true()
    test_isbundle_missing()
    test_meta_not_exist()
    test_meta_json_corrupt()
    test_fix_writes_isbundle()
    test_fix_idempotent()
    test_fix_corrupt_blocks()
    test_res_id_empty()
    test_full_check_then_fix()
    print('========================================')
    print(' 全部通过')
    print('========================================')


if __name__ == '__main__':
    main()

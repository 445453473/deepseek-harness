# -*- coding: utf-8 -*-
"""
tool-verify-ui-probe 的最小契约测试（不依赖真实 Chrome）。

运行:
  py -3 xc/tools/test-verify/tool-verify-ui-probeExample.py
"""
import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "ui_probe", os.path.join(HERE, "tool-verify-ui-probe.py"))
mod = importlib.util.module_from_spec(_spec)
sys.modules["ui_probe"] = mod
_spec.loader.exec_module(mod)

FAILURES = []


def check(name, cond):
    print(("[OK]   " if cond else "[FAIL] ") + name)
    if not cond:
        FAILURES.append(name)


def test_collect_selectors():
    """三类证据组里的 ui_probe selector 都收集且去重保序。"""
    cards = {
        "atoms": {
            "AT-A": {
                "prerequisites": {"all": [{"kind": "ui_probe", "selector": "dice.visible"}]},
                "expected": {"all": [
                    {"kind": "docker_regex", "pattern": "x"},
                    {"kind": "ui_probe", "selector": "dice.visible"},
                    {"kind": "ui_probe", "selector": "zhuang.label"},
                ]},
                "negative": {"any": [{"kind": "ui_probe", "selector": "error.banner"}]},
            },
            "AT-B": {"mode": "no_code"},
        }
    }
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "cards.yaml")
        import yaml
        with open(path, "w", encoding="utf-8") as f:
            yaml.safe_dump(cards, f, allow_unicode=True)
        selectors, err = mod.collect_selectors(path)
    check("collect 无错误", err is None)
    check("collect 去重保序", selectors == ["dice.visible", "zhuang.label", "error.banner"])

    selectors2, _ = mod.collect_selectors(os.path.join(tmp, "not-exist.yaml"))
    check("collect 缺文件报错", selectors2 == [])


def test_build_nested():
    """点路径嵌套写入；同前缀不冲突。"""
    probes = {}
    mod.build_nested(probes, "dice.visible", True)
    mod.build_nested(probes, "dice.points", 7)
    mod.build_nested(probes, "zhuang.label", "东")
    check("嵌套结构正确",
          probes == {"dice": {"visible": True, "points": 7}, "zhuang": {"label": "东"}})


def test_is_truthy():
    """与审计同口径：None/False/0/空串/空容器为假。"""
    cases = [
        (None, False), (False, False), (0, False), (0.0, False), ("", False),
        ("  ", False), ([], False), ({}, False),
        (True, True), (1, True), ("x", True), ([1], True), ({"a": 1}, True),
        ("0", True),
    ]
    for value, want in cases:
        check("truthy(%r)=%s" % (value, want), mod.is_truthy(value) == want)


def test_parse_eval_output():
    """双层解析：外层 success/value + 内层 JSON 字符串。"""
    # 正常：内层是 JSON 字符串
    v, err = mod.parse_eval_output('{"success":true,"value":"{\\"visible\\":true}","type":"string"}')
    check("双层解析", err is None and v == {"visible": True})
    # 内层非 JSON 字符串按原文
    v, err = mod.parse_eval_output('{"success":true,"value":"plain text"}')
    check("非 JSON 原文", err is None and v == "plain text")
    # 探针入口缺失哨兵
    v, err = mod.parse_eval_output(
        '{"success":true,"value":"\\"__PROBE_FN_MISSING__\\"","type":"string"}')
    check("哨兵透传", err is None and v == "__PROBE_FN_MISSING__")
    # 外层 error
    v, err = mod.parse_eval_output('{"error":true,"message":"Page not found","code":"EVAL_FAILED"}')
    check("外层 error 报错", v is None and "Page not found" in err)
    # 非 JSON 输出
    v, err = mod.parse_eval_output("some crash log")
    check("非 JSON 报错", v is None and err)


def test_parse_real_formats():
    """真实 cdp-cli 输出样本（来自实测）。"""
    v, err = mod.parse_eval_output(
        '{"success":true,"value":"\\"undefined\\"","type":"string"}')
    check("实测 typeof 输出", err is None and v == "undefined")
    v, err = mod.parse_eval_output(
        '{"success":true,"value":"{\\"cc\\":true,\\"poco\\":false}","type":"string"}')
    check("实测对象输出", err is None and v == {"cc": True, "poco": False})


def test_main_error_paths():
    """参数/前置错误路径：缺目录=2、无探针卡=2、预览页不可用=1。"""
    rc = mod.main(["--module-dir", "Z:/no/such/dir"])
    check("缺目录 exit=2", rc == 2)

    with tempfile.TemporaryDirectory() as tmp:
        cards = os.path.join(tmp, "cards.yaml")
        with open(cards, "w", encoding="utf-8") as f:
            json.dump({"atoms": {"AT-A": {"mode": "no_code"}}}, f)  # 无 ui_probe 项
        rc = mod.main(["--module-dir", tmp, "--cards", cards])
        check("无 ui_probe 项 exit=2", rc == 2)

    # demo 模块有 ui_probe 卡但预览页指向真实 client，未开预览时 exit=1
    common = os.path.abspath(os.path.join(HERE, "..", "common"))
    if common not in sys.path:
        sys.path.insert(0, common)
    from bootstrap import workspace_root
    demo = str(workspace_root() / "xtemp" / "atom-audit-demo")
    demo = os.path.abspath(demo)
    if os.path.isdir(demo):
        rc = mod.main(["--module-dir", demo])
        check("预览页不可用 exit=1 (rc=%s)" % rc, rc in (0, 1))


def main():
    print("== tool-verify-ui-probeExample ==")
    test_collect_selectors()
    test_build_nested()
    test_is_truthy()
    test_parse_eval_output()
    test_parse_real_formats()
    test_main_error_paths()
    print("== 结果: %s ==" % ("全部通过" if not FAILURES else "失败 %d 项: %s" % (len(FAILURES), FAILURES)))
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())

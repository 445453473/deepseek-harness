# -*- coding: utf-8 -*-
"""tool-verify-gen-atom-cards 契约测试。

运行:
  py -3 scripts/test-verify/tool-verify-gen-atom-cardsExample.py
"""

import sys as _xc_sys
from pathlib import Path as _xc_Path
_xc_common = _xc_Path(__file__).resolve()
for _xc_parent in [_xc_common.parent, *_xc_common.parents]:
    _xc_boot = _xc_parent / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
    _xc_boot = _xc_parent / "scripts" / "common" / "bootstrap.py"
    if _xc_boot.is_file():
        if str(_xc_boot.parent) not in _xc_sys.path:
            _xc_sys.path.insert(0, str(_xc_boot.parent))
        break
from bootstrap import workspace_root  # noqa: E402
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "gen_cards", os.path.join(HERE, "tool-verify-gen-atom-cards.py"))
mod = importlib.util.module_from_spec(_spec)
sys.modules["gen_cards"] = mod
_spec.loader.exec_module(mod)

FAILURES = []


def check(name, cond):
    print(("[OK]   " if cond else "[FAIL] ") + name)
    if not cond:
        FAILURES.append(name)


def make_module(tmp, items, bindings, existing_cards=None):
    """在临时目录构造最小模块结构。"""
    root = os.path.join(str(workspace_root() / "run"), "demo")
    os.makedirs(os.path.join(root, "brief", "runtime"), exist_ok=True)
    os.makedirs(os.path.join(root, "blueprint", "runtime"), exist_ok=True)
    with open(os.path.join(root, "brief", "runtime", "spec_items.json"), "w", encoding="utf-8") as f:
        json.dump({"items": items}, f, ensure_ascii=False)
    with open(os.path.join(root, "blueprint", "runtime", "bindings.yaml"), "w", encoding="utf-8") as f:
        yaml.safe_dump({"atoms": bindings}, f, allow_unicode=True)
    if existing_cards is not None:
        with open(os.path.join(root, "blueprint", "runtime", "atom_runtime_cards.yaml"),
                  "w", encoding="utf-8") as f:
            yaml.safe_dump({"version": 1, "atoms": existing_cards}, f, allow_unicode=True)
    return root


ITEMS = [
    {"id": "AT-1", "summary": "服务端算分。附加说明", "cond": "本局胡牌", "duty": "server"},
    {"id": "AT-2", "summary": "客户端展示", "cond": "进入牌桌", "duty": "client"},
    {"id": "AT-3", "summary": "双端都有职责", "cond": "", "duty": "both"},
    {"id": "AT-4", "summary": "纯表现无代码", "cond": "骰子停止", "duty": "client"},
]
BINDINGS = {
    "AT-1": {"units": ["UNIT-A", "UNIT-B"], "registry": ["MSG-A"]},
    "AT-2": {"units": ["UNIT-C"]},
    "AT-3": {"units": []},                       # 无 units -> owner 留空
    "AT-4": {"units": ["UNIT-D"], "no_code": "界面稿绘制"},
}


def test_derive_fields():
    """字段推导：lane / mode / scenario / owner。"""
    r1 = mod.build_cards([ITEMS[0]], BINDINGS, {}, "")[0]
    check("server duty -> lane server", r1["lane"] == "server")
    check("有 units -> owner 取首个", r1["owner_unit"] == "UNIT-A")
    check("cond -> scenario", r1["scenario"] == "本局胡牌")
    check("非 no_code -> mode runtime", r1["mode"] == "runtime")

    r2 = mod.build_cards([ITEMS[1]], BINDINGS, {}, "")[0]
    check("client duty -> lane client", r2["lane"] == "client")

    r3 = mod.build_cards([ITEMS[2]], BINDINGS, {}, "")[0]
    check("both -> 默认 server（权威在服务端）", r3["lane"] == "server")
    check("无 cond -> 回退 summary 首句", r3["scenario"] == "双端都有职责")
    check("无 units -> owner 空", r3["owner_unit"] == "")

    r4 = mod.build_cards([ITEMS[3]], BINDINGS, {}, "")[0]
    check("no_code -> mode no_code", r4["mode"] == "no_code")
    check("no_code 记依据", r4["no_code_reason"] == "界面稿绘制")


def test_lane_filter():
    rows = mod.build_cards(ITEMS, BINDINGS, {}, "client")
    check("lane 过滤只留 client", [r["atom_id"] for r in rows] == ["AT-2", "AT-4"])


def test_was_covered():
    rows = mod.build_cards(ITEMS, BINDINGS, {"AT-1": {"mode": "runtime"}}, "")
    covered = [r for r in rows if r["was_covered"]]
    check("标记已覆盖", [r["atom_id"] for r in covered] == ["AT-1"])


def test_render_outputs():
    """骨架排除 no_code；ready 只含 no_code；plan 含覆盖率。"""
    rows = mod.build_cards(ITEMS, BINDINGS, {}, "")
    skeleton = mod.render_skeleton(rows, "demo")
    ready = mod.render_ready(rows, "demo")
    plan = mod.render_plan(rows, "demo", 4)

    sk = yaml.safe_load(skeleton)
    check("骨架不含 no_code 条目", "AT-4" not in (sk.get("atoms") or {}))
    check("骨架含 3 条 runtime", len(sk.get("atoms") or {}) == 3)
    check("骨架 expected.all 为空列表",
          all((v.get("expected") or {}).get("all") == [] for v in sk["atoms"].values()))
    check("骨架 scenario 用 JSON 引号转义安全", '"本局胡牌"' in skeleton)

    rd = yaml.safe_load(ready)
    check("ready 只含 no_code", list((rd.get("atoms") or {}).keys()) == ["AT-4"])
    check("ready 条目无 expected 要求", "expected" not in rd["atoms"]["AT-4"])

    check("plan 含总数", "| 需求账本总数 | 4 |" in plan)
    check("plan 含待补数", "| 待补证据 | 3 |" in plan)
    check("plan 含免代码数", "| 免代码可直接启用 | 1 |" in plan)


def test_main_generates_files():
    """端到端：生成三个产物文件。"""
    with tempfile.TemporaryDirectory() as tmp:
        root = make_module(tmp, ITEMS, BINDINGS, existing_cards={"AT-1": {"mode": "runtime"}})
        rc = mod.main(["--module-dir", root])
        check("main 退出码 0", rc == 0)
        out = os.path.join(root, "runtime", "gates", "atom-runtime")
        for name in (mod.SKELETON_NAME, mod.READY_NAME, mod.PLAN_NAME):
            check("生成 %s" % name, os.path.isfile(os.path.join(out, name)))
        plan = open(os.path.join(out, mod.PLAN_NAME), encoding="utf-8").read()
        check("plan 反映已覆盖 1 条", "| 已写卡片 | 1 |" in plan)
        check("plan 覆盖率 25.0%", "| 当前覆盖率 | 25.0% |" in plan)


def test_main_error_paths():
    """错误路径：模块不存在 / 需求账本缺失。"""
    check("模块不存在 exit 2", mod.main(["--module-dir", "Z:/no/such/dir"]) == 2)
    with tempfile.TemporaryDirectory() as tmp:
        rc = mod.main(["--module-dir", tmp])
        check("需求账本缺失 exit 2", rc == 2)


def test_real_module():
    """真实模块 42332：178 条需求应能推导。"""
    root = os.path.abspath(os.path.join(
        str(workspace_root()), "run", "42332"))
    if not os.path.isdir(root):
        print("[跳过] 42332 模块不存在")
        return
    spec = mod.read_json(Path(root) / "brief" / "runtime" / "spec_items.json")
    bind = mod.read_yaml(Path(root) / "blueprint" / "runtime" / "bindings.yaml")
    items = spec.get("items") or []
    rows = mod.build_cards(items, bind.get("atoms") or {}, {}, "")
    check("真实模块推导条数等于需求总数", len(rows) == len(items))
    check("每条都有 lane", all(r["lane"] in ("server", "client") for r in rows))
    check("每条都有 mode", all(r["mode"] in mod.MODES for r in rows))


def main():
    print("== tool-verify-gen-atom-cardsExample ==")
    test_derive_fields()
    test_lane_filter()
    test_was_covered()
    test_render_outputs()
    test_main_generates_files()
    test_main_error_paths()
    test_real_module()
    print("== 结果: %s ==" % ("全部通过" if not FAILURES else "失败 %d 项: %s" % (len(FAILURES), FAILURES)))
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())

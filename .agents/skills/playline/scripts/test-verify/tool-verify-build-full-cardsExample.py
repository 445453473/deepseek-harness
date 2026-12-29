# -*- coding: utf-8 -*-
"""tool-verify-build-full-cards 契约测试。

运行:
  py -3 scripts/test-verify/tool-verify-build-full-cardsExample.py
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
    "full_cards", os.path.join(HERE, "tool-verify-build-full-cards.py"))
mod = importlib.util.module_from_spec(_spec)
sys.modules["full_cards"] = mod
_spec.loader.exec_module(mod)

FAILURES = []


def check(name, cond):
    print(("[OK]   " if cond else "[FAIL] ") + name)
    if not cond:
        FAILURES.append(name)


ITEMS = [
    {"id": "AT-ST-002-001", "summary": "掷骰", "cond": "开局", "duty": "server"},
    {"id": "AT-ST-003-001", "summary": "摸牌", "cond": "轮到我摸", "duty": "server"},
    {"id": "AT-ST-013-001", "summary": "跟庄分", "cond": "跟庄成立重掷骰", "duty": "server"},
    {"id": "AT-ST-005-006", "summary": "漏碰提示", "cond": "被挡", "duty": "client"},
]
BINDINGS = {
    "AT-ST-002-001": {"units": ["UNIT-A"]},
    "AT-ST-003-001": {"units": ["UNIT-B"]},
    "AT-ST-013-001": {"units": ["UNIT-C"]},
    "AT-ST-005-006": {"units": ["UNIT-D"], "no_code": "客户端提示"},
}


def test_group_and_lane():
    check("group_of 解析 ST", mod.group_of("AT-ST-002-001") == "ST-002")
    check("group_of 非标准返回空", mod.group_of("X-1") == "")
    check("lane server", mod.derive_lane({"duty": "server"}) == "server")
    check("lane client", mod.derive_lane({"duty": "client"}) == "client")
    check("lane both 归 server", mod.derive_lane({"duty": "both"}) == "server")
    check("scenario 取 cond", mod.derive_scenario({"cond": "开局"}) == "开局")
    check("scenario 回退 summary", mod.derive_scenario({"summary": "甲。乙"}) == "甲")


def test_build_kinds():
    rows = mod.build(ITEMS, BINDINGS)
    by_id = {r["atom_id"]: r for r in rows}
    check("docker_regex 组", by_id["AT-ST-002-001"]["kind"] == "docker_regex")
    check("docker_regex 有 pattern", "SendBankerLevelUp" in by_id["AT-ST-002-001"]["pattern"])
    check("manual 组", by_id["AT-ST-013-001"]["kind"] == "manual")
    check("manual 组 mode 为 manual", by_id["AT-ST-013-001"]["mode"] == "manual")
    check("no_code 优先", by_id["AT-ST-005-006"]["mode"] == "no_code")
    check("owner 取首个 unit", by_id["AT-ST-002-001"]["owner_unit"] == "UNIT-A")


def test_render_cards():
    rows = mod.build(ITEMS, BINDINGS)
    text = mod.render_cards(rows, "demo")
    doc = yaml.safe_load(text)
    atoms = doc["atoms"]
    check("卡片条数一致", len(atoms) == 4)
    check("runtime 条目有 expected.all",
          atoms["AT-ST-002-001"]["expected"]["all"][0]["kind"] == "docker_regex")
    check("manual 条目无 expected", "expected" not in atoms["AT-ST-013-001"])
    check("no_code 条目无 expected", "expected" not in atoms["AT-ST-005-006"])
    check("pattern 转义正确（正则反斜杠保留）",
          "\\d+" in atoms["AT-ST-002-001"]["expected"]["all"][0]["pattern"])


def test_render_report():
    rows = mod.build(ITEMS, BINDINGS)
    rpt = mod.render_report(rows, "demo", 4)
    check("报告含总数", "| 需求总数 | 4 |" in rpt)
    check("报告含覆盖 100%", "| 卡片覆盖 | 4 | 100.0% |" in rpt)
    check("报告含 manual 数", "| 不可观测（manual） | 1 |" in rpt)
    check("报告含证据来源说明", "SendBankerLevelUp" in rpt)


def test_main_write():
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(str(workspace_root() / "run"), "demo")
        os.makedirs(os.path.join(root, "brief", "runtime"), exist_ok=True)
        os.makedirs(os.path.join(root, "blueprint", "runtime"), exist_ok=True)
        Path(root, "brief", "runtime", "spec_items.json").write_text(
            json.dumps({"items": ITEMS}, ensure_ascii=False), encoding="utf-8")
        Path(root, "blueprint", "runtime", "bindings.yaml").write_text(
            yaml.safe_dump({"atoms": BINDINGS}, allow_unicode=True), encoding="utf-8")
        rc = mod.main(["--module-dir", root, "--write"])
        check("main --write 退出码 0", rc == 0)
        cards = Path(root, "blueprint", "runtime", "atom_runtime_cards.yaml")
        check("卡片文件已写入", cards.is_file())
        doc = yaml.safe_load(cards.read_text(encoding="utf-8"))
        check("写入 4 条", len(doc["atoms"]) == 4)
        rpt = Path(root, "runtime", "gates", "atom-runtime", mod.REPORT_NAME)
        check("分布报告已写入", rpt.is_file())

    check("模块不存在 exit 2", mod.main(["--module-dir", "Z:/no/such"]) == 2)


def test_real_module():
    """真实模块：178 条全覆盖且证据分布符合预期。"""
    root = workspace_root() / "run" / "42332"
    if not root.is_dir():
        print("[跳过] 42332 不存在")
        return
    spec = mod.read_json(root / "brief" / "runtime" / "spec_items.json")
    bind = mod.read_yaml(root / "blueprint" / "runtime" / "bindings.yaml").get("atoms") or {}
    items = spec.get("items") or []
    rows = mod.build(items, bind)
    check("真实模块卡片数等于需求数", len(rows) == len(items))
    kinds = {}
    for r in rows:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    check("无未定义组（全部映射到证据）",
          all(r["group"] in mod.GROUP_EVIDENCE for r in rows))
    check("docker_regex 组存在", kinds.get("docker_regex", 0) > 0)
    check("三种类别合计等于总数",
          kinds.get("docker_regex", 0) + kinds.get("manual", 0) + kinds.get("no_code", 0) == len(rows))


def main():
    print("== tool-verify-build-full-cardsExample ==")
    test_group_and_lane()
    test_build_kinds()
    test_render_cards()
    test_render_report()
    test_main_write()
    test_real_module()
    print("== 结果: %s ==" % ("全部通过" if not FAILURES else "失败 %d 项: %s" % (len(FAILURES), FAILURES)))
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())

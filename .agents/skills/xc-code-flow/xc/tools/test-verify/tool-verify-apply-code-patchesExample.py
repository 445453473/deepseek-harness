# -*- coding: utf-8 -*-
"""tool-verify-apply-code-patches 契约测试。

运行:
  py -3 xc/tools/test-verify/tool-verify-apply-code-patchesExample.py
"""
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "apply_patches", os.path.join(HERE, "tool-verify-apply-code-patches.py"))
mod = importlib.util.module_from_spec(_spec)
sys.modules["apply_patches"] = mod
_spec.loader.exec_module(mod)

FAILURES = []


def check(name, cond):
    print(("[OK]   " if cond else "[FAIL] ") + name)
    if not cond:
        FAILURES.append(name)


SRC_BEFORE = """void Foo() {
    int a = 1;
    return;
}
"""
SRC_AFTER = """void Foo() {
    int a = 1;
    LOGI("marker");
    return;
}
"""


def make_patch(tmp: Path, edits: list) -> Path:
    p = tmp / "patch.json"
    p.write_text(json.dumps({"version": 1, "name": "t", "edits": edits}, ensure_ascii=False),
                 encoding="utf-8")
    return p


def make_code(tmp: Path, text: str) -> Path:
    root = tmp / "code"
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "src" / "a.cpp").write_text(text, encoding="utf-8")
    return root


def test_apply_fresh():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        root = make_code(tmp, SRC_BEFORE)
        patch = make_patch(tmp, [{
            "id": "e1", "file": "src/a.cpp",
            "anchor": '    int a = 1;\n    return;\n',
            "replacement": '    int a = 1;\n    LOGI("marker");\n    return;\n',
        }])
        rc = mod.main(["--patch", str(patch), "--code-root", str(root)])
        check("首次应用 exit 0", rc == 0)
        check("内容已替换",
              (root / "src" / "a.cpp").read_text(encoding="utf-8") == SRC_AFTER)


def test_idempotent():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        root = make_code(tmp, SRC_AFTER)
        patch = make_patch(tmp, [{
            "id": "e1", "file": "src/a.cpp",
            "anchor": '    int a = 1;\n    return;\n',
            "replacement": '    int a = 1;\n    LOGI("marker");\n    return;\n',
        }])
        rc = mod.main(["--patch", str(patch), "--code-root", str(root)])
        check("已应用时 exit 0（幂等）", rc == 0)
        check("内容不变", (root / "src" / "a.cpp").read_text(encoding="utf-8") == SRC_AFTER)


def test_anchor_missing_and_duplicate():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        # 锚点不存在
        root = make_code(tmp, "void Bar() {}\n")
        patch = make_patch(tmp, [{
            "id": "e1", "file": "src/a.cpp",
            "anchor": "int a = 1;", "replacement": "int a = 2;",
        }])
        rc = mod.main(["--patch", str(patch), "--code-root", str(root)])
        check("锚点缺失 exit 1", rc == 1)

        # 锚点重复
        root2 = tmp / "code2"
        (root2 / "src").mkdir(parents=True)
        (root2 / "src" / "a.cpp").write_text("x = 1;\nx = 1;\n", encoding="utf-8")
        patch2 = make_patch(tmp, [{
            "id": "e2", "file": "src/a.cpp",
            "anchor": "x = 1;", "replacement": "x = 2;",
        }])
        rc2 = mod.main(["--patch", str(patch2), "--code-root", str(root2)])
        check("锚点重复 exit 1", rc2 == 1)
        check("重复锚点时文件未被改动",
              (root2 / "src" / "a.cpp").read_text(encoding="utf-8") == "x = 1;\nx = 1;\n")


def test_file_missing():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        root = make_code(tmp, SRC_BEFORE)
        patch = make_patch(tmp, [{
            "id": "e1", "file": "src/nope.cpp",
            "anchor": "a", "replacement": "b",
        }])
        check("目标文件缺失（本系列跳过）exit 0",
              mod.main(["--patch", str(patch), "--code-root", str(root)]) == 0)


def test_dry_run():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        root = make_code(tmp, SRC_BEFORE)
        patch = make_patch(tmp, [{
            "id": "e1", "file": "src/a.cpp",
            "anchor": '    int a = 1;\n    return;\n',
            "replacement": '    int a = 1;\n    LOGI("marker");\n    return;\n',
        }])
        rc = mod.main(["--patch", str(patch), "--code-root", str(root), "--dry-run"])
        check("dry-run exit 0", rc == 0)
        check("dry-run 不写文件",
              (root / "src" / "a.cpp").read_text(encoding="utf-8") == SRC_BEFORE)


def test_bad_patch_format():
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        root = make_code(tmp, SRC_BEFORE)
        bad = tmp / "bad.json"
        bad.write_text('{"version": 1}', encoding="utf-8")
        check("缺 edits exit 2", mod.main(["--patch", str(bad), "--code-root", str(root)]) == 2)

        bad2 = tmp / "bad2.json"
        bad2.write_text('{"edits": [{"id": "x"}]}', encoding="utf-8")
        check("edit 缺字段 exit 2", mod.main(["--patch", str(bad2), "--code-root", str(root)]) == 2)

        check("非 JSON exit 2", (lambda: (
            (tmp / "bad3.json").write_text("not json", encoding="utf-8"),
            mod.main(["--patch", str(tmp / "bad3.json"), "--code-root", str(root)]))[1])() == 2)


def test_real_patch_roundtrip():
    """真实补丁：往返一致 + 幂等（依赖 gen 文件，缺失则跳过）。"""
    gen = Path(HERE).parent.parent / "xcodeDev" / "gen" / "42332" / "server"
    patch_path = Path(HERE) / "patches" / "follow-circle-logging.json"
    if not gen.is_dir() or not patch_path.is_file():
        print("[跳过] 真实 gen 或补丁不存在")
        return
    patch = json.loads(patch_path.read_text(encoding="utf-8"))
    target = gen / patch["edits"][0]["file"]
    original = target.read_text(encoding="utf-8")
    if not all(e["replacement"] in original for e in patch["edits"]):
        print("[跳过] 真实文件当前为未应用状态")
        return
    # 回退
    reverted = original
    for e in patch["edits"]:
        reverted = reverted.replace(e["replacement"], e["anchor"], 1)
    check("回退后日志消失", "FollowCircle start" not in reverted)
    target.write_text(reverted, encoding="utf-8")
    # 应用
    rc = mod.main(["--patch", str(patch_path), "--code-root", str(gen)])
    after = target.read_text(encoding="utf-8")
    check("真实补丁应用成功", rc == 0)
    check("真实补丁往返一致", after == original)


def main():
    print("== tool-verify-apply-code-patchesExample ==")
    test_apply_fresh()
    test_idempotent()
    test_anchor_missing_and_duplicate()
    test_file_missing()
    test_dry_run()
    test_bad_patch_format()
    test_real_patch_roundtrip()
    print("== 结果: %s ==" % ("全部通过" if not FAILURES else "失败 %d 项: %s" % (len(FAILURES), FAILURES)))
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())

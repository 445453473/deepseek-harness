import subprocess
import sys
from pathlib import Path


SCRIPT = Path(__file__).with_name("tool-dd-check-truth-index.py")


def test_hld_messages_allow_nested_and_reject_unknown(tmp_path):
    arch = tmp_path / "contract"
    arch.mkdir()
    (arch / "hld_proto.md").write_text(
        "| 消息 | XYID | 方向 | 层 | 角色 | 字段 |\n| --- | --- | --- | --- | --- | --- |\n"
        "| MsgMain | 1 | S→C | ② | state | value |\n\n"
        "| 全限定消息名 | XYID |\n| --- | --- |\n| pkg.MsgNested | — |\n", encoding="utf-8")
    design = tmp_path / "blueprint/server"
    design.mkdir(parents=True)
    target = design / "dd_context.md"
    target.write_text("MsgMain MsgNested", encoding="utf-8")
    command = [sys.executable, str(SCRIPT), "--module-dir", str(tmp_path)]
    assert subprocess.run(command, capture_output=True).returncode == 0
    target.write_text("MsgMain MsgMissing", encoding="utf-8")
    assert subprocess.run(command, capture_output=True).returncode == 1
    (arch / "hld_proto.md").unlink()
    assert subprocess.run(command, capture_output=True).returncode == 1

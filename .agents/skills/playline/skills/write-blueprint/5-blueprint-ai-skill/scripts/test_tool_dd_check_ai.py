import importlib.util
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("check_ai", HERE / "tool-dd-check-ai.py")
check_ai = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_ai)

HLD = """## 协议冻结
| 消息 | XYID | 方向 | 层 | 角色 | 字段 |
| --- | --- | --- | --- | --- | --- |
| MsgA | 1001 | S→C | ② | state | value |
"""

DD = """# AI
## 1. 回放
### 1.1 协议分类
MsgA
## 2. 场景
## 3. 文件与落点
common_ai_model/replay
common_ai_model/scenario
ai_model_game/replay
ai_model_game/scenario
## 4. 禁令
禁止改 interface/
## 5. 验收
正常 失败 超时 重连
"""


class CheckAiTest(unittest.TestCase):
    def make_module(self, dd: str, hld: str) -> Path:
        root = Path(tempfile.mkdtemp())
        (root / "contract" / "runtime").mkdir(parents=True)
        (root / "blueprint" / "server").mkdir(parents=True)
        (root / "contract" / "hld_proto.md").write_text(hld, encoding="utf-8")
        (root / "blueprint" / "server" / "dd_ai.md").write_text(dd, encoding="utf-8")
        return root

    def test_good(self) -> None:
        root = self.make_module(DD, HLD)
        errors, warnings, coverage = check_ai.check(root)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])
        self.assertEqual(coverage, 1)

    def test_missing_protocol_and_section(self) -> None:
        root = self.make_module("# AI", HLD)
        errors, _, _ = check_ai.check(root)
        self.assertTrue(any("协议未分类" in item for item in errors))
        self.assertTrue(any("缺小节" in item for item in errors))

    def test_missing_hld_is_not_silently_accepted(self) -> None:
        root = self.make_module(DD, HLD)
        (root / "contract" / "hld_proto.md").unlink()
        errors, _, _ = check_ai.check(root)
        self.assertTrue(any("hld_proto" in item for item in errors))

    def test_missing_freeze_table_is_not_silently_accepted(self) -> None:
        root = self.make_module(DD, "# 协议设计\n")
        errors, _, _ = check_ai.check(root)
        self.assertTrue(any("冻结表" in item for item in errors))


if __name__ == "__main__":
    unittest.main()

import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).with_name("tool-common-atom-fields.py")


def _load():
    spec = importlib.util.spec_from_file_location("atom_fields_mod", MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_extract_atom_fields_from_template():
    mod = _load()
    template = (
        "# 阶段\n\n## `FP-ST-001-001` x\n\n- **主描述**：a\n\n"
        "#### `AT-ST-001-001` y\n\n"
        "- **规则说明**：a\n- **触发条件**：b\n- **布局元素**：c\n- **限制与禁止**：d\n"
    )
    fields = mod.extract(template)
    assert fields == ["规则说明", "触发条件", "布局元素", "限制与禁止"]

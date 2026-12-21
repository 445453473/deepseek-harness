# -*- coding: utf-8 -*-
from adapters import feature_rules as rules_adapter
from core import feature_rules


def test_operation_rules_load_base_only():
    doc = rules_adapter.load("42320", "operation", "42332")
    rules = doc["rules"]
    assert rules["schema_version"] == "xflow-feature-rules"
    assert rules["actions"]["chi"]["action_type"] == 2
    assert rules["filters"] == []
    assert rules["conflicts"] == []
    assert "scope" in rules["docs"]
    assert "deltas" not in rules["docs"]
    assert doc["docs"]["scope"]["sha256"]


def test_rules_helpers_read_from_pack():
    class Model:
        feature_rules = {"operation": rules_adapter.load("42320", "operation", "42332")}

    model = Model()
    assert feature_rules.action_label(model, "operation", "peng") == "碰"
    assert feature_rules.action_key(model, "operation", "吃") == "chi"
    assert feature_rules.exit_action_type(model, "operation") == 100
    assert feature_rules.filters(model, "operation") == {}
    assert feature_rules.conflicts(model, "operation") == {}

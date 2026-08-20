# @xc.asset id: _settle_proto_layer
# @layer: gate
# @stage: ci
# @profile: game-mahjong
# @purpose: backward-compat shim → _proto_outlet_layer
# @owners: template/game-mahjong

# -*- coding: utf-8 -*-
"""兼容旧 import：结算检查已并入全量协议出口落点（_proto_outlet_layer）。"""
from __future__ import annotations

import importlib.util
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "_proto_outlet_layer", _HERE / "_proto_outlet_layer.py"
)
_mod = importlib.util.module_from_spec(_spec)
assert _spec.loader
_spec.loader.exec_module(_mod)

series_root_from_paths = _mod.series_root_from_paths
check_settle_proto_layer = _mod.check_settle_proto_layer
check_proto_outlet_layer = _mod.check_proto_outlet_layer

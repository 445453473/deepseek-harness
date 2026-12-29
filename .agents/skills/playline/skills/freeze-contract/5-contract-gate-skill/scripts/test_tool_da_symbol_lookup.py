# -*- coding: utf-8 -*-
"""tool-da-symbol-lookup 契约测试：baseline / truth 统一查询、只读、缺参。"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "tool-da-symbol-lookup.py")

BASELINE = """\
version: 1
generated_by: {tool: test, version: 1}
profile: game-mahjong
code_root: src
capabilities:
  - {id: class:FooStep, kind: step, role: series, file: src/foo.cpp, symbol: FooStep, meta: {methods: [CalcSeatMinFan]}}
  - {id: config:rule_x, kind: config, role: series, file: src/cfg.h, symbol: rule_x}
  - {id: hook:Foo#Bar, kind: hook, role: series, file: src/foo.h, symbol: Bar, meta: {class: Foo}}
coverage: {scanned_files: 1, scanned_symbols: 3, unscanned: [], confidence: high}
"""

TRUTH = """\
version: 1
source: test
messages:
  MsgA: {id: MsgA, layer: '2', role: state, xyid: 1281, proto_file: p.proto, fields: [x]}
fields:
  MsgA.x: MsgA
config_keys: [rule_x]
stages: [Start]
flow_steps: [start]
"""


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def _module(root):
    _w(os.path.join(root, "contract", "runtime", "baseline_manifest.yaml"), BASELINE)
    _w(os.path.join(root, "contract", "runtime", "truth_index.yaml"), TRUTH)


class SymbolLookupTest(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)

    def test_exact_symbol_hits_both_sources(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root)
            r = self._run("--module-dir", root, "--symbol", "rule_x", "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["count"], 2)
            self.assertEqual({row["source"] for row in data["matches"]}, {"baseline", "truth"})

    def test_prefix_and_ignore_case(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root)
            r = self._run("--module-dir", root, "--prefix", "foo", "--ignore-case", "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            names = [row["name"] for row in json.loads(r.stdout)["matches"]]
            self.assertIn("FooStep", names)

    def test_scope_and_kind_filter(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root)
            r = self._run("--module-dir", root, "--symbol", "rule_x", "--scope", "truth", "--json")
            self.assertEqual({row["source"] for row in json.loads(r.stdout)["matches"]}, {"truth"})
            r = self._run("--module-dir", root, "--symbol", "rule_x", "--kind", "config", "--json")
            self.assertEqual({row["source"] for row in json.loads(r.stdout)["matches"]}, {"baseline", "truth"})

    def test_class_method_is_a_symbol(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root)
            r = self._run("--module-dir", root, "--symbol", "CalcSeatMinFan", "--exact", "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["count"], 1)
            self.assertEqual(data["matches"][0]["kind"], "method")
            self.assertEqual(data["matches"][0]["file"], "src/foo.cpp")

    def test_not_found_is_not_error(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root)
            r = self._run("--module-dir", root, "--symbol", "NoSuch", "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)["count"], 0)

    def test_missing_module_and_query(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root)
            r = self._run("--module-dir", os.path.join(root, "absent"), "--symbol", "FooStep")
            self.assertEqual(r.returncode, 2)
            r = self._run("--module-dir", root)
            self.assertEqual(r.returncode, 2)

    def test_read_only(self):
        with tempfile.TemporaryDirectory() as root:
            _module(root)
            before = sorted(os.path.join(base, name) for base, _dirs, names in os.walk(root) for name in names)
            r = self._run("--module-dir", root, "--symbol", "FooStep")
            self.assertEqual(r.returncode, 0, r.stderr)
            after = sorted(os.path.join(base, name) for base, _dirs, names in os.walk(root) for name in names)
            self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
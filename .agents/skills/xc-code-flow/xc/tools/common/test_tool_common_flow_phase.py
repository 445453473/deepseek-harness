# -*- coding: utf-8 -*-
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import flow_phase


class FlowPhaseTest(unittest.TestCase):
    def test_missing_model_is_empty(self):
        self.assertEqual(flow_phase.phase_model({"skill": "a", "mode": "sequential", "runner": "main"}), "")

    def test_check_does_not_call_opencode(self):
        flow_phase.check_flow({
            "phases": [{
                "skill": "a",
                "mode": "sequential",
                "runner": "main",
                "model": "biangfeng-gateway/deepseek-v4.1-flash-official",
            }],
        })

    def test_bad_mode_stops(self):
        with self.assertRaises(flow_phase.PhaseError):
            flow_phase.phase_mode({"skill": "a", "mode": "both", "runner": "main"})

    def test_skill_and_skills_together_stop(self):
        with self.assertRaises(flow_phase.PhaseError):
            flow_phase.phase_skills({"skill": "a", "skills": ["b"]})

    def test_real_flows_match_the_contract(self):
        root = Path(__file__).resolve().parents[3]
        flows = list((root / "skills").rglob("flow*.yaml"))
        self.assertGreaterEqual(len(flows), 8)
        for path in flows:
            flow = flow_phase.yaml.safe_load(path.read_text(encoding="utf-8"))
            for phase in flow["phases"]:
                flow_phase.parse_phase(phase)


if __name__ == "__main__":
    unittest.main()

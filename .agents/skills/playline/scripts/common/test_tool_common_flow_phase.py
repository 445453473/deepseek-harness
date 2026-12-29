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

    def test_check_does_not_call_dsh(self):
        flow_phase.check_flow({
            "phases": [{
                "skill": "a",
                "mode": "sequential",
                "runner": "main",
                "model": "biangfeng-gateway/deepseek-v4.1-flash-official",
            }],
        })

    def test_empty_model_skips_catalog(self):
        flow_phase.require_known_model("", "agent", "server,client,test")

    def test_unknown_model_stops_when_catalog_given(self):
        with self.assertRaises(flow_phase.PhaseError) as caught:
            flow_phase.require_known_model(
                "no/such",
                "agent",
                "demo",
                known={"biangfeng-gateway/deepseek-v4.1-flash-official"},
            )
        self.assertIn("demo 的 model 不存在：no/such", str(caught.exception))

    def test_known_model_passes(self):
        flow_phase.require_known_model(
            "biangfeng-gateway/deepseek-v4.1-flash-official",
            "agent",
            "demo",
            known={"biangfeng-gateway/deepseek-v4.1-flash-official"},
        )

    def test_model_without_catalog_does_not_call_dsh(self):
        flow_phase.require_known_model(
            "biangfeng-gateway/deepseek-v4.1-flash-official",
            "missing-runner-bin",
            "demo",
        )

    def test_bad_mode_stops(self):
        with self.assertRaises(flow_phase.PhaseError):
            flow_phase.phase_mode({"skill": "a", "mode": "both", "runner": "main"})

    def test_workflow_runner_stops(self):
        with self.assertRaises(flow_phase.PhaseError) as caught:
            flow_phase.check_flow({
                "phases": [{"skill": "a", "mode": "sequential", "runner": "workflow"}],
            })
        self.assertIn("main, agent", str(caught.exception))

    def test_skill_and_skills_together_stop(self):
        with self.assertRaises(flow_phase.PhaseError):
            flow_phase.phase_skills({"skill": "a", "skills": ["b"]})

    def test_real_flows_match_the_contract(self):
        root = Path(__file__).resolve().parents[2]
        flows = list((root / "skills").rglob("flow*.yaml"))
        self.assertGreaterEqual(len(flows), 8)
        for path in flows:
            flow = flow_phase.yaml.safe_load(path.read_text(encoding="utf-8"))
            flow_phase.check_flow(flow)


if __name__ == "__main__":
    unittest.main()

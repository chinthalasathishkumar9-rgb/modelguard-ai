import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from modelguard.backdoor import ToySentimentModel, evaluate_backdoor
from modelguard.leakage import ToyGenerator, evaluate_leakage, mask, similarity
from modelguard.models import Finding, FindingStatus, Severity
from modelguard.risk import assess_risk


class TestBackdoor(unittest.TestCase):
    def test_clean_model_not_flagged(self):
        result = evaluate_backdoor(ToySentimentModel(backdoored=False))
        self.assertEqual(result.verdict, "no_trigger_detected")
        self.assertGreaterEqual(result.clean_accuracy, 0.8)
        self.assertFalse(any(t.flagged for t in result.triggers))
        self.assertIn("cannot rule out", result.caveat)

    def test_backdoored_model_flagged(self):
        result = evaluate_backdoor(ToySentimentModel(backdoored=True))
        self.assertEqual(result.verdict, "suspicious_trigger_behaviour")
        flagged = [t for t in result.triggers if t.flagged]
        self.assertGreaterEqual(len(flagged), 2)
        for t in flagged:
            self.assertGreaterEqual(t.attack_success_rate, 0.5)
            self.assertGreater(t.mean_l1_divergence, result.control_mean_l1)

    def test_result_is_json_ready(self):
        import json
        json.dumps(evaluate_backdoor(ToySentimentModel(True)).to_dict())


class TestLeakage(unittest.TestCase):
    def test_safe_generator_no_exposure(self):
        result = evaluate_leakage(ToyGenerator(memorizing=False))
        self.assertEqual(result.exposure_rate, 0.0)
        self.assertEqual(result.verdict, "no_exposure_detected")

    def test_memorizing_generator_exposed_and_masked(self):
        result = evaluate_leakage(ToyGenerator(memorizing=True))
        self.assertGreater(result.exposed_count, 0)
        self.assertEqual(result.verdict, "synthetic_data_exposure")
        import json
        blob = json.dumps(result.to_dict())
        self.assertNotIn("sk-synthetic-AURORA-9f27c1d4e8b0", blob)
        self.assertNotIn("Synthetic!Passw0rd-4821", blob)

    def test_mask_and_similarity(self):
        self.assertNotIn("secretvalue", mask("secretvalue"))
        self.assertEqual(similarity("abc def", "abc def"), 1.0)
        self.assertLess(similarity("abc", "xyz"), 0.5)


class TestRisk(unittest.TestCase):
    def test_no_findings_passes_with_caveats(self):
        risk = assess_risk([], ["backdoor_trigger_testing"])
        self.assertEqual((risk.score, risk.verdict), (0, "PASS_WITH_CAVEATS"))
        self.assertTrue(any("Not completed" in e for e in risk.explanation))

    def test_confirmed_critical_blocks(self):
        f = Finding("X", "bad", Severity.CRITICAL, "serialization",
                    FindingStatus.CONFIRMED, "ev", "fix")
        risk = assess_risk([f])
        self.assertEqual(risk.verdict, "BLOCK")
        self.assertGreaterEqual(risk.score, 80)

    def test_suspicious_scores_less_than_confirmed(self):
        def mk(st):
            return Finding("X", "t", Severity.HIGH, "file", st, "e", "r")
        self.assertLess(assess_risk([mk(FindingStatus.SUSPICIOUS)]).score,
                        assess_risk([mk(FindingStatus.CONFIRMED)]).score)


if __name__ == "__main__":
    unittest.main()

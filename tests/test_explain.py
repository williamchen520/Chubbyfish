import unittest

from chubbyfish.backends.table import TablePolicy
from chubbyfish.config import ConfigError, contracts_dir, load_config
from chubbyfish.explain import explain_table
from chubbyfish.types import PolicyFeatures, TRAITS

CFG = load_config(contracts_dir() / "personalities" / "chubby_calm.json")


class ExplainTest(unittest.TestCase):
    def test_terms_reconstruct_the_logits_exactly(self):
        traits = CFG.initial_traits()
        scenario, valence, arousal = "user_hostility", -0.6, 0.8
        explanation = explain_table(CFG, traits, scenario, valence, arousal)
        names = tuple(CFG.modulation["affect_features"])
        table = TablePolicy()
        from chubbyfish.affect import AffectModel, AffectState

        feats = PolicyFeatures(
            traits=tuple(traits[t] for t in TRAITS),
            scenario=scenario,
            scenario_index=CFG.scenario_ids.index(scenario),
            valence=valence,
            arousal=arousal,
            turn=4,
            first_turn=False,
            tool_available=True,
            last_behavior=None,
            affect_names=names,
            affect_features=tuple(
                AffectModel(CFG.affect_cfg).features(AffectState(valence, arousal), names)
            ),
        )
        logits = table.logits(feats, CFG)
        for behavior, logit in zip(CFG.behaviors, logits):
            reconstructed = sum(float(t["value"]) for t in explanation["branches"][behavior]["terms"])
            self.assertAlmostEqual(reconstructed, logit, places=5)
            self.assertAlmostEqual(float(explanation["branches"][behavior]["logit"]), logit, places=5)

    def test_terms_are_sorted_by_absolute_contribution(self):
        explanation = explain_table(
            CFG, CFG.initial_traits(), "user_distress", 0.5, 0.6
        )
        terms = explanation["branches"]["soothe"]["terms"]
        values = [abs(float(t["value"])) for t in terms]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertEqual(terms[0]["name"], "base")

    def test_utility_alias_and_gap(self):
        explanation = explain_table(CFG, CFG.initial_traits(), "user_distress", 0.5, 0.6)
        for behavior, branch in explanation["branches"].items():
            self.assertEqual(branch["utility"], branch["logit"])
        top = explanation["top"]
        self.assertIn(top, explanation["branches"])
        expected_gap = (
            explanation["branches"][top]["utility"]
            - sorted(
                (b["utility"] for name, b in explanation["branches"].items() if name != top),
                reverse=True,
            )[0]
        )
        self.assertAlmostEqual(explanation["utility_gap"], expected_gap, places=5)
        self.assertEqual(
            [t["name"] for t in explanation["top_terms"]],
            [t["name"] for t in explanation["branches"][top]["terms"][:5]],
        )

    def test_unknown_scenario_is_rejected(self):
        with self.assertRaises(ConfigError):
            explain_table(CFG, CFG.initial_traits(), "not_a_scenario", 0.0, 0.2)


if __name__ == "__main__":
    unittest.main()

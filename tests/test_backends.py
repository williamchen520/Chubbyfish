import unittest
from pathlib import Path

import numpy as np

from chubbyfish import PersonalityEngine, StepInput
from chubbyfish.backends.mlp import MLPPolicy
from chubbyfish.backends.table import TablePolicy
from chubbyfish.config import contracts_dir, load_config
from chubbyfish.engine import score_features
from chubbyfish.prompting import SYSTEM_CONTRACT, build_messages, render_directive
from chubbyfish.types import TRAITS, PolicyFeatures

CFG = load_config(contracts_dir() / "personalities" / "chubby_calm.json")
WEIGHTS = Path("out/mlp_policy.npz")


def make_features(traits=(0.8, 0.7, 0.6, 0.3, 0.7), scenario="user_distress", v=-0.4, a=0.6):
    names = tuple(CFG.modulation["affect_features"])
    from chubbyfish.affect import AffectModel, AffectState

    model = AffectModel(CFG.affect_cfg)
    state = AffectState(v, a)
    return PolicyFeatures(
        traits=traits,
        scenario=scenario,
        scenario_index=CFG.scenario_ids.index(scenario),
        valence=v,
        arousal=a,
        turn=3,
        first_turn=False,
        tool_available=True,
        last_behavior="probe",
        affect_names=names,
        affect_features=tuple(model.features(state, names)),
    )


class TableBackendTest(unittest.TestCase):
    def test_logits_shape_and_determinism(self):
        table = TablePolicy()
        feats = make_features()
        a = table.logits(feats, CFG)
        b = table.logits(feats, CFG)
        self.assertEqual(len(a), len(CFG.behaviors))
        self.assertEqual(a, b)

    def test_traits_shift_the_distribution(self):
        table = TablePolicy()
        warm = make_features(traits=(0.5, 0.9, 0.5, 0.9, 0.9), scenario="casual_chat", v=0.2, a=0.4)
        cold = make_features(traits=(0.9, 0.1, 0.9, 0.1, 0.1), scenario="casual_chat", v=0.2, a=0.4)
        _, p_warm, _ = score_features(CFG, table, warm, True)
        _, p_cold, _ = score_features(CFG, table, cold, True)
        idx = {b: i for i, b in enumerate(CFG.behaviors)}
        self.assertGreater(p_warm[idx["banter"]], p_cold[idx["banter"]])
        self.assertGreater(p_warm[idx["soothe"]], p_cold[idx["soothe"]])


class MLPBackendTest(unittest.TestCase):
    @unittest.skipUnless(WEIGHTS.exists(), "run train/train_mlp.py first")
    def test_agrees_with_teacher(self):
        table, mlp = TablePolicy(), MLPPolicy(WEIGHTS)
        rng = np.random.default_rng(0)
        kls, hits = [], []
        for _ in range(300):
            traits = tuple(float(x) for x in rng.uniform(0.1, 0.9, size=5))
            scenario = str(rng.choice(CFG.scenario_ids))
            v = float(rng.uniform(-0.9, 0.9))
            a = float(rng.uniform(0.0, 0.9))
            feats = make_features(traits=traits, scenario=scenario, v=v, a=a)
            _, p_t, _ = score_features(CFG, table, feats, True)
            _, p_m, _ = score_features(CFG, mlp, feats, True)
            kl = sum(p * np.log(max(p, 1e-12) / max(q, 1e-12)) for p, q in zip(p_t, p_m) if p > 0)
            kls.append(kl)
            hits.append(int(np.argmax(p_t) == np.argmax(p_m)))
        # This is a held-out *systematic* grid (uniform traits, fixed context), not
        # the training distribution: mean KL ~9e-3, median ~8e-3, top-1 ~99%.
        self.assertLess(float(np.mean(kls)), 2e-2)
        self.assertLess(float(np.median(kls)), 1.5e-2)
        self.assertGreater(float(np.mean(hits)), 0.95)

    @unittest.skipUnless(WEIGHTS.exists(), "run train/train_mlp.py first")
    def test_parameter_budget(self):
        mlp = MLPPolicy(WEIGHTS)
        self.assertEqual(mlp.param_count, 4040)
        self.assertEqual(mlp.meta()["layers"], [26, 48, 48, 8])


class PromptingTest(unittest.TestCase):
    def test_directive_is_a_translation_contract(self):
        with PersonalityEngine(CFG, seed=1, audit=False) as engine:
            out = engine.step(StepInput("user_distress", turn=0))
        text = render_directive(out, CFG, "用户说最近很累")
        self.assertIn(out.behavior, text)
        self.assertIn("不得自行切换", text)
        self.assertIn("用户说最近很累", text)
        self.assertIn("【人格锚】", text)
        self.assertIn("不得声称自己有真实情感", SYSTEM_CONTRACT)

    def test_directive_carries_recalled_memories(self):
        with PersonalityEngine(CFG, seed=3, audit=False) as engine:
            out = engine.step(StepInput("task_request", turn=0))
        text = render_directive(
            out, CFG, "", [{"turn": 2, "text": "答应帮你查资料", "behavior": "deliberate"}]
        )
        self.assertIn("【相关记忆】", text)
        self.assertIn("答应帮你查资料", text)

    def test_build_messages_keeps_model_downstream(self):
        with PersonalityEngine(CFG, seed=2, audit=False) as engine:
            out = engine.step(StepInput("casual_chat", turn=0))
        messages = build_messages(out, CFG, "你好呀")
        self.assertEqual(len(messages), 3)
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[1]["content"], "你好呀")
        old = CFG.raw.get("prompting")
        try:
            CFG.raw["prompting"] = {"mode": "state_only"}
            state_messages = build_messages(out, CFG, "你好呀")
            self.assertEqual(len(state_messages), 2)
            self.assertIn("【状态】", state_messages[0]["content"])
            self.assertNotIn("语言实现层", state_messages[0]["content"])
            CFG.raw["prompting"] = {"mode": "off"}
            off_messages = build_messages(out, CFG, "你好呀")
            self.assertEqual(off_messages, [{"role": "user", "content": "你好呀"}])
        finally:
            if old is None:
                CFG.raw.pop("prompting", None)
            else:
                CFG.raw["prompting"] = old


if __name__ == "__main__":
    unittest.main()

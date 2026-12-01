import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from chubbyfish import embedding
from chubbyfish.memory import PersonalityMemory

CFG = {
    "decay": 0.5, "noise": 0.0, "threshold": -5.0, "scale": 0.25,
    "semantic_weight": 1.0, "importance_weight": 0.15,
    "working": 1.0, "archival": -0.5, "max_accesses": 20,
}


class EmbeddingTest(unittest.TestCase):
    def test_cosine_and_disabled_are_safe(self):
        self.assertAlmostEqual(embedding.cosine([1, 0], [1, 0]), 1.0)
        self.assertAlmostEqual(embedding.cosine([1, 0], [0, 1]), 0.0)
        self.assertEqual(embedding.embed_texts({"enabled": False}, ["x"]), [None])

    def test_semantic_vector_can_recall_without_lexical_overlap(self):
        with tempfile.TemporaryDirectory() as td:
            memory = PersonalityMemory(Path(td) / "memory.jsonl")
            memory.add(
                "s1", 0, "记住，你从现在开始叫小鱼", "probe",
                embedding=[1.0, 0.0], embedding_model="fake",
            )
            cfg = {"enabled": True, "min_similarity": 0.35}
            with mock.patch(
                "chubbyfish.memory.activated.embedding_module.embed_texts",
                return_value=[[1.0, 0.0]],
            ):
                recalled = memory.recall_activated(
                    "s1", "完全不同的问法", 1,
                    activation_cfg=CFG, rng=random.Random(1),
                    embedding_cfg=cfg,
                )
            self.assertEqual(len(recalled), 1)
            self.assertGreater(recalled[0]["embedding_similarity"], 0.9)


if __name__ == "__main__":
    unittest.main()

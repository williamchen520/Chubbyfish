import tempfile
import unittest
from pathlib import Path

from chubbyfish.formulation import FormulationStore
from service.core import ChubbyService


class FormulationStoreTest(unittest.TestCase):
    def test_versioned_update_and_history(self):
        with tempfile.TemporaryDirectory() as td:
            store = FormulationStore(Path(td) / "formulations.jsonl")
            first = store.update(
                "mao", "s1",
                {"presenting": "最近很累", "core_beliefs": ["我必须一直有用"]},
                confidence=0.7,
            )
            second = store.update(
                "mao", "s1",
                {"perpetuating": "加班后更累", "risk": "none"},
                confidence=0.9,
            )
            self.assertEqual(first["version"], 1)
            self.assertEqual(second["version"], 2)
            self.assertEqual(second["presenting"], "最近很累")
            self.assertEqual(second["core_beliefs"], ["我必须一直有用"])
            self.assertTrue(second["not_a_diagnosis"])
            self.assertEqual(second["confidence"], 0.9)
            self.assertEqual(len(store.history("mao", "s1")), 2)
            self.assertEqual(store.latest("mao", "s1")["formulation_id"], second["formulation_id"])

    def test_unknown_field_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            store = FormulationStore(Path(td) / "formulations.jsonl")
            with self.assertRaises(ValueError):
                store.update("mao", "s1", {"diagnosis": "depression"})

    def test_empty_patch_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            store = FormulationStore(Path(td) / "formulations.jsonl")
            with self.assertRaises(ValueError):
                store.update("mao", "s1", {})

    def test_list_fields_require_lists(self):
        with tempfile.TemporaryDirectory() as td:
            store = FormulationStore(Path(td) / "formulations.jsonl")
            with self.assertRaises(ValueError):
                store.update("mao", "s1", {"core_beliefs": "not a list"})



    def test_service_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            service = ChubbyService(
                db_path=root / "sessions.db",
                audit_path=root / "audit.jsonl",
                memory_path=root / "memory.jsonl",
                auth_token="",
            )
            row = service.formulation_update({
                "personality": "mao", "session_id": "s1",
                "patch": {"presenting": "累", "risk": "none"},
            })
            self.assertEqual(row["version"], 1)
            got = service.formulation_get({"personality": "mao", "session_id": "s1"})
            self.assertEqual(got["formulation"]["presenting"], "累")
            self.assertEqual(len(got["history"]), 1)
            service.store.close()


if __name__ == "__main__":
    unittest.main()
